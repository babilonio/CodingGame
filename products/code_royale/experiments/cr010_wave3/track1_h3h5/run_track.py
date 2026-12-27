#!/usr/bin/env python3
"""CR-010 Wave 3 Track 1: controlled 2x2x2 H3/H5 factorial on CR-009.

Offline, dev-only runner. Generates exactly eight standalone C++17 candidate
files in build/cr010_wave3/track1_h3h5/ from variants.hpp, strict-compiles
them and telemetry.cpp, verifies the CR-009 control configuration reproduces
frozen cr009/candidate.cpp output byte-identically over the full dev matrix,
runs ASan/UBSan smoke across all eight configurations, scores all eight via
the canonical Wave 3 hardened scorer with empress_v3, runs the telemetry probe
over the dev panel, and writes results.json in this directory.

No network or CodinGame API calls are made. Only cr009/dev.seeds is read.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build" / "cr010_wave3" / "track1_h3h5"
SEEDS_PATH = ROOT / "products/code_royale/experiments/cr009/dev.seeds"
CR009_SOURCE = ROOT / "products/code_royale/experiments/cr009/candidate.cpp"
CR005_SOURCE = ROOT / "products/code_royale/releases/42109365.cpp"
ARENA_SOURCE = ROOT / "products/code_royale/experiments/cr010_wave3/arena/two_axis_arena.cpp"
SCORE_SCRIPT = ROOT / "products/code_royale/experiments/cr010_wave3/arena/score_candidate.py"
EMP_HEADER = ROOT / "products/code_royale/experiments/cr010_wave3/empress_v3/empress_v3.hpp"
TEMPLATE = HERE / "variants.hpp"
TELEMETRY_SRC = HERE / "telemetry.cpp"

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
ASAN_CXX = [
    "g++", "-std=c++17", "-O1", "-g", "-fsanitize=address,undefined",
    "-fno-omit-frame-pointer", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
]
PANEL = ["empress", "rampart", "grow", "wall", "blitz", "empress_v3"]
REFS = ["cr005", "cr007", "cr008", "cr009"]
PROFILES = ["gold", "converged"]
SEATS = [0, 1]

# Ordered exactly like variants.hpp factorial_configs(): A gate x B cap x C stop.
CONFIGS = [
    ("h3_5_h5_off_stop_off", 5, 0, 0),   # CR-009 control
    ("h3_5_h5_off_stop_on", 5, 0, 1),
    ("h3_5_h5_400_stop_off", 5, 400, 0),
    ("h3_5_h5_400_stop_on", 5, 400, 1),
    ("h3_3_h5_off_stop_off", 3, 0, 0),
    ("h3_3_h5_off_stop_on", 3, 0, 1),
    ("h3_3_h5_400_stop_off", 3, 400, 0),
    ("h3_3_h5_400_stop_on", 3, 400, 1),
]
CONTROL_NAME = "h3_5_h5_off_stop_off"

TELEM_INT_FIELDS = {
    "seed", "seat", "turns", "own_hp", "enemy_hp", "early", "late",
    "builds_mine", "builds_tower", "builds_barracks", "builds_bar_k",
    "builds_bar_g", "repairs", "travels", "tower_losses",
    "first_tower_loss_turn", "tower_recovered", "tower_recovery_turns",
    "first_trailing_turn", "recovered", "recovery_turns", "trailing_turns",
    "action_diffs", "action_diffs_a", "action_diffs_b", "action_diffs_c",
    "h5_guard_turns", "h3_pressure_count1_turns", "h3_gate_window_turns",
    "h3_triggered_turns", "h5_standing_repair_candidates",
    "h5_standing_repair_blocked", "h5_remote_repair_candidates",
    "h5_remote_repair_blocked", "h5_fourth_tower_want_turns",
    "h5_fourth_tower_suppressed", "cand_warnings", "cand_faults",
    "opp_warnings", "opp_faults",
}


def sha256_path(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rel(path: Path) -> str:
    return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()


def mean(values):
    vals = list(values)
    return sum(vals) / len(vals) if vals else None


def load_seeds() -> list[int]:
    tokens = SEEDS_PATH.read_text(encoding="utf-8").split()
    seeds = [int(tok) for tok in tokens]
    if not seeds or len(seeds) != len(set(seeds)):
        raise ValueError("dev.seeds must be nonempty and unique")
    return seeds


def run_subprocess(cmd, *, cwd=ROOT, input_text=None, timeout=300):
    return subprocess.run(
        cmd, cwd=cwd, input=input_text, text=True, capture_output=True,
        timeout=timeout, check=False,
    )


def compile_strict(src: Path, out: Path, *, asan: bool = False):
    cmd = [*(ASAN_CXX if asan else CXX), str(src), "-o", str(out)]
    proc = run_subprocess(cmd)
    if proc.returncode != 0:
        raise RuntimeError(
            f"strict compile failed for {src}: {proc.stderr.strip()}"
        )
    return proc


def compile_arena(candidate: Path, tag: str, *, asan: bool = False) -> Path:
    out = BUILD / f"arena_{'asan_' if asan else ''}{tag}"
    quoted_header = json.dumps(str(EMP_HEADER.resolve()))
    quoted_name = json.dumps("empress_v3")
    cmd = [
        *(ASAN_CXX if asan else CXX),
        f"-DCANDIDATE_HEADER={json.dumps(str(candidate.resolve()))}",
        f"-DIND_EMPREss_HEADER={quoted_header}",
        f"-DIND_EMPRESS_HEADER={quoted_header}",
        "-DIND_EMPREss_NS=cr010_v3",
        "-DIND_EMPRESS_NS=cr010_v3",
        "-DIND_EMPREss_CLASS=EmpressV3",
        "-DIND_EMPRESS_CLASS=EmpressV3",
        f"-DIND_EMPREss_NAME={quoted_name}",
        f"-DIND_EMPRESS_NAME={quoted_name}",
        str(ARENA_SOURCE),
        "-o", str(out),
    ]
    proc = run_subprocess(cmd)
    if proc.returncode != 0:
        raise RuntimeError(
            f"arena compile failed for {tag}: {proc.stderr.strip()}"
        )
    return out


def run_chunks(binary: Path, job_lines: list[str], workers: int,
               chunk_size: int = 24):
    chunks = [
        job_lines[i:i + chunk_size]
        for i in range(0, len(job_lines), chunk_size)
    ]

    def run_one(chunk):
        proc = run_subprocess(
            [str(binary)], input_text="".join(chunk), timeout=300
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"{binary.name} failed exit={proc.returncode}: "
                f"{proc.stderr.strip()}"
            )
        return proc

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        procs = list(pool.map(run_one, chunks))
    return procs


def parse_arena_outputs(procs):
    rows = []
    header = None
    for proc in procs:
        lines = proc.stdout.splitlines()
        if not lines:
            continue
        if header is None:
            header = lines[0]
        elif lines[0] != header:
            raise ValueError("inconsistent arena CSV header across chunks")
        reader = csv.DictReader(lines)
        for raw in reader:
            row = {}
            for key, value in raw.items():
                if key in ("opponent", "profile"):
                    row[key] = value
                elif key == "score":
                    row[key] = float(value)
                else:
                    row[key] = int(value)
            rows.append(row)
    return header, rows


def generate_candidates():
    text = TEMPLATE.read_text(encoding="utf-8")
    marker = "#pragma once\n"
    if text.startswith(marker):
        text = text[len(marker):]
    BUILD.mkdir(parents=True, exist_ok=True)
    generated = {}
    for name, gate, cap, stop in CONFIGS:
        prefix = (
            "// Generated standalone CR-010 Wave 3 Track 1 candidate.\n"
            f"// config={name} h3_second_gate={gate} "
            f"h5_repair_cap={cap} h5_stop4={stop}\n"
            f"#define TRACK1_H3_SECOND_GATE {gate}\n"
            f"#define TRACK1_H5_REPAIR_CAP {cap}\n"
            f"#define TRACK1_H5_STOP4 {stop}\n"
        )
        path = BUILD / f"candidate_{name}.cpp"
        path.write_text(prefix + text, encoding="utf-8")
        generated[name] = path
    return generated


def score_card(candidate: Path, name: str):
    out_json = BUILD / f"score_{name}.json"
    out_md = BUILD / f"score_{name}.md"
    cand_sha = sha256_path(candidate)
    if out_json.is_file():
        try:
            card = json.loads(out_json.read_text(encoding="utf-8"))
            if (
                card.get("mode") == "screen"
                and card.get("candidate", {}).get("label") == name
                and card.get("candidate", {}).get("sha256") == cand_sha
                and card.get("seeds", {}).get("sha256") == sha256_path(SEEDS_PATH)
                and card.get("baseline", {}).get("sha256") == sha256_path(CR005_SOURCE)
                and "empress_v3" in card.get("panel", [])
            ):
                print(f"[score] reuse {name}", flush=True)
                return card, out_json, True
        except (ValueError, OSError):
            pass
    cmd = [
        "python3", str(SCORE_SCRIPT),
        "--mode", "screen",
        "--empress-header", rel(EMP_HEADER),
        "--empress-ns", "cr010_v3",
        "--empress-class", "EmpressV3",
        "--empress-name", "empress_v3",
        "--candidate", rel(candidate),
        "--label", name,
        "--out", rel(out_json),
        "--markdown", rel(out_md),
    ]
    print(f"[score] running canonical scorer for {name} ...", flush=True)
    proc = run_subprocess(cmd, timeout=1800)
    if proc.returncode != 0:
        raise RuntimeError(
            f"scorer failed for {name}: {proc.stderr.strip()}\n{proc.stdout}"
        )
    card = json.loads(out_json.read_text(encoding="utf-8"))
    return card, out_json, False


def full_matrix_jobs(seeds: list[int]) -> list[str]:
    jobs = []
    for profile in PROFILES:
        for opponent in PANEL:
            for seed in seeds:
                for seat in SEATS:
                    jobs.append(f"1 {seed} {seat} {opponent} {profile}\n")
    for profile in PROFILES:
        for ref in REFS:
            for seed in seeds:
                for seat in SEATS:
                    jobs.append(f"2 {seed} {seat} {ref} {profile}\n")
    return jobs


def verify_control_identity(control_candidate: Path, seeds: list[int],
                            workers: int):
    cache = BUILD / "control_identity.json"
    key = hashlib.sha256(
        "\n".join([
            sha256_path(control_candidate),
            sha256_path(CR009_SOURCE),
            sha256_path(ARENA_SOURCE),
            sha256_path(EMP_HEADER),
            sha256_path(SEEDS_PATH),
            ",".join(f"{c[0]}:{c[1]}:{c[2]}:{c[3]}" for c in CONFIGS),
        ]).encode()
    ).hexdigest()
    if cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("cache_key") == key and data.get("identical") is True:
                print("[identity] reuse cached CR-009 control identity check", flush=True)
                return data
        except (ValueError, OSError):
            pass
    jobs = full_matrix_jobs(seeds)
    ctrl_bin = compile_arena(control_candidate, "identity_control")
    ref_bin = compile_arena(CR009_SOURCE, "identity_frozen_cr009")
    start = time.perf_counter()
    ctrl_procs = run_chunks(ctrl_bin, jobs, workers)
    ref_procs = run_chunks(ref_bin, jobs, workers)
    ctrl_text = "".join(p.stdout for p in ctrl_procs)
    ref_text = "".join(p.stdout for p in ref_procs)
    identical = ctrl_text == ref_text
    header, ctrl_rows = parse_arena_outputs(ctrl_procs)
    _, ref_rows = parse_arena_outputs(ref_procs)
    if not header or len(ctrl_rows) != len(jobs) or len(ref_rows) != len(jobs):
        raise RuntimeError("control identity matrix row count mismatch")
    if not identical:
        raise RuntimeError("CR-009 control output differs from frozen cr009/candidate.cpp")
    for row in ctrl_rows:
        if any(row[k] != 0 for k in (
            "cand_warnings", "cand_faults", "opp_warnings", "opp_faults"
        )):
            raise RuntimeError("control identity run has warnings/faults")
    data = {
        "cache_key": key,
        "identical": True,
        "compared_games": len(jobs),
        "rows_exact_match": True,
        "output_sha256": hashlib.sha256(ctrl_text.encode()).hexdigest(),
        "frozen_output_sha256": hashlib.sha256(ref_text.encode()).hexdigest(),
        "cand_warnings": 0,
        "cand_faults": 0,
        "opp_warnings": 0,
        "opp_faults": 0,
        "elapsed_s": round(time.perf_counter() - start, 3),
    }
    cache.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"[identity] {len(jobs)} games byte-identical", flush=True)
    return data


def run_telemetry(generated: dict[str, Path], seeds: list[int], workers: int):
    tm_binary = BUILD / "telemetry"
    compile_strict(TELEMETRY_SRC, tm_binary)
    jobs = []
    for name, _, _, _ in CONFIGS:
        for profile in PROFILES:
            for opponent in PANEL:
                for seed in seeds:
                    for seat in SEATS:
                        jobs.append(
                            f"{name} {seed} {seat} {opponent} {profile}\n"
                        )
    cache_key = hashlib.sha256(
        "\n".join([
            sha256_path(TEMPLATE),
            sha256_path(TELEMETRY_SRC),
            sha256_path(SEEDS_PATH),
            "".join(jobs),
        ]).encode()
    ).hexdigest()[:16]
    cache = BUILD / f"telemetry_rows_{cache_key}.csv"
    if cache.is_file():
        text = cache.read_text(encoding="utf-8")
        rows = parse_telemetry_text(text)
        if len(rows) == len(jobs):
            print(f"[telemetry] reuse cached rows ({len(rows)})", flush=True)
            return rows, {"reused_cache": True, "games": len(rows)}
    start = time.perf_counter()
    procs = run_chunks(tm_binary, jobs, workers, chunk_size=48)
    rows = []
    header = None
    for proc in procs:
        if proc.stderr.strip():
            raise RuntimeError(f"telemetry stderr: {proc.stderr.strip()}")
        lines = proc.stdout.splitlines()
        if not lines:
            continue
        if header is None:
            header = lines[0]
        elif lines[0] != header:
            raise ValueError("telemetry CSV header mismatch")
        rows.extend(parse_telemetry_text("\n".join(lines) + "\n"))
    keys = set()
    for row in rows:
        key = (
            row["config"], row["seed"], row["seat"],
            row["opponent"], row["profile"],
        )
        if key in keys:
            raise RuntimeError(f"duplicate telemetry row {key}")
        keys.add(key)
        if (row["cand_warnings"] or row["cand_faults"] or
                row["opp_warnings"] or row["opp_faults"]):
            raise RuntimeError(f"telemetry warnings/faults in {key}")
    if len(rows) != len(jobs):
        raise RuntimeError(
            f"telemetry expected {len(jobs)} rows, got {len(rows)}"
        )
    with cache.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=list(rows[0].keys()), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
    elapsed = time.perf_counter() - start
    print(
        f"[telemetry] {len(rows)} games in {elapsed:.2f}s "
        f"({len(rows) / max(elapsed, 1e-9):.0f} games/s)",
        flush=True,
    )
    return rows, {
        "reused_cache": False,
        "games": len(rows),
        "elapsed_s": round(elapsed, 3),
    }


def parse_telemetry_text(text: str):
    rows = []
    reader = csv.DictReader(io.StringIO(text))
    for raw in reader:
        row = {}
        for key, value in raw.items():
            if key in ("config", "opponent", "profile"):
                row[key] = value
            elif key == "score":
                row[key] = float(value)
            elif key in TELEM_INT_FIELDS:
                row[key] = int(value)
            else:
                raise ValueError(f"unexpected telemetry column: {key}")
        rows.append(row)
    return rows


def aggregate_telemetry(rows):
    n = len(rows)

    def m(field):
        return mean(row[field] for row in rows)

    def total(field):
        return sum(row[field] for row in rows)

    loss_rows = [r for r in rows if r["tower_losses"] > 0]
    trail_rows = [r for r in rows if r["first_trailing_turn"] > 0]
    return {
        "games": n,
        "score_mean": m("score"),
        "own_hp_mean": m("own_hp"),
        "enemy_hp_mean": m("enemy_hp"),
        "turns_mean": m("turns"),
        "trailing_turns_per_game": m("trailing_turns"),
        "accepted_builds_per_game": {
            "mine": m("builds_mine"),
            "tower_new": m("builds_tower"),
            "barracks": m("builds_barracks"),
            "barracks_knight": m("builds_bar_k"),
            "barracks_giant": m("builds_bar_g"),
            "tower_repairs": m("repairs"),
        },
        "travel_steps_per_game": m("travels"),
        "tower_losses_total": total("tower_losses"),
        "tower_losses_per_game": m("tower_losses"),
        "games_with_tower_loss": len(loss_rows),
        "tower_recovered_games": sum(r["tower_recovered"] for r in loss_rows),
        "tower_recovery_mean_turns": mean(
            r["tower_recovery_turns"] for r in loss_rows
        ),
        "games_trailing_after_150": len(trail_rows),
        "trailing_recovered_games": sum(r["recovered"] for r in trail_rows),
        "trailing_recovery_mean_turns": mean(
            r["recovery_turns"] for r in trail_rows
        ),
        "action_diffs_total": total("action_diffs"),
        "action_diffs_per_game": m("action_diffs"),
        "action_diffs_by_branch_total": {
            "A_h3_gate": total("action_diffs_a"),
            "B_h5_repair_cap": total("action_diffs_b"),
            "C_h5_stop4": total("action_diffs_c"),
        },
        "branch_opportunities_total": {
            "h3_pressure_count1_turns": total("h3_pressure_count1_turns"),
            "h3_gate_window_turns": total("h3_gate_window_turns"),
            "h3_triggered_turns": total("h3_triggered_turns"),
            "h5_guard_turns": total("h5_guard_turns"),
            "h5_standing_repair_candidates": total(
                "h5_standing_repair_candidates"
            ),
            "h5_standing_repair_blocked": total("h5_standing_repair_blocked"),
            "h5_remote_repair_candidates": total(
                "h5_remote_repair_candidates"
            ),
            "h5_remote_repair_blocked": total("h5_remote_repair_blocked"),
            "h5_fourth_tower_want_turns": total(
                "h5_fourth_tower_want_turns"
            ),
            "h5_fourth_tower_suppressed": total(
                "h5_fourth_tower_suppressed"
            ),
        },
        "branch_opportunities_per_game": {
            "h3_pressure_count1_turns": m("h3_pressure_count1_turns"),
            "h3_gate_window_turns": m("h3_gate_window_turns"),
            "h3_triggered_turns": m("h3_triggered_turns"),
            "h5_guard_turns": m("h5_guard_turns"),
            "h5_standing_repair_candidates": m(
                "h5_standing_repair_candidates"
            ),
            "h5_standing_repair_blocked": m("h5_standing_repair_blocked"),
            "h5_remote_repair_candidates": m("h5_remote_repair_candidates"),
            "h5_remote_repair_blocked": m("h5_remote_repair_blocked"),
            "h5_fourth_tower_want_turns": m("h5_fourth_tower_want_turns"),
            "h5_fourth_tower_suppressed": m("h5_fourth_tower_suppressed"),
        },
        "warnings_total": total("cand_warnings") + total("opp_warnings"),
        "faults_total": sum(r["cand_faults"] for r in rows) +
                        sum(r["opp_faults"] for r in rows),
    }


def summarize_card(card):
    profiles = {}
    for profile in PROFILES:
        axis = card["axis1"][profile]
        ov = axis["overall"]
        de = axis["direct_empress"]
        ep = axis["empress_proxies"]
        lt = axis["late_training"]
        profiles[profile] = {
            "score": ov["score"],
            "baseline_score": ov["baseline_score"],
            "gain_pp": ov["gain_pp"],
            "ci95_lower_pp": ov.get("ci95_lower_pp"),
            "ci95_upper_pp": ov.get("ci95_upper_pp"),
            "own_hp": ov["own_hp"],
            "baseline_own_hp": ov["baseline_own_hp"],
            "own_hp_delta": ov["own_hp_delta"],
            "enemy_hp": ov["enemy_hp"],
            "baseline_enemy_hp": ov["baseline_enemy_hp"],
            "enemy_hp_delta": ov["enemy_hp_delta"],
            "direct_empress": {
                "score": de["score"],
                "baseline_score": de["baseline_score"],
                "gain_pp": de["gain_pp"],
                "enemy_hp_delta": de["enemy_hp_delta"],
                "early_deaths": de["early_deaths"],
                "late_deaths": de["late_deaths"],
                "late_k_ratio": de["late_training"]["late_k_ratio"],
                "late_k_rate_candidate": de["late_training"]["late_k_rate_candidate"],
            },
            "empress_proxies": {
                "score": ep["score"],
                "gain_pp": ep["gain_pp"],
                "enemy_hp_delta": ep["enemy_hp_delta"],
                "late_k_ratio": ep["late_training"]["late_k_ratio"],
                "late_k_rate_candidate": ep["late_training"]["late_k_rate_candidate"],
            },
            "early_deaths": ov["early_deaths"],
            "baseline_early_deaths": ov["baseline_early_deaths"],
            "early_deaths_delta": ov["early_deaths_delta"],
            "late_deaths": ov["late_deaths"],
            "baseline_late_deaths": ov["baseline_late_deaths"],
            "late_deaths_delta": ov["late_deaths_delta"],
            "late_k_ratio_overall": lt["overall"]["late_k_ratio"],
            "late_k_rate_candidate": lt["overall"]["late_k_rate_candidate"],
            "late_k_rate_baseline": lt["overall"]["late_k_rate_baseline"],
            "worst_subgroup_gain_pp": axis["worst_subgroup_gain_pp"],
            "worst_subgroup_enemy_hp_delta": axis["worst_subgroup_enemy_hp_delta"],
            "win_retention": ov["win_retention"],
            "production_ratios": ov["production_ratios"],
        }
    axis2 = {}
    for profile in PROFILES:
        h2h = card["axis2"][profile]["head_to_head"]
        axis2[profile] = {
            ref: h2h[ref]["candidate_score"] for ref in REFS
        }
    return {
        "verdict": card["verdict"],
        "failed_gates": card["failed_gates"],
        "gates": {name: gate["passed"] for name, gate in card["gates"].items()},
        "profiles": profiles,
        "axis2_head_to_head_scores": axis2,
        "hygiene": card["hygiene"]["candidate"]["all"],
    }


def incremental_vs_control(cfg_summary, ctrl_summary):
    out = {}
    for profile in PROFILES:
        cand = cfg_summary["profiles"][profile]
        ctrl = ctrl_summary["profiles"][profile]
        cand_rate = cand["late_k_rate_candidate"]
        ctrl_rate = ctrl["late_k_rate_candidate"]
        cand_emp_rate = cand["direct_empress"]["late_k_rate_candidate"]
        ctrl_emp_rate = ctrl["direct_empress"]["late_k_rate_candidate"]
        out[profile] = {
            "gain_vs_cr009_pp": cand["gain_pp"] - ctrl["gain_pp"],
            "score_difference_vs_cr009_pp": (cand["score"] - ctrl["score"]) * 100.0,
            "early_deaths_delta_vs_cr009": cand["early_deaths"] - ctrl["early_deaths"],
            "late_deaths_delta_vs_cr009": cand["late_deaths"] - ctrl["late_deaths"],
            "enemy_hp_delta_vs_cr009": cand["enemy_hp"] - ctrl["enemy_hp"],
            "late_k_retention_vs_cr009_overall": (
                cand_rate / ctrl_rate
                if cand_rate is not None and ctrl_rate is not None and ctrl_rate > 0
                else None
            ),
            "late_k_retention_vs_cr009_direct_empress": (
                cand_emp_rate / ctrl_emp_rate
                if cand_emp_rate is not None and ctrl_emp_rate is not None and ctrl_emp_rate > 0
                else None
            ),
        }
    return out


def evaluate_advance(cfg_summary, ctrl_summary, inc):
    prof = cfg_summary["profiles"]
    checks = {
        "gold_incremental_gain_ge_1_5pp": (
            inc["gold"]["gain_vs_cr009_pp"] is not None
            and inc["gold"]["gain_vs_cr009_pp"] >= 1.5
        ),
        "converged_incremental_gain_nonnegative": (
            inc["converged"]["gain_vs_cr009_pp"] is not None
            and inc["converged"]["gain_vs_cr009_pp"] >= 0.0
        ),
        "no_early_death_increase_vs_cr009_both_profiles": all(
            inc[p]["early_deaths_delta_vs_cr009"] <= 0 for p in PROFILES
        ),
        "no_late_death_increase_vs_cr009_both_profiles": all(
            inc[p]["late_deaths_delta_vs_cr009"] <= 0 for p in PROFILES
        ),
        "early_deaths_le_cr005_both_profiles": all(
            prof[p]["early_deaths"] <= prof[p]["baseline_early_deaths"]
            for p in PROFILES
        ),
        "late_deaths_le_cr005_both_profiles": all(
            prof[p]["late_deaths"] <= prof[p]["baseline_late_deaths"]
            for p in PROFILES
        ),
        "late_k_gate_vs_cr005": cfg_summary["gates"]["late_knights"],
        "late_k_retention_vs_cr009_overall_ge_0_95": all(
            inc[p]["late_k_retention_vs_cr009_overall"] is not None
            and inc[p]["late_k_retention_vs_cr009_overall"] >= 0.95
            for p in PROFILES
        ),
        "late_k_retention_vs_cr009_direct_empress_ge_0_90": all(
            inc[p]["late_k_retention_vs_cr009_direct_empress"] is not None
            and inc[p]["late_k_retention_vs_cr009_direct_empress"] >= 0.90
            for p in PROFILES
        ),
        "enemy_hp_strict_le_0_vs_cr005": all(
            prof[p]["enemy_hp_delta"] <= 0.0
            and prof[p]["direct_empress"]["enemy_hp_delta"] <= 0.0
            and prof[p]["empress_proxies"]["enemy_hp_delta"] <= 0.0
            for p in PROFILES
        ),
        "enemy_hp_gate_vs_cr005": cfg_summary["gates"]["enemy_hp"],
        "canonical_all_11_gates": cfg_summary["verdict"] == "PASS",
    }
    return checks, all(checks.values())


def factorial_main_effects(configurations):
    def cell(a, b, c):
        for entry in configurations.values():
            cfg = entry["config"]
            if (
                cfg["h3_second_gate"] == a
                and (cfg["h5_repair_cap"] > 0) == bool(b)
                and (cfg["h5_stop4"] > 0) == bool(c)
            ):
                return entry
        raise KeyError((a, b, c))

    def avg(vals):
        vals = list(vals)
        return sum(vals) / len(vals)

    metrics = {
        "gold_gain_vs_cr009_pp": lambda e: e["incremental_vs_cr009"]["gold"]["gain_vs_cr009_pp"],
        "converged_gain_vs_cr009_pp": lambda e: e["incremental_vs_cr009"]["converged"]["gain_vs_cr009_pp"],
        "gold_score_pp": lambda e: e["scorecard"]["profiles"]["gold"]["score"] * 100.0,
        "converged_score_pp": lambda e: e["scorecard"]["profiles"]["converged"]["score"] * 100.0,
        "gold_early_deaths": lambda e: e["scorecard"]["profiles"]["gold"]["early_deaths"],
        "converged_early_deaths": lambda e: e["scorecard"]["profiles"]["converged"]["early_deaths"],
        "gold_late_deaths": lambda e: e["scorecard"]["profiles"]["gold"]["late_deaths"],
        "converged_late_deaths": lambda e: e["scorecard"]["profiles"]["converged"]["late_deaths"],
        "gold_enemy_hp_delta_vs_cr005": lambda e: e["scorecard"]["profiles"]["gold"]["enemy_hp_delta"],
        "converged_enemy_hp_delta_vs_cr005": lambda e: e["scorecard"]["profiles"]["converged"]["enemy_hp_delta"],
        "telemetry_action_diffs_total": lambda e: e["telemetry"]["action_diffs_total"],
    }
    out = {}
    for name, fn in metrics.items():
        main_a = avg(
            fn(cell(3, b, c)) for b in (0, 1) for c in (0, 1)
        ) - avg(fn(cell(5, b, c)) for b in (0, 1) for c in (0, 1))
        main_b = avg(
            fn(cell(a, 1, c)) for a in (5, 3) for c in (0, 1)
        ) - avg(fn(cell(a, 0, c)) for a in (5, 3) for c in (0, 1))
        main_c = avg(
            fn(cell(a, b, 1)) for a in (5, 3) for b in (0, 1)
        ) - avg(fn(cell(a, b, 0)) for a in (5, 3) for b in (0, 1))
        out[name] = {
            "A_h3_gate_3_minus_5": main_a,
            "B_h5_repair_400_minus_off": main_b,
            "C_h5_stop4_on_minus_off": main_c,
        }
    return out


def run_asan_smoke(generated, seeds: list[int], workers: int):
    cache = BUILD / "asan_smoke.json"
    key_material = "\n".join(
        [sha256_path(ARENA_SOURCE), sha256_path(EMP_HEADER),
         sha256_path(TELEMETRY_SRC)] +
        [f"{name}:{sha256_path(path)}" for name, path in generated.items()]
    )
    key = hashlib.sha256(key_material.encode()).hexdigest()
    if cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("cache_key") == key and data.get("passed") is True:
                print("[asan] reuse cached ASan/UBSan smoke result", flush=True)
                return data
        except (ValueError, OSError):
            pass
    smoke_seeds = seeds[:3]
    smoke_jobs = []
    for profile in PROFILES:
        for opponent in PANEL:
            for seed in smoke_seeds:
                for seat in SEATS:
                    smoke_jobs.append(f"1 {seed} {seat} {opponent} {profile}\n")
        for ref in REFS:
            for seed in smoke_seeds:
                for seat in SEATS:
                    smoke_jobs.append(f"2 {seed} {seat} {ref} {profile}\n")
    per_config = {}
    for name, _, _, _ in CONFIGS:
        binary = compile_arena(generated[name], f"asan_verify_{name}", asan=True)
        start = time.perf_counter()
        procs = run_chunks(binary, smoke_jobs, workers)
        for proc in procs:
            if proc.stderr.strip():
                raise RuntimeError(
                    f"ASan/UBSan stderr for {name}: {proc.stderr.strip()}"
                )
        header, rows = parse_arena_outputs(procs)
        if not header or len(rows) != len(smoke_jobs):
            raise RuntimeError(f"ASan/UBSan row count mismatch for {name}")
        bad = [
            row for row in rows
            if row["cand_warnings"] or row["cand_faults"] or
            row["opp_warnings"] or row["opp_faults"]
        ]
        if bad:
            raise RuntimeError(f"ASan/UBSan warnings/faults for {name}")
        per_config[name] = {
            "games": len(rows),
            "warnings": 0,
            "faults": 0,
            "sanitizer_errors": 0,
            "elapsed_s": round(time.perf_counter() - start, 3),
        }
        print(f"[asan] {name}: {len(rows)} games clean", flush=True)
    tm_asan = BUILD / "telemetry_asan"
    compile_strict(TELEMETRY_SRC, tm_asan, asan=True)
    tm_jobs = []
    for name, _, _, _ in CONFIGS:
        for profile in PROFILES:
            for seed in seeds[:2]:
                for seat in SEATS:
                    tm_jobs.append(
                        f"{name} {seed} {seat} empress {profile}\n"
                    )
    procs = run_chunks(tm_asan, tm_jobs, workers)
    tm_rows = []
    for proc in procs:
        if proc.stderr.strip():
            raise RuntimeError(
                f"telemetry ASan/UBSan stderr: {proc.stderr.strip()}"
            )
        tm_rows.extend(parse_telemetry_text(proc.stdout))
    if len(tm_rows) != len(tm_jobs):
        raise RuntimeError("telemetry ASan/UBSan row count mismatch")
    if any(
        r["cand_warnings"] or r["cand_faults"] or
        r["opp_warnings"] or r["opp_faults"]
        for r in tm_rows
    ):
        raise RuntimeError("telemetry ASan/UBSan warnings/faults")
    data = {
        "cache_key": key,
        "passed": True,
        "seeds_used": smoke_seeds,
        "games_per_config": len(smoke_jobs),
        "configs": per_config,
        "telemetry_games": len(tm_rows),
        "sanitizer_errors": 0,
        "warnings": 0,
        "faults": 0,
    }
    cache.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(
        f"[asan] all 8 configs + telemetry clean "
        f"({len(smoke_jobs) * len(CONFIGS) + len(tm_rows)} games)",
        flush=True,
    )
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int,
                        default=min(12, os.cpu_count() or 4))
    parser.add_argument("--skip-asan", action="store_true")
    args = parser.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    seeds = load_seeds()
    generated = generate_candidates()

    # Strict standalone compile for all 8 generated candidates and telemetry.
    strict_compile = {"candidates": {}, "telemetry": False}
    for name, path in generated.items():
        compile_strict(path, BUILD / f"candidate_{name}")
        strict_compile["candidates"][name] = True
        print(f"[compile] strict OK {name}", flush=True)
    t0 = time.perf_counter()
    compile_strict(TELEMETRY_SRC, BUILD / "telemetry")
    strict_compile["telemetry"] = True
    print(f"[compile] strict OK telemetry ({time.perf_counter() - t0:.2f}s)",
          flush=True)

    identity = verify_control_identity(
        generated[CONTROL_NAME], seeds, args.workers
    )

    if args.skip_asan:
        asan = {"passed": False, "skipped": True}
    else:
        asan = run_asan_smoke(generated, seeds, args.workers)

    # Canonical scorer over exactly the 8 factorial configurations.
    cards = {}
    score_meta = {}
    for name, _, _, _ in CONFIGS:
        card, path, reused = score_card(generated[name], name)
        cards[name] = card
        score_meta[name] = {
            "scorecard_path": rel(path),
            "reused_cached": reused,
            "candidate_sha256": sha256_path(generated[name]),
        }

    # Telemetry over the full dev panel (both profiles, 6 opponents).
    tm_rows, tm_meta = run_telemetry(generated, seeds, args.workers)
    tm_by_config = {
        name: [r for r in tm_rows if r["config"] == name]
        for name, _, _, _ in CONFIGS
    }

    summaries = {name: summarize_card(cards[name]) for name in cards}
    ctrl_summary = summaries[CONTROL_NAME]
    telemetry_summary = {
        name: aggregate_telemetry(rows)
        for name, rows in tm_by_config.items()
    }

    configurations = {}
    advancing = []
    for name, gate, cap, stop in CONFIGS:
        summary = summaries[name]
        inc = incremental_vs_control(summary, ctrl_summary)
        checks, advance = evaluate_advance(summary, ctrl_summary, inc)
        if advance and name != CONTROL_NAME:
            advancing.append(name)
        configurations[name] = {
            "config": {
                "h3_second_gate": gate,
                "h5_repair_cap": cap,
                "h5_stop4": stop,
                "is_cr009_control": name == CONTROL_NAME,
            },
            "scorecard": summary,
            "incremental_vs_cr009": inc,
            "telemetry": telemetry_summary[name],
            "advance_checks": checks,
            "advance": bool(advance and name != CONTROL_NAME),
            "score_artifact": score_meta[name],
        }

    best_written = False
    best_name = None
    if advancing:
        best_name = max(
            advancing,
            key=lambda n: (
                configurations[n]["incremental_vs_cr009"]["gold"]["gain_vs_cr009_pp"],
                configurations[n]["incremental_vs_cr009"]["converged"]["gain_vs_cr009_pp"],
            ),
        )
        source = generated[best_name].read_text(encoding="utf-8")
        banner = (
            "// CR-010 Wave 3 Track 1 selected candidate (exploratory).\n"
            f"// Selected from controlled 2x2x2 H3/H5 factorial: {best_name}\n"
        )
        (HERE / "best_candidate.cpp").write_text(banner + source, encoding="utf-8")
        best_written = True
        print(f"[advance] selected {best_name}; wrote best_candidate.cpp",
              flush=True)
    else:
        print("[advance] no configuration cleared the advance criterion; "
              "best_candidate.cpp omitted", flush=True)

    results = {
        "schema": "cr010-wave3-track1-h3h5-results-v1",
        "track": "W3-T1",
        "offline": True,
        "dev_only": True,
        "parent": {
            "label": "cr009",
            "source": rel(CR009_SOURCE),
            "sha256": sha256_path(CR009_SOURCE),
        },
        "baseline": {
            "label": "cr005",
            "source": rel(CR005_SOURCE),
            "sha256": sha256_path(CR005_SOURCE),
        },
        "seeds": {
            "source": rel(SEEDS_PATH),
            "sha256": sha256_path(SEEDS_PATH),
            "count": len(seeds),
        },
        "empress": {
            "source": rel(EMP_HEADER),
            "namespace": "cr010_v3",
            "class": "EmpressV3",
            "name": "empress_v3",
        },
        "panel": PANEL,
        "profiles": PROFILES,
        "factors": {
            "A_h3_second_tower_income_gate": {
                "levels": [5, 3],
                "default_cr009": 5,
                "definition": "second-tower income gate under enemy Knight/barracks pressure",
            },
            "B_h5_trailing_repair_cap": {
                "levels": [0, 400],
                "default_cr009": 0,
                "definition": (
                    "cap standing/remote routine tower repair at 400 while "
                    "turn>=150, q.hp<enemy.hp, !danger, towers>=3"
                ),
            },
            "C_h5_fourth_tower_stop": {
                "levels": [0, 1],
                "default_cr009": 0,
                "definition": (
                    "suppress 4th+ tower expansion under the same trailing guard"
                ),
            },
        },
        "control_config": CONTROL_NAME,
        "config_order": [name for name, _, _, _ in CONFIGS],
        "configurations": configurations,
        "factorial_main_effects": factorial_main_effects(configurations),
        "advance_summary": {
            "any_advanced": bool(advancing),
            "advancing_configs": advancing,
            "best_candidate_written": best_written,
            "best_config": best_name,
        },
        "verification": {
            "strict_compile": strict_compile,
            "control_identity_vs_frozen_cr009": {
                k: v for k, v in identity.items() if k != "cache_key"
            },
            "asan_ubsan_smoke": {
                k: v for k, v in asan.items() if k != "cache_key"
            },
            "telemetry": tm_meta,
            "scorer": {
                "mode": "screen",
                "candidate_count": len(CONFIGS),
                "score_artifacts": score_meta,
            },
        },
    }
    out_path = HERE / "results.json"
    out_path.write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"[done] wrote {rel(out_path)}", flush=True)


if __name__ == "__main__":
    main()
