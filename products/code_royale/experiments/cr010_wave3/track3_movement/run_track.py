#!/usr/bin/env python3
"""CR-010 Wave 3 Track 3 bounded 8-config offline evaluation runner.

Stages (default: all):
  strict     strict C++17 compile of all 8 config wrappers and telemetry.cpp
  ctrl-match full dev-matrix game-by-game exactness check: cr009_ctrl vs frozen
             products/code_royale/experiments/cr009/candidate.cpp
  score      score all 8 configs with the canonical Wave 3 arena/scorer in
             --mode screen using empress_v3 and cr009/dev.seeds only
  telemetry  compile/run telemetry.cpp probe (mechanism counters + latency)
  asan       ASan/UBSan smoke across all 8 configs (plus telemetry probe)
  results    aggregate scorecards/telemetry/verification into results.json

All outputs and binaries stay under build/cr010_wave3/track3_movement/.
No network or CodinGame API calls are made. Only cr009/dev.seeds is used.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build/cr010_wave3/track3_movement"
CANDIDATES = BUILD / "candidates"
VARIANTS = HERE / "variants.hpp"
TELEMETRY = HERE / "telemetry.cpp"
RESULTS = HERE / "results.json"
BEST = HERE / "best_candidate.cpp"
ARENA = ROOT / "products/code_royale/experiments/cr010_wave3/arena/two_axis_arena.cpp"
SCORER = ROOT / "products/code_royale/experiments/cr010_wave3/arena/score_candidate.py"
SEEDS = ROOT / "products/code_royale/experiments/cr009/dev.seeds"
CR009 = ROOT / "products/code_royale/experiments/cr009/candidate.cpp"
EMP_HEADER = ROOT / "products/code_royale/experiments/cr010_wave3/empress_v3/empress_v3.hpp"
EMP_NS = "cr010_v3"
EMP_CLASS = "EmpressV3"
EMP_NAME = "empress_v3"

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
CXX_ASAN = [
    "g++", "-std=c++17", "-O1", "-g", "-fsanitize=address,undefined",
    "-fno-sanitize-recover=all", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
]

CONFIGS = [
    ("cr009_ctrl", 0, "unchanged frozen CR-009 control"),
    ("prod_headings", 1, "safety-first tie-band + targeted productive headings"),
    ("cover_corner", 2, "3-step overlapping tower cover + corner/dead-end penalty"),
    ("safe_repair", 3, "survival-verified stationary repair inside evade"),
    ("tower_geom", 4, "cohesive neutral tower-site geometry ranking"),
    ("evade_combo", 5, "prod_headings + cover_corner + safe_repair"),
    ("full_combo", 6, "evade_combo + tower_geom"),
    ("full_combo_tight", 7, "zero-damage-loss tie-band + full_combo"),
]
PANEL = ["empress", "rampart", "grow", "wall", "blitz", EMP_NAME]
REFS = ["cr005", "cr007", "cr008", "cr009"]
PROFILES = ["gold", "converged"]
SEATS = [0, 1]


def rel(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return Path(path).name


def sha256_path(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(cmd, *, cwd=ROOT, capture=False, check=True):
    proc = subprocess.run(
        cmd, cwd=str(cwd), text=True, capture_output=capture, check=False
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(map(str, cmd))}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def load_verification() -> dict:
    path = BUILD / "verification.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def update_verification(key: str, payload: dict) -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    data = load_verification()
    data[key] = payload
    (BUILD / "verification.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8"
    )


def write_wrappers() -> dict[str, Path]:
    CANDIDATES.mkdir(parents=True, exist_ok=True)
    wrappers: dict[str, Path] = {}
    rel_include = os.path.relpath(VARIANTS, CANDIDATES).replace(os.sep, "/")
    for name, cid, _ in CONFIGS:
        path = CANDIDATES / f"{name}.cpp"
        path.write_text(
            "// Generated offline wrapper for CR-010 Wave 3 Track 3.\n"
            f"#define CR010_T3_CONFIG {cid}\n"
            f'#include "{rel_include}"\n',
            encoding="utf-8",
        )
        wrappers[name] = path
    return wrappers


def empress_defines() -> list[str]:
    header = json.dumps(str(EMP_HEADER.resolve()))
    name = json.dumps(EMP_NAME)
    return [
        f"-DIND_EMPREss_HEADER={header}",
        f"-DIND_EMPRESS_HEADER={header}",
        f"-DIND_EMPREss_NS={EMP_NS}",
        f"-DIND_EMPRESS_NS={EMP_NS}",
        f"-DIND_EMPREss_CLASS={EMP_CLASS}",
        f"-DIND_EMPRESS_CLASS={EMP_CLASS}",
        f"-DIND_EMPREss_NAME={name}",
        f"-DIND_EMPRESS_NAME={name}",
    ]


def stage_strict() -> None:
    wrappers = write_wrappers()
    out = BUILD / "strict"
    out.mkdir(parents=True, exist_ok=True)
    commands = []
    for name, cid, _ in CONFIGS:
        obj = out / f"{name}.o"
        cmd = CXX + ["-c", str(wrappers[name]), "-o", str(obj)]
        run(cmd)
        commands.append(
            "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -c "
            f"{rel(wrappers[name])} -o {rel(obj)}"
        )
        print(f"[strict] {name} (config {cid}) clean")
    telem_bin = out / "telemetry"
    cmd = CXX + [str(TELEMETRY), "-o", str(telem_bin)]
    run(cmd)
    commands.append(
        "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "
        f"{rel(TELEMETRY)} -o {rel(telem_bin)}"
    )
    print("[strict] telemetry.cpp clean")
    update_verification(
        "strict_compile",
        {"passed": True, "configs": [n for n, _, _ in CONFIGS], "commands": commands},
    )


def load_seeds() -> list[int]:
    tokens = SEEDS.read_text(encoding="utf-8").split()
    return [int(t) for t in tokens]


def full_jobs(seeds: list[int]) -> str:
    jobs: list[str] = []
    for profile in PROFILES:
        for opp in PANEL:
            for seed in seeds:
                for seat in SEATS:
                    jobs.append(f"1 {seed} {seat} {opp} {profile}\n")
        for ref in REFS:
            for seed in seeds:
                for seat in SEATS:
                    jobs.append(f"2 {seed} {seat} {ref} {profile}\n")
    return "".join(jobs)


def compile_arena(candidate: Path, binary: Path, *, asan: bool = False) -> None:
    binary.parent.mkdir(parents=True, exist_ok=True)
    flags = CXX_ASAN if asan else CXX
    cmd = flags + [
        f"-DCANDIDATE_HEADER={json.dumps(str(Path(candidate).resolve()))}",
        *empress_defines(),
        str(ARENA),
        "-o",
        str(binary),
    ]
    run(cmd)


def stage_ctrl_match() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    wrappers = write_wrappers()
    ctrl_bin = BUILD / "strict" / "arena_ctrl_match"
    ref_bin = BUILD / "strict" / "arena_frozen_cr009"
    compile_arena(wrappers["cr009_ctrl"], ctrl_bin)
    compile_arena(CR009, ref_bin)
    seeds = load_seeds()
    jobs = full_jobs(seeds).encode("utf-8")
    print(f"[ctrl-match] running {len(seeds) * 2 * 10 * 2} games on both binaries")
    t0 = time.time()
    p_ctrl = subprocess.Popen(
        [str(ctrl_bin)], cwd=str(ROOT), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    p_ref = subprocess.Popen(
        [str(ref_bin)], cwd=str(ROOT), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    out_ctrl, err_ctrl = p_ctrl.communicate(jobs)
    out_ref, err_ref = p_ref.communicate(jobs)
    elapsed = time.time() - t0
    if p_ctrl.returncode != 0 or p_ref.returncode != 0:
        raise RuntimeError(
            f"ctrl-match runner failed: ctrl={p_ctrl.returncode} ref={p_ref.returncode}\n"
            f"{err_ctrl.decode()}\n{err_ref.decode()}"
        )
    if err_ctrl or err_ref:
        raise RuntimeError(f"ctrl-match stderr non-empty: {err_ctrl!r} {err_ref!r}")
    identical = out_ctrl == out_ref
    detail = {
        "passed": bool(identical),
        "games": len(seeds) * 2 * 10 * 2,
        "identical": bool(identical),
        "sha256_ctrl": hashlib.sha256(out_ctrl).hexdigest(),
        "sha256_frozen_cr009": hashlib.sha256(out_ref).hexdigest(),
        "seconds": round(elapsed, 3),
    }
    if not identical:
        lc = out_ctrl.decode().splitlines()
        lr = out_ref.decode().splitlines()
        for i, (a, b) in enumerate(zip(lc, lr)):
            if a != b:
                detail["first_diff_line"] = i
                detail["ctrl_line"] = a
                detail["frozen_line"] = b
                break
        update_verification("ctrl_match", detail)
        raise RuntimeError(f"cr009_ctrl mismatch: {json.dumps(detail, indent=2)}")
    update_verification("ctrl_match", detail)
    print(f"[ctrl-match] identical across {detail['games']} games in {elapsed:.1f}s")


def stage_score(workers: int) -> None:
    wrappers = write_wrappers()
    scores_dir = BUILD / "scorecards"
    scores_dir.mkdir(parents=True, exist_ok=True)
    summary = []
    for name, cid, _ in CONFIGS:
        json_out = scores_dir / f"score_{name}.json"
        md_out = scores_dir / f"score_{name}.md"
        cmd = [
            sys.executable, str(SCORER), "--mode", "screen",
            "--candidate", str(wrappers[name]), "--label", name,
            "--seeds", str(SEEDS), "--workers", str(workers),
            "--empress-header", str(EMP_HEADER),
            "--empress-ns", EMP_NS, "--empress-class", EMP_CLASS,
            "--empress-name", EMP_NAME,
            "--out", str(json_out), "--markdown", str(md_out),
        ]
        print(f"[score] {name} ...")
        t0 = time.time()
        run(cmd)
        card = json.loads(json_out.read_text(encoding="utf-8"))
        summary.append(
            {
                "name": name, "config": cid, "seconds": round(time.time() - t0, 2),
                "verdict": card["verdict"], "failed_gates": card["failed_gates"],
            }
        )
        print(f"[score] {name}: {card['verdict']} failed={card['failed_gates']} "
              f"({summary[-1]['seconds']}s)")
    update_verification("scorecards", {"passed": True, "runs": summary})


def ensure_telemetry_binary() -> Path:
    binary = BUILD / "telemetry"
    cmd = CXX + [str(TELEMETRY), "-o", str(binary)]
    run(cmd)
    return binary


def stage_telemetry() -> None:
    binary = ensure_telemetry_binary()
    proc = run([str(binary), rel(SEEDS)], capture=True)
    payload = json.loads(proc.stdout)
    out = BUILD / "telemetry_probe.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    update_verification(
        "telemetry_probe",
        {
            "passed": True,
            "profile": payload["profile"],
            "seeds_count": payload["seeds_count"],
            "games_per_config": payload["n_games_per_config"],
            "opponents": payload["opponents"],
        },
    )
    print(f"[telemetry] wrote {rel(out)} ({payload['n_games_per_config']} games/config)")


def smoke_jobs(seeds: list[int]) -> str:
    jobs: list[str] = []
    for profile in PROFILES:
        for opp in PANEL:
            for seed in seeds:
                for seat in SEATS:
                    jobs.append(f"1 {seed} {seat} {opp} {profile}\n")
        for ref in REFS:
            for seed in seeds:
                for seat in SEATS:
                    jobs.append(f"2 {seed} {seat} {ref} {profile}\n")
    return "".join(jobs)


def stage_asan() -> None:
    wrappers = write_wrappers()
    asan_dir = BUILD / "asan"
    asan_dir.mkdir(parents=True, exist_ok=True)
    seeds = load_seeds()[:2]
    jobs = smoke_jobs(seeds)
    expected_rows = len(seeds) * 2 * 2 * 10
    results = {}
    binaries = {}
    # Compile all eight config arenas in parallel; each translation unit is independent.
    def build_one(item):
        name, _, _ = item
        binary = asan_dir / f"arena_{name}"
        compile_arena(wrappers[name], binary, asan=True)
        return name, binary

    with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        for name, binary in pool.map(build_one, CONFIGS):
            binaries[name] = binary
    for name, _, _ in CONFIGS:
        binary = binaries[name]
        proc = subprocess.run(
            [str(binary)], cwd=str(ROOT), input=jobs, text=True,
            capture_output=True, check=False,
        )
        ok = proc.returncode == 0 and proc.stderr == ""
        rows = []
        if ok:
            reader = csv.DictReader(io.StringIO(proc.stdout))
            rows = list(reader)
            ok = len(rows) == expected_rows
        warnings = sum(int(r["cand_warnings"]) for r in rows) if rows else None
        faults = sum(int(r["cand_faults"]) for r in rows) if rows else None
        owarn = sum(int(r["opp_warnings"]) for r in rows) if rows else None
        ofault = sum(int(r["opp_faults"]) for r in rows) if rows else None
        ok = bool(
            ok and warnings == 0 and faults == 0 and owarn == 0 and ofault == 0
        )
        entry = {
            "passed": ok,
            "returncode": proc.returncode,
            "rows": len(rows),
            "expected_rows": expected_rows,
            "sanitizer_stderr_empty": proc.stderr == "",
            "cand_warnings": warnings,
            "cand_faults": faults,
            "opp_warnings": owarn,
            "opp_faults": ofault,
        }
        if not ok:
            entry["stderr"] = proc.stderr[-2000:]
        results[name] = entry
        print(f"[asan] {name}: passed={ok} rows={len(rows)} "
              f"stderr_empty={proc.stderr == ''}")
        if not ok:
            raise RuntimeError(f"ASan smoke failed for {name}: {entry}")
    # Also smoke telemetry.cpp (telemetry macro code paths across all 8 configs).
    telem_bin = asan_dir / "telemetry"
    run(CXX_ASAN + [str(TELEMETRY), "-o", str(telem_bin)])
    smoke_seeds = BUILD / "asan" / "smoke.seeds"
    smoke_seeds.write_text(" ".join(map(str, seeds)) + "\n", encoding="utf-8")
    proc = run([str(telem_bin), str(smoke_seeds)], capture=True, check=False)
    telem_ok = proc.returncode == 0 and proc.stderr == ""
    telem_rows = 0
    if telem_ok:
        try:
            payload = json.loads(proc.stdout)
            telem_rows = len(payload.get("configs", []))
            telem_ok = telem_rows == 8
        except ValueError:
            telem_ok = False
    results["telemetry_probe"] = {
        "passed": bool(telem_ok),
        "returncode": proc.returncode,
        "configs": telem_rows,
        "sanitizer_stderr_empty": proc.stderr == "",
    }
    print(f"[asan] telemetry_probe: passed={telem_ok} configs={telem_rows}")
    if not telem_ok:
        raise RuntimeError(f"ASan telemetry smoke failed: {results['telemetry_probe']}")
    update_verification(
        "asan_smoke",
        {
            "passed": all(v["passed"] for v in results.values()),
            "seeds": seeds,
            "rows_per_config": expected_rows,
            "results": results,
        },
    )


def metric_block(card: dict, profile: str) -> dict:
    s = card["axis1"][profile]
    ov = s["overall"]
    emp = s["direct_empress"]
    prox = s["empress_proxies"]
    lp = s["late_training"]["overall"]
    prod = ov["production"]
    return {
        "overall_score": ov["score"],
        "baseline_cr005_score": ov["baseline_score"],
        "gain_vs_cr005_pp": ov["gain_pp"],
        "ci95_lower_pp": ov["ci95_lower_pp"],
        "ci95_upper_pp": ov["ci95_upper_pp"],
        "early_deaths": ov["early_deaths"],
        "late_deaths": ov["late_deaths"],
        "own_hp": ov["own_hp"],
        "own_hp_delta_vs_cr005": ov["own_hp_delta"],
        "enemy_hp": ov["enemy_hp"],
        "enemy_hp_delta_vs_cr005": ov["enemy_hp_delta"],
        "win_retention": ov["win_retention"],
        "direct_empress_score": emp["score"],
        "direct_empress_gain_vs_cr005_pp": emp["gain_pp"],
        "direct_empress_enemy_hp": emp["enemy_hp"],
        "direct_empress_enemy_hp_delta_vs_cr005": emp["enemy_hp_delta"],
        "empress_proxies_score": prox["score"],
        "empress_proxies_gain_vs_cr005_pp": prox["gain_pp"],
        "empress_proxies_enemy_hp": prox["enemy_hp"],
        "empress_proxies_enemy_hp_delta_vs_cr005": prox["enemy_hp_delta"],
        "late_k_rate_vs_cr005": lp.get("late_k_rate_candidate"),
        "late_k_baseline_rate": lp.get("late_k_rate_baseline"),
        "late_k_ratio_vs_cr005": lp.get("late_k_ratio"),
        "late_requests_rate_vs_cr005": (
            lp["late_requests_candidate"] / lp["exposure_candidate"]
            if lp.get("exposure_candidate")
            else None
        ),
        "late_requests_ratio_vs_cr005": lp.get("late_requests_ratio"),
        "late_training": lp,
        "production_vs_cr005": {
            name: entry.get("ratio") for name, entry in prod.items()
        },
        "production_means": {
            name: entry.get("candidate_mean") for name, entry in prod.items()
        },
        "knights_mean": prod["knight_purchases"]["candidate_mean"],
        "gold_mean": prod["mined_gold"]["candidate_mean"],
        "batches_mean": prod["completed_batches"]["candidate_mean"],
        "hits_mean": prod["knight_contacts"]["candidate_mean"],
    }


def compare_to_cr009(block: dict, base: dict) -> None:
    def ratio(a, b):
        if a is None or b is None or b == 0:
            return None
        return a / b

    block["overall_gain_vs_cr009_pp"] = (
        (block["overall_score"] - base["overall_score"]) * 100.0
        if block["overall_score"] is not None and base["overall_score"] is not None
        else None
    )
    block["early_deaths_delta_vs_cr009"] = (
        block["early_deaths"] - base["early_deaths"]
    )
    block["late_deaths_delta_vs_cr009"] = block["late_deaths"] - base["late_deaths"]
    if base["late_deaths"]:
        block["late_deaths_reduction_pct_vs_cr009"] = (
            (base["late_deaths"] - block["late_deaths"])
            / base["late_deaths"]
            * 100.0
        )
    else:
        block["late_deaths_reduction_pct_vs_cr009"] = None
    block["enemy_hp_delta_vs_cr009"] = block["enemy_hp"] - base["enemy_hp"]
    block["direct_empress_score_delta_vs_cr009_pp"] = (
        block["direct_empress_score"] - base["direct_empress_score"]
    ) * 100.0
    block["direct_empress_enemy_hp_delta_vs_cr009"] = (
        block["direct_empress_enemy_hp"] - base["direct_empress_enemy_hp"]
    )
    block["empress_proxies_score_delta_vs_cr009_pp"] = (
        block["empress_proxies_score"] - base["empress_proxies_score"]
    ) * 100.0
    block["empress_proxies_enemy_hp_delta_vs_cr009"] = (
        block["empress_proxies_enemy_hp"] - base["empress_proxies_enemy_hp"]
    )
    block["late_k_rate_vs_cr009"] = ratio(
        block["late_k_rate_vs_cr005"], base["late_k_rate_vs_cr005"]
    )
    block["late_requests_rate_vs_cr009"] = ratio(
        block["late_requests_rate_vs_cr005"], base["late_requests_rate_vs_cr005"]
    )
    block["production_vs_cr009"] = {
        k: ratio(block["production_means"].get(k), base["production_means"].get(k))
        for k in ("mined_gold", "completed_batches", "knight_purchases", "knight_contacts")
    }


def stage_results() -> None:
    scorecards_dir = BUILD / "scorecards"
    cards = {}
    for name, cid, _ in CONFIGS:
        path = scorecards_dir / f"score_{name}.json"
        if not path.is_file():
            raise RuntimeError(f"missing scorecard {path}; run --stage score first")
        cards[name] = json.loads(path.read_text(encoding="utf-8"))
    telemetry_path = BUILD / "telemetry_probe.json"
    if not telemetry_path.is_file():
        raise RuntimeError(f"missing {telemetry_path}; run --stage telemetry first")
    telemetry = json.loads(telemetry_path.read_text(encoding="utf-8"))
    telemetry_by_name = {c["name"]: c for c in telemetry["configs"]}

    base_gold = metric_block(cards["cr009_ctrl"], "gold")
    base_conv = metric_block(cards["cr009_ctrl"], "converged")
    configs_out = []
    for name, cid, mechanism in CONFIGS:
        card = cards[name]
        gold = metric_block(card, "gold")
        conv = metric_block(card, "converged")
        if name != "cr009_ctrl":
            compare_to_cr009(gold, base_gold)
            compare_to_cr009(conv, base_conv)
        tel = telemetry_by_name[name]
        checks = {}
        if name != "cr009_ctrl":
            checks = {
                "late_deaths_reduction_ge_15pct_gold": bool(
                    gold["late_deaths_reduction_pct_vs_cr009"] is not None
                    and gold["late_deaths_reduction_pct_vs_cr009"] >= 15.0
                ),
                "early_deaths_no_increase_gold": bool(
                    gold["early_deaths_delta_vs_cr009"] <= 0
                ),
                "early_deaths_no_increase_converged": bool(
                    conv["early_deaths_delta_vs_cr009"] <= 0
                ),
                "gold_overall_gain_vs_cr009_ge_2pp": bool(
                    gold["overall_gain_vs_cr009_pp"] is not None
                    and gold["overall_gain_vs_cr009_pp"] >= 2.0
                ),
                "late_production_not_reduced": bool(
                    gold["late_k_rate_vs_cr009"] is not None
                    and conv["late_k_rate_vs_cr009"] is not None
                    and gold["late_requests_rate_vs_cr009"] is not None
                    and conv["late_requests_rate_vs_cr009"] is not None
                    and gold["late_k_rate_vs_cr009"] >= 1.0 - 1e-9
                    and conv["late_k_rate_vs_cr009"] >= 1.0 - 1e-9
                    and gold["late_requests_rate_vs_cr009"] >= 1.0 - 1e-9
                    and conv["late_requests_rate_vs_cr009"] >= 1.0 - 1e-9
                ),
                "empress_pressure_not_reduced": bool(
                    gold["direct_empress_score_delta_vs_cr009_pp"] >= -1e-9
                    and conv["direct_empress_score_delta_vs_cr009_pp"] >= -1e-9
                    and gold["direct_empress_enemy_hp_delta_vs_cr009"] <= 1e-9
                    and conv["direct_empress_enemy_hp_delta_vs_cr009"] <= 1e-9
                ),
            }
        passed = bool(checks) and all(checks.values())
        configs_out.append(
            {
                "id": cid,
                "name": name,
                "mechanism": mechanism,
                "config_flags": {
                    "safety_first": False if cid in (0, 4) else True,
                    "prod_headings": cid in (1, 5, 6, 7),
                    "cover_corner": cid in (2, 5, 6, 7),
                    "safe_repair": cid in (3, 5, 6, 7),
                    "tower_geom": cid in (4, 6, 7),
                    "damage_tie_band": 0.0 if cid == 7 else 0.5,
                },
                "scorecard_verdict": card["verdict"],
                "failed_gates": card["failed_gates"],
                "gold": gold,
                "converged": conv,
                "telemetry": {
                    "turns": tel["turns"],
                    "evade_calls": tel["evade_calls"],
                    "productive_headings_added": tel["productive_headings_added"],
                    "productive_heading_selections": tel["productive_heading_selections"],
                    "stationary_repairs_taken": tel["stationary_repairs_taken"],
                    "safe_stationary_repairs_taken": tel["safe_stationary_repairs_taken"],
                    "avg_tower_cover": tel["avg_tower_cover"],
                    "cover_zero_position_rate": tel["cover_zero_position_rate"],
                    "cover_overlap_position_rate": tel["cover_overlap_position_rate"],
                    "corner_entries": tel["corner_entries"],
                    "early_deaths": tel["early_deaths"],
                    "late_deaths": tel["late_deaths"],
                    "action_changed_turns": tel["action_changed_turns"],
                    "action_changed_rate": tel["action_changed_rate"],
                    "train_changed_turns": tel["train_changed_turns"],
                    "games_with_action_change": tel["games_with_action_change"],
                    "warnings": tel["warnings"],
                    "faults": tel["faults"],
                    "opp_warnings": tel["opp_warnings"],
                    "opp_faults": tel["opp_faults"],
                },
                "latency_ms": {
                    "p50": tel["latency_ms_p50"],
                    "p95": tel["latency_ms_p95"],
                    "p99": tel["latency_ms_p99"],
                    "max": tel["latency_ms_max"],
                    "mean": tel["latency_ms_mean"],
                },
                "advance": {"checks": checks, "passed": passed},
            }
        )

    eligible = [
        c for c in configs_out
        if c["id"] != 0 and c["advance"]["passed"]
    ]
    eligible.sort(
        key=lambda c: (
            -c["gold"]["overall_score"],
            c["gold"]["late_deaths"],
            c["id"],
        )
    )
    winner = eligible[0] if eligible else None
    best_written = False
    if winner is not None:
        best_written = True
        BEST.write_text(
            f"// CR-010 Wave 3 Track 3 advance candidate: {winner['name']}.\n"
            "// Generated from variants.hpp by run_track.py. Exploratory offline\n"
            "// dev-seed result only; not a release recommendation.\n"
            f"#define CR010_T3_CONFIG {winner['id']}\n"
            "#define CR010_T3_STANDALONE_MAIN 1\n"
            '#include "variants.hpp"\n',
            encoding="utf-8",
        )
        bin_path = BUILD / "best_candidate"
        run(CXX + [str(BEST), "-o", str(bin_path)])
        print(f"[results] wrote {rel(BEST)} and compiled standalone")

    verification = load_verification()
    payload = {
        "schema": "cr010-wave3-track3-results-v1",
        "generated_by": rel(Path(__file__)),
        "variants_source": rel(VARIANTS),
        "variants_sha256": sha256_path(VARIANTS),
        "seeds": {
            "source": rel(SEEDS),
            "sha256": sha256_path(SEEDS),
            "count": len(load_seeds()),
        },
        "evaluation": {
            "scorer": rel(SCORER),
            "arena": rel(ARENA),
            "mode": "screen",
            "profiles": PROFILES,
            "axis1_panel": PANEL,
            "axis2_references": REFS,
            "seats": SEATS,
            "games_per_config": 48 * 2 * 2 * 10,
            "empress_header": rel(EMP_HEADER),
            "empress_namespace": EMP_NS,
            "empress_class": EMP_CLASS,
            "empress_name": EMP_NAME,
        },
        "telemetry_probe": {
            "source": rel(TELEMETRY),
            "profile": telemetry["profile"],
            "opponents": telemetry["opponents"],
            "games_per_config": telemetry["n_games_per_config"],
            "latency_scope": (
                "steady_clock wall time per actual candidate play() turn; "
                "telemetry-probe player includes lightweight counters"
            ),
        },
        "advance_criterion": {
            "late_deaths_reduction_ge_15pct_gold": (
                "Gold overall late deaths (zero HP after T100) at least 15% "
                "below cr009_ctrl on the same matrix"
            ),
            "early_deaths_no_increase": (
                "Gold and converged overall early deaths (zero HP by T100) "
                "no greater than cr009_ctrl"
            ),
            "gold_overall_gain_vs_cr009_ge_2pp": (
                "Gold axis-1 overall paired score at least +2.0 pp above "
                "cr009_ctrl"
            ),
            "late_production_not_reduced": (
                "T181+ Knight purchase rate and T181+ TRAIN request rate per "
                "exposed turn each >= 1.0x cr009_ctrl under both profiles"
            ),
            "empress_pressure_not_reduced": (
                "Direct empress score delta >= 0 and enemy terminal HP delta "
                "<= 0 vs cr009_ctrl under both profiles"
            ),
        },
        "configs": configs_out,
        "advance_summary": {
            "verdict": "CLEARED" if winner is not None else "EXPLORATORY_HOLD",
            "winner": winner["name"] if winner else None,
            "eligible_configs": [c["name"] for c in eligible],
            "best_candidate_written": best_written,
            "note": (
                "Exploratory dev-seed result only; no reserved seeds were "
                "read or generated and no release/recommendation is claimed."
            ),
        },
        "verification": verification,
    }
    RESULTS.write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"[results] wrote {rel(RESULTS)}; verdict={payload['advance_summary']['verdict']} "
          f"winner={payload['advance_summary']['winner']}")
    for c in configs_out:
        g = c["gold"]
        v = c["converged"]
        print(
            f"  {c['name']:17s} gold={g['overall_score']:.4f} "
            f"gainCR5={g['gain_vs_cr005_pp']:+.2f} "
            f"vsCR9={g.get('overall_gain_vs_cr009_pp', 0):+.2f} "
            f"late={g['late_deaths']} early={g['early_deaths']} "
            f"convGainCR5={v['gain_vs_cr005_pp']:+.2f} "
            f"advance={c['advance']['passed']}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage",
        choices=("all", "strict", "ctrl-match", "score", "telemetry", "asan", "results"),
        default="all",
    )
    parser.add_argument("--workers", type=int, default=min(12, os.cpu_count() or 4))
    args = parser.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    try:
        if args.stage in ("all", "strict"):
            stage_strict()
        if args.stage in ("all", "ctrl-match"):
            stage_ctrl_match()
        if args.stage in ("all", "score"):
            stage_score(args.workers)
        if args.stage in ("all", "telemetry"):
            stage_telemetry()
        if args.stage in ("all", "asan"):
            stage_asan()
        if args.stage in ("all", "results"):
            stage_results()
    except (RuntimeError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"run_track: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
