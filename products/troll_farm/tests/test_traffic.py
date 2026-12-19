import unittest

from products.troll_farm.experiments.traffic import traffic


class TrafficTests(unittest.TestCase):
    def test_seat_interleaving_and_gaps(self):
        def blocked(uid):
            return f"$1: [failed] troll {uid} can't move to (1, 0), target blocked"

        summaries = [(blocked(2), blocked(4)), ("", blocked(2)), ("", ""), (blocked(2), blocked(4))]
        frames = [{}] + [dict(summary=s) for pair in summaries for s in pair]
        result = traffic(dict(frames=frames), 1)
        self.assertEqual((result["longest"], result["blocked"]), (2, 5))
        self.assertEqual(traffic(dict(frames=frames), 0)["blocked"], 0)

    def test_successful_drop_amounts_are_not_drop_commands(self):
        log = dict(
            frames=[
                {},
                dict(stdout="DROP 1;DROP 2"),
                dict(
                    summary="""$0: troll 1 dropped 2 items to the shack
$1: troll 3 dropped 1 item to the shack
$0: [failed] troll 2 cannot drop"""
                ),
            ]
        )
        result = traffic(log, 0)
        self.assertEqual((result["drops"], result["items"], result["other_failures"]), (1, 2, 1))
        self.assertEqual(traffic(log, 1)["items"], 1)

    def test_unrecognized_drop_fails_closed(self):
        with self.assertRaises(ValueError):
            traffic(dict(frames=[{}, {}, dict(summary="$0: troll 1 dropped several items")]), 0)


class EvidenceTests(unittest.TestCase):
    def test_published_comparison_matches_the_plan_and_sources(self):
        import json
        from factory.runner import digest
        from products.troll_farm import adapter
        from products.troll_farm.experiments.tf001 import materialize

        path = adapter.HERE / "experiments"
        plan = json.loads((path / "TF-001.plan.json").read_bytes())
        result = json.loads((path / "TF-001.paired.json").read_bytes())
        self.assertEqual(digest(adapter.SOURCE.read_bytes()), plan["baseline_sha256"])
        self.assertEqual(digest(materialize()), plan["candidate_sha256"])
        release = json.loads((adapter.HERE / "portal.json").read_bytes())["release"]
        if release["ticket"] == "TF-001":
            self.assertEqual(release["sha256"], plan["candidate_sha256"])
            source = adapter.HERE / "releases" / f"{release['submission']}.cpp"
            self.assertEqual(digest(source.read_bytes()), release["sha256"])
        for key, value in result["policy"].items():
            self.assertEqual(plan[key], value)
        self.assertEqual(len(result["pairs"]), plan["min_pairs"])
        ids = set()
        for row, pair in zip(result["pairs"], plan["pairs"], strict=True):
            for field in ("game_id", "opponent", "seat", "options"):
                self.assertEqual(row[field], pair[field])
            for role in ("baseline", "candidate"):
                run = row[role]
                self.assertNotIn(run["game_id"], ids)
                ids.add(run["game_id"])
                self.assertLessEqual(run["traffic"]["longest"], run["traffic"]["blocked"])
