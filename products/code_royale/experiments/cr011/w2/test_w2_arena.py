#!/usr/bin/env python3
"""Unit and integration tests for the CR-011 Wave 2 unified arena."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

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
