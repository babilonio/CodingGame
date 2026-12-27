#!/usr/bin/env python3
"""CR-010 Wave 3 W3-I5: 2nd Knight barracks gating and smart double-wave sync.

Offline dev-only runner over exactly eight discrete configurations on top of
frozen products/code_royale/experiments/cr009/candidate.cpp:

  0 cr009_ctrl                  unchanged frozen CR-009 control
  1 sync_t180                   sync cutoff turn < 180
  2 sync_ready2_t195            sync only when ready2/busy<=2, turn < 195
  3 bar2_inc7                   2nd Knight barracks income >= 7
  4 bar2_inc7_sync_t180         income >= 7 + sync cutoff turn < 180
  5 bar2_fortress6_sync_t180    fortress-gated 2nd barracks + sync T180
  6 bar2_fortress6_ready2_t195  fortress-gated + sync_ready2_t195
  7 bar2_inc6_ready2_t180       income >= 6 && towers >= 2 + sync_ready2 T180

Stages:
  strict     strict g++ -O2 -Wall -Wextra -Wpedantic -Werror on 8 wrappers
             and telemetry.cpp
  identity   exact 1,920-row control match vs frozen cr009/candidate.cpp
  asan       ASan+UBSan smoke across all 8 configs + telemetry
  score      canonical Wave 3 scorer --mode screen on cr009/dev.seeds only
  telemetry  per-config mechanism + latency probe (all 8 configs, both
             direct empress and empress_v3, both profiles)
  results    write results.json and conditionally best_candidate.cpp

All generated candidates, binaries, caches, scorecards and sanitizer builds
stay under git-ignored build/cr010_wave3/double_wave_tempo/. No network or
CodinGame API calls are made and no frozen files are modified.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build/cr010_wave3/double_wave_tempo"
CAND_DIR = BUILD / "candidates"
SEEDS = ROOT / "products/code_royale/experiments/cr009/dev.seeds"
CR009_SOURCE = ROOT / "products/code_royale/experiments/cr009/candidate.cpp"
CR005_SOURCE = ROOT / "products/code_royale/releases/42109365.cpp"
ARENA_SOURCE = (
    ROOT / "products/code_royale/experiments/cr010_wave3/arena/two_axis_arena.cpp"
)
SCORER = (
    ROOT / "products/code_royale/experiments/cr010_wave3/arena/score_candidate.py"
)
EMP_HEADER = (
    ROOT / "products/code_royale/experiments/cr010_wave3/empress_v3/empress_v3.hpp"
)
VARIANTS = HERE / "variants.hpp"
TELEMETRY_SRC = HERE / "telemetry.cpp"

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
ASAN_CXX = [
    "g++", "-std=c++17", "-O1", "-g", "-fsanitize=address,undefined",
    "-fno-sanitize-recover=all", "-fno-omit-frame-pointer",
    "-Wall", "-Wextra", "-Wpedantic", "-Werror",
]

CONFIGS = [
    (0, "cr009_ctrl"),
    (1, "sync_t180"),
    (2, "sync_ready2_t195"),
    (3, "bar2_inc7"),
    (4, "bar2_inc7_sync_t180"),
    (5, "bar2_fortress6_sync_t180"),
    (6, "bar2_fortress6_ready2_t195"),
    (7, "bar2_inc6_ready2_t180"),
]
CONFIG_DESCRIPTIONS = {
    "cr009_ctrl": "unchanged frozen CR-009 control",
    "sync_t180": "unchanged bars<2 && income>=9; sync cutoff turn<180",
    "sync_ready2_t195": (
        "unchanged bars<2 && income>=9; sync turn<195 and "
        "(readyKnightBars>=2 || (bars>=2 && minBusyKnightBarCd<=2))"
    ),
    "bar2_inc7": "2nd Knight barracks bars<2 && income>=7; CR-009 sync",
    "bar2_inc7_sync_t180": "bars<2 && income>=7 + sync cutoff turn<180",
    "bar2_fortress6_sync_t180": (
        "bars<2 && (income>=9 || (income>=6 && towers>=2 && hostile>=2)) "
        "+ sync cutoff turn<180"
    ),
    "bar2_fortress6_ready2_t195": (
        "fortress-gated 2nd barracks + sync_ready2 turn<195"
    ),
    "bar2_inc6_ready2_t180": (
        "bars<2 && income>=6 && towers>=2 + sync_ready2 turn<180"
    ),
}
PANEL = ["empress", "rampart", "grow", "wall", "blitz", "empress_v3"]
REFS = ["cr005", "cr007", "cr008", "cr009"]
PROFILES = ["gold", "converged"]
SEATS = [0, 1]
TELEM_OPPONENTS = ["empress", "empress_v3"]


def rel(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return Path(path).resolve().as_posix()


def sha256_path(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_seeds() -> list[int]:
    seeds = [int(tok) for tok in SEEDS.read_text(encoding="utf-8").split()]
    if len(seeds) != 48 or len(set(seeds)) != len(seeds):
        raise RuntimeError(f"unexpected dev seeds: count={len(seeds)}")
    return seeds


def run_subprocess(cmd, *, input_text=None, timeout=900):
    return subprocess.run(
        cmd,
        cwd=str(ROOT),
        input=input_text,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def write_wrappers() -> dict[int, Path]:
    CAND_DIR.mkdir(parents=True, exist_ok=True)
    include = os.path.relpath(VARIANTS, CAND_DIR).replace(os.sep, "/")
    vhash = sha256_path(VARIANTS)
    out: dict[int, Path] = {}
    for index, name in CONFIGS:
        path = CAND_DIR / f"{index}_{name}.cpp"
        path.write_text(
            "// Generated offline CR-010 W3-I5 candidate wrapper.\n"
            f"// variants.hpp sha256={vhash}\n"
            f"#define CR010_DW_CONFIG {index}\n"
            f'#include "{include}"\n',
            encoding="utf-8",
        )
        out[index] = path
    return out


def compile_strict(src: Path, out: Path, *, asan: bool = False) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [*(ASAN_CXX if asan else CXX), str(src), "-o", str(out)]
    proc = run_subprocess(cmd, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(
            f"strict compile failed for {src}: {proc.stderr.strip()}"
        )
    if proc.stderr.strip():
        raise RuntimeError(f"compiler warnings for {src}: {proc.stderr.strip()}")
    return {
        "ok": True,
        "stderr_empty": True,
        "binary": rel(out),
        "flags": ASAN_CXX if asan else CXX,
    }


def compile_arena(candidate: Path, tag: str, *, asan: bool = False) -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)
    out = BUILD / f"arena_{'asan_' if asan else ''}{tag}"
    emp_header = json.dumps(str(EMP_HEADER.resolve()))
    emp_name = json.dumps("empress_v3")
    cmd = [
        *(ASAN_CXX if asan else CXX),
        f"-DCANDIDATE_HEADER={json.dumps(str(candidate.resolve()))}",
        f"-DIND_EMPREss_HEADER={emp_header}",
        f"-DIND_EMPRESS_HEADER={emp_header}",
        "-DIND_EMPREss_NS=cr010_v3",
        "-DIND_EMPRESS_NS=cr010_v3",
        "-DIND_EMPREss_CLASS=EmpressV3",
        "-DIND_EMPRESS_CLASS=EmpressV3",
        f"-DIND_EMPREss_NAME={emp_name}",
        f"-DIND_EMPRESS_NAME={emp_name}",
        str(ARENA_SOURCE),
        "-o",
        str(out),
    ]
    proc = run_subprocess(cmd, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(
            f"arena compile failed for {tag}: {proc.stderr.strip()}"
        )
    if proc.stderr.strip():
        raise RuntimeError(
            f"arena compile warnings for {tag}: {proc.stderr.strip()}"
        )
    return out


def run_chunks(binary: Path, job_lines: list[str], workers: int):
    chunks = [
        job_lines[i : i + 24] for i in range(0, len(job_lines), 24)
    ]

    def run_one(chunk: list[str]):
        proc = run_subprocess(
            [str(binary)], input_text="".join(chunk), timeout=900
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"{binary.name} exit={proc.returncode}: {proc.stderr.strip()}"
            )
        if proc.stderr.strip():
            raise RuntimeError(f"{binary.name} stderr: {proc.stderr.strip()}")
        return proc

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        return list(pool.map(run_one, chunks))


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
            raise RuntimeError("inconsistent arena CSV header across chunks")
        for raw in csv.DictReader(io.StringIO("\n".join(lines) + "\n")):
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


def full_matrix_jobs(seeds: list[int]) -> list[str]:
    jobs: list[str] = []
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


def verify_control_identity(control_wrapper: Path, seeds: list[int],
                            workers: int) -> dict:
    jobs = full_matrix_jobs(seeds)
    if len(jobs) != 1920:
        raise RuntimeError(f"expected 1920 identity jobs, got {len(jobs)}")
    cache = BUILD / "control_identity.json"
    key = hashlib.sha256(
        "\n".join([
            sha256_path(control_wrapper),
            sha256_path(CR009_SOURCE),
            sha256_path(ARENA_SOURCE),
            sha256_path(EMP_HEADER),
            sha256_path(SEEDS),
            "".join(jobs),
        ]).encode()
    ).hexdigest()
    if cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("cache_key") == key and data.get("identical") is True:
                print("[identity] reuse cached 1,920-row exact match", flush=True)
                return {k: v for k, v in data.items() if k != "cache_key"}
        except (ValueError, OSError):
            pass
    ctrl_bin = compile_arena(control_wrapper, "identity_ctrl")
    ref_bin = compile_arena(CR009_SOURCE, "identity_frozen_cr009")
    start = time.perf_counter()
    ctrl_procs = run_chunks(ctrl_bin, jobs, workers)
    ref_procs = run_chunks(ref_bin, jobs, workers)
    ctrl_text = "".join(p.stdout for p in ctrl_procs)
    ref_text = "".join(p.stdout for p in ref_procs)
    header, ctrl_rows = parse_arena_outputs(ctrl_procs)
    _, ref_rows = parse_arena_outputs(ref_procs)
    if not header or len(ctrl_rows) != len(jobs) or len(ref_rows) != len(jobs):
        raise RuntimeError(
            f"identity row count mismatch: {len(ctrl_rows)} / {len(ref_rows)}"
        )
    if ctrl_text != ref_text:
        raise RuntimeError(
            "cr009_ctrl output differs from frozen cr009/candidate.cpp"
        )
    for row in ctrl_rows:
        if any(row[k] != 0 for k in (
            "cand_warnings", "cand_faults", "opp_warnings", "opp_faults"
        )):
            raise RuntimeError("control identity run has warnings/faults")
    data = {
        "cache_key": key,
        "identical": True,
        "compared_games": len(jobs),
        "rows": len(ctrl_rows),
        "cap": 1920,
        "byte_identical": True,
        "output_sha256": hashlib.sha256(ctrl_text.encode()).hexdigest(),
        "frozen_output_sha256": hashlib.sha256(ref_text.encode()).hexdigest(),
        "frozen_source": rel(CR009_SOURCE),
        "frozen_source_sha256": sha256_path(CR009_SOURCE),
        "control_wrapper": rel(control_wrapper),
        "control_wrapper_sha256": sha256_path(control_wrapper),
        "cand_warnings": 0,
        "cand_faults": 0,
        "opp_warnings": 0,
        "opp_faults": 0,
        "elapsed_s": round(time.perf_counter() - start, 3),
    }
    cache.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"[identity] {len(ctrl_rows)} rows byte-identical to frozen CR-009",
          flush=True)
    return {k: v for k, v in data.items() if k != "cache_key"}


def score_card(index: int, name: str, wrapper: Path, workers: int):
    out_json = BUILD / f"score_{name}.json"
    out_md = BUILD / f"score_{name}.md"
    cand_sha = sha256_path(wrapper)
    seeds_sha = sha256_path(SEEDS)
    if out_json.is_file():
        try:
            card = json.loads(out_json.read_text(encoding="utf-8"))
            if (
                card.get("mode") == "screen"
                and card.get("candidate", {}).get("label") == name
                and card.get("candidate", {}).get("sha256") == cand_sha
                and card.get("seeds", {}).get("sha256") == seeds_sha
                and card.get("baseline", {}).get("sha256") == sha256_path(CR005_SOURCE)
                and "empress_v3" in card.get("panel", [])
            ):
                print(f"[score] reuse {name}", flush=True)
                return card, out_json, True
        except (ValueError, OSError):
            pass
    cmd = [
        sys.executable,
        rel(SCORER),
        "--mode", "screen",
        "--candidate", rel(wrapper),
        "--label", name,
        "--seeds", rel(SEEDS),
        "--out", rel(out_json),
        "--markdown", rel(out_md),
        "--workers", str(workers),
        "--empress-header", rel(EMP_HEADER),
        "--empress-ns", "cr010_v3",
        "--empress-class", "EmpressV3",
        "--empress-name", "empress_v3",
    ]
    print(f"[score] running canonical scorer for {name}", flush=True)
    proc = run_subprocess(cmd, timeout=3600)
    if proc.returncode != 0:
        raise RuntimeError(
            f"scorer failed for {name}: {proc.stderr.strip()}\n{proc.stdout}"
        )
    card = json.loads(out_json.read_text(encoding="utf-8"))
    return card, out_json, False


def telemetry_jobs_for(index: int, seeds: list[int]) -> list[str]:
    jobs = []
    for profile in PROFILES:
        for opponent in TELEM_OPPONENTS:
            for seed in seeds:
                for seat in SEATS:
                    jobs.append(f"{index} {seed} {seat} {opponent} {profile}\n")
    return jobs


def run_telemetry(binary: Path, seeds: list[int], workers: int) -> dict:
    all_rows: dict[str, dict] = {}
    meta: dict[str, dict] = {}
    total_games = 0

    def run_one(index: int, name: str):
        jobs = telemetry_jobs_for(index, seeds)
        cache = BUILD / f"telemetry_{name}.json"
        cache_key = hashlib.sha256(
            "\n".join([
                sha256_path(VARIANTS),
                sha256_path(TELEMETRY_SRC),
                sha256_path(SEEDS),
                "".join(jobs),
            ]).encode()
        ).hexdigest()
        if cache.is_file():
            try:
                cached = json.loads(cache.read_text(encoding="utf-8"))
                if cached.get("cache_key") == cache_key:
                    return cached["payload"], {
                        "games": len(jobs),
                        "reused_cache": True,
                        "elapsed_s": 0.0,
                    }
            except (ValueError, OSError):
                pass
        start = time.perf_counter()
        proc = run_subprocess(
            [str(binary)], input_text="".join(jobs), timeout=1800
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"telemetry {name} exit={proc.returncode}: {proc.stderr.strip()}"
            )
        if proc.stderr.strip():
            raise RuntimeError(f"telemetry {name} stderr: {proc.stderr.strip()}")
        doc = json.loads(proc.stdout)
        if name not in doc.get("configs", {}):
            raise RuntimeError(f"telemetry missing config {name}")
        payload = doc["configs"][name]
        if payload.get("games") != len(jobs):
            raise RuntimeError(
                f"telemetry {name} games {payload.get('games')} != {len(jobs)}"
            )
        cache.write_text(
            json.dumps({"cache_key": cache_key, "payload": payload},
                       indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        return payload, {
            "games": len(jobs),
            "reused_cache": False,
            "elapsed_s": round(time.perf_counter() - start, 3),
        }

    # Serialize telemetry configs so wall-clock latency samples are not
    # distorted by cross-process CPU contention on a shared host.
    with ThreadPoolExecutor(max_workers=1) as pool:
        results = list(pool.map(
            lambda item: run_one(item[0], item[1]), CONFIGS
        ))
    for (index, name), (payload, info) in zip(CONFIGS, results):
        all_rows[name] = payload
        meta[name] = info
        total_games += payload["games"]
        overall = payload["overall"]
        if any(overall[k] != 0 for k in (
            "warnings", "faults", "opp_warnings", "opp_faults"
        )):
            raise RuntimeError(f"telemetry warnings/faults in {name}")
        for scope in (
            list(payload["by_opponent"].values())
            + list(payload["by_profile"].values())
            + list(payload["by_opponent_profile"].values())
        ):
            if any(scope[k] != 0 for k in (
                "warnings", "faults", "opp_warnings", "opp_faults"
            )):
                raise RuntimeError(f"telemetry scope warnings/faults in {name}")
    max_latency = max(
        all_rows[name]["latency"]["max_ms"] for _, name in CONFIGS
    )
    print(
        f"[telemetry] {total_games} games across {len(CONFIGS)} configs; "
        f"max turn latency {max_latency:.4f} ms",
        flush=True,
    )
    return {
        "configs": all_rows,
        "meta": {
            "games_total": total_games,
            "games_per_config": total_games // len(CONFIGS),
            "configs": len(CONFIGS),
            "max_turn_latency_ms": max_latency,
            "per_config": meta,
        },
    }


def run_asan_smoke(wrappers: dict[int, Path], seeds: list[int],
                   workers: int) -> dict:
    smoke_seeds = seeds[:2]
    arena_jobs = full_matrix_jobs(smoke_seeds)
    per_config = {}
    for index, name in CONFIGS:
        binary = compile_arena(wrappers[index], f"asan_{name}", asan=True)
        start = time.perf_counter()
        procs = run_chunks(binary, arena_jobs, workers)
        _, rows = parse_arena_outputs(procs)
        if len(rows) != len(arena_jobs):
            raise RuntimeError(f"ASan arena row mismatch for {name}")
        if any(
            row[k] != 0
            for row in rows
            for k in (
                "cand_warnings", "cand_faults",
                "opp_warnings", "opp_faults",
            )
        ):
            raise RuntimeError(f"ASan arena warnings/faults for {name}")
        per_config[name] = {
            "games": len(rows),
            "warnings": 0,
            "faults": 0,
            "sanitizer_errors": 0,
            "stderr_empty": True,
            "exit_code": 0,
            "elapsed_s": round(time.perf_counter() - start, 3),
        }
        print(f"[asan] arena {name}: {len(rows)} games clean", flush=True)

    tm_bin = BUILD / "telemetry_asan"
    tm_compile = compile_strict(TELEMETRY_SRC, tm_bin, asan=True)
    tm_meta = {}

    def run_tm(index: int, name: str):
        jobs = []
        for profile in PROFILES:
            for opponent in TELEM_OPPONENTS:
                for seed in smoke_seeds:
                    for seat in SEATS:
                        jobs.append(
                            f"{index} {seed} {seat} {opponent} {profile}\n"
                        )
        start = time.perf_counter()
        proc = run_subprocess(
            [str(tm_bin)], input_text="".join(jobs), timeout=1800
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"ASan telemetry {name} exit={proc.returncode}: "
                f"{proc.stderr.strip()}"
            )
        if proc.stderr.strip():
            raise RuntimeError(
                f"ASan telemetry {name} stderr: {proc.stderr.strip()}"
            )
        doc = json.loads(proc.stdout)
        payload = doc["configs"][name]
        if payload["games"] != len(jobs):
            raise RuntimeError(f"ASan telemetry row mismatch for {name}")
        if any(payload["overall"][k] != 0 for k in (
            "warnings", "faults", "opp_warnings", "opp_faults"
        )):
            raise RuntimeError(f"ASan telemetry warnings/faults for {name}")
        return {
            "games": len(jobs),
            "warnings": 0,
            "faults": 0,
            "sanitizer_errors": 0,
            "stderr_empty": True,
            "exit_code": 0,
            "elapsed_s": round(time.perf_counter() - start, 3),
        }

    with ThreadPoolExecutor(max_workers=max(1, min(workers, 8))) as pool:
        tm_results = list(pool.map(
            lambda item: run_tm(item[0], item[1]), CONFIGS
        ))
    for (_, name), info in zip(CONFIGS, tm_results):
        tm_meta[name] = info
        print(f"[asan] telemetry {name}: {info['games']} games clean",
              flush=True)
    return {
        "passed": True,
        "seeds_used": smoke_seeds,
        "games_per_config_arena": len(arena_jobs),
        "arena_configs": per_config,
        "games_per_config_telemetry": 16,
        "telemetry_configs": tm_meta,
        "telemetry_compile": tm_compile,
        "sanitizer_errors": 0,
        "warnings": 0,
        "faults": 0,
    }


def extract_canonical_metrics(card: dict) -> dict:
    out = {}
    for profile in PROFILES:
        axis1 = card["axis1"][profile]
        ov = axis1["overall"]
        de = axis1["direct_empress"]
        ev3 = axis1["by_opponent"].get("empress_v3", {})
        ep = axis1["empress_proxies"]
        lt = axis1["late_training"]
        out[profile] = {
            "overall": {
                "score": ov["score"],
                "baseline_score": ov["baseline_score"],
                "gain_pp_vs_cr005": ov["gain_pp"],
                "ci95_lower_pp": ov.get("ci95_lower_pp"),
                "ci95_upper_pp": ov.get("ci95_upper_pp"),
                "own_hp": ov["own_hp"],
                "own_hp_delta_vs_cr005": ov["own_hp_delta"],
                "enemy_hp": ov["enemy_hp"],
                "enemy_hp_delta_vs_cr005": ov["enemy_hp_delta"],
                "early_deaths": ov["early_deaths"],
                "baseline_early_deaths": ov["baseline_early_deaths"],
                "early_deaths_delta_vs_cr005": ov["early_deaths_delta"],
                "late_deaths": ov["late_deaths"],
                "baseline_late_deaths": ov["baseline_late_deaths"],
                "late_deaths_delta_vs_cr005": ov["late_deaths_delta"],
                "win_retention": ov["win_retention"],
                "production_ratios": ov["production_ratios"],
                "late_k_ratio": lt["overall"]["late_k_ratio"],
                "late_k_rate_candidate": lt["overall"]["late_k_rate_candidate"],
                "late_k_rate_baseline": lt["overall"]["late_k_rate_baseline"],
            },
            "direct_empress": {
                "score": de["score"],
                "baseline_score": de["baseline_score"],
                "gain_pp_vs_cr005": de["gain_pp"],
                "enemy_hp": de["enemy_hp"],
                "enemy_hp_delta_vs_cr005": de["enemy_hp_delta"],
                "early_deaths": de["early_deaths"],
                "late_deaths": de["late_deaths"],
                "late_k_ratio": de["late_training"]["late_k_ratio"],
            },
            "empress_v3": {
                "score": ev3.get("score"),
                "baseline_score": ev3.get("baseline_score"),
                "gain_pp_vs_cr005": ev3.get("gain_pp"),
                "enemy_hp": ev3.get("enemy_hp"),
                "enemy_hp_delta_vs_cr005": ev3.get("enemy_hp_delta"),
                "early_deaths": ev3.get("early_deaths"),
                "late_deaths": ev3.get("late_deaths"),
                "late_k_ratio": (
                    ev3.get("late_training", {}).get("late_k_ratio")
                    if isinstance(ev3.get("late_training"), dict)
                    else None
                ),
            },
            "empress_proxies": {
                "score": ep["score"],
                "gain_pp_vs_cr005": ep["gain_pp"],
                "enemy_hp_delta_vs_cr005": ep["enemy_hp_delta"],
                "late_k_ratio": ep["late_training"]["late_k_ratio"],
            },
            "worst_subgroup_gain_pp": axis1.get("worst_subgroup_gain_pp"),
            "worst_subgroup_enemy_hp_delta": axis1.get(
                "worst_subgroup_enemy_hp_delta"
            ),
        }
    return out


def add_vs_cr009(all_metrics: dict) -> dict:
    ctrl = all_metrics["cr009_ctrl"]
    diff_fields = (
        ("overall", "score"),
        ("direct_empress", "score"),
        ("empress_v3", "score"),
        ("empress_proxies", "score"),
    )
    for name in all_metrics:
        for profile in PROFILES:
            m = all_metrics[name][profile]
            c = ctrl[profile]
            for scope, field in diff_fields:
                m[scope]["gain_pp_vs_cr009"] = (
                    (m[scope][field] - c[scope][field]) * 100.0
                    if m[scope].get(field) is not None
                    and c[scope].get(field) is not None
                    else None
                )
            m["overall"]["enemy_hp_delta_vs_cr009"] = (
                (m["overall"]["enemy_hp_delta_vs_cr005"]
                 - c["overall"]["enemy_hp_delta_vs_cr005"])
                if m["overall"]["enemy_hp_delta_vs_cr005"] is not None
                and c["overall"]["enemy_hp_delta_vs_cr005"] is not None
                else None
            )
            m["overall"]["early_deaths_delta_vs_cr009"] = (
                m["overall"]["early_deaths"] - c["overall"]["early_deaths"]
            )
            m["overall"]["late_deaths_delta_vs_cr009"] = (
                m["overall"]["late_deaths"] - c["overall"]["late_deaths"]
            )
            m["direct_empress"]["early_deaths_delta_vs_cr009"] = (
                m["direct_empress"]["early_deaths"]
                - c["direct_empress"]["early_deaths"]
            )
            m["direct_empress"]["late_deaths_delta_vs_cr009"] = (
                m["direct_empress"]["late_deaths"]
                - c["direct_empress"]["late_deaths"]
            )
    return all_metrics


def evaluate_advance(name: str, index: int, metrics: dict, ctrl: dict,
                     card: dict) -> dict:
    gates_ok = (
        card["verdict"] == "PASS"
        and not card["failed_gates"]
        and all(bool(v) for v in card["gates"].values())
    )
    early_ok = all(
        metrics[p]["overall"]["early_deaths"]
        <= ctrl[p]["overall"]["early_deaths"]
        for p in PROFILES
    )
    late_ok = all(
        metrics[p]["overall"]["late_deaths"]
        <= ctrl[p]["overall"]["late_deaths"]
        for p in PROFILES
    )
    gold_overall_gain = metrics["gold"]["overall"]["gain_pp_vs_cr009"]
    gold_direct_gain = (
        metrics["gold"]["direct_empress"]["gain_pp_vs_cr009"]
    )
    conv_overall_gain = metrics["converged"]["overall"]["gain_pp_vs_cr009"]
    checks = {
        "all_11_canonical_gates_passed": {
            "ok": bool(gates_ok),
            "verdict": card["verdict"],
            "failed_gates": card["failed_gates"],
        },
        "early_deaths_le_cr009_both_profiles": {
            "ok": bool(early_ok),
            "candidate": {
                p: metrics[p]["overall"]["early_deaths"] for p in PROFILES
            },
            "cr009_ctrl": {
                p: ctrl[p]["overall"]["early_deaths"] for p in PROFILES
            },
        },
        "late_deaths_le_cr009_both_profiles": {
            "ok": bool(late_ok),
            "candidate": {
                p: metrics[p]["overall"]["late_deaths"] for p in PROFILES
            },
            "cr009_ctrl": {
                p: ctrl[p]["overall"]["late_deaths"] for p in PROFILES
            },
        },
        "gold_overall_gain_vs_cr009_ge_1_5pp": {
            "ok": gold_overall_gain is not None and gold_overall_gain >= 1.5,
            "value_pp": gold_overall_gain,
            "threshold_pp": 1.5,
        },
        "gold_direct_empress_gain_vs_cr009_ge_1_0pp": {
            "ok": gold_direct_gain is not None and gold_direct_gain >= 1.0,
            "value_pp": gold_direct_gain,
            "threshold_pp": 1.0,
        },
        "converged_overall_gain_vs_cr009_nonnegative": {
            "ok": conv_overall_gain is not None and conv_overall_gain >= 0.0,
            "value_pp": conv_overall_gain,
            "threshold_pp": 0.0,
        },
    }
    passed = bool(index != 0 and all(v["ok"] for v in checks.values()))
    return {"passed": passed, "checks": checks}



def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--workers", type=int, default=min(12, os.cpu_count() or 4)
    )
    parser.add_argument("--skip-asan", action="store_true")
    args = parser.parse_args()
    workers = max(1, args.workers)
    BUILD.mkdir(parents=True, exist_ok=True)
    seeds = load_seeds()
    wrappers = write_wrappers()

    # 1. Strict compile all 8 wrappers and telemetry.cpp.
    strict = {"candidates": {}, "telemetry": None}
    for index, name in CONFIGS:
        out = BUILD / f"candidate_{index}_{name}"
        info = compile_strict(wrappers[index], out)
        strict["candidates"][name] = info
        print(f"[compile] strict OK {name}", flush=True)
    strict["telemetry"] = compile_strict(TELEMETRY_SRC, BUILD / "telemetry")
    print("[compile] strict OK telemetry.cpp", flush=True)

    # 2. Exact 1,920-row control identity vs frozen CR-009.
    identity = verify_control_identity(wrappers[0], seeds, workers)

    # 3. ASan/UBSan smoke across all 8 configs + telemetry.
    if args.skip_asan:
        asan = {"passed": False, "skipped": True}
    else:
        print("[asan] starting ASan/UBSan smoke", flush=True)
        asan = run_asan_smoke(wrappers, seeds, workers)
        print("[asan] all 8 configs + telemetry clean", flush=True)

    # 4. Canonical scorer screen for all 8 configurations.
    cards = {}
    score_artifacts = {}
    for index, name in CONFIGS:
        card, out_json, reused = score_card(index, name, wrappers[index], workers)
        cards[name] = card
        score_artifacts[name] = {
            "json": rel(out_json),
            "markdown": rel(BUILD / f"score_{name}.md"),
            "reused_cached": reused,
            "candidate_sha256": sha256_path(wrappers[index]),
        }

    # 5. Telemetry over both direct empress and empress_v3, both profiles.
    print("[telemetry] starting mechanism + latency probe", flush=True)
    tlm = run_telemetry(BUILD / "telemetry", seeds, workers)

    # 6. Aggregate canonical metrics and advance checks.
    all_metrics = {
        name: extract_canonical_metrics(cards[name])
        for _, name in CONFIGS
    }
    add_vs_cr009(all_metrics)
    ctrl_metrics = all_metrics["cr009_ctrl"]

    configurations = {}
    advancing = []
    for index, name in CONFIGS:
        metrics = all_metrics[name]
        card = cards[name]
        advance = evaluate_advance(
            name, index, metrics, ctrl_metrics, card
        )
        if advance["passed"]:
            advancing.append(name)
        axis2 = {}
        for profile in PROFILES:
            h2h = card["axis2"][profile]["head_to_head"]
            axis2[profile] = {
                ref: {
                    "candidate_score": rec.get("candidate_score"),
                    "baseline_score": rec.get("baseline_score"),
                    "gain_pp": rec.get("gain_pp"),
                }
                for ref, rec in h2h.items()
            }
        configurations[name] = {
            "index": index,
            "name": name,
            "description": CONFIG_DESCRIPTIONS[name],
            "candidate_source": rel(wrappers[index]),
            "candidate_sha256": sha256_path(wrappers[index]),
            "scorecard": {
                "verdict": card["verdict"],
                "failed_gates": card["failed_gates"],
                "gates": {
                    gate: bool(entry["passed"])
                    for gate, entry in card["gates"].items()
                },
                "qualification": card.get("qualification"),
                "hygiene": card["hygiene"],
            },
            "canonical_metrics": metrics,
            "axis2_head_to_head": axis2,
            "telemetry": tlm["configs"][name],
            "latency": tlm["configs"][name]["latency"],
            "advance_checks": advance["checks"],
            "advance": advance["passed"],
            "score_artifact": score_artifacts[name],
        }

    # 7. Conditional best_candidate.cpp.
    best_name = None
    if advancing:
        best_name = max(
            advancing,
            key=lambda n: (
                all_metrics[n]["gold"]["overall"]["gain_pp_vs_cr009"],
                all_metrics[n]["gold"]["direct_empress"]["gain_pp_vs_cr009"],
                all_metrics[n]["converged"]["overall"]["gain_pp_vs_cr009"],
            ),
        )
        best_index = dict((name, idx) for idx, name in CONFIGS)[best_name]
        best_source = VARIANTS.read_text(encoding="utf-8")
        banner = (
            "// CR-010 Wave 3 W3-I5 selected candidate (dev-screen only).\n"
            f"// Selected configuration: {best_name} (CR010_DW_CONFIG={best_index})\n"
            "// Standalone C++17 source; build with -DLOCAL_ARENA for arena use.\n"
            f"#define CR010_DW_CONFIG {best_index}\n"
        )
        (HERE / "best_candidate.cpp").write_text(
            banner + best_source, encoding="utf-8"
        )
        print(f"[advance] selected {best_name}; wrote best_candidate.cpp",
              flush=True)
    else:
        best_path = HERE / "best_candidate.cpp"
        if best_path.exists():
            best_path.unlink()
        print("[advance] no configuration cleared the criterion; "
              "best_candidate.cpp omitted", flush=True)

    # 8. Write results.json.
    results = {
        "schema": "cr010-wave3-w3i5-double-wave-tempo-results-v1",
        "track": "W3-I5",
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
            "source": rel(SEEDS),
            "sha256": sha256_path(SEEDS),
            "count": len(seeds),
            "seats": SEATS,
        },
        "empress": {
            "source": rel(EMP_HEADER),
            "namespace": "cr010_v3",
            "class": "EmpressV3",
            "name": "empress_v3",
        },
        "panel": PANEL,
        "axis2_references": REFS,
        "profiles": PROFILES,
        "config_order": [name for _, name in CONFIGS],
        "configs": [
            {
                "index": index,
                "name": name,
                "description": CONFIG_DESCRIPTIONS[name],
            }
            for index, name in CONFIGS
        ],
        "configurations": configurations,
        "advance_criterion": {
            "all_11_canonical_gates_passed_on_dev": True,
            "early_deaths_le_cr009_both_profiles": True,
            "late_deaths_le_cr009_both_profiles": True,
            "gold_overall_gain_vs_cr009_pp_min": 1.5,
            "gold_direct_empress_gain_vs_cr009_pp_min": 1.0,
            "converged_overall_gain_vs_cr009_pp_min": 0.0,
            "control_excluded": True,
        },
        "advance_summary": {
            "any_advanced": bool(advancing),
            "advancing_configs": advancing,
            "best_config": best_name,
            "best_candidate_written": best_name is not None,
        },
        "verification": {
            "strict_compile": strict,
            "control_identity_vs_frozen_cr009": identity,
            "asan_ubsan_smoke": asan,
            "telemetry": tlm["meta"],
            "latency_limit_ms": 5.0,
            "max_turn_latency_ms": tlm["meta"]["max_turn_latency_ms"],
            "max_turn_latency_under_5ms": (
                tlm["meta"]["max_turn_latency_ms"] < 5.0
            ),
            "scorer": {
                "script": rel(SCORER),
                "mode": "screen",
                "candidate_count": len(CONFIGS),
                "score_artifacts": score_artifacts,
            },
        },
    }
    out_path = HERE / "results.json"
    out_path.write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"[done] wrote {rel(out_path)}", flush=True)

    print("name,verdict,failed,gold_ov,gold_gain_cr005,gold_cb_emp,gold_cb_v3,"
          "gold_emp,gold_emp_v3,conv_ov,conv_gain_cr009,lateK_gold,"
          "deaths_gold,lat_p99_ms,lat_max_ms,advance")
    for index, name in CONFIGS:
        m = all_metrics[name]
        t = tlm["configs"][name]
        g = m["gold"]
        cv = m["converged"]
        print(
            f"{name},{cards[name]['verdict']},"
            f"{'|'.join(cards[name]['failed_gates']) or 'PASS'},"
            f"{g['overall']['score']:.4f},"
            f"{g['overall']['gain_pp_vs_cr005']:.2f},"
            f"{t['by_opponent']['empress']['contacts_per_batch'] or 0:.4f},"
            f"{t['by_opponent']['empress_v3']['contacts_per_batch'] or 0:.4f},"
            f"{g['direct_empress']['score']:.4f},"
            f"{g['empress_v3']['score']:.4f},"
            f"{cv['overall']['score']:.4f},"
            f"{cv['overall']['gain_pp_vs_cr009']:.2f},"
            f"{g['overall']['late_k_ratio'] or 0:.4f},"
            f"{g['overall']['early_deaths']}/{g['overall']['late_deaths']},"
            f"{t['latency']['p99_ms']:.4f},"
            f"{t['latency']['max_ms']:.4f},"
            f"{'YES' if configurations[name]['advance'] else 'no'}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
