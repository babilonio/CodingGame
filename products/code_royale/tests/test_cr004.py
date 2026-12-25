"""Targeted tests for CR-004 commitment fixes, economy recovery, mine preservation, tempo, training, kiting, stalls, and placement."""

import math
import tempfile
import unittest

from factory.checks import check
from factory.runner import command, execute
from products.code_royale import adapter
from products.code_royale.experiments.cr004 import build
from products.code_royale.scenarios import EMPTY, READY, turn

STRONG_TOWER = (100, 3, 1, 0, 500, 405)
WEAK_TOWER = (100, 3, 1, 0, 260, 295)
TOWER_320 = (100, 3, 1, 0, 320, 325)
TOWER_319 = (100, 3, 1, 0, 319, 324)
ENEMY_TOWER = (-1, -1, 1, 1, 400, 360)
ENEMY_BARRACKS = (-1, -1, 2, 1, 0, 0)
MINE_8 = (300, 5, 0, 0, 8, -1)
MINE_7 = (300, 5, 0, 0, 7, -1)
MINE_6 = (300, 5, 0, 0, 6, -1)
MINE_5 = (300, 5, 0, 0, 5, -1)
MINE_4 = (300, 5, 0, 0, 4, -1)
MINE_2 = (300, 3, 0, 0, 2, -1)
MINE_DEPLETED = (0, 5, 0, 0, 0, -1)
EMPTY_DEPLETED = (0, 5, -1, -1, -1, -1)
EMPTY_RICH = (200, 5, -1, -1, -1, -1)
GIANT_READY = (100, 3, 2, 0, 0, 2)


class CR004Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = tmp.name
        cls.variant = build(tmp.name)

    def decide_turns(self, geometry, turns):
        data = geometry + "".join(turns)
        lines, _ = execute(command(self.variant), data)
        pairs = adapter.responses(lines, len(turns))
        for t, (act, tr) in zip(turns, pairs, strict=True):
            adapter.check_action([act, tr], t, geometry)
        return pairs

    def decide(self, geometry, state):
        return self.decide_turns(geometry, [state])[0]

    # 1. Stale Knight commitment.
    def test_stale_first_and_second_knight_commitments_revalidated(self):
        # Two-turn 42g reproducer: turn 0 commits 2nd Knight barracks on site 5 (income=7, towers=3).
        # Turn 1 loses Knight barracks 0 and both mines (income=0, gold=42): must NOT repeat BUILD 5 BARRACKS-KNIGHT.
        geometry = (
            "6\n"
            "0 180 220 70\n1 320 350 70\n2 480 350 70\n3 320 550 70\n"
            "4 150 650 70\n5 560 650 70\n"
        )
        queens = [(400, 420, 0, -1, 80), (1720, 820, 1, -1, 80)]
        t0_sites = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER),
            (4, *MINE_7), (5, *EMPTY_DEPLETED),
        ]
        t1_sites = [
            (0, *EMPTY_DEPLETED), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER),
            (4, *EMPTY_DEPLETED), (5, *EMPTY_DEPLETED),
        ]
        t0 = turn(t0_sites, queens, gold=100, touched=-1)
        t1 = turn(t1_sites, queens, gold=42, touched=-1)
        pairs = self.decide_turns(geometry, [t0, t1])
        fresh = self.decide(geometry, t1)
        self.assertEqual(pairs[0][0], "BUILD 5 BARRACKS-KNIGHT")
        self.assertNotIn("BARRACKS-KNIGHT", pairs[1][0])
        self.assertEqual(pairs[1][0], fresh[0])

        # Funded rebuild at gold=80 or positive income rebuilds Knight barracks.
        t_gold80 = turn(t1_sites, queens, gold=80, touched=-1)
        self.assertTrue(self.decide(geometry, t_gold80)[0].endswith("BARRACKS-KNIGHT"))
        t_pos_inc = turn([
            (0, *EMPTY_DEPLETED), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER),
            (4, *MINE_2), (5, *EMPTY_DEPLETED),
        ], queens, gold=42, touched=-1)
        self.assertTrue(self.decide(geometry, t_pos_inc)[0].endswith("BARRACKS-KNIGHT"))

        # Stale 2nd Knight commitment dropped when income falls below 7.
        t1_inc6 = turn([
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER),
            (4, *MINE_6), (5, *EMPTY_DEPLETED),
        ], queens, gold=42, touched=-1)
        pairs_inc6 = self.decide_turns(geometry, [t0, t1_inc6])
        self.assertEqual(pairs_inc6[0][0], "BUILD 5 BARRACKS-KNIGHT")
        self.assertNotIn("BARRACKS-KNIGHT", pairs_inc6[1][0])

    # 2. Mirrored danger boundaries (419/420/421 at HP 25 and 100) + 0-tower defense.
    def test_mirrored_danger_boundaries(self):
        for hp in (25, 100):
            for seat in (0, 1):
                if seat == 0:
                    geo = "2\n0 100 800 70\n1 700 700 70\n"
                    q = (100, 700, 0, -1, hp)
                    e = (1720, 200, 1, -1, hp)
                    k_pos = lambda d: (100 + d, 700, 1, 0, 25)
                else:
                    geo = "2\n0 1820 800 70\n1 1220 700 70\n"
                    q = (1820, 700, 0, -1, hp)
                    e = (200, 200, 1, -1, hp)
                    k_pos = lambda d: (1820 - d, 700, 1, 0, 25)
                for dist, expected in [(419, "TOWER"), (420, "MINE"), (421, "MINE")]:
                    state = turn([(1, *EMPTY), (0, *READY)], [q, e, k_pos(dist)], gold=80, touched=0)
                    act, tr = self.decide(geo, state)
                    self.assertEqual(act, f"BUILD 1 {expected}", f"hp={hp} seat={seat} dist={dist}")
                    self.assertEqual(tr, "TRAIN 0")

    # 3. Covered economy recovery & unknown-deposit compatibility.
    def test_covered_economy_recovery_and_guards(self):
        # Tower 1 at (300, 500, range=405). Queen at (500, 500) -> gap=-205 <= -75 (stableCover).
        geo = "3\n0 100 100 70\n1 300 500 70\n2 500 600 70\n"
        # Upgrade touched productive mine at 220 and 419; kite at 219.
        s_up = [(0, *READY), (1, *STRONG_TOWER), (2, 150, 5, 0, 0, 2, -1)]
        for dist, want in [(220, "BUILD 2 MINE"), (419, "BUILD 2 MINE"), (219, "MOVE ")]:
            u = [(500, 500, 0, -1, 80), (1750, 800, 1, -1, 80), (500 + dist, 500, 1, 0, 25)]
            act, _ = self.decide(geo, turn(s_up, u, gold=40, touched=2))
            if want.startswith("MOVE"):
                self.assertTrue(act.startswith("MOVE "), f"dist={dist}: {act}")
            else:
                self.assertEqual(act, want, f"dist={dist}")

        # Low HP (35) and heavy wave (4 close knights) at dist 250 reject recovery and kite.
        u_lowhp = [(500, 500, 0, -1, 35), (1750, 800, 1, -1, 80), (750, 500, 1, 0, 25)]
        self.assertTrue(self.decide(geo, turn(s_up, u_lowhp, gold=40, touched=2))[0].startswith("MOVE "))
        u_heavy = [
            (500, 500, 0, -1, 80), (1750, 800, 1, -1, 80),
            (750, 500, 1, 0, 25), (755, 520, 1, 0, 25), (755, 480, 1, 0, 25), (760, 500, 1, 0, 25),
        ]
        self.assertTrue(self.decide(geo, turn(s_up, u_heavy, gold=40, touched=2))[0].startswith("MOVE "))

        # Shallow single cover (gap=-35 > -75) rejects mine recovery.
        u_shallow = [(670, 500, 0, -1, 80), (1750, 800, 1, -1, 80), (950, 500, 1, 0, 25)]
        self.assertNotEqual(self.decide(geo, turn(s_up, u_shallow, gold=40, touched=2))[0], "BUILD 2 MINE")

        # Fix A1 & C2: with only 1 tower, touching an empty site at dist 180 or a known deposit at dist 280
        # must drop the survival-critical 2nd TOWER immediately (never skip for kiting or a new mine).
        s_known = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY_RICH)]
        u_180 = [(500, 500, 0, -1, 80), (1750, 800, 1, -1, 80), (680, 500, 1, 0, 25)]
        self.assertEqual(self.decide(geo, turn(s_known, u_180, gold=40, touched=2))[0], "BUILD 2 TOWER")
        u_280 = [(500, 500, 0, -1, 80), (1750, 800, 1, -1, 80), (780, 500, 1, 0, 25)]
        self.assertEqual(self.decide(geo, turn(s_known, u_280, gold=40, touched=2))[0], "BUILD 2 TOWER")

        # With 2 towers, touched known productive home deposit builds MINE at dist 280 when income < 4.
        geo_2t = "4\n0 100 100 70\n1 300 500 70\n2 500 600 70\n3 250 380 70\n"
        s_known_2t = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY_RICH), (3, *STRONG_TOWER)]
        self.assertEqual(self.decide(geo_2t, turn(s_known_2t, u_280, gold=40, touched=2))[0], "BUILD 2 MINE")

        # Unknown deposit touched-empty at dist 250 still builds extra TOWER (CR-003 preserved).
        s_unknown = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY)]
        u_250 = [(500, 500, 0, -1, 40), (1750, 800, 1, -1, 40), (750, 500, 1, 0, 25)]
        self.assertEqual(self.decide(geo, turn(s_unknown, u_250, gold=40, touched=2))[0], "BUILD 2 TOWER")

        # 1-step mine approach with 2 towers at dist 340 with endpoint inside cover builds MINE;
        # when endpoint exits cover, it does NOT walk out for MINE.
        geo_in = "4\n0 100 100 70\n1 300 500 70\n2 450 650 70\n3 250 380 70\n"
        u_in = [(450, 500, 0, -1, 80), (1750, 800, 1, -1, 80), (790, 500, 1, 0, 25)]
        self.assertEqual(self.decide(geo_in, turn(s_known_2t, u_in, gold=40, touched=-1))[0], "BUILD 2 MINE")

        geo_out = "4\n0 100 100 70\n1 300 500 70\n2 750 500 70\n3 250 380 70\n"
        u_uncov = [(720, 500, 0, -1, 80), (1750, 800, 1, -1, 80), (1060, 500, 1, 0, 25)]
        self.assertNotEqual(self.decide(geo_out, turn(s_known_2t, u_uncov, gold=40, touched=-1))[0], "BUILD 2 MINE")

        geo_exit = "4\n0 100 100 70\n1 300 350 70\n2 300 650 70\n3 830 500 70\n"
        s_exit = [(0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *EMPTY_RICH)]
        # Queen (670, 500): dist to T1 & T2 = hypot(370, 150) = 399.2 <= 405 (covered=2, gap=-5.8).
        # Site 3 (830, 500, r=70): travel=60 <= 60, endpoint=(730, 500) -> dist to T1 & T2 = hypot(430, 150) = 455.4 > 405!
        u_exit = [(670, 500, 0, -1, 80), (1750, 800, 1, -1, 80), (1010, 500, 1, 0, 25)]
        self.assertNotEqual(self.decide(geo_exit, turn(s_exit, u_exit, gold=40, touched=-1))[0], "BUILD 3 MINE")

    # 4. Mine preservation & visibility-loss destroyed-mine memory.
    def test_mine_preservation_and_visibility_loss_memory(self):
        # Queen (400, 500), tower 1 (300, 500), income=5 -> 2nd tower!
        # Equal-distance rich home deposit vs depleted empty site (cap=45): picks depleted site 3.
        geo = "5\n0 150 200 70\n1 300 500 70\n2 550 420 70\n3 550 580 70\n4 150 700 70\n"
        sites = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY_RICH), (3, *EMPTY_DEPLETED), (4, *MINE_5)]
        queens = [(400, 500, 0, -1, 80), (1750, 800, 1, -1, 80)]
        self.assertEqual(self.decide(geo, turn(sites, queens, gold=80, touched=-1))[0], "BUILD 3 TOWER")

        # Fix B: for 1st tower (no penalty) and 2nd tower (45 cap), a rich home site 120 units closer beats
        # a farther depleted site (no multi-turn opening detour).
        geo_b1 = "4\n0 150 200 70\n1 480 500 70\n2 600 500 70\n3 150 700 70\n"
        s_b1 = [(0, *READY), (1, *EMPTY_RICH), (2, *EMPTY_DEPLETED), (3, *MINE_5)]
        self.assertEqual(self.decide(geo_b1, turn(s_b1, queens, gold=80, touched=-1))[0], "BUILD 1 TOWER")
        geo_b2 = "5\n0 150 200 70\n1 300 500 70\n2 520 500 70\n3 640 500 70\n4 150 700 70\n"
        s_b2 = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY_RICH), (3, *EMPTY_DEPLETED), (4, *MINE_5)]
        self.assertEqual(self.decide(geo_b2, turn(s_b2, queens, gold=80, touched=-1))[0], "BUILD 2 TOWER")

        # Destroyed-mine memory survives a turn of visibility loss (gold=-1).
        geo_mem = "4\n0 100 100 70\n1 300 400 70\n2 400 400 70\n3 200 650 70\n"
        q_mem = [(300, 500, 0, -1, 80), (1750, 800, 1, -1, 80)]
        t0 = turn([(0, *READY), (1, 180, 4, 0, 0, 4, -1), (2, *EMPTY), (3, *MINE_2)], q_mem, gold=100, touched=-1)
        t1 = turn([(0, *READY), (1, -1, 4, 0, 0, 4, -1), (2, *EMPTY), (3, *MINE_2)], q_mem, gold=100, touched=-1)
        t2 = turn([(0, *READY), (1, -1, 4, -1, -1, -1, -1), (2, *EMPTY), (3, *MINE_2)], q_mem, gold=100, touched=-1)
        pairs = self.decide_turns(geo_mem, [t0, t1, t2])
        self.assertEqual(pairs[2][0], "BUILD 2 MINE")

        # Zero-income exception still rebuilds sole destroyed deposit.
        geo_solo = "2\n0 100 100 70\n1 300 400 70\n"
        ts0 = turn([(0, *READY), (1, 180, 4, 0, 0, 4, -1)], q_mem, gold=100, touched=-1)
        ts1 = turn([(0, *READY), (1, -1, 4, -1, -1, -1, -1)], q_mem, gold=100, touched=-1)
        self.assertEqual(self.decide_turns(geo_solo, [ts0, ts1])[1][0], "BUILD 1 MINE")

        # Emergency 0-tower defense at dist 400 ignores mine preservation (picks closer rich site 1).
        geo_em = "3\n0 100 100 70\n1 500 500 70\n2 540 500 70\n"
        s_em = [(0, *READY), (1, *EMPTY_RICH), (2, *EMPTY_DEPLETED)]
        u_em = [(350, 500, 0, -1, 40), (1750, 800, 1, -1, 80), (750, 500, 1, 0, 25)]
        self.assertEqual(self.decide(geo_em, turn(s_em, u_em, gold=0, touched=-1))[0], "BUILD 1 TOWER")

    # 5. Tempo, priority, Giant gating & HP cap.
    def test_tempo_priority_and_giant_gating(self):
        geo = (
            "10\n"
            "0 200 200 70\n1 350 200 70\n2 350 450 70\n3 520 300 70\n4 450 500 70\n"
            "5 1400 200 70\n6 1550 200 70\n7 1400 500 70\n8 1550 500 70\n9 150 700 70\n"
        )
        queens = [(350, 320, 0, -1, 80), (1700, 800, 1, -1, 80)]

        # v4: 2 towers + income 6 (with safe home deposit and 4 enemy towers) builds 3rd TOWER first
        # (preferring depleted site 3 over rich home site 4) before expanding to income 8 or Giant barracks.
        s_inc6_dep = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *EMPTY_DEPLETED), (4, *EMPTY_RICH),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *ENEMY_TOWER), (9, *MINE_6),
        ]
        self.assertEqual(self.decide(geo, turn(s_inc6_dep, queens, gold=60, touched=-1))[0], "BUILD 3 TOWER")
        self.assertEqual(self.decide(geo, turn(s_inc6_dep, queens, gold=140, touched=-1))[0], "BUILD 3 TOWER")

        # v4: 2 towers + income 8 + 4 enemy towers still builds 3rd TOWER before Giant or 2nd Knight barracks.
        s_inc8_2t = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *EMPTY_DEPLETED), (4, *EMPTY_RICH),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *ENEMY_TOWER), (9, *MINE_8),
        ]
        self.assertEqual(self.decide(geo, turn(s_inc8_2t, queens, gold=60, touched=-1))[0], "BUILD 3 TOWER")

        # Rush override (2 enemy Knight barracks) also builds 3rd tower at income 6 with safe deposit.
        s_rush = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *EMPTY_DEPLETED), (4, *EMPTY_RICH),
            (5, *ENEMY_BARRACKS), (6, *ENEMY_BARRACKS), (7, *EMPTY), (8, *EMPTY), (9, *MINE_6),
        ]
        self.assertEqual(self.decide(geo, turn(s_rush, queens, gold=60, touched=-1))[0], "BUILD 3 TOWER")

        # With 3 towers, income 6 with safe home deposit expands to income 8 before Giant barracks.
        s_inc6_dep_3t = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER), (4, *EMPTY_RICH),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *ENEMY_TOWER), (9, *MINE_6),
        ]
        self.assertEqual(self.decide(geo, turn(s_inc6_dep_3t, queens, gold=60, touched=-1))[0], "BUILD 4 MINE")
        self.assertEqual(self.decide(geo, turn(s_inc6_dep_3t, queens, gold=140, touched=-1))[0], "BUILD 4 MINE")

        # With 3 towers, income 8 against 4 enemy towers builds Giant barracks.
        s_inc8 = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER), (4, *EMPTY_RICH),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *ENEMY_TOWER), (9, *MINE_8),
        ]
        self.assertIn("BARRACKS-GIANT", self.decide(geo, turn(s_inc8, queens, gold=60, touched=-1))[0])

        # With 3 towers, income 6 with NO safe home deposits falls back to Giant barracks.
        s_inc6_nodep = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER), (4, *EMPTY_DEPLETED),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *ENEMY_TOWER), (9, *MINE_6),
        ]
        self.assertIn("BARRACKS-GIANT", self.decide(geo, turn(s_inc6_nodep, queens, gold=60, touched=-1))[0])

        # Giant hysteresis (3 towers) keeps commitment at 3 enemy towers when funded, cancels at 2 or income 5.
        s_hyst3 = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER), (4, *EMPTY_RICH),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *EMPTY), (9, *MINE_8),
        ]
        s_drop2 = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER), (4, *EMPTY_RICH),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *EMPTY), (8, *EMPTY), (9, *MINE_8),
        ]
        s_drop_inc5 = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER), (4, *EMPTY_RICH),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *ENEMY_TOWER), (9, *MINE_5),
        ]
        p_hyst = self.decide_turns(geo, [turn(s_hyst3 if i else s_inc8, queens, gold=60, touched=-1) for i in range(2)])
        self.assertIn("BARRACKS-GIANT", p_hyst[0][0])
        self.assertIn("BARRACKS-GIANT", p_hyst[1][0])
        self.assertNotIn("BARRACKS-GIANT", self.decide_turns(geo, [turn(s_inc8, queens, 60, -1), turn(s_drop2, queens, 60, -1)])[1][0])
        self.assertNotIn("BARRACKS-GIANT", self.decide_turns(geo, [turn(s_inc8, queens, 60, -1), turn(s_drop_inc5, queens, 60, -1)])[1][0])

        # Tower-loss preemption: losing 3rd tower preempts committed MINE (at income 6) and BARRACKS-GIANT (at income 8).
        p_loss_mine = self.decide_turns(geo, [turn(s_inc6_dep_3t, queens, 60, -1), turn(s_inc6_dep, queens, 60, -1)])
        self.assertEqual(p_loss_mine[0][0], "BUILD 4 MINE")
        self.assertEqual(p_loss_mine[1][0], "BUILD 3 TOWER")
        p_loss_giant = self.decide_turns(geo, [turn(s_inc8, queens, 60, -1), turn(s_inc8_2t, queens, 60, -1)])
        self.assertIn("BARRACKS-GIANT", p_loss_giant[0][0])
        self.assertEqual(p_loss_giant[1][0], "BUILD 3 TOWER")

        # Income-drop preemption: dropping from income 6 to 4 preempts committed 3rd TOWER to MINE.
        s_inc4_dep = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *EMPTY_DEPLETED), (4, *EMPTY_RICH),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *ENEMY_TOWER), (9, *MINE_4),
        ]
        p_eco = self.decide_turns(geo, [turn(s_inc6_dep, queens, 60, -1), turn(s_inc4_dep, queens, 60, -1)])
        self.assertEqual(p_eco[0][0], "BUILD 3 TOWER")
        self.assertEqual(p_eco[1][0], "BUILD 4 MINE")

        # Fix C1: with 2 towers and income=8 (<4 hostile towers), finish 3rd defensive tower before 2nd Knight barracks.
        s_c1 = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *EMPTY_DEPLETED), (4, *EMPTY_DEPLETED),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *EMPTY), (9, *MINE_8),
        ]
        self.assertTrue(self.decide(geo, turn(s_c1, queens, gold=80, touched=-1))[0].endswith(" TOWER"))

        # Touched tower HP cap (Fix C2): core umbrella (<=2 towers) upgrades touched 320 HP tower even at income 4;
        # 3rd tower skips 320 HP at income 4 to expand mines, and upgrades at income 6.
        s_cap4_2t = [
            (0, *READY), (1, *TOWER_320), (2, *STRONG_TOWER), (3, *EMPTY_DEPLETED), (4, *EMPTY_RICH),
            (5, *EMPTY), (6, *EMPTY), (7, *EMPTY), (8, *EMPTY), (9, *MINE_4),
        ]
        s_cap4_3t = [
            (0, *READY), (1, *TOWER_320), (2, *STRONG_TOWER), (3, *STRONG_TOWER), (4, *EMPTY_RICH),
            (5, *EMPTY), (6, *EMPTY), (7, *EMPTY), (8, *EMPTY), (9, *MINE_4),
        ]
        s_cap6_3t = [
            (0, *READY), (1, *TOWER_320), (2, *STRONG_TOWER), (3, *STRONG_TOWER), (4, *EMPTY_RICH),
            (5, *EMPTY), (6, *EMPTY), (7, *EMPTY), (8, *EMPTY), (9, *MINE_6),
        ]
        self.assertEqual(self.decide(geo, turn(s_cap4_2t, queens, gold=60, touched=1))[0], "BUILD 1 TOWER")
        self.assertEqual(self.decide(geo, turn(s_cap4_3t, queens, gold=60, touched=1))[0], "BUILD 4 MINE")
        self.assertEqual(self.decide(geo, turn(s_cap6_3t, queens, gold=60, touched=1))[0], "BUILD 1 TOWER")

    # 6. Training: Giant gating, 8 vs 9 turns, drought guard, ETA escort, capped double-wave sync.
    def test_training_siege_escort_and_sync(self):
        geo = (
            "10\n"
            "0 200 200 70\n1 350 200 70\n2 350 450 70\n3 200 450 70\n4 550 300 70\n"
            "5 1400 200 70\n6 1550 200 70\n7 1400 500 70\n8 1550 500 70\n9 150 700 70\n"
        )
        queens = [(550, 420, 0, -1, 80), (1700, 800, 1, -1, 80)]

        def make_sites(mine, enemy_t=4, giant=GIANT_READY, k1=STRONG_TOWER):
            et = [ENEMY_TOWER if i < enemy_t else EMPTY for i in range(4)]
            return [
                (0, *READY), (1, *k1), (2, *STRONG_TOWER), (3, *STRONG_TOWER), (4, *giant),
                (5, *et[0]), (6, *et[1]), (7, *et[2]), (8, *et[3]), (9, *mine),
            ]

        # Zero income 80/139 -> Knight.
        for g in (80, 139):
            self.assertEqual(self.decide(geo, turn(make_sites(MINE_DEPLETED), queens, g, -1))[1], "TRAIN 0")

        # Income 5 -> Knight (intentional CR-004 change vs CR-003 saving at income 5).
        self.assertEqual(self.decide(geo, turn(make_sites(MINE_5), queens, 100, -1))[1], "TRAIN 0")

        # Reserve exhaustion (< need) -> Knight.
        low_res = (30, 5, 0, 0, 8, -1)
        self.assertEqual(self.decide(geo, turn(make_sites(low_res), queens, 80, -1))[1], "TRAIN 0")

        # Exact 8 vs 9 turns to Giant at gold=80 (need=60).
        self.assertEqual(self.decide(geo, turn(make_sites(MINE_8), queens, 80, -1))[1], "TRAIN")
        self.assertEqual(self.decide(geo, turn(make_sites(MINE_7), queens, 80, -1))[1], "TRAIN 0")

        # Funded Giant purchase (income=6, gold=140) and surplus (income=0, gold=220 trains both).
        self.assertEqual(self.decide(geo, turn(make_sites(MINE_6), queens, 140, -1))[1], "TRAIN 4")
        self.assertEqual(self.decide(geo, turn(make_sites(MINE_DEPLETED), queens, 220, -1))[1], "TRAIN 4 0")

        # 18-turn Knight drought guard forces Knight over Giant at gold=140; at gold=220 trains both.
        drought = [turn(make_sites(MINE_6), queens, 70, -1)] * 18
        d_knight = self.decide_turns(geo, [*drought, turn(make_sites(MINE_6), queens, 140, -1)])
        self.assertEqual(d_knight[-1][1], "TRAIN 0")
        d_both = self.decide_turns(geo, [*drought, turn(make_sites(MINE_6), queens, 220, -1)])
        self.assertEqual(d_both[-1][1], "TRAIN 4 0")

        # Late-game bypass (turn > 210 stops saving for Giant).
        late = [turn(make_sites(MINE_8), queens, 80, -1)] * 212
        late_p = self.decide_turns(geo, late)
        self.assertEqual(late_p[0][1], "TRAIN")
        self.assertEqual(late_p[211][1], "TRAIN 0")

        # Unified ETA escort hold & 3-turn cap (training Giant cd=6, dist ~855 -> giantEta=17.1 > knightEta=10.5+1.5).
        giant_cd6 = (100, 3, 2, 0, 6, 2)
        esc_turns = [turn(make_sites(MINE_6, enemy_t=3, giant=giant_cd6), queens, 100, -1)] * 4
        esc_p = self.decide_turns(geo, esc_turns)
        self.assertEqual([p[1] for p in esc_p], ["TRAIN", "TRAIN", "TRAIN", "TRAIN 0"])

        # Double-wave sync (no Giant barracks): 0/1 tower trains immediately; 2 towers requires income >= 8 and caps at 4;
        # 3 towers requires income >= 7 and caps at 8; rush bypasses sync.
        k_cd3 = (100, 3, 2, 0, 3, 0)
        self.assertEqual(self.decide(geo, turn(make_sites(MINE_8, enemy_t=1, giant=STRONG_TOWER, k1=k_cd3), queens, 100, -1))[1], "TRAIN 0")
        self.assertEqual(self.decide(geo, turn(make_sites(MINE_7, enemy_t=2, giant=STRONG_TOWER, k1=k_cd3), queens, 130, -1))[1], "TRAIN 0")
        sync2 = self.decide_turns(geo, [turn(make_sites(MINE_8, enemy_t=2, giant=STRONG_TOWER, k1=k_cd3), queens, 130, -1)] * 5)
        self.assertEqual([p[1] for p in sync2], ["TRAIN", "TRAIN", "TRAIN", "TRAIN", "TRAIN 0"])

        k_cd6 = (100, 3, 2, 0, 6, 0)
        sync3 = self.decide_turns(geo, [turn(make_sites(MINE_7, enemy_t=3, giant=STRONG_TOWER, k1=k_cd6), queens, 104, -1)] * 9)
        self.assertEqual([p[1] for p in sync3[:8]], ["TRAIN"] * 8)
        self.assertEqual(sync3[8][1], "TRAIN 0")

        # Rush bypass (enemy knight at dist 259 < 260) trains immediately instead of waiting for double wave.
        u_rush = [*queens, (550 + 259, 420, 1, 0, 25)]
        self.assertEqual(self.decide(geo, turn(make_sites(MINE_7, enemy_t=3, giant=STRONG_TOWER, k1=k_cd6), u_rush, 104, -1))[1], "TRAIN 0")

    # 7. Kiting: wall/corner avoidance, central overlap, 10-Knight active movement, uncovered retreat.
    def test_kiting_wall_corner_overlap_and_uncovered_retreat(self):
        # Mirrored bottom-corner avoidance: queen near bottom wall inside large tower umbrella, knight pushing north/inward.
        for x, tx in [(110, 420), (1810, 1500)]:
            geo = f"2\n0 100 100 70\n1 {tx} 720 70\n"
            sites = [(0, *READY), (1, 100, 3, 1, 0, 500, 450)]
            units = [(x, 910, 0, -1, 50), (1920 - x, 150, 1, -1, 80), (x, 720, 1, 0, 25)]
            act, _ = self.decide(geo, turn(sites, units, gold=40, touched=-1))
            self.assertTrue(act.startswith("MOVE "))
            _, xs, ys = act.split()
            nx, ny = int(xs), int(ys)
            self.assertLess(ny, 910, f"Corner queen failed to move off bottom wall: {(x, 910)} -> {(nx, ny)}")

        # Fix A2 (947926859): queen at (115, 480) near home tower (150, 480) with knight at (300, 480)
        # stays near her home tower instead of fleeing east across the map.
        geo_home = "2\n0 150 220 70\n1 150 480 70\n"
        s_home = [(0, *READY), (1, *STRONG_TOWER)]
        u_home = [(115, 620, 0, -1, 60), (1750, 500, 1, -1, 80), (300, 620, 1, 0, 25)]
        act_home, _ = self.decide(geo_home, turn(s_home, u_home, gold=40, touched=-1))
        self.assertTrue(act_home.startswith("MOVE "))
        _, hx, _ = act_home.split()
        self.assertLess(int(hx), 220, f"Home-tower queen fled east: {act_home}")

        # Central overlap preference with equal hits.
        geo_ov = "3\n0 100 100 70\n1 350 500 70\n2 650 500 70\n"
        s_ov = [(0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER)]
        u_ov = [(500, 700, 0, -1, 60), (1750, 800, 1, -1, 80), (500, 910, 1, 0, 25)]
        act_ov, _ = self.decide(geo_ov, turn(s_ov, u_ov, gold=40, touched=-1))
        self.assertTrue(act_ov.startswith("MOVE "))
        _, _, oy = act_ov.split()
        self.assertLess(int(oy), 700)

        # 10-Knight active movement inside 3 overlapping towers.
        geo10 = "4\n0 150 150 70\n1 500 220 70\n2 350 450 70\n3 650 450 70\n"
        s10 = [(0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER)]
        towers = [(500, 220), (350, 450), (650, 450)]
        qx, qy = 500, 350
        knights = [
            (460, 320, 1, 0, 25), (470, 380, 1, 0, 25), (445, 350, 1, 0, 25),
            (490, 300, 1, 0, 25), (485, 405, 1, 0, 25), (430, 315, 1, 0, 25),
            (430, 390, 1, 0, 25), (410, 350, 1, 0, 25), (515, 310, 1, 0, 25),
            (510, 395, 1, 0, 25),
        ]
        act10, _ = self.decide(geo10, turn(s10, [(qx, qy, 0, -1, 50), (1750, 800, 1, -1, 80), *knights], 40, -1))
        self.assertTrue(act10.startswith("MOVE "))
        _, xs, ys = act10.split()
        self.assertNotEqual((int(xs), int(ys)), (qx, qy))
        self.assertLessEqual(min(math.hypot(int(xs) - tx, int(ys) - ty) - 405.0 for tx, ty in towers), 0.0)

        # Uncovered forced retreat drops gap by >= 25.
        geo_ret = "2\n0 100 100 70\n1 300 500 70\n"
        s_ret = [(0, *READY), (1, *STRONG_TOWER)]
        u_ret = [(1000, 500, 0, -1, 50), (1750, 500, 1, -1, 80),
                 (850, 500, 1, 0, 25), (855, 535, 1, 0, 25), (855, 465, 1, 0, 25)]
        act_ret, _ = self.decide(geo_ret, turn(s_ret, u_ret, 40, -1))
        self.assertTrue(act_ret.startswith("MOVE "))
        _, rx, ry = act_ret.split()
        self.assertLessEqual(math.hypot(int(rx) - 300, int(ry) - 500) - 405.0,
                             math.hypot(1000 - 300, 0) - 405.0 - 25.0)

    # 8. Stall recovery: first tower at 419, untouched inside 60 travel, sole critical tower, sole first tower.
    def test_stall_recovery_edge_cases(self):
        # Blocked first tower at dist 419: detours at stall 2, replans to site 2 at stall 6.
        geo = "4\n0 400 500 70\n1 600 500 70\n2 400 900 70\n3 100 100 70\n"
        sites = [(0, *READY), (1, *EMPTY), (2, *EMPTY), (3, *MINE_2)]
        units = [(200, 500, 0, -1, 80), (1750, 800, 1, -1, 80), (200, 81, 1, 0, 25)]
        pairs = self.decide_turns(geo, [turn(sites, units, gold=40, touched=-1)] * 7)
        self.assertEqual(pairs[0][0], "BUILD 1 TOWER")
        self.assertEqual(pairs[1][0], "BUILD 1 TOWER")
        self.assertTrue(pairs[2][0].startswith("MOVE "), f"Expected detour at stall 2, got {pairs[2][0]}")
        self.assertEqual(pairs[6][0], "BUILD 2 TOWER")

        # Sole obstructed first tower at dist 419 emits evade MOVE on turn 7 instead of repeating blocked target.
        geo_sole = "2\n0 400 500 70\n1 600 500 70\n"
        s_sole = [(0, *READY), (1, *EMPTY)]
        p_sole = self.decide_turns(geo_sole, [turn(s_sole, units, gold=40, touched=-1)] * 8)
        self.assertEqual(p_sole[0][0], "BUILD 1 TOWER")
        self.assertTrue(p_sole[6][0].startswith("MOVE "), f"Expected evade MOVE on sole blacklist, got {p_sole[6][0]}")

        # Blocked approach inside travel <= 60 when untouched (dist=145, r=70 -> travel=45 <= 60).
        geo_in60 = "4\n0 100 100 70\n1 345 500 70\n2 200 700 70\n3 150 300 70\n"
        s_in60 = [(0, *READY), (1, *EMPTY), (2, *EMPTY), (3, *MINE_2)]
        u_in60 = [(200, 500, 0, -1, 80), (1750, 800, 1, -1, 80)]
        p_in60 = self.decide_turns(geo_in60, [turn(s_in60, u_in60, gold=100, touched=-1)] * 7)
        self.assertEqual(p_in60[0][0], "BUILD 1 MINE")
        self.assertEqual(p_in60[1][0], "BUILD 1 MINE")
        self.assertTrue(p_in60[2][0].startswith("MOVE "), f"Expected detour at travel<=60 stall 2, got {p_in60[2][0]}")
        self.assertEqual(p_in60[6][0], "BUILD 2 MINE")

        # Sole critical-tower blacklist does not crash.
        geo_crit = "4\n0 150 150 70\n1 900 500 70\n2 250 750 70\n3 400 350 70\n"
        crit_tower = (100, 3, 1, 0, 160, 235)
        s_crit = [(0, *READY), (1, *crit_tower), (2, *MINE_4), (3, *EMPTY)]
        p_crit = self.decide_turns(
            geo_crit,
            [turn(s_crit, [(200, 500, 0, -1, 80), (1700, 800, 1, -1, 80)], 100, -1)] * 8,
        )
        self.assertEqual(p_crit[0][0], "BUILD 1 TOWER")
        self.assertNotEqual(p_crit[6][0], "BUILD 1 TOWER")

    # 9. Mirrored forward barracks placement & rich-mine protection (with 3 towers for wantSecondKnight).
    def test_mirrored_forward_barracks_placement(self):
        for seat in (0, 1):
            if seat == 0:
                geo = (
                    "8\n0 450 200 70\n1 450 300 70\n2 450 550 70\n"
                    "3 200 420 70\n4 700 420 70\n5 1300 420 70\n6 150 750 70\n7 300 220 70\n"
                )
                queens = [(450, 420, 0, -1, 80), (1750, 420, 1, -1, 80)]
            else:
                geo = (
                    "8\n0 1470 200 70\n1 1470 300 70\n2 1470 550 70\n"
                    "3 1720 420 70\n4 1220 420 70\n5 620 420 70\n6 1770 750 70\n7 1620 220 70\n"
                )
                queens = [(1470, 420, 0, -1, 80), (170, 420, 1, -1, 80)]
            # Site 3 (rear) and site 4 (forward) are equidistant from queen and both covered;
            # site 5 is uncovered across mid-map; both 3 & 4 are depleted.
            sites = [
                (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER),
                (3, *EMPTY_DEPLETED), (4, *EMPTY_DEPLETED), (5, *EMPTY_DEPLETED),
                (6, *MINE_8), (7, *STRONG_TOWER),
            ]
            self.assertEqual(self.decide(geo, turn(sites, queens, 80, -1))[0], "BUILD 4 BARRACKS-KNIGHT", f"seat={seat}")

            # If forward site 4 is a rich home deposit, prefer depleted site 3 instead of paving over it.
            sites_rich = [
                (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER),
                (3, *EMPTY_DEPLETED), (4, *EMPTY_RICH), (5, *EMPTY_DEPLETED),
                (6, *MINE_8), (7, *STRONG_TOWER),
            ]
            self.assertEqual(self.decide(geo, turn(sites_rich, queens, 80, -1))[0], "BUILD 3 BARRACKS-KNIGHT", f"seat={seat}")

    # 10. Astra v2 review regressions: low-income fallback stall, critical repair preemption, fallback 2nd-tower cap.
    def test_astra_v2_review_regressions(self):
        # P2: low-income fallback tower with no deposits must detour at stall 2 and switch at stall 6.
        geo_low = "4\n0 400 500 70\n1 600 500 70\n2 400 900 70\n3 100 100 70\n"
        s_low = [(0, *READY), (1, *EMPTY_DEPLETED), (2, *EMPTY_DEPLETED), (3, *MINE_2)]
        u_low = [(200, 500, 0, -1, 80), (1750, 800, 1, -1, 80)]
        p_low = self.decide_turns(geo_low, [turn(s_low, u_low, gold=80, touched=-1)] * 12)
        self.assertEqual(p_low[0][0], "BUILD 1 TOWER")
        self.assertEqual(p_low[1][0], "BUILD 1 TOWER")
        self.assertTrue(p_low[2][0].startswith("MOVE "), f"Expected detour at stall 2, got {p_low[2][0]}")
        self.assertEqual(p_low[6][0], "BUILD 2 TOWER")
        self.assertNotIn("BUILD 1 TOWER", [a for a, _ in p_low[6:]])

        # P3 #1: newly critical tower (< 200 HP) must preempt a committed noncritical repair.
        geo_pre = "3\n0 150 150 70\n1 380 500 70\n2 720 500 70\n"
        u_pre = [(200, 500, 0, -1, 80), (1750, 800, 1, -1, 80)]
        t0_pre = turn([(0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER)], u_pre, gold=80, touched=-1)
        crit_150 = (100, 3, 1, 0, 150, 225)
        t1_pre = turn([(0, *READY), (1, *STRONG_TOWER), (2, *crit_150)], u_pre, gold=80, touched=-1)
        p_pre = self.decide_turns(geo_pre, [t0_pre, t1_pre])
        self.assertEqual(p_pre[0][0], "BUILD 1 TOWER")
        self.assertEqual(p_pre[1][0], "BUILD 2 TOWER")

        # P3 #2: fallback 2nd tower (income=3, deposits empty) honors the same 45.0 preservation cap as income=5.
        geo_cap = "5\n0 150 200 70\n1 300 500 70\n2 520 500 70\n3 640 500 70\n4 150 700 70\n"
        u_cap = [(400, 500, 0, -1, 80), (1000, 500, 1, -1, 80)]
        mine_3 = (300, 5, 0, 0, 3, -1)
        s_cap3 = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY_RICH), (3, *EMPTY_DEPLETED), (4, *mine_3)]
        s_cap5 = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY_RICH), (3, *EMPTY_DEPLETED), (4, *MINE_5)]
        self.assertEqual(self.decide(geo_cap, turn(s_cap3, u_cap, gold=80, touched=-1))[0], "BUILD 2 TOWER")
        self.assertEqual(self.decide(geo_cap, turn(s_cap5, u_cap, gold=80, touched=-1))[0], "BUILD 2 TOWER")

    # 11. All 17 strategy contracts, 3-turn training sequence, and latency bounds.
    def test_strategy_contracts_and_timing(self):
        r1 = check(adapter, self.variant, "strategy", 5000, 995, self.folder)
        self.assertEqual(r1["verdict"], "PASS")
        self.assertLess(r1["candidate"]["synthetic"]["first_ms"], 1000.0)
        self.assertLess(r1["candidate"]["synthetic"]["max_later_ms"], 50.0)
        r2 = check(adapter, self.variant, "strategy", 1000, 1337, self.folder)
        self.assertEqual(r2["verdict"], "PASS")
        self.assertLess(r2["candidate"]["synthetic"]["first_ms"], 1000.0)
        self.assertLess(r2["candidate"]["synthetic"]["max_later_ms"], 50.0)


if __name__ == "__main__":
    unittest.main()
