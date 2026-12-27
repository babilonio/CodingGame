#!/usr/bin/env python3
"""Strict aggregator for CR-011 per-game structural turn-event metrics.

The input is JSONL where each line is one serialized GameMetrics row emitted by
``event_metrics.hpp`` (schema version 2). Validation is fail-closed: missing or
extra fields, wrong types, inconsistent derived fields, non-finite numbers,
incomplete pairs and duplicate pair sides are rejected. Aggregated ratios are
recomputed from summed integer numerators and denominators; if a denominator is
zero the ratio is ``None`` (JSON null) and listed in ``undefined_rates``.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

SCHEMA_VERSION = 2
LATE_START_TURN = 181
EARLY_CATASTROPHE_TURN = 100

# Keep this in exact sync with visit_metrics_fields() in event_metrics.hpp.
FIELDS: tuple[str, ...] = (
    "schema_version",
    "game_id",
    "pair_id",
    "family",
    "profile",
    "side",
    "seat",
    "outcome",
    "configured_horizon",
    "queen_death_turn",
    "actual_terminal_turn",
    "early_catastrophe",
    "survived_t100",
    "order_requests_total",
    "build_orders_requested",
    "train_orders_requested",
    "giant_build_orders_requested",
    "purchases_accepted_total",
    "knight_purchases_accepted",
    "giant_purchases_accepted",
    "builds_completed_total",
    "giant_builds_completed",
    "batches_spawned_total",
    "knight_batches_spawned",
    "giant_batches_spawned",
    "engagements_total",
    "actual_damage_total",
    "knight_contact_damage_total",
    "projects_started",
    "projects_completed",
    "projects_abandoned",
    "projects_open",
    "project_abandonment_rate",
    "project_travel_turns_total",
    "wasted_project_travel_turns",
    "wasted_project_travel_share",
    "repeated_failed_projects",
    "knight_batches_useful",
    "useful_knight_batch_rate",
    "pressure_gap_turns",
    "pressure_active_turns",
    "mine_loss_count",
    "raid_recoveries_completed",
    "raid_recoveries_pending",
    "raid_recovery_turns_total",
    "raid_recovery_turns_max",
    "raid_recovery_turns_mean",
    "income_turns_observed",
    "protected_income_total",
    "exposed_income_total",
    "total_income_total",
    "protected_income_share",
    "defense_turns_observed",
    "connected_defense_turns",
    "connected_defense_share",
    "pursuit_turns",
    "unprotected_retreat_turns",
    "unprotected_retreat_share",
    "decision_roots_evaluated",
    "decision_perturbations_evaluated",
    "fragile_decision_roots",
    "decision_flips",
    "fragile_decision_root_rate",
    "decision_flip_rate",
    "late_start_turn",
    "late_exposed_turns",
    "late_purchases_accepted",
    "late_purchases_per_exposed_turn",
    "late_knight_batches_spawned",
    "late_knight_batches_useful",
    "late_useful_knight_batch_rate",
    "late_knight_contact_damage",
    "late_unproductive_purchases",
)

STR_FIELDS: tuple[str, ...] = (
    "game_id",
    "pair_id",
    "family",
    "profile",
    "side",
    "outcome",
)
OPT_INT_FIELDS: tuple[str, ...] = (
    "queen_death_turn",
    "raid_recovery_turns_max",
)
OPT_FLOAT_FIELDS: tuple[str, ...] = (
    "project_abandonment_rate",
    "wasted_project_travel_share",
    "useful_knight_batch_rate",
    "raid_recovery_turns_mean",
    "protected_income_share",
    "connected_defense_share",
    "unprotected_retreat_share",
    "fragile_decision_root_rate",
    "decision_flip_rate",
    "late_purchases_per_exposed_turn",
    "late_useful_knight_batch_rate",
)
INT_FIELDS: tuple[str, ...] = tuple(
    f for f in FIELDS if f not in STR_FIELDS and f not in OPT_INT_FIELDS and f not in OPT_FLOAT_FIELDS
)

# Metadata integers that are not summed into group totals.
METADATA_INT_FIELDS = frozenset(
    {
        "schema_version",
        "seat",
        "configured_horizon",
        "actual_terminal_turn",
        "early_catastrophe",
        "survived_t100",
        "late_start_turn",
    }
)
SUM_FIELDS: tuple[str, ...] = tuple(f for f in INT_FIELDS if f not in METADATA_INT_FIELDS)

# Derived rates: rate field -> (numerator field, denominator field).
RATE_SPECS: dict[str, tuple[str, str]] = {
    "project_abandonment_rate": ("projects_abandoned", "projects_started"),
    "wasted_project_travel_share": (
        "wasted_project_travel_turns",
        "project_travel_turns_total",
    ),
    "useful_knight_batch_rate": ("knight_batches_useful", "knight_batches_spawned"),
    "raid_recovery_turns_mean": (
        "raid_recovery_turns_total",
        "raid_recoveries_completed",
    ),
    "protected_income_share": ("protected_income_total", "total_income_total"),
    "connected_defense_share": (
        "connected_defense_turns",
        "defense_turns_observed",
    ),
    "unprotected_retreat_share": ("unprotected_retreat_turns", "pursuit_turns"),
    "fragile_decision_root_rate": (
        "fragile_decision_roots",
        "decision_roots_evaluated",
    ),
    "decision_flip_rate": (
        "decision_flips",
        "decision_perturbations_evaluated",
    ),
    "late_purchases_per_exposed_turn": (
        "late_purchases_accepted",
        "late_exposed_turns",
    ),
    "late_useful_knight_batch_rate": (
        "late_knight_batches_useful",
        "late_knight_batches_spawned",
    ),
}

LATE_SUM_FIELDS: tuple[str, ...] = (
    "late_exposed_turns",
    "late_purchases_accepted",
    "late_knight_batches_spawned",
    "late_knight_batches_useful",
    "late_knight_contact_damage",
    "late_unproductive_purchases",
)
LATE_RATE_SPECS: dict[str, tuple[str, str]] = {
    "late_purchases_per_exposed_turn": (
        "late_purchases_accepted",
        "late_exposed_turns",
    ),
    "late_useful_knight_batch_rate": (
        "late_knight_batches_useful",
        "late_knight_batches_spawned",
    ),
    "late_unproductive_purchase_rate": (
        "late_unproductive_purchases",
        "late_purchases_accepted",
    ),
}

_FIELD_SET = frozenset(FIELDS)


class SchemaError(ValueError):
    """Input record or JSONL document violated the strict schema."""


def _safe_rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return float(numerator) / float(denominator)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _reject_constant(value: str) -> Any:
    raise SchemaError(f"invalid JSON constant {value!r}")


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise SchemaError(f"duplicate JSON key {key!r}")
        out[key] = value
    return out


def parse_jsonl(text: str) -> list[dict[str, Any]]:
    """Parse strict JSONL text, rejecting blank lines, NaN/Inf and duplicate keys."""
    if not isinstance(text, str):
        raise SchemaError("JSONL input must be text")
    records: list[dict[str, Any]] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            raise SchemaError(f"line {line_no}: blank line")
        try:
            obj = json.loads(
                raw,
                object_pairs_hook=_no_duplicate_keys,
                parse_constant=_reject_constant,
            )
        except SchemaError as exc:
            raise SchemaError(f"line {line_no}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise SchemaError(f"line {line_no}: invalid JSON: {exc.msg}") from exc
        if not isinstance(obj, dict):
            raise SchemaError(f"line {line_no}: each JSONL row must be an object")
        records.append(obj)
    return records


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    return parse_jsonl(Path(path).read_text(encoding="utf-8"))


def validate_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and normalize one per-game record, returning a copy."""
    if not isinstance(record, Mapping):
        raise SchemaError("record must be a mapping")
    keys = set(record.keys())
    if keys != _FIELD_SET:
        missing = sorted(_FIELD_SET - keys)
        extra = sorted(keys - _FIELD_SET)
        parts = []
        if missing:
            parts.append(f"missing fields {missing}")
        if extra:
            parts.append(f"unknown fields {extra}")
        raise SchemaError("; ".join(parts))

    out: dict[str, Any] = {}
    label = record.get("game_id", "?") if isinstance(record.get("game_id"), str) else "?"

    def fail(message: str) -> None:
        raise SchemaError(f"record {label!r}: {message}")

    for field in STR_FIELDS:
        value = record[field]
        if not isinstance(value, str):
            fail(f"{field} must be a string")
        if not value.strip():
            fail(f"{field} must not be empty")
        out[field] = value
    if out["side"] not in ("baseline", "candidate"):
        fail(f"side must be 'baseline' or 'candidate', got {out['side']!r}")
    if out["outcome"] not in ("win", "loss", "draw"):
        fail(f"outcome must be 'win', 'loss' or 'draw', got {out['outcome']!r}")

    for field in INT_FIELDS:
        value = record[field]
        if not _is_int(value):
            fail(f"{field} must be an integer")
        if field == "schema_version" and value != SCHEMA_VERSION:
            fail(f"unsupported schema_version {value!r}")
        elif field == "configured_horizon" and value <= 0:
            fail("configured_horizon must be positive")
        elif field == "actual_terminal_turn" and value < 1:
            fail("actual_terminal_turn must be >= 1")
        elif field == "seat" and value not in (0, 1):
            fail("seat must be 0 or 1")
        elif field == "early_catastrophe" and value not in (0, 1):
            fail("early_catastrophe must be 0 or 1")
        elif field == "survived_t100" and value not in (0, 1):
            fail("survived_t100 must be 0 or 1")
        elif field == "late_start_turn" and value != LATE_START_TURN:
            fail(f"late_start_turn must be {LATE_START_TURN}")
        elif field not in (
            "schema_version",
            "configured_horizon",
            "actual_terminal_turn",
            "seat",
            "early_catastrophe",
            "survived_t100",
            "late_start_turn",
        ):
            if value < 0:
                fail(f"{field} must be non-negative")
        out[field] = int(value)

    for field in OPT_INT_FIELDS:
        value = record[field]
        if value is None:
            out[field] = None
        elif not _is_int(value):
            fail(f"{field} must be null or an integer")
        else:
            minimum = 1 if field == "queen_death_turn" else 0
            if value < minimum:
                fail(f"{field} must be >= {minimum}")
            out[field] = int(value)

    for field in OPT_FLOAT_FIELDS:
        value = record[field]
        if value is None:
            out[field] = None
        elif not _is_number(value):
            fail(f"{field} must be null or a finite number")
        else:
            number = float(value)
            if not math.isfinite(number):
                fail(f"{field} must be finite")
            if number < 0.0:
                fail(f"{field} must be non-negative")
            out[field] = number

    configured_horizon = out["configured_horizon"]
    actual_terminal_turn = out["actual_terminal_turn"]
    death_turn = out["queen_death_turn"]
    if actual_terminal_turn > configured_horizon:
        fail("actual_terminal_turn exceeds configured_horizon")
    if death_turn is not None:
        if death_turn > configured_horizon:
            fail("queen_death_turn exceeds configured_horizon")
        if actual_terminal_turn != death_turn:
            fail("queen_death_turn inconsistent with actual_terminal_turn")
        if out["outcome"] == "win":
            fail("own queen death cannot have outcome 'win'")
    expected_early = int(death_turn is not None and death_turn <= EARLY_CATASTROPHE_TURN)
    if out["early_catastrophe"] != expected_early:
        fail("early_catastrophe inconsistent with queen_death_turn")
    if out["survived_t100"] != 1 - expected_early:
        fail("survived_t100 inconsistent with early_catastrophe")
    if out["projects_completed"] + out["projects_abandoned"] + out["projects_open"] != out["projects_started"]:
        fail("project lifecycle counts do not sum to projects_started")
    if out["mine_loss_count"] != out["raid_recoveries_completed"] + out["raid_recoveries_pending"]:
        fail("raid recovery counts do not sum to mine_loss_count")
    if out["raid_recoveries_completed"] == 0:
        if out["raid_recovery_turns_total"] != 0 or out["raid_recovery_turns_max"] is not None:
            fail("uncompleted raid recoveries must have zero turns and null max")
    elif out["raid_recovery_turns_max"] is None:
        fail("completed raid recoveries require raid_recovery_turns_max")
    if out["total_income_total"] != out["protected_income_total"] + out["exposed_income_total"]:
        fail("total_income_total inconsistent with protected+exposed income")
    own_death_or_terminal = death_turn if death_turn is not None else actual_terminal_turn
    late_effective_end = min(actual_terminal_turn, own_death_or_terminal)
    expected_late_exposed = max(0, late_effective_end - (LATE_START_TURN - 1))
    if out["late_exposed_turns"] != expected_late_exposed:
        fail("late_exposed_turns inconsistent with actual_terminal_turn/queen_death_turn")
    if out["late_unproductive_purchases"] > out["late_purchases_accepted"]:
        fail("late_unproductive_purchases exceeds late_purchases_accepted")
    if out["late_purchases_accepted"] > out["purchases_accepted_total"]:
        fail("late_purchases_accepted exceeds purchases_accepted_total")
    if out["late_knight_batches_spawned"] > out["knight_batches_spawned"]:
        fail("late_knight_batches_spawned exceeds knight_batches_spawned")
    if out["late_knight_batches_spawned"] > out["batches_spawned_total"]:
        fail("late_knight_batches_spawned exceeds batches_spawned_total")
    if out["late_knight_batches_useful"] > out["late_knight_batches_spawned"]:
        fail("late_knight_batches_useful exceeds late_knight_batches_spawned")
    if out["late_knight_batches_useful"] > out["knight_batches_useful"]:
        fail("late_knight_batches_useful exceeds knight_batches_useful")
    if out["late_knight_contact_damage"] > out["knight_contact_damage_total"]:
        fail("late_knight_contact_damage exceeds knight_contact_damage_total")
    if out["late_knight_contact_damage"] > out["actual_damage_total"]:
        fail("late_knight_contact_damage exceeds actual_damage_total")
    if out["late_exposed_turns"] == 0:
        for late_field in LATE_SUM_FIELDS:
            if late_field == "late_exposed_turns":
                continue
            if out[late_field] != 0:
                fail(f"{late_field} must be zero when late_exposed_turns is zero")
    if out["knight_batches_useful"] > out["knight_batches_spawned"]:
        fail("knight_batches_useful exceeds knight_batches_spawned")
    if out["unprotected_retreat_turns"] > out["pursuit_turns"]:
        fail("unprotected_retreat_turns exceeds pursuit_turns")
    if out["connected_defense_turns"] > out["defense_turns_observed"]:
        fail("connected_defense_turns exceeds defense_turns_observed")
    if out["fragile_decision_roots"] > out["decision_roots_evaluated"]:
        fail("fragile_decision_roots exceeds decision_roots_evaluated")
    if out["decision_flips"] > out["decision_perturbations_evaluated"]:
        fail("decision_flips exceeds decision_perturbations_evaluated")
    if out["wasted_project_travel_turns"] > out["project_travel_turns_total"]:
        fail("wasted_project_travel_turns exceeds project_travel_turns_total")
    if out["repeated_failed_projects"] > out["projects_started"]:
        fail("repeated_failed_projects exceeds projects_started")
    if out["knight_purchases_accepted"] + out["giant_purchases_accepted"] > out["purchases_accepted_total"]:
        fail("purchase unit counts exceed purchases_accepted_total")
    if out["giant_builds_completed"] > out["builds_completed_total"]:
        fail("giant_builds_completed exceeds builds_completed_total")
    if out["knight_batches_spawned"] + out["giant_batches_spawned"] > out["batches_spawned_total"]:
        fail("spawn unit counts exceed batches_spawned_total")
    if out["batches_spawned_total"] > out["purchases_accepted_total"]:
        fail("batches_spawned_total exceeds purchases_accepted_total")
    if out["knight_batches_spawned"] > out["knight_purchases_accepted"]:
        fail("knight_batches_spawned exceeds knight_purchases_accepted")
    if out["giant_batches_spawned"] > out["giant_purchases_accepted"]:
        fail("giant_batches_spawned exceeds giant_purchases_accepted")
    archer_purchases = (
        out["purchases_accepted_total"]
        - out["knight_purchases_accepted"]
        - out["giant_purchases_accepted"]
    )
    archer_spawns = (
        out["batches_spawned_total"]
        - out["knight_batches_spawned"]
        - out["giant_batches_spawned"]
    )
    if archer_spawns > archer_purchases:
        fail("archer batches spawned exceed archer purchases accepted")
    if out["giant_build_orders_requested"] > out["build_orders_requested"]:
        fail("giant_build_orders_requested exceeds build_orders_requested")
    if out["build_orders_requested"] + out["train_orders_requested"] > out["order_requests_total"]:
        fail("order kind counts exceed order_requests_total")

    for rate_name, (num_field, den_field) in RATE_SPECS.items():
        value = out[rate_name]
        numerator = out[num_field]
        denominator = out[den_field]
        if denominator == 0:
            if value is not None:
                fail(f"{rate_name} must be null when {den_field} is zero")
        else:
            if value is None:
                fail(f"{rate_name} must be present when {den_field} is positive")
            expected = float(numerator) / float(denominator)
            if abs(value - expected) > 1e-5:
                fail(f"{rate_name} inconsistent with {num_field}/{den_field}")
    return out


def _group_pairs(records: Sequence[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    by_pair: dict[str, dict[str, dict[str, Any]]] = {}
    for record in records:
        pair_id = record["pair_id"]
        side = record["side"]
        bucket = by_pair.setdefault(pair_id, {})
        if side in bucket:
            raise SchemaError(f"duplicate {side} record for pair {pair_id!r}")
        bucket[side] = record
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for pair_id in sorted(by_pair):
        bucket = by_pair[pair_id]
        if "baseline" not in bucket or "candidate" not in bucket:
            raise SchemaError(f"incomplete pair {pair_id!r}: requires baseline and candidate")
        baseline = bucket["baseline"]
        candidate = bucket["candidate"]
        # Paired games must share family, profile, configured_horizon and seat.
        # Their actual_terminal_turn may differ (early win/loss vs horizon).
        for field in ("family", "profile", "configured_horizon", "seat"):
            if baseline[field] != candidate[field]:
                raise SchemaError(f"pair {pair_id!r}: baseline/candidate {field} mismatch")
        pairs.append((baseline, candidate))
    return pairs


def _aggregate_side(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"game_count": len(records)}
    for field in SUM_FIELDS:
        out[field] = sum(int(record[field]) for record in records)
    early_sum = sum(int(record["early_catastrophe"]) for record in records)
    out["early_catastrophe_count"] = early_sum
    out["survived_t100_count"] = sum(int(record["survived_t100"]) for record in records)
    death_turns = [
        int(record["queen_death_turn"])
        for record in records
        if record["queen_death_turn"] is not None
    ]
    out["queen_death_count"] = len(death_turns)
    out["mean_queen_death_turn"] = (
        float(sum(death_turns)) / float(len(death_turns)) if death_turns else None
    )
    undefined: list[str] = []
    for rate_name, (num_field, den_field) in RATE_SPECS.items():
        value = _safe_rate(int(out[num_field]), int(out[den_field]))
        out[rate_name] = value
        if value is None:
            undefined.append(rate_name)
    early_rate = _safe_rate(early_sum, len(records))
    out["early_catastrophe_rate"] = early_rate
    if early_rate is None:
        undefined.append("early_catastrophe_rate")
    max_values = [
        int(record["raid_recovery_turns_max"])
        for record in records
        if record["raid_recovery_turns_max"] is not None
    ]
    out["raid_recovery_turns_max"] = max(max_values) if max_values else None
    out["undefined_rates"] = sorted(undefined)
    return out


def _aggregate_late_side(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"game_count": len(records)}
    for field in LATE_SUM_FIELDS:
        out[field] = sum(int(record[field]) for record in records)
    undefined: list[str] = []
    for rate_name, (num_field, den_field) in LATE_RATE_SPECS.items():
        value = _safe_rate(int(out[num_field]), int(out[den_field]))
        out[rate_name] = value
        if value is None:
            undefined.append(rate_name)
    out["undefined_rates"] = sorted(undefined)
    return out


def _paired_deltas(
    baseline: Mapping[str, Any],
    candidate: Mapping[str, Any],
    count_fields: Sequence[str],
    rate_fields: Sequence[str],
    pair_count: int,
) -> dict[str, Any]:
    counts_total: dict[str, int] = {}
    counts_mean: dict[str, float | None] = {}
    for field in count_fields:
        delta = int(candidate[field]) - int(baseline[field])
        counts_total[field] = delta
        counts_mean[field] = (float(delta) / float(pair_count)) if pair_count > 0 else None
    rates: dict[str, float | None] = {}
    undefined: list[str] = []
    for field in rate_fields:
        base_value = baseline[field]
        cand_value = candidate[field]
        if base_value is None or cand_value is None:
            rates[field] = None
            undefined.append(field)
        else:
            rates[field] = float(cand_value) - float(base_value)
    return {
        "counts_total": counts_total,
        "counts_mean_per_pair": counts_mean,
        "rates": rates,
        "undefined_rates": sorted(undefined),
    }


def _outcomes(pairs: Sequence[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    baseline_losses = 0
    baseline_wins = 0
    baseline_draws = 0
    candidate_wins = 0
    candidate_losses = 0
    candidate_draws = 0
    converted = 0
    converted_to_draw = 0
    converted_to_win = 0
    retained_wins = 0
    baseline_early = 0
    candidate_early = 0
    regressions = 0
    for baseline, candidate in pairs:
        base_outcome = baseline["outcome"]
        cand_outcome = candidate["outcome"]
        if base_outcome == "loss":
            baseline_losses += 1
            if cand_outcome == "draw":
                converted += 1
                converted_to_draw += 1
            elif cand_outcome == "win":
                converted += 1
                converted_to_win += 1
        elif base_outcome == "win":
            baseline_wins += 1
            if cand_outcome == "win":
                retained_wins += 1
        else:
            baseline_draws += 1
        if cand_outcome == "win":
            candidate_wins += 1
        elif cand_outcome == "loss":
            candidate_losses += 1
        else:
            candidate_draws += 1
        base_early_cat = int(baseline["early_catastrophe"])
        cand_early_cat = int(candidate["early_catastrophe"])
        baseline_early += base_early_cat
        candidate_early += cand_early_cat
        if base_early_cat == 0 and cand_early_cat == 1:
            regressions += 1
    conversion_rate = _safe_rate(converted, baseline_losses)
    retention_rate = _safe_rate(retained_wins, baseline_wins)
    undefined: list[str] = []
    if conversion_rate is None:
        undefined.append("conversion_rate")
    if retention_rate is None:
        undefined.append("retention_rate")
    return {
        "pair_count": len(pairs),
        "baseline_wins": baseline_wins,
        "baseline_losses": baseline_losses,
        "baseline_draws": baseline_draws,
        "candidate_wins": candidate_wins,
        "candidate_losses": candidate_losses,
        "candidate_draws": candidate_draws,
        "converted": converted,
        "converted_to_draw": converted_to_draw,
        "converted_to_win": converted_to_win,
        "conversion_rate": conversion_rate,
        "retained_wins": retained_wins,
        "retention_rate": retention_rate,
        "baseline_early_catastrophes": baseline_early,
        "candidate_early_catastrophes": candidate_early,
        "paired_survival_regressions": regressions,
        "undefined_rates": sorted(undefined),
    }


def _late_cohort(pairs: Sequence[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    baseline_records = [baseline for baseline, _ in pairs]
    candidate_records = [candidate for _, candidate in pairs]
    baseline = _aggregate_late_side(baseline_records)
    candidate = _aggregate_late_side(candidate_records)
    return {
        "pair_count": len(pairs),
        "baseline": baseline,
        "candidate": candidate,
        "paired_deltas": _paired_deltas(
            baseline,
            candidate,
            LATE_SUM_FIELDS,
            tuple(LATE_RATE_SPECS.keys()),
            len(pairs),
        ),
    }


def _late_cohorts(pairs: Sequence[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    # all_baseline_exposed: baseline genuinely reached the T181+ window.
    # Early-dead candidates are retained inside this cohort so survivor bias
    # cannot hide candidate early deaths.
    baseline_exposed = [
        (baseline, candidate)
        for baseline, candidate in pairs
        if baseline["late_exposed_turns"] > 0
    ]
    # common_surviving: both games have at least one exposed T181+ turn.
    # This is distinct from full-horizon survival (see below).
    common_surviving = [
        (baseline, candidate)
        for baseline, candidate in pairs
        if baseline["late_exposed_turns"] > 0 and candidate["late_exposed_turns"] > 0
    ]
    full_horizon_survivors = [
        (baseline, candidate)
        for baseline, candidate in pairs
        if baseline["queen_death_turn"] is None
        and candidate["queen_death_turn"] is None
        and baseline["actual_terminal_turn"] == baseline["configured_horizon"]
        and candidate["actual_terminal_turn"] == candidate["configured_horizon"]
    ]
    return {
        "all_baseline_exposed": _late_cohort(baseline_exposed),
        "common_surviving": _late_cohort(common_surviving),
        "full_horizon_survivors": _late_cohort(full_horizon_survivors),
    }


def _build_group(pairs: Sequence[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    baseline_records = [baseline for baseline, _ in pairs]
    candidate_records = [candidate for _, candidate in pairs]
    baseline = _aggregate_side(baseline_records)
    candidate = _aggregate_side(candidate_records)
    count_fields = SUM_FIELDS + (
        "early_catastrophe_count",
        "survived_t100_count",
        "queen_death_count",
    )
    rate_fields = tuple(RATE_SPECS.keys()) + ("early_catastrophe_rate",)
    return {
        "game_count": len(baseline_records) + len(candidate_records),
        "pair_count": len(pairs),
        "baseline": baseline,
        "candidate": candidate,
        "paired_deltas": _paired_deltas(
            baseline, candidate, count_fields, rate_fields, len(pairs)
        ),
        "outcomes": _outcomes(pairs),
        "late": _late_cohorts(pairs),
    }


def aggregate(
    records: Iterable[Mapping[str, Any]],
    expected_pair_keys: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Validate records and return deterministic, family-grouped aggregates.

    ``expected_pair_keys`` optionally declares the exact set of pair ids that
    must be present; missing or unexpected pairs fail closed.
    """
    validated = [validate_record(record) for record in records]
    if not validated:
        raise SchemaError("no records to aggregate")
    pairs = _group_pairs(validated)
    if expected_pair_keys is not None:
        expected = (
            {expected_pair_keys}
            if isinstance(expected_pair_keys, str)
            else set(expected_pair_keys)
        )
        if not all(isinstance(key, str) and key.strip() for key in expected):
            raise SchemaError("expected_pair_keys must contain non-empty strings")
        actual = {baseline["pair_id"] for baseline, _ in pairs}
        missing = sorted(expected - actual)
        unexpected = sorted(actual - expected)
        parts = []
        if missing:
            parts.append(f"missing expected pairs {missing}")
        if unexpected:
            parts.append(f"unexpected pairs {unexpected}")
        if parts:
            raise SchemaError("; ".join(parts))
    by_family: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for baseline, candidate in pairs:
        by_family.setdefault(baseline["family"], []).append((baseline, candidate))
    families = {
        family: _build_group(by_family[family]) for family in sorted(by_family)
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "record_count": len(validated),
        "pair_count": len(pairs),
        "overall": _build_group(pairs),
        "families": families,
    }


def dumps_report(report: Mapping[str, Any]) -> str:
    return json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Aggregate strict CR-011 structural metric JSONL records."
    )
    parser.add_argument("input", help="JSONL input path, or '-' for stdin")
    parser.add_argument("-o", "--output", help="write report JSON to this path")
    args = parser.parse_args(argv)
    if args.input == "-":
        text = sys.stdin.read()
    else:
        text = Path(args.input).read_text(encoding="utf-8")
    records = parse_jsonl(text)
    report = aggregate(records)
    output = dumps_report(report)
    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SchemaError as exc:
        print(f"schema error: {exc}", file=sys.stderr)
        raise SystemExit(2)
