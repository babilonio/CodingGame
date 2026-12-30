import unittest

from factory.checks import parse_batch, turn_lines
from products.coders_of_the_caribbean import adapter as game
from products.coders_of_the_caribbean.contracts import distance, neighbor
from products.coders_of_the_caribbean.scenarios import bow, wire
from products.coders_of_the_caribbean.arena.qualify import controls, valid


class AdapterTests(unittest.TestCase):
    def test_examples(self):
        for _, data, expected in game.examples():
            case = {"input": data, "expected": list(expected)}
            self.assertEqual(game.parse_case(case), (data, expected))

    def test_fleet_shrinks(self):
        geometry, turns, expected = game.sequence()
        resolve = turn_lines(game, geometry, turns)
        self.assertEqual([resolve(i, t) for i, t in enumerate(turns)], [3, 2, 1])
        self.assertEqual(parse_batch(game, ["FASTER"] * 6, turns, geometry), expected)
        for count in (5, 7):
            with self.assertRaises(ValueError):
                parse_batch(game, ["WAIT"] * count, turns, geometry)

    def test_invalid_fleet(self):
        for turn in ("", "0\n0\n", bow(2).replace("2 SHIP", "0 SHIP"),
                     bow(2).replace("2 SHIP", "2 BOAT"), bow(1).replace("3 3", "23 3"),
                     bow(1).replace("1\n3", "2\n3"), bow(1) + "0\n"):
            with self.assertRaises(ValueError):
                game.split_input(turn)

    def test_shot_range_and_order(self):
        game.check_action(["FIRE 14 3"], bow(1), "")
        for lines in ([], ["WAIT", "WAIT"], ["FIRE 15 3"], ["MOVE 10 21"],
                      ["MOVE -1 0"], ["SLOWER"], ["FASTER 2"], [""]):
            with self.assertRaises(ValueError):
                game.check_action(lines, bow(1), "")
        turn = wire(2, ["0 SHIP 0 2 0 2 1 1", "2 SHIP 20 2 2 0 80 1", "1 SHIP 20 16 3 2 60 0"])
        game.check_action(["SLOWER", "FASTER"], turn, "")
        for lines in (["FASTER", "SLOWER"], ["MINE", "WAIT"]):
            with self.assertRaises(ValueError):
                game.check_action(lines, turn, "")

    def test_geometry(self):
        for y in range(21):
            for d in range(6):
                end = neighbor(9, y, d)
                self.assertEqual(distance(9, y, *end), 1)
                self.assertEqual(neighbor(*end, (d + 3) % 6), (9, y))
        self.assertEqual(neighbor(1, 3, 1), (2, 2))
        self.assertEqual(neighbor(1, 2, 1), (1, 1))

    def test_batch_is_reproducible(self):
        self.assertEqual(list(game.batches(12, 3)), list(game.batches(12, 3)))

    def test_replay_and_referee_timeout(self):
        original = dict(seat=1, opponent=42, options="synthetic", scores=[0, 0])
        log = dict(game_id=1, game_options="synthetic", scores=[0.0, 23.0],
                   agents=[dict(index=0, agent_id=42), dict(index=1, me=True)],
                   frames=[dict(frame=0), dict(frame=1, agent=0, stdout="WAIT"),
                           dict(frame=2, agent=1, stdout="FIRE -1 3\nWAIT")])
        self.assertEqual(game.summarize(log, original)["result"], "won")
        self.assertEqual(game.analyze_battle(log, 1)["fire_orders"], 1)
        log["frames"][2]["referee"] = "Timeout: incomplete"
        self.assertEqual(game.analyze_battle(log, 1)["fault"], 1)
        with self.assertRaises(ValueError):
            game.summarize(log, original)

    def test_controls_and_horizon(self):
        self.assertEqual(controls()["verdict"], "PASS")
        row = dict(own_score=0, opp_score=23, turns=17, exposed_turns=17, survived_horizon=0)
        self.assertTrue(valid(row))
        self.assertFalse(valid(dict(row, survived_horizon=1)))
