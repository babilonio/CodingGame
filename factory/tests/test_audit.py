"""Offline publication, evidence drift and operator CLI regressions."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from factory import audit, dispatch, job, observe, publish
from factory.runner import digest
from factory.tests import support


class AuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        db, _, self.store, self.product, record, self.base, candidate, _ = support.frozen_job(self.root)
        self.db = db
        self.jid = record["job_id"]
        self.paths = dict(repo_root=self.root, db_path=db)
        self.exp = self.root / "products" / "code_royale" / "experiments"
        self.readme = self.exp / "cr950" / "README.md"
        self.readme.parent.mkdir(parents=True)
        self.plan = self.root / "frozen.json"
        self.rules = "Gold:" + digest(b"rules")
        self.plan.write_text(json.dumps(dict(
            rules=self.rules, min_gain=0.1, min_pairs=1,
            baseline_sha256=digest(self.base.read_bytes()), candidate_sha256=digest(candidate.read_bytes()),
            pairs=[dict(game_id=123, options="seed=1", opponents=[42, 43], seat=0)],
        )))
        loader = patch.object(job, "load_product", return_value=self.product)
        loader.start()
        self.addCleanup(loader.stop)

    def verify(self, strict=True):
        return audit.audit_job(self.jid, strict_publication=strict, scheduler_db=self.root / "sched", **self.paths)

    def paired(self, *, pause_last=False, fault=False):
        def send(path, payload=None):
            if payload is None:
                return dict(league="Gold", statement="rules", limits={"requests": {"remaining": 99}})
            candidate = "return 1" in payload["code"]
            if candidate and pause_last:
                self.store.block(self.jid, "impl", "pause after this game")
            return dict(status="done", limits={"requests": {"remaining": 98}}, log=dict(
                game_id=501 if candidate else 500, game_options="seed=1", frames=[{}],
                agents=[dict(index=0, me=True), dict(index=1, agent_id=42), dict(index=2, agent_id=43)],
                scores=[-1 if fault else 1, 0, 0] if candidate else [0, 1, 0],
            ))
        work = self.root / "work.json"
        work.write_bytes(self.plan.read_bytes())
        return self.store.run_paired_plan(self.jid, "impl", self.product, work, self.base,
                                          check_limits=False, delay_seconds=0, send=send)

    def test_pause_during_last_game_preserves_completed_work(self):
        paused, work = self.paired(pause_last=True)
        self.assertEqual(paused["verdict"], "PAUSED")
        self.assertEqual(paused["remaining_games"], 0)
        self.assertEqual(self.store.get(self.jid)["in_flight"]["pending_ops"], 0)
        self.assertEqual(self.store.resume(self.jid, "impl")["job"]["attempt"], 1)
        result, _ = self.store.run_paired_plan(self.jid, "impl", self.product, work, self.base,
                                               send=lambda *_: self.fail("unexpected request"))
        self.assertEqual(result["verdict"], "PASS")

    def test_failed_pair_keeps_fault_and_missing_gain(self):
        self.paired(fault=True)
        self.readme.write_text(f"{publish.SUMMARY_BEGIN}\n{publish.SUMMARY_END}")
        publish.publish_job(self.jid, **self.paths)
        output = publish.publish_paired_summary(self.jid, **self.paths)
        data = json.loads(Path(output["path"]).read_bytes())
        self.assertEqual(data["verdict"], "FAIL")
        self.assertEqual(data["candidate"]["faults"], 1)
        self.assertIsNone(data["by_seat"]["0"]["mean_gain"])
        self.assertIn("mean gain unavailable", self.readme.read_text())
        self.assertFalse(self.verify()["release_ready"])

    def test_strict_publication_and_marked_readme(self):
        self.paired()
        self.assertFalse(self.verify(False)["release_ready"])
        with self.assertRaisesRegex(audit.AuditError, "Missing published"):
            self.verify()
        publish.publish_job(self.jid, **self.paths)
        self.readme.write_text("Historical prose")
        summary = publish.publish_paired_summary(self.jid, **self.paths)
        self.assertEqual(self.readme.read_text(), "Historical prose")
        self.assertEqual(self.verify()["verdict"], "PASS")
        self.readme.write_text(f"Intro\n{publish.SUMMARY_BEGIN}\n{publish.SUMMARY_END}\nTail")
        for _ in range(2):
            publish.publish_paired_summary(self.jid, group_opponent=43, group_option="seed", **self.paths)
            self.assertIn("published_readme", self.verify()["checks"])
        text = self.readme.read_text()
        self.assertIn("Opponent 43 present", text)
        self.assertIn("Current tracked", text)
        self.assertTrue(text.endswith("Tail"))
        self.readme.write_text(text.replace("present", "absent"))
        with self.assertRaisesRegex(audit.AuditError, "README"):
            self.verify()
        self.readme.write_text(text)
        path = Path(summary["path"])
        data = json.loads(path.read_bytes())
        data["by_opponent"]["groups"]["present"]["pairs"] = 2
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(audit.AuditError, "paired-summary"):
            self.verify()

    def test_paired_snapshot_rejects_file_and_record_drift(self):
        self.paired()
        snapshot = self.store.review_snapshot(self.store.get(self.jid))
        ev = self.store.get(self.jid)["artifacts"]["paired_evaluation"]
        report = Path(ev["report"])
        original = report.read_bytes()
        report.write_bytes(original + b" ")
        with self.assertRaisesRegex(job.Conflict, "on disk"):
            self.store.record_review(self.jid, "reviewer", "rejected", "drift", expected_snapshot=snapshot)
        report.write_bytes(original)
        with self.store.transaction() as db:
            record = self.store._get(db, self.jid)
            record["artifacts"]["paired_evaluation"]["rules"] = "different"
            self.store._save(db, record)
        with self.assertRaisesRegex(job.Conflict, "during dispatch"):
            self.store.record_review(self.jid, "reviewer", "rejected", "drift", expected_snapshot=snapshot)

    def test_review_fields_and_dispatch_drift(self):
        self.store.freeze_gate_manifest(self.jid, "impl", dict(
            manifest_version=1, env_fingerprint=self.rules,
            gates=[dict(gate_id="custom", kind="custom", required=True, runner="test")],
        ))
        report = self.root / "gate.json"
        report.write_text("{}")
        self.store.record_gate_result(self.jid, "impl", "custom", "PASS", report_path=report)
        reviewer = dispatch.WorkerSpec("reviewer", "rev", "offline", self.root)
        dispatcher = dispatch.WorkerDispatcher(repo_root=self.root)

        def runner(ctx):
            report.write_text('{"updated":true}')
            self.store.record_gate_result(self.jid, "impl", "custom", "PASS", report_path=report)
            return dict(verdict="approved", note="reviewed original")

        with self.assertRaisesRegex(job.Conflict, "changed"):
            dispatcher.dispatch_review(self.store, self.jid, reviewer, runner)
        self.assertNotIn("review", self.store.get(self.jid)["artifacts"])
        self.store.record_review(self.jid, "rev", "approved", "verified")
        publish.publish_job(self.jid, **self.paths)
        self.assertTrue(self.verify()["release_ready"])
        path = self.exp / "CR-950.gates.json"
        original = path.read_bytes()
        for key in ("gate_result_digests", "paired_manifest_sha256", "paired_cohort_sha256", "rules"):
            data = json.loads(original)
            data["review"][key] = "drift"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(audit.AuditError, key):
                self.verify()

    def test_read_only_cli_and_note_alias(self):
        cli = support.cli(self.db)
        before = self.db.read_bytes()
        work = self.root / "missing" / "work.json"
        args = ["run-plan", self.jid, self.plan, "--baseline", self.base,
                "--work-plan", work, "--connector", "invalid", "--scheduler"]
        preview = json.loads(subprocess.check_output([*cli, *args, "--dry-run"]))
        self.assertEqual(preview["missing_games"], 2)
        brief = json.loads(subprocess.check_output([*cli, "status", self.jid, "--brief"]))
        self.assertNotIn("artifacts", brief)
        self.assertEqual(brief["in_flight"]["pending_ops"], 0)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertFalse(work.parent.exists())
        execution = subprocess.run([*cli, *args], capture_output=True)
        self.assertIn(b"owned by", execution.stderr)
        self.assertFalse(work.parent.exists())
        review = [*cli, "--actor", "rev", "review", self.jid, "--verdict", "rejected"]
        for notes in ([], ["one", "--note", "two"], ["--note", "one", "--note", "two"]):
            self.assertNotEqual(subprocess.run([*review, *notes], capture_output=True).returncode, 0)
        for notes in (["reviewed"], ["--note", "reviewed"]):
            result = json.loads(subprocess.check_output([*review, *notes]))
            self.assertEqual(result["artifacts"]["review"]["note"], "reviewed")
        unknown = subprocess.run([*review, "--unknown"], capture_output=True)
        self.assertNotEqual(unknown.returncode, 0)
        self.assertIn(b"unrecognized arguments: --unknown", unknown.stderr)
        empty = subprocess.run([*review, "--note", ""], capture_output=True)
        self.assertNotEqual(empty.returncode, 0)
        self.assertIn(b"Review note requires 1", empty.stderr)

    def test_status_whitelist_and_telemetry_filters(self):
        conn = Mock()
        conn.get_env.return_value = dict(tier="Gold", statement="rules", env_fingerprint=self.rules, raw="private")
        conn.get_progress.return_value = dict(release_id=3, rank=7, nickname="private")
        conn.get_limits.return_value = dict(requests=dict(remaining=12, raw="private"), hidden="private")
        status = observe.live_status(self.product, conn, self.root)
        self.assertNotIn("private", json.dumps(status))
        self.assertEqual(json.loads(Path(status["rules_file"]).read_bytes())["statement"], "rules")
        db = self.root / "telemetry.sqlite3"
        store = observe.TelemetryStore(db)
        for sid in (1, 2):
            store.upsert_release("code_royale", sid, rules=self.rules)
        out = StringIO()
        with patch("sys.argv", ["observe", "report", "code_royale", "--db", str(db),
                                "--brief", "--submission-id", "2"]), redirect_stdout(out):
            observe.main()
        row, = json.loads(out.getvalue())["releases"]
        self.assertEqual(row["submission_id"], 2)
        self.assertNotIn("metrics", row)
