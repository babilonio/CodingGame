"""Offline portal regressions. Use synthetic products, reports and responses."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import server


class PortalTests(unittest.TestCase):
    def test_selected_product_at_every_stage(self):
        for product in server.PRODUCTS:
            commands = server.commands(product)
            self.assertEqual(len(commands), 5)
            for cmd in commands:
                self.assertTrue("PRODUCT=" + product in cmd or "products." + product in cmd)

    def test_combines_both_test_suites(self):
        output = "Ran 9 tests in 0.1s\nOK\nRan 18 tests in 0.2s\nOK"
        self.assertIn("27 tests passed", server.summarize(3, output, None, "demo"))
        with self.assertRaises(ValueError):
            server.summarize(3, "Ran 9 tests", None, "demo")

    def test_read_only_current_battles(self):
        me = dict(me=True, position=1)
        rival = dict(nickname="Opponent", position=0)
        progress = dict(submission_id=5, limits=dict(requests=dict(remaining=20)))
        first = dict(
            submission_id=5,
            next_before=2,
            battles=[
                dict(game_id=3, players=[me, rival], my_position=1, done=True),
                dict(game_id=2, players=[rival, rival], done=True),
            ],
        )
        last = dict(submission_id=5, battles=[dict(game_id=1, players=[me, rival], done=False)])
        with patch.object(server, "fetch", side_effect=[progress, first, last]) as fetch:
            snapshot = server.arena_snapshot("demo")
        self.assertEqual(snapshot["excluded"], 1)
        self.assertEqual([g["result"] for g in snapshot["games"]], ["loss", "pending"])
        self.assertEqual(fetch.call_args.args[1], "/battles?limit=100&before=2")
        with patch.object(
            server, "fetch", side_effect=[progress, first, dict(last, submission_id=6)]
        ):
            with self.assertRaisesRegex(ValueError, "Submission changed"):
                server.arena_snapshot("demo")

    def test_isolated_replay_reports_and_seat_order(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            server, "REPO", Path(tmp)
        ), patch.object(server, "DATA", Path(tmp) / "data"), patch.object(
            server, "PRODUCTS", {"one": {"id": "a"}, "two": {"id": "b"}}
        ):
            folder = Path(tmp) / "runs" / "one"
            folder.mkdir(parents=True)
            data = dict(
                kind="test-game",
                product="a",
                original=dict(seat=1, game_id=3),
                language="C++",
                sha256="hash",
                response={"log": "private transcript"},
                summary=dict(game_id=4, turns=5, scores=[10, 20]),
            )
            (folder / "replay-20261219T154500.000000Z.json").write_text(json.dumps(data))
            rows = server.offline_reports("one")
            self.assertIn("20–10", rows[0]["note"])
            self.assertNotIn("private transcript", str(rows))
            self.assertFalse(server.offline_reports("two"))
