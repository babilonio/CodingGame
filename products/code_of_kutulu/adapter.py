"""Factory bindings for Wood 3 Code of Kutulu."""
import json
from pathlib import Path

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


def summarize(log, original):
    raise NotImplementedError(
        "Zero-history live parity: adapter.summarize awaits the reviewed optionless discovery game."
    )


def analyze_battle(log, seat):
    raise NotImplementedError(
        "Zero-history live parity: analyze_battle awaits observed live replay framing."
    )
