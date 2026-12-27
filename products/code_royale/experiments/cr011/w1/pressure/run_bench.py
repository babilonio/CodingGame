#!/usr/bin/env python3
"""Build and run the CR-011 Wave 1 DS-1C pressure-opponent benchmark.

Evaluates DelayedForwardPressure and AggressiveAdaptive on the frozen
calibration.seeds split (96 layouts x 2 seats) against CR-005, CR-007, CR-008
and CR-010 on Gold and Converged, plus a balanced deterministic sanity sample
(every 12th layout = 8 layouts x 2 seats) on DriftA and DriftB. dev.seeds and
cr010/holdout.seeds are never touched.

Output: calibration_report.json (sanitized aggregate behavioral distributions,
H2H tables, and structural metrics). No seeds, per-game rows, raw replay data,
nicknames or home paths are written to the tracked report.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Iterable, Sequence

HERE = Path(__file__).resolve().parent
CR011 = HERE.parents[1]
ROOT = HERE.parents[5]
SEEDS_FILE = CR011 / "w0/contracts/calibration.seeds"
BUILD_DIR = ROOT / "build/cr011/w1/pressure"
JOB_DIR = BUILD_DIR / "jobs"
BINARY = BUILD_DIR / "bench_pressure"
CONTROLS_SRC = CR011 / "w0/contracts/controls.cpp"
BENCH_SRC = HERE / "bench_pressure.cpp"
CXX = [
    "g++",
    "-std=c++17",
    "-O2",
    "-Wall",
    "-Wextra",
    "-Wpedantic",
    "-Werror",
    f"-I{CR011 / 'w0'}",
    f"-I{HERE}",
]

ENGINES = {
    "delayed": "DelayedForwardPressure",
    "aggressive": "AggressiveAdaptive",
}
# Behavioral thresholds implemented by the opponents (documented in README).
GIANT_BUILD_DEADLINE = 140
GIANT_TRAIN_DEADLINE = 158
GIANT_COOLDOWN = 40
MAX_GIANT_DEPLOYMENTS = 2


def compile_bench() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    cmd = CXX + [str(BENCH_SRC), str(CONTROLS_SRC), "-o", str(BINARY)]
    subprocess.run(cmd, cwd=ROOT, check=True)


def run_job(
    *,
    engine: str,
    control: str,
    profile: str,
    stride: int,
    offset: int,
) -> dict[str, Any]:
    JOB_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{engine}__{control}__{profile}__s{stride}_o{offset}"
    out = JOB_DIR / f"{name}.json"
    cmd = [
        str(BINARY),
        "--engine",
        engine,
        "--control",
        control,
        "--profile",
        profile,
        "--seeds-file",
        str(SEEDS_FILE),
        "--stride",
        str(stride),
        "--offset",
        str(offset),
        "--out",
        str(out),
    ]
    proc = subprocess.run(
        cmd,
        cwd=ROOT,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"job failed ({name}, rc={proc.returncode}): {proc.stderr.strip()}"
        )
    with out.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("schema") != "cr011-w1-pressure-job-v1":
        raise RuntimeError(f"unexpected job schema in {name}")
    return data


def percentile(sorted_vals: Sequence[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(math.floor(p * (len(sorted_vals) - 1)))
    idx = max(0, min(len(sorted_vals) - 1, idx))
    return float(sorted_vals[idx])


def summarize(values: Iterable[float]) -> dict[str, Any]:
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return {"count": 0}
    mean = sum(vals) / len(vals)
    return {
        "count": len(vals),
        "min": round(vals[0], 6),
        "p10": round(percentile(vals, 0.10), 6),
        "p25": round(percentile(vals, 0.25), 6),
        "median": round(percentile(vals, 0.50), 6),
        "p75": round(percentile(vals, 0.75), 6),
        "p90": round(percentile(vals, 0.90), 6),
        "max": round(vals[-1], 6),
        "mean": round(mean, 6),
    }


def safe_rate(num: int, den: int) -> float | None:
    if den <= 0:
        return None
    return round(float(num) / float(den), 6)


def col(rows: Sequence[dict[str, Any]], key: str) -> list[Any]:
    return [r[key] for r in rows]


def giant_audit(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    build_deadline_viol = 0
    train_deadline_viol = 0
    cooldown_viol = 0
    bound_viol = 0
    max_build = 0
    max_train = 0
    games_with_build = 0
    games_with_train = 0
    build_turns: list[int] = []
    train_turns: list[int] = []
    for r in rows:
        bt = [int(x) for x in r.get("giant_build_request_turns", [])]
        tt = [int(x) for x in r.get("giant_train_request_turns", [])]
        max_build = max(max_build, len(bt))
        max_train = max(max_train, len(tt))
        if bt:
            games_with_build += 1
        if tt:
            games_with_train += 1
        build_turns.extend(bt)
        train_turns.extend(tt)
        build_deadline_viol += sum(1 for t in bt if t > GIANT_BUILD_DEADLINE)
        train_deadline_viol += sum(1 for t in tt if t > GIANT_TRAIN_DEADLINE)
        if len(bt) > MAX_GIANT_DEPLOYMENTS or len(tt) > MAX_GIANT_DEPLOYMENTS:
            bound_viol += 1
        # Consecutive trains must respect the cooldown after the prior train.
        for i in range(1, len(tt)):
            if tt[i] - tt[i - 1] < GIANT_COOLDOWN:
                cooldown_viol += 1
        # Any build request after an existing train is a new deployment and
        # must wait out the cooldown.
        for b in bt:
            prior = [t for t in tt if t < b]
            if prior and b - max(prior) < GIANT_COOLDOWN:
                cooldown_viol += 1
    return {
        "games_with_giant_build": games_with_build,
        "games_with_giant_train": games_with_train,
        "giant_build_requests_total": len(build_turns),
        "giant_train_requests_total": len(train_turns),
        "giant_build_requests_per_game_max": max_build,
        "giant_train_requests_per_game_max": max_train,
        "giant_build_turn": summarize(
            [t for t in build_turns if t > 0]
        ),
        "giant_train_turn": summarize(
            [t for t in train_turns if t > 0]
        ),
        "giant_build_deadline_violations": build_deadline_viol,
        "giant_train_deadline_violations": train_deadline_viol,
        "giant_cooldown_violations": cooldown_viol,
        "giant_bound_violations": bound_viol,
    }


def aggregate_metrics(rows: Sequence[dict[str, Any]], key: str) -> dict[str, Any]:
    ms = [r[key] for r in rows]
    sum_fields = [
        "order_requests_total",
        "build_orders_requested",
        "train_orders_requested",
        "giant_build_orders_requested",
        "purchases_accepted_total",
        "knight_purchases_accepted",
        "giant_purchases_accepted",
        "builds_completed_total",
        "giant_builds_completed",
        "batches_spawned_total",
        "knight_batches_spawned",
        "giant_batches_spawned",
        "engagements_total",
        "actual_damage_total",
        "knight_contact_damage_total",
        "knight_batches_useful",
        "mine_loss_count",
        "protected_income_total",
        "exposed_income_total",
        "connected_defense_turns",
        "defense_turns_observed",
        "late_purchases_accepted",
        "late_unproductive_purchases",
        "late_knight_batches_spawned",
        "late_knight_batches_useful",
        "late_knight_contact_damage",
        "early_catastrophe",
    ]
    sums = {f: sum(int(m[f]) for m in ms) for f in sum_fields}
    games = len(rows)
    out: dict[str, Any] = {
        "games": games,
        "sums": sums,
        "means_per_game": {
            f: round(float(sums[f]) / games, 6) if games else 0.0
            for f in sum_fields
        },
        "useful_knight_batch_rate": safe_rate(
            sums["knight_batches_useful"], sums["knight_batches_spawned"]
        ),
        "protected_income_share": safe_rate(
            sums["protected_income_total"],
            sums["protected_income_total"] + sums["exposed_income_total"],
        ),
        "connected_defense_share": safe_rate(
            sums["connected_defense_turns"], sums["defense_turns_observed"]
        ),
        "early_catastrophe_rate": safe_rate(sums["early_catastrophe"], games),
        "pressure_gap_turns": summarize(
            [m["pressure_gap_turns"] for m in ms]
        ),
        "pressure_active_turns": summarize(
            [m["pressure_active_turns"] for m in ms]
        ),
        "queen_death_turn": summarize(
            [m["queen_death_turn"] for m in ms if m["queen_death_turn"] > 0]
        ),
        "actual_terminal_turn": summarize(
            [m["actual_terminal_turn"] for m in ms]
        ),
        "late_purchases_accepted": summarize(
            [m["late_purchases_accepted"] for m in ms]
        ),
        "late_unproductive_purchases": summarize(
            [m["late_unproductive_purchases"] for m in ms]
        ),
        "late_knight_contact_damage": summarize(
            [m["late_knight_contact_damage"] for m in ms]
        ),
    }
    return out


def behavior_summary(rows: Sequence[dict[str, Any]], engine_name: str) -> dict[str, Any]:
    games = len(rows)

    def pos(key: str) -> list[int]:
        return [int(r[key]) for r in rows if int(r[key]) > 0]

    def nonneg(key: str) -> list[int]:
        return [int(r[key]) for r in rows if int(r[key]) >= 0]

    first_train_present = [r for r in rows if int(r["first_train_turn"]) > 0]
    two_train_present = [r for r in rows if int(r["second_train_turn"]) > 0]
    k1_done = [r for r in rows if int(r["first_k1_complete_turn"]) > 0]
    k1_window = [
        r
        for r in k1_done
        if 22 <= int(r["first_k1_complete_turn"]) <= 40
    ]
    bank_window = [
        r
        for r in first_train_present
        if 150 <= int(r["gold_at_first_train"]) <= 220
    ]
    double_5 = [
        r
        for r in two_train_present
        if bool(r["first_two_same_barracks"])
    ]
    repurpose_events = sum(int(r["repurpose_count"]) for r in rows)
    repurpose_games = sum(1 for r in rows if int(r["repurpose_count"]) > 0)
    repurpose_violations = sum(int(r["repurpose_guard_violations"]) for r in rows)

    out: dict[str, Any] = {
        "games": games,
        "first_mine_complete_turn": summarize(pos("first_mine_complete_turn")),
        "second_mine_complete_turn": summarize(pos("second_mine_complete_turn")),
        "first_tower_request_turn": summarize(pos("first_tower_request_turn")),
        "first_tower_complete_turn": summarize(pos("first_tower_complete_turn")),
        "first_k1_request_turn": summarize(pos("first_k1_request_turn")),
        "first_k1_complete_turn": summarize(pos("first_k1_complete_turn")),
        "first_train_turn": summarize(pos("first_train_turn")),
        "second_train_turn": summarize(pos("second_train_turn")),
        "first_train_interval_turns": summarize(
            [int(r["second_train_turn"]) - int(r["first_train_turn"])
             for r in two_train_present]
        ),
        "gold_at_first_train": summarize(pos("gold_at_first_train")),
        "max_bank_before_first_train": summarize(
            nonneg("max_bank_before_first_train")
        ),
        "mines_at_first_train": summarize(pos("first_train_mines")),
        "income_at_first_train": summarize(pos("first_train_income")),
        "moves_through_t20": summarize(
            [int(r["moves_through_t20"]) for r in rows]
        ),
        "total_moves": summarize([int(r["total_moves"]) for r in rows]),
        "move_fraction": summarize(
            [
                float(r["total_moves"]) / float(r["turns_played"])
                for r in rows
                if int(r["turns_played"]) > 0
            ]
        ),
        "tower_count_t40": summarize([int(r["tower_count_t40"]) for r in rows]),
        "tower_count_max": summarize([int(r["tower_count_max"]) for r in rows]),
        "unique_tower_targets": summarize(
            [int(r["unique_tower_targets"]) for r in rows]
        ),
        "k1_completed_games": len(k1_done),
        "k1_completed_rate": safe_rate(len(k1_done), games),
        "k1_complete_in_22_40_games": len(k1_window),
        "k1_complete_in_22_40_rate_of_completed": safe_rate(
            len(k1_window), len(k1_done)
        ),
        "k1_complete_in_22_40_rate_of_games": safe_rate(len(k1_window), games),
        "first_train_games": len(first_train_present),
        "bank_150_220_games": len(bank_window),
        "bank_150_220_rate_of_trained": safe_rate(
            len(bank_window), len(first_train_present)
        ),
        "two_train_games": len(two_train_present),
        "double_punch_5turn_same_barracks_games": len(double_5),
        "double_punch_5turn_rate_of_two_train_games": safe_rate(
            len(double_5), len(two_train_present)
        ),
        "double_punch_5turn_rate_of_trained_games": safe_rate(
            len(double_5), len(first_train_present)
        ),
        "repurpose_events_total": repurpose_events,
        "games_with_repurpose": repurpose_games,
        "repurpose_guard_violations": repurpose_violations,
        "giant": giant_audit(rows),
    }
    if engine_name == "AggressiveAdaptive":
        fast = 0
        two_mine = 0
        for r in rows:
            k1 = int(r["first_k1_complete_turn"])
            m2 = int(r["second_mine_complete_turn"])
            if k1 > 0 and (m2 <= 0 or k1 < m2):
                fast += 1
            else:
                two_mine += 1
        out["opening_modes"] = {
            "fast_pressure_games": fast,
            "two_mine_games": two_mine,
            "fast_pressure_rate": safe_rate(fast, games),
            "two_mine_rate": safe_rate(two_mine, games),
            "classification": (
                "fast_pressure when the first Knight barracks completes before "
                "the second mine; otherwise two_mine"
            ),
        }
    return out


def legality_summary(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    return {
        "games": len(rows),
        "pressure_warnings_total": sum(int(r["warnings_pressure"]) for r in rows),
        "control_warnings_total": sum(int(r["warnings_control"]) for r in rows),
        "pressure_faults_total": sum(int(r["faults_pressure"]) for r in rows),
        "control_faults_total": sum(int(r["faults_control"]) for r in rows),
        "legality_violations_total": sum(
            int(r["legality_violations"]) for r in rows
        ),
        "repurpose_guard_violations_total": sum(
            int(r["repurpose_guard_violations"]) for r in rows
        ),
    }


def h2h_summary(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    games = len(rows)
    wins = sum(1 for r in rows if r["outcome"] == "win")
    draws = sum(1 for r in rows if r["outcome"] == "draw")
    losses = sum(1 for r in rows if r["outcome"] == "loss")
    mean_p_hp = (
        sum(float(r["pressure_hp"]) for r in rows) / games if games else 0.0
    )
    mean_c_hp = (
        sum(float(r["control_hp"]) for r in rows) / games if games else 0.0
    )
    p_early = sum(
        1
        for r in rows
        if 0 < int(r["pressure_death_turn"]) <= 100
    )
    c_early = sum(
        1
        for r in rows
        if 0 < int(r["control_death_turn"]) <= 100
    )
    seats: dict[str, Any] = {}
    for seat in (0, 1):
        srows = [r for r in rows if int(r["seat"]) == seat]
        sw = sum(1 for r in srows if r["outcome"] == "win")
        sd = sum(1 for r in srows if r["outcome"] == "draw")
        sl = sum(1 for r in srows if r["outcome"] == "loss")
        sn = len(srows)
        seats[str(seat)] = {
            "games": sn,
            "wins": sw,
            "draws": sd,
            "losses": sl,
            "score": safe_rate(sw * 2 + sd, sn * 2),
            "mean_pressure_hp": round(
                sum(float(r["pressure_hp"]) for r in srows) / sn, 6
            )
            if sn
            else 0.0,
            "mean_control_hp": round(
                sum(float(r["control_hp"]) for r in srows) / sn, 6
            )
            if sn
            else 0.0,
        }
    return {
        "games": games,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "score": safe_rate(wins * 2 + draws, games * 2),
        "mean_pressure_hp": round(mean_p_hp, 6),
        "mean_control_hp": round(mean_c_hp, 6),
        "pressure_early_deaths_t100": p_early,
        "control_early_deaths_t100": c_early,
        "pressure_warnings_total": sum(int(r["warnings_pressure"]) for r in rows),
        "control_warnings_total": sum(int(r["warnings_control"]) for r in rows),
        "pressure_faults_total": sum(int(r["faults_pressure"]) for r in rows),
        "control_faults_total": sum(int(r["faults_control"]) for r in rows),
        "legality_violations_total": sum(
            int(r["legality_violations"]) for r in rows
        ),
        "seat_breakdown": seats,
    }


def profile_report(
    engine_key: str,
    profile: str,
    controls: Sequence[str],
    jobs: dict[tuple[str, str, str], dict[str, Any]],
) -> dict[str, Any]:
    engine_name = ENGINES[engine_key]
    all_rows: list[dict[str, Any]] = []
    h2h: dict[str, Any] = {}
    for control in controls:
        rows = jobs[(engine_key, control, profile)]["games"]
        all_rows.extend(rows)
        h2h[control] = h2h_summary(rows)
    docs: dict[str, Any] = {
        "games": len(all_rows),
        "behavior": behavior_summary(all_rows, engine_name),
        "metrics_pressure": aggregate_metrics(all_rows, "metrics_pressure"),
        "metrics_control": aggregate_metrics(all_rows, "metrics_control"),
        "legality": legality_summary(all_rows),
        "h2h": h2h,
    }
    return docs


def build_report(
    engines: Sequence[str],
    controls: Sequence[str],
    profiles: Sequence[str],
    drift_profiles: Sequence[str],
    drift_stride: int,
    jobs: dict[tuple[str, str, str], dict[str, Any]],
    smoke: bool,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "schema": "cr011-w1-pressure-calibration-v1",
        "offline": True,
        "smoke": bool(smoke),
        "config": {
            "engines": [ENGINES[e] for e in engines],
            "controls": list(controls),
            "profiles": list(profiles),
            "drift_sanity_profiles": list(drift_profiles)
            if not smoke
            else [],
            "calibration_seeds": {
                "split": "cr011/calibration",
                "layouts": 96,
                "seats": 2,
                "seat_games_per_matchup": 192,
            },
            "drift_sanity_sample": {
                "split_source": "cr011/calibration",
                "stride": drift_stride,
                "offset": 0,
                "layouts": 8,
                "seats": 2,
                "seat_games_per_matchup": 16,
                "note": (
                    "deterministic sanity sample of calibration.seeds only; "
                    "not a validation or qualification split"
                ),
            }
            if not smoke
            else None,
            "revision_ledger_location": "README.md",
            "giant_bounds": {
                "build_deadline_turn": GIANT_BUILD_DEADLINE,
                "train_deadline_turn": GIANT_TRAIN_DEADLINE,
                "cooldown_turns": GIANT_COOLDOWN,
                "max_deployments": MAX_GIANT_DEPLOYMENTS,
            },
        },
        "engines": {},
    }
    for engine_key in engines:
        engine_name = ENGINES[engine_key]
        engine_block: dict[str, Any] = {}
        for profile in profiles:
            engine_block[profile] = profile_report(
                engine_key, profile, controls, jobs
            )
        if not smoke and drift_profiles:
            drift_block: dict[str, Any] = {
                "sample": report["config"]["drift_sanity_sample"],
            }
            for profile in drift_profiles:
                rows_all: list[dict[str, Any]] = []
                h2h: dict[str, Any] = {}
                for control in controls:
                    rows = jobs[(engine_key, control, profile)]["games"]
                    rows_all.extend(rows)
                    h2h[control] = h2h_summary(rows)
                drift_block[profile] = {
                    "games": len(rows_all),
                    "behavior": behavior_summary(rows_all, engine_name),
                    "legality": legality_summary(rows_all),
                    "h2h": h2h,
                }
            engine_block["drift_sanity"] = drift_block
        report["engines"][engine_name] = engine_block
    return report


def parse_list(value: str, allowed: Sequence[str], label: str) -> list[str]:
    items = [v.strip() for v in value.split(",") if v.strip()]
    if not items:
        raise SystemExit(f"empty {label}")
    for item in items:
        if item not in allowed:
            raise SystemExit(f"unknown {label}: {item}")
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--engines", default="delayed,aggressive")
    parser.add_argument("--controls", default="CR005,CR007,CR008,CR010")
    parser.add_argument("--profiles", default="gold,converged")
    parser.add_argument("--drift-profiles", default="drift_a,drift_b")
    parser.add_argument("--drift-stride", type=int, default=12)
    parser.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 4))
    parser.add_argument(
        "--output", default=str(HERE / "calibration_report.json")
    )
    parser.add_argument("--skip-compile", action="store_true")
    args = parser.parse_args()

    if SEEDS_FILE.name != "calibration.seeds" or not SEEDS_FILE.is_file():
        raise SystemExit("calibration.seeds is required and missing")

    engines = parse_list(args.engines, list(ENGINES), "engine")
    controls = parse_list(
        args.controls, ["CR005", "CR007", "CR008", "CR009", "CR010"], "control"
    )
    profiles = parse_list(
        args.profiles, ["gold", "converged", "drift_a", "drift_b"], "profile"
    )
    drift_profiles = parse_list(
        args.drift_profiles, ["gold", "converged", "drift_a", "drift_b"], "drift profile"
    )

    if args.smoke:
        engines = ["delayed", "aggressive"]
        controls = ["CR005", "CR010"]
        profiles = ["gold"]
        drift_profiles = []
        drift_stride = args.drift_stride

    if not args.skip_compile:
        compile_bench()

    job_specs: list[dict[str, Any]] = []
    for engine in engines:
        for profile in profiles:
            for control in controls:
                job_specs.append(
                    dict(
                        engine=engine,
                        control=control,
                        profile=profile,
                        stride=1,
                        offset=0,
                    )
                )
    if not args.smoke:
        for engine in engines:
            for profile in drift_profiles:
                for control in controls:
                    job_specs.append(
                        dict(
                            engine=engine,
                            control=control,
                            profile=profile,
                            stride=args.drift_stride,
                            offset=0,
                        )
                    )

    jobs: dict[tuple[str, str, str], dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = [
            (spec, pool.submit(run_job, **spec)) for spec in job_specs
        ]
        for spec, fut in futures:
            jobs[(spec["engine"], spec["control"], spec["profile"])] = fut.result()

    report = build_report(
        engines,
        controls,
        profiles,
        drift_profiles,
        args.drift_stride if not args.smoke else 0,
        jobs,
        args.smoke,
    )
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    out_path.write_text(text, encoding="utf-8")
    total_games = sum(len(v["games"]) for v in jobs.values())
    print(
        json.dumps(
            {
                "output": str(out_path),
                "jobs": len(jobs),
                "games": total_games,
                "engines": engines,
                "profiles": profiles,
                "controls": controls,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
