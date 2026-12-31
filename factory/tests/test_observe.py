"""Offline tests for factory.observe ingestion, idempotency, attribution and adapter hooks."""

import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from factory import observe
from products.code_royale import adapter as cr_adapter
from products.troll_farm import adapter as tf_adapter

ROOT = Path(__file__).resolve().parents[2]


def _cr_log(gid, seat, scores, actions, *, opp_id=777):
    frames = [{"frame": 0}]
    idx = 1
    for action, train in actions:
        if seat == 0:
            frames.append({"frame": idx, "agent": 0, "stdout": f"{action}\n{train}"})
            frames.append({"frame": idx + 1, "agent": 1, "stdout": "WAIT\nTRAIN"})
        else:
            frames.append({"frame": idx, "agent": 0, "stdout": "WAIT\nTRAIN"})
            frames.append({"frame": idx + 1, "agent": 1, "stdout": f"{action}\n{train}"})
        idx += 2
    return {
        "game_id": gid,
        "scores": scores,
        "agents": [
            {"index": seat, "me": True, "nickname": "Me"},
            {"index": 1 - seat, "me": False, "agent_id": opp_id, "nickname": "HiddenRival"},
        ],
        "frames": frames,
    }


class ObserveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = observe.TelemetryStore(self.root / "telemetry.sqlite3")

    def test_code_royale_and_troll_farm_analyze_battle_hooks(self):
        log = _cr_log(
            1,
            0,
            [0, 12],
            [
                ("BUILD 1 BARRACKS-KNIGHT", "TRAIN"),
                ("MOVE 100 100", "TRAIN 1"),
                ("MOVE 120 100", "TRAIN"),
                ("BUILD 2 TOWER", "TRAIN 1"),
                ("BUILD 3 MINE", "TRAIN"),
            ],
        )
        m = cr_adapter.analyze_battle(log, 0)
        self.assertEqual(
            m,
            {
                "early_death": True,
                "moves": 2,
                "max_move_streak": 2,
                "towers": 1,
                "mines": 1,
                "barracks": 1,
                "trains": 2,
                "ending": "queen destroyed",
            },
        )

        tf_log = {
            "scores": [5, 2],
            "frames": [
                {"frame": 0},
                {"frame": 1, "agent": 0, "summary": "$0: troll 1 harvested 2 fruits"},
                {
                    "frame": 2,
                    "agent": 1,
                    "summary": "$0: [failed] troll 1 target blocked\n$0: troll 2 dropped 3 items to the shack\n$0: trained a troll",
                },
            ],
        }
        tm = tf_adapter.analyze_battle(tf_log, 0)
        self.assertEqual(tm["blocked"], 1)
        self.assertEqual(tm["longest_blocked"], 1)
        self.assertEqual(tm["drops"], 1)
        self.assertEqual(tm["items"], 3)
        self.assertEqual(tm["harvested"], 1)
        self.assertEqual(tm["trained"], 1)
        self.assertEqual(tm["other_failures"], 0)

    def test_double_ingest_idempotent_and_attribution_rules_isolation(self):
        logs_a = [
            _cr_log(10, 0, [0, 15], [("MOVE 10 10", "TRAIN")] * 2),
            _cr_log(11, 1, [0, 20], [("BUILD 1 TOWER", "TRAIN 1")] * 2),
        ]
        logs_b = [
            _cr_log(20, 0, [30, 0], [("BUILD 1 MINE", "TRAIN 1")] * 2),
            _cr_log(21, 1, [10, 25], [("MOVE 20 20", "TRAIN")] * 2),
        ]
        logs_c = [
            _cr_log(30, 0, [50, 0], [("BUILD 2 TOWER", "TRAIN 1")] * 2),
        ]
        self.store.upsert_release("code_royale", 100, rules="Bronze:r1", league="Bronze", score=18.0, league_rank=300)
        self.store.upsert_release("code_royale", 200, rules="Bronze:r1", league="Bronze", score=24.0, league_rank=100)
        self.store.upsert_release("code_royale", 300, rules="Silver:r2", league="Silver", score=12.0, league_rank=50)

        r1 = self.store.ingest_logs(cr_adapter, "code_royale", 100, logs_a, rules="Bronze:r1", league="Bronze")
        r2 = self.store.ingest_logs(cr_adapter, "code_royale", 100, logs_a, rules="Bronze:r1", league="Bronze")
        self.assertEqual((r1["inserted"], r1["skipped"]), (2, 0))
        self.assertEqual((r2["inserted"], r2["skipped"]), (0, 2))
        self.store.ingest_logs(cr_adapter, "code_royale", 200, logs_b, rules="Bronze:r1", league="Bronze")
        self.store.ingest_logs(cr_adapter, "code_royale", 300, logs_c, rules="Silver:r2", league="Silver")

        rep1 = self.store.attribution_report("code_royale")
        rep2 = self.store.attribution_report("code_royale")
        self.assertEqual(json.dumps(rep1, sort_keys=True), json.dumps(rep2, sort_keys=True))
        self.assertNotIn("HiddenRival", json.dumps(rep1))
        self.assertNotIn("stdout", json.dumps(rep1))

        rels = {r["submission_id"]: r for r in rep1["releases"]}
        self.assertIsNone(rels[100]["delta_vs_previous"])
        self.assertEqual(rels[200]["delta_vs_previous"]["previous_submission_id"], 100)
        self.assertEqual(rels[200]["delta_vs_previous"]["score"], 6.0)
        self.assertEqual(rels[200]["delta_vs_previous"]["league_rank"], -200)
        # Silver:r2 must not compute a delta against Bronze:r1.
        self.assertIsNone(rels[300]["delta_vs_previous"])
        self.assertEqual(rels[100]["by_seat"]["0"]["wins"], 0)
        self.assertEqual(rels[100]["by_seat"]["1"]["wins"], 1)

    def test_csv_ingest_idempotent_on_real_archive(self):
        csv_path = ROOT / "products" / "code_royale" / "history" / "42038298.csv"
        first = self.store.ingest_csv("code_royale", csv_path, rules="Bronze:f6e9")
        second = self.store.ingest_csv("code_royale", csv_path, rules="Bronze:f6e9")
        self.assertEqual(first["inserted"], 60)
        self.assertEqual(first["excluded"], 60)
        self.assertEqual(second["inserted"], 0)
        self.assertEqual(second["skipped"], 60)
        self.assertEqual(second["excluded"], 60)
        rep = self.store.attribution_report("code_royale")
        entry = rep["releases"][0]
        self.assertEqual(entry["submission_id"], 42038298)
        self.assertEqual(entry["battles"], 60)
        # CSV lacks move/tower counts so those keys must not appear averaged with zeros.
        self.assertNotIn("moves", entry["metrics"])
        self.assertIn("early_death", entry["metrics"])

    def test_live_ingest_paginates_skips_existing_and_stops_on_quota_or_429(self):
        from factory.runner import digest

        matching_rules = "Bronze:" + digest(b"s")
        # Seed game 101 so it must be skipped without requesting /games/101.
        self.store.ingest_logs(
            cr_adapter,
            "code_royale",
            500,
            [_cr_log(101, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])],
            rules=matching_rules,
            league="Bronze",
        )
        calls = []

        def fake_api(path):
            calls.append(path)
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 20}}}
            if path == "/puzzles/code-royale/progress":
                return {
                    "submission_id": 500,
                    "league": "Bronze",
                    "league_rank": 50,
                    "league_total": 1000,
                    "score": 25.0,
                    "in_progress": False,
                    "percentage": 100,
                    "limits": {"requests": {"remaining": 19}},
                }
            if path == "/puzzles/code-royale/battles?limit=100":
                return {
                    "submission_id": 500,
                    "next_before": 102,
                    "battles": [
                        {"game_id": 101, "done": True, "players": [{"me": True}, {"me": False}]},
                        {"game_id": 102, "done": True, "players": [{"me": True}, {"me": False}]},
                    ],
                    "limits": {"requests": {"remaining": 18}},
                }
            if path == "/puzzles/code-royale/battles?limit=100&before=102":
                return {
                    "submission_id": 500,
                    "battles": [
                        {"game_id": 103, "done": True, "players": [{"me": True}, {"me": False}]},
                    ],
                    "limits": {"requests": {"remaining": 10}},
                }
            if path == "/games/102?format=json":
                out = _cr_log(102, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN 1")])
                out["limits"] = {"requests": {"remaining": 3}}
                return out
            raise AssertionError(path)

        res = self.store.ingest_live(cr_adapter, "code_royale", request_fn=fake_api, min_requests=4)
        self.assertNotIn("/games/101?format=json", calls)
        self.assertEqual(res["inserted"], 1)
        self.assertEqual(res["skipped"], 1)
        self.assertTrue(res["partial"])
        self.assertEqual(res["stopped_reason"], "low_request_quota")
        self.assertEqual(res["remaining_ids"], [103])

        # Verify clean HTTP 429 stop with explicit game_ids.
        def rate_limited(path):
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 20}}}
            raise RuntimeError("HTTP 429. Wait at least 30 seconds")

        res429 = self.store.ingest_live(
            cr_adapter, "code_royale", submission_id=500, game_ids=[103, 104], request_fn=rate_limited
        )
        self.assertTrue(res429["partial"])
        self.assertEqual(res429["stopped_reason"], "rate_limited")
        self.assertEqual(res429["remaining_ids"], [103, 104])

    def test_fault_endings_classified_explicitly(self):
        opp_fault = _cr_log(1, 0, [22, -1], [("BUILD 1 TOWER", "TRAIN")])
        own_fault = _cr_log(2, 0, [-1, 22], [("BUILD 1 TOWER", "TRAIN")])
        both_fault = _cr_log(3, 0, [-1, -1], [("BUILD 1 TOWER", "TRAIN")])
        self.assertEqual(cr_adapter.analyze_battle(opp_fault, 0)["ending"], "opponent fault")
        self.assertEqual(cr_adapter.analyze_battle(own_fault, 0)["ending"], "own fault")
        self.assertEqual(cr_adapter.analyze_battle(both_fault, 0)["ending"], "mutual fault")

    def test_conflicting_rules_and_archived_live_import_fail_closed(self):
        self.store.upsert_release(
            "code_royale", 200, source_sha256="a" * 64, rules="Bronze:r1", league="Bronze"
        )
        self.store.ingest_logs(
            cr_adapter,
            "code_royale",
            200,
            [_cr_log(50, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])],
            rules="Bronze:r1",
            league="Bronze",
        )
        # Same game_id under conflicting rules must fail closed.
        with self.assertRaisesRegex(ValueError, "Conflicting rules"):
            self.store.ingest_logs(
                cr_adapter,
                "code_royale",
                200,
                [_cr_log(50, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])],
                rules="Silver:r2",
                league="Silver",
            )
        # Different source_sha256 for the same submission across contexts must fail closed.
        with self.assertRaisesRegex(ValueError, "Conflicting source_sha256"):
            self.store.upsert_release(
                "code_royale", 200, source_sha256="b" * 64, rules="Silver:r2", league="Silver"
            )
        # Re-importing an archived release without prior rules must not inherit live Silver rules.
        def silver_api(path):
            if path == "/puzzles/code-royale":
                return {"league": "Silver", "statement": "silver", "limits": {"requests": {"remaining": 20}}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 999, "league": "Silver", "limits": {"requests": {"remaining": 19}}}
            raise AssertionError(path)

        with self.assertRaisesRegex(ValueError, "explicit --rules"):
            self.store.ingest_live(
                cr_adapter, "code_royale", submission_id=201, game_ids=[60], request_fn=silver_api
            )
        # Adding a second context with distinct game_id succeeds, then ambiguous explicit import fails closed.
        self.store.upsert_release(
            "code_royale", 200, source_sha256="a" * 64, rules="Silver:r2", league="Silver"
        )
        with self.assertRaisesRegex(ValueError, "Multiple contexts"):
            self.store.ingest_live(
                cr_adapter, "code_royale", submission_id=200, game_ids=[52], request_fn=silver_api
            )
        # Existing Bronze slice remains intact after failed conflicts.
        rep = self.store.attribution_report("code_royale", rules="Bronze:r1")
        self.assertEqual(rep["releases"][0]["rules"], "Bronze:r1")
        self.assertEqual(rep["releases"][0]["battles"], 1)

        # Untagged mixed-league battles stored directly in DB fail attribution loudly.
        with self.store.transaction() as db:
            db.execute(
                """INSERT INTO battles(
                product, submission_id, game_id, rules, league, result, seat,
                own_score, enemy_score, turns, opponent_id, ended_utc,
                metrics, source, ingested_at)
                VALUES('code_royale', 202, 1, '', 'Bronze', 'win', 0, 10, 0, 5, NULL, NULL, '{}', 'live', 1.0)"""
            )
            db.execute(
                """INSERT INTO battles(
                product, submission_id, game_id, rules, league, result, seat,
                own_score, enemy_score, turns, opponent_id, ended_utc,
                metrics, source, ingested_at)
                VALUES('code_royale', 202, 2, '', 'Silver', 'win', 0, 10, 0, 5, NULL, NULL, '{}', 'live', 1.0)"""
            )
        with self.assertRaisesRegex(ValueError, "Mixed leagues"):
            self.store.attribution_report("code_royale")

    def test_max_games_reports_partial_and_battles_429_stops_cleanly(self):
        def ok_api(path):
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 30}}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 700, "league": "Bronze", "limits": {"requests": {"remaining": 29}}}
            if path == "/puzzles/code-royale/battles?limit=100":
                return {
                    "submission_id": 700,
                    "battles": [
                        {"game_id": 701, "done": True, "players": [{"me": True}, {"me": False}]},
                        {"game_id": 702, "done": True, "players": [{"me": True}, {"me": False}]},
                    ],
                    "limits": {"requests": {"remaining": 28}},
                }
            if path == "/games/701?format=json":
                out = _cr_log(701, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN 1")])
                out["limits"] = {"requests": {"remaining": 27}}
                return out
            raise AssertionError(path)

        res = self.store.ingest_live(
            cr_adapter, "code_royale", request_fn=ok_api, min_requests=4, max_games=1
        )
        self.assertTrue(res["partial"])
        self.assertEqual(res["stopped_reason"], "max_games_reached")
        self.assertEqual(res["remaining_ids"], [702])
        self.assertEqual(res["inserted"], 1)

        def battles_429(path):
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 30}}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 700, "league": "Bronze", "limits": {"requests": {"remaining": 29}}}
            if path.startswith("/puzzles/code-royale/battles"):
                raise RuntimeError("HTTP 429. Wait 60 seconds")
            raise AssertionError(path)

        res429 = self.store.ingest_live(cr_adapter, "code_royale", request_fn=battles_429)
        self.assertTrue(res429["partial"])
        self.assertEqual(res429["stopped_reason"], "rate_limited")

    def test_identity_guards_settled_protection_and_pagination_stop(self):
        # 1. Explicit game_ids without submission_id must fail closed.
        with self.assertRaisesRegex(ValueError, "requires explicit submission_id"):
            self.store.ingest_live(cr_adapter, "code_royale", game_ids=[1, 2])

        # 2. Rules/league mismatch rejected on upsert.
        with self.assertRaisesRegex(ValueError, "does not match league"):
            self.store.upsert_release("code_royale", 800, rules="Bronze:r1", league="Silver")

        # 3. Settled release ignores provisional score/rank from an in-progress upsert.
        self.store.upsert_release(
            "code_royale",
            801,
            rules="Bronze:r1",
            league="Bronze",
            score=25.51,
            league_rank=65,
            in_progress=False,
            percentage=100,
        )
        self.store.upsert_release(
            "code_royale",
            801,
            rules="Bronze:r1",
            league="Bronze",
            score=12.0,
            league_rank=999,
            in_progress=True,
            percentage=20,
        )
        rel = {r["submission_id"]: r for r in self.store.attribution_report("code_royale")["releases"]}[801]
        self.assertEqual((rel["score"], rel["league_rank"], rel["in_progress"], rel["percentage"]), (25.51, 65, False, 100))

        # 4. Returned game_id mismatch rejected.
        def wrong_gid(path):
            return _cr_log(999, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])

        with self.assertRaisesRegex(ValueError, "Requested game 802 but received game 999"):
            self.store.ingest_live(
                cr_adapter, "code_royale", submission_id=801, game_ids=[802], rules="Bronze:r1", request_fn=wrong_gid
            )

        # 5. Archived-ID path with zero remaining requests stops before calling /progress.
        calls = []

        def low_puzzle(path):
            calls.append(path)
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 0}}}
            raise AssertionError(f"Should not call {path}")

        res_low = self.store.ingest_live(
            cr_adapter, "code_royale", submission_id=803, game_ids=[10], request_fn=low_puzzle, min_requests=4
        )
        self.assertTrue(res_low["partial"])
        self.assertEqual(res_low["stopped_reason"], "low_request_quota")
        self.assertEqual(calls, ["/puzzles/code-royale"])

        # 6. HTTP 429 on second battle page returns immediately without requesting /games/*.
        page_calls = []

        def page2_429(path):
            page_calls.append(path)
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 30}}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 804, "league": "Bronze", "limits": {"requests": {"remaining": 29}}}
            if path == "/puzzles/code-royale/battles?limit=100":
                return {
                    "submission_id": 804,
                    "next_before": 50,
                    "battles": [{"game_id": 7, "done": True, "players": [{"me": True}, {"me": False}]}],
                    "limits": {"requests": {"remaining": 28}},
                }
            if path == "/puzzles/code-royale/battles?limit=100&before=50":
                raise RuntimeError("HTTP 429. Wait 30s")
            raise AssertionError(f"Should not call {path}")

        res_p429 = self.store.ingest_live(cr_adapter, "code_royale", request_fn=page2_429)
        self.assertTrue(res_p429["partial"])
        self.assertEqual(res_p429["stopped_reason"], "rate_limited")
        self.assertEqual(res_p429["next_before"], 50)
        self.assertEqual(res_p429["remaining_ids"], [7])
        self.assertFalse(any(p.startswith("/games/") for p in page_calls))

        # 7. Pagination hitting max_pages reports partial and preserves next_before cursor.
        def infinite_pages(path):
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 30}}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 805, "league": "Bronze", "limits": {"requests": {"remaining": 29}}}
            if path == "/puzzles/code-royale/battles?limit=100":
                return {"submission_id": 805, "next_before": 90, "battles": [], "limits": {"requests": {"remaining": 28}}}
            if path == "/puzzles/code-royale/battles?limit=100&before=90":
                return {"submission_id": 805, "next_before": 80, "battles": [], "limits": {"requests": {"remaining": 27}}}
            raise AssertionError(path)

        res_cap = self.store.ingest_live(cr_adapter, "code_royale", request_fn=infinite_pages, max_pages=2)
        self.assertTrue(res_cap["partial"])
        self.assertEqual(res_cap["stopped_reason"], "page_limit_reached")
        self.assertEqual(res_cap["next_before"], 80)

        # 8. Mixed-league CSV rejected.
        mixed_csv = self.root / "mixed.csv"
        mixed_csv.write_text(
            "submission_id,game_id,ended_utc,league,result,seat,own_score,enemy_score,own_turns,ending\n"
            "900,1,,Bronze,win,0,10,0,50,enemy queen destroyed\n"
            "900,2,,Silver,win,0,10,0,50,enemy queen destroyed\n"
        )
        with self.assertRaisesRegex(ValueError, "Mixed leagues"):
            self.store.ingest_csv("code_royale", mixed_csv)

    def test_round3_csv_sid_conflict_stale_live_rules_cursor_and_zero_pages(self):
        # 1. CSV submission_id override conflicting with row submission_id rejected.
        csv_path = ROOT / "products" / "code_royale" / "history" / "42038298.csv"
        with self.assertRaisesRegex(ValueError, "conflicts with requested submission_id"):
            self.store.ingest_csv("code_royale", csv_path, submission_id=42051591, league="Bronze")

        # 2. Stale same-league rules fingerprint rejected against authenticated live puzzle.
        def live_bronze(path):
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "current-statement", "limits": {"requests": {"remaining": 20}}}
            raise AssertionError(path)

        with self.assertRaisesRegex(ValueError, "do not match live puzzle rules"):
            self.store.ingest_live(
                cr_adapter, "code_royale", rules="Bronze:0000stale", request_fn=live_bronze
            )

        # 3. Initial 429 preserves incoming before cursor.
        def early_429(path):
            raise RuntimeError("HTTP 429. Wait 30s")

        res = self.store.ingest_live(cr_adapter, "code_royale", before=44, request_fn=early_429)
        self.assertTrue(res["partial"])
        self.assertEqual(res["stopped_reason"], "rate_limited")
        self.assertEqual(res["next_before"], 44)

        # 4. max_pages=0 and invalid min_requests / max_games fail closed before any request.
        with self.assertRaisesRegex(ValueError, "max_pages"):
            self.store.ingest_live(cr_adapter, "code_royale", max_pages=0)
        def fail_if_called(path):
            raise AssertionError(f"Should not call {path}")
        for bad_min in (0, -2, True):
            with self.assertRaisesRegex(ValueError, "min_requests"):
                self.store.ingest_live(cr_adapter, "code_royale", min_requests=bad_min, request_fn=fail_if_called)
        for bad_max in (-1, 0, False):
            with self.assertRaisesRegex(ValueError, "max_games"):
                self.store.ingest_live(cr_adapter, "code_royale", max_games=bad_max, request_fn=fail_if_called)

    def test_round4_list_request_quota_attribution_shrink_guard_and_cursor_clearing(self):
        # 1. List-shaped requests [10, 0] stops archived ingestion before fetching next game.
        fetched = []

        def list_quota_api(path):
            fetched.append(path)
            gid = int(path.split("/")[2].split("?")[0])
            out = _cr_log(gid, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])
            out["limits"] = {"requests": [{"remaining": 10}, {"remaining": 0}]}
            return out

        self.store.upsert_release("code_royale", 910, rules="Bronze:r1", league="Bronze")
        # Seed remaining=None path first; test with live discovery carrying list quota.
        def discovery_list_quota(path):
            fetched.append(path)
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "s", "limits": {"requests": [{"remaining": 10}, {"remaining": 10}]}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 911, "league": "Bronze", "limits": {"requests": [{"remaining": 9}]}}
            if path == "/puzzles/code-royale/battles?limit=100":
                return {
                    "submission_id": 911,
                    "battles": [
                        {"game_id": 1001, "done": True, "players": [{"me": True}, {"me": False}]},
                        {"game_id": 1002, "done": True, "players": [{"me": True}, {"me": False}]},
                    ],
                    "limits": {"requests": [{"remaining": 8}]},
                }
            if path == "/games/1001?format=json":
                out = _cr_log(1001, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])
                out["limits"] = {"requests": [{"remaining": 10}, {"remaining": 0}]}
                return out
            raise AssertionError(f"Should not fetch {path}")

        res_q = self.store.ingest_live(cr_adapter, "code_royale", request_fn=discovery_list_quota, min_requests=4)
        self.assertTrue(res_q["partial"])
        self.assertEqual(res_q["stopped_reason"], "low_request_quota")
        self.assertEqual(res_q["remaining_ids"], [1002])

        # 2. export_attribution refuses overwriting non-empty history with empty or shrunken DB.
        empty_store = observe.TelemetryStore(self.root / "empty_tel.sqlite3")
        attr_out = self.root / "attribution.json"
        attr_out.write_text(
            json.dumps(
                {
                    "product": "code_royale",
                    "releases": [{"submission_id": 100, "battles": 60}],
                }
            )
        )
        with self.assertRaisesRegex(ValueError, "empty report"):
            empty_store.export_attribution("code_royale", out_path=attr_out)
        empty_store.export_attribution("code_royale", out_path=attr_out, allow_shrink=True)
        self.assertEqual(json.loads(attr_out.read_text())["releases"], [])

        # 3. Resumed terminal page clears next_before; explicit-ID early exit preserves before cursor.
        def terminal_page(path):
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 20}}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 912, "league": "Bronze", "limits": {"requests": {"remaining": 19}}}
            if path == "/puzzles/code-royale/battles?limit=100&before=44":
                return {"submission_id": 912, "battles": [], "limits": {"requests": {"remaining": 18}}}
            raise AssertionError(path)

        res_term = self.store.ingest_live(cr_adapter, "code_royale", before=44, request_fn=terminal_page)
        self.assertFalse(res_term["partial"])
        self.assertIsNone(res_term["next_before"])

        def low_arch(path):
            return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 0}}}

        res_arch = self.store.ingest_live(
            cr_adapter, "code_royale", submission_id=913, game_ids=[5], before=44, request_fn=low_arch, min_requests=4
        )
        self.assertTrue(res_arch["partial"])
        self.assertEqual(res_arch["next_before"], 44)

        # 4. Equal-count snapshots cannot clear metadata or regress settled status.
        meta_out = self.root / "attribution_meta.json"
        rich_store = observe.TelemetryStore(self.root / "rich_tel.sqlite3")
        rich_store.upsert_release(
            "code_royale",
            200,
            ticket_id="CR-001",
            source_sha256="a" * 64,
            rules="Bronze:r1",
            league="Bronze",
            league_rank=50,
            league_total=1000,
            rank=500,
            total=5000,
            score=25.5,
            boss_score=27.0,
            in_progress=False,
            percentage=100,
        )
        rich_store.ingest_logs(
            cr_adapter,
            "code_royale",
            200,
            [_cr_log(1, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])],
            rules="Bronze:r1",
            league="Bronze",
        )
        rich_store.export_attribution("code_royale", out_path=meta_out)
        baseline_meta = json.loads(meta_out.read_text())
        for field, bad_val in (
            ("source_sha256", None),
            ("rules", None),
            ("score", None),
            ("in_progress", None),
            ("in_progress", True),
        ):
            mutated = json.loads(json.dumps(baseline_meta))
            mutated["releases"][0][field] = bad_val
            with patch.object(rich_store, "attribution_report", return_value=mutated):
                with self.assertRaisesRegex(ValueError, "Refusing to"):
                    rich_store.export_attribution("code_royale", out_path=meta_out)
        self.assertEqual(json.loads(meta_out.read_text()), baseline_meta)

        endings_out = self.root / "attribution_endings.json"
        endings_seed = json.loads(json.dumps(baseline_meta))
        endings_seed["releases"][0]["battles"] = 2
        endings_seed["releases"][0]["endings"] = {"a": 1, "b": 1}
        endings_out.write_text(json.dumps(endings_seed))
        for bad_endings in ({"a": 1}, {"a": 2}):
            mutated_end = json.loads(json.dumps(endings_seed))
            mutated_end["releases"][0]["endings"] = bad_endings
            with patch.object(rich_store, "attribution_report", return_value=mutated_end):
                with self.assertRaisesRegex(ValueError, "Refusing to shrink ending"):
                    rich_store.export_attribution("code_royale", out_path=endings_out)
        self.assertEqual(json.loads(endings_out.read_text()), endings_seed)

        # 5. Concurrent interleaved export_attribution preserves the 3-release snapshot.
        import threading
        conc_out = self.root / "attribution_conc.json"
        s2 = observe.TelemetryStore(self.root / "s2.sqlite3")
        s3 = observe.TelemetryStore(self.root / "s3.sqlite3")
        for sid in (10, 20):
            s2.upsert_release("code_royale", sid, rules="Bronze:r1", league="Bronze")
            s3.upsert_release("code_royale", sid, rules="Bronze:r1", league="Bronze")
        s3.upsert_release("code_royale", 30, rules="Bronze:r1", league="Bronze")
        s2_computed = threading.Event()
        s3_done = threading.Event()
        orig_report_s2 = s2.attribution_report

        def slow_s2_report(product):
            out = orig_report_s2(product)
            s2_computed.set()
            s3_done.wait(timeout=2)
            return out

        errs = []

        def run_s2():
            try:
                with patch.object(s2, "attribution_report", side_effect=slow_s2_report):
                    s2.export_attribution("code_royale", out_path=conc_out)
            except ValueError as exc:
                errs.append(str(exc))

        def run_s3():
            s2_computed.wait(timeout=2)
            s3.export_attribution("code_royale", out_path=conc_out)
            s3_done.set()

        t1 = threading.Thread(target=run_s2)
        t2 = threading.Thread(target=run_s3)
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        self.assertEqual([r["submission_id"] for r in json.loads(conc_out.read_text())["releases"]], [10, 20, 30])
        self.assertTrue(any("shrink attribution snapshot" in e for e in errs))

        # 6. Archived ingestion with known rules stops after first unknown/malformed quota response.
        for idx_case, bad_lim in enumerate(
            ({"requests": []}, {"requests": [{"remaining": 10}, {"remaining": "0"}]})
        ):
            sid_case = 950 + idx_case
            seen_g = []

            def arch_bad_quota(path, lim=bad_lim):
                seen_g.append(path)
                gid = int(path.split("/")[2].split("?")[0])
                out = _cr_log(gid, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])
                out["limits"] = lim
                return out

            res_u = self.store.ingest_live(
                cr_adapter,
                "code_royale",
                submission_id=sid_case,
                game_ids=[2001, 2002, 2003],
                rules="Bronze:r1",
                request_fn=arch_bad_quota,
                min_requests=4,
            )
            self.assertEqual(seen_g, ["/games/2001?format=json"])
            self.assertEqual(res_u["inserted"], 1)
            self.assertTrue(res_u["partial"])
            self.assertEqual(res_u["stopped_reason"], "unknown_request_quota")
            self.assertEqual(res_u["remaining_ids"], [2002, 2003])

        seen_boundary = []

        def arch_boundary_bad(path):
            seen_boundary.append(path)
            gid = int(path.split("/")[2].split("?")[0])
            out = _cr_log(gid, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])
            out["limits"] = {"requests": []}
            return out

        res_b = self.store.ingest_live(
            cr_adapter,
            "code_royale",
            submission_id=955,
            game_ids=[2001, 2002, 2003],
            rules="Bronze:r1",
            request_fn=arch_boundary_bad,
            min_requests=4,
            max_games=1,
        )
        self.assertEqual(seen_boundary, ["/games/2001?format=json"])
        self.assertEqual(res_b["inserted"], 1)
        self.assertTrue(res_b["partial"])
        self.assertEqual(res_b["stopped_reason"], "unknown_request_quota")
        self.assertEqual(res_b["remaining_ids"], [2002, 2003])

        # 7. Quota stop reason takes precedence over page_limit_reached when max_pages=1 and max_games=1 coincide.
        for bad_lim_p, expected_reason in (
            ({"requests": []}, "unknown_request_quota"),
            ({"requests": {"remaining": 1}}, "low_request_quota"),
        ):
            def page_and_game_cap(path, lim=bad_lim_p):
                if path == "/puzzles/code-royale":
                    return {"league": "Bronze", "statement": "s", "limits": {"requests": {"remaining": 20}}}
                if path == "/puzzles/code-royale/progress":
                    return {"submission_id": 960, "league": "Bronze", "limits": {"requests": {"remaining": 19}}}
                if path == "/puzzles/code-royale/battles?limit=100":
                    return {
                        "submission_id": 960,
                        "next_before": 55,
                        "battles": [
                            {"game_id": 3001, "done": True, "players": [{"me": True}, {"me": False}]},
                            {"game_id": 3002, "done": True, "players": [{"me": True}, {"me": False}]},
                        ],
                        "limits": {"requests": {"remaining": 18}},
                    }
                if path == "/games/3001?format=json":
                    out = _cr_log(3001, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])
                    out["limits"] = lim
                    return out
                raise AssertionError(path)

            s_pg = observe.TelemetryStore(self.root / f"pg_{expected_reason}.sqlite3")
            res_pg = s_pg.ingest_live(
                cr_adapter, "code_royale", request_fn=page_and_game_cap, min_requests=4, max_pages=1, max_games=1
            )
            self.assertTrue(res_pg["partial"])
            self.assertEqual(res_pg["stopped_reason"], expected_reason)
            self.assertEqual(res_pg["next_before"], 55)
            self.assertEqual(res_pg["remaining_ids"], [3002])

    def test_single_submission_spans_multiple_contexts_with_isolated_attribution(self):
        # One submission plays across Bronze -> Gold -> Legend in one SQLite store.
        self.store.upsert_release(
            "code_royale",
            4200,
            source_sha256="c" * 64,
            rules="Bronze:r1",
            league="Bronze",
            score=25.0,
            in_progress=False,
            percentage=100,
            interval_start_utc="2026-12-01T00:00:00Z",
            interval_end_utc="2026-12-02T00:00:00Z",
        )
        self.store.upsert_release(
            "code_royale",
            4200,
            source_sha256="c" * 64,
            env_fingerprint="Gold:r2",
            league="Gold",
            score=22.0,
            in_progress=False,
            percentage=100,
            interval_start_utc="2026-12-02T00:00:00Z",
            interval_end_utc="2026-12-03T00:00:00Z",
        )
        self.store.upsert_release(
            "code_royale",
            4200,
            source_sha256="c" * 64,
            rules="Legend:r3",
            league="Legend",
            score=19.5,
            in_progress=True,
            percentage=40,
            interval_start_utc="2026-12-03T00:00:00Z",
        )
        self.store.ingest_logs(
            cr_adapter,
            "code_royale",
            4200,
            [_cr_log(1, 0, [20, 0], [("BUILD 1 TOWER", "TRAIN")])],
            rules="Bronze:r1",
            league="Bronze",
        )
        self.store.ingest_logs(
            cr_adapter,
            "code_royale",
            4200,
            [_cr_log(2, 0, [0, 20], [("BUILD 1 TOWER", "TRAIN")])],
            env_fingerprint="Gold:r2",
            league="Gold",
        )
        self.store.ingest_logs(
            cr_adapter,
            "code_royale",
            4200,
            [_cr_log(3, 0, [15, 15], [("BUILD 1 MINE", "TRAIN")])],
            rules="Legend:r3",
            league="Legend",
        )
        # Second submission in Gold:r2 compares strictly against 4200's Gold:r2 slice.
        self.store.upsert_release(
            "code_royale",
            4201,
            source_sha256="d" * 64,
            rules="Gold:r2",
            league="Gold",
            score=26.0,
            in_progress=False,
            percentage=100,
        )
        self.store.ingest_logs(
            cr_adapter,
            "code_royale",
            4201,
            [_cr_log(4, 0, [30, 0], [("BUILD 1 TOWER", "TRAIN")])],
            rules="Gold:r2",
            league="Gold",
        )

        # Conflicting rules and env_fingerprint fail closed.
        with self.assertRaisesRegex(ValueError, "Conflicting rules and env_fingerprint"):
            self.store.attribution_report("code_royale", rules="Bronze:r1", env_fingerprint="Gold:r2")

        # Full report keeps all three slices isolated and chronologically ordered.
        rep = self.store.attribution_report("code_royale")
        rels = rep["releases"]
        self.assertEqual(
            [(r["submission_id"], r["rules"]) for r in rels],
            [(4200, "Bronze:r1"), (4200, "Gold:r2"), (4200, "Legend:r3"), (4201, "Gold:r2")],
        )
        self.assertEqual([r["battles"] for r in rels], [1, 1, 1, 1])
        self.assertEqual([r["win_rate"] for r in rels], [1.0, 0.0, 0.0, 1.0])
        self.assertIsNone(rels[0]["delta_vs_previous"])
        self.assertIsNone(rels[1]["delta_vs_previous"])
        self.assertIsNone(rels[2]["delta_vs_previous"])
        self.assertEqual(rels[3]["delta_vs_previous"]["previous_submission_id"], 4200)
        self.assertEqual(rels[3]["delta_vs_previous"]["score"], 4.0)
        self.assertEqual(rels[3]["delta_vs_previous"]["win_rate"], 1.0)

        # Filtered views return only matching slices.
        gold_only = self.store.attribution_report("code_royale", rules="Gold:r2")
        self.assertEqual([(r["submission_id"], r["rules"]) for r in gold_only["releases"]], [(4200, "Gold:r2"), (4201, "Gold:r2")])
        env_only = self.store.attribution_report("code_royale", env_fingerprint="Gold:r2")
        self.assertEqual(env_only, gold_only)
        legend_only = self.store.attribution_report("code_royale", league="Legend")
        self.assertEqual([(r["submission_id"], r["league"]) for r in legend_only["releases"]], [(4200, "Legend")])

    def test_live_ingest_promotion_auto_skips_prior_context_and_supports_intervals(self):
        from factory.runner import digest

        bronze_rules = "Bronze:" + digest(b"bronze")
        silver_rules = "Silver:" + digest(b"silver")
        calls = []

        def bronze_api(path):
            calls.append(("bronze", path))
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "bronze", "limits": {"requests": {"remaining": 30}}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 5000, "league": "Bronze", "in_progress": False, "percentage": 100, "limits": {"requests": {"remaining": 29}}}
            if path == "/puzzles/code-royale/battles?limit=100":
                return {
                    "submission_id": 5000,
                    "battles": [
                        {"game_id": 11, "done": True, "ended_at": "2026-12-10T10:00:00Z", "players": [{"me": True}, {"me": False}]},
                    ],
                    "limits": {"requests": {"remaining": 28}},
                }
            if path == "/games/11?format=json":
                out = _cr_log(11, 0, [10, 0], [("BUILD 1 TOWER", "TRAIN")])
                out["limits"] = {"requests": {"remaining": 27}}
                return out
            raise AssertionError(path)

        res1 = self.store.ingest_live(
            cr_adapter,
            "code_royale",
            request_fn=bronze_api,
            interval_end_utc="2026-12-10T12:00:00Z",
        )
        self.assertEqual(res1["inserted"], 1)
        self.assertEqual(res1["rules"], bronze_rules)

        def silver_api(path):
            calls.append(("silver", path))
            if path == "/puzzles/code-royale":
                return {"league": "Silver", "statement": "silver", "limits": {"requests": {"remaining": 30}}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 5000, "league": "Silver", "in_progress": True, "percentage": 20, "limits": {"requests": {"remaining": 29}}}
            if path == "/puzzles/code-royale/battles?limit=100":
                return {
                    "submission_id": 5000,
                    "battles": [
                        {"game_id": 11, "done": True, "ended_at": "2026-12-10T10:00:00Z", "players": [{"me": True}, {"me": False}]},
                        {"game_id": 12, "done": True, "ended_at": "2026-12-10T12:00:00Z", "players": [{"me": True}, {"me": False}]},
                        {"game_id": 13, "done": True, "ended_at": "2026-12-10T14:00:00Z", "players": [{"me": True}, {"me": False}]},
                    ],
                    "limits": {"requests": {"remaining": 28}},
                }
            if path == "/games/12?format=json":
                out = _cr_log(12, 0, [0, 10], [("BUILD 1 TOWER", "TRAIN")])
                out["limits"] = {"requests": {"remaining": 27}}
                return out
            raise AssertionError(path)

        # Half-open [start, end) includes 12:00:00Z and excludes 14:00:00Z; game 11 is skipped and stays in Bronze.
        res2 = self.store.ingest_live(
            cr_adapter,
            "code_royale",
            request_fn=silver_api,
            interval_start_utc="2026-12-10T12:00:00Z",
            interval_end_utc="2026-12-10T14:00:00Z",
        )
        self.assertEqual(res2["inserted"], 1)
        self.assertEqual(res2["rules"], silver_rules)
        self.assertNotIn(("silver", "/games/11?format=json"), calls)
        self.assertNotIn(("silver", "/games/13?format=json"), calls)

        rels = self.store.attribution_report("code_royale")["releases"]
        self.assertEqual([(r["rules"], r["battles"], r["wins"]) for r in rels], [(bronze_rules, 1, 1), (silver_rules, 1, 0)])
        self.assertEqual(rels[0]["interval_end_utc"], "2026-12-10T12:00:00Z")
        self.assertEqual(rels[1]["interval_start_utc"], "2026-12-10T12:00:00Z")
        self.assertEqual(rels[1]["interval_end_utc"], "2026-12-10T14:00:00Z")
        self.assertEqual(self.store.existing_game_ids("code_royale", 5000), {11, 12})
        self.assertEqual(self.store.existing_game_ids("code_royale", 5000, rules=bronze_rules), {11})
        self.assertEqual(self.store.existing_game_ids("code_royale", 5000, env_fingerprint=silver_rules), {12})

        # Invalid interval ordering or naive timestamps fail closed.
        with self.assertRaisesRegex(ValueError, "timezone"):
            self.store.upsert_release("code_royale", 5001, rules=bronze_rules, interval_start_utc="2026-12-10T12:00:00")
        with self.assertRaisesRegex(ValueError, "must be before"):
            self.store.upsert_release(
                "code_royale",
                5001,
                rules=bronze_rules,
                interval_start_utc="2026-12-10T12:00:00Z",
                interval_end_utc="2026-12-10T12:00:00Z",
            )

    def test_legacy_v1_schema_migrates_in_place_without_data_loss(self):
        import sqlite3
        from contextlib import closing

        legacy_path = self.root / "legacy_v1.sqlite3"
        with closing(sqlite3.connect(legacy_path)) as db, db:
            db.execute(
                """CREATE TABLE releases(
                product TEXT NOT NULL, submission_id INTEGER NOT NULL, ticket_id TEXT,
                source_sha256 TEXT, rules TEXT, league TEXT, league_rank INTEGER,
                league_total INTEGER, rank INTEGER, total INTEGER, score REAL,
                boss_score REAL, in_progress INTEGER, percentage INTEGER,
                recorded_at REAL NOT NULL, PRIMARY KEY(product, submission_id))"""
            )
            db.execute(
                """CREATE TABLE battles(
                product TEXT NOT NULL, submission_id INTEGER NOT NULL, game_id INTEGER NOT NULL,
                rules TEXT, league TEXT, result TEXT NOT NULL, seat INTEGER NOT NULL,
                own_score REAL NOT NULL, enemy_score REAL NOT NULL, turns INTEGER NOT NULL,
                opponent_id INTEGER, ended_utc TEXT, metrics TEXT NOT NULL,
                source TEXT NOT NULL, ingested_at REAL NOT NULL,
                PRIMARY KEY(product, submission_id, game_id))"""
            )
            db.execute(
                "INSERT INTO releases VALUES('code_royale', 600, 'CR-9', ?, 'Bronze:r1', 'Bronze', 10, 100, 100, 1000, 22.5, 25.0, 0, 100, 1.0)",
                ("e" * 64,),
            )
            db.execute(
                "INSERT INTO releases VALUES('code_royale', 601, NULL, NULL, NULL, 'Bronze', NULL, NULL, NULL, NULL, NULL, NULL, 1, 10, 2.0)"
            )
            db.execute(
                "INSERT INTO battles VALUES('code_royale', 600, 1, 'Bronze:r1', 'Bronze', 'win', 0, 20, 0, 50, NULL, '2026-12-01T00:00:00Z', '{}', 'live', 1.0)"
            )
            db.execute(
                "INSERT INTO battles VALUES('code_royale', 601, 2, NULL, 'Bronze', 'loss', 1, 0, 20, 40, NULL, NULL, '{}', 'live', 2.0)"
            )

        migrated = observe.TelemetryStore(legacy_path)
        rep = migrated.attribution_report("code_royale")
        self.assertEqual(
            [(r["submission_id"], r["rules"], r["battles"], r["wins"]) for r in rep["releases"]],
            [(600, "Bronze:r1", 1, 1), (601, None, 1, 0)],
        )
        # Migrated release 600 can now record a second context cleanly.
        migrated.upsert_release(
            "code_royale", 600, source_sha256="e" * 64, rules="Silver:r2", league="Silver", score=18.0
        )
        migrated.ingest_logs(
            cr_adapter,
            "code_royale",
            600,
            [_cr_log(3, 0, [0, 10], [("BUILD 1 TOWER", "TRAIN")])],
            rules="Silver:r2",
            league="Silver",
        )
        after = migrated.attribution_report("code_royale")
        self.assertEqual(
            [(r["submission_id"], r["rules"], r["battles"]) for r in after["releases"]],
            [(600, "Bronze:r1", 1), (600, "Silver:r2", 1), (601, None, 1)],
        )
        # Re-opening is idempotent.
        observe.TelemetryStore(legacy_path)

    def test_export_attribution_shrink_guards_multi_context(self):
        out_path = self.root / "multi_attr.json"
        self.store.upsert_release(
            "code_royale",
            7000,
            source_sha256="f" * 64,
            rules="Gold:r1",
            league="Gold",
            score=25.0,
            in_progress=False,
            percentage=100,
            interval_start_utc="2026-12-20T00:00:00Z",
        )
        self.store.upsert_release(
            "code_royale",
            7000,
            source_sha256="f" * 64,
            rules="Legend:r2",
            league="Legend",
            score=20.0,
            in_progress=True,
            percentage=50,
            interval_start_utc="2026-12-21T00:00:00Z",
        )
        self.store.ingest_logs(
            cr_adapter,
            "code_royale",
            7000,
            [_cr_log(1, 0, [20, 0], [("BUILD 1 TOWER", "TRAIN")])],
            rules="Gold:r1",
            league="Gold",
        )
        self.store.ingest_logs(
            cr_adapter,
            "code_royale",
            7000,
            [_cr_log(2, 0, [0, 20], [("BUILD 1 TOWER", "TRAIN")])],
            rules="Legend:r2",
            league="Legend",
        )
        self.store.export_attribution("code_royale", out_path=out_path)
        baseline = json.loads(out_path.read_text())

        # Dropping one slice is rejected.
        dropped = json.loads(json.dumps(baseline))
        dropped["releases"] = [dropped["releases"][0]]
        with patch.object(self.store, "attribution_report", return_value=dropped):
            with self.assertRaisesRegex(ValueError, "shrink attribution snapshot"):
                self.store.export_attribution("code_royale", out_path=out_path)

        # Shrinking battles on one slice is rejected.
        shrunk_b = json.loads(json.dumps(baseline))
        shrunk_b["releases"][1]["battles"] = 0
        with patch.object(self.store, "attribution_report", return_value=shrunk_b):
            with self.assertRaisesRegex(ValueError, "shrink battle count"):
                self.store.export_attribution("code_royale", out_path=out_path)

        # Clearing interval_start_utc or regressing settled status is rejected.
        cleared_iv = json.loads(json.dumps(baseline))
        del cleared_iv["releases"][0]["interval_start_utc"]
        with patch.object(self.store, "attribution_report", return_value=cleared_iv):
            with self.assertRaisesRegex(ValueError, "Refusing to clear interval_start_utc"):
                self.store.export_attribution("code_royale", out_path=out_path)

        regressed = json.loads(json.dumps(baseline))
        regressed["releases"][0]["in_progress"] = True
        with patch.object(self.store, "attribution_report", return_value=regressed):
            with self.assertRaisesRegex(ValueError, "regress settled status"):
                self.store.export_attribution("code_royale", out_path=out_path)

        # Adding a new context slice succeeds.
        self.store.upsert_release(
            "code_royale",
            7000,
            source_sha256="f" * 64,
            rules="Grand:r3",
            league="Grand",
            score=15.0,
            interval_start_utc="2026-12-22T00:00:00Z",
        )
        res = self.store.export_attribution("code_royale", out_path=out_path)
        self.assertEqual(res["releases"], 3)

    def test_multiplayer_ingest_outcomes_turn_count_and_seat_buckets(self):
        mp_adapter = SimpleNamespace(
            ID="game-of-drones",
            analyze_battle=lambda log, seat: {"turns": sum(1 for f in log["frames"] if f.get("agent") == seat)},
        )

        def make_mp_log(gid, seat, scores, frame_agents):
            agents = [
                {"index": i, "me": i == seat, "agent_id": -1 if i == seat else 100 + i, "nickname": f"Rival{i}"}
                for i in range(len(scores))
            ]
            return {
                "game_id": gid,
                "agents": agents,
                "scores": scores,
                "frames": [{"frame": idx, **({"agent": a} if a is not None else {})} for idx, a in enumerate(frame_agents)],
            }

        logs = [
            # 3p win with opponent elimination (seat 2 plays 10 turns, own seat 1 plays 20 turns)
            make_mp_log(701, 1, [100, 300, 50], [None] + [0, 1, 2] * 10 + [0, 1] * 10),
            # 4p tie for first -> draw
            make_mp_log(702, 3, [250, 100, 250, 250], [None, 0, 1, 2, 3]),
            # 4p tie below first -> loss
            make_mp_log(703, 2, [400, 100, 100, 50], [None, 0, 1, 2, 3]),
        ]
        self.store.upsert_release("game_of_drones", 900, rules="Gold:mp1", league="Gold", score=26.0, league_rank=71)
        out = self.store.ingest_logs(mp_adapter, "game_of_drones", 900, logs, rules="Gold:mp1", league="Gold")
        self.assertEqual((out["inserted"], out["skipped"], out["total"]), (3, 0, 3))

        with closing(sqlite3.connect(self.store.path)) as db:
            db.row_factory = sqlite3.Row
            rows = {r["game_id"]: dict(r) for r in db.execute("SELECT * FROM battles WHERE product='game_of_drones'")}
        self.assertEqual(rows[701]["result"], "win")
        self.assertEqual(rows[701]["enemy_score"], 100.0)
        self.assertEqual(rows[701]["turns"], 20)
        self.assertIsNone(rows[701]["opponent_id"])
        self.assertEqual(rows[702]["result"], "draw")
        self.assertEqual(rows[703]["result"], "loss")
        self.assertEqual(rows[703]["enemy_score"], 400.0)

        rep = self.store.attribution_report("game_of_drones")
        entry = rep["releases"][0]
        self.assertEqual((entry["wins"], entry["draws"], entry["losses"]), (1, 1, 1))
        self.assertEqual(set(entry["by_seat"].keys()), {"0", "1", "2", "3"})
        self.assertEqual(entry["by_seat"]["1"]["wins"], 1)
        self.assertEqual(entry["by_seat"]["2"]["losses"], 1)
        self.assertEqual(entry["by_seat"]["3"]["draws"], 1)
        self.assertNotIn("Rival", json.dumps(rep))

        # Reject duplicate indices, multiple own agents, and mismatched score lengths.
        bad_logs = [
            {
                "game_id": 704,
                "agents": [{"index": 0, "me": True}, {"index": 0, "me": False}],
                "scores": [1, 2],
                "frames": [],
            },
            {
                "game_id": 705,
                "agents": [{"index": 0, "me": True}, {"index": 1, "me": True}],
                "scores": [1, 2],
                "frames": [],
            },
            {
                "game_id": 706,
                "agents": [{"index": 0, "me": True}, {"index": 1, "me": False}, {"index": 2, "me": False}],
                "scores": [1, 2],
                "frames": [],
            },
        ]
        for bad in bad_logs:
            with self.assertRaises(ValueError):
                self.store.ingest_logs(mp_adapter, "game_of_drones", 900, [bad], rules="Gold:mp1", league="Gold")

    def test_sync_submission_guards_cursor_cycle_cache_id_and_jobs_db_cli(self):
        from factory.runner import digest

        env_fp = "Gold:" + digest(b"rules")
        archive = self.root / "sub_999"
        archive.mkdir()
        (archive / "5001.json").write_text(json.dumps({"game_id": 9999, "agents": [], "scores": [], "frames": []}))

        class FakeConn:
            def __init__(self, cycle=False, bad_page_sid=False, bad_fetch_gid=False):
                self.cycle = cycle
                self.bad_page_sid = bad_page_sid
                self.bad_fetch_gid = bad_fetch_gid
                self.calls = 0

            def list_releases(self, _pid):
                return [{"submission_id": 999, "submitted_at": "2026-12-31T00:00:00Z"}]

            def readback_artifact(self, _pid, _sid):
                return {"sha256": "a" * 64}

            def get_progress(self, _pid):
                return {"tier": "Gold", "release_id": 999, "raw": {"league_history": []}}

            def get_env(self, _pid):
                return {"tier": "Gold", "env_fingerprint": env_fp, "statement": "rules"}

            def list_outcomes(self, _pid, cursor=None, submission_id=None, limit=100):
                self.calls += 1
                if self.bad_page_sid:
                    return {"submission_id": 888, "battles": [], "next_before": None}
                if self.cycle:
                    return {"submission_id": 999, "battles": [{"game_id": 5001, "done": True, "ended_at": "2026-12-31T01:00:00Z"}], "next_before": 42}
                return {"submission_id": 999, "battles": [{"game_id": 5001, "done": True, "ended_at": "2026-12-31T01:00:00Z"}]}

            def fetch_outcome(self, gid):
                return {"game_id": 1111 if self.bad_fetch_gid else gid, "agents": [{"index": 0, "me": True}, {"index": 1, "me": False}], "scores": [1, 0], "frames": []}

        prod = SimpleNamespace(ID="code-royale", RUNS=self.root / "runs", analyze_battle=lambda log, seat: {})
        with self.assertRaisesRegex(ValueError, "Cached replay game_id mismatch"):
            self.store.sync_submission(prod, "code_royale", 999, archive_dir=archive, connector=FakeConn())
        with self.assertRaisesRegex(ValueError, "pagination cursor cycle"):
            self.store.sync_submission(prod, "code_royale", 999, archive_dir=self.root / "cyc", connector=FakeConn(cycle=True))
        with self.assertRaisesRegex(ValueError, "submission mismatch"):
            self.store.sync_submission(prod, "code_royale", 999, archive_dir=self.root / "sid", connector=FakeConn(bad_page_sid=True))
        bad_dir = self.root / "bad_fetch"
        with self.assertRaisesRegex(ValueError, "Fetched replay game_id mismatch"):
            self.store.sync_submission(prod, "code_royale", 999, archive_dir=bad_dir, connector=FakeConn(bad_fetch_gid=True))
        self.assertFalse((bad_dir / "5001.json").exists())

        # Unmatched battle count is reported explicitly when ended_at is absent.
        class UnmatchedConn(FakeConn):
            def list_outcomes(self, _pid, cursor=None, submission_id=None, limit=100):
                return {"submission_id": 999, "battles": [{"game_id": 5002, "done": True}]}

        ok_res = self.store.sync_submission(prod, "code_royale", 999, archive_dir=self.root / "ok", connector=UnmatchedConn())
        self.assertEqual((ok_res["completed_battles"], ok_res["matched_battles"], ok_res["unmatched_battles"]), (1, 0, 1))

        # CLI accepts --jobs-db and forwards it to sync_submission.
        import subprocess, sys
        help_out = subprocess.run(
            [sys.executable, "-B", "-m", "factory.observe", "sync-submission", "--help"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertIn("--jobs-db", help_out)


if __name__ == "__main__":
    unittest.main()
