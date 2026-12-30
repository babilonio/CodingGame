"""Factory bindings for Coders of the Caribbean."""
import json
import re
from pathlib import Path

from factory.replay import two_player_summary, is_candidate_fault
from .contracts import check_action, expected_lines, parse_case, responses, split_input
from .scenarios import batches, examples, sequence, strategy_cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ID = "coders-of-the-caribbean"
SOURCE = HERE / "bot.cpp"
REFERENCE = HERE / "reference.py"
CANDIDATE = ROOT / "build" / HERE.name / "bot"
RUNS = ROOT / "runs" / HERE.name
HISTORY = json.loads((HERE / "history.json").read_text())
FIRST_MS, TURN_MS = 1000, 50

MUTATIONS = [
    ("missing flush", "std::cout.flush();", "", "turn 0: Response deadline"),
    ("illegal syntax", '"FASTER"', '"BAD"', "turn 0: Invalid response"),
    ("extra order", "std::cout.flush();", 'std::cout << "WAIT\\n" << std::flush;',
     "turn 0: Program sent extra output"),
    ("missed barrel", "best == 2", "best < 2", "bow: expected"),
]


def check_result(log, turns):
    if any(n != int(n) or n > 300 for n in log["scores"]):
        raise ValueError("Invalid terminal rum")
    if any(f.get("referee") for f in log["frames"]):
        raise ValueError("Referee reported an agent failure")
    for seat in range(2):
        previous = 3
        for frame in log["frames"][seat + 1::2]:
            count = len(frame["stdout"].splitlines())
            if not 1 <= count <= previous:
                raise ValueError("Fleet grew during play")
            previous = count


def summarize(log, original):
    # The service accepts out-of-map FIRE coordinates as no-ops. The active
    # historical baseline emits these, while our offline contract rejects them.
    def accepted(lines, count):
        for line in lines:
            if not re.fullmatch(r"(WAIT|MINE|PORT|STARBOARD|FASTER|SLOWER|(MOVE|FIRE) -?[0-9]{1,8} -?[0-9]{1,8})", line):
                raise ValueError("Invalid live command")

    return two_player_summary(log, original, 200, accepted, check_result)


def analyze_battle(log, seat):
    if type(seat) is not int or seat not in (0, 1) or not isinstance(log["frames"], list):
        raise ValueError("Invalid battle")
    # Old bots may add messages or issue ignored shots. Count attempts, not hits.
    turns = [f.get("stdout", "").splitlines() for f in log["frames"] if f.get("agent") == seat]
    actions = [line.split()[0].upper() for lines in turns for line in lines if line.strip()]
    return dict(turns=len(turns), ship_turns=len(actions), fire_orders=actions.count("FIRE"),
                mine_orders=actions.count("MINE"), autopilot_orders=actions.count("MOVE"),
                fault=int(is_candidate_fault(log, seat) or any(
                    f.get("referee") and f.get("agent") == seat for f in log["frames"])), initial_ships=len(turns[0]) if turns else 0)
