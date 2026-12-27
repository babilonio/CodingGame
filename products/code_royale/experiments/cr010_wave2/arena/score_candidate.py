#!/usr/bin/env python3
"""CR-010 Wave 2 Two-Axis Non-Compensatory Gate Scorer.

Offline only. Compiles ``two_axis_arena.cpp`` against a candidate header
(``-DCANDIDATE_HEADER=...``), evaluates the two-axis dev-seed matrix, and emits
a JSON scorecard plus Markdown summary with explicit ANDed PASS/HOLD gates.

Single candidate:
    python3 products/code_royale/experiments/cr010_wave2/arena/score_candidate.py \
        --candidate products/code_royale/experiments/cr007/candidate.cpp \
        --label cr007 --out build/cr010_wave2/arena/score_cr007.json \
        --markdown build/cr010_wave2/arena/score_cr007.md

Control audit (CR-005, CR-006, CR-007, CR-008, CR-009):
    python3 products/code_royale/experiments/cr010_wave2/arena/score_candidate.py \
        --audit --out products/code_royale/experiments/cr010_wave2/arena/control_audit.json
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
ARENA_SOURCE = HERE / "two_axis_arena.cpp"
EMPRESS_SOURCE = HERE / "empress_v2.hpp"
DEFAULT_SEEDS = ROOT / "products/code_royale/experiments/cr009/dev.seeds"
BASELINE_SOURCE = ROOT / "products/code_royale/releases/42109365.cpp"
BUILD = ROOT / "build/cr010_wave2/arena"

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]

PANEL = ["empress", "rampart", "grow", "wall", "blitz", "empress_v2"]
EMPRESS_PROXIES = ["empress", "empress_v2"]
AXIS2_REFS = ["cr005", "cr007", "cr008", "cr009"]
PROFILES = ["gold", "converged"]
SEATS = [0, 1]

CONTROLS = [
    ("cr005", "products/code_royale/releases/42109365.cpp"),
    ("cr006", "products/code_royale/experiments/cr006/candidate.cpp"),
    ("cr007", "products/code_royale/experiments/cr007/candidate.cpp"),
    ("cr008", "products/code_royale/experiments/cr008/candidate.cpp"),
    ("cr009", "products/code_royale/experiments/cr009/candidate.cpp"),
]

GATE_SPEC = {
    "policy": "non-compensatory: every gate is ANDed",
    "axis1_overall_gain": {
        "metric": "Axis 1 paired score gain vs CR-005 under liveGold and converged",
        "min_gain_pp": 0.0,
        "ci95_lower_gt_pp": 0.0,
        "profiles": PROFILES,
    },
    "axis2_head_to_head": {
        "metric": "Axis 2 direct matches vs CR-005 (>50%) and CR-007 non-regression vs CR-005",
        "vs_cr005_min_score": 0.5,
        "vs_cr007_min_ratio_of_cr005": 1.0,
    },
    "anti_cr007_enemy_hp": {
        "metric": "mean enemy terminal HP delta vs CR-005 <= 0.0",
        "axis1_gold_overall_max": 0.0,
        "axis1_converged_overall_max": 0.0,
        "axis1_gold_proxies_max": 0.0,
        "axis1_converged_proxies_max": 0.0,
        "axis2_overall_max": 0.0,
        "empress_proxies": EMPRESS_PROXIES,
    },
    "anti_cr008_late_training": {
        "metric": "T181+ Knight training rate retention on paired games both reaching T181",
        "overall_min_ratio": 0.95,
        "empress_proxies_min_ratio": 0.90,
        "empress_v2_min_ratio": 0.90,
        "profiles": PROFILES,
    },
    "worst_subgroup_floor": {
        "metric": "minimum paired axis 1 score gain across seats, HP bands, opponents, proxies",
        "min_gain_pp": -2.0,
        "profiles": PROFILES,
    },
    "runtime_hygiene": {
        "metric": "zero warnings and zero faults across candidate and baseline rows",
        "max_faults": 0,
        "max_warnings": 0,
    },
}


def rnd(value, digits=6):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return round(value, digits)
    return value


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hp_for_seed(seed):
    return 25 + 5 * ((((seed ^ 0x5DEECE66D) * 0x5DEECE66D + 11) % (1 << 48)) >> 44)


def load_seeds(path: Path):
    seeds = [int(token) for token in path.read_text().split()]
    if not seeds:
        raise ValueError(f"empty seeds file: {display_path(path)}")
    return seeds


def build_jobs(seeds):
    jobs = []
    for profile in PROFILES:
        for opponent in PANEL:
            for seed in seeds:
                for seat in SEATS:
                    jobs.append(f"1 {seed} {seat} {opponent} {profile}\n")
    for ref in AXIS2_REFS:
        for seed in seeds:
            for seat in SEATS:
                jobs.append(f"2 {seed} {seat} {ref} gold\n")
    return jobs


def expected_keys(seeds):
    keys = set()
    for profile in PROFILES:
        for opponent in PANEL:
            for seed in seeds:
                for seat in SEATS:
                    keys.add((seed, seat, 1, opponent, profile))
    for ref in AXIS2_REFS:
        for seed in seeds:
            for seat in SEATS:
                keys.add((seed, seat, 2, ref, "gold"))
    return keys


def compile_arena(candidate: Path, tag: str) -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    digest.update(ARENA_SOURCE.read_bytes())
    digest.update(EMPRESS_SOURCE.read_bytes())
    digest.update(candidate.read_bytes())
    key = digest.hexdigest()[:16]
    binary = BUILD / f"arena_{tag}_{key}"
    if binary.is_file():
        return binary
    cmd = [
        *CXX,
        f'-DCANDIDATE_HEADER="{candidate.resolve()}"',
        str(ARENA_SOURCE),
        "-o",
        str(binary),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    return binary


def parse_rows(text: str):
    rows = []
    reader = csv.DictReader(io.StringIO(text))
    fields = reader.fieldnames or []
    if "seed" not in fields:
        raise ValueError("arena output missing CSV header")
    int_fields = {
        "seed", "seat", "axis", "turns", "own_hp", "enemy_hp", "early", "late",
        "late_k", "late_requests", "knights", "giants", "archers", "orders",
        "batches", "gold", "hits", "warnings", "faults",
    }
    for raw in reader:
        if not raw or not raw.get("seed"):
            continue
        row = {}
        for key, val in raw.items():
            if key in int_fields:
                row[key] = int(val)
            elif key == "score":
                row[key] = float(val)
            else:
                row[key] = val
        rows.append(row)
    return rows


def run_chunk(binary: Path, chunk):
    proc = subprocess.run(
        [str(binary)],
        input="".join(chunk),
        text=True,
        capture_output=True,
        check=True,
    )
    return parse_rows(proc.stdout)


def run_matrix(binary: Path, seeds, workers: int):
    jobs = build_jobs(seeds)
    chunk_size = 24
    chunks = [jobs[i:i + chunk_size] for i in range(0, len(jobs), chunk_size)]
    rows = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for part in pool.map(lambda c: run_chunk(binary, c), chunks):
            rows.extend(part)
    by_key = {}
    for row in rows:
        key = (row["seed"], row["seat"], row["axis"], row["opponent"], row["profile"])
        if key in by_key:
            raise ValueError(f"duplicate arena row: {key}")
        by_key[key] = row
    want = expected_keys(seeds)
    if set(by_key) != want:
        missing = len(want - set(by_key))
        extra = len(set(by_key) - want)
        raise ValueError(f"incomplete arena matrix: missing={missing} extra={extra}")
    return [by_key[k] for k in sorted(by_key)]


def rows_to_csv(rows) -> str:
    fields = [
        "seed", "seat", "axis", "opponent", "profile", "turns", "own_hp",
        "enemy_hp", "score", "early", "late", "late_k", "late_requests",
        "knights", "giants", "archers", "orders", "batches", "gold", "hits",
        "warnings", "faults",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def load_or_run_baseline(seeds, workers: int, refresh: bool):
    seed_text = " ".join(str(seed) for seed in seeds)
    digest = hashlib.sha256()
    digest.update(ARENA_SOURCE.read_bytes())
    digest.update(EMPRESS_SOURCE.read_bytes())
    digest.update(BASELINE_SOURCE.read_bytes())
    digest.update(seed_text.encode())
    cache = BUILD / f"baseline_rows_{digest.hexdigest()[:16]}.csv"
    if cache.is_file() and not refresh:
        return parse_rows(cache.read_text()), cache
    binary = compile_arena(BASELINE_SOURCE, "baseline")
    rows = run_matrix(binary, seeds, workers)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(rows_to_csv(rows))
    return rows, cache


def select_rows(rows, axis, profile, opponent=None):
    out = [
        r for r in rows
        if r["axis"] == axis and r["profile"] == profile and
        (opponent is None or r["opponent"] == opponent)
    ]
    return out


def late_k_metrics(cand_rows, base_rows):
    base_map = {row_key(r): r for r in base_rows}
    common = []
    for row in cand_rows:
        base = base_map.get(row_key(row))
        if base is not None and base["turns"] > 180 and row["turns"] > 180:
            common.append((row, base))
    exp_c = sum(row["turns"] - 180 for row, _ in common)
    exp_b = sum(base["turns"] - 180 for _, base in common)
    late_c = sum(row["late_k"] for row, _ in common)
    late_b = sum(base["late_k"] for _, base in common)
    rate_c = late_c / exp_c if exp_c > 0 else None
    rate_b = late_b / exp_b if exp_b > 0 else None
    ratio = rate_c / rate_b if rate_c is not None and rate_b not in (None, 0) else None
    req_c = sum(row["late_requests"] for row, _ in common)
    req_b = sum(base["late_requests"] for _, base in common)
    return {
        "n_pairs": len(common),
        "exposure_candidate": exp_c,
        "exposure_baseline": exp_b,
        "late_k_candidate": late_c,
        "late_k_baseline": late_b,
        "late_k_rate_candidate": rnd(rate_c),
        "late_k_rate_baseline": rnd(rate_b),
        "late_k_ratio": rnd(ratio),
        "late_requests_candidate": req_c,
        "late_requests_baseline": req_b,
        "late_requests_ratio": rnd(req_c / req_b if req_b > 0 else None),
    }


def group_stats(rows):
    n = len(rows)
    if not n:
        return {
            "n": 0, "score": 0.0, "own_hp": 0.0, "enemy_hp": 0.0,
            "early_deaths": 0, "late_deaths": 0, "knights": 0.0, "giants": 0.0,
            "archers": 0.0, "orders": 0.0, "batches": 0.0, "gold": 0.0,
            "hits": 0.0, "late_k": 0.0, "late_requests": 0.0,
            "warnings": 0, "faults": 0, "wdl": [0, 0, 0],
        }
    scores = [r["score"] for r in rows]
    return {
        "n": n,
        "score": rnd(mean(scores)),
        "own_hp": rnd(mean(r["own_hp"] for r in rows)),
        "enemy_hp": rnd(mean(r["enemy_hp"] for r in rows)),
        "early_deaths": sum(r["early"] for r in rows),
        "late_deaths": sum(r["late"] for r in rows),
        "knights": rnd(mean(r["knights"] for r in rows)),
        "giants": rnd(mean(r["giants"] for r in rows)),
        "archers": rnd(mean(r["archers"] for r in rows)),
        "orders": rnd(mean(r["orders"] for r in rows)),
        "batches": rnd(mean(r["batches"] for r in rows)),
        "gold": rnd(mean(r["gold"] for r in rows)),
        "hits": rnd(mean(r["hits"] for r in rows)),
        "late_k": rnd(mean(r["late_k"] for r in rows)),
        "late_requests": rnd(mean(r["late_requests"] for r in rows)),
        "warnings": sum(r["warnings"] for r in rows),
        "faults": sum(r["faults"] for r in rows),
        "wdl": [
            sum(1 for s in scores if s == 1.0),
            sum(1 for s in scores if s == 0.5),
            sum(1 for s in scores if s == 0.0),
        ],
    }


def row_key(row):
    return (row["seed"], row["seat"], row["axis"], row["opponent"], row["profile"])


def summarize_scope(cand_rows, base_rows):
    if not cand_rows or not base_rows:
        return {"n": 0, "score": 0.0, "baseline_score": 0.0, "gain_pp": 0.0,
                "enemy_hp_delta": 0.0, "own_hp_delta": 0.0,
                "late_training": late_k_metrics([], [])}
    base_map = {row_key(r): r for r in base_rows}
    pairs = [(r, base_map[row_key(r)]) for r in cand_rows if row_key(r) in base_map]
    diffs = [c["score"] - b["score"] for c, b in pairs]
    enemy_diffs = [c["enemy_hp"] - b["enemy_hp"] for c, b in pairs]
    own_diffs = [c["own_hp"] - b["own_hp"] for c, b in pairs]
    cand_stats = group_stats(cand_rows)
    base_stats = group_stats(base_rows)
    cand_map = {row_key(r): r for r in cand_rows}
    base_wins = [r for r in base_rows if r["score"] == 1.0]
    kept = sum(
        1 for base in base_wins
        if row_key(base) in cand_map and cand_map[row_key(base)]["score"] == 1.0
    )
    retention = kept / len(base_wins) if base_wins else None

    def production_ratio(field):
        base_value = base_stats[field]
        return rnd(cand_stats[field] / base_value if base_value else None)

    return {
        "n": cand_stats["n"],
        "score": cand_stats["score"],
        "baseline_score": base_stats["score"],
        "gain_pp": rnd(mean(diffs) * 100 if diffs else 0.0),
        "own_hp": cand_stats["own_hp"],
        "baseline_own_hp": base_stats["own_hp"],
        "own_hp_delta": rnd(mean(own_diffs) if own_diffs else 0.0),
        "enemy_hp": cand_stats["enemy_hp"],
        "baseline_enemy_hp": base_stats["enemy_hp"],
        "enemy_hp_delta": rnd(mean(enemy_diffs) if enemy_diffs else 0.0),
        "early_deaths": cand_stats["early_deaths"],
        "baseline_early_deaths": base_stats["early_deaths"],
        "late_deaths": cand_stats["late_deaths"],
        "baseline_late_deaths": base_stats["late_deaths"],
        "knights": cand_stats["knights"],
        "giants": cand_stats["giants"],
        "archers": cand_stats["archers"],
        "orders": cand_stats["orders"],
        "batches": cand_stats["batches"],
        "gold": cand_stats["gold"],
        "hits": cand_stats["hits"],
        "late_k": cand_stats["late_k"],
        "late_requests": cand_stats["late_requests"],
        "warnings": cand_stats["warnings"],
        "faults": cand_stats["faults"],
        "wdl": cand_stats["wdl"],
        "baseline_wdl": base_stats["wdl"],
        "win_retention": rnd(retention),
        "production_ratios": {
            "knights": production_ratio("knights"),
            "batches": production_ratio("batches"),
            "gold": production_ratio("gold"),
            "hits": production_ratio("hits"),
        },
        "late_training": late_k_metrics(cand_rows, base_rows),
    }


def bootstrap_ci_pp(cand_rows, base_rows, seeds, resamples=10000, rng_seed=900996):
    base_map = {row_key(r): r for r in base_rows}
    by_layout = {seed: [] for seed in seeds}
    ordered = sorted(cand_rows, key=row_key)
    for row in ordered:
        base = base_map.get(row_key(row))
        if base is not None and row["seed"] in by_layout:
            by_layout[row["seed"]].append(row["score"] - base["score"])
    values = [mean(diffs) for diffs in by_layout.values() if diffs]
    if not values:
        return [None, None]
    rng = random.Random(rng_seed)
    n = len(values)
    samples = []
    for _ in range(resamples):
        total = 0.0
        for _ in range(n):
            total += values[rng.randrange(n)]
        samples.append(total / n)
    samples.sort()
    return [rnd(samples[249] * 100), rnd(samples[9749] * 100)]


def summarize_axis1_profile(cand_rows, base_rows, seeds):
    overall = summarize_scope(cand_rows, base_rows)
    lower, upper = bootstrap_ci_pp(cand_rows, base_rows, seeds)
    overall["ci95_lower_pp"] = lower
    overall["ci95_upper_pp"] = upper

    def subset(rows, predicate):
        return [r for r in rows if predicate(r)]

    by_opponent = {
        opp: summarize_scope(subset(cand_rows, lambda r, o=opp: r["opponent"] == o),
                             subset(base_rows, lambda r, o=opp: r["opponent"] == o))
        for opp in PANEL
    }
    proxies = summarize_scope(
        subset(cand_rows, lambda r: r["opponent"] in EMPRESS_PROXIES),
        subset(base_rows, lambda r: r["opponent"] in EMPRESS_PROXIES),
    )
    empress_v2 = summarize_scope(
        subset(cand_rows, lambda r: r["opponent"] == "empress_v2"),
        subset(base_rows, lambda r: r["opponent"] == "empress_v2"),
    )
    by_seat = {
        f"seat{seat}": summarize_scope(
            subset(cand_rows, lambda r, s=seat: r["seat"] == s),
            subset(base_rows, lambda r, s=seat: r["seat"] == s),
        )
        for seat in SEATS
    }
    hp_bands = [("low", 25, 45), ("mid", 50, 70), ("high", 75, 100)]
    by_hp_band = {
        name: summarize_scope(
            subset(cand_rows, lambda r, lo=lo, hi=hi: lo <= hp_for_seed(r["seed"]) <= hi),
            subset(base_rows, lambda r, lo=lo, hi=hi: lo <= hp_for_seed(r["seed"]) <= hi),
        )
        for name, lo, hi in hp_bands
    }
    subgroup_records = [
        *by_opponent.values(), *by_seat.values(), *by_hp_band.values(), proxies
    ]
    subgroup_gains = [
        rec["gain_pp"] for rec in subgroup_records if rec["n"] > 0
    ]
    subgroup_enemy_deltas = [
        rec["enemy_hp_delta"] for rec in subgroup_records if rec["n"] > 0
    ]
    base_wins_keys = {row_key(r) for r in base_rows if r["score"] == 1.0}
    base_wins = [r for r in base_rows if row_key(r) in base_wins_keys]
    cand_wins = [r for r in cand_rows if row_key(r) in base_wins_keys]
    late_baseline_wins = late_k_metrics(cand_wins, base_wins)
    late_all = overall["late_training"]
    late_proxies = proxies["late_training"]
    late_v2 = empress_v2["late_training"]
    late_by_opponent = {
        opp: rec["late_training"] for opp, rec in by_opponent.items()
    }
    ratios = [
        rec["late_training"]["late_k_ratio"] for rec in subgroup_records
        if rec["late_training"]["late_k_ratio"] is not None
    ]
    return {
        "overall": overall,
        "empress_proxies": proxies,
        "empress_v2": empress_v2,
        "by_opponent": by_opponent,
        "by_seat": by_seat,
        "by_hp_band": by_hp_band,
        "worst_subgroup_gain_pp": rnd(min(subgroup_gains) if subgroup_gains else 0.0),
        "worst_subgroup_enemy_hp_delta": rnd(
            max(subgroup_enemy_deltas) if subgroup_enemy_deltas else 0.0
        ),
        "late_training": {
            "overall": late_all,
            "empress_proxies": late_proxies,
            "empress_v2": late_v2,
            "baseline_wins": late_baseline_wins,
            "by_opponent": late_by_opponent,
            "worst_subgroup_ratio": rnd(min(ratios) if ratios else None),
            "subgroup_ratios": {
                **{opp: rec["late_training"]["late_k_ratio"]
                   for opp, rec in by_opponent.items()},
                **{f"seat{s}": rec["late_training"]["late_k_ratio"]
                   for s, rec in ((0, by_seat["seat0"]), (1, by_seat["seat1"]))},
                **{band: rec["late_training"]["late_k_ratio"]
                   for band, rec in by_hp_band.items()},
                "empress_proxies": proxies["late_training"]["late_k_ratio"],
                "empress_v2": late_v2["late_k_ratio"],
            },
        },
    }


def points2(rows):
    """Twice the W/D/L points: 2*W + D.  Score = points2 / (2*n)."""
    wins = sum(1 for r in rows if r["score"] == 1.0)
    draws = sum(1 for r in rows if r["score"] == 0.5)
    return 2 * wins + draws, len(rows)


def summarize_axis2(cand_rows, base_rows):
    cand = select_rows(cand_rows, 2, "gold")
    base = select_rows(base_rows, 2, "gold")
    overall = summarize_scope(cand, base)
    by_ref = {
        ref: summarize_scope(
            [r for r in cand if r["opponent"] == ref],
            [r for r in base if r["opponent"] == ref],
        )
        for ref in AXIS2_REFS
    }
    h2h = {}
    for ref in AXIS2_REFS:
        crow = [r for r in cand if r["opponent"] == ref]
        brow = [r for r in base if r["opponent"] == ref]
        cpts, cn = points2(crow)
        bpts, bn = points2(brow)
        h2h[ref] = {
            "n_candidate": cn,
            "n_baseline": bn,
            "candidate_score": rnd(mean(r["score"] for r in crow) if crow else None),
            "baseline_score": rnd(mean(r["score"] for r in brow) if brow else None),
            "candidate_points2": cpts,
            "baseline_points2": bpts,
            "gain_pp": rnd(
                (mean(r["score"] for r in crow) - mean(r["score"] for r in brow)) * 100
                if crow and brow else None
            ),
        }
    return {
        "overall": overall,
        "by_reference": by_ref,
        "head_to_head": h2h,
    }


def evaluate_gates(scorecard):
    a1_gold = scorecard["axis1"]["gold"]
    a1_conv = scorecard["axis1"]["converged"]
    a2 = scorecard["axis2"]
    constraints = scorecard["constraints"]
    gates = {}

    details = {}
    ok = True
    for profile, summary in (("gold", a1_gold), ("converged", a1_conv)):
        ov = summary["overall"]
        g = ov["gain_pp"]
        lo = ov["ci95_lower_pp"]
        prof_ok = (
            g is not None and g > 0.0 and
            lo is not None and lo > 0.0
        )
        details[profile] = {"gain_pp": g, "ci95_lower_pp": lo}
        ok = ok and prof_ok
    gates["axis1_overall_gain"] = {
        "passed": bool(ok),
        "details": {
            "requirement": "gain_pp > 0 and ci95_lower_pp > 0 in both profiles",
            **details,
        },
    }

    h2h = a2["head_to_head"]
    c005 = h2h["cr005"]
    c007 = h2h["cr007"]
    vs005_ok = (
        c005["n_candidate"] > 0 and
        c005["candidate_points2"] * 1.0 > c005["n_candidate"]
    )
    vs007_ok = (
        c007["n_candidate"] > 0 and
        c007["n_baseline"] > 0 and
        c007["candidate_points2"] >= c007["baseline_points2"]
    )
    gates["axis2_head_to_head"] = {
        "passed": bool(vs005_ok and vs007_ok),
        "details": {
            "requirement": "vs CR-005 score > 0.50 and vs CR-007 score >= CR-005's vs CR-007 score",
            "vs_cr005_candidate_score": c005["candidate_score"],
            "vs_cr005_candidate_points2": c005["candidate_points2"],
            "vs_cr005_n": c005["n_candidate"],
            "vs_cr007_candidate_score": c007["candidate_score"],
            "vs_cr007_baseline_score": c007["baseline_score"],
            "vs_cr007_candidate_points2": c007["candidate_points2"],
            "vs_cr007_baseline_points2": c007["baseline_points2"],
            "vs_cr005_ok": bool(vs005_ok),
            "vs_cr007_non_regression_ok": bool(vs007_ok),
        },
    }

    enemy_checks = {
        "axis1_gold_overall": a1_gold["overall"]["enemy_hp_delta"],
        "axis1_converged_overall": a1_conv["overall"]["enemy_hp_delta"],
        "axis1_gold_empress_proxies": a1_gold["empress_proxies"]["enemy_hp_delta"],
        "axis1_converged_empress_proxies": a1_conv["empress_proxies"]["enemy_hp_delta"],
        "axis2_overall": a2["overall"]["enemy_hp_delta"],
    }
    enemy_ok = all(v is not None and v <= 0.0 for v in enemy_checks.values())
    gates["anti_cr007_enemy_hp"] = {
        "passed": bool(enemy_ok),
        "details": {
            "requirement": "every enemy_hp_delta <= 0.0",
            **enemy_checks,
            "axis1_gold_empress_v2_info": a1_gold["empress_v2"]["enemy_hp_delta"],
            "axis1_converged_empress_v2_info": a1_conv["empress_v2"]["enemy_hp_delta"],
        },
    }

    late_checks = {}
    late_ok = True
    for profile, summary in (("gold", a1_gold), ("converged", a1_conv)):
        overall_r = summary["late_training"]["overall"]["late_k_ratio"]
        proxies_r = summary["late_training"]["empress_proxies"]["late_k_ratio"]
        v2_r = summary["late_training"]["empress_v2"]["late_k_ratio"]
        late_checks[profile] = {
            "overall_ratio": overall_r,
            "empress_proxies_ratio": proxies_r,
            "empress_v2_ratio": v2_r,
        }
        prof_ok = (
            overall_r is not None and overall_r >= 0.95 and
            proxies_r is not None and proxies_r >= 0.90 and
            v2_r is not None and v2_r >= 0.90
        )
        late_ok = late_ok and prof_ok
    gates["anti_cr008_late_training"] = {
        "passed": bool(late_ok),
        "details": {
            "requirement": "overall ratio >= 0.95; empress proxies and empress_v2 ratios >= 0.90",
            **late_checks,
        },
    }

    floor_checks = {
        "gold": a1_gold["worst_subgroup_gain_pp"],
        "converged": a1_conv["worst_subgroup_gain_pp"],
    }
    floor_ok = all(v is not None and v >= -2.0 for v in floor_checks.values())
    gates["worst_subgroup_floor"] = {
        "passed": bool(floor_ok),
        "details": {
            "requirement": "worst subgroup gain_pp >= -2.0 in both profiles",
            **floor_checks,
            "gold_detail": {
                "by_opponent": {k: v["gain_pp"] for k, v in a1_gold["by_opponent"].items()},
                "by_seat": {k: v["gain_pp"] for k, v in a1_gold["by_seat"].items()},
                "by_hp_band": {k: v["gain_pp"] for k, v in a1_gold["by_hp_band"].items()},
                "empress_proxies": a1_gold["empress_proxies"]["gain_pp"],
            },
            "converged_detail": {
                "by_opponent": {k: v["gain_pp"] for k, v in a1_conv["by_opponent"].items()},
                "by_seat": {k: v["gain_pp"] for k, v in a1_conv["by_seat"].items()},
                "by_hp_band": {k: v["gain_pp"] for k, v in a1_conv["by_hp_band"].items()},
                "empress_proxies": a1_conv["empress_proxies"]["gain_pp"],
            },
        },
    }

    health = constraints
    health_ok = (
        health["candidate_faults"] <= 0 and
        health["baseline_faults"] <= 0 and
        health["candidate_warnings"] <= 0 and
        health["baseline_warnings"] <= 0
    )
    gates["runtime_hygiene"] = {
        "passed": bool(health_ok),
        "details": {
            "requirement": "zero faults and warnings for candidate and baseline",
            **health,
        },
    }
    failed = [name for name, gate in gates.items() if not gate["passed"]]
    return {
        "gates": gates,
        "failed_gates": failed,
        "verdict": "PASS" if not failed else "HOLD",
    }


def build_scorecard(label: str, candidate_path: Path, cand_rows, base_rows, seeds):
    candidate_sha = sha256_path(candidate_path)
    baseline_sha = sha256_path(BASELINE_SOURCE)
    axis1 = {}
    for profile in PROFILES:
        crows = select_rows(cand_rows, 1, profile)
        brows = select_rows(base_rows, 1, profile)
        axis1[profile] = summarize_axis1_profile(crows, brows, seeds)
    axis2 = summarize_axis2(cand_rows, base_rows)
    constraints = {
        "candidate_faults": sum(r["faults"] for r in cand_rows),
        "baseline_faults": sum(r["faults"] for r in base_rows),
        "candidate_warnings": sum(r["warnings"] for r in cand_rows),
        "baseline_warnings": sum(r["warnings"] for r in base_rows),
    }
    scorecard = {
        "schema": "cr010-two-axis-scorecard-v1",
        "candidate": {
            "label": label,
            "source": display_path(candidate_path),
            "sha256": candidate_sha,
        },
        "baseline": {
            "label": "cr005",
            "source": display_path(BASELINE_SOURCE),
            "sha256": baseline_sha,
        },
        "seeds": {
            "source": display_path(DEFAULT_SEEDS),
            "count": len(seeds),
            "layouts": len(seeds),
            "seats": SEATS,
        },
        "panel": PANEL,
        "empress_proxies": EMPRESS_PROXIES,
        "axis2_references": AXIS2_REFS,
        "profiles": PROFILES,
        "constraints": {"policy": "non-compensatory: every gate is ANDed"},
        "axis1": axis1,
        "axis2": axis2,
    }
    scorecard["constraints"] = constraints
    scorecard.update(evaluate_gates(scorecard))
    return scorecard


def render_markdown(card):
    lines = []
    lines.append(f"# Two-Axis Scorecard: {card['candidate']['label']}")
    lines.append("")
    lines.append(f"- Candidate source: `{card['candidate']['source']}` (`{card['candidate']['sha256'][:12]}`)")
    lines.append(f"- Baseline source: `{card['baseline']['source']}` (`{card['baseline']['sha256'][:12]}`)")
    lines.append(f"- Seeds: `{card['seeds']['source']}` ({card['seeds']['count']} layouts x 2 seats)")
    lines.append(f"- Panel: {', '.join(card['panel'])}")
    lines.append(f"- Axis 2 references: {', '.join(card['axis2_references'])}")
    lines.append("")
    lines.append(f"**Verdict: {card['verdict']}**")
    if card["failed_gates"]:
        lines.append("")
        lines.append("Failed gates: " + ", ".join(f"`{g}`" for g in card["failed_gates"]))
    lines.append("")
    lines.append("## Non-compensatory gates")
    lines.append("")
    lines.append("| Gate | Result | Key values |")
    lines.append("| --- | --- | --- |")
    for name, gate in card["gates"].items():
        det = gate["details"]
        if name == "axis1_overall_gain":
            summary = (
                f"gold {det['gold']['gain_pp']} pp (CI lo {det['gold']['ci95_lower_pp']}); "
                f"converged {det['converged']['gain_pp']} pp (CI lo {det['converged']['ci95_lower_pp']})"
            )
        elif name == "axis2_head_to_head":
            summary = (
                f"vs CR-005 {det['vs_cr005_candidate_score']}; "
                f"vs CR-007 {det['vs_cr007_candidate_score']} (CR-005 {det['vs_cr007_baseline_score']})"
            )
        elif name == "anti_cr007_enemy_hp":
            summary = (
                f"A1 gold {det['axis1_gold_overall']}/{det['axis1_gold_empress_proxies']}, "
                f"conv {det['axis1_converged_overall']}/{det['axis1_converged_empress_proxies']}, "
                f"A2 {det['axis2_overall']}"
            )
        elif name == "anti_cr008_late_training":
            summary = (
                f"gold {det['gold']['overall_ratio']}/{det['gold']['empress_proxies_ratio']}/"
                f"{det['gold']['empress_v2_ratio']}; conv "
                f"{det['converged']['overall_ratio']}/{det['converged']['empress_proxies_ratio']}/"
                f"{det['converged']['empress_v2_ratio']}"
            )
        elif name == "worst_subgroup_floor":
            summary = f"gold {det['gold']} pp; converged {det['converged']} pp"
        else:
            summary = (
                f"faults {det['candidate_faults']}/{det['baseline_faults']}, "
                f"warnings {det['candidate_warnings']}/{det['baseline_warnings']}"
            )
        lines.append(
            f"| `{name}` | {'PASS' if gate['passed'] else 'FAIL'} | {summary} |"
        )
    lines.append("")
    lines.append("## Axis 1 (opponent panel)")
    for profile in PROFILES:
        s = card["axis1"][profile]
        lines.append("")
        lines.append(f"### Profile: {profile}")
        lines.append("")
        lines.append("| Scope | n | Score | Base | Gain pp | Enemy HP delta | Late K ratio |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        rows = [
            ("overall", s["overall"]),
            ("empress_proxies", s["empress_proxies"]),
            ("empress_v2", s["empress_v2"]),
            *[(f"opp:{k}", v) for k, v in s["by_opponent"].items()],
            *[(f"seat:{k}", v) for k, v in s["by_seat"].items()],
            *[(f"hp:{k}", v) for k, v in s["by_hp_band"].items()],
        ]
        for name, rec in rows:
            lines.append(
                f"| {name} | {rec['n']} | {rec['score']} | {rec['baseline_score']} | "
                f"{rec['gain_pp']} | {rec['enemy_hp_delta']} | "
                f"{rec['late_training']['late_k_ratio']} |"
            )
    lines.append("")
    lines.append("## Axis 2 (direct head-to-head)")
    lines.append("")
    lines.append("| Reference | n | Candidate score | Baseline score | Gain pp | Enemy HP delta | Late K ratio |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    a2 = card["axis2"]
    lines.append(
        f"| overall | {a2['overall']['n']} | {a2['overall']['score']} | "
        f"{a2['overall']['baseline_score']} | {a2['overall']['gain_pp']} | "
        f"{a2['overall']['enemy_hp_delta']} | "
        f"{a2['overall']['late_training']['late_k_ratio']} |"
    )
    for ref, rec in a2["by_reference"].items():
        lines.append(
            f"| {ref} | {rec['n']} | {rec['score']} | {rec['baseline_score']} | "
            f"{rec['gain_pp']} | {rec['enemy_hp_delta']} | "
            f"{rec['late_training']['late_k_ratio']} |"
        )
    lines.append("")
    return "\n".join(lines)


def audit_metrics(card):
    a1 = {}
    for profile in PROFILES:
        s = card["axis1"][profile]
        a1[profile] = {
            "overall": {
                "score": s["overall"]["score"],
                "baseline_score": s["overall"]["baseline_score"],
                "gain_pp": s["overall"]["gain_pp"],
                "ci95_lower_pp": s["overall"]["ci95_lower_pp"],
                "enemy_hp_delta": s["overall"]["enemy_hp_delta"],
                "late_k_ratio": s["overall"]["late_training"]["late_k_ratio"],
                "worst_subgroup_gain_pp": s["worst_subgroup_gain_pp"],
            },
            "empress_proxies": {
                "score": s["empress_proxies"]["score"],
                "gain_pp": s["empress_proxies"]["gain_pp"],
                "enemy_hp_delta": s["empress_proxies"]["enemy_hp_delta"],
                "late_k_ratio": s["empress_proxies"]["late_training"]["late_k_ratio"],
            },
            "empress_v2": {
                "score": s["empress_v2"]["score"],
                "gain_pp": s["empress_v2"]["gain_pp"],
                "enemy_hp_delta": s["empress_v2"]["enemy_hp_delta"],
                "late_k_ratio": s["empress_v2"]["late_training"]["late_k_ratio"],
            },
        }
    a2 = card["axis2"]
    return {
        "axis1": a1,
        "axis2": {
            "overall": {
                "score": a2["overall"]["score"],
                "baseline_score": a2["overall"]["baseline_score"],
                "gain_pp": a2["overall"]["gain_pp"],
                "enemy_hp_delta": a2["overall"]["enemy_hp_delta"],
                "late_k_ratio": a2["overall"]["late_training"]["late_k_ratio"],
            },
            "head_to_head": a2["head_to_head"],
            "by_reference": {
                ref: {
                    "score": rec["score"],
                    "baseline_score": rec["baseline_score"],
                    "gain_pp": rec["gain_pp"],
                    "enemy_hp_delta": rec["enemy_hp_delta"],
                    "late_k_ratio": rec["late_training"]["late_k_ratio"],
                }
                for ref, rec in a2["by_reference"].items()
            },
        },
    }


def write_json(path: Path | None, payload):
    text = json.dumps(payload, indent=2, allow_nan=False) + "\n"
    if path is None:
        return text
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return text


def score_one(label, candidate: Path, seeds, base_rows, workers: int):
    binary = compile_arena(candidate, label)
    cand_rows = run_matrix(binary, seeds, workers)
    return build_scorecard(label, candidate, cand_rows, base_rows, seeds)


def run_audit(args, seeds, base_rows, workers: int):
    controls = []
    for label, rel in CONTROLS:
        candidate = ROOT / rel
        print(f"[audit] scoring {label} ...", file=sys.stderr, flush=True)
        card = score_one(label, candidate, seeds, base_rows, workers)
        entry = {
            "label": label,
            "source": display_path(candidate),
            "sha256": card["candidate"]["sha256"],
            "verdict": card["verdict"],
            "failed_gates": card["failed_gates"],
            "gates": {name: gate["passed"] for name, gate in card["gates"].items()},
            "metrics": audit_metrics(card),
            "faults": card["constraints"]["candidate_faults"],
            "warnings": card["constraints"]["candidate_warnings"],
        }
        controls.append(entry)
    results_by_label = {c["label"]: c for c in controls}
    summary = {
        "known_live_screen_failures_rejected": {
            "cr007": results_by_label["cr007"]["verdict"] == "HOLD",
            "cr008": results_by_label["cr008"]["verdict"] == "HOLD",
        },
        "rejection_gates": {
            label: results_by_label[label]["failed_gates"]
            for label in ("cr005", "cr006", "cr007", "cr008", "cr009")
        },
    }
    return {
        "schema": "cr010-wave2-control-audit-v1",
        "gates_specification": GATE_SPEC,
        "seeds": {
            "source": display_path(DEFAULT_SEEDS),
            "count": len(seeds),
            "seats": SEATS,
        },
        "panel": PANEL,
        "axis2_references": AXIS2_REFS,
        "profiles": PROFILES,
        "baseline": {
            "label": "cr005",
            "source": display_path(BASELINE_SOURCE),
            "sha256": sha256_path(BASELINE_SOURCE),
        },
        "controls": controls,
        "summary": summary,
    }


def render_audit_markdown(audit):
    lines = [
        "# CR-010 Wave 2 control audit",
        "",
        "| Control | Verdict | Failed gates | Axis 1 gold gain pp | Axis 1 conv gain pp | Axis 2 vs CR-005 | Axis 2 enemy HP delta | Gold enemy HP delta | Conv enemy HP delta | Gold late K ratio | Conv late K ratio |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for c in audit["controls"]:
        m = c["metrics"]
        g = m["axis1"]["gold"]
        v = m["axis1"]["converged"]
        lines.append(
            f"| {c['label']} | {c['verdict']} | {', '.join(c['failed_gates']) or '-'} | "
            f"{g['overall']['gain_pp']} | {v['overall']['gain_pp']} | "
            f"{m['axis2']['head_to_head']['cr005']['candidate_score']} | "
            f"{m['axis2']['overall']['enemy_hp_delta']} | "
            f"{g['overall']['enemy_hp_delta']} | {v['overall']['enemy_hp_delta']} | "
            f"{g['overall']['late_k_ratio']} | {v['overall']['late_k_ratio']} |"
        )
    lines.append("")
    lines.append(
        "Known live-screen failures rejected: "
        f"CR-007={audit['summary']['known_live_screen_failures_rejected']['cr007']}, "
        f"CR-008={audit['summary']['known_live_screen_failures_rejected']['cr008']}"
    )
    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--label", default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--markdown", type=Path, default=None)
    parser.add_argument("--seeds", type=Path, default=DEFAULT_SEEDS)
    parser.add_argument("--workers", type=int, default=min(12, os.cpu_count() or 4))
    parser.add_argument("--refresh-baseline", action="store_true")
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()

    seeds = load_seeds(args.seeds)
    base_rows, _cache = load_or_run_baseline(seeds, args.workers, args.refresh_baseline)

    if args.audit:
        audit = run_audit(args, seeds, base_rows, args.workers)
        out = args.out or (HERE / "control_audit.json")
        write_json(out, audit)
        if args.markdown:
            args.markdown.parent.mkdir(parents=True, exist_ok=True)
            args.markdown.write_text(render_audit_markdown(audit))
        print(json.dumps(audit["summary"], indent=2))
        return 0

    if args.candidate is None:
        parser.error("--candidate is required unless --audit is used")
    candidate = args.candidate
    if not candidate.is_absolute():
        candidate = (Path.cwd() / candidate).resolve()
    label = args.label or candidate.stem
    print(f"[score] scoring {label} ...", file=sys.stderr, flush=True)
    card = score_one(label, candidate, seeds, base_rows, args.workers)
    if args.out:
        write_json(args.out, card)
    else:
        print(json.dumps(card, indent=2, allow_nan=False))
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(render_markdown(card))
    print(
        f"{label}: {card['verdict']}"
        + (f" failed={','.join(card['failed_gates'])}" if card["failed_gates"] else " all_gates_passed")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
