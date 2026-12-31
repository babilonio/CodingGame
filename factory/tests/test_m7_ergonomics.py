"""Tests for M7 factory ergonomics, strict process runner, audit CLI and campaign/observe CLIs."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from factory.tests import support

from factory import arena, audit, campaign, interactive, job as job_mod, observe, publish, scheduler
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
            "turns": len(log["frames"]) // 2,
            "fault": 0,
        }


class M7ErgonomicsTests(unittest.TestCase):
    def test_strict_bot_session_framing_eof_exit_and_warnings(self):
        good = [
            sys.executable,
            "-u",
            "-c",
            "import sys\nfor _ in range(2):\n sys.stdin.readline()\n print('OK')\n print('warn', file=sys.stderr)\n",
        ]
        with arena.strict_bot_session(good, expected_lines=1) as (decide, mon):
            self.assertEqual(decide(0, "in0\n"), ["OK"])
            self.assertEqual(decide(1, "in1\n"), ["OK"])
        self.assertEqual(mon.counters(2), (2, 0))

        # Extra line fails before next turn or at EOF drain.
        extra = [sys.executable, "-u", "-c", "import sys; sys.stdin.readline(); print('OK'); print('EXTRA')"]
        with self.assertRaises(interactive.InteractionError):
            with arena.strict_bot_session(extra, expected_lines=1) as (decide, _):
                self.assertEqual(decide(0, "in0\n"), ["OK"])

        # Partial trailing bytes at EOF fail.
        partial = [
            sys.executable,
            "-u",
            "-c",
            "import sys; sys.stdin.readline(); print('OK'); sys.stdout.write('part'); sys.stdout.flush()",
        ]
        with self.assertRaises(interactive.InteractionError):
            with arena.strict_bot_session(partial, expected_lines=1) as (decide, _):
                self.assertEqual(decide(0, "in0\n"), ["OK"])

        # Nonzero exit fails.
        bad_exit = [sys.executable, "-u", "-c", "import sys; sys.stdin.readline(); print('OK'); sys.exit(3)"]
        with self.assertRaises(interactive.InteractionError):
            with arena.strict_bot_session(bad_exit, expected_lines=1) as (decide, _):
                self.assertEqual(decide(0, "in0\n"), ["OK"])

    def test_job_in_flight_pending_ops_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runs = root / "runs"
            runs.mkdir()
            db_path = root / "tickets.sqlite3"
            sched_db = root / "scheduler.sqlite3"
            scheduler.ResourceScheduler(sched_db, root / "external.lock")

            store = support.isolated_store(root)
            q = store.queue
            q.create(
                "code_royale",
                {"id": "CR-901", "priority": 1, "title": "Active ticket", "evidence": "ev", "criteria": "crit", "replays": []},
                "impl", sync_catalog=True,
            )
            q.create(
                "code_royale",
                {"id": "CR-902", "priority": 2, "title": "Stopped ticket", "evidence": "ev", "criteria": "crit", "replays": []},
                "impl", sync_catalog=True,
            )
            m = support.isolated_meter(root, "m7-test", "attempts", 4)
            res = m.reserve(1, label="CR-901")
            j1 = store.start("CR-901", "impl", meter=m, unattended=True)
            m.commit(res, 1)
            self.assertEqual(j1["in_flight"], {"games": 0, "submits": 0, "pending_ops": 0})
            self.assertEqual(j1["artifacts"]["cost_meter"]["reserved"], 1)
            self.assertEqual(store.get(j1["job_id"])["live_cost_meter"], m.snapshot())

            # Create a stopped job with a stale pending op.
            j2 = store.start("CR-902", "impl")
            store.reserve_external(j2["job_id"], "impl", "test_game", "stale:op:1", {"target": {"game_id": 1}, "role": "baseline"})
            store.request_stop(j2["job_id"], "impl", "obsolete")

            # Stopped jobs are excluded by default, included when requested.
            self.assertEqual(store.pending_ops(product="code_royale"), [])
            self.assertEqual(len(store.pending_ops(product="code_royale", include_stopped=True)), 1)

            # Freeze candidate files on j1 and verify clean audit PASS.
            src = root / "cand.cpp"
            bin_file = root / "cand.bin"
            src.write_text("int main(){return 0;}\n", encoding="utf-8")
            bin_file.write_bytes(b"ELF")
            store.freeze_candidate(j1["job_id"], "impl", src, bin_file)
            res_audit = audit.audit_job(j1["job_id"], db_path=db_path, scheduler_db=sched_db, repo_root=root)
            self.assertEqual(res_audit["verdict"], "PASS")
            self.assertIn("candidate_source", res_audit["checks"])
            self.assertIn("candidate_binary", res_audit["checks"])

            # Tampering candidate source fails audit.
            src.write_text("int main(){return 1;}\n", encoding="utf-8")
            with self.assertRaises(audit.AuditError):
                audit.audit_job(j1["job_id"], db_path=db_path, scheduler_db=sched_db, repo_root=root)

            # Active pending op on j1 fails audit even after restoring source.
            src.write_text("int main(){return 0;}\n", encoding="utf-8")
            store.reserve_external(j1["job_id"], "impl", "test_game", "live:op:1", {"target": {"game_id": 2}, "role": "candidate"})
            with self.assertRaises(audit.AuditError):
                audit.audit_job(j1["job_id"], db_path=db_path, scheduler_db=sched_db, repo_root=root)
            j1_after = store.get(j1["job_id"])
            self.assertEqual(j1_after["in_flight"], {"games": 1, "submits": 0, "pending_ops": 1})

    def test_summarize_paired_report_and_seat_swap_audit_guard(self):
        plan = {
            "rules": "Silver:abc",
            "baseline_sha256": "a" * 64,
            "candidate_sha256": "b" * 64,
            "min_pairs": 2,
            "min_gain": 0.0,
            "pairs": [
                {"game_id": 10, "seat": 0, "opponent": 1, "options": "shipsPerPlayer=1", "scores": [0, 1]},
                {"game_id": 11, "seat": 1, "opponent": 2, "options": "shipsPerPlayer=3", "scores": [1, 0]},
            ],
        }
        report = {
            "verdict": "PASS",
            "reasons": [],
            "complete": 2,
            "improved": 1,
            "unchanged": 1,
            "worsened": 0,
            "mean_gain": 0.5,
            "policy": {"rules": "Silver:abc", "min_pairs": 2, "min_gain": 0.0},
            "pairs": [
                {
                    "game_id": 10,
                    "seat": 0,
                    "baseline": {"result": "lost", "scores": [0, 5]},
                    "candidate": {"result": "won", "scores": [5, 0]},
                    "gain": 1,
                },
                {
                    "game_id": 11,
                    "seat": 1,
                    "baseline": {"result": "won", "scores": [0, 5]},
                    "candidate": {"result": "won", "scores": [0, 7]},
                    "gain": 0,
                },
            ],
        }
        summary = publish.summarize_paired_report(plan, report, ticket_id="T-1", group_option="shipsPerPlayer", group_opponent=1)
        self.assertEqual(summary["baseline"], {"wins": 1, "draws": 0, "losses": 1, "faults": 0})
        self.assertEqual(summary["candidate"], {"wins": 2, "draws": 0, "losses": 0, "faults": 0})
        self.assertEqual(summary["by_seat"]["0"], {"pairs": 1, "baseline_wdl": [0, 0, 1], "candidate_wdl": [1, 0, 0], "mean_gain": 1.0})
        self.assertEqual(summary["by_seat"]["1"], {"pairs": 1, "baseline_wdl": [1, 0, 0], "candidate_wdl": [1, 0, 0], "mean_gain": 0.0})
        self.assertEqual(summary["by_option"]["groups"]["1"]["mean_gain"], 1.0)
        self.assertEqual(summary["by_option"]["groups"]["3"]["mean_gain"], 0.0)

        groups = summary["by_opponent"]["groups"]
        self.assertEqual(groups["present"]["mean_gain"], 1.0)
        self.assertEqual(groups["absent"]["mean_gain"], 0.0)

        # Reject mismatched pair identity.
        bad_report = dict(report, pairs=[dict(report["pairs"][0], seat=1), report["pairs"][1]])
        with self.assertRaises(publish.HygieneError):
            publish.summarize_paired_report(plan, bad_report)

    def test_campaign_cli_set_active_release_and_checkpoint_goal_reached(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "campaigns.sqlite3"
            obj = {
                "campaign_id": "demo-camp",
                "product": "demo_game",
                "connector": "codingame",
                "goal_predicate": {
                    "target_metric": "tier",
                    "operator": "==",
                    "target_value": "Legend",
                    "require_settled": True,
                    "min_settled_samples": 1,
                },
                "budgets": {
                    "cost_meter": "m1",
                    "max_cost_units": 5,
                    "max_wall_seconds": 3600,
                    "max_tickets": 5,
                    "max_external_evals": 40,
                    "max_releases": 3,
                    "max_stagnant_cycles": 2,
                },
                "authority": {"release_authorized": True, "rollback_authorized": False},
            }
            obj_path = root / "obj.json"
            obj_path.write_text(json.dumps(obj), encoding="utf-8")
            snap_path = root / "snap.json"
            snap_path.write_text(
                json.dumps(
                    {
                        "release_id": 100,
                        "tier": "Legend",
                        "in_progress": False,
                        "percentage": 100,
                        "score": 25.5,
                        "samples": 110,
                    }
                ),
                encoding="utf-8",
            )

            def cli(*args):
                out = subprocess.check_output(
                    [sys.executable, "-m", "factory.campaign", "--db", str(db), *args],
                    cwd=ROOT,
                    text=True,
                )
                return json.loads(out)

            cli("create", str(obj_path))
            c1 = cli("set-active", "demo-camp", "--ticket-id", "D-001", "--increment-tickets")
            self.assertEqual(c1["active_ticket_id"], "D-001")
            self.assertEqual(c1["usage"]["tickets_used"], 1)
            c2 = cli(
                "record-release",
                "demo-camp",
                "--release-id",
                "100",
                "--source-sha256",
                "a" * 64,
                "--archive-path",
                "products/demo/100.cpp",
                "--evals-used",
                "16",
            )
            self.assertEqual(c2["state"], "OBSERVE")
            self.assertEqual(c2["usage"]["releases_used"], 1)
            self.assertEqual(c2["usage"]["external_evals_used"], 16)
            c3 = cli(
                "checkpoint",
                "demo-camp",
                "--tier",
                "Legend",
                "--env-fingerprint",
                "Legend:abc",
                "--snapshot-json",
                str(snap_path),
                "--settlement-waits",
                "3",
            )
            self.assertEqual(c3["state"], "GOAL_REACHED")
            self.assertEqual(c3["tier"], "Legend")
            self.assertEqual(c3["usage"]["settlement_waits"], 3)

    def test_observe_poll_and_sync_submission_multi_league(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prod = _FakeProduct(root / "runs")
            db = root / "telemetry.sqlite3"
            store = observe.TelemetryStore(db)
            src_code = "int main(){return 0;}\n"
            src_sha = digest(src_code.encode("utf-8"))

            battles = [
                {"game_id": 1, "done": True, "ended_at": "2026-12-30T17:30:00Z"},
                {"game_id": 2, "done": True, "ended_at": "2026-12-30T19:10:00Z"},
                {"game_id": 3, "done": True, "ended_at": "2026-12-30T20:45:00Z"},
            ]
            logs = {
                1: {"game_id": 1, "agents": [{"me": True, "index": 0}, {"me": False, "index": 1}], "scores": [10, 0], "frames": [{}] * 21},
                2: {"game_id": 2, "agents": [{"me": True, "index": 1}, {"me": False, "index": 0}], "scores": [0, 10], "frames": [{}] * 21},
                3: {"game_id": 3, "agents": [{"me": True, "index": 0}, {"me": False, "index": 1}], "scores": [0, 10], "frames": [{}] * 21},
            }

            class FakeConn:
                def list_releases(self, pid):
                    return [{"submission_id": 999, "submitted_at": "2026-12-30T17:00:00Z"}]

                def readback_artifact(self, pid, sid):
                    return {"release_id": sid, "code": src_code, "sha256": src_sha}

                def get_env(self, pid):
                    return {"tier": "Legend", "env_fingerprint": "Legend:samehash"}

                def get_progress(self, pid):
                    return {
                        "release_id": 999,
                        "tier": "Legend",
                        "in_progress": False,
                        "percentage": 100,
                        "score": 25.0,
                        "boss_score": None,
                        "rank": 100,
                        "total": 5000,
                        "tier_rank": 100,
                        "tier_total": 200,
                        "limits": {"requests": {"remaining": 100, "resets_in_seconds": 60}},
                        "raw": {
                            "league_history": [
                                {"league": "Silver", "entered_at": "2026-11-01T00:00:00Z"},
                                {"league": "Gold", "entered_at": "2026-12-30T18:55:00Z"},
                                {"league": "Legend", "entered_at": "2026-12-30T20:30:00Z"},
                            ]
                        },
                    }

                def list_outcomes(self, pid, cursor=None, *, submission_id=None, limit=100):
                    return {"battles": battles, "next_before": None}

                def fetch_outcome(self, gid):
                    return {"log": logs[gid]}

            conn = FakeConn()
            sched = scheduler.ResourceScheduler(root / "sched.sqlite3", root / "ext.lock")
            polled = observe.poll_progress(
                prod,
                submission_id=999,
                connector=conn,
                scheduler=sched,
                trace_dir=root / "poll",
                sleep_fn=lambda _: None,
            )
            self.assertEqual(polled["tier"], "Legend")
            self.assertEqual(polled["polls"], 1)

            synced = store.sync_submission(
                prod,
                "code_royale",
                999,
                archive_dir=root / "sync",
                ticket_id="CR-999",
                source_sha256=src_sha,
                league_rules={"Silver": "Silver:silverhash", "Gold": "Gold:goldhash"},
                jobs_db=root / "no_jobs.sqlite3",
                connector=conn,
                scheduler=sched,
                export=True,
                out_path=root / "attribution.json",
                sleep_fn=lambda _: None,
            )
            self.assertEqual(synced["completed_battles"], 3)
            self.assertEqual(synced["matched_battles"], 3)
            self.assertEqual([s["league"] for s in synced["slices"]], ["Silver", "Gold", "Legend"])
            self.assertEqual(
                [s["rules"] for s in synced["slices"]],
                ["Silver:silverhash", "Gold:goldhash", "Legend:samehash"],
            )
            self.assertEqual([s["inserted"] for s in synced["slices"]], [1, 1, 1])

            rep = json.loads((root / "attribution.json").read_text(encoding="utf-8"))
            self.assertEqual(len(rep["releases"]), 3)
            self.assertEqual([r["league"] for r in rep["releases"]], ["Silver", "Gold", "Legend"])

    def test_connector_list_outcomes_submission_id_and_run_plan_baseline_language(self):
        from factory import connector as connector_mod

        calls = []

        def capture(path, payload=None):
            calls.append((path, payload))
            return {"battles": [], "next_before": None}

        conn = connector_mod.CodinGameConnector(request_fn=capture)
        conn.list_outcomes("demo", cursor=99, limit=50, submission_id=42)
        conn.list_outcomes("demo", cursor=99, limit=50)
        self.assertEqual(
            [c[0] for c in calls],
            [
                "/puzzles/demo/battles?limit=50&submission=42&before=99",
                "/puzzles/demo/battles?limit=50&before=99",
            ],
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runs = root / "runs"
            runs.mkdir()
            db_path = root / "tickets.sqlite3"
            prod = _FakeProduct(runs)
            store = support.isolated_store(root)
            q = store.queue
            q.create(
                "code_royale",
                {"id": "CR-903", "priority": 1, "title": "Cross-lang plan", "evidence": "ev", "criteria": "crit", "replays": []},
                "impl",
            )
            job = store.start("CR-903", "impl")
            base_src = root / "baseline.py"
            base_src.write_text("print('0 0')\n", encoding="utf-8")
            cand_src = root / "candidate.cpp"
            cand_src.write_text("int main(){return 0;}\n", encoding="utf-8")
            cand_bin = root / "candidate.bin"
            cand_bin.write_bytes(b"ELF")
            store.freeze_candidate(job["job_id"], "impl", cand_src, cand_bin)

            rules_fp = "Gold:" + digest(b"rules")
            plan_path = root / "plan.json"
            plan = {
                "rules": rules_fp,
                "baseline_sha256": digest(base_src.read_bytes()),
                "candidate_sha256": digest(cand_src.read_bytes()),
                "min_pairs": 1,
                "min_gain": 0.125,
                "pairs": [
                    {
                        "game_id": 100,
                        "options": "seed=1",
                        "seat": 0,
                        "opponent": 55,
                        "scores": [0.0, 0.0],
                    }
                ],
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")

            sent_languages = []
            next_gid = [2000]

            def fake_send(path, payload=None):
                if path == f"/puzzles/{prod.ID}":
                    return {
                        "league": "Gold",
                        "statement": "rules",
                        "limits": {"requests": {"remaining": 100}},
                    }
                if path == f"/puzzles/{prod.ID}/test-games":
                    sent_languages.append(payload["language"])
                    next_gid[0] += 1
                    is_cand = payload["language"] == "C++"
                    return {
                        "status": "done",
                        "limits": {"requests": {"remaining": 99}},
                        "log": {
                            "game_id": next_gid[0],
                            "game_options": "seed=1",
                            "agents": [
                                {"index": 0, "me": True, "agent_id": 1},
                                {"index": 1, "me": False, "agent_id": 55},
                            ],
                            "scores": [10.0, 0.0] if is_cand else [0.0, 10.0],
                            "frames": [{"frame": 0}],
                        },
                    }
                raise AssertionError(f"Unexpected path: {path}")

            result, _ = store.run_paired_plan(
                job["job_id"],
                "impl",
                prod,
                plan_path,
                base_src,
                language="C++",
                baseline_language="Python3",
                delay_seconds=0,
                check_limits=False,
                send=fake_send,
            )
            self.assertEqual(sent_languages, ["Python3", "C++"])
            self.assertEqual(result["verdict"], "PASS")
            self.assertEqual(result["mean_gain"], 1.0)


if __name__ == "__main__":
    unittest.main()
