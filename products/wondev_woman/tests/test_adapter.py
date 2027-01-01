from importlib import import_module
import json
from pathlib import Path
import unittest

from factory.candidate import resolve

adapter = import_module("products.wondev_woman.adapter")
HERE = Path(__file__).resolve().parents[1]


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

    def test_release_candidate_manifest_points_at_ww008(self):
        manifest = json.loads((HERE / "candidate.json").read_text())
        self.assertEqual(manifest["id"], "WW-008")
        self.assertEqual(manifest["source"], "experiments/ww008/candidate.cpp")
        info = resolve("wondev_woman")
        self.assertEqual(info["sha256"], manifest["sha256"])
        self.assertTrue(callable(adapter.check_release_candidate))
