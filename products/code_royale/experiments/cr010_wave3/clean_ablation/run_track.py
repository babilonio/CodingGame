#!/usr/bin/env python3
"""CR-010 Wave 3 W3-I7 fast D-free final dev ablation runner.

Exactly seven fixed D-free configurations on frozen CR-009:
  0 cr009_ctrl   unchanged frozen CR-009 control
  1 ab50         A + B50
  2 ab50_e       A + B50 + E
  3 ab50_c       A + B50 + C(deny_fixed)
  4 ab50_ce      A + B50 + C(deny_fixed) + E
  5 ab40_c       A + B40 + C(deny_fixed)
  6 ab40_ce      A + B40 + C(deny_fixed) + E

Stages (default: all):
  strict     strict C++17 compile of all 7 config wrappers
             (and standalone best_candidate.cpp if emitted)
  ctrl-match exact 1,920-row dev-matrix match of cr009_ctrl vs frozen CR-009
  score      canonical manifest-v3 scorer --mode screen for the 7 configs
  latency    thread-CPU turn-latency probe over the full Axis 1 panel
  asan       ASan/UBSan smoke across all 7 configs
  results    aggregate compact results.json; if a config passes 11/11 gates,
             keeps early_deaths <= 2 Gold / <= 6 Converged, and has every
             optional component justified, emit standalone best_candidate.cpp,
             re-score it, verify byte-identical 1,920-row output and ASan.

Offline only: products/code_royale/experiments/cr009/dev.seeds is the only
seed file. No network or CodinGame API calls; no frozen file is modified.
All build outputs live under git-ignored build/cr010_wave3/clean_ablation/.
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
BUILD = ROOT / "build/cr010_wave3/clean_ablation"
CANDIDATES = BUILD / "candidates"
VARIANTS = HERE / "variants.hpp"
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
    (0, "cr009_ctrl", "unchanged frozen CR-009 control", []),
    (1, "ab50", "CR-009 + A(H3=3) + B50(startHp>=50); zero denial", ["A", "B50"]),
    (2, "ab50_e", "CR-009 + A + B50 + E(mine_revisit_gap2); zero denial", ["A", "B50", "E"]),
    (3, "ab50_c", "CR-009 + A + B50 + C(deny_fixed); W3-I6 minus_D", ["A", "B50", "C"]),
    (4, "ab50_ce", "CR-009 + A + B50 + C(deny_fixed) + E", ["A", "B50", "C", "E"]),
    (5, "ab40_c", "CR-009 + A + B40(startHp>40) + C(deny_fixed)", ["A", "B40", "C"]),
    (6, "ab40_ce", "CR-009 + A + B40 + C(deny_fixed) + E", ["A", "B40", "C", "E"]),
]
COMPONENTS = {name: comps for _, name, _, comps in CONFIGS}

# Exact D-free 1-factor comparisons required by W3-I7.
ABLATION_COMPARISONS = {
    "C_fixed": [("ab50_c", "ab50"), ("ab50_ce", "ab50_e")],
    "E": [("ab50_e", "ab50"), ("ab50_ce", "ab50_c"), ("ab40_ce", "ab40_c")],
    "B50_vs_B40": [("ab50_c", "ab40_c"), ("ab50_ce", "ab40_ce")],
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
    for cid, name, _, _ in CONFIGS:
        path = CANDIDATES / f"{name}.cpp"
        path.write_text(
            "// Generated offline wrapper for CR-010 Wave 3 W3-I7.\n"
            f"// variants.hpp sha256={variant_hash}\n"
            f"#define CR010_W3I7_CONFIG {cid}\n"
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
    for cid, name, _, _ in CONFIGS:
        obj = out / f"{name}.o"
        run(CXX + ["-c", rel(wrappers[name]), "-o", rel(obj)])
        commands.append(
            "g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -c "
            f"{rel(wrappers[name])} -o {rel(obj)}"
        )
        print(f"[strict] {name} (config {cid}) clean")
    payload = {
        "passed": True,
        "configs": [name for _, name, _, _ in CONFIGS],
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
    for cid, name, _, _ in CONFIGS:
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


LATENCY_SOURCE = r"""// Generated offline latency probe for CR-010 Wave 3 W3-I7.
// Uses the exact hardened simulation/panel code, Axis 1 both profiles.
#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#include "__VARIANTS__"

#include <algorithm>
#include <array>
#include <cmath>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#include "__SIM__"
#include "__PANEL__"
#include "__EMPRESS__"

namespace {

using royale::Game;
using royale::Order;

struct Agg {
    long long games=0, turns=0;
    long long early_deaths=0, late_deaths=0;
    long long warnings=0, faults=0, opp_warnings=0, opp_faults=0;
    std::vector<double> latency;
};

void observe_candidate(const Game &g, int seat,
                       std::vector<strategy::Site> &sites,
                       std::vector<strategy::Unit> &units) {
    sites.clear();
    units.clear();
    g.observe(
        seat,
        [&](const royale::Site &s) {
            strategy::Site o;
            o.x=s.x; o.y=s.y; o.id=s.id; o.r=s.r; o.gold=s.gold;
            o.cap=s.cap; o.kind=s.kind; o.side=s.side;
            o.value=s.a; o.sub=s.b;
            sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            strategy::Unit o;
            o.x=u.x; o.y=u.y; o.side=u.side; o.type=u.type; o.hp=u.hp;
            units.push_back(o);
        });
}

Order opponent_order(const Game &g, int seat, const std::string &opponent,
                     panel::Opponent &old_panel, ring::Opponent &ring_panel,
                     cr010_v3::EmpressV3 &ind_bot) {
    if (opponent=="wall" || opponent=="blitz")
        return old_panel.play(g,seat,opponent);
    if (opponent=="empress" || opponent=="rampart" || opponent=="grow")
        return ring_panel.play(g,seat,opponent);
    if (opponent=="empress_v3") {
        cr010_v3::View v;
        v.turn=g.turn+1;
        v.remaining=250-g.turn;
        v.gold=g.gold[seat];
        v.touched=g.touched(seat);
        v.seat=seat;
        g.observe(
            seat,
            [&](const royale::Site &s) {
                cr010_v3::Site o;
                o.id=s.id; o.x=s.x; o.y=s.y; o.r=s.r; o.gold=s.gold;
                o.cap=s.cap; o.kind=s.kind; o.side=s.side; o.a=s.a; o.b=s.b;
                v.sites.push_back(o);
            },
            [&](const royale::Unit &u) {
                cr010_v3::Unit o;
                o.x=u.x; o.y=u.y; o.side=u.side; o.type=u.type; o.hp=u.hp;
                v.units.push_back(o);
            });
        cr010_v3::Decision dec=ind_bot.play(v);
        return {dec.action,dec.train};
    }
    throw std::invalid_argument("unknown latency opponent: "+opponent);
}

royale::Profile select_profile(const std::string &profile) {
    if (profile=="gold") return royale::liveGold;
    if (profile=="converged") return royale::Profile{250,25,999};
    throw std::invalid_argument("unknown profile: "+profile);
}

double cpu_ms_now() {
    timespec ts{};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID,&ts);
    return double(ts.tv_sec)*1000.0+double(ts.tv_nsec)/1e6;
}

double percentile(const std::vector<double> &sorted, double q) {
    if (sorted.empty()) return 0.0;
    std::size_t idx=std::size_t(std::ceil(q*double(sorted.size())))-1;
    if (idx>=sorted.size()) idx=sorted.size()-1;
    return sorted[idx];
}

std::string json_escape(const std::string &s) {
    std::string out;
    for (char c:s) {
        if (c=='\\' || c=='"') out.push_back('\\');
        out.push_back(c);
    }
    return out;
}

}  // namespace

int main(int argc, char **argv) {
    if (argc<3) {
        std::cerr << "usage: latency_probe <seeds-file> <config-id>\n";
        return 2;
    }
    std::ifstream seed_stream(argv[1]);
    if (!seed_stream) {
        std::cerr << "cannot open seeds file\n";
        return 2;
    }
    std::vector<int> seeds;
    int seed=0;
    while (seed_stream>>seed) seeds.push_back(seed);
    const int cfgid=std::stoi(argv[2]);
    const auto cfg=strategy::config_for(cfgid);
    static const std::array<const char*,6> kPanel={
        "empress","rampart","grow","wall","blitz","empress_v3"};
    Agg agg;
    for (const char *profile:{"gold","converged"}) {
        const auto prof=select_profile(profile);
        for (const char *opponent:kPanel) {
            for (int sd:seeds) {
                for (int seat=0;seat<2;++seat) {
                    Game g(sd,prof);
                    strategy::Player bot(cfg);
                    panel::Opponent old_panel;
                    ring::Opponent ring_panel;
                    cr010_v3::EmpressV3 ind_bot;
                    while (!g.done()) {
                        std::vector<strategy::Site> csites;
                        std::vector<strategy::Unit> cunits;
                        observe_candidate(g,seat,csites,cunits);
                        const int gold=g.gold[seat];
                        const int touched=g.touched(seat);
                        const double t0=cpu_ms_now();
                        auto orders=bot.play(csites,cunits,gold,touched);
                        const double t1=cpu_ms_now();
                        agg.latency.push_back(t1-t0);
                        Order opp=opponent_order(g,1-seat,opponent,
                                                 old_panel,ring_panel,ind_bot);
                        std::array<Order,2> step_orders;
                        step_orders[seat]={orders.first,orders.second};
                        step_orders[1-seat]=opp;
                        g.step(step_orders);
                        const auto &own_e=g.events[seat];
                        const auto &foe_e=g.events[1-seat];
                        ++agg.turns;
                        agg.warnings+=int(own_e.warnings.size());
                        agg.opp_warnings+=int(foe_e.warnings.size());
                        if (g.fault[seat]) agg.faults=1;
                        if (g.fault[1-seat]) agg.opp_faults=1;
                    }
                    ++agg.games;
                    const int own_hp=g.score(seat);
                    if (own_hp==0) {
                        if (g.turn<=100) ++agg.early_deaths;
                        else ++agg.late_deaths;
                    }
                }
            }
        }
    }
    std::sort(agg.latency.begin(),agg.latency.end());
    double sum=0.0;
    for (double v:agg.latency) sum+=v;
    std::cout << std::fixed << std::setprecision(6);
    std::cout << "{\"config_id\": " << cfgid
              << ", \"name\": \"" << json_escape(strategy::config_name(cfgid)) << "\""
              << ", \"games\": " << agg.games
              << ", \"turns\": " << agg.turns
              << ", \"early_deaths\": " << agg.early_deaths
              << ", \"late_deaths\": " << agg.late_deaths
              << ", \"warnings\": " << agg.warnings
              << ", \"faults\": " << agg.faults
              << ", \"opp_warnings\": " << agg.opp_warnings
              << ", \"opp_faults\": " << agg.opp_faults
              << ", \"latency_ms_p50\": " << percentile(agg.latency,0.50)
              << ", \"latency_ms_p95\": " << percentile(agg.latency,0.95)
              << ", \"latency_ms_p99\": " << percentile(agg.latency,0.99)
              << ", \"latency_ms_max\": " << percentile(agg.latency,1.0)
              << ", \"latency_ms_mean\": "
              << (agg.latency.empty() ? 0.0 : sum/double(agg.latency.size()))
              << "}\n";
    return 0;
}
"""


def stage_latency() -> None:
    source = (
        LATENCY_SOURCE
        .replace("__VARIANTS__", os.path.relpath(VARIANTS, BUILD).replace(os.sep, "/"))
        .replace("__SIM__", os.path.relpath(
            ROOT / "products/code_royale/experiments/cr008/sim.hpp", BUILD
        ).replace(os.sep, "/"))
        .replace("__PANEL__", os.path.relpath(
            ROOT / "products/code_royale/experiments/cr009/panel.hpp", BUILD
        ).replace(os.sep, "/"))
        .replace("__EMPRESS__", os.path.relpath(EMP_HEADER, BUILD).replace(os.sep, "/"))
    )
    probe_src = BUILD / "latency_probe.cpp"
    probe_bin = BUILD / "strict" / "latency_probe"
    BUILD.mkdir(parents=True, exist_ok=True)
    probe_bin.parent.mkdir(parents=True, exist_ok=True)
    probe_src.write_text(source, encoding="utf-8")
    run(CXX + [rel(probe_src), "-o", rel(probe_bin)])
    print("[latency] latency_probe.cpp strict-compiled clean")
    seeds = load_seeds()
    expected_games = len(seeds) * 2 * 6 * 2
    t0 = time.time()

    def probe_one(cid: int, name: str) -> tuple[str, dict]:
        proc = run(
            [str(probe_bin), rel(SEEDS), str(cid)], capture=True, check=False
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"latency probe failed for {name} ({proc.returncode}): {proc.stderr}"
            )
        if proc.stderr:
            raise RuntimeError(f"latency probe stderr non-empty for {name}: {proc.stderr!r}")
        data = json.loads(proc.stdout)
        if data.get("config_id") != cid or data.get("name") != name:
            raise RuntimeError(f"latency probe identity mismatch for {name}")
        if data.get("games") != expected_games:
            raise RuntimeError(
                f"latency game count mismatch for {name}: "
                f"{data.get('games')} != {expected_games}"
            )
        if (data["warnings"] or data["faults"] or
                data["opp_warnings"] or data["opp_faults"]):
            raise RuntimeError(f"latency hygiene failure for {name}: {data}")
        return name, data

    entries_by_name: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=min(len(CONFIGS), os.cpu_count() or 4)) as pool:
        futures = [
            pool.submit(probe_one, cid, name) for cid, name, _, _ in CONFIGS
        ]
        for fut in futures:
            name, data = fut.result()
            entries_by_name[name] = data
            print(f"[latency] {name}: p99={data['latency_ms_p99']:.4f} ms "
                  f"max={data['latency_ms_max']:.4f} ms")
    entries = [entries_by_name[name] for _, name, _, _ in CONFIGS]
    max_latency = max(e["latency_ms_max"] for e in entries)
    max_p99 = max(e["latency_ms_p99"] for e in entries)
    payload = {
        "schema": "cr010-wave3-w3i7-latency-v1",
        "scope": "thread CPU time per actual candidate play() call "
                 "(CLOCK_THREAD_CPUTIME_ID), Axis 1 both profiles",
        "seeds_file": rel(SEEDS),
        "seeds_count": len(seeds),
        "games_per_config": expected_games,
        "limit_ms": 5.0,
        "observed_max_ms": max_latency,
        "observed_max_p99_ms": max_p99,
        "all_below_5ms": bool(max_latency < 5.0),
        "configs": entries,
    }
    (BUILD / "latency.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    update_verification("latency", {
        "passed": bool(max_latency < 5.0),
        "limit_ms": 5.0,
        "observed_max_ms": max_latency,
        "observed_max_p99_ms": max_p99,
        "games_per_config": expected_games,
        "configs": len(entries),
        "seconds": round(time.time() - t0, 2),
    })
    if max_latency >= 5.0:
        raise RuntimeError(f"turn latency {max_latency:.4f} ms exceeds 5 ms limit")
    print(f"[latency] {len(entries)} configs x {expected_games} games in "
          f"{time.time() - t0:.1f}s; max={max_latency:.4f} ms (limit 5 ms)")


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
    for cid, name, _, _ in CONFIGS:
        results[name] = run_asan_arena_case(name, wrappers[name], jobs, expected_rows)
        print(f"[asan] {name}: passed={results[name]['passed']} "
              f"rows={results[name]['rows']}")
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
        "baseline_wins": ov["baseline_wins"],
        "retained_baseline_wins": ov["retained_baseline_wins"],
        "direct_empress_score": emp["score"],
        "direct_empress_gain_vs_cr005_pp": emp["gain_pp"],
        "direct_empress_enemy_hp": emp["enemy_hp"],
        "direct_empress_enemy_hp_delta_vs_cr005": emp["enemy_hp_delta"],
        "direct_empress_late_k_ratio_vs_cr005": lp_emp.get("late_k_ratio"),
        "empress_v3_score": ev3.get("score"),
        "empress_v3_gain_vs_cr005_pp": ev3.get("gain_pp"),
        "empress_v3_enemy_hp": ev3.get("enemy_hp"),
        "empress_v3_enemy_hp_delta_vs_cr005": ev3.get("enemy_hp_delta"),
        "empress_proxies_score": prox["score"],
        "empress_proxies_gain_vs_cr005_pp": prox["gain_pp"],
        "empress_proxies_enemy_hp": prox["enemy_hp"],
        "empress_proxies_enemy_hp_delta_vs_cr005": prox["enemy_hp_delta"],
        "late_k_rate_vs_cr005": lp.get("late_k_rate_candidate"),
        "late_k_baseline_rate": lp.get("late_k_rate_baseline"),
        "late_k_ratio_vs_cr005": lp.get("late_k_ratio"),
        "production_vs_cr005": {
            name: entry.get("ratio") for name, entry in prod.items()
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
    block["empress_v3_score_delta_vs_cr009_pp"] = (
        (block["empress_v3_score"] - base["empress_v3_score"]) * 100.0
    )
    block["late_k_ratio_vs_cr009"] = (
        block["late_k_ratio_vs_cr005"] / base["late_k_ratio_vs_cr005"]
        if block["late_k_ratio_vs_cr005"] is not None
        and base["late_k_ratio_vs_cr005"] not in (None, 0)
        else None
    )


def compact_failed_gate(name: str, gate: dict) -> dict:
    d = gate.get("details", {})
    out: dict = {"requirement": d.get("requirement")}
    if name == "overall_gain":
        out["profiles"] = {
            p: rec for p, rec in d.get("profiles", {}).items()
            if not all(rec.get("checks", {}).values())
        }
    elif name == "direct_empress":
        out["checks"] = d.get("checks")
        out["gold"] = d.get("gold")
        out["converged"] = d.get("converged")
    elif name == "enemy_hp":
        probs = {}
        for p, rec in d.get("profiles", {}).items():
            if rec.get("violations"):
                probs[p] = {
                    "violations": rec["violations"],
                    "strict": {
                        k: v for k, v in rec.get("strict", {}).items()
                        if not v.get("ok")
                    },
                    "marginal": {
                        k: v for k, v in rec.get("marginal", {}).items()
                        if not v.get("ok")
                    },
                }
        out["profiles"] = probs
    elif name == "late_knights":
        probs = {}
        for p, rec in d.get("profiles", {}).items():
            if not rec.get("ok"):
                probs[p] = {
                    "scopes": {
                        k: v for k, v in rec.get("scopes", {}).items()
                        if not v.get("ok")
                    }
                }
        out["profiles"] = probs
    elif name == "win_retention":
        probs = {}
        for p, rec in d.get("profiles", {}).items():
            if not rec.get("ok"):
                probs[p] = {
                    "scopes": {
                        k: v for k, v in rec.get("scopes", {}).items()
                        if not v.get("ok")
                    }
                }
        out["profiles"] = probs
    elif name == "survival":
        out["profiles"] = {
            p: rec for p, rec in d.get("profiles", {}).items()
            if not all(rec.get("checks", {}).values())
        }
    elif name == "production":
        probs = {}
        for p, rec in d.get("profiles", {}).items():
            if not rec.get("ok"):
                probs[p] = {
                    "fields": {
                        k: v for k, v in rec.get("fields", {}).items()
                        if not v.get("ok")
                    }
                }
        out["profiles"] = probs
    elif name == "subgroups":
        probs = {}
        for p, rec in d.get("profiles", {}).items():
            if not rec.get("ok"):
                probs[p] = {
                    "scopes": {
                        k: v for k, v in rec.get("scopes", {}).items()
                        if not v.get("ok")
                    }
                }
        out["profiles"] = probs
    elif name == "axis2_h2h":
        out["profiles"] = {
            p: rec for p, rec in d.get("profiles", {}).items()
            if not all(rec.get("checks", {}).values())
        }
    elif name == "hygiene":
        probs = {}
        for source, fields in d.get("sources", {}).items():
            bad = {k: v for k, v in fields.items() if not v.get("ok")}
            if bad:
                probs[source] = bad
        out["sources"] = probs
    elif name == "matrix_integrity":
        out["checks"] = {
            k: v for k, v in d.get("checks", {}).items() if not v
        }
        out["missing_or_empty_groups"] = d.get("missing_or_empty_groups")
        out["nonpositive_reference_denominators"] = d.get(
            "nonpositive_reference_denominators"
        )
    return out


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
            "late_k_ratio_vs_cr009_full": full["late_k_ratio_vs_cr009"],
            "late_k_ratio_vs_cr009_ablated": base["late_k_ratio_vs_cr009"],
            "late_k_ratio_delta_full_minus_ablated": (
                full["late_k_ratio_vs_cr009"] - base["late_k_ratio_vs_cr009"]
                if full["late_k_ratio_vs_cr009"] is not None
                and base["late_k_ratio_vs_cr009"] is not None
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
    if card["verdict"] != "PASS" or card["failed_gates"]:
        raise RuntimeError(
            f"standalone best_candidate verdict is not PASS: {card['verdict']} "
            f"{card['failed_gates']}"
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
    out_dir.mkdir(parents=True, exist_ok=True)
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
    for cid, name, _, _ in CONFIGS:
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
    latency_path = BUILD / "latency.json"
    if not latency_path.is_file():
        raise RuntimeError(f"missing {latency_path}; run --stage latency first")
    latency_probe = json.loads(latency_path.read_text(encoding="utf-8"))
    lat_by_name = {c["name"]: c for c in latency_probe["configs"]}
    if set(lat_by_name) != {name for _, name, _, _ in CONFIGS}:
        raise RuntimeError("latency configs do not match the fixed 7-config budget")

    base_gold = blocks["cr009_ctrl"]["gold"]
    base_conv = blocks["cr009_ctrl"]["converged"]
    for name in cards:
        compare_to_cr009(blocks[name]["gold"], base_gold)
        compare_to_cr009(blocks[name]["converged"], base_conv)

    ablations: dict[str, list[dict]] = {}
    ablation_by_pair: dict[tuple[str, str], dict] = {}
    for factor, pairs in ABLATION_COMPARISONS.items():
        entries = []
        for full_name, ablated_name in pairs:
            entry = ablation_entry(blocks, full_name, ablated_name)
            entries.append(entry)
            ablation_by_pair[(full_name, ablated_name)] = entry
        ablations[factor] = entries

    configs_out = []
    for cid, name, definition, components in CONFIGS:
        card = cards[name]
        gold = blocks[name]["gold"]
        conv = blocks[name]["converged"]
        lat = lat_by_name[name]
        gates = {k: bool(v["passed"]) for k, v in card["gates"].items()}
        failed_details = {
            g: compact_failed_gate(g, card["gates"][g])
            for g in card["failed_gates"]
        }
        configs_out.append({
            "id": cid,
            "name": name,
            "components": components,
            "definition": definition,
            "manifest_schema": card["manifest"]["schema"],
            "manifest_sha256": card["manifest"]["sha256"],
            "candidate_sha256": card["candidate"]["sha256"],
            "scorecard_verdict": card["verdict"],
            "gates_passed": sum(1 for v in gates.values() if v),
            "failed_gates": card["failed_gates"],
            "gates": gates,
            "failed_gate_details": failed_details,
            "gold": gold,
            "converged": conv,
            "latency_ms": {
                "p50": lat["latency_ms_p50"],
                "p95": lat["latency_ms_p95"],
                "p99": lat["latency_ms_p99"],
                "max": lat["latency_ms_max"],
                "mean": lat["latency_ms_mean"],
            },
        })

    by_name = {c["name"]: c for c in configs_out}

    # Selection rule: all 11/11 gates, early_deaths <= 2 Gold and <= 6 Conv,
    # and every optional added component (C or E) justified by positive
    # 1-factor lift in both profiles. A and B50/B40 are the D-free base
    # mechanisms carried verbatim from W3-I6, not optional additions in this
    # bounded 7-config budget.
    c_evidence_pairs = list(ABLATION_COMPARISONS["C_fixed"])
    e_pairs_for_config = {
        "ab50_e": ("ab50_e", "ab50"),
        "ab50_ce": ("ab50_ce", "ab50_c"),
        "ab40_ce": ("ab40_ce", "ab40_c"),
    }
    selection_rows = []
    for cid, name, _, components in CONFIGS:
        if cid == 0:
            continue
        c = by_name[name]
        all_gates = bool(
            c["scorecard_verdict"] == "PASS"
            and not c["failed_gates"]
            and all(c["gates"].values())
        )
        early_ok = bool(
            c["gold"]["early_deaths"] <= 2
            and c["converged"]["early_deaths"] <= 6
        )
        optional = [comp for comp in components if comp in ("C", "E")]
        comp_lifts = {}
        for comp in optional:
            if comp == "C":
                if (name, "ab50") in ablation_by_pair:
                    pair = (name, "ab50")
                    entry = ablation_by_pair[pair]
                    comp_lifts[comp] = {
                        "comparison": entry["comparison"],
                        "gold_lift_pp": entry["gold"]["overall_lift_full_minus_ablated_pp"],
                        "converged_lift_pp":
                            entry["converged"]["overall_lift_full_minus_ablated_pp"],
                        "positive_both_profiles": entry["lift_positive_both_profiles"],
                    }
                elif (name, "ab50_e") in ablation_by_pair:
                    pair = (name, "ab50_e")
                    entry = ablation_by_pair[pair]
                    comp_lifts[comp] = {
                        "comparison": entry["comparison"],
                        "gold_lift_pp": entry["gold"]["overall_lift_full_minus_ablated_pp"],
                        "converged_lift_pp":
                            entry["converged"]["overall_lift_full_minus_ablated_pp"],
                        "positive_both_profiles": entry["lift_positive_both_profiles"],
                    }
                else:
                    # B40+C configs have no C-free B40 control in the fixed
                    # 7-config budget; use all available D-free C evidence.
                    ev = [
                        ablation_by_pair[p] for p in c_evidence_pairs
                    ]
                    all_pos = all(e["lift_positive_both_profiles"] for e in ev)
                    comp_lifts[comp] = {
                        "comparison": "available C comparisons: " + ", ".join(
                            e["comparison"] for e in ev
                        ),
                        "gold_lift_pp": [
                            e["gold"]["overall_lift_full_minus_ablated_pp"]
                            for e in ev
                        ],
                        "converged_lift_pp": [
                            e["converged"]["overall_lift_full_minus_ablated_pp"]
                            for e in ev
                        ],
                        "positive_both_profiles": bool(all_pos),
                        "not_isolated_in_budget": True,
                    }
            elif comp == "E":
                entry = ablation_by_pair[e_pairs_for_config[name]]
                comp_lifts[comp] = {
                    "comparison": entry["comparison"],
                    "gold_lift_pp": entry["gold"]["overall_lift_full_minus_ablated_pp"],
                    "converged_lift_pp":
                        entry["converged"]["overall_lift_full_minus_ablated_pp"],
                    "positive_both_profiles": entry["lift_positive_both_profiles"],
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
            "early_deaths_gold": c["gold"]["early_deaths"],
            "early_deaths_converged": c["converged"]["early_deaths"],
            "early_deaths_within_cap": early_ok,
            "eligible": bool(all_gates and early_ok and all_justified),
            "components": components,
            "optional_components": optional,
            "component_lifts": comp_lifts,
            "all_included_components_justified": all_justified,
            "gold_overall": c["gold"]["overall_score"],
            "converged_overall": c["converged"]["overall_score"],
            "direct_empress_gold": c["gold"]["direct_empress_score"],
            "selection_composite": (
                c["gold"]["overall_score"]
                + c["converged"]["overall_score"]
                + c["gold"]["direct_empress_score"]
            ),
        })

    eligible = [r for r in selection_rows if r["eligible"]]
    eligible.sort(
        key=lambda r: (
            -r["selection_composite"],
            -r["gold_overall"],
            -r["converged_overall"],
            -r["direct_empress_gold"],
            len(r["components"]),
            r["id"],
        )
    )
    verification = load_verification()
    if eligible:
        winner_row = eligible[0]
        winner_name = winner_row["name"]
        winner_cfg = by_name[winner_name]

        variant_text = VARIANTS.read_text(encoding="utf-8")
        variant_text = variant_text.replace("#pragma once\n", "", 1)
        header = (
            f"// CR-010 Wave 3 W3-I7 standalone best candidate: {winner_name} "
            f"(config {winner_row['id']}).\n"
            "// Self-contained C++17 translation unit emitted from variants.hpp\n"
            "// by run_track.py; no local includes, D-free. Offline dev-seed\n"
            "// result only; reserved-seed qualification and independent review\n"
            "// remain required.\n"
            f"#define CR010_W3I7_CONFIG {winner_row['id']}\n"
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
        rationale = (
            f"{winner_name} passes all 11/11 canonical gates, keeps "
            f"early_deaths <= 2 Gold ({winner_cfg['gold']['early_deaths']}) "
            f"and <= 6 Converged ({winner_cfg['converged']['early_deaths']}), "
            "and every optional included component has positive 1-factor lift "
            "in both profiles. It has the strongest selection composite "
            "(Gold overall + Converged overall + Direct Empress Gold) among "
            "eligible configs."
        )
        best_summary = {
            "emitted": True,
            "config_id": winner_row["id"],
            "name": winner_name,
            "components": COMPONENTS[winner_name],
            "source": rel(BEST),
            "sha256": best_sha,
            "all_11_gates_passed": True,
            "gates_passed": winner_row["gates_passed"],
            "verdict": winner_cfg["scorecard_verdict"],
            "failed_gates": winner_cfg["failed_gates"],
            "early_deaths_gold": winner_cfg["gold"]["early_deaths"],
            "early_deaths_converged": winner_cfg["converged"]["early_deaths"],
            "all_included_components_justified": True,
            "component_lifts": winner_row["component_lifts"],
            "selection_composite": winner_row["selection_composite"],
            "eligible_11_11_configs": [r["name"] for r in eligible],
            "selection_ranking": [
                {
                    "name": r["name"],
                    "id": r["id"],
                    "eligible": r["eligible"],
                    "gates_passed": r["gates_passed"],
                    "failed_gates": r["failed_gates"],
                    "all_11_gates_passed": r["all_11_gates_passed"],
                    "early_deaths_within_cap": r["early_deaths_within_cap"],
                    "all_included_components_justified":
                        r["all_included_components_justified"],
                    "gold_overall": r["gold_overall"],
                    "converged_overall": r["converged_overall"],
                    "direct_empress_gold": r["direct_empress_gold"],
                    "selection_composite": r["selection_composite"],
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
    else:
        if BEST.exists():
            BEST.unlink()
        passing = [r["name"] for r in selection_rows if r["all_11_gates_passed"]]
        early_ok_pass = [
            r["name"] for r in selection_rows
            if r["all_11_gates_passed"] and r["early_deaths_within_cap"]
        ]
        justified_pass = [
            r["name"] for r in selection_rows
            if r["all_11_gates_passed"]
            and r["early_deaths_within_cap"]
            and r["all_included_components_justified"]
        ]
        if not passing:
            reason = (
                "No non-control configuration passed all 11/11 canonical gates "
                "on the locked empress_v3 dev panel; best_candidate.cpp omitted."
            )
        elif not early_ok_pass:
            reason = (
                "Configurations passed 11/11 gates but none kept early_deaths "
                "<= 2 Gold and <= 6 Converged; best_candidate.cpp omitted."
            )
        else:
            reason = (
                "Configurations passed 11/11 gates with early-death caps, but "
                "none had every optional component (C/E) justified by positive "
                "1-factor lift in both profiles; best_candidate.cpp omitted."
            )
        best_summary = {
            "emitted": False,
            "reason": reason,
            "configs_passing_all_11_gates": passing,
            "configs_passing_11_gates_and_early_death_cap": early_ok_pass,
            "configs_passing_11_gates_early_cap_and_justified": justified_pass,
            "selection_ranking": [
                {
                    "name": r["name"],
                    "id": r["id"],
                    "eligible": r["eligible"],
                    "gates_passed": r["gates_passed"],
                    "failed_gates": r["failed_gates"],
                    "all_11_gates_passed": r["all_11_gates_passed"],
                    "early_deaths_within_cap": r["early_deaths_within_cap"],
                    "all_included_components_justified":
                        r["all_included_components_justified"],
                    "gold_overall": r["gold_overall"],
                    "converged_overall": r["converged_overall"],
                    "direct_empress_gold": r["direct_empress_gold"],
                    "selection_composite": r["selection_composite"],
                }
                for r in selection_rows
            ],
            "selection_rationale": reason,
        }
        print(f"[results] no best_candidate.cpp emitted: {reason}")

    latency_by_config = {
        name: {
            "p50_ms": lat_by_name[name]["latency_ms_p50"],
            "p95_ms": lat_by_name[name]["latency_ms_p95"],
            "p99_ms": lat_by_name[name]["latency_ms_p99"],
            "max_ms": lat_by_name[name]["latency_ms_max"],
            "mean_ms": lat_by_name[name]["latency_ms_mean"],
        }
        for _, name, _, _ in CONFIGS
    }
    max_latency = max(
        lat_by_name[name]["latency_ms_max"] for _, name, _, _ in CONFIGS
    )
    max_p99 = max(
        lat_by_name[name]["latency_ms_p99"] for _, name, _, _ in CONFIGS
    )
    payload = {
        "schema": "cr010-wave3-w3i7-d-free-ablation-results-v1",
        "generated_by": rel(Path(__file__)),
        "source_hashes": {
            "variants.hpp": sha256_path(VARIANTS),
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
            "D_included": False,
        },
        "configs": configs_out,
        "d_free_ablation": {
            "base_components": "A + B50/B40 carried verbatim from W3-I6",
            "C_fixed": ablations["C_fixed"],
            "E": ablations["E"],
            "B50_vs_B40": ablations["B50_vs_B40"],
            "selection_checks": selection_rows,
        },
        "latency": {
            "scope": latency_probe["scope"],
            "seeds_file": latency_probe["seeds_file"],
            "seeds_count": latency_probe["seeds_count"],
            "games_per_config": latency_probe["games_per_config"],
            "limit_ms": 5.0,
            "observed_max_ms": max_latency,
            "observed_max_p99_ms": max_p99,
            "all_below_5ms": bool(max_latency < 5.0),
            "by_config": latency_by_config,
        },
        "best_candidate": best_summary,
        "verification": load_verification(),
    }
    RESULTS.write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"[results] wrote {rel(RESULTS)}")
    for c in configs_out:
        g = c["gold"]
        v = c["converged"]
        print(
            f"  {c['name']:12s} gold={g['overall_score']:.4f} "
            f"vsCR9={g['overall_gain_vs_cr009_pp']:+.2f} "
            f"gates={c['scorecard_verdict']} "
            f"conv={v['overall_score']:.4f} "
            f"convVsCR9={v['overall_gain_vs_cr009_pp']:+.2f} "
            f"earlyG={g['early_deaths']} earlyC={v['early_deaths']} "
            f"lateG={g['late_deaths']} lateC={v['late_deaths']} "
            f"failed={c['failed_gates']}"
        )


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
            stage_latency()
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
