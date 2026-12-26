"""TF-003 isolated checks. No external referee or private archive required."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from products.troll_farm import contracts
from products.troll_farm.scenarios import MAP, sequence, strategy_cases, troll, turn

SOURCE = Path(__file__).resolve().parents[1] / "experiments" / "tf003"
APPLE = (0, 0, 1, 0, 0, 0)
WALK = (1, 1, 1, 0)


class Silver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        for name in ("mechanics", "candidate"):
            subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic",
                            str(SOURCE / (name+".cpp")), "-o", str(cls.folder / name),
                            *(["-lcrypto"] if name == "mechanics" else [])], check=True)

    def play(self, geometry, states, name="candidate"):
        lines = subprocess.check_output([self.folder / name], text=True,
                                        input=geometry+"".join(states), timeout=5).splitlines()
        self.assertEqual(len(states), len(lines))
        return [contracts.check_action([a], s, geometry) for a, s in zip(lines, states)]

    def test_referee_mechanics(self):
        subprocess.run([self.folder / "mechanics"], check=True, timeout=5)

    def test_factory_contracts(self):
        for name, data, expected in strategy_cases():
            with self.subTest(name=name):
                geometry, frame = contracts.split_input(data)
                result, = self.play(geometry, [frame])
                if expected:
                    self.assertEqual(expected, result)
        geometry, frames, expected = sequence()
        self.assertEqual(self.play(geometry, frames), expected)

    def test_incoming_landing(self):
        # The release redirects carrier 0 into 4's intermediate cell after two stalls.
        geometry = MAP.replace(".0..............", "................").replace(
            "................", "......0.........", 1)
        carrier = troll(7, 1, load=APPLE, skills=WALK)
        picker = troll(6, 1, uid=2, skills=WALK)
        incoming = troll(6, 0, uid=4, skills=WALK)
        ripe = ("APPLE", 6, 1, 4, 12, 1, 1)
        far = ("PLUM", 8, 0, 4, 12, 3, 1)
        frames = [turn(carrier, picker, trees=[ripe]),
                  turn(carrier, troll(6, 1, uid=2, load=APPLE, skills=WALK)),
                  turn(carrier, picker, incoming, trees=[ripe, far])]
        subprocess.run(["g++", "-std=c++17", "-O2", str(SOURCE.parents[1] / "releases/42045743.cpp"),
                        "-o", str(self.folder / "ranked")], check=True)
        old = self.play(geometry, frames, "ranked")[-1]
        self.assertEqual(old, "MOVE 0 7 0;HARVEST 2;MOVE 4 8 0")
        new = self.play(geometry, frames)[-1]
        pos = {0: (7, 1), 2: (6, 1), 4: (6, 0)}
        for op, args in contracts.orders(new):
            if op == "MOVE":
                uid, x, y = map(int, args)
                self.assertTrue(contracts.adjacent(pos[uid], (x, y)))
                pos[uid] = (x, y)
        self.assertEqual(len(set(pos.values())), 3)
        self.assertIn((7, 0), pos.values())
        self.assertIn("HARVEST 2", new)

    def test_lost_seed_and_zero_capacity(self):
        first = turn(troll(), stock=(0, 0, 4, 0, 0, 0))
        second = turn(troll(), trees=[("PLUM", 2, 1, 4, 12, 1, 1)])
        third = turn(troll(skills=(1, 0, 0, 0)))
        self.assertEqual(self.play(MAP, [first, second, third])[:2], ["PICK 0 APPLE", "HARVEST 0"])

    def test_bad_geometry(self):
        result = subprocess.check_output([self.folder / "candidate"], input="0 0\n", text=True)
        self.assertEqual(result, "WAIT\n")

    def test_seed_survives_training_budget(self):
        # Five apples cannot pay for two harvest power plus the opening plan.
        opening = turn(troll(1, 1, skills=(1, 1, 1, 1)), stock=(6, 6, 5, 0, 5, 0))
        result, = self.play(MAP, [opening])
        self.assertIn("TRAIN", result)
        trained, = [args for op, args in contracts.orders(result) if op == "TRAIN"]
        self.assertLessEqual(1 + int(trained[2])**2, 4)

    def test_detour_around_a_permanent_picker(self):
        # A speed-one carrier cannot take the direct exit. After repeated
        # attempts it should take a longer route around the stationary worker.
        stationary = troll(2, 1, uid=2, skills=WALK)
        state = turn(troll(3, 1, skills=WALK, load=APPLE), stationary,
                     trees=[("APPLE", 2, 1, 4, 20, 1, 1)])
        lines = self.play(MAP, [state]*3)
        self.assertIn("HARVEST 2", lines[-1])
        self.assertIn("MOVE 0", lines[-1])
        self.assertNotIn("MOVE 0 2 1", lines[-1])
