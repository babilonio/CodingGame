import unittest
from products.code_royale import adapter
from unittest.mock import patch

from factory.runner import execute
from products.code_royale.adapter import REFERENCE, responses
from factory.runner import command
from products.code_royale.scenarios import examples, probes
from products.code_royale.adapter import HISTORY, summarize
from factory.replay import replay, test_game as run_game


class ProtocolTests(unittest.TestCase):
    def test_reference_examples(self):
        # The port gate separately checks candidate parity on all 14 cases.
        for label, data, expected in examples():
            with self.subTest(case=label):
                output, _ = execute(command(REFERENCE), data)
                self.assertEqual(responses(output, 1), [expected])

    def test_seed(self):
        self.assertEqual(list(probes(3, 10)), list(probes(3, 10)))
        self.assertNotEqual(list(probes(3, 10)), list(probes(3, 11)))

    def test_reject_bad_output(self):
        for output in [[], ["WAIT"], ["RUN", "TRAIN"], ["WAIT", "TRAIN -1"],
                       ["WAIT", "TRAIN ١"],
                       ["BUILD 1", "TRAIN"], ["WAIT", "TRAIN", "debug"]]:
            with self.subTest(output=output), self.assertRaises(ValueError):
                responses(output, 1)

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.original = HISTORY[0]
        self.log = dict(game_id=123, game_options=self.original["options"],
                        agents=[{"index": 0, "me": True},
                                {"index": 1, "agent_id": self.original["opponent"]}],
                        scores=[50, 0], frames=[{"frame": 0},
                                                {"frame": 1, "agent": 0, "stdout": "WAIT\nTRAIN"},
                                                {"frame": 2, "agent": 1, "stdout": "WAIT\nTRAIN"}])

    def test_result(self):
        self.assertEqual(summarize(self.log, self.original)["margin_change"], -31)
        for scores, outcome in [([0, 0], "draw"), ([0, 45], "lost"), ([50, 0], "won")]:
            self.assertEqual(summarize(dict(self.log, scores=scores), self.original)["result"], outcome)

    def test_incomparable_or_failed_game(self):
        for changes in [dict(game_options="seed=9"), dict(scores=[-1, 0]),
                        dict(fail_cause="TIMEOUT"), dict(frames=[]),
                        dict(frames=[{"agent": 0, "error": {}}]),
                        dict(frames=[{"frame": 0}, {"frame": 1, "agent": 0}, self.log["frames"][2]]),
                        dict(scores=[5, 6]),
                        dict(frames=self.log["frames"][:1]),
                        dict(scores=[float("nan"), 0]),
                        dict(frames=[{"frame": 0}, {"frame": 1, "agent": 0, "stdout": "WAIT"},
                                     self.log["frames"][2]])]:
            with self.assertRaises(ValueError):
                summarize(dict(self.log, **changes), self.original)

    @patch("factory.replay.save_report")
    @patch("factory.replay.test_game")
    @patch("factory.replay.request")
    def test_replay_preflight(self, get, play, save):
        get.return_value = {"league": "Bronze", "statement": "rules",
                            "limits": {"requests": {"remaining": 1}}}
        with self.assertRaisesRegex(RuntimeError, "quota"):
            replay(adapter, self.original["game_id"], "cpp")
        play.assert_not_called()
        failed = save.call_args.args[-1]
        self.assertIn("failure", failed)
        self.assertNotIn("code", failed)
        get.return_value["limits"]["requests"]["remaining"] = 10
        play.return_value = {"status": "done", "log": self.log}
        replay(adapter, self.original["game_id"], "cpp")
        play.assert_called_once()
        self.assertEqual(set(play.call_args.args[1]), {"code", "language", "replay_game_id"})
        report = save.call_args.args[-1]
        self.assertRegex(report["rules"], "^Bronze:[0-9a-f]{64}$")
        self.assertEqual(report["summary"]["result"], "won")

    @patch("factory.replay.time.sleep")
    def test_poll_only_once(self, sleep):
        calls = []
        def send(path, payload=None):
            calls.append((path, payload))
            return dict(limits={"requests": {"remaining": 10}}, test_game_id=12,
                        status="running" if len(calls) == 1 else "done", log=self.log)
        result = run_game(adapter, {"code": "test"}, send)
        self.assertEqual(result["log"], self.log)
        self.assertEqual(calls, [("/puzzles/code-royale/test-games", {"code": "test"}),
                                 ("/test-games/12", None)])
        sleep.assert_called_once()

    def test_low_quota(self):
        with self.assertRaisesRegex(RuntimeError, "Stopped polling"):
            run_game(adapter, {}, lambda *_: dict(limits={"requests": {"remaining": 1}},
                                        status="running", test_game_id=12))
