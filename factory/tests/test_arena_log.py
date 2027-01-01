"""Offline tests for committed arena evidence logs."""

import json
from pathlib import Path
import tempfile
import unittest

from factory import arena_log
from factory.tickets import ROOT


WW002 = "products/wondev_woman/experiments/ww002/candidate.cpp"
WW002_SHA = "40d1cbd3061a3834a89cc971e1cd68d0a89cdd33a87176e59a9380bc47555f55"


def _copy_source(root):
    source = root / "products" / "wondev_woman" / "experiments" / "ww002"
    source.mkdir(parents=True)
    (source / "candidate.cpp").write_text(
        (ROOT / WW002).read_text(encoding="utf-8"), encoding="utf-8")


class ArenaLogTests(unittest.TestCase):
    def test_committed_wondev_woman_log(self):
        data = arena_log.load("wondev_woman")
        submission = data["submissions"][0]
        self.assertEqual(submission["submission_id"], 42166538)
        self.assertEqual(submission["sha256"], WW002_SHA)
        self.assertEqual(submission["source"], WW002)
        self.assertFalse(submission["factory_job"])
        self.assertFalse(submission["independent_review"])
        self.assertIn("without independent review", submission["notes"])
        leagues = {row["league"]: row for row in data["leagues"]}
        self.assertEqual(leagues["Wood 3"]["boss"], "TreBoss")
        self.assertEqual(leagues["Bronze"]["league_size"], 276)
        self.assertEqual(leagues["Silver"]["wins"], 213)
        self.assertEqual(leagues["Gold"]["rank"], 23)
        self.assertFalse(leagues["Gold"]["eligible"])
        tests = {row["sha256"]: row for row in data["test_games"]}
        self.assertEqual(tests[WW002_SHA]["wins"], 6)
        self.assertEqual(tests[WW002_SHA]["draws"], 1)
        self.assertIn("19-0", tests[WW002_SHA]["notes"])

    def test_append_and_reject_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _copy_source(root)
            recorded = arena_log.append_submission("wondev_woman", {
                "submission_id": 1,
                "source": WW002,
                "language": "C++",
                "league": "Wood 3",
                "date": "2027-01-01",
            }, root=root)
            self.assertEqual(recorded["sha256"], WW002_SHA)
            with self.assertRaises(arena_log.ArenaLogError):
                arena_log.append_submission("wondev_woman", {
                    "submission_id": 1,
                    "source": WW002,
                    "language": "C++",
                    "league": "Wood 3",
                    "date": "2027-01-01",
                }, root=root)
            with self.assertRaises(arena_log.ArenaLogError):
                arena_log.append_submission("wondev_woman", {
                    "submission_id": 2,
                    "source": WW002,
                    "sha256": "0" * 64,
                    "language": "C++",
                    "league": "Wood 3",
                    "date": "2027-01-01",
                }, root=root)
            arena_log.append_league("wondev_woman", {
                "league": "Gold", "rank": 23, "league_size": 520, "score": 26.02,
            }, root=root)
            with self.assertRaises(arena_log.ArenaLogError):
                arena_log.append_test_games("wondev_woman", {
                    "source": WW002, "wins": 6, "losses": 1, "draws": 1, "games": 7,
                }, root=root)
            arena_log.append_test_games("wondev_woman", {
                "source": WW002, "wins": 6, "losses": 1, "draws": 1, "games": 8,
            }, root=root)
            loaded = arena_log.load("wondev_woman", root=root)
            self.assertEqual(len(loaded["submissions"]), 1)
            self.assertEqual(loaded["leagues"][0]["rank"], 23)
            self.assertEqual(loaded["test_games"][0]["wins"], 6)

    def test_online_import_reads_progress_without_submitting(self):
        calls = []

        def fake_request(path, payload=None):
            calls.append((path, payload))
            if payload is not None:
                raise AssertionError("online import must not POST")
            if path.endswith("/progress"):
                return {
                    "submission_id": 42166538,
                    "league": "Gold",
                    "league_rank": 23,
                    "league_total": 520,
                    "score": "26.02",
                    "rank": 155,
                    "total": 2161,
                    "percentage": 12,
                    "eligible_for_promotion": False,
                    "league_boss": {"name": "WonderBoss", "score": 30.74, "rank": 1},
                    "league_history": [
                        {"league": "Silver", "entered_at": "2027-01-01T02:02:52Z"},
                        {"league": "Gold", "entered_at": "2027-01-01T03:55:00Z"},
                    ],
                }
            if path == "/test-games/99":
                return {
                    "test_game_id": 99,
                    "status": "done",
                    "poll_url": "/api/v1/test-games/99",
                    "log": {
                        "game_id": 99,
                        "scores": [0, 1],
                        "ranking": [1, 0],
                        "agents": [
                            {"index": 0, "me": False, "agent_id": -2},
                            {"index": 1, "me": True, "agent_id": 7},
                        ],
                    },
                }
            raise AssertionError(path)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _copy_source(root)
            recorded = arena_log.import_online(
                "wondev_woman", request_fn=fake_request, test_game_ids=[99],
                submission_id=42166538, source=WW002, root=root)
            self.assertEqual(recorded["league"]["league"], "Gold")
            self.assertEqual(recorded["league"]["boss"], "WonderBoss")
            self.assertFalse(recorded["league"]["eligible"])
            self.assertEqual(recorded["league"]["league_history"][1]["league"], "Gold")
            self.assertEqual(recorded["test_games"][0]["wins"], 1)
            self.assertEqual(recorded["test_games"][0]["sha256"], WW002_SHA)
            self.assertEqual(recorded["test_games"][0]["opponent"], "Boss")
            self.assertEqual(recorded["test_games"][0]["league"], "Gold")
            again = arena_log.import_online(
                "wondev_woman", request_fn=fake_request, test_game_ids=[99],
                submission_id=42166538, source=WW002, root=root)
            loaded = arena_log.load("wondev_woman", root=root)
            self.assertEqual(len(loaded["leagues"]), 1)
            self.assertEqual(len(loaded["test_games"]), 1)
            self.assertEqual(again["league"]["import_key"], recorded["league"]["import_key"])
            self.assertTrue(all(payload is None for _, payload in calls))
            saved = json.loads(arena_log.log_path("wondev_woman", root).read_text())
            self.assertNotIn("nickname", json.dumps(saved))

    def test_failed_import_does_not_mutate_log(self):
        def fake_request(path, payload=None):
            if path.endswith("/progress"):
                return {"submission_id": 1, "league": "Gold", "score": 1}
            raise RuntimeError("test game unavailable")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _copy_source(root)
            with self.assertRaises(RuntimeError):
                arena_log.import_online(
                    "wondev_woman", request_fn=fake_request, test_game_ids=[5],
                    source=WW002, root=root)
            self.assertFalse(arena_log.log_path("wondev_woman", root).exists())

    def test_cli_show_and_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _copy_source(root)
            self.assertEqual(arena_log.main([
                "--root", str(root), "append-league", "wondev_woman",
                "--league", "Gold", "--rank", "23",
            ]), 0)
            self.assertEqual(arena_log.main(["--root", str(root), "show", "wondev_woman"]), 0)
            self.assertEqual(arena_log.load("wondev_woman", root)["leagues"][0]["rank"], 23)
