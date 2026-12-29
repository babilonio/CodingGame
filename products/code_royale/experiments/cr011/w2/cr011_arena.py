#!/usr/bin/env python3
"""CR-011 Wave 2 unified arena, historical control audit, and negative controls.

Built directly on the game-agnostic ``factory.arena`` core. Uses ONLY the
requested split (default ``calibration.seeds``); never reads ``dev.seeds``
during calibration or touches ``cr010/holdout.seeds``.
"""
from __future__ import annotations

import argparse
import hashlib
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
CR011 = HERE.parent
ROOT = HERE.parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from factory.arena import (  # noqa: E402
    STRICT,
    GateSpec,
    MatrixSpec,
    SplitRegistry,
    compute_cpp_manifest,
    ensure_verified_binary,
    evaluate_gates,
    leave_family_out,
    load_verified_matrix,
    paired_comparison,
    parse_matrix_csv,
    sanitized_json,
    save_matrix_with_sidecar,
    validate_matrix,
    verify_negative_controls,
    verify_splits,
)

W0_CONTRACTS = CR011 / "w0" / "contracts"
CALIBRATION_SEEDS = W0_CONTRACTS / "calibration.seeds"
DEV_SEEDS = W0_CONTRACTS / "dev.seeds"
SPENT_SPLITS = W0_CONTRACTS / "spent_splits.json"
BUILD_DIR = ROOT / "build" / "cr011" / "w2"
RUNS_DIR = ROOT / "runs" / "cr011" / "w2"
RUNNER_SRC = HERE / "arena_runner.cpp"
CONTROLS_SRC = W0_CONTRACTS / "controls.cpp"

PROFILES = ("gold", "converged", "drift_a", "drift_b")
PANEL_OPPONENTS = {
    "economic_double_punch": "economic_double_punch",
    "synchronized_producer": "synchronized_producer",
    "compact_fortress_boss": "boss_fortress",
    "independent_stress_boss": "boss_fortress",
    "delayed_forward": "delayed_forward",
    "aggressive_adaptive": "aggressive_adaptive",
    "heavy_defense": "heavy_defense",
}
H2H_OPPONENTS = {
    "ctrl_cr005": "ctrl_cr005",
    "ctrl_cr007": "ctrl_cr007",
    "ctrl_cr008": "ctrl_cr008",
    "ctrl_cr009": "ctrl_cr009",
    "ctrl_cr010": "ctrl_cr010",
}
RESISTANT_FAMILIES = ("economic_double_punch", "synchronized_producer", "heavy_defense")

METRIC_SCHEMA = {
    "exposed_turns": "count",
    "survived_horizon": "flag",
    "early_death": "flag",
    "late_death": "flag",
    "k_purchases": "count",
    "k_spawned": "count",
    "k_useful": "count",
    "k_damage": "count",
    "late_k_purchases": "count",
    "late_k_spawned": "count",
    "late_k_useful": "count",
    "late_k_damage": "count",
    "late_unproductive": "count",
    "giant_purchases": "count",
    "giant_tower_damage": "count",
    "pressure_active_turns": "count",
    "pressure_gap_turns": "count",
    "abandoned_projects": "count",
    "wasted_project_travel": "count",
    "repeated_failed_projects": "count",
    "raid_mine_losses": "count",
    "raid_recoveries": "count",
    "protected_income_turns": "count",
    "connected_defense_turns": "count",
    "unprotected_retreat_turns": "count",
}

HISTORICAL_CONTROLS = ("CR007", "CR008", "CR009", "CR010")
NEGATIVE_SPECS = (
    ("neg_no_late_train", ("late_k_useful_ratio_exposed", "late_k_damage_ratio_exposed")),
    ("neg_no_route_avoid", ("early_death_delta", "gold_gain")),
    ("neg_move_loop", ("repeated_failed_projects_delta", "wasted_travel_per_game_delta")),
    ("neg_siege_loop", ("repeated_failed_projects_delta", "wasted_travel_per_game_delta")),
    ("neg_no_double_punch", ("pressure_gap_delta", "gold_gain")),
    ("neg_fixed_heading_dodge", ("early_death_delta", "unprotected_retreat_delta")),
)


def hp_for_seed(seed: int) -> int:
    return 25 + 5 * ((((seed ^ 0x5DEECE66D) * 0x5DEECE66D + 11) % (1 << 48)) >> 44)


def hp_stratum(seed: int) -> str:
    hp = hp_for_seed(seed)
    if hp <= 45:
        return "low_25_45"
    if hp <= 70:
        return "mid_50_70"
    return "high_75_100"


def read_seeds(path: Path) -> list[int]:
    return [int(tok) for tok in path.read_text(encoding="utf-8").split()]


def layout_id_for(index: int, total: int) -> str:
    width = 3
    n = total
    while n >= 1000:
        width += 1
        n //= 10
    return f"L{index:0{width}d}"


def verify_split_integrity(split_name: str, seed_path: Path) -> list[int]:
    seeds = read_seeds(seed_path)
    reg = SplitRegistry(bits=48)
    entries = verify_splits({split_name: seeds}, registry=reg)
    spent = json.loads(SPENT_SPLITS.read_text(encoding="utf-8"))
    key = f"cr011/{split_name}"
    matches = [e for e in spent.get("allocated_splits", []) if e["name"] == key]
    if not matches:
        raise ValueError(f"split {key} missing from spent_splits.json")
    expected = matches[0]
    actual = entries[split_name]
    if actual["raw_sha256"] != expected["raw_sha256"]:
        raise ValueError(f"raw_sha256 mismatch for {key}")
    if actual["canonical_sha256"] != expected["effective48_sha256"]:
        raise ValueError(f"effective48_sha256 mismatch for {key}")
    return seeds


def cr011_row_validator(row, max_hp=100) -> bool:
    if max(row["own_score"], row["opp_score"]) > max_hp:
        raise ValueError("terminal HP exceeds starting HP")
    dead = row["own_score"] == 0
    if (row["early_death"] != (dead and row["turns"] <= 100)
            or row["late_death"] != (dead and row["turns"] > 100)
            or row["survived_horizon"] != (row["turns"] == 250 and row["own_score"] > 0)):
        raise ValueError("inconsistent life state")
    if row["turns"] < 250 and min(row["own_score"], row["opp_score"]) > 0:
        raise ValueError("unterminated game")
    for key in ("k_purchases", "k_spawned", "k_useful", "k_damage"):
        if row["late_" + key] > row[key]:
            raise ValueError("late count exceeds total")
    if not row["exposed_turns"] and any(row[k] for k in METRIC_SCHEMA if k.startswith("late_") and k != "late_death"):
        raise ValueError("late events without exposure")
    if not (1 <= row["turns"] <= 250):
        raise ValueError(f"turns out of range: {row['turns']}")
    if row["cand_faults"] == 0 and not (0 <= row["own_score"] <= 100):
        raise ValueError(f"own_score out of range: {row['own_score']}")
    if row["cand_faults"] == 1 and row["own_score"] != -1:
        raise ValueError("faulted candidate must have own_score == -1")
    if row["opp_faults"] == 0 and not (0 <= row["opp_score"] <= 100):
        raise ValueError(f"opp_score out of range: {row['opp_score']}")
    if row["opp_faults"] == 1 and row["opp_score"] != -1:
        raise ValueError("faulted opponent must have opp_score == -1")
    if row["exposed_turns"] != max(0, row["turns"] - 180):
        raise ValueError("exposed_turns inconsistent with turns")
    if not (row["k_useful"] <= row["k_spawned"] <= row["k_purchases"]):
        raise ValueError("invalid knight lifecycle counts")
    if not (row["late_k_useful"] <= row["late_k_spawned"]):
        raise ValueError("late_k_useful exceeds late_k_spawned")
    if row["repeated_failed_projects"] > 0 and row["abandoned_projects"] == 0:
        raise ValueError("repeated_failed_projects requires abandoned_projects > 0")
    return True


def make_spec(seeds: list[int], suite: str, profiles: tuple[str, ...]) -> MatrixSpec:
    total = len(seeds)
    layouts = {layout_id_for(i, total): hp_stratum(s) for i, s in enumerate(seeds)}
    hp = {layout_id_for(i, total): hp_for_seed(s) for i, s in enumerate(seeds)}
    opps = PANEL_OPPONENTS if suite == "panel" else H2H_OPPONENTS
    return MatrixSpec(
        layouts=layouts,
        opponents=opps,
        profiles=profiles,
        seats=(0, 1),
        metrics=METRIC_SCHEMA,
        score_order="higher",
        row_validator=lambda row: cr011_row_validator(row, hp[row["layout_id"]]),
    )


def ensure_runner(seed_file: Path, external=False) -> tuple[Path, str]:
    sources = (RUNNER_SRC, CONTROLS_SRC)
    flags = STRICT
    if external:
        flags += ('-DCR011_CANDIDATE_HEADER="../w3/adapter.hpp"',)
    manifest = compute_cpp_manifest(sources, seed_file=seed_file, flags=flags)
    path = BUILD_DIR / ("runner-" + manifest["sha256"][:16])
    binary = ensure_verified_binary(sources, path, seed_file=seed_file, flags=flags)
    if compute_cpp_manifest(sources, seed_file=seed_file, flags=flags) != manifest:
        raise RuntimeError("runner sources changed during build")
    return binary, manifest["sha256"]


def _run_shard(args: tuple[str, str, str, str, str, str, str]) -> str:
    binary, candidate, suite, profiles_csv, seed_path, shard, out_path = args
    cmd = [
        binary,
        "--candidate",
        candidate,
        "--suite",
        suite,
        "--profiles",
        profiles_csv,
        "--seeds",
        seed_path,
        "--shard",
        shard,
        "--output",
        out_path,
    ]
    subprocess.run(cmd, check=True)
    return out_path


def run_or_load_matrix(
    *,
    binary: Path,
    manifest_sha: str,
    candidate: str,
    suite: str,
    profiles: tuple[str, ...],
    split_name: str,
    seed_path: Path,
    seeds: list[int],
    workers: int,
    force: bool = False,
) -> list[dict]:
    spec = make_spec(seeds, suite, profiles)
    if candidate not in ("external", "CR005", *HISTORICAL_CONTROLS, *(n for n, _ in NEGATIVE_SPECS)):
        raise ValueError("unknown candidate")
    identity = [manifest_sha, candidate, suite, profiles, split_name,
                hashlib.sha256(seed_path.read_bytes()).hexdigest(), METRIC_SCHEMA]
    manifest_sha = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    prof_tag = "_".join(profiles)
    cache_path = RUNS_DIR / f"{split_name}__{suite}__{prof_tag}__{candidate}.csv"
    if not force and cache_path.exists():
        try:
            return load_verified_matrix(cache_path, spec, manifest_sha)
        except (OSError, ValueError):
            pass

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    n_workers = max(1, min(workers, len(seeds)))
    profiles_csv = ",".join(profiles)
    with TemporaryDirectory(dir=RUNS_DIR) as tmp:
        jobs = [
            (
                str(binary),
                candidate,
                suite,
                profiles_csv,
                str(seed_path),
                f"{i}/{n_workers}",
                str(Path(tmp) / f"shard_{i}.csv"),
            )
            for i in range(n_workers)
        ]
        if n_workers == 1:
            shard_paths = [_run_shard(jobs[0])]
        else:
            with ProcessPoolExecutor(max_workers=n_workers) as pool:
                shard_paths = list(pool.map(_run_shard, jobs))
        lines: list[str] = []
        for idx, sp in enumerate(shard_paths):
            text = Path(sp).read_text(encoding="utf-8").splitlines()
            if idx == 0:
                lines.extend(text)
            else:
                lines.extend(text[1:])
        rows = parse_matrix_csv("\n".join(lines) + "\n", spec)
    save_matrix_with_sidecar(cache_path, rows, spec, manifest_sha)
    return rows


def _frac_ratio(num: int, den: int) -> Fraction | None:
    return Fraction(num, den) if den > 0 else None


def _subset_score_delta(pairs: list[tuple[dict, dict]], pred) -> tuple[Fraction | None, Fraction | None]:
    sub = [(b, c) for b, c in pairs if pred(b, c)]
    if not sub:
        return None, None
    b_sum = sum(2 if b["score"] == "1" else 1 if b["score"] == "0.5" else 0 for b, _ in sub)
    c_sum = sum(2 if c["score"] == "1" else 1 if c["score"] == "0.5" else 0 for _, c in sub)
    denom = 2 * len(sub)
    return Fraction(c_sum, denom), Fraction(c_sum - b_sum, denom)


def _subset_mean_delta(pairs: list[tuple[dict, dict]], field: str, pred) -> Fraction | None:
    sub = [(b, c) for b, c in pairs if pred(b, c)]
    if not sub:
        return None
    return Fraction(sum(c[field] - b[field] for b, c in sub), len(sub))


def _subset_sum_delta(pairs: list[tuple[dict, dict]], field: str, pred) -> int:
    return sum(c[field] - b[field] for b, c in pairs if pred(b, c))


def compute_enriched_report(
    base_panel: list[dict],
    cand_panel: list[dict],
    spec_panel: MatrixSpec,
    base_h2h: list[dict] | None = None,
    cand_h2h: list[dict] | None = None,
    spec_h2h: MatrixSpec | None = None,
    *,
    resamples: int = 10000,
    rng_seed: int = 900996,
) -> dict:
    report = paired_comparison(base_panel, cand_panel, spec_panel, resamples=resamples, rng_seed=rng_seed)
    lfo = leave_family_out(base_panel, cand_panel, spec_panel, resamples=resamples, rng_seed=rng_seed)
    report["leave_family_out"] = lfo

    pairs = list(zip(validate_matrix(base_panel, spec_panel), validate_matrix(cand_panel, spec_panel), strict=True))
    gold_pairs = [(b, c) for b, c in pairs if b["profile"] == "gold"]
    conv_pairs = [(b, c) for b, c in pairs if b["profile"] == "converged"]
    da_pairs = [(b, c) for b, c in pairs if b["profile"] == "drift_a"]
    db_pairs = [(b, c) for b, c in pairs if b["profile"] == "drift_b"]

    gold_rep = report["profile"].get("gold")
    conv_rep = report["profile"].get("converged")
    da_rep = report["profile"].get("drift_a")
    db_rep = report["profile"].get("drift_b")

    # Boss family breakdown on Gold.
    boss_gold_score, boss_gold_gain = _subset_score_delta(gold_pairs, lambda b, _: b["family"] == "boss_fortress")
    _, boss_compact_gold_gain = _subset_score_delta(
        gold_pairs, lambda b, _: b["opponent"] == "compact_fortress_boss"
    )
    _, boss_stress_gold_gain = _subset_score_delta(
        gold_pairs, lambda b, _: b["opponent"] == "independent_stress_boss"
    )
    _, resistant_gold_gain = _subset_score_delta(gold_pairs, lambda b, _: b["family"] in RESISTANT_FAMILIES)

    # Worst family gain on Gold.
    family_gold_gains = {}
    for fam in sorted(set(spec_panel.opponents.values())):
        _, fam_gain = _subset_score_delta(gold_pairs, lambda b, _, f=fam: b["family"] == f)
        family_gold_gains[fam] = fam_gain
    worst_family_gold_gain = (
        min(v for v in family_gold_gains.values() if v is not None)
        if any(v is not None for v in family_gold_gains.values())
        else None
    )

    # Integer multiplicities match the family-balanced bootstrap. Keep
    # actual game counts for warnings, faults and absolute violations.
    eval_pairs = [pair for pair in gold_pairs
                  for _ in range(1 if pair[0]["family"] == "boss_fortress" else 2)]
    exposed = [(b, c) for b, c in eval_pairs if b["exposed_turns"]]
    common = [(b, c) for b, c in exposed if c["exposed_turns"]]
    full = [(b, c) for b, c in common if b["survived_horizon"] and c["survived_horizon"]]

    def retention(group):
        wins = [c for b, c in group if b["score"] == "1"]
        return _frac_ratio(sum(c["score"] == "1" for c in wins), len(wins))

    def rate_ratio(group, field):
        # Rates per exposed turn avoid punishing decisive early wins.
        return _frac_ratio(sum(c[field] for _, c in group) * sum(b["exposed_turns"] for b, _ in group),
                           sum(b[field] for b, _ in group) * sum(c["exposed_turns"] for _, c in group))

    late_k_useful_ratio = rate_ratio(exposed, "late_k_useful")
    late_k_damage_ratio = rate_ratio(exposed, "late_k_damage")

    # Metrics for plan gates & negative controls.
    metrics: dict[str, Fraction | int | None] = {
        "gold_gain": gold_rep["gain"] if gold_rep else None,
        "gold_lower": gold_rep["lower"] if gold_rep else None,
        "conv_gain": conv_rep["gain"] if conv_rep else None,
        "conv_lower": conv_rep["lower"] if conv_rep else None,
        "drift_a_gain": da_rep["gain"] if da_rep else None,
        "drift_b_gain": db_rep["gain"] if db_rep else None,
        "boss_gold_score": boss_gold_score,
        "boss_gold_gain": boss_gold_gain,
        "boss_compact_gold_gain": boss_compact_gold_gain,
        "boss_stress_gold_gain": boss_stress_gold_gain,
        "resistant_gold_gain": resistant_gold_gain,
        "worst_family_gold_gain": worst_family_gold_gain,
        "lfo_min_gain": min(v["gain"] for v in lfo.values()) if lfo else None,
        "win_retention_overall": retention(eval_pairs),
        "opp_hp_delta_overall": _subset_mean_delta(eval_pairs, "opp_score", lambda *_: True),
        "opp_hp_delta_boss": _subset_mean_delta(
            gold_pairs, "opp_score", lambda b, _: b["family"] == "boss_fortress"
        ),
        "early_death_delta": _subset_sum_delta(eval_pairs, "early_death", lambda *_: True),
        "late_k_useful_ratio_exposed": late_k_useful_ratio,
        "late_k_damage_ratio_exposed": late_k_damage_ratio,
        "repeated_failed_projects_delta": _subset_sum_delta(
            eval_pairs, "repeated_failed_projects", lambda *_: True
        ),
        "wasted_travel_per_game_delta": _subset_mean_delta(
            eval_pairs, "wasted_project_travel", lambda *_: True
        ),
        "pressure_gap_delta": _subset_mean_delta(eval_pairs, "pressure_gap_turns", lambda *_: True),
        "unprotected_retreat_delta": _subset_mean_delta(
            eval_pairs, "unprotected_retreat_turns", lambda *_: True
        ),
        "cand_warnings": sum(c["cand_warnings"] for _, c in pairs),
        "cand_faults": sum(c["cand_faults"] for _, c in pairs),
    }

    for name, group in (("all_baseline_exposed", exposed), ("common_surviving", common),
                        ("full_horizon_survivors", full)):
        metrics[name + "_weight"] = len(group)
        for field in ("late_k_useful", "late_k_damage"):
            metrics[name + "_" + field] = rate_ratio(group, field)
    for score, label in (("1", "wins"), ("0", "losses"), ("0.5", "draws")):
        metrics["pre181_" + label + "_weight"] = sum(
            not c["exposed_turns"] and c["score"] == score for _, c in exposed)
    metrics["pre181_loss_delta"] = sum(
        int(c["turns"] <= 180 and c["score"] == "0") -
        int(b["turns"] <= 180 and b["score"] == "0") for b, c in eval_pairs)
    metrics["seat1_early_delta"] = _subset_sum_delta(eval_pairs, "early_death", lambda b, _: b["seat"] == 1)
    metrics["low_early_delta"] = _subset_sum_delta(
        eval_pairs, "early_death", lambda b, _: spec_panel.layouts[b["layout_id"]] == "low_25_45")
    for fam in family_gold_gains:
        group = [(b, c) for b, c in gold_pairs if b["family"] == fam]
        metrics[fam + "_retention"] = retention(group)
        metrics[fam + "_hp_delta"] = _subset_mean_delta(group, "opp_score", lambda *_: True)
    metrics["travel_mean"] = _frac_ratio(sum(c["wasted_project_travel"] for _, c in eval_pairs), len(eval_pairs))
    h_pairs = []
    if base_h2h is not None and cand_h2h is not None and spec_h2h is not None:
        h_pairs = list(zip(validate_matrix(base_h2h, spec_h2h), validate_matrix(cand_h2h, spec_h2h), strict=True))
        for ctrl in H2H_OPPONENTS:
            sc, delta = _subset_score_delta(
                h_pairs, lambda b, _, cid=ctrl: b["opponent"] == cid and b["profile"] == "gold"
            )
            metrics[f"h2h_{ctrl}_gold_score"] = sc
            metrics[f"h2h_{ctrl}_gold_delta"] = delta

    metrics["cooldown_violations"] = sum(c["repeated_failed_projects"] for _, c in pairs + h_pairs)
    metrics["all_incidents"] = sum(row[field] for pair in pairs + h_pairs for row in pair
                                   for field in ("cand_warnings", "opp_warnings", "cand_faults", "opp_faults"))
    report["metrics"] = metrics
    return report


def release_gates(*, include_h2h: bool = True) -> tuple[GateSpec, ...]:
    gates = [
        GateSpec("gold_gain", "metrics.gold_gain", ">=", Fraction(8, 100), "FAIL"),
        GateSpec("gold_lower", "metrics.gold_lower", ">", Fraction(3, 100), "FAIL"),
        GateSpec("conv_gain", "metrics.conv_gain", ">=", Fraction(5, 100), "FAIL"),
        GateSpec("conv_lower", "metrics.conv_lower", ">", Fraction(0, 1), "FAIL"),
        GateSpec("drift_a_gain", "metrics.drift_a_gain", ">=", Fraction(2, 100), "FAIL"),
        GateSpec("drift_b_gain", "metrics.drift_b_gain", ">=", Fraction(2, 100), "FAIL"),
        GateSpec("boss_gold_score", "metrics.boss_gold_score", ">=", Fraction(55, 100), "FAIL"),
        GateSpec("boss_gold_gain", "metrics.boss_gold_gain", ">=", Fraction(5, 100), "FAIL"),
        GateSpec("boss_compact_gold_gain", "metrics.boss_compact_gold_gain", ">", Fraction(0, 1), "FAIL"),
        GateSpec("boss_stress_gold_gain", "metrics.boss_stress_gold_gain", ">", Fraction(0, 1), "FAIL"),
        GateSpec("resistant_gold_gain", "metrics.resistant_gold_gain", ">", Fraction(0, 1), "FAIL"),
        GateSpec("worst_family_gold_gain", "metrics.worst_family_gold_gain", ">=", Fraction(-2, 100), "FAIL"),
        GateSpec("lfo_min_gain", "metrics.lfo_min_gain", ">", Fraction(0, 1), "FAIL"),
        GateSpec("win_retention_overall", "metrics.win_retention_overall", ">=", Fraction(85, 100), "FAIL"),
        GateSpec("opp_hp_delta_overall", "metrics.opp_hp_delta_overall", "<=", Fraction(0, 1), "FAIL"),
        GateSpec("opp_hp_delta_boss", "metrics.opp_hp_delta_boss", "<=", Fraction(0, 1), "FAIL"),
        GateSpec("early_death_delta", "metrics.early_death_delta", "<=", Fraction(0, 1), "FAIL"),
        GateSpec("late_k_useful_ratio_exposed", "metrics.late_k_useful_ratio_exposed", ">=", Fraction(95, 100), "FAIL"),
        GateSpec("late_k_damage_ratio_exposed", "metrics.late_k_damage_ratio_exposed", ">=", Fraction(95, 100), "FAIL"),
        GateSpec("repeated_failed_projects_delta", "metrics.repeated_failed_projects_delta", "<=", Fraction(0, 1), "FAIL"),
        GateSpec("wasted_travel_per_game_delta", "metrics.wasted_travel_per_game_delta", "<=", Fraction(0, 1), "FAIL"),
        GateSpec("cand_warnings", "metrics.cand_warnings", "==", Fraction(0, 1), "FAIL"),
        GateSpec("cand_faults", "metrics.cand_faults", "==", Fraction(0, 1), "FAIL"),
    ]
    for fam in sorted(set(PANEL_OPPONENTS.values())):
        gates.append(GateSpec(fam + "_retention", "metrics." + fam + "_retention", ">=", Fraction(4, 5)))
        gates.append(GateSpec(fam + "_hp_delta", "metrics." + fam + "_hp_delta", "<=", 1))
    for name in ("seat1_early_delta", "low_early_delta", "pre181_loss_delta",
                 "cooldown_violations", "all_incidents"):
        gates.append(GateSpec(name, "metrics." + name, "<=", 0))
    gates.append(GateSpec("travel_mean", "metrics.travel_mean", "<=", 12))
    if include_h2h:
        gates.extend([
            GateSpec("h2h_cr005_gold_score", "metrics.h2h_ctrl_cr005_gold_score", ">=", Fraction(55, 100), "FAIL"),
            GateSpec("h2h_cr010_gold_score", "metrics.h2h_ctrl_cr010_gold_score", ">=", Fraction(52, 100), "FAIL"),
            GateSpec("h2h_cr007_gold_delta", "metrics.h2h_ctrl_cr007_gold_delta", ">=", Fraction(2, 100), "FAIL"),
            GateSpec("h2h_cr008_gold_delta", "metrics.h2h_ctrl_cr008_gold_delta", ">=", Fraction(2, 100), "FAIL"),
            GateSpec("h2h_cr009_gold_delta", "metrics.h2h_ctrl_cr009_gold_delta", ">=", Fraction(2, 100), "FAIL"),
        ])
    return tuple(gates)


def negative_control_gates() -> tuple[GateSpec, ...]:
    return (
        GateSpec("gold_gain", "metrics.gold_gain", ">=", Fraction(0, 1), "FAIL"),
        GateSpec("early_death_delta", "metrics.early_death_delta", "<=", Fraction(0, 1), "FAIL"),
        GateSpec("late_k_useful_ratio_exposed", "metrics.late_k_useful_ratio_exposed", ">=", Fraction(95, 100), "FAIL"),
        GateSpec("late_k_damage_ratio_exposed", "metrics.late_k_damage_ratio_exposed", ">=", Fraction(95, 100), "FAIL"),
        GateSpec("repeated_failed_projects_delta", "metrics.repeated_failed_projects_delta", "<=", Fraction(0, 1), "FAIL"),
        GateSpec("wasted_travel_per_game_delta", "metrics.wasted_travel_per_game_delta", "<=", Fraction(0, 1), "FAIL"),
        GateSpec("pressure_gap_delta", "metrics.pressure_gap_delta", "<=", Fraction(0, 1), "FAIL"),
        GateSpec("unprotected_retreat_delta", "metrics.unprotected_retreat_delta", "<=", Fraction(0, 1), "FAIL"),
    )


def _fmt_num(val) -> str | float | int | None:
    if val is None:
        return None
    if isinstance(val, Fraction):
        return round(float(val), 6)
    return val


def summarize_evaluation(label: str, report: dict, eval_result: dict, *, unlabeled: bool = False) -> dict:
    return {
        "label": label,
        "unlabeled_control": unlabeled,
        "verdict": eval_result["verdict"],
        "failed_gates": sorted(k for k, v in eval_result["gates"].items() if v["status"] != "PASS"),
        "metrics": {k: _fmt_num(v) for k, v in report["metrics"].items()},
        "overall": {
            "baseline_score": _fmt_num(report["overall"]["baseline_score"]),
            "candidate_score": _fmt_num(report["overall"]["candidate_score"]),
            "gain": _fmt_num(report["overall"]["gain"]),
            "lower": _fmt_num(report["overall"]["lower"]),
            "upper": _fmt_num(report["overall"]["upper"]),
            "retention_rate": _fmt_num(report["overall"]["retention_rate"]),
            "conversion_rate": _fmt_num(report["overall"]["conversion_rate"]),
        },
        "profile_gains": {
            p: {
                "baseline_score": _fmt_num(g["baseline_score"]),
                "candidate_score": _fmt_num(g["candidate_score"]),
                "gain": _fmt_num(g["gain"]),
                "lower": _fmt_num(g["lower"]),
                "upper": _fmt_num(g["upper"]),
            }
            for p, g in sorted(report["profile"].items())
        },
        "family_gains": {
            f: {
                "baseline_score": _fmt_num(g["baseline_score"]),
                "candidate_score": _fmt_num(g["candidate_score"]),
                "gain": _fmt_num(g["gain"]),
            }
            for f, g in sorted(report["family"].items())
        },
        "leave_family_out_gains": {
            f: _fmt_num(g["gain"]) for f, g in sorted(report["leave_family_out"].items())
        },
        "gates": {
            k: {
                "status": v["status"],
                "op": v["op"],
                "threshold": str(v["threshold"]),
                "value": None if v["value"] is None else str(v["value"]),
            }
            for k, v in sorted(eval_result["gates"].items())
        },
        "factory_sanitized": json.loads(sanitized_json({**report, **eval_result})),
    }


def cmd_calibrate(args: argparse.Namespace) -> int:
    seeds = verify_split_integrity("calibration", CALIBRATION_SEEDS)
    binary, manifest_sha = ensure_runner(CALIBRATION_SEEDS)
    spec_panel = make_spec(seeds, "panel", PROFILES)
    spec_h2h = make_spec(seeds, "h2h", PROFILES)

    base_panel = run_or_load_matrix(
        binary=binary, manifest_sha=manifest_sha, candidate="CR005", suite="panel",
        profiles=PROFILES, split_name="calibration", seed_path=CALIBRATION_SEEDS,
        seeds=seeds, workers=args.workers, force=args.force,
    )
    base_h2h = run_or_load_matrix(
        binary=binary, manifest_sha=manifest_sha, candidate="CR005", suite="h2h",
        profiles=PROFILES, split_name="calibration", seed_path=CALIBRATION_SEEDS,
        seeds=seeds, workers=args.workers, force=args.force,
    )

    # CR-005 baseline summary across panel families/profiles.
    baseline_profile_scores: dict[str, dict[str, float]] = {}
    for prof in PROFILES:
        sub = [r for r in base_panel if r["profile"] == prof]
        by_fam: dict[str, list[float]] = {}
        for r in sub:
            sc = 1.0 if r["score"] == "1" else 0.5 if r["score"] == "0.5" else 0.0
            by_fam.setdefault(r["family"], []).append(sc)
        fam_means = {f: round(sum(v) / len(v), 6) for f, v in sorted(by_fam.items())}
        fam_means["equal_family_mean"] = round(sum(fam_means.values()) / len(fam_means), 6)
        baseline_profile_scores[prof] = fam_means

    # Per-opponent score table on Gold for CR-005.
    cr005_opp_scores = {}
    for opp_id in sorted(PANEL_OPPONENTS):
        sub = [r for r in base_panel if r["profile"] == "gold" and r["opponent"] == opp_id]
        sc = sum(1.0 if r["score"] == "1" else 0.5 if r["score"] == "0.5" else 0.0 for r in sub) / len(sub)
        cr005_opp_scores[opp_id] = round(sc, 6)

    gates = release_gates(include_h2h=True)
    audits = {}
    for ctrl in HISTORICAL_CONTROLS:
        cp = run_or_load_matrix(
            binary=binary, manifest_sha=manifest_sha, candidate=ctrl, suite="panel",
            profiles=PROFILES, split_name="calibration", seed_path=CALIBRATION_SEEDS,
            seeds=seeds, workers=args.workers, force=args.force,
        )
        ch = run_or_load_matrix(
            binary=binary, manifest_sha=manifest_sha, candidate=ctrl, suite="h2h",
            profiles=PROFILES, split_name="calibration", seed_path=CALIBRATION_SEEDS,
            seeds=seeds, workers=args.workers, force=args.force,
        )
        rep = compute_enriched_report(base_panel, cp, spec_panel, base_h2h, ch, spec_h2h)
        ev = evaluate_gates(rep, gates)
        audits[ctrl] = summarize_evaluation(ctrl, rep, ev, unlabeled=(ctrl == "CR009"))

    out = {
        "schema": "cr011-w2-control-audit-v1",
        "split": "calibration",
        "layouts": len(seeds),
        "profiles": list(PROFILES),
        "families": {f: sorted(k for k, v in PANEL_OPPONENTS.items() if v == f)
                     for f in sorted(set(PANEL_OPPONENTS.values()))},
        "runner_manifest_sha256": manifest_sha,
        "cr005_baseline": {
            "equal_family_profile_scores": baseline_profile_scores,
            "gold_by_opponent": cr005_opp_scores,
            "warnings": sum(r["cand_warnings"] for r in base_panel + base_h2h),
            "faults": sum(r["cand_faults"] for r in base_panel + base_h2h),
        },
        "controls": audits,
    }
    out_path = HERE / "control_audit.json"
    out_path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out_path.relative_to(ROOT)}")
    for ctrl in HISTORICAL_CONTROLS:
        a = audits[ctrl]
        print(
            f"{ctrl}: verdict={a['verdict']} gold_gain={a['metrics']['gold_gain']:+.4f} "
            f"conv_gain={a['metrics']['conv_gain']:+.4f} "
            f"boss_gold={a['metrics']['boss_gold_score']:.4f} "
            f"failed={a['failed_gates']}"
        )
    return 0


def cmd_negative_controls(args: argparse.Namespace) -> int:
    seeds = verify_split_integrity("calibration", CALIBRATION_SEEDS)
    binary, manifest_sha = ensure_runner(CALIBRATION_SEEDS)
    neg_profiles = ("gold",)
    spec_panel = make_spec(seeds, "panel", neg_profiles)
    base_panel = run_or_load_matrix(
        binary=binary, manifest_sha=manifest_sha, candidate="CR005", suite="panel",
        profiles=neg_profiles, split_name="calibration", seed_path=CALIBRATION_SEEDS,
        seeds=seeds, workers=args.workers, force=args.force,
    )
    gates = negative_control_gates()
    controls_payload = []
    details = {}
    for name, expected in NEGATIVE_SPECS:
        cp = run_or_load_matrix(
            binary=binary, manifest_sha=manifest_sha, candidate=name, suite="panel",
            profiles=neg_profiles, split_name="calibration", seed_path=CALIBRATION_SEEDS,
            seeds=seeds, workers=args.workers, force=args.force,
        )
        rep = compute_enriched_report(base_panel, cp, spec_panel, resamples=2000, rng_seed=900996)
        ev = evaluate_gates(rep, gates)
        controls_payload.append((name, expected, ev))
        details[name] = {
            "expected_failed_gates": list(expected),
            "verdict": ev["verdict"],
            "actual_failed_gates": sorted(k for k, v in ev["gates"].items() if v["status"] == "FAIL"),
            "metrics": {k: _fmt_num(v) for k, v in rep["metrics"].items()},
        }
    verified = verify_negative_controls(controls_payload)
    out = {
        "schema": "cr011-w2-negative-controls-v1",
        "split": "calibration",
        "profiles": list(neg_profiles),
        "layouts": len(seeds),
        "runner_manifest_sha256": manifest_sha,
        "verdict": verified["verdict"],
        "verification": verified["controls"],
        "details": details,
    }
    out_path = HERE / "negative_controls_report.json"
    out_path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out_path.relative_to(ROOT)} verdict={verified['verdict']}")
    for name, expected in NEGATIVE_SPECS:
        d = details[name]
        v = verified["controls"][name]
        print(
            f"{name}: status={v['status']} missed={v['missed']} "
            f"gold_gain={d['metrics']['gold_gain']:+.4f} "
            f"early_d={d['metrics']['early_death_delta']:+d} "
            f"late_u_r={d['metrics']['late_k_useful_ratio_exposed']} "
            f"rep_fail_d={d['metrics']['repeated_failed_projects_delta']:+d} "
            f"wasted_d={d['metrics']['wasted_travel_per_game_delta']:+.3f} "
            f"pgap_d={d['metrics']['pressure_gap_delta']:+.3f} "
            f"unprot_d={d['metrics']['unprotected_retreat_delta']:+.3f}"
        )
    return 0 if verified["verdict"] == "PASS" else 1


def cmd_evaluate(args: argparse.Namespace) -> int:
    seed_path = CALIBRATION_SEEDS if args.split == "calibration" else DEV_SEEDS
    seeds = verify_split_integrity(args.split, seed_path)
    binary, manifest_sha = ensure_runner(seed_path, args.candidate == "external")
    spec_panel = make_spec(seeds, "panel", PROFILES)
    spec_h2h = make_spec(seeds, "h2h", PROFILES)
    base_panel = run_or_load_matrix(
        binary=binary, manifest_sha=manifest_sha, candidate="CR005", suite="panel",
        profiles=PROFILES, split_name=args.split, seed_path=seed_path,
        seeds=seeds, workers=args.workers, force=args.force,
    )
    base_h2h = run_or_load_matrix(
        binary=binary, manifest_sha=manifest_sha, candidate="CR005", suite="h2h",
        profiles=PROFILES, split_name=args.split, seed_path=seed_path,
        seeds=seeds, workers=args.workers, force=args.force,
    )
    cand_panel = run_or_load_matrix(
        binary=binary, manifest_sha=manifest_sha, candidate=args.candidate, suite="panel",
        profiles=PROFILES, split_name=args.split, seed_path=seed_path,
        seeds=seeds, workers=args.workers, force=args.force,
    )
    cand_h2h = run_or_load_matrix(
        binary=binary, manifest_sha=manifest_sha, candidate=args.candidate, suite="h2h",
        profiles=PROFILES, split_name=args.split, seed_path=seed_path,
        seeds=seeds, workers=args.workers, force=args.force,
    )
    rep = compute_enriched_report(base_panel, cand_panel, spec_panel, base_h2h, cand_h2h, spec_h2h)
    ev = evaluate_gates(rep, release_gates(include_h2h=True))
    summary = summarize_evaluation(args.candidate, rep, ev, unlabeled=args.candidate == "CR009")
    summary.update(split=args.split, runner_manifest_sha256=manifest_sha, release_qualified=False)
    if args.candidate == "external":
        summary["standalone"] = json.loads(subprocess.check_output(
            [sys.executable, CR011 / "w3/verify.py"], text=True))
        if ensure_runner(seed_path, external=True)[1] != manifest_sha:
            raise RuntimeError("candidate changed during evaluation")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return {"PASS": 0, "FAIL": 1, "HOLD": 2}[ev["verdict"]]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("calibrate", "negative-controls"):
        p = sub.add_parser(name)
        p.add_argument("--workers", type=int, default=min(os.cpu_count() or 4, 8))
        p.add_argument("--force", action="store_true")
    ev = sub.add_parser("evaluate")
    ev.add_argument("--split", choices=("calibration", "dev"), required=True)
    ev.add_argument("--candidate", required=True)
    ev.add_argument("--workers", type=int, default=min(os.cpu_count() or 4, 8))
    ev.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    if args.cmd == "calibrate":
        return cmd_calibrate(args)
    if args.cmd == "negative-controls":
        return cmd_negative_controls(args)
    return cmd_evaluate(args)


if __name__ == "__main__":
    raise SystemExit(main())
