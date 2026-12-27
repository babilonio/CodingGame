#!/usr/bin/env python3
"""CR-011 reusable matrix, cache, bootstrap and dependency contracts.

Offline only. This module carries forward the hardened invariants established
by the CR-010 Wave 3 arena scorer and exposes them as reusable primitives for
the CR-011 arena:

* effective 48-bit seed uniqueness (``seed & ((1 << 48) - 1)``);
* strict CSV schema with canonical score tokens (``0``, ``0.5``, ``1``);
* exact-key matrix equality and nonempty required groups;
* per-row semantic/physics invariants;
* SHA-256 bound cache sidecars (CSV digest + dependency manifest digest);
* exact integer half-point whole-layout bootstrap confidence intervals and
  fail-closed gate helpers;
* transitive ``g++ -MM`` dependency manifests using the exact compile flags
  and compiler version, with binary cache keys tied to the manifest.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
import hashlib
import hmac
import io
import json
import math
import os
from pathlib import Path
import random
import re
import shlex
import subprocess
from typing import Any, Callable, Iterable, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]

RNG_MASK_48 = (1 << 48) - 1
CXX = [
    "g++",
    "-std=c++17",
    "-O2",
    "-Wall",
    "-Wextra",
    "-Wpedantic",
    "-Werror",
]
DEFAULT_SEATS = [0, 1]
DEFAULT_PROFILES = ["gold", "converged", "drift_a", "drift_b"]
DEFAULT_PANEL = [
    "empress",
    "rampart",
    "grow",
    "wall",
    "blitz",
    "empress_v3",
]
DEFAULT_AXIS2_REFS = ["cr005", "cr007", "cr008", "cr009"]
DEFAULT_HP_BANDS = [
    {"label": "25-45", "min": 25, "max": 45},
    {"label": "50-70", "min": 50, "max": 70},
    {"label": "75-100", "min": 75, "max": 100},
]
DEFAULT_BOOTSTRAP = {
    "resamples": 10000,
    "rng_seed": 900996,
    "lower_index": 249,
    "upper_index": 9749,
}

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
NONNEG_FIELDS = (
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
)
FLAG_FIELDS = ("early", "late", "cand_faults", "opp_faults")
SCORE_TOKENS = {"0": 0.0, "0.5": 0.5, "1": 1.0}
SCHEMA = "cr011-matrix-contract-v1"
# Compiler search-path environment variables stripped from every dependency
# and compile subprocess (and recorded in the manifest policy).
SANITIZED_COMPILER_ENV_VARS = (
    "CPATH",
    "CPLUS_INCLUDE_PATH",
    "C_INCLUDE_PATH",
    "OBJC_INCLUDE_PATH",
    "COMPILER_PATH",
    "GCC_EXEC_PREFIX",
)


class MatrixContractError(ValueError):
    """Raised when a matrix, cache, seed list or manifest contract is broken."""


# ---------------------------------------------------------------------------
# Seeds and layout physics
# ---------------------------------------------------------------------------


def effective_seed_48(seed: int) -> int:
    if type(seed) is not int:
        raise MatrixContractError(f"seed must be an integer, got {seed!r}")
    return seed & RNG_MASK_48


def hp_for_seed(seed: int) -> int:
    return 25 + 5 * (
        (((seed ^ 0x5DEECE66D) * 0x5DEECE66D + 11) % (1 << 48)) >> 44
    )


def load_seeds(path: Path, *, expected_layouts: int | None = None) -> list[int]:
    path = Path(path)
    try:
        tokens = path.read_text(encoding="utf-8").split()
    except OSError as exc:
        raise MatrixContractError(f"cannot read seeds file: {path}") from exc
    if not tokens:
        raise MatrixContractError(f"empty seeds file: {path}")
    seeds: list[int] = []
    seen: dict[int, int] = {}
    seen_eff: dict[int, tuple[int, int]] = {}
    for index, token in enumerate(tokens):
        if not re.fullmatch(r"-?[0-9]+", token):
            raise MatrixContractError(
                f"invalid seed token {token!r} at position {index} in {path}"
            )
        value = int(token)
        if value in seen:
            raise MatrixContractError(
                f"duplicate seed {value} in {path} "
                f"(positions {seen[value]} and {index})"
            )
        eff = effective_seed_48(value)
        if eff in seen_eff:
            prev_val, prev_idx = seen_eff[eff]
            raise MatrixContractError(
                f"duplicate effective 48-bit seed {eff} in {path} "
                f"(seed {prev_val} at {prev_idx} and seed {value} at {index})"
            )
        seen[value] = index
        seen_eff[eff] = (value, index)
        seeds.append(value)
    if expected_layouts is not None and len(seeds) != expected_layouts:
        raise MatrixContractError(
            f"seed count mismatch in {path}: expected {expected_layouts}, "
            f"got {len(seeds)}"
        )
    return seeds


# ---------------------------------------------------------------------------
# Matrix schema, exact keys and row physics invariants
# ---------------------------------------------------------------------------


def row_key(row: Mapping[str, Any]) -> tuple:
    return (
        row["seed"],
        row["seat"],
        row["axis"],
        row["opponent"],
        row["profile"],
    )


def expected_keys(
    seeds: Sequence[int],
    *,
    panel: Sequence[str] | None = None,
    axis2_refs: Sequence[str] | None = None,
    profiles: Sequence[str] | None = None,
    seats: Sequence[int] | None = None,
) -> set[tuple]:
    panel = list(DEFAULT_PANEL if panel is None else panel)
    axis2_refs = list(DEFAULT_AXIS2_REFS if axis2_refs is None else axis2_refs)
    profiles = list(DEFAULT_PROFILES if profiles is None else profiles)
    seats = list(DEFAULT_SEATS if seats is None else seats)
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


def validate_row_schema(row: Mapping[str, Any], label: str) -> tuple:
    """Validate the exact row schema, types, enums and bounds.

    Shared by CSV parsing and fresh in-memory validation so both paths accept
    and reject identically.
    """
    if not isinstance(row, Mapping):
        raise MatrixContractError(f"{label}: row must be a mapping")
    try:
        key = row_key(row)
    except (KeyError, TypeError) as exc:
        raise MatrixContractError(f"{label}: malformed row") from exc
    unknown = set(row) - set(ARENA_FIELDS)
    if unknown:
        raise MatrixContractError(
            f"{label}: row {key} has unknown fields {sorted(unknown)!r}"
        )
    for field in ARENA_FIELDS:
        if field not in row:
            raise MatrixContractError(f"{label}: row {key} missing field {field}")
    for field in STRING_FIELDS:
        value = row[field]
        if not isinstance(value, str) or value == "":
            raise MatrixContractError(
                f"{label}: row {key} field {field} must be a non-empty string, "
                f"got {value!r}"
            )
    for field in INT_FIELDS:
        _require_int(row[field], field, label, key)
    score = row["score"]
    if type(score) is bool or not isinstance(score, (int, float)):
        raise MatrixContractError(f"{label}: row {key} non-numeric score {score!r}")
    if not math.isfinite(float(score)) or score not in (0.0, 0.5, 1.0):
        raise MatrixContractError(
            f"{label}: row {key} non-canonical score value {score!r}"
        )
    if row["seat"] not in DEFAULT_SEATS:
        raise MatrixContractError(
            f"{label}: row {key} invalid seat={row['seat']!r}"
        )
    if row["axis"] not in (1, 2):
        raise MatrixContractError(
            f"{label}: row {key} invalid axis={row['axis']!r}"
        )
    if row["profile"] not in DEFAULT_PROFILES:
        raise MatrixContractError(
            f"{label}: row {key} invalid profile={row['profile']!r}"
        )
    for field in FLAG_FIELDS:
        if row[field] not in (0, 1):
            raise MatrixContractError(
                f"{label}: row {key} invalid flag {field}={row[field]!r} "
                "(expected 0 or 1)"
            )
    for field in NONNEG_FIELDS:
        if row[field] < 0:
            raise MatrixContractError(
                f"{label}: row {key} negative {field}={row[field]!r}"
            )
    return key


def parse_rows(text: str) -> list[dict[str, Any]]:
    reader = csv.reader(io.StringIO(text), strict=True)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise MatrixContractError("empty arena CSV output") from exc
    if header != ARENA_FIELDS:
        raise MatrixContractError(
            "arena CSV schema mismatch: expected header "
            f"{ARENA_FIELDS!r}, got {header!r}"
        )
    rows: list[dict[str, Any]] = []
    for line_no, raw in enumerate(reader, start=2):
        if len(raw) != len(ARENA_FIELDS):
            raise MatrixContractError(
                f"arena CSV schema error at line {line_no}: expected "
                f"{len(ARENA_FIELDS)} fields, got {len(raw)}"
            )
        row: dict[str, Any] = {}
        for field, value in zip(ARENA_FIELDS, raw):
            if field in STRING_FIELDS:
                row[field] = value
            elif field == "score":
                if value not in SCORE_TOKENS:
                    raise MatrixContractError(
                        f"arena CSV schema error at line {line_no}: non-canonical "
                        f"score {value!r} (expected '0', '0.5', or '1')"
                    )
                row[field] = SCORE_TOKENS[value]
            elif field in FLOAT_FIELDS:
                raise MatrixContractError(
                    f"arena CSV schema error at line {line_no}: unexpected float field {field}"
                )
            else:
                if not re.fullmatch(r"-?[0-9]+", value):
                    raise MatrixContractError(
                        f"arena CSV schema error at line {line_no}: invalid integer "
                        f"{value!r} for {field}"
                    )
                row[field] = int(value)
        validate_row_schema(row, f"arena CSV line {line_no}")
        rows.append(row)
    return rows


def rows_to_csv(rows: Iterable[Mapping[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=ARENA_FIELDS,
        lineterminator="\n",
        extrasaction="raise",
    )
    writer.writeheader()
    for row in rows:
        converted: dict[str, Any] = {}
        for field in ARENA_FIELDS:
            value = row[field]
            if field == "score":
                if value == 0.0:
                    value = "0"
                elif value == 1.0:
                    value = "1"
                elif value == 0.5:
                    value = "0.5"
                else:
                    raise MatrixContractError(
                        f"non-canonical score value {value!r} for field score"
                    )
            converted[field] = value
        writer.writerow(converted)
    return buf.getvalue()


def _require_int(value: Any, name: str, label: str, key: Any) -> int:
    if type(value) is not int:
        raise MatrixContractError(
            f"{label}: row {key} field {name} must be integer, got {value!r}"
        )
    return value


def validate_row_semantics(row: Mapping[str, Any], label: str) -> None:
    key = validate_row_schema(row, label)
    score = row["score"]

    turns = row["turns"]
    own_hp = row["own_hp"]
    enemy_hp = row["enemy_hp"]
    early = row["early"]
    late = row["late"]
    cand_faults = row["cand_faults"]
    opp_faults = row["opp_faults"]
    start_hp = hp_for_seed(row["seed"])
    if not (1 <= turns <= 250):
        raise MatrixContractError(f"{label}: row {key} turns={turns} outside [1, 250]")
    if cand_faults == 1:
        if own_hp != -1:
            raise MatrixContractError(
                f"{label}: row {key} cand_faults=1 requires own_hp=-1 (got {own_hp})"
            )
    elif not (0 <= own_hp <= start_hp):
        raise MatrixContractError(
            f"{label}: row {key} cand_faults=0 requires 0<=own_hp<={start_hp} "
            f"(got {own_hp})"
        )
    if opp_faults == 1:
        if enemy_hp != -1:
            raise MatrixContractError(
                f"{label}: row {key} opp_faults=1 requires enemy_hp=-1 (got {enemy_hp})"
            )
    elif not (0 <= enemy_hp <= start_hp):
        raise MatrixContractError(
            f"{label}: row {key} opp_faults=0 requires 0<=enemy_hp<={start_hp} "
            f"(got {enemy_hp})"
        )
    expected_score = 1.0 if own_hp > enemy_hp else (0.0 if own_hp < enemy_hp else 0.5)
    if float(score) != expected_score:
        raise MatrixContractError(
            f"{label}: row {key} score={score} contradicts own_hp={own_hp} "
            f"enemy_hp={enemy_hp} (expected {expected_score})"
        )
    exp_early = 1 if (own_hp == 0 and turns <= 100) else 0
    exp_late = 1 if (own_hp == 0 and turns > 100) else 0
    if early != exp_early or late != exp_late:
        raise MatrixContractError(
            f"{label}: row {key} early/late=({early},{late}) contradicts "
            f"own_hp={own_hp} turns={turns} (expected ({exp_early},{exp_late}))"
        )
    if (
        turns < 250
        and cand_faults == 0
        and opp_faults == 0
        and own_hp > 0
        and enemy_hp > 0
    ):
        raise MatrixContractError(
            f"{label}: row {key} ended early at turns={turns} with both queens alive "
            f"({own_hp}/{enemy_hp}) and no faults"
        )
    if row["knights"] + row["giants"] + row["archers"] != row["orders"]:
        raise MatrixContractError(
            f"{label}: row {key} purchase sum "
            f"{row['knights']}+{row['giants']}+{row['archers']} "
            f"!= orders={row['orders']}"
        )
    if row["batches"] > row["orders"]:
        raise MatrixContractError(
            f"{label}: row {key} batches={row['batches']} > orders={row['orders']}"
        )
    if row["late_k"] > row["knights"]:
        raise MatrixContractError(
            f"{label}: row {key} late_k={row['late_k']} > knights={row['knights']}"
        )
    if row["late_k"] > row["late_requests"]:
        raise MatrixContractError(
            f"{label}: row {key} late_k={row['late_k']} > "
            f"late_requests={row['late_requests']}"
        )
    if turns <= 180 and (row["late_k"] != 0 or row["late_requests"] != 0):
        raise MatrixContractError(
            f"{label}: row {key} turns={turns}<=180 has nonzero late activity "
            f"(late_k={row['late_k']}, late_requests={row['late_requests']})"
        )
    queen_actions = (
        row["builds_mine"]
        + row["builds_tower"]
        + row["builds_bar_k"]
        + row["builds_bar_g"]
        + row["repairs"]
        + row["travels"]
    )
    if queen_actions > turns:
        raise MatrixContractError(
            f"{label}: row {key} queen_actions={queen_actions} exceeds turns={turns}"
        )
    if row["idle_cash_turns"] > turns:
        raise MatrixContractError(
            f"{label}: row {key} idle_cash_turns={row['idle_cash_turns']} "
            f"exceeds turns={turns}"
        )
    if turns < 2 and (
        row["orders"] != 0
        or row["batches"] != 0
        or row["hits"] != 0
        or row["giant_tower_hits"] != 0
    ):
        raise MatrixContractError(
            f"{label}: row {key} turns={turns}<2 has impossible combat/production activity"
        )
    if turns < 6 and row["batches"] != 0:
        raise MatrixContractError(
            f"{label}: row {key} turns={turns}<6 has impossible spawn activity"
        )
    if turns < 7 and row["hits"] != 0:
        raise MatrixContractError(
            f"{label}: row {key} turns={turns}<7 has impossible hit activity"
        )
    spent = 80 * row["knights"] + 100 * row["archers"] + 140 * row["giants"]
    if spent > 100 + row["gold"]:
        raise MatrixContractError(
            f"{label}: row {key} purchase cost {spent} exceeds 100 + "
            f"gold={row['gold']}"
        )
    max_gold = min(8400, row["builds_mine"] * turns)
    if row["gold"] > max_gold:
        raise MatrixContractError(
            f"{label}: row {key} gold={row['gold']} exceeds max plausible "
            f"{max_gold} (builds_mine={row['builds_mine']}, turns={turns})"
        )
    k_batches_max = min(row["batches"], row["knights"])
    max_hits = min(100 * k_batches_max, start_hp + 4 * k_batches_max)
    if row["hits"] > max_hits:
        raise MatrixContractError(
            f"{label}: row {key} hits={row['hits']} exceeds max plausible {max_hits}"
        )
    g_batches_max = min(row["batches"], row["giants"])
    max_giant_hits = 10 * turns + 200 * g_batches_max
    if row["giant_tower_hits"] > max_giant_hits:
        raise MatrixContractError(
            f"{label}: row {key} giant_tower_hits={row['giant_tower_hits']} "
            f"exceeds max plausible {max_giant_hits}"
        )
    if cand_faults == 0 and row["cand_warnings"] == 0:
        if row["late_requests"] > row["orders"]:
            raise MatrixContractError(
                f"{label}: row {key} warning-free late_requests="
                f"{row['late_requests']} > orders={row['orders']}"
            )
        max_late_req = row["late_k"] + row["giants"] + row["archers"]
        if row["late_requests"] > max_late_req:
            raise MatrixContractError(
                f"{label}: row {key} warning-free late_requests="
                f"{row['late_requests']} > late_k+giants+archers={max_late_req}"
            )

    # Causal production invariants.
    knights = row["knights"]
    giants = row["giants"]
    batches = row["batches"]
    hits = row["hits"]
    giant_tower_hits = row["giant_tower_hits"]
    builds_tower = row["builds_tower"]
    builds_bar_k = row["builds_bar_k"]
    builds_bar_g = row["builds_bar_g"]
    no_faults = cand_faults == 0 and opp_faults == 0
    if knights > 0 and builds_bar_k <= 0:
        raise MatrixContractError(
            f"{label}: row {key} knights={knights} requires builds_bar_k>=1"
        )
    if giants > 0 and builds_bar_g <= 0:
        raise MatrixContractError(
            f"{label}: row {key} giants={giants} requires builds_bar_g>=1"
        )
    if hits > 0 and (knights <= 0 or batches <= 0 or builds_bar_k <= 0):
        raise MatrixContractError(
            f"{label}: row {key} hits={hits} requires Knight production "
            f"(knights={knights}, batches={batches}, "
            f"builds_bar_k={builds_bar_k})"
        )
    if giant_tower_hits > 0 and (
        giants <= 0 or batches <= 0 or builds_bar_g <= 0
    ):
        raise MatrixContractError(
            f"{label}: row {key} giant_tower_hits={giant_tower_hits} requires "
            f"Giant production (giants={giants}, batches={batches}, "
            f"builds_bar_g={builds_bar_g})"
        )

    # Causal combat invariants (non-fault rows only).
    if no_faults:
        if turns < 2 and (own_hp != start_hp or enemy_hp != start_hp):
            raise MatrixContractError(
                f"{label}: row {key} turns={turns}<2 has impossible HP change "
                f"own_hp={own_hp} enemy_hp={enemy_hp} start_hp={start_hp}"
            )
        if enemy_hp < start_hp and hits <= 0 and builds_tower <= 0:
            raise MatrixContractError(
                f"{label}: row {key} enemy_hp={enemy_hp} < start_hp={start_hp} "
                "without hits or tower damage source"
            )
        if hits > 0 and enemy_hp >= start_hp:
            raise MatrixContractError(
                f"{label}: row {key} hits={hits} contradicts "
                f"enemy_hp={enemy_hp} at start_hp={start_hp}"
            )
        max_enemy_hp_after_hits = max(0, start_hp - hits)
        if enemy_hp > max_enemy_hp_after_hits:
            raise MatrixContractError(
                f"{label}: row {key} enemy_hp={enemy_hp} exceeds "
                f"start_hp-hits={max_enemy_hp_after_hits} "
                f"(start_hp={start_hp}, hits={hits})"
            )


def validate_matrix(
    rows: Iterable[Mapping[str, Any]],
    seeds: Sequence[int],
    *,
    label: str = "matrix",
    panel: Sequence[str] | None = None,
    axis2_refs: Sequence[str] | None = None,
    profiles: Sequence[str] | None = None,
    seats: Sequence[int] | None = None,
) -> list[dict[str, Any]]:
    rows = list(rows)
    if not seeds:
        raise MatrixContractError(f"{label}: empty seed list")
    if len(seeds) != len(set(seeds)):
        raise MatrixContractError(f"{label}: duplicate layouts in seed list")
    eff_seeds = [effective_seed_48(int(s)) for s in seeds]
    if len(eff_seeds) != len(set(eff_seeds)):
        raise MatrixContractError(
            f"{label}: duplicate effective 48-bit layouts in seed list"
        )
    expected = expected_keys(
        seeds, panel=panel, axis2_refs=axis2_refs, profiles=profiles, seats=seats
    )
    if not expected:
        raise MatrixContractError(f"{label}: empty expected matrix")
    seen: set[tuple] = set()
    for index, row in enumerate(rows):
        try:
            key = row_key(row)
        except (KeyError, TypeError) as exc:
            raise MatrixContractError(f"{label}: malformed row at index {index}") from exc
        if key in seen:
            raise MatrixContractError(f"{label}: duplicate row key {key}")
        validate_row_semantics(row, label)
        seen.add(key)
    missing = expected - seen
    extra = seen - expected
    if missing or extra:
        missing_sample = sorted(missing)[:3]
        extra_sample = sorted(extra)[:3]
        raise MatrixContractError(
            f"{label}: matrix key mismatch: expected={len(expected)} "
            f"actual={len(seen)} missing={len(missing)} extra={len(extra)} "
            f"missing_sample={missing_sample} extra_sample={extra_sample}"
        )
    if len(rows) != len(expected):
        raise MatrixContractError(
            f"{label}: row count mismatch expected={len(expected)} actual={len(rows)}"
        )
    return sorted(rows, key=row_key)


def validate_required_groups(
    rows: Iterable[Mapping[str, Any]],
    *,
    panel: Sequence[str] | None = None,
    axis2_refs: Sequence[str] | None = None,
    profiles: Sequence[str] | None = None,
    seats: Sequence[int] | None = None,
    hp_bands: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, int]:
    """Fail closed when any required group is empty (zero denominator)."""
    rows = list(rows)
    panel = list(DEFAULT_PANEL if panel is None else panel)
    axis2_refs = list(DEFAULT_AXIS2_REFS if axis2_refs is None else axis2_refs)
    profiles = list(DEFAULT_PROFILES if profiles is None else profiles)
    seats = list(DEFAULT_SEATS if seats is None else seats)
    hp_bands = list(DEFAULT_HP_BANDS if hp_bands is None else hp_bands)
    if not rows:
        raise MatrixContractError("required groups: empty matrix")
    if (
        not profiles
        or not seats
        or not hp_bands
        or (not panel and not axis2_refs)
    ):
        raise MatrixContractError(
            "required groups: empty expected group configuration"
        )
    counts: dict[str, int] = {}

    def count_group(group_name: str, group_key: Any) -> None:
        n = counts.get(f"{group_name}:{group_key}", 0)
        counts[f"{group_name}:{group_key}"] = n + 1

    for row in rows:
        try:
            key = row_key(row)
        except (KeyError, TypeError) as exc:
            raise MatrixContractError("required groups: malformed row") from exc
        if row["profile"] not in profiles:
            raise MatrixContractError(
                f"required groups: row {key} unknown profile {row['profile']}"
            )
        if row["seat"] not in seats:
            raise MatrixContractError(
                f"required groups: row {key} unknown seat {row['seat']}"
            )
        count_group("profile", row["profile"])
        count_group("profile_seat", (row["profile"], row["seat"]))
        count_group("profile_axis_opponent", (row["profile"], row["axis"], row["opponent"]))
        hp = hp_for_seed(row["seed"])
        band = None
        for candidate in hp_bands:
            if candidate["min"] <= hp <= candidate["max"]:
                band = candidate["label"]
                break
        if band is None:
            raise MatrixContractError(
                f"required groups: row {key} hp={hp} outside bands"
            )
        count_group("profile_hp_band", (row["profile"], band))
    required: list[tuple[str, Any]] = []
    for profile in profiles:
        required.append(("profile", profile))
        for seat in seats:
            required.append(("profile_seat", (profile, seat)))
        for opponent in panel:
            required.append(("profile_axis_opponent", (profile, 1, opponent)))
        for ref in axis2_refs:
            required.append(("profile_axis_opponent", (profile, 2, ref)))
        for band in hp_bands:
            required.append(("profile_hp_band", (profile, band["label"])))
    for group_name, group_key in required:
        if counts.get(f"{group_name}:{group_key}", 0) <= 0:
            raise MatrixContractError(
                f"required group empty (zero denominator): {group_name}:{group_key}"
            )
    return counts


# ---------------------------------------------------------------------------
# Exact integer half-point bootstrap and fail-closed gain gates
# ---------------------------------------------------------------------------


def _score_half_points(score: Any) -> int:
    if type(score) is bool or not isinstance(score, (int, float)):
        raise MatrixContractError(f"invalid score {score!r}")
    if not math.isfinite(float(score)) or float(score) not in (0.0, 0.5, 1.0):
        raise MatrixContractError(f"non-canonical score {score!r}")
    return int(round(float(score) * 2))


def bootstrap_ci_exact(
    cand_rows: Iterable[Mapping[str, Any]],
    base_rows: Iterable[Mapping[str, Any]],
    seeds: Sequence[int],
    *,
    resamples: int | None = None,
    rng_seed: int | None = None,
    lower_index: int | None = None,
    upper_index: int | None = None,
) -> dict[str, Any] | None:
    resamples = DEFAULT_BOOTSTRAP["resamples"] if resamples is None else int(resamples)
    rng_seed = DEFAULT_BOOTSTRAP["rng_seed"] if rng_seed is None else int(rng_seed)
    lower_index = (
        DEFAULT_BOOTSTRAP["lower_index"] if lower_index is None else int(lower_index)
    )
    upper_index = (
        DEFAULT_BOOTSTRAP["upper_index"] if upper_index is None else int(upper_index)
    )
    if resamples <= 0 or not (0 <= lower_index <= upper_index < resamples):
        return None
    if not seeds:
        return None
    if len(seeds) != len(set(seeds)):
        return None
    if len({effective_seed_48(int(s)) for s in seeds}) != len(seeds):
        return None
    base_map: dict[tuple, Mapping[str, Any]] = {}
    for row in base_rows:
        try:
            key = row_key(row)
        except (KeyError, TypeError):
            return None
        if key in base_map:
            return None
        base_map[key] = row
    cand_list = list(cand_rows)
    cand_map: dict[tuple, Mapping[str, Any]] = {}
    for row in cand_list:
        try:
            key = row_key(row)
        except (KeyError, TypeError):
            return None
        if key in cand_map:
            return None
        cand_map[key] = row
    if not cand_list or len(cand_map) != len(base_map):
        return None
    by_layout: dict[int, list[int]] = {int(seed): [] for seed in seeds}
    for row in cand_list:
        try:
            seed = row["seed"]
            key = row_key(row)
        except (KeyError, TypeError):
            return None
        if seed not in by_layout:
            return None
        base = base_map.get(key)
        if base is None:
            return None
        try:
            diff_hp2 = _score_half_points(row["score"]) - _score_half_points(
                base["score"]
            )
        except MatrixContractError:
            return None
        by_layout[seed].append(diff_hp2)
    counts = {len(by_layout[seed]) for seed in by_layout}
    if len(counts) != 1:
        return None
    m = next(iter(counts))
    if m <= 0:
        return None
    values = [sum(by_layout[seed]) for seed in seeds]
    rng = random.Random(rng_seed)
    n = len(values)
    samples: list[int] = []
    for _ in range(resamples):
        total = 0
        for _ in range(n):
            total += values[rng.randrange(n)]
        samples.append(total)
    samples.sort()
    lower_hp2 = samples[lower_index]
    upper_hp2 = samples[upper_index]
    denom = 2 * n * m
    if denom <= 0:
        return None
    return {
        "resamples": resamples,
        "rng_seed": rng_seed,
        "lower_index": lower_index,
        "upper_index": upper_index,
        "lower_half_points": lower_hp2,
        "upper_half_points": upper_hp2,
        "denominator": denom,
        "layouts": n,
        "games_per_layout": m,
        "lower_pp": 0.0 if lower_hp2 == 0 else (lower_hp2 * 100.0) / denom,
        "upper_pp": 0.0 if upper_hp2 == 0 else (upper_hp2 * 100.0) / denom,
    }


def _as_fraction(value: Any) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool):
        raise MatrixContractError("boolean is not a numeric threshold")
    if isinstance(value, int):
        return Fraction(value, 1)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise MatrixContractError("non-finite threshold")
        return Fraction(str(value))
    if isinstance(value, str):
        return Fraction(value)
    raise MatrixContractError(f"unsupported threshold type {type(value).__name__}")


def ci_lower_meets_exact(
    ci: Mapping[str, Any] | None,
    min_pp: Any = 0,
    *,
    strict: bool = True,
) -> bool:
    """Compare the CI lower bound using exact integer half-points only.

    Missing CI data, non-integer half-points, or a non-positive denominator
    always fail closed (return False). Floating point ``lower_pp`` is never
    consulted for the decision.
    """
    if not isinstance(ci, Mapping):
        return False
    lower_hp2 = ci.get("lower_half_points")
    denom = ci.get("denominator")
    if type(lower_hp2) is not int or type(denom) is not int:
        return False
    if denom <= 0:
        return False
    try:
        lhs = Fraction(lower_hp2 * 100, denom)
        rhs = _as_fraction(min_pp)
    except (MatrixContractError, ZeroDivisionError):
        return False
    return lhs > rhs if strict else lhs >= rhs


def ci_lower_positive_exact(ci: Mapping[str, Any] | None) -> bool:
    return ci_lower_meets_exact(ci, 0, strict=True)


def gain_gate_exact(
    cand_rows: Iterable[Mapping[str, Any]],
    base_rows: Iterable[Mapping[str, Any]],
    seeds: Sequence[int],
    *,
    min_gain_pp: Any = 0,
    gain_strict: bool = False,
    ci_lower_min_pp: Any = 0,
    ci_lower_strict: bool = True,
    bootstrap_cfg: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Exact-arithmetic paired gain + whole-layout bootstrap CI gate."""
    bootstrap_cfg = dict(DEFAULT_BOOTSTRAP if bootstrap_cfg is None else bootstrap_cfg)
    ci = bootstrap_ci_exact(
        cand_rows,
        base_rows,
        seeds,
        resamples=bootstrap_cfg.get("resamples", DEFAULT_BOOTSTRAP["resamples"]),
        rng_seed=bootstrap_cfg.get("rng_seed", DEFAULT_BOOTSTRAP["rng_seed"]),
        lower_index=bootstrap_cfg.get("lower_index", DEFAULT_BOOTSTRAP["lower_index"]),
        upper_index=bootstrap_cfg.get("upper_index", DEFAULT_BOOTSTRAP["upper_index"]),
    )
    if ci is None:
        return {
            "passed": False,
            "fail_closed": True,
            "reason": "bootstrap_ci_unavailable",
            "gain_half_points_sum": None,
            "denominator": None,
            "gain_pp": None,
            "ci": None,
            "gain_ok": False,
            "ci_ok": False,
        }
    cand_list = list(cand_rows)
    base_map: dict[tuple, Mapping[str, Any]] = {}
    for row in base_rows:
        base_map[row_key(row)] = row
    total_hp2 = 0
    common = 0
    for row in cand_list:
        base = base_map.get(row_key(row))
        if base is None:
            return {
                "passed": False,
                "fail_closed": True,
                "reason": "unpaired_rows",
                "gain_half_points_sum": None,
                "denominator": None,
                "gain_pp": None,
                "ci": ci,
                "gain_ok": False,
                "ci_ok": False,
            }
        total_hp2 += _score_half_points(row["score"]) - _score_half_points(
            base["score"]
        )
        common += 1
    denominator = 2 * common
    if denominator <= 0:
        return {
            "passed": False,
            "fail_closed": True,
            "reason": "zero_denominator",
            "gain_half_points_sum": total_hp2,
            "denominator": denominator,
            "gain_pp": None,
            "ci": ci,
            "gain_ok": False,
            "ci_ok": False,
        }
    gain_pp = Fraction(total_hp2 * 100, denominator)
    threshold = _as_fraction(min_gain_pp)
    gain_ok = gain_pp > threshold if gain_strict else gain_pp >= threshold
    ci_ok = ci_lower_meets_exact(ci, ci_lower_min_pp, strict=ci_lower_strict)
    passed = bool(gain_ok and ci_ok)
    return {
        "passed": passed,
        "fail_closed": False,
        "reason": None if passed else "gate_threshold_not_met",
        "gain_half_points_sum": total_hp2,
        "denominator": denominator,
        "gain_pp": float(gain_pp),
        "gain_pp_fraction": f"{gain_pp.numerator}/{gain_pp.denominator}",
        "min_gain_pp": float(threshold),
        "ci_lower_min_pp": float(_as_fraction(ci_lower_min_pp)),
        "gain_ok": bool(gain_ok),
        "ci_ok": bool(ci_ok),
        "ci": ci,
    }


# ---------------------------------------------------------------------------
# Cache digest sidecars and corrupted-cache rejection
# ---------------------------------------------------------------------------


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def cache_digest_path(cache: Path) -> Path:
    cache = Path(cache)
    return cache.with_suffix(".sha256")


def _require_sha256_token(value: Any, name: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise MatrixContractError(f"invalid {name} digest")
    return value


def write_cache_digest(cache: Path, csv_bytes: bytes, manifest_sha256: str) -> Path:
    manifest_sha256 = _require_sha256_token(manifest_sha256, "manifest")
    meta = {
        "csv_sha256": sha256_bytes(csv_bytes),
        "manifest_sha256": manifest_sha256,
    }
    sidecar = cache_digest_path(cache)
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    sidecar.write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return sidecar


def verify_cache_digest(cache: Path, csv_bytes: bytes, manifest_sha256: str) -> None:
    manifest_sha256 = _require_sha256_token(manifest_sha256, "manifest")
    sidecar = cache_digest_path(cache)
    if not sidecar.is_file():
        raise MatrixContractError(
            f"missing baseline cache digest sidecar: {sidecar.name}"
        )
    try:
        meta = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MatrixContractError(
            f"corrupt baseline cache digest sidecar: {sidecar.name}"
        ) from exc
    if not isinstance(meta, dict):
        raise MatrixContractError(
            f"corrupt baseline cache digest sidecar: {sidecar.name}"
        )
    expected_csv = meta.get("csv_sha256")
    expected_manifest = meta.get("manifest_sha256")
    if not isinstance(expected_csv, str) or not re.fullmatch(
        r"[0-9a-f]{64}", expected_csv
    ):
        raise MatrixContractError(
            f"corrupt baseline cache digest sidecar: {sidecar.name}"
        )
    if not isinstance(expected_manifest, str):
        raise MatrixContractError(
            f"corrupt baseline cache digest sidecar: {sidecar.name}"
        )
    actual_csv = sha256_bytes(csv_bytes)
    if not hmac.compare_digest(expected_csv, actual_csv):
        raise MatrixContractError(
            f"baseline cache CSV digest mismatch: expected {expected_csv}, "
            f"got {actual_csv}"
        )
    if not hmac.compare_digest(expected_manifest, manifest_sha256):
        raise MatrixContractError(
            f"baseline cache manifest digest mismatch: expected "
            f"{expected_manifest}, got {manifest_sha256}"
        )


def write_matrix_cache(
    cache: Path,
    rows: Iterable[Mapping[str, Any]],
    manifest_sha256: str,
) -> bytes:
    cache = Path(cache)
    csv_bytes = rows_to_csv(rows).encode("utf-8")
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(csv_bytes)
    write_cache_digest(cache, csv_bytes, manifest_sha256)
    return csv_bytes


def validate_cached_matrix(
    cache: Path,
    manifest_sha256: str,
    seeds: Sequence[int],
    *,
    label: str = "cached baseline matrix",
    panel: Sequence[str] | None = None,
    axis2_refs: Sequence[str] | None = None,
    profiles: Sequence[str] | None = None,
    seats: Sequence[int] | None = None,
) -> list[dict[str, Any]]:
    cache = Path(cache)
    try:
        raw_bytes = cache.read_bytes()
    except OSError as exc:
        raise MatrixContractError(f"cannot read {label}: {cache.name}") from exc
    verify_cache_digest(cache, raw_bytes, manifest_sha256)
    try:
        rows = parse_rows(raw_bytes.decode("utf-8"))
        return validate_matrix(
            rows,
            seeds,
            label=label,
            panel=panel,
            axis2_refs=axis2_refs,
            profiles=profiles,
            seats=seats,
        )
    except (UnicodeDecodeError, MatrixContractError) as exc:
        raise MatrixContractError(f"invalid {label}: {exc}") from exc


def load_or_compute_cached_matrix(
    cache: Path,
    manifest_sha256: str,
    seeds: Sequence[int],
    compute_rows: Callable[[], Iterable[Mapping[str, Any]]],
    *,
    refresh: bool = False,
    label: str = "cached baseline matrix",
    panel: Sequence[str] | None = None,
    axis2_refs: Sequence[str] | None = None,
    profiles: Sequence[str] | None = None,
    seats: Sequence[int] | None = None,
) -> tuple[list[dict[str, Any]], Path]:
    cache = Path(cache)
    if cache.is_file() and not refresh:
        rows = validate_cached_matrix(
            cache,
            manifest_sha256,
            seeds,
            label=label,
            panel=panel,
            axis2_refs=axis2_refs,
            profiles=profiles,
            seats=seats,
        )
        return rows, cache
    rows = validate_matrix(
        compute_rows(),
        seeds,
        label=label,
        panel=panel,
        axis2_refs=axis2_refs,
        profiles=profiles,
        seats=seats,
    )
    write_matrix_cache(cache, rows, manifest_sha256)
    return rows, cache


# ---------------------------------------------------------------------------
# Transitive g++ -MM manifests and binary cache keys
# ---------------------------------------------------------------------------


def display_path(path: Path) -> str:
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return os.path.relpath(str(resolved), str(ROOT.resolve())).replace(os.sep, "/")


def _resolve_path(path: str | os.PathLike[str]) -> Path:
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    return p.resolve()


def sanitized_compile_env(
    base: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return a subprocess environment without ambient compiler search paths."""
    env = dict(os.environ if base is None else base)
    for name in SANITIZED_COMPILER_ENV_VARS:
        env.pop(name, None)
    return env


@lru_cache(maxsize=None)
def compiler_version(compiler: str = "g++") -> str:
    proc = subprocess.run(
        [compiler, "--version"],
        check=False,
        text=True,
        capture_output=True,
        env=sanitized_compile_env(),
    )
    if proc.returncode != 0:
        raise MatrixContractError(
            f"failed to query compiler version: {proc.stderr.strip()}"
        )
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line:
            return line
    raise MatrixContractError(f"empty compiler version output from {compiler}")


@dataclass(frozen=True)
class CompileSpec:
    source: Path
    cxx: tuple[str, ...] = tuple(CXX)
    defines: tuple[str, ...] = ()
    include_dirs: tuple[str, ...] = ()
    tag: str = "arena"

    def resolved_source(self) -> Path:
        return _resolve_path(self.source)

    def flags(self) -> list[str]:
        flags = list(self.cxx)
        for define in self.defines:
            if not define.startswith("-D"):
                raise MatrixContractError(f"define must start with -D: {define!r}")
        flags.extend(self.defines)
        for directory in self.include_dirs:
            flags.append(f"-I{_resolve_path(directory)}")
        return flags

    def compile_command(self, output: Path) -> list[str]:
        return [*self.flags(), str(self.resolved_source()), "-o", str(output)]

    def dependency_command(self) -> list[str]:
        return [*self.flags(), "-MM", str(self.resolved_source())]

    def config(self) -> dict[str, Any]:
        return {
            "source": display_path(self.resolved_source()),
            "compiler_flags": self.flags(),
            "defines": list(self.defines),
            "include_dirs": [display_path(_resolve_path(d)) for d in self.include_dirs],
            "tag": self.tag,
            "sanitized_env_vars": list(SANITIZED_COMPILER_ENV_VARS),
        }


def discover_preprocessor_dependencies(spec: CompileSpec) -> list[Path]:
    proc = subprocess.run(
        spec.dependency_command(),
        check=False,
        cwd=ROOT,
        text=True,
        capture_output=True,
        env=sanitized_compile_env(),
    )
    if proc.returncode != 0:
        raise MatrixContractError(
            f"failed to discover preprocessor dependencies for "
            f"{display_path(spec.resolved_source())}: {proc.stderr.strip()}"
        )
    joined = re.sub(r"\\\r?\n", " ", proc.stdout)
    _, sep, rhs = joined.partition(":")
    if not sep:
        raise MatrixContractError(
            f"unexpected g++ -MM output for {display_path(spec.resolved_source())}: "
            f"{proc.stdout.strip()}"
        )
    resolved_paths: set[Path] = set()
    for token in shlex.split(rhs):
        p = Path(token)
        if not p.is_absolute():
            p = ROOT / p
        resolved = p.resolve()
        if resolved.is_file():
            resolved_paths.add(resolved)
    resolved_paths.add(spec.resolved_source())
    return sorted(resolved_paths)


def dependency_manifest_for(
    spec: CompileSpec,
    extra_files: Iterable[Path | tuple[str, Path]] = (),
) -> dict[str, Any]:
    if not spec.resolved_source().is_file():
        raise MatrixContractError(
            f"missing source for dependency manifest: {display_path(spec.resolved_source())}"
        )
    roles: dict[Path, set[str]] = {}

    def add(role: str, path: Path) -> None:
        resolved = _resolve_path(path)
        if not resolved.is_file():
            raise MatrixContractError(
                f"missing dependency for role {role}: {display_path(resolved)}"
            )
        roles.setdefault(resolved, set()).add(role)

    add("source", spec.resolved_source())
    for dep in discover_preprocessor_dependencies(spec):
        add("preprocessor_dependency", dep)
    for item in extra_files:
        if isinstance(item, tuple) and len(item) == 2:
            role, path = item
            add(str(role), Path(path))
        else:
            add("extra_file", Path(item))
    files = []
    for path in sorted(roles, key=display_path):
        files.append(
            {
                "path": display_path(path),
                "sha256": sha256_file(path),
                "roles": sorted(roles[path]),
            }
        )
    config = spec.config()
    comp_ver = compiler_version(spec.cxx[0] if spec.cxx else "g++")
    digest = hashlib.sha256()
    digest.update(SCHEMA.encode("utf-8") + b"\n")
    digest.update(
        json.dumps(
            config, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")
        + b"\n"
    )
    digest.update(b"COMPILER=" + comp_ver.encode("utf-8") + b"\n")
    for entry in files:
        digest.update(entry["path"].encode("utf-8"))
        digest.update(b"\0")
        digest.update(entry["sha256"].encode("ascii"))
        digest.update(b"\0")
        digest.update(",".join(entry["roles"]).encode("utf-8"))
        digest.update(b"\n")
    return {
        "schema": SCHEMA,
        "config": config,
        "compiler_flags": config["compiler_flags"],
        "compiler_version": comp_ver,
        "sanitized_env_vars": list(SANITIZED_COMPILER_ENV_VARS),
        "files": files,
        "sha256": digest.hexdigest(),
    }


# Compatibility alias matching the CR-010 scorer naming convention.
manifest_for = dependency_manifest_for


def binary_cache_path(
    spec: CompileSpec,
    manifest: Mapping[str, Any],
    build_dir: Path,
) -> Path:
    tag = re.sub(r"[^A-Za-z0-9_.-]+", "_", spec.tag or "arena").strip("_") or "arena"
    key_material = json.dumps(
        {
            "manifest_sha256": manifest["sha256"],
            "config": spec.config(),
            "compiler_version": compiler_version(spec.cxx[0] if spec.cxx else "g++"),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()[:16]
    return Path(build_dir) / f"{tag}_{key}"


def binary_digest_path(binary: Path) -> Path:
    binary = Path(binary)
    return binary.with_name(binary.name + ".bin.sha256")


def write_binary_digest(binary: Path) -> Path:
    binary = Path(binary)
    digest = sha256_file(binary)
    sidecar = binary_digest_path(binary)
    tmp = sidecar.with_name(f"{sidecar.name}.tmp{os.getpid()}")
    tmp.write_text(digest + "\n", encoding="utf-8")
    os.replace(tmp, sidecar)
    return sidecar


def verify_binary_digest(binary: Path) -> bool:
    binary = Path(binary)
    try:
        if not binary.is_file() or binary.stat().st_size <= 0:
            return False
        sidecar = binary_digest_path(binary)
        if not sidecar.is_file():
            return False
        expected = sidecar.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            return False
        actual = sha256_file(binary)
        return hmac.compare_digest(expected, actual)
    except OSError:
        return False


def compile_spec(
    spec: CompileSpec,
    manifest: Mapping[str, Any] | None = None,
    *,
    build_dir: Path | None = None,
    force_rebuild: bool = False,
) -> Path:
    manifest = (
        dependency_manifest_for(spec) if manifest is None else manifest
    )
    if manifest.get("sha256") != dependency_manifest_for(spec)["sha256"]:
        raise MatrixContractError(
            "provided dependency manifest does not match the current compile spec"
        )
    build_dir = (
        ROOT / "build" / "cr011" / "w0" / "contracts" / "cache"
        if build_dir is None
        else Path(build_dir)
    )
    build_dir.mkdir(parents=True, exist_ok=True)
    binary = binary_cache_path(spec, manifest, build_dir)
    if (
        binary.is_file()
        and not force_rebuild
        and verify_binary_digest(binary)
    ):
        return binary
    tmp = binary.with_name(f"{binary.name}.tmp{os.getpid()}")
    proc = subprocess.run(
        spec.compile_command(tmp),
        check=False,
        cwd=ROOT,
        text=True,
        capture_output=True,
        env=sanitized_compile_env(),
    )
    if proc.returncode != 0:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise MatrixContractError(
            f"compile failed for {display_path(spec.resolved_source())}: "
            f"{proc.stderr.strip()}"
        )
    try:
        if not tmp.is_file() or tmp.stat().st_size <= 0:
            raise MatrixContractError(
                f"compile produced empty binary for "
                f"{display_path(spec.resolved_source())}"
            )
        os.replace(tmp, binary)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    write_binary_digest(binary)
    return binary


__all__ = [
    "ARENA_FIELDS",
    "CXX",
    "CompileSpec",
    "DEFAULT_AXIS2_REFS",
    "DEFAULT_BOOTSTRAP",
    "DEFAULT_HP_BANDS",
    "DEFAULT_PANEL",
    "DEFAULT_PROFILES",
    "DEFAULT_SEATS",
    "MatrixContractError",
    "RNG_MASK_48",
    "SCORE_TOKENS",
    "SANITIZED_COMPILER_ENV_VARS",
    "binary_cache_path",
    "binary_digest_path",
    "bootstrap_ci_exact",
    "cache_digest_path",
    "ci_lower_meets_exact",
    "ci_lower_positive_exact",
    "compile_spec",
    "compiler_version",
    "dependency_manifest_for",
    "discover_preprocessor_dependencies",
    "display_path",
    "effective_seed_48",
    "expected_keys",
    "gain_gate_exact",
    "hp_for_seed",
    "load_or_compute_cached_matrix",
    "load_seeds",
    "manifest_for",
    "parse_rows",
    "row_key",
    "rows_to_csv",
    "sanitized_compile_env",
    "sha256_bytes",
    "sha256_file",
    "validate_cached_matrix",
    "validate_matrix",
    "validate_required_groups",
    "validate_row_schema",
    "validate_row_semantics",
    "verify_binary_digest",
    "verify_cache_digest",
    "write_binary_digest",
    "write_cache_digest",
    "write_matrix_cache",
]
