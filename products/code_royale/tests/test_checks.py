"""Integration tests for the distinction between port and strategy gates."""
import json
from pathlib import Path
import tempfile
import unittest
from products.code_royale import adapter
from unittest.mock import patch

from factory.checks import check
from factory.runner import digest
from products.code_royale.adapter import CANDIDATE, REFERENCE
from factory.batch import measure
from products.code_royale.scenarios import examples


class GateTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.program = self.root / "candidate.py"

    def report(self):
        saved, = self.root.glob("*.json")
        return json.loads(saved.read_text())

    def test_strategy_can_differ_from_port(self):
        # Alter only the explicitly unprotected two-site attack example.
        source = REFERENCE.read_text()
        anchor = "    friendly = "
        self.assertEqual(source.count(anchor), 1)
        self.program.write_text(source.replace(anchor, '''
    if len(sites) == 2 and units[-1].x == 220:
        return "BUILD 0 TOWER"
''' + anchor))
        result = check(adapter, self.program, "strategy", 6, 42, self.root)
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["candidate"]["cases"]["under-attack"]["decision"][0], "BUILD 0 TOWER")
        with self.assertRaisesRegex(ValueError, "under-attack"):
            check(adapter, self.program, "port", 6, 42, self.root)

    def test_strategy_rejects_illegal_unprotected_action(self):
        self.program.write_text(REFERENCE.read_text().replace("    friendly = ", '''
    if len(sites) == 2 and units[-1].x == 220:
        return "BUILD 999 MINE"
    friendly = '''))
        with self.assertRaisesRegex(ValueError, "unknown site"):
            check(adapter, self.program, "strategy", 6, 42, self.root)
        self.assertEqual(self.report()["verdict"], "FAIL")

    def test_changed_binary_is_inconclusive(self):
        self.program.write_text("original")

        def changed(product, path, mode, turns, report):
            path.write_text("rebuilt")
            return []
        with patch("factory.checks._check_program", side_effect=changed):
            with self.assertRaisesRegex(OSError, "changed"):
                check(adapter, self.program, "strategy", 2, 42, self.root)
        self.assertEqual(self.report()["verdict"], "INCONCLUSIVE")

    def test_incomplete_response_saves_failure(self):
        self.program.write_text("input(); print('WAIT')")
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            check(adapter, self.program, "port", 2, 42, self.root)
        report = self.report()
        self.assertEqual(report["verdict"], "FAIL")
        self.assertIn("turn 0", report["reason"])
        self.assertIn("input_sha256", report["candidate"]["cases"]["opening"])

    def test_failed_batch_saves_evidence(self):
        self.program.write_text("raise SystemExit(4)")
        with patch("products.code_royale.adapter.RUNS", self.root / "runs"):
            with self.assertRaisesRegex(RuntimeError, "exited 4"):
                measure(adapter, self.program, 2, 42, 1)
        path, = (self.root / "runs").glob("local-*.json")
        self.assertEqual(json.loads(path.read_text())["status"], "failed")


class HoldoutTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = self.root / "private.json"
        self.candidate = CANDIDATE
        _, data, expected = next(examples())
        self.case = dict(input=data, expected=list(expected))
        self.plan = dict(candidate_sha256=digest(CANDIDATE.read_bytes()), cases=[self.case])

    def evaluate(self):
        self.manifest.write_text(json.dumps(self.plan))
        return check(adapter, self.candidate, "strategy", 3, 42, self.root, holdout=self.manifest)

    def test_passes_without_recording_fixture(self):
        result = self.evaluate()
        self.assertEqual(result["holdout"]["passed"], 1)
        self.assertEqual(set(result["holdout"]), {"sha256", "count", "passed"})

    def test_valid_but_wrong_expectation_fails(self):
        self.case["expected"] = ["MOVE 999 123", "TRAIN"]
        with self.assertRaisesRegex(ValueError, "Holdout case 0"):
            self.evaluate()
        saved, = self.root.glob("interactive-*.json")
        self.assertEqual(json.loads(saved.read_text())["verdict"], "FAIL")
        self.assertNotIn("MOVE 999 123", saved.read_text())

    def test_wrong_candidate_or_broken_suite_is_inconclusive(self):
        for changes in (dict(candidate_sha256="b" * 64), dict(cases=[]),
                        dict(cases=[self.case, self.case]), dict(cases=[dict(self.case, input="1")]),
                        dict(cases=[dict(self.case, expected=["WAIT", "TRAIN 999"])])):
            self.manifest.write_text(json.dumps(dict(self.plan, **changes)))
            with self.subTest(changes=changes), self.assertRaises(OSError):
                check(adapter, self.candidate, "strategy", 2, 42, self.root, holdout=self.manifest)
        reports = list(self.root.glob("interactive-*.json"))
        self.assertEqual(len(reports), 5)
        for saved in reports:
            self.assertEqual(json.loads(saved.read_text())["verdict"], "INCONCLUSIVE")
