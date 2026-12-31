"""Replay contract for product-provided synthetic logs and expected summaries."""


class ReplayContract:
    def test_replay_contract(self):
        for name, log, target, expected in self.cases():
            with self.subTest(case=name):
                if expected is None:
                    with self.assertRaises(ValueError):
                        self.adapter.summarize(log, target)
                else:
                    summary = self.adapter.summarize(log, target)
                    self.assertEqual(summary["game_id"], log["game_id"])
                    for key, value in expected.items():
                        self.assertEqual(summary[key], value)
