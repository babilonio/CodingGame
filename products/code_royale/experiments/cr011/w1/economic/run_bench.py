#!/usr/bin/env python3
"""Offline CR-011 Wave 1 DS-1A benchmark orchestrator.

Evaluates the economic double-punch and synchronized-producer engines on the
frozen cr011/calibration split only (96 layouts x 2 seats) against CR005,
CR007, CR008 and CR010 on the Gold and Converged profiles, plus a fixed
sanity sample of the DriftA and DriftB uncertainty profiles. It compiles the
strict C++17 bench harness into build/cr011/w1/economic/ and writes a
sanitized aggregate calibration_report.json next to this script.

No network access, no CodinGame API calls, no dev/holdout seeds.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
W0 = ROOT / "products" / "code_royale" / "experiments" / "cr011" / "w0"
SEEDS_REL = Path("products/code_royale/experiments/cr011/w0/contracts/calibration.seeds")
SEEDS = ROOT / SEEDS_REL
BENCH_SRC = Path("products/code_royale/experiments/cr011/w1/economic/bench_economic.cpp")
CONTROLS_SRC = Path("products/code_royale/experiments/cr011/w0/contracts/controls.cpp")
BUILD_DIR = ROOT / "build" / "cr011" / "w1" / "economic"
BENCH_BIN = BUILD_DIR / "bench_economic"

ENGINES = ["double_punch", "synchronized"]
CONTROLS = ["CR005", "CR007", "CR008", "CR010"]
FULL_PROFILES = ["gold", "converged"]
DRIFT_PROFILES = ["drift_a", "drift_b"]
DRIFT_SAMPLE_LAYOUTS = 16

METRIC_COUNTERS = [
    "order_requests_total",
    "build_orders_requested",
    "train_orders_requested",
    "purchases_accepted_total",
    "knight_purchases_accepted",
    "builds_completed_total",
    "batches_spawned_total",
    "knight_batches_spawned",
    "engagements_total",
    "actual_damage_total",
    "knight_contact_damage_total",
    "knight_batches_useful",
    "pressure_active_turns",
    "pressure_gap_turns",
    "mine_loss_count",
    "raid_recoveries_completed",
    "raid_recoveries_pending",
    "late_exposed_turns",
    "late_purchases_accepted",
    "late_knight_batches_spawned",
    "late_knight_batches_useful",
    "late_knight_contact_damage",
    "late_unproductive_purchases",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_bench() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        "g++",
        "-std=c++17",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Wpedantic",
        "-Werror",
        f"-I{W0.relative_to(ROOT)}",
        str(BENCH_SRC),
        str(CONTROLS_SRC),
        "-o",
        str(BENCH_BIN.relative_to(ROOT)),
    ]
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        raise SystemExit("bench_economic strict compilation failed")


def run_combo(engine: str, control: str, profile: str, limit: int | None) -> list[dict[str, Any]]:
    cmd = [
        str(BENCH_BIN),
        engine,
        control,
        profile,
        str(SEEDS_REL),
    ]
    if limit is not None:
        cmd += ["--limit", str(limit)]
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit(f"bench_economic failed for {engine}/{control}/{profile}")
    rows = []
    for line in proc.stdout.splitlines():
        if line.strip():
            rows.append(json.loads(line))
    expected = (limit if limit is not None else 96) * 2
    if len(rows) != expected:
        raise SystemExit(
            f"expected {expected} rows for {engine}/{control}/{profile}, got {len(rows)}"
        )
    return rows


def quantile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = fraction * (len(ordered) - 1)
    low = int(index)
    high = min(low + 1, len(ordered) - 1)
    weight = index - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def dist_summary(values: list[float]) -> dict[str, Any]:
    return {
        "n": len(values),
        "median": quantile(values, 0.5),
        "p10": quantile(values, 0.1),
        "p90": quantile(values, 0.9),
        "mean": statistics.fmean(values) if values else None,
    }


def h2h_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    wins = sum(1 for r in rows if r["outcome"] == "win")
    draws = sum(1 for r in rows if r["outcome"] == "draw")
    losses = sum(1 for r in rows if r["outcome"] == "loss")
    score = (wins + 0.5 * draws) / n if n else None
    return {
        "games": n,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "score": score,
        "score_pct": 100.0 * score if score is not None else None,
        "mean_own_hp": statistics.fmean(r["own_hp"] for r in rows) if n else None,
        "mean_enemy_hp": statistics.fmean(r["enemy_hp"] for r in rows) if n else None,
        "mean_terminal_turn": statistics.fmean(r["turns"] for r in rows) if n else None,
        "early_deaths_t100": sum(
            1 for r in rows if r["own_hp"] <= 0 and r["turns"] <= 100
        ),
        "warnings_engine": sum(r["warnings_engine"] for r in rows),
        "warnings_control": sum(r["warnings_control"] for r in rows),
        "faults_engine": sum(1 for r in rows if r["fault_engine"]),
        "faults_control": sum(1 for r in rows if r["fault_control"]),
    }


def behavior_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    b = [r["behavior"] for r in rows]

    def valid_ints(key: str) -> list[float]:
        return [float(x[key]) for x in b if x[key] is not None and x[key] >= 0]

    first_train = valid_ints("first_train_turn")
    first_k1 = valid_ints("first_k1_complete_turn")
    first_mine = valid_ints("first_mine_request_turn")
    first_tower = valid_ints("first_new_tower_request_turn")
    k1_forward = [float(x["first_k1_forward_fraction"]) for x in b if x["first_k1_present"]]
    mine_counts = [int(x["first_train_mines"]) for x in b if x["first_train_mines"] >= 0]
    incomes = [int(x["first_train_income"]) for x in b if x["first_train_income"] >= 0]
    intervals = []
    for x in b:
        if x["first_train_turn"] >= 0 and x["second_train_turn"] >= 0:
            intervals.append(x["second_train_turn"] - x["first_train_turn"])
    moves_t20 = sum(x["moves_t20"] for x in b)
    observed_t20 = sum(x["observed_turns_t20"] for x in b)
    simultaneous_games = sum(1 for x in b if x["simultaneous_two_barracks_turns"] > 0)
    simultaneous_turns = sum(x["simultaneous_two_barracks_turns"] for x in b)
    distinct_targets = valid_ints("distinct_new_tower_targets")

    counter_defs = {
        "first_train_mines_distribution": mine_counts,
        "first_train_income_distribution": incomes,
        "first_two_purchase_interval_distribution": intervals,
    }
    distributions = {}
    for name, values in counter_defs.items():
        counts: dict[str, int] = {}
        for value in values:
            key = str(value)
            counts[key] = counts.get(key, 0) + 1
        distributions[name] = dict(sorted(counts.items(), key=lambda kv: int(kv[0])))

    counters: dict[str, int] = {}
    for key in METRIC_COUNTERS:
        counters[key] = int(sum(r["engine_metrics"][key] for r in rows))
    accepted = counters["purchases_accepted_total"]
    spawned = counters["knight_batches_spawned"]
    counters["useful_knight_batch_rate"] = (
        counters["knight_batches_useful"] / spawned if spawned else None
    )
    counters["actual_damage_per_game"] = (
        counters["actual_damage_total"] / n if n else None
    )

    return {
        "games": n,
        "warnings_engine": sum(r["warnings_engine"] for r in rows),
        "faults_engine": sum(1 for r in rows if r["fault_engine"]),
        "double_punch_games": sum(x["five_turn_double_punch"] for x in b),
        "double_punch_rate": (
            sum(x["five_turn_double_punch"] for x in b) / len(first_train)
            if first_train
            else None
        ),
        "simultaneous_two_barracks_games": simultaneous_games,
        "simultaneous_two_barracks_game_rate": simultaneous_games / n if n else None,
        "simultaneous_two_barracks_turns": simultaneous_turns,
        "max_train_sites": max((x["max_train_sites"] for x in b), default=0),
        "first_mine_request_turn": dist_summary(first_mine),
        "first_k1_complete_turn": dist_summary(first_k1),
        "first_train_turn": dist_summary(first_train),
        "first_new_tower_request_turn": dist_summary(first_tower),
        "first_two_interval_median": quantile([float(v) for v in intervals], 0.5),
        "first_k1_forward_fraction": dist_summary(k1_forward),
        "k1_forward_of_mines_games": sum(x["k1_forward_of_mines"] for x in b),
        "k1_forward_of_mines_rate": (
            sum(x["k1_forward_of_mines"] for x in b) / len(k1_forward)
            if k1_forward
            else None
        ),
        "explicit_moves_through_t20": moves_t20,
        "observed_turns_through_t20": observed_t20,
        "explicit_move_fraction_through_t20": (
            moves_t20 / observed_t20 if observed_t20 else None
        ),
        "distinct_new_tower_targets": dist_summary(distinct_targets),
        "tower_requests_total": sum(x["tower_requests_total"] for x in b),
        "tower_repair_requests": sum(x["tower_repair_requests"] for x in b),
        "raid_mine_loss_events": sum(x["raid_mine_loss_events"] for x in b),
        "exhausted_mine_events": sum(x["exhausted_mine_events"] for x in b),
        "mine_recoveries_completed": sum(x["mine_recoveries_completed"] for x in b),
        "games_with_mine_recovery": sum(
            1 for x in b if x["mine_recoveries_completed"] > 0
        ),
        "distributions": distributions,
        "stage_separated_metrics": counters,
        "accepted_purchases_note": accepted,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--drift-layouts", type=int, default=DRIFT_SAMPLE_LAYOUTS)
    parser.add_argument(
        "--out",
        type=Path,
        default=HERE / "calibration_report.json",
    )
    args = parser.parse_args()

    if not args.no_build:
        compile_bench()
    if not BENCH_BIN.exists():
        raise SystemExit("bench_economic binary missing; run without --no-build")
    if not SEEDS.exists():
        raise SystemExit(f"missing calibration seeds: {SEEDS_REL}")

    report: dict[str, Any] = {
        "schema": "cr011_w1_economic_calibration_v1",
        "split": "cr011/calibration",
        "layouts": 96,
        "seats": 2,
        "full_profiles": FULL_PROFILES,
        "drift_sanity_profiles": DRIFT_PROFILES,
        "drift_sanity_layouts": args.drift_layouts,
        "engines": ENGINES,
        "controls": CONTROLS,
        "source_hashes": {
            "economic_opponents.hpp": sha256_file(HERE / "economic_opponents.hpp"),
            "bench_economic.cpp": sha256_file(HERE / "bench_economic.cpp"),
            "test_economic.cpp": sha256_file(HERE / "test_economic.cpp"),
            "calibration.seeds": sha256_file(SEEDS),
        },
        "h2h": {},
        "behavior": {},
        "overall": {},
    }

    rows_by_engine_profile: dict[str, dict[str, list[dict[str, Any]]]] = {
        e: {p: [] for p in FULL_PROFILES + DRIFT_PROFILES} for e in ENGINES
    }

    for engine in ENGINES:
        report["h2h"][engine] = {}
        report["behavior"][engine] = {}
        report["overall"][engine] = {}
        for profile in FULL_PROFILES + DRIFT_PROFILES:
            limit = None if profile in FULL_PROFILES else args.drift_layouts
            report["h2h"][engine][profile] = {}
            profile_rows: list[dict[str, Any]] = []
            for control in CONTROLS:
                rows = run_combo(engine, control, profile, limit)
                profile_rows.extend(rows)
                rows_by_engine_profile[engine][profile].extend(rows)
                report["h2h"][engine][profile][control] = h2h_summary(rows)
            report["behavior"][engine][profile] = behavior_summary(profile_rows)
            report["overall"][engine][profile] = h2h_summary(profile_rows)

    # Compact headline tables for the terminal.
    for engine in ENGINES:
        print(f"=== {engine} H2H (engine score %, wins-draws-losses) ===")
        for profile in FULL_PROFILES + DRIFT_PROFILES:
            parts = []
            for control in CONTROLS:
                h = report["h2h"][engine][profile][control]
                parts.append(
                    f"{control}:{h['score_pct']:.1f}% ({h['wins']}-{h['draws']}-{h['losses']})"
                )
            print(f"{profile:9s} " + " | ".join(parts))
        for profile in FULL_PROFILES:
            beh = report["behavior"][engine][profile]
            print(
                f"{engine}/{profile} behavior: dp={beh['double_punch_games']}"
                f" sync_games={beh['simultaneous_two_barracks_games']}"
                f" sync_turns={beh['simultaneous_two_barracks_turns']}"
                f" k1_med={beh['first_k1_complete_turn']['median']}"
                f" train_med={beh['first_train_turn']['median']}"
                f" warnings={beh['warnings_engine']} faults={beh['faults_engine']}"
            )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
