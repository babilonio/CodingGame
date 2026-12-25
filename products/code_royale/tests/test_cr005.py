"""Offline strategy and referee regression checks. No external v4 source required."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from products.code_royale import adapter
from products.code_royale.contracts import strategy_cases, training_sequence
from products.code_royale.experiments.cr005.build import CXX, HERE
from products.code_royale.scenarios import turn


class CR005Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.binary = cls.folder/'candidate'
        subprocess.run([*CXX, HERE/'candidate.cpp', '-o', cls.binary], check=True)

    def decide(self, geometry, states):
        data = geometry+''.join(states)
        replies = [subprocess.check_output([self.binary], input=data, text=True,
                                            timeout=5).splitlines() for _ in range(2)]
        self.assertEqual(*replies)
        pairs = adapter.responses(replies[0], len(states))
        for pair, state in zip(pairs, states):
            adapter.check_action(pair, state, geometry)
        return pairs

    def test_strategy_contracts(self):
        for label, data, expected in strategy_cases():
            with self.subTest(case=label):
                geometry, request = adapter.split_input(data)
                answer, = self.decide(geometry, [request])
                if expected:
                    self.assertEqual(answer, expected)
        geometry, states, expected = training_sequence()
        self.assertEqual(self.decide(geometry, states), expected)

    def test_conversion_and_crowded_fallback(self):
        geometry = '2\n10 200 200 70\n17 600 400 70\n'
        queens = [(100, 200, 0, -1, 50), (1700, 800, 1, -1, 50)]
        threats = [(250+i, 300, 1, 0, 20) for i in range(33)]
        sites = [(10, 125, 3, 0, 0, 3, -1), (17, -1, -1, 1, 0, 300, 315)]
        convert = turn(sites, queens+threats[:1], touched=10)
        retreat = turn(sites, queens+threats, touched=-1)
        self.assertEqual(self.decide(geometry, [convert, retreat]),
                         [('BUILD 10 TOWER', 'TRAIN'), ('BUILD 17 TOWER', 'TRAIN')])

    def test_mine_opening_and_forward_barracks(self):
        geometry = '3\n10 200 200 70\n17 600 400 70\n24 130 600 70\n'
        queens = [(100, 200, 0, -1, 50), (1700, 800, 1, -1, 50)]
        other = [(i, -1, -1, -1, -1, -1, -1) for i in (17, 24)]
        new = turn([(10, 200, 2, -1, -1, -1, -1), *other], queens, touched=10)
        full = turn([(10, 197, 2, 0, 0, 2, -1), *other], queens, touched=10)
        a, b = self.decide(geometry, [new, full])
        self.assertEqual(a[0], 'BUILD 10 MINE')
        self.assertEqual(b[0], 'BUILD 17 BARRACKS-KNIGHT')

    def test_no_map_overlap(self):
        dev, hold = (json.loads((HERE/f'{name}.json').read_text())
                     for name in ('development', 'holdout'))
        self.assertEqual(len(set(dev['maps']+hold['maps'])), 72)
        self.assertEqual(hold['seats'], [0, 1])

    def test_simulator(self):
        binary = self.folder/'mechanics'
        subprocess.run([*CXX, HERE/'tests.cpp', '-o', binary], check=True)
        subprocess.run([binary], check=True)
