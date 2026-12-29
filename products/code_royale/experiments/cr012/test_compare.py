"""Small regressions for the paired development report. No games or private files."""
import unittest

import compare as c


def synthetic(spec):
    rows = []
    for layout, seat, opp, family, profile in spec.keys():
        r = dict.fromkeys(spec.columns, 0)
        r.update(layout_id=layout, seat=seat, opponent=opp, family=family,
                 profile=profile, score="1", turns=250, own_score=15, opp_score=10,
                 exposed_turns=70, survived_horizon=1, raid_turn=30, observed12=1,
                 raid_lead=-1, income12=3)
        rows.append(r)
    return rows


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.spec = c.design("focus", ("gold",))
        self.base = synthetic(self.spec)
        self.trial = synthetic(self.spec)

    def test_partition(self):
        transfer = c.design("transfer", ("gold",))
        self.assertEqual(len(self.base), 768)
        self.assertEqual(len(list(transfer.keys())), 1536)
        self.assertEqual(set(self.spec.opponents), c.FOCUS)
        self.assertFalse(set(transfer.opponents) & c.FOCUS)

    def test_paired_raid_and_early_terminal(self):
        for r in self.trial:
            if r["seat"] == 0:
                r.update(turns=36, exposed_turns=0, own_score=0, loss12=15, early_death=1,
                         score="0", survived_horizon=0, income12=0, observed12=0)
        result = c.comparison(self.base, self.trial, self.spec)
        self.assertEqual(result["wins_to_losses"],384)
        self.assertEqual(result["overall"]["lower"],-0.5)
        self.assertEqual(result["overall"]["upper"],-0.5)
        self.assertEqual(result["common_12"]["games"],384)
        self.assertEqual(c.diagnostics(self.trial)["loss12"],7.5)
        self.assertEqual(c.diagnostics(self.trial)["income12"],3)

    def test_mismatched_entry(self):
        self.trial[-1]["raid_lead"] = 1
        with self.assertRaisesRegex(ValueError, "raid_lead"):
            c.comparison(self.base, self.trial, self.spec)

    def test_no_raid_is_not_a_tie(self):
        self.assertEqual(c.raid_group(dict(raid_turn=0,raid_lead=0)), "no_raid")

    def test_deficit_bootstrap_uses_games_in_each_draw(self):
        for i, (b, t) in enumerate(zip(self.base, self.trial)):
            if i % 3:
                b["raid_lead"] = t["raid_lead"] = 0
            else:
                t.update(score="0", k_damage=2)
        review = c.raid_review(self.base, self.trial)
        self.assertEqual(review["win_to_loss_mean_change"]["k_damage"], 2)
        self.assertEqual(review["behind"]["games"], 256)
        for field in ("gain", "lower", "upper"):
            self.assertEqual(review["behind"][field], -1)
        for r in self.base:
            r["raid_turn"] = 0
        self.assertNotIn("behind", c.raid_review(self.base, self.base))


if __name__ == "__main__":
    unittest.main()
