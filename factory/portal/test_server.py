"""Offline portal regressions. Use synthetic products, reports and responses."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import server


class PortalTests(unittest.TestCase):
    def test_published_screen_does_not_imply_a_review_or_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            screen = dict(verdict="FAIL", mean_gain=0, policy=dict(min_gain=0.125))
            (folder / "A-1.paired.json").write_text(json.dumps(screen))
            (folder / "A-1.plan.json").write_text("private plan details")
            (folder / "draft.paired.json").write_text("not a ticket")
            (folder / "A-2.md").write_text("unrelated")
            self.assertEqual(server.published_evaluations(folder), {"A-1": dict(screen, has_review=False)})
            (folder / "A-1.md").write_text("review")
            self.assertEqual(server.published_evaluations(folder), {"A-1": dict(screen, has_review=True)})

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
        list_ok = dict(submission_id=5, limits=dict(requests=[dict(remaining=20), dict(remaining=10)]))
        with patch.object(server, "fetch", side_effect=[list_ok, first, last]):
            snap_list = server.arena_snapshot("demo")
        self.assertEqual(len(snap_list["games"]), 2)
        list_low = dict(submission_id=5, limits=dict(requests=[dict(remaining=20), dict(remaining=3)]))
        with patch.object(server, "fetch", side_effect=[list_low]):
            with self.assertRaisesRegex(ValueError, "Quota"):
                server.arena_snapshot("demo")
        page_low = dict(first, limits=dict(requests=[dict(remaining=1)]))
        with patch.object(server, "fetch", side_effect=[list_ok, page_low]):
            with self.assertRaisesRegex(ValueError, "Quota"):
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
            (folder / "replay-20261219T154501.000000Z.json").write_text(
                json.dumps(
                    dict(
                        data,
                        summary=dict(game_id=5, scores=None, result="fault", fault=True),
                    )
                )
            )
            (folder / "replay-20261219T154502.000000Z.json").write_text(
                json.dumps(
                    dict(
                        data,
                        summary=dict(game_id=6, scores=[10, -1], result="fault", fault=True),
                    )
                )
            )
            rows = server.offline_reports("one")
            self.assertEqual(len(rows), 3)
            self.assertIn("20–10", rows[2]["note"])
            self.assertEqual(rows[0]["state"], "FAIL")
            self.assertIn("Candidate fault", rows[0]["note"])
            self.assertIn("-1–10", rows[0]["note"])
            self.assertEqual(rows[0]["details"]["Result"], "fault")
            self.assertEqual(rows[1]["state"], "FAIL")
            self.assertIn("Candidate fault", rows[1]["note"])
            self.assertEqual(rows[1]["details"]["Result"], "fault")
            self.assertNotIn("private transcript", str(rows))
            self.assertFalse(server.offline_reports("two"))


class TicketPortalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.queue = server.tickets.Queue(self.root / "db", ["one", "two"])
        self.item = dict(id="A-1", title="Review", evidence="Game", criteria="Compare")
        self.queue.create("one", self.item, "tester")
        (self.root / "one").mkdir()
        for name, value in dict(
            DATA=self.root,
            PRODUCTS={"one": {}, "two": {}},
            queue=self.queue,
            active=None,
            cooldown=0,
            revision=lambda: "abcd",
            read_arena=lambda product: {},
            offline_reports=lambda product: [],
        ).items():
            context = patch.object(server, name, value, create=True)
            context.start()
            self.addCleanup(context.stop)

    def test_interrupted_check_keeps_ticket_and_revision_beyond_recent_history(self):
        with patch.object(server.threading, "Thread") as thread:
            with self.assertRaises(ValueError):
                server.start_run("two", "A-1", 1)
            thread.assert_not_called()
            self.assertTrue(server.start_run("one", "A-1", 1))
            self.assertFalse(server.start_run("one", "A-1", 1))
            thread.assert_called_once()
        run = server.active
        run["steps"][0]["state"] = "RUNNING"
        server.save_run(run)
        server.active = None
        server.queue = server.tickets.Queue(self.root / "db", ["one", "two"])
        for n in range(100):
            server.save_run(dict(id=f"run-99{n:018d}", product="one", state="PASS"))
        state = server.state("one")
        event = state["tickets"][0]["events"][0]
        self.assertEqual((event["run"], event["sha"]), (run["id"], "abcd"))
        last = state["runs"][-1]
        self.assertEqual(last["ticket"], "A-1")
        self.assertEqual(last["state"], "INCONCLUSIVE")
        self.assertEqual(last["steps"][0]["state"], "INCONCLUSIVE")
        self.assertEqual(state["tickets"][0]["state"], "queued")

    def test_ticket_api_is_scoped_and_versioned(self):
        import io
        from unittest.mock import Mock

        def post(data, site="same-origin", header="ticket", product="one"):
            handler = object.__new__(server.Handler)
            handler.path = "/api/tickets?product=" + product
            body = json.dumps(data).encode()
            handler.rfile = io.BytesIO(body)
            handler.headers = server.Handler.MessageClass()
            for k, v in {
                "X-Factory-Action": header,
                "Sec-Fetch-Site": site,
                "Content-Type": "application/json",
                "Content-Length": str(len(body)),
            }.items():
                handler.headers[k] = v
            handler.reply = Mock()
            handler.do_POST()
            return handler.reply.call_args.args[0]

        start = dict(action="start", id="A-1", version=1)
        self.assertEqual(post(start, site="cross-site"), 403)
        self.assertEqual(post(start, header="offline-check"), 403)
        self.assertEqual(post(start, product="two"), 400)
        self.assertEqual(post(dict(start, version=None)), 400)
        self.assertEqual(post(dict(start, command="make")), 400)
        self.assertEqual(post(dict(start, note="x" * 33000)), 400)
        self.assertEqual(post(start), 200)
        self.assertEqual(post(start), 409)
        self.assertEqual(post(dict(action="create", item=dict(self.item, id="B-1"))), 200)

    def test_archive_fills_empty_clone_and_local_records_win(self):
        folder = self.root / "products" / "one" / "history"
        folder.mkdir(parents=True)
        run = dict(id="run-12", product="one", state="PASS", steps=[])
        row = dict(id="example", time=5, note="archived")
        (folder / "portal.json").write_text(json.dumps(dict(runs=[run], reports=[row])))
        with patch.object(server, "REPO", self.root):
            state = server.state("one")
            self.assertEqual(state["runs"], [run])
            self.assertEqual(state["history"], [row])
            server.save_run(dict(run, state="FAIL"))
            local = dict(row, note="local")
            with patch.object(server, "offline_reports", return_value=[local]):
                state = server.state("one")
                self.assertEqual(state["history"], [local])
                self.assertEqual([r["state"] for r in state["runs"]], ["FAIL"])
                self.assertIsNone(state["attribution"])

    def test_state_includes_attribution_when_present(self):
        folder = self.root / "products" / "one" / "history"
        folder.mkdir(parents=True)
        payload = {
            "product": "one",
            "releases": [{"submission_id": 42, "battles": 10, "wins": 6, "losses": 4, "draws": 0}],
        }
        (folder / "attribution.json").write_text(json.dumps(payload))
        with patch.object(server, "REPO", self.root):
            state = server.state("one")
        self.assertEqual(state["attribution"], payload)

    def test_arena_snapshot_handles_multiplayer_and_masks_opponents(self):
        def fake_fetch(_product, path):
            if path == "/progress":
                return {
                    "league": "Gold",
                    "league_rank": 71,
                    "league_total": 1116,
                    "percentage": 100,
                    "in_progress": False,
                    "rank": 293,
                    "total": 4746,
                    "score": 26.09,
                    "language": "C++",
                    "submission_id": 42161909,
                    "limits": {"requests": {"remaining": 20}},
                }
            if path.startswith("/battles"):
                return {
                    "submission_id": 42161909,
                    "limits": {"requests": {"remaining": 19}},
                    "battles": [
                        {
                            "game_id": 1,
                            "done": True,
                            "my_position": 0,
                            "ended_at": "2026-12-31T12:00:00Z",
                            "players": [
                                {"me": True, "position": 0, "nickname": "Me"},
                                {"me": False, "position": 1, "nickname": "Alpha"},
                                {"me": False, "position": 2, "nickname": "Beta"},
                            ],
                        },
                        {
                            "game_id": 2,
                            "done": True,
                            "my_position": 0,
                            "ended_at": "2026-12-31T12:01:00Z",
                            "players": [
                                {"me": True, "position": 0, "nickname": "Me"},
                                {"me": False, "position": 0, "nickname": "Gamma"},
                                {"me": False, "position": 2, "nickname": "Delta"},
                            ],
                        },
                        {
                            "game_id": 3,
                            "done": True,
                            "my_position": 1,
                            "ended_at": "2026-12-31T12:02:00Z",
                            "players": [
                                {"me": True, "position": 1, "nickname": "Me"},
                                {"me": False, "position": 1, "nickname": "Epsilon"},
                                {"me": False, "position": 0, "nickname": "Zeta"},
                            ],
                        },
                        {
                            "game_id": 4,
                            "done": False,
                            "players": [
                                {"me": True, "nickname": "Me"},
                                {"me": False, "nickname": "Eta"},
                                {"me": False, "nickname": "Theta"},
                                {"me": False, "nickname": "Iota"},
                            ],
                        },
                    ],
                }
            raise AssertionError(path)

        snap = server.arena_snapshot("game_of_drones", reader=fake_fetch)
        by_id = {g["id"]: g for g in snap["games"]}
        self.assertEqual(by_id[1]["result"], "win")
        self.assertEqual(by_id[2]["result"], "draw")
        self.assertEqual(by_id[3]["result"], "loss")
        self.assertEqual(by_id[4]["result"], "pending")
        for g in snap["games"]:
            self.assertEqual(g["opponent"], "Opponent")
        for nick in ("Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Iota"):
            self.assertNotIn(nick, json.dumps(snap))
