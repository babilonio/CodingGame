"""Factory bindings for Gold Mad Pod Racing."""
import json
from pathlib import Path

from factory.replay import two_player_summary
from .contracts import LINES, check_action, parse_case, responses, split_input
from .scenarios import batches, examples, sequence, strategy_cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ID = "mad-pod-racing"
SOURCE = HERE / "bot.cpp"
REFERENCE = ROOT / "products/mad_pod_racing/reference.py"
CANDIDATE = ROOT / "build" / HERE.name / "bot"
RUNS = ROOT / "runs" / HERE.name
HISTORY = json.loads((HERE / "history.json").read_text())
FIRST_MS, TURN_MS = 1000, 75

MUTATIONS = [
    ("second pod omitted", "i < 2;", "i < 1;", "turn 0: Response deadline"),
    ("thrust overflow", "? 100 : 0", "? 101 : 0", "turn 0: Invalid response range"),
    ("boost distance", ">= 64000000", "> 64000000", "launch: expected"),
    ("reversed drift", "cx[cp] - 3*vx", "cx[cp] + 3*vx", "sequence: expected"),
]


def check_result(log, turns):
    if any(n < 0 for n in log["scores"]):
        raise ValueError("Invalid race result")


def summarize(log, original):
    return two_player_summary(log, original, 5000, responses, check_result)


def analyze_battle(log, seat):
    if type(seat) is not int or seat not in (0, 1):
        raise ValueError("Invalid seat")
    turns = boosts = shields = faults = 0
    for frame in log["frames"]:
        if frame.get("agent") == seat:
            if "error" in frame or not frame.get("stdout"):
                faults += 1
                continue
            actions = frame["stdout"].splitlines()
            turns += 1
            boosts += sum(line.split()[2:3] == ["BOOST"] for line in actions)
            shields += sum(line.split()[2:3] == ["SHIELD"] for line in actions)
    return dict(turns=turns, boosts=boosts, shields=shields, faults=faults)
