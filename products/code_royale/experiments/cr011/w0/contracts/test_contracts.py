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
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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
    hp = mc.hp_for_seed(seed)
    return {
        "seed": seed,
        "seat": seat,
        "axis": axis,
        "opponent": opponent,
        "profile": profile,
        "turns": 250,
        "own_hp": hp,
        "enemy_hp": hp,
        "score": 0.5,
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
            ({"builds_mine": 1, "gold": 999999}, "exceeds"),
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

    def test_p1_3_schema_bounds_shared_between_memory_and_csv(self):
        seed = SMALL_SEEDS[0]
        valid = _base_row((seed, 0, 1, "empress", "gold"))
        mc.validate_row_semantics(valid, "valid")
        cases = [
            ({"opp_warnings": -1}, "opp_warnings"),
            ({"cand_warnings": -1}, "cand_warnings"),
            ({"cand_faults": 9}, "cand_faults"),
            ({"opp_faults": -1}, "opp_faults"),
            ({"early": 2}, "early"),
            ({"late": -1}, "late"),
            ({"seat": 2}, "seat"),
            ({"axis": 3}, "axis"),
            ({"profile": "bogus"}, "profile"),
            ({"turns": -1}, "turns"),
        ]
        for patch, field in cases:
            row = dict(valid)
            row.update(patch)
            with self.assertRaises(ValueError, msg=f"memory case={patch}") as ctx:
                mc.validate_row_semantics(row, "memory")
            self.assertIn(field, str(ctx.exception))
            with self.assertRaises(ValueError, msg=f"csv case={patch}") as ctx:
                mc.parse_rows(mc.rows_to_csv([row]))
            self.assertIn(field, str(ctx.exception))
            with self.assertRaises(ValueError, msg=f"matrix case={patch}"):
                mc.validate_matrix(
                    [row],
                    [seed],
                    panel=["empress"],
                    axis2_refs=[],
                    profiles=["gold"],
                    seats=[0],
                )

    def test_p1_3_empty_expected_matrix_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            mc.validate_matrix([], [1], profiles=[])
        self.assertIn("empty expected matrix", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            mc.validate_matrix([], [1], panel=[], axis2_refs=[])
        self.assertIn("empty expected matrix", str(ctx.exception))
        with self.assertRaises(ValueError):
            mc.validate_required_groups([], profiles=[])

    def test_p1_3_causal_production_and_combat_invariants(self):
        seed = SMALL_SEEDS[0]
        base = _base_row((seed, 0, 1, "empress", "gold"))
        hp = mc.hp_for_seed(seed)

        def assert_rejected(row, needle):
            with self.assertRaises(ValueError) as ctx:
                mc.validate_row_semantics(dict(row), "in-memory")
            self.assertIn(needle, str(ctx.exception))
            parsed = mc.parse_rows(mc.rows_to_csv([row]))
            with self.assertRaises(ValueError) as csv_ctx:
                mc.validate_row_semantics(parsed[0], "csv-roundtrip")
            self.assertIn(needle, str(csv_ctx.exception))

        # (1) turns=1 with enemy_hp=0 and zero combat/faults.
        row1 = dict(base)
        row1.update(
            {
                "turns": 1,
                "own_hp": hp,
                "enemy_hp": 0,
                "score": 1.0,
                "early": 0,
                "late": 0,
            }
        )
        assert_rejected(row1, "turns=1<2")

        # (2) purchased/spawned Knight batch without any Knight barracks.
        row2 = dict(base)
        row2.update(
            {
                "knights": 4,
                "orders": 4,
                "batches": 1,
                "builds_mine": 2,
                "gold": 220,
                "builds_bar_k": 0,
            }
        )
        assert_rejected(row2, "builds_bar_k")
        valid_knight = dict(row2)
        valid_knight["builds_bar_k"] = 1
        mc.validate_row_semantics(valid_knight, "valid-knight-production")

        # (3) hits > 0 while enemy_hp == start_hp (non-fault).
        row3 = dict(base)
        row3.update(
            {
                "knights": 4,
                "orders": 4,
                "batches": 1,
                "builds_mine": 2,
                "gold": 220,
                "builds_bar_k": 1,
                "hits": 1,
            }
        )
        assert_rejected(row3, "contradicts enemy_hp")
        valid_hit = dict(row3)
        valid_hit.update(
            {
                "own_hp": hp,
                "enemy_hp": hp - 1,
                "score": 1.0,
            }
        )
        mc.validate_row_semantics(valid_hit, "valid-hit-damage")

        # Additional causal guard: enemy damage needs a damage source.
        row4 = dict(base)
        row4.update({"enemy_hp": hp - 1, "score": 1.0})
        assert_rejected(row4, "without hits or tower damage source")

    def test_p1_4_compiler_env_sanitized_in_manifest_and_compile(self):
        build_root = mc.ROOT / "build" / "cr011" / "w0" / "contracts"
        build_root.mkdir(parents=True, exist_ok=True)
        for env_name in ("CPATH", "CPLUS_INCLUDE_PATH"):
            with self.subTest(env_name=env_name):
                with tempfile.TemporaryDirectory(
                    prefix="cr011-env-build-", dir=build_root
                ) as btmp, tempfile.TemporaryDirectory(
                    prefix="cr011-env-src-"
                ) as stmp:
                    stmp_path = Path(stmp)
                    inc = stmp_path / "inc"
                    inc.mkdir()
                    header = inc / "ambient_policy.hpp"
                    header.write_text(
                        "#define POLICY_VALUE 42\n", encoding="utf-8"
                    )
                    wrapper = stmp_path / "wrapper.cpp"
                    wrapper.write_text(
                        "#if defined(__has_include)\n"
                        "# if __has_include(<ambient_policy.hpp>)\n"
                        "#  include <ambient_policy.hpp>\n"
                        "#  define AMBIENT_VALUE POLICY_VALUE\n"
                        "# else\n"
                        "#  define AMBIENT_VALUE 0\n"
                        "# endif\n"
                        "#else\n"
                        "# define AMBIENT_VALUE 0\n"
                        "#endif\n"
                        "#include <iostream>\n"
                        "int main(){ std::cout << AMBIENT_VALUE << '\\n'; }\n",
                        encoding="utf-8",
                    )
                    old = os.environ.get(env_name)
                    try:
                        os.environ[env_name] = str(inc)
                        spec = mc.CompileSpec(source=wrapper, tag="envpolicy")
                        manifest = mc.dependency_manifest_for(spec)
                        self.assertEqual(
                            manifest["sanitized_env_vars"],
                            list(mc.SANITIZED_COMPILER_ENV_VARS),
                        )
                        self.assertEqual(
                            manifest["config"]["sanitized_env_vars"],
                            list(mc.SANITIZED_COMPILER_ENV_VARS),
                        )
                        paths = {
                            entry["path"] for entry in manifest["files"]
                        }
                        self.assertFalse(
                            any(
                                p.endswith("ambient_policy.hpp") for p in paths
                            )
                        )
                        binary = mc.compile_spec(
                            spec, manifest, build_dir=Path(btmp)
                        )
                        first = subprocess.run(
                            [str(binary)],
                            capture_output=True,
                            text=True,
                            check=True,
                        )
                        self.assertEqual(first.stdout, "0\n")

                        # Mutate the ambient-environment header: manifest and
                        # cached binary must stay unchanged.
                        header.write_text(
                            "#define POLICY_VALUE 7\n", encoding="utf-8"
                        )
                        manifest2 = mc.dependency_manifest_for(spec)
                        self.assertEqual(manifest["sha256"], manifest2["sha256"])
                        binary2 = mc.compile_spec(
                            spec, manifest2, build_dir=Path(btmp)
                        )
                        self.assertEqual(binary, binary2)
                        second = subprocess.run(
                            [str(binary2)],
                            capture_output=True,
                            text=True,
                            check=True,
                        )
                        self.assertEqual(second.stdout, "0\n")
                    finally:
                        if old is None:
                            os.environ.pop(env_name, None)
                        else:
                            os.environ[env_name] = old

    def test_p1_4_binary_sidecar_rejects_corrupt_cached_executable(self):
        build_root = mc.ROOT / "build" / "cr011" / "w0" / "contracts"
        build_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="cr011-bin-sidecar-", dir=build_root
        ) as btmp, tempfile.TemporaryDirectory(
            prefix="cr011-bin-src-"
        ) as stmp:
            stmp_path = Path(stmp)
            wrapper = stmp_path / "tiny.cpp"
            wrapper.write_text(
                "#include <iostream>\n"
                "int main(){ std::cout << 11 << '\\n'; }\n",
                encoding="utf-8",
            )
            spec = mc.CompileSpec(source=wrapper, tag="binsha")
            manifest = mc.dependency_manifest_for(spec)
            build_dir = Path(btmp)
            binary = mc.compile_spec(spec, manifest, build_dir=build_dir)
            sidecar = mc.binary_digest_path(binary)
            self.assertTrue(sidecar.is_file())
            self.assertRegex(
                sidecar.read_text(encoding="utf-8").strip(),
                r"^[0-9a-f]{64}$",
            )
            self.assertTrue(mc.verify_binary_digest(binary))

            def run_binary():
                return subprocess.run(
                    [str(binary)],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout

            self.assertEqual(run_binary(), "11\n")

            # 0-byte truncated cached executable with the old valid sidecar.
            binary.write_bytes(b"")
            self.assertFalse(mc.verify_binary_digest(binary))
            rebuilt = mc.compile_spec(spec, manifest, build_dir=build_dir)
            self.assertEqual(rebuilt, binary)
            self.assertGreater(binary.stat().st_size, 0)
            self.assertTrue(mc.verify_binary_digest(binary))
            self.assertEqual(run_binary(), "11\n")

            # Partially truncated executable (SHA-256 mismatch).
            data = binary.read_bytes()
            binary.write_bytes(data[:-1])
            self.assertFalse(mc.verify_binary_digest(binary))
            rebuilt = mc.compile_spec(spec, manifest, build_dir=build_dir)
            self.assertEqual(rebuilt, binary)
            self.assertEqual(run_binary(), "11\n")

            # Mismatched sidecar digest.
            sidecar.write_text("0" * 64 + "\n", encoding="utf-8")
            self.assertFalse(mc.verify_binary_digest(binary))
            rebuilt = mc.compile_spec(spec, manifest, build_dir=build_dir)
            self.assertEqual(rebuilt, binary)
            self.assertTrue(mc.verify_binary_digest(binary))
            self.assertEqual(run_binary(), "11\n")

            # Missing sidecar.
            sidecar.unlink()
            self.assertFalse(mc.verify_binary_digest(binary))
            rebuilt = mc.compile_spec(spec, manifest, build_dir=build_dir)
            self.assertEqual(rebuilt, binary)
            self.assertTrue(mc.verify_binary_digest(binary))
            self.assertEqual(run_binary(), "11\n")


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

    def test_p2_8_private_scan_rejects_oversized_unreadable_and_parses_signed(self):
        with tempfile.TemporaryDirectory(prefix="cr011-scan-") as tmp:
            tmp_path = Path(tmp)
            data = tmp_path / "data.txt"
            payload = (
                b'"seed": -123456789 '
                + b"seed="
                + b"-42 "
                + b"seed="
                + b"+987654321"
            )
            data.write_bytes(payload)
            self.assertEqual(
                splits.scan_runs_dir(tmp_path),
                {-123456789, -42, 987654321},
            )

            # Oversized (>5 MiB) file must raise, not be skipped.
            big = tmp_path / "big.bin"
            with big.open("wb") as handle:
                handle.truncate(splits.MAX_PRIVATE_SCAN_BYTES + 1)
            with self.assertRaises(ValueError) as ctx:
                splits.scan_runs_dir(tmp_path)
            self.assertIn("5 MiB", str(ctx.exception))
            big.unlink()

            # Unreadable file must raise, not be skipped.
            with mock.patch.object(
                Path, "read_bytes", side_effect=PermissionError("denied")
            ):
                with self.assertRaises(ValueError) as ctx:
                    splits.scan_runs_dir(tmp_path)
            self.assertIn("cannot read private scan file", str(ctx.exception))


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

    def test_p2_7_trailing_stdout_bytes_at_exit_rejected(self):
        source = mc.ROOT / "products/code_royale/releases/42109365.cpp"
        text = source.read_text(encoding="utf-8")
        needle = (
            "        cout<<orders.first<<'\\n'<<orders.second<<endl;\n"
            "    }\n"
            "}"
        )
        self.assertIn(needle, text)
        replaced = (
            "        cout<<orders.first<<'\\n'<<orders.second<<endl;\n"
            "    }\n"
            '    cout<<"EXTRA\\n";\n'
            "}"
        )
        modified = text.replace(needle, replaced, 1)
        with tempfile.TemporaryDirectory(prefix="cr011-trailing-") as tmp:
            tmp_path = Path(tmp)
            extra_source = tmp_path / "standalone_extra.cpp"
            extra_source.write_text(modified, encoding="utf-8")
            with self.assertRaises(RuntimeError) as ctx:
                latency_runner.run_latency(
                    extra_source,
                    label="trailing_extra",
                    adapter_namespace="cr011_cr005",
                    turns_per_scenario=2,
                    build_dir=tmp_path / "build",
                )
            self.assertIn("trailing stdout", str(ctx.exception))
            self.assertIn("EXTRA", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
