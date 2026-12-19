from pathlib import Path
import json
import sys
import tempfile
import unittest

from factory.runner import compare, execute, save_report


class RunnerTests(unittest.TestCase):
    def test_difference_includes_turn(self):
        self.assertEqual(compare(["a", "b"], ["a", "c"]),
                         [{"index": 1, "reference": "b", "candidate": "c"}])
        with self.assertRaises(ValueError):
            compare(["a"], [])

    def test_crash_and_timeout(self):
        for program in ["raise SystemExit(2)", "import time; time.sleep(3)"]:
            with self.subTest(program=program), self.assertRaises(RuntimeError):
                execute([sys.executable, "-c", program], "", timeout=0.25)

    def test_reports_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            first = save_report(Path(directory), "test", {"example": 1})
            second = save_report(Path(directory), "test", {"example": 2})
            self.assertNotEqual(first, second)
            self.assertEqual(json.loads(first.read_text()), {"example": 1})
