from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

from python.factory.runner import compare, execute, save_report
from python.royale.local import CANDIDATE, REFERENCE, command, responses
from python.royale.scenarios import examples, probes
from python.royale.replay import HISTORY, summarize, test_game as run_game


class ProtocolTests(unittest.TestCase):
    def test_examples(self):
        for label, data, expected in examples():
            for path in [REFERENCE, CANDIDATE]:
                with self.subTest(case=label, program=path.name):
                    output, _ = execute(command(path), data)
                    self.assertEqual(responses(output, 1), [expected])

    def test_seed(self):
        self.assertEqual(list(probes(3, 10)), list(probes(3, 10)))
        self.assertNotEqual(list(probes(3, 10)), list(probes(3, 11)))

    def test_reject_bad_output(self):
        for output in [[], ["WAIT"], ["RUN", "TRAIN"], ["WAIT", "TRAIN -1"],
                       ["BUILD 1", "TRAIN"], ["WAIT", "TRAIN", "debug"]]:
            with self.subTest(output=output), self.assertRaises(ValueError):
                responses(output, 1)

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


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.original = HISTORY[0]
        self.log = dict(game_id=123, game_options=self.original["options"],
                        agents=[{"index": 0, "me": True},
                                {"index": 1, "agent_id": self.original["opponent"]}],
                        scores=[50, 0], frames=[{"agent": 0, "stdout": "WAIT\nTRAIN"}])

    def test_result(self):
        self.assertEqual(summarize(self.log, self.original)["margin_change"], -31)
        for scores, outcome in [([0, 0], "draw"), ([0, 45], "lost"), ([50, 0], "won")]:
            self.assertEqual(summarize(dict(self.log, scores=scores), self.original)["result"], outcome)

    def test_incomparable_or_failed_game(self):
        for changes in [dict(game_options="seed=9"), dict(scores=[-1, 0]),
                        dict(fail_cause="TIMEOUT"), dict(frames=[]),
                        dict(frames=[{"agent": 0, "error": {}}])]:
            with self.assertRaises(ValueError):
                summarize(dict(self.log, **changes), self.original)

    @patch("python.royale.replay.time.sleep")
    def test_poll_only_once(self, sleep):
        calls = []
        def send(path, payload=None):
            calls.append((path, payload))
            return dict(limits={"requests": {"remaining": 10}}, test_game_id=12,
                        status="running" if len(calls) == 1 else "done", log=self.log)
        result = run_game({"code": "test"}, send)
        self.assertEqual(result["log"], self.log)
        self.assertEqual(calls, [("/puzzles/code-royale/test-games", {"code": "test"}),
                                 ("/test-games/12", None)])
        sleep.assert_called_once()

    def test_low_quota(self):
        with self.assertRaisesRegex(RuntimeError, "Stopped polling"):
            run_game({}, lambda *_: dict(limits={"requests": {"remaining": 1}},
                                        status="running", test_game_id=12))
