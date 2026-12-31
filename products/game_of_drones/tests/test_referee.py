import json
import unittest

from products.game_of_drones.arena import panel, referee, replay_parity, session


class RefereeTests(unittest.TestCase):
    def test_layout_parameters_and_determinism(self):
        seen_p = set()
        for seed in range(200):
            spec = referee.layout(seed)
            self.assertEqual(spec, referee.layout(seed))
            P, D, Z = spec["P"], spec["D"], spec["Z"]
            self.assertIn(P, (2, 3, 4))
            self.assertIn(D, range(3, 12))
            self.assertIn(Z, range(4, 9))
            self.assertGreater(Z, P)
            seen_p.add(P)
            self.assertEqual(len(spec["zones"]), Z)
            self.assertEqual(len(spec["starts"]), D)
            for i, (x, y) in enumerate(spec["zones"]):
                self.assertTrue(0 <= x < 4000 and 0 <= y < 1800)
                for j in range(i):
                    ax, ay = spec["zones"][j]
                    self.assertGreaterEqual((x - ax) ** 2 + (y - ay) ** 2, 200 ** 2)
        self.assertEqual(seen_p, {2, 3, 4})

    def test_movement_scaling_and_rounding(self):
        zones = ((500, 500), (1500, 500), (2500, 500), (3500, 500))
        game = referee.Game.from_observation(
            2, 3, zones, [-1, -1, -1, -1],
            [[(100, 100), (2450, 500), (500, 500)],
             [(3000, 1000), (100, 1000), (400, 400)]])
        game.step([[(250, 250), (2500, 500), (500, 500)],
                   [(2900, 1000), (100, 1000), (500, 500)]])
        dx, dy = game.positions[0][0]
        self.assertAlmostEqual(((dx - 100) ** 2 + (dy - 100) ** 2) ** 0.5, 100.0, places=6)
        self.assertEqual(game.positions[0][1], [2500.0, 500.0])
        self.assertEqual(game.positions[0][2], [500.0, 500.0])
        self.assertEqual(game.positions[1][0], [2900.0, 1000.0])
        # Zone 0 receives one drone per player: tied, stays neutral.
        self.assertEqual(game.owners[0], -1)
        # Zone 2 receives our drone only: captured.
        self.assertEqual(game.owners[2], 0)
        self.assertEqual(game.scores, [1, 0])
        self.assertEqual(referee.display(0.5), 1)
        self.assertEqual(referee.display(1.5), 2)
        self.assertEqual(referee.display(1.4), 1)

    def test_capture_control_rules(self):
        zones = ((400, 400), (1200, 400), (2000, 400), (2800, 400))
        game = referee.Game.from_observation(
            2, 3, zones, [1, -1, 0, -1],
            [[(500, 405), (1300, 400), (2100, 400)],
             [(405, 405), (1000, 1000), (1200, 1000)]], scores=[5, 6])
        game.step([[(400, 400), (1200, 400), (2000, 400)],
                   [(400, 400), (1000, 1000), (1200, 1000)]])
        self.assertEqual(game.owners[0], 1)  # tie keeps the enemy controller
        self.assertEqual(game.owners[1], 0)  # neutral captured by unique max
        self.assertEqual(game.owners[2], 0)
        self.assertEqual(game.owners[3], -1)
        self.assertEqual(game.scores, [7, 7])

        # Two attackers flip a defended enemy zone; one attacker cannot.
        game = referee.Game.from_observation(
            2, 3, zones, [1, 1, 1, 1],
            [[(405, 405), (410, 410), (2000, 400)],
             [(400, 400), (1200, 400), (700, 1000)]])
        game.step([[(400, 400), (405, 405), (2000, 400)],
                   [(400, 400), (1200, 400), (700, 1000)]])
        self.assertEqual(game.owners, [0, 1, 0, 1])
        self.assertEqual(game.scores, [2, 2])

    def test_multiple_players_tie_keeps_owner(self):
        zones = ((400, 400), (1200, 400), (2000, 400), (2800, 400), (3400, 900))
        game = referee.Game.from_observation(
            4, 3, zones, [2, -1, -1, -1, -1],
            [[(405, 405), (700, 1000), (800, 1000)],
             [(410, 400), (710, 1000), (810, 1000)],
             [(750, 1000), (760, 1000), (770, 1000)],
             [(1000, 1000), (2800, 400), (1020, 1000)]])
        game.step([[(405, 405), (700, 1000), (800, 1000)],
                   [(410, 400), (710, 1000), (810, 1000)],
                   [(750, 1000), (760, 1000), (770, 1000)],
                   [(1000, 1000), (2800, 400), (1020, 1000)]])
        self.assertEqual(game.owners[0], 2)  # 1-1 tie retains player 2
        self.assertEqual(game.owners[3], 3)  # unique max captures neutral
        self.assertEqual(game.scores, [0, 0, 1, 1])

    def test_full_game_scoring(self):
        for seed in (1, 4, 3):
            game = referee.Game(seed)
            while not game.done:
                before = list(game.scores)
                orders = []
                for p in range(game.P):
                    row = []
                    for d in range(game.D):
                        zone = game.zones[(p + d) % game.Z]
                        row.append((int(zone[0]), int(zone[1])))
                    orders.append(row)
                game.step(orders)
                for p in range(game.P):
                    self.assertEqual(
                        game.scores[p],
                        before[p] + sum(owner == p for owner in game.owners))
            self.assertEqual(game.round, 200)

    def test_panel_policies_are_distinct_and_legal(self):
        zones = ((500, 500), (2500, 500), (500, 1300), (2500, 1300))
        game = referee.Game.from_observation(
            2, 3, zones, [0, 1, -1, -1],
            [[(500, 500), (900, 500), (100, 100)],
             [(2500, 500), (500, 500), (600, 500)]])
        obs = panel.observe(game, 0)
        outputs = {}
        for family in panel.FAMILIES:
            policy = panel.make_policy(family)
            result = policy.act(obs)
            self.assertEqual(len(result), game.D)
            for x, y in result:
                self.assertTrue(0 <= x < 4000 and 0 <= y < 1800)
            outputs[family] = result
        self.assertEqual(len({json.dumps(v, sort_keys=True) for v in outputs.values()}), 3)
        result = session.play(1, ["swarm", "defend"])
        self.assertFalse(result["aborted"])
        self.assertEqual(result["turns"], 200)
        self.assertEqual(result["faults"], [0, 0])
        self.assertEqual(result["warnings"], [0, 0])

    def test_synthetic_replay_parity(self):
        seed = 1
        game = referee.Game(seed)
        policy_a, policy_b = panel.make_policy("swarm"), panel.make_policy("auction")
        frames = []
        index = 0
        while not game.done:
            requests = [game.request(seat) for seat in range(2)]
            targets = [policy_a.act(panel.observe(game, 0)),
                       policy_b.act(panel.observe(game, 1))]
            for seat in range(2):
                lines = [f"{x} {y}" for x, y in targets[seat]]
                stderr = ""
                if seat == 0:
                    stderr = "".join("GOD_IN " + row + "\n"
                                     for row in requests[seat].splitlines())
                frames.append({"frame": index, "agent": seat,
                               "stdout": "\n".join(lines) + "\n", "stderr": stderr})
                index += 1
            game.step([tuple(x) for x in targets])
        log = {"game_id": 77, "agents": [{"index": 0, "agent_id": 5, "me": True},
                                         {"index": 1, "agent_id": 6}],
               "game_options": replay_parity.format_game_options(game.Z, game.D, seed),
               "scores": list(game.scores), "frames": frames}
        result = replay_parity.compare(log, 0, traced=True, min_traced=10)
        self.assertEqual(result["traced_turns"], 200)
        self.assertEqual(result["scores"], game.scores)
        broken = json.loads(json.dumps(log))
        broken["frames"][2]["stderr"] = "GOD_IN 0 0\n"
        with self.assertRaises(ValueError):
            replay_parity.compare(broken, 0, traced=True, min_traced=10)
        bad_score = json.loads(json.dumps(log))
        bad_score["scores"] = [0, 0]
        with self.assertRaises(ValueError):
            replay_parity.compare(bad_score, 0, traced=True, min_traced=10)


if __name__ == "__main__":
    unittest.main()
