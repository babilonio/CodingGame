"""Offline-only inspection of Game of Drones JSON test-game logs.

Reconstructs the live initial state from the compile-time-gated ``GOD_IN ``
trace, replays every observed order through the local referee and compares
all traced inputs plus the terminal scores.  No connector or launcher is used.
"""
import argparse
import json
from pathlib import Path
import re

from .referee import (Game, ROUNDS, MIN_PLAYERS, MAX_PLAYERS,
                      MIN_DRONES, MAX_DRONES, MIN_ZONES, MAX_ZONES)

PREFIX = "GOD_IN "
OPTION_KEYS = ("nbZones", "nbDrones", "gameSeed")
INTEGER = re.compile(r"-?[0-9]+", re.ASCII)


def format_game_options(nbZones, nbDrones, gameSeed):
    return f"nbZones={nbZones}\nnbDrones={nbDrones}\ngameSeed={gameSeed}"


def parse_game_options(options):
    """Parse the exact live ``game_options`` echo, failing closed on any drift."""
    if not isinstance(options, str) or not options:
        raise ValueError("Invalid game options")
    lines = options.split("\n")
    if len(lines) != len(OPTION_KEYS):
        raise ValueError("Invalid game options")
    values = {}
    for line, expected in zip(lines, OPTION_KEYS):
        if line.count("=") != 1:
            raise ValueError("Invalid game options")
        key, value = line.split("=", 1)
        if key != expected or not INTEGER.fullmatch(value):
            raise ValueError("Invalid game options")
        values[key] = int(value)
    if not MIN_ZONES <= values["nbZones"] <= MAX_ZONES:
        raise ValueError("Invalid nbZones option")
    if not MIN_DRONES <= values["nbDrones"] <= MAX_DRONES:
        raise ValueError("Invalid nbDrones option")
    if values["gameSeed"] <= 0:
        raise ValueError("Invalid gameSeed option")
    return values


def game_options_seed(options):
    return parse_game_options(options)["gameSeed"]


def check_frame_referee(frame, P, index):
    """Reject failures and any referee text outside the benign live strings."""
    if "error" in frame or "timeout" in frame:
        raise ValueError("Failed frame")
    agent = frame.get("agent")
    if agent is not None and (type(agent) is not int or agent not in range(P)):
        raise ValueError("Invalid frame agent")
    if "referee" not in frame:
        return
    referee = frame["referee"]
    if not isinstance(referee, str):
        raise ValueError("Invalid referee")
    if referee == "Game starting...":
        if agent is not None and index != 0:
            raise ValueError("Invalid referee")
        return
    if type(agent) is not int or agent not in range(P):
        raise ValueError("Invalid referee")
    if referee != f"${agent} moved their drones":
        raise ValueError("Invalid referee")


def _rounds(log):
    if not isinstance(log, dict):
        raise ValueError("Invalid log")
    agents = log.get("agents")
    if not isinstance(agents, list) or not 2 <= len(agents) <= 4:
        raise ValueError("Invalid agents")
    if any(not isinstance(a, dict) or type(a.get("index")) is not int for a in agents):
        raise ValueError("Invalid agents")
    P = len(agents)
    if {a["index"] for a in agents} != set(range(P)):
        raise ValueError("Invalid agent indices")
    frames = log.get("frames")
    if not isinstance(frames, list):
        raise ValueError("Missing frames")
    actions = []
    for index, frame in enumerate(frames):
        if not isinstance(frame, dict):
            raise ValueError("Malformed frame")
        if "frame" in frame and frame["frame"] != index:
            raise ValueError("Broken frame sequence")
        check_frame_referee(frame, P, index)
        output = frame.get("stdout", "")
        if not isinstance(output, str):
            raise ValueError("Invalid stdout")
        if not output.strip():
            continue
        agent = frame.get("agent")
        if type(agent) is not int or agent not in range(P):
            raise ValueError("Invalid frame agent")
        actions.append(frame)
    if len(actions) % P or not actions:
        raise ValueError("Incomplete round frames")
    rounds = []
    for start in range(0, len(actions), P):
        chunk = actions[start:start + P]
        by_agent = {f["agent"]: f for f in chunk}
        if len(by_agent) != P:
            raise ValueError("Broken round frame order")
        rounds.append([by_agent[a] for a in range(P)])
    return P, rounds


def _parse_orders(text, D):
    lines = text.splitlines()
    if len(lines) != D:
        raise ValueError("Wrong drone count in replay")
    result = []
    for line in lines:
        parts = line.split()
        if len(parts) != 2 or any(not p.isdigit() for p in parts):
            raise ValueError("Invalid replay order syntax")
        x, y = map(int, parts)
        if not (0 <= x < 4000 and 0 <= y < 1800):
            raise ValueError("Replay order outside map")
        result.append((x, y))
    return result


def _trace_lines(log, seat, rounds):
    stderrs = []
    for rnd in rounds:
        frame = rnd[seat]
        stderr = frame.get("stderr", "")
        if not isinstance(stderr, str):
            raise ValueError("Invalid stderr")
        stderrs.append(stderr)
    last_nonempty = max((i for i, value in enumerate(stderrs) if value), default=None)
    lines = []
    for frame_index, stderr in enumerate(stderrs):
        if not stderr:
            continue
        frame_lines = stderr.splitlines()
        for line_index, line in enumerate(frame_lines):
            if line.startswith(PREFIX):
                lines.append(line[len(PREFIX):])
                continue
            final_cap_line = (
                frame_index == last_nonempty
                and line_index == len(frame_lines) - 1
                and line
                and PREFIX.startswith(line)
            )
            if final_cap_line:
                continue
            raise ValueError("Unexpected candidate stderr")
    return lines


def parse_trace(lines):
    if not lines:
        raise ValueError("Missing trace")
    header = lines[0].split()
    if len(header) != 4 or any(not p.lstrip("-").isdigit() for p in header):
        raise ValueError("Invalid trace header")
    P, ID, D, Z = map(int, header)
    if (not MIN_PLAYERS <= P <= MAX_PLAYERS or not 0 <= ID < P
            or not MIN_DRONES <= D <= MAX_DRONES
            or not MIN_ZONES <= Z <= MAX_ZONES or Z <= P):
        raise ValueError("Invalid trace header")
    if len(lines) < 1 + Z + Z + P * D:
        raise ValueError("Insufficient trace coverage")
    zones = []
    for row in lines[1:1 + Z]:
        parts = row.split()
        if len(parts) != 2:
            raise ValueError("Invalid traced zone")
        zones.append((int(parts[0]), int(parts[1])))
    block_size = Z + P * D
    start = 1 + Z
    blocks = []
    while start + block_size <= len(lines):
        blocks.append(lines[start:start + block_size])
        start += block_size
    if not blocks:
        raise ValueError("Missing initial turn in trace")
    if len(blocks) > ROUNDS:
        raise ValueError("Excess trace blocks")
    return dict(P=P, ID=ID, D=D, Z=Z, zones=tuple(zones), blocks=blocks)


def _state_from_block(block, P, D, Z):
    owners = [int(row.split()[0]) for row in block[:Z]]
    drones = []
    for row in block[Z:]:
        x, y = map(int, row.split())
        drones.append((x, y))
    return owners, [drones[p * D:(p + 1) * D] for p in range(P)]


def compare(log, seat, *, traced=True, min_traced=10):
    P, rounds = _rounds(log)
    options = parse_game_options(log.get("game_options"))
    if not isinstance(seat, int) or not 0 <= seat < P:
        raise ValueError("Invalid seat")
    if len(rounds) != ROUNDS:
        raise ValueError("Incomplete game")
    if traced:
        trace = parse_trace(_trace_lines(log, seat, rounds))
        if trace["P"] != P or trace["ID"] != seat:
            raise ValueError("Trace identity mismatch")
        if trace["Z"] != options["nbZones"] or trace["D"] != options["nbDrones"]:
            raise ValueError("Trace layout mismatch with game options")
        D, Z = trace["D"], trace["Z"]
        blocks = trace["blocks"]
        owners, positions = _state_from_block(blocks[0], P, D, Z)
        game = Game.from_observation(P, D, trace["zones"], owners, positions)
        checked = 0
    else:
        raise ValueError("Traced parity requires trace output")
    for r in range(ROUNDS):
        if r < len(blocks) and blocks[r] != game.turn_text().splitlines():
            raise ValueError(f"Trace mismatch at round {r}")
        round_frames = rounds[r]
        orders = []
        for agent in range(P):
            orders.append(_parse_orders(round_frames[agent]["stdout"], D))
        game.step(orders)
        if r < len(blocks):
            checked += 1
    if checked < min_traced and len(blocks) < ROUNDS:
        raise ValueError("Insufficient trace coverage")
    expected_scores = log.get("scores")
    if (not isinstance(expected_scores, list) or len(expected_scores) != P
            or list(expected_scores) != game.scores):
        raise ValueError("Terminal score divergence")
    return dict(turns=game.round, traced_turns=checked, scores=game.scores)


def diagnostic(paths, *, min_traced=10):
    games, seen_ids, seen_seeds = [], set(), set()
    for path in paths:
        raw = json.loads(Path(path).read_text())
        container = raw.get("response") if isinstance(raw, dict) and "response" in raw else raw
        if isinstance(container, dict) and isinstance(container.get("log"), dict):
            log = container["log"]
        else:
            log = container
        if not isinstance(log, dict):
            raise ValueError("Invalid log")
        agents = log.get("agents")
        if not isinstance(agents, list):
            raise ValueError("Invalid agents")
        seats = [a["index"] for a in agents
                 if isinstance(a, dict) and a.get("me") is True]
        if len(seats) != 1 or type(seats[0]) is not int:
            raise ValueError("Expected exactly one own seat")
        seat = seats[0]
        options = parse_game_options(log.get("game_options"))
        seed = options["gameSeed"]
        if log.get("game_id") in seen_ids or seed in seen_seeds:
            raise ValueError("Duplicate diagnostic game or seed")
        result = compare(log, seat, traced=True, min_traced=min_traced)
        seen_ids.add(log["game_id"])
        seen_seeds.add(seed)
        games.append(dict(game_id=log["game_id"], seat=seat, seed=seed, **result))
    if len(seen_ids) != 2:
        raise ValueError("Expected two independent diagnostics")
    return dict(verdict="PASS", games=games)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(diagnostic(args.logs)))
