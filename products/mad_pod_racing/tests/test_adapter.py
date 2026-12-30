from importlib import import_module
import unittest

adapter = import_module("products.mad_pod_racing.adapter")


class AdapterTests(unittest.TestCase):
    def test_examples(self):
        for _, data, expected in adapter.examples():
            case = {"input": data, "expected": list(expected)}
            self.assertEqual(adapter.parse_case(case), (data, expected))

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            adapter.responses([], 1)
        with self.assertRaises(ValueError):
            adapter.check_action(["HIGH"] * adapter.LINES, "0\n", "")

    def test_batch_is_reproducible(self):
        self.assertEqual(list(adapter.batches(12, 3)), list(adapter.batches(12, 3)))
