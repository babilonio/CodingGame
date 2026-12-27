"""CR-010 Wave 2 offense evaluator (offline dev.seeds only).

Builds eval.cpp into build/cr010_wave2/offense/eval, runs every named variant
on the 48 CR-009 dev layouts x both seats against:
  * cr009/panel.hpp (empress, rampart, grow, wall, blitz) under liveGold and
    converged Profile{250,25,999},
  * direct head-to-head vs CR-005, CR-007, CR-008, CR-009 under liveGold,
  * independent empress_fortress under liveGold.

Writes raw per-game rows under build/ and the tracked summary table to
results.csv next to this script.
"""
import argparse
import concurrent.futures
import csv
import os
import random
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build" / "cr010_wave2" / "offense"
DEV_SEEDS = HERE.parents[1] / "cr009" / "dev.seeds"
CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
PANEL_OPPONENTS = ["empress", "rampart", "grow", "wall", "blitz"]
H2H_OPPONENTS = ["cr005", "cr007", "cr008", "cr009"]
SEATS = (0, 1)
EMP_FORTRESS = "empress_fortress"

RAW_FIELDS = [
    "variant", "mode", "profile", "seed", "seat", "opponent", "turns",
    "own_hp", "enemy_hp", "score", "early", "late", "own_knights",
    "own_giants", "own_archers", "own_orders", "own_batches", "own_late_k",
    "own_late_requests", "opp_late_requests", "opp_knights", "opp_giants",
    "warnings", "faults",
]

INT_FIELDS = {
    "seed", "seat", "turns", "own_hp", "enemy_hp", "early", "late",
    "own_knights", "own_giants", "own_archers", "own_orders", "own_batches",
    "own_late_k", "own_late_requests", "opp_late_requests", "opp_knights",
    "opp_giants", "warnings", "faults",
}
FLOAT_FIELDS = {"score"}


def hp_for_seed(seed):
    return 25 + 5 * ((((seed ^ 0x5DEECE66D) * 0x5DEECE66D + 11) % (1 << 48)) >> 44)


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [*CXX, str(HERE / "eval.cpp"), "-o", str(BUILD / "eval")], check=True
    )


def load_seeds():
    return [int(x) for x in DEV_SEEDS.read_text().split()]


def run_chunk(lines):
    return subprocess.check_output(
        [str(BUILD / "eval")], input="".join(lines), text=True
    )


def make_jobs(variants, seeds):
    jobs = []
    for variant in variants:
        for seed in seeds:
            for seat in SEATS:
                for opponent in PANEL_OPPONENTS:
                    for profile in ("gold", "converged"):
                        jobs.append(
                            f"{variant} panel {seed} {seat} {opponent} {profile}\n"
                        )
                for opponent in H2H_OPPONENTS:
                    jobs.append(f"{variant} h2h {seed} {seat} {opponent} gold\n")
                jobs.append(f"{variant} ef {seed} {seat} {EMP_FORTRESS} gold\n")
    return jobs


def parse_rows(text):
    reader = csv.DictReader(text.splitlines(), fieldnames=RAW_FIELDS)
    rows = []
    for raw in reader:
        if len(raw) != len(RAW_FIELDS) or None in raw.values():
            raise RuntimeError(f"malformed eval row: {raw}")
        row = dict(raw)
        for key in INT_FIELDS:
            row[key] = int(row[key])
        for key in FLOAT_FIELDS:
            row[key] = float(row[key])
        rows.append(row)
    return rows


def pkey(row):
    return (row["seed"], row["seat"], row["opponent"])


def mean(values):
    return sum(values) / len(values) if values else 0.0


def rnd(value, digits=6):
    return round(value, digits) if value is not None else None


def paired_rows(cand, base, predicate=None):
    base_map = {pkey(r): r for r in base}
    pairs = []
    for row in cand:
        if predicate is not None and not predicate(row):
            continue
        other = base_map.get(pkey(row))
        if other is not None:
            pairs.append((row, other))
    return pairs


def gain_pp(pairs):
    return mean([cand["score"] - base["score"] for cand, base in pairs]) * 100.0


def bootstrap_ci_pp(cand, base, seeds, resamples=10000, rng_seed=900996):
    base_map = {pkey(r): r for r in base}
    by_layout = {seed: [] for seed in seeds}
    for row in cand:
        other = base_map.get(pkey(row))
        if other is not None and row["seed"] in by_layout:
            by_layout[row["seed"]].append(row["score"] - other["score"])
    values = [mean(diffs) for diffs in by_layout.values() if diffs]
    rng = random.Random(rng_seed)
    n = len(values)
    samples = []
    for _ in range(resamples):
        total = 0.0
        for _ in range(n):
            total += values[rng.randrange(n)]
        samples.append(total / n)
    samples.sort()
    return rnd(samples[249] * 100), rnd(samples[9749] * 100)


def late_k_metrics(cand, base, predicate=None):
    pairs = paired_rows(cand, base, predicate)
    common = [
        (cand_row, base_row)
        for cand_row, base_row in pairs
        if cand_row["turns"] > 180 and base_row["turns"] > 180
    ]
    exp_c = sum(row["turns"] - 180 for row, _ in common)
    exp_b = sum(row["turns"] - 180 for _, row in common)
    late_c = sum(row["own_late_k"] for row, _ in common)
    late_b = sum(row["own_late_k"] for _, row in common)
    rate_c = late_c / exp_c if exp_c > 0 else None
    rate_b = late_b / exp_b if exp_b > 0 else None
    ratio = rate_c / rate_b if rate_c is not None and rate_b else None
    return {
        "pairs": len(common),
        "exposure_candidate": exp_c,
        "exposure_baseline": exp_b,
        "late_k_candidate": late_c,
        "late_k_baseline": late_b,
        "rate_candidate": rate_c,
        "rate_baseline": rate_b,
        "ratio": ratio,
    }


def worst_subgroup_gain_pp(cand, base, seeds):
    subgroups = {}
    for opponent in PANEL_OPPONENTS:
        subgroups[f"opp:{opponent}"] = lambda r, o=opponent: r["opponent"] == o
    for seat in SEATS:
        subgroups[f"seat:{seat}"] = lambda r, s=seat: r["seat"] == s
    for name, lo, hi in (("low", 25, 45), ("mid", 50, 70), ("high", 75, 100)):
        subgroups[f"hp:{name}"] = (
            lambda r, lo=lo, hi=hi: lo <= hp_for_seed(r["seed"]) <= hi
        )
    proxies = {"empress", "rampart", "wall"}
    subgroups["empress_proxies"] = lambda r: r["opponent"] in proxies
    gains = {}
    for name, pred in subgroups.items():
        pairs = paired_rows(cand, base, pred)
        gains[name] = gain_pp(pairs) if pairs else None
    finite = [value for value in gains.values() if value is not None]
    return min(finite) if finite else 0.0, gains


def panel_summary(cand, base, seeds, profile):
    rows = [r for r in cand if r["mode"] == "panel" and r["profile"] == profile]
    base_rows = [r for r in base if r["mode"] == "panel" and r["profile"] == profile]
    pairs = paired_rows(rows, base_rows)
    emp_pairs = paired_rows(rows, base_rows, lambda r: r["opponent"] == "empress")
    low, high = bootstrap_ci_pp(rows, base_rows, seeds)
    worst, subgroup_gains = worst_subgroup_gain_pp(rows, base_rows, seeds)
    late = late_k_metrics(rows, base_rows)
    late_emp = late_k_metrics(rows, base_rows, lambda r: r["opponent"] == "empress")
    enemy_delta = mean([c["enemy_hp"] - b["enemy_hp"] for c, b in pairs])
    enemy_delta_emp = mean([c["enemy_hp"] - b["enemy_hp"] for c, b in emp_pairs])
    enemy_pass = enemy_delta <= 0.0 and enemy_delta_emp <= 0.0
    late_pass = (
        late["ratio"] is not None
        and late["ratio"] >= 0.95
        and late_emp["ratio"] is not None
        and late_emp["ratio"] >= 0.90
    )
    return {
        "score": mean([r["score"] for r in rows]),
        "gain_pp": gain_pp(pairs),
        "ci_low_pp": low,
        "ci_high_pp": high,
        "empress_score": mean([r["score"] for r in rows if r["opponent"] == "empress"]),
        "empress_gain_pp": gain_pp(emp_pairs),
        "worst_subgroup_gain_pp": worst,
        "subgroup_gains": subgroup_gains,
        "enemy_hp_delta": enemy_delta,
        "empress_enemy_hp_delta": enemy_delta_emp,
        "late_k_ratio": late["ratio"],
        "empress_late_k_ratio": late_emp["ratio"],
        "late_pairs": late["pairs"],
        "empress_late_pairs": late_emp["pairs"],
        "early_deaths": sum(r["early"] for r in rows),
        "late_deaths": sum(r["late"] for r in rows),
        "knights": mean([r["own_knights"] for r in rows]),
        "giants": mean([r["own_giants"] for r in rows]),
        "enemy_hp_pass": enemy_pass,
        "late_k_pass": late_pass,
    }


def h2h_score(cand, opponent):
    rows = [
        r for r in cand
        if r["mode"] == "h2h" and r["profile"] == "gold" and r["opponent"] == opponent
    ]
    return mean([r["score"] for r in rows]), rows


def summarize(variant, rows, base, seeds):
    panel_gold = panel_summary(rows, base, seeds, "gold")
    panel_conv = panel_summary(rows, base, seeds, "converged")
    out = {"variant": variant}

    for prefix, data in (("panel_live", panel_gold), ("panel_conv", panel_conv)):
        out[f"{prefix}_score"] = rnd(data["score"])
        out[f"{prefix}_gain_pp"] = rnd(data["gain_pp"])
        out[f"{prefix}_ci_low_pp"] = rnd(data["ci_low_pp"])
        out[f"{prefix}_empress_score"] = rnd(data["empress_score"])
        out[f"{prefix}_empress_gain_pp"] = rnd(data["empress_gain_pp"])
        out[f"{prefix}_worst_subgroup_gain_pp"] = rnd(
            data["worst_subgroup_gain_pp"]
        )
        out[f"{prefix}_enemy_hp_delta"] = rnd(data["enemy_hp_delta"])
        out[f"{prefix}_empress_enemy_hp_delta"] = rnd(
            data["empress_enemy_hp_delta"]
        )
        out[f"{prefix}_late_k_ratio"] = rnd(data["late_k_ratio"])
        out[f"{prefix}_empress_late_k_ratio"] = rnd(
            data["empress_late_k_ratio"]
        )
        out[f"{prefix}_early_deaths"] = data["early_deaths"]
        out[f"{prefix}_late_deaths"] = data["late_deaths"]
        out[f"{prefix}_knights"] = rnd(data["knights"])
        out[f"{prefix}_giants"] = rnd(data["giants"])
        out[f"{prefix}_enemy_hp_pass"] = data["enemy_hp_pass"]
        out[f"{prefix}_late_k_pass"] = data["late_k_pass"]

    for opponent in H2H_OPPONENTS:
        score, hrows = h2h_score(rows, opponent)
        out[f"h2h_{opponent}_score"] = rnd(score)
        out[f"h2h_{opponent}_own_hp"] = rnd(mean([r["own_hp"] for r in hrows]))
        out[f"h2h_{opponent}_enemy_hp"] = rnd(mean([r["enemy_hp"] for r in hrows]))

    ef_rows = [
        r for r in rows if r["mode"] == "ef" and r["profile"] == "gold"
    ]
    ef_base_rows = [
        r for r in base if r["mode"] == "ef" and r["profile"] == "gold"
    ]
    ef_pairs = paired_rows(ef_rows, ef_base_rows)
    ef_own_late = sum(r["own_late_requests"] for r in ef_rows)
    ef_opp_late = sum(r["opp_late_requests"] for r in ef_rows)
    ef_base_late = sum(r["own_late_requests"] for _, r in ef_pairs)
    out["ef_score"] = rnd(mean([r["score"] for r in ef_rows]))
    out["ef_own_hp"] = rnd(mean([r["own_hp"] for r in ef_rows]))
    out["ef_enemy_hp"] = rnd(mean([r["enemy_hp"] for r in ef_rows]))
    out["ef_own_late_requests"] = rnd(mean([r["own_late_requests"] for r in ef_rows]))
    out["ef_opp_late_requests"] = rnd(mean([r["opp_late_requests"] for r in ef_rows]))
    out["ef_late_train_ratio"] = rnd(
        ef_own_late / ef_opp_late if ef_opp_late else None
    )
    out["ef_late_train_vs_cr005_ratio"] = rnd(
        ef_own_late / ef_base_late if ef_base_late else None
    )
    out["ef_giants_per_game"] = rnd(mean([r["own_giants"] for r in ef_rows]))
    out["ef_knights_per_game"] = rnd(mean([r["own_knights"] for r in ef_rows]))

    out["early_deaths_live"] = panel_gold["early_deaths"]
    out["late_deaths_live"] = panel_gold["late_deaths"]
    out["giants_per_game_live"] = rnd(panel_gold["giants"])
    out["knights_per_game_live"] = rnd(panel_gold["knights"])

    out["gate_overall_gain"] = (
        panel_gold["gain_pp"] >= 5.0
        and panel_gold["ci_low_pp"] is not None
        and panel_gold["ci_low_pp"] > 0.0
    )
    out["gate_enemy_hp"] = panel_gold["enemy_hp_pass"]
    out["gate_late_k"] = panel_gold["late_k_pass"]
    out["gate_empress"] = (
        panel_gold["empress_score"] >= 0.55
        and panel_gold["empress_gain_pp"] >= 3.0
        and panel_gold["empress_enemy_hp_delta"] <= 0.0
    )
    out["gate_worst_subgroup"] = panel_gold["worst_subgroup_gain_pp"] >= -2.0
    out["passes_reported_flags"] = (
        panel_gold["enemy_hp_pass"] and panel_gold["late_k_pass"]
    )
    out["passes_wave2_gates"] = all(
        out[key]
        for key in (
            "gate_overall_gain", "gate_enemy_hp", "gate_late_k",
            "gate_empress", "gate_worst_subgroup",
        )
    )
    out["total_games"] = len(rows)
    out["warnings"] = sum(r["warnings"] for r in rows)
    out["faults"] = sum(r["faults"] for r in rows)
    return out


SUMMARY_FIELDS = [
    "variant",
    "panel_live_score", "panel_live_gain_pp", "panel_live_ci_low_pp",
    "panel_live_empress_score", "panel_live_empress_gain_pp",
    "panel_live_worst_subgroup_gain_pp",
    "panel_live_enemy_hp_delta", "panel_live_empress_enemy_hp_delta",
    "panel_live_late_k_ratio", "panel_live_empress_late_k_ratio",
    "panel_live_early_deaths", "panel_live_late_deaths",
    "panel_live_knights", "panel_live_giants",
    "panel_live_enemy_hp_pass", "panel_live_late_k_pass",
    "panel_conv_score", "panel_conv_gain_pp", "panel_conv_ci_low_pp",
    "panel_conv_empress_score", "panel_conv_empress_gain_pp",
    "panel_conv_worst_subgroup_gain_pp",
    "panel_conv_enemy_hp_delta", "panel_conv_empress_enemy_hp_delta",
    "panel_conv_late_k_ratio", "panel_conv_empress_late_k_ratio",
    "panel_conv_early_deaths", "panel_conv_late_deaths",
    "panel_conv_knights", "panel_conv_giants",
    "panel_conv_enemy_hp_pass", "panel_conv_late_k_pass",
    "h2h_cr005_score", "h2h_cr005_own_hp", "h2h_cr005_enemy_hp",
    "h2h_cr007_score", "h2h_cr007_own_hp", "h2h_cr007_enemy_hp",
    "h2h_cr008_score", "h2h_cr008_own_hp", "h2h_cr008_enemy_hp",
    "h2h_cr009_score", "h2h_cr009_own_hp", "h2h_cr009_enemy_hp",
    "ef_score", "ef_own_hp", "ef_enemy_hp",
    "ef_own_late_requests", "ef_opp_late_requests",
    "ef_late_train_ratio", "ef_late_train_vs_cr005_ratio",
    "ef_giants_per_game", "ef_knights_per_game",
    "early_deaths_live", "late_deaths_live",
    "giants_per_game_live", "knights_per_game_live",
    "gate_overall_gain", "gate_enemy_hp", "gate_late_k",
    "gate_empress", "gate_worst_subgroup",
    "passes_reported_flags", "passes_wave2_gates",
    "total_games", "warnings", "faults",
]


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 4))
    cli.add_argument("--variants", nargs="*")
    cli.add_argument("--no-build", action="store_true")
    args = cli.parse_args()
    if not args.no_build:
        build()
    all_variants = subprocess.check_output(
        [str(BUILD / "eval"), "--list"], text=True
    ).splitlines()
    variants = args.variants or all_variants
    unknown = [v for v in variants if v not in all_variants]
    if unknown:
        cli.error(f"unknown variants: {unknown}")
    if "baseline" not in variants:
        variants = ["baseline", *variants]
    seeds = load_seeds()
    jobs = make_jobs(variants, seeds)
    expected_per_variant = len(seeds) * len(SEATS) * (
        len(PANEL_OPPONENTS) * 2 + len(H2H_OPPONENTS) + 1
    )
    if len(jobs) != expected_per_variant * len(variants):
        raise RuntimeError("job matrix size mismatch")

    chunks = [jobs[i:i + 48] for i in range(0, len(jobs), 48)]
    outputs = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for chunk in pool.map(run_chunk, chunks):
            outputs.append(chunk)
    text = "".join(outputs)
    raw_path = BUILD / "raw_results.csv"
    raw_path.write_text(",".join(RAW_FIELDS) + "\n" + text)
    rows = parse_rows(text)
    if len(rows) != len(jobs):
        raise RuntimeError(f"expected {len(jobs)} rows, got {len(rows)}")
    keys = [
        (r["variant"], r["mode"], r["profile"], r["seed"], r["seat"], r["opponent"])
        for r in rows
    ]
    if len(set(keys)) != len(keys):
        raise RuntimeError("duplicate game keys in raw results")

    base_rows = [r for r in rows if r["variant"] == "baseline"]
    summaries = []
    for variant in variants:
        vrows = [r for r in rows if r["variant"] == variant]
        summaries.append(summarize(variant, vrows, base_rows, seeds))

    out_path = HERE / "results.csv"
    with out_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        writer.writerows(summaries)
    print(f"wrote {len(rows)} game rows and {len(summaries)} summary rows")
    for summary in summaries:
        print(
            f"{summary['variant']:22s} "
            f"live={summary['panel_live_gain_pp']:+.3f}pp "
            f"emp={summary['panel_live_empress_gain_pp']:+.3f}pp "
            f"eHP={summary['panel_live_enemy_hp_delta']:+.3f} "
            f"lateK={summary['panel_live_late_k_ratio']} "
            f"flags={summary['passes_reported_flags']} "
            f"gates={summary['passes_wave2_gates']}"
        )


if __name__ == "__main__":
    main()
