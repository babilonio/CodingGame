"""Offline paired evaluation for Wondev Woman experiments.

Freeze a plan (seeds, seats, source hashes) before any games. Each seed is
played from both seats. Direct series are head-to-head. Greedy series pair
candidate and baseline results on the same seed and seat.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import random
import subprocess

from factory.runner import digest, save_report

from ..arena.session import play

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "build" / "wondev_woman"
RUNS = ROOT / "runs" / "wondev_woman"
FLAGS = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic"]


def sha256_file(path):
    return digest(Path(path).read_bytes())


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


def wilson_interval(wins, n, z=1.96):
    if n <= 0:
        return None, None
    p = wins / n
    den = 1 + z * z / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return (centre - margin) / den, (centre + margin) / den


def bootstrap_mean(values, resamples=2000, rng_seed=0):
    if not values:
        return None, None, None
    rng = random.Random(rng_seed)
    n = len(values)
    mean = sum(values) / n
    samples = []
    for _ in range(resamples):
        total = 0.0
        for _i in range(n):
            total += values[rng.randrange(n)]
        samples.append(total / n)
    samples.sort()
    lo = samples[int(0.025 * (resamples - 1))]
    hi = samples[int(0.975 * (resamples - 1))]
    return mean, lo, hi


def play_series(candidate, opponent, seeds):
    games = []
    later, first = [], []
    faults = 0
    for seed in seeds:
        for seat in (0, 1):
            other = None if opponent is None else str(opponent)
            cmds = [str(candidate), other] if seat == 0 else [other, str(candidate)]
            result = play(seed, cmds, league="gold")
            mine, opp = result["scores"][seat], result["scores"][1 - seat]
            times = result["times"][seat]
            if times:
                first.append(times[0])
                later.extend(times[1:])
            faults += sum(result["faults"])
            games.append(dict(
                seed=seed, seat=seat, scores=result["scores"],
                points=outcome(mine, opp), faults=result["faults"],
                plies=result["plies"],
            ))
    later_sorted = sorted(later)
    wins = sum(g["points"] == 1.0 for g in games)
    losses = sum(g["points"] == 0.0 for g in games)
    draws = sum(g["points"] == 0.5 for g in games)
    return dict(
        games=games, wins=wins, losses=losses, draws=draws, faults=faults,
        n=len(games),
        first_max_ms=round(max(first), 3) if first else None,
        later_max_ms=round(max(later), 3) if later else None,
        later_p99_ms=round(later_sorted[max(0, int(0.99 * (len(later_sorted) - 1)))], 3) if later_sorted else None,
    )


def summarize_direct(series, rng_seed):
    points = [g["points"] for g in series["games"]]
    mean, lo, hi = bootstrap_mean(points, rng_seed=rng_seed)
    decisive = series["wins"] + series["losses"]
    wlo, whi = wilson_interval(series["wins"], decisive) if decisive else (None, None)
    return dict(
        wins=series["wins"], losses=series["losses"], draws=series["draws"],
        faults=series["faults"], n=series["n"],
        mean_points=mean, ci95=(lo, hi),
        win_rate_decisive=(series["wins"] / decisive) if decisive else None,
        wilson_decisive=(wlo, whi),
        first_max_ms=series["first_max_ms"],
        later_max_ms=series["later_max_ms"],
        later_p99_ms=series["later_p99_ms"],
        games=series["games"],
    )


def summarize_greedy_pair(candidate, baseline, rng_seed):
    by_key = {(g["seed"], g["seat"]): g for g in baseline["games"]}
    gains = []
    rows = []
    for game in candidate["games"]:
        base = by_key[(game["seed"], game["seat"])]
        gain = game["points"] - base["points"]
        gains.append(gain)
        rows.append(dict(seed=game["seed"], seat=game["seat"],
                         candidate=game["points"], baseline=base["points"], gain=gain))
    mean, lo, hi = bootstrap_mean(gains, rng_seed=rng_seed)
    return dict(
        n=len(gains), mean_gain=mean, ci95=(lo, hi),
        candidate=summarize_direct(candidate, rng_seed),
        baseline=summarize_direct(baseline, rng_seed + 1),
        pairs=rows,
    )


def clearly_better(direct, greedy_pair):
    """Promote only with zero faults, a greedy sweep or better, and H2H evidence."""
    if direct["faults"] or greedy_pair["candidate"]["faults"] or greedy_pair["baseline"]["faults"]:
        return False
    if (direct["later_max_ms"] or 0) >= 50 or (direct["first_max_ms"] or 0) >= 1000:
        return False
    if greedy_pair["candidate"]["losses"] > greedy_pair["baseline"]["losses"]:
        return False
    if direct["wins"] <= direct["losses"]:
        return False
    lo = direct["ci95"][0]
    return lo is not None and lo > 0.5


def run_plan(plan, sources, *, report_name):
    seeds = list(range(plan["seed_start"], plan["seed_end"] + 1))
    bins = {name: build(name, path) for name, path in sources.items()}
    cand = plan["candidate"]
    report = {
        "kind": "wondev-local-paired",
        "plan": plan,
        "plan_sha256": plan_digest(plan),
        "sources": {name: sha256_file(path) for name, path in sources.items()},
        "series": {},
    }
    for name, expected in plan["sha256"].items():
        actual = report["sources"][name]
        if actual != expected:
            raise RuntimeError(f"{name} digest {actual} != frozen {expected}")
    direct_base = play_series(bins[cand], bins[plan["baseline"]], seeds)
    direct_alt = play_series(bins[cand], bins[plan["alternate"]], seeds)
    greedy_c = play_series(bins[cand], None, seeds)
    greedy_b = play_series(bins[plan["baseline"]], None, seeds)
    report["series"]["h2h_baseline"] = summarize_direct(direct_base, plan["rng_seed"])
    report["series"]["h2h_alternate"] = summarize_direct(direct_alt, plan["rng_seed"] + 2)
    report["series"]["greedy_paired"] = summarize_greedy_pair(greedy_c, greedy_b, plan["rng_seed"] + 4)
    report["clearly_better_than_baseline"] = clearly_better(
        report["series"]["h2h_baseline"], report["series"]["greedy_paired"])
    RUNS.mkdir(parents=True, exist_ok=True)
    path = save_report(RUNS, report_name, report)
    printable = {k: v for k, v in report.items() if k != "series"}
    print(json.dumps(printable, indent=2))
    for key in ("h2h_baseline", "h2h_alternate"):
        row = report["series"][key]
        print(f"{key}: {row['wins']}W {row['losses']}L {row['draws']}D "
              f"mean={row['mean_points']:.3f} ci95={row['ci95']} faults={row['faults']} "
              f"first_max={row['first_max_ms']} later_max={row['later_max_ms']} later_p99={row['later_p99_ms']}")
    gp = report["series"]["greedy_paired"]
    print(f"greedy_paired: cand {gp['candidate']['wins']}W {gp['candidate']['losses']}L "
          f"{gp['candidate']['draws']}D vs base {gp['baseline']['wins']}W {gp['baseline']['losses']}L "
          f"{gp['baseline']['draws']}D gain={gp['mean_gain']} ci95={gp['ci95']}")
    print("Report", path)
    return report
