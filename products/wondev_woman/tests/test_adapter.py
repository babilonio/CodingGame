from importlib import import_module
import unittest

adapter = import_module("products.wondev_woman.adapter")


class AdapterTests(unittest.TestCase):
    def test_examples(self):
        for _, data, expected in adapter.examples():
            case = {"input": data, "expected": list(expected)}
            self.assertEqual(adapter.parse_case(case), (data, expected))

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            adapter.responses([], 1)
        data, expected = next(adapter.examples())[1:]
        geometry, turn = adapter.split_input(data)
        with self.assertRaises(ValueError):
            adapter.check_action(["MOVE&BUILD 0 N N"], turn, geometry)

    def test_batch_is_reproducible(self):
        self.assertEqual(list(adapter.batches(12, 3)), list(adapter.batches(12, 3)))
