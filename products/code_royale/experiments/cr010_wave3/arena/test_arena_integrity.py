#!/usr/bin/env python3
"""CR-010 Wave 3 arena/scorer P0/P1 regression suite.

Run from the repository root:
    python3 -m unittest -v products/code_royale/experiments/cr010_wave3/arena/test_arena_integrity.py
"""

from __future__ import annotations

import copy
import importlib.util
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
        "own_hp": 20,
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
                        "enemy_hp": 20,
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
                        "enemy_hp": 20,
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
                        "own_hp": 10,
                        "enemy_hp": 20,
                        "score": 0.0,
                        "turns": 250,
                        "early": 0,
                        "late": 0,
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
                    "own_hp": 20,
                    "enemy_hp": 0,
                    "score": 1.0,
                    "turns": 180,
                    "late_k": 0,
                    "late_requests": 0,
                }
            return {
                "own_hp": 0,
                "enemy_hp": 20,
                "score": 0.0,
                "turns": 250,
                "early": 0,
                "late": 1,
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
            manifest = sc.manifest_for(
                [("candidate_source", sc.BASELINE_SOURCE)],
                sc.DEFAULT_SEEDS,
                sc.DEFAULT_EMP_HEADER,
            )
            malformed_bytes = sc.rows_to_csv(malformed).encode("utf-8")
            cache.write_bytes(malformed_bytes)
            sc.write_baseline_digest(cache, malformed_bytes, manifest["sha256"])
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

            # Sanity: the complete synthetic cache with valid digest validates identically.
            full_bytes = sc.rows_to_csv(rows).encode("utf-8")
            cache.write_bytes(full_bytes)
            sc.write_baseline_digest(cache, full_bytes, manifest["sha256"])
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

    def test_p0_1_exact_integer_bootstrap_zero_lower_bound_holds(self):
        # Reproduce Astra's exact 320-layout fixture:
        # +3 half-points for layout indices 12..107, -1 elsewhere.
        seeds = [1000000 + i for i in range(320)]
        base_rows = _rows(
            seeds,
            lambda key, row: {
                "own_hp": 10,
                "enemy_hp": 10,
                "score": 0.5,
                "turns": 250,
            },
        )
        plus_seeds = {seeds[i] for i in range(12, 108)}

        def cand_transform(key, row):
            seed, seat, axis, opponent, profile = key
            if axis == 1:
                if seed in plus_seeds:
                    # +3 half-points per game is impossible individually (max +1);
                    # achieve exact layout sum = +3 half-points across 12 games
                    # (6 opps x 2 seats) using +1 on 3 games and 0 on 9 games.
                    if opponent in ("empress", "rampart") and seat == 0:
                        return {"own_hp": 20, "enemy_hp": 10, "score": 1.0, "turns": 250}
                    if opponent == "grow" and seat == 0:
                        return {"own_hp": 20, "enemy_hp": 10, "score": 1.0, "turns": 250}
                    return {"own_hp": 10, "enemy_hp": 10, "score": 0.5, "turns": 250}
                # -1 half-point across 12 games: 1 loss, 11 draws.
                if opponent == "empress" and seat == 0:
                    return {"own_hp": 10, "enemy_hp": 20, "score": 0.0, "turns": 250}
                return {"own_hp": 10, "enemy_hp": 10, "score": 0.5, "turns": 250}
            return {"own_hp": 20, "enemy_hp": 10, "score": 1.0, "turns": 250}

        cand_rows = _rows(seeds, cand_transform)
        # Double-check layout half-point sums match Astra's exact sequence:
        # 96 * (+3) + 224 * (-1) = 288 - 224 = +64.
        # In the 10,000-resample canonical RNG bootstrap, lower_index=249
        # lands on exact 0 half-points (which float arithmetic misreported as ~4.47e-16).
        a1_cand = sc.select_rows(cand_rows, 1, "converged")
        a1_base = sc.select_rows(base_rows, 1, "converged")
        ci = sc.bootstrap_ci_exact(a1_cand, a1_base, seeds)
        self.assertIsNotNone(ci)
        self.assertEqual(ci["lower_half_points"], 0)
        self.assertEqual(ci["lower_pp"], 0.0)
        with tempfile.TemporaryDirectory(prefix="cr010-w3-p0-1-exact-") as tmp:
            card = self._build_card(
                Path(tmp), seeds, cand_rows, base_rows, "p0_1_exact_zero_ci"
            )
            self.assertEqual(card["verdict"], "HOLD")
            self.assertIn("overall_gain", card["failed_gates"])
            self.assertFalse(
                card["gates"]["overall_gain"]["details"]["profiles"]["converged"]["checks"]["ci95_lower_ok"]
            )

    def test_p0_2_semantically_corrupted_cache_score_hp_rejected(self):
        seeds = sc.load_seeds(sc.DEFAULT_SEEDS)
        rows = _rows(seeds, lambda key, row: {})
        # Corrupt one row: claim score=0 while own_hp=20 > enemy_hp=10.
        corrupted = [dict(r) for r in rows]
        for r in corrupted:
            if r["axis"] == 1 and r["seat"] == 1:
                r["own_hp"] = 20
                r["enemy_hp"] = 10
                r["score"] = 0.0
                break
        with self.assertRaises(ValueError) as ctx:
            sc.validate_matrix(corrupted, seeds, label="corrupted")
        self.assertIn("contradicts own_hp=20 enemy_hp=10", str(ctx.exception))

        with tempfile.TemporaryDirectory(prefix="cr010-w3-p0-2-sem-") as tmp:
            tmp_path = Path(tmp)
            cache = sc.baseline_cache_path(
                sc.DEFAULT_SEEDS, sc.DEFAULT_EMP_HEADER, tmp_path
            )
            manifest = sc.manifest_for(
                [("candidate_source", sc.BASELINE_SOURCE)],
                sc.DEFAULT_SEEDS,
                sc.DEFAULT_EMP_HEADER,
            )
            # 1) Missing sidecar digest rejected.
            good_bytes = sc.rows_to_csv(rows).encode("utf-8")
            cache.write_bytes(good_bytes)
            with self.assertRaises(ValueError) as ctx:
                sc.load_or_run_baseline(
                    seeds,
                    sc.DEFAULT_SEEDS,
                    workers=1,
                    refresh=False,
                    build_dir=tmp_path,
                    empress_header=sc.DEFAULT_EMP_HEADER,
                )
            self.assertIn("missing baseline cache digest sidecar", str(ctx.exception))

            # 2) Tampered CSV with stale sidecar rejected.
            sc.write_baseline_digest(cache, good_bytes, manifest["sha256"])
            bad_bytes = sc.rows_to_csv(corrupted).encode("utf-8")
            cache.write_bytes(bad_bytes)
            with self.assertRaises(ValueError) as ctx:
                sc.load_or_run_baseline(
                    seeds,
                    sc.DEFAULT_SEEDS,
                    workers=1,
                    refresh=False,
                    build_dir=tmp_path,
                    empress_header=sc.DEFAULT_EMP_HEADER,
                )
            self.assertIn("CSV digest mismatch", str(ctx.exception))

            # 3) Corrupted CSV even WITH matching sidecar digest still rejected by semantic check.
            sc.write_baseline_digest(cache, bad_bytes, manifest["sha256"])
            with self.assertRaises(ValueError) as ctx:
                sc.load_or_run_baseline(
                    seeds,
                    sc.DEFAULT_SEEDS,
                    workers=1,
                    refresh=False,
                    build_dir=tmp_path,
                    empress_header=sc.DEFAULT_EMP_HEADER,
                )
            self.assertIn("contradicts own_hp=20 enemy_hp=10", str(ctx.exception))

    def test_p1_1_duplicate_48bit_effective_seeds_rejected(self):
        with tempfile.TemporaryDirectory(prefix="cr010-w3-48bit-") as tmp:
            path = Path(tmp) / "dup48.seeds"
            # 281475165630153 == 188919497 + (1 << 48)
            path.write_text("188919497 281475165630153\n", encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                sc.load_seeds(path)
            self.assertIn("duplicate effective 48-bit seed", str(ctx.exception))

    def test_p1_2_effective_gate_spec_and_expected_layouts(self):
        self.assertEqual(sc.DEFAULT_EMP_NAME, "empress_v3")
        self.assertIn("empress_v3", sc.GATE_SPEC["panel"])
        self.assertIn("empress_v3", sc.GATE_SPEC["empress_proxies"])
        eff = sc.effective_gate_spec("custom_boss")
        self.assertEqual(eff["panel"][-1], "custom_boss")
        self.assertEqual(eff["empress_proxies"], ["empress", "custom_boss"])
        self.assertEqual(sc.GATE_SPEC["panel"][-1], "empress_v3")
        with self.assertRaises(ValueError) as ctx:
            sc.load_seeds(sc.DEFAULT_SEEDS, expected_layouts=320)
        self.assertIn("expected 320", str(ctx.exception))

    def test_p1_3_cache_identity_includes_empress_macros(self):
        with tempfile.TemporaryDirectory(prefix="cr010-w3-macros-") as tmp:
            tmp_path = Path(tmp)
            c_default = sc.baseline_cache_path(
                sc.DEFAULT_SEEDS,
                sc.DEFAULT_EMP_HEADER,
                tmp_path,
                empress_ns="cr010_v3",
                empress_class="EmpressV3",
                empress_name="empress_v3",
            )
            c_ns = sc.baseline_cache_path(
                sc.DEFAULT_SEEDS,
                sc.DEFAULT_EMP_HEADER,
                tmp_path,
                empress_ns="wrong_ns",
                empress_class="EmpressV3",
                empress_name="empress_v3",
            )
            c_cls = sc.baseline_cache_path(
                sc.DEFAULT_SEEDS,
                sc.DEFAULT_EMP_HEADER,
                tmp_path,
                empress_ns="cr010_v3",
                empress_class="WrongClass",
                empress_name="empress_v3",
            )
            c_name = sc.baseline_cache_path(
                sc.DEFAULT_SEEDS,
                sc.DEFAULT_EMP_HEADER,
                tmp_path,
                empress_ns="cr010_v3",
                empress_class="EmpressV3",
                empress_name="other_boss",
            )
            self.assertEqual(len({c_default, c_ns, c_cls, c_name}), 4)

    def test_p2_1_exact_095_production_retention_passes(self):
        # Reproduce exact 29203 / 30740 == 0.95 ratio that float mean division
        # previously mis-evaluated as 0.9499999999999998.
        seeds = [2000000 + i for i in range(160)]
        base_rows = _rows(
            seeds,
            lambda key, row: {
                "gold": 0,
                "batches": 0,
                "knights": 0,
                "late_k": 0,
                "late_requests": 0,
                "hits": 0,
                "orders": 0,
                "giants": 0,
                "archers": 0,
            },
        )
        a1_gold = sorted(k for k in sc.expected_keys(seeds) if k[2] == 1 and k[4] == "gold")
        a1_conv = sorted(k for k in sc.expected_keys(seeds) if k[2] == 1 and k[4] == "converged")
        self.assertEqual(len(a1_gold), 1920)
        # Put baseline_total=30740 and candidate_total=29203 on each profile's Axis 1 rows.
        base_map = {sc.row_key(r): r for r in base_rows}
        cand_rows = [dict(r) for r in base_rows]
        cand_map = {sc.row_key(r): r for r in cand_rows}
        for prof_keys in (a1_gold, a1_conv):
            for i, k in enumerate(prof_keys):
                b_val = 17 if i < 20 else 16  # 20*17 + 1900*16 = 340 + 30400 = 30740
                c_val = 16 if i < 403 else 15  # 403*16 + 1517*15 = 6448 + 22755 = 29203
                base_map[k].update({"gold": b_val, "batches": b_val, "knights": b_val, "orders": b_val, "hits": b_val})
                cand_map[k].update({"gold": c_val, "batches": c_val, "knights": c_val, "orders": c_val, "hits": c_val})
        with tempfile.TemporaryDirectory(prefix="cr010-w3-p2-1-") as tmp:
            card = self._build_card(
                Path(tmp), seeds, cand_rows, base_rows, "p2_1_exact_095"
            )
            self.assertTrue(card["gates"]["production"]["passed"])
            for profile in ("gold", "converged"):
                for field_info in card["gates"]["production"]["details"]["profiles"][profile]["fields"].values():
                    self.assertEqual(field_info["candidate_total"], 29203)
                    self.assertEqual(field_info["baseline_total"], 30740)
                    self.assertTrue(field_info["ok"])

    def test_p0_impossible_turn_zero_death_rejected_and_no_false_pass(self):
        seeds = SYNTH_SEEDS
        base_rows = _rows(seeds, lambda key, row: {})
        cand_rows = _rows(seeds, lambda key, row: {})
        # Flip one converged row to a T173 death so survival fails on late deaths (1 > 0).
        for row in cand_rows:
            if row["axis"] == 1 and row["profile"] == "converged" and row["opponent"] == "blitz" and row["seat"] == 1:
                row.update(
                    {
                        "turns": 173,
                        "own_hp": 0,
                        "enemy_hp": 20,
                        "score": 0.0,
                        "early": 0,
                        "late": 1,
                        "late_k": 0,
                        "late_requests": 0,
                    }
                )
                break
        with tempfile.TemporaryDirectory(prefix="cr010-w3-t0-") as tmp:
            card = self._build_card(Path(tmp), seeds, cand_rows, base_rows, "p0_t173_hold")
            self.assertEqual(card["verdict"], "HOLD")
            self.assertIn("survival", card["failed_gates"])
            mutated = [dict(r) for r in cand_rows]
            for row in mutated:
                if row["axis"] == 1 and row["profile"] == "converged" and row["opponent"] == "blitz" and row["seat"] == 1:
                    row.update({"turns": 0, "early": 1, "late": 0, "late_k": 0, "late_requests": 0})
                    break
            with self.assertRaises(ValueError) as ctx:
                sc.validate_matrix(mutated, seeds, label="turn_zero_death")
            self.assertIn("turns=0", str(ctx.exception))

    def test_p0_impossible_hp_batches_late_requests_rejected(self):
        seed = SYNTH_SEEDS[0]
        base = _base_row((seed, 0, 1, "empress", "gold"))
        cases = [
            ({"own_hp": 1000, "enemy_hp": 0, "score": 1.0}, "own_hp"),
            ({"own_hp": 0, "enemy_hp": 1000, "score": 0.0, "late": 1}, "enemy_hp"),
            ({"batches": 500}, "batches=500"),
            ({"late_k": 1, "late_requests": 0}, "late_requests=0"),
        ]
        for patch, needle in cases:
            row = dict(base)
            row.update(patch)
            with self.assertRaises(ValueError, msg=f"case={patch}") as ctx:
                sc.validate_row_semantics(row, "impossible_row")
            self.assertIn(needle, str(ctx.exception))

    def test_p1_wrapper_candidate_transitive_include_mutates_manifest_and_binary_key(self):
        with tempfile.TemporaryDirectory(prefix="cr010-w3-wrap-") as tmp:
            tmp_path = Path(tmp)
            build_dir = tmp_path / "build"
            sub = tmp_path / "sub.hpp"
            wrapper = tmp_path / "wrapper.cpp"
            cr009_rel = sc.CR009_SOURCE.resolve()
            sub.write_text(f'#include "{cr009_rel}"\n// rev 1\n', encoding="utf-8")
            wrapper.write_text('#include "sub.hpp"\n', encoding="utf-8")
            m1 = sc.manifest_for(
                [("candidate_source", wrapper)],
                sc.DEFAULT_SEEDS,
                sc.DEFAULT_EMP_HEADER,
            )
            paths1 = {entry["path"] for entry in m1["files"]}
            self.assertIn(sc.display_path(sub), paths1)
            self.assertEqual(m1["schema"], "cr010-wave3-dependency-manifest-v3")
            b1 = sc.compile_arena(wrapper, "wraptest", m1, build_dir=build_dir)

            # Mutate only the included header; wrapper.cpp stays byte-identical.
            wrapper_before = wrapper.read_bytes()
            sub.write_text(f'#include "{cr009_rel}"\n// rev 2\n', encoding="utf-8")
            self.assertEqual(wrapper.read_bytes(), wrapper_before)
            m2 = sc.manifest_for(
                [("candidate_source", wrapper)],
                sc.DEFAULT_SEEDS,
                sc.DEFAULT_EMP_HEADER,
            )
            self.assertNotEqual(m1["sha256"], m2["sha256"])
            b2 = sc.compile_arena(wrapper, "wraptest", m2, build_dir=build_dir)
            self.assertNotEqual(b1, b2)

    def test_p2_missing_integer_totals_fail_closed_without_float_fallback(self):
        seeds = SYNTH_SEEDS
        base_rows = _rows(
            seeds,
            lambda key, row: (
                {"own_hp": 20, "enemy_hp": 10, "score": 1.0}
                if key[1] == 0
                else {"own_hp": 10, "enemy_hp": 20, "score": 0.0}
            ),
        )
        cand_rows = _rows(
            seeds, lambda key, row: {"own_hp": 20, "enemy_hp": 10, "score": 1.0}
        )
        with tempfile.TemporaryDirectory(prefix="cr010-w3-noint-") as tmp:
            card = self._build_card(Path(tmp), seeds, cand_rows, base_rows, "p2_no_fallback")
            self.assertEqual(card["verdict"], "PASS")

            no_gain_int = copy.deepcopy(card)
            del no_gain_int["axis1"]["gold"]["overall"]["gain_half_points_sum"]
            gates_g = sc.evaluate_gates(no_gain_int)["gates"]
            self.assertFalse(gates_g["overall_gain"]["passed"])
            self.assertFalse(
                gates_g["overall_gain"]["details"]["profiles"]["gold"]["checks"]["gain_ok"]
            )

            no_prod_int = copy.deepcopy(card)
            del no_prod_int["axis1"]["gold"]["overall"]["production"]["mined_gold"]["candidate_total"]
            del no_prod_int["axis1"]["gold"]["overall"]["production"]["mined_gold"]["baseline_total"]
            gates_p = sc.evaluate_gates(no_prod_int)["gates"]
            self.assertFalse(gates_p["production"]["passed"])
            self.assertFalse(
                gates_p["production"]["details"]["profiles"]["gold"]["fields"]["mined_gold"]["ok"]
            )

    def test_p2_empress_v3_run_qualify_notes_reflect_actual_seeds(self):
        rq_path = sc.ROOT / "products/code_royale/experiments/cr010_wave3/empress_v3/run_qualify.py"
        spec = importlib.util.spec_from_file_location("empress_v3_run_qualify", rq_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        def _metric():
            return {
                "score": 0.30,
                "trains": {"full_length_mean": 14.0, "full_length_late_mean": 3.0},
                "peak_towers": {"mean": 5.5},
                "requests": {"barracks_archer_mean": 0.0, "barracks_giant_mean": 0.0, "wait_mean": 0.0},
                "hygiene": {
                    "empress_faults": 0,
                    "empress_warnings": 0,
                    "opponent_faults": 0,
                    "opponent_warnings": 0,
                    "invalid_commands": 0,
                },
            }

        raw = {
            "seeds_count": 2,
            "results": [
                {"engine": "empress_v3", "opponent": "cr005", "profile": "gold", "metrics": _metric()},
                {"engine": "empress_v3", "opponent": "cr005", "profile": "converged", "metrics": _metric()},
                {"engine": "empress_v2", "opponent": "cr005", "profile": "gold", "metrics": _metric()},
                {"engine": "empress_v2", "opponent": "cr005", "profile": "converged", "metrics": _metric()},
            ],
        }
        with tempfile.TemporaryDirectory(prefix="cr010-w3-emp-notes-") as tmp:
            custom_seeds = Path(tmp) / "custom_two.seeds"
            custom_seeds.write_text("12345 67890\n", encoding="utf-8")
            payload = mod.add_metadata(raw, custom_seeds)
            joined = " ".join(payload["metadata"]["notes"])
            self.assertIn("custom_two.seeds", joined)
            self.assertIn("2 layouts", joined)
            self.assertNotIn("48 layouts", joined)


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
        cr009 = controls["cr009"]
        self.assertEqual(audit["manifest"]["schema"], "cr010-wave3-dependency-manifest-v3")
        self.assertEqual(cr007["verdict"], "HOLD")
        self.assertIn("enemy_hp", cr007["failed_gates"])
        self.assertFalse(cr007["gates"]["enemy_hp"])
        self.assertEqual(cr008["verdict"], "HOLD")
        self.assertIn("late_knights", cr008["failed_gates"])
        self.assertFalse(cr008["gates"]["late_knights"])
        self.assertEqual(cr009["verdict"], "HOLD")
        self.assertIn("survival", cr009["failed_gates"])
        self.assertFalse(cr009["gates"]["survival"])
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
