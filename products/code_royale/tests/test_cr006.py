"""CR-006 regressions with no private input or online dependency."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from products.code_royale import adapter
from products.code_royale.contracts import strategy_cases, training_sequence
from products.code_royale.experiments.cr006.build import HERE, CXX
from products.code_royale.scenarios import turn, QUEENS, MINE, READY, EMPTY


class CR006Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        for name in ("candidate", "mechanics", "replay"):
            subprocess.run([*CXX, HERE/f"{name}.cpp", "-o", cls.folder/name], check=True)

    def decide(self, geometry, states):
        data = geometry+"".join(states)
        replies = [subprocess.check_output([self.folder/"candidate"], input=data,
                                           text=True, timeout=5).splitlines() for _ in range(2)]
        self.assertEqual(*replies)
        pairs = adapter.responses(replies[0], len(states))
        for pair, state in zip(pairs, states):
            adapter.check_action(pair, state, geometry)
        return pairs

    def test_mechanics(self):
        subprocess.run([self.folder/"mechanics"], check=True, timeout=5)

    def test_diagnostic_geometry(self):
        for seed, digest in [
            (101, "255c242675ac4bdc4a10c7505647282799e5fa533bf54b9e4ea878649ce5b991"),
            (202, "530a114ede1ef3e898af795d7dbeda7cf36f4c495d4a13c44b7abb26805eb66f"),
        ]:
            geo, end = subprocess.check_output([self.folder/"replay"],
                                                input=f"{seed} 0\n".encode()).splitlines(True)
            self.assertEqual(hashlib.sha256(geo).hexdigest(), digest)
            self.assertEqual(end, b"0 80 80\n")

    def test_profile_limits(self):
        data = "101 0\n"+"WAIT\nTRAIN\n"*500
        for model, turns in [([], 250), (["pinned"], 200)]:
            out = subprocess.check_output([self.folder/"replay", *model], input=data, text=True)
            self.assertEqual(out.splitlines()[-1], f"{turns} 80 80")

    def test_negative_counts(self):
        for data in ("-1\n", "0\n100 -1\n-1\n"):
            p = subprocess.run([self.folder/"candidate"], input=data, capture_output=True, text=True)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (1, "", ""))

    def test_strategy_contract(self):
        for label, data, expected in strategy_cases():
            with self.subTest(case=label):
                geometry, request = adapter.split_input(data)
                answer, = self.decide(geometry, [request])
                if expected:
                    self.assertEqual(answer, expected)
        geometry, states, expected = training_sequence()
        self.assertEqual(self.decide(geometry, states), expected)

    def test_one_giant_per_turn(self):
        geometry = "7\n"+"".join(f"{i} {180+200*i} 300 70\n" for i in range(7))
        giants = [(i, 80, 3, 2, 0, 0, 2) for i in (0, 1)]
        mines = [(i, 80, 3, 0, 0, 3, -1) for i in (2, 3)]
        towers = [(i, -1, -1, 1, 1, 380, 350) for i in (4, 5, 6)]
        (_, train), = self.decide(geometry, [turn(giants+mines+towers, QUEENS, 300)])
        self.assertEqual(train, "TRAIN 1")

    def test_terminal_mine_and_crowded_fallback(self):
        geometry = "3\n10 200 300 70\n17 600 400 70\n24 130 600 70\n"
        state = turn([(10, *MINE), (17, *READY), (24, *EMPTY)], QUEENS, 80, 10)
        orders = self.decide(geometry, [state]*250)
        self.assertEqual(orders[0], ("BUILD 10 MINE", "TRAIN 17"))
        for action, train in orders[-4:]:
            self.assertNotIn("MINE", action)
            self.assertEqual(train, "TRAIN")
        crowded = turn([(10, *MINE), (17, 100, 3, 1, 0, 300, 315), (24, *EMPTY)],
                       QUEENS+[(250+i, 300, 1, 0, 20) for i in range(33)])
        self.assertEqual(self.decide(geometry, [crowded]), [("BUILD 17 TOWER", "TRAIN")])

    def test_disjoint_balanced_seeds(self):
        cfg = json.loads((HERE/"manifest.json").read_text())
        self.assertEqual(len(set(cfg["dev"]+cfg["holdout"])), 160)
        for split, repeats in [("dev", 2), ("holdout", 8)]:
            draws = [(((s ^ 0x5DEECE66D)*0x5DEECE66D+11) >> 44) & 15 for s in cfg[split]]
            self.assertEqual(sorted(draws), sorted(list(range(16))*repeats))
