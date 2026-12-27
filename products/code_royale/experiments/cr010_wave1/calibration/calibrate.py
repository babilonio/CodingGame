#!/usr/bin/env python3
"""CR-010 retrospective calibration and anti-overfit scorecard.

This is a read-only, offline harness. It evaluates a ``(simulator, opponent
panel)`` pair against:

* Recorded live Gold screen replays (optional ``--runs-dir``): physics
  fidelity and open-loop replay-mirror correlations.
* Known live-screen controls on development seeds: CR-005, CR-006 (held),
  CR-007 (live FAIL), CR-008 (live FAIL), and CR-009 (held).
* Historical ladder monotonicity through standalone stdio subprocess bots:
  42109365 > 42109100 > 42047344 > bot.cpp on a compact active seed subset.

The output is a sanitized aggregate JSON scorecard (plus Markdown). No raw
frames, command streams, private paths, game IDs or seeds are written to the
scorecard.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
PRODUCT = HERE.parents[2]
ROOT = HERE.parents[4]
BUILD = ROOT / "build/cr010_wave1/calibration"

DEFAULT_SIM = EXPERIMENTS / "cr008/sim.hpp"
DEFAULT_PANEL = EXPERIMENTS / "cr009/panel.hpp"
DEFAULT_SEEDS = EXPERIMENTS / "cr009" / "dev.seeds"
DEFAULT_OPPONENTS = ["empress", "rampart", "grow", "wall", "blitz"]
EMPRESS_PROXY_NAMES = {"empress", "rampart", "wall", "fortress"}

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]

LADDER_COLUMNS = [
    "seed", "seat", "opponent", "policy", "profile", "turns", "own_hp", "enemy_hp",
    "score", "early", "late", "late_k", "late_requests", "knights", "giants",
    "archers", "orders", "batches", "gold", "hits", "warnings", "faults",
]

HISTORICAL = [
    ("42109365", PRODUCT / "releases/42109365.cpp", "42109365"),
    ("42109100", PRODUCT / "releases/42109100.cpp", "42109100"),
    ("42047344", PRODUCT / "releases/42047344.cpp", "42047344"),
    ("bot", PRODUCT / "bot.cpp", "bot.cpp"),
]

HISTORICAL_ORDER = ["42109365", "42109100", "42047344", "bot.cpp"]

PHYSICS_CRITERIA = {
    "pass": {
        "mean_abs_hp_error_per_game_max": 8.0,
        "exact_hp_pair_rate_min": 0.20,
        "exact_duration_rate_min": 0.65,
        "wdl_agreement_rate_min": 0.85,
        "median_prefix_div_minus_1_min": 25.0,
        "mismatch_rate_max": 0.35,
        "faults_max": 0,
    },
    "warn_floor": {
        "mean_abs_hp_error_per_game_max": 16.0,
        "exact_duration_rate_min": 0.50,
        "wdl_agreement_rate_min": 0.75,
        "median_prefix_div_minus_1_min": 15.0,
        "mismatch_rate_max": 0.50,
        "faults_max": 0,
    },
}

ANTI_MIRAGE_CRITERIA = {
    "false_positive_inflation_pp": {"pass_max": 5.0, "warn_max": 10.0},
    "must_surface": ["cr007_enemy_hp_inflation", "cr008_late_train_collapse"],
    "scopes": ["overall", "empress_proxies"],
}

WAVE2_GATES = {
    "policy": "non-compensatory: every gate is ANDed; own HP, survival or average gain cannot offset any failure",
    "precondition": {
        "calibration_trust_verdict": "PASS",
        "note": "evaluated on the current simulator and panel before candidate tuning",
    },
    "gates": {
        "overall_gain": {
            "metric": "mean paired score gain vs CR-005 across the panel",
            "min_pp": 5.0,
            "ci95_lower_gt_pp": 0.0,
        },
        "enemy_terminal_hp": {
            "metric": "mean enemy terminal HP delta vs CR-005 (candidate minus baseline)",
            "overall_max_hp_delta": 0.0,
            "empress_proxy_max_hp_delta": 0.0,
            "worst_subgroup_max_hp_delta": 1.0,
        },
        "late_knight_training": {
            "metric": "T181+ Knight purchases per exposed turn on paired games both reaching T181",
            "overall_min_ratio": 0.95,
            "empress_proxy_min_ratio": 0.90,
            "baseline_wins_min_ratio": 0.90,
            "worst_subgroup_min_ratio": 0.90,
        },
        "empress_boss_win_rate": {
            "metric": "Empress-proxy score and paired gain vs CR-005",
            "min_score": 0.55,
            "min_gain_pp": 3.0,
            "enemy_hp_max_delta": 0.0,
        },
        "worst_subgroup_floor": {
            "metric": "minimum paired score gain across every marginal subgroup",
            "min_gain_pp": -2.0,
        },
    },
}


def rnd(value, digits=6):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return round(value, digits)
    return value


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def hp_for_seed(seed):
    return 25 + 5 * ((((seed ^ 0x5DEECE66D) * 0x5DEECE66D + 11) % (1 << 48)) >> 44)


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def load_seeds(path: Path):
    seeds = [int(token) for token in path.read_text().split()]
    if not seeds:
        raise ValueError(f"empty seeds file: {display_path(path)}")
    return seeds


def compile_targets(sim_path: Path, panel_path: Path):
    BUILD.mkdir(parents=True, exist_ok=True)
    sim_resolved = sim_path.resolve()
    panel_resolved = panel_path.resolve()
    if not sim_resolved.is_file():
        raise ValueError(f"missing simulator header: {display_path(sim_path)}")
    if not panel_resolved.is_file():
        raise ValueError(f"missing panel header: {display_path(panel_path)}")

    (BUILD / "sim_bridge.hpp").write_text(
        "#pragma once\n"
        f'#include "{sim_resolved.as_posix()}"\n'
    )
    panel_text = panel_resolved.read_text()
    if "namespace ring" in panel_text:
        adapter = f'''#pragma once
#include "{panel_resolved.as_posix()}"
namespace cr010_panel {{
struct Adapter {{
    panel::Opponent old_panel;
    ring::Opponent ring_panel;
    royale::Order play(const royale::Game& g, int seat, const std::string& opponent) {{
        if (opponent == "wall" || opponent == "blitz") return old_panel.play(g, seat, opponent);
        return ring_panel.play(g, seat, opponent);
    }}
}};
}}
'''
    else:
        adapter = f'''#pragma once
#include "{panel_resolved.as_posix()}"
namespace cr010_panel {{
struct Adapter {{
    panel::Opponent inner;
    royale::Order play(const royale::Game& g, int seat, const std::string& opponent) {{
        return inner.play(g, seat, opponent);
    }}
}};
}}
'''
    (BUILD / "panel_adapter.hpp").write_text(adapter)

    def run_compile(args):
        subprocess.run(args, check=True)

    digest = hashlib.sha256()
    digest.update(" ".join(CXX).encode())
    for item in (
        Path(__file__).resolve(),
        HERE / "replay_mirror.cpp",
        HERE / "ladder_bench.cpp",
        sim_resolved,
        panel_resolved,
    ):
        digest.update(item.read_bytes())
    stamp = BUILD / "build.sha256"
    expected_stamp = digest.hexdigest()
    outputs = [BUILD / "replay_mirror", BUILD / "ladder_bench"]
    cached = (
        stamp.is_file()
        and stamp.read_text().strip() == expected_stamp
        and all(path.is_file() for path in outputs)
    )
    if not cached:
        run_compile([
            *CXX, f"-I{BUILD}", '-DCR010_SIM_HEADER="sim_bridge.hpp"',
            str(HERE / "replay_mirror.cpp"), "-o", str(BUILD / "replay_mirror"),
        ])
        run_compile([
            *CXX, f"-I{BUILD}", '-DCR010_SIM_HEADER="sim_bridge.hpp"',
            '-DCR010_PANEL_ADAPTER="panel_adapter.hpp"',
            str(HERE / "ladder_bench.cpp"), "-o", str(BUILD / "ladder_bench"),
        ])
        stamp.write_text(expected_stamp + "\n")
    for _, source, label in HISTORICAL:
        output = BUILD / label.replace(".cpp", "")
        if not output.exists() or source.stat().st_mtime > output.stat().st_mtime:
            run_compile([*CXX, str(source), "-o", str(output)])
    return {
        "mirror": BUILD / "replay_mirror",
        "ladder": BUILD / "ladder_bench",
        "historical": {label: BUILD / label.replace(".cpp", "") for _, _, label in HISTORICAL},
    }


def extract_screen_input(runs_dir: Path, output_path: Path):
    """Verify the two sealed paired screens and write a compact replay input."""
    expected_pairs = {7: 8, 8: 8}
    records = 0
    screens = []
    with output_path.open("w") as out:
        for screen in (7, 8):
            plan_path = runs_dir / f"cr00{screen}-v1.plan.json"
            if not plan_path.is_file():
                raise ValueError(f"missing plan for screen {screen}")
            plan = json.loads(plan_path.read_text())
            report = None
            for candidate in sorted(runs_dir.glob("paired-*.json")):
                try:
                    data = json.loads(candidate.read_text())
                except (OSError, ValueError):
                    continue
                plan_pairs = plan.get("pairs", [])
                report_pairs = data.get("pairs", [])
                if len(report_pairs) != len(plan_pairs):
                    continue
                matches = all(
                    q.get("game_id") == p.get("game_id")
                    and q.get("options") == p.get("options")
                    and q.get("seat") == p.get("seat")
                    and q.get("opponent") == p.get("opponent")
                    for p, q in zip(plan_pairs, report_pairs)
                )
                policy = data.get("policy", {})
                if (matches
                        and policy.get("candidate_sha256") == plan.get("candidate_sha256")
                        and policy.get("baseline_sha256") == plan.get("baseline_sha256")):
                    report = data
                    break
            if report is None:
                raise ValueError(f"no matching paired report for screen {screen}")
            pairs = list(zip(plan["pairs"], report["pairs"], strict=True))
            if len(pairs) != expected_pairs[screen]:
                raise ValueError(f"screen {screen} expected {expected_pairs[screen]} pairs, got {len(pairs)}")
            screens.append({"screen": screen, "pairs": len(pairs)})
            for pair_index, (p, q) in enumerate(pairs):
                seat = int(p["seat"])
                for version, tag in ((5, "baseline"), (screen, "candidate")):
                    raw_path = Path(p[tag])
                    if not raw_path.is_file():
                        raw_path = runs_dir / raw_path.name
                    if not raw_path.is_file():
                        raise ValueError(f"missing replay file for screen {screen} pair {pair_index} {tag}")
                    raw = raw_path.read_bytes()
                    if hashlib.sha256(raw).hexdigest() != q[tag]["report_sha256"]:
                        raise ValueError(f"replay digest mismatch for screen {screen} pair {pair_index} {tag}")
                    data = json.loads(raw)
                    replay_log = data.get("response", data)["log"]
                    if replay_log["scores"] != q[tag]["scores"]:
                        raise ValueError(f"replay score mismatch for screen {screen} pair {pair_index} {tag}")
                    seed = int(replay_log["game_options"].split("=")[1])
                    frames = replay_log["frames"][1:]
                    if any(frame["agent"] != i % 2 for i, frame in enumerate(frames)):
                        raise ValueError("unexpected frame alternation in replay")
                    turns = len(frames) // 2
                    if turns != q[tag]["turns"]:
                        raise ValueError("unexpected turn count in replay")
                    commands = [frame["stdout"].strip().splitlines() for frame in frames]
                    if any(len(parts) != 2 for parts in commands):
                        raise ValueError("invalid command frame in replay")
                    own = int(replay_log["scores"][seat])
                    enemy = int(replay_log["scores"][1 - seat])
                    late_train = 0
                    for parts in commands[360 + seat::2]:
                        tokens = parts[1].split()
                        if tokens and tokens[0] == "TRAIN":
                            late_train += len(tokens) - 1
                    out.write(
                        f"GAME {screen} {pair_index} {seed} {seat} {version} "
                        f"{own} {enemy} {turns} {late_train}\n"
                    )
                    for turn in range(turns):
                        for side in (0, 1):
                            action, train = commands[2 * turn + side]
                            out.write(action + "\n" + train + "\n")
                    records += 1
    if records != 32:
        raise ValueError(f"expected 32 live screen games, extracted {records}")
    return {"games": records, "pairs": records // 2, "screens": screens}


def run_replay_mirror(mirror_bin: Path, runs_dir: Path):
    input_path = BUILD / "screen_games.txt"
    metadata = extract_screen_input(runs_dir, input_path)
    completed = subprocess.run(
        [str(mirror_bin), "--input", str(input_path)],
        check=True, capture_output=True, text=True,
    )
    try:
        data = json.loads(completed.stdout)
    except ValueError as exc:
        raise ValueError("replay_mirror produced invalid JSON") from exc
    return metadata, data


def run_jobs(binary: Path, jobs, workers: int, stdio_labels=None):
    stdio_labels = stdio_labels or {}

    def worker(lines):
        return subprocess.check_output([str(binary)], input="".join(lines), text=True)

    chunks = [jobs[i:i + 40] for i in range(0, len(jobs), 40)]
    rows = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for chunk, output in zip(chunks, pool.map(worker, chunks), strict=True):
            lines = [line for line in output.splitlines() if line.strip()]
            if len(lines) != len(chunk):
                raise ValueError(f"benchmark returned {len(lines)} rows for {len(chunk)} jobs")
            for line in lines:
                values = next(csv.reader([line]))
                if len(values) != len(LADDER_COLUMNS):
                    raise ValueError("unexpected benchmark column count")
                row = dict(zip(LADDER_COLUMNS, values))
                for key in LADDER_COLUMNS:
                    if key in ("opponent", "policy", "profile"):
                        continue
                    if key == "score":
                        row[key] = float(row[key])
                    else:
                        row[key] = int(row[key])
                policy = row["policy"]
                if policy.startswith("stdio:"):
                    path_key = policy[len("stdio:"):]
                    row["policy"] = stdio_labels.get(path_key, Path(path_key).name)
                rows.append(row)
    return rows


def make_sim_jobs(seeds, seats, opponents, policies):
    jobs = []
    for policy in policies:
        for seed in seeds:
            for seat in seats:
                for opponent in opponents:
                    jobs.append(f"{seed} {seat} {opponent} {policy} gold\n")
    return jobs


def row_key(row):
    return (row["seed"], row["seat"], row["opponent"])


def group_stats(rows):
    n = len(rows)
    if not n:
        return {
            "n": 0, "score": 0.0, "own_hp": 0.0, "enemy_hp": 0.0,
            "early_deaths": 0, "late_deaths": 0, "knights": 0.0, "giants": 0.0,
            "archers": 0.0, "orders": 0.0, "batches": 0.0, "gold": 0.0,
            "hits": 0.0, "late_k": 0.0, "late_requests": 0.0,
            "warnings": 0, "faults": 0, "wdl": [0, 0, 0],
        }
    scores = [r["score"] for r in rows]
    return {
        "n": n,
        "score": rnd(mean(scores)),
        "own_hp": rnd(mean(r["own_hp"] for r in rows)),
        "enemy_hp": rnd(mean(r["enemy_hp"] for r in rows)),
        "early_deaths": sum(r["early"] for r in rows),
        "late_deaths": sum(r["late"] for r in rows),
        "knights": rnd(mean(r["knights"] for r in rows)),
        "giants": rnd(mean(r["giants"] for r in rows)),
        "archers": rnd(mean(r["archers"] for r in rows)),
        "orders": rnd(mean(r["orders"] for r in rows)),
        "batches": rnd(mean(r["batches"] for r in rows)),
        "gold": rnd(mean(r["gold"] for r in rows)),
        "hits": rnd(mean(r["hits"] for r in rows)),
        "late_k": rnd(mean(r["late_k"] for r in rows)),
        "late_requests": rnd(mean(r["late_requests"] for r in rows)),
        "warnings": sum(r["warnings"] for r in rows),
        "faults": sum(r["faults"] for r in rows),
        "wdl": [
            sum(1 for s in scores if s == 1.0),
            sum(1 for s in scores if s == 0.5),
            sum(1 for s in scores if s == 0.0),
        ],
    }


def late_k_metrics(cand_rows, base_rows):
    base_map = {row_key(r): r for r in base_rows}
    common = []
    for row in cand_rows:
        base = base_map.get(row_key(row))
        if base is not None and base["turns"] > 180 and row["turns"] > 180:
            common.append((row, base))
    exp_c = sum(row["turns"] - 180 for row, _ in common)
    exp_b = sum(base["turns"] - 180 for _, base in common)
    late_c = sum(row["late_k"] for row, _ in common)
    late_b = sum(base["late_k"] for _, base in common)
    rate_c = late_c / exp_c if exp_c > 0 else None
    rate_b = late_b / exp_b if exp_b > 0 else None
    ratio = rate_c / rate_b if rate_c is not None and rate_b not in (None, 0) else None
    req_c = sum(row["late_requests"] for row, _ in common)
    req_b = sum(base["late_requests"] for _, base in common)
    return {
        "n_pairs": len(common),
        "exposure_candidate": exp_c,
        "exposure_baseline": exp_b,
        "late_k_candidate": late_c,
        "late_k_baseline": late_b,
        "late_k_rate_candidate": rnd(rate_c),
        "late_k_rate_baseline": rnd(rate_b),
        "late_k_ratio": rnd(ratio),
        "late_requests_candidate": req_c,
        "late_requests_baseline": req_b,
        "late_requests_ratio": rnd(req_c / req_b if req_b > 0 else None),
    }


def bootstrap_ci_pp(cand_rows, base_rows, seeds, resamples=10000, rng_seed=900996):
    base_map = {row_key(r): r for r in base_rows}
    by_layout = {seed: [] for seed in seeds}
    for row in cand_rows:
        base = base_map.get(row_key(row))
        if base is not None and row["seed"] in by_layout:
            by_layout[row["seed"]].append(row["score"] - base["score"])
    values = [mean(diffs) for diffs in by_layout.values() if diffs]
    if not values:
        return [None, None]
    rng = random.Random(rng_seed)
    n = len(values)
    samples = []
    for _ in range(resamples):
        total = 0.0
        for _ in range(n):
            total += values[rng.randrange(n)]
        samples.append(total / n)
    samples.sort()
    return [rnd(samples[249] * 100), rnd(samples[9749] * 100)]


def summarize_scope(cand_rows, base_rows, key_subset=None):
    if key_subset is not None:
        cand_rows = [r for r in cand_rows if row_key(r) in key_subset]
        base_rows = [r for r in base_rows if row_key(r) in key_subset]
    base_map = {row_key(r): r for r in base_rows}
    diffs = [
        row["score"] - base_map[row_key(row)]["score"]
        for row in cand_rows if row_key(row) in base_map
    ]
    cand_stats = group_stats(cand_rows)
    base_stats = group_stats(base_rows)
    cand_map = {row_key(r): r for r in cand_rows}
    base_wins = [r for r in base_rows if r["score"] == 1.0]
    kept = sum(
        1 for base in base_wins
        if row_key(base) in cand_map and cand_map[row_key(base)]["score"] == 1.0
    )
    retention = kept / len(base_wins) if base_wins else None

    def production_ratio(field):
        base_value = base_stats[field]
        return rnd(cand_stats[field] / base_value if base_value else None)

    return {
        "n": cand_stats["n"],
        "score": cand_stats["score"],
        "baseline_score": base_stats["score"],
        "gain_pp": rnd(mean(diffs) * 100 if diffs else 0.0),
        "own_hp": cand_stats["own_hp"],
        "baseline_own_hp": base_stats["own_hp"],
        "own_hp_delta": rnd(cand_stats["own_hp"] - base_stats["own_hp"]),
        "enemy_hp": cand_stats["enemy_hp"],
        "baseline_enemy_hp": base_stats["enemy_hp"],
        "enemy_hp_delta": rnd(cand_stats["enemy_hp"] - base_stats["enemy_hp"]),
        "early_deaths": cand_stats["early_deaths"],
        "baseline_early_deaths": base_stats["early_deaths"],
        "late_deaths": cand_stats["late_deaths"],
        "baseline_late_deaths": base_stats["late_deaths"],
        "knights": cand_stats["knights"],
        "giants": cand_stats["giants"],
        "archers": cand_stats["archers"],
        "orders": cand_stats["orders"],
        "batches": cand_stats["batches"],
        "gold": cand_stats["gold"],
        "hits": cand_stats["hits"],
        "late_k": cand_stats["late_k"],
        "late_requests": cand_stats["late_requests"],
        "warnings": cand_stats["warnings"],
        "faults": cand_stats["faults"],
        "wdl": cand_stats["wdl"],
        "baseline_wdl": base_stats["wdl"],
        "win_retention": rnd(retention),
        "production_ratios": {
            "knights": production_ratio("knights"),
            "batches": production_ratio("batches"),
            "gold": production_ratio("gold"),
            "hits": production_ratio("hits"),
        },
        "late_training": late_k_metrics(cand_rows, base_rows),
    }


def summarize_policy(cand_rows, base_rows, seeds, seats, opponents, empress_proxies):
    scopes = {"overall": summarize_scope(cand_rows, base_rows)}
    lower, upper = bootstrap_ci_pp(cand_rows, base_rows, seeds)
    scopes["overall"]["ci95_lower_pp"] = lower
    scopes["overall"]["ci95_upper_pp"] = upper
    scopes["empress_proxies"] = summarize_scope(
        [r for r in cand_rows if r["opponent"] in empress_proxies],
        [r for r in base_rows if r["opponent"] in empress_proxies],
    )
    by_opponent = {
        opponent: summarize_scope(
            [r for r in cand_rows if r["opponent"] == opponent],
            [r for r in base_rows if r["opponent"] == opponent],
        )
        for opponent in opponents
    }
    by_seat = {
        f"seat{seat}": summarize_scope(
            [r for r in cand_rows if r["seat"] == seat],
            [r for r in base_rows if r["seat"] == seat],
        )
        for seat in seats
    }
    hp_bands = [("low", 25, 45), ("mid", 50, 70), ("high", 75, 100)]
    by_hp_band = {
        name: summarize_scope(
            [r for r in cand_rows if lo <= hp_for_seed(r["seed"]) <= hi],
            [r for r in base_rows if lo <= hp_for_seed(r["seed"]) <= hi],
        )
        for name, lo, hi in hp_bands
    }
    subgroup_records = [
        *by_opponent.values(), *by_seat.values(), *by_hp_band.values(),
        scopes["empress_proxies"],
    ]
    subgroup_gains = [record["gain_pp"] for record in subgroup_records if record["n"] > 0]
    subgroup_enemy_deltas = [
        record["enemy_hp_delta"] for record in subgroup_records if record["n"] > 0
    ]
    base_wins_keys = {row_key(r) for r in base_rows if r["score"] == 1.0}
    base_wins = [r for r in base_rows if row_key(r) in base_wins_keys]
    cand_wins = [r for r in cand_rows if row_key(r) in base_wins_keys]
    late_baseline_wins = late_k_metrics(cand_wins, base_wins)
    late_all = scopes["overall"]["late_training"]
    late_proxies = scopes["empress_proxies"]["late_training"]
    late_by_opponent = {opp: record["late_training"] for opp, record in by_opponent.items()}
    late_subgroup_ratios = [
        record["late_training"]["late_k_ratio"] for record in subgroup_records
        if record["late_training"]["late_k_ratio"] is not None
    ]
    late_training = {
        "overall": late_all,
        "empress_proxies": late_proxies,
        "baseline_wins": late_baseline_wins,
        "by_opponent": late_by_opponent,
        "worst_subgroup_ratio": rnd(min(late_subgroup_ratios) if late_subgroup_ratios else None),
        "subgroup_ratios": {
            **{opp: by_opponent[opp]["late_training"]["late_k_ratio"] for opp in opponents},
            **{seat: by_seat[seat]["late_training"]["late_k_ratio"] for seat in by_seat},
            **{band: by_hp_band[band]["late_training"]["late_k_ratio"] for band in by_hp_band},
            "empress_proxies": scopes["empress_proxies"]["late_training"]["late_k_ratio"],
        },
    }
    return {
        "overall": scopes["overall"],
        "empress_proxies": scopes["empress_proxies"],
        "by_opponent": by_opponent,
        "by_seat": by_seat,
        "by_hp_band": by_hp_band,
        "worst_subgroup_gain_pp": rnd(min(subgroup_gains) if subgroup_gains else 0.0),
        "worst_subgroup_enemy_hp_delta": rnd(
            max(subgroup_enemy_deltas) if subgroup_enemy_deltas else 0.0
        ),
        "late_training": late_training,
    }


def load_live_reference():
    references = {}
    for control, ticket in (("cr007", "CR-007"), ("cr008", "CR-008")):
        path = EXPERIMENTS / f"{ticket}.paired.json"
        if not path.is_file():
            raise ValueError(f"missing published live reference: {ticket}")
        data = json.loads(path.read_text())
        pairs = data["pairs"]

        def summarize(pair_list):
            if not pair_list:
                return None
            own_deltas = []
            enemy_deltas = []
            gains = []
            for pair in pair_list:
                seat = int(pair["seat"])
                baseline = pair["baseline"]["scores"]
                candidate = pair["candidate"]["scores"]
                own_deltas.append(candidate[seat] - baseline[seat])
                enemy_deltas.append(candidate[1 - seat] - baseline[1 - seat])
                if "gain" in pair:
                    gains.append(float(pair["gain"]))
                else:
                    b = 1.0 if baseline[seat] > baseline[1 - seat] else (
                        0.5 if baseline[seat] == baseline[1 - seat] else 0.0)
                    c = 1.0 if candidate[seat] > candidate[1 - seat] else (
                        0.5 if candidate[seat] == candidate[1 - seat] else 0.0)
                    gains.append(c - b)
            return {
                "n_pairs": len(pair_list),
                "gain_pp": rnd(mean(gains) * 100),
                "own_hp_delta": rnd(mean(own_deltas)),
                "enemy_hp_delta": rnd(mean(enemy_deltas)),
                "own_hp_delta_total": rnd(sum(own_deltas)),
                "enemy_hp_delta_total": rnd(sum(enemy_deltas)),
            }

        empress_pairs = [pair for pair in pairs if pair.get("mode") == "match"]
        references[control] = {
            "overall": summarize(pairs),
            "empress_boss": summarize(empress_pairs),
            "published_verdict": data.get("verdict"),
        }
    return references


def build_policy_summaries(rows, seeds, seats, opponents, empress_proxies):
    base_rows = [r for r in rows if r["policy"] == "cr005"]
    policies = ["cr005", "cr006", "cr007", "cr008", "cr009"]
    summaries = {}
    for policy in policies:
        cand_rows = [r for r in rows if r["policy"] == policy]
        expected = {(seed, seat, opponent) for seed in seeds for seat in seats for opponent in opponents}
        got = {row_key(r) for r in cand_rows}
        if got != expected:
            raise ValueError(f"incomplete simulation matrix for {policy}: {len(got)}/{len(expected)}")
        summaries[policy] = summarize_policy(
            cand_rows, base_rows, seeds, seats, opponents, empress_proxies
        )
    return summaries


def evaluate_gate_preview(summary):
    overall = summary["overall"]
    proxies = summary["empress_proxies"]
    boss = summary["by_opponent"].get("empress") or proxies
    late = summary["late_training"]
    def ratio_ok(key, threshold):
        value = late[key]["late_k_ratio"] if key in late and isinstance(late[key], dict) else late.get(key)
        return value is not None and value >= threshold
    gates = {
        "overall_gain": (
            overall["gain_pp"] >= 5.0
            and overall["ci95_lower_pp"] is not None
            and overall["ci95_lower_pp"] > 0.0
        ),
        "enemy_terminal_hp": (
            overall["enemy_hp_delta"] <= 0.0
            and proxies["enemy_hp_delta"] <= 0.0
            and summary["worst_subgroup_enemy_hp_delta"] <= 1.0
        ),
        "late_knight_training": (
            ratio_ok("overall", 0.95)
            and ratio_ok("empress_proxies", 0.90)
            and ratio_ok("baseline_wins", 0.90)
            and late["worst_subgroup_ratio"] is not None
            and late["worst_subgroup_ratio"] >= 0.90
        ),
        "empress_boss_win_rate": (
            boss["score"] >= 0.55
            and boss["gain_pp"] >= 3.0
            and boss["enemy_hp_delta"] <= 0.0
        ),
        "worst_subgroup_floor": summary["worst_subgroup_gain_pp"] >= -2.0,
    }
    return {
        "gates": gates,
        "passed": all(gates.values()),
        "failed": [name for name, ok in gates.items() if not ok],
    }


def build_anti_mirage(summaries, live_reference, opponents):
    empress_proxies = [o for o in opponents if o in EMPRESS_PROXY_NAMES]
    controls = {}
    for control in ("cr007", "cr008"):
        summary = summaries[control]
        reference = live_reference[control]
        scope_results = {}
        for scope, scope_summary in (
            ("overall", summary["overall"]),
            ("empress_proxies", summary["empress_proxies"]),
        ):
            live = reference["overall"] if scope == "overall" else reference["empress_boss"]
            sim_gain = scope_summary["gain_pp"]
            live_gain = live["gain_pp"]
            inflation = max(0.0, sim_gain - live_gain)
            scope_results[scope] = {
                "sim_gain_pp": rnd(sim_gain),
                "live_gain_pp": rnd(live_gain),
                "false_positive_inflation_pp": rnd(inflation),
                "sim_own_hp_delta": scope_summary["own_hp_delta"],
                "live_own_hp_delta": live["own_hp_delta"],
                "sim_enemy_hp_delta": scope_summary["enemy_hp_delta"],
                "live_enemy_hp_delta": live["enemy_hp_delta"],
                "sim_late_k_ratio": scope_summary["late_training"]["late_k_ratio"],
                "sim_late_requests_ratio": scope_summary["late_training"]["late_requests_ratio"],
            }
        overall = scope_results["overall"]
        proxies = scope_results["empress_proxies"]
        enemy_inflation_surfaced = (
            overall["sim_enemy_hp_delta"] > 0.0 and proxies["sim_enemy_hp_delta"] > 0.0
        )
        late_collapse_surfaced = (
            overall["sim_late_k_ratio"] is not None
            and overall["sim_late_k_ratio"] < 1.0
            and proxies["sim_late_k_ratio"] is not None
            and proxies["sim_late_k_ratio"] < 1.0
        )
        expected_signal = enemy_inflation_surfaced if control == "cr007" else late_collapse_surfaced
        max_inflation = max(
            overall["false_positive_inflation_pp"],
            proxies["false_positive_inflation_pp"],
        )
        if max_inflation <= ANTI_MIRAGE_CRITERIA["false_positive_inflation_pp"]["pass_max"] and expected_signal:
            status = "PASS"
        elif max_inflation <= ANTI_MIRAGE_CRITERIA["false_positive_inflation_pp"]["warn_max"] and expected_signal:
            status = "WARN"
        else:
            status = "FAIL"
        reasons = []
        if max_inflation > ANTI_MIRAGE_CRITERIA["false_positive_inflation_pp"]["warn_max"]:
            reasons.append(f"false-positive inflation {max_inflation:.1f} pp exceeds 10 pp")
        elif max_inflation > ANTI_MIRAGE_CRITERIA["false_positive_inflation_pp"]["pass_max"]:
            reasons.append(f"false-positive inflation {max_inflation:.1f} pp exceeds 5 pp")
        if not expected_signal:
            reasons.append("known live failure mode was not surfaced")
        controls[control] = {
            "status": status,
            "reasons": reasons,
            "scopes": scope_results,
            "max_false_positive_inflation_pp": rnd(max_inflation),
            "signals": {
                "cr007_enemy_hp_inflation_surfaced": enemy_inflation_surfaced,
                "cr008_late_train_collapse_surfaced": late_collapse_surfaced,
                "expected_failure_mode_surfaced": expected_signal,
            },
        }
    all_reasons = []
    statuses = [controls["cr007"]["status"], controls["cr008"]["status"]]
    if "FAIL" in statuses:
        status = "FAIL"
    elif "WARN" in statuses:
        status = "WARN"
    else:
        status = "PASS"
    for control in ("cr007", "cr008"):
        for reason in controls[control]["reasons"]:
            all_reasons.append(f"{control}: {reason}")
    return {
        "status": status,
        "reasons": all_reasons,
        "criteria": ANTI_MIRAGE_CRITERIA,
        "empress_proxy_opponents": empress_proxies,
        "controls": controls,
    }


def build_physics_section(mirror_data):
    if mirror_data is None:
        return {
            "status": "FAIL",
            "available": False,
            "reasons": ["live replay evidence unavailable: --runs-dir was not supplied"],
            "criteria": PHYSICS_CRITERIA,
            "metrics": None,
        }
    metrics = mirror_data["physics"]
    pass_criteria = PHYSICS_CRITERIA["pass"]
    warn_criteria = PHYSICS_CRITERIA["warn_floor"]
    def meets(criteria):
        return (
            metrics["mean_abs_hp_error_per_game"] <= criteria["mean_abs_hp_error_per_game_max"]
            and metrics["exact_hp_pair_rate"] >= criteria.get("exact_hp_pair_rate_min", 0.0)
            and metrics["exact_duration_rate"] >= criteria["exact_duration_rate_min"]
            and metrics["wdl_agreement_rate"] >= criteria["wdl_agreement_rate_min"]
            and metrics["median_prefix_div_minus_1"] >= criteria["median_prefix_div_minus_1_min"]
            and metrics["mismatch_rate"] <= criteria["mismatch_rate_max"]
            and metrics["faults"] <= criteria["faults_max"]
        )
    if meets(pass_criteria):
        status = "PASS"
    elif meets(warn_criteria):
        status = "WARN"
    else:
        status = "FAIL"
    reasons = []
    if metrics["mean_abs_hp_error_per_game"] > pass_criteria["mean_abs_hp_error_per_game_max"]:
        reasons.append(
            f"mean HP error {metrics['mean_abs_hp_error_per_game']:.2f} exceeds "
            f"{pass_criteria['mean_abs_hp_error_per_game_max']:.1f} PASS bar"
        )
    if metrics["exact_hp_pair_rate"] < pass_criteria["exact_hp_pair_rate_min"]:
        reasons.append(
            f"exact HP pairs {metrics['exact_hp_pairs']}/{metrics['games']} below PASS bar"
        )
    if metrics["exact_duration_rate"] < pass_criteria["exact_duration_rate_min"]:
        reasons.append("exact duration rate below PASS bar")
    if metrics["wdl_agreement_rate"] < pass_criteria["wdl_agreement_rate_min"]:
        reasons.append("W/D/L agreement below PASS bar")
    if metrics["median_prefix_div_minus_1"] < pass_criteria["median_prefix_div_minus_1_min"]:
        reasons.append("median matching command prefix below PASS bar")
    if metrics["mismatch_rate"] > pass_criteria["mismatch_rate_max"]:
        reasons.append("command mismatch rate above PASS bar")
    if status == "WARN" and not reasons:
        reasons.append("physics is partially calibrated only")
    return {
        "status": status,
        "available": True,
        "reasons": reasons,
        "criteria": PHYSICS_CRITERIA,
        "metrics": metrics,
    }


def build_ladder_section(ladder_rows, ladder_seeds, seats, opponents):
    labels = [label for _, _, label in HISTORICAL]
    by_label = {label: [] for label in labels}
    for row in ladder_rows:
        if row["policy"] in by_label:
            by_label[row["policy"]].append(row)
    scores = {}
    summaries = {}
    for label in labels:
        rows = by_label[label]
        expected_n = len(ladder_seeds) * len(seats) * len(opponents)
        if len(rows) != expected_n:
            raise ValueError(f"incomplete historical ladder rows for {label}: {len(rows)}/{expected_n}")
        stats = group_stats(rows)
        summaries[label] = stats
        scores[label] = stats["score"]
    observed_order = sorted(labels, key=lambda label: (-scores[label], label))
    monotonic = all(
        scores[HISTORICAL_ORDER[i]] > scores[HISTORICAL_ORDER[i + 1]]
        for i in range(len(HISTORICAL_ORDER) - 1)
    )
    reasons = []
    if not monotonic:
        reasons.append(
            "historical ladder ordering is not strict: "
            + " > ".join(f"{label} {scores[label]:.4f}" for label in HISTORICAL_ORDER)
        )
    for label in labels:
        if summaries[label]["faults"]:
            reasons.append(f"{label} had {summaries[label]['faults']} faults")
    status = "PASS" if monotonic and not any(summaries[l]["faults"] for l in labels) else "FAIL"
    return {
        "status": status,
        "reasons": reasons,
        "expected_order": " > ".join(HISTORICAL_ORDER),
        "observed_order": observed_order,
        "monotonic_strict": monotonic,
        "n_layouts": len(ladder_seeds),
        "seats": list(seats),
        "opponents": list(opponents),
        "scores": {label: rnd(scores[label]) for label in labels},
        "summaries": summaries,
    }


def build_wave2_gates(summaries):
    preview = {}
    for policy in ("cr005", "cr006", "cr007", "cr008", "cr009"):
        preview[policy] = evaluate_gate_preview(summaries[policy])
    return {
        "specification": WAVE2_GATES,
        "retrospective_control_preview": preview,
    }


def sanitize_remove_forbidden(value):
    """Assert the scorecard carries no raw replay fields or private paths."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"frames", "stdout", "stderr", "log", "nickname"}:
                raise ValueError(f"forbidden scorecard key: {key}")
            sanitize_remove_forbidden(item)
    elif isinstance(value, list):
        for item in value:
            sanitize_remove_forbidden(item)
    elif isinstance(value, str):
        if "/home/" in value or "/Users/" in value:
            raise ValueError("scorecard contains an absolute user-home path")
    return value


def fmt(value, digits=2):
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def render_markdown(card):
    lines = []
    lines.append("# CR-010 Retrospective Calibration & Anti-Overfit Scorecard")
    lines.append("")
    lines.append(f"- Simulator: `{card['stack']['sim']}`")
    lines.append(f"- Panel: `{card['stack']['panel']}`")
    lines.append(f"- Seeds: {card['stack']['layout_count']} dev layouts x {len(card['stack']['seats'])} seats x {len(card['stack']['opponents'])} opponents")
    lines.append(f"- Live replay evidence: {'available' if card['evidence']['live_replays_available'] else 'unavailable'}")
    lines.append("")
    lines.append("## Trust verdict")
    lines.append("")
    lines.append(f"**{card['trust']['verdict']}**")
    lines.append("")
    if card["trust"]["reasons"]:
        for reason in card["trust"]["reasons"]:
            lines.append(f"- {reason}")
        lines.append("")
    lines.append("| Section | Verdict |")
    lines.append("| --- | --- |")
    for name in ("physics_fidelity", "anti_mirage", "ladder_monotonicity"):
        lines.append(f"| {name} | {card[name]['status']} |")
    lines.append("")
    lines.append("## Physics fidelity")
    lines.append("")
    physics = card["physics_fidelity"]
    if not physics["available"]:
        lines.append("Not run: supply `--runs-dir` with the private paired screen replays.")
    else:
        m = physics["metrics"]
        lines.append(f"Status: **{physics['status']}**")
        lines.append("")
        lines.append("| Metric | Value | PASS bar |")
        lines.append("| --- | ---: | --- |")
        lines.append(f"| Summed abs HP error | {m['summed_abs_hp_error']} ({fmt(m['mean_abs_hp_error_per_game'])}/game) | <= {PHYSICS_CRITERIA['pass']['mean_abs_hp_error_per_game_max']:.1f}/game |")
        lines.append(f"| Exact HP pairs | {m['exact_hp_pairs']}/{m['games']} | >= {PHYSICS_CRITERIA['pass']['exact_hp_pair_rate_min']*100:.0f}% |")
        lines.append(f"| Exact duration | {m['exact_duration']}/{m['games']} ({fmt(m['exact_duration_rate']*100)}%) | >= {PHYSICS_CRITERIA['pass']['exact_duration_rate_min']*100:.0f}% |")
        lines.append(f"| W/D/L agreement | {m['wdl_agreement']}/{m['games']} ({fmt(m['wdl_agreement_rate']*100)}%) | >= {PHYSICS_CRITERIA['pass']['wdl_agreement_rate_min']*100:.0f}% |")
        lines.append(f"| Median matching prefix (div-1) | {fmt(m['median_prefix_div_minus_1'], 1)} turns | >= {PHYSICS_CRITERIA['pass']['median_prefix_div_minus_1_min']:.0f} |")
        lines.append(f"| Command mismatches / decisions | {m['mismatch_count']}/{m['decision_count']} ({fmt(m['mismatch_rate']*100)}%) | <= {PHYSICS_CRITERIA['pass']['mismatch_rate_max']*100:.0f}% |")
        lines.append(f"| Simulated warnings / faults | {m['warnings']} / {m['faults']} | <= 0 faults |")
    lines.append("")
    lines.append("## Anti-mirage panel check")
    lines.append("")
    anti = card["anti_mirage"]
    lines.append(f"Status: **{anti['status']}** (Empress proxies: {', '.join(anti['empress_proxy_opponents']) or 'none'})")
    lines.append("")
    lines.append("| Control | Scope | Sim gain pp | Live gain pp | FP inflation pp | Enemy HP delta | Late K ratio |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for control in ("cr007", "cr008"):
        entry = anti["controls"][control]
        for scope in ("overall", "empress_proxies"):
            s = entry["scopes"][scope]
            lines.append(
                f"| {control} | {scope} | {fmt(s['sim_gain_pp'])} | {fmt(s['live_gain_pp'])} | "
                f"{fmt(s['false_positive_inflation_pp'])} | {fmt(s['sim_enemy_hp_delta'])} | "
                f"{fmt(s['sim_late_k_ratio'], 3)} |"
            )
    lines.append("")
    lines.append("Signals surfaced:")
    for control in ("cr007", "cr008"):
        entry = anti["controls"][control]
        signals = entry["signals"]
        lines.append(
            f"- `{control}` ({entry['status']}): CR-007 enemy-HP inflation = "
            f"{'yes' if signals['cr007_enemy_hp_inflation_surfaced'] else 'no'}, "
            f"CR-008 late-TRAIN collapse = "
            f"{'yes' if signals['cr008_late_train_collapse_surfaced'] else 'no'}"
        )
    lines.append("")
    lines.append("## Historical ladder monotonicity")
    lines.append("")
    ladder = card["ladder_monotonicity"]
    lines.append(f"Status: **{ladder['status']}** — expected `{ladder['expected_order']}`, observed `{ladder['observed_order']}`")
    lines.append("")
    if ladder["summaries"]:
        lines.append("| Standalone bot | Score | Own HP | Enemy HP | Faults |")
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        for label in HISTORICAL_ORDER:
            stats = ladder["summaries"][label]
            lines.append(
                f"| {label} | {fmt(stats['score'], 4)} | {fmt(stats['own_hp'])} | "
                f"{fmt(stats['enemy_hp'])} | {stats['faults']} |"
            )
    else:
        lines.append("_Ladder check skipped._")
    lines.append("")
    lines.append("## Development control summary")
    lines.append("")
    lines.append("| Policy | Score | Gain pp | Own HP | Enemy HP | Enemy HP delta | Late K ratio | Worst subgroup pp |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for policy in ("cr005", "cr006", "cr007", "cr008", "cr009"):
        summary = card["development_controls"][policy]
        overall = summary["overall"]
        lines.append(
            f"| {policy} | {fmt(overall['score'], 4)} | {fmt(overall['gain_pp'])} | "
            f"{fmt(overall['own_hp'])} | {fmt(overall['enemy_hp'])} | "
            f"{fmt(overall['enemy_hp_delta'])} | "
            f"{fmt(summary['late_training']['overall']['late_k_ratio'], 3)} | "
            f"{fmt(summary['worst_subgroup_gain_pp'])} |"
        )
    lines.append("")
    if card.get("replay_mirror"):
        mirror = card["replay_mirror"]
        lines.append("## Open-loop replay mirror")
        lines.append("")
        lines.append("| Candidate | Metric | Pearson r | Direction agreement | Live mean | Sim mean |")
        lines.append("| --- | --- | ---: | ---: | ---: | ---: |")
        for candidate in ("cr007", "cr008"):
            delta = mirror["mirror"]["delta_correlations"][candidate]
            for metric in ("own_hp_delta", "enemy_hp_delta", "late_train_delta"):
                m = delta[metric]
                lines.append(
                    f"| {candidate} | {metric} | {fmt(m['pearson'], 3)} | "
                    f"{m['directional_agreement']}/{m['n']} | {fmt(m['live_mean'], 2)} | "
                    f"{fmt(m['sim_mean'], 2)} |"
                )
            flip = delta["win_loss_flip"]
            lines.append(
                f"| {candidate} | win_loss_flip | {fmt(flip['pearson'], 3)} | "
                f"{flip['directional_agreement']}/{flip['n']} | {fmt(flip['live_mean'], 3)} | "
                f"{fmt(flip['sim_mean'], 3)} |"
            )
        lines.append("")
    lines.append("## Wave-2 non-compensatory candidate gates")
    lines.append("")
    spec = card["wave2_gates"]["specification"]
    lines.append(spec["policy"] + ".")
    lines.append("")
    lines.append("Precondition: calibration trust verdict `PASS` on the frozen simulator and panel.")
    lines.append("")
    for name, gate in spec["gates"].items():
        details = ", ".join(
            f"{key}={value}" for key, value in gate.items() if key != "metric"
        )
        lines.append(f"- **{name}** — {gate['metric']}; {details}")
    lines.append("")
    lines.append("Retrospective control preview on the current stack:")
    lines.append("")
    preview = card["wave2_gates"]["retrospective_control_preview"]
    gate_names = list(spec["gates"].keys())
    lines.append("| Policy | " + " | ".join(gate_names) + " | Pass |")
    lines.append("| --- | " + " | ".join("---" for _ in gate_names) + " | --- |")
    for policy in ("cr005", "cr006", "cr007", "cr008", "cr009"):
        entry = preview[policy]
        cells = ["yes" if entry["gates"][g] else "no" for g in gate_names]
        lines.append(f"| {policy} | " + " | ".join(cells) + f" | {'yes' if entry['passed'] else 'no'} |")
    lines.append("")
    lines.append("## Caveats")
    lines.append("")
    for caveat in card["caveats"]:
        lines.append(f"- {caveat}")
    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", type=Path, default=None,
                        help="private runs/code_royale directory with recorded live screens")
    parser.add_argument("--sim", type=Path, default=DEFAULT_SIM)
    parser.add_argument("--panel", type=Path, default=DEFAULT_PANEL)
    parser.add_argument("--seeds", type=Path, default=DEFAULT_SEEDS)
    parser.add_argument("--opponents", default=",".join(DEFAULT_OPPONENTS))
    parser.add_argument("--out", type=Path, default=BUILD / "scorecard.json")
    parser.add_argument("--markdown", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=min(10, os.cpu_count() or 1))
    parser.add_argument("--ladder-seeds", type=int, default=8)
    parser.add_argument("--skip-ladder", action="store_true")
    args = parser.parse_args()

    seeds = load_seeds(args.seeds)
    seats = [0, 1]
    opponents = [name.strip() for name in args.opponents.split(",") if name.strip()]
    if not opponents:
        raise SystemExit("at least one panel opponent is required")
    empress_proxies = [name for name in opponents if name in EMPRESS_PROXY_NAMES]
    if not empress_proxies:
        empress_proxies = opponents[:1]

    bins = compile_targets(args.sim, args.panel)

    policies = ["cr005", "cr006", "cr007", "cr008", "cr009"]
    sim_jobs = make_sim_jobs(seeds, seats, opponents, policies)
    sim_rows = run_jobs(bins["ladder"], sim_jobs, args.workers)
    summaries = build_policy_summaries(sim_rows, seeds, seats, opponents, empress_proxies)

    # Remove private helper entries before serializing summaries.
    development_controls = {}
    for policy in policies:
        summary = dict(summaries[policy])
        summary.pop("base_map", None)
        development_controls[policy] = summary

    mirror_data = None
    mirror_metadata = None
    if args.runs_dir is not None:
        mirror_metadata, mirror_data = run_replay_mirror(bins["mirror"], args.runs_dir)
    physics_section = build_physics_section(mirror_data)
    live_reference = load_live_reference()
    anti_mirage = build_anti_mirage(development_controls, live_reference, opponents)

    ladder_seeds = seeds[: max(1, min(args.ladder_seeds, len(seeds)))]
    if args.skip_ladder:
        ladder_section = {
            "status": "FAIL",
            "reasons": ["historical ladder check skipped"],
            "expected_order": " > ".join(HISTORICAL_ORDER),
            "observed_order": [],
            "monotonic_strict": False,
            "n_layouts": len(ladder_seeds),
            "seats": seats,
            "opponents": opponents,
            "scores": {},
            "summaries": {},
        }
    else:
        ladder_jobs = []
        stdio_labels = {}
        for label, source, output_label in HISTORICAL:
            executable = bins["historical"][output_label]
            key = str(executable.resolve())
            stdio_labels[key] = output_label
            for seed in ladder_seeds:
                for seat in seats:
                    for opponent in opponents:
                        ladder_jobs.append(
                            f"{seed} {seat} {opponent} stdio:{key} gold\n"
                        )
        ladder_rows = run_jobs(bins["ladder"], ladder_jobs, args.workers, stdio_labels)
        ladder_section = build_ladder_section(ladder_rows, ladder_seeds, seats, opponents)

    wave2_gates = build_wave2_gates(development_controls)

    statuses = [
        physics_section["status"],
        anti_mirage["status"],
        ladder_section["status"],
    ]
    if "FAIL" in statuses:
        trust_verdict = "FAIL"
    elif "WARN" in statuses:
        trust_verdict = "WARN"
    else:
        trust_verdict = "PASS"
    trust_reasons = []
    for name, section in (
        ("physics_fidelity", physics_section),
        ("anti_mirage", anti_mirage),
        ("ladder_monotonicity", ladder_section),
    ):
        if section["status"] != "PASS":
            trust_reasons.append(f"{name}: {section['status']}")
        for reason in section.get("reasons", []):
            trust_reasons.append(f"{name}: {reason}")
    if not trust_reasons and trust_verdict == "PASS":
        trust_reasons = ["all simulation, anti-mirage and ladder criteria passed"]

    card = {
        "schema": "cr010-calibration-scorecard-v1",
        "stack": {
            "sim": display_path(args.sim),
            "panel": display_path(args.panel),
            "seeds": display_path(args.seeds),
            "layout_count": len(seeds),
            "seats": seats,
            "opponents": opponents,
            "empress_proxies": empress_proxies,
        },
        "evidence": {
            "live_replays_available": mirror_data is not None,
            "live_replay_games": mirror_metadata["games"] if mirror_metadata else 0,
            "live_replay_pairs": mirror_metadata["pairs"] if mirror_metadata else 0,
            "published_live_reference": ["CR-007.paired.json", "CR-008.paired.json"],
        },
        "trust": {
            "verdict": trust_verdict,
            "reasons": trust_reasons,
            "sections": {
                "physics_fidelity": physics_section["status"],
                "anti_mirage": anti_mirage["status"],
                "ladder_monotonicity": ladder_section["status"],
            },
        },
        "physics_fidelity": physics_section,
        "anti_mirage": anti_mirage,
        "ladder_monotonicity": ladder_section,
        "development_controls": development_controls,
        "live_reference": live_reference,
        "replay_mirror": mirror_data,
        "wave2_gates": wave2_gates,
        "caveats": [
            "Layout intervals and panel means cover only the supplied deterministic fixture matrix; simulator physics and opponent-panel composition uncertainty are outside them.",
            "Open-loop replay mirror playback does not react to the evaluated bot's deviations; a matched high correlation is necessary evidence, not proof of reactive or counterfactual fidelity.",
            "Recorded live replays are diagnostic data, not a fresh held-out evaluation set; do not tune candidate constants directly on them.",
            "Anti-mirage thresholds target observed direction and false-positive inflation of the two failed Gold screens; they are guardrails, not a guarantee against novel strategy exploits.",
            "Wave-2 gates are non-compensatory: a candidate must clear the calibration precondition and every guardrail independently, regardless of average score or own-HP gains.",
        ],
    }
    sanitize_remove_forbidden(card)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(card, indent=2, allow_nan=False) + "\n")
    markdown = render_markdown(card)
    if args.markdown is not None:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(markdown)
    print(markdown)


if __name__ == "__main__":
    main()
