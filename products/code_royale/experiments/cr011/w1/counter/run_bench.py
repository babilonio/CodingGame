#!/usr/bin/env python3
"""Run the CR-011 Wave 1 DS-1D counter-opponent calibration matrix.

Builds bench_counter.cpp (strict C++17, linking controls.cpp exactly once),
evaluates both engines on the frozen calibration.seeds split (96 layouts x 2
seats) against CR005/CR007/CR008/CR010 on Gold and Converged, and runs a
24-layout sanity sample on DriftA/DriftB.  Writes sanitized aggregate
behavioral distributions and H2H scores to calibration_report.json.

Only aggregate statistics are written; no seeds, paths, replay frames or
opponent identifiers appear in the tracked report.
"""
import json
from pathlib import Path
import statistics
import subprocess

HERE = Path(__file__).resolve().parent
CR011 = HERE.parents[1]
ROOT = HERE.parents[5]
BUILD = ROOT / "build/cr011/w1/counter"
BENCH_SRC = HERE / "bench_counter.cpp"
CONTROLS_SRC = CR011 / "w0/contracts/controls.cpp"
SEEDS_FILE = CR011 / "w0/contracts/calibration.seeds"
REPORT = HERE / "calibration_report.json"

CXX = [
    "g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
    f"-I{CR011 / 'w0'}",
]
OPPONENTS = ["heavy", "stress"]
CONTROLS = ["CR005", "CR007", "CR008", "CR010"]
FULL_PROFILES = ["gold", "converged"]
DRIFT_PROFILES = ["drift_a", "drift_b"]
DRIFT_LIMIT = 24


def build_binary():
    BUILD.mkdir(parents=True, exist_ok=True)
    binary = BUILD / "bench_counter"
    subprocess.run(
        [*CXX, str(BENCH_SRC), str(CONTROLS_SRC), "-o", str(binary)],
        check=True,
    )
    return binary


def run_group(binary, opponent, control, profile, limit=None):
    seeds = SEEDS_FILE.read_text().splitlines()
    if limit is not None:
        seeds = seeds[:limit]
    cmd = [str(binary), opponent, control, profile]
    if limit is not None:
        cmd += ["--limit", str(limit)]
    completed = subprocess.run(
        cmd,
        input="\n".join(seeds) + "\n",
        text=True,
        capture_output=True,
        check=True,
    )
    rows = [json.loads(line) for line in completed.stdout.splitlines() if line]
    expected = 2 * len(seeds)
    if len(rows) != expected:
        raise RuntimeError(
            f"{opponent}/{control}/{profile}: expected {expected} games, "
            f"got {len(rows)}"
        )
    if any(r["opp_faults"] or r["opp_warnings"] for r in rows):
        raise RuntimeError(
            f"{opponent}/{control}/{profile}: opponent fault or warning"
        )
    return rows


def numeric_stats(values):
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return {"count": 0}
    return {
        "count": len(vals),
        "min": min(vals),
        "median": statistics.median(vals),
        "mean": sum(vals) / len(vals),
        "max": max(vals),
    }


def counter_distribution(values):
    counts = {}
    for v in values:
        key = str(v)
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: int(kv[0])))


def behavior_summary(rows):
    games = len(rows)
    # Behavior fields are opponent-side values from each game row.
    first_mine = [r["first_mine_request_turn"] for r in rows]
    k1_req = [r["first_knight_barracks_request_turn"] for r in rows]
    k1_built = [r["first_knight_barracks_built_turn"] for r in rows]
    train_req = [r["first_train_request_turn"] for r in rows]
    train_acc = [r["first_purchase_accepted_turn"] for r in rows]
    tower_req = [r["first_tower_request_turn"] for r in rows]
    tower_built = [r["first_tower_built_turn"] for r in rows]
    moves20 = [r["moves_first20"] for r in rows]
    max_edge = [r["first_three_max_edge"] for r in rows if r["first_three_max_edge"] >= 0]
    tower_targets = [r["unique_tower_targets"] for r in rows]
    max_tower_hp = [r["max_own_tower_hp"] for r in rows]
    non_knight = sum(
        r["non_knight_train_requests"]
        + r["non_knight_build_requests"]
        + r["non_knight_purchases_accepted"]
        + r["non_knight_builds_completed"]
        for r in rows
    )
    sim_req = sum(r["simultaneous_train_turns_requested"] for r in rows)
    sim_acc = sum(r["simultaneous_train_turns_accepted"] for r in rows)
    batches = [r["opp_metrics"]["knight_batches_spawned"] for r in rows]
    purchases = [r["opp_metrics"]["knight_purchases_accepted"] for r in rows]
    useful_rates = [
        r["opp_metrics"]["useful_knight_batch_rate"]
        for r in rows
        if r["opp_metrics"]["useful_knight_batch_rate"] is not None
    ]
    pressure_gaps = [r["opp_metrics"]["pressure_gap_turns"] for r in rows]
    late_purchases = [r["opp_metrics"]["late_purchases_accepted"] for r in rows]
    late_damage = [r["opp_metrics"]["late_knight_contact_damage"] for r in rows]
    opp_contacts = [r["opp_metrics"]["knight_contact_damage_total"] for r in rows]
    return {
        "games": games,
        "first_mine_request_turn": {
            "fraction_turn_1": sum(1 for v in first_mine if v == 1) / games,
            "distribution": counter_distribution(first_mine),
        },
        "first_knight_barracks_request_turn": {
            **numeric_stats(k1_req),
            "distribution": counter_distribution(k1_req),
        },
        "first_knight_barracks_built_turn": numeric_stats(k1_built),
        "first_train_request_turn": {
            **numeric_stats(train_req),
            "distribution": counter_distribution(train_req),
        },
        "first_purchase_accepted_turn": numeric_stats(train_acc),
        "first_tower_request_turn": {
            **numeric_stats(tower_req),
            "distribution": counter_distribution(tower_req),
        },
        "first_tower_built_turn": numeric_stats(tower_built),
        "explicit_moves_first20": {
            **numeric_stats(moves20),
            "fraction_games_in_8_to_14": sum(
                1 for v in moves20 if 8 <= v <= 14
            ) / games,
        },
        "first_three_tower_target_max_edge": {
            **numeric_stats(max_edge),
            "games_with_three_targets": len(max_edge),
            "fraction_at_most_450": (
                sum(1 for v in max_edge if v <= 450) / len(max_edge)
                if max_edge else 0.0
            ),
        },
        "unique_tower_targets": numeric_stats(tower_targets),
        "max_own_tower_hp": {
            **numeric_stats(max_tower_hp),
            "fraction_at_least_650": sum(
                1 for v in max_tower_hp if v >= 650
            ) / games,
        },
        "knight_only_violations": non_knight,
        "simultaneous_train_turns_requested_total": sim_req,
        "simultaneous_train_turns_accepted_total": sim_acc,
        "knight_batches_spawned": numeric_stats(batches),
        "knight_purchases_accepted": numeric_stats(purchases),
        "useful_knight_batch_rate": numeric_stats(useful_rates),
        "pressure_gap_turns": numeric_stats(pressure_gaps),
        "late_purchases_accepted": numeric_stats(late_purchases),
        "late_knight_contact_damage": numeric_stats(late_damage),
        "knight_contact_damage_total": numeric_stats(opp_contacts),
        "warnings_total": sum(r["opp_warnings"] for r in rows),
        "faults_total": sum(r["opp_faults"] for r in rows),
    }


def h2h_summary(rows):
    games = len(rows)
    wins = sum(1 for r in rows if r["outcome"] == "win")
    draws = sum(1 for r in rows if r["outcome"] == "draw")
    losses = games - wins - draws
    return {
        "games": games,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "score": sum(r["score"] for r in rows) / games,
        "win_rate": wins / games,
        "average_opponent_hp": sum(r["opp_hp"] for r in rows) / games,
        "average_control_hp": sum(r["ctrl_hp"] for r in rows) / games,
        "median_terminal_turn": statistics.median(
            [r["terminal_turn"] for r in rows]
        ),
        "average_terminal_turn": sum(
            r["terminal_turn"] for r in rows
        ) / games,
        "opponent_knight_batches_median": statistics.median(
            [r["opp_metrics"]["knight_batches_spawned"] for r in rows]
        ),
        "opponent_useful_batch_rate_mean": (
            sum(
                r["opp_metrics"]["useful_knight_batch_rate"]
                for r in rows
                if r["opp_metrics"]["useful_knight_batch_rate"] is not None
            ) / max(
                1,
                sum(
                    1 for r in rows
                    if r["opp_metrics"]["useful_knight_batch_rate"] is not None
                ),
            )
        ),
        "opponent_faults_total": sum(r["opp_faults"] for r in rows),
        "opponent_warnings_total": sum(r["opp_warnings"] for r in rows),
    }


def main():
    binary = build_binary()
    report = {
        "schema": "cr011.w1.counter.calibration_report.v1",
        "offline": True,
        "seed_split": "cr011/calibration (96 layouts x 2 seats)",
        "profiles_full": FULL_PROFILES,
        "profiles_sanity_sample": {
            "profiles": DRIFT_PROFILES,
            "layouts_per_control": DRIFT_LIMIT,
        },
        "controls": CONTROLS,
        "engines": OPPONENTS,
        "behavior": {},
        "h2h": {},
    }
    for opponent in OPPONENTS:
        behavior_rows = []
        h2h = {}
        for profile in FULL_PROFILES + DRIFT_PROFILES:
            limit = DRIFT_LIMIT if profile in DRIFT_PROFILES else None
            profile_table = {}
            for control in CONTROLS:
                rows = run_group(binary, opponent, control, profile, limit)
                profile_table[control] = h2h_summary(rows)
                if profile == "gold":
                    behavior_rows.extend(rows)
            h2h[profile] = profile_table
        report["behavior"][opponent] = behavior_summary(behavior_rows)
        report["h2h"][opponent] = h2h
    REPORT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"wrote {REPORT.relative_to(HERE)}")
    for opponent in OPPONENTS:
        cells = []
        for control in CONTROLS:
            cells.append(
                f"{control}={report['h2h'][opponent]['gold'][control]['score']:.3f}"
            )
        print(f"{opponent} gold H2H: " + " ".join(cells))


if __name__ == "__main__":
    main()
