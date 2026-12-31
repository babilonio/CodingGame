"""Offline tests for CostMeter, LedgerCostMeter and WorkerDispatcher (M5)."""

import os
from pathlib import Path
import tempfile
import unittest
from factory.tests import support
from unittest.mock import patch

from factory import dispatch, job, meter, tickets


class MeterAndDispatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.meter_db = self.root / "runs" / "meters.sqlite3"
        self.cred_dir = self.root / "creds"
        self.holdout_dir = self.root / "holdouts"
        self.worktree = self.root / "worktree"
        for d in (self.cred_dir, self.holdout_dir, self.worktree):
            d.mkdir(parents=True)

    def test_unknown_and_ledger_cost_meter(self):
        unknown = meter.UnknownMeter()
        self.assertFalse(unknown.is_enforceable())
        self.assertEqual(unknown.remaining(), 0)
        with self.assertRaises(meter.MeterExhausted):
            unknown.reserve(1)

        with self.assertRaises(meter.MeterError):
            meter.LedgerCostMeter("unknown", unit="cents", cap=10, db_path=self.meter_db)
        with self.assertRaises(meter.MeterError):
            meter.LedgerCostMeter("m1", unit="cents", cap=0, db_path=self.meter_db)
        with self.assertRaises(meter.MeterError):
            meter.LedgerCostMeter("m1", unit="cents", cap=True, db_path=self.meter_db)

        m = meter.LedgerCostMeter("m1", unit="cents", cap=10, db_path=self.meter_db)
        self.assertTrue(m.is_enforceable())
        self.assertEqual(m.remaining(), 10)
        r1 = m.reserve(4, label="step1")
        self.assertEqual(m.remaining(), 6)
        m.commit(r1, 3)
        self.assertEqual(m.remaining(), 7)
        r2 = m.reserve(5, label="step2")
        self.assertEqual(m.remaining(), 2)
        m.release(r2)
        self.assertEqual(m.remaining(), 7)
        with self.assertRaises(meter.MeterExhausted):
            m.reserve(8)

        # Persisted across reopen; unit conflict rejected; actual overrun recorded before raising.
        m_reopen = meter.LedgerCostMeter("m1", unit="cents", cap=999, db_path=self.meter_db)
        self.assertEqual((m_reopen.cap, m_reopen.remaining()), (10, 7))
        with self.assertRaisesRegex(meter.MeterError, "Conflicting unit"):
            meter.LedgerCostMeter("m1", unit="tokens", cap=10, db_path=self.meter_db)

        r3 = m_reopen.reserve(5, label="overrun")
        with self.assertRaisesRegex(meter.MeterExhausted, "exceeded cap"):
            m_reopen.commit(r3, 9)
        snap = m_reopen.snapshot()
        self.assertEqual((snap["committed"], snap["remaining"]), (12, 0))

    def test_job_start_unattended_enforces_real_cost_meter(self):
        db_path = self.root / "runs" / "tickets.sqlite3"
        with patch.object(tickets, "ROOT", self.root):
            store = job.JobStore(db_path, ["demo"])
            store.queue.create(
                "demo",
                dict(id="M-001", priority=1, title="Meter", evidence="e", criteria="c"),
                "factory",
            )
            with self.assertRaisesRegex(job.BudgetExceeded, "Cost meter is unknown"):
                store.start("M-001", "coord", base_sha="a" * 40, unattended=True)
            with self.assertRaisesRegex(job.BudgetExceeded, "Cost meter is unknown"):
                store.start(
                    "M-001", "coord", base_sha="a" * 40, unattended=True, meter=meter.UnknownMeter()
                )
            empty_m = meter.LedgerCostMeter("empty", unit="cents", cap=1, db_path=self.meter_db)
            r = empty_m.reserve(1)
            empty_m.commit(r, 1)
            with self.assertRaisesRegex(job.BudgetExceeded, "exhausted"):
                store.start("M-001", "coord", base_sha="a" * 40, unattended=True, meter=empty_m)

            ok_m = support.isolated_meter(self.root, "ok", "cents", 100)
            started = store.start("M-001", "coord", base_sha="a" * 40, unattended=True, meter=ok_m)
            self.assertTrue(started["budget"]["unattended_allowed"])
            self.assertEqual(started["budget"]["cost_meter"], "ok")
            self.assertEqual(started["artifacts"]["cost_meter"]["remaining"], 100)
            ok_m.reserve(8)
            self.assertEqual(store.get(started["job_id"])["live_cost_meter"], ok_m.snapshot())
            ok_m.db_path.unlink()
            self.assertIsNone(store.get(started["job_id"])["live_cost_meter"])
            self.assertFalse(ok_m.db_path.exists())

    def test_dispatcher_isolation_env_stripping_metering_and_attestation(self):
        repo_root = self.root / "repo"
        (repo_root / "runs").mkdir(parents=True)
        disp = dispatch.WorkerDispatcher(
            repo_root=repo_root,
            credential_roots=(self.cred_dir,),
            holdout_roots=(self.holdout_dir,),
        )
        m = meter.LedgerCostMeter("disp-m", unit="units", cap=10, db_path=self.meter_db)

        # Implementer blocked from credentials, holdouts, sensitive env vars, primary repo_root and runs/.
        for bad_spec in (
            dispatch.WorkerSpec("implementer", "imp1", "p", self.worktree, credential_paths=(self.cred_dir / "tok",)),
            dispatch.WorkerSpec("implementer", "imp1", "p", self.worktree, holdout_paths=(self.holdout_dir / "h.json",)),
            dispatch.WorkerSpec("implementer", "imp1", "p", self.worktree, env={"API_TOKEN": "nope"}),
            dispatch.WorkerSpec("implementer", "imp1", "p", repo_root),
            dispatch.WorkerSpec("implementer", "imp1", "p", repo_root / "runs" / "sub"),
            dispatch.WorkerSpec("implementer", "imp1", "p", self.cred_dir),
            dispatch.WorkerSpec("implementer", "imp1", "p", self.holdout_dir),
            dispatch.WorkerSpec("reviewer", "rev1", "p", self.worktree, credential_paths=(self.cred_dir / "tok",)),
        ):
            with self.subTest(spec=bad_spec), self.assertRaises(dispatch.IsolationViolation):
                disp.dispatch(bad_spec, lambda _ctx: {"ok": True}, meter=m)

        # Unknown/unenforceable meter rejected when require_meter=True.
        impl_spec = dispatch.WorkerSpec("implementer", "imp1", "codex", self.worktree, estimated_cost=3)
        with self.assertRaises(meter.MeterExhausted):
            disp.dispatch(impl_spec, lambda _ctx: {"ok": True}, meter=meter.UnknownMeter(), require_meter=True)

        # Sensitive inherited env vars stripped for non-credential roles; actual cost committed.
        with patch.dict(os.environ, {"CODINGAME_TOKEN": "secret-123", "SAFE_VAR": "ok"}):
            out = disp.dispatch(
                impl_spec,
                lambda ctx: {
                    "has_secret": "CODINGAME_TOKEN" in ctx["env"],
                    "safe": ctx["env"].get("SAFE_VAR"),
                    "cost_units": 2,
                },
                meter=m,
                require_meter=True,
            )
        self.assertFalse(out["result"]["has_secret"])
        self.assertEqual(out["result"]["safe"], "ok")
        self.assertEqual(m.remaining(), 8)
        self.assertEqual(out["attestation"]["worker_id"], "imp1")

        # Worker exception releases meter reservation cleanly.
        with self.assertRaisesRegex(RuntimeError, "boom"):
            disp.dispatch(impl_spec, lambda _ctx: (_ for _ in ()).throw(RuntimeError("boom")), meter=m)
        self.assertEqual(m.remaining(), 8)

        # Reviewer dispatch rejects same identity as implementer, ignores spoofed reviewer field,
        # and stamps verified dispatcher attestation onto JobStore.record_review.
        db_path = self.root / "runs" / "rev_jobs.sqlite3"
        src = self.root / "cand.cpp"
        bin_p = self.root / "cand"
        rep = self.root / "matrix.json"
        src.write_text("int main(){return 0;}\n")
        bin_p.write_bytes(b"ELF-BIN")
        rep.write_text('{"verdict":"PASS"}\n')
        with patch.object(tickets, "ROOT", self.root):
            jstore = job.JobStore(db_path, ["demo"])
            jstore.queue.create("demo", dict(id="R-1", priority=1, title="Rev", evidence="e", criteria="c"), "factory")
            j = jstore.start("R-1", "imp1", base_sha="a" * 40, meter=m)
            jid = j["job_id"]
            jstore.freeze_candidate(jid, "imp1", src, bin_p)
            jstore.freeze_gate_manifest(
                jid,
                "imp1",
                {
                    "manifest_version": 1,
                    "env_fingerprint": "Tier:" + "1" * 64,
                    "gates": [{"gate_id": "m", "kind": "offline_matrix", "required": True, "runner": "arena"}],
                },
            )
            jstore.record_gate_result(jid, "imp1", "m", "PASS", report_path=rep)

            same_rev = dispatch.WorkerSpec("reviewer", "imp1", "other", self.worktree, holdout_paths=(self.holdout_dir / "h.json",))
            with self.assertRaises(dispatch.IsolationViolation):
                disp.dispatch_review(jstore, jid, same_rev, lambda _ctx: {"verdict": "approved", "note": "bad"})

            ok_rev = dispatch.WorkerSpec("reviewer", "rev-gemini", "google", self.worktree, estimated_cost=2, holdout_paths=(self.holdout_dir / "h.json",))
            rev_out = disp.dispatch_review(
                jstore,
                jid,
                ok_rev,
                lambda _ctx: {"reviewer": "spoofed", "verdict": "approved", "note": "clean", "cost_units": 1},
                meter=m,
                require_meter=True,
            )
            recorded = rev_out["job"]["artifacts"]["review"]
            self.assertEqual(recorded["reviewer"], "rev-gemini")
            self.assertEqual(recorded["dispatcher_attestation"]["worker_id"], "rev-gemini")
            self.assertEqual(recorded["dispatcher_attestation"]["provider"], "google")
            self.assertEqual(m.remaining(), 7)

            # record_review rejects mismatched attestation.
            with self.assertRaisesRegex(job.JobError, "attestation"):
                jstore.record_review(
                    jid,
                    "other-rev",
                    "approved",
                    "spoof",
                    attestation=recorded["dispatcher_attestation"],
                )


if __name__ == "__main__":
    unittest.main()
