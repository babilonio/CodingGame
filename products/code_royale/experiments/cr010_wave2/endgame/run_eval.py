"""Offline dev-only evaluator for CR-010 Wave 2 endgame H5/H6 variants.

Builds `build/cr010_wave2/endgame/eval` with strict C++17 warnings, runs all
variants against the CR-009 development panel/opponents under liveGold and
converged physics, writes the full per-game rows to ignored build storage and
writes the required non-compensatory summary to results.csv.

Only products/code_royale/experiments/cr009/dev.seeds is read; holdout seeds
are never touched.
"""
import argparse
import concurrent.futures
import csv
import itertools
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build" / "cr010_wave2" / "endgame"
CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
PANEL = ["empress", "rampart", "grow", "wall", "blitz"]
REFS = ["42109365", "cr007", "cr008", "cr009"]
INDEPENDENT = ["empress_fortress"]
VARIANTS = [
    "baseline",
    "h5_prod400",
    "h5_prod480",
    "h5_trail400stop",
    "h5_cond400stop",
    "h6_180_newonly",
    "h6_180_both",
    "h6_165_both",
    "h6_195_clock205",
    "combo_trail400_h6_195clock",
    "combo_trail400_h6_180both",
    "combo_trail400_h6_180new",
]


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    subprocess.run([*CXX, str(HERE / "eval.cpp"), "-o", str(BUILD / "eval")], check=True)


def seeds():
    values = [int(x) for x in (ROOT / "products/code_royale/experiments/cr009/dev.seeds").read_text().split()]
    assert len(values) == 48 and len(set(values)) == 48
    return values


def hp(seed):
    return 25 + 5 * ((((seed ^ 0x5deece66d) * 0x5deece66d + 11) % (1 << 48)) >> 44)


def jobs(variants):
    rows = []
    seed_list = seeds()
    for v in variants:
        for seed, seat, opp in itertools.product(seed_list, (0, 1), PANEL):
            for profile in ("gold", "converged"):
                rows.append(f"panel {seed} {seat} {opp} {v} {profile}\n")
        for seed, seat, ref in itertools.product(seed_list, (0, 1), REFS):
            rows.append(f"h2h {seed} {seat} {ref} {v} gold\n")
        for seed, seat, opp in itertools.product(seed_list, (0, 1), INDEPENDENT):
            rows.append(f"opp {seed} {seat} {opp} {v} gold\n")
    return rows


def run_chunk(lines):
    return subprocess.check_output([str(BUILD / "eval")], input="".join(lines), text=True)


def run_games(variants, workers):
    lines = jobs(variants)
    chunks = [lines[i:i + 144] for i in range(0, len(lines), 144)]
    header = None
    out_rows = []
    start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for result in pool.map(run_chunk, chunks):
            rows = list(csv.reader(result.splitlines()))
            if not rows:
                continue
            if header is None:
                header = rows[0]
            elif rows[0] != header:
                raise RuntimeError("evaluator header changed between chunks")
            out_rows.extend(rows[1:])
    elapsed = time.perf_counter() - start
    raw_path = BUILD / "raw.csv"
    with raw_path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(out_rows)
    print(f"ran {len(out_rows)} games in {elapsed:.2f}s ({len(out_rows)/elapsed:.0f} games/s); raw -> {raw_path}")
    return [dict(zip(header, row)) for row in out_rows]


def num(row, key):
    return float(row[key])


def compute(rows, variants):
    by_var = {}
    for row in rows:
        by_var.setdefault(row["variant"], []).append(row)
    base_panel = {
        (r["profile"], int(r["seed"]), int(r["seat"]), r["opponent"]): r
        for r in by_var["baseline"] if r["mode"] == "panel"
    }
    base_opp = {
        (int(r["seed"]), int(r["seat"]), r["opponent"]): r
        for r in by_var["baseline"] if r["mode"] == "opp"
    }

    def panel_gain_stats(pairs):
        gains = [num(v, "score") - num(b, "score") for v, b in pairs]
        return statistics.mean(gains) if gains else 0.0

    def retention(pairs, field="late_k"):
        # Both baseline and variant must reach T181 (CR-009 pressure definition).
        base_exp = var_exp = base_late = var_late = 0
        for v, b in pairs:
            bt, vt = int(b["turns"]), int(v["turns"])
            if min(bt, vt) <= 180:
                continue
            base_exp += bt - 180
            var_exp += vt - 180
            base_late += int(b[field])
            var_late += int(v[field])
        if not (base_late and var_exp and base_exp):
            return 0.0
        return (var_late / var_exp) / (base_late / base_exp)

    def enemy_delta(pairs):
        vals = [num(v, "enemy_hp") - num(b, "enemy_hp") for v, b in pairs]
        return statistics.mean(vals) if vals else 0.0

    def filtered_retention(panel_rows, predicate=None, field="late_k"):
        pairs = []
        for r in panel_rows:
            if predicate and not predicate(r):
                continue
            key = (r["profile"], int(r["seed"]), int(r["seat"]), r["opponent"])
            pairs.append((r, base_panel[key]))
        return retention(pairs, field)

    def filtered_enemy_delta(panel_rows, predicate=None):
        pairs = []
        for r in panel_rows:
            if predicate and not predicate(r):
                continue
            key = (r["profile"], int(r["seed"]), int(r["seat"]), r["opponent"])
            pairs.append((r, base_panel[key]))
        return enemy_delta(pairs)

    summary = []
    for v in variants:
        vr = by_var[v]
        panel_gold = [r for r in vr if r["mode"] == "panel" and r["profile"] == "gold"]
        panel_conv = [r for r in vr if r["mode"] == "panel" and r["profile"] == "converged"]

        def panel_block(rows_p, profile):
            pairs = [(r, base_panel[(profile, int(r["seed"]), int(r["seat"]), r["opponent"])]) for r in rows_p]
            score_v = statistics.mean(num(r, "score") for r in rows_p)
            score_b = statistics.mean(num(b, "score") for _, b in pairs)
            wins_v = statistics.mean(num(r, "score") == 1.0 for r in rows_p)
            wins_b = statistics.mean(num(b, "score") == 1.0 for _, b in pairs)
            return {
                "score": score_v,
                "gain": panel_gain_stats(pairs),
                "base_score": score_b,
                "wins": wins_v,
                "base_wins": wins_b,
                "pairs": pairs,
            }

        g = panel_block(panel_gold, "gold")
        c = panel_block(panel_conv, "converged")

        def subgroup_gain(pairs, pred):
            sub = [(v, b) for v, b in pairs if pred(v)]
            return panel_gain_stats(sub)

        subgroups = {}
        subgroups["empress"] = subgroup_gain(g["pairs"], lambda r: r["opponent"] == "empress")
        for opp in PANEL:
            subgroups[opp] = subgroup_gain(g["pairs"], lambda r, o=opp: r["opponent"] == o)
        subgroups["non_boss"] = subgroup_gain(g["pairs"], lambda r: r["opponent"] != "empress")
        subgroups["seat0"] = subgroup_gain(g["pairs"], lambda r: int(r["seat"]) == 0)
        subgroups["seat1"] = subgroup_gain(g["pairs"], lambda r: int(r["seat"]) == 1)
        subgroups["hp_low"] = subgroup_gain(g["pairs"], lambda r: 25 <= hp(int(r["seed"])) <= 45)
        subgroups["hp_mid"] = subgroup_gain(g["pairs"], lambda r: 50 <= hp(int(r["seed"])) <= 70)
        subgroups["hp_high"] = subgroup_gain(g["pairs"], lambda r: 75 <= hp(int(r["seed"])) <= 100)
        worst = min(subgroups.values())

        emp_gold = [(v, b) for v, b in g["pairs"] if v["opponent"] == "empress"]
        emp_conv = [(v, b) for v, b in c["pairs"] if v["opponent"] == "empress"]
        emp_score_gold = statistics.mean(num(v, "score") for v, _ in emp_gold)
        emp_gain_gold = statistics.mean(num(v, "score") - num(b, "score") for v, b in emp_gold)
        emp_score_conv = statistics.mean(num(v, "score") for v, _ in emp_conv)
        emp_gain_conv = statistics.mean(num(v, "score") - num(b, "score") for v, b in emp_conv)

        # Head-to-head scores.
        h2h = {}
        for ref in REFS:
            sub = [r for r in vr if r["mode"] == "h2h" and r["opponent"] == ref]
            h2h[ref] = statistics.mean(num(r, "score") for r in sub) if sub else 0.0

        # Independent empress_fortress ratio (late TRAIN commands and Knights).
        opp_pairs = [
            (r, base_opp[(int(r["seed"]), int(r["seat"]), r["opponent"])])
            for r in vr if r["mode"] == "opp"
        ]
        ff_score = statistics.mean(num(r, "score") for r, _ in opp_pairs)
        ff_train_v = sum(int(r["late_train_cmds"]) for r, _ in opp_pairs)
        ff_train_b = sum(int(b["late_train_cmds"]) for _, b in opp_pairs)
        ff_train_ratio = ff_train_v / ff_train_b if ff_train_b else 0.0
        ff_exp_v = sum(max(0, int(r["turns"]) - 180) for r, _ in opp_pairs)
        ff_exp_b = sum(max(0, int(b["turns"]) - 180) for _, b in opp_pairs)
        if ff_train_b and ff_exp_v and ff_exp_b:
            ff_train_exposure_ratio = (ff_train_v / ff_exp_v) / (ff_train_b / ff_exp_b)
        else:
            ff_train_exposure_ratio = 0.0
        ff_k_retention = retention(opp_pairs, "late_k")

        hp_limit_rows = [r for r in panel_gold if int(r["hp_limit"]) == 1]
        hp_limit_win_rate = (
            statistics.mean(num(r, "hp_limit_win") for r in hp_limit_rows)
            if hp_limit_rows else 0.0
        )
        early = sum(int(r["early"]) for r in panel_gold)
        late = sum(int(r["late"]) for r in panel_gold)
        warnings = sum(int(r["warnings"]) + int(r["opp_warnings"]) for r in vr)
        faults = sum(int(r["faults"]) + int(r["opp_faults"]) for r in vr)

        def mean_field(rows_p, field):
            return statistics.mean(num(r, field) for r in rows_p)

        row = {
            "variant": v,
            "panel_n_gold": len(panel_gold),
            "panel_n_conv": len(panel_conv),
            "panel_score_gold": g["score"],
            "panel_gain_gold": g["gain"],
            "panel_wins_gold": g["wins"],
            "panel_score_conv": c["score"],
            "panel_gain_conv": c["gain"],
            "panel_wins_conv": c["wins"],
            "empress_score_gold": emp_score_gold,
            "empress_gain_gold": emp_gain_gold,
            "empress_score_conv": emp_score_conv,
            "empress_gain_conv": emp_gain_conv,
            "worst_subgroup_gain_gold": worst,
            "gain_empress": subgroups["empress"],
            "gain_rampart": subgroups["rampart"],
            "gain_grow": subgroups["grow"],
            "gain_wall": subgroups["wall"],
            "gain_blitz": subgroups["blitz"],
            "gain_non_boss": subgroups["non_boss"],
            "gain_seat0": subgroups["seat0"],
            "gain_seat1": subgroups["seat1"],
            "gain_hp_low": subgroups["hp_low"],
            "gain_hp_mid": subgroups["hp_mid"],
            "gain_hp_high": subgroups["hp_high"],
            "h2h_vs_cr005_score": h2h["42109365"],
            "h2h_vs_cr007_score": h2h["cr007"],
            "h2h_vs_cr008_score": h2h["cr008"],
            "h2h_vs_cr009_score": h2h["cr009"],
            "enemy_hp_delta_gold": filtered_enemy_delta(panel_gold),
            "enemy_hp_delta_empress_gold": filtered_enemy_delta(
                panel_gold, lambda r: r["opponent"] == "empress"),
            "enemy_hp_delta_conv": filtered_enemy_delta(panel_conv),
            "enemy_hp_delta_empress_conv": filtered_enemy_delta(
                panel_conv, lambda r: r["opponent"] == "empress"),
            "late_retention_gold": filtered_retention(panel_gold),
            "late_retention_empress_gold": filtered_retention(
                panel_gold, lambda r: r["opponent"] == "empress"),
            "late_retention_conv": filtered_retention(panel_conv),
            "late_retention_empress_conv": filtered_retention(
                panel_conv, lambda r: r["opponent"] == "empress"),
            "hp_limit_games_gold": len(hp_limit_rows),
            "hp_limit_win_rate_gold": hp_limit_win_rate,
            "early_deaths_gold": early,
            "late_deaths_gold": late,
            "late_mine_builds_gold": mean_field(panel_gold, "late_mine_builds"),
            "late_tower_builds_gold": mean_field(panel_gold, "late_tower_builds"),
            "late_bar_builds_gold": mean_field(panel_gold, "late_bar_builds"),
            "late_repairs_gold": mean_field(panel_gold, "late_repairs"),
            "late_k_gold": mean_field(panel_gold, "late_k"),
            "final_mines_gold": mean_field(panel_gold, "final_mines"),
            "final_towers_gold": mean_field(panel_gold, "final_towers"),
            "final_knight_bars_gold": mean_field(panel_gold, "final_knight_bars"),
            "ff_score": ff_score,
            "ff_late_train_ratio": ff_train_ratio,
            "ff_late_train_exposure_ratio": ff_train_exposure_ratio,
            "ff_late_k_retention": ff_k_retention,
            "warnings": warnings,
            "faults": faults,
        }
        row["_subgroups"] = subgroups
        summary.append(row)

    base_row = next(r for r in summary if r["variant"] == "baseline")
    for r in summary:
        must_checks = {
            "clean": r["warnings"] == 0 and r["faults"] == 0,
            "enemy_delta_gold": r["enemy_hp_delta_gold"] <= 0.0,
            "enemy_delta_empress_gold": r["enemy_hp_delta_empress_gold"] <= 0.0,
            "enemy_delta_conv": r["enemy_hp_delta_conv"] <= 0.0,
            "enemy_delta_empress_conv": r["enemy_hp_delta_empress_conv"] <= 0.0,
            "late_ret_gold": r["late_retention_gold"] >= 0.95,
            "late_ret_empress_gold": r["late_retention_empress_gold"] >= 0.90,
            "late_ret_conv": r["late_retention_conv"] >= 0.95,
            "late_ret_empress_conv": r["late_retention_empress_conv"] >= 0.90,
        }
        extra_checks = {
            "gain_gold_positive": r["panel_gain_gold"] > 0.0,
            "gain_conv_nonneg": r["panel_gain_conv"] >= 0.0,
            "empress_score_gold": r["empress_score_gold"] >= 0.50,
            "empress_gain_gold": r["empress_gain_gold"] >= 0.0,
            "worst_subgroup_gold": r["worst_subgroup_gain_gold"] >= -0.02,
            "early_deaths": r["early_deaths_gold"] <= base_row["early_deaths_gold"],
            "late_deaths": r["late_deaths_gold"] <= base_row["late_deaths_gold"],
        }
        all_checks = {**must_checks, **extra_checks}
        r["must_gates_pass"] = int(all(must_checks.values()))
        r["pass_all"] = int(all(all_checks.values()))
        r["failed_gates"] = ";".join(k for k, ok in all_checks.items() if not ok)
        if r["variant"] == "baseline":
            r["pass_all"] = 0
            r["failed_gates"] = "baseline;gain_gold_positive;gain_conv_nonneg"
    return summary


COLUMNS = [
    "variant", "must_gates_pass", "pass_all", "failed_gates",
    "panel_n_gold", "panel_score_gold", "panel_gain_gold", "panel_wins_gold",
    "panel_n_conv", "panel_score_conv", "panel_gain_conv", "panel_wins_conv",
    "empress_score_gold", "empress_gain_gold", "empress_score_conv", "empress_gain_conv",
    "worst_subgroup_gain_gold",
    "gain_empress", "gain_rampart", "gain_grow", "gain_wall", "gain_blitz",
    "gain_non_boss", "gain_seat0", "gain_seat1", "gain_hp_low", "gain_hp_mid", "gain_hp_high",
    "h2h_vs_cr005_score", "h2h_vs_cr007_score", "h2h_vs_cr008_score", "h2h_vs_cr009_score",
    "enemy_hp_delta_gold", "enemy_hp_delta_empress_gold",
    "enemy_hp_delta_conv", "enemy_hp_delta_empress_conv",
    "late_retention_gold", "late_retention_empress_gold",
    "late_retention_conv", "late_retention_empress_conv",
    "hp_limit_games_gold", "hp_limit_win_rate_gold",
    "early_deaths_gold", "late_deaths_gold",
    "late_mine_builds_gold", "late_tower_builds_gold", "late_bar_builds_gold",
    "late_repairs_gold", "late_k_gold",
    "final_mines_gold", "final_towers_gold", "final_knight_bars_gold",
    "ff_score", "ff_late_train_ratio", "ff_late_train_exposure_ratio", "ff_late_k_retention",
    "warnings", "faults",
]


def format_value(value):
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def write_results(summary):
    out = HERE / "results.csv"
    with out.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(COLUMNS)
        for row in summary:
            writer.writerow([format_value(row[c]) for c in COLUMNS])
    try:
        shown = out.relative_to(ROOT).as_posix()
    except ValueError:
        shown = str(out)
    print(f"wrote {shown}")
    return out


def print_table(summary):
    keys = [
        "variant", "must_gates_pass", "pass_all", "panel_gain_gold", "panel_gain_conv",
        "empress_score_gold", "empress_gain_gold", "worst_subgroup_gain_gold",
        "enemy_hp_delta_gold", "enemy_hp_delta_empress_gold",
        "late_retention_gold", "late_retention_empress_gold",
        "h2h_vs_cr005_score", "h2h_vs_cr007_score",
        "hp_limit_win_rate_gold", "early_deaths_gold", "late_deaths_gold",
        "ff_late_train_ratio",
    ]
    print(",".join(keys))
    for r in summary:
        vals = []
        for k in keys:
            v = r[k]
            vals.append(f"{v:.4f}" if isinstance(v, float) else str(v))
        print(",".join(vals))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--workers", type=int, default=8)
    cli.add_argument("--variants", nargs="*", default=None)
    cli.add_argument("--skip-build", action="store_true")
    args = cli.parse_args()
    variants = args.variants or VARIANTS
    for v in variants:
        if v not in VARIANTS:
            cli.error(f"unknown variant {v!r}; known: {', '.join(VARIANTS)}")
    if not args.skip_build:
        build()
    run_variants = ["baseline"] + [v for v in variants if v != "baseline"]
    rows = run_games(run_variants, args.workers)
    summary = compute(rows, variants)
    write_results(summary)
    print_table(summary)
    if any(r["pass_all"] for r in summary):
        print("variants passing all gates:", ",".join(r["variant"] for r in summary if r["pass_all"]))
    else:
        print("no variant passed all non-compensatory gates")


if __name__ == "__main__":
    main()
