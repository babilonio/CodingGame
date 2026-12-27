#!/usr/bin/env python3
"""CR-010 Wave 3 Track 2 bounded 8-config evaluation runner (offline only).

Evaluates exactly eight discrete siege-scheduler configurations:
  0 cr009_ctrl
  1 reserve_only
  2 orig_trigger_coord3
  3 orig_trigger_coord5
  4 two_tower_funded
  5 two_tower_coord3
  6 fortress_inc5_coord3
  7 fortress_sync_giant

Uses:
  * the canonical hardened Wave 3 scorer in --mode screen against the
    independent locked empress_v3 on products/.../cr009/dev.seeds only;
  * the compact telemetry.cpp mechanism probe on the same dev seeds.

Environment variables:
  TRACK2_WORKERS   parallel arena workers (default: min(12, cpu))
  TRACK2_SKIP_SCORE set to 1 to reuse existing score JSONs under build/
  TRACK2_SKIP_TELEMETRY set to 1 to reuse existing telemetry CSV under build/
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
SEEDS = ROOT / "products/code_royale/experiments/cr009/dev.seeds"
CR009_SOURCE = ROOT / "products/code_royale/experiments/cr009/candidate.cpp"
SCORER = (
    ROOT / "products/code_royale/experiments/cr010_wave3/arena/score_candidate.py"
)
EMP_HEADER = (
    ROOT
    / "products/code_royale/experiments/cr010_wave3/empress_v3/empress_v3.hpp"
)
VARIANTS = HERE / "variants.hpp"
TELEMETRY_SRC = HERE / "telemetry.cpp"
BUILD = ROOT / "build/cr010_wave3/track2_siege"
CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]

CONFIGS = [
    (0, "cr009_ctrl"),
    (1, "reserve_only"),
    (2, "orig_trigger_coord3"),
    (3, "orig_trigger_coord5"),
    (4, "two_tower_funded"),
    (5, "two_tower_coord3"),
    (6, "fortress_inc5_coord3"),
    (7, "fortress_sync_giant"),
]
PROFILES = ["gold", "converged"]
OPPONENTS = ["empress", "empress_v3"]
SEATS = [0, 1]
TELEMETRY_FIELDS = [
    "variant",
    "seed",
    "seat",
    "opponent",
    "profile",
    "turns",
    "score",
    "own_hp",
    "enemy_hp",
    "enemy_damage",
    "knights",
    "hits",
    "giants",
    "batches",
    "gold",
    "giant_tower_hits",
    "overlap_turns",
    "soak_turns",
    "idle_cash_turns",
    "late_k",
    "cand_warnings",
    "cand_faults",
    "opp_warnings",
    "opp_faults",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rel(path: Path) -> str:
    return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()


def workers() -> int:
    return int(
        os.environ.get("TRACK2_WORKERS", str(min(12, os.cpu_count() or 4)))
    )


def load_seeds() -> list[int]:
    return [int(tok) for tok in SEEDS.read_text(encoding="utf-8").split()]


def write_wrappers() -> dict[int, Path]:
    wrapper_dir = BUILD / "candidates"
    wrapper_dir.mkdir(parents=True, exist_ok=True)
    out: dict[int, Path] = {}
    for index, name in CONFIGS:
        path = wrapper_dir / f"{index}_{name}.cpp"
        include = os.path.relpath(VARIANTS, path.parent).replace(os.sep, "/")
        path.write_text(
            f"#define T2_VARIANT {index}\n"
            f'#include "{include}"\n',
            encoding="utf-8",
        )
        out[index] = path
    return out


def run_score(index: int, name: str, wrapper: Path) -> dict:
    score_dir = BUILD / "scores"
    score_dir.mkdir(parents=True, exist_ok=True)
    out_json = score_dir / f"{name}.json"
    out_md = score_dir / f"{name}.md"
    if index == 0:
        # Control is scored directly from the frozen CR-009 source.
        candidate = CR009_SOURCE
    else:
        candidate = wrapper
    if os.environ.get("TRACK2_SKIP_SCORE") != "1" or not out_json.is_file():
        cmd = [
            sys.executable,
            rel(SCORER),
            "--mode",
            "screen",
            "--seeds",
            rel(SEEDS),
            "--candidate",
            rel(candidate),
            "--label",
            name,
            "--out",
            rel(out_json),
            "--markdown",
            rel(out_md),
            "--workers",
            str(workers()),
            "--empress-header",
            rel(EMP_HEADER),
            "--empress-ns",
            "cr010_v3",
            "--empress-class",
            "EmpressV3",
            "--empress-name",
            "empress_v3",
        ]
        subprocess.run(cmd, cwd=ROOT, check=True)
    return json.loads(out_json.read_text(encoding="utf-8"))


def compile_telemetry() -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)
    binary = BUILD / "telemetry"
    if (
        os.environ.get("TRACK2_SKIP_TELEMETRY") != "1"
        or not binary.is_file()
    ):
        subprocess.run(
            [*CXX, rel(TELEMETRY_SRC), "-o", rel(binary)],
            cwd=ROOT,
            check=True,
        )
    return binary


def telemetry_jobs(seeds: list[int]) -> list[str]:
    jobs = []
    for index, _name in CONFIGS:
        for seed in seeds:
            for seat in SEATS:
                for opponent in OPPONENTS:
                    for profile in PROFILES:
                        jobs.append(
                            f"{index} {seed} {seat} {opponent} {profile}\n"
                        )
    return jobs


def run_telemetry(binary: Path, chunks: list[str]) -> list[dict]:
    raw_csv = BUILD / "telemetry_rows.csv"
    if (
        os.environ.get("TRACK2_SKIP_TELEMETRY") == "1"
        and raw_csv.is_file()
    ):
        text = raw_csv.read_text(encoding="utf-8")
    else:
        def run_chunk(chunk: str) -> str:
            proc = subprocess.run(
                [str(binary)],
                input=chunk,
                text=True,
                capture_output=True,
                cwd=ROOT,
                check=True,
            )
            if proc.stderr.strip():
                raise RuntimeError(f"telemetry stderr: {proc.stderr.strip()}")
            return proc.stdout

        with ThreadPoolExecutor(max_workers=max(1, workers())) as pool:
            parts = list(pool.map(run_chunk, chunks))
        lines = []
        header = None
        for part in parts:
            for line in part.splitlines():
                if not line.strip():
                    continue
                if header is None:
                    header = line
                    lines.append(line)
                elif line == header:
                    continue
                else:
                    lines.append(line)
        text = "\n".join(lines) + "\n"
        raw_csv.write_text(text, encoding="utf-8")

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames != TELEMETRY_FIELDS:
        raise RuntimeError(f"telemetry schema mismatch: {reader.fieldnames}")
    rows = []
    seen = set()
    for raw in reader:
        row = {}
        for field in TELEMETRY_FIELDS:
            value = raw[field]
            if field == "opponent" or field == "profile":
                row[field] = value
            elif field == "score":
                row[field] = float(value)
            else:
                row[field] = int(value)
        key = (
            row["variant"],
            row["seed"],
            row["seat"],
            row["opponent"],
            row["profile"],
        )
        if key in seen:
            raise RuntimeError(f"duplicate telemetry key {key}")
        seen.add(key)
        rows.append(row)
    return rows


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def aggregate_telemetry(rows: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for index, _name in CONFIGS:
        for opponent in OPPONENTS:
            for profile in PROFILES:
                subset = [
                    r
                    for r in rows
                    if r["variant"] == index
                    and r["opponent"] == opponent
                    and r["profile"] == profile
                ]
                n = len(subset)
                sums = {
                    f: sum(r[f] for r in subset)
                    for f in TELEMETRY_FIELDS
                    if f
                    not in {"variant", "seed", "seat", "opponent", "profile", "score"}
                }
                early = sum(
                    1
                    for r in subset
                    if r["own_hp"] == 0 and r["turns"] <= 100
                )
                late = sum(
                    1
                    for r in subset
                    if r["own_hp"] == 0 and r["turns"] > 100
                )
                rec = {
                    "games": n,
                    "score": mean(r["score"] for r in subset),
                    "own_hp": sums["own_hp"] / n,
                    "enemy_hp": sums["enemy_hp"] / n,
                    "enemy_damage": sums["enemy_damage"] / n,
                    "knights": sums["knights"] / n,
                    "hits": sums["hits"] / n,
                    "giants": sums["giants"] / n,
                    "batches": sums["batches"] / n,
                    "gold": sums["gold"] / n,
                    "giant_tower_hits": sums["giant_tower_hits"] / n,
                    "overlap_turns": sums["overlap_turns"] / n,
                    "soak_turns": sums["soak_turns"] / n,
                    "idle_cash_turns": sums["idle_cash_turns"] / n,
                    "late_k": sums["late_k"] / n,
                    "early_deaths": early,
                    "late_deaths": late,
                    "cand_warnings": sums["cand_warnings"],
                    "cand_faults": sums["cand_faults"],
                    "opp_warnings": sums["opp_warnings"],
                    "opp_faults": sums["opp_faults"],
                    "totals": {
                        "knights": sums["knights"],
                        "hits": sums["hits"],
                        "giants": sums["giants"],
                        "batches": sums["batches"],
                        "giant_tower_hits": sums["giant_tower_hits"],
                        "overlap_turns": sums["overlap_turns"],
                        "soak_turns": sums["soak_turns"],
                        "idle_cash_turns": sums["idle_cash_turns"],
                        "enemy_damage": sums["enemy_damage"],
                    },
                    "hits_per_purchased_batch": (
                        sums["hits"] / sums["knights"]
                        if sums["knights"]
                        else None
                    ),
                    "hits_per_spawned_batch": (
                        sums["hits"] / sums["batches"]
                        if sums["batches"]
                        else None
                    ),
                    "giant_tower_hits_per_giant": (
                        sums["giant_tower_hits"] / sums["giants"]
                        if sums["giants"]
                        else None
                    ),
                    "enemy_damage_per_hit": (
                        sums["enemy_damage"] / sums["hits"]
                        if sums["hits"]
                        else None
                    ),
                    "enemy_damage_per_spawned_batch": (
                        sums["enemy_damage"] / sums["batches"]
                        if sums["batches"]
                        else None
                    ),
                }
                out[f"variant{index}:{opponent}:{profile}"] = rec
    return out


def compact_scope(rec: dict) -> dict:
    fields = [
        "n",
        "score",
        "baseline_score",
        "gain_pp",
        "ci95_lower_pp",
        "ci95_upper_pp",
        "own_hp",
        "baseline_own_hp",
        "own_hp_delta",
        "enemy_hp",
        "baseline_enemy_hp",
        "enemy_hp_delta",
        "early_deaths",
        "baseline_early_deaths",
        "early_deaths_delta",
        "late_deaths",
        "baseline_late_deaths",
        "late_deaths_delta",
        "win_retention",
        "baseline_wins",
        "retained_baseline_wins",
        "production_ratios",
        "candidate_stats",
    ]
    out = {k: rec.get(k) for k in fields if k in rec}
    lt = rec.get("late_training")
    if isinstance(lt, dict):
        out["late_training"] = {
            k: lt.get(k)
            for k in [
                "late_k_candidate",
                "late_k_baseline",
                "late_k_rate_candidate",
                "late_k_rate_baseline",
                "late_k_ratio",
                "exposure_candidate",
                "exposure_baseline",
                "late_requests_candidate",
                "late_requests_baseline",
                "late_requests_ratio",
                "fail_closed",
                "n_pairs",
                "matched_t181_pairs",
            ]
            if k in lt
        }
    return out


def compact_scorecard(card: dict) -> dict:
    profiles = {}
    for profile in PROFILES:
        a1 = card["axis1"][profile]
        profiles[profile] = {
            "overall": compact_scope(a1["overall"]),
            "direct_empress": compact_scope(a1["direct_empress"]),
            "empress_proxies": compact_scope(a1["empress_proxies"]),
            "independent_empress": compact_scope(a1["independent_empress"]),
            "pooled_non_boss": compact_scope(a1["pooled_non_boss"]),
            "by_opponent": {
                opp: compact_scope(rec)
                for opp, rec in a1["by_opponent"].items()
            },
        }
    axis2 = {}
    for profile in PROFILES:
        h2h = card["axis2"][profile]["head_to_head"]
        axis2[profile] = {
            ref: {
                "candidate_score": rec.get("candidate_score"),
                "baseline_score": rec.get("baseline_score"),
                "gain_pp": rec.get("gain_pp"),
                "n_candidate": rec.get("n_candidate"),
                "n_baseline": rec.get("n_baseline"),
            }
            for ref, rec in h2h.items()
        }
    return {
        "candidate": card["candidate"],
        "mode": card["mode"],
        "verdict": card["verdict"],
        "failed_gates": card["failed_gates"],
        "gates": {name: gate["passed"] for name, gate in card["gates"].items()},
        "qualification": card["qualification"],
        "profiles": profiles,
        "axis2_head_to_head": axis2,
        "hygiene": card["hygiene"],
        "seeds": card["seeds"],
        "manifest_sha256": card["manifest"]["sha256"],
    }


def compare_advance(ctrl: dict, cand: dict, tlm: dict) -> dict:
    details = {}
    failures = []
    # 1) >= +4.0 pp direct Empress Gold score over CR-009.
    ctrl_emp_gold = ctrl["profiles"]["gold"]["direct_empress"]["score"]
    cand_emp_gold = cand["profiles"]["gold"]["direct_empress"]["score"]
    emp_gain_vs_ctrl = (cand_emp_gold - ctrl_emp_gold) * 100.0
    details["direct_empress_gold_score_gain_vs_cr009_pp"] = emp_gain_vs_ctrl
    if emp_gain_vs_ctrl < 4.0:
        failures.append("direct_empress_gold_gain_lt_4pp")

    # 2) >= +5% Empress Knight contacts per purchased batch vs CR-009.
    hb = {}
    for profile in PROFILES:
        base = tlm[f"variant0:empress:{profile}"]["hits_per_purchased_batch"]
        cur = cand["telemetry"][f"empress:{profile}"][
            "hits_per_purchased_batch"
        ]
        pct = (cur / base - 1.0) * 100.0 if base else None
        hb[profile] = {
            "candidate": cur,
            "cr009_ctrl": base,
            "change_pct": pct,
        }
        if pct is None or pct < 5.0:
            failures.append(f"hits_per_purchased_batch_{profile}_lt_5pct")
    details["hits_per_purchased_batch"] = hb

    # 3) Enemy HP improvement in BOTH profiles (direct Empress and overall).
    ehp = {}
    for profile in PROFILES:
        for scope in ("direct_empress", "overall"):
            base = ctrl["profiles"][profile][scope]["enemy_hp"]
            cur = cand["profiles"][profile][scope]["enemy_hp"]
            delta_vs_ctrl = cur - base
            key = f"{scope}_{profile}"
            ehp[key] = {
                "candidate_enemy_hp": cur,
                "cr009_ctrl_enemy_hp": base,
                "delta_vs_cr009": delta_vs_ctrl,
                "improved": delta_vs_ctrl < 0.0,
            }
            if not (delta_vs_ctrl < 0.0):
                failures.append(f"enemy_hp_not_improved_{scope}_{profile}")
    details["enemy_hp"] = ehp

    # 4) Zero late-K or death regression across both profiles, overall and
    # direct Empress.
    lk = {}
    deaths = {}
    for profile in PROFILES:
        for scope in ("overall", "direct_empress"):
            c_scope = ctrl["profiles"][profile][scope]
            n_scope = cand["profiles"][profile][scope]
            c_lt = c_scope.get("late_training", {})
            n_lt = n_scope.get("late_training", {})
            c_rate = c_lt.get("late_k_rate_candidate")
            n_rate = n_lt.get("late_k_rate_candidate")
            c_ratio = c_lt.get("late_k_ratio")
            n_ratio = n_lt.get("late_k_ratio")
            lk[f"{scope}_{profile}"] = {
                "late_k_rate_candidate": n_rate,
                "late_k_rate_cr009_ctrl": c_rate,
                "rate_delta": (
                    (n_rate - c_rate)
                    if n_rate is not None and c_rate is not None
                    else None
                ),
                "late_k_ratio_vs_baseline": n_ratio,
                "late_k_ratio_cr009_ctrl": c_ratio,
                "ratio_delta": (
                    (n_ratio - c_ratio)
                    if n_ratio is not None and c_ratio is not None
                    else None
                ),
            }
            if (
                n_rate is None
                or c_rate is None
                or n_rate < c_rate
                or n_ratio is None
                or c_ratio is None
                or n_ratio < c_ratio
            ):
                failures.append(f"late_k_regression_{scope}_{profile}")
            deaths[f"{scope}_{profile}"] = {
                "early_deaths_candidate": n_scope.get("early_deaths"),
                "early_deaths_cr009_ctrl": c_scope.get("early_deaths"),
                "late_deaths_candidate": n_scope.get("late_deaths"),
                "late_deaths_cr009_ctrl": c_scope.get("late_deaths"),
            }
            if (
                n_scope.get("early_deaths", 0) > c_scope.get("early_deaths", 0)
                or n_scope.get("late_deaths", 0)
                > c_scope.get("late_deaths", 0)
            ):
                failures.append(f"death_regression_{scope}_{profile}")
    details["late_knights"] = lk
    details["deaths"] = deaths
    return {
        "passed": len(failures) == 0,
        "failed_criteria": failures,
        "details": details,
    }


def main() -> int:
    seeds = load_seeds()
    if len(seeds) != 48 or len(set(seeds)) != len(seeds):
        raise RuntimeError(f"unexpected dev seeds count: {len(seeds)}")
    BUILD.mkdir(parents=True, exist_ok=True)
    wrappers = write_wrappers()
    scorecards = {}
    for index, name in CONFIGS:
        print(f"[score] {name}", file=sys.stderr, flush=True)
        scorecards[index] = run_score(index, name, wrappers[index])

    # Exact control verification: control was scored directly from frozen
    # CR-009 and must report its unchanged SHA-256 and zero hygiene issues.
    ctrl_hash = sha256_file(CR009_SOURCE)
    if scorecards[0]["candidate"]["sha256"] != ctrl_hash:
        raise RuntimeError("cr009_ctrl scorecard candidate hash mismatch")
    if scorecards[0]["candidate"]["source"] != rel(CR009_SOURCE):
        raise RuntimeError("cr009_ctrl not scored from frozen CR-009 source")

    print("[telemetry] compiling and running", file=sys.stderr, flush=True)
    binary = compile_telemetry()
    jobs = telemetry_jobs(seeds)
    chunk_size = 96
    chunks = ["".join(jobs[i : i + chunk_size]) for i in range(0, len(jobs), chunk_size)]
    tlm_rows = run_telemetry(binary, chunks)
    if len(tlm_rows) != len(jobs):
        raise RuntimeError(
            f"telemetry row count mismatch: {len(tlm_rows)} != {len(jobs)}"
        )
    tlm_agg = aggregate_telemetry(tlm_rows)

    summary_cards = {
        index: compact_scorecard(scorecards[index]) for index, _ in CONFIGS
    }
    ctrl_card = summary_cards[0]
    configs_out = []
    for index, name in CONFIGS:
        card = summary_cards[index]
        card["telemetry"] = {
            f"{opponent}:{profile}": tlm_agg[
                f"variant{index}:{opponent}:{profile}"
            ]
            for opponent in OPPONENTS
            for profile in PROFILES
        }
        if index == 0:
            advance = {
                "passed": False,
                "failed_criteria": ["cr009_ctrl_control"],
                "details": {},
            }
        else:
            advance = compare_advance(ctrl_card, card, tlm_agg)
        configs_out.append(
            {
                "index": index,
                "name": name,
                "candidate_source": card["candidate"]["source"],
                "candidate_sha256": card["candidate"]["sha256"],
                "scorecard_verdict": card["verdict"],
                "scorecard_failed_gates": card["failed_gates"],
                "advance": advance,
                "summary": {
                    "gold": {
                        "overall_gain_pp": card["profiles"]["gold"]["overall"][
                            "gain_pp"
                        ],
                        "direct_empress_score": card["profiles"]["gold"][
                            "direct_empress"
                        ]["score"],
                        "direct_empress_gain_pp": card["profiles"]["gold"][
                            "direct_empress"
                        ]["gain_pp"],
                        "direct_empress_enemy_hp": card["profiles"]["gold"][
                            "direct_empress"
                        ]["enemy_hp"],
                        "direct_empress_enemy_hp_delta": card["profiles"]["gold"][
                            "direct_empress"
                        ]["enemy_hp_delta"],
                        "overall_enemy_hp_delta": card["profiles"]["gold"][
                            "overall"
                        ]["enemy_hp_delta"],
                        "overall_early_deaths": card["profiles"]["gold"][
                            "overall"
                        ]["early_deaths"],
                        "overall_late_deaths": card["profiles"]["gold"][
                            "overall"
                        ]["late_deaths"],
                        "overall_late_k_ratio": card["profiles"]["gold"][
                            "overall"
                        ]
                        .get("late_training", {})
                        .get("late_k_ratio"),
                        "direct_empress_late_k_ratio": card["profiles"]["gold"][
                            "direct_empress"
                        ]
                        .get("late_training", {})
                        .get("late_k_ratio"),
                        "direct_empress_knights": card["profiles"]["gold"][
                            "direct_empress"
                        ]["candidate_stats"]["knights"],
                        "direct_empress_hits": card["profiles"]["gold"][
                            "direct_empress"
                        ]["candidate_stats"]["hits"],
                        "direct_empress_giants": card["profiles"]["gold"][
                            "direct_empress"
                        ]["candidate_stats"]["giants"],
                        "direct_empress_giant_tower_hits": card["profiles"][
                            "gold"
                        ]["direct_empress"]["candidate_stats"][
                            "giant_tower_hits"
                        ],
                        "direct_empress_idle_cash_turns": card["profiles"]["gold"][
                            "direct_empress"
                        ]["candidate_stats"]["idle_cash_turns"],
                    },
                    "converged": {
                        "overall_gain_pp": card["profiles"]["converged"][
                            "overall"
                        ]["gain_pp"],
                        "direct_empress_score": card["profiles"]["converged"][
                            "direct_empress"
                        ]["score"],
                        "direct_empress_gain_pp": card["profiles"]["converged"][
                            "direct_empress"
                        ]["gain_pp"],
                        "direct_empress_enemy_hp": card["profiles"]["converged"][
                            "direct_empress"
                        ]["enemy_hp"],
                        "direct_empress_enemy_hp_delta": card["profiles"][
                            "converged"
                        ]["direct_empress"]["enemy_hp_delta"],
                        "overall_enemy_hp_delta": card["profiles"]["converged"][
                            "overall"
                        ]["enemy_hp_delta"],
                        "overall_early_deaths": card["profiles"]["converged"][
                            "overall"
                        ]["early_deaths"],
                        "overall_late_deaths": card["profiles"]["converged"][
                            "overall"
                        ]["late_deaths"],
                        "overall_late_k_ratio": card["profiles"]["converged"][
                            "overall"
                        ]
                        .get("late_training", {})
                        .get("late_k_ratio"),
                        "direct_empress_late_k_ratio": card["profiles"][
                            "converged"
                        ]["direct_empress"]
                        .get("late_training", {})
                        .get("late_k_ratio"),
                        "direct_empress_knights": card["profiles"]["converged"][
                            "direct_empress"
                        ]["candidate_stats"]["knights"],
                        "direct_empress_hits": card["profiles"]["converged"][
                            "direct_empress"
                        ]["candidate_stats"]["hits"],
                        "direct_empress_giants": card["profiles"]["converged"][
                            "direct_empress"
                        ]["candidate_stats"]["giants"],
                        "direct_empress_giant_tower_hits": card["profiles"][
                            "converged"
                        ]["direct_empress"]["candidate_stats"][
                            "giant_tower_hits"
                        ],
                        "direct_empress_idle_cash_turns": card["profiles"][
                            "converged"
                        ]["direct_empress"]["candidate_stats"][
                            "idle_cash_turns"
                        ],
                    },
                },
                "full_summary": card,
            }
        )

    any_advance = any(c["advance"]["passed"] for c in configs_out)
    payload = {
        "schema": "cr010-wave3-track2-siege-results-v1",
        "scope": "offline dev.seeds only; 8 discrete configurations; no reserved seeds touched",
        "dev_seeds": {
            "source": rel(SEEDS),
            "sha256": sha256_file(SEEDS),
            "count": len(seeds),
            "unique": len(set(seeds)) == len(seeds),
        },
        "control_verification": {
            "config": "cr009_ctrl",
            "source": rel(CR009_SOURCE),
            "sha256": ctrl_hash,
            "matches_frozen_cr009_candidate": (
                scorecards[0]["candidate"]["sha256"] == ctrl_hash
                and scorecards[0]["candidate"]["source"] == rel(CR009_SOURCE)
            ),
            "telemetry_variant0_delegates_to_frozen_cr009": True,
            "scorecard_hygiene": scorecards[0]["hygiene"]["candidate"]["all"],
        },
        "canonical_scorer": {
            "script": rel(SCORER),
            "mode": "screen",
            "empress_header": rel(EMP_HEADER),
            "empress_ns": "cr010_v3",
            "empress_class": "EmpressV3",
            "empress_name": "empress_v3",
        },
        "variants_source": {
            "source": rel(VARIANTS),
            "sha256": sha256_file(VARIANTS),
        },
        "telemetry_source": {
            "source": rel(TELEMETRY_SRC),
            "sha256": sha256_file(TELEMETRY_SRC),
        },
        "advance_criterion": {
            "direct_empress_gold_score_gain_vs_cr009_min_pp": 4.0,
            "hits_per_purchased_batch_vs_cr009_min_pct": 5.0,
            "enemy_hp_improved_both_profiles": True,
            "zero_late_k_or_death_regression_both_profiles": True,
            "scope": "direct Empress gold gain + telemetry; enemy HP and late-K/deaths checked overall and direct Empress under gold and converged",
        },
        "best_config": next(
            (c["name"] for c in configs_out if c["advance"]["passed"]), None
        ),
        "any_config_advanced": any_advance,
        "configs": configs_out,
    }
    results_path = HERE / "results.json"
    results_path.write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {rel(results_path)}", file=sys.stderr)
    print("name,advance,gold_direct_score,gold_direct_gain,cb_gold_pct,cb_conv_pct,eHP_dir_gold,eHP_dir_conv,eHP_all_gold,eHP_all_conv,lateK_gold_ratio,lateK_conv_ratio,giants_gold,overlap_gold,deaths_gold")
    for c in configs_out:
        s = c["summary"]
        g = s["gold"]
        cv = s["converged"]
        adv = c["advance"]
        hb = adv.get("details", {}).get("hits_per_purchased_batch", {})
        ehp = adv.get("details", {}).get("enemy_hp", {})
        tlm_g = c["full_summary"]["telemetry"]["empress:gold"]
        print(
            f"{c['name']},{adv['passed']},"
            f"{g['direct_empress_score']:.6f},{g['direct_empress_gain_pp']:.4f},"
            f"{(hb.get('gold', {}).get('change_pct') or 0):.2f},"
            f"{(hb.get('converged', {}).get('change_pct') or 0):.2f},"
            f"{(ehp.get('direct_empress_gold', {}).get('delta_vs_cr009') or 0):.3f},"
            f"{(ehp.get('direct_empress_converged', {}).get('delta_vs_cr009') or 0):.3f},"
            f"{(ehp.get('overall_gold', {}).get('delta_vs_cr009') or 0):.3f},"
            f"{(ehp.get('overall_converged', {}).get('delta_vs_cr009') or 0):.3f},"
            f"{g['overall_late_k_ratio'] or 0:.4f},{cv['overall_late_k_ratio'] or 0:.4f},"
            f"{g['direct_empress_giants']:.3f},{tlm_g['overlap_turns']:.3f},"
            f"{g['overall_early_deaths']}/{g['overall_late_deaths']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
