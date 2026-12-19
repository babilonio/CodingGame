"""Targeted reconstructions of the CR-002 early queen death failure mode and defenses."""

import math
import tempfile
import unittest

from factory.checks import check
from factory.runner import command, execute
from products.code_royale import adapter
from products.code_royale.experiments.cr002 import build
from products.code_royale.scenarios import EMPTY, READY, turn

STRONG_TOWER = (100, 3, 1, 0, 500, 405)
ENEMY_TOWER = (-1, -1, 1, 1, 400, 360)


class QueenSurvivalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = tmp.name
        cls.variant = build(tmp.name)

    def decide(self, geometry, state, baseline=False):
        program = adapter.CANDIDATE if baseline else self.variant
        lines, _ = execute(command(program), geometry + state)
        return adapter.check_action(lines, state, geometry)

    def test_kites_inside_tower_umbrella_instead_of_standing_still_under_knights(self):
        # Reconstructs 947228060 / 947227524: queen touching a healthy friendly tower while knights are point-blank.
        geometry = "3\n0 1600 700 70\n1 1400 700 70\n2 1750 200 70\n"
        sites = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY)]
        # Queen at (1500, 700) touching tower 1 at (1400, 700), knights approaching from the left at (1360, 700).
        units = [
            (1500, 700, 0, -1, 25),
            (200, 200, 1, -1, 25),
            (1360, 700, 1, 0, 25),
            (1370, 720, 1, 0, 25),
            (1370, 680, 1, 0, 25),
        ]
        state = turn(sites, units, gold=40, touched=1)
        old_act, _ = self.decide(geometry, state, baseline=True)
        new_act, _ = self.decide(geometry, state)
        self.assertEqual(old_act, "BUILD 1 TOWER")
        self.assertTrue(new_act.startswith("MOVE "), f"Expected kiting MOVE, got {new_act}")
        _, xs, ys = new_act.split()
        x, y = int(xs), int(ys)
        # Must move away from knights (x > 1500) while staying inside tower 1's radius (405) and outside site 0 (r=70+30).
        self.assertGreater(x, 1500)
        self.assertLessEqual(math.hypot(x - 1400, y - 700), 405)
        self.assertGreaterEqual(math.hypot(x - 1600, y - 700), 100)

    def test_drops_extra_tower_when_touching_empty_site_with_approaching_knights(self):
        geometry = "3\n0 1750 800 70\n1 1400 700 70\n2 1550 550 70\n"
        sites = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY)]
        units = [
            (1550, 650, 0, -1, 40),
            (200, 200, 1, -1, 40),
            (1300, 650, 1, 0, 25),
        ]
        state = turn(sites, units, gold=40, touched=2)
        act, _ = self.decide(geometry, state)
        self.assertEqual(act, "BUILD 2 TOWER")

    def test_avoids_walking_into_knights_for_first_tower(self):
        # Two empty sites equidistant from queen: site 1 is toward the knight, site 2 is away from the knight.
        geometry = "3\n0 1750 850 70\n1 1100 500 70\n2 1500 500 70\n"
        sites = [(0, *READY), (1, *EMPTY), (2, *EMPTY)]
        units = [
            (1300, 500, 0, -1, 25),
            (200, 200, 1, -1, 25),
            (950, 500, 1, 0, 25),
        ]
        state = turn(sites, units, gold=40, touched=-1)
        act, _ = self.decide(geometry, state)
        self.assertEqual(act, "BUILD 2 TOWER")

    def test_anti_turtle_giant_barracks_and_training(self):
        geometry = (
            "11\n"
            "0 200 200 70\n1 350 200 70\n2 350 450 70\n3 200 450 70\n4 550 300 70\n"
            "5 1400 200 70\n6 1550 200 70\n7 1400 500 70\n8 1550 500 70\n"
            "9 150 700 70\n10 350 700 70\n"
        )
        mine_full = (200, 5, 0, 0, 5, -1)
        sites_build = [
            (0, *READY),
            (1, *STRONG_TOWER),
            (2, *STRONG_TOWER),
            (3, *STRONG_TOWER),
            (4, *EMPTY),
            (5, *ENEMY_TOWER),
            (6, *ENEMY_TOWER),
            (7, *ENEMY_TOWER),
            (8, *ENEMY_TOWER),
            (9, *mine_full),
            (10, *mine_full),
        ]
        queens = [(550, 420, 0, -1, 80), (1700, 800, 1, -1, 80)]
        act, _ = self.decide(geometry, turn(sites_build, queens, gold=60, touched=-1))
        self.assertEqual(act, "BUILD 4 BARRACKS-GIANT")

        # Once giant barracks exists at site 4 and gold >= 140, trains giant against 4 enemy towers.
        giant_ready = (100, 3, 2, 0, 0, 2)
        sites_train = [
            (0, *READY),
            (1, *STRONG_TOWER),
            (2, *STRONG_TOWER),
            (3, *STRONG_TOWER),
            (4, *giant_ready),
            (5, *ENEMY_TOWER),
            (6, *ENEMY_TOWER),
            (7, *ENEMY_TOWER),
            (8, *ENEMY_TOWER),
            (9, *mine_full),
            (10, *mine_full),
        ]
        _, tr = self.decide(geometry, turn(sites_train, queens, gold=140, touched=-1))
        self.assertEqual(tr, "TRAIN 4")

    def test_strategy_contracts_pass(self):
        result = check(adapter, self.variant, "strategy", 300, 995, self.folder)
        self.assertEqual(result["verdict"], "PASS")
