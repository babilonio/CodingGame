"""Targeted tests for CR-003 survival, economy, siege, sync training, and obstacle detour fixes."""

import math
import tempfile
import unittest

from factory.checks import check
from factory.runner import command, execute
from products.code_royale import adapter
from products.code_royale.experiments.cr003 import build
from products.code_royale.scenarios import EMPTY, READY, turn

STRONG_TOWER = (100, 3, 1, 0, 500, 405)
WEAK_TOWER = (100, 3, 1, 0, 260, 295)
ENEMY_TOWER = (-1, -1, 1, 1, 400, 360)
ENEMY_BARRACKS = (-1, -1, 2, 1, 0, 0)
MINE_GOOD = (200, 5, 0, 0, 5, -1)
MINE_MID = (200, 3, 0, 0, 3, -1)
MINE_LOW = (200, 2, 0, 0, 2, -1)
GIANT_READY = (100, 3, 2, 0, 0, 2)


class CR003Tests(unittest.TestCase):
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

    # 1. Uncovered kiting spiral regression & emergency tower drop.
    def test_uncovered_queen_forces_retreat_toward_tower_umbrella(self):
        # Queen at (1000, 500) outside tower 1 at (300, 500, range=405 -> edge at x=705, gap=295).
        # Eight knights placed between queen and tower: queen must still strictly reduce gap to cover.
        geometry = "2\n0 100 100 70\n1 300 500 70\n"
        sites = [(0, *READY), (1, *STRONG_TOWER)]
        knights = [
            (850, 500, 1, 0, 25),
            (855, 535, 1, 0, 25),
            (855, 465, 1, 0, 25),
            (880, 560, 1, 0, 25),
            (880, 440, 1, 0, 25),
            (910, 510, 1, 0, 25),
            (910, 490, 1, 0, 25),
            (940, 500, 1, 0, 25),
        ]
        qx, qy = 1000, 500
        prev_gap = math.hypot(qx - 300, qy - 500) - 405
        turns = []
        for _ in range(3):
            units = [(qx, qy, 0, -1, 50), (1750, 500, 1, -1, 80), *knights]
            t = turn(sites, units, gold=40, touched=-1)
            turns.append(t)
            act, _ = self.decide_turns(geometry, turns)[-1]
            self.assertTrue(act.startswith("MOVE "), f"Expected forced retreat MOVE, got {act}")
            _, xs, ys = act.split()
            nx, ny = int(xs), int(ys)
            new_gap = math.hypot(nx - 300, ny - 500) - 405
            self.assertLessEqual(new_gap, prev_gap - 25.0, f"Gap did not drop by >=25: {prev_gap} -> {new_gap}")
            qx, qy = nx, ny
            prev_gap = new_gap

    def test_uncovered_queen_drops_emergency_tower_even_at_point_blank(self):
        # Touching empty site 2 while uncovered and minKnightDist=120 (<=145) must drop TOWER immediately.
        geometry = "3\n0 100 100 70\n1 250 500 70\n2 1000 500 70\n"
        sites = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY)]
        units = [(1000, 600, 0, -1, 30), (1750, 500, 1, -1, 80), (1120, 600, 1, 0, 25)]
        act, _ = self.decide(geometry, turn(sites, units, gold=0, touched=2))
        self.assertEqual(act, "BUILD 2 TOWER")

    # 2. Covered boundary anti-escape.
    def test_covered_queen_near_boundary_stays_inside_tower_range(self):
        # Tower 1 at (300, 500, r=70, range=405). Queen at (685, 500) is covered (gap=-20).
        # Wave of knights pushes from the left: queen must stay inside range <= 405.
        geometry = "2\n0 100 100 70\n1 300 500 70\n"
        sites = [(0, *READY), (1, *STRONG_TOWER)]
        knights = [
            (540, 500, 1, 0, 25),
            (545, 530, 1, 0, 25),
            (545, 470, 1, 0, 25),
            (560, 560, 1, 0, 25),
            (560, 440, 1, 0, 25),
            (575, 500, 1, 0, 25),
        ]
        units = [(685, 500, 0, -1, 30), (1750, 500, 1, -1, 80), *knights]
        act, _ = self.decide(geometry, turn(sites, units, gold=40, touched=-1))
        self.assertTrue(act.startswith("MOVE "), f"Expected kiting MOVE, got {act}")
        _, xs, ys = act.split()
        self.assertLessEqual(math.hypot(int(xs) - 300, int(ys) - 500), 405.0)

    # 3. Multi-knight shelter selection.
    def test_multi_knight_shelter_avoids_second_knight(self):
        # Queen at (1000, 500) with no towers, knights west (680, 500) and east (1220, 500).
        # Site 1 is east (away from nearest west knight, but right next to east knight).
        # Site 2 is north (safe from both knights).
        geometry = "3\n0 100 100 70\n1 1180 500 70\n2 1000 320 70\n"
        sites = [(0, *READY), (1, *EMPTY), (2, *EMPTY)]
        units = [
            (1000, 500, 0, -1, 50),
            (1750, 800, 1, -1, 80),
            (680, 500, 1, 0, 25),   # nearest (320)
            (1340, 500, 1, 0, 25),  # second (340), right behind site 1
        ]
        act, _ = self.decide(geometry, turn(sites, units, gold=0, touched=-1))
        self.assertEqual(act, "BUILD 2 TOWER")

    # 4. Zero-income / low-income / viable / late-game Giant saving.
    def test_giant_saving_deadlock_fixed_and_gated(self):
        geometry = (
            "10\n"
            "0 200 200 70\n1 350 200 70\n2 350 450 70\n3 200 450 70\n4 550 300 70\n"
            "5 1400 200 70\n6 1550 200 70\n7 1400 500 70\n8 1550 500 70\n"
            "9 150 700 70\n"
        )
        queens = [(550, 420, 0, -1, 80), (1700, 800, 1, -1, 80)]

        def make_sites(mine):
            return [
                (0, *READY),
                (1, *STRONG_TOWER),
                (2, *STRONG_TOWER),
                (3, *STRONG_TOWER),
                (4, *GIANT_READY),
                (5, *ENEMY_TOWER),
                (6, *ENEMY_TOWER),
                (7, *ENEMY_TOWER),
                (8, *ENEMY_TOWER),
                (9, *mine),
            ]

        depleted_mine = (0, 5, 0, 0, 0, -1)
        # Zero income: gold 80 and 139 must train Knight immediately instead of deadlocking.
        for g in (80, 139):
            _, tr = self.decide(geometry, turn(make_sites(depleted_mine), queens, gold=g, touched=-1))
            self.assertEqual(tr, "TRAIN 0", f"Expected knight train at income=0 gold={g}, got {tr}")

        # Insufficient income (2): must train Knight instead of saving.
        _, tr = self.decide(geometry, turn(make_sites(MINE_LOW), queens, gold=80, touched=-1))
        self.assertEqual(tr, "TRAIN 0")

        # Viable income (5) and early turn with gold=100: save for Giant (need=40, 8 turns <= 12).
        _, tr = self.decide(geometry, turn(make_sites(MINE_GOOD), queens, gold=100, touched=-1))
        self.assertEqual(tr, "TRAIN")

        # Enough gold (140): train Giant immediately.
        _, tr = self.decide(geometry, turn(make_sites(MINE_GOOD), queens, gold=140, touched=-1))
        self.assertEqual(tr, "TRAIN 4")

        # Late game (turn > 220): must stop saving for Giant and train Knight.
        late_state = turn(make_sites(MINE_GOOD), queens, gold=100, touched=-1)
        pairs = self.decide_turns(geometry, [late_state] * 222)
        self.assertEqual(pairs[0][1], "TRAIN")
        self.assertEqual(pairs[221][1], "TRAIN 0")

    # 5. Stable turn-0 home anchor.
    def test_home_anchor_does_not_flip_when_enemy_crosses_behind(self):
        # Queen starts left (450, 200) -> home=(180, 500).
        # Sites 1 (250,200) and 2 (650,200) are equidistant from queen and tower 4 (450,200).
        # Turn 0 upgrades touched mine 3 (commits no empty target).
        # Turn 1: mine 3 is full (income=3), 1 tower exists (< secondTowerIncome=5) so MINE priority runs.
        # Enemy crosses behind queen to x=350 (still >700 from sites 1 & 2); only mem.home breaks the tie.
        geometry = "5\n0 100 900 70\n1 250 200 70\n2 650 200 70\n3 450 200 70\n4 450 380 70\n"
        s0 = [(0, *READY), (1, *EMPTY), (2, *EMPTY), (3, 100, 3, 0, 0, 1, -1), (4, *STRONG_TOWER)]
        s1 = [(0, *READY), (1, *EMPTY), (2, *EMPTY), (3, 100, 3, 0, 0, 3, -1), (4, *STRONG_TOWER)]
        t0 = turn(s0, [(450, 200, 0, -1, 80), (1700, 800, 1, -1, 80)], gold=100, touched=3)
        t1 = turn(s1, [(450, 200, 0, -1, 80), (350, 900, 1, -1, 80)], gold=100, touched=-1)
        pairs = self.decide_turns(geometry, [t0, t1])
        self.assertEqual(pairs[0][0], "BUILD 3 MINE")
        # With stable home=(180,500), site 1 (250,200) beats site 2 (650,200); flipped home=(1740,500) would pick site 2.
        self.assertEqual(pairs[1][0], "BUILD 1 MINE")

    # 6. Mine oscillation & destroyed-mine cooldown.
    def test_mine_target_stays_committed_across_alternating_knights(self):
        # Queen at (200,400), two equidistant mines within 60 travel units (hypot(120,80)-100=44.2) so stall blacklist does not mask commitment.
        geometry = "4\n0 150 150 70\n1 320 320 70\n2 320 480 70\n3 200 400 70\n"
        sites = [(0, *READY), (1, *EMPTY), (2, *EMPTY), (3, *STRONG_TOWER)]
        turns = []
        for i in range(20):
            # Alternate an enemy knight (dist >= 420 so not danger mode) between north and south.
            ky = 120 if i % 2 == 0 else 720
            units = [(200, 400, 0, -1, 80), (1750, 800, 1, -1, 80), (950, ky, 1, 0, 25)]
            turns.append(turn(sites, units, gold=100, touched=-1))
        pairs = self.decide_turns(geometry, turns)
        acts = [a for a, _ in pairs]
        self.assertEqual(len(set(acts)), 1, f"Mine target oscillated: {acts}")
        self.assertTrue(acts[0].endswith(" MINE"))

    def test_destroyed_mine_cooldown_and_zero_income_exception(self):
        geometry = "4\n0 100 100 70\n1 300 400 70\n2 400 400 70\n3 200 650 70\n"
        queens = [(300, 500, 0, -1, 80), (1750, 800, 1, -1, 80)]
        # Turn 0: site 1 is a productive mine (income=3), site 2 is empty, site 3 is a friendly mine (keeps income=2>0).
        s_alive = [(0, *READY), (1, *MINE_MID), (2, *EMPTY), (3, *MINE_LOW)]
        s_lost = [(0, *READY), (1, *EMPTY), (2, *EMPTY), (3, *MINE_LOW)]
        turns = [turn(s_alive, queens, gold=100, touched=-1)]
        turns.extend(turn(s_lost, queens, gold=100, touched=-1) for _ in range(13))
        pairs = self.decide_turns(geometry, turns)
        # Immediately after loss (turn 1..12), site 1 is closer than site 2 but must be blacklisted -> pick site 2.
        self.assertEqual(pairs[1][0], "BUILD 2 MINE")

        # Zero-income exception: when site 1 is the ONLY deposit and income == 0, still rebuild site 1.
        geo_solo = "2\n0 100 100 70\n1 300 400 70\n"
        t_alive = turn([(0, *READY), (1, *MINE_MID)], queens, gold=100, touched=-1)
        t_gone = turn([(0, *READY), (1, *EMPTY)], queens, gold=100, touched=-1)
        solo_pairs = self.decide_turns(geo_solo, [t_alive, t_gone])
        self.assertEqual(solo_pairs[1][0], "BUILD 1 MINE")

    # 7. Earlier Giant barracks (income=6, 2 towers) & resume after danger.
    def test_earlier_giant_barracks_and_resume_after_danger(self):
        geometry = (
            "10\n"
            "0 200 200 70\n1 350 200 70\n2 350 450 70\n3 600 300 70\n4 620 460 70\n"
            "5 1400 200 70\n6 1550 200 70\n7 1400 500 70\n8 1550 500 70\n"
            "9 150 700 70\n"
        )
        mine_6 = (200, 5, 0, 0, 6, -1)
        sites = [
            (0, *READY),
            (1, *STRONG_TOWER),
            (2, *STRONG_TOWER),
            (3, *EMPTY),
            (4, *EMPTY),
            (5, *ENEMY_TOWER),
            (6, *ENEMY_TOWER),
            (7, *ENEMY_TOWER),
            (8, *ENEMY_TOWER),
            (9, *mine_6),
        ]
        safe_q = [(350, 320, 0, -1, 80), (1700, 800, 1, -1, 80)]
        danger_q = [*safe_q, (500, 320, 1, 0, 25)]  # dist=150 -> covered kiting
        pairs = self.decide_turns(
            geometry,
            [
                turn(sites, safe_q, gold=60, touched=-1),
                turn(sites, danger_q, gold=60, touched=-1),
                turn(sites, safe_q, gold=60, touched=-1),
            ],
        )
        self.assertIn("BARRACKS-GIANT", pairs[0][0])
        self.assertTrue(pairs[1][0].startswith("MOVE "), f"Expected evade during danger, got {pairs[1][0]}")
        self.assertEqual(pairs[2][0], pairs[0][0])

    # 8. Synchronized double-wave Knights.
    def test_synchronized_double_wave_knights(self):
        geometry = (
            "6\n"
            "0 200 200 70\n1 300 400 70\n2 150 650 70\n"
            "3 1400 200 70\n4 1550 200 70\n5 1400 500 70\n"
        )
        queens = [(250, 300, 0, -1, 80), (1700, 800, 1, -1, 80)]
        mine_8 = (300, 5, 0, 0, 8, -1)
        sites_3t = [
            (0, *READY),
            (1, *READY),
            (2, *mine_8),
            (3, *ENEMY_TOWER),
            (4, *ENEMY_TOWER),
            (5, *ENEMY_TOWER),
        ]
        # Gold=100, income=8 -> need=60, turns=8 <= 8 -> hold for double wave!
        _, tr_hold = self.decide(geometry, turn(sites_3t, queens, gold=100, touched=-1))
        self.assertEqual(tr_hold, "TRAIN")
        # Gold=160 -> release both together (site 1 closer to enemy than site 0).
        _, tr_wave = self.decide(geometry, turn(sites_3t, queens, gold=160, touched=-1))
        self.assertEqual(tr_wave, "TRAIN 1 0")
        # After 8 hold turns, release immediately even at gold=100.
        held_turns = [turn(sites_3t, queens, gold=100, touched=-1)] * 9
        held_pairs = self.decide_turns(geometry, held_turns)
        self.assertEqual(held_pairs[7][1], "TRAIN")
        self.assertEqual(held_pairs[8][1], "TRAIN 1")
        # Against 0 enemy towers, train immediately (contract preserved).
        sites_0t = [(0, *READY), (1, *READY), (2, *mine_8), (3, *EMPTY), (4, *EMPTY), (5, *EMPTY)]
        _, tr_now = self.decide(geometry, turn(sites_0t, queens, gold=100, touched=-1))
        self.assertEqual(tr_now, "TRAIN 1")

    # 9. Obstacle detour & stall recovery.
    def test_obstacle_detour_and_stall_replan(self):
        # Queen at (200, 500), target mine 1 at (600, 500), blocking friendly tower 2 right between at (400, 500).
        # Alternative empty site 3 is farther away at (700, 800) so site 1 is chosen initially.
        geometry = "5\n0 100 100 70\n1 600 500 70\n2 400 500 70\n3 700 800 70\n4 150 300 70\n"
        sites = [(0, *READY), (1, *EMPTY), (2, *STRONG_TOWER), (3, *EMPTY), (4, *MINE_LOW)]
        queens = [(200, 500, 0, -1, 80), (1750, 800, 1, -1, 80)]
        # Freeze queen position so distance never shrinks -> stall increments every turn.
        turns = [turn(sites, queens, gold=100, touched=-1)] * 7
        pairs = self.decide_turns(geometry, turns)
        # First turn targets site 1 with BUILD; stall >= 2 emits MOVE detour; stall >= 6 blacklists site 1 and replans.
        self.assertEqual(pairs[0][0], "BUILD 1 MINE")
        self.assertEqual(pairs[1][0], "BUILD 1 MINE")
        self.assertTrue(pairs[2][0].startswith("MOVE "), f"Expected detour MOVE on stall=2, got {pairs[2][0]}")
        self.assertNotEqual(pairs[6][0], "BUILD 1 MINE")

    # 10. Existing CR-002 survival regressions pass on CR-003.
    def test_cr002_regressions_preserved(self):
        # Kiting inside tower umbrella.
        geo1 = "3\n0 1600 700 70\n1 1400 700 70\n2 1750 200 70\n"
        s1 = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY)]
        u1 = [(1500, 700, 0, -1, 25), (200, 200, 1, -1, 25),
              (1360, 700, 1, 0, 25), (1370, 720, 1, 0, 25), (1370, 680, 1, 0, 25)]
        act1, _ = self.decide(geo1, turn(s1, u1, gold=40, touched=1))
        self.assertTrue(act1.startswith("MOVE "))
        _, xs, ys = act1.split()
        x, y = int(xs), int(ys)
        self.assertGreater(x, 1500)
        self.assertLessEqual(math.hypot(x - 1400, y - 700), 405.0)

        # Extra tower on touched empty site.
        geo2 = "3\n0 1750 800 70\n1 1400 700 70\n2 1550 550 70\n"
        s2 = [(0, *READY), (1, *STRONG_TOWER), (2, *EMPTY)]
        u2 = [(1550, 650, 0, -1, 40), (200, 200, 1, -1, 40), (1300, 650, 1, 0, 25)]
        self.assertEqual(self.decide(geo2, turn(s2, u2, gold=40, touched=2))[0], "BUILD 2 TOWER")

        # Avoid walking into knights for first tower.
        geo3 = "3\n0 1750 850 70\n1 1100 500 70\n2 1500 500 70\n"
        s3 = [(0, *READY), (1, *EMPTY), (2, *EMPTY)]
        u3 = [(1300, 500, 0, -1, 25), (200, 200, 1, -1, 25), (950, 500, 1, 0, 25)]
        self.assertEqual(self.decide(geo3, turn(s3, u3, gold=40, touched=-1))[0], "BUILD 2 TOWER")

    # 11. CR-003 v2 fixes from Boss 101 / 202 traces.
    def test_covered_queen_actively_kites_under_ten_knights(self):
        # Queen centered inside 3 overlapping towers (cov=3) surrounded by 10 knights at ~50-120 distance:
        # must actively move away from knight cluster (never freeze on stay) while staying inside rawGap <= 0.
        geometry = "4\n0 150 150 70\n1 500 220 70\n2 350 450 70\n3 650 450 70\n"
        sites = [(0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER)]
        towers = [(500, 220), (350, 450), (650, 450)]
        qx, qy = 500, 350
        knights = [
            (460, 320, 1, 0, 25), (470, 380, 1, 0, 25), (445, 350, 1, 0, 25),
            (490, 300, 1, 0, 25), (485, 405, 1, 0, 25), (430, 315, 1, 0, 25),
            (430, 390, 1, 0, 25), (410, 350, 1, 0, 25), (515, 310, 1, 0, 25),
            (510, 395, 1, 0, 25),
        ]
        units = [(qx, qy, 0, -1, 50), (1750, 800, 1, -1, 80), *knights]
        act, _ = self.decide(geometry, turn(sites, units, gold=40, touched=-1))
        self.assertTrue(act.startswith("MOVE "), f"Expected active kiting MOVE, got {act}")
        _, xs, ys = act.split()
        nx, ny = int(xs), int(ys)
        self.assertNotEqual((nx, ny), (qx, qy), "Queen froze at tower centroid under 10 knights")
        self.assertLessEqual(min(math.hypot(nx - tx, ny - ty) - 405.0 for tx, ty in towers), 0.0)

    def test_giant_training_hysteresis_at_three_enemy_towers(self):
        geometry = (
            "9\n"
            "0 200 200 70\n1 350 200 70\n2 350 450 70\n3 200 450 70\n4 550 300 70\n"
            "5 1400 200 70\n6 1550 200 70\n7 1400 500 70\n8 150 700 70\n"
        )
        queens = [(550, 420, 0, -1, 80), (1700, 800, 1, -1, 80)]
        sites = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *STRONG_TOWER),
            (4, *GIANT_READY), (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER),
            (8, *MINE_GOOD),
        ]
        _, tr_save = self.decide(geometry, turn(sites, queens, gold=100, touched=-1))
        self.assertEqual(tr_save, "TRAIN")
        _, tr_giant = self.decide(geometry, turn(sites, queens, gold=140, touched=-1))
        self.assertEqual(tr_giant, "TRAIN 4")

    def test_unfunded_missing_barracks_stays_home_instead_of_suiciding(self):
        geometry = "3\n0 300 400 70\n1 500 400 70\n2 1100 700 70\n"
        tower_300 = (100, 3, 1, 0, 300, 315)
        depleted_empty = (0, 3, -1, -1, -1, -1)
        sites = [(0, *tower_300), (1, *tower_300), (2, *depleted_empty)]
        queens = [(350, 500, 0, -1, 20), (1700, 800, 1, -1, 23)]
        act, _ = self.decide(geometry, turn(sites, queens, gold=75, touched=-1))
        self.assertTrue(act.endswith(" TOWER"), f"Expected safe tower repair, got {act}")

    # 12. P0 & P2 regressions caught by independent Astra 6.3 High review.
    def test_stalled_sole_critical_tower_replan_does_not_crash(self):
        # Sole friendly tower has value=160 (<200) and queen is far away (travel > 60).
        # On turn 7 (stall==6), blacklisting the sole critical tower must not crash in replan iter 1.
        geometry = "4\n0 150 150 70\n1 900 500 70\n2 250 750 70\n3 400 350 70\n"
        crit_tower = (100, 3, 1, 0, 160, 235)
        sites = [(0, *READY), (1, *crit_tower), (2, *MINE_MID), (3, *EMPTY)]
        stationary = [
            turn(sites, [(200, 500, 0, -1, 80), (1700, 800, 1, -1, 80)], gold=100, touched=-1)
            for _ in range(9)
        ]
        pairs_stat = self.decide_turns(geometry, stationary)
        self.assertEqual(len(pairs_stat), 9)
        self.assertEqual(pairs_stat[0][0], "BUILD 1 TOWER")
        self.assertNotEqual(pairs_stat[6][0], "BUILD 1 TOWER")

        moving = [
            turn(sites, [(200 + i * 10, 500, 0, -1, 80), (1700, 800, 1, -1, 80)], gold=100, touched=-1)
            for i in range(9)
        ]
        pairs_mov = self.decide_turns(geometry, moving)
        self.assertEqual(len(pairs_mov), 9)
        self.assertEqual(pairs_mov[0][0], "BUILD 1 TOWER")

    def test_committed_giant_barracks_invalidated_when_conditions_drop(self):
        geometry = (
            "10\n"
            "0 200 200 70\n1 350 200 70\n2 350 450 70\n3 600 300 70\n4 620 460 70\n"
            "5 1400 200 70\n6 1550 200 70\n7 1400 500 70\n8 1550 500 70\n9 150 700 70\n"
        )
        mine_6 = (200, 5, 0, 0, 6, -1)
        queens = [(350, 320, 0, -1, 80), (1700, 800, 1, -1, 80)]
        t0_sites = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *EMPTY), (4, *EMPTY),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *ENEMY_TOWER), (8, *ENEMY_TOWER),
            (9, *mine_6),
        ]
        depleted_mine = (0, 5, 0, 0, 0, -1)
        t1_sites = [
            (0, *READY), (1, *STRONG_TOWER), (2, *STRONG_TOWER), (3, *EMPTY), (4, *EMPTY),
            (5, *ENEMY_TOWER), (6, *ENEMY_TOWER), (7, *EMPTY), (8, *EMPTY),
            (9, *depleted_mine),
        ]
        turns = [turn(t0_sites, queens, gold=140, touched=-1)]
        turns.extend(turn(t1_sites, queens, gold=60, touched=-1) for _ in range(5))
        pairs = self.decide_turns(geometry, turns)
        self.assertIn("BARRACKS-GIANT", pairs[0][0])
        for i in range(1, 6):
            self.assertNotIn("BARRACKS-GIANT", pairs[i][0], f"Stale Giant commitment on turn {i}: {pairs[i][0]}")

    # 13. Strategy contracts, second seed, and latency stress.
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
