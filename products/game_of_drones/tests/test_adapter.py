import json
import unittest
from importlib import import_module

adapter = import_module("products.game_of_drones.adapter")
contracts = import_module("products.game_of_drones.contracts")
scenarios = import_module("products.game_of_drones.scenarios")


class FakeConnector:
    def __init__(self):
        self.calls = []

    def get_env(self, product):
        self.calls.append(product)
        return {"env_fingerprint": adapter.WOOD2_FINGERPRINT, "tier": "Wood 2",
                "statement": "rules text", "limits": {}}


class AdapterTests(unittest.TestCase):
    def test_examples(self):
        for _, data, expected in adapter.examples():
            case = {"input": data, "expected": list(expected)}
            self.assertEqual(adapter.parse_case(case), (data, expected))

    def test_strategy_cases(self):
        names = []
        for name, data, expected in adapter.strategy_cases():
            names.append(name)
            geometry, turn = adapter.split_input(data)
            if expected is not None:
                self.assertEqual(adapter.check_action(expected, turn, geometry), expected)
        self.assertIn("opening", names)
        self.assertIn("large", names)

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            adapter.responses([], 1)
        with self.assertRaises(ValueError):
            adapter.check_action(["1 1"] * 2, scenarios.turn((-1,) * 4, [(1, 1)] * 6),
                                 scenarios.geometry(2, 0, 3, scenarios.ZONES))
        with self.assertRaises(ValueError):
            adapter.check_action(["4000 0"] * 3, scenarios.opening()[1], scenarios.opening()[0])
        with self.assertRaises(ValueError):
            contracts.split_input("5 0 3 4\n0 0\n")
        bad_turn = scenarios.turn((99, -1, -1, -1), [(1, 1)] * 6)
        with self.assertRaises(ValueError):
            contracts.parse_turn(bad_turn, 2, 3, 4)
        with self.assertRaises(ValueError):
            contracts.split_input("2 0 3 4\n0 0\n10 10\n200 200\n300 300\n-1\n-1\n-1\n-1\n"
                                  + "0 0\n" * 6)

    def test_expected_lines_and_batch(self):
        data = list(adapter.batches(40, 7))
        self.assertEqual(list(adapter.batches(40, 7)), data)
        total = 0
        for geometry, turns in data:
            P, ID, D, Z, _ = contracts.parse_geometry(geometry)
            self.assertEqual(adapter.expected_lines(0, turns[0], geometry), D)
            total += len(turns)
            for turn in turns:
                contracts.parse_turn(turn, P, D, Z)
        self.assertEqual(total, 40)

    def test_verify_identity_and_expected_options(self):
        log = {"agents": [{"index": 0, "agent_id": 7, "me": True},
                          {"index": 1, "agent_id": 9}],
               "game_options": "seed=12"}
        adapter.verify_identity(log, {"seat": 0, "opponent": 9, "options": "seed=12"})
        adapter.verify_identity(log, {"seat": 0, "opponent": 9, "options": "old",
                                      "expected_options": "seed=12"})
        with self.assertRaises(ValueError):
            adapter.verify_identity(log, {"seat": 1, "opponent": 7, "options": "seed=12"})
        with self.assertRaises(ValueError):
            adapter.verify_identity(log, {"seat": 0, "opponent": 8, "options": "seed=12"})
        with self.assertRaises(ValueError):
            adapter.verify_identity(log, {"seat": 0, "opponent": 9, "options": "seed=13"})

    def test_get_env_check_is_read_only(self):
        connector = FakeConnector()
        result = adapter.get_env_check(connector, adapter.WOOD2_FINGERPRINT, "Wood 2")
        self.assertEqual(connector.calls, ["game-of-drones"])
        self.assertEqual(result["tier"], "Wood 2")
        with self.assertRaises(ValueError):
            adapter.get_env_check(connector, "Wood 2:bad")

    def test_summarize_and_analyze(self):
        P, D = 2, 3
        frames = []
        index = 0
        for _ in range(200):
            for seat in range(2):
                frames.append({"frame": index, "agent": seat,
                               "stdout": "500 500\n500 500\n500 500\n", "stderr": ""})
                index += 1
        log = {"game_id": 11, "agents": [{"index": 0, "agent_id": 8, "me": True},
                                         {"index": 1, "agent_id": 9}],
               "game_options": "seed=5", "scores": [3, 1], "frames": frames}
        original = {"seat": 0, "opponent": 9, "options": "seed=5"}
        summary = adapter.summarize(log, original)
        self.assertEqual(summary["result"], "won")
        self.assertEqual(summary["turns"], 200)
        metrics = adapter.analyze_battle(log, 0)
        self.assertEqual(metrics["turns"], 200)
        self.assertEqual(metrics["faults"], 0)
        bad = json.loads(json.dumps(log))
        bad["frames"][0]["error"] = "timeout"
        with self.assertRaises(ValueError):
            adapter.summarize(bad, original)


if __name__ == "__main__":
    unittest.main()
