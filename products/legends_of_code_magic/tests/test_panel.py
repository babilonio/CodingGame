import unittest

from factory import arena
from products.legends_of_code_magic.arena.panel import clean, matrix, run, SEALED
from products.legends_of_code_magic.arena.referee import Game
from products.legends_of_code_magic.arena.replay_parity import (
    expected_game_options, game_from_options, game_options,
)


class PanelControls(unittest.TestCase):
    def test_seed_alias_and_options(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            arena.SplitRegistry(bits=48).verify({"first": [42], "other": [42 + (1 << 48)]})
        draft = "draftChoicesSeed=-5128016860359238732"
        first = "shufflePlayer0Seed=3596673253889729385"
        second = "shufflePlayer1Seed=-6139822020582680716"
        self.assertEqual(game_options(100), f"{draft}\n{first}\nseed=100\n{second}")
        self.assertEqual(expected_game_options(100), f"seed=100\n{first}\n{draft}\n{second}")
        for options in (game_options(42), expected_game_options(42)):
            self.assertEqual(game_from_options(options).choices, Game(42).choices)
        with self.assertRaises(ValueError):
            game_from_options("seed=42\nseed=7")

    def test_no_review_rejected_before_registration(self):
        with self.assertRaisesRegex(ValueError, "missing independent review"):
            run(SEALED)

    def test_matrix_controls(self):
        spec = matrix(list(range(20)))
        rows = [dict(zip(arena.KEY, key), score="1", turns=80, own_score=1, opp_score=0,
                     cand_faults=0, cand_warnings=0, opp_faults=0, opp_warnings=0)
                for key in spec.keys()]
        arena.validate_matrix(rows, spec)
        for k in ("cand_faults", "cand_warnings", "opp_faults", "opp_warnings"):
            with self.subTest(field=k):
                self.assertFalse(clean({**rows[0], k: 1}))
        for invalid in (rows[:-1], [rows[1], *rows[1:]], [dict(rows[0], turns=172), *rows[1:]]):
            with self.assertRaises(ValueError):
                arena.validate_matrix(invalid, spec)
