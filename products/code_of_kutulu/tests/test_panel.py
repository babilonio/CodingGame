import unittest

from products.code_of_kutulu import reference
from products.code_of_kutulu.arena import panel


class PanelTests(unittest.TestCase):
    def test_policy_distinctness(self):
        result = panel.distinctness()
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(set(result["families"]), {"baseline", "kiter", "turtle", "shadow"})
        self.assertEqual(result["collisions"], [])

    def test_panel_policy_is_deterministic_and_legal(self):
        for probe_id, view in panel.probes():
            for name, policy in panel.POLICIES.items():
                first = policy(view)
                second = policy(view)
                self.assertEqual(first, second, (name, probe_id))
                self.assertRegex(first, r"^(WAIT|MOVE -?[0-9]+ -?[0-9]+)$")

    def test_python_game_completes_deterministically(self):
        policies = [reference.decide] * 4
        first = panel.play_python(11, policies)
        second = panel.play_python(11, policies)
        self.assertTrue(first.finished)
        self.assertEqual(first.turn, second.turn)
        self.assertEqual(first.scores(), second.scores())
        self.assertTrue(1 <= first.turn <= 251)
        self.assertTrue(all(score >= 0 for score in first.scores()))

    def test_cross_report_supports_four_seats(self):
        from factory import arena
        from products.code_of_kutulu.experiments.cok001 import qualify

        spec = arena.MatrixSpec(
            layouts={"L0": "open", "L1": "dense"},
            opponents={name: name for name in panel.OPPONENTS},
            profiles=("default",),
            seats=(0, 1, 2, 3),
        )
        base = [
            {
                "layout_id": layout_id,
                "seat": seat,
                "opponent": opp,
                "family": family,
                "profile": profile,
                "score": "0",
                "turns": 50,
                "own_score": 40,
                "opp_score": 50,
                "cand_warnings": 0,
                "cand_faults": 0,
                "opp_warnings": 0,
                "opp_faults": 0,
            }
            for layout_id, seat, opp, family, profile in spec.keys()
        ]
        cand = [dict(row, score="1", own_score=60, opp_score=40) for row in base]
        cross = qualify._cross_report(base, cand, spec, {"resamples": 100, "rng_seed": 7})
        self.assertEqual(len(cross), 2 * len(panel.OPPONENTS))
        self.assertTrue(all(entry["gain"] == 1.0 for entry in cross.values()))


if __name__ == "__main__":
    unittest.main()
