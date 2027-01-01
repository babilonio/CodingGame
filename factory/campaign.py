"""Domain-agnostic persistent campaign controller and objective state machine (M6).

Drives one product toward a bounded machine-readable CampaignObjective using
the Layer 2 ticket queue, Layer 3 job runner, context-keyed telemetry, planner,
environment connector and global resource scheduler. Contains zero game rules.
Run `python3 -m factory.campaign --help`.
"""

from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
import json
import operator
from pathlib import Path
import sqlite3
import time
from typing import Any

from factory import meter as meter_mod, planner as planner_mod, scheduler as scheduler_mod, tickets

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "runs" / "factory" / "campaigns.sqlite3"

TERMINAL_STATES = frozenset(
    {"GOAL_REACHED", "STOPPED_BUDGET", "STOPPED_STAGNATION", "BLOCKED_MANUAL"}
)
ACTIVE_STATES = frozenset(
    {
        "INIT",
        "DISCOVER_ENV",
        "BOOTSTRAP",
        "OBSERVE",
        "WAIT_SETTLEMENT",
        "ENV_CHANGED",
        "MIGRATION",
        "ROLLBACK",
        "DIAGNOSE",
        "PLAN_TICKET",
        "EXECUTE_JOB",
        "WAIT_QUOTA",
        "RECONCILE",
        "RELEASE",
    }
)
VALID_STATES = ACTIVE_STATES | TERMINAL_STATES
_OPS = {
    "==": operator.eq,
    "!=": operator.ne,
    ">=": operator.ge,
    "<=": operator.le,
    ">": operator.gt,
    "<": operator.lt,
}


class CampaignError(ValueError):
    """Invalid campaign objective, transition or configuration."""


def validate_objective(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise CampaignError("Campaign objective must be a JSON object")
    cid = tickets.field(raw.get("campaign_id"), "campaign_id", 64)
    product = tickets.field(raw.get("product"), "product", 64)
    connector_name = tickets.field(raw.get("connector", "codingame"), "connector", 64)
    goal = raw.get("goal_predicate")
    if not isinstance(goal, dict):
        raise CampaignError("goal_predicate must be a JSON object")
    metric = tickets.field(goal.get("target_metric"), "target_metric", 64)
    op = goal.get("operator", ">=")
    if op not in _OPS:
        raise CampaignError(f"Unsupported goal operator: {op!r}")
    if "target_value" not in goal:
        raise CampaignError("goal_predicate requires target_value")
    req_settled = goal.get("require_settled", True)
    if type(req_settled) is not bool:
        raise CampaignError("require_settled must be boolean")
    min_samples = goal.get("min_settled_samples", 0)
    if type(min_samples) is not int or min_samples < 0:
        raise CampaignError("min_settled_samples must be a non-negative integer")

    budgets = raw.get("budgets")
    if not isinstance(budgets, dict):
        raise CampaignError("budgets must be a JSON object")
    cost_meter = tickets.field(budgets.get("cost_meter", "unknown"), "cost_meter", 64)
    clean_budgets = {"cost_meter": cost_meter}
    for key in (
        "max_cost_units",
        "max_wall_seconds",
        "max_tickets",
        "max_external_evals",
        "max_releases",
        "max_stagnant_cycles",
    ):
        val = budgets.get(key)
        if type(val) is not int or val < 0:
            raise CampaignError(f"budgets.{key} must be a non-negative integer")
        clean_budgets[key] = val
    if clean_budgets["max_wall_seconds"] < 1:
        raise CampaignError("budgets.max_wall_seconds must be at least 1")

    authority = raw.get("authority") or {}
    if not isinstance(authority, dict):
        raise CampaignError("authority must be a JSON object")
    rel_auth = authority.get("release_authorized", False)
    rb_auth = authority.get("rollback_authorized", False)
    if type(rel_auth) is not bool or type(rb_auth) is not bool:
        raise CampaignError("authority flags must be boolean")

    stop_policy = raw.get("stop_policy") or {}
    if not isinstance(stop_policy, dict):
        raise CampaignError("stop_policy must be a JSON object")
    clean_stop = {
        "on_budget": stop_policy.get("on_budget", "STOPPED_BUDGET"),
        "on_stagnation": stop_policy.get("on_stagnation", "STOPPED_STAGNATION"),
        "on_ambiguity": stop_policy.get("on_ambiguity", "BLOCKED_MANUAL"),
    }
    for k, v in clean_stop.items():
        if v not in TERMINAL_STATES:
            raise CampaignError(f"stop_policy.{k} must be a terminal state, got {v!r}")

    rollback_policy = raw.get("rollback_policy")
    if rollback_policy is not None:
        if not isinstance(rollback_policy, dict):
            raise CampaignError("rollback_policy must be a JSON object")
        if "metric" in rollback_policy and rollback_policy.get("operator", "<") not in _OPS:
            raise CampaignError("rollback_policy.operator is invalid")

    return {
        "campaign_id": cid,
        "product": product,
        "connector": connector_name,
        "goal_predicate": {
            "target_metric": metric,
            "operator": op,
            "target_value": goal["target_value"],
            "require_settled": req_settled,
            "min_settled_samples": min_samples,
        },
        "budgets": clean_budgets,
        "authority": {
            "release_authorized": rel_auth,
            "rollback_authorized": rb_auth,
        },
        "stop_policy": clean_stop,
        "rollback_policy": rollback_policy,
    }


def evaluate_goal_predicate(
    predicate: dict[str, Any], snapshot: dict[str, Any], *, tier_order=None
) -> bool:
    """Evaluate a goal predicate against a normalized observation snapshot."""
    if not isinstance(snapshot, dict):
        return False
    if predicate.get("require_settled", True) and snapshot.get("in_progress") is not False:
        return False
    samples = snapshot.get("samples", snapshot.get("battles", 0))
    if type(samples) is int and samples < predicate.get("min_settled_samples", 0):
        return False
    metric = predicate["target_metric"]
    if metric not in snapshot or snapshot[metric] is None:
        return False
    actual = snapshot[metric]
    target = predicate["target_value"]
    op_fn = _OPS[predicate["operator"]]
    if tier_order is not None and actual in tier_order and target in tier_order:
        return bool(op_fn(tier_order.index(actual), tier_order.index(target)))
    try:
        return bool(op_fn(actual, target))
    except TypeError:
        return False


def _breaches_rollback(policy: dict[str, Any] | None, snapshot: dict[str, Any]) -> bool:
    if not policy or not isinstance(snapshot, dict):
        return False
    if policy.get("require_settled", True) and snapshot.get("in_progress") is not False:
        return False
    min_samples = policy.get("min_samples", 1)
    samples = snapshot.get("samples", snapshot.get("battles", 0))
    if type(samples) is int and samples < min_samples:
        return False
    metric = policy.get("metric")
    if not metric or metric not in snapshot or snapshot[metric] is None:
        return False
    op_fn = _OPS[policy.get("operator", "<")]
    try:
        return bool(op_fn(snapshot[metric], policy["threshold"]))
    except TypeError:
        return False


class CampaignStore:
    """SQLite persistence for long-lived campaign records and transition events."""

    def __init__(self, path: Path = DATABASE):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.transaction() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS campaigns(
                campaign_id TEXT PRIMARY KEY,
                product TEXT NOT NULL,
                state TEXT NOT NULL,
                spec TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS campaign_events(
                seq INTEGER PRIMARY KEY,
                campaign_id TEXT NOT NULL REFERENCES campaigns(campaign_id),
                time REAL NOT NULL,
                state TEXT NOT NULL,
                action TEXT NOT NULL,
                detail TEXT NOT NULL)"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS camp_events_id ON campaign_events(campaign_id, seq)"
            )

    @contextmanager
    def transaction(self, write: bool = True):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def create(self, objective: dict[str, Any], now: float | None = None) -> dict[str, Any]:
        obj = validate_objective(objective)
        ts = time.time() if now is None else now
        record = {
            "campaign_id": obj["campaign_id"],
            "product": obj["product"],
            "objective": obj,
            "state": "INIT",
            "env_fingerprint": None,
            "tier": None,
            "active_artifact": None,
            "active_ticket_id": None,
            "pending_release": None,
            "pending_findings": [],
            "exhausted_findings": [],
            "archived_releases": [],
            "wait_return_state": None,
            "wait_seconds": 0,
            "usage": {
                "tickets_used": 0,
                "external_evals_used": 0,
                "releases_used": 0,
                "stagnant_cycles": 0,
                "settlement_waits": 0,
                "quota_waits": 0,
            },
            "stop_reason": "",
            "created_at": ts,
            "updated_at": ts,
        }
        with self.transaction() as db:
            exists = db.execute(
                "SELECT 1 FROM campaigns WHERE campaign_id=?", (obj["campaign_id"],)
            ).fetchone()
            if exists is not None:
                raise CampaignError(f"Campaign {obj['campaign_id']!r} already exists")
            db.execute(
                "INSERT INTO campaigns(campaign_id, product, state, spec, created_at, updated_at) VALUES(?,?,?,?,?,?)",
                (obj["campaign_id"], obj["product"], "INIT", json.dumps(record), ts, ts),
            )
            db.execute(
                "INSERT INTO campaign_events(campaign_id, time, state, action, detail) VALUES(?,?,?,?,?)",
                (obj["campaign_id"], ts, "INIT", "create", json.dumps({"product": obj["product"]})),
            )
        return record

    def get(self, campaign_id: str) -> dict[str, Any]:
        with self.transaction(write=False) as db:
            row = db.execute(
                "SELECT spec FROM campaigns WHERE campaign_id=?", (campaign_id,)
            ).fetchone()
            if row is None:
                raise CampaignError(f"Unknown campaign {campaign_id!r}")
            return json.loads(row["spec"])

    def list(self, product: str | None = None) -> list[dict[str, Any]]:
        with self.transaction(write=False) as db:
            if product is None:
                rows = db.execute(
                    "SELECT spec FROM campaigns ORDER BY created_at ASC, campaign_id ASC"
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT spec FROM campaigns WHERE product=? ORDER BY created_at ASC, campaign_id ASC",
                    (product,),
                ).fetchall()
            return [json.loads(r["spec"]) for r in rows]

    def save(self, campaign: dict[str, Any], now: float | None = None) -> dict[str, Any]:
        if campaign["state"] not in VALID_STATES:
            raise CampaignError(f"Invalid campaign state: {campaign['state']!r}")
        ts = time.time() if now is None else now
        campaign["updated_at"] = ts
        with self.transaction() as db:
            db.execute(
                "UPDATE campaigns SET state=?, spec=?, updated_at=? WHERE campaign_id=?",
                (campaign["state"], json.dumps(campaign), ts, campaign["campaign_id"]),
            )
        return campaign

    def record_event(
        self,
        campaign_id: str,
        state: str,
        action: str,
        detail: dict[str, Any],
        now: float | None = None,
    ) -> None:
        ts = time.time() if now is None else now
        with self.transaction() as db:
            db.execute(
                "INSERT INTO campaign_events(campaign_id, time, state, action, detail) VALUES(?,?,?,?,?)",
                (campaign_id, ts, state, action, json.dumps(detail)),
            )

    def events(self, campaign_id: str) -> list[dict[str, Any]]:
        with self.transaction(write=False) as db:
            rows = db.execute(
                "SELECT seq, campaign_id, time, state, action, detail FROM campaign_events WHERE campaign_id=? ORDER BY seq ASC",
                (campaign_id,),
            ).fetchall()
            return [dict(r, detail=json.loads(r["detail"])) for r in rows]


class CampaignController:
    """Executes one durable transition at a time over the factory's domain-agnostic state machine."""

    def __init__(
        self,
        store: CampaignStore,
        *,
        connector,
        scheduler: scheduler_mod.ResourceScheduler,
        queue: tickets.Queue,
        job_store,
        telemetry_store,
        planner: planner_mod.TicketPlanner | None = None,
        meter: meter_mod.CostMeter | None = None,
        dispatcher=None,
        product_mod=None,
        tier_order=None,
        lesson_store: planner_mod.LessonStore | None = None,
        now_fn=time.time,
    ):
        self.store = store
        self.connector = connector
        self.scheduler = scheduler
        self.queue = queue
        self.job_store = job_store
        self.telemetry_store = telemetry_store
        self.planner = planner or planner_mod.TicketPlanner()
        self.meter = meter
        self.dispatcher = dispatcher
        self.product_mod = product_mod
        self.tier_order = tier_order
        self.lesson_store = lesson_store
        self.now_fn = now_fn

    def _product_id(self, camp: dict[str, Any]) -> str:
        if self.product_mod is not None and hasattr(self.product_mod, "ID"):
            return self.product_mod.ID
        return camp["product"]

    def _transition(self, camp: dict[str, Any], next_state: str, action: str, detail: dict[str, Any]):
        ts = self.now_fn()
        prev = camp["state"]
        camp["state"] = next_state
        self.store.save(camp, now=ts)
        self.store.record_event(
            camp["campaign_id"], next_state, action, dict(detail, from_state=prev), now=ts
        )
        return camp

    def _budget_exceeded_reason(self, camp: dict[str, Any]) -> str | None:
        budgets = camp["objective"]["budgets"]
        usage = camp["usage"]
        elapsed = self.now_fn() - camp["created_at"]
        if elapsed > budgets["max_wall_seconds"]:
            return f"Wall-clock budget exceeded ({elapsed:.1f}s > {budgets['max_wall_seconds']}s)"
        if self.meter is not None and self.meter.is_enforceable() and self.meter.remaining() <= 0:
            return f"Cost meter {self.meter.meter_id!r} exhausted"
        if budgets["max_cost_units"] > 0 and self.meter is not None and self.meter.is_enforceable():
            snap = self.meter.snapshot()
            if snap["committed"] >= budgets["max_cost_units"]:
                return f"Cumulative cost budget exhausted ({snap['committed']}/{budgets['max_cost_units']})"
        if budgets["max_tickets"] > 0 and usage["tickets_used"] > budgets["max_tickets"]:
            return f"Ticket budget exhausted ({usage['tickets_used']}/{budgets['max_tickets']})"
        if budgets["max_external_evals"] > 0 and usage["external_evals_used"] > budgets["max_external_evals"]:
            return f"External eval budget exhausted ({usage['external_evals_used']}/{budgets['max_external_evals']})"
        if budgets["max_releases"] > 0 and usage["releases_used"] > budgets["max_releases"]:
            return f"Release budget exhausted ({usage['releases_used']}/{budgets['max_releases']})"
        return None

    def _stop(self, camp: dict[str, Any], kind: str, reason: str):
        target = camp["objective"]["stop_policy"][kind]
        camp["stop_reason"] = reason
        return self._transition(camp, target, "stop", {"reason": reason, "policy_key": kind})

    def step(
        self,
        campaign_id: str,
        *,
        bootstrap_fn=None,
        migrate_fn=None,
        execute_ticket_fn=None,
        is_bootstrapped_fn=None,
        is_compatible_fn=None,
    ) -> dict[str, Any]:
        """Advance the campaign by exactly one state transition."""
        camp = self.store.get(campaign_id)
        state = camp["state"]
        if state in TERMINAL_STATES:
            return camp

        # Always check cumulative budget before non-terminal active work (except RECONCILE).
        if state != "RECONCILE":
            reason = self._budget_exceeded_reason(camp)
            if reason:
                return self._stop(camp, "on_budget", reason)

        pid = self._product_id(camp)
        obj = camp["objective"]
        budgets = obj["budgets"]
        usage = camp["usage"]

        if state == "INIT":
            return self._transition(camp, "DISCOVER_ENV", "init", {"product": camp["product"]})

        if state == "DISCOVER_ENV":
            env = self.connector.get_env(pid)
            prog = self.connector.get_progress(pid)
            camp["env_fingerprint"] = env["env_fingerprint"]
            camp["tier"] = env.get("tier") or prog.get("tier")
            if prog.get("release_id") is not None:
                camp["active_artifact"] = {
                    "release_id": prog["release_id"],
                    "source_sha256": None,
                    "archive_path": None,
                }
            bootstrapped = True if is_bootstrapped_fn is None else bool(is_bootstrapped_fn(camp))
            if not bootstrapped:
                return self._transition(
                    camp, "BOOTSTRAP", "discover", {"env_fingerprint": camp["env_fingerprint"]}
                )
            if camp["active_artifact"] is not None:
                return self._transition(
                    camp, "OBSERVE", "discover", {"env_fingerprint": camp["env_fingerprint"]}
                )
            return self._transition(
                camp, "DIAGNOSE", "discover", {"env_fingerprint": camp["env_fingerprint"]}
            )

        if state == "BOOTSTRAP":
            if bootstrap_fn is None:
                return self._stop(camp, "on_ambiguity", "No bootstrap worker attached")
            try:
                res = bootstrap_fn(camp) or {}
            except scheduler_mod.ReconciliationRequired as exc:
                return self._transition(camp, "RECONCILE", "bootstrap_reconcile", {"detail": str(exc)})
            if res.get("status") == "blocked":
                return self._stop(camp, "on_ambiguity", res.get("reason", "Bootstrap blocked"))
            if res.get("active_artifact"):
                camp["active_artifact"] = res["active_artifact"]
            if res.get("ok", True):
                nxt = "OBSERVE" if camp["active_artifact"] is not None else "DIAGNOSE"
                return self._transition(camp, nxt, "bootstrap_ok", {"status": res.get("status", "ok")})
            return self._stop(camp, "on_budget", res.get("reason", "Bootstrap failed"))

        if state == "OBSERVE":
            env = self.connector.get_env(pid)
            if camp["env_fingerprint"] and env["env_fingerprint"] != camp["env_fingerprint"]:
                prev_fp = camp["env_fingerprint"]
                camp["env_fingerprint"] = env["env_fingerprint"]
                camp["tier"] = env.get("tier")
                return self._transition(
                    camp,
                    "ENV_CHANGED",
                    "env_drift",
                    {"previous": prev_fp, "current": env["env_fingerprint"]},
                )
            prog = self.connector.get_progress(pid)
            if self.telemetry_store is not None and prog.get("release_id") is not None:
                self.telemetry_store.upsert_release(
                    camp["product"],
                    prog["release_id"],
                    rules=env["env_fingerprint"],
                    league=prog.get("tier") or env.get("tier"),
                    league_rank=prog.get("tier_rank"),
                    league_total=prog.get("tier_total"),
                    rank=prog.get("rank"),
                    total=prog.get("total"),
                    score=prog.get("score"),
                    boss_score=prog.get("boss_score"),
                    in_progress=prog.get("in_progress"),
                    percentage=prog.get("percentage"),
                )
            snapshot = {
                "tier": prog.get("tier") or env.get("tier"),
                "score": prog.get("score"),
                "rank": prog.get("rank"),
                "tier_rank": prog.get("tier_rank"),
                "in_progress": prog.get("in_progress"),
                "percentage": prog.get("percentage"),
                "samples": prog.get("samples", prog.get("percentage", 0) or 0),
                "env_fingerprint": env["env_fingerprint"],
            }
            camp["last_snapshot"] = snapshot
            if evaluate_goal_predicate(obj["goal_predicate"], snapshot, tier_order=self.tier_order):
                return self._transition(camp, "GOAL_REACHED", "goal_satisfied", {"snapshot": snapshot})
            if _breaches_rollback(obj.get("rollback_policy"), snapshot):
                if obj["authority"]["rollback_authorized"] and camp["archived_releases"]:
                    return self._transition(camp, "ROLLBACK", "rollback_triggered", {"snapshot": snapshot})
            if obj["goal_predicate"]["require_settled"] and prog.get("in_progress") is True:
                usage["settlement_waits"] += 1
                return self._transition(
                    camp, "WAIT_SETTLEMENT", "await_settlement", {"percentage": prog.get("percentage")}
                )
            return self._transition(camp, "DIAGNOSE", "observe_continue", {"snapshot": snapshot})

        if state == "WAIT_SETTLEMENT":
            max_waits = max(1, budgets["max_wall_seconds"] // 10)
            if usage["settlement_waits"] > max_waits:
                return self._stop(camp, "on_budget", "Settlement wait limit exceeded")
            return self._transition(camp, "OBSERVE", "retry_observe", {"waits": usage["settlement_waits"]})

        if state == "ENV_CHANGED":
            compatible = False if is_compatible_fn is None else bool(is_compatible_fn(camp))
            if compatible:
                return self._transition(
                    camp, "OBSERVE", "env_compatible", {"env_fingerprint": camp["env_fingerprint"]}
                )
            return self._transition(
                camp, "MIGRATION", "env_requires_migration", {"env_fingerprint": camp["env_fingerprint"]}
            )

        if state == "MIGRATION":
            if migrate_fn is None:
                return self._stop(camp, "on_ambiguity", "No migration worker attached")
            res = migrate_fn(camp) or {}
            if res.get("status") == "blocked":
                return self._stop(camp, "on_ambiguity", res.get("reason", "Migration blocked"))
            if res.get("ok", True):
                usage["stagnant_cycles"] = 0
                return self._transition(camp, "OBSERVE", "migration_ok", {"env_fingerprint": camp["env_fingerprint"]})
            return self._stop(camp, "on_budget", res.get("reason", "Migration failed"))

        if state == "ROLLBACK":
            prior = camp["archived_releases"][-1]
            try:
                receipt = self.scheduler.rollback(
                    self.connector,
                    pid,
                    prior["archive_path"],
                    expected_sha256=prior["source_sha256"],
                    expected_env_fingerprint=camp["env_fingerprint"],
                    authorized=obj["authority"]["rollback_authorized"],
                    campaign_id=campaign_id,
                    reason="rollback_policy breached",
                    check_quota=True,
                )
            except scheduler_mod.QuotaWait as exc:
                camp["wait_return_state"] = "ROLLBACK"
                camp["wait_seconds"] = exc.wait_seconds
                usage["quota_waits"] += 1
                return self._transition(camp, "WAIT_QUOTA", "quota_wait", {"wait_seconds": exc.wait_seconds})
            except scheduler_mod.ReconciliationRequired as exc:
                return self._transition(camp, "RECONCILE", "reconcile_needed", {"op_id": exc.op_id, "detail": exc.detail})
            camp["active_artifact"] = {
                "release_id": receipt["release_id"],
                "source_sha256": receipt["source_sha256"],
                "archive_path": prior["archive_path"],
            }
            camp["archived_releases"].pop()
            usage["releases_used"] += 1
            return self._transition(camp, "DIAGNOSE", "rolled_back", {"release_id": receipt["release_id"]})

        if state == "DIAGNOSE":
            if usage["stagnant_cycles"] >= budgets["max_stagnant_cycles"] and budgets["max_stagnant_cycles"] > 0:
                return self._stop(
                    camp,
                    "on_stagnation",
                    f"Stagnant cycles reached limit ({usage['stagnant_cycles']}/{budgets['max_stagnant_cycles']})",
                )
            telemetry_slice = (
                self.telemetry_store.attribution_report(camp["product"], rules=camp["env_fingerprint"])
                if self.telemetry_store is not None and camp["env_fingerprint"]
                else None
            )
            synth = self.planner.synthesize(
                camp["product"],
                product_mod=self.product_mod,
                telemetry_slice=telemetry_slice,
                env_fingerprint=camp["env_fingerprint"],
                queue=self.queue,
                lesson_store=self.lesson_store,
                exhausted_finding_ids=camp["exhausted_findings"],
            )
            if synth["action"] == "stagnant":
                usage["stagnant_cycles"] += 1
                if budgets["max_stagnant_cycles"] > 0 and usage["stagnant_cycles"] >= budgets["max_stagnant_cycles"]:
                    return self._stop(
                        camp,
                        "on_stagnation",
                        f"No eligible findings ({usage['stagnant_cycles']}/{budgets['max_stagnant_cycles']})",
                    )
                return self._transition(
                    camp, "DIAGNOSE", "no_findings", {"stagnant_cycles": usage["stagnant_cycles"]}
                )
            camp["pending_ticket"] = synth["ticket"]
            camp["pending_finding"] = synth["finding"]
            return self._transition(
                camp, "PLAN_TICKET", "synthesized", {"ticket_id": synth["ticket"]["id"]}
            )

        if state == "PLAN_TICKET":
            ticket = camp.get("pending_ticket")
            if ticket is None:
                return self._transition(camp, "DIAGNOSE", "missing_ticket", {})
            if budgets["max_tickets"] > 0 and usage["tickets_used"] >= budgets["max_tickets"]:
                return self._stop(
                    camp,
                    "on_budget",
                    f"Ticket budget exhausted ({usage['tickets_used']}/{budgets['max_tickets']})",
                )
            usage["tickets_used"] += 1
            camp["active_ticket_id"] = ticket["id"]
            return self._transition(camp, "EXECUTE_JOB", "queued_ticket", {"ticket_id": ticket["id"]})

        if state == "EXECUTE_JOB":
            if execute_ticket_fn is None:
                return self._stop(camp, "on_ambiguity", "No ticket executor attached")
            try:
                res = execute_ticket_fn(camp, camp["active_ticket_id"])
            except scheduler_mod.QuotaWait as exc:
                camp["wait_return_state"] = "EXECUTE_JOB"
                camp["wait_seconds"] = exc.wait_seconds
                usage["quota_waits"] += 1
                return self._transition(camp, "WAIT_QUOTA", "quota_wait", {"wait_seconds": exc.wait_seconds})
            except scheduler_mod.ReconciliationRequired as exc:
                return self._transition(camp, "RECONCILE", "reconcile_needed", {"op_id": exc.op_id, "detail": exc.detail})
            evals_spent = int(res.get("evals_used", 0))
            usage["external_evals_used"] += evals_spent
            if budgets["max_external_evals"] > 0 and usage["external_evals_used"] > budgets["max_external_evals"]:
                return self._stop(
                    camp,
                    "on_budget",
                    f"External eval budget exhausted ({usage['external_evals_used']}/{budgets['max_external_evals']})",
                )
            verdict = res.get("verdict")
            if verdict == "APPROVED" and obj["authority"]["release_authorized"]:
                camp["pending_release"] = {
                    "source_path": res["source_path"],
                    "source_sha256": res["source_sha256"],
                    "op_key": res.get("op_key") or f"{campaign_id}:submit:{camp['active_ticket_id']}:{res['source_sha256'][:12]}",
                    "language": res.get("language", "C++"),
                }
                return self._transition(
                    camp, "RELEASE", "candidate_approved", {"ticket_id": camp["active_ticket_id"]}
                )
            finding = camp.get("pending_finding")
            if finding and finding["finding_id"] not in camp["exhausted_findings"]:
                camp["exhausted_findings"].append(finding["finding_id"])
            usage["stagnant_cycles"] += 1
            return self._transition(
                camp,
                "DIAGNOSE",
                "candidate_not_released",
                {"verdict": verdict, "stagnant_cycles": usage["stagnant_cycles"]},
            )

        if state == "WAIT_QUOTA":
            nxt = camp.get("wait_return_state") or "EXECUTE_JOB"
            camp["wait_return_state"] = None
            camp["wait_seconds"] = 0
            return self._transition(camp, nxt, "quota_reset", {"resumed_to": nxt})

        if state == "RECONCILE":
            summary = self.scheduler.reconcile_pending(self.connector)
            if summary["blocked_manual"] or summary["pending"]:
                return self._stop(
                    camp,
                    "on_ambiguity",
                    f"Unresolved external ops after reconcile: {summary}",
                )
            return self._transition(camp, "OBSERVE", "reconciled", summary)

        if state == "RELEASE":
            if budgets["max_releases"] > 0 and usage["releases_used"] >= budgets["max_releases"]:
                return self._stop(
                    camp,
                    "on_budget",
                    f"Release budget exhausted ({usage['releases_used']}/{budgets['max_releases']})",
                )
            rel_req = camp.get("pending_release")
            if not isinstance(rel_req, dict):
                return self._stop(camp, "on_ambiguity", "No pending_release payload")
            try:
                receipt = self.scheduler.execute_submit(
                    self.connector,
                    pid,
                    Path(rel_req["source_path"]),
                    op_key=rel_req["op_key"],
                    expected_sha256=rel_req["source_sha256"],
                    expected_env_fingerprint=camp["env_fingerprint"],
                    authorized=obj["authority"]["release_authorized"],
                    language=rel_req.get("language", "C++"),
                    campaign_id=campaign_id,
                    check_quota=True,
                    reason=camp.get("active_ticket_id") or "",
                )
            except scheduler_mod.QuotaWait as exc:
                camp["wait_return_state"] = "RELEASE"
                camp["wait_seconds"] = exc.wait_seconds
                usage["quota_waits"] += 1
                return self._transition(camp, "WAIT_QUOTA", "quota_wait", {"wait_seconds": exc.wait_seconds})
            except scheduler_mod.ReconciliationRequired as exc:
                return self._transition(camp, "RECONCILE", "reconcile_needed", {"op_id": exc.op_id, "detail": exc.detail})
            prev_active = camp.get("active_artifact")
            if isinstance(prev_active, dict) and prev_active.get("archive_path") and prev_active.get("source_sha256"):
                camp["archived_releases"].append(dict(prev_active))
            camp["active_artifact"] = {
                "release_id": receipt["release_id"],
                "source_sha256": receipt["source_sha256"],
                "archive_path": rel_req["source_path"],
            }
            camp["pending_release"] = None
            usage["releases_used"] += 1
            usage["stagnant_cycles"] = 0
            return self._transition(
                camp, "OBSERVE", "released", {"release_id": receipt["release_id"]}
            )

        raise CampaignError(f"Unhandled state: {state!r}")

    def run_until_stop(self, campaign_id: str, *, max_steps: int = 100, **hooks) -> dict[str, Any]:
        for _ in range(max_steps):
            camp = self.step(campaign_id, **hooks)
            if camp["state"] in TERMINAL_STATES:
                return camp
        camp = self.store.get(campaign_id)
        if camp["state"] not in TERMINAL_STATES:
            return self._stop(camp, "on_budget", f"Campaign max_steps ({max_steps}) reached")
        return camp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DATABASE)
    sub = parser.add_subparsers(dest="command", required=True)

    cr = sub.add_parser("create")
    cr.add_argument("objective", type=Path)

    ls = sub.add_parser("list")
    ls.add_argument("--product")

    st = sub.add_parser("status")
    st.add_argument("campaign_id")

    ev = sub.add_parser("events")
    ev.add_argument("campaign_id")

    sa = sub.add_parser("set-active")
    sa.add_argument("campaign_id")
    sa.add_argument("--ticket-id", required=True)
    sa.add_argument("--state", default="EXECUTE_JOB")
    sa.add_argument("--increment-tickets", action="store_true")

    rr = sub.add_parser("record-release")
    rr.add_argument("campaign_id")
    rr.add_argument("--release-id", type=int, required=True)
    rr.add_argument("--source-sha256", required=True)
    rr.add_argument("--archive-path", required=True)
    rr.add_argument("--evals-used", type=int)

    cp = sub.add_parser("checkpoint")
    cp.add_argument("campaign_id")
    cp.add_argument("--tier", required=True)
    cp.add_argument("--env-fingerprint", required=True)
    cp.add_argument("--snapshot-json", type=Path, required=True)
    cp.add_argument("--settlement-waits", type=int)

    args = parser.parse_args()
    store = CampaignStore(args.db)
    try:
        if args.command == "create":
            out = store.create(json.loads(args.objective.read_text(encoding="utf-8")))
        elif args.command == "list":
            out = store.list(args.product)
        elif args.command == "status":
            out = store.get(args.campaign_id)
        elif args.command == "events":
            out = store.events(args.campaign_id)
        elif args.command == "set-active":
            camp = store.get(args.campaign_id)
            if args.state not in VALID_STATES:
                raise CampaignError(f"Invalid campaign state: {args.state!r}")
            camp["active_ticket_id"] = args.ticket_id
            camp["state"] = args.state
            if args.increment_tickets:
                camp["usage"]["tickets_used"] += 1
            store.save(camp)
            store.record_event(
                args.campaign_id,
                args.state,
                "set_active_ticket",
                {"ticket_id": args.ticket_id, "increment_tickets": args.increment_tickets},
            )
            out = store.get(args.campaign_id)
        elif args.command == "record-release":
            camp = store.get(args.campaign_id)
            prev_active = camp.get("active_artifact")
            if isinstance(prev_active, dict) and prev_active.get("release_id"):
                camp["archived_releases"].append(dict(prev_active))
            camp["active_artifact"] = {
                "release_id": args.release_id,
                "source_sha256": args.source_sha256,
                "archive_path": args.archive_path,
            }
            camp["active_ticket_id"] = None
            camp["pending_release"] = None
            camp["state"] = "OBSERVE"
            camp["usage"]["releases_used"] += 1
            if args.evals_used is not None:
                camp["usage"]["external_evals_used"] = args.evals_used
            store.save(camp)
            store.record_event(
                args.campaign_id,
                "OBSERVE",
                "job_release_verified",
                {
                    "release_id": args.release_id,
                    "source_sha256": args.source_sha256,
                    "archive_path": args.archive_path,
                },
            )
            out = store.get(args.campaign_id)
        elif args.command == "checkpoint":
            camp = store.get(args.campaign_id)
            snapshot = json.loads(args.snapshot_json.read_text(encoding="utf-8"))
            if not isinstance(snapshot, dict):
                raise CampaignError("Snapshot JSON must be an object")
            goal = (
                evaluate_goal_predicate(camp["objective"]["goal_predicate"], snapshot)
                and snapshot.get("percentage") == 100
                and snapshot.get("in_progress") is False
                and (snapshot.get("samples") or 0) > 0
            )
            nxt = (
                "GOAL_REACHED"
                if goal
                else ("WAIT_SETTLEMENT" if snapshot.get("in_progress") else "DIAGNOSE")
            )
            camp["tier"] = args.tier
            camp["env_fingerprint"] = args.env_fingerprint
            camp["last_snapshot"] = snapshot
            camp["state"] = nxt
            if args.settlement_waits is not None:
                camp["usage"]["settlement_waits"] = args.settlement_waits
            store.save(camp)
            store.record_event(args.campaign_id, nxt, "observation_checkpoint", snapshot)
            out = store.get(args.campaign_id)
        print(json.dumps(out, indent=2))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
