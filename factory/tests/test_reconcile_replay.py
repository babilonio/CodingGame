"""Offline recovery through real reservation, capture, resume and evaluation paths."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from factory import job
from factory.runner import digest
from factory.tests import support


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        _, _, self.store, self.prod, record, self.base, candidate, _ = support.frozen_job(root)
        self.jid = record["job_id"]
        self.plan = root / "plan.json"
        self.plan.write_text(json.dumps(dict(
            rules="Gold:" + digest(b"rules"), min_gain=0.1, min_pairs=1,
            baseline_sha256=digest(self.base.read_bytes()), candidate_sha256=digest(candidate.read_bytes()),
            pairs=[dict(game_id=123, options="seed=1", opponent=42, seat=0)],
        )))
        loader = patch.object(job, "load_product", return_value=self.prod)
        loader.start()
        self.addCleanup(loader.stop)

    def capture(self, gid=501, fault=False, opponent=42):
        def send(path, payload=None):
            if payload is None:
                return dict(league="Gold", statement="rules", limits={"requests": {"remaining": 99}})
            candidate = "return 1" in payload["code"]
            return dict(status="done", limits={"requests": {"remaining": 98}}, log=dict(
                game_id=gid if candidate else 500, game_options="seed=1", frames=[{}],
                agents=[dict(index=0, me=True), dict(index=1, agent_id=opponent if candidate else 42)],
                scores=[-1 if fault else 1, 0] if candidate else [0, 1],
            ))

        original = job._summarize_game

        def fail_candidate(product, report, role):
            if role == "candidate":
                raise ValueError("adapter rejected response")
            return original(product, report, role)

        with patch.object(job, "_summarize_game", fail_candidate), self.assertRaisesRegex(ValueError, "adapter"):
            self.store.run_paired_plan(self.jid, "impl", self.prod, self.plan, self.base,
                                       check_limits=False, delay_seconds=0, send=send)
        op = self.store.get(self.jid)["external_ops"][-1]
        self.op = op["op_id"]
        self.path = Path(op["payload"]["failed_report"])
        self.assertEqual(op["payload"]["failed_report_sha256"], digest(self.path.read_bytes()))

    def recover(self):
        return self.store.reconcile_replay(self.jid, "impl", self.op)

    def test_verified_recovery_preserves_failure_and_resumes_once(self):
        self.capture()
        before = self.path.read_bytes()
        with self.assertRaises(job.Conflict):
            self.store.reconcile_replay(self.jid, "other", self.op)
        result = self.recover()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn("failure", json.loads(Path(result["report"]).read_bytes()))
        with self.assertRaises(job.Conflict):
            self.recover()
        current = self.store.get(self.jid)
        self.assertEqual(current["events"][0]["kind"], "reconcile_replay")
        self.assertEqual(current["usage"]["games_used"], 2)
        self.assertEqual(current["external_ops"][-1]["state"], "completed")
        self.assertEqual(self.store.resume(self.jid, "impl")["job"]["attempt"], 1)
        report, _ = self.store.run_paired_plan(self.jid, "impl", self.prod, self.plan, self.base,
                                               send=lambda *_: self.fail("unexpected request"))
        self.assertEqual(report["verdict"], "PASS")
        self.store.block(self.jid, "impl", "retry")
        self.assertEqual(self.store.resume(self.jid, "impl")["job"]["attempt"], 2)

    def test_candidate_fault_still_fails(self):
        self.capture(fault=True)
        self.assertTrue(self.recover()["candidate_fault"])
        self.store.resume(self.jid, "impl")
        report, _ = self.store.run_paired_plan(self.jid, "impl", self.prod, self.plan, self.base,
                                               send=lambda *_: self.fail("unexpected request"))
        self.assertEqual(report["verdict"], "FAIL")

    def test_rejects_reuse(self):
        self.capture(gid=500)
        with self.assertRaisesRegex(job.JobError, "reused"):
            self.recover()
        self.assertEqual(self.store.get(self.jid)["usage"]["games_used"], 1)

    def test_identity_change(self):
        self.capture(opponent=99)
        with self.assertRaisesRegex(ValueError, "opponent"):
            self.recover()

    def test_tampering_and_unbound_evidence_stay_pending(self):
        self.capture()
        before = self.path.read_bytes()
        self.path.write_bytes(before + b" ")
        with self.assertRaisesRegex(job.JobError, "digest"):
            self.recover()
        self.path.write_bytes(before)
        self.store._update_external_payload(self.jid, self.op, {"failed_report_sha256": None})
        with self.assertRaisesRegex(job.JobError, "reservation-bound"):
            self.recover()
        self.assertEqual(self.store.get(self.jid)["in_flight"]["pending_ops"], 1)
        self.store.complete_external(self.jid, "impl", self.op, "reconciled", {})
        self.assertEqual(self.store.resume(self.jid, "impl")["job"]["attempt"], 2)

    def test_takeover_charges_attempt(self):
        self.capture()
        self.recover()
        after = self.store.get(self.jid)["lease_expires"] + 1
        self.assertEqual(self.store.resume(self.jid, "other", now=after)["job"]["attempt"], 2)
