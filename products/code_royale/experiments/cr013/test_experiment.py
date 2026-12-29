"""Regression cases for matched event aggregation."""
import unittest

import experiment as e


class ReviewTests(unittest.TestCase):
    def row(self, **kw):
        spec = e.c.design("focus", ("gold",))
        result = dict.fromkeys((*spec.columns, *e.EXTRA), 0)
        result.update(score="1", turns=80, raid_turn=30)
        result.update(kw)
        return result

    def test_exact_replay(self):
        rows = [self.row(mine_tower=1, demolitions=2)]
        base = e.original(rows)
        e.check_replay(rows, base)
        rows[0]["k_damage"] += 1
        with self.assertRaisesRegex(ValueError, "historical games"):
            e.check_replay(rows, base)

    def test_followup_window(self):
        result = e.effects([self.row(fresh_delay=40), self.row(fresh_delay=41),
                            self.row(turns=31), self.row(raid_turn=0)])
        self.assertEqual(result["raids"], 3)
        self.assertEqual(result["fresh_hits_40"], 1)
        self.assertEqual(result["fresh_hits_any"], 2)
        self.assertEqual(result["mean_delay_among_hits"], 40.5)

    def test_invalid_followup(self):
        for row in (self.row(raid_turn=0, fresh_delay=1), self.row(turns=31, fresh_delay=3)):
            with self.assertRaisesRegex(ValueError, "observation window"):
                e.effects([row])

    def test_pooled_layouts(self):
        games = [dict(layout_id=i, seat=j, opponent=k, score="0.5")
                 for i in range(96) for j in range(2) for k in range(12)]
        pairs = [(r, dict(r, score="1")) for r in games]
        result = e.pooled(pairs)
        self.assertEqual(result["improved_layouts"], 96)
        self.assertEqual(result["lower"], .5)
        with self.assertRaisesRegex(ValueError, "incomplete layout"):
            e.pooled(pairs[:-1])
        with self.assertRaisesRegex(ValueError, "repeated game"):
            e.pooled(pairs + pairs[:1])


if __name__ == "__main__":
    unittest.main()
