"""Offline tests for the Phase 3.3 bounded single-ticket job runner."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from factory import job, tickets
from factory.runner import digest


def _ticket_spec(key="T-001"):
    return dict(id=key, priority=1, title="Bound job", evidence="Log 1", criteria="Pass checks")


class JobTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "runs" / "tickets.sqlite3"
        root_patch = patch.object(tickets, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.store = job.JobStore(self.db, ["demo"])
        self.store.queue.create("demo", _ticket_spec(), "factory")
        self.src = self.root / "cand.cpp"
        self.bin = self.root / "cand"
        self.src.write_text("int main(){return 0;}\n")
        self.bin.write_bytes(b"ELF-DEMO-BIN")

    def test_concurrent_job_start_is_exclusive(self):
        def try_start(worker):
            try:
                return self.store.start("T-001", worker, base_sha="a" * 40)["job_id"]
            except job.Conflict:
                return None

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(try_start, ["w1", "w2", "w3", "w4"]))
        winners = [r for r in results if r is not None]
        self.assertEqual(len(winners), 1)
        (item,) = self.store.queue.snapshot(key="T-001")
        self.assertEqual(item["state"], "active")

    def test_blocked_job_prevents_new_job_and_duplicate_release(self):
        j = self.store.start("T-001", "w1", base_sha="a" * 40)
        self.store.block(j["job_id"], "w1", "readback mismatch")
        with self.assertRaisesRegex(job.Conflict, "unresolved job"):
            self.store.start("T-001", "w2", base_sha="a" * 40)

    def test_unattended_rejected_when_cost_meter_unknown(self):
        with self.assertRaisesRegex(job.BudgetExceeded, "Cost meter is unknown"):
            self.store.start("T-001", "w1", base_sha="a" * 40, unattended=True)

    def test_interruption_lease_fencing_and_pending_external_reconciliation(self):
        t0 = 1000.0
        j = self.store.start(
            "T-001",
            "w1",
            base_sha="a" * 40,
            budget={"max_attempts": 2, "max_seconds": 60, "max_games": 2, "max_submits": 1},
            lease_seconds=10.0,
            now=t0,
        )
        jid = j["job_id"]
        # Active lease blocks another worker.
        with self.assertRaises(job.Conflict):
            self.store.resume(jid, "w2", now=t0 + 5)
        # Expired lease blocks stale owner until resume.
        with self.assertRaisesRegex(job.Conflict, "Lease expired"):
            self.store.freeze_candidate(jid, "w1", self.src, self.bin, now=t0 + 15)
        # Expired lease allows resume and advances attempt.
        resumed = self.store.resume(jid, "w2", now=t0 + 15)
        self.assertEqual(resumed["action"], "resumed")
        self.assertEqual(resumed["job"]["attempt"], 2)
        self.assertEqual(resumed["job"]["actor"], "w2")
        # Stale actor w1 is fenced out after w2 takes over.
        with self.assertRaisesRegex(job.Conflict, "owned by 'w2'"):
            self.store.freeze_candidate(jid, "w1", self.src, self.bin, now=t0 + 16)

        # Pending external op prevents duplicate execution and cannot be finalized twice.
        op_id = self.store.reserve_external(jid, "w2", "test_game", f"{jid}:g1", {"target": 1}, now=t0 + 16)
        with self.assertRaises(job.Conflict):
            self.store.reserve_external(jid, "w2", "test_game", f"{jid}:g2", {"target": 2}, now=t0 + 17)
        check = self.store.resume(jid, "w3", now=t0 + 400)
        self.assertEqual(check["action"], "reconcile_required")
        self.assertEqual(check["job"]["state"], "blocked")
        self.assertEqual(len(check["pending_ops"]), 1)

        self.store.complete_external(jid, "w3", op_id, "reconciled", {"remote_game_id": 99}, now=t0 + 401)
        with self.assertRaisesRegex(job.Conflict, "already finalized"):
            self.store.complete_external(jid, "w3", op_id, "reconciled", {}, now=t0 + 401)
        self.assertEqual(self.store.get(jid)["usage"]["games_used"], 1)

        # Attempting resume past attempt budget commits stopped state with explicit reason.
        with self.assertRaisesRegex(job.BudgetExceeded, "Attempt budget exhausted"):
            self.store.resume(jid, "w3", now=t0 + 402)
        stopped = self.store.get(jid)
        self.assertEqual(stopped["state"], "stopped")
        self.assertIn("Attempt budget exhausted", stopped["stop_reason"])

    def test_concurrent_budget_reservations_never_overrun(self):
        j = self.store.start(
            "T-001",
            "w1",
            base_sha="a" * 40,
            budget={"max_attempts": 2, "max_seconds": 600, "max_games": 1, "max_submits": 1},
        )
        jid = j["job_id"]

        def reserve(idx):
            try:
                return self.store.reserve_external(jid, "w1", "test_game", f"{jid}:k{idx}", {"idx": idx})
            except (job.Conflict, job.BudgetExceeded):
                return None

        with ThreadPoolExecutor(max_workers=4) as pool:
            ops = [r for r in pool.map(reserve, range(4)) if r is not None]
        self.assertEqual(len(ops), 1)
        self.store.complete_external(jid, "w1", ops[0], "completed", {})
        with self.assertRaisesRegex(job.BudgetExceeded, "max_games"):
            self.store.reserve_external(jid, "w1", "test_game", f"{jid}:extra", {})

    def test_stop_request_preserves_evidence_and_blocks_new_work(self):
        j = self.store.start("T-001", "w1", base_sha="a" * 40)
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "w1", self.src, self.bin)
        self.store.request_stop(jid, "owner", "Operator paused experiment")
        with self.assertRaisesRegex(job.BudgetExceeded, "Operator paused experiment"):
            self.store.resume(jid, "w1")
        with self.assertRaisesRegex(job.BudgetExceeded, "Operator paused experiment"):
            self.store.record_review(jid, "reviewer", "rejected", "stopped")
        snap = self.store.get(jid)
        self.assertEqual(snap["artifacts"]["candidate_source_sha256"], digest(self.src.read_bytes()))

    def test_frozen_artifact_binding_and_independent_review_guards(self):
        j = self.store.start("T-001", "impl", base_sha="a" * 40)
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)

        # Self-review rejected.
        with self.assertRaisesRegex(job.JobError, "Independent reviewer"):
            self.store.record_review(jid, "impl", "approved", "LGTM")

        # Premature approval before strategy + paired pass is rejected.
        with self.assertRaisesRegex(job.JobError, "before strategy verification passes"):
            self.store.record_review(jid, "reviewer", "approved", "too early")

        # Tampered binary fails verify_candidate.
        self.bin.write_bytes(b"TAMPERED")
        with self.assertRaisesRegex(job.JobError, "binary changed after freeze"):
            self.store.verify_candidate(jid, "impl", product=SimpleNamespace(ID="demo"))

        # Even if another actor resumes, original implementer (frozen_by) cannot self-review.
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        self.store.resume(jid, "coord", now=time.time() + 400)
        with self.assertRaisesRegex(job.JobError, "Independent reviewer"):
            self.store.record_review(jid, "impl", "rejected", "cannot review own freeze")

    def _ready_job_for_release(self):
        j = self.store.start("T-001", "impl", base_sha="a" * 40)
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        src_sha = digest(self.src.read_bytes())
        bin_sha = digest(self.bin.read_bytes())
        rules_tag = "Bronze:" + digest(b"rules-v1")
        with self.store.transaction() as db:
            cur = self.store._get(db, jid)
            cur["artifacts"]["strategy_check"] = {
                "verdict": "PASS",
                "binary_sha256": bin_sha,
                "source_sha256": src_sha,
            }
            cur["artifacts"]["paired_evaluation"] = {
                "verdict": "PASS",
                "rules": rules_tag,
                "candidate_sha256": src_sha,
                "manifest_sha256": "m" * 64,
            }
            self.store._save(db, cur)
        self.store.record_review(jid, "reviewer", "approved", "Verified independently")
        return jid, src_sha, rules_tag

    def test_release_reconciles_timeout_without_blind_resubmit(self):
        jid, src_sha, _ = self._ready_job_for_release()
        code = self.src.read_text()
        product = SimpleNamespace(ID="demo-game")
        calls = []

        def fake_send(path, payload=None):
            calls.append((path, payload is not None))
            if path == "/me":
                return {"user_id": 1}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1"}
            if path == "/limits?puzzle=demo-game":
                return {"submits": [{"remaining": 5}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/submissions" and payload is None:
                post_seen = any(p == "/puzzles/demo-game/submissions" and has_body for p, has_body in calls)
                return {"submissions": [{"submission_id": 101 if post_seen else 100}]}
            if path == "/puzzles/demo-game/submissions" and payload is not None:
                raise TimeoutError("simulated timeout after server accepted")
            if path == "/puzzles/demo-game/submissions/101":
                return {"submission_id": 101, "code": code}
            raise AssertionError(f"Unexpected call {path}")

        rel = self.store.release(jid, "impl", product, authorized=True, send=fake_send)
        self.assertEqual(rel["submission_id"], 101)
        self.assertEqual(rel["previous_submission_id"], 100)
        self.assertTrue(rel["reconciled_after_error"])
        self.assertEqual(rel["readback_sha256"], src_sha)
        self.assertEqual(sum(1 for p, b in calls if p == "/puzzles/demo-game/submissions" and b), 1)

    def test_release_guards_quota_rules_readback_error_and_mismatch(self):
        product = SimpleNamespace(ID="demo-game")

        # 1. Quota exhausted + malformed limits fail closed
        jid, _, _ = self._ready_job_for_release()

        def no_quota(path, payload=None):
            if path == "/me":
                return {"user_id": 1}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1"}
            return {"submits": [{"remaining": 0}], "limits": {"requests": {"remaining": 50}}}

        with self.assertRaisesRegex(job.BudgetExceeded, "submit quota"):
            self.store.release(jid, "impl", product, authorized=True, send=no_quota)
        self.assertEqual(self.store.get(jid)["usage"]["submits_reserved"], 0)

        def malformed_limits(path, payload=None):
            if path == "/me":
                return {"user_id": 1}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1"}
            return {}

        with self.assertRaisesRegex(job.JobError, "Missing submits quota"):
            self.store.release(jid, "impl", product, authorized=True, send=malformed_limits)

        # 2. Rules changed -> blocked
        def new_rules(path, payload=None):
            if path == "/me":
                return {"user_id": 1}
            return {"league": "Silver", "statement": "rules-v2"}

        with self.assertRaisesRegex(job.JobError, "Rules or league changed"):
            self.store.release(jid, "impl", product, authorized=True, send=new_rules)
        self.assertEqual(self.store.get(jid)["state"], "blocked")

        # 3. Transient readback failure persists submission_id and blocks job
        self.store.request_stop(jid, "impl", "end test job")
        jid2, _, _ = self._ready_job_for_release()

        def readback_timeout(path, payload=None):
            if path == "/me":
                return {"user_id": 1}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1"}
            if path == "/limits?puzzle=demo-game":
                return {"submits": [{"remaining": 5}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/submissions" and payload is None:
                return {"submissions": [{"submission_id": 100}]}
            if path == "/puzzles/demo-game/submissions" and payload is not None:
                return {"submission_id": 102}
            if path == "/puzzles/demo-game/submissions/102":
                raise TimeoutError("readback timeout")
            raise AssertionError(path)

        with self.assertRaises(TimeoutError):
            self.store.release(jid2, "impl", product, authorized=True, send=readback_timeout)
        blocked2 = self.store.get(jid2)
        self.assertEqual(blocked2["state"], "blocked")
        self.assertEqual(blocked2["external_ops"][0]["payload"]["submission_id"], 102)
        self.assertEqual(blocked2["external_ops"][0]["state"], "pending")

        # 4. Readback mismatch -> blocked, preserves previous submission, counts remote submit used
        self.store.complete_external(jid2, "impl", blocked2["external_ops"][0]["op_id"], "failed", {})
        self.store.request_stop(jid2, "impl", "end test job 2")
        jid3, _, _ = self._ready_job_for_release()

        def bad_readback(path, payload=None):
            if path == "/me":
                return {"user_id": 1}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1"}
            if path == "/limits?puzzle=demo-game":
                return {"submits": [{"remaining": 5}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/submissions" and payload is None:
                return {"submissions": [{"submission_id": 100}]}
            if path == "/puzzles/demo-game/submissions" and payload is not None:
                return {"submission_id": 103}
            if path == "/puzzles/demo-game/submissions/103":
                return {"submission_id": 103, "code": "CORRUPTED"}
            raise AssertionError(path)

        with self.assertRaisesRegex(job.JobError, "readback SHA mismatch"):
            self.store.release(jid3, "impl", product, authorized=True, send=bad_readback)
        blocked3 = self.store.get(jid3)
        self.assertEqual(blocked3["state"], "blocked")
        self.assertEqual(blocked3["usage"]["submits_used"], 1)
        self.assertIn("Previous submission was 100", blocked3["stop_reason"])

    def test_run_paired_plan_alternates_and_screens(self):
        base = self.root / "base.cpp"
        base.write_text("int main(){return 2;}\n")
        j = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        rules_tag = "Bronze:" + digest(b"rules-v1")
        plan_path = self.root / "plan.json"
        plan = {
            "rules": rules_tag,
            "baseline_sha256": digest(base.read_bytes()),
            "candidate_sha256": digest(self.src.read_bytes()),
            "min_pairs": 2,
            "min_gain": 0.25,
            "pairs": [
                {"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "scores": [0.0, 5.0]},
                {"game_id": 11, "options": "seed=2", "seat": 1, "opponent": 501, "scores": [5.0, 0.0]},
            ],
        }
        plan_path.write_text(json.dumps(plan))
        runs_dir = self.root / "runs" / "demo"
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=runs_dir,
            summarize=lambda log, orig: {
                "game_id": log["game_id"],
                "scores": log["scores"],
                "turns": 10,
                "result": "won" if log["scores"][orig["seat"]] > log["scores"][1 - orig["seat"]] else "lost",
                "margin_change": 0,
            },
        )
        submitted_codes = []
        gid_seq = iter([1001, 1002, 1003, 1004])

        def fake_send(path, payload=None):
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                submitted_codes.append((payload["replay_game_id"], payload["code"]))
                is_cand = payload["code"] == self.src.read_text()
                seat = 0 if payload["replay_game_id"] == 10 else 1
                opp = 500 if seat == 0 else 501
                opts = "seed=1" if seat == 0 else "seed=2"
                scores = (
                    [10.0, 0.0]
                    if (is_cand and seat == 0)
                    else ([0.0, 10.0] if (is_cand and seat == 1) else ([0.0, 10.0] if seat == 0 else [10.0, 0.0]))
                )
                agents = [{"index": seat, "me": True}, {"index": 1 - seat, "me": False, "agent_id": opp}]
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 49}},
                    "log": {
                        "game_id": next(gid_seq),
                        "game_options": opts,
                        "scores": scores,
                        "agents": agents,
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        result, _ = self.store.run_paired_plan(
            jid, "impl", prod, plan_path, base, delay_seconds=0, send=fake_send
        )
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["mean_gain"], 1.0)
        self.assertEqual(
            [c == self.src.read_text() for _, c in submitted_codes],
            [False, True, True, False],
        )
        self.assertEqual(self.store.get(jid)["usage"]["games_used"], 4)


if __name__ == "__main__":
    unittest.main()
