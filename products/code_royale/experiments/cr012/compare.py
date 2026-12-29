"""Matched CR-012 development games. No qualification or live entry points."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "cr011"
sys.path.insert(0, str(OLD / "w2"))
import cr011_arena as arena
from factory.arena import (STRICT, MatrixSpec, compute_cpp_manifest, ensure_verified_binary,
                           load_verified_matrix, save_matrix_with_sidecar, parse_matrix_csv,
                           paired_comparison)

BUILD = arena.ROOT / "build/cr012"
RUNS = arena.ROOT / "runs/cr012"
REFERENCE = OLD / "r11/candidate.cpp"
FOCUS = {"economic_double_punch", "compact_fortress_boss", "ctrl_cr008", "ctrl_cr010"}
EXTRA = {"raid_turn": "count", "raid_lead": "int", "observed12": "flag",
         "loss12": "count", "income12": "count", "damage_delay": "count"}
MODES = {"r11": "-DCR012_REFERENCE", "compat": "-DCR012_MODE=0",
         "movement": "-DCR012_MODE=1", "joint": "-DCR012_MODE=2"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def design(group, profiles):
    seeds = arena.verify_split_integrity("dev", arena.DEV_SEEDS)
    if len(seeds) != 96 or digest(REFERENCE) != "5054a3ae62224a23f34961c2a50e51b6e0129d314453f2f2b6ab38e18334e0b4":
        raise ValueError("unexpected control or development layouts")
    spec = arena.make_spec(seeds, "panel", profiles)
    opponents = dict(arena.PANEL_OPPONENTS, **arena.H2H_OPPONENTS)
    selected = {k:v for k,v in opponents.items() if (k in FOCUS) == (group == "focus")}
    return MatrixSpec(spec.layouts, selected, profiles, metrics={**spec.metrics, **EXTRA},
                      row_validator=spec.row_validator)


def play(mode, group, spec, workers):
    return play_bench(mode, group, spec, workers, HERE / "bench.cpp", (MODES[mode],), BUILD, RUNS)


def play_bench(mode, group, spec, workers, bench, flags, build, runs):
    sources = (bench, arena.CONTROLS_SRC)
    opts = dict(flags=(*STRICT, *flags), seed_file=arena.DEV_SEEDS)
    manifest = compute_cpp_manifest(sources, **opts)["sha256"]
    key = sha256(json.dumps([manifest, group, spec.profiles]).encode()).hexdigest()
    path = runs / f"{mode}-{group}-{key[:16]}.csv"
    if path.exists():
        return load_verified_matrix(path, spec, key), manifest
    binary = ensure_verified_binary(sources, build / manifest[:16], **opts)
    if manifest != compute_cpp_manifest(sources, **opts)["sha256"]:
        raise ValueError("sources changed during build")

    def shard(i):
        cmd = [binary, ",".join(spec.profiles), str(i), str(workers), group]
        return subprocess.check_output(cmd, text=True, cwd=bench.parent).splitlines()

    lines = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, batch in enumerate(pool.map(shard, range(workers))):
            if i and batch[0] != lines[0]:
                raise ValueError("inconsistent shard schema")
            lines.extend(batch[1:] if i else batch)
    rows = parse_matrix_csv("\n".join(lines)+"\n", spec)
    save_matrix_with_sidecar(path, rows, spec, key)
    return rows, manifest


def mean(rows, field):
    if not rows:
        return None
    return round(sum(float(r[field]) for r in rows) / len(rows), 6)


def raid_group(row):
    if not row["raid_turn"]:
        return "no_raid"
    return "ahead" if row["raid_lead"] > 0 else "behind" if row["raid_lead"] < 0 else "tied"


def diagnostics(rows):
    counters = ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults",
                "repeated_failed_projects", "early_death", "late_death",
                "raid_mine_losses", "k_useful", "k_damage", "k_purchases")
    raids = [r for r in rows if r["raid_turn"]]
    observed = [r for r in raids if r["observed12"]]
    return dict(games=len(rows), score=mean(rows, "score"),
                wins=sum(r["score"] == "1" for r in rows),
                draws=sum(r["score"] == "0.5" for r in rows),
                totals={key: sum(r[key] for r in rows) for key in counters},
                per_game={key: mean(rows, key) for key in (
                    "own_score", "opp_score", "wasted_project_travel", "protected_income_turns",
                    "unprotected_retreat_turns", "pressure_gap_turns", "raid_mine_losses")},
                raids=len(raids), loss12=mean(raids, "loss12"),
                still_playing12=len(observed), income12=mean(observed, "income12"),
                enemy_damaged_in_25=sum(0 < r["damage_delay"] <= 25 for r in raids))


def comparison(base, trial, spec):
    # Both groups contain one opponent per family. Resample whole maps with
    # paired seats, opponents and physics variants, never individual matches.
    stats = paired_comparison(base, trial, spec, resamples=10000, rng_seed=12012)

    def brief(s):
        return {k: round(float(s[k]), 6) for k in (
            "baseline_score", "candidate_score", "gain", "lower", "upper")}

    result = {"overall": brief(stats["overall"])}
    for axis in ("family", "profile", "seat"):
        result[axis] = {k: brief(v) for k, v in stats[axis].items()}
    pairs = list(zip(base, trial, strict=True))
    for k in ("raid_turn", "raid_lead"):
        if any(b[k] != c[k] for b, c in pairs):
            raise ValueError(f"{k} differs before tactical intervention")
    result["lost_wins"] = sum(b["score"] == "1" and c["score"] != "1" for b,c in pairs)
    result["converted_losses"] = sum(b["score"] == "0" and c["score"] != "0" for b,c in pairs)
    result["wins_to_losses"] = sum(b["score"] == "1" and c["score"] == "0" for b,c in pairs)
    result["losses_to_wins"] = sum(b["score"] == "0" and c["score"] == "1" for b,c in pairs)
    common = [(b,c) for b,c in pairs if b["observed12"] and c["observed12"]]
    result["common_12"] = dict(games=len(common), baseline_income=mean([b for b,c in common], "income12"),
                               candidate_income=mean([c for b,c in common], "income12"))
    return result


def raid_review(base, trial):
    """Explore reversals and the first-raid deficit on already matched games."""
    pairs = list(zip(base, trial, strict=True))
    lost = [(b,c) for b,c in pairs if b["score"] == "1" and c["score"] == "0"]
    result = {"win_to_loss_mean_change": {
        key: round(sum(c[key] - b[key] for b,c in lost) / len(lost), 6) if lost else None
        for key in ("turns", "raid_mine_losses", "k_damage", "pressure_gap_turns")}}

    # Deficits occur with uneven frequency. Resample all layouts, including
    # those with no deficit, and recompute the denominator for each draw.
    counts = dict.fromkeys((b["layout_id"] for b in base), (0, 0))
    by_opponent = {}
    for b,c in pairs:
        if raid_group(b) != "behind":
            continue
        gain = float(c["score"]) - float(b["score"])
        key = b["layout_id"]
        n, points = counts[key]
        counts[key] = (n+1, points+gain)
        opp = b["opponent"]
        by_opponent[opp] = by_opponent.get(opp, 0) + gain
    if not by_opponent:
        return result
    values = list(counts.values())
    rng = random.Random(12012)
    draws = []
    for _ in range(10000):
        sizes, gains = zip(*rng.choices(values, k=len(values)))
        n = sum(sizes)
        if n:
            draws.append(sum(gains)/n)
    draws.sort()
    tail = len(draws)//40
    games = sum(n for n, _ in values)
    result["behind"] = dict(games=games, net_points_by_opponent=by_opponent,
                            gain=round(sum(by_opponent.values())/games, 6),
                            lower=round(draws[tail], 6), upper=round(draws[-1-tail], 6))
    return result


def report(spec, matrices):
    policies, comparisons = {}, {}
    for mode, rows in matrices.items():
        if mode == "compat":
            continue
        policies[mode] = diagnostics(rows)
        policies[mode]["by_raid"] = {
            k: diagnostics([r for r in rows if raid_group(r) == k])
            for k in sorted({raid_group(r) for r in rows})
        }
    for before, after in (("r11", "movement"), ("r11", "joint"), ("movement", "joint")):
        if before in matrices and after in matrices:
            comparisons[after + "_vs_" + before] = comparison(matrices[before], matrices[after], spec)
    if "joint_vs_r11" in comparisons:
        comparisons["joint_vs_r11"]["review"] = raid_review(matrices["r11"], matrices["joint"])
    return dict(policies=policies, comparisons=comparisons, compatibility_checked="compat" in matrices)


def run(args):
    os.chdir(HERE)
    profiles = ("gold",) if args.profiles == "gold" else arena.PROFILES[1:]
    spec = design(args.group, profiles)
    matrices, manifests = {}, {}
    candidate = HERE / "candidate.cpp"
    before = digest(candidate) if args.modes != ["r11"] else None
    for mode in args.modes:
        matrices[mode], manifests[mode] = play(mode, args.group, spec, args.workers)
        print(mode, args.group, len(matrices[mode]), "games", flush=True)
    if before and digest(candidate) != before:
        raise ValueError("candidate changed during run")
    if set(matrices) != set(MODES):
        return
    if "compat" in matrices and matrices["compat"] != matrices["r11"]:
        raise ValueError("mode 0 differs from the original")
    result = report(spec, matrices)
    result.update(source_sha256=before, reference_sha256=digest(REFERENCE),
                  split_sha256=digest(arena.DEV_SEEDS), manifests=manifests,
                  group=args.group, profiles=list(profiles), stage="development")
    path = HERE / f"{args.group}_{args.profiles}.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    for k, v in result["comparisons"].items():
        print(k, v["overall"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=("focus","transfer"), default="focus")
    parser.add_argument("--profiles", choices=("gold","stress"), default="gold")
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES),
                        help="A subset warms caches without replacing a full report.")
    params = parser.parse_args()
    if not 1 <= params.workers <= 96 or "r11" not in params.modes:
        parser.error("include r11 and use 1 to 96 workers")
    run(params)
