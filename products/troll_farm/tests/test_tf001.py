"""Small reconstructions of the two traffic patterns in TF-001."""

import tempfile
import unittest

from factory.checks import check
from factory.runner import command, execute
from products.troll_farm import adapter
from products.troll_farm.experiments.tf001 import build
from products.troll_farm.scenarios import MAP, troll, turn

APPLE = (0, 0, 1, 0, 0, 0)
WALK = (1, 1, 1, 0)
HOME = MAP.replace(".0..............", "................").replace(
    "................", "......0.........", 1
)
RIPE = ("APPLE", 6, 1, 4, 12, 1, 1)
CARRIER = troll(7, 1, load=APPLE, skills=WALK)
PICKER = troll(6, 1, uid=2, skills=WALK)
HARVEST = turn(CARRIER, PICKER, trees=[RIPE])
BANK = turn(CARRIER, troll(6, 1, uid=2, skills=WALK, load=APPLE))


class ReturnTraffic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = tmp.name
        cls.variant = build(tmp.name)

    def play(self, states, geometry=HOME, baseline=False):
        program = adapter.CANDIDATE if baseline else self.variant
        lines, _ = execute(command(program), geometry + "".join(states))
        self.assertEqual(len(lines), len(states))
        return [adapter.check_action([line], state, geometry) for line, state in zip(lines, states)]

    def test_return_after_two_blocked_turns_then_drop(self):
        # Game 947602935, turn 14. The picker can keep working on the adjacent tree.
        stalled = [HARVEST, BANK, HARVEST]
        old = self.play(stalled, baseline=True)
        self.assertEqual(old[-1], "MOVE 0 6 1;HARVEST 2")
        delivered = turn(
            troll(7, 0, load=APPLE, skills=WALK), troll(6, 1, uid=2, skills=WALK, load=APPLE)
        )
        actual = self.play(stalled + [delivered])
        self.assertEqual(actual[:2], old[:2])
        self.assertEqual(actual[2:], ["MOVE 0 7 0;HARVEST 2", "DROP 0;DROP 2"])

    def test_swap_gives_the_flexible_carrier_another_exit(self):
        # Game 947604085. Troll 2 cannot reach the second exit in one turn.
        geometry = """16 8
................
................
................
................
.....+..........
...........~....
.........0....1.
................
"""
        unit = troll(11, 6, uid=2, skills=(2, 2, 2, 0), load=(2, 0, 0, 0, 0, 0))
        ripe = ("APPLE", 10, 5, 4, 10, 1, 1)
        blocked = turn(
            troll(10, 6, skills=WALK, load=APPLE),
            unit,
            troll(10, 5, uid=4, skills=WALK),
            trees=[ripe],
        )
        swap = turn(
            troll(10, 6, skills=WALK),
            unit,
            troll(10, 5, uid=4, skills=WALK, load=APPLE),
            trees=[ripe],
        )
        states = [blocked, swap, blocked, swap]
        old = self.play(states, geometry, True)
        actual = self.play(states, geometry)
        self.assertEqual(old[-1], "MOVE 0 10 5;MOVE 2 10 6;MOVE 4 10 6")
        self.assertEqual(actual[:3], old[:3])
        self.assertEqual(actual[-1], "MOVE 0 10 5;MOVE 2 10 6;MOVE 4 9 5")

    def test_no_reachable_free_exit(self):
        closed = HOME.replace("......0.........", "......0#........")
        states = [HARVEST, BANK] * 4
        self.assertEqual(self.play(states, closed), self.play(states, closed, True))

    def test_clear_exit_and_interrupted_streak(self):
        clear = turn(CARRIER)
        states = [HARVEST, BANK, clear, turn(troll(6, 1, skills=WALK, load=APPLE)), HARVEST]
        self.assertEqual(self.play(states), self.play(states, baseline=True))

    def test_enemy_does_not_reserve_an_exit(self):
        busy = turn(CARRIER, PICKER, trees=[RIPE], rivals=[troll(7, 0, uid=1, owner=1)])
        self.assertEqual(self.play([HARVEST, BANK, busy])[-1], "MOVE 0 7 0;HARVEST 2")

    def test_alternate_exit_occupied_or_targeted_by_friend(self):
        for friend, trees in [
            (troll(7, 0, uid=4, skills=WALK, load=APPLE), [RIPE]),
            (troll(8, 0, uid=4, skills=WALK), [RIPE, ("APPLE", 7, 0, 4, 12, 2, 1)]),
        ]:
            busy = turn(CARRIER, PICKER, friend, trees=trees)
            states = [HARVEST, BANK, busy]
            old = self.play(states, baseline=True)
            self.assertIn(old[-1].split(";")[-1], ("DROP 4", "MOVE 4 7 0"))
            self.assertEqual(self.play(states), old)

    def test_strategy_contracts_including_planting_and_training(self):
        result = check(adapter, self.variant, "strategy", 300, 995, self.folder)
        self.assertEqual(result["verdict"], "PASS")
