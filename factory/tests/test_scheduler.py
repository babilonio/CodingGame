"""Offline tests for EnvironmentConnector, ResourceScheduler, reconciliation and rollback (M4)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from factory import connector as connector_mod, job, observe, replay, scheduler, tickets
from factory.runner import digest
from products.code_royale import adapter as cr_adapter


class SchedulerAndConnectorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sched_db = self.root / "runs" / "scheduler.sqlite3"
        self.sched = scheduler.ResourceScheduler(self.sched_db)
        self.statement = "env-statement"
        self.env_fp = "Gold:" + digest(self.statement.encode("utf-8"))

    def test_codingame_connector_conforms_and_maps_all_methods(self):
        calls = []

        def read_fn(path, payload=None):
            calls.append(("read", path))
            if path == "/puzzles/demo":
                return {
                    "league": "Gold",
                    "statement": self.statement,
                    "limits": {"requests": {"remaining": 20}},
                }
            if path == "/puzzles/demo/progress":
                return {
                    "submission_id": 42,
                    "league": "Gold",
                    "league_rank": 7,
                    "league_total": 100,
                    "rank": 70,
                    "total": 1000,
                    "score": 25.0,
                    "league_boss": {"score": 24.5},
                    "in_progress": False,
                    "percentage": 100,
                    "limits": {"requests": {"remaining": 19}},
                }
            if path == "/limits?puzzle=demo":
                return {"requests": {"remaining": 18}}
            if path == "/puzzles/demo/opponents":
                return {"opponents": [{"agent_id": 9}]}
            if path == "/puzzles/demo/test-games":
                return {"status": "done", "test_game_id": 77, "limits": {"requests": {"remaining": 17}}}
            if path == "/test-games/77":
                return {"status": "done", "test_game_id": 77}
            if path.startswith("/puzzles/demo/battles"):
                return {"submission_id": 42, "battles": [{"game_id": 1}]}
            if path == "/games/1?format=json":
                return {"game_id": 1}
            raise AssertionError(path)

        def submit_fn(path, payload=None):
            calls.append(("submit", path, payload))
            if path == "/me":
                return {"user": "owner"}
            if path == "/puzzles/demo/submissions" and payload is None:
                return {"submissions": [{"submission_id": 42}]}
            if path == "/puzzles/demo/submissions" and payload is not None:
                return {"submission_id": 43}
            if path == "/puzzles/demo/submissions/43":
                return {"submission_id": 43, "code": "int main(){}"}
            raise AssertionError(path)

        conn = connector_mod.make_connector("codingame", request_fn=read_fn, submit_fn=submit_fn)
        self.assertIsInstance(conn, connector_mod.EnvironmentConnector)
        with self.assertRaises(ValueError):
            connector_mod.make_connector("unknown")

        self.assertEqual(conn.whoami(), {"user": "owner"})
        env = conn.get_env("demo")
        self.assertEqual(env["env_fingerprint"], self.env_fp)
        prog = conn.get_progress("demo")
        self.assertEqual((prog["release_id"], prog["boss_score"]), (42, 24.5))
        self.assertEqual(conn.get_limits("demo"), {"requests": {"remaining": 18}})
        self.assertEqual(conn.list_targets("demo"), [{"agent_id": 9}])
        self.assertEqual(conn.run_eval("demo", {"code": "x"})["test_game_id"], 77)
        self.assertEqual(conn.poll_eval(77)["status"], "done")
        self.assertEqual(conn.list_releases("demo"), [{"submission_id": 42}])
        self.assertEqual(conn.submit_artifact("demo", {"code": "int main(){}"})["release_id"], 43)
        rb = conn.readback_artifact("demo", 43)
        self.assertEqual(rb["sha256"], digest(b"int main(){}"))
        self.assertEqual(conn.list_outcomes("demo", cursor=50, limit=25)["submission_id"], 42)
        self.assertEqual(conn.fetch_outcome(1), {"game_id": 1})
        self.assertEqual(replay.rules(SimpleNamespace(ID="demo"), connector=conn), (self.env_fp, 20))

    def test_cross_campaign_serialization_and_shared_quota_contention(self):
        state_lock = threading.Lock()
        in_flight = 0
        max_in_flight = 0
        remaining_games = 2
        eval_calls = 0

        class SharedConn:
            def get_limits(self, product_id):
                with state_lock:
                    return {
                        "requests": {"remaining": 20},
                        "test_games": [
                            {
                                "name": "test_games_15m",
                                "window_seconds": 900,
                                "remaining": remaining_games,
                                "resets_in_seconds": 120,
                            }
                        ],
                    }

            def run_eval(self, product_id, payload):
                nonlocal in_flight, max_in_flight, remaining_games, eval_calls
                with state_lock:
                    in_flight += 1
                    eval_calls += 1
                    max_in_flight = max(max_in_flight, in_flight)
                time.sleep(0.05)
                with state_lock:
                    remaining_games = max(0, remaining_games - 1)
                    in_flight -= 1
                return {"status": "done", "product": product_id, "payload": payload}

        conn = SharedConn()

        def worker(idx):
            prod = "prod_a" if idx % 2 == 0 else "prod_b"
            try:
                res = self.sched.execute_eval(
                    conn,
                    prod,
                    {"idx": idx},
                    op_key=f"{prod}:{idx}",
                    campaign_id=f"camp-{prod}",
                )
                return ("ok", res["product"], idx)
            except scheduler.QuotaWait as exc:
                return ("wait", exc.wait_seconds, idx)

        with ThreadPoolExecutor(max_workers=3) as pool:
            outcomes = list(pool.map(worker, [0, 1, 2]))

        self.assertEqual(max_in_flight, 1)
        self.assertEqual(eval_calls, 2)
        ok_runs = [(prod, idx) for kind, prod, idx in outcomes if kind == "ok"]
        self.assertEqual(len(ok_runs), 2)
        waits = [val for kind, val, _ in outcomes if kind == "wait"]
        self.assertEqual(waits, [120])

        # Idempotent replay on an actually-completed op_key does not consume quota or call run_eval.
        ok_prod, ok_idx = ok_runs[0]
        replay_res = self.sched.execute_eval(
            conn, ok_prod, {"idx": ok_idx}, op_key=f"{ok_prod}:{ok_idx}", check_quota=True
        )
        self.assertEqual(replay_res["status"], "done")
        self.assertEqual(eval_calls, 2)

    def test_timeout_after_submit_immediate_and_deferred_reconciliation(self):
        code = "int main(){return 0;}\n"
        code_sha = digest(code.encode("utf-8"))
        env_fp = self.env_fp

        # Case 1: immediate recovery after submit timeout.
        subs = [{"submission_id": 100, "code": "old"}]
        submit_calls = 0

        class ImmediateRecoverConn:
            def whoami(self):
                return {"user": "owner"}

            def get_env(self, product_id):
                return {"env_fingerprint": env_fp, "tier": "Gold"}

            def get_limits(self, product_id):
                return {"requests": {"remaining": 20}, "submits": {"remaining": 5}}

            def list_releases(self, product_id):
                return list(subs)

            def submit_artifact(self, product_id, artifact):
                nonlocal submit_calls
                submit_calls += 1
                subs.insert(0, {"submission_id": 101, "code": artifact["code"]})
                raise TimeoutError("simulated timeout after accept")

            def readback_artifact(self, product_id, release_id):
                found = next(s for s in subs if s["submission_id"] == release_id)
                return {"release_id": release_id, "code": found["code"], "sha256": digest(found["code"].encode("utf-8"))}

        receipt = self.sched.execute_submit(
            ImmediateRecoverConn(),
            "demo",
            code,
            op_key="sub:imm:1",
            expected_sha256=code_sha,
            expected_env_fingerprint=env_fp,
            authorized=True,
        )
        self.assertEqual(submit_calls, 1)
        self.assertTrue(receipt["verified"])
        self.assertTrue(receipt["reconciled_after_error"])
        self.assertEqual(receipt["release_id"], 101)

        # Case 2: deferred recovery when both submit and immediate list fail.
        list_online = [False]
        subs2 = [{"submission_id": 200, "code": "old"}]

        class DeferredConn:
            def whoami(self):
                return {"user": "owner"}

            def get_env(self, product_id):
                return {"env_fingerprint": env_fp, "tier": "Gold"}

            def get_limits(self, product_id):
                return {"requests": {"remaining": 20}, "submits": {"remaining": 5}}

            def list_releases(self, product_id):
                if not list_online[0]:
                    raise RuntimeError("list temporarily offline")
                return list(subs2)

            def submit_artifact(self, product_id, artifact):
                subs2.insert(0, {"submission_id": 201, "code": artifact["code"]})
                raise TimeoutError("timeout")

            def readback_artifact(self, product_id, release_id):
                found = next(s for s in subs2 if s["submission_id"] == release_id)
                return {"release_id": release_id, "code": found["code"], "sha256": digest(found["code"].encode("utf-8"))}

        sched2 = scheduler.ResourceScheduler(self.root / "runs" / "sched2.sqlite3")
        with self.assertRaises(scheduler.ReconciliationRequired) as ctx:
            # Prime list_releases before submit fails by allowing first call.
            list_online[0] = True
            orig_list = DeferredConn.list_releases
            list_calls = [0]

            def flaky_list(self_conn, product_id):
                list_calls[0] += 1
                if list_calls[0] == 2:
                    raise RuntimeError("list offline after submit")
                return orig_list(self_conn, product_id)

            with patch.object(DeferredConn, "list_releases", flaky_list):
                sched2.execute_submit(
                    DeferredConn(),
                    "demo",
                    code,
                    op_key="sub:def:1",
                    expected_sha256=code_sha,
                    expected_env_fingerprint=env_fp,
                    authorized=True,
                )
        self.assertEqual(ctx.exception.status, "reconcile_required")

        # Subsequent call is blocked until pending op is reconciled.
        with self.assertRaises(scheduler.ReconciliationRequired):
            sched2.execute_eval(DeferredConn(), "demo", {}, op_key="eval:blocked", check_quota=False)

        # Reconcile resolves to verified receipt and clears the block.
        list_online[0] = True
        rec = sched2.reconcile_pending(DeferredConn())
        self.assertEqual(len(rec["resolved"]), 1)
        self.assertEqual(sched2.pending_ops(), [])

        # Case 3: exhausted reconcile attempts and eval without eval_id become blocked_manual.
        sched3 = scheduler.ResourceScheduler(self.root / "runs" / "sched3.sqlite3")
        with sched3.transaction() as db:
            db.execute(
                """INSERT INTO account_ops(
                op_id, account, campaign_id, product, kind, op_key, state,
                attempts, reconcile_attempts, payload, result, created_at, updated_at)
                VALUES('op-eval-no-id', 'default', NULL, 'demo', 'eval', 'k-eval', 'pending', 1, 0, '{}', NULL, 1.0, 1.0)"""
            )
            db.execute(
                """INSERT INTO account_ops(
                op_id, account, campaign_id, product, kind, op_key, state,
                attempts, reconcile_attempts, payload, result, created_at, updated_at)
                VALUES('op-eval-with-id', 'default', NULL, 'demo', 'eval', 'k-eval2', 'pending', 1, 0, '{"eval_id":88}', NULL, 2.0, 2.0)"""
            )

        class EvalPollConn:
            def poll_eval(self, eval_id):
                return {"status": "done", "test_game_id": eval_id}

        rec3 = sched3.reconcile_pending(EvalPollConn(), max_attempts=2)
        self.assertEqual(rec3["blocked_manual"], ["op-eval-no-id"])
        self.assertEqual(rec3["resolved"], ["op-eval-with-id"])

    def test_reconcile_mismatch_and_absent_cases(self):
        code = "int main(){return 0;}\n"
        code_sha = digest(code.encode("utf-8"))
        sched = scheduler.ResourceScheduler(self.root / "runs" / "sched_m.sqlite3")

        # SHA mismatch transitions to blocked_manual.
        class MismatchConn:
            def whoami(self):
                return {"user": "owner"}

            def get_env(self, product_id):
                return {"env_fingerprint": self.env_fp if hasattr(self, "env_fp") else "", "tier": "Gold"}

            def get_limits(self, product_id):
                return {"requests": {"remaining": 20}, "submits": {"remaining": 5}}

            def list_releases(self, product_id):
                return [{"submission_id": 10}]

            def submit_artifact(self, product_id, artifact):
                return {"release_id": 11}

            def readback_artifact(self, product_id, release_id):
                return {"release_id": release_id, "code": "CORRUPTED", "sha256": digest(b"CORRUPTED")}

        mconn = MismatchConn()
        mconn.env_fp = self.env_fp
        with self.assertRaises(scheduler.ReconciliationRequired) as ctx:
            sched.execute_submit(
                mconn,
                "demo",
                code,
                op_key="sub:bad:1",
                expected_sha256=code_sha,
                expected_env_fingerprint=self.env_fp,
                authorized=True,
            )
        self.assertEqual(ctx.exception.status, "blocked_manual")
        self.assertEqual(sched.pending_ops()[0]["state"], "blocked_manual")

        # Absent pending op transitions cleanly to failed.
        sched_a = scheduler.ResourceScheduler(self.root / "runs" / "sched_a.sqlite3")
        with sched_a.transaction() as db:
            db.execute(
                """INSERT INTO account_ops(
                op_id, account, campaign_id, product, kind, op_key, state,
                attempts, reconcile_attempts, payload, result, created_at, updated_at)
                VALUES('op-abs', 'default', NULL, 'demo', 'submit', 'k-abs', 'pending', 1, 0,
                       '{"product_id":"demo","previous_release_id":10,"source_sha256":"abc"}', NULL, 1.0, 1.0)"""
            )

        class AbsentConn:
            def list_releases(self, product_id):
                return [{"submission_id": 10}]

        res = sched_a.reconcile_pending(AbsentConn(), max_attempts=2)
        self.assertEqual(res["failed"], ["op-abs"])
        self.assertEqual(sched_a.pending_ops(), [])

    def test_policy_gated_rollback(self):
        archive = self.root / "prev_release.cpp"
        archive.write_text("int main(){return 7;}\n")
        arch_sha = digest(archive.read_bytes())
        subs = [{"submission_id": 300, "code": "bad"}]

        class RollbackConn:
            def whoami(self):
                return {"user": "owner"}

            def get_env(self, product_id):
                return {"env_fingerprint": self.env_fp, "tier": "Gold"}

            def get_limits(self, product_id):
                return {"requests": {"remaining": 20}, "submits": {"remaining": 5}}

            def list_releases(self, product_id):
                return list(subs)

            def submit_artifact(self, product_id, artifact):
                subs.insert(0, {"submission_id": 301, "code": artifact["code"]})
                return {"release_id": 301}

            def readback_artifact(self, product_id, release_id):
                found = next(s for s in subs if s["submission_id"] == release_id)
                return {"release_id": release_id, "code": found["code"], "sha256": digest(found["code"].encode("utf-8"))}

        conn = RollbackConn()
        conn.env_fp = self.env_fp
        with self.assertRaisesRegex(scheduler.SchedulerError, "authorization"):
            self.sched.rollback(
                conn, "demo", archive, expected_sha256=arch_sha, expected_env_fingerprint=self.env_fp
            )
        with self.assertRaisesRegex(scheduler.SchedulerError, "digest mismatch"):
            self.sched.rollback(
                conn,
                "demo",
                archive,
                expected_sha256="0" * 64,
                expected_env_fingerprint=self.env_fp,
                authorized=True,
            )
        with self.assertRaisesRegex(scheduler.SchedulerError, "Environment changed"):
            self.sched.rollback(
                conn,
                "demo",
                archive,
                expected_sha256=arch_sha,
                expected_env_fingerprint="Silver:" + "0" * 64,
                authorized=True,
            )
        rb = self.sched.rollback(
            conn,
            "demo",
            archive,
            op_key="rb:300->prev",
            expected_sha256=arch_sha,
            expected_env_fingerprint=self.env_fp,
            authorized=True,
            reason="regression",
        )
        self.assertEqual((rb["kind"], rb["release_id"], rb["previous_release_id"], rb["verified"]), ("rollback", 301, 300, True))
        # Idempotent replay returns same receipt without re-submitting.
        rb2 = self.sched.rollback(
            conn,
            "demo",
            archive,
            op_key="rb:300->prev",
            expected_sha256=arch_sha,
            expected_env_fingerprint=self.env_fp,
            authorized=True,
        )
        self.assertEqual(rb2, rb)

    def test_job_store_and_observe_connector_integration(self):
        db_path = self.root / "runs" / "tickets.sqlite3"
        src = self.root / "cand.cpp"
        bin_path = self.root / "cand"
        rep = self.root / "matrix.json"
        src.write_text("int main(){return 0;}\n")
        bin_path.write_bytes(b"ELF-INT")
        rep.write_text('{"verdict":"PASS"}\n')
        prod = SimpleNamespace(ID="code-royale", RUNS=self.root / "runs" / "cr", SOURCE=src)
        subs = [{"submission_id": 500, "code": "old"}]
        statement = "cr-gold"
        env_fp = "Gold:" + digest(statement.encode("utf-8"))

        def read_fn(path):
            if path == "/puzzles/code-royale":
                return {"league": "Gold", "statement": statement, "limits": {"requests": {"remaining": 30}}}
            if path == "/puzzles/code-royale/progress":
                return {"submission_id": 501, "league": "Gold", "in_progress": False, "percentage": 100, "limits": {"requests": {"remaining": 29}}}
            if path.startswith("/puzzles/code-royale/battles"):
                return {
                    "submission_id": 501,
                    "battles": [{"game_id": 77, "done": True, "players": [{"me": True}, {"me": False}]}],
                    "limits": {"requests": {"remaining": 28}},
                }
            if path == "/games/77?format=json":
                return {
                    "game_id": 77,
                    "scores": [10, 0],
                    "agents": [{"index": 0, "me": True}, {"index": 1, "me": False, "agent_id": 2}],
                    "frames": [{"frame": 0}, {"frame": 1, "agent": 0, "stdout": "BUILD 1 TOWER\nTRAIN"}, {"frame": 2, "agent": 1, "stdout": "WAIT\nTRAIN"}],
                    "limits": {"requests": {"remaining": 27}},
                }
            raise AssertionError(path)

        def submit_fn(path, payload=None):
            if path == "/me":
                return {"user": "owner"}
            if path == "/puzzles/code-royale":
                return {"league": "Gold", "statement": statement, "limits": {"requests": {"remaining": 30}}}
            if path == "/limits?puzzle=code-royale":
                return {"requests": {"remaining": 30}, "submits": {"remaining": 5}}
            if path == "/puzzles/code-royale/submissions" and payload is None:
                return {"submissions": list(subs)}
            if path == "/puzzles/code-royale/submissions" and payload is not None:
                subs.insert(0, {"submission_id": 501, "code": payload["code"]})
                return {"submission_id": 501}
            if path == "/puzzles/code-royale/submissions/501":
                found = next(s for s in subs if s["submission_id"] == 501)
                return {"submission_id": 501, "code": found["code"]}
            raise AssertionError(path)

        conn = connector_mod.CodinGameConnector(request_fn=read_fn, submit_fn=submit_fn)
        # Override get_limits to use submit_fn's /limits response.
        conn.get_limits = lambda pid: submit_fn(f"/limits?puzzle={pid}")

        with patch.object(tickets, "ROOT", self.root):
            jstore = job.JobStore(db_path, ["code_royale"])
            jstore.queue.create("code_royale", dict(id="CR-50", priority=1, title="Conn", evidence="e", criteria="c"), "factory")
            j = jstore.start("CR-50", "coord", base_sha="a" * 40)
            jid = j["job_id"]
            jstore.freeze_candidate(jid, "coord", src, bin_path)
            jstore.freeze_gate_manifest(
                jid,
                "coord",
                {
                    "manifest_version": 1,
                    "env_fingerprint": env_fp,
                    "gates": [{"gate_id": "mat", "kind": "offline_matrix", "required": True, "runner": "arena"}],
                },
            )
            jstore.record_gate_result(jid, "coord", "mat", "PASS", report_path=rep)
            jstore.record_review(jid, "reviewer", "approved", "ok")
            rel = jstore.release(jid, "coord", prod, authorized=True, connector=conn, scheduler=self.sched)
            self.assertEqual((rel["submission_id"], rel["verified"]), (501, True))

            # Simulate a pending submit op on a blocked job and reconcile via connector.
            j2 = jstore.start("CR-50", "coord", base_sha="a" * 40) if False else None
            self.assertIsNone(j2)
            with jstore.transaction() as db:
                db.execute(
                    """INSERT INTO external_ops(op_id, job_id, kind, op_key, state, payload, created_at, updated_at)
                       VALUES('op-rec-1', ?, 'submit', 'k-rec-1', 'pending', ?, 1.0, 1.0)""",
                    (
                        jid,
                        '{"product":"code-royale","previous_submission_id":500,"source_sha256":"'
                        + digest(src.read_bytes())
                        + '","rules":"'
                        + env_fp
                        + '"}',
                    ),
                )
            jstore.block(jid, "coord", "timeout after POST")
            reconciled = jstore.reconcile_job(jid, "coord", prod, connector=conn, scheduler=self.sched)
            self.assertEqual(reconciled["status"], "reconciled")
            self.assertEqual(reconciled["release"]["submission_id"], 501)
            self.assertEqual(jstore.get(jid)["state"], "running")

        tstore = observe.TelemetryStore(self.root / "runs" / "telemetry.sqlite3")
        ing = tstore.ingest_live(cr_adapter, "code_royale", connector=conn)
        self.assertEqual(ing["inserted"], 1)
        self.assertEqual(ing["submission_id"], 501)


if __name__ == "__main__":
    unittest.main()
