#!/usr/bin/env python3
"""CR-011 Wave 1 DS-1B — offline calibration benchmark driver.

Compiles bench_fortress.cpp with strict C++17 warnings-as-errors, evaluates
CompactFortressBoss ONLY on w0/contracts/calibration.seeds against frozen
controls CR-005/CR-007/CR-008/CR-010, aggregates sanitized behavioral and
head-to-head distributions, and writes calibration_report.json.

No network access, no opponent nicknames, no raw seeds and no raw frames are
written to the report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[6]
HERE = Path(__file__).resolve().parent
W0 = ROOT / "products" / "code_royale" / "experiments" / "cr011" / "w0"
CONTROLS_CPP = W0 / "contracts" / "controls.cpp"
SEEDS_CAL = W0 / "contracts" / "calibration.seeds"
BENCH_SRC = HERE / "bench_fortress.cpp"
HEADER_SRC = HERE / "compact_fortress.hpp"
BUILD_DIR = ROOT / "build" / "cr011" / "w1" / "fortress"
BENCH_BIN = BUILD_DIR / "bench_fortress"

CONTROLS = ["CR005", "CR007", "CR008", "CR010"]
PROFILES = ["gold", "converged"]
DRIFT_PROFILES = ["drift_a", "drift_b"]
DRIFT_SAMPLE_LAYOUTS = 16
DRIFT_SAMPLE_STRIDE = 6


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compile_bench() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        "g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic",
        "-Werror", "-I" + str(W0), str(BENCH_SRC), str(CONTROLS_CPP),
        "-o", str(BENCH_BIN),
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        raise RuntimeError("bench_fortress strict compile failed")


def run_bench(profile: str, control: str, tag: str, sample: int = 0,
              stride: int = 1) -> list[dict]:
    cmd = [
        str(BENCH_BIN), "--seeds", str(SEEDS_CAL), "--profile", profile,
        "--control", control, "--tag", tag,
    ]
    if sample > 0:
        cmd += ["--sample", str(sample), "--stride", str(stride)]
    proc = subprocess.run(cmd, cwd=str(ROOT), text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise RuntimeError("bench_fortress failed")
    rows = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def rnd(value, ndigits: int = 6):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return round(value, ndigits)
    return value


def quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def stats(values: list) -> dict:
    vals = [v for v in values if v is not None]
    if not vals:
        return {"count": 0, "min": None, "max": None, "mean": None,
                "median": None, "p25": None, "p75": None}
    s = sorted(float(v) for v in vals)
    return {
        "count": len(vals),
        "min": rnd(min(vals)),
        "max": rnd(max(vals)),
        "mean": rnd(statistics.fmean(vals)),
        "median": rnd(statistics.median(vals)),
        "p25": rnd(quantile(s, 0.25)),
        "p75": rnd(quantile(s, 0.75)),
    }


def hist(values: list) -> dict:
    counts: dict[str, int] = {}
    for v in values:
        if v is None:
            continue
        key = str(int(v)) if float(v).is_integer() else str(rnd(v))
        counts[key] = counts.get(key, 0) + 1
    def sort_key(kv):
        try:
            return (0, float(kv[0]))
        except ValueError:
            return (1, kv[0])
    return {k: counts[k] for k in sorted(counts, key=sort_key)}


def safe_rate(num, den):
    if not den:
        return None
    return rnd(float(num) / float(den))


def h2h_entry(rows: list[dict]) -> dict:
    if not rows:
        return {"games": 0}
    wins = sum(1 for r in rows if r["outcome"] == "win")
    draws = sum(1 for r in rows if r["outcome"] == "draw")
    losses = sum(1 for r in rows if r["outcome"] == "loss")
    deaths = [r["death_turn"] for r in rows if r["death_turn"] > 0]
    games = len(rows)
    score = (wins + 0.5 * draws) / games
    return {
        "games": games,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "score": rnd(score),
        "score_pct": rnd(100.0 * score, 3),
        "survival_games": games - len(deaths),
        "survival_rate": safe_rate(games - len(deaths), games),
        "mean_own_hp": rnd(statistics.fmean([r["own_hp"] for r in rows])),
        "mean_enemy_hp": rnd(statistics.fmean([r["enemy_hp"] for r in rows])),
        "mean_hp_diff": rnd(statistics.fmean(
            [r["own_hp"] - r["enemy_hp"] for r in rows])),
        "mean_terminal_turn": rnd(statistics.fmean(
            [r["terminal_turn"] for r in rows])),
        "median_death_turn": (rnd(statistics.median(deaths))
                              if deaths else None),
        "mean_purchases": rnd(statistics.fmean(
            [r["purchases_accepted_total"] for r in rows])),
        "median_purchases": rnd(statistics.median(
            [r["purchases_accepted_total"] for r in rows])),
        "mean_late_useful_batches": rnd(statistics.fmean(
            [r["late_knight_batches_useful"] for r in rows])),
        "mean_knight_contact_damage": rnd(statistics.fmean(
            [r["knight_contact_damage_total"] for r in rows])),
    }


def behavior_aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {}
    full = [r for r in rows if r["death_turn"] == 0]
    edges = []
    largest_edges = []
    for r in rows:
        e = r["tower_triple_edges"]
        edges.extend(e)
        if e:
            largest_edges.append(max(e))
    moves_actions = sum(r["move_actions"] for r in rows)
    queen_actions = sum(r["queen_actions"] for r in rows)
    late_exposed = sum(r["late_exposed_turns"] for r in rows)
    late_purchases = sum(r["late_purchases_accepted"] for r in rows)
    out = {
        "games": len(rows),
        "full_horizon_games": len(full),
        "death_games": len(rows) - len(full),
        "death_turn": stats([r["death_turn"] for r in rows if r["death_turn"] > 0]),
        "opening_cadence": {
            "first_mine_project_turn": {
                **stats([r["first_mine_project_turn"] for r in rows]),
                "hist": hist([r["first_mine_project_turn"] for r in rows]),
                "rate_t1": safe_rate(
                    sum(1 for r in rows if r["first_mine_project_turn"] == 1),
                    len(rows)),
            },
            "first_mine_build_turn": {
                **stats([r["first_mine_build_turn"] for r in rows]),
                "hist": hist([r["first_mine_build_turn"] for r in rows]),
                "rate_t1": safe_rate(
                    sum(1 for r in rows if r["first_mine_build_turn"] == 1),
                    len(rows)),
            },
            "first_knight_barracks_turn": {
                **stats([r["first_knight_barracks_turn"] for r in rows]),
                "hist": hist([r["first_knight_barracks_turn"] for r in rows]),
                "rate_t9_13": safe_rate(
                    sum(1 for r in rows
                        if 9 <= r["first_knight_barracks_turn"] <= 13),
                    len(rows)),
            },
            "first_valid_train_turn": {
                **stats([r["first_train_turn"] for r in rows]),
                "hist": hist([r["first_train_turn"] for r in rows]),
                "rate_t10_14": safe_rate(
                    sum(1 for r in rows if 10 <= r["first_train_turn"] <= 14),
                    len(rows)),
            },
            "first_tower_turn": {
                **stats([r["first_tower_turn"] for r in rows]),
                "hist": hist([r["first_tower_turn"] for r in rows]),
                "rate_t13_18": safe_rate(
                    sum(1 for r in rows if 13 <= r["first_tower_turn"] <= 18),
                    len(rows)),
            },
        },
        "moves": {
            "moves_t1_20": {
                **stats([r["moves_t1_20"] for r in rows]),
                "hist": hist([r["moves_t1_20"] for r in rows]),
                "rate_8_to_14": safe_rate(
                    sum(1 for r in rows if 8 <= r["moves_t1_20"] <= 14),
                    len(rows)),
            },
            "move_actions": stats([r["move_actions"] for r in rows]),
            "queen_actions": stats([r["queen_actions"] for r in rows]),
            "explicit_move_share": safe_rate(moves_actions, queen_actions),
            "build_actions": stats([r["build_actions"] for r in rows]),
            "wait_actions": stats([r["wait_actions"] for r in rows]),
        },
        "tower_geometry": {
            "first_three_tower_edges": stats(edges),
            "edge_count": len(edges),
            "rate_edge_230_350": safe_rate(
                sum(1 for e in edges if 230 <= e <= 350), len(edges)),
            "largest_edge": stats(largest_edges),
            "rate_largest_under_450": safe_rate(
                sum(1 for e in largest_edges if e < 450), len(largest_edges)),
            "tower_new_builds": stats([r["tower_new_builds"] for r in rows]),
            "tower_repair_builds": stats(
                [r["tower_repair_builds"] for r in rows]),
            "connected_defense_share": stats(
                [r["connected_defense_share"] for r in rows
                 if r["connected_defense_share"] >= 0]),
        },
        "production": {
            "total_valid_purchases": {
                **stats([r["purchases_accepted_total"] for r in rows]),
                "hist": hist([r["purchases_accepted_total"] for r in rows]),
            },
            "knight_purchases_total": sum(
                r["knight_purchases_accepted"] for r in rows),
            "archer_or_giant_purchases_total": sum(
                r["giant_purchases_accepted"] for r in rows),
            "knight_batches_spawned_total": sum(
                r["knight_batches_spawned"] for r in rows),
            "engagements_total": sum(r["engagements_total"] for r in rows),
            "knight_contact_damage_total": sum(
                r["knight_contact_damage_total"] for r in rows),
            "useful_knight_batch_rate": stats(
                [r["useful_knight_batch_rate"] for r in rows
                 if r["useful_knight_batch_rate"] >= 0]),
            "pressure_active_turns": stats(
                [r["pressure_active_turns"] for r in rows]),
            "pressure_gap_turns": stats(
                [r["pressure_gap_turns"] for r in rows]),
            "full_horizon_total_valid_purchases": {
                **stats([r["purchases_accepted_total"] for r in full]),
                "hist": hist([r["purchases_accepted_total"] for r in full]),
            },
        },
        "late_pressure": {
            "late_purchases_accepted": {
                **stats([r["late_purchases_accepted"] for r in rows]),
                "hist": hist([r["late_purchases_accepted"] for r in rows]),
            },
            "late_purchases_per_exposed_turn": safe_rate(
                late_purchases, late_exposed),
            "late_knight_batches_spawned_total": sum(
                r["late_knight_batches_spawned"] for r in rows),
            "late_knight_batches_useful_total": sum(
                r["late_knight_batches_useful"] for r in rows),
            "late_knight_contact_damage_total": sum(
                r["late_knight_contact_damage"] for r in rows),
            "late_unproductive_purchases_total": sum(
                r["late_unproductive_purchases"] for r in rows),
            "full_horizon_games": len(full),
            "full_horizon_with_late_purchase_rate": safe_rate(
                sum(1 for r in full if r["late_purchases_accepted"] > 0),
                len(full)),
            "full_horizon_with_late_spawn_rate": safe_rate(
                sum(1 for r in full
                    if r["late_knight_batches_spawned"] > 0),
                len(full)),
            "full_horizon_with_late_useful_rate": safe_rate(
                sum(1 for r in full if r["late_knight_batches_useful"] > 0),
                len(full)),
            "full_horizon_with_late_contact_rate": safe_rate(
                sum(1 for r in full
                    if r["late_knight_contact_damage"] > 0),
                len(full)),
            "full_horizon_median_late_purchases": (
                rnd(statistics.median(
                    [r["late_purchases_accepted"] for r in full]))
                if full else None),
        },
        "economy_recovery": {
            "mine_new_builds": stats([r["mine_new_builds"] for r in rows]),
            "mine_upgrade_builds": stats(
                [r["mine_upgrade_builds"] for r in rows]),
            "mine_loss_events_total": sum(
                r["mine_loss_events"] for r in rows),
            "mine_loss_events": stats(
                [r["mine_loss_events"] for r in rows]),
            "games_with_mine_loss_rate": safe_rate(
                sum(1 for r in rows if r["mine_loss_events"] > 0), len(rows)),
            "mine_loss_count_total": sum(r["mine_loss_count"] for r in rows),
            "raid_recoveries_completed_total": sum(
                r["raid_recoveries_completed"] for r in rows),
            "raid_recoveries_pending_total": sum(
                r["raid_recoveries_pending"] for r in rows),
            "raid_recovery_turns_completed_total": sum(
                r["raid_recovery_turns_total"] for r in rows),
            "raid_recovery_turns_max": (
                max((r["raid_recovery_turns_max"] for r in rows
                     if r["raid_recovery_turns_max"] >= 0), default=None)),
            "protected_income_total": stats(
                [r["protected_income_total"] for r in rows]),
            "exposed_income_total": stats(
                [r["exposed_income_total"] for r in rows]),
            "protected_income_share": stats(
                [r["protected_income_share"] for r in rows
                 if r["protected_income_share"] >= 0]),
            "turns_zero_protected_income": stats(
                [r["turns_zero_protected_income"] for r in rows]),
            "turns_zero_protected_income_share": safe_rate(
                sum(r["turns_zero_protected_income"] for r in rows),
                queen_actions),
            "turns_protected_under_2": stats(
                [r["turns_protected_under_2"] for r in rows]),
            "final_gold": stats([r["final_gold"] for r in rows]),
            "remaining_mine_gold": stats(
                [r["remaining_mine_gold"] for r in rows]),
        },
        "legality": {
            "build_on_touch_violations_total": sum(
                r["build_on_touch_violations"] for r in rows),
            "knight_only_violations_total": sum(
                r["knight_only_violations"] for r in rows),
            "format_errors_total": sum(
                r["format_errors"] for r in rows),
            "warnings_own_total": sum(r["warnings_own"] for r in rows),
            "faults_own_total": sum(r["faults_own"] for r in rows),
            "warnings_control_total": sum(
                r["warnings_control"] for r in rows),
            "faults_control_total": sum(r["faults_control"] for r in rows),
        },
    }
    return out


def build_report(rows_cal: list[dict], rows_drift: list[dict],
                 quick: bool) -> dict:
    # H2H by profile/control.
    h2h = {}
    for profile in PROFILES:
        prof_out = {}
        prof_rows = []
        for control in CONTROLS:
            rs = [r for r in rows_cal
                  if r["profile"] == profile and r["control"] == control]
            prof_out[control] = h2h_entry(rs)
            prof_rows.extend(rs)
        prof_out["ALL_CONTROLS"] = h2h_entry(prof_rows)
        h2h[profile] = prof_out
    for profile in DRIFT_PROFILES:
        prof_out = {}
        prof_rows = []
        for control in CONTROLS:
            rs = [r for r in rows_drift
                  if r["profile"] == profile and r["control"] == control]
            prof_out[control] = h2h_entry(rs)
            prof_rows.extend(rs)
        prof_out["ALL_CONTROLS"] = h2h_entry(prof_rows)
        h2h[profile + "_sample"] = prof_out

    behavior_rows = [r for r in rows_cal if r["profile"] in PROFILES]
    behavior = behavior_aggregate(behavior_rows)
    drift_behavior = behavior_aggregate(
        [r for r in rows_drift if r["profile"] in DRIFT_PROFILES])

    by_control = {}
    for control in CONTROLS:
        rs = [r for r in behavior_rows if r["control"] == control]
        if not rs:
            continue
        full = [r for r in rs if r["death_turn"] == 0]
        by_control[control] = {
            "games": len(rs),
            "first_knight_barracks_turn_median": rnd(statistics.median(
                [r["first_knight_barracks_turn"] for r in rs])),
            "first_valid_train_turn_median": rnd(statistics.median(
                [r["first_train_turn"] for r in rs])),
            "first_tower_turn_median": rnd(statistics.median(
                [r["first_tower_turn"] for r in rs])),
            "moves_t1_20_median": rnd(statistics.median(
                [r["moves_t1_20"] for r in rs])),
            "explicit_move_share": safe_rate(
                sum(r["move_actions"] for r in rs),
                sum(r["queen_actions"] for r in rs)),
            "total_valid_purchases_median": rnd(statistics.median(
                [r["purchases_accepted_total"] for r in rs])),
            "full_horizon_games": len(full),
            "full_horizon_purchases_median": (
                rnd(statistics.median(
                    [r["purchases_accepted_total"] for r in full]))
                if full else None),
            "mine_new_builds_median": rnd(statistics.median(
                [r["mine_new_builds"] for r in rs])),
            "tower_triple_edges_median": rnd(statistics.median(
                [e for r in rs for e in r["tower_triple_edges"]]
                or [0.0])),
            "turns_zero_protected_income_median": rnd(statistics.median(
                [r["turns_zero_protected_income"] for r in rs])),
            "late_useful_batches_total": sum(
                r["late_knight_batches_useful"] for r in rs),
            "knight_contact_damage_total": sum(
                r["knight_contact_damage_total"] for r in rs),
        }

    legality = behavior.get("legality", {})
    report = {
        "schema": "cr011.w1.fortress.calibration_report.v1",
        "generated_by": "products/code_royale/experiments/cr011/w1/fortress/run_bench.py",
        "offline_only": True,
        "source": {
            "policy": "CompactFortressBoss",
            "header": "compact_fortress.hpp",
            "header_sha256": sha256_file(HEADER_SRC),
            "bench_sha256": sha256_file(BENCH_SRC),
        },
        "split": {
            "name": "calibration",
            "path": "products/code_royale/experiments/cr011/w0/contracts/calibration.seeds",
            "layouts": 96 if not quick else 8,
            "seeds_sha256": sha256_file(SEEDS_CAL),
            "dev_or_holdout_used": False,
        },
        "evaluation": {
            "mode": "quick" if quick else "full_calibration",
            "profiles": PROFILES if not quick else ["gold"],
            "drift_sanity_profiles": [] if quick else DRIFT_PROFILES,
            "drift_sample_layouts": 0 if quick else DRIFT_SAMPLE_LAYOUTS,
            "drift_sample_stride": DRIFT_SAMPLE_STRIDE,
            "controls": CONTROLS,
            "seats": [0, 1],
            "matrix_games": len(rows_cal),
            "drift_sample_games": len(rows_drift),
        },
        "h2h": h2h,
        "behavior": behavior,
        "drift_sanity_behavior": drift_behavior,
        "by_control_behavior": by_control,
    }
    report["sanity"] = {
        "own_warning_or_fault_or_violation_total": (
            legality.get("build_on_touch_violations_total", 0) +
            legality.get("knight_only_violations_total", 0) +
            legality.get("format_errors_total", 0) +
            legality.get("warnings_own_total", 0) +
            legality.get("faults_own_total", 0)),
        "archer_or_giant_purchases_total": behavior.get(
            "production", {}).get("archer_or_giant_purchases_total", 0),
        "build_only_on_touch_enforced": True,
        "knight_only_enforced": True,
    }
    return report


def print_summary(report: dict) -> None:
    print("== H2H score by profile/control ==")
    for profile, controls in report["h2h"].items():
        for control, entry in controls.items():
            if control == "ALL_CONTROLS" or entry.get("games", 0) == 0:
                continue
            print(f"{profile:18s} {control:6s} games={entry['games']:4d} "
                  f"score={entry['score_pct']:6.2f}% "
                  f"surv={entry['survival_games']:4d} "
                  f"mean_hp={entry['mean_own_hp']:5.1f}/"
                  f"{entry['mean_enemy_hp']:5.1f}")
    b = report["behavior"]
    print("== Behavior (Gold+Converged calibration, all controls) ==")
    for key, label in [
        ("first_mine_project_turn", "first_mine_project_turn"),
        ("first_mine_build_turn", "first_mine_build_turn"),
        ("first_knight_barracks_turn", "first_knight_barracks_turn"),
        ("first_valid_train_turn", "first_valid_train_turn"),
        ("first_tower_turn", "first_tower_turn"),
    ]:
        op = b["opening_cadence"][key]
        print(f"{label:28s} median={op['median']} p25={op['p25']} "
              f"p75={op['p75']}")
    print("moves_t1_20 median", b["moves"]["moves_t1_20"]["median"],
          "move_share", b["moves"]["explicit_move_share"])
    print("edge median", b["tower_geometry"]["first_three_tower_edges"]["median"],
          "largest_edge median",
          b["tower_geometry"]["largest_edge"]["median"],
          "rate_largest<450", b["tower_geometry"]["rate_largest_under_450"])
    print("purchases median", b["production"]["total_valid_purchases"]["median"],
          "full_horizon_median",
          b["production"]["full_horizon_total_valid_purchases"]["median"])
    print("legality", b["legality"], "sanity", report["sanity"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "calibration_report.json"))
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--no-compile", action="store_true")
    args = ap.parse_args()

    if not args.no_compile:
        compile_bench()

    rows_cal: list[dict] = []
    rows_drift: list[dict] = []
    if args.quick:
        for control in CONTROLS:
            rows_cal.extend(run_bench("gold", control, "calibration",
                                      sample=8, stride=12))
    else:
        for profile in PROFILES:
            for control in CONTROLS:
                rows_cal.extend(run_bench(profile, control, "calibration"))
        for profile in DRIFT_PROFILES:
            for control in CONTROLS:
                rows_drift.extend(run_bench(
                    profile, control, "drift_sanity",
                    sample=DRIFT_SAMPLE_LAYOUTS,
                    stride=DRIFT_SAMPLE_STRIDE))

    report = build_report(rows_cal, rows_drift, args.quick)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2, allow_nan=False, sort_keys=True) + "\n"
    out_path.write_text(text, encoding="utf-8")
    print_summary(report)
    print("wrote", out_path)
    sanity = report["sanity"]
    if sanity["own_warning_or_fault_or_violation_total"] != 0:
        print("FAIL: legality/warning/fault/violation checks", file=sys.stderr)
        return 1
    if sanity["archer_or_giant_purchases_total"] != 0:
        print("FAIL: non-Knight purchases detected", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
