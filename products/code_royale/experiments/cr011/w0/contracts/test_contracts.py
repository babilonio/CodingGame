#!/usr/bin/env python3
"""CR-011 Wave 0 contract regression tests.

Run from the repository root:
    python3 -m unittest -v \
      products/code_royale/experiments/cr011/w0/contracts/test_contracts.py
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import latency_runner  # noqa: E402
import matrix_contract as mc  # noqa: E402
import splits  # noqa: E402


SMALL_PANEL = ["empress"]
SMALL_REFS: list[str] = []
SMALL_PROFILES = ["gold"]
SMALL_SEATS = [0]
SMALL_SEEDS = [188919497, 443557112, 615184768]


def _base_row(key) -> dict:
    seed, seat, axis, opponent, profile = key
    return {
        "seed": seed,
        "seat": seat,
        "axis": axis,
        "opponent": opponent,
        "profile": profile,
        "turns": 250,
        "own_hp": 10,
        "enemy_hp": 0,
        "score": 1.0,
        "early": 0,
        "late": 0,
        "late_k": 0,
        "late_requests": 0,
        "knights": 0,
        "giants": 0,
        "archers": 0,
        "orders": 0,
        "batches": 0,
        "gold": 0,
        "hits": 0,
        "giant_tower_hits": 0,
        "builds_mine": 0,
        "builds_tower": 0,
        "builds_bar_k": 0,
        "builds_bar_g": 0,
        "repairs": 0,
        "travels": 0,
        "idle_cash_turns": 0,
        "cand_warnings": 0,
        "cand_faults": 0,
        "opp_warnings": 0,
        "opp_faults": 0,
    }


def _rows(
    seeds,
    *,
    panel=None,
    axis2_refs=None,
    profiles=None,
    seats=None,
    transform=None,
):
    panel = SMALL_PANEL if panel is None else panel
    axis2_refs = SMALL_REFS if axis2_refs is None else axis2_refs
    profiles = SMALL_PROFILES if profiles is None else profiles
    seats = SMALL_SEATS if seats is None else seats
    keys = sorted(
        mc.expected_keys(
            seeds,
            panel=panel,
            axis2_refs=axis2_refs,
            profiles=profiles,
            seats=seats,
        )
    )
    rows = []
    for key in keys:
        row = _base_row(key)
        if transform is not None:
            updated = transform(key, row)
            if updated is not None:
                row.update(updated)
        rows.append(row)
    return rows


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class MatrixContractTests(unittest.TestCase):
    def test_duplicate_48bit_seeds_rejected(self):
        with tempfile.TemporaryDirectory(prefix="cr011-seeds-") as tmp:
            path = Path(tmp) / "dup48.seeds"
            path.write_text("188919497 281475165630153\n", encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                mc.load_seeds(path)
            self.assertIn("duplicate effective 48-bit seed", str(ctx.exception))
            path.write_text("42 42\n", encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                mc.load_seeds(path)
            self.assertIn("duplicate seed", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            mc.validate_matrix(
                _rows([188919497, 281475165630153], panel=["empress"],
                      axis2_refs=[], profiles=["gold"], seats=[0]),
                [188919497, 281475165630153],
                panel=["empress"],
                axis2_refs=[],
                profiles=["gold"],
                seats=[0],
            )
        self.assertIn("duplicate effective 48-bit layouts", str(ctx.exception))

    def test_corrupt_cache_sidecar_and_impossible_rows_rejected(self):
        seeds = SMALL_SEEDS
        rows = _rows(seeds)
        manifest_sha = "a" * 64
        other_manifest_sha = "b" * 64
        with tempfile.TemporaryDirectory(prefix="cr011-cache-") as tmp:
            tmp_path = Path(tmp)
            cache = tmp_path / "baseline_rows_test.csv"
            mc.write_matrix_cache(cache, rows, manifest_sha)
            loaded = mc.validate_cached_matrix(
                cache,
                manifest_sha,
                seeds,
                panel=SMALL_PANEL,
                axis2_refs=[],
                profiles=SMALL_PROFILES,
                seats=SMALL_SEATS,
            )
            self.assertEqual(len(loaded), len(rows))

            # Missing sidecar.
            sidecar = mc.cache_digest_path(cache)
            sidecar.unlink()
            with self.assertRaises(ValueError) as ctx:
                mc.validate_cached_matrix(
                    cache,
                    manifest_sha,
                    seeds,
                    panel=SMALL_PANEL,
                    axis2_refs=[],
                    profiles=SMALL_PROFILES,
                    seats=SMALL_SEATS,
                )
            self.assertIn("missing baseline cache digest sidecar", str(ctx.exception))

            # Corrupt sidecar JSON.
            sidecar.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                mc.validate_cached_matrix(
                    cache,
                    manifest_sha,
                    seeds,
                    panel=SMALL_PANEL,
                    axis2_refs=[],
                    profiles=SMALL_PROFILES,
                    seats=SMALL_SEATS,
                )
            self.assertIn("corrupt baseline cache digest sidecar", str(ctx.exception))

            # Valid cache again, then manifest mismatch.
            mc.write_matrix_cache(cache, rows, manifest_sha)
            with self.assertRaises(ValueError) as ctx:
                mc.validate_cached_matrix(cache, other_manifest_sha, seeds)
            self.assertIn("manifest digest mismatch", str(ctx.exception))

            # Tampered CSV with stale sidecar.
            good_bytes = cache.read_bytes()
            cache.write_bytes(good_bytes + b"\n")
            with self.assertRaises(ValueError) as ctx:
                mc.validate_cached_matrix(
                    cache,
                    manifest_sha,
                    seeds,
                    panel=SMALL_PANEL,
                    axis2_refs=[],
                    profiles=SMALL_PROFILES,
                    seats=SMALL_SEATS,
                )
            self.assertIn("CSV digest mismatch", str(ctx.exception))

            # Terminally corrupted row with a matching sidecar: semantics must
            # still reject (score vs HP contradiction).
            bad_rows = [dict(r) for r in rows]
            bad_rows[0]["own_hp"] = 20
            bad_rows[0]["enemy_hp"] = 10
            bad_rows[0]["score"] = 0.0
            bad_bytes = mc.rows_to_csv(bad_rows).encode("utf-8")
            cache.write_bytes(bad_bytes)
            mc.write_cache_digest(cache, bad_bytes, manifest_sha)
            with self.assertRaises(ValueError) as ctx:
                mc.validate_cached_matrix(
                    cache,
                    manifest_sha,
                    seeds,
                    panel=SMALL_PANEL,
                    axis2_refs=[],
                    profiles=SMALL_PROFILES,
                    seats=SMALL_SEATS,
                )
            self.assertIn("contradicts own_hp=20", str(ctx.exception))

            # Physically impossible turns=0 row signed with valid digest.
            impossible_rows = [dict(r) for r in rows]
            impossible_rows[0]["turns"] = 0
            impossible_bytes = mc.rows_to_csv(impossible_rows).encode("utf-8")
            cache.write_bytes(impossible_bytes)
            mc.write_cache_digest(cache, impossible_bytes, manifest_sha)
            with self.assertRaises(ValueError) as ctx:
                mc.validate_cached_matrix(
                    cache,
                    manifest_sha,
                    seeds,
                    panel=SMALL_PANEL,
                    axis2_refs=[],
                    profiles=SMALL_PROFILES,
                    seats=SMALL_SEATS,
                )
            self.assertIn("turns=0", str(ctx.exception))

            # Non-canonical score token rejected by parser even if bytes signed.
            header, first_line, *rest = mc.rows_to_csv(rows).splitlines()
            fields = first_line.split(",")
            fields[mc.ARENA_FIELDS.index("score")] = "1.0"
            bad_csv = "\n".join([header, ",".join(fields), *rest]) + "\n"
            with self.assertRaises(ValueError) as ctx:
                mc.parse_rows(bad_csv)
            self.assertIn("non-canonical score", str(ctx.exception))

            # Missing required row with a matching sidecar: exact-key check.
            missing_bytes = mc.rows_to_csv(rows[1:]).encode("utf-8")
            cache.write_bytes(missing_bytes)
            mc.write_cache_digest(cache, missing_bytes, manifest_sha)
            with self.assertRaises(ValueError) as ctx:
                mc.validate_cached_matrix(
                    cache,
                    manifest_sha,
                    seeds,
                    panel=SMALL_PANEL,
                    axis2_refs=[],
                    profiles=SMALL_PROFILES,
                    seats=SMALL_SEATS,
                )
            self.assertIn("matrix key mismatch", str(ctx.exception))

    def test_impossible_row_physics_cases_rejected(self):
        seed = SMALL_SEEDS[0]
        valid = _base_row((seed, 0, 1, "empress", "gold"))
        mc.validate_row_semantics(valid, "valid")
        cases = [
            ({"turns": 0}, "turns=0"),
            ({"own_hp": 1000, "enemy_hp": 0, "score": 1.0}, "own_hp"),
            ({"own_hp": 0, "enemy_hp": 1000, "score": 0.0, "late": 1}, "enemy_hp"),
            ({"batches": 500}, "batches=500"),
            (
                {"turns": 250, "knights": 1, "orders": 1, "late_k": 1,
                 "late_requests": 0},
                "late_requests=0",
            ),
            ({"repairs": 999}, "queen_actions"),
            ({"builds_mine": 1, "gold": 999999, "turns": 10, "late": 0}, "exceeds"),
        ]
        for patch, needle in cases:
            row = dict(valid)
            row.update(patch)
            with self.assertRaises(ValueError, msg=f"case={patch}") as ctx:
                mc.validate_row_semantics(row, "impossible")
            self.assertIn(needle, str(ctx.exception))

    def test_exact_key_matrix_and_required_groups(self):
        seeds = SMALL_SEEDS
        rows = _rows(seeds)
        layout = dict(
            panel=SMALL_PANEL,
            axis2_refs=[],
            profiles=SMALL_PROFILES,
            seats=SMALL_SEATS,
        )
        validated = mc.validate_matrix(rows, seeds, **layout)
        self.assertEqual(len(validated), len(rows))
        with self.assertRaises(ValueError) as ctx:
            mc.validate_matrix(rows[1:], seeds, **layout)
        self.assertIn("matrix key mismatch", str(ctx.exception))
        mc.validate_required_groups(rows, **layout)
        with self.assertRaises(ValueError) as ctx:
            mc.validate_required_groups(rows[1:], **layout)
        self.assertIn("required group empty (zero denominator)", str(ctx.exception))
        # Zero/negative denominator fails closed in CI comparisons.
        self.assertFalse(
            mc.ci_lower_meets_exact({"lower_half_points": 1, "denominator": 0})
        )
        self.assertFalse(
            mc.ci_lower_meets_exact({"lower_half_points": True, "denominator": 2})
        )
        self.assertFalse(mc.ci_lower_meets_exact(None))

    def test_float_zero_ci_fails_closed(self):
        seeds = SMALL_SEEDS
        base_rows = _rows(seeds)
        cand_rows = _rows(seeds)
        ci = mc.bootstrap_ci_exact(cand_rows, base_rows, seeds)
        self.assertIsNotNone(ci)
        self.assertEqual(ci["lower_half_points"], 0)
        self.assertEqual(ci["lower_pp"], 0.0)
        self.assertFalse(mc.ci_lower_positive_exact(ci))
        # Even a forged tiny-positive float cannot override exact integer data.
        forged = dict(ci)
        forged["lower_pp"] = 4.470348358154297e-16
        self.assertFalse(mc.ci_lower_positive_exact(forged))
        gate = mc.gain_gate_exact(
            cand_rows,
            base_rows,
            seeds,
            min_gain_pp=0,
            ci_lower_min_pp=0,
            ci_lower_strict=True,
        )
        self.assertFalse(gate["passed"])
        self.assertTrue(gate["gain_ok"])
        self.assertFalse(gate["ci_ok"])
        self.assertFalse(gate["fail_closed"])
        # Missing CI fails closed.
        failed = mc.gain_gate_exact(
            [],
            [],
            seeds,
            min_gain_pp=0,
            ci_lower_min_pp=0,
            ci_lower_strict=True,
        )
        self.assertFalse(failed["passed"])
        self.assertTrue(failed["fail_closed"])

    def test_integer_half_point_gain_gate_exact(self):
        seeds = [1000000 + i for i in range(4)]
        base_draw = []
        cand_win = []
        keys = sorted(
            mc.expected_keys(
                seeds,
                panel=SMALL_PANEL,
                axis2_refs=[],
                profiles=SMALL_PROFILES,
                seats=SMALL_SEATS,
            )
        )
        for key in keys:
            base = _base_row(key)
            base.update({"own_hp": 10, "enemy_hp": 10, "score": 0.5})
            base_draw.append(base)
            cand = dict(base)
            cand.update({"own_hp": 20, "enemy_hp": 10, "score": 1.0})
            cand_win.append(cand)
        gate = mc.gain_gate_exact(
            cand_win,
            base_draw,
            seeds,
            min_gain_pp=50.0,
            ci_lower_min_pp=50.0,
            ci_lower_strict=False,
        )
        self.assertTrue(gate["passed"], gate)
        self.assertEqual(gate["gain_half_points_sum"], 4)
        self.assertEqual(gate["denominator"], 8)
        self.assertEqual(gate["gain_pp"], 50.0)

    def test_transitive_manifest_flags_and_include_mutation(self):
        build_root = mc.ROOT / "build" / "cr011" / "w0" / "contracts"
        build_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="matrix-manifest-", dir=build_root
        ) as build_tmp, tempfile.TemporaryDirectory(
            prefix="cr011-manifest-src-"
        ) as tmp:
            tmp_path = Path(tmp)
            build_dir = Path(build_tmp)
            policy = tmp_path / "policy.hpp"
            policy_o0 = tmp_path / "policy_o0.hpp"
            wrapper = tmp_path / "wrapper.cpp"
            policy.write_text(
                "#define POLICY_VALUE 0\n", encoding="utf-8"
            )
            policy_o0.write_text(
                "#define POLICY_VALUE 10\n", encoding="utf-8"
            )
            wrapper.write_text(
                "#ifdef __OPTIMIZE__\n"
                '#include "policy.hpp"\n'
                "#else\n"
                '#include "policy_o0.hpp"\n'
                "#endif\n"
                "#ifdef EXTRA_DEF\n"
                "#define EXTRA_VALUE 100\n"
                "#else\n"
                "#define EXTRA_VALUE 0\n"
                "#endif\n"
                "#include <iostream>\n"
                "int main(){ std::cout << (POLICY_VALUE + EXTRA_VALUE) << '\\n'; }\n",
                encoding="utf-8",
            )
            spec_o2 = mc.CompileSpec(source=wrapper, tag="manif")
            m_o2 = mc.dependency_manifest_for(spec_o2)
            paths_o2 = {entry["path"] for entry in m_o2["files"]}
            self.assertTrue(any(p.endswith("policy.hpp") for p in paths_o2))
            self.assertFalse(any(p.endswith("policy_o0.hpp") for p in paths_o2))
            b_o2 = mc.compile_spec(spec_o2, m_o2, build_dir=build_dir)

            cxx_o0 = tuple("-O0" if flag == "-O2" else flag for flag in mc.CXX)
            spec_o0 = mc.CompileSpec(
                source=wrapper, cxx=cxx_o0, tag="manif"
            )
            m_o0 = mc.dependency_manifest_for(spec_o0)
            self.assertNotEqual(m_o2["sha256"], m_o0["sha256"])
            paths_o0 = {entry["path"] for entry in m_o0["files"]}
            self.assertTrue(any(p.endswith("policy_o0.hpp") for p in paths_o0))
            b_o0 = mc.compile_spec(spec_o0, m_o0, build_dir=build_dir)
            self.assertNotEqual(b_o2, b_o0)

            spec_def = mc.CompileSpec(
                source=wrapper, defines=("-DEXTRA_DEF",), tag="manif"
            )
            m_def = mc.dependency_manifest_for(spec_def)
            self.assertNotEqual(m_o2["sha256"], m_def["sha256"])
            b_def = mc.compile_spec(spec_def, m_def, build_dir=build_dir)
            self.assertNotEqual(b_o2, b_def)

            # Mutating a transitively included header must change manifest and
            # binary cache key even though wrapper.cpp is unchanged.
            wrapper_before = wrapper.read_bytes()
            policy.write_text(
                "#define POLICY_VALUE 7\n", encoding="utf-8"
            )
            self.assertEqual(wrapper.read_bytes(), wrapper_before)
            m_mut = mc.dependency_manifest_for(spec_o2)
            self.assertNotEqual(m_o2["sha256"], m_mut["sha256"])
            b_mut = mc.compile_spec(spec_o2, m_mut, build_dir=build_dir)
            self.assertNotEqual(b_o2, b_mut)


class SplitLedgerTests(unittest.TestCase):
    def _assert_balanced(self, seeds):
        self.assertEqual(len(seeds), 96)
        self.assertEqual(len({mc.effective_seed_48(s) for s in seeds}), 96)
        counts = Counter(mc.hp_for_seed(s) for s in seeds)
        self.assertEqual(
            counts,
            Counter({hp: 6 for hp in range(25, 101, 5)}),
        )

    def test_splits_balance_and_zero_overlap_with_all_prior(self):
        calibration = mc.load_seeds(HERE / "calibration.seeds", expected_layouts=96)
        dev = mc.load_seeds(HERE / "dev.seeds", expected_layouts=96)
        self._assert_balanced(calibration)
        self._assert_balanced(dev)
        cal_eff = {mc.effective_seed_48(s) for s in calibration}
        dev_eff = {mc.effective_seed_48(s) for s in dev}
        self.assertFalse(cal_eff & dev_eff)

        entries, excluded_eff, _ = splits.collect_exclusion(None)
        self.assertGreaterEqual(len(excluded_eff), 1000)
        self.assertFalse(cal_eff & excluded_eff)
        self.assertFalse(dev_eff & excluded_eff)

        cr010_holdout = {
            mc.effective_seed_48(int(tok))
            for tok in (mc.ROOT / "products/code_royale/experiments/cr010/holdout.seeds")
            .read_text(encoding="utf-8")
            .split()
        }
        self.assertTrue(cr010_holdout <= excluded_eff)
        self.assertFalse(cal_eff & cr010_holdout)
        self.assertFalse(dev_eff & cr010_holdout)

        # Ledger records only public names/hashes and aggregate count; no
        # private paths/filenames/seeds.
        ledger_text = (HERE / "spent_splits.json").read_text(encoding="utf-8")
        ledger = json.loads(ledger_text)
        self.assertNotIn("/home/", ledger_text)
        self.assertNotIn("/Users/", ledger_text)
        self.assertNotIn("runs_dir", ledger_text)
        self.assertNotIn("code_royale/runs", ledger_text)
        self.assertGreaterEqual(ledger["excluded_unique_effective48"], 1240)
        names = {entry["name"] for entry in ledger["spent_splits"]}
        for required in (
            "cr005/development",
            "cr005/holdout",
            "cr006/dev",
            "cr006/holdout",
            "cr007/dev",
            "cr007/holdout",
            "cr008/dev",
            "cr008/holdout",
            "cr009/dev",
            "cr009/holdout",
            "cr009/live_and_diag",
            "cr010/holdout",
            "git:HEAD",
            "git:ab8f1f8",
        ):
            self.assertIn(required, names)
        allocated = {e["name"]: e for e in ledger["allocated_splits"]}
        self.assertEqual(allocated["cr011/calibration"]["layouts"], 96)
        self.assertEqual(allocated["cr011/dev"]["layouts"], 96)
        reserved = {e["name"]: e for e in ledger["reserved_splits"]}
        self.assertEqual(reserved["cr011/validation"]["layouts"], 160)
        self.assertEqual(reserved["cr011/final_qualification"]["layouts"], 480)
        self.assertEqual(reserved["cr011/validation"]["status"], "reserved_unopened")
        self.assertEqual(
            reserved["cr011/final_qualification"]["status"], "reserved_unopened"
        )
        self.assertFalse((HERE / "validation.seeds").exists())
        self.assertFalse((HERE / "final_qualification.seeds").exists())

        # Splits manifest hashes match committed files.
        manifest = {}
        for line in (HERE / "splits.sha256").read_text(encoding="utf-8").splitlines():
            digest, name = line.split()
            manifest[name] = digest
        for name in ("calibration.seeds", "dev.seeds", "spent_splits.json"):
            self.assertIn(name, manifest)
            self.assertEqual(manifest[name], _sha(HERE / name))
        # The ledger's allocated hashes match the sorted effective identities.
        for name, seeds in (("cr011/calibration", calibration), ("cr011/dev", dev)):
            expected_eff = splits._sha256_seed_list(
                {mc.effective_seed_48(s) for s in seeds}
            )
            self.assertEqual(
                allocated[name]["effective48_sha256"], expected_eff
            )

    def test_splits_source_has_no_hardcoded_private_paths(self):
        text = (HERE / "splits.py").read_text(encoding="utf-8")
        self.assertNotIn("/home/", text)
        self.assertNotIn("/Users/", text)

    def test_splits_deterministic_repeat_run(self):
        with tempfile.TemporaryDirectory(prefix="cr011-repeat-") as tmp:
            tmp_path = Path(tmp)
            out_a = tmp_path / "a"
            out_b = tmp_path / "b"
            summary_a = splits.write_outputs(out_a)
            summary_b = splits.write_outputs(out_b)
            self.assertEqual(summary_a, summary_b)
            for name in (
                "calibration.seeds",
                "dev.seeds",
                "spent_splits.json",
                "splits.sha256",
            ):
                self.assertEqual(
                    (out_a / name).read_bytes(), (out_b / name).read_bytes()
                )


class LatencyRunnerTests(unittest.TestCase):
    def test_latency_runner_cr005_and_cr010(self):
        sources = {
            "cr005": (
                mc.ROOT / "products/code_royale/releases/42109365.cpp",
                "cr011_cr005",
            ),
            "cr010": (
                mc.ROOT / "products/code_royale/experiments/cr010/candidate.cpp",
                "cr011_cr010",
            ),
        }
        for label, (source, namespace) in sources.items():
            result = latency_runner.run_latency(
                source,
                label=label,
                adapter_namespace=namespace,
                turns_per_scenario=4,
            )
            self.assertTrue(result["equivalence"])
            self.assertTrue(result["source_size_ok"])
            self.assertEqual(result["grammar_checks"], 12)
            self.assertEqual(result["per_turn"]["n"], 9)
            self.assertLess(result["source_bytes"], 100_000)
            self.assertLess(result["turn0_ms"], 1000.0)
            self.assertLess(result["per_turn"]["max"], 50.0)
            self.assertTrue(result["limits"]["all_ok"])


if __name__ == "__main__":
    unittest.main()
