#!/usr/bin/env python3
"""CR-010 Wave 3 W3-I3 low-HP tower_geom guards + H3/denial integration runner.

Stages (default: all):
  strict     strict C++17 compile of all 8 config wrappers + telemetry.cpp
  ctrl-match full dev-matrix exactness check: cr009_ctrl vs frozen CR-009
             (1,920 games each, byte-identical CSV stdout)
  score      score all 8 configs with the canonical Wave 3 scorer --mode screen
             against locked empress_v3 on products/.../cr009/dev.seeds
  telemetry  run telemetry.cpp on the full Axis 1 matrix (8 configs x 1,152
             games), collecting latency, mechanism counters and early-death trace
  asan       ASan/UBSan smoke across all 8 configs (+ telemetry probe)
  results    aggregate scorecards/telemetry/verification into results.json and
             emit best_candidate.cpp only if a config clears every criterion

All outputs and binaries stay under build/cr010_wave3/tower_geom_guards/.
Offline only: uses only products/code_royale/experiments/cr009/dev.seeds.
No network or CodinGame API calls are made.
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
BUILD = ROOT / "build/cr010_wave3/tower_geom_guards"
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
    (0, "cr009_ctrl", "unchanged frozen CR-009 control"),
    (1, "tg_raw", "unchanged Track 3 tower_geom on CR-009"),
    (2, "tg_cluster_only", "tower_geom cluster/overlap/isolation terms only"),
    (3, "tg_hp_start40", "full tower_geom disabled while turn<=100 && startHp<=40"),
    (4, "tg_hp_curr40", "full tower_geom disabled while turn<=100 && q.hp<=40"),
    (5, "tg_hp_curr45_split",
     "edge/tight active at q.hp>45 || turn>100; cluster at q.hp>35 || turn>100"),
    (6, "combo_h3_deny_tg_start40",
     "H3 gate 3 + deny_bars_priority_r5 mode 3 + tg_hp_start40"),
    (7, "combo_h3_deny_tg_curr40",
     "H3 gate 3 + deny_bars_priority_r5 mode 3 + tg_hp_curr40"),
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


def config_flags(cid: int) -> dict:
    return {
        "tower_geom": cid != 0,
        "cluster_terms": cid != 0,
        "edge_tight_terms": cid not in (0, 2),
        "guard": (
            "none" if cid in (0, 1, 2) else
            "start40" if cid in (3, 6) else
            "curr40" if cid in (4, 7) else
            "curr45_split"
        ),
        "h3_second_gate": 3 if cid in (6, 7) else 5,
        "deny_mode": 3 if cid in (6, 7) else 0,
    }


def write_wrappers() -> dict[str, Path]:
    CANDIDATES.mkdir(parents=True, exist_ok=True)
    wrappers: dict[str, Path] = {}
    rel_include = os.path.relpath(VARIANTS, CANDIDATES).replace(os.sep, "/")
    variant_hash = sha256_path(VARIANTS)
    for cid, name, _ in CONFIGS:
        path = CANDIDATES / f"{name}.cpp"
        path.write_text(
            f"// Generated offline wrapper for CR-010 Wave 3 W3-I3.\n"
            f"// variants.hpp sha256={variant_hash}\n"
            f"#define CR010_TG_CONFIG {cid}\n"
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
    for cid, name, _ in CONFIGS:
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
        {"passed": True, "configs": [name for _, name, _ in CONFIGS],
         "commands": commands},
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
    ctrl_rows = list(csv.DictReader(io.StringIO(out_ctrl.decode())))
    ref_rows = list(csv.DictReader(io.StringIO(out_ref.decode())))
    identical = out_ctrl == out_ref
    detail = {
        "passed": bool(identical and len(ctrl_rows) == 1920 and len(ref_rows) == 1920),
        "games": len(ctrl_rows),
        "expected_games": 1920,
        "identical": bool(identical),
        "rows_ctrl": len(ctrl_rows),
        "rows_frozen_cr009": len(ref_rows),
        "sha256_ctrl": hashlib.sha256(out_ctrl).hexdigest(),
        "sha256_frozen_cr009": hashlib.sha256(out_ref).hexdigest(),
        "seconds": round(elapsed, 3),
    }
    if not detail["passed"]:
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
    summary = []
    for cid, name, _ in CONFIGS:
        json_out = BUILD / f"score_{name}.json"
        md_out = BUILD / f"score_{name}.md"
        cmd = [
            sys.executable, str(SCORER), "--mode", "screen",
            "--candidate", str(wrappers[name]), "--label", name,
            "--seeds", str(SEEDS), "--workers", str(workers),
            "--out", str(json_out), "--markdown", str(md_out),
        ]
        print(f"[score] {name} ...")
        t0 = time.time()
        run(cmd)
        card = json.loads(json_out.read_text(encoding="utf-8"))
        summary.append(
            {
                "name": name, "config": cid,
                "seconds": round(time.time() - t0, 2),
                "verdict": card["verdict"],
                "failed_gates": card["failed_gates"],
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
    seeds = load_seeds()
    tdir = BUILD / "telemetry_runs"
    tdir.mkdir(parents=True, exist_ok=True)
    seeds_rel = rel(SEEDS)

    configs_out = []
    t0 = time.time()
    # Latency is measured as wall time per play() call, so run the probe
    # sequentially to avoid scheduler contention inflating the tail.
    for cid, name, _ in CONFIGS:
        proc = run([str(binary), seeds_rel, str(cid)], capture=True)
        data = json.loads(proc.stdout)
        out = tdir / f"telemetry_{name}.json"
        out.write_text(proc.stdout, encoding="utf-8")
        cfgs = data.get("configs", [])
        if len(cfgs) != 1 or cfgs[0]["id"] != cid or cfgs[0]["name"] != name:
            raise RuntimeError(f"telemetry config identity mismatch for {name}")
        entry = cfgs[0]
        if entry["games"] != len(seeds) * 2 * len(PANEL) * len(PROFILES):
            raise RuntimeError(f"telemetry game count mismatch for {name}")
        if entry["warnings"] or entry["faults"] or entry["opp_warnings"] or entry["opp_faults"]:
            raise RuntimeError(f"telemetry hygiene failure for {name}: {entry}")
        configs_out.append((cid, entry))
        print(f"[telemetry] {name}: {entry['games']} games, "
              f"p99={entry['latency_ms_p99']:.4f} ms, "
              f"max={entry['latency_ms_max']:.4f} ms")
    configs_out.sort(key=lambda item: item[0])
    payload = {
        "schema": "cr010-wave3-tower-geom-guards-telemetry-v1",
        "profile_set": PROFILES,
        "opponents": PANEL,
        "seeds_file": seeds_rel,
        "seeds_count": len(seeds),
        "games_per_config": len(seeds) * 2 * len(PANEL) * len(PROFILES),
        "configs": [entry for _, entry in configs_out],
    }
    out = BUILD / "telemetry_probe.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    max_latency = max(c["latency_ms_max"] for c in payload["configs"])
    max_p99 = max(c["latency_ms_p99"] for c in payload["configs"])
    update_verification(
        "telemetry_probe",
        {
            "passed": True,
            "seeds_count": len(seeds),
            "games_per_config": payload["games_per_config"],
            "configs": len(payload["configs"]),
            "seconds": round(time.time() - t0, 2),
            "max_turn_latency_ms": max_latency,
            "max_p99_latency_ms": max_p99,
        },
    )
    update_verification(
        "latency_limit",
        {
            "passed": bool(max_latency < 5.0),
            "limit_ms": 5.0,
            "observed_max_ms": max_latency,
            "observed_max_p99_ms": max_p99,
        },
    )
    if max_latency >= 5.0:
        raise RuntimeError(f"turn latency {max_latency:.4f} ms exceeds 5 ms limit")
    print(f"[telemetry] 8 configs x {payload['games_per_config']} games in "
          f"{time.time() - t0:.1f}s; max turn latency {max_latency:.4f} ms")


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

    def build_one(item):
        cid, name, _ = item
        binary = asan_dir / f"arena_{name}"
        compile_arena(wrappers[name], binary, asan=True)
        return name, binary

    with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        for name, binary in pool.map(build_one, CONFIGS):
            binaries[name] = binary
    for cid, name, _ in CONFIGS:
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
    telem_bin = asan_dir / "telemetry"
    run(CXX_ASAN + [str(TELEMETRY), "-o", str(telem_bin)])
    smoke_seeds = asan_dir / "smoke.seeds"
    smoke_seeds.write_text(f"{seeds[0]}\n", encoding="utf-8")
    proc = run([str(telem_bin), rel(smoke_seeds)], capture=True, check=False)
    telem_ok = proc.returncode == 0 and proc.stderr == ""
    telem_rows = 0
    telem_trace = 0
    if telem_ok:
        try:
            payload = json.loads(proc.stdout)
            telem_rows = len(payload.get("configs", []))
            telem_trace = sum(
                len(c.get("early_death_trace", [])) for c in payload.get("configs", [])
            )
            telem_ok = telem_rows == 8
        except ValueError:
            telem_ok = False
    results["telemetry_probe"] = {
        "passed": bool(telem_ok),
        "returncode": proc.returncode,
        "configs": telem_rows,
        "early_death_entries": telem_trace,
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
    ev3 = s["by_opponent"].get(EMP_NAME, {})
    prox = s["empress_proxies"]
    lp = s["late_training"]["overall"]
    lp_emp = s["late_training"]["direct_empress"]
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
        "direct_empress_late_k_ratio_vs_cr005": lp_emp.get("late_k_ratio"),
        "empress_v3_score": ev3.get("score"),
        "empress_v3_gain_vs_cr005_pp": ev3.get("gain_pp"),
        "empress_v3_enemy_hp": ev3.get("enemy_hp"),
        "empress_v3_enemy_hp_delta_vs_cr005": ev3.get("enemy_hp_delta"),
        "empress_v3_late_k_ratio_vs_cr005": (
            s["late_training"].get("by_opponent", {}).get(EMP_NAME, {}).get("late_k_ratio")
        ),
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
            / base["late_deaths"] * 100.0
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
    block["empress_v3_score_delta_vs_cr009_pp"] = (
        block["empress_v3_score"] - base["empress_v3_score"]
    ) * 100.0
    block["empress_v3_enemy_hp_delta_vs_cr009"] = (
        block["empress_v3_enemy_hp"] - base["empress_v3_enemy_hp"]
    )
    block["empress_proxies_score_delta_vs_cr009_pp"] = (
        block["empress_proxies_score"] - base["empress_proxies_score"]
    ) * 100.0
    block["empress_proxies_enemy_hp_delta_vs_cr009"] = (
        block["empress_proxies_enemy_hp"] - base["empress_proxies_enemy_hp"]
    )
    block["late_k_ratio_vs_cr009"] = (
        block["late_k_ratio_vs_cr005"] / base["late_k_ratio_vs_cr005"]
        if block["late_k_ratio_vs_cr005"] is not None
        and base["late_k_ratio_vs_cr005"] not in (None, 0)
        else None
    )
    block["direct_empress_late_k_ratio_vs_cr009"] = (
        block["direct_empress_late_k_ratio_vs_cr005"]
        / base["direct_empress_late_k_ratio_vs_cr005"]
        if block["direct_empress_late_k_ratio_vs_cr005"] is not None
        and base["direct_empress_late_k_ratio_vs_cr005"] not in (None, 0)
        else None
    )
    block["empress_v3_late_k_ratio_vs_cr009"] = (
        block["empress_v3_late_k_ratio_vs_cr005"]
        / base["empress_v3_late_k_ratio_vs_cr005"]
        if block["empress_v3_late_k_ratio_vs_cr005"] is not None
        and base["empress_v3_late_k_ratio_vs_cr005"] not in (None, 0)
        else None
    )
    block["late_requests_rate_vs_cr009"] = (
        block["late_requests_rate_vs_cr005"] / base["late_requests_rate_vs_cr005"]
        if block["late_requests_rate_vs_cr005"] is not None
        and base["late_requests_rate_vs_cr005"] not in (None, 0)
        else None
    )
    block["production_vs_cr009"] = {
        k: (
            block["production_means"].get(k) / base["production_means"].get(k)
            if block["production_means"].get(k) is not None
            and base["production_means"].get(k) not in (None, 0)
            else None
        )
        for k in ("mined_gold", "completed_batches", "knight_purchases", "knight_contacts")
    }


def stage_results() -> None:
    cards = {}
    for cid, name, _ in CONFIGS:
        path = BUILD / f"score_{name}.json"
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
    all_trace = []
    for cid, name, mechanism in CONFIGS:
        card = cards[name]
        gold = metric_block(card, "gold")
        conv = metric_block(card, "converged")
        compare_to_cr009(gold, base_gold)
        compare_to_cr009(conv, base_conv)
        tel = telemetry_by_name[name]
        config_trace = []
        for entry in tel.get("early_death_trace", []):
            rec = {"config": name, **entry}
            config_trace.append(rec)
            all_trace.append(rec)
        checks = {
            "all_11_canonical_gates_passed": bool(
                card["verdict"] == "PASS" and not card["failed_gates"]
                and all(card["gates"].values())
            ),
            "early_deaths_no_increase_gold_vs_cr009": bool(
                gold["early_deaths"] <= base_gold["early_deaths"]
            ),
            "early_deaths_no_increase_converged_vs_cr009": bool(
                conv["early_deaths"] <= base_conv["early_deaths"]
            ),
            "gold_overall_gain_vs_cr009_ge_2pp": bool(
                gold["overall_gain_vs_cr009_pp"] is not None
                and gold["overall_gain_vs_cr009_pp"] >= 2.0
            ),
            "gold_direct_empress_gain_vs_cr009_ge_1.5pp": bool(
                gold["direct_empress_score_delta_vs_cr009_pp"] is not None
                and gold["direct_empress_score_delta_vs_cr009_pp"] >= 1.5
            ),
            "converged_overall_gain_vs_cr009_nonnegative": bool(
                conv["overall_gain_vs_cr009_pp"] is not None
                and conv["overall_gain_vs_cr009_pp"] >= 0.0
            ),
            "converged_direct_empress_gain_vs_cr009_nonnegative": bool(
                conv["direct_empress_score_delta_vs_cr009_pp"] is not None
                and conv["direct_empress_score_delta_vs_cr009_pp"] >= 0.0
            ),
        }
        eligible = cid != 0 and all(checks.values())
        configs_out.append(
            {
                "id": cid,
                "name": name,
                "mechanism": mechanism,
                "config_flags": config_flags(cid),
                "scorecard_verdict": card["verdict"],
                "failed_gates": card["failed_gates"],
                "gates": {k: bool(v) for k, v in card["gates"].items()},
                "gold": gold,
                "converged": conv,
                "telemetry": {
                    "games": tel["games"],
                    "turns": tel["turns"],
                    "early_deaths": tel["early_deaths"],
                    "late_deaths": tel["late_deaths"],
                    "tower_geom_firings": tel["tower_geom_firings"],
                    "tower_geom_site_firings": tel["tower_geom_site_firings"],
                    "tower_geom_cluster_firings": tel["tower_geom_cluster_firings"],
                    "tower_geom_edge_firings": tel["tower_geom_edge_firings"],
                    "h3_pressure_count1_turns": tel["h3_pressure_count1_turns"],
                    "h3_gate_window_turns": tel["h3_gate_window_turns"],
                    "h3_triggered_turns": tel["h3_triggered_turns"],
                    "deny_excursions": tel["deny_excursions"],
                    "deny_excursion_turns": tel["deny_excursion_turns"],
                    "deny_aborts": tel["deny_aborts"],
                    "deny_mine_demolitions": tel["deny_mine_demolitions"],
                    "deny_bar_demolitions": tel["deny_bar_demolitions"],
                    "deny_hp_lost": tel["deny_hp_lost"],
                    "action_changed_turns": tel["action_changed_turns"],
                    "action_changed_rate": tel["action_changed_rate"],
                    "train_changed_turns": tel["train_changed_turns"],
                    "games_with_action_change": tel["games_with_action_change"],
                    "early_death_trace_count": len(config_trace),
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
                "actions_changed_vs_cr009": {
                    "turns": tel["action_changed_turns"],
                    "rate": tel["action_changed_rate"],
                    "train_changed_turns": tel["train_changed_turns"],
                    "games_with_action_change": tel["games_with_action_change"],
                },
                "advance": {
                    "checks": checks,
                    "passed": bool(eligible),
                },
            }
        )

    all_trace.sort(
        key=lambda e: (
            next(i for i, (cid, n, _) in enumerate(CONFIGS) if n == e["config"]),
            e["profile"], e["seed"], e["seat"], e["opponent"],
        )
    )
    trace_summary = {}
    for cid, name, _ in CONFIGS:
        entries = [e for e in all_trace if e["config"] == name]
        trace_summary[name] = {
            "total": len(entries),
            "gold": sum(1 for e in entries if e["profile"] == "gold"),
            "converged": sum(1 for e in entries if e["profile"] == "converged"),
            "opponents": {
                opp: sum(1 for e in entries if e["opponent"] == opp)
                for opp in PANEL
            },
            "start_hp_values": sorted({e["start_hp"] for e in entries}),
            "tg_firings_min_max": (
                [min(e["tg_firings"] for e in entries),
                 max(e["tg_firings"] for e in entries)]
                if entries else None
            ),
        }

    eligible = [
        c for c in configs_out if c["id"] != 0 and c["advance"]["passed"]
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
        text = VARIANTS.read_text(encoding="utf-8")
        text = text.replace("#pragma once\n", "", 1)
        header = (
            f"// CR-010 Wave 3 W3-I3 standalone best candidate: {winner['name']}.\n"
            "// Generated from variants.hpp by run_track.py. Exploratory offline\n"
            "// dev-seed result only; not a release recommendation.\n"
            f"#define CR010_TG_CONFIG {winner['id']}\n"
        )
        BEST.write_text(header + text, encoding="utf-8")
        bin_path = BUILD / "best_candidate"
        run(CXX + [str(BEST), "-o", str(bin_path)])
        print(f"[results] wrote {rel(BEST)} and compiled standalone")
    elif BEST.exists():
        BEST.unlink()
        print("[results] no config met best-candidate criteria; best_candidate.cpp omitted")

    verification = load_verification()
    payload = {
        "schema": "cr010-wave3-tower-geom-guards-results-v1",
        "generated_by": rel(Path(__file__)),
        "variants_source": rel(VARIANTS),
        "variants_sha256": sha256_path(VARIANTS),
        "telemetry_source": rel(TELEMETRY),
        "telemetry_sha256": sha256_path(TELEMETRY),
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
            "profiles": PROFILES,
            "opponents": PANEL,
            "games_per_config": telemetry["games_per_config"],
            "latency_scope": (
                "thread CPU time per actual candidate play() turn (CLOCK_THREAD_CPUTIME_ID, "
                "excludes host scheduler preemption); telemetry-probe player includes "
                "lightweight compile-time counters"
            ),
        },
        "advance_criterion": {
            "all_11_canonical_gates_passed": "scorecard verdict PASS with zero failed gates",
            "early_deaths_no_increase_vs_cr009": (
                "early deaths (T<=100 zero-HP) <= cr009_ctrl under both profiles"
            ),
            "gold_overall_gain_vs_cr009_ge_2pp": (
                "Gold axis-1 overall score >= cr009_ctrl + 2.0 pp"
            ),
            "gold_direct_empress_gain_vs_cr009_ge_1.5pp": (
                "Gold direct-Empress score >= cr009_ctrl + 1.5 pp"
            ),
            "converged_non_negative_vs_cr009": (
                "Converged overall and direct-Empress score deltas >= 0 vs cr009_ctrl"
            ),
        },
        "configs": configs_out,
        "early_death_trace": all_trace,
        "early_death_trace_summary": trace_summary,
        "best_candidate": {
            "emitted": best_written,
            "name": winner["name"] if winner else None,
            "eligible_configs": [c["name"] for c in eligible],
            "reason": (
                "met all 11 canonical gates, early-death parity in both profiles, "
                ">=+2.0 pp Gold overall, >=+1.5 pp Gold direct Empress, and "
                "non-negative Converged deltas"
                if winner else
                "no config met every best-candidate criterion"
            ),
            "note": (
                "Exploratory dev-seed result only; no reserved seeds were read "
                "or generated and no release/recommendation is claimed."
            ),
        },
        "verification": verification,
    }
    RESULTS.write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"[results] wrote {rel(RESULTS)}; best_candidate={best_written}")
    for c in configs_out:
        g = c["gold"]
        v = c["converged"]
        print(
            f"  {c['name']:26s} gold={g['overall_score']:.4f} "
            f"gainCR5={g['gain_vs_cr005_pp']:+.2f} "
            f"vsCR9={g['overall_gain_vs_cr009_pp']:+.2f} "
            f"late={g['late_deaths']} early={g['early_deaths']} "
            f"convGainCR5={v['gain_vs_cr005_pp']:+.2f} "
            f"convVsCR9={v['overall_gain_vs_cr009_pp']:+.2f} "
            f"convLate={v['late_deaths']} convEarly={v['early_deaths']} "
            f"gates={'PASS' if c['scorecard_verdict']=='PASS' else 'HOLD'}"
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
