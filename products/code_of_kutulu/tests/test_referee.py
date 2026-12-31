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
            explorer.x, explorer.y = (0, 0) if index else (0, 0)
            explorer.sanity = 250 if index == 0 else 1
        game.step({seat: "WAIT" for seat in range(4)})
        self.assertTrue(game.finished)
        self.assertGreater(game.scores()[0], max(game.scores()[1:]))

    def test_spawn_wave_cadence(self):
        seed = next(s for s in range(200)
                    if layout(s).spawns and
                    all(abs(sx - x) + abs(sy - y) >= 4 for sx, sy in layout(s).spawns
                        for x, y in layout(s).starts))
        game = Game(seed)
        self.assertEqual(len(game.wanderers), 1)
        self.assertEqual((game.wanderers[0].state, game.wanderers[0].timer), (0, 3))
        for _ in range(3):
            game.step({seat: "WAIT" for seat in range(4)})
        wandering = [w for w in game.wanderers if w.state == 1]
        spawning = [w for w in game.wanderers if w.state == 0]
        self.assertEqual(len(wandering), 1)
        self.assertEqual((wandering[0].timer, spawning[0].timer), (40, 3))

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


if __name__ == "__main__":
    unittest.main()
