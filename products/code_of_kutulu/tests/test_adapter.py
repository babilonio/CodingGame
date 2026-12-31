from importlib import import_module
import unittest

adapter = import_module("products.code_of_kutulu.adapter")


class AdapterTests(unittest.TestCase):
    def test_examples(self):
        for _, data, expected in adapter.examples():
            case = {"input": data, "expected": list(expected)}
            self.assertEqual(adapter.parse_case(case), (data, expected))

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            adapter.responses([], 1)
        with self.assertRaises(ValueError):
            adapter.check_action(["JUMP"], "4\n", "")

    def test_batch_is_reproducible(self):
        self.assertEqual(list(adapter.batches(12, 3)), list(adapter.batches(12, 3)))

    def test_accepts_message_and_unknown_map(self):
        self.assertEqual(adapter.responses(["WAIT feast"], 1), [("WAIT feast",)])
        self.assertEqual(adapter.responses(["MOVE -1 4 stay"], 1), [("MOVE -1 4 stay",)])
        geometry, turns = next(adapter.batches(1, 7))
        split_geometry, turn = adapter.split_input(geometry + turns[0])
        self.assertEqual(len(split_geometry.splitlines()), int(split_geometry.splitlines()[1]) + 3)
        adapter.check_action(["WAIT"], turn, split_geometry)


class SummarizeTests(unittest.TestCase):
    def _log(self):
        return {
            "game_id": 123,
            "game_options": "seed=7",
            "agents": [
                {"index": 0, "me": True, "agent_id": -1},
                {"index": 1, "me": False, "agent_id": 11},
                {"index": 2, "me": False, "agent_id": 22},
                {"index": 3, "me": False, "agent_id": 33},
            ],
            "scores": [1.0, 0.0, 0.0, 0.0],
            "ranking": [0, 1, 2, 3],
            "frames": [
                {"frame": 0},
                {"frame": 1, "agent": 0, "stdout": "WAIT"},
                {"frame": 2, "agent": 1, "stdout": "WAIT"},
                {"frame": 3, "agent": 2, "stdout": "WAIT"},
                {"frame": 4, "agent": 3, "stdout": "WAIT"},
                {"frame": 5, "agent": 0, "stdout": "WAIT"},
            ],
        }

    def test_strict_summarize_and_analyze(self):
        log = self._log()
        original = {"game_id": 123, "options": "seed=7", "seat": 0,
                    "opponents": [11, 22, 33], "scores": [0.0, 0.0, 0.0, 0.0]}
        summary = adapter.summarize(log, original)
        self.assertEqual(summary["result"], "won")
        self.assertEqual(summary["turns"], 2)
        self.assertEqual(summary["own_rank"], 1)
        metrics = adapter.analyze_battle(log, 0)
        self.assertEqual((metrics["turns"], metrics["moves"], metrics["waits"]), (2, 0, 2))

    def test_reject_bad_frame_and_identity(self):
        log = self._log()
        log["frames"][1]["stdout"] = "JUMP"
        original = {"game_id": 123, "options": "seed=7", "seat": 0,
                    "opponents": [11, 22, 33], "scores": [0.0, 0.0, 0.0, 0.0]}
        with self.assertRaises(ValueError):
            adapter.summarize(log, original)
        log = self._log()
        original["opponents"] = [11, 22, 44]
        with self.assertRaises(ValueError):
            adapter.summarize(log, original)
