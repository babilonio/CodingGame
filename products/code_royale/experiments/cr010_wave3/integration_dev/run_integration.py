#!/usr/bin/env python3
"""CR-010 Wave 3 integration & removal-ablation runner (offline, dev seeds only).

Stages (default: all):
  strict     strict C++17 compile of all 8 fixed config wrappers
  ctrl-match full dev-matrix exactness check: cr009_ctrl vs frozen CR-009
  score      canonical scorer --mode screen for the 8 fixed configs only
             (default locked empress_v3, exact arithmetic, cr009/dev.seeds)
  latency    per-turn play() latency probe over dev.seeds (gold profile),
             max must stay < 5 ms; also records deny excursion telemetry
  asan       ASan/UBSan smoke across all 8 configs
  results    aggregate scorecards/latency/verification into results.json
             and conditionally emit best_candidate.cpp

HARD BUDGET: exactly the 8 configurations listed in CONFIGS are evaluated.
No extra tuning loop and no reserved/holdout seed access is performed.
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
BUILD = ROOT / "build/cr010_wave3/integration_dev"
CANDIDATES = BUILD / "candidates"
VARIANTS = HERE / "variants.hpp"
RESULTS = HERE / "results.json"
BEST = HERE / "best_candidate.cpp"
ARENA = ROOT / "products/code_royale/experiments/cr010_wave3/arena/two_axis_arena.cpp"
SCORER = ROOT / "products/code_royale/experiments/cr010_wave3/arena/score_candidate.py"
SEEDS = ROOT / "products/code_royale/experiments/cr009/dev.seeds"
CR009 = ROOT / "products/code_royale/experiments/cr009/candidate.cpp"
SIM_HEADER = ROOT / "products/code_royale/experiments/cr008/sim.hpp"
EMP_HEADER = ROOT / "products/code_royale/experiments/cr010_wave3/empress_v3/empress_v3.hpp"

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
CXX_ASAN = [
    "g++", "-std=c++17", "-O1", "-g", "-fsanitize=address,undefined",
    "-fno-sanitize-recover=all", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
]

CONFIGS = [
    ("cr009_ctrl", 0, "exact frozen CR-009 control"),
    ("tgeom_c1", 1, "Component B(c1): tower_geom gated count>=1 && !danger"),
    ("tgeom_c2", 2, "Component B(c2): tower_geom gated count>=2 && !danger"),
    ("h3_plus_deny", 3, "Component A (H3) + Component C (deny); removes B"),
    ("h3_plus_tgeom_c1", 4, "Component A + Component B(c1); removes C"),
    ("h3_plus_tgeom_c2", 5, "Component A + Component B(c2); removes C"),
    ("full_a_b1_c", 6, "Component A + B(c1) + C (full 3-way)"),
    ("full_a_b2_c", 7, "Component A + B(c2) + C (full 3-way)"),
]
PANEL = ["empress", "rampart", "grow", "wall", "blitz", "empress_v3"]
REFS = ["cr005", "cr007", "cr008", "cr009"]
PROFILES = ["gold", "converged"]
SEATS = [0, 1]
GATE_ORDER = [
    "overall_gain", "direct_empress", "enemy_hp", "late_knights",
    "win_retention", "survival", "production", "subgroups", "axis2_h2h",
    "hygiene", "matrix_integrity",
]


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
            "// Generated offline wrapper for CR-010 Wave 3 integration ablation.\n"
            f"#define CR010_W3I_CONFIG {cid}\n"
            f'#include "{rel_include}"\n',
            encoding="utf-8",
        )
        wrappers[name] = path
    return wrappers


def load_seeds() -> list[int]:
    return [int(t) for t in SEEDS.read_text(encoding="utf-8").split()]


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
        str(ARENA),
        "-o",
        str(binary),
    ]
    run(cmd)


def stage_strict() -> None:
    wrappers = write_wrappers()
    out = BUILD / "strict"
    out.mkdir(parents=True, exist_ok=True)
    commands = []
    for name, cid, _ in CONFIGS:
        binary = out / name
        cmd = CXX + [str(wrappers[name]), "-o", str(binary)]
        run(cmd)
        commands.append(
            "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "
            f"{rel(wrappers[name])} -o {rel(binary)}"
        )
        print(f"[strict] {name} (config {cid}) clean")
    # Strict compile the arena itself too.
    arena_bin = out / "arena_strict"
    cmd = CXX + [str(ARENA), "-o", str(arena_bin)]
    run(cmd)
    commands.append(
        "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "
        f"{rel(ARENA)} -o {rel(arena_bin)}"
    )
    print("[strict] two_axis_arena.cpp clean")
    update_verification(
        "strict_compile",
        {"passed": True, "configs": [n for n, _, _ in CONFIGS], "commands": commands},
    )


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
        # Defaults already use locked empress_v3 and exact arithmetic.
        cmd = [
            sys.executable, str(SCORER), "--mode", "screen",
            "--candidate", str(wrappers[name]), "--label", name,
            "--seeds", str(SEEDS), "--workers", str(workers),
            "--out", str(json_out), "--markdown", str(md_out),
        ]
        print(f"[score] {name} ...", flush=True)
        t0 = time.time()
        run(cmd)
        card = json.loads(json_out.read_text(encoding="utf-8"))
        summary.append(
            {
                "name": name, "config": cid, "seconds": round(time.time() - t0, 2),
                "verdict": card["verdict"], "failed_gates": card["failed_gates"],
            }
        )
        print(
            f"[score] {name}: {card['verdict']} failed={card['failed_gates']} "
            f"({summary[-1]['seconds']}s)",
            flush=True,
        )
    update_verification("scorecards", {"passed": True, "runs": summary})


def latency_probe_source() -> str:
    return r'''// Generated offline latency + deny telemetry probe (dev.seeds, gold).
#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#include "variants.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

#include "__SIM__"
#include "__EMP__"

#define strategy ref009
#include "__CR009__"
#undef strategy

namespace {

using strategy::Player;
using strategy::Site;
using strategy::Unit;

void observe_candidate(const royale::Game &g, int seat,
                       std::vector<Site> &sites, std::vector<Unit> &units) {
    sites.clear();
    units.clear();
    g.observe(
        seat,
        [&](const royale::Site &s) {
            Site o;
            o.x = s.x;
            o.y = s.y;
            o.id = s.id;
            o.r = s.r;
            o.gold = s.gold;
            o.cap = s.cap;
            o.kind = s.kind;
            o.side = s.side;
            o.value = s.a;
            o.sub = s.b;
            sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            Unit o;
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            units.push_back(o);
        });
}

void observe_ref(const royale::Game &g, int seat,
                 std::vector<ref009::Site> &sites,
                 std::vector<ref009::Unit> &units) {
    sites.clear();
    units.clear();
    g.observe(
        seat,
        [&](const royale::Site &s) {
            ref009::Site o;
            o.x = s.x;
            o.y = s.y;
            o.id = s.id;
            o.r = s.r;
            o.gold = s.gold;
            o.cap = s.cap;
            o.kind = s.kind;
            o.side = s.side;
            o.value = s.a;
            o.sub = s.b;
            sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            ref009::Unit o;
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            units.push_back(o);
        });
}

royale::Order empress_play(cr010_v3::EmpressV3 &bot, const royale::Game &g,
                           int seat) {
    cr010_v3::View v;
    v.turn = g.turn + 1;
    v.remaining = 250 - g.turn;
    v.gold = g.gold[seat];
    v.touched = g.touched(seat);
    v.seat = seat;
    g.observe(
        seat,
        [&](const royale::Site &s) {
            cr010_v3::Site o;
            o.id = s.id;
            o.x = s.x;
            o.y = s.y;
            o.r = s.r;
            o.gold = s.gold;
            o.cap = s.cap;
            o.kind = s.kind;
            o.side = s.side;
            o.a = s.a;
            o.b = s.b;
            v.sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            cr010_v3::Unit o;
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            v.units.push_back(o);
        });
    cr010_v3::Decision dec = bot.play(v);
    return {dec.action, dec.train};
}

royale::Order ref_play(ref009::Player &bot, const royale::Game &g, int seat) {
    std::vector<ref009::Site> sites;
    std::vector<ref009::Unit> units;
    observe_ref(g, seat, sites, units);
    auto orders = bot.play(sites, units, g.gold[seat], g.touched(seat));
    return {orders.first, orders.second};
}

double percentile(const std::vector<double> &sorted, double q) {
    if (sorted.empty()) return 0.0;
    std::size_t idx = std::size_t(std::ceil(q * double(sorted.size()))) - 1;
    if (idx >= sorted.size()) idx = sorted.size() - 1;
    return sorted[idx];
}

}  // namespace

int main(int argc, char **argv) {
    const std::string seeds_path =
        argc > 1 ? argv[1] : "products/code_royale/experiments/cr009/dev.seeds";
    std::ifstream fin(seeds_path);
    if (!fin) {
        std::cerr << "latency_probe: cannot open seeds file: " << seeds_path << '\n';
        return 2;
    }
    std::vector<int> seeds;
    int seed = 0;
    while (fin >> seed) seeds.push_back(seed);
    if (seeds.empty()) {
        std::cerr << "latency_probe: empty seeds file\n";
        return 2;
    }
    long long turns = 0;
    int early_deaths = 0, late_deaths = 0;
    int warnings = 0, faults = 0, opp_warnings = 0, opp_faults = 0;
    std::vector<double> latency;
    int games = 0;
#if CR010_W3I_DENY
    long long deny_excursions = 0, deny_excursion_turns = 0;
    long long deny_mine_demolitions = 0, deny_bar_demolitions = 0;
    long long deny_excursion_hp_lost = 0, deny_aborts = 0;
#endif
    for (int seat = 0; seat < 2; ++seat) {
        for (int sd : seeds) {
            for (int oi = 0; oi < 2; ++oi) {
                royale::Game g(sd, royale::liveGold);
                Player bot;
                cr010_v3::EmpressV3 emp;
                ref009::Player ref;
                while (!g.done()) {
                    std::vector<Site> sites;
                    std::vector<Unit> units;
                    observe_candidate(g, seat, sites, units);
                    const auto t0 = std::chrono::steady_clock::now();
                    auto orders = bot.play(sites, units, g.gold[seat],
                                           g.touched(seat));
                    const auto t1 = std::chrono::steady_clock::now();
                    latency.push_back(
                        std::chrono::duration<double, std::milli>(t1 - t0).count());
                    royale::Order opp =
                        oi == 0 ? empress_play(emp, g, 1 - seat)
                                : ref_play(ref, g, 1 - seat);
                    std::array<royale::Order, 2> step_orders;
                    step_orders[seat] = {orders.first, orders.second};
                    step_orders[1 - seat] = opp;
                    g.step(step_orders);
                    warnings += int(g.events[seat].warnings.size());
                    opp_warnings += int(g.events[1 - seat].warnings.size());
                    if (g.fault[seat]) faults = 1;
                    if (g.fault[1 - seat]) opp_faults = 1;
                    ++turns;
                }
                if (g.score(seat) <= 0) {
                    if (g.turn <= 100) ++early_deaths;
                    else ++late_deaths;
                }
#if CR010_W3I_DENY
                deny_excursions += bot.telExcursions;
                deny_excursion_turns += bot.telExcursionTurns;
                deny_mine_demolitions += bot.telMineDemolitions;
                deny_bar_demolitions += bot.telBarDemolitions;
                deny_excursion_hp_lost += bot.telExcursionHpLost;
                deny_aborts += bot.telAborts;
#endif
                ++games;
            }
        }
    }
    std::sort(latency.begin(), latency.end());
    double lat_sum = 0.0;
    for (double v : latency) lat_sum += v;
    const double lat_mean = latency.empty() ? 0.0 : lat_sum / double(latency.size());
    std::cout << std::fixed << std::setprecision(6);
    std::cout << "{\n";
    std::cout << "  \"config\": " << int(CR010_W3I_CONFIG) << ",\n";
    std::cout << "  \"profile\": \"gold\",\n";
    std::cout << "  \"seeds_count\": " << seeds.size() << ",\n";
    std::cout << "  \"games\": " << games << ",\n";
    std::cout << "  \"turns\": " << turns << ",\n";
    std::cout << "  \"early_deaths\": " << early_deaths << ",\n";
    std::cout << "  \"late_deaths\": " << late_deaths << ",\n";
    std::cout << "  \"latency_ms_p50\": " << percentile(latency, 0.50) << ",\n";
    std::cout << "  \"latency_ms_p95\": " << percentile(latency, 0.95) << ",\n";
    std::cout << "  \"latency_ms_p99\": " << percentile(latency, 0.99) << ",\n";
    std::cout << "  \"latency_ms_max\": " << percentile(latency, 1.0) << ",\n";
    std::cout << "  \"latency_ms_mean\": " << lat_mean << ",\n";
    std::cout << "  \"warnings\": " << warnings << ",\n";
    std::cout << "  \"faults\": " << faults << ",\n";
    std::cout << "  \"opp_warnings\": " << opp_warnings << ",\n";
    std::cout << "  \"opp_faults\": " << opp_faults;
#if CR010_W3I_DENY
    std::cout << ",\n  \"deny_excursions\": " << deny_excursions;
    std::cout << ",\n  \"deny_excursion_turns\": " << deny_excursion_turns;
    std::cout << ",\n  \"deny_mine_demolitions\": " << deny_mine_demolitions;
    std::cout << ",\n  \"deny_bar_demolitions\": " << deny_bar_demolitions;
    std::cout << ",\n  \"deny_excursion_hp_lost\": " << deny_excursion_hp_lost;
    std::cout << ",\n  \"deny_aborts\": " << deny_aborts;
#endif
    std::cout << "\n}\n";
    return 0;
}
'''


def ensure_latency_binary(name: str, cid: int) -> Path:
    src_dir = BUILD / "latency"
    src_dir.mkdir(parents=True, exist_ok=True)
    source = latency_probe_source()
    source = (
        source.replace("__SIM__", str(SIM_HEADER))
        .replace("__EMP__", str(EMP_HEADER))
        .replace("__CR009__", str(CR009))
    )
    src = src_dir / f"latency_{name}.cpp"
    src.write_text(source, encoding="utf-8")
    binary = src_dir / f"latency_{name}"
    cmd = CXX + [
        f"-DCR010_W3I_CONFIG={cid}", "-I", str(HERE),
        str(src), "-o", str(binary),
    ]
    run(cmd)
    return binary


def stage_latency(workers: int) -> None:
    out = BUILD / "latency_results.json"
    binaries = {}
    for name, cid, _ in CONFIGS:
        binaries[name] = ensure_latency_binary(name, cid)

    def run_one(item):
        name, cid, _ = item
        proc = run([str(binaries[name]), str(SEEDS)], capture=True)
        payload = json.loads(proc.stdout)
        return name, payload

    with ThreadPoolExecutor(max_workers=min(workers, len(CONFIGS))) as pool:
        rows = list(pool.map(run_one, CONFIGS))
    results = {name: payload for name, payload in rows}
    max_latency = max(r["latency_ms_max"] for r in results.values())
    all_clean = all(
        r["warnings"] == 0 and r["faults"] == 0
        and r["opp_warnings"] == 0 and r["opp_faults"] == 0
        for r in results.values()
    )
    passed = bool(max_latency < 5.0 and all_clean)
    payload = {
        "passed": passed,
        "max_latency_ms": max_latency,
        "ground_truth": "gold profile, 48 dev seeds x 2 seats x 2 opponents (empress_v3, cr009)",
        "configs": [results[name] for name, _, _ in CONFIGS],
    }
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    update_verification("latency_probe", {"passed": passed, "max_latency_ms": max_latency})
    print(f"[latency] max={max_latency:.4f} ms passed={passed}")
    if not passed:
        raise RuntimeError(f"latency/cleanliness probe failed: max={max_latency}")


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
        print(
            f"[asan] {name}: passed={ok} rows={len(rows)} "
            f"stderr_empty={proc.stderr == ''}",
            flush=True,
        )
        if not ok:
            raise RuntimeError(f"ASan smoke failed for {name}: {entry}")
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
    emp_v3 = s["by_opponent"]["empress_v3"]
    prox = s["empress_proxies"]
    lp = s["late_training"]["overall"]
    prod = ov["production"]
    a2 = card["axis2"][profile]["head_to_head"]
    return {
        "overall_score": ov["score"],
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
        "direct_empress_enemy_hp_delta_vs_cr005": emp["enemy_hp_delta"],
        "empress_v3_score": emp_v3["score"],
        "empress_v3_gain_vs_cr005_pp": emp_v3["gain_pp"],
        "empress_proxies_score": prox["score"],
        "empress_proxies_gain_vs_cr005_pp": prox["gain_pp"],
        "enemy_proxies_hp_delta_vs_cr005": prox["enemy_hp_delta"],
        "late_k_ratio_vs_cr005": lp.get("late_k_ratio"),
        "late_requests_ratio_vs_cr005": lp.get("late_requests_ratio"),
        "production_vs_cr005": {
            name: entry.get("ratio") for name, entry in prod.items()
        },
        "production_means": {
            name: entry.get("candidate_mean") for name, entry in prod.items()
        },
        "worst_subgroup_gain_pp": s["worst_subgroup_gain_pp"],
        "worst_subgroup_enemy_hp_delta": s["worst_subgroup_enemy_hp_delta"],
        "axis2_h2h": {
            "cr005_candidate_score": a2["cr005"]["candidate_score"],
            "cr007_candidate_score": a2["cr007"]["candidate_score"],
            "cr007_baseline_score": a2["cr007"]["baseline_score"],
        },
    }


def compare_to_cr009(block: dict, base: dict) -> None:
    def ratio(a, b):
        if a is None or b is None or b == 0:
            return None
        return a / b

    block["overall_gain_vs_cr009_pp"] = (
        (block["overall_score"] - base["overall_score"]) * 100.0
    )
    block["early_deaths_delta_vs_cr009"] = (
        block["early_deaths"] - base["early_deaths"]
    )
    block["late_deaths_delta_vs_cr009"] = block["late_deaths"] - base["late_deaths"]
    block["enemy_hp_delta_vs_cr009"] = block["enemy_hp"] - base["enemy_hp"]
    block["direct_empress_score_delta_vs_cr009_pp"] = (
        block["direct_empress_score"] - base["direct_empress_score"]
    ) * 100.0
    block["empress_v3_score_delta_vs_cr009_pp"] = (
        block["empress_v3_score"] - base["empress_v3_score"]
    ) * 100.0
    block["late_k_ratio_vs_cr009"] = ratio(
        block["late_k_ratio_vs_cr005"], base["late_k_ratio_vs_cr005"]
    )
    block["production_vs_cr009"] = {
        k: ratio(block["production_means"].get(k), base["production_means"].get(k))
        for k in ("mined_gold", "completed_batches", "knight_purchases", "knight_contacts")
    }


def score_diff(a: dict, b: dict, profile: str) -> float:
    return (a[profile]["overall_score"] - b[profile]["overall_score"]) * 100.0


def stage_results() -> None:
    scorecards_dir = BUILD / "scorecards"
    cards = {}
    for name, _, _ in CONFIGS:
        path = scorecards_dir / f"score_{name}.json"
        if not path.is_file():
            raise RuntimeError(f"missing scorecard {path}; run --stage score first")
        cards[name] = json.loads(path.read_text(encoding="utf-8"))
    latency_path = BUILD / "latency_results.json"
    if not latency_path.is_file():
        raise RuntimeError(f"missing {latency_path}; run --stage latency first")
    latency = json.loads(latency_path.read_text(encoding="utf-8"))
    latency_by_name = {
        CONFIGS[c["config"]][0]: c for c in latency["configs"]
    }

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
        else:
            for block in (gold, conv):
                block["overall_gain_vs_cr009_pp"] = 0.0
                block["early_deaths_delta_vs_cr009"] = 0
                block["late_deaths_delta_vs_cr009"] = 0
                block["enemy_hp_delta_vs_cr009"] = 0.0
                block["direct_empress_score_delta_vs_cr009_pp"] = 0.0
                block["empress_v3_score_delta_vs_cr009_pp"] = 0.0
                block["late_k_ratio_vs_cr009"] = 1.0
                block["production_vs_cr009"] = {
                    k: 1.0 for k in block["production_means"]
                }
        gate_map = {g: card["gates"][g]["passed"] for g in GATE_ORDER}
        passed_gates = sum(1 for v in gate_map.values() if v)
        configs_out.append(
            {
                "id": cid,
                "name": name,
                "mechanism": mechanism,
                "flags": {
                    "A_h3": cid in (3, 4, 5, 6, 7),
                    "B_tower_geom": {0: 0, 1: 1, 2: 2, 3: 0, 4: 1, 5: 2, 6: 1, 7: 2}[cid],
                    "C_deny": cid in (3, 6, 7),
                },
                "verdict": card["verdict"],
                "failed_gates": card["failed_gates"],
                "gates": gate_map,
                "gates_passed": passed_gates,
                "gates_total": len(GATE_ORDER),
                "gold": gold,
                "converged": conv,
                "latency": {
                    "p50_ms": latency_by_name[name]["latency_ms_p50"],
                    "p95_ms": latency_by_name[name]["latency_ms_p95"],
                    "p99_ms": latency_by_name[name]["latency_ms_p99"],
                    "max_ms": latency_by_name[name]["latency_ms_max"],
                    "mean_ms": latency_by_name[name]["latency_ms_mean"],
                    "warnings": latency_by_name[name]["warnings"],
                    "faults": latency_by_name[name]["faults"],
                    "opp_warnings": latency_by_name[name]["opp_warnings"],
                    "opp_faults": latency_by_name[name]["opp_faults"],
                    **(
                        {
                            "deny_excursions": latency_by_name[name]["deny_excursions"],
                            "deny_excursion_turns": latency_by_name[name]["deny_excursion_turns"],
                            "deny_mine_demolitions": latency_by_name[name]["deny_mine_demolitions"],
                            "deny_bar_demolitions": latency_by_name[name]["deny_bar_demolitions"],
                            "deny_excursion_hp_lost": latency_by_name[name]["deny_excursion_hp_lost"],
                            "deny_aborts": latency_by_name[name]["deny_aborts"],
                        }
                        if "deny_excursions" in latency_by_name[name]
                        else {}
                    ),
                },
            }
        )

    by_name = {c["name"]: c for c in configs_out}

    def lift(plus: str, minus: str) -> dict:
        p, m = by_name[plus], by_name[minus]
        return {
            "comparison": f"{plus} - {minus}",
            "gold_pp": score_diff(p, m, "gold"),
            "converged_pp": score_diff(p, m, "converged"),
        }

    ablation = {
        "note": (
            "Removal-ablation lifts in Axis 1 overall paired score (pp vs CR-005). "
            "Positive means the added component improves the config that retains the others. "
            "The fixed 8-config budget has no (B+C)-only config, so Component A removal is "
            "measured from both A+B configs vs their solo-B counterparts; A+B+C removal of B "
            "and C are pure."
        ),
        "solo_B1_vs_ctrl": lift("tgeom_c1", "cr009_ctrl"),
        "solo_B2_vs_ctrl": lift("tgeom_c2", "cr009_ctrl"),
        "A_with_B1": lift("h3_plus_tgeom_c1", "tgeom_c1"),
        "A_with_B2": lift("h3_plus_tgeom_c2", "tgeom_c2"),
        "B1_with_A": lift("h3_plus_tgeom_c1", "h3_plus_deny"),
        "B2_with_A": lift("h3_plus_tgeom_c2", "h3_plus_deny"),
        "C_with_A_B1": lift("full_a_b1_c", "h3_plus_tgeom_c1"),
        "C_with_A_B2": lift("full_a_b2_c", "h3_plus_tgeom_c2"),
        "B1_in_full": lift("full_a_b1_c", "h3_plus_deny"),
        "B2_in_full": lift("full_a_b2_c", "h3_plus_deny"),
        "A_C_pair_no_B": lift("h3_plus_deny", "cr009_ctrl"),
    }

    # Eligibility for best_candidate.cpp:
    # must pass ALL 11 canonical gates and every retained component must show
    # positive contribution in the available removal ablation (gold and conv).
    def positive(rec: dict) -> bool:
        return rec["gold_pp"] > 0.0 and rec["converged_pp"] > 0.0

    eligible = []
    for cfg in configs_out:
        name = cfg["name"]
        cid = cfg["id"]
        if cid == 0:
            continue
        if cfg["gates_passed"] != len(GATE_ORDER):
            continue
        flags = cfg["flags"]
        checks = []
        if flags["A_h3"]:
            if flags["B_tower_geom"] == 1:
                checks.append(positive(ablation["A_with_B1"]))
            elif flags["B_tower_geom"] == 2:
                checks.append(positive(ablation["A_with_B2"]))
            else:
                # A+C without B: no pure C-only/A-only removal config; use A+B vs B
                checks.append(positive(ablation["A_with_B1"]) and positive(ablation["A_with_B2"]))
        if flags["B_tower_geom"] == 1:
            if flags["A_h3"] and flags["C_deny"]:
                checks.append(positive(ablation["B1_in_full"]))
            elif flags["A_h3"]:
                checks.append(positive(ablation["B1_with_A"]))
            elif not flags["C_deny"]:
                checks.append(positive(ablation["solo_B1_vs_ctrl"]))
        if flags["B_tower_geom"] == 2:
            if flags["A_h3"] and flags["C_deny"]:
                checks.append(positive(ablation["B2_in_full"]))
            elif flags["A_h3"]:
                checks.append(positive(ablation["B2_with_A"]))
            elif not flags["C_deny"]:
                checks.append(positive(ablation["solo_B2_vs_ctrl"]))
        if flags["C_deny"]:
            if flags["B_tower_geom"] == 1:
                checks.append(positive(ablation["C_with_A_B1"]))
            elif flags["B_tower_geom"] == 2:
                checks.append(positive(ablation["C_with_A_B2"]))
            else:
                checks.append(positive(ablation["A_C_pair_no_B"]))  # insufficient without B; conservative
        if checks and all(checks):
            eligible.append(cfg)

    eligible.sort(key=lambda c: (-c["gold"]["overall_score"], c["id"]))
    winner = eligible[0] if eligible else None
    best_written = False
    if winner is not None:
        best_written = True
        BEST.write_text(
            f"// CR-010 Wave 3 integration candidate: {winner['name']} (config {winner['id']}).\n"
            "// Generated from variants.hpp by run_integration.py. Offline dev-seed\n"
            "// result only; reserved-seed qualification and independent review remain required.\n"
            f"#define CR010_W3I_CONFIG {winner['id']}\n"
            '#include "variants.hpp"\n',
            encoding="utf-8",
        )
        run(CXX + [str(BEST), "-o", str(BUILD / "best_candidate")])
        print(f"[results] emitted {rel(BEST)} for {winner['name']}")
    elif BEST.exists():
        # Do not leave a stale emitted candidate when no config qualifies.
        BEST.unlink()

    verification = load_verification()
    payload = {
        "schema": "cr010-wave3-integration-ablation-results-v1",
        "generated_by": rel(Path(__file__)),
        "status": "QUALIFIED_DEV_ONLY" if winner is not None else "EXPLORATORY_HOLD",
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
            "empress_name": "empress_v3",
            "note": "score_candidate.py invoked with defaults (locked empress_v3, exact arithmetic) and cr009/dev.seeds only",
        },
        "removal_ablation": ablation,
        "configs": configs_out,
        "qualification_summary": {
            "all_11_gates_passed_configs": [
                c["name"] for c in configs_out
                if c["gates_passed"] == len(GATE_ORDER)
            ],
            "positive_removal_ablation_passed_configs": [c["name"] for c in eligible],
            "winner": winner["name"] if winner else None,
            "best_candidate_written": best_written,
            "status": payload_status(winner),
        },
        "verification": verification,
    }
    RESULTS.write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"[results] wrote {rel(RESULTS)} status={payload['status']} "
          f"winner={winner['name'] if winner else None}")
    for c in configs_out:
        g, v = c["gold"], c["converged"]
        print(
            f"  {c['name']:18s} gates={c['gates_passed']}/{c['gates_total']} "
            f"gold={g['overall_score']:.4f} gainCR5={g['gain_vs_cr005_pp']:+.2f} "
            f"vsCR9={g['overall_gain_vs_cr009_pp']:+.2f} "
            f"early/late={g['early_deaths']}/{g['late_deaths']} "
            f"convGainCR5={v['gain_vs_cr005_pp']:+.2f} "
            f"vsCR9={v['overall_gain_vs_cr009_pp']:+.2f} "
            f"early/late={v['early_deaths']}/{v['late_deaths']}"
        )


def payload_status(winner):
    return "QUALIFIED_DEV_ONLY" if winner is not None else "EXPLORATORY_HOLD"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage",
        choices=("all", "strict", "ctrl-match", "score", "latency", "asan", "results"),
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
        if args.stage in ("all", "latency"):
            stage_latency(args.workers)
        if args.stage in ("all", "asan"):
            stage_asan()
        if args.stage in ("all", "results"):
            stage_results()
    except (RuntimeError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"run_integration: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
