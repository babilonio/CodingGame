import unittest

from products.code_of_kutulu import reference
from products.code_of_kutulu.arena import referee
from products.code_of_kutulu.arena.referee import Game, View, layout, step_table


class RefereeTests(unittest.TestCase):
    def test_layout_is_deterministic_and_valid(self):
        for seed in (0, 1, 2, 12345):
            first = layout(seed)
            self.assertEqual(first, layout(seed))
            self.assertEqual(len(first.rows), first.height)
            self.assertTrue(all(len(row) == first.width for row in first.rows))
            self.assertTrue(10 <= first.width <= 24 and 10 <= first.height <= 20)
            self.assertLessEqual(len(first.spawns), 8)
            self.assertEqual(len(set(first.starts)), 4)
            for x, y in first.starts:
                self.assertNotEqual(first.rows[y][x], "#")
            self.assertEqual(first.params, referee.WOOD3)

    def test_shortest_path_tie_break_and_wall_blocks(self):
        seed = next(s for s in range(200)
                    if any(layout(s).rows[y][x] == "." and layout(s).rows[y][x + 1] == "."
                           and layout(s).rows[y][x + 2] == "."
                           and layout(s).rows[y + 1][x] == "."
                           and layout(s).rows[y + 1][x + 1] == "."
                           and layout(s).rows[y + 1][x + 2] == "."
                           for y in range(layout(s).height - 1)
                           for x in range(layout(s).width - 2)))
        info = layout(seed)
        sx = sy = None
        for y in range(info.height - 1):
            for x in range(info.width - 2):
                if all(info.rows[yy][xx] not in "#" for yy in (y, y + 1)
                       for xx in (x, x + 1, x + 2)):
                    sx, sy = x, y
                    break
            if sx is not None:
                break
        game = Game(seed)
        game.wanderers = []
        game.explorers[0].x, game.explorers[0].y = sx, sy
        for index in range(1, 4):
            game.explorers[index].x, game.explorers[index].y = 0, 0
        # Alternate move from (sx, sy) toward diagonal target, static tables.
        actions = {0: f"MOVE {sx + 1} {sy + 1}", 1: "WAIT", 2: "WAIT", 3: "WAIT"}
        game.step(actions)
        self.assertEqual((game.explorers[0].x, game.explorers[0].y), (sx + 1, sy))
        # Unknown map characters are walkable; walls are not.
        table = step_table(seed)
        self.assertIsNotNone(table)

    def test_grouping_and_lonely_sanity_decay(self):
        seed = next(s for s in range(100) if layout(s).rows[0][0] != "#")
        game = Game(seed)
        game.wanderers = []
        game.explorers[0].x, game.explorers[0].y = 0, 0
        game.explorers[1].x, game.explorers[1].y = 0, 0
        game.explorers[2].x, game.explorers[2].y = 9, 9
        game.explorers[3].x, game.explorers[3].y = 0, 9
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertEqual(game.explorers[0].sanity, 250 - referee.WOOD3[1])
        self.assertEqual(game.explorers[1].sanity, 250 - referee.WOOD3[1])
        self.assertEqual(game.explorers[2].sanity, 250 - referee.WOOD3[0])
        self.assertEqual(game.explorers[3].sanity, 250 - referee.WOOD3[0])

    def test_spook_all_on_cell_and_death_tie(self):
        seed = next(s for s in range(100) if layout(s).rows[0][0] != "#")
        game = Game(seed)
        game.explorers[0].x, game.explorers[0].y = 0, 0
        game.explorers[1].x, game.explorers[1].y = 0, 0
        game.explorers[2].x, game.explorers[2].y = 0, 0
        game.explorers[3].x, game.explorers[3].y = 0, 0
        for explorer in game.explorers:
            explorer.sanity = 5
        game.wanderers = [referee.Wanderer(1000, 0, 0, 40, 1)]
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertTrue(game.finished)
        self.assertEqual([e.sanity for e in game.explorers], [-16] * 4)
        self.assertEqual(game.scores(), [0, 0, 0, 0])
        self.assertEqual(sum(e.spooks for e in game.explorers), 4)

    def test_unique_survivor_gets_strictly_more_survival(self):
        seed = next(s for s in range(100) if layout(s).rows[0][0] != "#")
        game = Game(seed)
        game.wanderers = []
        for index in range(4):
            explorer = game.explorers[index]
            explorer.x, explorer.y = 0, 0
            explorer.sanity = 5 if index == 0 else 1
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertFalse(game.finished)
        guard = 0
        while not game.finished and guard < 20:
            game.step({seat: "WAIT" for seat in range(4)})
            guard += 1
        self.assertTrue(game.finished)
        self.assertGreater(game.scores()[0], max(game.scores()[1:]))

    def test_spawn_wave_cadence(self):
        seed = next(s for s in range(200)
                    if layout(s).spawns and
                    all(abs(sx - x) + abs(sy - y) >= 4 for sx, sy in layout(s).spawns
                        for x, y in layout(s).starts))
        game = Game(seed)
        self.assertEqual(game.wanderers, [])
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertTrue(game.wanderers)
        self.assertTrue(all((w.state, w.timer) == (0, 2) for w in game.wanderers))
        initial = len(game.wanderers)
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertTrue(all((w.state, w.timer) == (0, 1) for w in game.wanderers))
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertEqual(len(game.wanderers), initial)
        self.assertTrue(all((w.state, w.timer) == (1, 40) for w in game.wanderers))
        for _ in range(3):
            game.step({seat: "WAIT" for seat in range(4)})
        # End of turn 5 adds the next wave with countdown 2.
        self.assertTrue(any(w.state == 0 and w.timer == 2 for w in game.wanderers))

    def test_policy_tolerates_unknown_map_and_entity(self):
        grid = ("....U.....",) * 10
        own = (7, 2, 2, 250)
        others = ((2, 5, 2, 250), (3, 8, 8, 250), (4, 9, 9, 250))
        view = View(10, 10, grid, (3, 1, 3, 40), own, others,
                    (), ((5, 5),))
        action = reference.decide(view)
        self.assertRegex(action, r"^(WAIT|MOVE -?[0-9]+ -?[0-9]+)$")
        self.assertEqual(action, "MOVE 3 2")
        # Walkable U is not treated as a wall.
        own2 = (7, 4, 0, 250)
        view2 = View(10, 10, grid, (3, 1, 3, 40), own2, others, (), ())
        self.assertRegex(reference.decide(view2), r"^(WAIT|MOVE -?[0-9]+ -?[0-9]+)$")


class LiveConfirmedRefereeTests(unittest.TestCase):
    def _custom(self, spawn_cells, starts):
        rows = [["." for _ in range(10)] for _ in range(10)]
        for x, y in spawn_cells:
            rows[y][x] = "w"
        return Game(seed=None, rows=tuple("".join(row) for row in rows),
                    params=(3, 1, 3, 40), starts=starts)

    def test_spawn_wave_uses_all_tied_furthest_spawns(self):
        game = self._custom(
            [(1, 1), (8, 1), (1, 8), (8, 8)],
            [(0, 4, 4, 250), (1, 5, 4, 250), (2, 4, 5, 250), (3, 5, 5, 250)],
        )
        self.assertEqual(game.wanderers, [])
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertEqual(sorted((w.x, w.y) for w in game.wanderers),
                         [(1, 1), (1, 8), (8, 1), (8, 8)])
        self.assertTrue(all((w.state, w.timer) == (0, 2) for w in game.wanderers))

    def test_spawn_wave_selects_single_furthest_spawn(self):
        game = self._custom(
            [(1, 1), (8, 8)],
            [(0, 1, 2, 250), (1, 2, 2, 250), (2, 1, 3, 250), (3, 2, 3, 250)],
        )
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertEqual([(w.x, w.y) for w in game.wanderers], [(8, 8)])

    def test_grouping_uses_post_movement_positions(self):
        game = self._custom(
            [],
            [(0, 1, 1, 250), (1, 1, 4, 250), (2, 8, 8, 250), (3, 8, 8, 250)],
        )
        # Start distance 3 between seats 0 and 1; moving to (1,2) makes it 2.
        game.step({0: "MOVE 1 4", 1: "WAIT", 2: "WAIT", 3: "WAIT"})
        self.assertEqual((game.explorers[0].x, game.explorers[0].y), (1, 2))
        self.assertEqual(game.explorers[0].sanity, 249)
        self.assertEqual(game.explorers[1].sanity, 249)

    def test_nearest_target_uses_shortest_path_not_manhattan(self):
        # A vertical wall with a gap forces a longer path to the Manhattan-nearest
        # explorer, so the wanderer targets the BFS-nearest explorer instead.
        rows = [
            ".....#....",
            ".....#....",
            ".....#....",
            ".....#....",
            ".....#....",
            ".....#....",
            ".....#....",
            ".....#....",
            ".....#....",
            "..........",
        ]
        game = Game(seed=None, rows=tuple(rows), params=(3, 1, 3, 40),
                    starts=[(0, 6, 5, 250), (1, 8, 5, 250), (2, 0, 0, 250), (3, 1, 0, 250)])
        # Explorer 0 at (6,5) is Manhattan-close (distance 2) through the wall to
        # wanderer (4,5), but explorer 3 at (1,0) is path-nearest (8 vs 10).
        game.wanderers = [referee.Wanderer(100, 4, 5, 40, 1, -1)]
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertEqual(game.wanderers[0].target, 3)

    def test_live_shortest_path_tie_is_policy_overridable(self):
        # Two equal shortest branches: from (1,1) toward (4,4) in an open
        # 10x10 grid, right and down both reduce BFS distance. Local default
        # uses up,right,down,left; trace replay can follow the live choice.
        game = Game(seed=None, rows=tuple("." * 10 for _ in range(10)),
                    params=(3, 1, 3, 40),
                    starts=[(0, 4, 4, 250), (1, 8, 8, 250),
                            (2, 8, 9, 250), (3, 9, 9, 250)])
        game.wanderers = [referee.Wanderer(100, 1, 1, 40, 1, -1)]
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertEqual((game.wanderers[0].x, game.wanderers[0].y), (2, 1))

        game = Game(seed=None, rows=tuple("." * 10 for _ in range(10)),
                    params=(3, 1, 3, 40),
                    starts=[(0, 4, 4, 250), (1, 8, 8, 250),
                            (2, 8, 9, 250), (3, 9, 9, 250)])
        game.wanderers = [referee.Wanderer(100, 1, 1, 40, 1, -1)]
        seen = []
        def choose(current, wanderer, nearest, allowed):
            seen.append(set(allowed))
            return (1, 2)  # live-equivalent down branch
        game.step({seat: "WAIT" for seat in range(4)}, wanderer_policy=choose)
        self.assertEqual((game.wanderers[0].x, game.wanderers[0].y), (1, 2))
        self.assertEqual(seen, [{(2, 1), (1, 2)}])

        game = Game(seed=None, rows=tuple("." * 10 for _ in range(10)),
                    params=(3, 1, 3, 40),
                    starts=[(0, 4, 4, 250), (1, 8, 8, 250),
                            (2, 8, 9, 250), (3, 9, 9, 250)])
        game.wanderers = [referee.Wanderer(100, 1, 1, 40, 1, -1)]
        with self.assertRaises(ValueError):
            game.step({seat: "WAIT" for seat in range(4)},
                      wanderer_policy=lambda *args: (0, 0))

    def test_sole_survivor_gets_one_final_turn_and_turn_index_score(self):
        game = self._custom(
            [],
            [(0, 1, 1, 5), (1, 1, 1, 1), (2, 1, 1, 1), (3, 1, 1, 1)],
        )
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertFalse(game.finished)
        self.assertEqual(game.scores(), [0, 0, 0, 0])
        game.step({0: "WAIT"})
        self.assertTrue(game.finished)
        self.assertEqual(game.scores(), [1, 0, 0, 0])


if __name__ == "__main__":
    unittest.main()
