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
        leagues = {(row["league"], row.get("submission_id")): row for row in data["leagues"]}
        self.assertEqual(leagues[("Wood 3", 42166538)]["boss"], "TreBoss")
        self.assertEqual(leagues[("Bronze", 42166538)]["league_size"], 276)
        self.assertEqual(leagues[("Silver", 42166538)]["wins"], 213)
        self.assertEqual(leagues[("Gold", 42166538)]["rank"], 23)
        self.assertFalse(leagues[("Gold", 42166538)]["eligible"])
        self.assertEqual(data["submissions"][1]["submission_id"], 42170479)
        self.assertEqual(leagues[("Gold", 42170479)]["rank"], 26)
        self.assertFalse(leagues[("Gold", 42170479)]["eligible"])
        silver = next(row for row in data["test_games"]
                      if row["sha256"] == WW002_SHA and row.get("league") == "Silver")
        self.assertEqual(silver["wins"], 6)
        self.assertEqual(silver["draws"], 1)
        self.assertIn("19-0", silver["notes"])
        gold_ww008 = next(row for row in data["test_games"]
                          if row.get("league") == "Gold" and row["sha256"] != WW002_SHA)
        self.assertEqual(gold_ww008["wins"], 3)
        self.assertEqual(gold_ww008["losses"], 7)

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
                            {"index": 1, "me": True, "agent_id": -1},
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
            self.assertEqual(recorded["test_games"][0]["opponent"], "default bot")
            self.assertEqual(recorded["test_games"][0]["league"], "unknown")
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

    def test_outcome_draw_multiplayer_and_fail_cause(self):
        draw = {
            "agents": [
                {"index": 0, "me": True, "agent_id": -1},
                {"index": 1, "me": False, "agent_id": 789},
            ],
            "scores": [19, 19],
            "ranking": [0, 1],
        }
        self.assertEqual(arena_log._outcome_from_log(draw)[:3], (0, 0, 1))
        seat1 = dict(draw, agents=[
            {"index": 0, "me": False, "agent_id": 789},
            {"index": 1, "me": True, "agent_id": -1},
        ])
        self.assertEqual(arena_log._outcome_from_log(seat1)[:3], (0, 0, 1))
        multi = {
            "agents": [
                {"index": 0, "me": False, "agent_id": 1},
                {"index": 1, "me": True, "agent_id": -1},
                {"index": 2, "me": False, "agent_id": 2},
            ],
            "scores": [5, 10, 7],
            "ranking": [1, 2, 0],
        }
        self.assertEqual(arena_log._outcome_from_log(multi)[:3], (1, 0, 0))
        ours_fail = {
            "agents": draw["agents"],
            "scores": [-1, 1],
            "ranking": [1, 0],
            "fail_cause": "TIMEOUT",
        }
        self.assertEqual(arena_log._outcome_from_log(ours_fail)[:3], (0, 1, 0))
        opp_fail = {
            "agents": draw["agents"],
            "scores": [1, -1],
            "ranking": [0, 1],
            "fail_cause": "TIMEOUT",
            "frames": [{"frame": 3, "agent": 1, "error": "timeout"}],
        }
        self.assertEqual(arena_log._outcome_from_log(opp_fail)[:3], (1, 0, 0))
        with self.assertRaises(arena_log.ArenaLogError):
            arena_log._outcome_from_log({
                "agents": draw["agents"],
                "scores": [1, 0],
                "fail_cause": "UNKNOWN",
            })

    def test_import_saved_silver_series_and_source_mismatch(self):
        ww001 = "products/wondev_woman/experiments/ww001/candidate.cpp"
        series = {
            WW002: [(1, 0), (1, 0), (1, 0), (1, 0), (1, 0), (1, 0), (0, 1), (19, 19)],
            ww001: [(1, 0)] * 8,
        }

        def make_request(path, payload=None):
            if payload is not None:
                raise AssertionError("online import must not POST")
            if path.endswith("/progress"):
                return {
                    "submission_id": 42166538,
                    "league": "Silver",
                    "league_boss": {"name": "LundenBoss", "agent_id": 4242, "score": 19.62},
                }
            game_id = int(path.rsplit("/", 1)[-1])
            source = WW002 if game_id < 200 else ww001
            scores = series[source][game_id % 100]
            ranking = [0, 1] if scores[0] >= scores[1] else [1, 0]
            return {
                "test_game_id": game_id,
                "status": "done",
                "log": {
                    "game_id": 957865507 if scores == (19, 19) else game_id,
                    "league": "Silver",
                    "scores": list(scores),
                    "ranking": ranking,
                    "agents": [
                        {"index": 0, "me": True, "agent_id": -1},
                        {"index": 1, "me": False, "agent_id": 4242},
                    ],
                },
            }

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _copy_source(root)
            ww001_dir = root / "products/wondev_woman/experiments/ww001"
            ww001_dir.mkdir(parents=True)
            (ww001_dir / "candidate.cpp").write_text(
                (ROOT / ww001).read_text(encoding="utf-8"), encoding="utf-8")
            ww002_ids = list(range(100, 108))
            ww001_ids = list(range(200, 208))
            first = arena_log.import_online(
                "wondev_woman", request_fn=make_request, test_game_ids=ww002_ids,
                source=WW002, root=root)
            second = arena_log.import_online(
                "wondev_woman", request_fn=make_request, test_game_ids=ww001_ids,
                source=ww001, root=root)
            ww002_rows = [row for row in arena_log.load("wondev_woman", root)["test_games"]
                          if row["source"] == WW002]
            ww001_rows = [row for row in arena_log.load("wondev_woman", root)["test_games"]
                          if row["source"] == ww001]
            self.assertEqual(sum(row["wins"] for row in ww002_rows), 6)
            self.assertEqual(sum(row["losses"] for row in ww002_rows), 1)
            self.assertEqual(sum(row["draws"] for row in ww002_rows), 1)
            self.assertEqual(sum(row["wins"] for row in ww001_rows), 8)
            self.assertEqual(first["test_games"][0]["opponent"], "LundenBoss")
            self.assertEqual(first["test_games"][-1]["draws"], 1)
            self.assertEqual(second["test_games"][0]["league"], "Silver")
            with self.assertRaises(arena_log.ArenaLogError):
                arena_log.import_online(
                    "wondev_woman", request_fn=make_request, test_game_ids=[100],
                    source=ww001, root=root)
