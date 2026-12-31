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


if __name__ == "__main__":
    unittest.main()
