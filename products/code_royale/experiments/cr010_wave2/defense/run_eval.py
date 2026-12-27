"""Offline CR-010 Wave 2 defense variant evaluation.

Uses only products/code_royale/experiments/cr009/dev.seeds (48 layouts x 2
seats). Compiles eval.cpp with strict warnings into build/cr010_wave2/defense/
and evaluates every named variant against:
  * the CR-009 panel scripts (empress, rampart, grow, wall, blitz) under
    liveGold and converged birth-pass profiles;
  * direct head-to-head references CR-005/CR-007/CR-008/CR-009 under liveGold;
  * the independent empress_fortress opponent under liveGold.
Writes raw rows to build/ (ignored) and the non-compensatory summary table to
results.csv in this directory.
"""
import argparse
import concurrent.futures
import csv
import io
import itertools
import math
import statistics
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build" / "cr010_wave2" / "defense"
SEEDS_PATH = HERE.parents[1] / "cr009" / "dev.seeds"
PANEL = ["empress", "rampart", "grow", "wall", "blitz"]
REFS = ["cr005", "cr007", "cr008", "cr009"]
CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]

VARIANTS = [
    "baseline",
    "h3_floor2_inc2",
    "h3_floor2_inc3",
    "h3_floor3_inc3",
    "h3_danger2_220",
    "h4_ignore_weak2",
    "h4_compact350",
    "h4_cap4_180",
    "h4_cap6_180",
    "h3h4_floor2_cap6",
    "h3h4_floor2_cap4",
    "h3h4_floor2_ignoreweak2",
]

INT_FIELDS = {
    "seed", "seat", "turns", "own_hp", "enemy_hp", "early", "late",
    "initial_hp", "warnings", "faults", "orders", "batches", "knights",
    "giants", "archers", "hits", "gold", "late_k", "late_requests",
    "max_move_streak", "move_turns", "first_tower", "peak_towers", "peak_bars",
}

SUMMARY_COLUMNS = [
    "variant", "n_panel_live",
    "panel_score_live", "panel_gain_pp_live",
    "empress_score_live", "empress_gain_pp_live",
    "worst_subgroup_gain_pp_live",
    "enemy_hp_delta_live", "enemy_hp_delta_empress_live",
    "late_k_ratio_live", "late_k_ratio_empress_live",
    "panel_score_conv", "panel_gain_pp_conv",
    "empress_score_conv", "empress_gain_pp_conv",
    "worst_subgroup_gain_pp_conv",
    "enemy_hp_delta_conv", "enemy_hp_delta_empress_conv",
    "late_k_ratio_conv", "late_k_ratio_empress_conv",
    "h2h_cr005_score", "h2h_cr007_score", "h2h_cr008_score", "h2h_cr009_score",
    "empress_fortress_score", "empress_fortress_gain_pp",
    "empress_fortress_late_k_ratio", "empress_fortress_late_request_ratio",
    "early_deaths_live", "base_early_deaths_live",
    "late_deaths_live", "base_late_deaths_live",
    "move_streak_mean_live", "move_streak_max_live",
    "base_move_streak_mean_live", "base_move_streak_max_live",
    "warnings", "faults",
    "enemy_hp_ok", "late_k_ok", "passes_noncompensatory",
]


def seeds():
    return [int(x) for x in SEEDS_PATH.read_text().split()]


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [*CXX, str(HERE / "eval.cpp"), "-o", str(BUILD / "eval")], check=True
    )


def make_jobs(seed_list, variants):
    jobs = []
    for variant in variants:
        for profile in ("gold", "converged"):
            for opp in PANEL:
                for seed, seat in itertools.product(seed_list, (0, 1)):
                    jobs.append(f"{seed} {seat} {variant} {opp} {profile}\n")
        for seed, seat, opp in itertools.product(seed_list, (0, 1), REFS):
            jobs.append(f"{seed} {seat} {variant} {opp} gold\n")
        for seed, seat in itertools.product(seed_list, (0, 1)):
            jobs.append(f"{seed} {seat} {variant} empress_fortress gold\n")
    return jobs


def run_chunk(lines):
    return subprocess.check_output([str(BUILD / "eval")], input="".join(lines), text=True)


def parse_rows(outputs):
    lines = []
    for output in outputs:
        chunk_lines = output.splitlines()
        if not chunk_lines:
            continue
        if not lines:
            lines.append(chunk_lines[0])
        lines.extend(chunk_lines[1:])
    rows = []
    reader = csv.DictReader(lines)
    for raw in reader:
        row = {}
        for key, value in raw.items():
            if key in ("variant", "mode", "profile", "opponent"):
                row[key] = value
            elif key == "score":
                row[key] = float(value)
            elif key in INT_FIELDS:
                row[key] = int(value)
            else:
                raise ValueError(f"unexpected column {key}")
        rows.append(row)
    return rows


def key(row):
    return (row["mode"], row["profile"], row["seed"], row["seat"], row["opponent"])


def mean(xs):
    return statistics.fmean(xs) if xs else 0.0


def gain_pp(cand_rows, base_map):
    common = [(r, base_map[key(r)]) for r in cand_rows if key(r) in base_map]
    if not common:
        return None
    return mean([c["score"] - b["score"] for c, b in common]) * 100.0


def enemy_delta(cand_rows, base_map):
    common = [(r, base_map[key(r)]) for r in cand_rows if key(r) in base_map]
    if not common:
        return None
    return mean([c["enemy_hp"] - b["enemy_hp"] for c, b in common])


def late_metrics(cand_rows, base_map, field):
    common = [
        (r, base_map[key(r)]) for r in cand_rows
        if key(r) in base_map and r["turns"] > 180 and base_map[key(r)]["turns"] > 180
    ]
    exp_c = sum(r["turns"] - 180 for r, _ in common)
    exp_b = sum(b["turns"] - 180 for _, b in common)
    val_c = sum(r[field] for r, _ in common)
    val_b = sum(b[field] for _, b in common)
    rate_c = val_c / exp_c if exp_c > 0 else None
    rate_b = val_b / exp_b if exp_b > 0 else None
    ratio = rate_c / rate_b if rate_c is not None and rate_b else None
    return ratio, val_c, val_b, exp_c, exp_b


def subgroup_gains(cand_rows, base_map):
    groups = []
    for opp in PANEL:
        groups.append(("opp:" + opp, [r for r in cand_rows if r["opponent"] == opp]))
    for seat in (0, 1):
        groups.append((f"seat{seat}", [r for r in cand_rows if r["seat"] == seat]))
    for name, lo, hi in (("hp25_45", 25, 45), ("hp50_70", 50, 70), ("hp75_100", 75, 100)):
        groups.append((name, [r for r in cand_rows if lo <= r["initial_hp"] <= hi]))
    gains = [gain_pp(rows, base_map) for _, rows in groups if rows]
    return min(g for g in gains if g is not None)


def summarize(rows, variants):
    by_variant = {v: [r for r in rows if r["variant"] == v] for v in variants}
    base_rows = by_variant["baseline"]
    base_map = {key(r): r for r in base_rows}
    summaries = []
    for variant in variants:
        vr = by_variant[variant]
        def panel(profile):
            return [r for r in vr if r["mode"] == "panel" and r["profile"] == profile]
        gold = panel("gold")
        conv = panel("converged")
        emp_gold = [r for r in gold if r["opponent"] == "empress"]
        emp_conv = [r for r in conv if r["opponent"] == "empress"]
        base_gold = [r for r in base_rows if r["mode"] == "panel" and r["profile"] == "gold"]
        base_emp_gold = [r for r in base_gold if r["opponent"] == "empress"]

        late_gold, _, _, _, _ = late_metrics(gold, base_map, "late_k")
        late_gold_emp, _, _, _, _ = late_metrics(emp_gold, base_map, "late_k")
        late_conv, _, _, _, _ = late_metrics(conv, base_map, "late_k")
        late_conv_emp, _, _, _, _ = late_metrics(emp_conv, base_map, "late_k")

        h2h = {}
        for ref in REFS:
            hrows = [
                r for r in vr
                if r["mode"] == "h2h" and r["profile"] == "gold" and r["opponent"] == ref
            ]
            h2h[ref] = mean([r["score"] for r in hrows])

        ef = [r for r in vr if r["mode"] == "indep" and r["profile"] == "gold"]
        ef_base = [r for r in base_rows if r["mode"] == "indep" and r["profile"] == "gold"]
        ef_late_k, _, _, _, _ = late_metrics(ef, base_map, "late_k")
        ef_late_req, _, _, _, _ = late_metrics(ef, base_map, "late_requests")

        enemy_live = enemy_delta(gold, base_map)
        enemy_live_emp = enemy_delta(emp_gold, base_map)
        enemy_conv = enemy_delta(conv, base_map)
        enemy_conv_emp = enemy_delta(emp_conv, base_map)
        enemy_hp_ok = all(
            x is not None and x <= 0.0
            for x in (enemy_live, enemy_live_emp, enemy_conv, enemy_conv_emp)
        )
        late_k_ok = all(
            x is not None and x >= threshold
            for x, threshold in (
                (late_gold, 0.95), (late_gold_emp, 0.90),
                (late_conv, 0.95), (late_conv_emp, 0.90),
            )
        )
        record = {
            "variant": variant,
            "n_panel_live": len(gold),
            "panel_score_live": mean([r["score"] for r in gold]),
            "panel_gain_pp_live": gain_pp(gold, base_map),
            "empress_score_live": mean([r["score"] for r in emp_gold]),
            "empress_gain_pp_live": gain_pp(emp_gold, base_map),
            "worst_subgroup_gain_pp_live": subgroup_gains(gold, base_map),
            "enemy_hp_delta_live": enemy_live,
            "enemy_hp_delta_empress_live": enemy_live_emp,
            "late_k_ratio_live": late_gold,
            "late_k_ratio_empress_live": late_gold_emp,
            "panel_score_conv": mean([r["score"] for r in conv]),
            "panel_gain_pp_conv": gain_pp(conv, base_map),
            "empress_score_conv": mean([r["score"] for r in emp_conv]),
            "empress_gain_pp_conv": gain_pp(emp_conv, base_map),
            "worst_subgroup_gain_pp_conv": subgroup_gains(conv, base_map),
            "enemy_hp_delta_conv": enemy_conv,
            "enemy_hp_delta_empress_conv": enemy_conv_emp,
            "late_k_ratio_conv": late_conv,
            "late_k_ratio_empress_conv": late_conv_emp,
            "h2h_cr005_score": h2h["cr005"],
            "h2h_cr007_score": h2h["cr007"],
            "h2h_cr008_score": h2h["cr008"],
            "h2h_cr009_score": h2h["cr009"],
            "empress_fortress_score": mean([r["score"] for r in ef]),
            "empress_fortress_gain_pp": gain_pp(ef, base_map),
            "empress_fortress_late_k_ratio": ef_late_k,
            "empress_fortress_late_request_ratio": ef_late_req,
            "early_deaths_live": sum(r["early"] for r in gold),
            "base_early_deaths_live": sum(r["early"] for r in base_gold),
            "late_deaths_live": sum(r["late"] for r in gold),
            "base_late_deaths_live": sum(r["late"] for r in base_gold),
            "move_streak_mean_live": mean([r["max_move_streak"] for r in gold]),
            "move_streak_max_live": max((r["max_move_streak"] for r in gold), default=0),
            "base_move_streak_mean_live": mean([r["max_move_streak"] for r in base_gold]),
            "base_move_streak_max_live": max((r["max_move_streak"] for r in base_gold), default=0),
            "warnings": sum(r["warnings"] for r in vr),
            "faults": sum(r["faults"] for r in vr),
            "enemy_hp_ok": int(enemy_hp_ok),
            "late_k_ok": int(late_k_ok),
            "passes_noncompensatory": int(enemy_hp_ok and late_k_ok),
        }
        summaries.append(record)
    return summaries


def fmt(value, digits=4):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--workers", type=int, default=8)
    cli.add_argument("--only", default="", help="comma-separated subset (baseline always included)")
    cli.add_argument("--raw-out", default=str(BUILD / "games.csv"))
    cli.add_argument("--summary-out", default=str(HERE / "results.csv"))
    cli.add_argument("--skip-build", action="store_true")
    args = cli.parse_args()
    if not args.skip_build:
        build()
    variants = list(VARIANTS)
    if args.only:
        chosen = [v.strip() for v in args.only.split(",") if v.strip()]
        unknown = [v for v in chosen if v not in VARIANTS]
        if unknown:
            raise SystemExit(f"unknown variants: {unknown}")
        variants = ["baseline"] + [v for v in VARIANTS if v in chosen and v != "baseline"]
    jobs = make_jobs(seeds(), variants)
    start = time.perf_counter()
    chunks = [jobs[i:i + 48] for i in range(0, len(jobs), 48)]
    outputs = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for output in pool.map(run_chunk, chunks):
            outputs.append(output)
    rows = parse_rows(outputs)
    if len(rows) != len(jobs):
        raise RuntimeError(f"expected {len(jobs)} rows, got {len(rows)}")
    elapsed = time.perf_counter() - start
    raw_path = Path(args.raw_out)
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    with raw_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    summary = summarize(rows, variants)
    summary_path = Path(args.summary_out)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for record in summary:
            writer.writerow({k: (fmt(v, 6) if isinstance(v, float) else v) for k, v in record.items()})
    print(f"wrote {len(rows)} raw rows to {raw_path}")
    print(f"wrote {len(summary)} summary rows to {summary_path}")
    print(f"{len(jobs)} games in {elapsed:.2f}s ({len(jobs) / elapsed:.0f} games/s)")
    for record in summary:
        print(
            f"{record['variant']:26s} "
            f"gain={fmt(record['panel_gain_pp_live'], 2):>7s} "
            f"emp={fmt(record['empress_gain_pp_live'], 2):>7s} "
            f"eHP={fmt(record['enemy_hp_delta_live'], 2):>6s} "
            f"eHPemp={fmt(record['enemy_hp_delta_empress_live'], 2):>6s} "
            f"lateK={fmt(record['late_k_ratio_live'], 3):>5s} "
            f"lateKemp={fmt(record['late_k_ratio_empress_live'], 3):>5s} "
            f"h2h005={fmt(record['h2h_cr005_score'], 3):>5s} "
            f"h2h007={fmt(record['h2h_cr007_score'], 3):>5s} "
            f"pass={record['passes_noncompensatory']}"
        )


if __name__ == "__main__":
    main()
