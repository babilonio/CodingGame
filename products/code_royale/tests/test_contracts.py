import unittest

from factory.runner import execute
from products.code_royale.contracts import strategy_cases, validate_turn
from products.code_royale.adapter import CANDIDATE, responses
from factory.runner import command
from products.code_royale.scenarios import EMPTY, READY, TOWER


class TurnContractTests(unittest.TestCase):
    sites = [
        (8, *EMPTY), (4, *READY), (7, *TOWER),
        (6, -1, -1, 2, 1, 0, 0),  # Enemy barracks
        (2, 80, 2, 2, 0, 1, 0),   # Busy barracks
        (5, 80, 2, 2, 0, 0, 1),   # Archers
        (9, 80, 2, 2, 0, 0, 2),   # Giants
    ]

    def test_build_can_move_to_an_existing_site(self):
        validate_turn(iter(self.sites), 0, "BUILD 8 MINE", "TRAIN")
        with self.assertRaisesRegex(ValueError, "999"):
            validate_turn(self.sites, 0, "BUILD 999 MINE", "TRAIN")

    def test_training_uses_current_state(self):
        for train, reason in [
            ("TRAIN 0", "unknown"), ("TRAIN 4 04", "duplicate"),
            ("TRAIN 8", "barracks"), ("TRAIN 7", "barracks"),
            ("TRAIN 6", "friendly"), ("TRAIN 2", "busy"),
        ]:
            with self.subTest(train=train), self.assertRaisesRegex(ValueError, reason):
                validate_turn(self.sites, 999, "BUILD 8 BARRACKS-KNIGHT", train)
        with self.assertRaisesRegex(ValueError, "type"):
            validate_turn([(3, 80, 2, 2, 0, 0, -1)], 999, "WAIT", "TRAIN 3")

    def test_training_budget_is_shared_across_types(self):
        for train, cost in [("TRAIN 4", 80), ("TRAIN 5", 100), ("TRAIN 9", 140),
                            ("TRAIN 5 4 9", 320)]:
            with self.subTest(train=train):
                validate_turn(iter(self.sites), cost, "MOVE 0 0", train)
                with self.assertRaisesRegex(ValueError, "gold"):
                    validate_turn(self.sites, cost - 1, "WAIT", train)


class StrategyContractTests(unittest.TestCase):
    def test_protected_decisions(self):
        labels = set()
        for label, data, expected in strategy_cases():
            with self.subTest(label=label):
                self.assertNotIn(label, labels)
                labels.add(label)
                output, _ = execute(command(CANDIDATE), data)
                decision, = responses(output, 1)
                if label == "under-attack":
                    self.assertIsNone(expected)
                else:
                    self.assertEqual(decision, expected)
        self.assertIn("under-attack", labels)
        self.assertTrue({"safe", "gold-79", "gold-80", "gold-159", "gold-160",
                         "low-hp-419", "low-hp-420", "low-hp-421"} <= labels)
