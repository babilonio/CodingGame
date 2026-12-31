"""Factory bindings for Wood 3 Code of Kutulu."""
import json
import math
from pathlib import Path
import re

from factory.replay import verify_identity
from .contracts import LINES, check_action, parse_case, responses, split_input
from .scenarios import batches, examples, sequence, strategy_cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ID = "code-of-kutulu"
SOURCE = HERE / "bot.cpp"
REFERENCE = HERE / "reference.py"
CANDIDATE = ROOT / "build" / HERE.name / "bot"
RUNS = ROOT / "runs" / HERE.name
HISTORY = json.loads((HERE / "history.json").read_text())
FIRST_MS, TURN_MS = 1000, 50

MUTATIONS = [
    ("missing flush", "<< std::flush;", ";", "turn 0: Response deadline"),
    ("illegal action", '"MOVE "', '"JUMP "', "turn 0: Invalid response"),
    ("wanderer boundary", "threat <= 3", "threat < 3", "wanderer-boundary: expected"),
    ("stale flee", "bool flee =", "static bool flee =", "sequence: expected"),
]


def _scores(log, seat):
    if not isinstance(log, dict):
        raise ValueError("Invalid replay log")
    if type(seat) is not int or not 0 <= seat < 4:
        raise ValueError("Invalid replay seat")
    scores = log.get("scores")
    if not isinstance(scores, list) or len(scores) != 4:
        raise ValueError("Expected four 4-player scores")
    normalized = []
    for index, value in enumerate(scores):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Invalid 4-player score")
        if int(value) != value:
            raise ValueError("Non-integral survival score")
        score = int(value)
        if index == seat:
            if score < 0:
                raise ValueError("Invalid 4-player score")
        elif score < -1:
            raise ValueError("Invalid 4-player score")
        normalized.append(score)
    return normalized


_SEAT_REF_RE = re.compile(r"\$([0-9]+)(?![0-9])")
_OWN_FAULT_SUMMARY_RE = re.compile(
    r"invalid|illegal|timeout|timed out|error|eliminat|disqual|crash|forfeit|exception|bad move|fail",
    re.IGNORECASE)


def _validate_summary(frame, seat):
    summary = frame.get("summary")
    if summary is None:
        return
    if not isinstance(summary, str):
        raise ValueError("Invalid replay frame summary")
    for line in summary.splitlines():
        if not _OWN_FAULT_SUMMARY_RE.search(line):
            continue
        refs = {int(match.group(1)) for match in _SEAT_REF_RE.finditer(line)}
        if not refs or seat in refs:
            raise ValueError("Replay summary reports candidate seat fault")


def _validate_frames(log, scores, seat):
    if type(seat) is not int or not 0 <= seat < 4:
        raise ValueError("Invalid replay seat")
    frames = log.get("frames")
    if not isinstance(frames, list) or len(frames) < 2:
        raise ValueError("Replay has no frames")
    if not isinstance(frames[0], dict) or frames[0].get("frame") != 0 or "agent" in frames[0]:
        raise ValueError("Expected initial display frame")
    _validate_summary(frames[0], seat)
    turns = max(scores) + 1
    if not 1 <= turns <= 250:
        raise ValueError("Replay turn count outside Wood 3 bounds")
    obs_counts = [0, 0, 0, 0]
    for index, frame in enumerate(frames[1:], start=1):
        if not isinstance(frame, dict):
            raise ValueError(f"Invalid or misplaced frame {index}")
        _validate_summary(frame, seat)
        agent = frame.get("agent")
        if (type(frame.get("frame")) is not int or frame["frame"] != index
                or type(agent) is not int or not 0 <= agent < 4):
            raise ValueError(f"Invalid or misplaced frame {index}")
        obs_counts[agent] += 1
        if agent == seat:
            if "error" in frame or frame.get("timeout"):
                raise ValueError(f"Invalid candidate frame {index}")
            output = frame.get("stdout")
            if not isinstance(output, str) or not output.strip():
                raise ValueError("Missing player stdout")
            responses(output.splitlines(), 1)
    for player in range(4):
        if scores[player] >= 0:
            if obs_counts[player] != scores[player] + 1:
                raise ValueError("Replay frame count contradicts final scores")
        else:
            if player == seat:
                raise ValueError("Invalid candidate score")
            if not 0 <= obs_counts[player] <= turns:
                raise ValueError("Invalid disqualified opponent frame count")
    expected = [player for turn in range(turns) for player in range(4)
                if turn < obs_counts[player]]
    actual = [frame["agent"] for frame in frames[1:]]
    if len(frames) != len(expected) + 1 or actual != expected:
        raise ValueError("Replay frame sequence contradicts round-robin schedule")
    if obs_counts[seat] != scores[seat] + 1:
        raise ValueError("Candidate frame count contradicts candidate score")
    return turns


def _validate_ranking(log, scores):
    ranking = log.get("ranking")
    if (not isinstance(ranking, list) or len(ranking) != 4
            or sorted(ranking) != [0, 1, 2, 3]):
        raise ValueError("Invalid ranking")
    ordered = [scores[seat] for seat in ranking]
    if any(ordered[i] < ordered[i + 1] for i in range(3)):
        raise ValueError("Ranking contradicts scores")
    return ranking


def summarize(log, original):
    """Strict 4-player live replay summary routed through factory identity checks."""
    verify_identity(log, original)
    if not isinstance(log, dict):
        raise ValueError("Invalid replay log")
    if log.get("fail_cause"):
        raise ValueError("Replay recorded a referee failure")
    seat = original["seat"]
    if type(seat) is not int or not 0 <= seat < 4:
        raise ValueError("Invalid replay seat")
    scores = _scores(log, seat)
    turns = _validate_frames(log, scores, seat)
    ranking = _validate_ranking(log, scores)
    own = scores[seat]
    best_other = max(scores[other] for other in range(4) if other != seat)
    result = "won" if own > best_other else ("draw" if own == best_other else "lost")
    margin_change = None
    previous = original.get("scores")
    if isinstance(previous, list) and len(previous) == 4 and all(
            type(value) in (int, float) and math.isfinite(value) for value in previous):
        previous_margin = previous[seat] - max(
            previous[other] for other in range(4) if other != seat)
        margin_change = (own - best_other) - previous_margin
    return {
        "game_id": log["game_id"],
        "scores": scores,
        "turns": turns,
        "result": result,
        "margin_change": margin_change,
        "ranking": ranking,
        "own_rank": ranking.index(seat) + 1,
    }


def analyze_battle(log, seat):
    """Extract compact 4-player battle metrics without retaining raw frames."""
    if type(seat) is not int or not 0 <= seat < 4 or not isinstance(log, dict):
        raise ValueError("Invalid seat or log")
    agents = log.get("agents")
    if not isinstance(agents, list) or len(agents) != 4:
        raise ValueError("Expected a 4-player log")
    scores = _scores(log, seat)
    turns_played = moves = waits = 0
    for frame in log.get("frames") or []:
        if isinstance(frame, dict) and frame.get("agent") == seat:
            output = frame.get("stdout")
            if not isinstance(output, str) or not output.strip():
                raise ValueError("Missing player stdout")
            action, = responses(output.splitlines(), 1)
            turns_played += 1
            if action[0].startswith("MOVE"):
                moves += 1
            else:
                waits += 1
    best_other = max(scores[other] for other in range(4) if other != seat)
    own = scores[seat]
    ranking = _validate_ranking(log, scores)
    return {
        "turns": turns_played,
        "moves": moves,
        "waits": waits,
        "own_score": own,
        "best_opponent": best_other,
        "result": "won" if own > best_other else ("draw" if own == best_other else "lost"),
        "own_rank": ranking.index(seat) + 1,
        "scores": scores,
    }
