"""Offline adversarial checks using only synthetic rows and disposable binaries."""
from contextlib import redirect_stdout, redirect_stderr
import csv
from fractions import Fraction
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from factory import arena
from factory.interactive import InteractionError


class TemporaryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cli(self, *args, status=0):
        stream = io.StringIO()
        with redirect_stdout(stream):
            self.assertEqual(arena.main(list(map(str, args))), status)
        return json.loads(stream.getvalue())


class Splits(TemporaryTest):
    def test_mask_and_exclusion(self):
        alias = 1 << 48
        self.assertEqual(arena.canonicalize_seed(-1, 48), alias - 1)
        self.assertEqual(arena.canonicalize_seed(alias), alias)
        registry = arena.SplitRegistry(bits=48)
        for plan in ({"a": [3, alias + 3]}, {"a": [3], "b": [alias + 3]}, {"a": [True]},
                     {"a": []}, {}, {"a": [alias + 7]}):
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                arena.verify_splits(plan, registry=registry, excluded=[7])
        registry = arena.SplitRegistry(canonicalizer=abs)
        with self.assertRaises(ValueError):
            registry.register("dev", [-2, 2])

    def test_spent_ledger_and_cli(self):
        path = self.root / "spent_splits.json"
        registry = arena.SplitRegistry(path, bits=48)
        other = arena.SplitRegistry(path, bits=48)
        entry = registry.register("dev", [2**48 + 11, 12])
        self.assertNotEqual(entry["canonical_sha256"], entry["raw_sha256"])
        self.assertNotIn(str(2**48 + 11), path.read_text())
        with self.assertRaises(ValueError):
            arena.verify_splits({"audit": [11]}, registry=other)
        for check in (other, arena.SplitRegistry(path, bits=48)):
            with self.assertRaises(ValueError):
                check.register("audit", [13, 11])
        with self.assertRaises(ValueError):
            arena.SplitRegistry(path)
        plan = self.root / "proposal"
        plan.write_text(json.dumps({"splits": {"audit": [14, 15]}, "bits": 48,
                                    "counts": {"a": 1, "b": 1}, "strata": {"14": "a", "15": "b"}}))
        self.assertEqual(self.cli("verify-splits", plan, "--ledger", path), {"verified": 1})
        data = json.loads(path.read_bytes())
        data["splits"]["dev"]["members"].pop()
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            arena.SplitRegistry(path, bits=48)

    def test_balanced_generation(self):
        registry = arena.SplitRegistry(bits=6)
        registry.register("spent", [0, 1, 2, 3])
        opts = dict(registry=registry, excluded=[4], counts={0: 4, 1: 4}, stratum=lambda n: n % 2)
        seeds = arena.generate_split(8, 41, **opts)
        self.assertEqual(seeds, arena.generate_split(8, 41, **opts))
        self.assertTrue(all(n & 63 > 4 for n in seeds))
        arena.verify_splits({"check": seeds}, **opts)
        with self.assertRaises(ValueError):
            arena.verify_splits({"check": seeds[1:]}, **opts)
        with self.assertRaises(ValueError):
            arena.generate_split(8, 41, max_draws=4, **opts)


def design(**overrides):
    args = dict(layouts={"L1": "s1", "L2": "s2"}, opponents={"v": "A", "w": "B"},
                profiles=["standard", "alternate"])
    return arena.MatrixSpec(**dict(args, **overrides))


def outcome(row, score):
    return dict(row, score=score, own_score=arena.HALF_POINTS[score], opp_score=1)


def matrix(spec, score="0.5"):
    rows = []
    for key in spec.keys():
        row = dict.fromkeys(spec.columns, 0)
        row.update(zip(arena.KEY, key))
        row["turns"] = 20
        rows.append(outcome(row, score))
    return rows


def csv_text(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, rows[0])
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


class Matrices(TemporaryTest):
    def test_schema_and_semantics_on_both_paths(self):
        spec = design(metrics={"hits": "count", "ready": "flag", "net": "int"},
                      row_validator=lambda r: r["hits"] <= r["turns"])
        rows = matrix(spec)
        rows[0]["net"] = -3
        self.assertEqual(arena.parse_matrix_csv(csv_text(rows), spec), rows)
        for key, value in (("ready", 2), ("hits", 21), ("hits", -1), ("turns", 0),
                           ("cand_warnings", -1), ("opp_faults", 2), ("cand_faults", True),
                           ("opp_score", 9), ("own_score", 0), ("seat", False), ("seat", 2),
                           ("layout_id", ""), ("family", "B"), ("profile", "unknown"),
                           ("score", "0.50"), ("score", "5e-1"), ("score", "NaN"),
                           ("score", "1"), ("score", " 0.5"), ("net", 1.0)):
            mutated = [dict(rows[0], **{key: value}), *rows[1:]]
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    arena.validate_matrix(mutated, spec)
                with self.assertRaises(ValueError):
                    arena.parse_matrix_csv(csv_text(mutated), spec)
        for changes in (dict(turns="20"), dict(score=0.5), dict(ready=None), dict(extra=0)):
            with self.assertRaises(ValueError):
                arena.validate_matrix([dict(rows[0], **changes), *rows[1:]], spec)

    def test_coverage_and_csv_corruption(self):
        spec = design()
        rows = matrix(spec)
        self.assertEqual(arena.validate_matrix(reversed(rows), spec), rows)
        for bad in ([], rows[:-1], [*rows, rows[0]], [rows[1], *rows[1:]],
                    [*rows, dict(rows[0], layout_id="L3")], [None, *rows[1:]]):
            with self.assertRaises(ValueError):
                arena.validate_matrix(bad, spec)
        text = csv_text(rows)
        for bad in ("", text.splitlines()[0], text + "\n", text.replace("seat", "turns"),
                    text.replace("seat", "typo"), text + '"unfinished', text.replace(",20,", ",020,"),
                    text.replace(",20,", ",20,0,"), csv_text(rows[:-1]), csv_text(rows + rows)):
            with self.assertRaises(ValueError):
                arena.parse_matrix_csv(bad, spec)

    def test_empty_or_invalid_groups(self):
        for kwargs in (dict(layouts={}), dict(seats=[]), dict(seats=[0, False]),
                       dict(profiles=[]), dict(profiles=["a", "a"]), dict(opponents={}),
                       dict(required_strata=[]), dict(required_strata=["s1", "s2", "s3"]),
                       dict(required_families=["A", "B", "C"]), dict(score_order="custom"),
                       dict(metrics={"seat": "int"}), dict(metrics={"survived_horizon": "flag"})):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                design(**kwargs)

    def test_product_score_order(self):
        spec = design(score_order="lower")
        rows = [dict(r, score="1") for r in matrix(spec, "0")]
        self.assertEqual(arena.validate_matrix(rows, spec), rows)
        custom = design(score_order="custom", row_validator=lambda r: r["score"] == "0")
        with self.assertRaises(ValueError):
            arena.validate_matrix(rows, custom)

    def test_csv_and_manifest_binding(self):
        spec = design()
        path = self.root / "results.csv"
        rows = matrix(spec)
        sha = "1" * 64
        arena.save_matrix_with_sidecar(path, rows, spec, sha)
        self.assertEqual(arena.load_verified_matrix(path, spec, sha), rows)
        with self.assertRaises(ValueError):
            arena.load_verified_matrix(path, spec, "2" * 64)
        path.write_bytes(path.read_bytes().replace(b",20,", b",19,"))
        with self.assertRaises(ValueError):
            arena.load_verified_matrix(path, spec, sha)
        with self.assertRaises(ValueError):
            arena.save_matrix_with_sidecar(path, rows, spec, "invalid")

    def test_cli_score_and_leave_out(self):
        spec_path = self.root / "spec"
        spec_path.write_text(json.dumps(dict(layouts={"l": "s"}, profiles=["p"],
                                             opponents={"v": "privateA", "w": "privateB"})))
        spec = arena.MatrixSpec.load(spec_path)
        base, cand = self.root / "base", self.root / "cand"
        arena.save_matrix_with_sidecar(base, matrix(spec), spec, "1" * 64)
        arena.save_matrix_with_sidecar(cand, matrix(spec, "1"), spec, "2" * 64)
        options = [spec_path, base, cand, "--manifests", "1" * 64, "2" * 64, "--resamples", 30]
        gates = self.root / "gates"
        gates.write_text(json.dumps([dict(name="gain", metric="overall.lower", op=">", threshold=0)]))
        report = self.cli("score", *options, "--gates", gates)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["overall"]["lower"], "1/2")
        self.assertNotIn("private", json.dumps(report))
        self.assertEqual(len(self.cli("leave-family-out", *options)["leave_family_out"]), 2)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            arena.main(["score", str(spec_path), str(base), str(cand)])


class Qualification(TemporaryTest):
    def test_exact_zero_lower_bound_holds(self):
        # One layout is exactly neutral after weighting thirds. The other gains.
        spec = design(opponents={"a": "A", "b": "A", "c": "A", "d": "B"})
        base = matrix(spec)
        cand = [outcome(r, "0" if r["family"] == "B" and r["layout_id"] == "L1" else "1")
                for r in base]
        report = arena.paired_comparison(base, reversed(cand), spec, resamples=200)
        self.assertEqual(report["overall"]["gain"], Fraction(1, 4))
        self.assertIsInstance(report["overall"]["lower"], Fraction)
        self.assertEqual(report["overall"]["lower"], 0)
        gates = [arena.GateSpec("lift", "overall.lower", ">", 0, "HOLD"),
                 arena.GateSpec("mean", "overall.gain", ">=", "0.25")]
        result = arena.evaluate_gates(report, gates)
        self.assertEqual(result["verdict"], "HOLD")
        self.assertEqual(result["gates"]["mean"]["status"], "PASS")

    def test_whole_layout_bootstrap_and_subgroups(self):
        spec = design()
        base = matrix(spec)
        cand = [outcome(r, "0" if r["layout_id"] == "L1" else "1") for r in base]
        report = arena.paired_comparison(base, cand, spec, resamples=200)
        for axis in ("family", "profile", "seat"):
            self.assertEqual(len(report[axis]), 2)
            for group in report[axis].values():
                self.assertEqual((group["lower"], group["upper"]), (Fraction(-1, 2), Fraction(1, 2)))
        self.assertEqual(report["stratum"]["s1"]["upper"], Fraction(-1, 2))
        self.assertEqual(report["stratum"]["s2"]["lower"], Fraction(1, 2))
        with self.assertRaises(ValueError):
            arena.paired_comparison(base, cand[:-1], spec)

    def test_equal_families_and_leave_out(self):
        for extra in ({}, {"x": "A", "y": "A", "z": "A"}):
            spec = design(opponents={"v": "A", "w": "B", **extra})
            base = matrix(spec, "0")
            cand = [outcome(r, "1") if r["family"] == "A" else r for r in base]
            result = arena.paired_comparison(base, cand, spec, resamples=40)
            self.assertEqual(result["overall"]["candidate_score"], Fraction(1, 2))
            self.assertEqual(result["overall"]["lower"], Fraction(1, 2))
            leave = arena.leave_family_out(base, cand, spec, resamples=40)
            self.assertEqual(leave["A"]["gain"], 0)
            self.assertEqual(leave["B"]["gain"], 1)
        spec = design(opponents={"x": "A"})
        with self.assertRaises(ValueError):
            arena.leave_family_out(matrix(spec), matrix(spec), spec)

    def test_exposure_safe_cohorts_and_outcomes(self):
        spec = design(metrics=arena.COHORT_FIELDS, profiles=["p"], seats=[0])
        base = [dict(r, exposed_turns=5, survived_horizon=1) for r in matrix(spec, "1")]
        base[2] = outcome(base[2], "0")
        base[3] = dict(base[3], exposed_turns=0, survived_horizon=0)
        cand = [dict(outcome(base[0], "0"), turns=3, exposed_turns=0, survived_horizon=0),
                dict(base[1], survived_horizon=0), outcome(base[2], "0.5"), base[3]]
        report = arena.paired_comparison(base, cand, spec, resamples=20)
        cohorts = report["cohorts"]
        self.assertEqual(cohorts["all_baseline_exposed"]["pair_count"], 3)
        self.assertEqual(cohorts["common_surviving"]["pair_count"], 2)
        self.assertEqual(cohorts["full_horizon_survivors"]["pair_count"], 1)
        self.assertEqual(cohorts["all_baseline_exposed"]["candidate"]["turns"], 43)
        self.assertEqual(report["overall"]["retention_rate"], Fraction(2, 3))
        self.assertEqual(report["overall"]["conversion_rate"], 1)
        with self.assertRaises(ValueError):
            arena.validate_matrix([dict(cand[0], survived_horizon=1), *cand[1:]], spec)

    def test_gates_and_negative_controls(self):
        gates = [arena.GateSpec("faults", "faults", "==", 0),
                 arena.GateSpec("time", "latency", "<", 10)]
        fail = arena.evaluate_gates({"faults": 1, "latency": 10}, gates)
        passed = arena.evaluate_gates({"faults": 0, "latency": 9}, gates)
        missing = arena.evaluate_gates({"latency": 1}, gates)
        self.assertEqual(missing["verdict"], "FAIL")
        self.assertEqual(len(missing["gates"]), 2)
        good = ("injection", ["time", "faults"], fail)
        self.assertEqual(arena.verify_negative_controls([good])["verdict"], "PASS")
        forged = json.loads(json.dumps(fail, default=str))
        forged["gates"]["time"]["value"] = 1
        for bad in (("x", ["faults"], passed), ("x", ["faults"], missing),
                    ("x", ["time"], forged),
                    ("x", ["time", "unknown"], fail)):
            self.assertEqual(arena.verify_negative_controls([good, bad])["verdict"], "FAIL")
        for bad in ([], [good, good], [("x", [], fail)]):
            with self.assertRaises(ValueError):
                arena.verify_negative_controls(bad)
        with self.assertRaises(ValueError):
            arena.evaluate_gates({}, [])
        path = self.root / "controls"
        path.write_text(json.dumps([good], default=str))
        self.assertEqual(self.cli("verify-negatives", path)["verdict"], "PASS")
        path.write_text(json.dumps([["x", ["faults"], passed]], default=str))
        self.assertEqual(self.cli("verify-negatives", path, status=1)["verdict"], "FAIL")

    def test_empty_cohort_cannot_clear_a_gate(self):
        spec = design(metrics=arena.COHORT_FIELDS)
        report = arena.paired_comparison(matrix(spec), matrix(spec), spec, resamples=5)
        gate = arena.GateSpec("clean", "cohorts.common_surviving.candidate.cand_faults", "==", 0)
        self.assertEqual(arena.evaluate_gates(report, [gate])["verdict"], "FAIL")

    def test_sanitized_export(self):
        result = arena.evaluate_gates({"private": 2, "rng_seed": 987654}, [
            arena.GateSpec("private", "private", ">", 0),
            arena.GateSpec("rng", "rng_seed", "==", 987654)])
        result.update(seed=987654, nickname="private", path=str(Path.home()))
        text = arena.sanitized_json(result)
        self.assertNotIn("private", text)
        self.assertNotIn("987654", text)
        self.assertNotIn(str(Path.home()), text)


class Builds(TemporaryTest):
    def setUp(self):
        super().setUp()
        self.source = self.root / "main.cpp"
        self.header = self.root / "nested header.h"
        self.seed_file = self.root / "split"
        self.binary = self.root / "test.bin"
        self.source.write_text('#include "direct.h"\nint main() { return VALUE; }\n')
        (self.root / "direct.h").write_text('#include "nested header.h"\n')
        self.header.write_text("#define VALUE 0\n")
        self.seed_file.write_text("1\n")

    def test_transitive_dependencies_flags_and_seed(self):
        def manifest(**kwargs):
            return arena.compute_cpp_manifest(self.source, self.seed_file, **kwargs)

        with patch.dict(os.environ, {k: "invalid" for k in arena.STRIP_ENV}):
            first = manifest()
            self.assertEqual(len(first["files"]), 3)
            self.assertEqual(first["flags"], list(arena.STRICT))
            self.assertTrue(first["compiler_version"])
            self.assertEqual(self.cli("check-manifest", self.source, "--seed-file",
                                      self.seed_file, "--expect", first["sha256"])["sha256"],
                             first["sha256"])
            self.assertNotEqual(first["sha256"], manifest(flags=["-O1"])["sha256"])
            arena.build_strict(self.source, self.binary)
            self.assertEqual(subprocess.call([self.binary]), 0)
            self.header.write_text("#define VALUE 4\n")
            second = manifest()
            self.assertNotEqual(first["sha256"], second["sha256"])
            arena.build_strict(self.source, self.binary)
            self.assertEqual(subprocess.call([self.binary]), 4)
            self.seed_file.write_text("2\n")
            self.assertNotEqual(second["sha256"], manifest()["sha256"])

    def test_binary_cache_hit_and_corruptions(self):
        def build():
            return arena.ensure_verified_binary(self.source, self.binary, self.seed_file)

        original = build().read_bytes()
        sidecar = self.root / "test.bin.sha256"
        self.assertTrue(sidecar.exists())
        with patch.object(arena, "_cpp", wraps=arena._cpp) as compiler:
            build()
            self.assertFalse(any("-o" in call.args for call in compiler.call_args_list))
        flipped = bytearray(original)
        flipped[len(flipped) // 2] ^= 1
        for data in (flipped, original[:32], b""):
            self.binary.write_bytes(data)
            self.assertEqual(build().read_bytes(), original)
        sidecar.write_text("bad")
        build()
        self.assertEqual(json.loads(sidecar.read_text())["sha256"], arena.digest(original))

    def test_strict_sanitized_and_latency(self):
        self.source.write_text(r'''#include <iostream>
int main() {
    int value;
    while (std::cin >> value) std::cout << value << std::endl;
}
''')
        for builder in (arena.build_strict, arena.build_sanitized):
            binary = builder(self.source, self.binary)
            stats = arena.measure_protocol_latency(
                binary, [["1\n", "2\n", "3\n"], ["4\n", "5\n"]], lines=1,
                validate=lambda lines, request: lines == [request.strip()])
            self.assertGreater(stats["turn0_max_ms"], 0)
            self.assertGreaterEqual(stats["turn_max_ms"], stats["turn_p99_ms"])
            self.assertGreater(stats["turn_p99_ms"], 0)
        size = len(self.source.read_bytes())
        self.assertEqual(arena.check_source_size(self.source), size)
        with self.assertRaises(ValueError):
            arena.check_source_size(self.source, size)

    def test_reject_trailing_and_malformed_stdout(self):
        path = self.root / "protocol.py"
        for body, error in (("for s in sys.stdin: print('OK', flush=True)\nprint('extra')",
                             InteractionError),
                            ("for s in sys.stdin: print('wrong', flush=True)", ValueError),
                            ("for s in sys.stdin: print('', flush=True)", ValueError)):
            path.write_text("import sys\n" + body)
            with self.assertRaises(error):
                arena.measure_protocol_latency(path, [["1\n", "2\n"]], lines=1,
                                               validate=lambda lines, _: lines == ["OK"])

    def test_variable_lines_latency_and_rejections(self):
        path = self.root / "var_protocol.py"
        path.write_text(
            "import sys\n"
            "for s in sys.stdin:\n"
            "    n = int(s)\n"
            "    print(*([f'{n}:{i}' for i in range(n)]), sep='\\n', flush=True)\n"
        )
        stats = arena.measure_protocol_latency(
            path,
            [["1\n", "3\n", "2\n"]],
            lines=lambda _index, request: int(request),
            validate=lambda lines, request: lines == [
                f"{int(request)}:{i}" for i in range(int(request))
            ],
        )
        self.assertGreater(stats["turn0_max_ms"], 0)
        self.assertGreaterEqual(stats["turn_max_ms"], stats["turn_p99_ms"])
        self.assertGreater(stats["turn_p99_ms"], 0)

        with self.assertRaisesRegex(InteractionError, "extra"):
            arena.measure_protocol_latency(
                path,
                [["1\n", "2\n"]],
                lines=lambda index, _request: 1,
                validate=lambda lines, _: len(lines) == 1,
            )

        for bad in (0, -2, True, "2"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "protocol contract"):
                arena.measure_protocol_latency(
                    path, [["1\n", "2\n"]], lines=bad, validate=lambda lines, _: True
                )

    def test_check_policy_distinctness(self):
        probes = [("opening", 0), ("midgame", 1)]
        policies = {
            "a": lambda x: "WAIT" if x == 0 else "MOVE 1",
            "b": lambda x: "WAIT" if x == 0 else "MOVE 2",
            "c": lambda x: "HOLD",
        }
        res = arena.check_policy_distinctness(
            policies, probes, validate=lambda _x, r: r in ("WAIT", "MOVE 1", "MOVE 2", "HOLD")
        )
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["collisions"], [])
        self.assertEqual(res["distinguishing_probes"]["a|b"], "midgame")

        dup = dict(policies, d=lambda x: "WAIT" if x == 0 else "MOVE 1")
        coll = arena.check_policy_distinctness(dup, probes)
        self.assertEqual(coll["verdict"], "FAIL")
        self.assertEqual(coll["collisions"], ["a|d"])

        toggle = {"n": 0}
        with self.assertRaisesRegex(ValueError, "nondeterministic"):
            arena.check_policy_distinctness(
                {"flaky": lambda _x: toggle.__setitem__("n", toggle["n"] + 1) or toggle["n"], "ok": lambda _x: 1},
                probes,
            )
        with self.assertRaisesRegex(ValueError, "illegal"):
            arena.check_policy_distinctness(
                {"bad": lambda _x: "NOPE", "ok": lambda _x: "WAIT"},
                probes,
                validate=lambda _x, r: r == "WAIT",
            )
