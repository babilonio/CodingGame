"""Factory bindings for Game of Drones (Wood 2 bootstrap)."""
import json
from math import isfinite
from pathlib import Path

from .arena.replay_parity import check_frame_referee, is_elimination_frame
from .contracts import (check_action, expected_lines, parse_case, responses, split_input,
                        validate_orders)
from .scenarios import batches, examples, sequence, strategy_cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ID = "game-of-drones"
SOURCE = HERE / "bot.cpp"
REFERENCE = HERE / "reference.py"
CANDIDATE = ROOT / "build" / HERE.name / "bot"
RUNS = ROOT / "runs" / HERE.name
HISTORY = json.loads((HERE / "history.json").read_text())
FIRST_MS, TURN_MS = 1000, 100
WOOD2_FINGERPRINT = "Wood 2:b01a914a040e4dfd6ad8cf901e6e896d2b9194d7207cf957a08f4cea9cd341d2"

MUTATIONS = [
    ("missing flush", "std::cout.flush();", "", "turn 0: Response deadline"),
    ("illegal syntax", '<< " " <<', '<< "x" <<', "turn 0: Invalid response syntax"),
    ("zone search", "long long best = LLONG_MAX;", "long long best = 0;",
     "opening: expected"),
    ("extra drone line", "for (int i = 0; i < D; ++i)", "for (int i = 0; i <= D; ++i)",
     "turn 0: Program sent extra output"),
]


def get_env_check(connector, expected_fingerprint=None, expected_tier=None):
    """Read-only environment inspection. Never launches or mutates live state."""
    env = connector.get_env(ID)
    if not isinstance(env, dict):
        raise ValueError("Malformed environment response")
    fingerprint = env.get("env_fingerprint")
    tier = env.get("tier")
    statement = env.get("statement")
    if (not isinstance(fingerprint, str) or ":" not in fingerprint or
            not isinstance(tier, str) or not tier or not isinstance(statement, str)):
        raise ValueError("Invalid environment fingerprint")
    if expected_fingerprint is not None and fingerprint != expected_fingerprint:
        raise ValueError("Rules fingerprint changed")
    if expected_tier is not None and tier != expected_tier:
        raise ValueError("League tier changed")
    return {"env_fingerprint": fingerprint, "tier": tier, "statement_chars": len(statement)}


def verify_identity(log, original):
    """Strict seat/opponent/options identity, with expected_options support."""
    if not isinstance(log, dict) or not isinstance(original, dict):
        raise ValueError("Invalid replay")
    seat = original.get("seat")
    agents = log.get("agents")
    if type(seat) is not int or not isinstance(agents, list) or not 2 <= len(agents) <= 4:
        raise ValueError("Invalid replay seats")
    if any(not isinstance(a, dict) or type(a.get("index")) is not int for a in agents):
        raise ValueError("Invalid replay seats")
    P = len(agents)
    if seat not in range(P) or {a["index"] for a in agents} != set(range(P)):
        raise ValueError("Invalid replay seats")
    by_seat = {a["index"]: a for a in agents}
    if by_seat[seat].get("me") is not True or any(
            by_seat[i].get("me") for i in range(P) if i != seat):
        raise ValueError("Seat, opponent or game options differ from the recorded match")
    expected_options = original.get("expected_options", original.get("options"))
    if not isinstance(expected_options, str) or not expected_options.strip():
        raise ValueError("Invalid expected_options")
    if log.get("game_options") != expected_options:
        raise ValueError("Seat, opponent or game options differ from the recorded match")
    opponent = original.get("opponent")
    if type(opponent) is not int:
        raise ValueError("Invalid expected opponent")
    others = [by_seat[i].get("agent_id") for i in range(P) if i != seat]
    if P == 2:
        if others != [opponent]:
            raise ValueError("Seat, opponent or game options differ from the recorded match")
    elif opponent not in others:
        raise ValueError("Seat, opponent or game options differ from the recorded match")


def _scores(log, P, seat):
    scores = log.get("scores")
    if (not isinstance(scores, list) or len(scores) != P or
            any(type(x) not in (int, float) or not isfinite(x) or x < 0 for x in scores)):
        raise ValueError("Invalid scores or referee failure")
    if "fail_cause" in log:
        raise ValueError("Invalid scores or referee failure")
    return scores


def summarize(log, original):
    verify_identity(log, original)
    seat = original["seat"]
    P = len(log["agents"])
    scores = _scores(log, P, seat)
    frames = log.get("frames")
    if not isinstance(frames, list):
        raise ValueError("Missing replay frames")
    last_index = {}
    for index, frame in enumerate(frames):
        if not isinstance(frame, dict):
            raise ValueError("Malformed replay frame")
        if "frame" in frame and frame["frame"] != index:
            raise ValueError("Broken frame sequence")
        agent = frame.get("agent")
        if agent is not None and (type(agent) is not int or agent not in range(P)):
            raise ValueError("Invalid frame agent")
        if agent is not None:
            last_index[agent] = index
    counts = [0] * P
    eliminated = set()
    drones = None
    for index, frame in enumerate(frames):
        agent = frame.get("agent")
        if agent is None:
            check_frame_referee(frame, P, index)
            continue
        if agent in eliminated:
            raise ValueError("Frame after elimination")
        if agent == seat:
            check_frame_referee(frame, P, index)
            output = frame.get("stdout")
            if not isinstance(output, str) or not output.strip():
                raise ValueError("Incomplete player frame")
            lines = output.splitlines()
            if drones is None:
                drones = len(lines)
            if len(lines) != drones:
                raise ValueError("Candidate changed drone count")
            validate_orders(lines, drones)
            counts[agent] += 1
            continue
        if last_index.get(agent) == index and is_elimination_frame(frame, agent):
            eliminated.add(agent)
            counts[agent] += 1
            continue
        check_frame_referee(frame, P, index)
        output = frame.get("stdout")
        if not isinstance(output, str) or not output.strip():
            raise ValueError("Incomplete player frame")
        counts[agent] += 1
    if counts[seat] != 200:
        raise ValueError("Replay has incomplete turns")
    for agent in range(P):
        if agent == seat:
            continue
        if agent in eliminated:
            if not 1 <= counts[agent] <= 200:
                raise ValueError("Replay has incomplete turns")
        elif counts[agent] != 200:
            raise ValueError("Replay has incomplete turns")
    turns = counts[seat]
    others = [scores[i] for i in range(P) if i != seat]
    best_other = max(others)
    result = "won" if scores[seat] > best_other else ("draw" if scores[seat] == best_other else "lost")
    return {"game_id": log["game_id"], "scores": scores, "turns": turns, "result": result}


def analyze_battle(log, seat):
    if type(seat) is not int or seat not in range(4) or not isinstance(log.get("frames"), list):
        raise ValueError("Invalid battle")
    P = len(log.get("agents", [])) if isinstance(log.get("agents"), list) else 4
    if not 2 <= P <= 4 or seat >= P:
        raise ValueError("Invalid battle")
    turns = orders = faults = drones = 0
    for frame in log["frames"]:
        if not isinstance(frame, dict) or frame.get("agent") != seat:
            continue
        if "error" in frame or not frame.get("stdout"):
            faults += 1
            continue
        lines = frame["stdout"].splitlines()
        if not drones:
            drones = len(lines)
        orders += len(lines)
        turns += 1
    return dict(turns=turns, orders=orders, faults=faults, initial_drones=drones)
