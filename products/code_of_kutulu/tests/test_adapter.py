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
