"""Offline tests for the Phase 3.3 bounded single-ticket job runner."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from factory import job, paired, replay, tickets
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
        cohort_sha = "c" * 64
        with self.store.transaction() as db:
            cur = self.store._get(db, jid)
            cur["artifacts"]["strategy_check"] = {
                "verdict": "PASS",
                "binary_sha256": bin_sha,
                "source_sha256": src_sha,
            }
            cur["artifacts"]["preplay_plan"] = {
                "cohort_sha256": cohort_sha,
                "raw_sha256": "r" * 64,
                "rules": rules_tag,
                "candidate_sha256": src_sha,
                "baseline_sha256": "b" * 64,
                "pairs": [],
            }
            cur["artifacts"]["paired_evaluation"] = {
                "verdict": "PASS",
                "rules": rules_tag,
                "candidate_sha256": src_sha,
                "manifest_sha256": "m" * 64,
                "preplay_cohort_sha256": cohort_sha,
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
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [
                        {"name": "test_games_1m", "remaining": 10, "window_seconds": 60, "resets_in_seconds": 0},
                        {"name": "test_games_15m", "remaining": 20, "window_seconds": 900, "resets_in_seconds": 0},
                    ],
                    "limits": {"requests": {"remaining": 50}},
                }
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

    def test_preplay_plan_freeze_rejects_cohort_substitution(self):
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
            "min_pairs": 1,
            "min_gain": 0.25,
            "pairs": [
                {"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "scores": [0.0, 5.0]},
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
        gid_seq = iter([2001, 2002])

        def fake_send(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [
                        {"name": "test_games_1m", "remaining": 10, "window_seconds": 60, "resets_in_seconds": 0},
                        {"name": "test_games_15m", "remaining": 20, "window_seconds": 900, "resets_in_seconds": 0},
                    ],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                is_cand = payload["code"] == self.src.read_text()
                scores = [10.0, 0.0] if is_cand else [0.0, 10.0]
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 49}},
                    "log": {
                        "game_id": next(gid_seq),
                        "game_options": "seed=1",
                        "scores": scores,
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        result, _ = self.store.run_paired_plan(
            jid, "impl", prod, plan_path, base, delay_seconds=0, send=fake_send
        )
        self.assertEqual(result["verdict"], "PASS")
        saved = self.store.get(jid)
        self.assertIn("preplay_plan", saved["artifacts"])
        self.assertEqual(
            saved["artifacts"]["paired_evaluation"]["preplay_cohort_sha256"],
            saved["artifacts"]["preplay_plan"]["cohort_sha256"],
        )
        self.assertTrue(any(e["kind"] == "preplay_plan" for e in saved["events"]))

        swapped = dict(plan, pairs=[{"game_id": 99, "options": "seed=9", "seat": 0, "opponent": 500, "scores": [0.0, 5.0]}])
        swapped_path = self.root / "swapped.json"
        swapped_path.write_text(json.dumps(swapped))
        with self.assertRaisesRegex(job.JobError, "pre-play freeze"):
            self.store.run_paired_plan(jid, "impl", prod, swapped_path, base, delay_seconds=0, send=fake_send)
        with self.assertRaisesRegex(job.JobError, "pre-play freeze"):
            self.store.evaluate_paired(jid, "impl", prod, swapped_path)

    def test_run_paired_plan_check_limits_blocks_before_first_game(self):
        base = self.root / "base.cpp"
        base.write_text("int main(){return 2;}\n")
        j = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        plan_path = self.root / "plan.json"
        plan = {
            "rules": "Bronze:" + digest(b"rules-v1"),
            "baseline_sha256": digest(base.read_bytes()),
            "candidate_sha256": digest(self.src.read_bytes()),
            "min_pairs": 1,
            "min_gain": 0.25,
            "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "scores": [0.0, 5.0]}],
        }
        plan_path.write_text(json.dumps(plan))
        prod = SimpleNamespace(ID="demo-game", RUNS=self.root / "runs" / "demo")
        calls = []

        def low_limits(path, payload=None):
            calls.append(path)
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [
                        {"name": "test_games_1m", "remaining": 10, "window_seconds": 60, "resets_in_seconds": 0},
                        {"name": "test_games_15m", "remaining": 1, "window_seconds": 900, "resets_in_seconds": 120},
                    ],
                    "limits": {"requests": {"remaining": 50}},
                }
            raise AssertionError(f"Should not call {path}")

        with self.assertRaisesRegex(job.BudgetExceeded, "test_games_15m"):
            self.store.run_paired_plan(
                jid, "impl", prod, plan_path, base, delay_seconds=0, check_limits=True, send=low_limits
            )
        self.assertEqual(calls, ["/limits?puzzle=demo-game"])
        self.assertEqual(self.store.get(jid)["usage"]["games_reserved"], 0)
        self.assertNotIn("preplay_plan", self.store.get(jid)["artifacts"])

    def test_verify_candidate_sanitizer_catches_ub_and_blocks_approval(self):
        import subprocess

        ub_src = self.root / "ub.cpp"
        ub_src.write_text(
            "#include <iostream>\n"
            "#include <string>\n"
            "int main() {\n"
            "  std::string s;\n"
            "  if (!(std::cin >> s)) return 0;\n"
            "  int x = 2147483647;\n"
            "  volatile int y = 1;\n"
            "  if (x + y > 0) std::cout << \"OK\" << std::endl;\n"
            "  else std::cout << \"OK\" << std::endl;\n"
            "  return 0;\n"
            "}\n"
        )
        ub_bin = self.root / "ub_bin"
        subprocess.run(["g++", "-std=c++17", "-O2", str(ub_src), "-o", str(ub_bin)], check=True)
        j = self.store.start("T-001", "impl", base_sha="a" * 40)
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", ub_src, ub_bin)
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            LINES=1,
            FIRST_MS=1000,
            TURN_MS=100,
            strategy_cases=lambda: [("c0", "g\nt\n", "OK")],
            sequence=lambda: ("g\n", ["t\n"], ["OK"]),
            batches=lambda count, seed: [("g\n", ["t\n"] * count)],
            split_input=lambda data: ("g\n", "t\n"),
            check_action=lambda lines, turn, geometry: lines[0],
            parse_case=lambda case: ("g\nt\n", "OK"),
        )
        with self.assertRaisesRegex(job.JobError, "Sanitizer check failed"):
            self.store.verify_candidate(jid, "impl", product=prod, count=1, seed=1, sanitize=True)
        saved = self.store.get(jid)
        self.assertEqual(saved["artifacts"]["strategy_check"]["verdict"], "PASS")
        self.assertEqual(saved["artifacts"]["sanitizer_check"]["verdict"], "FAIL")
        with self.store.transaction() as db:
            row = self.store._get(db, jid)
            row["artifacts"]["paired_evaluation"] = {
                "verdict": "PASS",
                "candidate_sha256": row["artifacts"]["candidate_source_sha256"],
                "manifest_sha256": "m" * 64,
                "rules": "Bronze:r",
            }
            self.store._save(db, row)
        with self.assertRaisesRegex(job.JobError, "sanitizer"):
            self.store.record_review(jid, "reviewer", "approved", "Should be blocked")

    def test_verify_candidate_sanitizer_passes_clean_binary_and_allows_approval(self):
        import subprocess

        clean_src = self.root / "clean.cpp"
        clean_src.write_text(
            "#include <iostream>\n"
            "#include <string>\n"
            "int main() {\n"
            "  std::string g, t;\n"
            "  if (!(std::cin >> g >> t)) return 0;\n"
            "  std::cout << \"OK\" << std::endl;\n"
            "  while (std::cin >> t) {\n"
            "    std::cout << \"OK\" << std::endl;\n"
            "  }\n"
            "  return 0;\n"
            "}\n"
        )
        clean_bin = self.root / "clean_bin"
        subprocess.run(["g++", "-std=c++17", "-O2", str(clean_src), "-o", str(clean_bin)], check=True)
        j = self.store.start("T-001", "impl", base_sha="a" * 40)
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", clean_src, clean_bin)
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            LINES=1,
            FIRST_MS=1000,
            TURN_MS=100,
            strategy_cases=lambda: [("c0", "g\nt\n", "OK")],
            sequence=lambda: ("g\n", ["t\n"], ["OK"]),
            batches=lambda count, seed: [("g\n", ["t\n"] * count)],
            split_input=lambda data: ("g\n", "t\n"),
            check_action=lambda lines, turn, geometry: lines[0],
            parse_case=lambda case: ("g\nt\n", "OK"),
        )
        report = self.store.verify_candidate(jid, "impl", product=prod, count=1, seed=1, sanitize=True)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["sanitizer"]["verdict"], "PASS")
        saved = self.store.get(jid)
        self.assertEqual(saved["artifacts"]["sanitizer_check"]["verdict"], "PASS")
        with self.store.transaction() as db:
            row = self.store._get(db, jid)
            row["artifacts"]["preplay_plan"] = {
                "cohort_sha256": "c" * 64,
                "raw_sha256": "r" * 64,
                "rules": "Bronze:r",
                "candidate_sha256": row["artifacts"]["candidate_source_sha256"],
                "baseline_sha256": "b" * 64,
                "pairs": [],
            }
            row["artifacts"]["paired_evaluation"] = {
                "verdict": "PASS",
                "candidate_sha256": row["artifacts"]["candidate_source_sha256"],
                "manifest_sha256": "m" * 64,
                "preplay_cohort_sha256": "c" * 64,
                "rules": "Bronze:r",
            }
            self.store._save(db, row)
        reviewed = self.store.record_review(jid, "reviewer", "approved", "Clean sanitizer run")
        self.assertEqual(reviewed["artifacts"]["review"]["verdict"], "approved")

    def test_refreeze_preserves_preplay_and_binds_rules(self):
        base = self.root / "base.cpp"
        base.write_text("int main(){return 2;}\n")
        j = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        rules_v1 = "Bronze:" + digest(b"rules-v1")
        rules_v2 = "Silver:" + digest(b"rules-v2")
        plan_path = self.root / "plan.json"
        plan = {
            "rules": rules_v1,
            "baseline_sha256": digest(base.read_bytes()),
            "candidate_sha256": digest(self.src.read_bytes()),
            "min_pairs": 1,
            "min_gain": 0.25,
            "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "scores": [0.0, 5.0]}],
        }
        plan_path.write_text(json.dumps(plan))
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            summarize=lambda log, orig: {
                "game_id": log["game_id"],
                "scores": log["scores"],
                "turns": 10,
                "result": "won" if log["scores"][orig["seat"]] > log["scores"][1 - orig["seat"]] else "lost",
                "margin_change": 0,
            },
        )
        gid_seq = iter([3001, 3002])

        def fake_send(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [
                        {"name": "test_games_1m", "remaining": 10, "window_seconds": 60, "resets_in_seconds": 0},
                        {"name": "test_games_15m", "remaining": 20, "window_seconds": 900, "resets_in_seconds": 0},
                    ],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                is_cand = payload["code"] == self.src.read_text()
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 49}},
                    "log": {
                        "game_id": next(gid_seq),
                        "game_options": "seed=1",
                        "scores": [10.0, 0.0] if is_cand else [0.0, 10.0],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        self.store.run_paired_plan(jid, "impl", prod, plan_path, base, delay_seconds=0, send=fake_send)
        before = self.store.get(jid)["artifacts"]["preplay_plan"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        after = self.store.get(jid)["artifacts"]["preplay_plan"]
        self.assertEqual(before, after)

        silver_plan = dict(plan, rules=rules_v2)
        silver_path = self.root / "silver.json"
        silver_path.write_text(json.dumps(silver_plan))
        with self.assertRaisesRegex(job.JobError, "rules do not match pre-play freeze"):
            self.store.evaluate_paired(jid, "impl", prod, silver_path)

        # Approval without preplay_plan fails closed.
        j2 = self.store.start("T-001", "impl", base_sha="a" * 40) if False else None
        self.store.queue.create("demo", _ticket_spec("T-002"), "factory")
        jid2 = self.store.start("T-002", "impl", base_sha="a" * 40)["job_id"]
        self.store.freeze_candidate(jid2, "impl", self.src, self.bin)
        src_sha = digest(self.src.read_bytes())
        bin_sha = digest(self.bin.read_bytes())
        with self.store.transaction() as db:
            row = self.store._get(db, jid2)
            row["artifacts"]["strategy_check"] = {"verdict": "PASS", "source_sha256": src_sha, "binary_sha256": bin_sha}
            row["artifacts"]["paired_evaluation"] = {"verdict": "PASS", "candidate_sha256": src_sha, "manifest_sha256": "m" * 64, "rules": rules_v1}
            self.store._save(db, row)
        with self.assertRaisesRegex(job.JobError, "pre-play cohort freeze"):
            self.store.record_review(jid2, "reviewer", "approved", "no preplay")

    def test_sanitizer_compile_timeout_persists_fail_and_blocks_release(self):
        import subprocess

        j = self.store.start("T-001", "impl", base_sha="a" * 40)
        jid = j["job_id"]
        clean_src = self.root / "ok.cpp"
        clean_src.write_text(
            "#include <iostream>\n#include <string>\n"
            "int main(){ std::string g,t; if(!(std::cin>>g>>t)) return 0; std::cout<<\"OK\"<<std::endl; "
            "while(std::cin>>t) std::cout<<\"OK\"<<std::endl; }\n"
        )
        clean_bin = self.root / "ok_bin"
        subprocess.run(["g++", "-std=c++17", "-O2", str(clean_src), "-o", str(clean_bin)], check=True)
        self.store.freeze_candidate(jid, "impl", clean_src, clean_bin)
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            LINES=1,
            FIRST_MS=1000,
            TURN_MS=100,
            strategy_cases=lambda: [("c0", "g\nt\n", "OK")],
            sequence=lambda: ("g\n", ["t\n"], ["OK"]),
            batches=lambda count, seed: [("g\n", ["t\n"] * count)],
            split_input=lambda data: ("g\n", "t\n"),
            check_action=lambda lines, turn, geometry: lines[0],
            parse_case=lambda case: ("g\nt\n", "OK"),
        )
        with patch.object(job.subprocess, "run", side_effect=subprocess.TimeoutExpired("g++", 120)):
            with self.assertRaisesRegex(job.JobError, "Sanitizer check failed"):
                self.store.verify_candidate(jid, "impl", product=prod, count=1, seed=1, sanitize=True)
        saved = self.store.get(jid)
        self.assertEqual(saved["artifacts"]["sanitizer_check"]["verdict"], "FAIL")
        self.assertEqual(saved["artifacts"]["sanitizer_check"]["error"], "TimeoutExpired")
        with self.store.transaction() as db:
            row = self.store._get(db, jid)
            row["artifacts"]["preplay_plan"] = {
                "cohort_sha256": "c" * 64,
                "rules": "Bronze:r",
                "candidate_sha256": row["artifacts"]["candidate_source_sha256"],
            }
            row["artifacts"]["paired_evaluation"] = {
                "verdict": "PASS",
                "candidate_sha256": row["artifacts"]["candidate_source_sha256"],
                "manifest_sha256": "m" * 64,
                "preplay_cohort_sha256": "c" * 64,
                "rules": "Bronze:r",
            }
            self.store._save(db, row)
        with self.assertRaisesRegex(job.JobError, "sanitizer"):
            self.store.record_review(jid, "reviewer", "approved", "should fail")

    def test_release_revalidates_review_atomically_before_post(self):
        jid, _, _ = self._ready_job_for_release()
        product = SimpleNamespace(ID="demo-game")
        posts = []

        def fake_send(path, payload=None):
            if path == "/me":
                return {"user_id": 1}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1"}
            if path == "/limits?puzzle=demo-game":
                return {"submits": [{"remaining": 5}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/submissions" and payload is None:
                self.store.record_review(jid, "reviewer", "changes_requested", "Found regression")
                return {"submissions": [{"submission_id": 100}]}
            if path == "/puzzles/demo-game/submissions" and payload is not None:
                posts.append(payload)
                return {"submission_id": 101}
            raise AssertionError(path)

        with self.assertRaisesRegex(job.JobError, "independent approved review"):
            self.store.release(jid, "impl", product, authorized=True, send=fake_send)
        self.assertEqual(posts, [])
        self.assertEqual(self.store.get(jid)["usage"]["submits_reserved"], 0)

    def test_run_paired_plan_stops_on_returned_short_window_exhaustion(self):
        base = self.root / "base.cpp"
        base.write_text("int main(){return 2;}\n")
        j = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        plan_path = self.root / "plan.json"
        plan = {
            "rules": "Bronze:" + digest(b"rules-v1"),
            "baseline_sha256": digest(base.read_bytes()),
            "candidate_sha256": digest(self.src.read_bytes()),
            "min_pairs": 1,
            "min_gain": 0.25,
            "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "scores": [0.0, 5.0]}],
        }
        plan_path.write_text(json.dumps(plan))
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            summarize=lambda log, orig: {
                "game_id": log["game_id"],
                "scores": log["scores"],
                "turns": 10,
                "result": "won",
                "margin_change": 0,
            },
        )
        post_count = 0

        def fake_send(path, payload=None):
            nonlocal post_count
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [
                        {"name": "test_games_1m", "remaining": 1, "window_seconds": 60, "resets_in_seconds": 30},
                        {"name": "test_games_15m", "remaining": 10, "window_seconds": 900, "resets_in_seconds": 0},
                    ],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                post_count += 1
                return {
                    "status": "done",
                    "limits": {
                        "requests": {"remaining": 48},
                        "test_games_1m": {"remaining": 0, "window_seconds": 60, "resets_in_seconds": 45},
                    },
                    "log": {
                        "game_id": 4001,
                        "game_options": "seed=1",
                        "scores": [10.0, 0.0],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        with self.assertRaisesRegex(job.BudgetExceeded, "test_games_1m"):
            self.store.run_paired_plan(jid, "impl", prod, plan_path, base, delay_seconds=0, send=fake_send)
        self.assertEqual(post_count, 1)
        self.assertEqual(self.store.get(jid)["usage"]["games_reserved"], 1)

    def test_verify_candidate_sanitizer_supports_binary_pinned_holdout(self):
        import subprocess

        clean_src = self.root / "h_clean.cpp"
        clean_src.write_text(
            "#include <iostream>\n#include <string>\n"
            "int main(){ std::string g,t; if(!(std::cin>>g>>t)) return 0; std::cout<<\"OK\"<<std::endl; "
            "while(std::cin>>t) std::cout<<\"OK\"<<std::endl; }\n"
        )
        clean_bin = self.root / "h_clean_bin"
        subprocess.run(["g++", "-std=c++17", "-O2", str(clean_src), "-o", str(clean_bin)], check=True)
        holdout_path = self.root / "holdout.json"
        holdout_path.write_text(
            json.dumps(
                {
                    "candidate_sha256": digest(clean_bin.read_bytes()),
                    "cases": [{"input": "g\nt\n", "expected": ["OK"]}],
                }
            )
        )
        j = self.store.start("T-001", "impl", base_sha="a" * 40)
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", clean_src, clean_bin)
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            LINES=1,
            FIRST_MS=1000,
            TURN_MS=100,
            strategy_cases=lambda: [("c0", "g\nt\n", "OK")],
            sequence=lambda: ("g\n", ["t\n"], ["OK"]),
            batches=lambda count, seed: [("g\n", ["t\n"] * count)],
            split_input=lambda data: ("g\n", "t\n"),
            check_action=lambda lines, turn, geometry: lines[0],
            parse_case=lambda case: (case["input"], case["expected"][0]),
        )
        report = self.store.verify_candidate(
            jid, "impl", product=prod, count=1, seed=1, holdout=holdout_path, sanitize=True
        )
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["sanitizer"]["verdict"], "PASS")
        self.assertEqual(
            report["sanitizer"]["holdout"]["pinned_sha256"], digest(clean_bin.read_bytes())
        )

    def test_prepopulated_plan_direct_eval_and_foreign_report_rejected(self):
        base = self.root / "base.cpp"
        base.write_text("int main(){return 2;}\n")
        j = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        rules_v1 = "Bronze:" + digest(b"rules-v1")
        fake_report = self.root / "foreign.json"
        fake_report.write_text(
            json.dumps(
                {
                    "kind": "test-game",
                    "product": "demo-game",
                    "rules": rules_v1,
                    "language": "C++",
                    "sha256": digest(base.read_bytes()),
                    "original": {"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500},
                    "response": {
                        "status": "done",
                        "log": {
                            "game_id": 9001,
                            "game_options": "seed=1",
                            "scores": [0, 10],
                            "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                            "frames": [{"frame": 0}],
                        },
                    },
                }
            )
        )
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            summarize=lambda log, orig: {
                "game_id": log["game_id"],
                "scores": log["scores"],
                "turns": 10,
                "result": "lost",
                "margin_change": 0,
            },
        )
        prepop = {
            "rules": rules_v1,
            "baseline_sha256": digest(base.read_bytes()),
            "candidate_sha256": digest(self.src.read_bytes()),
            "min_pairs": 1,
            "min_gain": 0.25,
            "pairs": [
                {
                    "game_id": 10,
                    "options": "seed=1",
                    "seat": 0,
                    "opponent": 500,
                    "baseline": str(fake_report),
                }
            ],
        }
        prepop_path = self.root / "prepop.json"
        prepop_path.write_text(json.dumps(prepop))
        with self.assertRaisesRegex(job.JobError, "pre-populated"):
            self.store.run_paired_plan(jid, "impl", prod, prepop_path, base, delay_seconds=0)
        with self.assertRaisesRegex(job.JobError, "pre-play cohort freeze"):
            self.store.evaluate_paired(jid, "impl", prod, prepop_path)

        # Even with a recorded pre-play freeze, a foreign report without job provenance is rejected.
        with self.store.transaction() as db:
            row = self.store._get(db, jid)
            row["artifacts"]["preplay_plan"] = {
                "cohort_sha256": job._cohort_digest(prepop),
                "rules": rules_v1,
                "candidate_sha256": digest(self.src.read_bytes()),
            }
            self.store._save(db, row)
        with self.assertRaisesRegex(job.JobError, "provenance"):
            self.store.evaluate_paired(jid, "impl", prod, prepop_path)

    def test_candidate_switch_restores_failed_sanitizer_and_preserves_implementer(self):
        import subprocess

        src_a = self.root / "a.cpp"
        bin_a = self.root / "a_bin"
        src_b = self.root / "b.cpp"
        bin_b = self.root / "b_bin"
        src_a.write_text(
            "#include <iostream>\n#include <string>\n"
            "int main(){ std::string g,t; if(!(std::cin>>g>>t)) return 0; std::cout<<\"OK\"<<std::endl; "
            "while(std::cin>>t) std::cout<<\"OK\"<<std::endl; }\n"
        )
        src_b.write_text("int main(){return 1;}\n")
        subprocess.run(["g++", "-std=c++17", "-O2", str(src_a), "-o", str(bin_a)], check=True)
        bin_b.write_bytes(b"BIN-B")
        j = self.store.start("T-001", "implA", base_sha="a" * 40)
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "implA", src_a, bin_a)
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            LINES=1,
            FIRST_MS=1000,
            TURN_MS=100,
            strategy_cases=lambda: [("c0", "g\nt\n", "OK")],
            sequence=lambda: ("g\n", ["t\n"], ["OK"]),
            batches=lambda count, seed: [("g\n", ["t\n"] * count)],
            split_input=lambda data: ("g\n", "t\n"),
            check_action=lambda lines, turn, geometry: lines[0],
            parse_case=lambda case: ("g\nt\n", "OK"),
        )
        with patch.object(job.subprocess, "run", side_effect=subprocess.TimeoutExpired("g++", 120)):
            with self.assertRaisesRegex(job.JobError, "Sanitizer check failed"):
                self.store.verify_candidate(jid, "implA", product=prod, count=1, seed=1, sanitize=True)

        # Switching A -> B -> A must restore A's failed sanitizer_check.
        self.store.freeze_candidate(jid, "implA", src_b, bin_b)
        self.assertNotIn("sanitizer_check", self.store.get(jid)["artifacts"])
        self.store.freeze_candidate(jid, "implA", src_a, bin_a)
        self.assertEqual(self.store.get(jid)["artifacts"]["sanitizer_check"]["verdict"], "FAIL")

        # Lease transfer + identical refreeze by coord must NOT allow implA to self-approve.
        self.store.resume(jid, "coord", now=time.time() + 400)
        self.store.freeze_candidate(jid, "coord", src_a, bin_a)
        saved = self.store.get(jid)
        self.assertEqual(saved["artifacts"]["frozen_by"], "implA")
        self.assertIn("implA", saved["artifacts"]["implementers"])
        with self.assertRaisesRegex(job.JobError, "Independent reviewer"):
            self.store.record_review(jid, "implA", "rejected", "self review attempt")

    def test_failed_strategy_rerun_overwrites_prior_pass(self):
        jid, _, _ = self._ready_job_for_release()
        bad_prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            LINES=1,
            FIRST_MS=1000,
            TURN_MS=100,
            strategy_cases=lambda: [("c0", "g\nt\n", "OK")],
            sequence=lambda: ("g\n", ["t\n"], ["OK"]),
            batches=lambda count, seed: [("g\n", ["t\n"] * count)],
            split_input=lambda data: ("g\n", "t\n"),
            check_action=lambda lines, turn, geometry: lines[0],
            parse_case=lambda case: ("g\nt\n", "OK"),
        )
        with patch.object(job.checks, "check", side_effect=ValueError("strategy regression")):
            with self.assertRaisesRegex(ValueError, "strategy regression"):
                self.store.verify_candidate(jid, "impl", product=bad_prod, count=1, seed=1)
        self.assertEqual(self.store.get(jid)["artifacts"]["strategy_check"]["verdict"], "FAIL")
        with self.assertRaisesRegex(job.JobError, "strategy verification"):
            self.store.release(jid, "impl", bad_prod, authorized=True, dry_run=True)

    def test_invalid_plan_stale_rules_and_list_limits_handling(self):
        base = self.root / "base.cpp"
        base.write_text("int main(){return 2;}\n")
        j = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            summarize=lambda log, orig: {
                "game_id": log["game_id"],
                "scores": log["scores"],
                "turns": 10,
                "result": "won",
                "margin_change": 0,
            },
        )
        rules_v1 = "Bronze:" + digest(b"rules-v1")
        rules_v2 = "Silver:" + digest(b"rules-v2")

        def silver_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Silver", "statement": "rules-v2", "limits": {"requests": {"remaining": 50}}}
            raise AssertionError(path)

        stale_plan = self.root / "stale.json"
        stale_plan.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "do not match live rules"):
            self.store.run_paired_plan(jid, "impl", prod, stale_plan, base, delay_seconds=0, send=silver_api)
        self.assertEqual(self.store.get(jid)["usage"]["games_reserved"], 0)
        self.assertNotIn("preplay_plan", self.store.get(jid)["artifacts"])

        # Invalid min_gain=0 fails before freezing or reserving games.
        bad_gain = self.root / "bad_gain.json"
        bad_gain.write_text(
            json.dumps(
                {
                    "rules": rules_v2,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "Invalid paired plan"):
            self.store.run_paired_plan(jid, "impl", prod, bad_gain, base, delay_seconds=0, send=silver_api)
        self.assertEqual(self.store.get(jid)["usage"]["games_reserved"], 0)
        self.assertNotIn("preplay_plan", self.store.get(jid)["artifacts"])

        # List-shaped limits returned from /test-games must not crash replay.test_game.
        valid_plan = self.root / "list_lim.json"
        valid_plan.write_text(
            json.dumps(
                {
                    "rules": rules_v2,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )

        def list_limits_api(path, payload=None):
            if path == "/puzzles/demo-game":
                return {"league": "Silver", "statement": "rules-v2", "limits": {"requests": {"remaining": 50}}}
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "done",
                    "limits": {
                        "requests": {"remaining": 48},
                        "test_games": [{"name": "test_games_1m", "remaining": 0, "window_seconds": 60}],
                    },
                    "log": {
                        "game_id": 5001,
                        "game_options": "seed=1",
                        "scores": [10.0, 0.0],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        with self.assertRaisesRegex(job.BudgetExceeded, "test_games_1m"):
            self.store.run_paired_plan(jid, "impl", prod, valid_plan, base, delay_seconds=0, send=list_limits_api)
        self.assertEqual(self.store.get(jid)["state"], "running")
        self.assertEqual(self.store.get(jid)["usage"]["games_used"], 1)

    def test_round3_freeze_provenance_verify_fence_and_preflight_guards(self):
        import threading
        from factory import replay

        base = self.root / "r3_base.cpp"
        base.write_text("int main(){return 2;}\n")
        rules_v1 = "Bronze:" + digest(b"rules-v1")
        rules_v2 = "Silver:" + digest(b"rules-v2")
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            LINES=1,
            FIRST_MS=1000,
            TURN_MS=100,
            strategy_cases=lambda: [("c0", "g\nt\n", "OK")],
            sequence=lambda: ("g\n", ["t\n"], ["OK"]),
            batches=lambda count, seed: [("g\n", ["t\n"] * count)],
            split_input=lambda data: ("g\n", "t\n"),
            check_action=lambda lines, turn, geometry: lines[0],
            parse_case=lambda case: ("g\nt\n", "OK"),
            summarize=lambda log, orig: {
                "game_id": log["game_id"],
                "scores": log["scores"],
                "turns": 10,
                "result": "won",
                "margin_change": 0,
            },
        )

        # 1. Pre-collected run_test_game reports cannot satisfy provenance after a later freeze.
        j1 = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid1 = j1["job_id"]
        self.store.freeze_candidate(jid1, "impl", self.src, self.bin)
        gid_seq = iter([6001, 6002, 6003, 6004, 6005, 6006])

        def ok_api(path, payload=None):
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game/test-games":
                is_cand = payload["code"] == self.src.read_text()
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 48}},
                    "log": {
                        "game_id": next(gid_seq),
                        "game_options": "seed=1",
                        "scores": [10, 0] if is_cand else [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        tgt = {"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "scores": [0, 5]}
        rb = self.store.run_test_game(jid1, "impl", prod, tgt, "baseline", base, send=ok_api)
        rc = self.store.run_test_game(jid1, "impl", prod, tgt, "candidate", self.src, send=ok_api)
        plan_obj = {
            "rules": rules_v1,
            "baseline_sha256": digest(base.read_bytes()),
            "candidate_sha256": digest(self.src.read_bytes()),
            "min_pairs": 1,
            "min_gain": 0.25,
            "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
        }
        empty_plan = self.root / "empty_plan.json"
        empty_plan.write_text(json.dumps(plan_obj))
        with self.assertRaises(job.Conflict):
            self.store.run_paired_plan(jid1, "impl", prod, empty_plan, base, delay_seconds=0, send=ok_api)
        plan_obj["pairs"][0]["baseline"] = rb["report_path"]
        plan_obj["pairs"][0]["candidate"] = rc["report_path"]
        empty_plan.write_text(json.dumps(plan_obj))
        with self.assertRaisesRegex(job.JobError, "provenance"):
            self.store.evaluate_paired(jid1, "impl", prod, empty_plan)

        # 2. Tampering a real report's score to -1 fails provenance BEFORE returning FAIL.
        self.store.queue.create("demo", _ticket_spec("T-003"), "factory")
        j2 = self.store.start("T-003", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid2 = j2["job_id"]
        self.store.freeze_candidate(jid2, "impl", self.src, self.bin)
        p2 = self.root / "p2.json"
        p2.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        self.store.run_paired_plan(jid2, "impl", prod, p2, base, delay_seconds=0, send=ok_api)
        saved_p2 = json.loads(p2.read_text())
        cand_rep = Path(saved_p2["pairs"][0]["candidate"])
        rep_data = json.loads(cand_rep.read_text())
        rep_data["response"]["log"]["scores"][0] = -1
        cand_rep.write_text(json.dumps(rep_data))
        with self.assertRaisesRegex(job.JobError, "provenance digest"):
            self.store.evaluate_paired(jid2, "impl", prod, p2)

        # 3. Concurrent stale verification cannot overwrite a newer FAIL.
        first_entered = threading.Event()
        release_first = threading.Event()

        def controlled_check(product, candidate, mode, count, seed, holdout=None, **kw):
            if count == 11:
                first_entered.set()
                release_first.wait(timeout=2)
                return {"verdict": "PASS", "candidate": {"sha256": digest(Path(candidate).read_bytes())}}
            raise ValueError("newer run failed")

        errors = []
        with patch.object(job.checks, "check", side_effect=controlled_check):
            def run_old():
                try:
                    self.store.verify_candidate(jid2, "impl", product=prod, count=11, seed=1)
                except job.Conflict as exc:
                    errors.append(str(exc))

            t = threading.Thread(target=run_old)
            t.start()
            first_entered.wait(timeout=2)
            with self.assertRaisesRegex(ValueError, "newer run failed"):
                self.store.verify_candidate(jid2, "impl", product=prod, count=12, seed=1)
            release_first.set()
            t.join()
        self.assertEqual(self.store.get(jid2)["artifacts"]["strategy_check"]["verdict"], "FAIL")
        self.assertTrue(any("superseded" in e for e in errors))

        # 4. Infeasible plan (pairs < min_pairs) and mid-plan rules flip reserve zero games.
        self.store.queue.create("demo", _ticket_spec("T-004"), "factory")
        j3 = self.store.start("T-004", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid3 = j3["job_id"]
        self.store.freeze_candidate(jid3, "impl", self.src, self.bin)
        infeas = self.root / "infeas.json"
        infeas.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 2,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "fewer than min_pairs"):
            self.store.run_paired_plan(jid3, "impl", prod, infeas, base, delay_seconds=0, send=ok_api)
        self.assertEqual(self.store.get(jid3)["usage"]["games_reserved"], 0)

        puzz_calls = 0

        def flip_api(path, payload=None):
            nonlocal puzz_calls
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                puzz_calls += 1
                if puzz_calls == 1:
                    return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
                return {"league": "Silver", "statement": "rules-v2", "limits": {"requests": {"remaining": 50}}}
            raise AssertionError(path)

        valid_p = self.root / "flip.json"
        valid_p.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "Rules changed"):
            self.store.run_paired_plan(jid3, "impl", prod, valid_p, base, delay_seconds=0, send=flip_api)
        self.assertEqual(self.store.get(jid3)["usage"]["games_reserved"], 0)

        # 5. List-shaped requests quota stops replay.test_game polling immediately.
        poll_calls = []

        def list_req_send(path, payload=None):
            poll_calls.append(path)
            return {
                "status": "running",
                "test_game_id": 77,
                "limits": {"requests": [{"name": "requests_1m", "remaining": 0}]},
            }

        with self.assertRaisesRegex(RuntimeError, "Stopped polling"):
            replay.test_game(prod, {"language": "C++", "code": "", "replay_game_id": 1}, send=list_req_send)
        self.assertEqual(poll_calls, ["/puzzles/demo-game/test-games"])
        for unknown_limits in (
            {"requests": []},
            {},
            {"requests": [{"remaining": 10}, {}]},
            {"requests": [{"remaining": 10}, {"remaining": "0"}]},
        ):
            unknown_calls = []

            def unknown_req_send(path, payload=None, lim=unknown_limits):
                unknown_calls.append(path)
                return {"status": "running", "test_game_id": 78, "limits": lim}

            with self.assertRaisesRegex(RuntimeError, "Stopped polling"):
                replay.test_game(prod, {"language": "C++", "code": "", "replay_game_id": 1}, send=unknown_req_send)
            self.assertEqual(unknown_calls, ["/puzzles/demo-game/test-games"])

    def test_round4_provenance_api_inmemory_digest_fault_and_quotas(self):
        from products.code_royale import adapter as cr_adapter

        base = self.root / "r4_base.cpp"
        base.write_text("int main(){return 2;}\n")
        rules_v1 = "Bronze:" + digest(b"rules-v1")
        prod = SimpleNamespace(
            ID="demo-game",
            RUNS=self.root / "runs" / "demo",
            summarize=lambda log, orig: {
                "game_id": log["game_id"],
                "scores": log["scores"],
                "turns": 10,
                "result": "won" if log["scores"][orig["seat"]] > log["scores"][1 - orig["seat"]] else "lost",
                "margin_change": 0,
            },
        )

        # 1. complete_external and reserve_external enforce dict inputs and provenance field guards.
        j1 = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_games": 6})
        jid1 = j1["job_id"]
        self.store.freeze_candidate(jid1, "impl", self.src, self.bin)
        tgt = {"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "scores": [0, 5]}
        with self.assertRaisesRegex(job.JobError, "must be a dict"):
            self.store.reserve_external(
                jid1, "impl", "test_game", f"{jid1}:nondict", [("provenance_verified", True)]
            )
        for bad_payload in (
            {"target": tgt, "role": "baseline", "source_sha256": digest(base.read_bytes()), "provenance_verified": True},
            {"target": tgt, "role": "baseline", "source_sha256": digest(base.read_bytes()), "report_sha256": "a" * 64},
        ):
            with self.assertRaisesRegex(job.JobError, "server-verified provenance"):
                self.store.reserve_external(jid1, "impl", "test_game", f"{jid1}:badprov", bad_payload)
        op_id = self.store.reserve_external(
            jid1, "impl", "test_game", f"{jid1}:raw1", {"target": tgt, "role": "baseline", "source_sha256": digest(base.read_bytes())}
        )
        with self.assertRaisesRegex(job.JobError, "must be a dict"):
            self.store.complete_external(
                jid1,
                "impl",
                op_id,
                "completed",
                [("provenance_verified", True), ("report_sha256", "a" * 64)],
            )
        for bad_key in ("report_sha256", "cohort_sha256", "provenance_verified"):
            with self.assertRaisesRegex(job.JobError, "reserved provenance"):
                self.store.complete_external(jid1, "impl", op_id, "completed", {bad_key: "forged"})
        self.store.complete_external(jid1, "impl", op_id, "failed", {"error": "cancelled"})
        with self.assertRaisesRegex(job.JobError, "pre-play cohort freeze"):
            self.store.reserve_external(
                jid1,
                "impl",
                "test_game",
                f"{jid1}:badcohort",
                {
                    "target": tgt,
                    "role": "baseline",
                    "source_sha256": digest(base.read_bytes()),
                    "cohort_sha256": "c" * 64,
                },
            )

        # 2. Replacing a saved report immediately after save_report_with_digest cannot forge provenance.
        self.store.queue.create("demo", _ticket_spec("T-005"), "factory")
        j2 = self.store.start("T-005", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid2 = j2["job_id"]
        self.store.freeze_candidate(jid2, "impl", self.src, self.bin)
        gid_seq = iter([7001, 7002])

        def loss_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 48}},
                    "log": {
                        "game_id": next(gid_seq),
                        "game_options": "seed=1",
                        "scores": [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        orig_save = job.save_report_with_digest

        def tamper_after_save(directory, name, report):
            path, sha = orig_save(directory, name, report)
            if name == "replay" and report.get("sha256") == digest(self.src.read_bytes()):
                mutated = json.loads(path.read_text())
                mutated["response"]["log"]["scores"] = [10, 0]
                path.write_text(json.dumps(mutated))
            return path, sha

        p2 = self.root / "r4_p2.json"
        p2.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with patch.object(job, "save_report_with_digest", side_effect=tamper_after_save):
            with self.assertRaisesRegex(job.JobError, "provenance digest"):
                self.store.run_paired_plan(jid2, "impl", prod, p2, base, delay_seconds=0, send=loss_api)

        # 3. Transient report swap between provenance check and paired.evaluate cannot alter PASS.
        self.store.queue.create("demo", _ticket_spec("T-006"), "factory")
        j3 = self.store.start("T-006", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid3 = j3["job_id"]
        self.store.freeze_candidate(jid3, "impl", self.src, self.bin)
        gid_seq3 = iter([7101, 7102])

        def win_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                is_cand = payload["code"] == self.src.read_text()
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 48}},
                    "log": {
                        "game_id": next(gid_seq3),
                        "game_options": "seed=1",
                        "scores": [10, 0] if is_cand else [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        p3 = self.root / "r4_p3.json"
        p3.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        res3, _ = self.store.run_paired_plan(jid3, "impl", prod, p3, base, delay_seconds=0, send=win_api)
        self.assertEqual(res3["verdict"], "PASS")
        cand_rep_path = Path(json.loads(p3.read_text())["pairs"][0]["candidate"])
        orig_read_bytes = Path.read_bytes
        reads = {"cand": 0}

        def transient_swap(self_path):
            data = orig_read_bytes(self_path)
            if self_path == cand_rep_path:
                reads["cand"] += 1
                if reads["cand"] == 2:
                    mutated = json.loads(data)
                    mutated["response"]["log"]["scores"][0] = -1
                    return json.dumps(mutated).encode("utf-8")
            return data

        with patch.object(Path, "read_bytes", transient_swap):
            res3b, _ = self.store.evaluate_paired(jid3, "impl", prod, p3)
        self.assertEqual(res3b["verdict"], "PASS")
        self.assertEqual(reads["cand"], 1)

        # 4. Real Code Royale candidate -1 fault completes cleanly and yields paired FAIL.
        self.store.queue.create("demo", _ticket_spec("T-007"), "factory")
        j4 = self.store.start("T-007", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid4 = j4["job_id"]
        self.store.freeze_candidate(jid4, "impl", self.src, self.bin)
        cr_prod = SimpleNamespace(ID=cr_adapter.ID, RUNS=self.root / "runs" / "cr", summarize=cr_adapter.summarize)
        gid_seq4 = iter([7201, 7202])

        def fault_api(path, payload=None):
            if path == "/limits?puzzle=code-royale":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/code-royale/test-games":
                is_cand = payload["code"] == self.src.read_text()
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 48}},
                    "log": {
                        "game_id": next(gid_seq4),
                        "game_options": "seed=1",
                        "scores": [-1, 10] if is_cand else [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [
                            {"frame": 0},
                            {"frame": 1, "agent": 0, "stdout": "WAIT\nTRAIN", **({"error": "timeout"} if is_cand else {})},
                            {"frame": 2, "agent": 1, "stdout": "WAIT\nTRAIN"},
                        ],
                    },
                }
            raise AssertionError(path)

        p4 = self.root / "r4_p4.json"
        p4.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        res4, _ = self.store.run_paired_plan(jid4, "impl", cr_prod, p4, base, delay_seconds=0, send=fault_api)
        self.assertEqual(res4["verdict"], "FAIL")
        self.assertEqual(self.store.get(jid4)["state"], "running")
        self.assertEqual(self.store.get(jid4)["external_ops"][-1]["state"], "completed")

        # 5. Mutating source during /limits fails BEFORE freezing or reserving any game.
        self.store.queue.create("demo", _ticket_spec("T-008"), "factory")
        j5 = self.store.start("T-008", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid5 = j5["job_id"]
        mut_base = self.root / "r4_mut_base.cpp"
        mut_base.write_text("int main(){return 3;}\n")
        self.store.freeze_candidate(jid5, "impl", self.src, self.bin)

        def mutate_on_limits(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                mut_base.write_text("int main(){return 999;}\n")
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            raise AssertionError(path)

        p5 = self.root / "r4_p5.json"
        p5.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(mut_base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "Baseline source changed"):
            self.store.run_paired_plan(jid5, "impl", prod, p5, mut_base, delay_seconds=0, send=mutate_on_limits)
        self.assertEqual(self.store.get(jid5)["usage"]["games_reserved"], 0)
        self.assertNotIn("preplay_plan", self.store.get(jid5)["artifacts"])

        # 6. List-shaped requests quota [0, 12] stops before the next game.
        def list_req_zero(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": [{"remaining": 50}, {"remaining": 40}]},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": [{"remaining": 50}]}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "done",
                    "limits": {"requests": [{"remaining": 0}, {"remaining": 12}]},
                    "log": {
                        "game_id": 7301,
                        "game_options": "seed=1",
                        "scores": [10, 0],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        p6 = self.root / "r4_p6.json"
        p6.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.BudgetExceeded, "request quota too low"):
            self.store.run_paired_plan(jid5, "impl", prod, p6, base, delay_seconds=0, send=list_req_zero)
        self.assertEqual(self.store.get(jid5)["usage"]["games_used"], 1)

        # 7. Mutating candidate during baseline's /puzzles call aborts before reserving baseline.
        self.store.queue.create("demo", _ticket_spec("T-009"), "factory")
        cand7 = self.root / "r5_cand7.cpp"
        cand7.write_text("int main(){return 7;}\n")
        j7 = self.store.start("T-009", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid7 = j7["job_id"]
        self.store.freeze_candidate(jid7, "impl", cand7, self.bin)
        puz_calls7 = {"n": 0}

        def mut_cand_on_base(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                puz_calls7["n"] += 1
                if puz_calls7["n"] == 2:
                    cand7.write_text("int main(){return 777;}\n")
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            raise AssertionError(path)

        p7 = self.root / "r5_p7.json"
        p7.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(cand7.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "Frozen candidate source changed on disk before reservation"):
            self.store.run_paired_plan(jid7, "impl", prod, p7, base, delay_seconds=0, send=mut_cand_on_base)
        self.assertEqual(self.store.get(jid7)["usage"]["games_reserved"], 0)

        # 8. Mutating baseline during candidate's /puzzles call aborts before reserving candidate.
        self.store.queue.create("demo", _ticket_spec("T-010"), "factory")
        base8 = self.root / "r5_base8.cpp"
        base8.write_text("int main(){return 8;}\n")
        j8 = self.store.start("T-010", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid8 = j8["job_id"]
        self.store.freeze_candidate(jid8, "impl", self.src, self.bin)
        puz_calls8 = {"n": 0}

        def mut_base_on_cand(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                puz_calls8["n"] += 1
                if puz_calls8["n"] == 3:
                    base8.write_text("int main(){return 888;}\n")
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 48}},
                    "log": {
                        "game_id": 7401,
                        "game_options": "seed=1",
                        "scores": [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        p8 = self.root / "r5_p8.json"
        p8.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base8.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "Baseline source changed on disk before reservation"):
            self.store.run_paired_plan(jid8, "impl", prod, p8, base8, delay_seconds=0, send=mut_base_on_cand)
        self.assertEqual(self.store.get(jid8)["usage"]["games_reserved"], 1)

        # 9. Re-freezing another candidate during initial /puzzles call aborts before recording preplay_plan.
        self.store.queue.create("demo", _ticket_spec("T-011"), "factory")
        cand9b = self.root / "r5_cand9b.cpp"
        cand9b.write_text("int main(){return 902;}\n")
        j9 = self.store.start("T-011", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid9 = j9["job_id"]
        self.store.freeze_candidate(jid9, "impl", self.src, self.bin)

        def refreeze_on_puzzle(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                self.store.freeze_candidate(jid9, "impl", cand9b, self.bin)
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            raise AssertionError(path)

        p9 = self.root / "r5_p9.json"
        p9.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "Frozen candidate changed"):
            self.store.run_paired_plan(jid9, "impl", prod, p9, base, delay_seconds=0, send=refreeze_on_puzzle)
        self.assertEqual(self.store.get(jid9)["usage"]["games_reserved"], 0)
        self.assertNotIn("preplay_plan", self.store.get(jid9)["artifacts"])

        # 10. Completed candidate replay with agent error frame and missing scores yields paired FAIL cleanly.
        self.store.queue.create("demo", _ticket_spec("T-012"), "factory")
        j10 = self.store.start("T-012", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid10 = j10["job_id"]
        self.store.freeze_candidate(jid10, "impl", self.src, self.bin)
        gid_seq10 = iter([7501, 7502])

        def err_no_scores_api(path, payload=None):
            if path == "/limits?puzzle=code-royale":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/code-royale":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/code-royale/test-games":
                is_cand = payload["code"] == self.src.read_text()
                log = {
                    "game_id": next(gid_seq10),
                    "game_options": "seed=1",
                    "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                    "frames": (
                        [{"frame": 0}, {"frame": 1, "agent": 0, "error": "timeout"}]
                        if is_cand
                        else [
                            {"frame": 0},
                            {"frame": 1, "agent": 0, "stdout": "WAIT\nTRAIN"},
                            {"frame": 2, "agent": 1, "stdout": "WAIT\nTRAIN"},
                        ]
                    ),
                }
                if not is_cand:
                    log["scores"] = [0, 10]
                return {"status": "done", "limits": {"requests": {"remaining": 48}}, "log": log}
            raise AssertionError(path)

        p10 = self.root / "r5_p10.json"
        p10.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        res10, _ = self.store.run_paired_plan(jid10, "impl", cr_prod, p10, base, delay_seconds=0, send=err_no_scores_api)
        self.assertEqual(res10["verdict"], "FAIL")
        self.assertEqual(self.store.get(jid10)["state"], "running")
        self.assertEqual(self.store.get(jid10)["external_ops"][-1]["state"], "completed")

        # 11. Refreezing identical bytes at a second path then modifying it aborts before reserving.
        self.store.queue.create("demo", _ticket_spec("T-013"), "factory")
        cand11a = self.root / "r6_cand11a.cpp"
        cand11b = self.root / "r6_cand11b.cpp"
        cand_code11 = "int main(){return 11;}\n"
        cand11a.write_text(cand_code11)
        cand11b.write_text(cand_code11)
        j11 = self.store.start("T-013", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid11 = j11["job_id"]
        self.store.freeze_candidate(jid11, "impl", cand11a, self.bin)
        puz_calls11 = {"n": 0}

        def refreeze_and_mutate_path(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                puz_calls11["n"] += 1
                if puz_calls11["n"] == 2:
                    self.store.freeze_candidate(jid11, "impl", cand11b, self.bin)
                    cand11b.write_text("int main(){return 9999;}\n")
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            raise AssertionError(path)

        p11 = self.root / "r6_p11.json"
        p11.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(cand11a.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "Frozen candidate source changed"):
            self.store.run_paired_plan(jid11, "impl", prod, p11, base, delay_seconds=0, send=refreeze_and_mutate_path)
        self.assertEqual(self.store.get(jid11)["usage"]["games_reserved"], 0)

        # 12. Malformed agent:false error frame does not match seat 0 via bool==int equality.
        bool_log = {
            "game_id": 7601,
            "game_options": "seed=1",
            "scores": [10, 0],
            "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
            "frames": [{"frame": 0}, {"frame": 1, "agent": False, "error": "malformed"}],
        }
        self.assertFalse(replay.is_candidate_fault(bool_log, 0))
        bool_cand_rep = self.root / "r6_bool_cand.json"
        bool_cand_rep.write_text(
            json.dumps(
                {
                    "kind": "test-game",
                    "product": cr_prod.ID,
                    "rules": rules_v1,
                    "language": "C++",
                    "sha256": digest(self.src.read_bytes()),
                    "original": {"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500},
                    "response": {"status": "done", "log": bool_log},
                }
            )
        )
        bool_ev = paired.evaluate(
            cr_prod,
            {
                "rules": rules_v1,
                "baseline_sha256": digest(base.read_bytes()),
                "candidate_sha256": digest(self.src.read_bytes()),
                "min_pairs": 1,
                "min_gain": 0.25,
                "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "candidate": str(bool_cand_rep)}],
            },
        )
        self.assertEqual(bool_ev["verdict"], "INCONCLUSIVE")

        # 13. Missing or malformed request quota on /puzzles fails before reserving any game.
        self.store.queue.create("demo", _ticket_spec("T-014"), "factory")
        j13 = self.store.start("T-014", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid13 = j13["job_id"]
        self.store.freeze_candidate(jid13, "impl", self.src, self.bin)
        for bad_limits in ({"requests": []}, {"requests": [{"remaining": 10}, {}]}):
            seen13 = []

            def bad_puzzle_send(path, payload=None, lim=bad_limits):
                seen13.append(path)
                if path == "/puzzles/demo-game":
                    return {"league": "Bronze", "statement": "rules-v1", "limits": lim}
                raise AssertionError(f"Should not call {path}")

            with self.assertRaisesRegex(job.JobError, "Missing or malformed request quota"):
                self.store.run_test_game(
                    jid13,
                    "impl",
                    prod,
                    {"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "scores": [0, 5]},
                    "baseline",
                    base,
                    send=bad_puzzle_send,
                )
            self.assertEqual(seen13, ["/puzzles/demo-game"])
            self.assertEqual(self.store.get(jid13)["usage"]["games_reserved"], 0)
            self.assertEqual(self.store.get(jid13)["state"], "running")

        # 14. Real single-window dict limits shape passes paired execution and validates exhaustion/empty.
        real_limits = {
            "submits": {"name": "submits_5m", "limit": 5, "used": 0, "remaining": 5, "window_seconds": 300, "resets_in_seconds": 0},
            "test_games": {"name": "test_games_1m", "limit": 10, "used": 1, "remaining": 9, "window_seconds": 60, "resets_in_seconds": 60},
            "requests": {"name": "requests_1m", "limit": 120, "used": 4, "remaining": 116, "window_seconds": 60, "resets_in_seconds": 48},
        }
        with self.assertRaisesRegex(job.BudgetExceeded, "test_games_1m"):
            job._check_returned_limits(
                {**real_limits, "test_games": {**real_limits["test_games"], "remaining": 0}},
                1,
            )
        for bad_tg in ({}, []):
            with self.assertRaisesRegex(job.JobError, "test_games"):
                job._check_returned_limits({**real_limits, "test_games": bad_tg}, 1)

        self.store.queue.create("demo", _ticket_spec("T-015"), "factory")
        j14 = self.store.start("T-015", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid14 = j14["job_id"]
        self.store.freeze_candidate(jid14, "impl", self.src, self.bin)
        gid_seq14 = iter([7701, 7702])

        def real_shape_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                is_cand = payload["code"] == self.src.read_text()
                return {
                    "status": "done",
                    "limits": real_limits,
                    "log": {
                        "game_id": next(gid_seq14),
                        "game_options": "seed=1",
                        "scores": [10, 0] if is_cand else [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        p14 = self.root / "r7_p14.json"
        p14.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        res14, _ = self.store.run_paired_plan(jid14, "impl", prod, p14, base, delay_seconds=0, send=real_shape_api)
        self.assertEqual(res14["verdict"], "PASS")
        self.assertEqual(self.store.get(jid14)["usage"]["games_used"], 2)

        # 15. Completed game missing limits records completed evidence cleanly, then stops before game 2.
        self.store.queue.create("demo", _ticket_spec("T-016"), "factory")
        j15 = self.store.start("T-016", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid15 = j15["job_id"]
        self.store.freeze_candidate(jid15, "impl", self.src, self.bin)

        def done_no_limits_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "done",
                    "log": {
                        "game_id": 7801,
                        "game_options": "seed=1",
                        "scores": [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        p15 = self.root / "r7_p15.json"
        p15.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "Missing or malformed request quota"):
            self.store.run_paired_plan(jid15, "impl", prod, p15, base, delay_seconds=0, send=done_no_limits_api)
        state15 = self.store.get(jid15)
        self.assertEqual(state15["state"], "running")
        self.assertEqual(state15["usage"]["games_used"], 1)
        self.assertEqual(state15["usage"]["games_reserved"], 1)
        self.assertEqual(state15["external_ops"][-1]["state"], "completed")
        self.assertTrue(json.loads(p15.read_text())["pairs"][0].get("baseline"))

        # 16. Exhausted test_games quota from initial running response survives done poll omitting it.
        self.store.queue.create("demo", _ticket_spec("T-017"), "factory")
        j16 = self.store.start("T-017", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid16 = j16["job_id"]
        self.store.freeze_candidate(jid16, "impl", self.src, self.bin)

        def running_then_done_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "running",
                    "test_game_id": 901,
                    "limits": {
                        "requests": {"remaining": 48},
                        "test_games": {"name": "test_games_1m", "remaining": 0, "window_seconds": 60},
                    },
                }
            if path == "/test-games/901":
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 47}},
                    "log": {
                        "game_id": 7901,
                        "game_options": "seed=1",
                        "scores": [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        p16 = self.root / "r8_p16.json"
        p16.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with patch.object(replay.time, "sleep"):
            with self.assertRaisesRegex(job.BudgetExceeded, "test_games_1m"):
                self.store.run_paired_plan(jid16, "impl", prod, p16, base, delay_seconds=0, send=running_then_done_api)
        state16 = self.store.get(jid16)
        self.assertEqual(state16["usage"]["games_used"], 1)
        self.assertEqual(state16["usage"]["games_reserved"], 1)

        # 16b. Partial test_games list on done poll preserves earlier exhausted window from running response.
        self.store.queue.create("demo", _ticket_spec("T-019"), "factory")
        j16b = self.store.start("T-019", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid16b = j16b["job_id"]
        self.store.freeze_candidate(jid16b, "impl", self.src, self.bin)

        def partial_list_merge_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {
                    "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    "limits": {"requests": {"remaining": 50}},
                }
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "running",
                    "test_game_id": 902,
                    "limits": {
                        "requests": {"remaining": 48},
                        "test_games": [
                            {"name": "test_games_1m", "remaining": 0, "window_seconds": 60},
                            {"name": "test_games_15m", "remaining": 10, "window_seconds": 900},
                        ],
                    },
                }
            if path == "/test-games/902":
                return {
                    "status": "done",
                    "limits": {
                        "requests": {"remaining": 47},
                        "test_games": [{"name": "test_games_15m", "remaining": 9, "window_seconds": 900}],
                    },
                    "log": {
                        "game_id": 7902,
                        "game_options": "seed=1",
                        "scores": [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        p16b = self.root / "r9_p16b.json"
        p16b.write_text(
            json.dumps(
                {
                    "rules": rules_v1,
                    "baseline_sha256": digest(base.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.25,
                    "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}],
                }
            )
        )
        with patch.object(replay.time, "sleep"):
            with self.assertRaisesRegex(job.BudgetExceeded, "test_games_1m"):
                self.store.run_paired_plan(jid16b, "impl", prod, p16b, base, delay_seconds=0, send=partial_list_merge_api)
        state16b = self.store.get(jid16b)
        self.assertEqual(state16b["usage"]["games_used"], 1)
        self.assertEqual(state16b["usage"]["games_reserved"], 1)

        # 16c. Intermediate empty list cannot erase exhausted window; final null test_games fails closed.
        self.store.queue.create("demo", _ticket_spec("T-020"), "factory")
        j16c1 = self.store.start("T-020", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid16c1 = j16c1["job_id"]
        self.store.freeze_candidate(jid16c1, "impl", self.src, self.bin)
        poll_16c1 = {"n": 0}

        def inter_empty_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "running",
                    "test_game_id": 903,
                    "limits": {
                        "requests": {"remaining": 48},
                        "test_games": [
                            {"name": "test_games_1m", "remaining": 0, "window_seconds": 60},
                            {"name": "test_games_15m", "remaining": 10, "window_seconds": 900},
                        ],
                    },
                }
            if path == "/test-games/903":
                poll_16c1["n"] += 1
                if poll_16c1["n"] == 1:
                    return {"status": "running", "test_game_id": 903, "limits": {"requests": {"remaining": 47}, "test_games": []}}
                return {
                    "status": "done",
                    "limits": {
                        "requests": {"remaining": 46},
                        "test_games": [{"name": "test_games_15m", "remaining": 9, "window_seconds": 900}],
                    },
                    "log": {"game_id": 7903, "game_options": "seed=1", "scores": [0, 10], "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}], "frames": [{"frame": 0}]},
                }
            raise AssertionError(path)

        p16c1 = self.root / "r10_p16c1.json"
        p16c1.write_text(json.dumps({"rules": rules_v1, "baseline_sha256": digest(base.read_bytes()), "candidate_sha256": digest(self.src.read_bytes()), "min_pairs": 1, "min_gain": 0.25, "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}]}))
        with patch.object(replay.time, "sleep"):
            with self.assertRaisesRegex(job.BudgetExceeded, "test_games_1m"):
                self.store.run_paired_plan(jid16c1, "impl", prod, p16c1, base, delay_seconds=0, send=inter_empty_api)
        self.assertEqual(self.store.get(jid16c1)["usage"]["games_used"], 1)
        self.assertEqual(self.store.get(jid16c1)["usage"]["games_reserved"], 1)

        self.store.queue.create("demo", _ticket_spec("T-021"), "factory")
        j16c2 = self.store.start("T-021", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid16c2 = j16c2["job_id"]
        self.store.freeze_candidate(jid16c2, "impl", self.src, self.bin)

        def final_null_tg_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "running",
                    "test_game_id": 904,
                    "limits": {
                        "requests": {"remaining": 48},
                        "test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
                    },
                }
            if path == "/test-games/904":
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 47}, "test_games": None},
                    "log": {"game_id": 7904, "game_options": "seed=1", "scores": [0, 10], "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}], "frames": [{"frame": 0}]},
                }
            raise AssertionError(path)

        p16c2 = self.root / "r10_p16c2.json"
        p16c2.write_text(json.dumps({"rules": rules_v1, "baseline_sha256": digest(base.read_bytes()), "candidate_sha256": digest(self.src.read_bytes()), "min_pairs": 1, "min_gain": 0.25, "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}]}))
        with patch.object(replay.time, "sleep"):
            with self.assertRaisesRegex(job.JobError, "Malformed test_games"):
                self.store.run_paired_plan(jid16c2, "impl", prod, p16c2, base, delay_seconds=0, send=final_null_tg_api)
        self.assertEqual(self.store.get(jid16c2)["usage"]["games_used"], 1)
        self.assertEqual(self.store.get(jid16c2)["usage"]["games_reserved"], 1)

        # 16d. Named outer keys keep single-dict identity across polls; null named entry fails closed.
        self.store.queue.create("demo", _ticket_spec("T-022"), "factory")
        j16d1 = self.store.start("T-022", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid16d1 = j16d1["job_id"]
        self.store.freeze_candidate(jid16d1, "impl", self.src, self.bin)
        game_16d1 = {"n": 0}

        def named_repeated_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                game_16d1["n"] += 1
                if game_16d1["n"] == 1:
                    return {"status": "running", "test_game_id": 905, "limits": {"requests": {"remaining": 48}, "test_games_1m": {"remaining": 5}}}
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 46}, "test_games_1m": {"remaining": 3}},
                    "log": {"game_id": 7906, "game_options": "seed=1", "scores": [10, 0], "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}], "frames": [{"frame": 0}]},
                }
            if path == "/test-games/905":
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 47}, "test_games_1m": {"remaining": 4}},
                    "log": {"game_id": 7905, "game_options": "seed=1", "scores": [0, 10], "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}], "frames": [{"frame": 0}]},
                }
            raise AssertionError(path)

        p16d1 = self.root / "r10_p16d1.json"
        p16d1.write_text(json.dumps({"rules": rules_v1, "baseline_sha256": digest(base.read_bytes()), "candidate_sha256": digest(self.src.read_bytes()), "min_pairs": 1, "min_gain": 0.25, "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}]}))
        with patch.object(replay.time, "sleep"):
            res16d1, _ = self.store.run_paired_plan(jid16d1, "impl", prod, p16d1, base, delay_seconds=0, send=named_repeated_api)
        self.assertEqual(res16d1["verdict"], "PASS")
        self.assertEqual(self.store.get(jid16d1)["usage"]["games_used"], 2)

        self.store.queue.create("demo", _ticket_spec("T-023"), "factory")
        j16d2 = self.store.start("T-023", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid16d2 = j16d2["job_id"]
        self.store.freeze_candidate(jid16d2, "impl", self.src, self.bin)

        def named_final_null_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {"status": "running", "test_game_id": 906, "limits": {"requests": {"remaining": 48}, "test_games_1m": {"remaining": 5}}}
            if path == "/test-games/906":
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 47}, "test_games_1m": None},
                    "log": {"game_id": 7907, "game_options": "seed=1", "scores": [0, 10], "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}], "frames": [{"frame": 0}]},
                }
            raise AssertionError(path)

        p16d2 = self.root / "r10_p16d2.json"
        p16d2.write_text(json.dumps({"rules": rules_v1, "baseline_sha256": digest(base.read_bytes()), "candidate_sha256": digest(self.src.read_bytes()), "min_pairs": 1, "min_gain": 0.25, "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}]}))
        with patch.object(replay.time, "sleep"):
            with self.assertRaisesRegex(job.JobError, "Malformed quota window test_games_1m"):
                self.store.run_paired_plan(jid16d2, "impl", prod, p16d2, base, delay_seconds=0, send=named_final_null_api)
        self.assertEqual(self.store.get(jid16d2)["usage"]["games_used"], 1)
        self.assertEqual(self.store.get(jid16d2)["usage"]["games_reserved"], 1)

        # 16e. Malformed test_games_1m window (remaining: None) cannot be erased by later valid reading.
        for tid_16e, tg_run, tg_done in (
            (
                "T-024",
                {"name": "test_games_1m", "remaining": None, "window_seconds": 60},
                {"name": "test_games_1m", "remaining": 5, "window_seconds": 60},
            ),
            (
                "T-025",
                [{"name": "test_games_1m", "remaining": None, "window_seconds": 60}],
                [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}],
            ),
        ):
            self.store.queue.create("demo", _ticket_spec(tid_16e), "factory")
            j_e = self.store.start(tid_16e, "impl", base_sha="a" * 40, budget={"max_games": 4})
            jid_e = j_e["job_id"]
            self.store.freeze_candidate(jid_e, "impl", self.src, self.bin)

            def malformed_then_valid_api(path, payload=None, r_tg=tg_run, d_tg=tg_done):
                if path == "/limits?puzzle=demo-game":
                    return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
                if path == "/puzzles/demo-game":
                    return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
                if path == "/puzzles/demo-game/test-games":
                    return {"status": "running", "test_game_id": 907, "limits": {"requests": {"remaining": 48}, "test_games": r_tg}}
                if path == "/test-games/907":
                    return {
                        "status": "done",
                        "limits": {"requests": {"remaining": 47}, "test_games": d_tg},
                        "log": {"game_id": 7908, "game_options": "seed=1", "scores": [0, 10], "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}], "frames": [{"frame": 0}]},
                    }
                raise AssertionError(path)

            p_e = self.root / f"r11_{tid_16e}.json"
            p_e.write_text(json.dumps({"rules": rules_v1, "baseline_sha256": digest(base.read_bytes()), "candidate_sha256": digest(self.src.read_bytes()), "min_pairs": 1, "min_gain": 0.25, "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}]}))
            with patch.object(replay.time, "sleep"):
                with self.assertRaisesRegex(job.JobError, "Malformed test_games"):
                    self.store.run_paired_plan(jid_e, "impl", prod, p_e, base, delay_seconds=0, send=malformed_then_valid_api)
            self.assertEqual(self.store.get(jid_e)["usage"]["games_used"], 1)
            self.assertEqual(self.store.get(jid_e)["usage"]["games_reserved"], 1)

        # 16f. Duplicate windows within a single response keep the most restrictive reading.
        self.store.queue.create("demo", _ticket_spec("T-026"), "factory")
        j16f = self.store.start("T-026", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid16f = j16f["job_id"]
        self.store.freeze_candidate(jid16f, "impl", self.src, self.bin)

        def dup_windows_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "done",
                    "limits": {
                        "requests": {"remaining": 48},
                        "test_games": [
                            {"name": "test_games_1m", "remaining": 0, "window_seconds": 60},
                            {"name": "test_games_1m", "remaining": 4, "window_seconds": 60},
                        ],
                    },
                    "log": {"game_id": 7909, "game_options": "seed=1", "scores": [0, 10], "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}], "frames": [{"frame": 0}]},
                }
            raise AssertionError(path)

        p16f = self.root / "r11_p16f.json"
        p16f.write_text(json.dumps({"rules": rules_v1, "baseline_sha256": digest(base.read_bytes()), "candidate_sha256": digest(self.src.read_bytes()), "min_pairs": 1, "min_gain": 0.25, "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}]}))
        with self.assertRaisesRegex(job.BudgetExceeded, "test_games_1m"):
            self.store.run_paired_plan(jid16f, "impl", prod, p16f, base, delay_seconds=0, send=dup_windows_api)
        self.assertEqual(self.store.get(jid16f)["usage"]["games_used"], 1)
        self.assertEqual(self.store.get(jid16f)["usage"]["games_reserved"], 1)

        # Duplicate quota readings display the most restrictive value in either order.
        w0 = {"name": "test_games_1m", "remaining": 0, "window_seconds": 60}
        w4 = {"name": "test_games_1m", "remaining": 4, "window_seconds": 60}
        self.assertEqual(replay._format_limits({"test_games": [w0, w4]}), {"test_games": {"test_games_1m": 0}})
        self.assertEqual(replay._format_limits({"test_games": [w4, w0]}), {"test_games": {"test_games_1m": 0}})

        # 16g. Nested malformed test_games list is never unwrapped into a valid window.
        self.store.queue.create("demo", _ticket_spec("T-027"), "factory")
        j16g = self.store.start("T-027", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid16g = j16g["job_id"]
        self.store.freeze_candidate(jid16g, "impl", self.src, self.bin)

        def nested_malformed_api(path, payload=None):
            if path == "/limits?puzzle=demo-game":
                return {"test_games": [{"name": "test_games_1m", "remaining": 5, "window_seconds": 60}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "done",
                    "limits": {
                        "requests": {"remaining": 48},
                        "test_games": [[{"window_seconds": 60, "remaining": 5}]],
                    },
                    "log": {"game_id": 7910, "game_options": "seed=1", "scores": [0, 10], "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}], "frames": [{"frame": 0}]},
                }
            raise AssertionError(path)

        p16g = self.root / "r12_p16g.json"
        p16g.write_text(json.dumps({"rules": rules_v1, "baseline_sha256": digest(base.read_bytes()), "candidate_sha256": digest(self.src.read_bytes()), "min_pairs": 1, "min_gain": 0.25, "pairs": [{"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500}]}))
        with self.assertRaisesRegex(job.JobError, "Malformed test_games"):
            self.store.run_paired_plan(jid16g, "impl", prod, p16g, base, delay_seconds=0, send=nested_malformed_api)
        self.assertEqual(self.store.get(jid16g)["usage"]["games_used"], 1)
        self.assertEqual(self.store.get(jid16g)["usage"]["games_reserved"], 1)

        # 17. Malformed list-window name: [] does not fail formatting or block completed evidence.
        self.store.queue.create("demo", _ticket_spec("T-018"), "factory")
        j17 = self.store.start("T-018", "impl", base_sha="a" * 40, budget={"max_games": 4})
        jid17 = j17["job_id"]
        self.store.freeze_candidate(jid17, "impl", self.src, self.bin)

        def bad_name_done_api(path, payload=None):
            if path == "/puzzles/demo-game":
                return {"league": "Bronze", "statement": "rules-v1", "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/test-games":
                return {
                    "status": "done",
                    "limits": {"requests": [{"name": [], "remaining": 10}]},
                    "log": {
                        "game_id": 7951,
                        "game_options": "seed=1",
                        "scores": [0, 10],
                        "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 500}],
                        "frames": [{"frame": 0}],
                    },
                }
            raise AssertionError(path)

        self.store.run_test_game(
            jid17,
            "impl",
            prod,
            {"game_id": 10, "options": "seed=1", "seat": 0, "opponent": 500, "scores": [0, 5]},
            "baseline",
            base,
            send=bad_name_done_api,
        )
        state17 = self.store.get(jid17)
        self.assertEqual(state17["state"], "running")
        self.assertEqual(state17["usage"]["games_used"], 1)
        self.assertEqual(state17["external_ops"][-1]["state"], "completed")

        # 18. Non-positive or null window_seconds fails closed.
        for bad_win in (-60, 0, None):
            with self.assertRaisesRegex(job.JobError, "Malformed"):
                job._check_test_game_quota(
                    {
                        "test_games": [{"name": "tg", "remaining": 5, "window_seconds": bad_win}],
                        "limits": {"requests": {"remaining": 50}},
                    },
                    1,
                )
            with self.assertRaisesRegex(job.JobError, "Malformed"):
                job._check_returned_limits(
                    {
                        "test_games_1m": {"remaining": 5, "window_seconds": bad_win},
                        "requests": {"remaining": 50},
                    },
                    1,
                )

    def test_post_release_complete_elapsed_exemption_and_guards(self):
        j = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_seconds": 10, "max_attempts": 1})
        jid = j["job_id"]
        src_sha = digest(self.src.read_bytes())
        # Unreleased job after max_seconds must still fail.
        with self.assertRaisesRegex(job.BudgetExceeded, "Elapsed time budget exhausted"):
            self.store.complete(jid, "impl", "too late", now=j["created_at"] + 60)

        # Unverified release or mismatched readback must still fail.
        with self.store.transaction() as db:
            row = self.store._get(db, jid)
            row["stage"] = "release"
            row["artifacts"]["candidate_source_sha256"] = src_sha
            row["artifacts"]["release"] = {
                "submission_id": 123,
                "source_sha256": src_sha,
                "readback_sha256": "0" * 64,
                "verified": True,
            }
            self.store._save(db, row)
        with self.assertRaisesRegex(job.BudgetExceeded, "Elapsed time budget exhausted"):
            self.store.complete(jid, "impl", "mismatch", now=j["created_at"] + 60)

        # Correct verified release with pending op must fail (not exempt).
        with self.store.transaction() as db:
            row = self.store._get(db, jid)
            row["artifacts"]["release"]["readback_sha256"] = src_sha
            self.store._save(db, row)
            db.execute(
                "INSERT INTO external_ops VALUES(?,?,?,?,?,?,?,?)",
                ("op-pend", jid, "test_game", "k-pend", "pending", j["created_at"], j["created_at"], "{}"),
            )
        with self.assertRaisesRegex(job.BudgetExceeded, "Elapsed time budget exhausted"):
            self.store.complete(jid, "impl", "pending op", now=j["created_at"] + 60)

        # Clear pending op, verify wrong actor and max_attempts remain enforced.
        with self.store.transaction() as db:
            db.execute("UPDATE external_ops SET state='completed' WHERE op_id='op-pend'")
            row = self.store._get(db, jid)
            row["attempt"] = 2
            self.store._save(db, row)
        with self.assertRaisesRegex(job.Conflict, "owned by"):
            self.store.complete(jid, "other", "wrong actor", now=j["created_at"] + 60)
        with self.assertRaisesRegex(job.BudgetExceeded, "Attempt budget exhausted"):
            self.store.complete(jid, "impl", "over attempts", now=j["created_at"] + 60)

        # Valid verified release completes cleanly past max_seconds with audit flag.
        with self.store.transaction() as db:
            row = self.store._get(db, jid)
            row["attempt"] = 1
            self.store._save(db, row)
        from contextlib import closing
        import sqlite3
        done = self.store.complete(jid, "impl", "settled", now=j["created_at"] + 60)
        self.assertEqual(done["state"], "completed")
        self.assertEqual(done["stage"], "done")
        from contextlib import closing
        import sqlite3
        with closing(sqlite3.connect(self.store.path)) as db:
            db.row_factory = sqlite3.Row
            ev_rows = [
                dict(r)
                for r in db.execute(
                    "SELECT kind, detail FROM job_events WHERE job_id=? AND kind='complete'", (jid,)
                )
            ]
        self.assertEqual(len(ev_rows), 1)
        detail = json.loads(ev_rows[0]["detail"])
        self.assertTrue(detail["post_release_elapsed_exemption"])
        self.assertGreaterEqual(detail["elapsed_seconds"], 60.0)

    def test_release_atomic_rollback_on_persistence_failure(self):
        j = self.store.start("T-001", "impl", base_sha="a" * 40, budget={"max_submits": 1})
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", self.src, self.bin)
        with self.store.transaction() as db:
            row = self.store._get(db, jid)
            row["stage"] = "review"
            row["artifacts"]["strategy_check"] = {
                "verdict": "PASS",
                "binary_sha256": row["artifacts"]["candidate_binary_sha256"],
                "source_sha256": row["artifacts"]["candidate_source_sha256"],
                "count": 5000,
            }
            row["artifacts"]["review"] = {
                "reviewer": "rev",
                "verdict": "approved",
                "candidate_source_sha256": row["artifacts"]["candidate_source_sha256"],
                "candidate_binary_sha256": row["artifacts"]["candidate_binary_sha256"],
                "paired_manifest_sha256": "m" * 64,
                "paired_cohort_sha256": "c" * 64,
                "rules": "Silver:" + digest(b"r"),
            }
            row["artifacts"]["paired_evaluation"] = {
                "verdict": "PASS",
                "candidate_sha256": row["artifacts"]["candidate_source_sha256"],
                "preplay_cohort_sha256": "c" * 64,
                "manifest_sha256": "m" * 64,
                "rules": "Silver:" + digest(b"r"),
                "complete": 1,
                "mean_gain": 1.0,
            }
            row["artifacts"]["preplay_plan"] = {
                "rules": "Silver:" + digest(b"r"),
                "cohort_sha256": "c" * 64,
                "candidate_sha256": row["artifacts"]["candidate_source_sha256"],
            }
            self.store._save(db, row)

        src_code = self.src.read_text(encoding="utf-8")
        prod = SimpleNamespace(ID="demo-game", RUNS=self.root / "runs" / "demo")

        def api(path, payload=None):
            if path == "/me":
                return {"user": "tester"}
            if path == "/puzzles/demo-game":
                return {"league": "Silver", "statement": "r", "limits": {"requests": {"remaining": 50}}}
            if path == "/limits?puzzle=demo-game":
                return {"submits": [{"name": "submits_5m", "remaining": 5, "window_seconds": 300}], "limits": {"requests": {"remaining": 50}}}
            if path == "/puzzles/demo-game/submissions" and payload is None:
                return {"submissions": [{"submission_id": 10}]}
            if path == "/puzzles/demo-game/submissions" and payload is not None:
                return {"submission_id": 11}
            if path == "/puzzles/demo-game/submissions/11":
                return {"code": src_code}
            raise AssertionError(path)

        orig_save = self.store._save
        calls = {"n": 0}

        def flaky_save(db, rec, now=None):
            calls["n"] += 1
            if rec.get("stage") == "release" and rec["artifacts"].get("release"):
                raise RuntimeError("simulated crash")
            return orig_save(db, rec, now=now)

        with patch.object(self.store, "_save", side_effect=flaky_save):
            with self.assertRaisesRegex(RuntimeError, "simulated crash"):
                self.store.release(jid, "impl", prod, authorized=True, send=api)
        after = self.store.get(jid)
        self.assertEqual(after["usage"]["submits_used"], 0)
        self.assertNotIn("release", after["artifacts"])
        from contextlib import closing
        import sqlite3
        with closing(sqlite3.connect(self.store.path)) as db:
            db.row_factory = sqlite3.Row
            op_state = db.execute("SELECT state FROM external_ops WHERE job_id=?", (jid,)).fetchone()["state"]
        self.assertEqual(op_state, "pending")

    def test_verify_cli_stdout_is_strict_json_and_persists_sanitizer_metadata(self):
        import subprocess, sys

        cpp_src = self.root / "echo_ok.cpp"
        cpp_src.write_text(
            "#include <iostream>\n#include <string>\n"
            "int main(){ std::string s; while (std::getline(std::cin, s)) { "
            "std::cout << \"0\\n\" << std::flush; } }\n"
        )
        bin_path = self.root / "echo_ok"
        subprocess.run(["g++", "-std=c++17", "-O2", str(cpp_src), "-o", str(bin_path)], check=True)
        # Re-point demo product source/binary onto the real runnable bot inside a temp DB.
        db_path = self.root / "verify_cli.sqlite3"
        tfile = self.root / "t_ver.json"
        tfile.write_text(json.dumps({"id": "CR-900", "priority": 1, "title": "CLI JSON", "evidence": "e", "criteria": "c", "replays": []}))
        # Use scaffolded-like real product: mad_pod_racing or game_of_drones baseline!
        src = job.ROOT / "products" / "game_of_drones" / "bot.cpp"
        real_bin = self.root / "god_bot"
        subprocess.run(["g++", "-std=c++17", "-O2", str(src), "-o", str(real_bin)], check=True)
        subprocess.run(
            [sys.executable, "-B", "-m", "factory.tickets", "--db", str(db_path), "list"],
            check=True,
            capture_output=True,
            text=True,
        )
        tstore = job.JobStore(db_path)
        created = tstore.start("GOD-001", "impl", base_sha="a" * 40)
        jid = created["job_id"]
        tstore.freeze_candidate(jid, "impl", src, real_bin)

        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "factory.job",
                "--db",
                str(db_path),
                "--actor",
                "impl",
                "verify",
                jid,
                "--count",
                "10",
                "--sanitize",
                "--sanitize-count",
                "5",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        parsed = json.loads(proc.stdout)
        self.assertEqual(parsed["verdict"], "PASS")
        self.assertIn("PASS strategy:", proc.stderr)
        build_meta = parsed["sanitizer"]["candidate"]["build"]
        self.assertIn("-fsanitize=address,undefined", build_meta["flags"])
        self.assertEqual(build_meta["output_name"], "candidate_san")
        self.assertNotIn(str(Path.home()), json.dumps(build_meta))

    def test_multiplayer_paired_plan_4p_match_3p_replay_and_legacy_2p_digest(self):
        # Legacy 2p cohort digest stays exact and omits 'opponents'.
        legacy_plan = {
            "rules": "Gold:" + "1" * 64,
            "baseline_sha256": "b" * 64,
            "candidate_sha256": "c" * 64,
            "min_pairs": 1,
            "min_gain": 0.1,
            "pairs": [{"game_id": 42, "options": "seed=42", "seat": 1, "opponent": 999, "scores": [1.0, 2.0]}],
        }
        expected_legacy_payload = {
            "rules": legacy_plan["rules"],
            "baseline_sha256": legacy_plan["baseline_sha256"],
            "candidate_sha256": legacy_plan["candidate_sha256"],
            "min_pairs": 1,
            "min_gain": 0.1,
            "pairs": [{"game_id": 42, "options": "seed=42", "seat": 1, "opponent": 999, "scores": [1.0, 2.0]}],
        }
        expected_legacy_sha = digest(
            json.dumps(expected_legacy_payload, sort_keys=True, separators=(",", ":")).encode()
        )
        self.assertEqual(job._cohort_digest(legacy_plan), expected_legacy_sha)

        base_src = self.root / "base.cpp"
        cand_src = self.root / "cand_mp.cpp"
        cand_bin = self.root / "cand_mp"
        base_src.write_text("int main(){return 1;}\n")
        cand_src.write_text("int main(){return 2;}\n")
        cand_bin.write_bytes(b"ELF-MP")
        base_sha = digest(base_src.read_bytes())
        cand_sha = digest(cand_src.read_bytes())
        rules_tag = "Gold:" + digest(b"mp-rules")

        mp_plan = {
            "rules": rules_tag,
            "baseline_sha256": base_sha,
            "candidate_sha256": cand_sha,
            "min_pairs": 2,
            "min_gain": 0.25,
            "pairs": [
                {
                    "game_id": 1001,
                    "mode": "match",
                    "options": "seed=1001",
                    "seat": 0,
                    "opponents": [11, 22, 33],
                    "scores": [0.0, 0.0, 0.0, 0.0],
                },
                {
                    "game_id": 1002,
                    "options": "seed=1002",
                    "seat": 2,
                    "opponents": [44, 55],
                    "scores": [10.0, 5.0, 2.0],
                },
            ],
        }
        plan_path = self.root / "mp.plan.json"
        plan_path.write_text(json.dumps(mp_plan))

        j = self.store.start(
            "T-001",
            "impl",
            base_sha="a" * 40,
            budget={"max_attempts": 2, "max_seconds": 600, "max_games": 4, "max_submits": 1},
        )
        jid = j["job_id"]
        self.store.freeze_candidate(jid, "impl", cand_src, cand_bin)
        with self.store.transaction() as db:
            cur = self.store._get(db, jid)
            cur["artifacts"]["strategy_check"] = {
                "verdict": "PASS",
                "binary_sha256": digest(cand_bin.read_bytes()),
                "source_sha256": cand_sha,
            }
            self.store._save(db, cur)

        sent_payloads = []
        next_gid = {"n": 9000}

        def fake_send(path, payload=None):
            if path == "/puzzles/mp-demo":
                return {
                    "league": "Gold",
                    "statement": "mp-rules",
                    "limits": {"requests": {"remaining": 100, "resets_in_seconds": 5}},
                }
            if path == "/puzzles/mp-demo/test-games":
                sent_payloads.append(payload)
                next_gid["n"] += 1
                is_cand = "return 2;" in payload["code"]
                if "opponents" in payload:
                    opps = payload["opponents"]
                    seat = 0
                    opts = payload["game_options"]
                    scores = [100, 10, 20, 30] if is_cand else [5, 10, 20, 30]
                else:
                    opps = [44, 55]
                    seat = 2
                    opts = "seed=1002"
                    scores = [5, 10, 100] if is_cand else [50, 10, 5]
                agents = []
                it = iter(opps)
                for idx in range(len(opps) + 1):
                    if idx == seat:
                        agents.append({"index": idx, "me": True, "agent_id": 777})
                    else:
                        agents.append({"index": idx, "me": False, "agent_id": next(it)})
                return {
                    "status": "done",
                    "limits": {"requests": {"remaining": 99, "resets_in_seconds": 5}},
                    "log": {
                        "game_id": next_gid["n"],
                        "game_options": opts,
                        "agents": agents,
                        "scores": scores,
                        "frames": [],
                    },
                }
            raise AssertionError(path)

        def mp_summarize(log, orig):
            replay.verify_identity(log, orig)
            seat = orig["seat"]
            s = log["scores"]
            best_other = max(v for i, v in enumerate(s) if i != seat)
            res = "won" if s[seat] > best_other else ("draw" if s[seat] == best_other else "lost")
            return {"game_id": log["game_id"], "scores": s, "turns": 1, "result": res}

        prod = SimpleNamespace(ID="mp-demo", RUNS=self.root / "mp_runs", summarize=mp_summarize)
        result, _ = self.store.run_paired_plan(
            jid,
            "impl",
            prod,
            plan_path,
            base_src,
            delay_seconds=0.0,
            check_limits=False,
            send=fake_send,
        )
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["mean_gain"], 1.0)
        match_payloads = [p for p in sent_payloads if "opponents" in p]
        replay_payloads = [p for p in sent_payloads if "replay_game_id" in p]
        self.assertEqual(len(match_payloads), 2)
        self.assertEqual(len(replay_payloads), 2)
        self.assertTrue(all(p["opponents"] == [11, 22, 33] for p in match_payloads))
        self.assertTrue(all(p["replay_game_id"] == 1002 for p in replay_payloads))


if __name__ == "__main__":
    unittest.main()
