#!/usr/bin/env python3
"""Unit tests for aggregate_metrics.py using synthetic positive/negative sets."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import aggregate_metrics as am  # noqa: E402


def make_record(**overrides):
    rec = {}
    for field in am.FIELDS:
        if field in am.STR_FIELDS:
            rec[field] = "?"
        elif field in am.OPT_INT_FIELDS or field in am.OPT_FLOAT_FIELDS:
            rec[field] = None
        else:
            rec[field] = 0
    rec.update(
        {
            "schema_version": am.SCHEMA_VERSION,
            "game_id": "game",
            "pair_id": "pair",
            "family": "boss",
            "profile": "gold",
            "side": "baseline",
            "seat": 0,
            "outcome": "loss",
            "configured_horizon": 250,
            "queen_death_turn": None,
            "late_start_turn": am.LATE_START_TURN,
        }
    )
    rec.update(overrides)
    horizon = rec["configured_horizon"]
    death = rec["queen_death_turn"]
    if "actual_terminal_turn" not in overrides:
        rec["actual_terminal_turn"] = death if death is not None else horizon
    terminal = rec["actual_terminal_turn"]
    early = int(death is not None and death <= am.EARLY_CATASTROPHE_TURN)
    rec["early_catastrophe"] = early
    rec["survived_t100"] = 1 - early
    if "late_exposed_turns" not in overrides:
        own_death_or_terminal = death if death is not None else terminal
        effective_end = min(terminal, own_death_or_terminal)
        rec["late_exposed_turns"] = max(0, effective_end - (am.LATE_START_TURN - 1))
    rec["projects_open"] = (
        rec["projects_started"] - rec["projects_completed"] - rec["projects_abandoned"]
    )
    rec["raid_recoveries_pending"] = (
        rec["mine_loss_count"] - rec["raid_recoveries_completed"]
    )
    if rec["raid_recoveries_completed"] == 0:
        rec["raid_recovery_turns_total"] = 0
        rec["raid_recovery_turns_max"] = None
    elif "raid_recovery_turns_max" not in overrides:
        rec["raid_recovery_turns_max"] = rec["raid_recovery_turns_total"]
    rec["total_income_total"] = (
        rec["protected_income_total"] + rec["exposed_income_total"]
    )
    for rate_name, (num_field, den_field) in am.RATE_SPECS.items():
        denominator = rec[den_field]
        rec[rate_name] = (
            None
            if denominator == 0
            else float(rec[num_field]) / float(denominator)
        )
    return rec


def healthy_side(**overrides):
    defaults = {
        "projects_started": 2,
        "projects_completed": 2,
        "projects_abandoned": 0,
        "project_travel_turns_total": 4,
        "wasted_project_travel_turns": 0,
        "repeated_failed_projects": 0,
        "knight_purchases_accepted": 2,
        "purchases_accepted_total": 2,
        "knight_batches_spawned": 2,
        "batches_spawned_total": 2,
        "knight_batches_useful": 2,
        "knight_contact_damage_total": 20,
        "actual_damage_total": 20,
        "pressure_gap_turns": 3,
        "pressure_active_turns": 35,
        "mine_loss_count": 1,
        "raid_recoveries_completed": 1,
        "raid_recovery_turns_total": 8,
        "raid_recovery_turns_max": 8,
        "income_turns_observed": 60,
        "protected_income_total": 240,
        "exposed_income_total": 0,
        "defense_turns_observed": 20,
        "connected_defense_turns": 20,
        "pursuit_turns": 10,
        "unprotected_retreat_turns": 0,
        "decision_roots_evaluated": 2,
        "decision_perturbations_evaluated": 6,
        "fragile_decision_roots": 0,
        "decision_flips": 0,
        "late_purchases_accepted": 1,
        "late_knight_batches_spawned": 1,
        "late_knight_batches_useful": 1,
        "late_knight_contact_damage": 10,
        "late_unproductive_purchases": 0,
    }
    defaults.update(overrides)
    return make_record(**defaults)


def faulty_candidate(**overrides):
    defaults = {
        "side": "candidate",
        "projects_started": 8,
        "projects_completed": 0,
        "projects_abandoned": 8,
        "project_travel_turns_total": 33,
        "wasted_project_travel_turns": 33,
        "repeated_failed_projects": 5,
        "knight_purchases_accepted": 1,
        "purchases_accepted_total": 1,
        "knight_batches_spawned": 1,
        "batches_spawned_total": 1,
        "knight_batches_useful": 0,
        "pressure_gap_turns": 28,
        "pressure_active_turns": 8,
        "mine_loss_count": 1,
        "raid_recoveries_completed": 0,
        "raid_recovery_turns_total": 0,
        "income_turns_observed": 60,
        "protected_income_total": 178,
        "exposed_income_total": 62,
        "defense_turns_observed": 20,
        "connected_defense_turns": 0,
        "pursuit_turns": 10,
        "unprotected_retreat_turns": 6,
        "decision_roots_evaluated": 3,
        "decision_perturbations_evaluated": 8,
        "fragile_decision_roots": 2,
        "decision_flips": 2,
        "late_purchases_accepted": 0,
        "late_knight_batches_spawned": 0,
        "late_knight_batches_useful": 0,
        "late_knight_contact_damage": 0,
        "late_unproductive_purchases": 0,
    }
    defaults.update(overrides)
    return make_record(**defaults)


class AggregatorTests(unittest.TestCase):
    def assertSchemaError(self, fn, *args, **kwargs):
        with self.assertRaises(am.SchemaError):
            fn(*args, **kwargs)

    def test_schema_field_table_is_consistent(self):
        self.assertEqual(len(am.FIELDS), len(set(am.FIELDS)))
        self.assertEqual(len(am.FIELDS), 73)
        self.assertEqual(am.SCHEMA_VERSION, 2)
        self.assertIn("configured_horizon", am.FIELDS)
        self.assertIn("actual_terminal_turn", am.FIELDS)
        self.assertNotIn("horizon", am.FIELDS)
        self.assertNotIn("end_turn", am.FIELDS)
        self.assertTrue(set(am.RATE_SPECS).issubset(set(am.FIELDS)))
        self.assertTrue(set(am.OPT_FLOAT_FIELDS) == set(am.RATE_SPECS))

    def test_positive_healthy_pair_set(self):
        baseline = healthy_side(
            game_id="healthy-base",
            pair_id="p1",
            outcome="loss",
            knight_purchases_accepted=2,
            purchases_accepted_total=2,
            knight_batches_spawned=2,
            batches_spawned_total=2,
            knight_batches_useful=2,
            late_purchases_accepted=1,
            late_knight_batches_spawned=1,
            late_knight_batches_useful=1,
        )
        candidate = healthy_side(
            game_id="healthy-cand",
            pair_id="p1",
            side="candidate",
            outcome="win",
            knight_purchases_accepted=3,
            purchases_accepted_total=3,
            knight_batches_spawned=3,
            batches_spawned_total=3,
            knight_batches_useful=3,
            knight_contact_damage_total=25,
            actual_damage_total=25,
            pressure_gap_turns=2,
            late_purchases_accepted=2,
            late_exposed_turns=70,
            late_knight_batches_spawned=2,
            late_knight_batches_useful=2,
            late_knight_contact_damage=25,
            late_unproductive_purchases=0,
        )
        report = am.aggregate([baseline, candidate])
        self.assertEqual(report["schema_version"], 2)
        self.assertEqual(report["record_count"], 2)
        self.assertEqual(report["pair_count"], 1)
        self.assertEqual(list(report["families"]), ["boss"])
        overall = report["overall"]
        self.assertEqual(overall["pair_count"], 1)
        self.assertEqual(overall["game_count"], 2)
        base = overall["baseline"]
        cand = overall["candidate"]
        self.assertEqual(base["projects_started"], 2)
        self.assertEqual(base["project_abandonment_rate"], 0.0)
        self.assertEqual(base["wasted_project_travel_share"], 0.0)
        self.assertEqual(base["repeated_failed_projects"], 0)
        self.assertEqual(base["useful_knight_batch_rate"], 1.0)
        self.assertEqual(base["pressure_gap_turns"], 3)
        self.assertEqual(base["raid_recovery_turns_mean"], 8.0)
        self.assertEqual(base["raid_recovery_turns_max"], 8)
        self.assertEqual(base["protected_income_share"], 1.0)
        self.assertEqual(base["connected_defense_share"], 1.0)
        self.assertEqual(base["unprotected_retreat_share"], 0.0)
        self.assertEqual(base["fragile_decision_root_rate"], 0.0)
        self.assertEqual(base["decision_flip_rate"], 0.0)
        self.assertEqual(base["early_catastrophe_count"], 0)
        self.assertEqual(cand["knight_batches_useful"], 3)
        self.assertAlmostEqual(cand["late_purchases_per_exposed_turn"], 2.0 / 70.0)
        self.assertEqual(cand["late_useful_knight_batch_rate"], 1.0)
        self.assertEqual(cand["late_knight_contact_damage"], 25)
        self.assertEqual(cand["late_unproductive_purchases"], 0)
        self.assertEqual(overall["paired_deltas"]["counts_total"]["knight_batches_useful"], 1)
        self.assertEqual(
            overall["paired_deltas"]["counts_mean_per_pair"]["knight_batches_useful"], 1.0
        )
        self.assertEqual(overall["paired_deltas"]["rates"]["useful_knight_batch_rate"], 0.0)
        self.assertEqual(overall["paired_deltas"]["counts_total"]["pressure_gap_turns"], -1)
        self.assertEqual(overall["outcomes"]["baseline_losses"], 1)
        self.assertEqual(overall["outcomes"]["converted"], 1)
        self.assertEqual(overall["outcomes"]["conversion_rate"], 1.0)
        self.assertEqual(overall["outcomes"]["baseline_wins"], 0)
        self.assertIsNone(overall["outcomes"]["retention_rate"])
        self.assertIn("retention_rate", overall["outcomes"]["undefined_rates"])
        self.assertEqual(overall["outcomes"]["paired_survival_regressions"], 0)
        late_all = overall["late"]["all_baseline_exposed"]
        self.assertEqual(late_all["pair_count"], 1)
        self.assertEqual(late_all["candidate"]["late_purchases_accepted"], 2)
        self.assertAlmostEqual(
            late_all["candidate"]["late_purchases_per_exposed_turn"], 2.0 / 70.0
        )
        self.assertEqual(overall["late"]["common_surviving"]["pair_count"], 1)
        json.dumps(report, allow_nan=False)

    def test_negative_faulty_pair_set_and_early_catastrophe(self):
        # Pair 1: baseline win retained failure with candidate T87 early catastrophe.
        p1_base = healthy_side(
            game_id="neg-b1",
            pair_id="p1",
            family="boss",
            outcome="win",
            late_purchases_accepted=1,
            late_knight_batches_spawned=1,
            late_knight_batches_useful=1,
            late_knight_contact_damage=10,
            late_unproductive_purchases=0,
        )
        p1_cand = faulty_candidate(
            game_id="neg-c1",
            pair_id="p1",
            family="boss",
            outcome="loss",
            queen_death_turn=87,
            late_purchases_accepted=0,
            late_knight_batches_spawned=0,
            late_knight_batches_useful=0,
            late_knight_contact_damage=0,
            late_unproductive_purchases=0,
        )
        # Pair 2: T249/T250 unproductive late purchases and no conversion.
        p2_base = healthy_side(
            game_id="neg-b2",
            pair_id="p2",
            family="boss",
            outcome="loss",
            late_purchases_accepted=2,
            late_knight_batches_spawned=2,
            late_knight_batches_useful=2,
            late_knight_contact_damage=12,
            late_unproductive_purchases=0,
        )
        p2_cand_data = faulty_candidate(
            game_id="neg-c2",
            pair_id="p2",
            family="boss",
            outcome="loss",
            knight_purchases_accepted=2,
            purchases_accepted_total=2,
            late_purchases_accepted=2,
            late_unproductive_purchases=2,
            late_knight_batches_spawned=0,
            late_knight_batches_useful=0,
            late_knight_contact_damage=0,
        )
        # Pair 3: separate family converts a baseline loss to a draw.
        p3_base = healthy_side(
            game_id="neg-b3",
            pair_id="p3",
            family="fortress",
            outcome="loss",
            late_purchases_accepted=1,
            late_knight_batches_spawned=1,
            late_knight_batches_useful=1,
            late_knight_contact_damage=8,
            late_unproductive_purchases=0,
        )
        p3_cand = healthy_side(
            game_id="neg-c3",
            pair_id="p3",
            family="fortress",
            side="candidate",
            outcome="draw",
            late_purchases_accepted=1,
            late_knight_batches_spawned=1,
            late_knight_batches_useful=1,
            late_knight_contact_damage=9,
            late_unproductive_purchases=0,
        )
        report = am.aggregate([p1_base, p1_cand, p2_base, p2_cand_data, p3_base, p3_cand])
        self.assertEqual(report["record_count"], 6)
        self.assertEqual(report["pair_count"], 3)
        self.assertEqual(list(report["families"]), ["boss", "fortress"])

        overall = report["overall"]
        cand = overall["candidate"]
        self.assertAlmostEqual(cand["project_abandonment_rate"], 16.0 / 18.0)
        self.assertAlmostEqual(cand["wasted_project_travel_share"], 66.0 / 70.0)
        self.assertEqual(cand["repeated_failed_projects"], 10)  # 5 + 5

        # Check boss family specifically for the faulty pair values.
        boss = report["families"]["boss"]
        boss_cand = boss["candidate"]
        self.assertEqual(boss_cand["projects_abandoned"], 16)
        self.assertEqual(boss_cand["project_abandonment_rate"], 1.0)
        self.assertEqual(boss_cand["wasted_project_travel_turns"], 66)
        self.assertEqual(boss_cand["wasted_project_travel_share"], 1.0)
        self.assertEqual(boss_cand["repeated_failed_projects"], 10)
        self.assertEqual(boss_cand["knight_batches_spawned"], 2)
        self.assertEqual(boss_cand["knight_batches_useful"], 0)
        self.assertEqual(boss_cand["useful_knight_batch_rate"], 0.0)
        self.assertEqual(boss_cand["pressure_gap_turns"], 56)
        self.assertEqual(boss_cand["pressure_active_turns"], 16)
        self.assertEqual(boss_cand["raid_recoveries_pending"], 2)
        self.assertEqual(boss_cand["raid_recovery_turns_max"], None)
        self.assertIsNone(boss_cand["raid_recovery_turns_mean"])
        self.assertAlmostEqual(
            boss_cand["protected_income_share"], (178 + 178) / (240 + 240)
        )
        self.assertEqual(boss_cand["connected_defense_share"], 0.0)
        self.assertEqual(boss_cand["unprotected_retreat_share"], 0.6)
        self.assertAlmostEqual(boss_cand["fragile_decision_root_rate"], 2.0 / 3.0)
        self.assertEqual(boss_cand["decision_flip_rate"], 0.25)

        self.assertEqual(cand["early_catastrophe_count"], 1)
        self.assertAlmostEqual(cand["early_catastrophe_rate"], 1.0 / 3.0)
        outcomes = overall["outcomes"]
        self.assertEqual(outcomes["baseline_losses"], 2)
        self.assertEqual(outcomes["converted"], 1)
        self.assertEqual(outcomes["conversion_rate"], 0.5)
        self.assertEqual(outcomes["baseline_wins"], 1)
        self.assertEqual(outcomes["retained_wins"], 0)
        self.assertEqual(outcomes["retention_rate"], 0.0)
        self.assertEqual(outcomes["candidate_early_catastrophes"], 1)
        self.assertEqual(outcomes["baseline_early_catastrophes"], 0)
        self.assertEqual(outcomes["paired_survival_regressions"], 1)

        boss_outcomes = boss["outcomes"]
        self.assertEqual(boss_outcomes["conversion_rate"], 0.0)
        self.assertEqual(boss_outcomes["retention_rate"], 0.0)
        fortress_outcomes = report["families"]["fortress"]["outcomes"]
        self.assertEqual(fortress_outcomes["conversion_rate"], 1.0)

        # Late metrics separated into baseline-exposed and common-surviving cohorts.
        late_all = overall["late"]["all_baseline_exposed"]
        late_common = overall["late"]["common_surviving"]
        self.assertEqual(late_all["pair_count"], 3)
        self.assertEqual(late_common["pair_count"], 2)  # p1 excluded on T87 death
        self.assertEqual(late_all["candidate"]["late_exposed_turns"], 140)
        self.assertEqual(late_common["candidate"]["late_exposed_turns"], 140)
        self.assertEqual(late_all["baseline"]["late_exposed_turns"], 210)
        self.assertEqual(late_common["baseline"]["late_exposed_turns"], 140)
        self.assertEqual(late_all["baseline"]["late_purchases_accepted"], 4)
        self.assertAlmostEqual(
            late_all["baseline"]["late_purchases_per_exposed_turn"], 4.0 / 210.0
        )
        self.assertAlmostEqual(
            late_common["baseline"]["late_purchases_per_exposed_turn"], 3.0 / 140.0
        )

        boss_late_all = boss["late"]["all_baseline_exposed"]
        boss_late_common = boss["late"]["common_surviving"]
        self.assertEqual(boss_late_all["pair_count"], 2)
        self.assertEqual(boss_late_common["pair_count"], 1)
        self.assertEqual(boss_late_all["candidate"]["late_exposed_turns"], 70)
        self.assertEqual(boss_late_common["candidate"]["late_exposed_turns"], 70)
        self.assertEqual(boss_late_all["baseline"]["late_exposed_turns"], 140)
        self.assertEqual(boss_late_common["baseline"]["late_exposed_turns"], 70)
        self.assertEqual(boss_late_all["candidate"]["late_purchases_accepted"], 2)
        self.assertEqual(boss_late_all["candidate"]["late_unproductive_purchases"], 2)
        self.assertAlmostEqual(
            boss_late_all["candidate"]["late_purchases_per_exposed_turn"], 2.0 / 70.0
        )
        self.assertIsNone(boss_late_all["candidate"]["late_useful_knight_batch_rate"])
        self.assertAlmostEqual(
            boss_late_all["candidate"]["late_unproductive_purchase_rate"], 1.0
        )
        self.assertEqual(
            boss_late_all["paired_deltas"]["counts_total"]["late_purchases_accepted"], -1
        )
        json.dumps(report, allow_nan=False)

    def test_common_surviving_vs_baseline_exposed_separation(self):
        pair_a_base = healthy_side(
            game_id="a-base",
            pair_id="a",
            outcome="loss",
            late_purchases_accepted=1,
            late_knight_batches_spawned=1,
            late_knight_batches_useful=1,
            late_knight_contact_damage=5,
            late_unproductive_purchases=0,
        )
        pair_a_cand = healthy_side(
            game_id="a-cand",
            pair_id="a",
            side="candidate",
            outcome="win",
            late_purchases_accepted=1,
            late_knight_batches_spawned=1,
            late_knight_batches_useful=1,
            late_knight_contact_damage=10,
            late_unproductive_purchases=0,
        )
        pair_b_base = healthy_side(
            game_id="b-base",
            pair_id="b",
            outcome="win",
            late_purchases_accepted=2,
            late_knight_batches_spawned=2,
            late_knight_batches_useful=2,
            late_knight_contact_damage=12,
            late_unproductive_purchases=0,
        )
        pair_b_cand = make_record(
            game_id="b-cand",
            pair_id="b",
            side="candidate",
            outcome="loss",
            queen_death_turn=87,
        )
        pair_c_base = make_record(
            game_id="c-base",
            pair_id="c",
            outcome="loss",
            queen_death_turn=200,
            late_purchases_accepted=0,
        )
        pair_c_cand = healthy_side(
            game_id="c-cand",
            pair_id="c",
            side="candidate",
            outcome="draw",
            late_purchases_accepted=2,
            late_knight_batches_spawned=1,
            late_knight_batches_useful=1,
            late_knight_contact_damage=20,
            late_unproductive_purchases=1,
        )
        report = am.aggregate(
            [pair_a_base, pair_a_cand, pair_b_base, pair_b_cand, pair_c_base, pair_c_cand]
        )
        overall = report["overall"]
        late_all = overall["late"]["all_baseline_exposed"]
        late_common = overall["late"]["common_surviving"]
        full_survivors = overall["late"]["full_horizon_survivors"]
        self.assertEqual(late_all["pair_count"], 3)
        # Both games have >0 exposed T181+ turns in pairs A and C.
        self.assertEqual(late_common["pair_count"], 2)
        # Full-horizon survivors require no death and terminal == horizon: only A.
        self.assertEqual(full_survivors["pair_count"], 1)

        # Baseline is exposed to T181+ in pairs A, B (70 turns each) and C (20 turns).
        self.assertEqual(late_all["baseline"]["late_exposed_turns"], 160)
        self.assertEqual(late_common["baseline"]["late_exposed_turns"], 90)
        self.assertEqual(full_survivors["baseline"]["late_exposed_turns"], 70)
        # Candidate: A 70, B 0 (T87 death), C 70; common surviving keeps A and C.
        self.assertEqual(late_all["candidate"]["late_exposed_turns"], 140)
        self.assertEqual(late_common["candidate"]["late_exposed_turns"], 140)
        self.assertEqual(full_survivors["candidate"]["late_exposed_turns"], 70)
        self.assertEqual(late_all["baseline"]["late_purchases_accepted"], 3)
        self.assertEqual(late_common["baseline"]["late_purchases_accepted"], 1)
        self.assertEqual(late_all["candidate"]["late_purchases_accepted"], 3)
        self.assertEqual(late_common["candidate"]["late_purchases_accepted"], 3)
        self.assertAlmostEqual(
            late_all["baseline"]["late_purchases_per_exposed_turn"], 3.0 / 160.0
        )
        self.assertAlmostEqual(
            late_common["baseline"]["late_purchases_per_exposed_turn"], 1.0 / 90.0
        )
        self.assertAlmostEqual(
            late_all["candidate"]["late_purchases_per_exposed_turn"], 3.0 / 140.0
        )
        self.assertAlmostEqual(
            late_common["candidate"]["late_purchases_per_exposed_turn"], 3.0 / 140.0
        )
        self.assertEqual(late_all["candidate"]["late_knight_batches_spawned"], 2)
        self.assertEqual(late_all["candidate"]["late_knight_batches_useful"], 2)
        self.assertEqual(late_all["candidate"]["late_knight_contact_damage"], 30)
        self.assertEqual(late_common["candidate"]["late_knight_contact_damage"], 30)
        self.assertAlmostEqual(
            late_all["candidate"]["late_unproductive_purchase_rate"], 1.0 / 3.0
        )
        self.assertEqual(late_common["candidate"]["late_unproductive_purchases"], 1)

        outcomes = overall["outcomes"]
        self.assertEqual(outcomes["baseline_losses"], 2)
        self.assertEqual(outcomes["converted"], 2)  # one win, one draw
        self.assertEqual(outcomes["converted_to_win"], 1)
        self.assertEqual(outcomes["converted_to_draw"], 1)
        self.assertEqual(outcomes["conversion_rate"], 1.0)
        self.assertEqual(outcomes["baseline_wins"], 1)
        self.assertEqual(outcomes["retained_wins"], 0)
        self.assertEqual(outcomes["retention_rate"], 0.0)
        self.assertEqual(outcomes["candidate_early_catastrophes"], 1)
        self.assertEqual(outcomes["paired_survival_regressions"], 1)

    def test_zero_denominator_fail_closed(self):
        baseline = make_record(
            game_id="z-base",
            pair_id="z",
            outcome="draw",
            queen_death_turn=100,
        )
        candidate = make_record(
            game_id="z-cand",
            pair_id="z",
            side="candidate",
            outcome="draw",
            queen_death_turn=87,
        )
        report = am.aggregate([baseline, candidate])
        overall = report["overall"]
        base = overall["baseline"]
        cand = overall["candidate"]
        for side_agg in (base, cand):
            self.assertIsNone(side_agg["project_abandonment_rate"])
            self.assertIsNone(side_agg["wasted_project_travel_share"])
            self.assertIsNone(side_agg["useful_knight_batch_rate"])
            self.assertIsNone(side_agg["raid_recovery_turns_mean"])
            self.assertIsNone(side_agg["protected_income_share"])
            self.assertIsNone(side_agg["connected_defense_share"])
            self.assertIsNone(side_agg["unprotected_retreat_share"])
            self.assertIsNone(side_agg["fragile_decision_root_rate"])
            self.assertIsNone(side_agg["decision_flip_rate"])
            self.assertIsNone(side_agg["late_purchases_per_exposed_turn"])
            self.assertIsNone(side_agg["late_useful_knight_batch_rate"])
            self.assertIsNone(side_agg["raid_recovery_turns_max"])
            for name in (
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
            ):
                self.assertIn(name, side_agg["undefined_rates"])
        outcomes = overall["outcomes"]
        self.assertIsNone(outcomes["conversion_rate"])
        self.assertIsNone(outcomes["retention_rate"])
        self.assertIn("conversion_rate", outcomes["undefined_rates"])
        self.assertIn("retention_rate", outcomes["undefined_rates"])
        late_all = overall["late"]["all_baseline_exposed"]
        self.assertIsNone(late_all["candidate"]["late_purchases_per_exposed_turn"])
        self.assertIn(
            "late_purchases_per_exposed_turn",
            late_all["candidate"]["undefined_rates"],
        )
        late_common = overall["late"]["common_surviving"]
        self.assertEqual(late_common["pair_count"], 0)
        self.assertIsNone(late_common["candidate"]["late_purchases_per_exposed_turn"])
        self.assertIsNone(late_common["candidate"]["late_useful_knight_batch_rate"])
        self.assertIsNone(late_common["paired_deltas"]["counts_mean_per_pair"]["late_purchases_accepted"])
        self.assertEqual(
            late_common["paired_deltas"]["counts_total"]["late_purchases_accepted"], 0
        )
        # Null rates must serialize without NaN/Infinity.
        text = am.dumps_report(report)
        self.assertNotIn("NaN", text)
        self.assertNotIn("Infinity", text)

    def test_corrupt_and_missing_field_rejection(self):
        valid = healthy_side(game_id="valid")
        missing = copy.deepcopy(valid)
        del missing["projects_started"]
        self.assertSchemaError(am.validate_record, missing)

        extra = copy.deepcopy(valid)
        extra["unexpected_field"] = 1
        self.assertSchemaError(am.validate_record, extra)

        wrong_type = copy.deepcopy(valid)
        wrong_type["projects_started"] = "2"
        self.assertSchemaError(am.validate_record, wrong_type)

        bool_type = copy.deepcopy(valid)
        bool_type["projects_started"] = True
        self.assertSchemaError(am.validate_record, bool_type)

        bad_side = copy.deepcopy(valid)
        bad_side["side"] = "other"
        self.assertSchemaError(am.validate_record, bad_side)

        bad_outcome = copy.deepcopy(valid)
        bad_outcome["outcome"] = "timeout"
        self.assertSchemaError(am.validate_record, bad_outcome)

        bad_version = copy.deepcopy(valid)
        bad_version["schema_version"] = 1
        self.assertSchemaError(am.validate_record, bad_version)

        bad_rate = copy.deepcopy(valid)
        bad_rate["project_abandonment_rate"] = 0.75
        self.assertSchemaError(am.validate_record, bad_rate)

        null_rate_with_denominator = copy.deepcopy(valid)
        null_rate_with_denominator["useful_knight_batch_rate"] = None
        self.assertSchemaError(am.validate_record, null_rate_with_denominator)

        rate_with_zero_denominator = make_record(game_id="zero-denom")
        rate_with_zero_denominator["project_abandonment_rate"] = 0.0
        self.assertSchemaError(am.validate_record, rate_with_zero_denominator)

        nonfinite = copy.deepcopy(valid)
        nonfinite["protected_income_share"] = float("inf")
        self.assertSchemaError(am.validate_record, nonfinite)

        inconsistent_end = copy.deepcopy(valid)
        inconsistent_end["actual_terminal_turn"] = 251
        self.assertSchemaError(am.validate_record, inconsistent_end)

        inconsistent_late_exposure = copy.deepcopy(valid)
        inconsistent_late_exposure["actual_terminal_turn"] = 249
        self.assertSchemaError(am.validate_record, inconsistent_late_exposure)

        inconsistent_income = copy.deepcopy(valid)
        inconsistent_income["total_income_total"] = 999
        self.assertSchemaError(am.validate_record, inconsistent_income)

        self.assertSchemaError(am.parse_jsonl, '{"broken":')
        self.assertSchemaError(am.parse_jsonl, '{"a":1,"a":2}')
        self.assertSchemaError(am.parse_jsonl, '{"a":NaN}')
        self.assertSchemaError(am.parse_jsonl, '{"a":Infinity}')
        self.assertSchemaError(am.parse_jsonl, "\n")
        self.assertSchemaError(am.parse_jsonl, "[]")
        self.assertSchemaError(am.aggregate, [])

        # Incomplete pair and duplicate sides.
        self.assertSchemaError(am.aggregate, [copy.deepcopy(valid)])
        duplicate = copy.deepcopy(valid)
        duplicate["game_id"] = "valid-2"
        self.assertSchemaError(am.aggregate, [copy.deepcopy(valid), duplicate])

        # Baseline/candidate family mismatch.
        baseline = copy.deepcopy(valid)
        baseline.update({"pair_id": "mismatch", "side": "baseline", "family": "boss"})
        candidate = copy.deepcopy(valid)
        candidate.update(
            {"pair_id": "mismatch", "side": "candidate", "family": "fortress"}
        )
        self.assertSchemaError(am.aggregate, [baseline, candidate])

    def test_astra_p0_2_late_exposure_and_cohort_regressions(self):
        # Reproducer 1: win on T87 with own queen alive and horizon 250 => 0 late turns.
        win_t87 = healthy_side(
            game_id="win-t87-alive",
            pair_id="win-t87",
            side="candidate",
            outcome="win",
            actual_terminal_turn=87,
            late_purchases_accepted=0,
            late_knight_batches_spawned=0,
            late_knight_batches_useful=0,
            late_knight_contact_damage=0,
            late_unproductive_purchases=0,
        )
        validated = am.validate_record(win_t87)
        self.assertIsNone(validated["queen_death_turn"])
        self.assertEqual(validated["configured_horizon"], 250)
        self.assertEqual(validated["actual_terminal_turn"], 87)
        self.assertEqual(validated["late_exposed_turns"], 0)
        self.assertIsNone(validated["late_purchases_per_exposed_turn"])

        # Reproducer 2: a baseline dying on T95 is excluded from all_baseline_exposed,
        # while an early-dead candidate is retained when its baseline reached T181+.
        x_base = make_record(
            game_id="x-base-dead-t95",
            pair_id="x",
            outcome="loss",
            queen_death_turn=95,
        )
        x_cand = healthy_side(
            game_id="x-cand",
            pair_id="x",
            side="candidate",
            outcome="win",
        )
        y_base = healthy_side(
            game_id="y-base",
            pair_id="y",
            outcome="loss",
        )
        y_cand = make_record(
            game_id="y-cand-dead-t95",
            pair_id="y",
            side="candidate",
            outcome="loss",
            queen_death_turn=95,
        )
        report = am.aggregate([x_base, x_cand, y_base, y_cand])
        late_all = report["overall"]["late"]["all_baseline_exposed"]
        self.assertEqual(late_all["pair_count"], 1)  # pair y only; pair x baseline died T95
        self.assertEqual(late_all["baseline"]["game_count"], 1)
        self.assertEqual(late_all["candidate"]["game_count"], 1)
        self.assertEqual(late_all["baseline"]["late_exposed_turns"], 70)
        # Pair y's early-dead candidate is retained with zero late exposure.
        self.assertEqual(late_all["candidate"]["late_exposed_turns"], 0)
        self.assertIsNone(late_all["candidate"]["late_purchases_per_exposed_turn"])
        self.assertEqual(report["overall"]["late"]["common_surviving"]["pair_count"], 0)
        self.assertEqual(report["overall"]["late"]["full_horizon_survivors"]["pair_count"], 0)

        # Reproducer 3: paired games may differ in actual_terminal_turn while
        # sharing configured_horizon.
        diff_base = healthy_side(
            game_id="diff-base",
            pair_id="diff",
            outcome="loss",
            queen_death_turn=230,
        )
        diff_cand = healthy_side(
            game_id="diff-cand",
            pair_id="diff",
            side="candidate",
            outcome="win",
            actual_terminal_turn=250,
        )
        self.assertEqual(am.validate_record(diff_base)["actual_terminal_turn"], 230)
        self.assertEqual(am.validate_record(diff_cand)["actual_terminal_turn"], 250)
        self.assertEqual(am.validate_record(diff_base)["late_exposed_turns"], 50)
        self.assertEqual(am.validate_record(diff_cand)["late_exposed_turns"], 70)
        diff_report = am.aggregate([diff_base, diff_cand])
        self.assertEqual(diff_report["pair_count"], 1)
        self.assertEqual(diff_report["overall"]["late"]["all_baseline_exposed"]["pair_count"], 1)
        self.assertEqual(
            diff_report["overall"]["late"]["all_baseline_exposed"]["baseline"][
                "late_exposed_turns"
            ],
            50,
        )
        self.assertEqual(
            diff_report["overall"]["late"]["common_surviving"]["candidate"][
                "late_exposed_turns"
            ],
            70,
        )

    def test_astra_p1_2_impossible_event_and_aggregate_rejections(self):
        # Exact Astra reproducer: seat=2, death T80, outcome win, 99 late purchases,
        # 50 late Knight contact damage => rejected.
        astra_bad = make_record(
            game_id="astra-p1-2",
            pair_id="astra",
            seat=2,
            outcome="win",
            queen_death_turn=80,
            purchases_accepted_total=99,
            knight_purchases_accepted=99,
            late_purchases_accepted=99,
            knight_contact_damage_total=50,
            actual_damage_total=50,
            late_knight_contact_damage=50,
        )
        self.assertSchemaError(am.validate_record, astra_bad)

        self.assertSchemaError(
            am.validate_record, make_record(game_id="bad-seat", seat=2, late_purchases_accepted=0)
        )
        self.assertSchemaError(
            am.validate_record, make_record(game_id="win-t80", outcome="win", queen_death_turn=80)
        )
        self.assertSchemaError(
            am.validate_record, make_record(game_id="terminal-zero", actual_terminal_turn=0)
        )
        self.assertSchemaError(
            am.validate_record,
            make_record(
                game_id="terminal-over-horizon",
                actual_terminal_turn=251,
                late_exposed_turns=70,
            ),
        )
        self.assertSchemaError(
            am.validate_record,
            make_record(
                game_id="terminal-after-death",
                queen_death_turn=80,
                actual_terminal_turn=90,
            ),
        )
        self.assertSchemaError(
            am.validate_record,
            healthy_side(
                game_id="late-purchases-over-total",
                late_purchases_accepted=3,
            ),
        )
        self.assertSchemaError(
            am.validate_record,
            make_record(
                game_id="late-activity-without-exposure",
                queen_death_turn=95,
                purchases_accepted_total=1,
                knight_purchases_accepted=1,
                late_purchases_accepted=1,
            ),
        )

        base = healthy_side(game_id="seat-base", pair_id="seat-pair", side="baseline")
        cand = healthy_side(game_id="seat-cand", pair_id="seat-pair", side="candidate", seat=1)
        self.assertSchemaError(am.aggregate, [base, cand])

        base_p1 = healthy_side(game_id="p1-base", pair_id="p1", outcome="loss")
        cand_p1 = healthy_side(
            game_id="p1-cand", pair_id="p1", side="candidate", outcome="win"
        )
        self.assertSchemaError(am.aggregate, [base_p1, cand_p1], expected_pair_keys=["p1", "p2"])
        self.assertSchemaError(am.aggregate, [base_p1, cand_p1], expected_pair_keys=["p1", "extra"])
        report = am.aggregate([base_p1, cand_p1], expected_pair_keys=["p1"])
        self.assertEqual(report["pair_count"], 1)

        # Astra Review 1b P1.2 reproducers.
        death_after_term = healthy_side(
            game_id="death-after-term",
            pair_id="p-dat",
            outcome="loss",
            actual_terminal_turn=87,
            queen_death_turn=195,
            late_exposed_turns=0,
            late_purchases_accepted=0,
            late_knight_batches_spawned=0,
            late_knight_batches_useful=0,
            late_knight_contact_damage=0,
            late_unproductive_purchases=0,
        )
        self.assertSchemaError(am.validate_record, death_after_term)

        zero_purchases_two_batches = healthy_side(
            game_id="zero-purch-two-batch",
            pair_id="p-zptb",
            purchases_accepted_total=0,
            knight_purchases_accepted=0,
            giant_purchases_accepted=0,
            batches_spawned_total=2,
            knight_batches_spawned=2,
            knight_batches_useful=2,
            late_purchases_accepted=0,
            late_unproductive_purchases=0,
        )
        self.assertSchemaError(am.validate_record, zero_purchases_two_batches)

    def test_deterministic_repeat_output_and_jsonl_roundtrip(self):
        records = [
            healthy_side(game_id="d-base", pair_id="d1", outcome="loss"),
            healthy_side(
                game_id="d-cand",
                pair_id="d1",
                side="candidate",
                outcome="win",
                knight_batches_useful=2,
            ),
            healthy_side(game_id="d2-base", pair_id="d2", family="fortress", outcome="win"),
            healthy_side(
                game_id="d2-cand",
                pair_id="d2",
                family="fortress",
                side="candidate",
                outcome="loss",
                queen_death_turn=87,
                late_purchases_accepted=0,
                late_knight_batches_spawned=0,
                late_knight_batches_useful=0,
                late_knight_contact_damage=0,
                late_unproductive_purchases=0,
            ),
        ]
        first = am.dumps_report(am.aggregate(records))
        second = am.dumps_report(am.aggregate(records))
        reversed_report = am.dumps_report(am.aggregate(list(reversed(records))))
        self.assertEqual(first, second)
        self.assertEqual(first, reversed_report)

        jsonl = "\n".join(json.dumps(record, sort_keys=True, allow_nan=False) for record in records) + "\n"
        parsed = am.parse_jsonl(jsonl)
        self.assertEqual(len(parsed), 4)
        self.assertEqual(am.dumps_report(am.aggregate(parsed)), first)

        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "records.jsonl"
            out_a = Path(tmp) / "report_a.json"
            out_b = Path(tmp) / "report_b.json"
            input_path.write_text(jsonl, encoding="utf-8")
            self.assertEqual(am.main([str(input_path), "-o", str(out_a)]), 0)
            self.assertEqual(am.main([str(input_path), "-o", str(out_b)]), 0)
            self.assertEqual(out_a.read_text(encoding="utf-8"), first)
            self.assertEqual(out_b.read_text(encoding="utf-8"), first)


if __name__ == "__main__":
    unittest.main(verbosity=2)
