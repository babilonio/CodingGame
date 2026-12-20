"""Code Royale bindings for the shared validation pipeline."""
import json
from pathlib import Path
import re

from factory.replay import two_player_summary
from .contracts import strategy_cases, training_sequence as sequence, validate_turn
from .scenarios import MAP, examples, probes

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
ID = "code-royale"
REFERENCE = ROOT / "legacy/code_royale.py"
SOURCE = HERE / "bot.cpp"
CANDIDATE = ROOT / "build/code_royale/bot"
RUNS = ROOT / "runs/code_royale"
HISTORY = json.loads((HERE / "history.json").read_text())
LINES, FIRST_MS, TURN_MS = 2, 1000, 50


def batches(count, seed):
    yield MAP, list(probes(count, seed))


def split_input(data):
    rows = data.splitlines(keepends=True)
    end = 1 + int(rows[0])
    return "".join(rows[:end]), "".join(rows[end:])


def responses(output, count):
    if len(output) != count * 2:
        raise ValueError(f"Expected {count * 2} output lines, received {len(output)}")
    result = []
    for i, (action, train) in enumerate(zip(output[::2], output[1::2])):
        if not re.fullmatch(r"WAIT|MOVE -?[0-9]+ -?[0-9]+|BUILD [0-9]+ (?:MINE|TOWER|BARRACKS-(?:KNIGHT|GIANT|ARCHER))", action):
            raise ValueError(f"Invalid queen action at index {i}: {action!r}")
        if not re.fullmatch(r"TRAIN(?: [0-9]+)*", train):
            raise ValueError(f"Invalid training command at index {i}: {train!r}")
        result.append((action, train))
    return result


def check_action(lines, turn, geometry):
    site_count = int(geometry.splitlines()[0])
    action, train = responses(lines, 1)[0]
    rows = turn.splitlines()
    gold = int(rows[0].split()[0])
    sites = (tuple(map(int, row.split())) for row in rows[1:1 + site_count])
    validate_turn(sites, gold, action, train)
    return action, train


def parse_case(case):
    data = case["input"]
    rows = [tuple(map(int, row.split())) for row in data.splitlines()]
    size, = rows[0]
    geometry = rows[1:size + 1]
    gold, touched = rows[size + 1]
    sites = rows[size + 2:2 * size + 2]
    count, = rows[2 * size + 2]
    units = rows[2 * size + 3:]
    site_ids = {row[0] for row in geometry}
    if (size < 1 or len(site_ids) != size or any(len(row) != 4 for row in geometry)
            or gold < 0 or (touched != -1 and touched not in site_ids)
            or any(len(row) != 7 for row in sites) or {row[0] for row in sites} != site_ids
            or len(units) != count or any(len(row) != 5 for row in units)
            or sorted(row[2] for row in units if row[3] == -1) != [0, 1]):
        raise ValueError("Invalid turn")
    if not isinstance(case["expected"], list):
        raise ValueError("Expected a pair of commands")
    expected, = responses(case["expected"], 1)
    validate_turn(sites, gold, *expected)
    return data.rstrip("\r\n") + "\n", expected


def check_result(log, turns):
    scores = log["scores"]
    if max(scores) > 100 or (turns < 250 and min(scores) > 0):
        raise ValueError("Replay has invalid scores or ends before a terminal result")


def summarize(log, original):
    return two_player_summary(log, original, 250, responses, check_result)


def analyze_battle(log, seat):
    """Extract compact per-battle Code Royale action metrics without retaining raw frames."""
    if seat not in (0, 1) or not isinstance(log.get("frames"), list):
        raise ValueError("Invalid log or seat for battle analysis")
    scores = log["scores"]
    own_score, enemy_score = float(scores[seat]), float(scores[1 - seat])
    moves = max_move_streak = streak = towers = mines = barracks = trains = turns = 0
    for frame in log["frames"]:
        if frame.get("agent") != seat:
            continue
        turns += 1
        lines = (frame.get("stdout") or "").splitlines()
        if not lines:
            streak = 0
            continue
        action = lines[0].strip()
        train = lines[1].strip() if len(lines) > 1 else "TRAIN"
        if action.startswith("MOVE"):
            moves += 1
            streak += 1
            if streak > max_move_streak:
                max_move_streak = streak
        else:
            streak = 0
            if action.endswith(" TOWER"):
                towers += 1
            elif action.endswith(" MINE"):
                mines += 1
            elif "BARRACKS-" in action:
                barracks += 1
        if train != "TRAIN" and train.startswith("TRAIN "):
            trains += 1
    if own_score < 0 and enemy_score < 0:
        ending = "mutual fault"
    elif own_score < 0:
        ending = "own fault"
    elif enemy_score < 0:
        ending = "opponent fault"
    elif own_score == 0 and enemy_score == 0:
        ending = "mutual destruction"
    elif enemy_score == 0 and own_score > 0:
        ending = "enemy queen destroyed"
    elif own_score == 0 and enemy_score > 0:
        ending = "queen destroyed"
    else:
        ending = "HP at turn limit"
    return {
        "early_death": bool(own_score == 0 and enemy_score > 0 and turns <= 100),
        "moves": moves,
        "max_move_streak": max_move_streak,
        "towers": towers,
        "mines": mines,
        "barracks": barracks,
        "trains": trains,
        "ending": ending,
    }


def analyze_csv_row(row):
    """Extract compact metrics from one historical Code Royale CSV row."""
    result = row["result"].strip()
    own_score = float(row["own_score"])
    turns = int(row["own_turns"])
    ending = (row.get("ending") or "").strip()
    metrics = {"early_death": bool(result == "loss" and own_score == 0 and turns <= 100)}
    if ending:
        metrics["ending"] = ending
    return metrics


# Require a specific failure so a broken build or unrelated crash cannot count.
MUTATIONS = [
    ("missing flush", "<< endl;", r"<< '\n';", "turn 0: Response deadline"),
    ("knight cost", "KnightCost = 80", "KnightCost = 81", "danger-419: expected"),
    ("danger boundary", "queen) < 420", "queen) <= 420", "danger-420: expected"),
    ("stale later turns", "cout << queenAction", r"""
        static int turns = 0;
        if (++turns > 1) { cout << "WAIT\nTRAIN" << endl; continue; }
        cout << queenAction""", "sequence: expected"),
]
