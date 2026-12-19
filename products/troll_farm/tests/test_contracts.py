"""Referee preconditions checked without calling either bot."""
import unittest

from products.troll_farm.contracts import check_action, parse_case, responses
from products.troll_farm.scenarios import MAP, troll, turn


class Orders(unittest.TestCase):
    def test_exactly_one_line_and_one_action_per_actor(self):
        for invalid in [[], ["WAIT", "WAIT"], ["MOVE 0 -1 4"], ["PICK 0 IRON"],
                        ["WAIT;"], ["DROP 0;MOVE 00 8 4"], ["TRAIN 1 1 1 0;TRAIN 2 2 2 0"],
                        ["MINE ١"], ["MOVE 0 3"], ["WAIT\nWAIT"]]:
            with self.subTest(output=invalid), self.assertRaises(ValueError):
                responses(invalid, 1)
        self.assertEqual(responses(["MOVE 1 0 0; MSG hello"], 1), ["MOVE 1 0 0; MSG hello"])

    def test_ownership_and_bounds(self):
        state = turn(troll())
        for line in ["MOVE 1 1 1", "MOVE 2 1 1", "MOVE 0 16 0", "MOVE 0 1 8"]:
            with self.assertRaises(ValueError):
                check_action([line], state, MAP)
        check_action(["MOVE 0 3 2"], state, MAP)  # water target is permitted

    def test_harvest_and_chop(self):
        ripe = [("PLUM", 2, 1, 4, 12, 3, 1)]
        for op in ["HARVEST", "CHOP"]:
            line = [op + " 0"]
            check_action(line, turn(troll(), trees=ripe), MAP)
            for state in [turn(troll(2, 2), trees=ripe), turn(troll()),
                          turn(troll(skills=(2, 1, 0, 0)), trees=ripe)]:
                with self.assertRaises(ValueError):
                    check_action(line, state, MAP)
        with self.assertRaises(ValueError):
            check_action(["HARVEST 0"], turn(troll(load=(3,0,0,0,0,0)), trees=ripe), MAP)

    def test_shack_and_iron_need_orthogonal_contact(self):
        check_action(["MINE 0"], turn(troll(4,4)), MAP)
        with self.assertRaises(ValueError):
            check_action(["MINE 0"], turn(troll(4,3)), MAP)
        load = (0,0,1,0,0,0)
        check_action(["DROP 0"], turn(troll(load=load)), MAP)
        for t in (troll(2,2,load=load), troll()):
            with self.assertRaises(ValueError):
                check_action(["DROP 0"], turn(t), MAP)

    def test_plant_needs_seed_and_empty_grass(self):
        t = troll(load=(0,0,1,0,0,0))
        check_action(["PLANT 0 APPLE"], turn(t), MAP)
        with self.assertRaises(ValueError):
            check_action(["PLANT 0 PLUM"], turn(t), MAP)
        with self.assertRaises(ValueError):
            check_action(["PLANT 0 APPLE"], turn(t, trees=[("PLUM",2,1,4,12,1,0)]), MAP)

    def test_training_cost_uses_squared_attributes_and_worker_count(self):
        line = ["TRAIN 2 3 1 0"]
        cost = [6, 11, 3, 0, 2, 0]
        team = [troll(), troll(1,2,uid=4)]
        check_action(line, turn(*team, stock=cost), MAP)
        for index in (0, 1, 2, 4):
            short = cost.copy()
            short[index] -= 1
            with self.assertRaisesRegex(ValueError, "TRAIN"):
                check_action(line, turn(*team, stock=short), MAP)

    def test_pick_before_train_before_drop(self):
        state = turn(troll(), stock=(2,2,2,0,1,0))
        for line in ("PICK 0 APPLE;TRAIN 1 1 1 0", "TRAIN 1 1 1 0;PICK 0 APPLE"):
            with self.assertRaisesRegex(ValueError, "TRAIN"):
                check_action([line], state, MAP)
        with self.assertRaisesRegex(ValueError, "TRAIN"):
            check_action(["DROP 0;TRAIN 1 1 1 0"],
                         turn(troll(load=(1,0,0,0,0,0)), stock=(1,2,2,0,1,0)), MAP)

    def test_pick_stock_shared(self):
        with self.assertRaisesRegex(ValueError, "PICK"):
            check_action(["PICK 0 PLUM;PICK 2 PLUM"],
                         turn(troll(), troll(1,2,uid=2), stock=(1,0,0,0,0,0)), MAP)

    def test_reject_bad_private_inputs(self):
        data = MAP + turn(troll())
        for bad in (data+"0\n", data.replace("16 8","15 8"), MAP+turn(troll(),troll()),
                    MAP+turn(troll(load=(9,0,0,0,0,0))), MAP+turn(troll(3,2))):
            with self.assertRaises(ValueError):
                parse_case({"input": bad, "expected": ["WAIT"]})
