"""Troll Farm Silver bindings for the shared validation pipeline."""
import json
from pathlib import Path

from factory.replay import two_player_summary
from .contracts import check_action, parse_case, responses, split_input
from .scenarios import batches, examples, sequence, strategy_cases

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
ID = "spring-challenge-2026-troll-farm"
REFERENCE = ROOT / "legacy/troll_farm.py"
SOURCE = HERE / "bot.cpp"
CANDIDATE = ROOT / "build/troll_farm/bot"
RUNS = ROOT / "runs/troll_farm"
HISTORY = json.loads((HERE / "history.json").read_text())
LINES, FIRST_MS, TURN_MS = 1, 1000, 50

MUTATIONS = [
    ("missing flush", "<< endl;", r"<< '\n';", "turn 0: Response deadline"),
    ("ignore capacity", "tree.fruits && t.room() && t.harvest && (!t.load() || topOff)",
     "tree.fruits && t.harvest && (!t.room() || !t.load() || topOff)", "HARVEST precondition"),
    ("free training", "workers + attribute * attribute", "attribute * attribute",
     "TRAIN exceeds available stock"),
    ("forget seed", "++turn;", "plans.clear(); ++turn;", "sequence: expected"),
]


def check_result(log, turns):
    # Games can end early even with both scores positive. Ranking lists the winner first.
    a, b = log["scores"]
    rank = log["ranking"]
    if (int(a) != a or int(b) != b or sorted(rank) != [0, 1] or
            any(type(n) is not int for n in rank) or (a != b and rank[0] != int(b > a))):
        raise ValueError("Invalid final ranking or scores")


def summarize(log, original):
    return two_player_summary(log, original, 300, responses, check_result)


def analyze_battle(log, seat):
    """Extract compact Troll Farm traffic and transfer metrics without retaining raw frames."""
    from .experiments.traffic import traffic

    counts = traffic(log, seat)
    return {
        "blocked": counts["blocked"],
        "longest_blocked": counts["longest"],
        "drops": counts["drops"],
        "items": counts["items"],
        "harvested": counts["harvested"],
        "planted": counts["planted"],
        "trained": counts["trained"],
        "other_failures": counts["other_failures"],
    }
