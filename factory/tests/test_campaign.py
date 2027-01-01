"""Offline tests for TicketPlanner, LessonStore and CampaignController (M6)."""

from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from factory import campaign, job, meter, observe, planner, scheduler, tickets
from factory.runner import digest


class CampaignAndPlannerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.queue = tickets.Queue(self.root / "runs" / "tickets.sqlite3", products=["demo"])
        self.jstore = job.JobStore(self.root / "runs" / "tickets.sqlite3", products=["demo"])
        self.tstore = observe.TelemetryStore(self.root / "runs" / "telemetry.sqlite3")
        self.sched = scheduler.ResourceScheduler(self.root / "runs" / "scheduler.sqlite3")
        self.cstore = campaign.CampaignStore(self.root / "runs" / "campaigns.sqlite3")
        self.meter = meter.LedgerCostMeter(
            "camp-m", unit="units", cap=50, db_path=self.root / "runs" / "meters.sqlite3"
        )

    def test_campaign_store_list_does_not_break_annotations(self):
        self.assertEqual(self.cstore.list(), [])
        created = self.cstore.create(self._base_objective("camp-ann"))
        self.assertEqual(self.cstore.list("demo")[0]["campaign_id"], created["campaign_id"])
        self.assertEqual(self.cstore.events("camp-ann")[0]["action"], "create")

    def test_lesson_store_and_ticket_planner_ranking_and_dedup(self):
        lessons = planner.LessonStore(self.root / "lessons.json")
        lessons.add("L-GLOBAL", scope="global", category="perf", summary="Flush output every turn")
        lessons.add("L-ENV1", scope="demo", category="perf", summary="Env1 tuning", env_fingerprint="T1:a")
        lessons.add("L-ENV2", scope="demo", category="perf", summary="Env2 tuning", env_fingerprint="T2:b")
        lessons.add("L-OLD", scope="demo", category="perf", summary="Retired", active=False)

        got = lessons.retrieve(product="demo", category="perf", env_fingerprint="T2:b")
        self.assertEqual([l["lesson_id"] for l in got], ["L-ENV2", "L-GLOBAL"])
        lessons.retire("L-ENV2")
        self.assertEqual(
            [l["lesson_id"] for l in lessons.retrieve(product="demo", category="perf", env_fingerprint="T2:b")],
            ["L-GLOBAL"],
        )

        tp = planner.TicketPlanner()
        findings = [
            {
                "finding_id": "f-low",
                "category": "perf",
                "severity": 2,
                "frequency": 99,
                "summary": "Lower priority",
                "suggested_acceptance": "Fix low",
            },
            {
                "finding_id": "f-top",
                "category": "perf",
                "severity": 1,
                "frequency": 12,
                "summary": "Top finding",
                "suggested_acceptance": "Fix top",
                "sample_ids": [101],
            },
            {
                "finding_id": "f-exh",
                "category": "perf",
                "severity": 1,
                "frequency": 50,
                "summary": "Already exhausted",
                "suggested_acceptance": "Skip me",
            },
        ]
        res1 = tp.synthesize(
            "demo",
            findings=findings,
            env_fingerprint="T2:b",
            queue=self.queue,
            lesson_store=lessons,
            exhausted_finding_ids=["f-exh"],
        )
        self.assertEqual(res1["action"], "created")
        self.assertEqual(res1["ticket"]["id"], "DEM-001")
        self.assertIn("[finding:f-top]", res1["ticket"]["evidence"])
        self.assertIn("L-GLOBAL", res1["ticket"]["evidence"])

        # Re-running skips f-top (open ticket) and f-exh, creating DEM-002 for f-low.
        res2 = tp.synthesize(
            "demo",
            findings=findings,
            env_fingerprint="T2:b",
            queue=self.queue,
            lesson_store=lessons,
            exhausted_finding_ids=["f-exh"],
        )
        self.assertEqual(res2["ticket"]["id"], "DEM-002")
        self.assertEqual(set(res2["skipped_duplicates"]), {"f-top", "f-exh"})

        # All findings exhausted/open -> stagnant.
        res3 = tp.synthesize(
            "demo",
            findings=findings,
            env_fingerprint="T2:b",
            queue=self.queue,
            exhausted_finding_ids=["f-exh"],
        )
        self.assertEqual(res3["action"], "stagnant")

    def _base_objective(self, cid="camp-1", **overrides):
        obj = {
            "campaign_id": cid,
            "product": "demo",
            "connector": "mock",
            "goal_predicate": {
                "target_metric": "tier",
                "operator": ">=",
                "target_value": "T3",
                "require_settled": True,
                "min_settled_samples": 100,
            },
            "budgets": {
                "cost_meter": "camp-m",
                "max_cost_units": 50,
                "max_wall_seconds": 3600,
                "max_tickets": 10,
                "max_external_evals": 100,
                "max_releases": 5,
                "max_stagnant_cycles": 3,
            },
            "authority": {"release_authorized": True, "rollback_authorized": True},
            "stop_policy": {
                "on_budget": "STOPPED_BUDGET",
                "on_stagnation": "STOPPED_STAGNATION",
                "on_ambiguity": "BLOCKED_MANUAL",
            },
        }
        obj.update(overrides)
        return obj

    def test_full_campaign_lifecycle_across_env_change_to_goal_reached(self):
        cand1 = self.root / "cand1.cpp"
        cand1.write_text("int main(){return 1;}\n")
        cand2 = self.root / "cand2.cpp"
        cand2.write_text("int main(){return 2;}\n")
        env_t1 = "T1:" + digest(b"v1")
        env_t2 = "T2:" + digest(b"v2")
        env_t3 = "T3:" + digest(b"v3")

        subs = []
        stage = [0]
        # Stage 0: initial T1, no release
        # Stage 1: after release 1 -> T1 in_progress (WAIT_SETTLEMENT)
        # Stage 2: next observe -> T2 env change (triggers MIGRATION)
        # Stage 3: after migration -> T2 settled below goal (triggers DIAGNOSE -> release 2)
        # Stage 4: after release 2 -> T3 settled at goal (GOAL_REACHED)

        class MockConn:
            def whoami(self):
                return {"user": "owner"}

            def get_env(self, product_id):
                if stage[0] <= 1:
                    return {"env_fingerprint": env_t1, "tier": "T1"}
                if stage[0] <= 3:
                    return {"env_fingerprint": env_t2, "tier": "T2"}
                return {"env_fingerprint": env_t3, "tier": "T3"}

            def get_progress(self, product_id):
                rid = subs[0]["submission_id"] if subs else None
                if stage[0] == 1:
                    stage[0] = 2
                    return {"release_id": rid, "tier": "T1", "in_progress": True, "percentage": 20, "score": 10.0}
                if stage[0] == 2:
                    return {"release_id": rid, "tier": "T2", "in_progress": False, "percentage": 100, "score": 15.0}
                if stage[0] == 3:
                    return {"release_id": rid, "tier": "T2", "in_progress": False, "percentage": 100, "score": 16.0}
                if stage[0] >= 4:
                    return {"release_id": rid, "tier": "T3", "in_progress": False, "percentage": 100, "score": 25.0}
                return {"release_id": None, "tier": "T1", "in_progress": None, "percentage": 0, "score": None}

            def get_limits(self, product_id):
                return {"requests": {"remaining": 50}, "submits": {"remaining": 10}}

            def list_releases(self, product_id):
                return list(subs)

            def submit_artifact(self, product_id, artifact):
                new_id = 1000 + len(subs) + 1
                subs.insert(0, {"submission_id": new_id, "code": artifact["code"]})
                stage[0] = 1 if len(subs) == 1 else 4
                return {"release_id": new_id}

            def readback_artifact(self, product_id, release_id):
                found = next(s for s in subs if s["submission_id"] == release_id)
                return {"release_id": release_id, "code": found["code"], "sha256": digest(found["code"].encode("utf-8"))}

        def diagnose(telemetry_slice, recent_tickets):
            return [
                {
                    "finding_id": f"imp-{stage[0]}",
                    "category": "opt",
                    "severity": 1,
                    "frequency": 5,
                    "summary": f"Improvement for stage {stage[0]}",
                    "suggested_acceptance": "Pass gates",
                }
            ]

        bootstrapped = [False]
        migrated = [False]

        def bootstrap_fn(_camp):
            bootstrapped[0] = True
            return {"ok": True}

        def migrate_fn(_camp):
            migrated[0] = True
            if stage[0] == 2:
                stage[0] = 3
            return {"ok": True}

        def execute_ticket_fn(camp, ticket_id):
            path = cand1 if len(subs) == 0 else cand2
            return {
                "verdict": "APPROVED",
                "source_path": str(path),
                "source_sha256": digest(path.read_bytes()),
                "evals_used": 2,
            }

        self.cstore.create(self._base_objective())
        ctrl = campaign.CampaignController(
            self.cstore,
            connector=MockConn(),
            scheduler=self.sched,
            queue=self.queue,
            job_store=self.jstore,
            telemetry_store=self.tstore,
            meter=self.meter,
            product_mod=SimpleNamespace(ID="demo-id", diagnose=diagnose),
            tier_order=("T1", "T2", "T3"),
        )
        final = ctrl.run_until_stop(
            "camp-1",
            max_steps=40,
            bootstrap_fn=bootstrap_fn,
            migrate_fn=migrate_fn,
            is_bootstrapped_fn=lambda _c: bootstrapped[0],
            is_compatible_fn=lambda _c: False,
            execute_ticket_fn=execute_ticket_fn,
        )
        self.assertEqual(final["state"], "GOAL_REACHED")
        self.assertEqual(final["usage"]["releases_used"], 2)
        self.assertEqual(final["usage"]["tickets_used"], 2)
        self.assertEqual(final["usage"]["external_evals_used"], 4)
        self.assertTrue(bootstrapped[0])
        self.assertTrue(migrated[0])

        states = [e["state"] for e in self.cstore.events("camp-1")]
        for required_state in (
            "DISCOVER_ENV",
            "BOOTSTRAP",
            "DIAGNOSE",
            "PLAN_TICKET",
            "EXECUTE_JOB",
            "RELEASE",
            "OBSERVE",
            "WAIT_SETTLEMENT",
            "ENV_CHANGED",
            "MIGRATION",
            "GOAL_REACHED",
        ):
            self.assertIn(required_state, states)

        # Telemetry holds distinct context slices with zero mixing.
        rep = self.tstore.attribution_report("demo")
        self.assertEqual(len({r["rules"] for r in rep["releases"]}), 3)

    def test_budget_stagnation_rollback_quota_and_blocked_terminations(self):
        env_fp = "T1:" + digest(b"v1")

        class BasicConn:
            def whoami(self):
                return {"user": "owner"}

            def get_env(self, _pid):
                return {"env_fingerprint": env_fp, "tier": "T1"}

            def get_progress(self, _pid):
                return {"release_id": 1, "tier": "T1", "in_progress": False, "percentage": 100, "score": 5.0}

            def get_limits(self, _pid):
                return {"requests": {"remaining": 20}, "submits": {"remaining": 5}}

            def list_releases(self, _pid):
                return [{"submission_id": 1}]

            def submit_artifact(self, _pid, artifact):
                return {"release_id": 2}

            def readback_artifact(self, _pid, release_id):
                return {"release_id": release_id, "code": prev.read_text(), "sha256": digest(prev.read_bytes())}

        # 1. STOPPED_STAGNATION when candidates keep returning HOLD.
        self.cstore.create(
            self._base_objective(
                "camp-stag",
                budgets={
                    "cost_meter": "camp-m",
                    "max_cost_units": 50,
                    "max_wall_seconds": 3600,
                    "max_tickets": 10,
                    "max_external_evals": 100,
                    "max_releases": 5,
                    "max_stagnant_cycles": 2,
                },
            )
        )
        ctrl = campaign.CampaignController(
            self.cstore,
            connector=BasicConn(),
            scheduler=self.sched,
            queue=self.queue,
            job_store=self.jstore,
            telemetry_store=self.tstore,
            meter=self.meter,
            product_mod=SimpleNamespace(
                ID="demo-id",
                diagnose=lambda _t, _r: [
                    {"finding_id": f"x-{i}", "category": "c", "severity": 1, "frequency": 1, "summary": f"S{i}", "suggested_acceptance": "a"}
                    for i in range(5)
                ],
            ),
            tier_order=("T1", "T2", "T3"),
        )
        stag = ctrl.run_until_stop(
            "camp-stag",
            max_steps=30,
            execute_ticket_fn=lambda _c, _t: {"verdict": "HOLD", "evals_used": 1},
        )
        self.assertEqual(stag["state"], "STOPPED_STAGNATION")

        # 2. STOPPED_BUDGET when cost meter is exhausted.
        spent_m = meter.LedgerCostMeter("spent", unit="u", cap=1, db_path=self.root / "runs" / "spent.sqlite3")
        r = spent_m.reserve(1)
        spent_m.commit(r, 1)
        self.cstore.create(self._base_objective("camp-bud"))
        ctrl_b = campaign.CampaignController(
            self.cstore,
            connector=BasicConn(),
            scheduler=self.sched,
            queue=self.queue,
            job_store=self.jstore,
            telemetry_store=self.tstore,
            meter=spent_m,
            tier_order=("T1", "T2", "T3"),
        )
        bud = ctrl_b.run_until_stop("camp-bud", max_steps=10)
        self.assertEqual(bud["state"], "STOPPED_BUDGET")

        # 3. ROLLBACK + WAIT_QUOTA + RECONCILE -> BLOCKED_MANUAL.
        prev = self.root / "prev.cpp"
        prev.write_text("int main(){return 9;}\n")
        rb_obj = self._base_objective(
            "camp-rb",
            rollback_policy={"metric": "score", "operator": "<", "threshold": 10.0, "require_settled": True, "min_samples": 1},
        )
        camp_rb = self.cstore.create(rb_obj)
        camp_rb["archived_releases"] = [
            {"release_id": 0, "source_sha256": digest(prev.read_bytes()), "archive_path": str(prev)}
        ]
        self.cstore.save(camp_rb)

        quota_once = [True]

        def flaky_exec(_c, _t):
            if quota_once[0]:
                quota_once[0] = False
                raise scheduler.QuotaWait("wait", wait_seconds=10)
            raise scheduler.ReconciliationRequired("op-1", "k-1", "ambiguous")

        class UnresolvableSched(scheduler.ResourceScheduler):
            def reconcile_pending(self, _conn, *, account="default", max_attempts=3):
                return {"resolved": [], "failed": [], "pending": [], "blocked_manual": ["op-1"]}

        ctrl_rb = campaign.CampaignController(
            self.cstore,
            connector=BasicConn(),
            scheduler=UnresolvableSched(self.root / "runs" / "sched_rb.sqlite3"),
            queue=self.queue,
            job_store=self.jstore,
            telemetry_store=self.tstore,
            meter=self.meter,
            product_mod=SimpleNamespace(
                ID="demo-id",
                diagnose=lambda _t, _r: [
                    {"finding_id": "rb-f1", "category": "c", "severity": 1, "frequency": 1, "summary": "Fix", "suggested_acceptance": "a"}
                ],
            ),
            tier_order=("T1", "T2", "T3"),
        )
        final_rb = ctrl_rb.run_until_stop("camp-rb", max_steps=25, execute_ticket_fn=flaky_exec)
        self.assertEqual(final_rb["state"], "BLOCKED_MANUAL")
        rb_states = [e["state"] for e in self.cstore.events("camp-rb")]
        self.assertIn("ROLLBACK", rb_states)
        self.assertIn("WAIT_QUOTA", rb_states)
        self.assertIn("RECONCILE", rb_states)
        self.assertEqual(final_rb["usage"]["releases_used"], 1)


if __name__ == "__main__":
    unittest.main()
