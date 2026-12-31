"""Unit tests for Factory M8 hardening: lease, auto-pace, lock/drain, rules repair, CLI ergonomics, and scaffolding."""

import fcntl
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from factory import (
    audit,
    job as job_mod,
    observe,
    paired,
    publish,
    replay,
    scaffold,
    scheduler,
    tickets,
)
from factory.runner import digest

ROOT = Path(__file__).resolve().parents[2]


class _FakeProduct:
    ID = "demo-game"
    SOURCE = Path("bot.cpp")

    def __init__(self, runs_dir: Path):
        self.RUNS = runs_dir

    def summarize(self, log, target):
        seat = target["seat"]
        sc = log["scores"]
        d = sc[seat] - sc[1 - seat]
        return {
            "game_id": log["game_id"],
            "scores": sc,
            "turns": len(log["frames"]),
            "result": "won" if d > 0 else "lost" if d < 0 else "draw",
            "fault": False,
        }

    def analyze_battle(self, log, seat):
        sc = log["scores"]
        d = sc[seat] - sc[1 - seat]
        return {
            "game_id": log["game_id"],
            "result": "won" if d > 0 else "lost" if d < 0 else "draw",
            "seat": seat,
            "own_score": sc[seat],
            "enemy_score": sc[1 - seat],
            "turns": len(log["frames"]),
            "fault": 0,
        }


def _make_job_with_frozen_candidate(root: Path, ticket_id="CR-950", lease_seconds=3600.0):
    db_path = root / "tickets.sqlite3"
    runs = root / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    q = tickets.Queue(db_path)
    q.create(
        "code_royale",
        {"id": ticket_id, "priority": 1, "title": "M8 test", "evidence": "ev", "criteria": "crit", "replays": []},
        "impl",
    )
    store = job_mod.JobStore(db_path)
    job = store.start(ticket_id, "impl", lease_seconds=lease_seconds, budget={"max_seconds": 86400, "max_games": 60, "max_submits": 1, "max_attempts": 3})
    base_src = root / "baseline.cpp"
    base_src.write_text("int main(){return 0;}\n", encoding="utf-8")
    cand_src = root / "candidate.cpp"
    cand_src.write_text("int main(){return 1;}\n", encoding="utf-8")
    cand_bin = root / "candidate.bin"
    cand_bin.write_bytes(b"ELF")
    store.freeze_candidate(job["job_id"], "impl", cand_src, cand_bin)
    return db_path, runs, store, _FakeProduct(runs), store.get(job["job_id"]), base_src, cand_src, cand_bin


class M8HardeningTests(unittest.TestCase):
    def test_b1_lease_persistence_validation_expiry_and_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path, _runs, store, _prod, job, _b, cand_src, cand_bin = _make_job_with_frozen_candidate(
                root, lease_seconds=7200.0
            )
            jid = job["job_id"]
            self.assertEqual(job["artifacts"]["lease_seconds"], 7200.0)

            with self.assertRaises(job_mod.JobError):
                store.heartbeat(jid, "impl", lease_seconds=0)
            with self.assertRaises(job_mod.JobError):
                store.heartbeat(jid, "impl", lease_seconds=float("nan"))
            with self.assertRaises(job_mod.JobError):
                store.heartbeat(jid, "impl", lease_seconds=True)

            # Auto-renewal preserves persisted 7200s duration on freeze_candidate & record_gate_result.
            t0 = job["created_at"] + 100.0
            f = store.freeze_candidate(jid, "impl", cand_src, cand_bin, now=t0)
            self.assertAlmostEqual(f["lease_expires"], t0 + 7200.0, places=2)

            # Expired lease cannot silently renew via heartbeat.
            with self.assertRaises(job_mod.Conflict):
                store.heartbeat(jid, "impl", now=t0 + 7201.0)

            # CLI heartbeat with valid live lease updates persisted lease_seconds.
            out = subprocess.check_output(
                [sys.executable, "-B", "-m", "factory.job", "--db", str(db_path), "--actor", "impl", "heartbeat", jid, "--lease-seconds", "1800"],
                cwd=ROOT,
                text=True,
            )
            hb = json.loads(out)
            self.assertEqual(hb["artifacts"]["lease_seconds"], 1800.0)

    def test_b2_auto_pace_short_window_and_long_window_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _db, _runs, store, prod, job, base_src, cand_src, _bin = _make_job_with_frozen_candidate(root)
            rules_fp = "Gold:" + digest(b"rules")
            # 12 pairs = 24 games against a rolling test_games_5m=20 window.
            plan_path = root / "plan.json"
            plan = {
                "rules": rules_fp,
                "baseline_sha256": digest(base_src.read_bytes()),
                "candidate_sha256": digest(cand_src.read_bytes()),
                "min_pairs": 12,
                "min_gain": 0.125,
                "pairs": [
                    {"game_id": 100 + i, "options": f"seed={i}", "seat": i % 2, "opponent": 50 + i, "scores": [0.0, 0.0]}
                    for i in range(12)
                ],
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")

            remaining_5m = [20]
            sleeps = []
            gid = [5000]

            def fake_limits():
                return {
                    "test_games": [
                        {"name": "test_games_5m", "window_seconds": 300, "remaining": remaining_5m[0], "resets_in_seconds": 40},
                        {"name": "test_games_1h", "window_seconds": 3600, "remaining": 80, "resets_in_seconds": 1200},
                    ],
                    "requests": {"remaining": 100, "resets_in_seconds": 30},
                }

            def fake_sleep(sec):
                sleeps.append(sec)
                remaining_5m[0] = 20

            def fake_send(path, payload=None):
                if path.startswith("/limits?"):
                    return fake_limits()
                if path == f"/puzzles/{prod.ID}":
                    return {"league": "Gold", "statement": "rules", "limits": {"requests": {"remaining": 100}}}
                if path == f"/puzzles/{prod.ID}/test-games":
                    remaining_5m[0] -= 1
                    gid[0] += 1
                    is_cand = "return 1" in payload["code"]
                    return {
                        "status": "done",
                        "limits": fake_limits(),
                        "log": {
                            "game_id": gid[0],
                            "game_options": "seed=" + str(gid[0]),  # patched below
                            "agents": [{"index": 0, "me": True, "agent_id": 1}, {"index": 1, "me": False, "agent_id": 50}],
                            "scores": [1.0, 0.0] if is_cand else [0.0, 1.0],
                            "frames": [{"frame": 0}],
                        },
                    }
                raise AssertionError(path)

            # Match replay options to pair order via a simple replay lookup wrapper.
            call_pairs = [p for p in plan["pairs"] for _ in range(2)]
            idx_holder = [0]

            def send_with_opts(path, payload=None):
                res = fake_send(path, payload)
                if path == f"/puzzles/{prod.ID}/test-games":
                    p = call_pairs[idx_holder[0]]
                    idx_holder[0] += 1
                    s = p["seat"]
                    res["log"]["game_options"] = p["options"]
                    res["log"]["agents"] = [
                        {"index": s, "me": True, "agent_id": 1},
                        {"index": 1 - s, "me": False, "agent_id": p["opponent"]},
                    ]
                    res["log"]["scores"] = (
                        ([1.0, 0.0] if s == 0 else [0.0, 1.0])
                        if "return 1" in payload["code"]
                        else ([0.0, 1.0] if s == 0 else [1.0, 0.0])
                    )
                return res

            result, _ = store.run_paired_plan(
                job["job_id"],
                "impl",
                prod,
                plan_path,
                base_src,
                delay_seconds=0,
                auto_pace=True,
                sleep_fn=fake_sleep,
                send=send_with_opts,
            )
            self.assertEqual(result["verdict"], "PASS")
            self.assertEqual(result["complete"], 12)
            self.assertEqual(sleeps, [42])

            # Long window (>300s) shortage still fails fast pre-flight.
            job2 = store.start(
                tickets.Queue(root / "tickets.sqlite3").create(
                    "code_royale",
                    {"id": "CR-951", "priority": 1, "title": "long win", "evidence": "e", "criteria": "c", "replays": []},
                    "impl",
                ),
                "impl",
                budget={"max_games": 60, "max_submits": 1, "max_seconds": 86400, "max_attempts": 3},
            )
            cand_src2 = root / "candidate.cpp"
            cand_bin2 = root / "candidate.bin"
            store.freeze_candidate(job2["job_id"], "impl", cand_src2, cand_bin2)
            plan2 = root / "plan2.json"
            plan2.write_text(json.dumps({**plan, "pairs": [{**p, "baseline": None, "candidate": None} for p in plan["pairs"]]}), encoding="utf-8")
            # Strip None keys cleanly
            p2 = json.loads(plan2.read_text())
            for pair in p2["pairs"]:
                pair.pop("baseline", None)
                pair.pop("candidate", None)
            plan2.write_text(json.dumps(p2), encoding="utf-8")

            def short_900(path, payload=None):
                return {
                    "test_games": [{"name": "test_games_15m", "window_seconds": 900, "remaining": 5, "resets_in_seconds": 600}],
                    "requests": {"remaining": 100, "resets_in_seconds": 30},
                }

            with self.assertRaises(job_mod.BudgetExceeded):
                store.run_paired_plan(
                    job2["job_id"], "impl", prod, plan2, base_src, auto_pace=True, sleep_fn=lambda _s: None, send=short_900
                )

    def test_b2_auto_pace_honors_max_pace_wait_window_threshold(self):
        self.assertEqual(
            job_mod._pace_wait_seconds(
                {
                    "test_games": [{"name": "test_games_15m", "window_seconds": 900, "remaining": 0, "resets_in_seconds": 600}],
                    "requests": {"remaining": 100, "resets_in_seconds": 30},
                },
                60,
                max_pace_window=960,
            ),
            602,
        )
        self.assertEqual(
            job_mod._pace_wait_seconds(
                {
                    "test_games": [{"name": "test_games_15m", "window_seconds": 900, "remaining": 30, "resets_in_seconds": 0}],
                    "requests": {"remaining": 100, "resets_in_seconds": 30},
                },
                60,
                max_pace_window=960,
            ),
            0,
        )
        with self.assertRaisesRegex(job_mod.BudgetExceeded, "test_games_1h"):
            job_mod._pace_wait_seconds(
                {
                    "test_games": [{"name": "test_games_1h", "window_seconds": 3600, "remaining": 40, "resets_in_seconds": 1200}],
                    "requests": {"remaining": 100, "resets_in_seconds": 30},
                },
                60,
                max_pace_window=960,
            )
        with self.assertRaisesRegex(job_mod.BudgetExceeded, "test_games_15m"):
            job_mod._pace_wait_seconds(
                {
                    "test_games": [{"name": "test_games_15m", "window_seconds": 900, "remaining": 5, "resets_in_seconds": 600}],
                    "requests": {"remaining": 100, "resets_in_seconds": 30},
                },
                60,
            )

    def test_b3_lock_released_during_delay_pause_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _db, _runs, store, prod, job, base_src, cand_src, _bin = _make_job_with_frozen_candidate(root)
            sched = scheduler.ResourceScheduler(root / "sched.sqlite3", root / "external.lock")
            rules_fp = "Gold:" + digest(b"rules")
            plan_path = root / "plan.json"
            plan = {
                "rules": rules_fp,
                "baseline_sha256": digest(base_src.read_bytes()),
                "candidate_sha256": digest(cand_src.read_bytes()),
                "min_pairs": 1,
                "min_gain": 0.125,
                "pairs": [{"game_id": 200, "options": "seed=200", "seat": 0, "opponent": 77, "scores": [0.0, 0.0]}],
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")

            lock_free_during_sleep = []
            gid = [8000]

            def check_lock_sleep(_s):
                with sched.lock_path.open("a+") as fh:
                    try:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        lock_free_during_sleep.append(True)
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                    except BlockingIOError:
                        lock_free_during_sleep.append(False)
                # Pause job cleanly between games via block().
                store.block(job["job_id"], "impl", "operator pause")

            def fake_send(path, payload=None):
                if path == f"/puzzles/{prod.ID}":
                    return {"league": "Gold", "statement": "rules", "limits": {"requests": {"remaining": 100}}}
                if path == f"/puzzles/{prod.ID}/test-games":
                    gid[0] += 1
                    is_cand = "return 1" in payload["code"]
                    return {
                        "status": "done",
                        "limits": {"requests": {"remaining": 99}},
                        "log": {
                            "game_id": gid[0],
                            "game_options": "seed=200",
                            "agents": [{"index": 0, "me": True, "agent_id": 1}, {"index": 1, "me": False, "agent_id": 77}],
                            "scores": [1.0, 0.0] if is_cand else [0.0, 1.0],
                            "frames": [{"frame": 0}],
                        },
                    }
                raise AssertionError(path)

            paused, _ = store.run_paired_plan(
                job["job_id"],
                "impl",
                prod,
                plan_path,
                base_src,
                delay_seconds=1.0,
                check_limits=False,
                sleep_fn=check_lock_sleep,
                send=fake_send,
                scheduler=sched,
            )
            self.assertEqual(lock_free_during_sleep, [True])
            self.assertTrue(paused["paused"])
            self.assertEqual(paused["verdict"], "PAUSED")
            self.assertEqual(paused["remaining_games"], 1)

            # Simulate crash between external_op completion and work-plan write by clearing pair["baseline"].
            data = json.loads(plan_path.read_text())
            data["pairs"][0].pop("baseline", None)
            plan_path.write_text(json.dumps(data), encoding="utf-8")

            store.resume(job["job_id"], "impl")
            posts = []

            def resume_send(path, payload=None):
                if path == f"/puzzles/{prod.ID}/test-games":
                    posts.append(payload["language"])
                return fake_send(path, payload)

            done, _ = store.run_paired_plan(
                job["job_id"],
                "impl",
                prod,
                plan_path,
                base_src,
                delay_seconds=0,
                check_limits=False,
                send=resume_send,
                scheduler=sched,
            )
            self.assertEqual(done["verdict"], "PASS")
            # Only the missing candidate game was posted; baseline recovered from external_ops!
            self.assertEqual(len(posts), 1)

    def test_b4_block_cli_and_p0_work_plan_aliasing_and_gate_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path, _runs, store, prod, job, base_src, cand_src, _bin = _make_job_with_frozen_candidate(root)
            jid = job["job_id"]
            rules_fp = "Gold:" + digest(b"rules")
            plan_path = root / "frozen.plan.json"
            plan = {
                "rules": rules_fp,
                "baseline_sha256": digest(base_src.read_bytes()),
                "candidate_sha256": digest(cand_src.read_bytes()),
                "min_pairs": 1,
                "min_gain": 0.125,
                "pairs": [{"game_id": 300, "options": "seed=300", "seat": 0, "opponent": 88, "scores": [0.0, 0.0]}],
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")

            # --work-plan aliasing original plan is rejected by CLI.
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "factory.job", "--db", str(db_path), "--actor", "impl", "run-plan", jid, str(plan_path), "--work-plan", str(plan_path), "--baseline", str(base_src), "--dry-run"],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("alias", proc.stderr)

            # Mismatched existing --work-plan is rejected by CLI.
            bad_wp = root / "bad.work.json"
            bad_wp.write_text(json.dumps({**plan, "min_gain": 0.5}), encoding="utf-8")
            proc2 = subprocess.run(
                [sys.executable, "-B", "-m", "factory.job", "--db", str(db_path), "--actor", "impl", "run-plan", jid, str(plan_path), "--work-plan", str(bad_wp), "--baseline", str(base_src), "--dry-run"],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc2.returncode, 0)
            self.assertIn("match", proc2.stderr)

            # live_paired config_sha256 mismatch is rejected before first spend.
            store.freeze_gate_manifest(
                jid,
                "impl",
                {
                    "manifest_version": 1,
                    "env_fingerprint": rules_fp,
                    "gates": [{"gate_id": "paired", "kind": "live_paired", "runner": "factory.job", "required": True, "config_sha256": "0" * 64}],
                },
            )
            with self.assertRaises(job_mod.JobError):
                store.run_paired_plan(jid, "impl", prod, plan_path, base_src, check_limits=False, send=lambda *_a, **_k: {})

            # factory.job block CLI pauses resumably (distinct from terminal stop).
            blk = json.loads(
                subprocess.check_output(
                    [sys.executable, "-B", "-m", "factory.job", "--db", str(db_path), "--actor", "impl", "block", jid, "pause here"],
                    cwd=ROOT,
                    text=True,
                )
            )
            self.assertEqual(blk["state"], "blocked")
            res = store.resume(jid, "impl")
            self.assertEqual(res["action"], "resumed")

    def test_b5_sync_resolution_fail_closed_and_repair_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prod = _FakeProduct(root / "runs")
            tdb = root / "telemetry.sqlite3"
            store = observe.TelemetryStore(tdb)
            src_code = "int main(){return 0;}\n"
            src_sha = digest(src_code.encode("utf-8"))

            class FakeConn:
                def list_releases(self, _pid):
                    return [{"submission_id": 77, "submitted_at": "2026-12-30T10:00:00Z"}]

                def readback_artifact(self, _pid, sid):
                    return {"release_id": sid, "code": src_code, "sha256": src_sha}

                def get_env(self, _pid):
                    return {"tier": "Legend", "env_fingerprint": "Legend:legsha"}

                def get_progress(self, _pid):
                    return {
                        "release_id": 77,
                        "tier": "Legend",
                        "in_progress": False,
                        "percentage": 100,
                        "score": 25.0,
                        "boss_score": None,
                        "rank": 100,
                        "total": 1000,
                        "tier_rank": 100,
                        "tier_total": 500,
                        "limits": {"requests": {"remaining": 100, "resets_in_seconds": 60}},
                        "raw": {"league_history": [{"league": "Gold", "entered_at": "2026-12-01T00:00:00Z"}, {"league": "Legend", "entered_at": "2026-12-30T12:00:00Z"}]},
                    }

                def list_outcomes(self, _pid, cursor=None, *, submission_id=None, limit=100):
                    return {
                        "battles": [
                            {"game_id": 1, "done": True, "ended_at": "2026-12-30T11:00:00Z"},
                            {"game_id": 2, "done": True, "ended_at": "2026-12-30T13:00:00Z"},
                        ],
                        "next_before": None,
                    }

                def fetch_outcome(self, gid):
                    return {"log": {"game_id": gid, "agents": [{"me": True, "index": 0}, {"me": False, "index": 1}], "scores": [1, 0], "frames": [{}]}}

            # Without explicit league_rules or job evidence, historical Gold slice fails closed.
            with self.assertRaises(ValueError):
                store.sync_submission(
                    prod, "code_royale", 77, archive_dir=root / "sync1", jobs_db=root / "missing.sqlite3", connector=FakeConn(), sleep_fn=lambda _: None
                )

            # With explicit Gold rules, succeeds and preserves distinct hashes.
            store.sync_submission(
                prod,
                "code_royale",
                77,
                archive_dir=root / "sync2",
                source_sha256=src_sha,
                league_rules={"Gold": "Gold:wronghash"},
                jobs_db=root / "missing.sqlite3",
                connector=FakeConn(),
                sleep_fn=lambda _: None,
            )
            dry = store.repair_rules("code_royale", 77, "Gold:wronghash", "Gold:righthash", dry_run=True)
            self.assertTrue(dry["dry_run"])
            self.assertEqual(dry["battles"], 1)
            rep = store.repair_rules("code_royale", 77, "Gold:wronghash", "Gold:righthash", export=True, out_path=root / "attr.json")
            self.assertTrue(rep["changed"])
            self.assertEqual(rep["battles"], 1)
            # Idempotent repeat returns already_migrated=True.
            again = store.repair_rules("code_royale", 77, "Gold:wronghash", "Gold:righthash")
            self.assertTrue(again["already_migrated"])
            attr = json.loads((root / "attr.json").read_text(encoding="utf-8"))
            self.assertEqual({r["rules"] for r in attr["releases"]}, {"Gold:righthash", "Legend:legsha"})

    def test_b6_tickets_cli_flag_positions(self):
        # Verify conflicting --product fails cleanly before touching DB.
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "factory.tickets", "--product", "code_royale", "list", "--product", "troll_farm"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Conflicting --product", proc.stderr)
        # Verify --product after subcommand succeeds.
        ok = subprocess.run(
            [sys.executable, "-B", "-m", "factory.tickets", "list", "--product", "mad_pod_racing"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)

    def test_b7_scaffold_experiment_templates_and_fail_closed_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "products" / "demo_game").mkdir(parents=True)
            fp = "Gold:" + "a" * 64
            dry = scaffold.scaffold_experiment("demo_game", "DG-001", env_fingerprint=fp, root=root, dry_run=True)
            self.assertEqual(len(dry), 4)
            self.assertFalse((root / "products" / "demo_game" / "experiments" / "dg001").exists())

            written = scaffold.scaffold_experiment("demo_game", "DG-001", env_fingerprint=fp, root=root)
            self.assertEqual(len(written), 4)
            with self.assertRaises(FileExistsError):
                scaffold.scaffold_experiment("demo_game", "DG-001", env_fingerprint=fp, root=root)
            audit_py = root / "products" / "demo_game" / "experiments" / "dg001" / "audit.py"
            proc = subprocess.run([sys.executable, "-B", str(audit_py)], capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("NotImplementedError", proc.stderr)

    def test_p1_audit_release_ready_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path, _runs, store, _prod, job, _b, _c, _bin = _make_job_with_frozen_candidate(root)
            sched_db = root / "sched.sqlite3"
            scheduler.ResourceScheduler(sched_db, root / "ext.lock")
            jid = job["job_id"]
            fp = "Gold:" + "b" * 64
            store.freeze_gate_manifest(
                jid,
                "impl",
                {
                    "manifest_version": 1,
                    "env_fingerprint": fp,
                    "gates": [{"gate_id": "custom", "kind": "custom", "runner": "test", "required": True}],
                },
            )
            rep = root / "rep.json"
            rep.write_text("{}\n", encoding="utf-8")
            store.record_gate_result(jid, "impl", "custom", "PASS", report_path=rep)
            res = audit.audit_job(jid, db_path=db_path, scheduler_db=sched_db, repo_root=root)
            self.assertEqual(res["verdict"], "PASS")
            self.assertFalse(res["release_ready"])

            store.record_review(jid, "reviewer", "approved", "ok")
            res_after = audit.audit_job(jid, db_path=db_path, scheduler_db=sched_db, repo_root=root)
            self.assertEqual(res_after["verdict"], "PASS")
            self.assertTrue(res_after["release_ready"])

    def test_expected_options_verify_identity_and_paired_roundtrip(self):
        sent_opts = "draftChoicesSeed=1\nshufflePlayer0Seed=2\nseed=100\nshufflePlayer1Seed=3"
        server_opts = "seed=100\nshufflePlayer0Seed=2\ndraftChoicesSeed=1\nshufflePlayer1Seed=3"
        agents = [{"index": 0, "me": True, "agent_id": -1}, {"index": 1, "me": False, "agent_id": 77}]

        # Without expected_options: matches options strictly.
        replay.verify_identity(
            {"agents": agents, "game_options": sent_opts},
            {"seat": 0, "opponent": 77, "options": sent_opts},
        )
        with self.assertRaises(ValueError):
            replay.verify_identity(
                {"agents": agents, "game_options": server_opts},
                {"seat": 0, "opponent": 77, "options": sent_opts},
            )

        # With expected_options: requires exact match against expected_options.
        replay.verify_identity(
            {"agents": agents, "game_options": server_opts},
            {"seat": 0, "opponent": 77, "options": sent_opts, "expected_options": server_opts},
        )
        with self.assertRaises(ValueError):
            replay.verify_identity(
                {"agents": agents, "game_options": sent_opts},
                {"seat": 0, "opponent": 77, "options": sent_opts, "expected_options": server_opts},
            )
        for bad in ("", "   ", None, 123):
            with self.assertRaises(ValueError):
                replay.verify_identity(
                    {"agents": agents, "game_options": server_opts},
                    {"seat": 0, "opponent": 77, "options": sent_opts, "expected_options": bad},
                )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path, _runs, store, prod, job, base_src, cand_src, _bin = _make_job_with_frozen_candidate(root)
            sched_db = root / "sched.sqlite3"
            scheduler.ResourceScheduler(sched_db, root / "ext.lock")
            rules_fp = "Wood 3:" + digest(b"rules")
            base_sha = digest(base_src.read_bytes())
            cand_sha = digest(cand_src.read_bytes())
            pair = {
                "game_id": 1,
                "mode": "match",
                "options": sent_opts,
                "expected_options": server_opts,
                "seat": 0,
                "opponent": 77,
                "scores": [0.0, 0.0],
            }
            plan = {
                "rules": rules_fp,
                "baseline_sha256": base_sha,
                "candidate_sha256": cand_sha,
                "min_pairs": 1,
                "min_gain": 0.5,
                "pairs": [pair],
            }
            paired._check_plan(plan)
            for bad in ("", "   ", None, 42):
                bad_plan = {**plan, "pairs": [{**pair, "expected_options": bad}]}
                with self.assertRaises(ValueError):
                    paired._check_plan(bad_plan)

            plain_plan = {**plan, "pairs": [{k: v for k, v in pair.items() if k != "expected_options"}]}
            alt_plan = {**plan, "pairs": [{**pair, "expected_options": server_opts + "\nextra=1"}]}
            self.assertNotEqual(job_mod._cohort_digest(plan), job_mod._cohort_digest(plain_plan))
            self.assertNotEqual(job_mod._cohort_digest(plan), job_mod._cohort_digest(alt_plan))

            plan_path = root / "plan.json"
            work_path = root / "work.plan.json"
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            work_path.write_text(plan_path.read_text(encoding="utf-8"), encoding="utf-8")
            sent_game_options = []
            gid = [9000]

            def fake_send(path, payload=None):
                if path.startswith("/limits?"):
                    return {
                        "requests": {"remaining": 100, "resets_in_seconds": 30},
                        "test_games": [{"name": "test_games_1m", "window_seconds": 60, "remaining": 10}],
                    }
                if path == f"/puzzles/{prod.ID}":
                    return {"league": "Wood 3", "statement": "rules", "limits": {"requests": {"remaining": 100}}}
                if path == f"/puzzles/{prod.ID}/test-games":
                    sent_game_options.append(payload["game_options"])
                    gid[0] += 1
                    is_cand = "return 1" in payload["code"]
                    return {
                        "status": "done",
                        "limits": {
                            "requests": {"remaining": 90},
                            "test_games": [{"name": "test_games_1m", "window_seconds": 60, "remaining": 8}],
                        },
                        "log": {
                            "game_id": gid[0],
                            "game_options": server_opts,
                            "agents": agents,
                            "scores": [1.0, 0.0] if is_cand else [0.0, 1.0],
                            "frames": [{"frame": 0}],
                        },
                    }
                raise AssertionError(path)

            result, report_path = store.run_paired_plan(
                job["job_id"],
                "impl",
                prod,
                work_path,
                base_src,
                delay_seconds=0,
                send=fake_send,
            )
            self.assertEqual(sent_game_options, [sent_opts, sent_opts])
            self.assertEqual(result["verdict"], "PASS")
            self.assertEqual(result["pairs"][0]["expected_options"], server_opts)

            # Reject mismatched expected_options inside a saved report.
            tampered = dict(pair, expected_options=sent_opts)
            with self.assertRaises(ValueError):
                paired._read(prod, {**plan, "pairs": [tampered]}, tampered, "candidate", set(), preloaded={
                    (1, "candidate"): Path(json.loads(work_path.read_text())["pairs"][0]["candidate"]).read_bytes()
                })

            with mock.patch.object(job_mod, "load_product", return_value=prod):
                res = audit.audit_job(job["job_id"], db_path=db_path, scheduler_db=sched_db, repo_root=root)
            self.assertEqual(res["verdict"], "PASS")

            out_paired = root / "pub.paired.json"
            out_plan = root / "pub.plan.json"
            publish.sanitize_paired(
                prod,
                work_path,
                report_path,
                ticket_id="CR-950",
                out_paired=out_paired,
                out_plan=out_plan,
                repo_root=root,
            )
            pub_paired = json.loads(out_paired.read_text(encoding="utf-8"))
            pub_plan = json.loads(out_plan.read_text(encoding="utf-8"))
            self.assertEqual(pub_paired["pairs"][0]["expected_options"], server_opts)
            self.assertEqual(pub_plan["pairs"][0]["expected_options"], server_opts)


if __name__ == "__main__":
    unittest.main()
