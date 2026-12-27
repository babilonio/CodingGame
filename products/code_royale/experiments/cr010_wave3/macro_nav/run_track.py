#!/usr/bin/env python3
"""CR-010 Wave 3 W3-I4 macro_nav offline runner (8 bounded configs).

Stages:
  strict     strict C++17 compile of all 8 generated candidates + telemetry.cpp
  ctrl-match exact 1,920-row cr009_ctrl match vs frozen cr009/candidate.cpp
  score      score all 8 configs with the canonical Wave 3 scorer in screen mode
             on cr009/dev.seeds with the locked empress_v3 proxy
  telemetry  compile/run the mechanism telemetry probe across all 8 configs
  asan       ASan/UBSan smoke across all 8 configs + telemetry probe
  results    write results.json and (only if eligible) best_candidate.cpp

All generated wrappers, binaries, scorecards, telemetry JSON and ASan artifacts
live under build/cr010_wave3/macro_nav/. No network or CodinGame API calls are
made. Only products/code_royale/experiments/cr009/dev.seeds is read.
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
BUILD = ROOT / "build/cr010_wave3/macro_nav"
VARIANTS = HERE / "variants.hpp"
TELEMETRY = HERE / "telemetry.cpp"
RESULTS = HERE / "results.json"
BEST = HERE / "best_candidate.cpp"
SEEDS = ROOT / "products/code_royale/experiments/cr009/dev.seeds"
CR009 = ROOT / "products/code_royale/experiments/cr009/candidate.cpp"
CR005 = ROOT / "products/code_royale/releases/42109365.cpp"
ARENA = ROOT / "products/code_royale/experiments/cr010_wave3/arena/two_axis_arena.cpp"
SCORER = ROOT / "products/code_royale/experiments/cr010_wave3/arena/score_candidate.py"
EMP_HEADER = ROOT / "products/code_royale/experiments/cr010_wave3/empress_v3/empress_v3.hpp"
EMP_NS = "cr010_v3"
EMP_CLASS = "EmpressV3"
EMP_NAME = "empress_v3"

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
CXX_ASAN = [
    "g++", "-std=c++17", "-O1", "-g", "-fsanitize=address,undefined",
    "-fno-sanitize-recover=all", "-fno-omit-frame-pointer",
    "-Wall", "-Wextra", "-Wpedantic", "-Werror",
]

CONFIGS = [
    ("cr009_ctrl", 0, "unchanged frozen CR-009 control"),
    ("safe_transit", 1, "hostile-fire/stall/low-progress circle steering override"),
    ("mine_revisit_all", 2, "revisit friendly interrupted mines (value<cap, gold>0)"),
    ("mine_revisit_gap2", 3, "revisit friendly mines only if cap-value>=2 and gold>=40"),
    ("giant_site_tower", 4, "Giant barracks site scored to nearest hostile tower"),
    ("nav_plus_mine", 5, "safe_transit + mine_revisit_all"),
    ("nav_plus_giant", 6, "safe_transit + giant_site_tower"),
    ("all_three", 7, "safe_transit + mine_revisit_all + giant_site_tower"),
]
CONFIG_BY_NAME = {c[0]: c for c in CONFIGS}
PANEL = ["empress", "rampart", "grow", "wall", "blitz", EMP_NAME]
REFS = ["cr005", "cr007", "cr008", "cr009"]
PROFILES = ["gold", "converged"]
SEATS = [0, 1]
CONTROL_NAME = "cr009_ctrl"


def rel(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def sha256_path(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(cmd, *, cwd=ROOT, input_text=None, capture=False, check=True):
    proc = subprocess.run(
        cmd, cwd=str(cwd), input=input_text, text=True,
        capture_output=capture, check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(map(str, cmd))}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def load_seeds() -> list[int]:
    tokens = SEEDS.read_text(encoding="utf-8").split()
    seeds = [int(tok) for tok in tokens]
    if not seeds or len(seeds) != len(set(seeds)):
        raise ValueError("dev.seeds must be nonempty and unique")
    return seeds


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
    BUILD.mkdir(parents=True, exist_ok=True)
    include = os.path.relpath(VARIANTS, BUILD).replace(os.sep, "/")
    vhash = sha256_path(VARIANTS)
    wrappers: dict[str, Path] = {}
    for name, cid, _ in CONFIGS:
        path = BUILD / f"candidate_{name}.cpp"
        path.write_text(
            "// Generated offline wrapper for CR-010 Wave 3 W3-I4 macro_nav.\n"
            f"// variants.hpp sha256: {vhash}\n"
            f"#define CR010_MN_CONFIG {cid}\n"
            f'#include "{include}"\n',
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


def stage_strict() -> dict:
    wrappers = write_wrappers()
    out = BUILD / "strict"
    out.mkdir(parents=True, exist_ok=True)
    commands = []
    for name, cid, _ in CONFIGS:
        binary = out / f"{name}.bin"
        run([*CXX, str(wrappers[name]), "-o", str(binary)])
        commands.append(
            f"g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "
            f"{rel(wrappers[name])} -o {rel(binary)}"
        )
        print(f"[strict] {name} (config {cid}) clean", flush=True)
    telem_bin = BUILD / "telemetry"
    run([*CXX, str(TELEMETRY), "-o", str(telem_bin)])
    commands.append(
        f"g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "
        f"{rel(TELEMETRY)} -o {rel(telem_bin)}"
    )
    print("[strict] telemetry.cpp clean", flush=True)
    result = {
        "passed": True,
        "warnings": 0,
        "configs": [name for name, _, _ in CONFIGS],
        "telemetry": True,
        "commands": commands,
    }
    update_verification("strict_compile", result)
    return result


def full_jobs(seeds: list[int]) -> str:
    jobs = []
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


def parse_arena_csv(text: str) -> tuple[list[str], list[dict]]:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValueError("empty arena CSV output")
    rows = []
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
    return list(reader.fieldnames), rows


def stage_ctrl_match(workers: int) -> dict:
    wrappers = write_wrappers()
    cache = BUILD / "ctrl_match.json"
    key = hashlib.sha256(
        "\n".join([
            sha256_path(wrappers[CONTROL_NAME]),
            sha256_path(CR009),
            sha256_path(ARENA),
            sha256_path(EMP_HEADER),
            sha256_path(SEEDS),
            " ".join(CXX),
        ]).encode()
    ).hexdigest()
    if cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("cache_key") == key and data.get("passed") is True:
                print("[ctrl-match] reuse cached exact match result", flush=True)
                saved = {k: v for k, v in data.items() if k != "cache_key"}
                update_verification("control_identity_vs_frozen_cr009", saved)
                return saved
        except (ValueError, OSError):
            pass
    ctrl_bin = BUILD / "strict" / "arena_ctrl_match"
    ref_bin = BUILD / "strict" / "arena_frozen_cr009"
    compile_arena(wrappers[CONTROL_NAME], ctrl_bin)
    compile_arena(CR009, ref_bin)
    seeds = load_seeds()
    jobs = full_jobs(seeds)
    expected = len(seeds) * 2 * 2 * 10
    print(f"[ctrl-match] running {expected} games on both binaries", flush=True)
    t0 = time.time()
    p_ctrl = subprocess.Popen(
        [str(ctrl_bin)], cwd=str(ROOT), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    p_ref = subprocess.Popen(
        [str(ref_bin)], cwd=str(ROOT), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    out_ctrl, err_ctrl = p_ctrl.communicate(jobs)
    out_ref, err_ref = p_ref.communicate(jobs)
    elapsed = time.time() - t0
    if p_ctrl.returncode != 0 or p_ref.returncode != 0:
        raise RuntimeError(
            f"ctrl-match runner failed: ctrl={p_ctrl.returncode} "
            f"ref={p_ref.returncode}\n{err_ctrl}\n{err_ref}"
        )
    if err_ctrl or err_ref:
        raise RuntimeError(
            f"ctrl-match stderr non-empty: {err_ctrl!r} {err_ref!r}"
        )
    header, ctrl_rows = parse_arena_csv(out_ctrl)
    _, ref_rows = parse_arena_csv(out_ref)
    identical = out_ctrl == out_ref
    bad = [
        r for r in ctrl_rows
        if r["cand_warnings"] or r["cand_faults"] or
        r["opp_warnings"] or r["opp_faults"]
    ]
    passed = bool(
        identical and len(ctrl_rows) == expected and
        len(ref_rows) == expected and not bad
    )
    detail = {
        "passed": passed,
        "rows": len(ctrl_rows),
        "expected_rows": expected,
        "games": len(ctrl_rows),
        "identical": bool(identical),
        "sha256_ctrl": hashlib.sha256(out_ctrl.encode()).hexdigest(),
        "sha256_frozen_cr009": hashlib.sha256(out_ref.encode()).hexdigest(),
        "cand_warnings": sum(r["cand_warnings"] for r in ctrl_rows),
        "cand_faults": sum(r["cand_faults"] for r in ctrl_rows),
        "opp_warnings": sum(r["opp_warnings"] for r in ctrl_rows),
        "opp_faults": sum(r["opp_faults"] for r in ctrl_rows),
        "seconds": round(elapsed, 3),
        "columns": header,
    }
    if not passed:
        lc = out_ctrl.splitlines()
        lr = out_ref.splitlines()
        for i, (a, b) in enumerate(zip(lc, lr)):
            if a != b:
                detail["first_diff_line"] = i
                detail["ctrl_line"] = a
                detail["frozen_line"] = b
                break
        cache.write_text(json.dumps({**detail, "cache_key": key}, indent=2) + "\n",
                         encoding="utf-8")
        raise RuntimeError(f"cr009_ctrl mismatch: {json.dumps(detail, indent=2)}")
    cache.write_text(json.dumps({**detail, "cache_key": key}, indent=2) + "\n",
                     encoding="utf-8")
    update_verification("control_identity_vs_frozen_cr009", detail)
    print(
        f"[ctrl-match] byte-identical across {len(ctrl_rows)} rows in "
        f"{elapsed:.1f}s",
        flush=True,
    )
    return detail


def stage_score(workers: int) -> dict:
    wrappers = write_wrappers()
    summary = {}
    for name, cid, _ in CONFIGS:
        out_json = BUILD / f"score_{name}.json"
        out_md = BUILD / f"score_{name}.md"
        cand_sha = sha256_path(wrappers[name])
        reused = False
        if out_json.is_file():
            try:
                card = json.loads(out_json.read_text(encoding="utf-8"))
                if (
                    card.get("mode") == "screen"
                    and card.get("candidate", {}).get("label") == name
                    and card.get("candidate", {}).get("sha256") == cand_sha
                    and card.get("seeds", {}).get("sha256") == sha256_path(SEEDS)
                    and card.get("baseline", {}).get("sha256") == sha256_path(CR005)
                    and EMP_NAME in card.get("panel", [])
                ):
                    reused = True
                    summary[name] = {
                        "scorecard": rel(out_json),
                        "markdown": rel(out_md),
                        "reused_cached": True,
                        "verdict": card.get("verdict"),
                        "failed_gates": card.get("failed_gates"),
                    }
            except (ValueError, OSError):
                reused = False
        if not reused:
            cmd = [
                sys.executable, str(SCORER),
                "--mode", "screen",
                "--candidate", rel(wrappers[name]),
                "--label", name,
                "--seeds", rel(SEEDS),
                "--out", rel(out_json),
                "--markdown", rel(out_md),
                "--workers", str(workers),
            ]
            print(f"[score] {name} ...", flush=True)
            t0 = time.time()
            run(cmd)
            card = json.loads(out_json.read_text(encoding="utf-8"))
            summary[name] = {
                "scorecard": rel(out_json),
                "markdown": rel(out_md),
                "reused_cached": False,
                "seconds": round(time.time() - t0, 2),
                "verdict": card.get("verdict"),
                "failed_gates": card.get("failed_gates"),
            }
            print(
                f"[score] {name}: {card.get('verdict')} "
                f"failed={','.join(card.get('failed_gates') or []) or '-'} "
                f"({summary[name]['seconds']}s)",
                flush=True,
            )
        else:
            print(f"[score] reuse {name}", flush=True)
    payload = {"passed": True, "mode": "screen", "configs": summary}
    update_verification("scorecards", payload)
    return payload


def telemetry_cache_key() -> str:
    return hashlib.sha256(
        "\n".join([
            sha256_path(VARIANTS),
            sha256_path(TELEMETRY),
            sha256_path(SEEDS),
            " ".join(CXX),
        ]).encode()
    ).hexdigest()


def stage_telemetry(workers: int) -> dict:
    binary = BUILD / "telemetry"
    run([*CXX, str(TELEMETRY), "-o", str(binary)])
    cache_meta = BUILD / "telemetry_cache.json"
    key = telemetry_cache_key()
    if cache_meta.is_file():
        try:
            meta = json.loads(cache_meta.read_text(encoding="utf-8"))
            if meta.get("cache_key") == key:
                entries = []
                for name, _, _ in CONFIGS:
                    p = BUILD / f"telemetry_{name}.json"
                    if not p.is_file():
                        raise ValueError("missing cached telemetry")
                    entries.append(json.loads(p.read_text(encoding="utf-8")))
                if len(entries) == 8:
                    combined = {
                        "schema": "cr010-wave3-macro-nav-telemetry-v1",
                        "seeds": len(load_seeds()),
                        "profiles": ["gold"],
                        "opponents": PANEL,
                        "configs": entries,
                    }
                    max_lat = max(
                        e["overall"]["latency_ms_max"] for e in entries
                    )
                    print("[telemetry] reuse cached probe rows", flush=True)
                    update_verification("telemetry_probe", {
                        "passed": True,
                        "reused_cache": True,
                        "games_per_config": entries[0]["overall"]["games"],
                        "max_latency_ms": max_lat,
                        "max_latency_under_5ms": max_lat < 5.0,
                        "profiles": ["gold"],
                        "opponents": PANEL,
                    })
                    return combined
        except (ValueError, OSError, KeyError):
            pass

    seeds = load_seeds()
    seeds_rel = rel(SEEDS)
    t0 = time.time()
    proc = subprocess.run(
        [str(binary), seeds_rel, "all"],
        cwd=str(ROOT), text=True, capture_output=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"telemetry failed: {proc.stderr}")
    if proc.stderr.strip():
        raise RuntimeError(f"telemetry stderr: {proc.stderr.strip()}")
    payload = json.loads(proc.stdout)
    configs = payload.get("configs", [])
    if len(configs) != 8:
        raise RuntimeError(f"telemetry expected 8 configs, got {len(configs)}")
    entries_by_name = {}
    for item in CONFIGS:
        name, cid, _ = item
        match = [c for c in configs if c.get("id") == cid and c.get("name") == name]
        if len(match) != 1:
            raise RuntimeError(f"telemetry config mismatch for {name}")
        entries_by_name[name] = match[0]
        (BUILD / f"telemetry_{name}.json").write_text(
            json.dumps(match[0], indent=2) + "\n", encoding="utf-8"
        )
    entries = [entries_by_name[name] for name, _, _ in CONFIGS]
    for entry in entries:
        ov = entry["overall"]
        if (ov["cand_warnings"] or ov["cand_faults"] or
                ov["opp_warnings"] or ov["opp_faults"]):
            raise RuntimeError(
                f"telemetry warnings/faults for {entry['name']}"
            )
        if ov["latency_ms_max"] >= 5.0:
            raise RuntimeError(
                f"telemetry latency max >=5ms for {entry['name']}: "
                f"{ov['latency_ms_max']}"
            )
    combined = {
        "schema": "cr010-wave3-macro-nav-telemetry-v1",
        "seeds": len(seeds),
        "profiles": payload.get("profiles", []),
        "opponents": payload.get("opponents", []),
        "configs": entries,
    }
    (BUILD / "telemetry_all.json").write_text(
        json.dumps(combined, indent=2) + "\n", encoding="utf-8"
    )
    cache_meta.write_text(
        json.dumps({"cache_key": key}, indent=2) + "\n", encoding="utf-8"
    )
    elapsed = time.time() - t0
    max_lat = max(e["overall"]["latency_ms_max"] for e in entries)
    print(
        f"[telemetry] 8 configs x {entries[0]['overall']['games']:.0f} games "
        f"in {elapsed:.1f}s; max latency {max_lat:.4f} ms",
        flush=True,
    )
    update_verification("telemetry_probe", {
        "passed": True,
        "reused_cache": False,
        "games_per_config": entries[0]["overall"]["games"],
        "seconds": round(elapsed, 3),
        "max_latency_ms": max_lat,
        "max_latency_under_5ms": max_lat < 5.0,
        "profiles": payload.get("profiles", []),
        "opponents": payload.get("opponents", []),
    })
    return combined


def smoke_jobs(seeds: list[int]) -> str:
    jobs = []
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


def stage_asan(workers: int) -> dict:
    wrappers = write_wrappers()
    asan_dir = BUILD / "asan"
    asan_dir.mkdir(parents=True, exist_ok=True)
    seeds = load_seeds()
    smoke_seeds = seeds[:2]
    jobs = smoke_jobs(smoke_seeds)
    expected_rows = len(smoke_seeds) * 2 * 2 * 10
    cache = BUILD / "asan_smoke.json"
    key = hashlib.sha256(
        "\n".join(
            [sha256_path(VARIANTS), sha256_path(TELEMETRY),
             sha256_path(ARENA), sha256_path(EMP_HEADER),
             sha256_path(SEEDS), " ".join(CXX_ASAN)]
            + [f"{n}:{sha256_path(wrappers[n])}" for n, _, _ in CONFIGS]
        ).encode()
    ).hexdigest()
    if cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("cache_key") == key and data.get("passed") is True:
                print("[asan] reuse cached ASan/UBSan smoke result", flush=True)
                saved = {k: v for k, v in data.items() if k != "cache_key"}
                update_verification("asan_ubsan_smoke", saved)
                return saved
        except (ValueError, OSError):
            pass

    def build_one(item):
        name, _, _ = item
        binary = asan_dir / f"arena_{name}"
        compile_arena(wrappers[name], binary, asan=True)
        return name, binary

    binaries = {}
    with ThreadPoolExecutor(max_workers=min(4, workers)) as pool:
        for name, binary in pool.map(build_one, CONFIGS):
            binaries[name] = binary

    per_config = {}
    for name, _, _ in CONFIGS:
        proc = subprocess.run(
            [str(binaries[name])], cwd=str(ROOT), input=jobs, text=True,
            capture_output=True, check=False,
        )
        ok = proc.returncode == 0 and proc.stderr == ""
        rows = []
        if ok:
            try:
                _, rows = parse_arena_csv(proc.stdout)
            except ValueError:
                ok = False
        if len(rows) != expected_rows:
            ok = False
        warnings = sum(r["cand_warnings"] for r in rows) if rows else None
        faults = sum(r["cand_faults"] for r in rows) if rows else None
        owarn = sum(r["opp_warnings"] for r in rows) if rows else None
        ofault = sum(r["opp_faults"] for r in rows) if rows else None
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
            entry["sanitizer_stderr_tail"] = proc.stderr[-2000:]
        per_config[name] = entry
        print(
            f"[asan] arena {name}: passed={ok} rows={len(rows)} "
            f"stderr_empty={proc.stderr == ''}",
            flush=True,
        )
        if not ok:
            raise RuntimeError(f"ASan arena smoke failed for {name}: {entry}")

    telem_bin = asan_dir / "telemetry"
    run([*CXX_ASAN, str(TELEMETRY), "-o", str(telem_bin)])
    smoke_seeds_path = asan_dir / "smoke.seeds"
    one_seed = seeds[:1]
    smoke_seeds_path.write_text(" ".join(map(str, one_seed)) + "\n", encoding="utf-8")

    telem = subprocess.run(
        [str(telem_bin), str(smoke_seeds_path), "all"],
        cwd=str(ROOT), text=True, capture_output=True, check=False,
    )
    telem_ok = telem.returncode == 0 and telem.stderr == ""
    telem_configs = 0
    telem_warnings = telem_faults = None
    if telem_ok:
        try:
            payload = json.loads(telem.stdout)
            telem_configs = len(payload.get("configs", []))
            telem_warnings = sum(
                int(c["overall"]["cand_warnings"] + c["overall"]["opp_warnings"])
                for c in payload["configs"]
            )
            telem_faults = sum(
                int(c["overall"]["cand_faults"] + c["overall"]["opp_faults"])
                for c in payload["configs"]
            )
            telem_ok = (
                telem_configs == 8 and telem_warnings == 0 and telem_faults == 0
            )
        except (ValueError, KeyError, IndexError):
            telem_ok = False
    telem_results = {
        "passed": bool(telem_ok),
        "returncode": telem.returncode,
        "configs": telem_configs,
        "sanitizer_stderr_empty": telem.stderr == "",
        "warnings": telem_warnings,
        "faults": telem_faults,
    }
    print(
        f"[asan] telemetry all 8 configs: passed={telem_ok} "
        f"stderr_empty={telem.stderr == ''}",
        flush=True,
    )
    if not telem_ok:
        raise RuntimeError(f"ASan telemetry smoke failed: {telem_results}")

    data = {
        "passed": True,
        "seeds_arena": smoke_seeds,
        "seeds_telemetry": one_seed,
        "games_per_config_arena": expected_rows,
        "games_per_config_telemetry": len(one_seed) * 2 * 6,
        "sanitizer_errors": 0,
        "warnings": 0,
        "faults": 0,
        "configs": per_config,
        "telemetry": telem_results,
    }
    cache.write_text(json.dumps({**data, "cache_key": key}, indent=2) + "\n",
                     encoding="utf-8")
    update_verification("asan_ubsan_smoke", data)
    print("[asan] all 8 configs + telemetry clean", flush=True)
    return data


def metric_block(card: dict, profile: str) -> dict:
    axis = card["axis1"][profile]
    ov = axis["overall"]
    de = axis["direct_empress"]
    ep = axis["empress_proxies"]
    ev3 = axis["by_opponent"][EMP_NAME]
    lt = axis["late_training"]["overall"]
    prod = ov.get("production", {})
    return {
        "overall_score": ov["score"],
        "baseline_cr005_score": ov["baseline_score"],
        "gain_vs_cr005_pp": ov["gain_pp"],
        "ci95_lower_pp": ov.get("ci95_lower_pp"),
        "ci95_upper_pp": ov.get("ci95_upper_pp"),
        "own_hp": ov["own_hp"],
        "own_hp_delta_vs_cr005": ov["own_hp_delta"],
        "enemy_hp": ov["enemy_hp"],
        "enemy_hp_delta_vs_cr005": ov["enemy_hp_delta"],
        "early_deaths": ov["early_deaths"],
        "baseline_early_deaths": ov["baseline_early_deaths"],
        "late_deaths": ov["late_deaths"],
        "baseline_late_deaths": ov["baseline_late_deaths"],
        "late_k_ratio_vs_cr005": lt.get("late_k_ratio"),
        "late_k_rate_candidate": lt.get("late_k_rate_candidate"),
        "late_k_rate_baseline": lt.get("late_k_rate_baseline"),
        "direct_empress": {
            "score": de["score"],
            "baseline_score": de["baseline_score"],
            "gain_vs_cr005_pp": de["gain_pp"],
            "enemy_hp_delta_vs_cr005": de["enemy_hp_delta"],
            "early_deaths": de["early_deaths"],
            "late_deaths": de["late_deaths"],
            "late_k_ratio_vs_cr005": de["late_training"]["late_k_ratio"],
        },
        "empress_v3": {
            "score": ev3["score"],
            "baseline_score": ev3["baseline_score"],
            "gain_vs_cr005_pp": ev3["gain_pp"],
            "enemy_hp_delta_vs_cr005": ev3["enemy_hp_delta"],
            "late_k_ratio_vs_cr005": ev3["late_training"]["late_k_ratio"],
        },
        "empress_proxies": {
            "score": ep["score"],
            "gain_vs_cr005_pp": ep["gain_pp"],
            "enemy_hp_delta_vs_cr005": ep["enemy_hp_delta"],
            "late_k_ratio_vs_cr005": ep["late_training"]["late_k_ratio"],
        },
        "worst_subgroup_gain_pp": axis["worst_subgroup_gain_pp"],
        "worst_subgroup_enemy_hp_delta": axis["worst_subgroup_enemy_hp_delta"],
        "win_retention": ov["win_retention"],
        "production_ratios": {
            k: v.get("ratio") for k, v in prod.items()
        },
    }


def incremental_vs_control(cand: dict, ctrl: dict) -> dict:
    out = {}
    for profile in PROFILES:
        c = cand[profile]
        b = ctrl[profile]
        c_rate = c["late_k_rate_candidate"]
        b_rate = b["late_k_rate_candidate"]
        out[profile] = {
            "gain_vs_cr009_pp": c["gain_vs_cr005_pp"] - b["gain_vs_cr005_pp"],
            "score_delta_vs_cr009_pp": 100.0 * (c["overall_score"] - b["overall_score"]),
            "enemy_hp_delta_vs_cr009": c["enemy_hp"] - b["enemy_hp"],
            "early_deaths_delta_vs_cr009": c["early_deaths"] - b["early_deaths"],
            "late_deaths_delta_vs_cr009": c["late_deaths"] - b["late_deaths"],
            "direct_empress_score_delta_vs_cr009_pp": 100.0 * (
                c["direct_empress"]["score"] - b["direct_empress"]["score"]
            ),
            "direct_empress_enemy_hp_delta_vs_cr009": (
                c["direct_empress"]["enemy_hp_delta_vs_cr005"] -
                b["direct_empress"]["enemy_hp_delta_vs_cr005"]
            ),
            "empress_v3_score_delta_vs_cr009_pp": 100.0 * (
                c["empress_v3"]["score"] - b["empress_v3"]["score"]
            ),
            "empress_v3_enemy_hp_delta_vs_cr009": (
                c["empress_v3"]["enemy_hp_delta_vs_cr005"] -
                b["empress_v3"]["enemy_hp_delta_vs_cr005"]
            ),
            "late_k_retention_vs_cr009_overall": (
                c_rate / b_rate if c_rate is not None and b_rate else None
            ),
        }
    return out


def advance_checks(card: dict, gold: dict, conv: dict, inc: dict) -> tuple[dict, bool]:
    checks = {
        "canonical_all_11_gates_passed": (
            card.get("verdict") == "PASS" and not card.get("failed_gates")
        ),
        "gold_incremental_gain_ge_1_5pp": bool(
            inc["gold"]["gain_vs_cr009_pp"] >= 1.5
        ),
        "converged_incremental_gain_nonnegative": bool(
            inc["converged"]["gain_vs_cr009_pp"] >= 0.0
        ),
        "early_deaths_le_cr009_both_profiles": bool(
            inc["gold"]["early_deaths_delta_vs_cr009"] <= 0
            and inc["converged"]["early_deaths_delta_vs_cr009"] <= 0
        ),
        "late_deaths_le_cr009_both_profiles": bool(
            inc["gold"]["late_deaths_delta_vs_cr009"] <= 0
            and inc["converged"]["late_deaths_delta_vs_cr009"] <= 0
        ),
    }
    return checks, all(checks.values())


def build_standalone_best(name: str) -> None:
    entry = CONFIG_BY_NAME[name]
    cid = entry[1]
    body = VARIANTS.read_text(encoding="utf-8")
    if body.startswith("#pragma once\n"):
        body = body[len("#pragma once\n"):]
    banner = (
        "// CR-010 Wave 3 W3-I4 macro_nav selected candidate (exploratory).\n"
        f"// Selected config: {name} (id {cid})\n"
        "// Standalone C++17 source generated from variants.hpp by run_track.py.\n"
        f"#define CR010_MN_CONFIG {cid}\n"
    )
    BEST.write_text(banner + body, encoding="utf-8")


def stage_results(workers: int = 4) -> dict:
    cards = {}
    for name, _, _ in CONFIGS:
        path = BUILD / f"score_{name}.json"
        if not path.is_file():
            raise RuntimeError(f"missing scorecard {path}; run score stage first")
        cards[name] = json.loads(path.read_text(encoding="utf-8"))
    tel_path = BUILD / "telemetry_all.json"
    if not tel_path.is_file():
        raise RuntimeError(f"missing telemetry {tel_path}; run telemetry stage first")
    telemetry = json.loads(tel_path.read_text(encoding="utf-8"))
    tel_by_name = {c["name"]: c for c in telemetry["configs"]}

    blocks = {}
    for name, _, _ in CONFIGS:
        blocks[name] = {
            profile: metric_block(cards[name], profile)
            for profile in PROFILES
        }
    ctrl_blocks = blocks[CONTROL_NAME]

    configs_out = []
    eligible = []
    for name, cid, desc in CONFIGS:
        card = cards[name]
        inc = incremental_vs_control(blocks[name], ctrl_blocks)
        checks, advance = advance_checks(
            card, blocks[name]["gold"], blocks[name]["converged"], inc
        )
        if name == CONTROL_NAME:
            advance = False
        if advance:
            eligible.append(name)
        tel = tel_by_name[name]
        configs_out.append({
            "id": cid,
            "name": name,
            "description": desc,
            "flags": {
                "safe_transit": cid in (1, 5, 6, 7),
                "mine_revisit": (
                    1 if cid in (2, 5, 7) else 2 if cid == 3 else 0
                ),
                "giant_site_tower": cid in (4, 6, 7),
            },
            "is_cr009_control": name == CONTROL_NAME,
            "verdict": card.get("verdict"),
            "failed_gates": card.get("failed_gates", []),
            "gates": {g: gate.get("passed") for g, gate in card.get("gates", {}).items()},
            "gold": blocks[name]["gold"],
            "converged": blocks[name]["converged"],
            "incremental_vs_cr009": inc,
            "telemetry": {
                "overall": tel["overall"],
                "by_profile": tel["by_profile"],
            },
            "latency_ms": {
                "p50": tel["overall"]["latency_ms_p50"],
                "p95": tel["overall"]["latency_ms_p95"],
                "p99": tel["overall"]["latency_ms_p99"],
                "max": tel["overall"]["latency_ms_max"],
                "mean": tel["overall"]["latency_ms_mean"],
            },
            "advance_checks": checks,
            "advance": advance,
        })

    best_name = None
    best_written = False
    if eligible:
        best_name = max(
            eligible,
            key=lambda n: (
                blocks[n]["gold"]["gain_vs_cr005_pp"]
                - ctrl_blocks["gold"]["gain_vs_cr005_pp"],
                blocks[n]["converged"]["gain_vs_cr005_pp"]
                - ctrl_blocks["converged"]["gain_vs_cr005_pp"],
            ),
        )
        build_standalone_best(best_name)
        best_written = True
        best_bin = BUILD / "best_candidate"
        run([*CXX, str(BEST), "-o", str(best_bin)])
        print(
            f"[results] wrote {rel(BEST)} ({best_name}) and compiled standalone",
            flush=True,
        )
    elif BEST.exists():
        BEST.unlink()

    verification = load_verification()
    verification["best_candidate"] = {
        "written": best_written,
        "config": best_name,
    }
    payload = {
        "schema": "cr010-wave3-w3i4-macro-nav-results-v1",
        "track": "CR-010 Wave 3 W3-I4 macro navigation",
        "offline": True,
        "dev_only": True,
        "generated_by": rel(Path(__file__)),
        "variants_source": rel(VARIANTS),
        "variants_sha256": sha256_path(VARIANTS),
        "telemetry_source": rel(TELEMETRY),
        "seeds": {
            "source": rel(SEEDS),
            "sha256": sha256_path(SEEDS),
            "count": len(load_seeds()),
        },
        "parent": {
            "label": "cr009",
            "source": rel(CR009),
            "sha256": sha256_path(CR009),
        },
        "baseline": {
            "label": "cr005",
            "source": rel(CR005),
            "sha256": sha256_path(CR005),
        },
        "empress": {
            "header": rel(EMP_HEADER),
            "namespace": EMP_NS,
            "class": EMP_CLASS,
            "name": EMP_NAME,
        },
        "panel": PANEL,
        "axis2_references": REFS,
        "profiles": PROFILES,
        "seats": SEATS,
        "config_count": len(CONFIGS),
        "config_order": [name for name, _, _ in CONFIGS],
        "configurations": configs_out,
        "advance_summary": {
            "advance_criterion": (
                "all 11 canonical gates PASS on dev AND early/late deaths "
                "<= cr009_ctrl in both profiles AND Gold incremental gain "
                "vs cr009_ctrl >= +1.5 pp AND Converged incremental gain "
                "vs cr009_ctrl >= 0.0 pp"
            ),
            "eligible_configs": eligible,
            "any_advanced": bool(eligible),
            "best_config": best_name,
            "best_candidate_written": best_written,
            "note": (
                "Exploratory dev-seed evaluation only; no reserved seeds were "
                "read or generated and no release recommendation is claimed."
            ),
        },
        "verification": verification,
    }
    RESULTS.write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        f"[results] wrote {rel(RESULTS)}; "
        f"best_candidate_written={best_written} best={best_name}",
        flush=True,
    )
    for cfg in configs_out:
        g = cfg["gold"]
        c = cfg["converged"]
        inc = cfg["incremental_vs_cr009"]
        print(
            f"  {cfg['name']:17s} gold={g['overall_score']:.4f} "
            f"gainCR5={g['gain_vs_cr005_pp']:+.2f} "
            f"vsCR9={inc['gold']['gain_vs_cr009_pp']:+.2f} "
            f"conv={c['overall_score']:.4f} "
            f"convGainCR5={c['gain_vs_cr005_pp']:+.2f} "
            f"E/L gold={g['early_deaths']}/{g['late_deaths']} "
            f"conv={c['early_deaths']}/{c['late_deaths']} "
            f"failed={','.join(cfg['failed_gates']) or '-'} "
            f"advance={cfg['advance']}"
        )
    return payload


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage",
        choices=("all", "strict", "ctrl-match", "score", "telemetry", "asan", "results"),
        default="all",
    )
    parser.add_argument("--workers", type=int, default=min(12, os.cpu_count() or 4))
    args = parser.parse_args(argv)
    BUILD.mkdir(parents=True, exist_ok=True)
    try:
        if args.stage in ("all", "strict"):
            stage_strict()
        if args.stage in ("all", "ctrl-match"):
            stage_ctrl_match(args.workers)
        if args.stage in ("all", "score"):
            stage_score(args.workers)
        if args.stage in ("all", "telemetry"):
            stage_telemetry(args.workers)
        if args.stage in ("all", "asan"):
            stage_asan(args.workers)
        if args.stage in ("all", "results"):
            stage_results(args.workers)
    except (RuntimeError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"run_track: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
