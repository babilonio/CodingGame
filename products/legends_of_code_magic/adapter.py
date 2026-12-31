"""Single-lane product bindings."""
import json
from pathlib import Path

from factory.replay import verify_identity
from .arena.replay_parity import exchanges
from .arena_v2.replay import baseline_operation, reconstruct
from .contracts import LINES, check_action, parse_case, responses, split_input
from .arena_v2.scenarios import batches
from .scenarios import examples, sequence, strategy_cases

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
    trace = []
    result = reconstruct(log, seat, trace=trace)
    if not baseline_operation(RUNS/"tickets.sqlite3", original, log["game_id"]):
        if result["warnings"]:
            raise ValueError("Illegal candidate action")
        for frame, action in trace[seat::2]:
            check_action([action], frame, "")
    return dict(game_id=log["game_id"], scores=scores, turns=result["turns"],
                result="won" if scores[seat] > scores[1-seat] else "lost")
