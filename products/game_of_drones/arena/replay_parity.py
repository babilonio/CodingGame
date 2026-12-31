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
                      MIN_DRONES, MAX_DRONES, MIN_ZONES, MAX_ZONES, display)

PREFIX = "GOD_IN "
OPTION_KEYS = ("nbZones", "nbDrones", "gameSeed")
INTEGER = re.compile(r"-?[0-9]+", re.ASCII)
PARTIAL_INTEGER = re.compile(r"-?[0-9]*", re.ASCII)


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


def is_elimination_frame(frame, agent):
    """Whether a frame may eliminate an opponent (never an own-seat frame)."""
    if type(agent) is not int:
        return False
    referee = frame.get("referee")
    suffix = f"${agent} will no longer be active in this game."
    return ((isinstance(referee, str) and referee.endswith(suffix))
            or "error" in frame or "timeout" in frame)


def _check_display_frame(frame):
    if "error" in frame or "timeout" in frame:
        raise ValueError("Failed frame")
    if "referee" in frame and frame["referee"] != "Game starting...":
        raise ValueError("Invalid referee")
    stdout = frame.get("stdout")
    if stdout is not None and (not isinstance(stdout, str) or stdout != ""):
        raise ValueError("Unexpected player output in display frame")


def check_frame_referee(frame, P, index):
    """Reject failures and any non-eliminating referee text outside the benign strings."""
    if "error" in frame or "timeout" in frame:
        raise ValueError("Failed frame")
    agent = frame.get("agent")
    if agent is None:
        _check_display_frame(frame)
        return
    if type(agent) is not int or agent not in range(P):
        raise ValueError("Invalid frame agent")
    if "referee" not in frame:
        return
    referee = frame["referee"]
    if not isinstance(referee, str):
        raise ValueError("Invalid referee")
    if referee == "Game starting...":
        if index != 0:
            raise ValueError("Invalid referee")
        return
    if referee != f"${agent} moved their drones":
        raise ValueError("Invalid referee")


def _rounds(log, seat):
    """Reconstruct per-round active frames, allowing strict opponent elimination."""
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
    if type(seat) is not int or not 0 <= seat < P:
        raise ValueError("Invalid seat")
    frames = log.get("frames")
    if not isinstance(frames, list):
        raise ValueError("Missing frames")
    last_index = {}
    for index, frame in enumerate(frames):
        if not isinstance(frame, dict):
            raise ValueError("Malformed frame")
        if "frame" in frame and frame["frame"] != index:
            raise ValueError("Broken frame sequence")
        agent = frame.get("agent")
        if agent is not None and (type(agent) is not int or agent not in range(P)):
            raise ValueError("Invalid frame agent")
        if agent is not None:
            last_index[agent] = index
    active = set(range(P))
    rounds, current, eliminated = [], {}, {}
    eliminated_this_round = []
    round_index = 0
    for index, frame in enumerate(frames):
        agent = frame.get("agent")
        if agent is None:
            check_frame_referee(frame, P, index)
            continue
        if agent in eliminated:
            raise ValueError("Frame after elimination")
        if agent in current:
            raise ValueError("Broken round frame order")
        eliminating = (agent != seat and last_index.get(agent) == index
                       and is_elimination_frame(frame, agent))
        if eliminating:
            eliminated_this_round.append(agent)
        else:
            check_frame_referee(frame, P, index)
            output = frame.get("stdout")
            if not isinstance(output, str) or not output.strip():
                raise ValueError("Incomplete player frame")
        current[agent] = frame
        if len(current) == len(active):
            if set(current) != active:
                raise ValueError("Broken round frame order")
            rounds.append(current)
            current = {}
            for eliminated_agent in eliminated_this_round:
                active.discard(eliminated_agent)
                eliminated[eliminated_agent] = round_index
            eliminated_this_round = []
            round_index += 1
    if current:
        raise ValueError("Incomplete round frames")
    return P, rounds, eliminated


def _parse_orders(text, D):
    if not isinstance(text, str):
        raise ValueError("Invalid replay stdout")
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


def _trace_content(line, *, allow_partial_prefix=False):
    if line.startswith(PREFIX):
        return line[len(PREFIX):]
    if allow_partial_prefix and line and PREFIX.startswith(line):
        return None
    raise ValueError("Unexpected candidate stderr")


def _row_valid(content, owner):
    if content is None:
        return False
    parts = content.split()
    if owner:
        return len(parts) == 1 and INTEGER.fullmatch(parts[0]) is not None
    return (len(parts) == 2 and
            all(INTEGER.fullmatch(part) is not None for part in parts))


def _truncated_row_valid(content, owner):
    if content is None:
        return True
    expected = 1 if owner else 2
    parts = content.split()
    if len(parts) > expected:
        return False
    for index, part in enumerate(parts):
        if INTEGER.fullmatch(part) is not None:
            continue
        if index == len(parts) - 1 and part and PARTIAL_INTEGER.fullmatch(part):
            continue
        return False
    return True


def _parse_trace_rounds(rounds, seat, P, options):
    stderrs = []
    for rnd in rounds:
        frame = rnd.get(seat)
        if frame is None:
            raise ValueError("Missing candidate frame")
        stderr = frame.get("stderr", "")
        if not isinstance(stderr, str):
            raise ValueError("Invalid stderr")
        stderrs.append(stderr)
    if not stderrs or not stderrs[0]:
        raise ValueError("Missing trace")
    contents0 = [_trace_content(line) for line in stderrs[0].splitlines()]
    if len(contents0) < 4:
        raise ValueError("Invalid trace header")
    header = contents0[0].split()
    if len(header) != 4 or any(INTEGER.fullmatch(part) is None for part in header):
        raise ValueError("Invalid trace header")
    P_t, ID, D_t, Z_t = map(int, header)
    if (not MIN_PLAYERS <= P_t <= MAX_PLAYERS or not 0 <= ID < P_t
            or not MIN_DRONES <= D_t <= MAX_DRONES
            or not MIN_ZONES <= Z_t <= MAX_ZONES or Z_t <= P_t):
        raise ValueError("Invalid trace header")
    if P_t != P or ID != seat:
        raise ValueError("Trace identity mismatch")
    if Z_t != options["nbZones"] or D_t != options["nbDrones"]:
        raise ValueError("Trace layout mismatch with game options")
    block_size = Z_t + P_t * D_t
    if len(contents0) != 1 + Z_t + block_size:
        raise ValueError("Incomplete initial trace")
    zones = []
    for row in contents0[1:1 + Z_t]:
        parts = row.split()
        if len(parts) != 2 or any(INTEGER.fullmatch(p) is None for p in parts):
            raise ValueError("Invalid traced zone")
        zones.append((int(parts[0]), int(parts[1])))
    block0 = contents0[1 + Z_t:]
    for index, row in enumerate(block0):
        if not _row_valid(row, index < Z_t):
            raise ValueError("Invalid traced state")
    blocks = [block0]
    last_nonempty = max((r for r in range(1, len(stderrs)) if stderrs[r]), default=0)
    ended = False
    tail = False
    for r in range(1, len(stderrs)):
        if ended:
            if stderrs[r]:
                raise ValueError("Candidate stderr after trace ended")
            continue
        stderr = stderrs[r]
        if not stderr:
            ended = True
            continue
        lines = stderr.splitlines()
        is_last_frame = r == last_nonempty
        contents = []
        for index, line in enumerate(lines):
            final_line = is_last_frame and index == len(lines) - 1
            contents.append(_trace_content(line, allow_partial_prefix=final_line))
        complete = (len(contents) == block_size and all(
            _row_valid(contents[i], i < Z_t) for i in range(block_size)))
        if complete:
            if tail:
                raise ValueError("Candidate stderr after cap truncation")
            blocks.append(contents)
            continue
        if len(contents) > block_size:
            raise ValueError("Invalid traced block")
        for index, content in enumerate(contents):
            owner = index < Z_t
            if _row_valid(content, owner):
                continue
            if (is_last_frame and index == len(lines) - 1
                    and _truncated_row_valid(content, owner)):
                continue
            raise ValueError("Invalid traced state")
        tail = True
    return dict(P=P_t, ID=ID, D=D_t, Z=Z_t, zones=tuple(zones), blocks=blocks)


def compare(log, seat, *, traced=True, min_traced=10):
    P, rounds, eliminated = _rounds(log, seat)
    options = parse_game_options(log.get("game_options"))
    if len(rounds) != ROUNDS:
        raise ValueError("Incomplete game")
    if traced:
        trace = _parse_trace_rounds(rounds, seat, P, options)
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
            if agent in eliminated and r >= eliminated[agent]:
                orders.append([(display(x), display(y))
                               for x, y in game.positions[agent]])
            else:
                frame = round_frames.get(agent)
                if frame is None:
                    raise ValueError("Missing active agent frame")
                orders.append(_parse_orders(frame.get("stdout"), D))
        game.step(orders)
        if r < len(blocks):
            checked += 1
    if checked < min_traced:
        raise ValueError("Insufficient trace coverage")
    expected_scores = log.get("scores")
    if (not isinstance(expected_scores, list) or len(expected_scores) != P
            or list(expected_scores) != game.scores):
        raise ValueError("Terminal score divergence")
    return dict(turns=game.round, traced_turns=checked, scores=game.scores,
                eliminated_opponents=dict(eliminated))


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
