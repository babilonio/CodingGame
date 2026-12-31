"""Public synthetic controls for Gold parity and ordered multiplayer plans."""

import unittest

from factory.job import load_product
from products.game_of_drones.experiments.god002.gold import GoldGame


class GoldTests(unittest.TestCase):
    def test_ordered_lists_through_factory(self):
        adapter = load_product("game_of_drones")
        for p in (2, 3, 4):
            for seat in range(p):
                agents = [{"index": k, "me": k == seat, "agent_id": 100 + k} for k in range(p)]
                opponents = [100 + k for k in range(p) if k != seat]
                pair = {"seat": seat, "opponents": opponents, "options": "exact"}
                log = {
                    "game_id": 17,
                    "game_options": "exact",
                    "agents": agents[::-1],
                    "scores": list(range(p)),
                    "frames": [
                        {"agent": k, "stdout": "0 0\n1 1\n2 2"}
                        for _ in range(200)
                        for k in range(p)
                    ],
                }
                self.assertEqual(adapter.summarize(log, pair)["turns"], 200)
                for bad in (
                    dict(pair, options="exact\n"),
                    dict(pair, opponent=100),
                    dict(pair, opponents=opponents[:-1] + [300]),
                    dict(pair, seat=(seat + 1) % p),
                ):
                    with self.assertRaises(ValueError):
                        adapter.summarize(log, bad)
                if p > 2:
                    with self.assertRaises(ValueError):
                        adapter.summarize(log, dict(pair, opponents=opponents[::-1]))

    def test_displayed_radius_and_stationary_residual(self):
        game = GoldGame.from_observation(
            2, 1, [(500, 500)], [-1], [[(700.25, 500)], [(1000, 1000)]]
        )
        game.step([[(500, 500)], [(1000, 1000)]])
        self.assertEqual(game.positions[0][0], [600.25, 500])
        self.assertEqual(game.base_owners, [-1])
        self.assertEqual(game.scores, [1, 0])
        game.step([[(600, 500)], [(1000, 1000)]])
        self.assertEqual(game.positions[0][0], [600.25, 500])
        game.step([[(800, 500)], [(1000, 1000)]])
        self.assertEqual(game.positions[0][0], [700.25, 500])
        self.assertEqual(game.scores, [3, 0])

    def test_third_party_tie_then_unique_capture(self):
        game = GoldGame.from_observation(
            3, 1, [(500, 500)], [2], [[(300, 500)], [(700, 500)], [(0, 0)]]
        )
        game.step([[(500, 500)], [(500, 500)], [(0, 0)]])
        self.assertEqual(game.scores, [0, 0, 1])
        game.step([[(500, 500)], [(700, 500)], [(0, 0)]])
        self.assertEqual(game.scores, [1, 0, 1])
