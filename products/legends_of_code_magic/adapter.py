"""Wood 3 product bindings."""
import json
from pathlib import Path

from factory.replay import verify_identity
from .arena.replay_parity import compare, exchanges
from .contracts import LINES, check_action, parse_case, responses, split_input
from .scenarios import batches, examples, sequence, strategy_cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ID = "legends-of-code-magic"
SOURCE = HERE / "bot.cpp"
REFERENCE = HERE / "reference.py"
CANDIDATE = ROOT / "build" / HERE.name / "bot"
RUNS = ROOT / "runs" / HERE.name
HISTORY = json.loads((HERE / "history.json").read_text())
FIRST_MS, TURN_MS = 1000, 100

MUTATIONS = [
    ("draft index", 'std::to_string(best)', 'std::to_string(best + 3)', "Invalid response"),
    ("mana boundary", "c.cost <= mana", "c.cost < mana", "exact-mana: expected"),
    ("face target", "int target = -1", "int target = 0", "Invalid response arguments"),
    ("trade direction", "e.attack < c.defense", "e.attack > c.defense", "free-trade: expected"),
]


def analyze_battle(log, seat):
    outputs = [f["stdout"] for f in exchanges(log) if f["agent"] == seat]
    return dict(turns=len(outputs), summons=sum(s.count("SUMMON") for s in outputs),
                attacks=sum(s.count("ATTACK") for s in outputs))


def summarize(log, original):
    verify_identity(log, original)
    seat = original["seat"]
    scores = log["scores"]
    result = compare(log, seat, traced=False)
    for frame in exchanges(log):
        if frame["agent"] == seat:
            responses(frame["stdout"].splitlines(), 1)
    return dict(game_id=log["game_id"], scores=scores, turns=result["turns"],
                result="won" if scores[seat] else "lost")
