#!/usr/bin/env python3
"""CR-010 Wave 3 hardened canonical Two-Axis qualification scorer.

Offline only. Compiles ``two_axis_arena.cpp`` against a candidate header
(``-DCANDIDATE_HEADER=...``), evaluates the two-axis matrix under both
``gold`` and ``converged`` physics profiles, and emits a JSON scorecard plus
Markdown summary with 11 non-compensatory ANDed qualification gates.

Single candidate (qualification mode):
    python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
        --candidate products/code_royale/experiments/cr007/candidate.cpp \
        --label cr007 --out build/cr010_wave3/arena/score_cr007.json \
        --markdown build/cr010_wave3/arena/score_cr007.md

Dev exploration (same full 11 gates, screen diagnostics reported separately):
    python3 .../score_candidate.py --mode screen --candidate ... --label ...

Control audit (CR-005, CR-006, CR-007, CR-008, CR-009):
    python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
        --audit --out products/code_royale/experiments/cr010_wave3/arena/control_audit.json

All cached and fresh matrices are validated with the same exact-key check before
scoring. All gate comparisons use raw unrounded values. Missing or
zero-denominator groups fail closed.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import sys
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
ARENA_SOURCE = HERE / "two_axis_arena.cpp"
SCORE_SOURCE = Path(__file__).resolve()
SIM_HEADER = ROOT / "products/code_royale/experiments/cr008/sim.hpp"
CR008_PANEL = ROOT / "products/code_royale/experiments/cr008/panel.hpp"
CR009_PANEL = ROOT / "products/code_royale/experiments/cr009/panel.hpp"
DEFAULT_EMP_HEADER = ROOT / "products/code_royale/experiments/cr010_wave2/arena/empress_v2.hpp"
DEFAULT_EMP_NS = "cr010_v2"
DEFAULT_EMP_CLASS = "EmpressV2"
DEFAULT_EMP_NAME = "empress_v2"
DEFAULT_SEEDS = ROOT / "products/code_royale/experiments/cr009/dev.seeds"
BASELINE_SOURCE = ROOT / "products/code_royale/releases/42109365.cpp"
CR006_SOURCE = ROOT / "products/code_royale/experiments/cr006/candidate.cpp"
CR007_SOURCE = ROOT / "products/code_royale/experiments/cr007/candidate.cpp"
CR008_SOURCE = ROOT / "products/code_royale/experiments/cr008/candidate.cpp"
CR009_SOURCE = ROOT / "products/code_royale/experiments/cr009/candidate.cpp"
BUILD = ROOT / "build/cr010_wave3/arena"

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
DEFAULT_CHUNK_TIMEOUT = 120

# Canonical, single-source gate specification. Every threshold compared by
# evaluate_gates() comes from this object; comparisons are always on raw
# unrounded values.
GATE_SPEC: dict[str, Any] = {
    "schema": "cr010-wave3-gate-spec-v1",
    "policy": "non-compensatory: all 11 gates ANDed; missing/zero-denominator groups fail closed; raw values compared without rounding",
    "profiles": ["gold", "converged"],
    "seats": [0, 1],
    "panel": ["empress", "rampart", "grow", "wall", "blitz", "empress_v2"],
    "empress_proxies": ["empress", "empress_v2"],
    "non_boss": ["rampart", "grow", "wall", "blitz"],
    "axis2_refs": ["cr005", "cr007", "cr008", "cr009"],
    "hp_bands": [
        {"label": "25-45", "min": 25, "max": 45},
        {"label": "50-70", "min": 50, "max": 70},
        {"label": "75-100", "min": 75, "max": 100},
    ],
    "bootstrap": {
        "resamples": 10000,
        "rng_seed": 900996,
        "lower_index": 249,
        "upper_index": 9749,
        "statistic": "paired score difference per layout; resample whole layouts",
    },
    "overall_gain": {
        "profiles": {
            "gold": {
                "min_gain_pp": 5.0,
                "gain_strict": False,
                "ci95_lower_min_pp": 0.0,
                "ci95_lower_strict": True,
            },
            "converged": {
                "min_gain_pp": 0.0,
                "gain_strict": True,
                "ci95_lower_min_pp": 0.0,
                "ci95_lower_strict": True,
            },
        },
    },
    "direct_empress": {
        "opponent": "empress",
        "gold_min_score": 0.55,
        "score_strict": False,
        "gold_min_gain_pp": 3.0,
        "gold_gain_strict": False,
        "converged_min_gain_pp": 0.0,
        "converged_gain_strict": False,
    },
    "enemy_hp": {
        "profiles": ["gold", "converged"],
        "strict_max_hp": 0.0,
        "strict_scopes": ["overall", "direct_empress", "empress_proxies"],
        "marginal_max_hp": 1.0,
        "marginal_scopes": [
            "by_opponent",
            "by_seat",
            "by_hp_band",
            "pooled_non_boss",
        ],
    },
    "late_knights": {
        "profiles": ["gold", "converged"],
        "overall_min_ratio": 0.95,
        "subgroup_min_ratio": 0.90,
        "ratio_strict": False,
        "subgroup_scopes": [
            "direct_empress",
            "empress_proxies",
            "baseline_wins",
            "by_opponent",
            "by_seat",
            "by_hp_band",
            "pooled_non_boss",
        ],
    },
    "win_retention": {
        "profiles": ["gold", "converged"],
        "min_retention": 0.80,
        "retention_strict": False,
        "scopes": ["overall", "direct_empress"],
    },
    "survival": {
        "profiles": ["gold", "converged"],
        "early_deaths_max_increase": 0,
        "late_deaths_max_increase": 0,
        "own_hp_min_delta": 0.0,
        "own_hp_strict": False,
    },
    "production": {
        "profiles": ["gold", "converged"],
        "min_ratio": 0.95,
        "ratio_strict": False,
        "fields": {
            "mined_gold": "gold",
            "completed_batches": "batches",
            "knight_purchases": "knights",
            "knight_contacts": "hits",
        },
    },
    "subgroups": {
        "profiles": ["gold", "converged"],
        "min_gain_pp": -2.0,
        "gain_strict": False,
        "marginal_scopes": [
            "by_opponent",
            "by_seat",
            "by_hp_band",
            "pooled_non_boss",
        ],
    },
    "axis2_h2h": {
        "profiles": ["gold", "converged"],
        "vs_cr005_min_score": 0.50,
        "vs_cr005_score_strict": True,
        "vs_cr007_min_ratio_of_baseline": 1.0,
        "vs_cr007_ratio_strict": False,
    },
    "hygiene": {
        "profiles": ["gold", "converged"],
        "sources": ["candidate", "baseline"],
        "limits": {
            "cand_warnings": 0,
            "cand_faults": 0,
            "opp_warnings": 0,
            "opp_faults": 0,
        },
    },
    "matrix_integrity": {
        "require_exact_keys": True,
        "require_unique_layouts": True,
        "require_nonempty_groups": True,
        "require_positive_reference_denominators": True,
    },
}

GATE_ORDER = [
    "overall_gain",
    "direct_empress",
    "enemy_hp",
    "late_knights",
    "win_retention",
    "survival",
    "production",
    "subgroups",
    "axis2_h2h",
    "hygiene",
    "matrix_integrity",
]

ARENA_FIELDS = [
    "seed",
    "seat",
    "axis",
    "opponent",
    "profile",
    "turns",
    "own_hp",
    "enemy_hp",
    "score",
    "early",
    "late",
    "late_k",
    "late_requests",
    "knights",
    "giants",
    "archers",
    "orders",
    "batches",
    "gold",
    "hits",
    "giant_tower_hits",
    "builds_mine",
    "builds_tower",
    "builds_bar_k",
    "builds_bar_g",
    "repairs",
    "travels",
    "idle_cash_turns",
    "cand_warnings",
    "cand_faults",
    "opp_warnings",
    "opp_faults",
]
STRING_FIELDS = {"opponent", "profile"}
FLOAT_FIELDS = {"score"}
INT_FIELDS = set(ARENA_FIELDS) - STRING_FIELDS - FLOAT_FIELDS

CONTROLS = [
    ("cr005", "products/code_royale/releases/42109365.cpp"),
    ("cr006", "products/code_royale/experiments/cr006/candidate.cpp"),
    ("cr007", "products/code_royale/experiments/cr007/candidate.cpp"),
    ("cr008", "products/code_royale/experiments/cr008/candidate.cpp"),
    ("cr009", "products/code_royale/experiments/cr009/candidate.cpp"),
]


def mean_or_none(values):
    values = list(values)
    if not values:
        return None
    return sum(values) / len(values)


def finite_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def ge_threshold(value, threshold, strict: bool) -> bool:
    if not finite_number(value) or not finite_number(threshold):
        return False
    if strict:
        return float(value) > float(threshold)
    return float(value) >= float(threshold)


def le_threshold(value, threshold, strict: bool = False) -> bool:
    if not finite_number(value) or not finite_number(threshold):
        return False
    if strict:
        return float(value) < float(threshold)
    return float(value) <= float(threshold)


def display_path(path: Path) -> str:
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return os.path.relpath(str(resolved), str(ROOT.resolve())).replace(os.sep, "/")


def sha256_path(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hp_for_seed(seed: int) -> int:
    return 25 + 5 * ((((seed ^ 0x5DEECE66D) * 0x5DEECE66D + 11) % (1 << 48)) >> 44)


def panel_for(empress_name: str) -> list[str]:
    return ["empress", "rampart", "grow", "wall", "blitz", empress_name]


def proxies_for(empress_name: str) -> list[str]:
    return ["empress", empress_name]


def non_boss_for() -> list[str]:
    return ["rampart", "grow", "wall", "blitz"]


def load_seeds(path: Path) -> list[int]:
    tokens = Path(path).read_text(encoding="utf-8").split()
    if not tokens:
        raise ValueError(f"empty seeds file: {display_path(path)}")
    seeds: list[int] = []
    seen: dict[int, int] = {}
    for index, token in enumerate(tokens):
        if not re.fullmatch(r"-?[0-9]+", token):
            raise ValueError(
                f"invalid seed token {token!r} at position {index} in {display_path(path)}"
            )
        value = int(token)
        if value in seen:
            raise ValueError(
                f"duplicate seed {value} in {display_path(path)} "
                f"(positions {seen[value]} and {index})"
            )
        seen[value] = index
        seeds.append(value)
    return seeds


def seeds_info_for(seeds_path: Path, seeds: list[int]) -> dict[str, Any]:
    return {
        "source": display_path(seeds_path),
        "sha256": sha256_path(seeds_path),
        "count": len(seeds),
        "layouts": len(set(seeds)),
        "unique": len(seeds) == len(set(seeds)),
        "seats": list(GATE_SPEC["seats"]),
    }


def row_key(row: dict[str, Any]) -> tuple:
    return (
        row["seed"],
        row["seat"],
        row["axis"],
        row["opponent"],
        row["profile"],
    )


def expected_keys(
    seeds,
    panel=None,
    axis2_refs=None,
    profiles=None,
    seats=None,
) -> set[tuple]:
    panel = list(GATE_SPEC["panel"] if panel is None else panel)
    axis2_refs = list(GATE_SPEC["axis2_refs"] if axis2_refs is None else axis2_refs)
    profiles = list(GATE_SPEC["profiles"] if profiles is None else profiles)
    seats = list(GATE_SPEC["seats"] if seats is None else seats)
    keys: set[tuple] = set()
    for profile in profiles:
        for opponent in panel:
            for seed in seeds:
                for seat in seats:
                    keys.add((seed, seat, 1, opponent, profile))
    for profile in profiles:
        for ref in axis2_refs:
            for seed in seeds:
                for seat in seats:
                    keys.add((seed, seat, 2, ref, profile))
    return keys


def build_jobs(seeds, panel=None, axis2_refs=None, profiles=None, seats=None) -> list[str]:
    panel = list(GATE_SPEC["panel"] if panel is None else panel)
    axis2_refs = list(GATE_SPEC["axis2_refs"] if axis2_refs is None else axis2_refs)
    profiles = list(GATE_SPEC["profiles"] if profiles is None else profiles)
    seats = list(GATE_SPEC["seats"] if seats is None else seats)
    jobs: list[str] = []
    for profile in profiles:
        for opponent in panel:
            for seed in seeds:
                for seat in seats:
                    jobs.append(f"1 {seed} {seat} {opponent} {profile}\n")
    for profile in profiles:
        for ref in axis2_refs:
            for seed in seeds:
                for seat in seats:
                    jobs.append(f"2 {seed} {seat} {ref} {profile}\n")
    return jobs


def parse_rows(text: str) -> list[dict[str, Any]]:
    reader = csv.reader(io.StringIO(text), strict=True)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise ValueError("empty arena CSV output") from exc
    if header != ARENA_FIELDS:
        raise ValueError(
            "arena CSV schema mismatch: expected header "
            f"{ARENA_FIELDS!r}, got {header!r}"
        )
    rows: list[dict[str, Any]] = []
    for line_no, raw in enumerate(reader, start=2):
        if len(raw) != len(ARENA_FIELDS):
            raise ValueError(
                f"arena CSV schema error at line {line_no}: expected "
                f"{len(ARENA_FIELDS)} fields, got {len(raw)}"
            )
        row: dict[str, Any] = {}
        for field, value in zip(ARENA_FIELDS, raw):
            if field in STRING_FIELDS:
                if value == "":
                    raise ValueError(
                        f"arena CSV schema error at line {line_no}: empty {field}"
                    )
                row[field] = value
            elif field in FLOAT_FIELDS:
                try:
                    parsed = float(value)
                except ValueError as exc:
                    raise ValueError(
                        f"arena CSV schema error at line {line_no}: invalid float "
                        f"{value!r} for {field}"
                    ) from exc
                if not math.isfinite(parsed):
                    raise ValueError(
                        f"arena CSV schema error at line {line_no}: non-finite {field}"
                    )
                row[field] = parsed
            else:
                if not re.fullmatch(r"-?[0-9]+", value):
                    raise ValueError(
                        f"arena CSV schema error at line {line_no}: invalid integer "
                        f"{value!r} for {field}"
                    )
                row[field] = int(value)
        if row["seat"] not in GATE_SPEC["seats"]:
            raise ValueError(
                f"arena CSV schema error at line {line_no}: invalid seat {row['seat']}"
            )
        if row["axis"] not in (1, 2):
            raise ValueError(
                f"arena CSV schema error at line {line_no}: invalid axis {row['axis']}"
            )
        if row["profile"] not in GATE_SPEC["profiles"]:
            raise ValueError(
                f"arena CSV schema error at line {line_no}: invalid profile "
                f"{row['profile']}"
            )
        if row["score"] not in (0.0, 0.5, 1.0):
            raise ValueError(
                f"arena CSV schema error at line {line_no}: invalid score "
                f"{row['score']}"
            )
        if row["early"] not in (0, 1) or row["late"] not in (0, 1):
            raise ValueError(
                f"arena CSV schema error at line {line_no}: invalid early/late flag"
            )
        if row["cand_faults"] not in (0, 1) or row["opp_faults"] not in (0, 1):
            raise ValueError(
                f"arena CSV schema error at line {line_no}: invalid fault flag"
            )
        for nonneg in (
            "turns",
            "late_k",
            "late_requests",
            "knights",
            "giants",
            "archers",
            "orders",
            "batches",
            "gold",
            "hits",
            "giant_tower_hits",
            "builds_mine",
            "builds_tower",
            "builds_bar_k",
            "builds_bar_g",
            "repairs",
            "travels",
            "idle_cash_turns",
            "cand_warnings",
            "opp_warnings",
        ):
            if row[nonneg] < 0:
                raise ValueError(
                    f"arena CSV schema error at line {line_no}: negative {nonneg}"
                )
        rows.append(row)
    return rows


def rows_to_csv(rows) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf, fieldnames=ARENA_FIELDS, lineterminator="\n", extrasaction="raise"
    )
    writer.writeheader()
    for row in rows:
        converted = {}
        for field in ARENA_FIELDS:
            value = row[field]
            if field == "score":
                if value == 0.0:
                    value = "0"
                elif value == 1.0:
                    value = "1"
                else:
                    value = "0.5"
            converted[field] = value
        writer.writerow(converted)
    return buf.getvalue()


def validate_matrix(
    rows,
    seeds,
    *,
    label: str = "matrix",
    panel=None,
    axis2_refs=None,
    profiles=None,
    seats=None,
) -> list[dict[str, Any]]:
    if not seeds:
        raise ValueError(f"{label}: empty seed list")
    if len(seeds) != len(set(seeds)):
        raise ValueError(f"{label}: duplicate layouts in seed list")
    expected = expected_keys(seeds, panel, axis2_refs, profiles, seats)
    seen: set[tuple] = set()
    for index, row in enumerate(rows):
        try:
            key = row_key(row)
        except (KeyError, TypeError) as exc:
            raise ValueError(f"{label}: malformed row at index {index}") from exc
        if key in seen:
            raise ValueError(f"{label}: duplicate row key {key}")
        seen.add(key)
    missing = expected - seen
    extra = seen - expected
    if missing or extra:
        missing_sample = sorted(missing)[:3]
        extra_sample = sorted(extra)[:3]
        raise ValueError(
            f"{label}: matrix key mismatch: expected={len(expected)} "
            f"actual={len(seen)} missing={len(missing)} extra={len(extra)} "
            f"missing_sample={missing_sample} extra_sample={extra_sample}"
        )
    if len(rows) != len(expected):
        raise ValueError(
            f"{label}: row count mismatch expected={len(expected)} actual={len(rows)}"
        )
    return sorted(rows, key=row_key)


def manifest_for(
    role_paths,
    seeds_path: Path,
    empress_header: Path,
) -> dict[str, Any]:
    base_roles = [
        ("arena_source", ARENA_SOURCE),
        ("sim_header", SIM_HEADER),
        ("cr008_panel", CR008_PANEL),
        ("cr009_panel", CR009_PANEL),
        ("independent_empress_header", Path(empress_header)),
        ("baseline_source", BASELINE_SOURCE),
        ("axis2_ref_cr005", BASELINE_SOURCE),
        ("axis2_ref_cr007", CR007_SOURCE),
        ("axis2_ref_cr008", CR008_SOURCE),
        ("axis2_ref_cr009", CR009_SOURCE),
        ("scorer_source", SCORE_SOURCE),
        ("seeds_file", Path(seeds_path)),
    ]
    all_roles = base_roles + list(role_paths)
    by_path: dict[str, dict[str, Any]] = {}
    for role, path in all_roles:
        resolved = Path(path).resolve()
        if not resolved.is_file():
            raise ValueError(f"missing dependency for {role}: {display_path(resolved)}")
        display = display_path(resolved)
        entry = by_path.setdefault(
            display,
            {
                "path": display,
                "sha256": sha256_path(resolved),
                "roles": [],
            },
        )
        if role not in entry["roles"]:
            entry["roles"].append(role)
    files = [by_path[key] for key in sorted(by_path)]
    digest = hashlib.sha256()
    digest.update(b"cr010-wave3-dependency-manifest-v1\n")
    for entry in files:
        digest.update(entry["path"].encode("utf-8"))
        digest.update(b"\0")
        digest.update(entry["sha256"].encode("ascii"))
        digest.update(b"\n")
    digest.update(
        b"CXX=" + json.dumps(CXX, separators=(",", ":")).encode("utf-8") + b"\n"
    )
    return {
        "schema": "cr010-wave3-dependency-manifest-v1",
        "compiler_flags": list(CXX),
        "files": files,
        "sha256": digest.hexdigest(),
    }


def compile_arena(
    candidate: Path,
    tag: str,
    manifest: dict[str, Any],
    build_dir: Path | None = None,
    *,
    empress_header: Path | None = None,
    empress_ns: str = DEFAULT_EMP_NS,
    empress_class: str = DEFAULT_EMP_CLASS,
    empress_name: str = DEFAULT_EMP_NAME,
) -> Path:
    build_dir = BUILD if build_dir is None else Path(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    empress_header = DEFAULT_EMP_HEADER if empress_header is None else Path(empress_header)
    key_material = "\0".join(
        [
            manifest["sha256"],
            tag,
            display_path(candidate),
            display_path(empress_header),
            empress_ns,
            empress_class,
            empress_name,
        ]
    )
    key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()[:16]
    binary = build_dir / f"arena_{tag}_{key}"
    if binary.is_file():
        return binary
    cmd = [
        *CXX,
        f"-DCANDIDATE_HEADER={json.dumps(str(Path(candidate).resolve()))}",
    ]
    if Path(empress_header).resolve() != DEFAULT_EMP_HEADER.resolve():
        quoted = json.dumps(str(Path(empress_header).resolve()))
        cmd.extend(
            [
                f"-DIND_EMPREss_HEADER={quoted}",
                f"-DIND_EMPRESS_HEADER={quoted}",
            ]
        )
    if empress_ns != DEFAULT_EMP_NS:
        cmd.extend(
            [
                f"-DIND_EMPREss_NS={empress_ns}",
                f"-DIND_EMPRESS_NS={empress_ns}",
            ]
        )
    if empress_class != DEFAULT_EMP_CLASS:
        cmd.extend(
            [
                f"-DIND_EMPREss_CLASS={empress_class}",
                f"-DIND_EMPRESS_CLASS={empress_class}",
            ]
        )
    if empress_name != DEFAULT_EMP_NAME:
        quoted = json.dumps(empress_name)
        cmd.extend(
            [
                f"-DIND_EMPREss_NAME={quoted}",
                f"-DIND_EMPRESS_NAME={quoted}",
            ]
        )
    cmd.extend([str(ARENA_SOURCE), "-o", str(binary)])
    subprocess.run(cmd, check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
    return binary


def run_chunk(binary: Path, chunk, timeout: int) -> list[dict[str, Any]]:
    try:
        proc = subprocess.run(
            [str(binary)],
            input="".join(chunk),
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
            cwd=ROOT,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(
            f"arena chunk timed out after {timeout}s (binary={binary.name})"
        ) from exc
    if proc.returncode != 0:
        raise ValueError(
            f"arena chunk failed with exit code {proc.returncode}: "
            f"{proc.stderr.strip()}"
        )
    return parse_rows(proc.stdout)


def run_matrix(
    binary: Path,
    seeds,
    workers: int,
    *,
    label: str = "arena matrix",
    panel=None,
    axis2_refs=None,
    profiles=None,
    seats=None,
    chunk_timeout: int = DEFAULT_CHUNK_TIMEOUT,
) -> list[dict[str, Any]]:
    jobs = build_jobs(seeds, panel, axis2_refs, profiles, seats)
    chunk_size = 24
    chunks = [jobs[i : i + chunk_size] for i in range(0, len(jobs), chunk_size)]
    rows: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for part in pool.map(lambda c: run_chunk(binary, c, chunk_timeout), chunks):
            rows.extend(part)
    return validate_matrix(
        rows,
        seeds,
        label=label,
        panel=panel,
        axis2_refs=axis2_refs,
        profiles=profiles,
        seats=seats,
    )


def baseline_cache_path(
    seeds_path: Path,
    empress_header: Path,
    build_dir: Path | None = None,
) -> Path:
    build_dir = BUILD if build_dir is None else Path(build_dir)
    manifest = manifest_for(
        [("candidate_source", BASELINE_SOURCE)], seeds_path, empress_header
    )
    return build_dir / f"baseline_rows_{manifest['sha256'][:16]}.csv"


def load_or_run_baseline(
    seeds,
    seeds_path: Path,
    workers: int,
    *,
    refresh: bool = False,
    build_dir: Path | None = None,
    empress_header: Path | None = None,
    empress_ns: str = DEFAULT_EMP_NS,
    empress_class: str = DEFAULT_EMP_CLASS,
    empress_name: str = DEFAULT_EMP_NAME,
    panel=None,
    axis2_refs=None,
    profiles=None,
    seats=None,
    chunk_timeout: int = DEFAULT_CHUNK_TIMEOUT,
):
    build_dir = BUILD if build_dir is None else Path(build_dir)
    empress_header = DEFAULT_EMP_HEADER if empress_header is None else Path(empress_header)
    cache = baseline_cache_path(seeds_path, empress_header, build_dir)
    if cache.is_file() and not refresh:
        try:
            rows = parse_rows(cache.read_text(encoding="utf-8"))
            rows = validate_matrix(
                rows,
                seeds,
                label="cached baseline matrix",
                panel=panel,
                axis2_refs=axis2_refs,
                profiles=profiles,
                seats=seats,
            )
            return rows, cache
        except ValueError as exc:
            raise ValueError(f"invalid cached baseline matrix: {exc}") from exc
    manifest = manifest_for(
        [("candidate_source", BASELINE_SOURCE)], seeds_path, empress_header
    )
    binary = compile_arena(
        BASELINE_SOURCE,
        "baseline",
        manifest,
        build_dir=build_dir,
        empress_header=empress_header,
        empress_ns=empress_ns,
        empress_class=empress_class,
        empress_name=empress_name,
    )
    rows = run_matrix(
        binary,
        seeds,
        workers,
        label="baseline matrix",
        panel=panel,
        axis2_refs=axis2_refs,
        profiles=profiles,
        seats=seats,
        chunk_timeout=chunk_timeout,
    )
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(rows_to_csv(rows), encoding="utf-8")
    return rows, cache


def select_rows(rows, axis, profile=None, opponent=None):
    out = []
    for row in rows:
        if row["axis"] != axis:
            continue
        if profile is not None and row["profile"] != profile:
            continue
        if opponent is not None and row["opponent"] != opponent:
            continue
        out.append(row)
    return out


def stats(rows) -> dict[str, Any]:
    rows = list(rows)
    n = len(rows)
    numeric_fields = [
        "score",
        "own_hp",
        "enemy_hp",
        "knights",
        "giants",
        "archers",
        "orders",
        "batches",
        "gold",
        "hits",
        "giant_tower_hits",
        "late_k",
        "late_requests",
        "builds_mine",
        "builds_tower",
        "builds_bar_k",
        "builds_bar_g",
        "repairs",
        "travels",
        "idle_cash_turns",
    ]
    result: dict[str, Any] = {"n": n}
    for field in numeric_fields:
        result[field] = mean_or_none(r[field] for r in rows) if n else None
    result["early_deaths"] = sum(r["early"] for r in rows) if n else None
    result["late_deaths"] = sum(r["late"] for r in rows) if n else None
    result["cand_warnings"] = sum(r["cand_warnings"] for r in rows) if n else None
    result["cand_faults"] = sum(r["cand_faults"] for r in rows) if n else None
    result["opp_warnings"] = sum(r["opp_warnings"] for r in rows) if n else None
    result["opp_faults"] = sum(r["opp_faults"] for r in rows) if n else None
    result["wdl"] = (
        [
            sum(1 for r in rows if r["score"] == 1.0),
            sum(1 for r in rows if r["score"] == 0.5),
            sum(1 for r in rows if r["score"] == 0.0),
        ]
        if n
        else None
    )
    return result


def late_k_metrics(cand_rows, base_rows) -> dict[str, Any]:
    cand_map = {row_key(r): r for r in cand_rows}
    base_map = {row_key(r): r for r in base_rows}
    cand_keys = set(cand_map)
    base_keys = set(base_map)
    common = sorted(cand_keys & base_keys)
    matched = [
        key
        for key in common
        if base_map[key]["turns"] > 180 and cand_map[key]["turns"] > 180
    ]
    exp_c = sum(cand_map[key]["turns"] - 180 for key in matched)
    exp_b = sum(base_map[key]["turns"] - 180 for key in matched)
    late_c = sum(cand_map[key]["late_k"] for key in matched)
    late_b = sum(base_map[key]["late_k"] for key in matched)
    rate_c = late_c / exp_c if exp_c > 0 else None
    rate_b = late_b / exp_b if exp_b > 0 else None
    ratio = (
        rate_c / rate_b
        if rate_c is not None and rate_b is not None and rate_b > 0
        else None
    )
    req_c = sum(cand_map[key]["late_requests"] for key in matched)
    req_b = sum(base_map[key]["late_requests"] for key in matched)
    req_ratio = req_c / req_b if req_b > 0 else None
    fail_closed = not (
        len(common) == len(cand_keys) == len(base_keys)
        and len(matched) > 0
        and exp_c > 0
        and exp_b > 0
        and late_b > 0
        and rate_c is not None
        and rate_b is not None
        and rate_b > 0
        and ratio is not None
    )
    if fail_closed:
        ratio = None
    return {
        "n_candidate_rows": len(cand_keys),
        "n_baseline_rows": len(base_keys),
        "n_pairs": len(common),
        "missing_pairs": len(cand_keys ^ base_keys),
        "matched_t181_pairs": len(matched),
        "exposure_candidate": exp_c,
        "exposure_baseline": exp_b,
        "late_k_candidate": late_c,
        "late_k_baseline": late_b,
        "late_k_rate_candidate": rate_c,
        "late_k_rate_baseline": rate_b,
        "late_k_ratio": ratio,
        "late_requests_candidate": req_c,
        "late_requests_baseline": req_b,
        "late_requests_ratio": req_ratio,
        "fail_closed": bool(fail_closed),
    }


def summarize_scope(cand_rows, base_rows) -> dict[str, Any]:
    cand_rows = list(cand_rows)
    base_rows = list(base_rows)
    cand_map = {row_key(r): r for r in cand_rows}
    base_map = {row_key(r): r for r in base_rows}
    cand_keys = set(cand_map)
    base_keys = set(base_map)
    common = sorted(cand_keys & base_keys)
    paired_complete = bool(
        cand_rows
        and base_rows
        and len(cand_keys) == len(cand_rows)
        and len(base_keys) == len(base_rows)
        and cand_keys == base_keys
    )
    diffs = [cand_map[key]["score"] - base_map[key]["score"] for key in common]
    gain_pp = mean_or_none(diffs) * 100.0 if diffs else None
    enemy_diffs = [
        cand_map[key]["enemy_hp"] - base_map[key]["enemy_hp"] for key in common
    ]
    own_diffs = [
        cand_map[key]["own_hp"] - base_map[key]["own_hp"] for key in common
    ]
    enemy_hp_delta = mean_or_none(enemy_diffs)
    own_hp_delta = mean_or_none(own_diffs)
    cand_stats = stats(cand_rows)
    base_stats = stats(base_rows)
    base_win_keys = [key for key in common if base_map[key]["score"] == 1.0]
    kept = sum(1 for key in base_win_keys if cand_map[key]["score"] == 1.0)
    win_retention = kept / len(base_win_keys) if base_win_keys else None
    early_delta = (
        cand_stats["early_deaths"] - base_stats["early_deaths"]
        if cand_stats["early_deaths"] is not None
        and base_stats["early_deaths"] is not None
        else None
    )
    late_delta = (
        cand_stats["late_deaths"] - base_stats["late_deaths"]
        if cand_stats["late_deaths"] is not None
        and base_stats["late_deaths"] is not None
        else None
    )
    production: dict[str, Any] = {}
    for spec_name, row_field in GATE_SPEC["production"]["fields"].items():
        cmean = cand_stats[row_field]
        bmean = base_stats[row_field]
        ratio = (
            cmean / bmean
            if cmean is not None and bmean is not None and bmean > 0
            else None
        )
        production[spec_name] = {
            "field": row_field,
            "candidate_mean": cmean,
            "baseline_mean": bmean,
            "ratio": ratio,
        }
    return {
        "n": len(cand_rows),
        "n_baseline": len(base_rows),
        "n_pairs": len(common),
        "paired_complete": paired_complete,
        "score": cand_stats["score"],
        "baseline_score": base_stats["score"],
        "gain_pp": gain_pp,
        "own_hp": cand_stats["own_hp"],
        "baseline_own_hp": base_stats["own_hp"],
        "own_hp_delta": own_hp_delta,
        "enemy_hp": cand_stats["enemy_hp"],
        "baseline_enemy_hp": base_stats["enemy_hp"],
        "enemy_hp_delta": enemy_hp_delta,
        "early_deaths": cand_stats["early_deaths"],
        "baseline_early_deaths": base_stats["early_deaths"],
        "early_deaths_delta": early_delta,
        "late_deaths": cand_stats["late_deaths"],
        "baseline_late_deaths": base_stats["late_deaths"],
        "late_deaths_delta": late_delta,
        "baseline_wins": len(base_win_keys),
        "retained_baseline_wins": kept,
        "win_retention": win_retention,
        "production": production,
        "production_ratios": {
            name: entry["ratio"] for name, entry in production.items()
        },
        "late_training": late_k_metrics(cand_rows, base_rows),
        "candidate_stats": cand_stats,
        "baseline_stats": base_stats,
    }


def bootstrap_ci_pp(cand_rows, base_rows, seeds) -> list[float | None]:
    cfg = GATE_SPEC["bootstrap"]
    base_map = {row_key(r): r for r in base_rows}
    cand_map = {row_key(r): r for r in cand_rows}
    by_layout: dict[int, list[float]] = {seed: [] for seed in seeds}
    for row in cand_rows:
        seed = row["seed"]
        if seed not in by_layout:
            return [None, None]
        base = base_map.get(row_key(row))
        if base is not None:
            by_layout[seed].append(row["score"] - base["score"])
    if not seeds:
        return [None, None]
    values = []
    for seed in seeds:
        diffs = by_layout.get(seed, [])
        if not diffs:
            return [None, None]
        values.append(mean_or_none(diffs))
    if not values or len(cand_map) != len(base_map):
        return [None, None]
    rng = random.Random(cfg["rng_seed"])
    n = len(values)
    samples = []
    for _ in range(cfg["resamples"]):
        total = 0.0
        for _ in range(n):
            total += values[rng.randrange(n)]
        samples.append(total / n)
    samples.sort()
    lower = samples[cfg["lower_index"]] * 100.0
    upper = samples[cfg["upper_index"]] * 100.0
    return [lower, upper]


def summarize_axis1_profile(
    cand_rows,
    base_rows,
    seeds,
    *,
    panel=None,
    proxies=None,
    non_boss=None,
    hp_bands=None,
    seats=None,
) -> dict[str, Any]:
    panel = list(GATE_SPEC["panel"] if panel is None else panel)
    proxies = list(GATE_SPEC["empress_proxies"] if proxies is None else proxies)
    non_boss = list(GATE_SPEC["non_boss"] if non_boss is None else non_boss)
    hp_bands = list(GATE_SPEC["hp_bands"] if hp_bands is None else hp_bands)
    seats = list(GATE_SPEC["seats"] if seats is None else seats)

    def subset(rows, predicate):
        return [r for r in rows if predicate(r)]

    overall = summarize_scope(cand_rows, base_rows)
    lower, upper = bootstrap_ci_pp(cand_rows, base_rows, seeds)
    overall["ci95_lower_pp"] = lower
    overall["ci95_upper_pp"] = upper
    overall["bootstrap_resamples"] = GATE_SPEC["bootstrap"]["resamples"]

    by_opponent = {
        opp: summarize_scope(
            subset(cand_rows, lambda r, o=opp: r["opponent"] == o),
            subset(base_rows, lambda r, o=opp: r["opponent"] == o),
        )
        for opp in panel
    }
    direct_empress = by_opponent.get("empress") or summarize_scope([], [])
    empress_proxies = summarize_scope(
        subset(cand_rows, lambda r: r["opponent"] in proxies),
        subset(base_rows, lambda r: r["opponent"] in proxies),
    )
    independent_name = proxies[-1] if proxies else ""
    independent_empress = by_opponent.get(independent_name) or summarize_scope([], [])
    by_seat = {
        f"seat{seat}": summarize_scope(
            subset(cand_rows, lambda r, s=seat: r["seat"] == s),
            subset(base_rows, lambda r, s=seat: r["seat"] == s),
        )
        for seat in seats
    }
    by_hp_band = {}
    for band in hp_bands:
        label = band["label"]
        lo, hi = band["min"], band["max"]
        by_hp_band[label] = summarize_scope(
            subset(
                cand_rows,
                lambda r, l=lo, h=hi: l <= hp_for_seed(r["seed"]) <= h,
            ),
            subset(
                base_rows,
                lambda r, l=lo, h=hi: l <= hp_for_seed(r["seed"]) <= h,
            ),
        )
    pooled_non_boss = summarize_scope(
        subset(cand_rows, lambda r: r["opponent"] in non_boss),
        subset(base_rows, lambda r: r["opponent"] in non_boss),
    )

    marginal_records = {
        "by_opponent": by_opponent,
        "by_seat": by_seat,
        "by_hp_band": by_hp_band,
        "pooled_non_boss": pooled_non_boss,
    }
    all_marginal = (
        list(by_opponent.values())
        + list(by_seat.values())
        + list(by_hp_band.values())
        + [pooled_non_boss]
    )
    gains = [rec["gain_pp"] for rec in all_marginal]
    enemy_deltas = [rec["enemy_hp_delta"] for rec in all_marginal]
    worst_gain = (
        min(gains)
        if gains and all(g is not None for g in gains)
        else None
    )
    worst_enemy = (
        max(enemy_deltas)
        if enemy_deltas and all(v is not None for v in enemy_deltas)
        else None
    )

    base_win_keys = {row_key(r) for r in base_rows if r["score"] == 1.0}
    cand_win_rows = [r for r in cand_rows if row_key(r) in base_win_keys]
    base_win_rows = [r for r in base_rows if row_key(r) in base_win_keys]
    baseline_wins_late = late_k_metrics(cand_win_rows, base_win_rows)

    late_training = {
        "overall": overall["late_training"],
        "direct_empress": direct_empress["late_training"],
        "empress_proxies": empress_proxies["late_training"],
        "independent_empress": independent_empress["late_training"],
        "baseline_wins": baseline_wins_late,
        "by_opponent": {
            opp: rec["late_training"] for opp, rec in by_opponent.items()
        },
        "by_seat": {
            seat_name: rec["late_training"] for seat_name, rec in by_seat.items()
        },
        "by_hp_band": {
            label: rec["late_training"] for label, rec in by_hp_band.items()
        },
        "pooled_non_boss": pooled_non_boss["late_training"],
    }
    marginal_late_records = (
        list(late_training["by_opponent"].values())
        + list(late_training["by_seat"].values())
        + list(late_training["by_hp_band"].values())
        + [late_training["pooled_non_boss"]]
    )
    late_ratios = [rec["late_k_ratio"] for rec in marginal_late_records]
    late_training["worst_subgroup_ratio"] = (
        min(late_ratios)
        if late_ratios and all(v is not None for v in late_ratios)
        else None
    )

    return {
        "overall": overall,
        "direct_empress": direct_empress,
        "empress_proxies": empress_proxies,
        "independent_empress": independent_empress,
        "by_opponent": by_opponent,
        "by_seat": by_seat,
        "by_hp_band": by_hp_band,
        "pooled_non_boss": pooled_non_boss,
        "marginal": marginal_records,
        "worst_subgroup_gain_pp": worst_gain,
        "worst_subgroup_enemy_hp_delta": worst_enemy,
        "late_training": late_training,
    }


def points2(rows):
    wins = sum(1 for r in rows if r["score"] == 1.0)
    draws = sum(1 for r in rows if r["score"] == 0.5)
    return 2 * wins + draws, len(rows)


def summarize_axis2(cand_rows, base_rows, *, profiles=None, axis2_refs=None):
    profiles = list(GATE_SPEC["profiles"] if profiles is None else profiles)
    axis2_refs = list(GATE_SPEC["axis2_refs"] if axis2_refs is None else axis2_refs)
    result: dict[str, Any] = {}
    for profile in profiles:
        cand = select_rows(cand_rows, 2, profile)
        base = select_rows(base_rows, 2, profile)
        overall = summarize_scope(cand, base)
        by_ref = {
            ref: summarize_scope(
                [r for r in cand if r["opponent"] == ref],
                [r for r in base if r["opponent"] == ref],
            )
            for ref in axis2_refs
        }
        h2h: dict[str, Any] = {}
        for ref in axis2_refs:
            crow = [r for r in cand if r["opponent"] == ref]
            brow = [r for r in base if r["opponent"] == ref]
            cstats = stats(crow)
            bstats = stats(brow)
            cpts, cn = points2(crow)
            bpts, bn = points2(brow)
            cscore = cstats["score"]
            bscore = bstats["score"]
            h2h[ref] = {
                "n_candidate": cn,
                "n_baseline": bn,
                "sizes_equal": cn == bn,
                "candidate_score": cscore,
                "baseline_score": bscore,
                "candidate_points2": cpts,
                "baseline_points2": bpts,
                "gain_pp": (
                    (cscore - bscore) * 100.0
                    if cscore is not None and bscore is not None
                    else None
                ),
            }
        result[profile] = {
            "overall": overall,
            "by_reference": by_ref,
            "head_to_head": h2h,
        }
    return result


def hygiene_totals(rows) -> dict[str, Any]:
    rows = list(rows)
    return {
        "n_rows": len(rows),
        "cand_warnings": sum(r["cand_warnings"] for r in rows),
        "cand_faults": sum(r["cand_faults"] for r in rows),
        "opp_warnings": sum(r["opp_warnings"] for r in rows),
        "opp_faults": sum(r["opp_faults"] for r in rows),
    }


def compute_hygiene(cand_rows, base_rows, *, profiles=None, axes=(1, 2)):
    profiles = list(GATE_SPEC["profiles"] if profiles is None else profiles)

    def block(rows):
        out: dict[str, Any] = {"all": hygiene_totals(rows)}
        for profile in profiles:
            out[profile] = hygiene_totals(
                [r for r in rows if r["profile"] == profile]
            )
        for axis in axes:
            out[f"axis{axis}"] = hygiene_totals(
                [r for r in rows if r["axis"] == axis]
            )
        return out

    return {
        "candidate": block(cand_rows),
        "baseline": block(base_rows),
    }


def key_check(rows, expected: set[tuple]) -> dict[str, Any]:
    keys = [row_key(r) for r in rows]
    actual = set(keys)
    missing = expected - actual
    extra = actual - expected
    return {
        "n_rows": len(rows),
        "n_expected": len(expected),
        "unique_keys": len(actual),
        "duplicate_keys": len(keys) - len(actual),
        "missing_keys": len(missing),
        "extra_keys": len(extra),
        "exact": (
            not missing
            and not extra
            and len(keys) == len(expected)
            and len(keys) == len(actual)
        ),
    }


def compute_matrix_integrity(
    seeds,
    cand_rows,
    base_rows,
    *,
    panel=None,
    proxies=None,
    non_boss=None,
    hp_bands=None,
    axis2_refs=None,
    profiles=None,
    seats=None,
) -> dict[str, Any]:
    panel = list(GATE_SPEC["panel"] if panel is None else panel)
    proxies = list(GATE_SPEC["empress_proxies"] if proxies is None else proxies)
    non_boss = list(GATE_SPEC["non_boss"] if non_boss is None else non_boss)
    hp_bands = list(GATE_SPEC["hp_bands"] if hp_bands is None else hp_bands)
    axis2_refs = list(GATE_SPEC["axis2_refs"] if axis2_refs is None else axis2_refs)
    profiles = list(GATE_SPEC["profiles"] if profiles is None else profiles)
    seats = list(GATE_SPEC["seats"] if seats is None else seats)
    expected = expected_keys(seeds, panel, axis2_refs, profiles, seats)
    cand_check = key_check(cand_rows, expected)
    base_check = key_check(base_rows, expected)

    group_predicates: list[tuple[str, Any]] = []
    for profile in profiles:
        group_predicates.append(
            (
                f"axis1:{profile}:overall",
                lambda r, p=profile: r["axis"] == 1 and r["profile"] == p,
            )
        )
        for seat in seats:
            group_predicates.append(
                (
                    f"axis1:{profile}:seat:{seat}",
                    lambda r, p=profile, s=seat: r["axis"] == 1
                    and r["profile"] == p
                    and r["seat"] == s,
                )
            )
        for opp in panel:
            group_predicates.append(
                (
                    f"axis1:{profile}:opponent:{opp}",
                    lambda r, p=profile, o=opp: r["axis"] == 1
                    and r["profile"] == p
                    and r["opponent"] == o,
                )
            )
        for band in hp_bands:
            label, lo, hi = band["label"], band["min"], band["max"]
            group_predicates.append(
                (
                    f"axis1:{profile}:hp_band:{label}",
                    lambda r, p=profile, l=lo, h=hi: r["axis"] == 1
                    and r["profile"] == p
                    and l <= hp_for_seed(r["seed"]) <= h,
                )
            )
        group_predicates.append(
            (
                f"axis1:{profile}:pooled_non_boss",
                lambda r, p=profile: r["axis"] == 1
                and r["profile"] == p
                and r["opponent"] in non_boss,
            )
        )
        group_predicates.append(
            (
                f"axis1:{profile}:empress_proxies",
                lambda r, p=profile: r["axis"] == 1
                and r["profile"] == p
                and r["opponent"] in proxies,
            )
        )
        group_predicates.append(
            (
                f"axis2:{profile}:overall",
                lambda r, p=profile: r["axis"] == 2 and r["profile"] == p,
            )
        )
        for ref in axis2_refs:
            group_predicates.append(
                (
                    f"axis2:{profile}:ref:{ref}",
                    lambda r, p=profile, o=ref: r["axis"] == 2
                    and r["profile"] == p
                    and r["opponent"] == o,
                )
            )
    required_groups: dict[str, Any] = {}
    for name, predicate in group_predicates:
        c_count = sum(1 for r in cand_rows if predicate(r))
        b_count = sum(1 for r in base_rows if predicate(r))
        required_groups[name] = {
            "candidate_n": c_count,
            "baseline_n": b_count,
            "nonempty": c_count > 0 and b_count > 0,
        }

    ref_denoms: dict[str, Any] = {}

    def add_denom(name, value):
        ref_denoms[name] = {
            "value": value,
            "positive": finite_number(value) and float(value) > 0.0,
        }

    for profile in profiles:
        base_a1 = select_rows(base_rows, 1, profile)
        cand_a1 = select_rows(cand_rows, 1, profile)
        add_denom(f"axis1:{profile}:candidate_rows", len(cand_a1))
        add_denom(f"axis1:{profile}:baseline_rows", len(base_a1))
        emp_base = [r for r in base_a1 if r["opponent"] == "empress"]
        add_denom(
            f"axis1:{profile}:baseline_direct_empress_wins",
            sum(1 for r in emp_base if r["score"] == 1.0),
        )
        add_denom(
            f"axis1:{profile}:baseline_wins",
            sum(1 for r in base_a1 if r["score"] == 1.0),
        )
        for spec_name, field in GATE_SPEC["production"]["fields"].items():
            add_denom(
                f"axis1:{profile}:baseline_mean_{spec_name}",
                mean_or_none(r[field] for r in base_a1),
            )
        matched_base = [r for r in base_a1 if r["turns"] > 180]
        add_denom(
            f"axis1:{profile}:baseline_late_exposure",
            sum(r["turns"] - 180 for r in matched_base),
        )
        add_denom(
            f"axis1:{profile}:baseline_late_k",
            sum(r["late_k"] for r in matched_base),
        )
        for ref in axis2_refs:
            cand_ref = select_rows(cand_rows, 2, profile, ref)
            base_ref = select_rows(base_rows, 2, profile, ref)
            add_denom(f"axis2:{profile}:candidate:{ref}", len(cand_ref))
            add_denom(f"axis2:{profile}:baseline:{ref}", len(base_ref))

    return {
        "seeds": {
            "count": len(seeds),
            "unique_layouts": len(set(seeds)),
            "unique": len(seeds) > 0 and len(seeds) == len(set(seeds)),
        },
        "expected_rows": len(expected),
        "candidate": cand_check,
        "baseline": base_check,
        "required_groups": required_groups,
        "reference_denominators": ref_denoms,
        "all_required_groups_nonempty": bool(required_groups)
        and all(g["nonempty"] for g in required_groups.values()),
        "all_reference_denominators_positive": bool(ref_denoms)
        and all(d["positive"] for d in ref_denoms.values()),
    }


def _get_mapping(node, *keys):
    cur = node
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _scope_ok(rec) -> bool:
    return bool(
        isinstance(rec, dict)
        and rec.get("paired_complete") is True
        and isinstance(rec.get("n"), int)
        and rec["n"] > 0
    )


def _late_scope_ok(rec, threshold: float, strict: bool) -> tuple[bool, dict[str, Any]]:
    if not isinstance(rec, dict):
        return False, {"present": False, "fail_closed": True, "ratio": None}
    fail_closed = rec.get("fail_closed", True) is not False
    ratio = rec.get("late_k_ratio")
    ratio_ok = (not fail_closed) and ge_threshold(ratio, threshold, strict)
    ok = (
        not fail_closed
        and isinstance(rec.get("n_pairs"), int)
        and rec["n_pairs"] > 0
        and isinstance(rec.get("matched_t181_pairs"), int)
        and rec["matched_t181_pairs"] > 0
        and rec.get("exposure_baseline", 0) > 0
        and rec.get("exposure_candidate", 0) > 0
        and rec.get("late_k_baseline", 0) > 0
        and ratio_ok
    )
    return bool(ok), {
        "fail_closed": bool(fail_closed),
        "ratio": ratio,
        "threshold": threshold,
        "matched_t181_pairs": rec.get("matched_t181_pairs"),
        "n_pairs": rec.get("n_pairs"),
        "exposure_candidate": rec.get("exposure_candidate"),
        "exposure_baseline": rec.get("exposure_baseline"),
        "late_k_candidate": rec.get("late_k_candidate"),
        "late_k_baseline": rec.get("late_k_baseline"),
        "late_k_rate_candidate": rec.get("late_k_rate_candidate"),
        "late_k_rate_baseline": rec.get("late_k_rate_baseline"),
        "late_requests_candidate": rec.get("late_requests_candidate"),
        "late_requests_baseline": rec.get("late_requests_baseline"),
    }


def evaluate_gates(scorecard: dict[str, Any]) -> dict[str, Any]:
    gates: dict[str, Any] = {}

    # 1. overall_gain
    cfg = GATE_SPEC["overall_gain"]
    details: dict[str, Any] = {}
    ok = True
    for profile, pcfg in cfg["profiles"].items():
        ov = _get_mapping(scorecard, "axis1", profile, "overall") or {}
        gain = ov.get("gain_pp")
        ci_lo = ov.get("ci95_lower_pp")
        checks = {
            "n_positive": _scope_ok(ov),
            "gain_ok": ge_threshold(gain, pcfg["min_gain_pp"], pcfg["gain_strict"]),
            "ci95_lower_ok": ge_threshold(
                ci_lo, pcfg["ci95_lower_min_pp"], pcfg["ci95_lower_strict"]
            ),
        }
        details[profile] = {
            "gain_pp": gain,
            "min_gain_pp": pcfg["min_gain_pp"],
            "gain_strict": pcfg["gain_strict"],
            "ci95_lower_pp": ci_lo,
            "ci95_lower_min_pp": pcfg["ci95_lower_min_pp"],
            "ci95_lower_strict": pcfg["ci95_lower_strict"],
            "n": ov.get("n"),
            "paired_complete": ov.get("paired_complete"),
            "checks": checks,
        }
        ok = ok and all(checks.values())
    gates["overall_gain"] = {
        "passed": bool(ok),
        "details": {
            "requirement": "gold gain_pp >= 5.0; converged gain_pp > 0.0; 95% whole-layout bootstrap CI lower bound > 0.0 under both profiles",
            "profiles": details,
        },
    }

    # 2. direct_empress
    cfg = GATE_SPEC["direct_empress"]
    opp = cfg["opponent"]
    gold_rec = _get_mapping(scorecard, "axis1", "gold", "by_opponent", opp) or {}
    conv_rec = _get_mapping(scorecard, "axis1", "converged", "by_opponent", opp) or {}
    checks = {
        "gold_n_positive": _scope_ok(gold_rec),
        "gold_score_ok": ge_threshold(
            gold_rec.get("score"), cfg["gold_min_score"], cfg["score_strict"]
        ),
        "gold_gain_ok": ge_threshold(
            gold_rec.get("gain_pp"), cfg["gold_min_gain_pp"], cfg["gold_gain_strict"]
        ),
        "converged_n_positive": _scope_ok(conv_rec),
        "converged_gain_ok": ge_threshold(
            conv_rec.get("gain_pp"),
            cfg["converged_min_gain_pp"],
            cfg["converged_gain_strict"],
        ),
    }
    gates["direct_empress"] = {
        "passed": bool(all(checks.values())),
        "details": {
            "requirement": "direct empress gold score >= 0.55, gold gain_pp >= 3.0, converged gain_pp >= 0.0",
            "opponent": opp,
            "gold": {
                "n": gold_rec.get("n"),
                "paired_complete": gold_rec.get("paired_complete"),
                "score": gold_rec.get("score"),
                "baseline_score": gold_rec.get("baseline_score"),
                "gain_pp": gold_rec.get("gain_pp"),
            },
            "converged": {
                "n": conv_rec.get("n"),
                "paired_complete": conv_rec.get("paired_complete"),
                "score": conv_rec.get("score"),
                "baseline_score": conv_rec.get("baseline_score"),
                "gain_pp": conv_rec.get("gain_pp"),
            },
            "checks": checks,
        },
    }

    # 3. enemy_hp
    cfg = GATE_SPEC["enemy_hp"]
    panel = list(scorecard.get("panel", GATE_SPEC["panel"]))
    seats = list(scorecard.get("seats", GATE_SPEC["seats"]))
    hp_bands = list(scorecard.get("hp_bands", GATE_SPEC["hp_bands"]))
    profiles: dict[str, Any] = {}
    enemy_ok = True
    for profile in cfg["profiles"]:
        violations: list[str] = []
        strict_values: dict[str, Any] = {}
        for scope_name in cfg["strict_scopes"]:
            rec = _get_mapping(scorecard, "axis1", profile, scope_name)
            delta = rec.get("enemy_hp_delta") if isinstance(rec, dict) else None
            scope_ok = _scope_ok(rec) and le_threshold(
                delta, cfg["strict_max_hp"], False
            )
            strict_values[scope_name] = {
                "n": rec.get("n") if isinstance(rec, dict) else None,
                "enemy_hp_delta": delta,
                "threshold_max": cfg["strict_max_hp"],
                "ok": bool(scope_ok),
            }
            if not scope_ok:
                violations.append(f"{profile}:{scope_name}")
        marginal_values: dict[str, Any] = {}
        marginal_specs: list[tuple[str, Any]] = []
        for opp in panel:
            marginal_specs.append(
                (
                    f"by_opponent.{opp}",
                    _get_mapping(scorecard, "axis1", profile, "by_opponent", opp),
                )
            )
        for seat in seats:
            marginal_specs.append(
                (
                    f"by_seat.seat{seat}",
                    _get_mapping(scorecard, "axis1", profile, "by_seat", f"seat{seat}"),
                )
            )
        for band in hp_bands:
            label = band["label"]
            marginal_specs.append(
                (
                    f"by_hp_band.{label}",
                    _get_mapping(scorecard, "axis1", profile, "by_hp_band", label),
                )
            )
        marginal_specs.append(
            (
                "pooled_non_boss",
                _get_mapping(scorecard, "axis1", profile, "pooled_non_boss"),
            )
        )
        for name, rec in marginal_specs:
            delta = rec.get("enemy_hp_delta") if isinstance(rec, dict) else None
            scope_ok = _scope_ok(rec) and le_threshold(
                delta, cfg["marginal_max_hp"], False
            )
            marginal_values[name] = {
                "n": rec.get("n") if isinstance(rec, dict) else None,
                "enemy_hp_delta": delta,
                "threshold_max": cfg["marginal_max_hp"],
                "ok": bool(scope_ok),
            }
            if not scope_ok:
                violations.append(f"{profile}:marginal:{name}")
        profiles[profile] = {
            "strict": strict_values,
            "marginal": marginal_values,
            "violations": violations,
        }
        enemy_ok = enemy_ok and not violations
    gates["enemy_hp"] = {
        "passed": bool(enemy_ok),
        "details": {
            "requirement": "enemy_hp_delta <= 0.0 for overall, direct empress and empress proxies, and <= +1.0 HP for every marginal subgroup under both profiles",
            "profiles": profiles,
        },
    }

    # 4. late_knights
    cfg = GATE_SPEC["late_knights"]
    profiles_late: dict[str, Any] = {}
    late_ok = True
    for profile in cfg["profiles"]:
        late = _get_mapping(scorecard, "axis1", profile, "late_training") or {}
        scope_results: dict[str, Any] = {}
        prof_ok = True
        overall_ok, overall_detail = _late_scope_ok(
            late.get("overall"),
            cfg["overall_min_ratio"],
            cfg["ratio_strict"],
        )
        scope_results["overall"] = {"ok": overall_ok, **overall_detail}
        prof_ok = prof_ok and overall_ok
        for scope_name in cfg["subgroup_scopes"]:
            if scope_name == "by_opponent":
                targets = [
                    (f"by_opponent.{opp}", _get_mapping(late, "by_opponent", opp))
                    for opp in panel
                ]
            elif scope_name == "by_seat":
                targets = [
                    (
                        f"by_seat.seat{seat}",
                        _get_mapping(late, "by_seat", f"seat{seat}"),
                    )
                    for seat in seats
                ]
            elif scope_name == "by_hp_band":
                targets = [
                    (f"by_hp_band.{band['label']}", _get_mapping(late, "by_hp_band", band["label"]))
                    for band in hp_bands
                ]
            else:
                targets = [(scope_name, late.get(scope_name))]
            for name, rec in targets:
                scope_ok, detail = _late_scope_ok(
                    rec, cfg["subgroup_min_ratio"], cfg["ratio_strict"]
                )
                scope_results[name] = {"ok": scope_ok, **detail}
                prof_ok = prof_ok and scope_ok
        profiles_late[profile] = {"scopes": scope_results, "ok": bool(prof_ok)}
        late_ok = late_ok and prof_ok
    gates["late_knights"] = {
        "passed": bool(late_ok),
        "details": {
            "requirement": "T181+ Knight purchase rate retention >= 0.95 overall and >= 0.90 on direct empress, Empress proxies, baseline wins, and every marginal subgroup under both profiles; zero denominator/rate fails closed",
            "profiles": profiles_late,
        },
    }

    # 5. win_retention
    cfg = GATE_SPEC["win_retention"]
    profiles_ret: dict[str, Any] = {}
    ret_ok = True
    for profile in cfg["profiles"]:
        scope_results = {}
        prof_ok = True
        for scope_name in cfg["scopes"]:
            rec = _get_mapping(scorecard, "axis1", profile, scope_name)
            baseline_wins = rec.get("baseline_wins") if isinstance(rec, dict) else None
            retention = rec.get("win_retention") if isinstance(rec, dict) else None
            scope_ok = (
                _scope_ok(rec)
                and isinstance(baseline_wins, int)
                and baseline_wins > 0
                and ge_threshold(
                    retention, cfg["min_retention"], cfg["retention_strict"]
                )
            )
            scope_results[scope_name] = {
                "ok": bool(scope_ok),
                "baseline_wins": baseline_wins,
                "retained_baseline_wins": rec.get("retained_baseline_wins")
                if isinstance(rec, dict)
                else None,
                "win_retention": retention,
                "threshold": cfg["min_retention"],
            }
            prof_ok = prof_ok and scope_ok
        profiles_ret[profile] = {"scopes": scope_results, "ok": bool(prof_ok)}
        ret_ok = ret_ok and prof_ok
    gates["win_retention"] = {
        "passed": bool(ret_ok),
        "details": {
            "requirement": "retain >= 0.80 of baseline wins overall and separately vs direct empress under both profiles; zero baseline wins fails closed",
            "profiles": profiles_ret,
        },
    }

    # 6. survival
    cfg = GATE_SPEC["survival"]
    profiles_surv: dict[str, Any] = {}
    surv_ok = True
    for profile in cfg["profiles"]:
        ov = _get_mapping(scorecard, "axis1", profile, "overall") or {}
        checks = {
            "n_positive": _scope_ok(ov),
            "early_deaths_ok": le_threshold(
                ov.get("early_deaths_delta"),
                cfg["early_deaths_max_increase"],
                False,
            ),
            "late_deaths_ok": le_threshold(
                ov.get("late_deaths_delta"),
                cfg["late_deaths_max_increase"],
                False,
            ),
            "own_hp_ok": ge_threshold(
                ov.get("own_hp_delta"),
                cfg["own_hp_min_delta"],
                cfg["own_hp_strict"],
            ),
        }
        profiles_surv[profile] = {
            "early_deaths": ov.get("early_deaths"),
            "baseline_early_deaths": ov.get("baseline_early_deaths"),
            "early_deaths_delta": ov.get("early_deaths_delta"),
            "late_deaths": ov.get("late_deaths"),
            "baseline_late_deaths": ov.get("baseline_late_deaths"),
            "late_deaths_delta": ov.get("late_deaths_delta"),
            "own_hp": ov.get("own_hp"),
            "baseline_own_hp": ov.get("baseline_own_hp"),
            "own_hp_delta": ov.get("own_hp_delta"),
            "checks": checks,
        }
        surv_ok = surv_ok and all(checks.values())
    gates["survival"] = {
        "passed": bool(surv_ok),
        "details": {
            "requirement": "early deaths <= baseline, late deaths <= baseline, mean own HP >= baseline under both profiles",
            "profiles": profiles_surv,
        },
    }

    # 7. production
    cfg = GATE_SPEC["production"]
    profiles_prod: dict[str, Any] = {}
    prod_ok = True
    for profile in cfg["profiles"]:
        ov = _get_mapping(scorecard, "axis1", profile, "overall") or {}
        prod_rec = _get_mapping(ov, "production") or {}
        fields_results: dict[str, Any] = {}
        prof_ok = _scope_ok(ov)
        for spec_name, row_field in cfg["fields"].items():
            entry = prod_rec.get(spec_name)
            if not isinstance(entry, dict):
                entry = {}
            cmean = entry.get("candidate_mean")
            bmean = entry.get("baseline_mean")
            ratio = entry.get("ratio")
            field_ok = (
                _scope_ok(ov)
                and finite_number(cmean)
                and finite_number(bmean)
                and float(bmean) > 0.0
                and ge_threshold(ratio, cfg["min_ratio"], cfg["ratio_strict"])
            )
            fields_results[spec_name] = {
                "field": row_field,
                "candidate_mean": cmean,
                "baseline_mean": bmean,
                "ratio": ratio,
                "threshold": cfg["min_ratio"],
                "ok": bool(field_ok),
            }
            prof_ok = prof_ok and field_ok
        profiles_prod[profile] = {"fields": fields_results, "ok": bool(prof_ok)}
        prod_ok = prod_ok and prof_ok
    gates["production"] = {
        "passed": bool(prod_ok),
        "details": {
            "requirement": "mined gold, completed batches, Knight purchases and Knight contacts each >= 0.95 of baseline under both profiles; zero baseline fails closed",
            "profiles": profiles_prod,
        },
    }

    # 8. subgroups
    cfg = GATE_SPEC["subgroups"]
    profiles_sub: dict[str, Any] = {}
    sub_ok = True
    for profile in cfg["profiles"]:
        scopes: list[tuple[str, Any]] = []
        for opp in panel:
            scopes.append(
                (
                    f"by_opponent.{opp}",
                    _get_mapping(scorecard, "axis1", profile, "by_opponent", opp),
                )
            )
        for seat in seats:
            scopes.append(
                (
                    f"by_seat.seat{seat}",
                    _get_mapping(scorecard, "axis1", profile, "by_seat", f"seat{seat}"),
                )
            )
        for band in hp_bands:
            label = band["label"]
            scopes.append(
                (
                    f"by_hp_band.{label}",
                    _get_mapping(scorecard, "axis1", profile, "by_hp_band", label),
                )
            )
        scopes.append(
            (
                "pooled_non_boss",
                _get_mapping(scorecard, "axis1", profile, "pooled_non_boss"),
            )
        )
        scope_results = {}
        prof_ok = True
        for name, rec in scopes:
            gain = rec.get("gain_pp") if isinstance(rec, dict) else None
            scope_ok = _scope_ok(rec) and ge_threshold(
                gain, cfg["min_gain_pp"], cfg["gain_strict"]
            )
            scope_results[name] = {
                "n": rec.get("n") if isinstance(rec, dict) else None,
                "gain_pp": gain,
                "threshold_min": cfg["min_gain_pp"],
                "ok": bool(scope_ok),
            }
            prof_ok = prof_ok and scope_ok
        profiles_sub[profile] = {"scopes": scope_results, "ok": bool(prof_ok)}
        sub_ok = sub_ok and prof_ok
    gates["subgroups"] = {
        "passed": bool(sub_ok),
        "details": {
            "requirement": "every marginal subgroup (each opponent, seat, HP band, pooled non-Boss) paired gain_pp >= -2.0 under both profiles; missing/empty fails closed",
            "profiles": profiles_sub,
        },
    }

    # 9. axis2_h2h
    cfg = GATE_SPEC["axis2_h2h"]
    profiles_a2: dict[str, Any] = {}
    a2_ok = True
    for profile in cfg["profiles"]:
        h2h = _get_mapping(scorecard, "axis2", profile, "head_to_head") or {}
        c005 = h2h.get("cr005") or {}
        c007 = h2h.get("cr007") or {}
        n005c, n005b = c005.get("n_candidate"), c005.get("n_baseline")
        n007c, n007b = c007.get("n_candidate"), c007.get("n_baseline")
        sizes005_ok = (
            isinstance(n005c, int)
            and isinstance(n005b, int)
            and n005c == n005b
            and n005c > 0
        )
        sizes007_ok = (
            isinstance(n007c, int)
            and isinstance(n007b, int)
            and n007c == n007b
            and n007c > 0
        )
        score005 = c005.get("candidate_score")
        cand007 = c007.get("candidate_score")
        base007 = c007.get("baseline_score")
        vs005_ok = sizes005_ok and ge_threshold(
            score005, cfg["vs_cr005_min_score"], cfg["vs_cr005_score_strict"]
        )
        ratio_min = cfg["vs_cr007_min_ratio_of_baseline"]
        vs007_ok = (
            sizes007_ok
            and finite_number(cand007)
            and finite_number(base007)
            and ge_threshold(
                cand007,
                float(base007) * float(ratio_min),
                cfg["vs_cr007_ratio_strict"],
            )
        )
        checks = {
            "vs_cr005_size_equal_nonempty": sizes005_ok,
            "vs_cr005_score_ok": bool(vs005_ok),
            "vs_cr007_size_equal_nonempty": sizes007_ok,
            "vs_cr007_non_regression_ok": bool(vs007_ok),
        }
        profiles_a2[profile] = {
            "vs_cr005_candidate_score": score005,
            "vs_cr005_n_candidate": n005c,
            "vs_cr005_n_baseline": n005b,
            "vs_cr007_candidate_score": cand007,
            "vs_cr007_baseline_score": base007,
            "vs_cr007_n_candidate": n007c,
            "vs_cr007_n_baseline": n007b,
            "checks": checks,
        }
        a2_ok = a2_ok and all(checks.values())
    gates["axis2_h2h"] = {
        "passed": bool(a2_ok),
        "details": {
            "requirement": "direct score > 0.50 vs cr005 and score vs cr007 >= baseline score vs cr007 with equal matrix sizes under both profiles",
            "profiles": profiles_a2,
        },
    }

    # 10. hygiene
    cfg = GATE_SPEC["hygiene"]
    hygiene_checks: dict[str, Any] = {}
    hygiene_ok = True
    for source in cfg["sources"]:
        source_checks: dict[str, Any] = {}
        all_block = _get_mapping(scorecard, "hygiene", source, "all") or {}
        for field, limit in cfg["limits"].items():
            all_value = all_block.get(field)
            scope_checks = {
                "all": bool(
                    finite_number(all_value)
                    and le_threshold(all_value, limit, False)
                ),
            }
            for profile in cfg["profiles"]:
                pblock = _get_mapping(scorecard, "hygiene", source, profile) or {}
                value = pblock.get(field)
                scope_checks[profile] = bool(
                    finite_number(value) and le_threshold(value, limit, False)
                )
            source_checks[field] = {
                "limit": limit,
                "all": all_value,
                "checks": scope_checks,
                "ok": all(scope_checks.values()),
            }
            hygiene_ok = hygiene_ok and all(scope_checks.values())
        hygiene_checks[source] = source_checks
    gates["hygiene"] = {
        "passed": bool(hygiene_ok),
        "details": {
            "requirement": "cand_warnings == 0, cand_faults == 0, opp_warnings == 0, opp_faults == 0 across candidate and baseline rows in both profiles",
            "sources": hygiene_checks,
        },
    }

    # 11. matrix_integrity
    cfg = GATE_SPEC["matrix_integrity"]
    integ = scorecard.get("integrity")
    integ_dict = integ if isinstance(integ, dict) else {}
    seeds_block = integ_dict.get("seeds") or {}
    cand_block = integ_dict.get("candidate") or {}
    base_block = integ_dict.get("baseline") or {}
    groups = integ_dict.get("required_groups") or {}
    denoms = integ_dict.get("reference_denominators") or {}
    seeds_unique_ok = (
        not cfg["require_unique_layouts"]
        or (
            seeds_block.get("unique") is True
            and isinstance(seeds_block.get("count"), int)
            and seeds_block["count"] > 0
            and seeds_block.get("count") == seeds_block.get("unique_layouts")
        )
    )
    cand_exact_ok = (
        isinstance(cand_block, dict)
        and cand_block.get("exact") is True
        and cand_block.get("duplicate_keys") == 0
        and cand_block.get("missing_keys") == 0
        and cand_block.get("extra_keys") == 0
        and cand_block.get("n_rows") == cand_block.get("n_expected")
        and (cand_block.get("n_expected") or 0) > 0
    )
    base_exact_ok = (
        isinstance(base_block, dict)
        and base_block.get("exact") is True
        and base_block.get("duplicate_keys") == 0
        and base_block.get("missing_keys") == 0
        and base_block.get("extra_keys") == 0
        and base_block.get("n_rows") == base_block.get("n_expected")
        and (base_block.get("n_expected") or 0) > 0
    )
    exact_ok = (
        not cfg["require_exact_keys"] or (cand_exact_ok and base_exact_ok)
    )
    groups_ok = (
        not cfg["require_nonempty_groups"]
        or (
            isinstance(groups, dict)
            and len(groups) > 0
            and all(
                isinstance(g, dict)
                and g.get("nonempty") is True
                and (g.get("candidate_n") or 0) > 0
                and (g.get("baseline_n") or 0) > 0
                for g in groups.values()
            )
        )
    )
    denoms_ok = (
        not cfg["require_positive_reference_denominators"]
        or (
            isinstance(denoms, dict)
            and len(denoms) > 0
            and all(isinstance(d, dict) and d.get("positive") is True for d in denoms.values())
        )
    )
    integ_ok = seeds_unique_ok and exact_ok and groups_ok and denoms_ok
    gates["matrix_integrity"] = {
        "passed": bool(integ_ok),
        "details": {
            "requirement": "exact key equality, unique layouts, nonempty required groups, positive reference denominators",
            "checks": {
                "seeds_unique_ok": bool(seeds_unique_ok),
                "candidate_exact_keys_ok": bool(cand_exact_ok),
                "baseline_exact_keys_ok": bool(base_exact_ok),
                "required_groups_nonempty_ok": bool(groups_ok),
                "reference_denominators_positive_ok": bool(denoms_ok),
            },
            "seeds": seeds_block,
            "candidate": cand_block,
            "baseline": base_block,
            "missing_or_empty_groups": [
                name
                for name, g in groups.items()
                if not (isinstance(g, dict) and g.get("nonempty") is True)
            ]
            if isinstance(groups, dict)
            else ["<missing required_groups>"],
            "nonpositive_reference_denominators": [
                name
                for name, d in denoms.items()
                if not (isinstance(d, dict) and d.get("positive") is True)
            ]
            if isinstance(denoms, dict)
            else ["<missing reference_denominators>"],
        },
    }

    gates_ordered = {name: gates[name] for name in GATE_ORDER}
    failed = [name for name in GATE_ORDER if not gates_ordered[name]["passed"]]
    return {
        "gates": gates_ordered,
        "failed_gates": failed,
        "verdict": "PASS" if not failed else "HOLD",
    }


def audit_metrics(card: dict[str, Any]) -> dict[str, Any]:
    axis1: dict[str, Any] = {}
    for profile in GATE_SPEC["profiles"]:
        summary = card["axis1"][profile]
        axis1[profile] = {
            "overall": summary["overall"],
            "direct_empress": summary["direct_empress"],
            "empress_proxies": summary["empress_proxies"],
            "independent_empress": summary["independent_empress"],
            "pooled_non_boss": summary["pooled_non_boss"],
            "by_opponent": {
                opp: rec for opp, rec in summary["by_opponent"].items()
            },
            "by_seat": {k: rec for k, rec in summary["by_seat"].items()},
            "by_hp_band": {k: rec for k, rec in summary["by_hp_band"].items()},
            "worst_subgroup_gain_pp": summary["worst_subgroup_gain_pp"],
            "worst_subgroup_enemy_hp_delta": summary[
                "worst_subgroup_enemy_hp_delta"
            ],
            "late_knights": summary["late_training"],
        }
    axis2: dict[str, Any] = {}
    for profile in GATE_SPEC["profiles"]:
        summary = card["axis2"][profile]
        axis2[profile] = {
            "overall": summary["overall"],
            "by_reference": summary["by_reference"],
            "head_to_head": summary["head_to_head"],
        }
    return {
        "axis1": axis1,
        "axis2": axis2,
        "hygiene": card["hygiene"],
        "matrix_integrity": card["integrity"],
    }


def build_scorecard(
    label: str,
    candidate_path: Path,
    cand_rows,
    base_rows,
    seeds,
    seeds_path: Path,
    *,
    manifest: dict[str, Any],
    empress_name: str = DEFAULT_EMP_NAME,
    mode: str = "qualify",
) -> dict[str, Any]:
    panel = panel_for(empress_name)
    proxies = proxies_for(empress_name)
    non_boss = non_boss_for()
    # Validate BOTH matrices identically before scoring.
    cand_rows = validate_matrix(
        cand_rows,
        seeds,
        label=f"candidate matrix ({label})",
        panel=panel,
        axis2_refs=GATE_SPEC["axis2_refs"],
        profiles=GATE_SPEC["profiles"],
        seats=GATE_SPEC["seats"],
    )
    base_rows = validate_matrix(
        base_rows,
        seeds,
        label="baseline matrix",
        panel=panel,
        axis2_refs=GATE_SPEC["axis2_refs"],
        profiles=GATE_SPEC["profiles"],
        seats=GATE_SPEC["seats"],
    )
    seeds_info = seeds_info_for(seeds_path, seeds)
    axis1 = {}
    for profile in GATE_SPEC["profiles"]:
        axis1[profile] = summarize_axis1_profile(
            select_rows(cand_rows, 1, profile),
            select_rows(base_rows, 1, profile),
            seeds,
            panel=panel,
            proxies=proxies,
            non_boss=non_boss,
            hp_bands=GATE_SPEC["hp_bands"],
            seats=GATE_SPEC["seats"],
        )
    axis2 = summarize_axis2(
        cand_rows,
        base_rows,
        profiles=GATE_SPEC["profiles"],
        axis2_refs=GATE_SPEC["axis2_refs"],
    )
    hygiene = compute_hygiene(
        cand_rows, base_rows, profiles=GATE_SPEC["profiles"]
    )
    integrity = compute_matrix_integrity(
        seeds,
        cand_rows,
        base_rows,
        panel=panel,
        proxies=proxies,
        non_boss=non_boss,
        hp_bands=GATE_SPEC["hp_bands"],
        axis2_refs=GATE_SPEC["axis2_refs"],
        profiles=GATE_SPEC["profiles"],
        seats=GATE_SPEC["seats"],
    )
    card: dict[str, Any] = {
        "schema": "cr010-wave3-two-axis-scorecard-v1",
        "mode": mode,
        "candidate": {
            "label": label,
            "source": display_path(candidate_path),
            "sha256": sha256_path(candidate_path),
        },
        "baseline": {
            "label": "cr005",
            "source": display_path(BASELINE_SOURCE),
            "sha256": sha256_path(BASELINE_SOURCE),
        },
        "seeds": seeds_info,
        "manifest": manifest,
        "gate_spec": GATE_SPEC,
        "gate_order": list(GATE_ORDER),
        "panel": panel,
        "empress_proxies": proxies,
        "non_boss": non_boss,
        "axis2_references": list(GATE_SPEC["axis2_refs"]),
        "profiles": list(GATE_SPEC["profiles"]),
        "seats": list(GATE_SPEC["seats"]),
        "axis1": axis1,
        "axis2": axis2,
        "hygiene": hygiene,
        "integrity": integrity,
    }
    gate_result = evaluate_gates(card)
    card.update(gate_result)
    card["qualification"] = {
        "enforced": True,
        "mode": mode,
        "policy": GATE_SPEC["policy"],
        "gates": {name: card["gates"][name]["passed"] for name in GATE_ORDER},
        "failed_gates": card["failed_gates"],
        "verdict": card["verdict"],
    }
    if mode == "screen":
        card["dev_screen"] = {
            "enabled": True,
            "diagnostic_only": True,
            "note": "screen mode computes the exact same full 11-gate qualification; no gate or threshold is weakened",
            "full_qualification_verdict": card["verdict"],
            "full_qualification_failed_gates": card["failed_gates"],
            "gate_pass_map": {
                name: card["gates"][name]["passed"] for name in GATE_ORDER
            },
            "seed_source": seeds_info["source"],
            "seed_source_looks_like_dev": "dev" in seeds_info["source"].lower(),
        }
    else:
        card["dev_screen"] = {
            "enabled": False,
            "diagnostic_only": False,
            "note": "qualify mode: full 11-rule non-compensatory qualification gate enforced",
            "full_qualification_verdict": card["verdict"],
            "full_qualification_failed_gates": card["failed_gates"],
        }
    return card


def _fmt(value) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def render_markdown(card: dict[str, Any]) -> str:
    lines = []
    lines.append(f"# Two-Axis Scorecard: {card['candidate']['label']}")
    lines.append("")
    lines.append(f"- Mode: `{card['mode']}`")
    lines.append(
        f"- Candidate source: `{card['candidate']['source']}` "
        f"(`{card['candidate']['sha256'][:12]}`)"
    )
    lines.append(
        f"- Baseline source: `{card['baseline']['source']}` "
        f"(`{card['baseline']['sha256'][:12]}`)"
    )
    lines.append(
        f"- Seeds: `{card['seeds']['source']}` (`{card['seeds']['sha256'][:12]}`, "
        f"{card['seeds']['count']} layouts x {len(card['seats'])} seats)"
    )
    lines.append(f"- Manifest SHA-256: `{card['manifest']['sha256']}`")
    lines.append(f"- Panel: {', '.join(card['panel'])}")
    lines.append(f"- Axis 2 references: {', '.join(card['axis2_references'])}")
    lines.append(f"- Profiles: {', '.join(card['profiles'])}")
    lines.append("")
    lines.append(f"**Qualification Verdict: {card['verdict']}**")
    if card["failed_gates"]:
        lines.append("")
        lines.append(
            "Failed gates: " + ", ".join(f"`{g}`" for g in card["failed_gates"])
        )
    if card["mode"] == "screen":
        lines.append("")
        lines.append(
            "Dev-screen diagnostics (diagnostic only; same full gates enforced): "
            f"verdict `{card['dev_screen']['full_qualification_verdict']}`, "
            f"failed `{', '.join(card['dev_screen']['full_qualification_failed_gates']) or '-'}`"
        )
    lines.append("")
    lines.append("## Non-compensatory gates")
    lines.append("")
    lines.append("| Gate | Result | Key values |")
    lines.append("| --- | --- | --- |")
    for name in GATE_ORDER:
        gate = card["gates"][name]
        det = gate["details"]
        if name == "overall_gain":
            summary = "; ".join(
                f"{p} {_fmt(det['profiles'][p]['gain_pp'])} pp "
                f"(CI lo {_fmt(det['profiles'][p]['ci95_lower_pp'])})"
                for p in det["profiles"]
            )
        elif name == "direct_empress":
            summary = (
                f"gold score {_fmt(det['gold']['score'])}, "
                f"gold gain {_fmt(det['gold']['gain_pp'])} pp, "
                f"conv gain {_fmt(det['converged']['gain_pp'])} pp"
            )
        elif name == "enemy_hp":
            summary = "; ".join(
                f"{p} strict={det['profiles'][p]['strict']} violations={len(det['profiles'][p]['violations'])}"
                for p in det["profiles"]
            )
        elif name == "late_knights":
            summary = "; ".join(
                f"{p} overall={_fmt(det['profiles'][p]['scopes']['overall']['ratio'])} "
                f"ok={det['profiles'][p]['ok']}"
                for p in det["profiles"]
            )
        elif name == "win_retention":
            summary = "; ".join(
                f"{p} overall={_fmt(det['profiles'][p]['scopes']['overall']['win_retention'])} "
                f"empress={_fmt(det['profiles'][p]['scopes']['direct_empress']['win_retention'])}"
                for p in det["profiles"]
            )
        elif name == "survival":
            summary = "; ".join(
                f"{p} earlyΔ={det['profiles'][p]['early_deaths_delta']} "
                f"lateΔ={det['profiles'][p]['late_deaths_delta']} "
                f"ownHPΔ={_fmt(det['profiles'][p]['own_hp_delta'])}"
                for p in det["profiles"]
            )
        elif name == "production":
            summary = "; ".join(
                f"{p} ratios="
                + ",".join(
                    f"{k}:{_fmt(v['ratio'])}"
                    for k, v in det["profiles"][p]["fields"].items()
                )
                for p in det["profiles"]
            )
        elif name == "subgroups":
            summary = "; ".join(
                f"{p} worst={_fmt(card['axis1'][p]['worst_subgroup_gain_pp'])} pp"
                for p in det["profiles"]
            )
        elif name == "axis2_h2h":
            summary = "; ".join(
                f"{p} vs cr005={_fmt(det['profiles'][p]['vs_cr005_candidate_score'])} "
                f"vs cr007={_fmt(det['profiles'][p]['vs_cr007_candidate_score'])} "
                f"(base {_fmt(det['profiles'][p]['vs_cr007_baseline_score'])})"
                for p in det["profiles"]
            )
        elif name == "hygiene":
            summary = "; ".join(
                f"{src} faults={det['sources'][src]['cand_faults']['all']}/"
                f"{det['sources'][src]['opp_faults']['all']} "
                f"warnings={det['sources'][src]['cand_warnings']['all']}/"
                f"{det['sources'][src]['opp_warnings']['all']}"
                for src in det["sources"]
            )
        else:
            summary = ", ".join(
                f"{k}={v}" for k, v in det["checks"].items()
            )
        lines.append(
            f"| `{name}` | {'PASS' if gate['passed'] else 'FAIL'} | {summary} |"
        )
    lines.append("")
    lines.append("## Axis 1 (opponent panel)")
    for profile in card["profiles"]:
        s = card["axis1"][profile]
        lines.append("")
        lines.append(f"### Profile: {profile}")
        lines.append("")
        lines.append(
            "| Scope | n | Score | Base | Gain pp | Enemy HP delta | Win retention | Late K ratio |"
        )
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        rows = [
            ("overall", s["overall"]),
            ("direct_empress", s["direct_empress"]),
            ("empress_proxies", s["empress_proxies"]),
            ("independent_empress", s["independent_empress"]),
            ("pooled_non_boss", s["pooled_non_boss"]),
            *[(f"opp:{k}", v) for k, v in s["by_opponent"].items()],
            *[(f"seat:{k}", v) for k, v in s["by_seat"].items()],
            *[(f"hp:{k}", v) for k, v in s["by_hp_band"].items()],
        ]
        for name, rec in rows:
            lines.append(
                f"| {name} | {rec['n']} | {_fmt(rec['score'])} | "
                f"{_fmt(rec['baseline_score'])} | {_fmt(rec['gain_pp'])} | "
                f"{_fmt(rec['enemy_hp_delta'])} | {_fmt(rec['win_retention'])} | "
                f"{_fmt(rec['late_training']['late_k_ratio'])} |"
            )
    lines.append("")
    lines.append("## Axis 2 (direct head-to-head, both profiles)")
    lines.append("")
    lines.append(
        "| Profile | Reference | n cand | n base | Candidate score | Baseline score | Gain pp | Enemy HP delta | Late K ratio |"
    )
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for profile in card["profiles"]:
        s = card["axis2"][profile]
        lines.append(
            f"| {profile} | overall | {s['overall']['n']} | "
            f"{s['overall']['n_baseline']} | {_fmt(s['overall']['score'])} | "
            f"{_fmt(s['overall']['baseline_score'])} | {_fmt(s['overall']['gain_pp'])} | "
            f"{_fmt(s['overall']['enemy_hp_delta'])} | "
            f"{_fmt(s['overall']['late_training']['late_k_ratio'])} |"
        )
        for ref, rec in s["by_reference"].items():
            lines.append(
                f"| {profile} | {ref} | {rec['n']} | {rec['n_baseline']} | "
                f"{_fmt(rec['score'])} | {_fmt(rec['baseline_score'])} | "
                f"{_fmt(rec['gain_pp'])} | {_fmt(rec['enemy_hp_delta'])} | "
                f"{_fmt(rec['late_training']['late_k_ratio'])} |"
            )
    lines.append("")
    return "\n".join(lines)


def score_one(
    label: str,
    candidate: Path,
    seeds,
    seeds_path: Path,
    base_rows,
    workers: int,
    *,
    mode: str = "qualify",
    build_dir: Path | None = None,
    empress_header: Path | None = None,
    empress_ns: str = DEFAULT_EMP_NS,
    empress_class: str = DEFAULT_EMP_CLASS,
    empress_name: str = DEFAULT_EMP_NAME,
    chunk_timeout: int = DEFAULT_CHUNK_TIMEOUT,
) -> dict[str, Any]:
    empress_header = DEFAULT_EMP_HEADER if empress_header is None else Path(empress_header)
    panel = panel_for(empress_name)
    manifest = manifest_for(
        [("candidate_source", candidate)], seeds_path, empress_header
    )
    binary = compile_arena(
        candidate,
        label,
        manifest,
        build_dir=build_dir,
        empress_header=empress_header,
        empress_ns=empress_ns,
        empress_class=empress_class,
        empress_name=empress_name,
    )
    cand_rows = run_matrix(
        binary,
        seeds,
        workers,
        label=f"candidate matrix ({label})",
        panel=panel,
        axis2_refs=GATE_SPEC["axis2_refs"],
        profiles=GATE_SPEC["profiles"],
        seats=GATE_SPEC["seats"],
        chunk_timeout=chunk_timeout,
    )
    return build_scorecard(
        label,
        candidate,
        cand_rows,
        base_rows,
        seeds,
        seeds_path,
        manifest=manifest,
        empress_name=empress_name,
        mode=mode,
    )


def run_audit(
    args,
    seeds,
    seeds_path: Path,
    base_rows,
    workers: int,
    *,
    build_dir: Path | None = None,
    empress_header: Path | None = None,
    empress_ns: str = DEFAULT_EMP_NS,
    empress_class: str = DEFAULT_EMP_CLASS,
    empress_name: str = DEFAULT_EMP_NAME,
    chunk_timeout: int = DEFAULT_CHUNK_TIMEOUT,
):
    empress_header = DEFAULT_EMP_HEADER if empress_header is None else Path(empress_header)
    control_paths = []
    for label, rel in CONTROLS:
        control_paths.append((f"control_source:{label}", ROOT / rel))
    audit_manifest = manifest_for(control_paths, seeds_path, empress_header)
    controls = []
    for label, rel in CONTROLS:
        candidate = ROOT / rel
        print(f"[audit] scoring {label} ...", file=sys.stderr, flush=True)
        card = score_one(
            label,
            candidate,
            seeds,
            seeds_path,
            base_rows,
            workers,
            mode=args.mode,
            build_dir=build_dir,
            empress_header=empress_header,
            empress_ns=empress_ns,
            empress_class=empress_class,
            empress_name=empress_name,
            chunk_timeout=chunk_timeout,
        )
        health = card["hygiene"]["candidate"]["all"]
        entry = {
            "label": label,
            "source": display_path(candidate),
            "sha256": card["candidate"]["sha256"],
            "manifest_sha256": card["manifest"]["sha256"],
            "verdict": card["verdict"],
            "failed_gates": card["failed_gates"],
            "gates": {
                name: gate["passed"] for name, gate in card["gates"].items()
            },
            "gate_details": card["gates"],
            "metrics": audit_metrics(card),
            "cand_warnings": health["cand_warnings"],
            "cand_faults": health["cand_faults"],
            "opp_warnings": health["opp_warnings"],
            "opp_faults": health["opp_faults"],
        }
        controls.append(entry)
    results_by_label = {c["label"]: c for c in controls}
    summary = {
        "known_live_screen_failures_rejected": {
            "cr007": (
                results_by_label["cr007"]["verdict"] == "HOLD"
                and "enemy_hp" in results_by_label["cr007"]["failed_gates"]
            ),
            "cr008": (
                results_by_label["cr008"]["verdict"] == "HOLD"
                and "late_knights" in results_by_label["cr008"]["failed_gates"]
            ),
        },
        "required_rejection_gates": {
            "cr007": "enemy_hp",
            "cr008": "late_knights",
        },
        "rejection_gates": {
            label: results_by_label[label]["failed_gates"]
            for label, _ in CONTROLS
        },
    }
    return {
        "schema": "cr010-wave3-control-audit-v1",
        "mode": args.mode,
        "gates_specification": GATE_SPEC,
        "gate_order": list(GATE_ORDER),
        "seeds": seeds_info_for(seeds_path, seeds),
        "manifest": audit_manifest,
        "panel": panel_for(empress_name),
        "empress_proxies": proxies_for(empress_name),
        "non_boss": non_boss_for(),
        "axis2_references": list(GATE_SPEC["axis2_refs"]),
        "profiles": list(GATE_SPEC["profiles"]),
        "seats": list(GATE_SPEC["seats"]),
        "baseline": {
            "label": "cr005",
            "source": display_path(BASELINE_SOURCE),
            "sha256": sha256_path(BASELINE_SOURCE),
        },
        "controls": controls,
        "summary": summary,
    }


def render_audit_markdown(audit: dict[str, Any]) -> str:
    lines = [
        "# CR-010 Wave 3 control audit",
        "",
        f"- Mode: `{audit['mode']}`",
        f"- Seeds: `{audit['seeds']['source']}` (`{audit['seeds']['sha256'][:12]}`, {audit['seeds']['count']} layouts)",
        f"- Manifest SHA-256: `{audit['manifest']['sha256']}`",
        "",
        "| Control | Verdict | Failed gates | Axis1 gold gain pp | Axis1 conv gain pp | Axis2 gold vs CR-005 | Axis2 conv vs CR-005 | Axis2 gold vs CR-007 (base) | Axis2 conv vs CR-007 (base) | Gold enemy HP Δ | Conv enemy HP Δ | Gold late K | Conv late K |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for c in audit["controls"]:
        m = c["metrics"]
        g = m["axis1"]["gold"]
        v = m["axis1"]["converged"]
        hg = m["axis2"]["gold"]["head_to_head"]
        hv = m["axis2"]["converged"]["head_to_head"]
        lines.append(
            f"| {c['label']} | {c['verdict']} | "
            f"{', '.join(c['failed_gates']) or '-'} | "
            f"{_fmt(g['overall']['gain_pp'])} | {_fmt(v['overall']['gain_pp'])} | "
            f"{_fmt(hg['cr005']['candidate_score'])} | "
            f"{_fmt(hv['cr005']['candidate_score'])} | "
            f"{_fmt(hg['cr007']['candidate_score'])} "
            f"({_fmt(hg['cr007']['baseline_score'])}) | "
            f"{_fmt(hv['cr007']['candidate_score'])} "
            f"({_fmt(hv['cr007']['baseline_score'])}) | "
            f"{_fmt(g['overall']['enemy_hp_delta'])} | "
            f"{_fmt(v['overall']['enemy_hp_delta'])} | "
            f"{_fmt(g['late_knights']['overall']['late_k_ratio'])} | "
            f"{_fmt(v['late_knights']['overall']['late_k_ratio'])} |"
        )
    lines.append("")
    lines.append(
        "Known live-screen failures rejected: "
        f"CR-007={audit['summary']['known_live_screen_failures_rejected']['cr007']}, "
        f"CR-008={audit['summary']['known_live_screen_failures_rejected']['cr008']}"
    )
    lines.append("")
    return "\n".join(lines)


def write_json(path: Path | None, payload):
    text = json.dumps(payload, indent=2, allow_nan=False) + "\n"
    if path is None:
        return text
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--label", default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--markdown", type=Path, default=None)
    parser.add_argument("--seeds", type=Path, default=DEFAULT_SEEDS)
    parser.add_argument("--workers", type=int, default=min(12, os.cpu_count() or 4))
    parser.add_argument("--refresh-baseline", action="store_true")
    parser.add_argument("--audit", action="store_true")
    parser.add_argument(
        "--mode",
        choices=("qualify", "screen"),
        default="qualify",
        help="qualify (default full 11-gate qualification) or screen (same full gates plus dev-screen diagnostics)",
    )
    parser.add_argument(
        "--chunk-timeout",
        type=int,
        default=DEFAULT_CHUNK_TIMEOUT,
        help="per-chunk arena subprocess timeout in seconds",
    )
    parser.add_argument("--empress-header", type=Path, default=DEFAULT_EMP_HEADER)
    parser.add_argument("--empress-ns", default=DEFAULT_EMP_NS)
    parser.add_argument("--empress-class", default=DEFAULT_EMP_CLASS)
    parser.add_argument("--empress-name", default=DEFAULT_EMP_NAME)
    args = parser.parse_args(argv)

    try:
        seeds_path = Path(args.seeds)
        seeds = load_seeds(seeds_path)
        panel = panel_for(args.empress_name)
        base_rows, _cache = load_or_run_baseline(
            seeds,
            seeds_path,
            args.workers,
            refresh=args.refresh_baseline,
            empress_header=args.empress_header,
            empress_ns=args.empress_ns,
            empress_class=args.empress_class,
            empress_name=args.empress_name,
            panel=panel,
            axis2_refs=GATE_SPEC["axis2_refs"],
            profiles=GATE_SPEC["profiles"],
            seats=GATE_SPEC["seats"],
            chunk_timeout=args.chunk_timeout,
        )
        if args.audit:
            audit = run_audit(
                args,
                seeds,
                seeds_path,
                base_rows,
                args.workers,
                empress_header=args.empress_header,
                empress_ns=args.empress_ns,
                empress_class=args.empress_class,
                empress_name=args.empress_name,
                chunk_timeout=args.chunk_timeout,
            )
            out = args.out or (HERE / "control_audit.json")
            write_json(out, audit)
            if args.markdown:
                args.markdown.parent.mkdir(parents=True, exist_ok=True)
                args.markdown.write_text(
                    render_audit_markdown(audit), encoding="utf-8"
                )
            print(json.dumps(audit["summary"], indent=2))
            return 0

        if args.candidate is None:
            parser.error("--candidate is required unless --audit is used")
        candidate = Path(args.candidate)
        if not candidate.is_absolute():
            candidate = (Path.cwd() / candidate).resolve()
        label = args.label or candidate.stem
        print(f"[score] scoring {label} (mode={args.mode}) ...", file=sys.stderr, flush=True)
        card = score_one(
            label,
            candidate,
            seeds,
            seeds_path,
            base_rows,
            args.workers,
            mode=args.mode,
            empress_header=args.empress_header,
            empress_ns=args.empress_ns,
            empress_class=args.empress_class,
            empress_name=args.empress_name,
            chunk_timeout=args.chunk_timeout,
        )
        if args.out:
            write_json(args.out, card)
        else:
            print(json.dumps(card, indent=2, allow_nan=False))
        if args.markdown:
            args.markdown.parent.mkdir(parents=True, exist_ok=True)
            args.markdown.write_text(render_markdown(card), encoding="utf-8")
        print(
            f"{label}: {card['verdict']}"
            + (
                f" failed={','.join(card['failed_gates'])}"
                if card["failed_gates"]
                else " all_gates_passed"
            )
            + f" mode={card['mode']}"
        )
        if args.mode == "screen":
            print(
                "dev_screen diagnostics (full qualification gates still enforced): "
                f"verdict={card['dev_screen']['full_qualification_verdict']} "
                f"failed={','.join(card['dev_screen']['full_qualification_failed_gates']) or '-'}"
            )
        return 0
    except (ValueError, subprocess.CalledProcessError) as exc:
        print(f"score_candidate: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
