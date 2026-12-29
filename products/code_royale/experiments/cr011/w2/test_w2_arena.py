#!/usr/bin/env python3
"""Unit and integration tests for the CR-011 Wave 2 unified arena."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cr011_arena as w2  # noqa: E402
from factory.arena import (  # noqa: E402
    GateSpec,
    build_sanitized,
    build_strict,
    parse_matrix_csv,
    verify_negative_controls,
)


def _sample_row() -> dict:
    return {
        "layout_id": "L000",
        "seat": 0,
        "opponent": "compact_fortress_boss",
        "family": "boss_fortress",
        "profile": "gold",
        "score": "1",
        "turns": 250,
        "own_score": 45,
        "opp_score": 20,
        "cand_warnings": 0,
        "cand_faults": 0,
        "opp_warnings": 0,
        "opp_faults": 0,
        "exposed_turns": 70,
        "survived_horizon": 1,
        "early_death": 0,
        "late_death": 0,
        "k_purchases": 10,
        "k_spawned": 9,
        "k_useful": 5,
        "k_damage": 12,
        "late_k_purchases": 2,
        "late_k_spawned": 2,
        "late_k_useful": 1,
        "late_k_damage": 3,
        "late_unproductive": 1,
        "giant_purchases": 0,
        "giant_tower_damage": 0,
        "pressure_active_turns": 100,
        "pressure_gap_turns": 40,
        "abandoned_projects": 1,
        "wasted_project_travel": 3,
        "repeated_failed_projects": 0,
        "raid_mine_losses": 1,
        "raid_recoveries": 1,
        "protected_income_turns": 180,
        "connected_defense_turns": 120,
        "unprotected_retreat_turns": 10,
    }


class TestWave2Arena(unittest.TestCase):
    def test_calibration_split_integrity(self):
        seeds = w2.verify_split_integrity("calibration", w2.CALIBRATION_SEEDS)
        self.assertEqual(len(seeds), 96)

    def test_row_validator_accepts_valid_and_rejects_corruptions(self):
        good = _sample_row()
        self.assertTrue(w2.cr011_row_validator(good))

        bad_cases = [
            {"turns": 0},
            {"survived_horizon": 0},
            {"turns": 90, "own_score": 0, "score": "0", "exposed_turns": 0,
             "survived_horizon": 0, "late_k_purchases": 0, "late_k_useful": 0,
             "late_k_spawned": 0, "late_k_damage": 0, "late_unproductive": 0},
            {"late_k_damage": 13},
            {"turns": 90, "own_score": 0, "score": "0", "exposed_turns": 0,
             "survived_horizon": 0, "early_death": 1},
            {"turns": 251},
            {"turns": 100, "own_score": 0, "score": "0", "exposed_turns": 0, "survived_horizon": 0, "early_death": 0, "late_death": 1},
            {"turns": 150, "own_score": 0, "score": "0", "exposed_turns": 0, "survived_horizon": 0, "early_death": 1, "late_death": 0},
            {"k_useful": 10, "k_spawned": 9},
            {"late_k_useful": 3, "late_k_spawned": 2},
            {"late_k_purchases": 11, "k_purchases": 10},
            {"own_score": 101},
            {"cand_faults": 1, "own_score": 10},
            {"abandoned_projects": 0, "repeated_failed_projects": 1},
        ]
        for patch in bad_cases:
            row = dict(good, **patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                w2.cr011_row_validator(row)

    def test_hp_ceiling_and_family_weighted_gates(self):
        with self.assertRaises(ValueError):
            w2.cr011_row_validator(_sample_row(), max_hp=40)
        seeds = [next(s for s in w2.read_seeds(w2.CALIBRATION_SEEDS) if w2.hp_for_seed(s) >= 45)]
        def matrix(suite):
            spec = w2.make_spec(seeds, suite, ("gold",))
            rows = [dict(_sample_row(), opponent=o, family=f, seat=seat)
                    for o, f in spec.opponents.items() for seat in spec.seats]
            return rows, spec

        base, panel = matrix("panel")
        references, h2h = matrix("h2h")
        changed = [dict(row) for row in base]
        for row in changed:
            if row["family"] == "economic_double_punch":
                row["opp_score"] += 4
                if row["seat"]:
                    row.update(own_score=10, score="0")
            if row["family"] == "boss_fortress":
                row["opp_score"] -= 4
        direct = [dict(row, opp_warnings=1) for row in references]
        report = w2.compute_enriched_report(base, changed, panel, references, direct, h2h, resamples=8)
        m = report["metrics"]
        self.assertEqual(m["opp_hp_delta_overall"], 0)
        self.assertEqual(m["win_retention_overall"], Fraction(11, 12))
        self.assertEqual(m["all_incidents"], len(direct))
        gates = w2.evaluate_gates(report, w2.release_gates())["gates"]
        for name in ("economic_double_punch_retention", "economic_double_punch_hp_delta", "all_incidents"):
            self.assertEqual(gates[name]["status"], "FAIL")

    def test_early_wins_preserve_rate_and_early_losses_fail(self):
        seed = next(s for s in w2.read_seeds(w2.CALIBRATION_SEEDS) if w2.hp_for_seed(s) >= 45)
        spec = w2.make_spec([seed], "panel", ("gold",))
        rows = [dict(_sample_row(), opponent=o, family=f, seat=seat)
                for o, f in spec.opponents.items() for seat in spec.seats]
        changed = [dict(row) for row in rows]
        changed[0].update(turns=160, opp_score=0, exposed_turns=0, survived_horizon=0,
                          late_k_purchases=0, late_k_spawned=0, late_k_useful=0,
                          late_k_damage=0, late_unproductive=0)
        metrics = w2.compute_enriched_report(rows, changed, spec, resamples=8)["metrics"]
        self.assertEqual(metrics["late_k_damage_ratio_exposed"], 1)
        self.assertEqual(metrics["pre181_loss_delta"], 0)
        changed[0].update(opp_score=20, own_score=0, score="0", late_death=1)
        metrics = w2.compute_enriched_report(rows, changed, spec, resamples=8)["metrics"]
        self.assertGreater(metrics["pre181_loss_delta"], 0)

    def test_verify_negative_controls_pass_and_fail_closed(self):
        failing_eval = {
            "verdict": "FAIL",
            "gates": {
                "g1": {
                    "status": "FAIL",
                    "metric": "metrics.x",
                    "op": ">=",
                    "on_miss": "FAIL",
                    "value": Fraction(0, 1),
                    "threshold": Fraction(1, 1),
                }
            },
        }
        passing_eval = {
            "verdict": "PASS",
            "gates": {
                "g1": {
                    "status": "PASS",
                    "metric": "metrics.x",
                    "op": ">=",
                    "on_miss": "FAIL",
                    "value": Fraction(2, 1),
                    "threshold": Fraction(1, 1),
                }
            },
        }
        ok = verify_negative_controls([("f1", ("g1",), failing_eval)])
        self.assertEqual(ok["verdict"], "PASS")
        bad = verify_negative_controls([("f1", ("g1",), passing_eval)])
        self.assertEqual(bad["verdict"], "FAIL")

    def test_renamed_cache_cannot_impersonate_candidate(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(w2, "RUNS_DIR", Path(tmp)):
            seeds = w2.read_seeds(w2.CALIBRATION_SEEDS)[:1]
            path = Path(tmp) / "sample.seeds"
            path.write_text(str(seeds[0]) + "\n")
            binary = build_strict((w2.RUNNER_SRC, w2.CONTROLS_SRC), w2.BUILD_DIR / "arena_runner")
            args = dict(binary=binary, manifest_sha="0" * 64, suite="panel", profiles=("gold",),
                        split_name="sample", seed_path=path, seeds=seeds, workers=1)
            w2.run_or_load_matrix(candidate="CR005", **args)
            for entry in Path(tmp).glob("*CR005.csv*"):
                entry.rename(entry.with_name(entry.name.replace("CR005", "CR008")))
            with patch.object(w2, "_run_shard", side_effect=RuntimeError("cache rejected")):
                with self.assertRaisesRegex(RuntimeError, "cache rejected"):
                    w2.run_or_load_matrix(candidate="CR008", **args)

    def test_strict_asan_smoke_and_determinism(self):
        sources = (w2.RUNNER_SRC, w2.CONTROLS_SRC)
        strict_bin = build_strict(sources, w2.BUILD_DIR / "arena_runner")
        asan_bin = build_sanitized(sources, w2.BUILD_DIR / "arena_runner_asan")

        seeds = w2.read_seeds(w2.CALIBRATION_SEEDS)[:2]
        spec = w2.make_spec(seeds, "panel", ("gold",))
        with tempfile.TemporaryDirectory() as tmp:
            small_seeds = Path(tmp) / "small.seeds"
            small_seeds.write_text("\n".join(str(s) for s in seeds) + "\n", encoding="utf-8")

            out_a = Path(tmp) / "a.csv"
            out_b = Path(tmp) / "b.csv"
            for cand in ("CR005", *(n for n, _ in w2.NEGATIVE_SPECS)):
                subprocess.run(
                    [str(asan_bin), "--candidate", cand, "--suite", "panel",
                     "--profiles", "gold", "--seeds", str(small_seeds), "--output", str(out_a)],
                    check=True,
                )
                rows = parse_matrix_csv(out_a.read_text(encoding="utf-8"), spec)
                self.assertEqual(len(rows), 2 * 2 * 7)
                if cand == "neg_move_loop":
                    self.assertGreater(sum(r["repeated_failed_projects"] for r in rows), 0)
                for r in rows:
                    self.assertEqual(r["cand_faults"], 0)
                    self.assertEqual(r["opp_faults"], 0)

            subprocess.run(
                [str(strict_bin), "--candidate", "CR005", "--suite", "panel",
                 "--profiles", "gold", "--seeds", str(small_seeds), "--output", str(out_a)],
                check=True,
            )
            subprocess.run(
                [str(strict_bin), "--candidate", "CR005", "--suite", "panel",
                 "--profiles", "gold", "--seeds", str(small_seeds), "--output", str(out_b)],
                check=True,
            )
            self.assertEqual(out_a.read_bytes(), out_b.read_bytes())


if __name__ == "__main__":
    unittest.main()
