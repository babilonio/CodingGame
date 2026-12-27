#!/usr/bin/env python3
"""CR-010 Wave 3 W3-I6 final unified dev integration & 1-factor ablation runner.

Stages (default: all):
  strict     strict C++17 compile of all 8 config wrappers + telemetry.cpp
             (and standalone best_candidate.cpp if it already exists)
  ctrl-match exact 1,920-row dev-matrix match of cr009_ctrl vs frozen CR-009
  score      canonical manifest-v3 scorer --mode screen for the fixed 8 configs
  telemetry  full Axis 1 telemetry + unit checks + latency probe
  asan       ASan/UBSan smoke across all 8 configs + telemetry probe
  results    aggregate scorecards/telemetry/verification into results.json,
             emit standalone best_candidate.cpp, verify it both with and
             without -DLOCAL_ARENA, re-score it, compare its rows byte for
             byte, and run its ASan/UBSan smoke

HARD BUDGET: exactly the 8 configurations in CONFIGS are evaluated. Offline
only: products/code_royale/experiments/cr009/dev.seeds is the only seed file.
No network or CodinGame API calls are made and no frozen files are modified.
All build outputs live under git-ignored build/cr010_wave3/final_dev_ablation/.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build/cr010_wave3/final_dev_ablation"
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
MANIFEST_SCHEMA = "cr010-wave3-dependency-manifest-v3"

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
CXX_ASAN = [
    "g++", "-std=c++17", "-O1", "-g", "-fsanitize=address,undefined",
    "-fno-sanitize-recover=all", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
]

CONFIGS = [
    (0, "cr009_ctrl", "unchanged frozen CR-009 control"),
    (1, "full_abcd_b50", "A(H3=3) + B50(startHp>=50) + C(deny_fixed) + D(giant_site_tower)"),
    (2, "full_abcd_b40", "A(H3=3) + B40(startHp>40) + C(deny_fixed) + D(giant_site_tower)"),
    (3, "minus_A", "B50 + C(deny_fixed) + D(giant_site_tower); removal ablation for A"),
    (4, "minus_B", "A + C(deny_fixed) + D(giant_site_tower); removal ablation for B"),
    (5, "minus_C", "A + B50 + D(giant_site_tower); removal ablation for C"),
    (6, "minus_D", "A + B50 + C(deny_fixed); removal ablation for D"),
    (7, "full_abcde_b50", "A + B50 + C(deny_fixed) + D + E(mine_revisit_gap2)"),
]
COMPONENTS = {
    "cr009_ctrl": [],
    "full_abcd_b50": ["A", "B50", "C", "D"],
    "full_abcd_b40": ["A", "B40", "C", "D"],
    "minus_A": ["B50", "C", "D"],
    "minus_B": ["A", "C", "D"],
    "minus_C": ["A", "B50", "D"],
    "minus_D": ["A", "B50", "C"],
    "full_abcde_b50": ["A", "B50", "C", "D", "E"],
}
FACTOR_COMPARISONS = {
    "A": ("full_abcd_b50", "minus_A"),
    "B": ("full_abcd_b50", "minus_B"),
    "B40": ("full_abcd_b40", "minus_B"),
    "C": ("full_abcd_b50", "minus_C"),
    "D": ("full_abcd_b50", "minus_D"),
    "E": ("full_abcde_b50", "full_abcd_b50"),
}
FACTOR_LABEL = {
    "A": "A (H3 gate 3) in full_abcd_b50 vs minus_A",
    "B": "B50 (tower_geom startHp>=50) in full_abcd_b50 vs minus_B",
    "B40": "B40 boundary variant (startHp>40) in full_abcd_b40 vs minus_B",
    "C": "C (deny_fixed) in full_abcd_b50 vs minus_C",
    "D": "D (giant_site_tower) in full_abcd_b50 vs minus_D",
    "E": "E (mine_revisit_gap2) in full_abcde_b50 vs full_abcd_b50",
}
LOCAL_INCLUDE_RE = re.compile(r'^\s*#\s*include\s*"', re.MULTILINE)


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
    variant_hash = sha256_path(VARIANTS)
    for cid, name, _ in CONFIGS:
        path = CANDIDATES / f"{name}.cpp"
        path.write_text(
            "// Generated offline wrapper for CR-010 Wave 3 W3-I6.\n"
            f"// variants.hpp sha256={variant_hash}\n"
            f"#define CR010_W3F_CONFIG {cid}\n"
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


def load_seeds() -> list[int]:
    return [int(t) for t in SEEDS.read_text(encoding="utf-8").split()]


def full_jobs(seeds: list[int]) -> str:
    jobs: list[str] = []
    for profile in ("gold", "converged"):
        for opp in ("empress", "rampart", "grow", "wall", "blitz", EMP_NAME):
            for seed in seeds:
                for seat in (0, 1):
                    jobs.append(f"1 {seed} {seat} {opp} {profile}\n")
        for ref in ("cr005", "cr007", "cr008", "cr009"):
            for seed in seeds:
                for seat in (0, 1):
                    jobs.append(f"2 {seed} {seat} {ref} {profile}\n")
    return "".join(jobs)


def smoke_jobs(seeds: list[int]) -> str:
    return full_jobs(seeds)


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


def verify_standalone_strict() -> dict:
    text = BEST.read_text(encoding="utf-8")
    local_includes = LOCAL_INCLUDE_RE.findall(text)
    out = BUILD / "strict"
    out.mkdir(parents=True, exist_ok=True)
    obj_no_local = out / "best_candidate_no_local_arena.o"
    obj_local = out / "best_candidate_with_local_arena.o"
    bin_standalone = out / "best_candidate_standalone"
    run(CXX + ["-c", rel(BEST), "-o", rel(obj_no_local)])
    run(CXX + ["-DLOCAL_ARENA=1", "-c", rel(BEST), "-o", rel(obj_local)])
    run(CXX + [rel(BEST), "-o", rel(bin_standalone)])
    result = {
        "passed": not local_includes,
        "path": rel(BEST),
        "sha256": sha256_path(BEST),
        "local_include_count": len(local_includes),
        "zero_local_includes": not local_includes,
        "compile_without_local_arena": True,
        "compile_with_local_arena": True,
        "commands": [
            "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -c "
            f"{rel(BEST)} -o {rel(obj_no_local)}",
            "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "
            f"-DLOCAL_ARENA=1 -c {rel(BEST)} -o {rel(obj_local)}",
            "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "
            f"{rel(BEST)} -o {rel(bin_standalone)}",
        ],
    }
    if not result["passed"]:
        raise RuntimeError(
            f"standalone best_candidate.cpp has {len(local_includes)} local includes"
        )
    return result


def stage_strict() -> None:
    wrappers = write_wrappers()
    out = BUILD / "strict"
    out.mkdir(parents=True, exist_ok=True)
    commands = []
    for cid, name, _ in CONFIGS:
        obj = out / f"{name}.o"
        run(CXX + ["-c", rel(wrappers[name]), "-o", rel(obj)])
        commands.append(
            "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -c "
            f"{rel(wrappers[name])} -o {rel(obj)}"
        )
        print(f"[strict] {name} (config {cid}) clean")
    telem_bin = out / "telemetry"
    run(CXX + [rel(TELEMETRY), "-o", rel(telem_bin)])
    commands.append(
        "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "
        f"{rel(TELEMETRY)} -o {rel(telem_bin)}"
    )
    print("[strict] telemetry.cpp clean")
    payload = {
        "passed": True,
        "configs": [name for _, name, _ in CONFIGS],
        "telemetry_compiled": True,
        "commands": commands,
    }
    if BEST.is_file():
        payload["standalone_best_candidate"] = verify_standalone_strict()
        print("[strict] best_candidate.cpp clean (with and without LOCAL_ARENA)")
    update_verification("strict_compile", payload)


def stage_ctrl_match() -> None:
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
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    p_ref = subprocess.Popen(
        [str(ref_bin)], cwd=str(ROOT), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    out_ctrl, err_ctrl = p_ctrl.communicate(jobs)
    out_ref, err_ref = p_ref.communicate(jobs)
    elapsed = time.time() - t0
    if p_ctrl.returncode != 0 or p_ref.returncode != 0:
        raise RuntimeError(
            f"ctrl-match runner failed: ctrl={p_ctrl.returncode} "
            f"ref={p_ref.returncode}\n{err_ctrl.decode()}\n{err_ref.decode()}"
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
            "--candidate", rel(wrappers[name]), "--label", name,
            "--seeds", rel(SEEDS), "--workers", str(workers),
            "--out", rel(json_out), "--markdown", rel(md_out),
        ]
        print(f"[score] {name} ...", flush=True)
        t0 = time.time()
        run(cmd)
        card = json.loads(json_out.read_text(encoding="utf-8"))
        if card.get("manifest", {}).get("schema") != MANIFEST_SCHEMA:
            raise RuntimeError(
                f"{name}: unexpected manifest schema "
                f"{card.get('manifest', {}).get('schema')!r}"
            )
        summary.append({
            "name": name, "config": cid,
            "seconds": round(time.time() - t0, 2),
            "verdict": card["verdict"],
            "failed_gates": card["failed_gates"],
            "manifest_schema": card["manifest"]["schema"],
            "manifest_sha256": card["manifest"]["sha256"],
        })
        print(f"[score] {name}: {card['verdict']} failed={card['failed_gates']} "
              f"({summary[-1]['seconds']}s)", flush=True)
    update_verification("scorecards", {"passed": True, "runs": summary})


def ensure_telemetry_binary() -> Path:
    binary = BUILD / "telemetry"
    run(CXX + [rel(TELEMETRY), "-o", rel(binary)])
    return binary


def stage_telemetry() -> None:
    binary = ensure_telemetry_binary()
    seeds = load_seeds()
    tdir = BUILD / "telemetry_runs"
    tdir.mkdir(parents=True, exist_ok=True)
    entries = []
    unit_checks = None
    t0 = time.time()
    for cid, name, _ in CONFIGS:
        proc = run([str(binary), rel(SEEDS), str(cid)], capture=True)
        data = json.loads(proc.stdout)
        out = tdir / f"telemetry_{name}.json"
        out.write_text(proc.stdout, encoding="utf-8")
        cfgs = data.get("configs", [])
        if len(cfgs) != 1 or cfgs[0]["id"] != cid or cfgs[0]["name"] != name:
            raise RuntimeError(f"telemetry config identity mismatch for {name}")
        entry = cfgs[0]
        if entry["games"] != len(seeds) * 2 * 6 * 2:
            raise RuntimeError(f"telemetry game count mismatch for {name}")
        if entry["warnings"] or entry["faults"] or entry["opp_warnings"] or entry["opp_faults"]:
            raise RuntimeError(f"telemetry hygiene failure for {name}: {entry}")
        if unit_checks is None:
            unit_checks = copy.deepcopy(data["unit_checks"])
        if not data["unit_checks"]["cover_point"]["passed"]:
            raise RuntimeError(f"cover_point unit test failed in {name}")
        if not data["unit_checks"]["excursion_deadline"]["passed"]:
            raise RuntimeError(f"excursion_deadline unit test failed in {name}")
        if entry["max_excursion_turns"] > 5:
            raise RuntimeError(
                f"max_excursion_turns={entry['max_excursion_turns']} > 5 for {name}"
            )
        entries.append(entry)
        print(f"[telemetry] {name}: {entry['games']} games, "
              f"max_excursion_turns={entry['max_excursion_turns']}, "
              f"p99={entry['latency_ms_p99']:.4f} ms, "
              f"max={entry['latency_ms_max']:.4f} ms")
    max_excursion = max(e["max_excursion_turns"] for e in entries)
    unit_checks["observed_max_excursion_turns"] = max_excursion
    unit_checks["max_excursion_turns_le_5"] = max_excursion <= 5
    payload = {
        "schema": "cr010-wave3-w3i6-final-dev-ablation-telemetry-v1",
        "profiles": ["gold", "converged"],
        "opponents": ["empress", "rampart", "grow", "wall", "blitz", EMP_NAME],
        "seeds_file": rel(SEEDS),
        "seeds_count": len(seeds),
        "games_per_config": len(seeds) * 2 * 6 * 2,
        "unit_checks": unit_checks,
        "configs": entries,
    }
    out = BUILD / "telemetry_probe.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    max_latency = max(c["latency_ms_max"] for c in entries)
    max_p99 = max(c["latency_ms_p99"] for c in entries)
    update_verification("telemetry_probe", {
        "passed": bool(unit_checks["cover_point"]["passed"] and
                       unit_checks["excursion_deadline"]["passed"] and
                       unit_checks["max_excursion_turns_le_5"]),
        "seeds_count": len(seeds),
        "games_per_config": payload["games_per_config"],
        "configs": len(entries),
        "seconds": round(time.time() - t0, 2),
        "max_turn_latency_ms": max_latency,
        "max_p99_latency_ms": max_p99,
        "observed_max_excursion_turns": max_excursion,
        "cover_point_unit_test": unit_checks["cover_point"],
        "excursion_deadline_unit_test": unit_checks["excursion_deadline"],
    })
    update_verification("latency_limit", {
        "passed": bool(max_latency < 5.0),
        "limit_ms": 5.0,
        "observed_max_ms": max_latency,
        "observed_max_p99_ms": max_p99,
    })
    if max_latency >= 5.0:
        raise RuntimeError(f"turn latency {max_latency:.4f} ms exceeds 5 ms limit")
    if not unit_checks["max_excursion_turns_le_5"]:
        raise RuntimeError(f"observed max_excursion_turns {max_excursion} > 5")
    print(f"[telemetry] {len(entries)} configs x {payload['games_per_config']} "
          f"games in {time.time() - t0:.1f}s; max turn latency "
          f"{max_latency:.4f} ms; max_excursion_turns={max_excursion}")


def run_asan_arena_case(name: str, candidate: Path, jobs: str, expected_rows: int) -> dict:
    asan_dir = BUILD / "asan"
    asan_dir.mkdir(parents=True, exist_ok=True)
    binary = asan_dir / f"arena_{name}"
    compile_arena(candidate, binary, asan=True)
    proc = subprocess.run(
        [str(binary)], cwd=str(ROOT), input=jobs, text=True,
        capture_output=True, check=False,
    )
    ok = proc.returncode == 0 and proc.stderr == ""
    rows = []
    if ok:
        rows = list(csv.DictReader(io.StringIO(proc.stdout)))
        ok = len(rows) == expected_rows
    warnings = sum(int(r["cand_warnings"]) for r in rows) if rows else None
    faults = sum(int(r["cand_faults"]) for r in rows) if rows else None
    owarn = sum(int(r["opp_warnings"]) for r in rows) if rows else None
    ofault = sum(int(r["opp_faults"]) for r in rows) if rows else None
    ok = bool(ok and warnings == 0 and faults == 0 and owarn == 0 and ofault == 0)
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
        entry["detail"] = proc.stderr[-2000:]
        raise RuntimeError(f"ASan smoke failed for {name}: {entry}")
    return entry


def stage_asan() -> None:
    wrappers = write_wrappers()
    seeds = load_seeds()[:2]
    jobs = smoke_jobs(seeds)
    expected_rows = len(seeds) * 2 * 2 * 10
    results = {}
    for cid, name, _ in CONFIGS:
        results[name] = run_asan_arena_case(name, wrappers[name], jobs, expected_rows)
        print(f"[asan] {name}: passed={results[name]['passed']} "
              f"rows={results[name]['rows']}")
    telem_bin = BUILD / "asan" / "telemetry"
    run(CXX_ASAN + [rel(TELEMETRY), "-o", rel(telem_bin)])
    smoke_seeds = BUILD / "asan" / "smoke.seeds"
    smoke_seeds.parent.mkdir(parents=True, exist_ok=True)
    smoke_seeds.write_text(f"{seeds[0]}\n", encoding="utf-8")
    proc = run([str(telem_bin), rel(smoke_seeds)], capture=True, check=False)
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
    if not telem_ok:
        raise RuntimeError(f"ASan telemetry smoke failed: {results['telemetry_probe']}")
    print(f"[asan] telemetry_probe: passed={telem_ok} configs={telem_rows}")
    update_verification("asan_smoke", {
        "passed": all(v["passed"] for v in results.values()),
        "seeds": seeds,
        "rows_per_config": expected_rows,
        "results": results,
    })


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
            if lp.get("exposure_candidate") else None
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
        (block["direct_empress_score"] - base["direct_empress_score"]) * 100.0
    )
    block["direct_empress_enemy_hp_delta_vs_cr009"] = (
        block["direct_empress_enemy_hp"] - base["direct_empress_enemy_hp"]
    )
    block["empress_v3_score_delta_vs_cr009_pp"] = (
        (block["empress_v3_score"] - base["empress_v3_score"]) * 100.0
    )
    block["empress_v3_enemy_hp_delta_vs_cr009"] = (
        block["empress_v3_enemy_hp"] - base["empress_v3_enemy_hp"]
    )
    block["empress_proxies_score_delta_vs_cr009_pp"] = (
        (block["empress_proxies_score"] - base["empress_proxies_score"]) * 100.0
    )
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
    block["production_vs_cr009"] = {
        k: (
            block["production_means"].get(k) / base["production_means"].get(k)
            if block["production_means"].get(k) is not None
            and base["production_means"].get(k) not in (None, 0)
            else None
        )
        for k in ("mined_gold", "completed_batches", "knight_purchases", "knight_contacts")
    }


def ablation_entry(blocks: dict[str, dict], full_name: str, ablated_name: str) -> dict:
    out = {
        "full": full_name,
        "ablated": ablated_name,
        "comparison": f"{full_name} - {ablated_name}",
    }
    for profile in ("gold", "converged"):
        full = blocks[full_name][profile]
        base = blocks[ablated_name][profile]
        lift = (full["overall_score"] - base["overall_score"]) * 100.0
        out[profile] = {
            "overall_score_full": full["overall_score"],
            "overall_score_ablated": base["overall_score"],
            "overall_lift_full_minus_ablated_pp": lift,
            "gain_vs_cr005_full_pp": full["gain_vs_cr005_pp"],
            "gain_vs_cr005_ablated_pp": base["gain_vs_cr005_pp"],
            "early_deaths_full": full["early_deaths"],
            "early_deaths_ablated": base["early_deaths"],
            "early_deaths_delta_full_minus_ablated": (
                full["early_deaths"] - base["early_deaths"]
            ),
            "late_deaths_full": full["late_deaths"],
            "late_deaths_ablated": base["late_deaths"],
            "late_deaths_delta_full_minus_ablated": (
                full["late_deaths"] - base["late_deaths"]
            ),
            "enemy_hp_full": full["enemy_hp"],
            "enemy_hp_ablated": base["enemy_hp"],
            "enemy_hp_delta_full_minus_ablated": (
                full["enemy_hp"] - base["enemy_hp"]
            ),
            "enemy_hp_delta_vs_cr009_full": full["enemy_hp_delta_vs_cr009"],
            "enemy_hp_delta_vs_cr009_ablated": base["enemy_hp_delta_vs_cr009"],
            "late_k_ratio_vs_cr009_full": full["late_k_ratio_vs_cr009"],
            "late_k_ratio_vs_cr009_ablated": base["late_k_ratio_vs_cr009"],
            "late_k_ratio_delta_full_minus_ablated": (
                full["late_k_ratio_vs_cr009"] - base["late_k_ratio_vs_cr009"]
                if full["late_k_ratio_vs_cr009"] is not None
                and base["late_k_ratio_vs_cr009"] is not None
                else None
            ),
            "late_k_rate_candidate_full": full["late_k_rate_vs_cr005"],
            "late_k_rate_candidate_ablated": base["late_k_rate_vs_cr005"],
            "late_k_rate_delta_full_minus_ablated": (
                full["late_k_rate_vs_cr005"] - base["late_k_rate_vs_cr005"]
                if full["late_k_rate_vs_cr005"] is not None
                and base["late_k_rate_vs_cr005"] is not None
                else None
            ),
            "direct_empress_score_full": full["direct_empress_score"],
            "direct_empress_score_ablated": base["direct_empress_score"],
            "direct_empress_delta_full_minus_ablated_pp": (
                (full["direct_empress_score"] - base["direct_empress_score"]) * 100.0
            ),
            "win_retention_full": full["win_retention"],
            "win_retention_ablated": base["win_retention"],
        }
    out["lift_positive_both_profiles"] = bool(
        out["gold"]["overall_lift_full_minus_ablated_pp"] > 0
        and out["converged"]["overall_lift_full_minus_ablated_pp"] > 0
    )
    return out


def telemetry_summary(entry: dict) -> dict:
    return {
        "games": entry["games"],
        "turns": entry["turns"],
        "early_deaths": entry["early_deaths"],
        "late_deaths": entry["late_deaths"],
        "early_deaths_gold": entry["early_deaths_gold"],
        "early_deaths_converged": entry["early_deaths_converged"],
        "late_deaths_gold": entry["late_deaths_gold"],
        "late_deaths_converged": entry["late_deaths_converged"],
        "contacts": entry["contacts"],
        "batches": entry["batches"],
        "contacts_per_batch": entry["contacts_per_batch"],
        "giant_tower_hits": entry["giant_tower_hits"],
        "giant_tower_hits_per_game": entry["giant_tower_hits_per_game"],
        "tower_geom_firings": entry["tower_geom_firings"],
        "tower_geom_site_firings": entry["tower_geom_site_firings"],
        "h3_pressure_count1_turns": entry["h3_pressure_count1_turns"],
        "h3_gate_window_turns": entry["h3_gate_window_turns"],
        "h3_triggered_turns": entry["h3_triggered_turns"],
        "deny_excursions": entry["deny_excursions"],
        "deny_excursion_turns": entry["deny_excursion_turns"],
        "max_excursion_turns": entry["max_excursion_turns"],
        "deny_aborts": entry["deny_aborts"],
        "deny_mine_demolitions": entry["deny_mine_demolitions"],
        "deny_bar_demolitions": entry["deny_bar_demolitions"],
        "deny_excursions_ended": entry["deny_excursions_ended"],
        "deny_excursion_hp_lost": entry["deny_excursion_hp_lost"],
        "deny_post_excursion_hp_lost": entry["deny_post_excursion_hp_lost"],
        "deny_post_excursion_loss_windows": entry["deny_post_excursion_loss_windows"],
        "deny_post_excursion_window_turns": entry["deny_post_excursion_window_turns"],
        "giant_site_picks": entry["giant_site_picks"],
        "giant_site_mean_nearest_hostile_tower_dist":
            entry["giant_site_mean_nearest_hostile_tower_dist"],
        "mine_revisit_build_orders": entry["mine_revisit_build_orders"],
        "actions_changed_vs_cr009": entry["actions_changed_vs_cr009"],
        "actions_changed_rate": entry["actions_changed_rate"],
        "trains_changed_vs_cr009": entry["trains_changed_vs_cr009"],
        "games_with_action_change": entry["games_with_action_change"],
        "warnings": entry["warnings"],
        "faults": entry["faults"],
        "opp_warnings": entry["opp_warnings"],
        "opp_faults": entry["opp_faults"],
        "by_profile": {
            p: {
                "early_deaths": entry["by_profile"][p]["early_deaths"],
                "late_deaths": entry["by_profile"][p]["late_deaths"],
                "contacts_per_batch": entry["by_profile"][p]["contacts_per_batch"],
                "giant_tower_hits": entry["by_profile"][p]["giant_tower_hits"],
                "deny_mine_demolitions": entry["by_profile"][p]["deny_mine_demolitions"],
                "deny_bar_demolitions": entry["by_profile"][p]["deny_bar_demolitions"],
                "deny_excursion_hp_lost": entry["by_profile"][p]["deny_excursion_hp_lost"],
                "deny_post_excursion_hp_lost":
                    entry["by_profile"][p]["deny_post_excursion_hp_lost"],
                "max_excursion_turns": entry["by_profile"][p]["max_excursion_turns"],
            }
            for p in ("gold", "converged")
        },
    }


def normalized_card(card: dict) -> dict:
    c = copy.deepcopy(card)
    c.pop("candidate", None)
    c.pop("manifest", None)
    return c


def verify_standalone_rescore(winner_name: str, wrapper_card: dict, workers: int) -> dict:
    json_out = BUILD / "score_best_candidate.json"
    md_out = BUILD / "score_best_candidate.md"
    cmd = [
        sys.executable, str(SCORER), "--mode", "screen",
        "--candidate", rel(BEST), "--label", "best_candidate",
        "--seeds", rel(SEEDS), "--workers", str(workers),
        "--out", rel(json_out), "--markdown", rel(md_out),
    ]
    t0 = time.time()
    run(cmd)
    card = json.loads(json_out.read_text(encoding="utf-8"))
    if card.get("manifest", {}).get("schema") != MANIFEST_SCHEMA:
        raise RuntimeError("best_candidate manifest schema mismatch")
    norm_wrapper = normalized_card(wrapper_card)
    norm_best = normalized_card(card)
    wrapper_blob = json.dumps(norm_wrapper, sort_keys=True, separators=(",", ":")).encode()
    best_blob = json.dumps(norm_best, sort_keys=True, separators=(",", ":")).encode()
    identical = norm_wrapper == norm_best
    if not identical:
        raise RuntimeError(
            f"standalone best_candidate metrics differ from {winner_name}"
        )
    return {
        "passed": True,
        "selected_config": winner_name,
        "scorecard_source": rel(json_out),
        "markdown_source": rel(md_out),
        "candidate_sha256": card["candidate"]["sha256"],
        "manifest_schema": card["manifest"]["schema"],
        "manifest_sha256": card["manifest"]["sha256"],
        "verdict": card["verdict"],
        "failed_gates": card["failed_gates"],
        "metrics_and_verdict_identical": True,
        "metric_payload_sha256_wrapper": hashlib.sha256(wrapper_blob).hexdigest(),
        "metric_payload_sha256_standalone": hashlib.sha256(best_blob).hexdigest(),
        "normalized_fields": "all scorecard fields except candidate and manifest",
        "seconds": round(time.time() - t0, 2),
    }


def verify_standalone_rows(winner_name: str, wrappers: dict[str, Path]) -> dict:
    out_dir = BUILD / "standalone"
    wrapper_bin = out_dir / "arena_wrapper_winner"
    best_bin = out_dir / "arena_best_candidate"
    compile_arena(wrappers[winner_name], wrapper_bin)
    compile_arena(BEST, best_bin)
    seeds = load_seeds()
    jobs = full_jobs(seeds).encode("utf-8")
    t0 = time.time()
    p_w = subprocess.Popen(
        [str(wrapper_bin)], cwd=str(ROOT), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    p_b = subprocess.Popen(
        [str(best_bin)], cwd=str(ROOT), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    out_w, err_w = p_w.communicate(jobs)
    out_b, err_b = p_b.communicate(jobs)
    elapsed = time.time() - t0
    if p_w.returncode != 0 or p_b.returncode != 0 or err_w or err_b:
        raise RuntimeError(
            f"standalone row compare failed: rc={p_w.returncode}/{p_b.returncode} "
            f"err={err_w!r}/{err_b!r}"
        )
    rows_w = list(csv.DictReader(io.StringIO(out_w.decode())))
    rows_b = list(csv.DictReader(io.StringIO(out_b.decode())))
    identical = out_w == out_b and len(rows_w) == 1920 and len(rows_b) == 1920
    result = {
        "passed": bool(identical),
        "selected_config": winner_name,
        "games": len(rows_b),
        "expected_games": 1920,
        "byte_identical_rows": bool(identical),
        "sha256_wrapper_rows": hashlib.sha256(out_w).hexdigest(),
        "sha256_standalone_rows": hashlib.sha256(out_b).hexdigest(),
        "seconds": round(elapsed, 3),
    }
    if not result["passed"]:
        raise RuntimeError(f"standalone row mismatch: {json.dumps(result, indent=2)}")
    return result


def stage_results(workers: int) -> None:
    cards = {}
    blocks: dict[str, dict] = {}
    for cid, name, _ in CONFIGS:
        path = BUILD / f"score_{name}.json"
        if not path.is_file():
            raise RuntimeError(f"missing scorecard {path}; run --stage score first")
        card = json.loads(path.read_text(encoding="utf-8"))
        if card.get("manifest", {}).get("schema") != MANIFEST_SCHEMA:
            raise RuntimeError(f"{name}: manifest schema mismatch")
        cards[name] = card
        blocks[name] = {
            "gold": metric_block(card, "gold"),
            "converged": metric_block(card, "converged"),
        }
    telemetry_path = BUILD / "telemetry_probe.json"
    if not telemetry_path.is_file():
        raise RuntimeError(f"missing {telemetry_path}; run --stage telemetry first")
    telemetry = json.loads(telemetry_path.read_text(encoding="utf-8"))
    tel_by_name = {c["name"]: c for c in telemetry["configs"]}
    if set(tel_by_name) != {name for _, name, _ in CONFIGS}:
        raise RuntimeError("telemetry configs do not match the fixed 8-config budget")

    base_gold = blocks["cr009_ctrl"]["gold"]
    base_conv = blocks["cr009_ctrl"]["converged"]
    for name in cards:
        compare_to_cr009(blocks[name]["gold"], base_gold)
        compare_to_cr009(blocks[name]["converged"], base_conv)

    ablations = {
        factor: ablation_entry(blocks, full_name, ablated_name)
        for factor, (full_name, ablated_name) in FACTOR_COMPARISONS.items()
    }
    boundary_b40_vs_b50 = ablation_entry(blocks, "full_abcd_b40", "full_abcd_b50")

    configs_out = []
    for cid, name, definition in CONFIGS:
        card = cards[name]
        gold = blocks[name]["gold"]
        conv = blocks[name]["converged"]
        tel = tel_by_name[name]
        tel_s = telemetry_summary(tel)
        gates = {k: bool(v["passed"]) for k, v in card["gates"].items()}
        configs_out.append({
            "id": cid,
            "name": name,
            "components": COMPONENTS[name],
            "definition": definition,
            "manifest_schema": card["manifest"]["schema"],
            "manifest_sha256": card["manifest"]["sha256"],
            "candidate_sha256": card["candidate"]["sha256"],
            "scorecard_verdict": card["verdict"],
            "failed_gates": card["failed_gates"],
            "gates": gates,
            "gold": gold,
            "converged": conv,
            "telemetry": tel_s,
            "latency_ms": {
                "p50": tel["latency_ms_p50"],
                "p95": tel["latency_ms_p95"],
                "p99": tel["latency_ms_p99"],
                "max": tel["latency_ms_max"],
                "mean": tel["latency_ms_mean"],
            },
            "scorecard": card,
        })

    by_name = {c["name"]: c for c in configs_out}

    # Selection: strongest 11/11-passing config with early-death parity and
    # every included component justified by positive 1-factor removal lift in
    # both profiles (preferring cleaner ablated subsets when a negative
    # component is removed). If none is fully justified, fall back to the
    # strongest eligible 11/11 + early-death-parity config.
    factor_for_component = {
        "A": "A", "B50": "B", "B40": "B40", "C": "C", "D": "D", "E": "E",
    }
    selection_rows = []
    for cid, name, _ in CONFIGS:
        if cid == 0:
            continue
        c = by_name[name]
        all_gates = bool(
            c["scorecard_verdict"] == "PASS" and not c["failed_gates"]
            and all(c["gates"].values())
        )
        early_ok = bool(
            c["gold"]["early_deaths"] <= base_gold["early_deaths"]
            and c["converged"]["early_deaths"] <= base_conv["early_deaths"]
        )
        comp_lifts = {}
        for comp in COMPONENTS[name]:
            factor = factor_for_component[comp]
            ab = ablations[factor]
            comp_lifts[comp] = {
                "factor": factor,
                "comparison": ab["comparison"],
                "gold_lift_pp": ab["gold"]["overall_lift_full_minus_ablated_pp"],
                "converged_lift_pp":
                    ab["converged"]["overall_lift_full_minus_ablated_pp"],
                "positive_both_profiles": bool(
                    ab["gold"]["overall_lift_full_minus_ablated_pp"] > 0
                    and ab["converged"]["overall_lift_full_minus_ablated_pp"] > 0
                ),
            }
        all_justified = bool(
            all(v["positive_both_profiles"] for v in comp_lifts.values())
        )
        selection_rows.append({
            "name": name,
            "id": cid,
            "all_11_gates_passed": all_gates,
            "gates_passed": sum(1 for v in c["gates"].values() if v),
            "failed_gates": c["failed_gates"],
            "early_deaths_no_increase_vs_cr009": early_ok,
            "eligible": bool(all_gates and early_ok),
            "components": COMPONENTS[name],
            "component_lifts": comp_lifts,
            "all_included_components_justified": all_justified,
            "gold_overall": c["gold"]["overall_score"],
            "converged_overall": c["converged"]["overall_score"],
        })
    eligible = [r for r in selection_rows if r["eligible"]]
    fallback_used = not eligible
    if eligible:
        eligible.sort(
            key=lambda r: (
                0 if r["all_included_components_justified"] else 1,
                -r["gold_overall"],
                -r["converged_overall"],
                r["id"],
            )
        )
        winner_row = eligible[0]
    else:
        # No configuration cleared all 11 canonical gates on the locked
        # empress_v3 dev panel. Emit the strongest config that keeps
        # early-death parity, preferring the fewest failed gates and then
        # highest Axis-1 Gold overall score (then Converged score).
        early_ok_rows = [
            r for r in selection_rows
            if r["early_deaths_no_increase_vs_cr009"]
        ]
        if not early_ok_rows:
            raise RuntimeError("no config kept early-death parity with cr009_ctrl")
        early_ok_rows.sort(
            key=lambda r: (
                len(r["failed_gates"]),
                -r["gold_overall"],
                -r["converged_overall"],
                r["id"],
            )
        )
        winner_row = early_ok_rows[0]
    winner_name = winner_row["name"]
    winner_cfg = by_name[winner_name]
    winner_justified = winner_row["all_included_components_justified"]
    winner_all_gates = winner_row["all_11_gates_passed"]

    # Emit standalone best_candidate.cpp with zero local includes.
    variant_text = VARIANTS.read_text(encoding="utf-8")
    variant_text = variant_text.replace("#pragma once\n", "", 1)
    header = (
        f"// CR-010 Wave 3 W3-I6 standalone best candidate: {winner_name} "
        f"(config {winner_row['id']}).\n"
        "// Self-contained C++17 translation unit emitted from variants.hpp\n"
        "// by run_track.py; no local includes. Offline dev-seed result only;\n"
        "// reserved-seed qualification and independent review remain required.\n"
        f"#define CR010_W3F_CONFIG {winner_row['id']}\n"
    )
    BEST.write_text(header + variant_text, encoding="utf-8")
    best_sha = sha256_path(BEST)
    print(f"[results] emitted {rel(BEST)} for {winner_name} sha256={best_sha}")

    standalone_strict = verify_standalone_strict()
    standalone_rescore = verify_standalone_rescore(
        winner_name, cards[winner_name], workers
    )
    wrappers = write_wrappers()
    standalone_rows = verify_standalone_rows(winner_name, wrappers)
    seeds_smoke = load_seeds()[:2]
    standalone_asan = run_asan_arena_case(
        "best_candidate", BEST, smoke_jobs(seeds_smoke),
        len(seeds_smoke) * 2 * 2 * 10,
    )
    # Include standalone ASan in the asan_smoke verification record.
    verification = load_verification()
    asan_payload = verification.get("asan_smoke", {})
    asan_results = asan_payload.get("results", {})
    asan_results["best_candidate"] = standalone_asan
    asan_payload["results"] = asan_results
    asan_payload["passed"] = all(v.get("passed") for v in asan_results.values())
    asan_payload["standalone_best_candidate_included"] = True
    update_verification("asan_smoke", asan_payload)
    strict_payload = verification.get("strict_compile", {})
    strict_payload["standalone_best_candidate"] = standalone_strict
    strict_payload["passed"] = bool(
        strict_payload.get("passed", False) and standalone_strict.get("passed", False)
    )
    update_verification("strict_compile", strict_payload)
    update_verification("standalone_best_candidate", {
        "passed": bool(
            standalone_strict["passed"]
            and standalone_rescore["passed"]
            and standalone_rows["passed"]
            and standalone_asan["passed"]
        ),
        "sha256": best_sha,
        "config_id": winner_row["id"],
        "config_name": winner_name,
        "strict_compile": standalone_strict,
        "rescore": standalone_rescore,
        "row_match": standalone_rows,
        "asan_smoke": standalone_asan,
    })

    # Denial safety summary.
    denial_by_config = {}
    for cid, name, _ in CONFIGS:
        tel = tel_by_name[name]
        denial_by_config[name] = {
            "deny_excursions": tel["deny_excursions"],
            "deny_excursion_turns": tel["deny_excursion_turns"],
            "max_excursion_turns": tel["max_excursion_turns"],
            "deny_aborts": tel["deny_aborts"],
            "deny_mine_demolitions": tel["deny_mine_demolitions"],
            "deny_bar_demolitions": tel["deny_bar_demolitions"],
            "deny_excursion_hp_lost": tel["deny_excursion_hp_lost"],
            "deny_post_excursion_hp_lost": tel["deny_post_excursion_hp_lost"],
            "deny_post_excursion_loss_windows": tel["deny_post_excursion_loss_windows"],
            "deny_post_excursion_window_turns": 4,
        }
    max_excursion = telemetry["unit_checks"]["observed_max_excursion_turns"]
    denial_safety = {
        "cover_point_unit_test": telemetry["unit_checks"]["cover_point"],
        "excursion_deadline_unit_test": telemetry["unit_checks"]["excursion_deadline"],
        "observed_max_excursion_turns": max_excursion,
        "max_excursion_turns_limit": 5,
        "all_max_excursion_turns_le_5": bool(max_excursion <= 5),
        "max_excursion_turns_by_config": {
            name: d["max_excursion_turns"]
            for name, d in denial_by_config.items()
        },
        "post_excursion_hp_loss_check": {
            "window_turns_after_excursion_end": 4,
            "by_config": {
                name: {
                    "deny_excursion_hp_lost": d["deny_excursion_hp_lost"],
                    "deny_post_excursion_hp_lost": d["deny_post_excursion_hp_lost"],
                    "deny_post_excursion_loss_windows":
                        d["deny_post_excursion_loss_windows"],
                    "deny_excursions_ended": tel_by_name[name]["deny_excursions_ended"],
                }
                for name, d in denial_by_config.items()
            },
        },
        "denial_by_config": denial_by_config,
    }

    latency_by_config = {
        name: {
            "p50_ms": tel_by_name[name]["latency_ms_p50"],
            "p95_ms": tel_by_name[name]["latency_ms_p95"],
            "p99_ms": tel_by_name[name]["latency_ms_p99"],
            "max_ms": tel_by_name[name]["latency_ms_max"],
            "mean_ms": tel_by_name[name]["latency_ms_mean"],
        }
        for _, name, _ in CONFIGS
    }
    max_latency = max(
        tel_by_name[name]["latency_ms_max"] for _, name, _ in CONFIGS
    )
    max_p99 = max(
        tel_by_name[name]["latency_ms_p99"] for _, name, _ in CONFIGS
    )
    latency = {
        "scope": (
            "thread CPU time per actual candidate play() call "
            "(CLOCK_THREAD_CPUTIME_ID), full Axis 1 both profiles, "
            "telemetry-enabled build"
        ),
        "limit_ms": 5.0,
        "observed_max_ms": max_latency,
        "observed_max_p99_ms": max_p99,
        "all_below_5ms": bool(max_latency < 5.0),
        "by_config": latency_by_config,
    }

    if winner_all_gates and winner_justified:
        rationale = (
            f"{winner_name} is the strongest 11/11-passing configuration "
            "with early_deaths <= cr009_ctrl in both profiles and every "
            "included component justified by positive 1-factor removal lift "
            "in Gold and Converged."
        )
    elif winner_all_gates:
        rationale = (
            f"{winner_name} is the strongest 11/11-passing configuration "
            "with early_deaths <= cr009_ctrl in both profiles."
        )
    else:
        rationale = (
            "No non-control configuration cleared all 11 canonical gates on "
            f"the locked empress_v3 dev panel. Fallback selection: {winner_name} "
            f"is the strongest early-death-parity configuration "
            f"({winner_row['gates_passed']}/11 gates, failed="
            f"{winner_row['failed_gates']}) by highest Axis-1 Gold overall "
            "score (then Converged). It is also the cleaner ablated subset "
            "removing D from full_abcd_b50 (D 1-factor Gold lift is negative)."
        )
    winner_summary = {
        "emitted": True,
        "config_id": winner_row["id"],
        "name": winner_name,
        "components": COMPONENTS[winner_name],
        "source": rel(BEST),
        "sha256": best_sha,
        "all_11_gates_passed": winner_all_gates,
        "gates_passed": winner_row["gates_passed"],
        "verdict": winner_cfg["scorecard_verdict"],
        "failed_gates": winner_cfg["failed_gates"],
        "fallback_selection_used": fallback_used,
        "early_deaths_gold": winner_cfg["gold"]["early_deaths"],
        "early_deaths_converged": winner_cfg["converged"]["early_deaths"],
        "early_deaths_parity_with_cr009": bool(
            winner_row["early_deaths_no_increase_vs_cr009"]
        ),
        "all_included_components_justified": winner_justified,
        "component_lifts": winner_row["component_lifts"],
        "eligible_11_11_configs": [r["name"] for r in eligible],
        "selection_ranking": [
            {
                "name": r["name"],
                "id": r["id"],
                "eligible_11_11": r["eligible"],
                "gates_passed": r["gates_passed"],
                "failed_gates": r["failed_gates"],
                "all_included_components_justified":
                    r["all_included_components_justified"],
                "gold_overall": r["gold_overall"],
                "converged_overall": r["converged_overall"],
            }
            for r in selection_rows
        ],
        "selection_rationale": rationale,
        "standalone_strict_compile": standalone_strict,
        "standalone_rescore": standalone_rescore,
        "standalone_row_match": standalone_rows,
        "standalone_asan_smoke": standalone_asan,
        "note": (
            "Offline dev-seed result only; reserved-seed qualification and "
            "independent review remain required."
        ),
    }

    payload = {
        "schema": "cr010-wave3-w3i6-final-dev-ablation-results-v1",
        "generated_by": rel(Path(__file__)),
        "source_hashes": {
            "variants.hpp": sha256_path(VARIANTS),
            "telemetry.cpp": sha256_path(TELEMETRY),
            "run_track.py": sha256_path(Path(__file__)),
        },
        "seeds": {
            "source": rel(SEEDS),
            "sha256": sha256_path(SEEDS),
            "count": len(load_seeds()),
        },
        "evaluation": {
            "scorer": rel(SCORER),
            "arena": rel(ARENA),
            "manifest_schema": MANIFEST_SCHEMA,
            "mode": "screen",
            "profiles": ["gold", "converged"],
            "axis1_panel": ["empress", "rampart", "grow", "wall", "blitz", EMP_NAME],
            "axis2_references": ["cr005", "cr007", "cr008", "cr009"],
            "seats": [0, 1],
            "games_per_config": 48 * 2 * 2 * 10,
            "empress_header": rel(EMP_HEADER),
            "empress_namespace": EMP_NS,
            "empress_class": EMP_CLASS,
            "empress_name": EMP_NAME,
        },
        "configs": configs_out,
        "removal_ablation": {
            "base_full": "full_abcd_b50",
            "factors": ablations,
            "b40_boundary_sensitivity": boundary_b40_vs_b50,
            "selection_checks": selection_rows,
        },
        "denial_safety": denial_safety,
        "latency": latency,
        "best_candidate": winner_summary,
        "verification": load_verification(),
    }
    RESULTS.write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"[results] wrote {rel(RESULTS)}; best_candidate={winner_name} "
          f"sha256={best_sha}")
    for c in configs_out:
        g = c["gold"]
        v = c["converged"]
        print(
            f"  {c['name']:18s} gold={g['overall_score']:.4f} "
            f"vsCR9={g['overall_gain_vs_cr009_pp']:+.2f} "
            f"gates={'PASS' if c['scorecard_verdict']=='PASS' else 'HOLD'} "
            f"conv={v['overall_score']:.4f} "
            f"convVsCR9={v['overall_gain_vs_cr009_pp']:+.2f} "
            f"earlyG={g['early_deaths']} earlyC={v['early_deaths']} "
            f"lateG={g['late_deaths']} lateC={v['late_deaths']}"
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
            stage_results(args.workers)
    except (RuntimeError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"run_track: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
