"""Deterministic-leaning Gold pool evaluation for Wondev Woman candidates.

C++ candidates that honour WW_EVAL_NODES search to a fixed node budget.
Older frozen bots ignore that variable and stay time-bounded. Python pool
members are deterministic. Each seed is played from both seats.
"""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess
from time import perf_counter

from factory.arena import strict_bot_session
from factory.interactive import InteractionError
from factory.runner import digest, save_report

from ..arena.boss_proxy import choose as boss_choose
from ..arena.greedy import choose as greedy_choose
from ..arena.referee import Game
from ..contracts import check_action

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "build" / "wondev_woman"
RUNS = ROOT / "runs" / "wondev_woman"
FLAGS = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic"]
ERRORS = (InteractionError, OSError, ValueError)
EVAL_NODES = "8000"


def plan_digest(plan):
    payload = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def freeze_plan(path, plan):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        existing = json.loads(path.read_text())
        if existing != plan:
            raise RuntimeError(f"refusing to overwrite frozen plan {path}")
        return plan_digest(existing)
    path.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    return plan_digest(plan)


def build(name, source):
    BUILD.mkdir(parents=True, exist_ok=True)
    binary = BUILD / name
    subprocess.run([*FLAGS, str(source), "-o", str(binary)], check=True)
    return binary


def outcome(mine, opp):
    if mine > opp:
        return 1.0
    if mine < opp:
        return 0.0
    return 0.5


def bootstrap_mean(values, resamples=2000, rng_seed=0):
    if not values:
        return None, None, None
    rng = random.Random(rng_seed)
    n = len(values)
    mean = sum(values) / n
    samples = []
    for _ in range(resamples):
        samples.append(sum(values[rng.randrange(n)] for _i in range(n)) / n)
    samples.sort()
    return mean, samples[int(0.025 * (resamples - 1))], samples[int(0.975 * (resamples - 1))]


def _python_action(kind, game, seat):
    grid, coords, legal = game.parse_view(seat)
    mine = coords[:game.units_per_player]
    enemy = coords[game.units_per_player:]
    if kind == "greedy":
        return greedy_choose(grid, mine, legal)
    if kind == "boss":
        return boss_choose(grid, mine, enemy, legal)
    raise ValueError(kind)


def play_pool(seed, candidate, opponent, *, eval_nodes=None):
    if eval_nodes is None:
        eval_nodes = EVAL_NODES
    game = Game(seed, "gold")
    started = [False, False]
    turns = [0, 0]
    times = [[], []]
    faults = [0, 0]
    env_backup = os.environ.get("WW_EVAL_NODES")
    if eval_nodes:
        os.environ["WW_EVAL_NODES"] = str(eval_nodes)
    try:
        with ExitStack() as stack:
            bots = [None, None]

            def launch(seat, spec):
                if spec in ("greedy", "boss") or bots[seat] is not None:
                    return
                if not isinstance(spec, (str, Path)):
                    return
                geometry = game.init_text()

                def validator(lines, request, geometry=geometry):
                    turn = request[len(geometry):] if request.startswith(geometry) else request
                    return check_action(lines, turn, geometry)

                bots[seat] = stack.enter_context(strict_bot_session(
                    [str(spec)], expected_lines=1, validator=validator,
                    first_turn_ms=1000, turn_ms=50,
                ))

            specs = [candidate, opponent]
            try:
                while not game.done:
                    seat = game.to_move
                    spec = specs[seat]
                    launch(seat, spec)
                    request = game.request(seat, first=not started[seat])
                    started[seat] = True
                    t0 = perf_counter()
                    if spec in ("greedy", "boss"):
                        action = _python_action(spec, game, seat)
                    else:
                        decide, _ = bots[seat]
                        lines = decide(turns[seat], request)
                        turns[seat] += 1
                        action = lines[0]
                    times[seat].append((perf_counter() - t0) * 1000)
                    game.apply(seat, action)
            except ERRORS:
                faults[game.to_move] = 1
                game.done = True
    finally:
        if env_backup is None:
            os.environ.pop("WW_EVAL_NODES", None)
        else:
            os.environ["WW_EVAL_NODES"] = env_backup
    scores = game.result_scores()
    if faults[0] and not faults[1]:
        scores = [0, max(1, scores[1])]
    elif faults[1] and not faults[0]:
        scores = [max(1, scores[0]), 0]
    return dict(seed=seed, scores=scores, faults=faults, times=times, plies=game.ply)


def series(candidate, opponent, seeds, eval_nodes=None):
    games = []
    later, first = [], []
    faults = 0
    for seed in seeds:
        for seat in (0, 1):
            specs = [candidate, opponent] if seat == 0 else [opponent, candidate]
            result = play_pool(seed, specs[0], specs[1], eval_nodes=eval_nodes)
            mine, opp = result["scores"][seat], result["scores"][1 - seat]
            times = result["times"][seat]
            if times:
                first.append(times[0])
                later.extend(times[1:])
            faults += sum(result["faults"])
            games.append(dict(seed=seed, seat=seat, scores=result["scores"],
                              points=outcome(mine, opp), faults=result["faults"],
                              plies=result["plies"]))
    later_sorted = sorted(later)
    wins = sum(g["points"] == 1.0 for g in games)
    losses = sum(g["points"] == 0.0 for g in games)
    draws = sum(g["points"] == 0.5 for g in games)
    points = [g["points"] for g in games]
    mean, lo, hi = bootstrap_mean(points)
    return dict(
        wins=wins, losses=losses, draws=draws, faults=faults, n=len(games),
        mean_points=mean, ci95=(lo, hi),
        first_max_ms=round(max(first), 3) if first else None,
        later_max_ms=round(max(later), 3) if later else None,
        later_p99_ms=round(later_sorted[max(0, int(0.99 * (len(later_sorted) - 1)))], 3) if later_sorted else None,
        games=games,
    )


def clearly_better(row):
    return (
        row["faults"] == 0
        and row["wins"] > row["losses"]
        and row["ci95"][0] is not None
        and row["ci95"][0] > 0.5
        and (row["later_max_ms"] or 0) < 50
        and (row["first_max_ms"] or 0) < 1000
    )
