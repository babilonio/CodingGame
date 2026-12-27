#!/usr/bin/env python3
"""CR-010 Wave 3 arena/scorer P0/P1 regression suite.

Run from the repository root:
    python3 -m unittest -v products/code_royale/experiments/cr010_wave3/arena/test_arena_integrity.py
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import score_candidate as sc  # noqa: E402


SYNTH_SEEDS = [188919497, 443557112, 615184768, 645025807, 972428210, 111111111]


def _base_row(key) -> dict:
    seed, seat, axis, opponent, profile = key
    return {
        "seed": seed,
        "seat": seat,
        "axis": axis,
        "opponent": opponent,
        "profile": profile,
        "turns": 250,
        "own_hp": 50,
        "enemy_hp": 0,
        "score": 1.0,
        "early": 0,
        "late": 0,
        "late_k": 1,
        "late_requests": 1,
        "knights": 10,
        "giants": 1,
        "archers": 1,
        "orders": 12,
        "batches": 10,
        "gold": 1000,
        "hits": 20,
        "giant_tower_hits": 5,
        "builds_mine": 10,
        "builds_tower": 5,
        "builds_bar_k": 2,
        "builds_bar_g": 1,
        "repairs": 3,
        "travels": 20,
        "idle_cash_turns": 5,
        "cand_warnings": 0,
        "cand_faults": 0,
        "opp_warnings": 0,
        "opp_faults": 0,
    }


def _rows(seeds, transform):
    keys = sorted(sc.expected_keys(seeds))
    rows = []
    for key in keys:
        row = _base_row(key)
        updated = transform(key, row)
        if updated is not None:
            row.update(updated)
        rows.append(row)
    return rows


class SyntheticScoreTests(unittest.TestCase):
    def _write_inputs(self, tmpdir: Path, seeds):
        seeds_path = tmpdir / "synthetic.seeds"
        seeds_path.write_text(" ".join(str(s) for s in seeds) + "\n", encoding="utf-8")
        candidate_path = tmpdir / "synthetic_candidate.cpp"
        candidate_path.write_text("// synthetic candidate\n", encoding="utf-8")
        return seeds_path, candidate_path

    def _build_card(self, tmpdir, seeds, cand_rows, base_rows, label):
        seeds_path, candidate_path = self._write_inputs(tmpdir, seeds)
        return sc.build_scorecard(
            label,
            candidate_path,
            cand_rows,
            base_rows,
            seeds,
            seeds_path,
            manifest={"sha256": "synthetic-test-manifest"},
            mode="qualify",
        )

    def test_p0_1_zero_win_retention_and_72_early_72_late_deaths_hold(self):
        seeds = SYNTH_SEEDS
        base_rows = _rows(seeds, lambda key, row: {})
        # Build candidate rows explicitly with deterministic 36 early / 36 late
        # deaths per profile (72 early + 72 late total across both profiles).
        axis1_gold_keys = sorted(
            k for k in sc.expected_keys(seeds) if k[2] == 1 and k[4] == "gold"
        )
        axis1_conv_keys = sorted(
            k for k in sc.expected_keys(seeds) if k[2] == 1 and k[4] == "converged"
        )
        early_keys = set(axis1_gold_keys[:36] + axis1_conv_keys[:36])
        late_keys = set(axis1_gold_keys[36:] + axis1_conv_keys[36:])
        cand_rows = []
        for key in sorted(sc.expected_keys(seeds)):
            row = _base_row(key)
            if key in early_keys:
                row.update(
                    {
                        "own_hp": 0,
                        "enemy_hp": 50,
                        "score": 0.0,
                        "turns": 50,
                        "early": 1,
                        "late": 0,
                        "late_k": 0,
                        "late_requests": 0,
                    }
                )
            elif key in late_keys:
                row.update(
                    {
                        "own_hp": 0,
                        "enemy_hp": 50,
                        "score": 0.0,
                        "turns": 150,
                        "early": 0,
                        "late": 1,
                        "late_k": 0,
                        "late_requests": 0,
                    }
                )
            else:
                row.update(
                    {
                        "own_hp": 0,
                        "enemy_hp": 50,
                        "score": 0.0,
                        "turns": 150,
                        "late_k": 0,
                        "late_requests": 0,
                    }
                )
            cand_rows.append(row)

        self.assertEqual(sum(r["early"] for r in cand_rows), 72)
        self.assertEqual(sum(r["late"] for r in cand_rows), 72)
        with tempfile.TemporaryDirectory(prefix="cr010-w3-p0-1-") as tmp:
            card = self._build_card(
                Path(tmp), seeds, cand_rows, base_rows, "p0_1_zero_retention"
            )
            self.assertEqual(card["verdict"], "HOLD")
            self.assertIn("win_retention", card["failed_gates"])
            self.assertIn("survival", card["failed_gates"])
            self.assertFalse(card["gates"]["win_retention"]["passed"])
            self.assertFalse(card["gates"]["survival"]["passed"])
            # 0% retained baseline wins in both profiles, including direct empress.
            for profile in sc.GATE_SPEC["profiles"]:
                ret = card["gates"]["win_retention"]["details"]["profiles"][profile]
                self.assertEqual(ret["scopes"]["overall"]["win_retention"], 0.0)
                self.assertEqual(ret["scopes"]["direct_empress"]["win_retention"], 0.0)
                surv = card["gates"]["survival"]["details"]["profiles"][profile]
                self.assertGreater(surv["early_deaths"], 0)
                self.assertGreater(surv["late_deaths"], 0)

    def test_p0_1b_zero_matched_late_exposure_on_baseline_wins_holds(self):
        seeds = SYNTH_SEEDS

        def row_transform(key, row):
            seed, seat, axis, opponent, profile = key
            # seat 0 wins ending exactly at T180 (zero T181+ exposure);
            # seat 1 drops reach T250 with late Knights so overall late
            # training is well-defined.
            if seat == 0:
                return {
                    "own_hp": 50,
                    "enemy_hp": 0,
                    "score": 1.0,
                    "turns": 180,
                    "late_k": 0,
                    "late_requests": 0,
                }
            return {
                "own_hp": 0,
                "enemy_hp": 50,
                "score": 0.0,
                "turns": 250,
                "late_k": 5,
                "late_requests": 5,
            }

        base_rows = _rows(seeds, row_transform)
        cand_rows = _rows(seeds, row_transform)
        with tempfile.TemporaryDirectory(prefix="cr010-w3-p0-1b-") as tmp:
            card = self._build_card(
                Path(tmp), seeds, cand_rows, base_rows, "p0_1b_zero_baseline_win_exposure"
            )
            self.assertEqual(card["verdict"], "HOLD")
            self.assertIn("late_knights", card["failed_gates"])
            self.assertFalse(card["gates"]["late_knights"]["passed"])
            for profile in sc.GATE_SPEC["profiles"]:
                det = card["gates"]["late_knights"]["details"]["profiles"][profile]
                self.assertTrue(det["scopes"]["baseline_wins"]["fail_closed"])
                self.assertIsNone(det["scopes"]["baseline_wins"]["ratio"])
                self.assertFalse(det["scopes"]["baseline_wins"]["ok"])
                # Overall exposure is nonzero because seat 1 games reach T250,
                # isolating the zero-denominator baseline_wins group.
                overall = card["axis1"][profile]["late_training"]["overall"]
                self.assertGreater(overall["exposure_baseline"], 0)
                self.assertFalse(overall["fail_closed"])

    def test_p0_2_cached_baseline_missing_wall_rows_raises_value_error(self):
        seeds = sc.load_seeds(sc.DEFAULT_SEEDS)
        rows = _rows(seeds, lambda key, row: {})
        full_expected = len(rows)
        wall_rows = [r for r in rows if r["axis"] == 1 and r["opponent"] == "wall"]
        self.assertGreater(len(wall_rows), 0)
        malformed = [r for r in rows if not (r["axis"] == 1 and r["opponent"] == "wall")]
        self.assertLess(len(malformed), full_expected)
        with tempfile.TemporaryDirectory(prefix="cr010-w3-p0-2-") as tmp:
            tmp_path = Path(tmp)
            cache = sc.baseline_cache_path(
                sc.DEFAULT_SEEDS, sc.DEFAULT_EMP_HEADER, tmp_path
            )
            cache.write_text(sc.rows_to_csv(malformed), encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                sc.load_or_run_baseline(
                    seeds,
                    sc.DEFAULT_SEEDS,
                    workers=1,
                    refresh=False,
                    build_dir=tmp_path,
                    empress_header=sc.DEFAULT_EMP_HEADER,
                )
            message = str(ctx.exception)
            self.assertIn("invalid cached baseline matrix", message)
            self.assertIn("missing=", message)
            self.assertIn(str(len(wall_rows)), message)

            # Sanity: the complete synthetic cache validates identically.
            cache.write_text(sc.rows_to_csv(rows), encoding="utf-8")
            loaded, loaded_path = sc.load_or_run_baseline(
                seeds,
                sc.DEFAULT_SEEDS,
                workers=1,
                refresh=False,
                build_dir=tmp_path,
                empress_header=sc.DEFAULT_EMP_HEADER,
            )
            self.assertEqual(loaded_path, cache)
            self.assertEqual(len(loaded), full_expected)

    def test_duplicate_seed_file_rejected(self):
        with tempfile.TemporaryDirectory(prefix="cr010-w3-dups-") as tmp:
            path = Path(tmp) / "dups.seeds"
            path.write_text("1 2 1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                sc.load_seeds(path)


class ArenaFailFastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = sc.manifest_for(
            [("candidate_source", sc.BASELINE_SOURCE)],
            sc.DEFAULT_SEEDS,
            sc.DEFAULT_EMP_HEADER,
        )
        cls.binary = sc.compile_arena(
            sc.BASELINE_SOURCE,
            "integrity_failfast",
            cls.manifest,
            build_dir=sc.BUILD,
        )

    def _run(self, job: str):
        return subprocess.run(
            [str(self.binary)],
            input=job,
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
        )

    def test_unknown_axis1_opponent_exits_nonzero(self):
        proc = self._run("1 188919497 0 mistake gold\n")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("unknown axis 1 opponent", proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_unknown_axis2_reference_exits_nonzero(self):
        proc = self._run("2 188919497 0 mistake gold\n")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("unknown axis 2 reference", proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_unknown_profile_exits_nonzero(self):
        proc = self._run("1 188919497 0 rampart bogus\n")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("unknown profile", proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_unknown_axis_exits_nonzero(self):
        proc = self._run("3 188919497 0 rampart gold\n")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("unknown axis", proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_invalid_seat_exits_nonzero(self):
        for seat in ("2", "-1"):
            proc = self._run(f"1 188919497 {seat} rampart gold\n")
            self.assertNotEqual(proc.returncode, 0, msg=f"seat={seat}")
            self.assertIn("unknown seat", proc.stderr)
            self.assertEqual(proc.stdout, "")

    def test_valid_smoke_job_exits_zero_with_telemetry_schema(self):
        proc = self._run("1 188919497 0 rampart gold\n")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        rows = sc.parse_rows(proc.stdout)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["opponent"], "rampart")
        self.assertEqual(rows[0]["profile"], "gold")


class ControlAuditRegressionTests(unittest.TestCase):
    def test_control_audit_known_failures_and_all_11_gates(self):
        audit_path = HERE / "control_audit.json"
        self.assertTrue(audit_path.is_file(), "control_audit.json must be generated")
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        controls = {entry["label"]: entry for entry in audit["controls"]}
        for label in ("cr005", "cr006", "cr007", "cr008", "cr009"):
            self.assertIn(label, controls)
            entry = controls[label]
            self.assertEqual(set(entry["gates"].keys()), set(sc.GATE_ORDER))
            self.assertEqual(
                set(entry["gate_details"].keys()), set(sc.GATE_ORDER)
            )
        cr007 = controls["cr007"]
        cr008 = controls["cr008"]
        self.assertEqual(cr007["verdict"], "HOLD")
        self.assertIn("enemy_hp", cr007["failed_gates"])
        self.assertFalse(cr007["gates"]["enemy_hp"])
        self.assertEqual(cr008["verdict"], "HOLD")
        self.assertIn("late_knights", cr008["failed_gates"])
        self.assertFalse(cr008["gates"]["late_knights"])
        self.assertTrue(
            audit["summary"]["known_live_screen_failures_rejected"]["cr007"]
        )
        self.assertTrue(
            audit["summary"]["known_live_screen_failures_rejected"]["cr008"]
        )
        self.assertEqual(
            audit["seeds"]["source"],
            "products/code_royale/experiments/cr009/dev.seeds",
        )
        self.assertEqual(len(audit["seeds"]["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
