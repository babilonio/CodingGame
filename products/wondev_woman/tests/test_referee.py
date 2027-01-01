import unittest

from products.wondev_woman.arena.referee import Game, valid_push_direction
from products.wondev_woman.contracts import parse_turn


def blank(game, size=5):
    game.size = size
    game.height = [[0] * size for _ in range(size)]
    game.to_move = 0
    game.done = False
    game.scores = [0, 0]
    game.dead = [False, False]
    game.won = [False, False]
    return game


class RefereeTests(unittest.TestCase):
    def test_layout_determinism_and_gold_defaults(self):
        a = Game(4, "gold")
        b = Game(4, "gold")
        self.assertEqual(a.pos, b.pos)
        self.assertEqual(a.units_per_player, 2)
        self.assertTrue(a.can_push and a.fog)
        wood = Game(4, "wood")
        self.assertEqual(wood.units_per_player, 1)
        self.assertFalse(wood.can_push or wood.fog)
        wood2 = Game(4, "wood2")
        self.assertEqual(wood2.units_per_player, 1)
        self.assertFalse(wood2.can_push or wood2.fog or wood2.win_on_max)
        wood1 = Game(4, "wood1")
        self.assertEqual(wood1.units_per_player, 2)
        self.assertTrue(wood1.can_push)
        self.assertFalse(wood1.fog)

    def test_push_direction_rules(self):
        self.assertTrue(valid_push_direction("N", "NE"))
        self.assertTrue(valid_push_direction("NE", "N"))
        self.assertFalse(valid_push_direction("N", "E"))
        self.assertFalse(valid_push_direction("NE", "NW"))

    def test_fog_hides_distant_units(self):
        game = blank(Game(7, "gold"))
        game.pos = [[(0, 0), (0, 1)], [(4, 4), (4, 3)]]
        view = game.view_text(0)
        _, coords, legal = parse_turn(view, game.size, game.units_per_player)
        self.assertEqual(coords[2:], [(-1, -1), (-1, -1)])
        self.assertTrue(legal)

    def test_score_on_move_to_height_three(self):
        game = blank(Game(3, "wood"))
        game.units_per_player = 1
        game.can_push = False
        game.fog = False
        game.win_on_max = True
        game.pos = [[(1, 1)], [(3, 3)]]
        game.height[1][1] = 2
        game.height[1][2] = 3
        game.apply(0, "MOVE&BUILD 0 E E")
        self.assertEqual(game.scores[0], 1)
        self.assertTrue(game.won[0])
        self.assertTrue(game.done)

    def test_hidden_build_is_cancelled(self):
        game = blank(Game(7, "gold"))
        game.pos = [[(1, 2), (0, 0)], [(4, 4), (3, 2)]]
        game.apply(0, "MOVE&BUILD 0 E E")
        self.assertEqual(game.pos[0][0], (2, 2))
        self.assertEqual(game.height[2][3], 0)

    def test_visible_build_on_unit_is_illegal(self):
        game = blank(Game(7, "gold"))
        game.pos = [[(1, 1), (0, 0)], [(2, 1), (4, 4)]]
        with self.assertRaises(ValueError):
            game.apply(0, "MOVE&BUILD 0 E E")
