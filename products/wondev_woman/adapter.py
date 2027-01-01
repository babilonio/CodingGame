"""Factory bindings for Wondev Woman."""
import json
from pathlib import Path

from factory.replay import two_player_summary
from .contracts import LINES, check_action, parse_case, responses, split_input
from .scenarios import batches, examples, sequence, strategy_cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ID = "wondev-woman"
SOURCE = HERE / "bot.cpp"
REFERENCE = HERE / "reference.py"
CANDIDATE = ROOT / "build" / HERE.name / "bot"
RUNS = ROOT / "runs" / HERE.name
HISTORY = json.loads((HERE / "history.json").read_text())
FIRST_MS, TURN_MS = 1000, 50

MUTATIONS = [
    ("missing flush", "std::cout.flush();", "", "turn 0: Response deadline"),
    ("illegal syntax", "std::cout << best << '\\n';  // ACTION_LINE",
     "std::cout << \"JUMP\" << '\\n';  // ACTION_LINE", "turn 0: Invalid response"),
    ("score bonus", "value += 1000;  // SCORE_BONUS", "value -= 1000;  // SCORE_BONUS",
     "score-now: expected"),
    ("greedy compare", "if (value > best_score) {  // GREEDY_CMP",
     "if (value >= best_score) {  // GREEDY_CMP", "gold-open: expected"),
]
CANDIDATE_MUTATIONS = [
    ("missing flush", "std::cout << chosen << '\\n' << std::flush;",
     "std::cout << chosen << '\\n';", "turn 0: Response deadline"),
    ("illegal syntax", "std::cout << chosen << '\\n' << std::flush;",
     "std::cout << \"JUMP\" << '\\n' << std::flush;", "turn 0: Invalid response"),
]


def match_candidate_decision(label, expected, actual):
    """Keep the scoring move; allow a different build direction."""
    if label != "score-now" or expected is None:
        return True
    want = expected[0].split()
    got = actual[0].split()
    return len(want) >= 3 and len(got) >= 3 and got[:3] == want[:3]


def check_result(log, turns):
    if any(type(n) not in (int, float) or n < 0 for n in log["scores"]):
        raise ValueError("Invalid Wondev Woman scores")


def summarize(log, original):
    return two_player_summary(log, original, 400, responses, check_result)


def check_release_candidate(source, binary):
    from .candidate_checks import check_release_candidate as check
    return check(source, binary)


def analyze_battle(log, seat):
    if type(seat) is not int or seat not in (0, 1):
        raise ValueError("Invalid seat")
    turns = pushes = faults = 0
    for frame in log.get("frames", []):
        if frame.get("agent") == seat:
            if "error" in frame or not frame.get("stdout"):
                faults += 1
                continue
            action = frame["stdout"].splitlines()[0]
            turns += 1
            pushes += action.startswith("PUSH&BUILD")
    return dict(turns=turns, pushes=pushes, faults=faults)
