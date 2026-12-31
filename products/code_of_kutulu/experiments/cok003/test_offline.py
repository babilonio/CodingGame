"""Small offline regression checks. No split reservation, spend or network I/O."""

import copy
import subprocess
import unittest

from factory import arena

from . import panel, splits
from .fixtures import compile_cpp


class OfflineTests(unittest.TestCase):
    def test_physics(self):
        subprocess.run([compile_cpp("test_rules")], check=True)

    def test_sealed_split_cannot_enter_development(self):
        with self.assertRaisesRegex(ValueError, "Reserved split"):
            splits.spend(splits.SEALED)

    def test_java_seed_alias(self):
        with self.assertRaises(ValueError):
            arena.SplitRegistry(bits=48).verify({"a": [83], "b": [83 + (1 << 48)]})

    def test_each_gate_rejects_bad_observations(self):
        gates = panel.gates()
        template = {}
        for gate in gates:
            node = template
            *parents, field = gate.metric.split(".")
            for key in parents:
                node = node.setdefault(key, {})
            node[field] = 0 if gate.op == "==" else 1
        self.assertEqual(arena.evaluate_gates(template, gates)["verdict"], "PASS")
        for gate in gates:
            test = copy.deepcopy(template)
            node = test
            *parents, field = gate.metric.split(".")
            for key in parents:
                node = node[key]
            node[field] = 1 if gate.op == "==" else 0
            verdict = arena.evaluate_gates(test, gates)
            self.assertEqual(verdict["gates"][gate.name]["status"], "FAIL")

    def test_reject_swapped_matrices(self):
        from unittest.mock import patch

        with (
            patch.object(splits, "read", return_value={splits.DEV: [2]}),
            patch.object(panel, "spec"),
            self.assertRaisesRegex(ValueError, "manifest drift"),
        ):
            panel.evaluate(splits.WORK / splits.DEV, [1])
