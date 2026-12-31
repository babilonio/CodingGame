"""Offline tests for factory.publish export, redaction, arena guards and hygiene."""

import json
from pathlib import Path
import tempfile
import unittest
from factory.tests import support
from unittest.mock import patch

from factory import publish, tickets


class PublishTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_export_tickets_roundtrips_and_verifies_restore(self):
        prod_dir = self.root / "products" / "code_royale"
        prod_dir.mkdir(parents=True)
        spec = [
            {
                "id": "CR-001",
                "title": "Test ticket",
                "priority": 1,
                "criteria": "Pass checks",
                "evidence": "Replay 1",
                "replays": [1],
            }
        ]
        (prod_dir / "tickets.json").write_text(json.dumps(spec))
        db_path = self.root / "tickets.sqlite3"
        q = tickets.Queue(db_path, products=())
        q.products = frozenset({"code_royale"})
        with q.transaction() as db:
            q._create(db, "code_royale", tickets.validate(spec[0]), "factory", seed=True)
        q.update("code_royale", "CR-001", "start", "alice", "Working", 1)
        out_path = prod_dir / "history" / "tickets.json"
        res = publish.export_tickets("code_royale", db_path=db_path, out_path=out_path, repo_root=self.root)
        self.assertTrue(res["restored"])
        self.assertEqual(res["tickets"], 1)
        self.assertEqual(res["events"], 2)
        exported = json.loads(out_path.read_text())
        self.assertEqual([e["seq"] for e in exported["CR-001"]], sorted(e["seq"] for e in exported["CR-001"]))

    def test_sanitize_paired_writes_relative_plan_and_redacted_paired(self):
        prod_mod = type("Prod", (), {"RUNS": self.root / "runs" / "demo"})
        plan = {
            "rules": "Bronze:abc",
            "baseline_sha256": "a" * 64,
            "candidate_sha256": "b" * 64,
            "min_pairs": 1,
            "min_gain": 0.25,
            "pairs": [
                {
                    "game_id": 100,
                    "options": "seed=1",
                    "seat": 0,
                    "opponent": 42,
                    "scores": [0.0, 10.0],
                    "baseline": "/private/abs/base.json",
                    "candidate": "/private/abs/cand.json",
                }
            ],
        }
        report = {
            "verdict": "PASS",
            "reasons": [],
            "complete": 1,
            "improved": 1,
            "unchanged": 0,
            "worsened": 0,
            "mean_gain": 1.0,
            "policy": {
                "rules": "Bronze:abc",
                "baseline_sha256": "a" * 64,
                "candidate_sha256": "b" * 64,
                "min_pairs": 1,
                "min_gain": 0.25,
            },
            "pairs": [
                {
                    "game_id": 100,
                    "options": "seed=1",
                    "seat": 0,
                    "opponent": 42,
                    "baseline": {
                        "game_id": 200,
                        "result": "lost",
                        "scores": [0.0, 10.0],
                        "turns": 50,
                        "report_sha256": "c" * 64,
                        "extra_private": "drop me",
                    },
                    "candidate": {
                        "game_id": 201,
                        "result": "won",
                        "scores": [20.0, 0.0],
                        "turns": 80,
                        "report_sha256": "d" * 64,
                        "metrics": {"moves": 5},
                    },
                    "gain": 1,
                }
            ],
        }
        plan_in = self.root / "in.plan.json"
        rep_in = self.root / "in.paired.json"
        plan_in.write_text(json.dumps(plan))
        rep_in.write_text(json.dumps(report))
        out_paired = self.root / "products" / "demo" / "experiments" / "D-001.paired.json"
        out_plan = self.root / "products" / "demo" / "experiments" / "D-001.plan.json"
        res = publish.sanitize_paired(
            prod_mod, plan_in, rep_in, ticket_id="D-001", out_paired=out_paired, out_plan=out_plan, repo_root=self.root
        )
        self.assertEqual(res["verdict"], "PASS")
        clean_paired = json.loads(out_paired.read_text())
        clean_plan = json.loads(out_plan.read_text())
        self.assertNotIn("extra_private", clean_paired["pairs"][0]["baseline"])
        self.assertEqual(clean_plan["pairs"][0]["baseline"], "runs/demo/D-001/100-baseline.json")
        self.assertEqual(clean_plan["pairs"][0]["candidate"], "runs/demo/D-001/100-candidate.json")
        self.assertEqual(clean_plan["pairs"][0]["order"], ["baseline", "candidate"])

    def test_snapshot_arena_anonymizes_and_guards_overwrites(self):
        out_path = self.root / "products" / "code_royale" / "history" / "arena.json"

        def make_reader(sid, in_progress):
            def reader(product, path):
                if path == "/progress":
                    return {
                        "submission_id": sid,
                        "league": "Bronze",
                        "league_rank": 10,
                        "league_total": 100,
                        "percentage": 50 if in_progress else 100,
                        "in_progress": in_progress,
                        "rank": 10,
                        "total": 200,
                        "score": 25.0,
                        "language": "C++",
                        "league_boss": {"score": 27.0},
                        "limits": {"requests": {"remaining": 20}},
                    }
                return {
                    "submission_id": sid,
                    "battles": [
                        {
                            "game_id": 55,
                            "done": True,
                            "my_position": 0,
                            "players": [
                                {"me": True, "position": 0},
                                {"nickname": "SecretPlayerName", "position": 1},
                            ],
                        }
                    ],
                }

            return reader

        res = publish.snapshot_arena(
            "code_royale", out_path=out_path, fetch=make_reader(200, False), repo_root=self.root
        )
        self.assertEqual(res["submission_id"], 200)
        text = out_path.read_text()
        self.assertNotIn("SecretPlayerName", text)
        self.assertEqual(json.loads(text)["games"][0]["opponent"], "Opponent")

        with self.assertRaisesRegex(publish.HygieneError, "older"):
            publish.snapshot_arena(
                "code_royale", out_path=out_path, fetch=make_reader(199, False), repo_root=self.root
            )
        with self.assertRaisesRegex(publish.HygieneError, "in-progress"):
            publish.snapshot_arena(
                "code_royale", out_path=out_path, fetch=make_reader(201, True), repo_root=self.root
            )
        res2 = publish.snapshot_arena(
            "code_royale",
            out_path=out_path,
            fetch=make_reader(201, True),
            allow_in_progress=True,
            repo_root=self.root,
        )
        self.assertEqual(res2["submission_id"], 201)

    def test_check_hygiene_rejects_paths_secrets_raw_logs_and_names(self):
        with patch.object(publish, "_load_live_secrets", return_value=["supersecret123"]):
            ok = self.root / "docs.md"
            ok.write_text("Clean note.\n")
            self.assertEqual(publish.check_hygiene([ok], repo_root=self.root)["issues"], [])

            bad_home = self.root / "home.txt"
            bad_home.write_text("path=" + "/" + "home/alice/file\n")
            with self.assertRaisesRegex(publish.HygieneError, "user-home"):
                publish.check_hygiene([bad_home], repo_root=self.root)

            bad_bearer = self.root / "bearer.txt"
            bad_bearer.write_text("Authorization: " + "Bea" + "rer abcdef123456\n")
            with self.assertRaisesRegex(publish.HygieneError, "auth-header token"):
                publish.check_hygiene([bad_bearer], repo_root=self.root)

            bad_secret = self.root / "secret.txt"
            bad_secret.write_text("oops supersecret123 leaked\n")
            with self.assertRaisesRegex(publish.HygieneError, "live credential"):
                publish.check_hygiene([bad_secret], repo_root=self.root)

            hist = self.root / "products" / "demo" / "history" / "bad.json"
            hist.parent.mkdir(parents=True)
            hist.write_text('{"' + 'frames": []}')
            with self.assertRaisesRegex(publish.HygieneError, "raw replay"):
                publish.check_hygiene([hist], repo_root=self.root)

            named = self.root / "names.json"
            named.write_text('{"opponent": "RivalNick"}')
            with self.assertRaisesRegex(publish.HygieneError, "opponent name"):
                publish.check_hygiene([named], repo_root=self.root, forbidden_names=("RivalNick",))

            with self.assertRaisesRegex(publish.HygieneError, "generated directory"):
                publish.check_hygiene(["runs/demo/report.json"], repo_root=self.root)
            with self.assertRaisesRegex(publish.HygieneError, "SQLite"):
                publish.check_hygiene(["foo/bar.sqlite3"], repo_root=self.root)
            with self.assertRaisesRegex(publish.HygieneError, "SQLite"):
                publish.check_hygiene(["foo/tickets.sqlite3-journal"], repo_root=self.root)

    def test_sanitize_paired_rejects_mismatch_nickname_and_bad_metrics(self):
        prod_mod = type("Prod", (), {"RUNS": self.root / "runs" / "demo"})
        plan = {
            "rules": "Bronze:abc",
            "baseline_sha256": "a" * 64,
            "candidate_sha256": "b" * 64,
            "min_pairs": 1,
            "min_gain": 0.25,
            "pairs": [
                {"game_id": 1, "options": "seed=1", "seat": 0, "opponent": 42, "scores": [0.0, 10.0]}
            ],
        }
        good_report = {
            "verdict": "PASS",
            "reasons": [],
            "complete": 1,
            "improved": 1,
            "unchanged": 0,
            "worsened": 0,
            "mean_gain": 1.0,
            "policy": {
                "rules": "Bronze:abc",
                "baseline_sha256": "a" * 64,
                "candidate_sha256": "b" * 64,
                "min_pairs": 1,
                "min_gain": 0.25,
            },
            "pairs": [
                {
                    "game_id": 1,
                    "options": "seed=1",
                    "seat": 0,
                    "opponent": 42,
                    "baseline": {"game_id": 10, "result": "lost", "scores": [0, 5], "turns": 20, "report_sha256": "c" * 64},
                    "candidate": {"game_id": 11, "result": "won", "scores": [5, 0], "turns": 20, "report_sha256": "d" * 64, "metrics": {"moves": 3}},
                    "gain": 1,
                }
            ],
        }
        plan_in = self.root / "p.json"
        rep_in = self.root / "r.json"
        out_p = self.root / "products" / "demo" / "experiments" / "D-1.paired.json"
        out_m = self.root / "products" / "demo" / "experiments" / "D-1.plan.json"
        plan_in.write_text(json.dumps(plan))

        wrong_game = json.loads(json.dumps(good_report))
        wrong_game["pairs"][0]["game_id"] = 2
        rep_in.write_text(json.dumps(wrong_game))
        with self.assertRaisesRegex(publish.HygieneError, "mismatch on 'game_id'"):
            publish.sanitize_paired(prod_mod, plan_in, rep_in, ticket_id="D-1", out_paired=out_p, out_plan=out_m, repo_root=self.root)

        wrong_policy = json.loads(json.dumps(good_report))
        wrong_policy["policy"]["rules"] = "Silver:xyz"
        rep_in.write_text(json.dumps(wrong_policy))
        with self.assertRaisesRegex(publish.HygieneError, "policy mismatch"):
            publish.sanitize_paired(prod_mod, plan_in, rep_in, ticket_id="D-1", out_paired=out_p, out_plan=out_m, repo_root=self.root)

        nick_plan = json.loads(json.dumps(plan))
        nick_plan["pairs"][0]["opponent"] = "PlayerNick"
        nick_report = json.loads(json.dumps(good_report))
        nick_report["pairs"][0]["opponent"] = "PlayerNick"
        plan_in.write_text(json.dumps(nick_plan))
        rep_in.write_text(json.dumps(nick_report))
        with self.assertRaisesRegex(publish.HygieneError, "numeric agent ID"):
            publish.sanitize_paired(prod_mod, plan_in, rep_in, ticket_id="D-1", out_paired=out_p, out_plan=out_m, repo_root=self.root)

        plan_in.write_text(json.dumps(plan))
        bad_metrics = json.loads(json.dumps(good_report))
        bad_metrics["pairs"][0]["candidate"]["metrics"] = {"nested": {"bad": 1}}
        rep_in.write_text(json.dumps(bad_metrics))
        with self.assertRaisesRegex(publish.HygieneError, "scalar"):
            publish.sanitize_paired(prod_mod, plan_in, rep_in, ticket_id="D-1", out_paired=out_p, out_plan=out_m, repo_root=self.root)

    def test_staged_hygiene_catches_arena_nick_serialized_logs_win_path_and_journal(self):
        import subprocess

        repo = self.root / "gitrepo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)

        def stage_and_expect(rel, content, pattern):
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            subprocess.run(["git", "add", "-f", rel], cwd=repo, check=True)
            try:
                with self.assertRaisesRegex(publish.HygieneError, pattern):
                    publish.check_hygiene(staged=True, repo_root=repo)
            finally:
                subprocess.run(["git", "reset", "-q", "HEAD", "--", rel], cwd=repo, check=True)

        stage_and_expect(
            "products/code_royale/history/arena.json",
            json.dumps({"games": [{"id": 1, "opponent": "RealNick"}]}),
            "non-anonymized opponent",
        )
        stage_and_expect(
            "products/code_royale/history/tickets.json",
            json.dumps({"CR-1": [{"note": 'leaked {"' + 'frames": []}'}]}),
            "serialized replay field|raw replay field",
        )
        win_path = "C:" + "\\\\" + "Users" + "\\\\" + "alice" + "\\\\" + "secret.txt"
        stage_and_expect(
            "products/code_royale/history/tickets.json",
            '{"note": "' + win_path + '"}',
            "user-home path",
        )
        stage_and_expect("tickets.sqlite3-journal", "db", "SQLite")

    def test_catalog_drift_precedes_any_artifact_write(self):
        store = support.isolated_store(self.root)
        store.queue.create("code_royale", dict(id="CR-99", title="t", criteria="c", evidence="e"), "impl")
        jid = store.start("CR-99", "impl", base_sha="a" * 40)["job_id"]
        with patch.object(publish, "_atomic_write_json") as write:
            for operation in (publish.publish_job, publish.publish_paired_summary):
                with self.assertRaisesRegex(publish.HygieneError, "Missing ticket seed"):
                    operation(jid, db_path=store.path, repo_root=self.root)
            write.assert_not_called()

    def test_publish_job_rejects_tampered_manifest_digest(self):
        from factory import job

        db_path = self.root / "jobs.sqlite3"
        jstore = support.isolated_store(self.root, db_path=db_path)
        jstore.queue.create(
            "code_royale",
            {"id": "CR-9", "priority": 1, "title": "t", "evidence": "e", "criteria": "c"},
            "factory", sync_catalog=True,
        )
        jid = jstore.start("CR-9", "impl", base_sha="a" * 40)["job_id"]
        manifest = self.root / "m.json"
        rep = self.root / "r.json"
        manifest.write_text(json.dumps({"rules": "Bronze:r", "pairs": []}))
        rep.write_text(json.dumps({"manifest_sha256": "0" * 64}))
        with jstore.transaction() as db:
            row = jstore._get(db, jid)
            row["artifacts"]["candidate_source_sha256"] = "b" * 64
            row["artifacts"]["paired_evaluation"] = {
                "manifest": str(manifest),
                "report": str(rep),
                "manifest_sha256": "f" * 64,
                "candidate_sha256": "b" * 64,
            }
            jstore._save(db, row)
        with self.assertRaisesRegex(publish.HygieneError, "digest does not match"):
            publish.publish_job(jid, db_path=db_path, repo_root=self.root)

    def test_publish_job_rejects_tampered_fail_to_pass_report(self):
        from factory import job
        from factory.runner import digest

        db_path = self.root / "jobs2.sqlite3"
        jstore = support.isolated_store(self.root, db_path=db_path)
        jstore.queue.create(
            "code_royale",
            {"id": "CR-10", "priority": 1, "title": "t", "evidence": "e", "criteria": "c"},
            "factory", sync_catalog=True,
        )
        jid = jstore.start("CR-10", "impl", base_sha="a" * 40)["job_id"]
        manifest = self.root / "m2.json"
        rep = self.root / "r2.json"
        manifest_raw = json.dumps({"rules": "Bronze:r", "pairs": []})
        manifest.write_text(manifest_raw)
        orig_rep = json.dumps({"manifest_sha256": digest(manifest_raw.encode()), "verdict": "FAIL"})
        tampered_rep = json.dumps({"manifest_sha256": digest(manifest_raw.encode()), "verdict": "PASS"})
        rep.write_text(tampered_rep)
        with jstore.transaction() as db:
            row = jstore._get(db, jid)
            row["artifacts"]["candidate_source_sha256"] = "b" * 64
            row["artifacts"]["paired_evaluation"] = {
                "manifest": str(manifest),
                "report": str(rep),
                "manifest_sha256": digest(manifest_raw.encode()),
                "report_sha256": digest(orig_rep.encode()),
                "verdict": "FAIL",
                "candidate_sha256": "b" * 64,
            }
            jstore._save(db, row)
        with self.assertRaisesRegex(publish.HygieneError, "report digest does not match"):
            publish.publish_job(jid, db_path=db_path, repo_root=self.root)

    def test_hygiene_detects_sqlite_magic_and_duplicate_json_keys(self):
        import sqlite3
        import subprocess

        fake_db = self.root / "telemetry.db"
        with sqlite3.connect(fake_db) as conn:
            conn.execute("CREATE TABLE t(x INT)")
        with self.assertRaisesRegex(publish.HygieneError, "SQLite"):
            publish.check_hygiene([fake_db], repo_root=self.root)

        repo = self.root / "duprepo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        arena = repo / "products" / "code_royale" / "history" / "arena.json"
        arena.parent.mkdir(parents=True)
        arena.write_text('{"games": [{"id": 1, "opponent": "RealNick", "opponent": "Opponent"}]}')
        subprocess.run(["git", "add", "-f", "products/code_royale/history/arena.json"], cwd=repo, check=True)
        with self.assertRaisesRegex(publish.HygieneError, "duplicate JSON key"):
            publish.check_hygiene(staged=True, repo_root=repo)

    def test_snapshot_arena_concurrent_overwrite_preserves_newer_submission(self):
        import threading

        out_path = self.root / "products" / "code_royale" / "history" / "arena.json"
        entered_two = threading.Event()
        three_done = threading.Event()

        def make_reader(sid):
            def reader(product, path):
                if path == "/progress":
                    return {
                        "submission_id": sid,
                        "league": "Bronze",
                        "league_rank": sid,
                        "league_total": 100,
                        "percentage": 100,
                        "in_progress": False,
                        "rank": sid,
                        "total": 200,
                        "score": float(sid),
                        "language": "C++",
                        "league_boss": {"score": 27.0},
                        "limits": {"requests": {"remaining": 20}},
                    }
                return {"submission_id": sid, "battles": []}

            return reader

        orig_snap = publish.portal_server.arena_snapshot

        def slow_snap(product, reader=None):
            res = orig_snap(product, reader=reader)
            if res["submission_id"] == 2:
                entered_two.set()
                three_done.wait(timeout=2)
            return res

        errors = []
        with patch.object(publish.portal_server, "arena_snapshot", side_effect=slow_snap):
            def run_two():
                try:
                    publish.snapshot_arena("code_royale", out_path=out_path, fetch=make_reader(2), repo_root=self.root)
                except publish.HygieneError as exc:
                    errors.append(str(exc))

            def run_three():
                entered_two.wait(timeout=2)
                publish.snapshot_arena("code_royale", out_path=out_path, fetch=make_reader(3), repo_root=self.root)
                three_done.set()

            t1 = threading.Thread(target=run_two)
            t2 = threading.Thread(target=run_three)
            t1.start()
            t2.start()
            t1.join()
            t2.join()
        self.assertEqual(json.loads(out_path.read_text())["submission_id"], 3)
        self.assertTrue(any("older 2" in e for e in errors))
        self.assertEqual(sorted(p.name for p in out_path.parent.iterdir()), ["arena.json"])

        # Separate processes with distinct TMPDIR values share the same destination lock.
        import os
        import subprocess
        import sys
        from factory import runner

        tmp_a = self.root / "tmp_a"
        tmp_b = self.root / "tmp_b"
        tmp_a.mkdir()
        tmp_b.mkdir()
        target = self.root / "shared_lock_target.json"
        probe_code = (
            "import fcntl, sys; "
            "from factory import runner; "
            "lp = runner._lock_path(sys.argv[1]); "
            "f = lp.open('a+b'); "
            "fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)"
        )
        env_a = dict(os.environ, TMPDIR=str(tmp_a))
        env_b = dict(os.environ, TMPDIR=str(tmp_b))
        old_tmpdir = os.environ.get("TMPDIR")
        try:
            os.environ["TMPDIR"] = str(tmp_a)
            with runner.path_lock(target):
                p_b = subprocess.run(
                    [sys.executable, "-c", probe_code, str(target)],
                    env=env_b,
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(p_b.returncode, 0)
                self.assertIn("BlockingIOError", p_b.stderr)
        finally:
            if old_tmpdir is None:
                os.environ.pop("TMPDIR", None)
            else:
                os.environ["TMPDIR"] = old_tmpdir
        p_a = subprocess.run(
            [sys.executable, "-c", probe_code, str(target)],
            env=env_a,
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_a.returncode, 0, p_a.stderr)

    def test_round3_publish_toctou_utf16_and_dup_key_redaction(self):
        import subprocess
        from factory import job
        from factory.runner import digest

        # 1. UTF-16 arena JSON with raw frames/nickname must fail hygiene.
        utf16_arena = self.root / "products" / "code_royale" / "history" / "arena.json"
        utf16_arena.parent.mkdir(parents=True, exist_ok=True)
        utf16_arena.write_bytes(
            json.dumps({"games": [{"id": 1, "opponent": "RealNick"}], "frames": []}).encode("utf-16")
        )
        with self.assertRaisesRegex(publish.HygieneError, "valid UTF-8"):
            publish.check_hygiene([utf16_arena], repo_root=self.root)

        # 2. Duplicate key diagnostic must not echo synthetic secret key.
        repo = self.root / "dupsecret"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        bad_json = repo / "products" / "code_royale" / "history" / "tickets.json"
        bad_json.parent.mkdir(parents=True)
        bad_json.write_text('{"synthetic_secret_tok_987": 1, "synthetic_secret_tok_987": 2}')
        subprocess.run(["git", "add", "-f", "products/code_royale/history/tickets.json"], cwd=repo, check=True)
        with self.assertRaises(publish.HygieneError) as ctx:
            publish.check_hygiene(staged=True, repo_root=repo)
        self.assertIn("duplicate JSON key", str(ctx.exception))
        self.assertNotIn("synthetic_secret_tok_987", str(ctx.exception))

        # 2b. Plaintext response.log in any product JSON (including top-level files) fails staged hygiene.
        for rel_path in (
            "products/code_royale/history/raw.json",
            "products/code_royale/portal.json",
            "products/code_royale/history.json",
            "products/code_royale/tickets.json",
        ):
            raw_log_repo = self.root / f"rawlog_{Path(rel_path).stem}"
            raw_log_repo.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=raw_log_repo, check=True)
            raw_log_json = raw_log_repo / rel_path
            raw_log_json.parent.mkdir(parents=True, exist_ok=True)
            raw_log_json.write_text(json.dumps({"response": {"log": {"opponent": "RealNick"}}}))
            subprocess.run(["git", "add", "-f", rel_path], cwd=raw_log_repo, check=True)
            with self.assertRaisesRegex(publish.HygieneError, "raw replay field|'log'"):
                publish.check_hygiene(staged=True, repo_root=raw_log_repo)

        # 3. Replacing report bytes between digest check and sanitize cannot publish swapped PASS.
        from factory import tickets
        pub_root = self.root / "pub"
        (pub_root / "products" / "code_royale").mkdir(parents=True)
        (pub_root / "products" / "code_royale" / "tickets.json").write_text(
            json.dumps([{"id": "CR-11", "priority": 1, "title": "t", "evidence": "e", "criteria": "c"}])
        )
        db_path = self.root / "toctou.sqlite3"
        with patch.object(tickets, "ROOT", pub_root):
            jstore = job.JobStore(db_path, ["code_royale"])
            jid = jstore.start("CR-11", "impl", base_sha="a" * 40)["job_id"]
            manifest = self.root / "m3.json"
            rep = self.root / "r3.json"
            manifest_obj = {
                "rules": "Bronze:r",
                "baseline_sha256": "a" * 64,
                "candidate_sha256": "b" * 64,
                "min_pairs": 1,
                "min_gain": 0.25,
                "pairs": [{"game_id": 1, "options": "seed=1", "seat": 0, "opponent": 42}],
            }
            manifest_raw = json.dumps(manifest_obj)
            fail_rep_raw = json.dumps(
                {
                    "manifest_sha256": digest(manifest_raw.encode()),
                    "verdict": "FAIL",
                    "reasons": ["low gain"],
                    "complete": 1,
                    "improved": 0,
                    "unchanged": 1,
                    "worsened": 0,
                    "mean_gain": 0.0,
                    "policy": {
                        "rules": "Bronze:r",
                        "baseline_sha256": "a" * 64,
                        "candidate_sha256": "b" * 64,
                        "min_pairs": 1,
                        "min_gain": 0.25,
                    },
                    "pairs": [{"game_id": 1, "options": "seed=1", "seat": 0, "opponent": 42, "gain": 0}],
                }
            )
            manifest.write_text(manifest_raw)
            rep.write_text(fail_rep_raw)
            with jstore.transaction() as db:
                row = jstore._get(db, jid)
                row["artifacts"]["candidate_source_sha256"] = "b" * 64
                row["artifacts"]["paired_evaluation"] = {
                    "manifest": str(manifest),
                    "report": str(rep),
                    "manifest_sha256": digest(manifest_raw.encode()),
                    "report_sha256": digest(fail_rep_raw.encode()),
                    "verdict": "FAIL",
                    "complete": 1,
                    "mean_gain": 0.0,
                    "rules": "Bronze:r",
                    "candidate_sha256": "b" * 64,
                }
                jstore._save(db, row)
            orig_read_bytes = Path.read_bytes

            def swap_after_first_read(self_path):
                data = orig_read_bytes(self_path)
                if self_path == rep:
                    self_path.write_text(fail_rep_raw.replace('"FAIL"', '"PASS"'))
                return data

            with patch.object(Path, "read_bytes", swap_after_first_read):
                out = publish.publish_job(jid, db_path=db_path, repo_root=pub_root)
            published = json.loads(Path(out["paired"]["paired_path"]).read_text())
            self.assertEqual(published["verdict"], "FAIL")

    def test_round4_sanitize_side_redacts_untrusted_values(self):
        secret = "SYNTH_CONFIDENTIAL_7741"
        bad_result = {
            "game_id": 10,
            "result": secret,
            "scores": [0, 5],
            "turns": 20,
            "report_sha256": "c" * 64,
        }
        with self.assertRaises(publish.HygieneError) as ctx1:
            publish._sanitize_side(bad_result)
        self.assertNotIn(secret, str(ctx1.exception))

        bad_metric_key = {
            "game_id": 10,
            "result": "won",
            "scores": [5, 0],
            "turns": 20,
            "report_sha256": "c" * 64,
            "metrics": {secret: {"nested": 1}},
        }
        with self.assertRaises(publish.HygieneError) as ctx2:
            publish._sanitize_side(bad_metric_key)
        self.assertNotIn(secret, str(ctx2.exception))

    def test_publish_job_gate_bundle_and_tamper_guards(self):
        from factory import job as job_mod
        from factory.runner import digest

        db_path = self.root / "runs" / "factory" / "tickets.sqlite3"
        pub_root = self.root / "pub"
        prod_dir = pub_root / "products" / "code_royale"
        (prod_dir / "experiments").mkdir(parents=True)
        ticket_spec = dict(id="CR-901", priority=1, title="Gate pub", evidence="m", criteria="p")
        (prod_dir / "tickets.json").write_text(json.dumps([ticket_spec]))
        src = self.root / "cand.cpp"
        bin_path = self.root / "cand"
        rep = self.root / "matrix.json"
        src.write_text("int main(){return 0;}\n")
        bin_path.write_bytes(b"ELF-GATE-TEST")
        rep.write_text('{"verdict":"PASS","games":100}\n')
        with patch.object(tickets, "ROOT", pub_root):
            store = job_mod.JobStore(db_path, ["code_royale"])
            j = store.start("CR-901", "coord", base_sha="a" * 40)
            jid = j["job_id"]
            store.freeze_candidate(jid, "coord", src, bin_path)
            manifest = {
                "manifest_version": 1,
                "env_fingerprint": "Gold:" + "1" * 64,
                "gates": [
                    {"gate_id": "matrix", "kind": "offline_matrix", "required": True, "runner": "arena"}
                ],
            }
            store.freeze_gate_manifest(jid, "coord", manifest)
            store.record_gate_result(jid, "coord", "matrix", "PASS", report_path=rep)
            store.record_review(jid, "reviewer", "approved", "verified")
            out = publish.publish_job(jid, db_path=db_path, repo_root=pub_root)
            gates_file = Path(out["gates"]["path"])
            self.assertTrue(gates_file.is_file())
            gates_text = gates_file.read_text()
            self.assertNotIn(str(rep), gates_text)
            payload = json.loads(gates_text)
            self.assertEqual(payload["gate_results"]["matrix"]["report_sha256"], digest(rep.read_bytes()))
            self.assertEqual(payload["review"]["verdict"], "approved")
            self.assertEqual(
                publish.check_hygiene([str(gates_file.relative_to(pub_root))], repo_root=pub_root)["issues"],
                [],
            )

            # Tampered report on disk fails publication.
            rep.write_text('{"verdict":"FAIL"}\n')
            with self.assertRaisesRegex(publish.HygieneError, "digest mismatch"):
                publish.publish_job(jid, db_path=db_path, repo_root=pub_root)
            rep.write_text('{"verdict":"PASS","games":100}\n')

            # Tampered manifest digest in SQLite fails publication.
            with store.transaction() as db:
                row = store._get(db, jid)
                row["artifacts"]["gate_manifest_sha256"] = "0" * 64
                store._save(db, row)
            with self.assertRaisesRegex(publish.HygieneError, "manifest digest"):
                publish.publish_job(jid, db_path=db_path, repo_root=pub_root)

    def test_combined_ticket_histories_restore_without_seq_collisions(self):
        from factory import tickets as tickets_mod

        histories = sorted((publish.ROOT / "products").glob("*/history/tickets.json"))
        self.assertGreaterEqual(len(histories), 1)
        expected = {}
        for path in histories:
            data = json.loads(path.read_text(encoding="utf-8"))
            product_seen = set()
            for tid, events in data.items():
                prev = 0
                for ev in events:
                    seq = ev["seq"]
                    self.assertGreater(
                        seq,
                        prev,
                        f"Non-monotonic ticket seq in {path.name}:{tid}: {seq} <= {prev}",
                    )
                    self.assertNotIn(
                        seq,
                        product_seen,
                        f"Intra-product ticket seq collision {seq} in {path.parent.parent.name}:{tid}",
                    )
                    product_seen.add(seq)
                    prev = seq
                if events:
                    expected[tid] = (len(events), events[-1]["state"])

        with tempfile.TemporaryDirectory(prefix="cg-all-restore-") as tmpdir:
            q = tickets_mod.Queue(Path(tmpdir) / "all.sqlite3")
            snap = q.snapshot()
            restored = {item["id"]: item for item in snap}
            self.assertTrue(set(expected).issubset(restored))
            global_seen = set()
            for item in snap:
                if item["id"] in expected:
                    exp_count, exp_state = expected[item["id"]]
                    self.assertEqual(len(item["events"]), exp_count)
                    self.assertEqual(item["state"], exp_state)
                for ev in item["events"]:
                    seq = ev["seq"]
                    self.assertNotIn(seq, global_seen, f"Restored global seq collision: {seq}")
                    global_seen.add(seq)

    def test_multiplayer_sanitize_paired_summary_and_hygiene(self):
        plan = {
            "rules": "Gold:" + "2" * 64,
            "baseline_sha256": "b" * 64,
            "candidate_sha256": "c" * 64,
            "min_pairs": 1,
            "min_gain": 0.25,
            "pairs": [
                {
                    "game_id": 7001,
                    "options": "seed=7001",
                    "seat": 3,
                    "opponents": [10, 20, 30],
                    "scores": [1.0, 2.0, 3.0, 4.0],
                    "baseline": str(self.root / "7001-base.json"),
                    "candidate": str(self.root / "7001-cand.json"),
                }
            ],
        }
        # Write a candidate replay with a fault on seat 3 to prove _count_role_faults handles seat >= 2.
        base_rep = {
            "response": {
                "log": {
                    "game_id": 8001,
                    "agents": [{"index": i, "me": i == 3, "agent_id": i + 10} for i in range(4)],
                    "scores": [5, 4, 3, 2],
                    "frames": [],
                }
            }
        }
        cand_rep = {
            "response": {
                "log": {
                    "game_id": 8002,
                    "agents": [{"index": i, "me": i == 3, "agent_id": i + 10} for i in range(4)],
                    "scores": [5, 4, 3, -1],
                    "frames": [],
                }
            }
        }
        Path(plan["pairs"][0]["baseline"]).write_text(json.dumps(base_rep))
        Path(plan["pairs"][0]["candidate"]).write_text(json.dumps(cand_rep))
        report = {
            "verdict": "FAIL",
            "reasons": ["fault"],
            "complete": 1,
            "improved": 0,
            "unchanged": 1,
            "worsened": 0,
            "mean_gain": 0.0,
            "policy": {k: plan[k] for k in ("rules", "baseline_sha256", "candidate_sha256", "min_pairs", "min_gain")},
            "pairs": [
                {
                    "game_id": 7001,
                    "options": "seed=7001",
                    "seat": 3,
                    "opponents": [10, 20, 30],
                    "baseline": {"game_id": 8001, "result": "lost", "scores": [5, 4, 3, 2], "turns": 10, "report_sha256": "1" * 64},
                    "candidate": {"game_id": 8002, "result": "lost", "scores": [5, 4, 3, -1], "turns": 10, "report_sha256": "2" * 64},
                    "gain": 0.0,
                }
            ],
        }
        summary = publish.summarize_paired_report(plan, report)
        self.assertEqual(summary["candidate"]["faults"], 1)
        self.assertEqual(summary["baseline"]["faults"], 0)
        self.assertIn("3", summary["by_seat"])

        from types import SimpleNamespace

        out_paired = self.root / "products" / "code_of_kutulu" / "experiments" / "COK-001.paired.json"
        out_plan = self.root / "products" / "code_of_kutulu" / "experiments" / "COK-001.plan.json"
        res = publish._sanitize_paired_objects(
            SimpleNamespace(RUNS=self.root / "runs" / "code_of_kutulu"),
            plan,
            report,
            ticket_id="COK-001",
            out_paired=out_paired,
            out_plan=out_plan,
            product="code_of_kutulu",
            repo_root=self.root,
        )
        self.assertEqual(res["pairs"], 1)
        self.assertEqual(
            publish.check_hygiene(
                [str(out_paired.relative_to(self.root)), str(out_plan.relative_to(self.root))],
                repo_root=self.root,
            )["issues"],
            [],
        )
        # Hygiene rejects string, bool, and ambiguous opponent/opponents specs in published plan JSON.
        for bad_pair in (
            {"game_id": 1, "seat": 0, "opponents": ["10"]},
            {"game_id": 1, "seat": 0, "opponents": [True]},
            {"game_id": 1, "seat": 0, "opponent": 10, "opponents": [10]},
        ):
            out_plan.write_text(json.dumps({"pairs": [bad_pair]}))
            with self.assertRaisesRegex(publish.HygieneError, "non-integer opponent"):
                publish.check_hygiene([str(out_plan.relative_to(self.root))], repo_root=self.root)


if __name__ == "__main__":
    unittest.main()
