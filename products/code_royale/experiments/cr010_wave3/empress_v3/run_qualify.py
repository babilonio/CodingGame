#!/usr/bin/env python3
"""Offline qualification runner for CR-010 Wave 3 empress_v3.

Compiles the qualification harness with strict C++17 warnings-as-errors, runs
the synthetic/unit tests, evaluates the locked rev-8 engine on the 48
cr009/dev.seeds layouts (both seats) against CR-005 and spot-checks CR-007/008/009,
then writes qualify_results.json with relative-path metadata.

No network access is used and no holdout seeds are read or generated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
HARNESS = HERE / "qualify_empress.cpp"
HEADER = HERE / "empress_v3.hpp"
SEEDS = ROOT / "products/code_royale/experiments/cr009/dev.seeds"
OUT = HERE / "qualify_results.json"
BUILD = ROOT / "build/cr010_wave3/empress_v3"
CXX = ["g++", "-std=c++17"]

REVISION_LOG = [
    {
        "revision": 1,
        "change": "Initial standalone engine: ready-barracks a==0 filter, depleted-site split, opening T1 MINE/T10 BARRACKS/T15 TOWER, analytic kiting",
        "gold_score": 0.0, "converged_score": 0.031,
        "gold_trains_all": 6.47, "gold_trains_full": 11.0,
        "gold_late_all": 0.49, "gold_late_full": 1.68,
        "gold_peak_towers": 3.85, "gold_heavy": 11.0,
    },
    {
        "revision": 2,
        "change": "Spatial opening plan reservations + bounded collision-aware 5-step kiting with Knight-Knight spacing",
        "gold_score": 0.0, "converged_score": 0.01,
        "gold_trains_all": 3.26, "gold_trains_full": 5.62,
        "gold_late_all": 0.26, "gold_late_full": 1.19,
        "gold_peak_towers": 2.1, "gold_heavy": 2.0,
    },
    {
        "revision": 3,
        "change": "Remove mine-site reservation, clear stale locks on danger/travel stall, early recovery order",
        "gold_score": 0.229, "converged_score": 0.234,
        "gold_trains_all": 9.12, "gold_trains_full": 11.26,
        "gold_late_all": 1.31, "gold_late_full": 1.95,
        "gold_peak_towers": 4.19, "gold_heavy": 72.0,
    },
    {
        "revision": 4,
        "change": "Normal-phase lock removal, first-tower full burst, stronger friendly-tower cover in kiting",
        "gold_score": 0.312, "converged_score": 0.302,
        "gold_trains_all": 9.74, "gold_trains_full": 11.36,
        "gold_late_all": 1.77, "gold_late_full": 2.37,
        "gold_peak_towers": 4.59, "gold_heavy": 159.0,
    },
    {
        "revision": 5,
        "change": "Core second tower priority, kite tower-edge hugging + stronger cluster attraction, macro reorder",
        "gold_score": 0.271, "converged_score": 0.328,
        "gold_trains_all": 10.57, "gold_trains_full": 11.93,
        "gold_late_all": 1.97, "gold_late_full": 2.39,
        "gold_peak_towers": 4.31, "gold_heavy": 180.0,
    },
    {
        "revision": 6,
        "change": "Short 2-repair initial burst, early core tower-2 schedule, mine rebuild eligibility; removed normal lock (caused oscillation)",
        "gold_score": 0.198, "converged_score": 0.213,
        "gold_trains_all": 8.42, "gold_trains_full": 9.75,
        "gold_late_all": 0.78, "gold_late_full": 1.17,
        "gold_peak_towers": 3.12, "gold_heavy": 104.0,
    },
    {
        "revision": 7,
        "change": "Restore normal travel-goal locking with income-gated repair validity; remove speculative proximity penalties",
        "gold_score": 0.229, "converged_score": 0.219,
        "gold_trains_all": 10.38, "gold_trains_full": 11.89,
        "gold_late_all": 1.82, "gold_late_full": 2.37,
        "gold_peak_towers": 3.69, "gold_heavy": 118.0,
    },
    {
        "revision": 8,
        "change": "Persistent depleted-site memory (avoid hidden depleted MINE targets), 5-unique-mine cap, earlier tower schedule, top-up threshold 540; locked at cap",
        "gold_score": 0.2708, "converged_score": 0.2604,
        "gold_trains_all": 10.38, "gold_trains_full": 11.72,
        "gold_late_all": 1.65, "gold_late_full": 2.03,
        "gold_peak_towers": 4.10, "gold_heavy": 143.9,
    },
]


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def run(cmd, **kwargs):
    return subprocess.run(cmd, check=True, **kwargs)


def compile_strict() -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)
    binary = BUILD / "qualify_empress"
    cmd = [
        *CXX, "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
        str(HARNESS), "-o", str(binary),
    ]
    run(cmd)
    return binary


def compile_asan() -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)
    binary = BUILD / "qualify_empress_asan"
    cmd = [
        *CXX, "-O1", "-g", "-fsanitize=address,undefined",
        "-fno-omit-frame-pointer", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
        str(HARNESS), "-o", str(binary),
    ]
    run(cmd)
    return binary


def add_metadata(raw: dict, seeds_path: Path) -> dict:
    payload = dict(raw)
    header_sha = hashlib.sha256(HEADER.read_bytes()).hexdigest()
    harness_sha = hashlib.sha256(HARNESS.read_bytes()).hexdigest()
    seeds_sha = hashlib.sha256(Path(seeds_path).read_bytes()).hexdigest()
    results = raw["results"]

    def find(engine: str, opponent: str, profile: str):
        for row in results:
            if (row["engine"] == engine and row["opponent"] == opponent
                    and row["profile"] == profile):
                return row["metrics"]
        raise KeyError((engine, opponent, profile))

    g = find("empress_v3", "cr005", "gold")
    c = find("empress_v3", "cr005", "converged")
    v2g = find("empress_v2", "cr005", "gold")
    v2c = find("empress_v2", "cr005", "converged")

    def full_check(m, lo, hi):
        val = m["trains"]["full_length_mean"]
        return lo <= val <= hi

    targets = {
        "score_ge_35pct_vs_cr005_gold": g["score"] >= 0.35,
        "score_ge_35pct_vs_cr005_converged": c["score"] >= 0.35,
        "total_trains_13_to_15_full_gold": full_check(g, 13.0, 15.0),
        "total_trains_13_to_15_full_converged": full_check(c, 13.0, 15.0),
        "late_trains_approx_3_full_gold": 2.5 <= g["trains"]["full_length_late_mean"] <= 3.5,
        "late_trains_approx_3_full_converged": 2.5 <= c["trains"]["full_length_late_mean"] <= 3.5,
        "peak_towers_5_to_6_gold": 5.0 <= g["peak_towers"]["mean"] <= 6.0,
        "peak_towers_5_to_6_converged": 5.0 <= c["peak_towers"]["mean"] <= 6.0,
        "zero_archer_giant_requests": all(
            row["metrics"]["requests"]["barracks_archer_mean"] == 0.0
            and row["metrics"]["requests"]["barracks_giant_mean"] == 0.0
            for row in results if row["engine"] == "empress_v3"
        ),
        "zero_wait_requests": all(
            row["metrics"]["requests"]["wait_mean"] == 0.0
            for row in results if row["engine"] == "empress_v3"
        ),
        "zero_warnings_and_faults": all(
            row["metrics"]["hygiene"]["empress_faults"] == 0
            and row["metrics"]["hygiene"]["empress_warnings"] == 0
            and row["metrics"]["hygiene"]["opponent_faults"] == 0
            and row["metrics"]["hygiene"]["opponent_warnings"] == 0
            and row["metrics"]["hygiene"]["invalid_commands"] == 0
            for row in results if row["engine"] == "empress_v3"
        ),
    }
    payload["metadata"] = {
        "schema": "cr010-wave3-empress-v3-qualification-meta-v1",
        "engine_header": rel(HEADER),
        "engine_sha256": header_sha,
        "harness_source": rel(HARNESS),
        "harness_sha256": harness_sha,
        "seeds_source": rel(seeds_path),
        "seeds_sha256": seeds_sha,
        "seeds_count": raw.get("seeds_count", 0),
        "seats": [0, 1],
        "profiles": ["gold", "converged"],
        "revision_cap": 8,
        "locked_revision": 8,
        "locked_at_cap": True,
        "revision_log": REVISION_LOG,
        "qualification_targets": targets,
        "qualification_targets_all_met": all(targets.values()),
        "empress_v2_vs_cr005_gold_score": v2g["score"],
        "empress_v2_vs_cr005_converged_score": v2c["score"],
        "notes": [
            "Offline only; no CodinGame API or network access.",
            (
                f"Evaluated on default dev split {rel(seeds_path)} ({raw.get('seeds_count', 0)} layouts x 2 seats, sha256={seeds_sha}); no holdout seeds read or generated."
                if Path(seeds_path).resolve() == SEEDS.resolve()
                else f"Evaluated on caller-supplied seeds file {rel(seeds_path)} ({raw.get('seeds_count', 0)} layouts x 2 seats, sha256={seeds_sha})."
            ),
            "Full-length means use games reaching turn 250; exposure-normalized rates divide by exposed turns.",
            "Hard 8-revision tuning cap reached; empress_v3.hpp locked at revision 8 without further tuning.",
        ],
    }
    return payload


def summarize(payload: dict) -> None:
    for row in payload["results"]:
        if row["engine"] != "empress_v3":
            continue
        m = row["metrics"]
        t = m["trains"]
        print(
            f"{row['engine']} vs {row['opponent']} {row['profile']}: "
            f"score={m['score']:.4f} W/D/L={m['wins']}/{m['draws']}/{m['losses']} "
            f"TRAIN all/full={t['mean_per_game']:.2f}/{t['full_length_mean']:.2f} "
            f"late all/full={t['late_mean_per_game']:.2f}/{t['full_length_late_mean']:.2f} "
            f"rate/100e={t['requests_per_100_exposed_turns']:.2f} "
            f"late/100le={t['late_requests_per_100_late_exposed_turns']:.2f} "
            f"peakT={m['peak_towers']['mean']:.2f} heavy={m['heavy_tower_turns_mean']:.1f} "
            f"warn/fault={m['hygiene']['empress_warnings']}/{m['hygiene']['empress_faults']}"
        )
    meta = payload["metadata"]
    print("targets:", json.dumps(meta["qualification_targets"], sort_keys=True))
    print("all targets met:", meta["qualification_targets_all_met"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asan", action="store_true",
                        help="compile with ASan/UBSan and run unit tests + smoke games")
    parser.add_argument("--skip-eval", action="store_true",
                        help="with default mode, skip writing qualify_results.json")
    parser.add_argument("--seeds", type=Path, default=SEEDS)
    args = parser.parse_args()

    if args.asan:
        binary = compile_asan()
        print("[asan] unit tests")
        run([str(binary), "--unit-test", "--seeds", str(args.seeds)])
        print("[asan] smoke games (2 seeds x 2 seats x 2 profiles vs CR-005/007/008/009)")
        run([str(binary), "--smoke", "--seeds", str(args.seeds)])
        print("[asan] PASS")
        return 0

    binary = compile_strict()
    print("[strict] compile clean")
    print("[unit] running unit tests")
    run([str(binary), "--unit-test", "--seeds", str(args.seeds)])

    if args.skip_eval:
        return 0

    raw_path = BUILD / "eval_raw.json"
    print("[eval] running full dev-seed matrix")
    run([str(binary), "--evaluate", "--seeds", str(args.seeds), "--out", str(raw_path)])
    raw = json.loads(raw_path.read_text())
    payload = add_metadata(raw, args.seeds)
    OUT.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    summarize(payload)
    print(f"[eval] wrote {rel(OUT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
