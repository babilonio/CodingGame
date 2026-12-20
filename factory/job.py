"""Bounded, crash-safe single-ticket job runner (Phase 3.3).

Keeps execution state, budgets and external-call idempotency separate from the
ticket workflow in runs/factory/tickets.sqlite3. Run `python3 -m factory.job --help`.
"""

import argparse
from contextlib import closing, contextmanager
import importlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from factory import checks, paired, replay, tickets
from factory.runner import digest, save_report_with_digest

RESERVED_OP_KEYS = frozenset(
    {
        "target",
        "role",
        "source_sha256",
        "cohort_sha256",
        "rules",
        "report_sha256",
        "provenance_verified",
    }
)
SERVER_VERIFIED_OP_KEYS = frozenset({"report_sha256", "provenance_verified"})

ROOT = Path(__file__).resolve().parents[1]
DATABASE = tickets.DATABASE
DEFAULT_LEASE_SECONDS = 300.0
DEFAULT_BUDGET = {
    "max_attempts": 3,
    "max_seconds": 3600,
    "max_games": 16,
    "max_submits": 1,
    "cost_meter": "unknown",
    "unattended_allowed": False,
}
LIVE_JOB_STATES = ("running", "paused", "blocked")
TERMINAL_STATES = {"completed", "failed", "stopped"}


class JobError(ValueError):
    """Invalid job transition, missing prerequisite or mismatched artifact."""


class BudgetExceeded(JobError):
    """Configured attempt, time, game, submission or metering limit reached."""


class Conflict(tickets.Conflict):
    """Concurrent or stale job claim or unresolved external operation."""


def git_head(repo=ROOT):
    return subprocess.check_output(
        ["git", "rev-parse", "--verify", "HEAD"], cwd=repo, text=True, timeout=5
    ).strip()


def load_product(name):
    if name not in tickets.PRODUCTS:
        raise JobError(f"Unknown product: {name}")
    return importlib.import_module(f"products.{name}.adapter")


def _new_id(prefix):
    return f"{prefix}-{time.time_ns()}-{secrets.token_hex(4)}"


def _read_source_utf8(path):
    raw = Path(path).resolve().read_bytes()
    return raw.decode("utf-8"), digest(raw)


def submit_request(path, payload=None):
    """Authenticated CodinGame request preferring a dedicated submit-token for releases."""
    base = Path.home() / ".config/codingame/token"
    submit_tok = base.with_name("submit-token")
    token_file = submit_tok if submit_tok.is_file() else base
    if not token_file.is_file():
        raise RuntimeError("CodinGame credential is missing at ~/.config/codingame/submit-token or token")
    headers = {
        "Authorization": "Bearer " + token_file.read_text().strip(),
        "Content-Type": "application/json",
    }
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(replay.API + path, data=body, headers=headers)
    try:
        with build_opener(replay.NoRedirect()).open(req, timeout=45) as response:
            return json.load(response)
    except HTTPError as exc:
        wait = exc.headers.get("Retry-After")
        message = f"HTTP {exc.code}"
        if wait:
            message += f". Wait at least {wait} seconds before retrying"
        try:
            message += " " + json.load(exc).get("hint", "")
        except (ValueError, AttributeError):
            pass
        raise RuntimeError(message) from exc


def _validate_budget(overrides=None):
    budget = dict(DEFAULT_BUDGET)
    if overrides:
        unknown = set(overrides) - set(DEFAULT_BUDGET)
        if unknown:
            raise JobError(f"Unknown budget fields: {sorted(unknown)}")
        budget.update(overrides)
    for key in ("max_attempts", "max_seconds", "max_games", "max_submits"):
        val = budget[key]
        if type(val) is not int or val < 0:
            raise JobError(f"{key} must be a non-negative integer")
    if budget["max_attempts"] < 1 or budget["max_seconds"] < 1:
        raise JobError("max_attempts and max_seconds must be at least 1")
    if not isinstance(budget["cost_meter"], str) or not budget["cost_meter"].strip():
        raise JobError("cost_meter must be a non-empty string")
    if type(budget["unattended_allowed"]) is not bool:
        raise JobError("unattended_allowed must be boolean")
    return budget


def _quota_windows(raw, label):
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, list) and raw:
        return raw
    raise JobError(f"Missing {label} quota windows in /limits response")


def _check_submit_quota(limits):
    if not isinstance(limits, dict):
        raise JobError("Malformed /limits response")
    submit_windows = _quota_windows(limits.get("submits"), "submits")
    for window in submit_windows:
        if not isinstance(window, dict) or type(window.get("remaining")) is not int:
            raise JobError("Malformed submit quota window in /limits response")
        if window["remaining"] < 1:
            raise BudgetExceeded("CodinGame submit quota exhausted")
    rem = replay._requests_remaining(limits)
    if rem is None:
        raise JobError("Missing request quota in /limits response")
    if rem < 4:
        raise BudgetExceeded("CodinGame request quota too low for release and readback")


def _check_test_game_quota(limits, missing):
    if not isinstance(limits, dict):
        raise JobError("Malformed /limits response")
    windows = _quota_windows(limits.get("test_games"), "test_games")
    for window in windows:
        if (
            not isinstance(window, dict)
            or type(window.get("remaining")) is not int
            or type(window.get("window_seconds")) is not int
            or window["window_seconds"] <= 0
        ):
            raise JobError("Malformed test_games quota window in /limits response")
        name = window.get("name", f"{window['window_seconds']}s")
        reset = window.get("resets_in_seconds", "unknown")
        if window["window_seconds"] >= 300 and window["remaining"] < missing:
            raise BudgetExceeded(
                f"Insufficient CodinGame quota in {name}: {window['remaining']} remaining, "
                f"{missing} required (resets in {reset}s)"
            )
        if window["window_seconds"] < 300 and window["remaining"] < 1:
            raise BudgetExceeded(
                f"CodinGame quota exhausted in {name}: 0 remaining (resets in {reset}s)"
            )
    rem = replay._requests_remaining(limits)
    if rem is None:
        raise JobError("Missing request quota in /limits response")
    if rem < 2:
        raise BudgetExceeded("CodinGame request quota too low for test game execution")


def _check_returned_limits(limits, remaining_missing):
    if remaining_missing < 1:
        return
    if not isinstance(limits, dict):
        raise JobError("Missing or malformed request quota in test-game response")
    req_rem = replay._requests_remaining(limits)
    if req_rem is None:
        raise JobError("Missing or malformed request quota in test-game response")
    if req_rem < 2:
        raise BudgetExceeded(
            f"CodinGame request quota too low for next test game: {req_rem} remaining"
        )
    if "test_games" in limits:
        _check_test_game_quota({"test_games": limits["test_games"], "limits": limits}, remaining_missing)
    for key, val in limits.items():
        if key == "test_games" or not key.startswith("test_games"):
            continue
        if not isinstance(val, dict) or type(val.get("remaining")) is not int:
            raise JobError(f"Malformed quota window {key} in test-game response")
        rem = val["remaining"]
        reset = val.get("resets_in_seconds", "unknown")
        if "window_seconds" in val:
            win_s = val["window_seconds"]
            if type(win_s) is not int or win_s <= 0:
                raise JobError(f"Malformed quota window {key} in test-game response")
        else:
            win_s = None
        is_short = (type(win_s) is int and win_s < 300) or key == "test_games_1m"
        if rem < 1:
            raise BudgetExceeded(
                f"CodinGame quota exhausted in {key}: 0 remaining (resets in {reset}s)"
            )
        if not is_short and rem < remaining_missing:
            raise BudgetExceeded(
                f"Insufficient CodinGame quota in {key}: {rem} remaining, "
                f"{remaining_missing} required (resets in {reset}s)"
            )


def _atomic_write_json(path, payload):
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2) + "\n"
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dest.parent,
            prefix=f".{dest.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(text)
        os.replace(tmp_path, dest)
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise


def _cohort_pairs(manifest):
    if not isinstance(manifest, dict) or not isinstance(manifest.get("pairs"), list):
        raise JobError("Malformed paired manifest: expected object with pairs list")
    pairs = []
    for pair in manifest["pairs"]:
        if not isinstance(pair, dict):
            raise JobError("Malformed paired manifest entry")
        item = {
            "game_id": pair["game_id"],
            "options": pair["options"],
            "seat": pair["seat"],
            "opponent": pair["opponent"],
            "scores": pair.get("scores", [0.0, 0.0]),
        }
        if pair.get("mode"):
            item["mode"] = pair["mode"]
        pairs.append(item)
    return pairs


def _cohort_digest(manifest):
    payload = {
        "rules": manifest.get("rules"),
        "baseline_sha256": manifest.get("baseline_sha256"),
        "candidate_sha256": manifest.get("candidate_sha256"),
        "min_pairs": manifest.get("min_pairs"),
        "min_gain": manifest.get("min_gain"),
        "pairs": _cohort_pairs(manifest),
    }
    return digest(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode())


class JobStore:
    def __init__(self, path=DATABASE, products=tickets.PRODUCTS):
        self.path = Path(path)
        self.queue = tickets.Queue(self.path, products)
        with self.transaction() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS jobs(
                job_id TEXT PRIMARY KEY,
                ticket_id TEXT NOT NULL REFERENCES tickets(id),
                product TEXT NOT NULL,
                base_sha TEXT NOT NULL,
                actor TEXT NOT NULL,
                state TEXT NOT NULL,
                stage TEXT NOT NULL,
                attempt INTEGER NOT NULL,
                lease_expires REAL NOT NULL,
                stop_requested INTEGER NOT NULL DEFAULT 0,
                stop_reason TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                budget TEXT NOT NULL,
                usage TEXT NOT NULL,
                artifacts TEXT NOT NULL)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS job_events(
                seq INTEGER PRIMARY KEY,
                job_id TEXT NOT NULL REFERENCES jobs(job_id),
                time REAL NOT NULL,
                actor TEXT NOT NULL,
                kind TEXT NOT NULL,
                detail TEXT NOT NULL)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS external_ops(
                op_id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL REFERENCES jobs(job_id),
                kind TEXT NOT NULL,
                op_key TEXT NOT NULL UNIQUE,
                state TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                payload TEXT NOT NULL)"""
            )
            db.execute("CREATE INDEX IF NOT EXISTS jobs_ticket ON jobs(ticket_id, created_at)")
            db.execute("CREATE INDEX IF NOT EXISTS ext_ops_job ON external_ops(job_id, state)")

    @contextmanager
    def transaction(self, write=True):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        data = dict(row)
        for key in ("budget", "usage", "artifacts"):
            data[key] = json.loads(data[key])
        data["stop_requested"] = bool(data["stop_requested"])
        return data

    @staticmethod
    def _log(db, job_id, actor, kind, detail, now=None):
        db.execute(
            "INSERT INTO job_events(job_id,time,actor,kind,detail) VALUES(?,?,?,?,?)",
            (job_id, time.time() if now is None else now, actor, kind, json.dumps(detail)),
        )

    def _get(self, db, job_id):
        row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            raise JobError(f"Unknown job {job_id}")
        return self._decode(row)

    def _save(self, db, job, now=None):
        ts = time.time() if now is None else now
        job["updated_at"] = ts
        db.execute(
            """UPDATE jobs SET actor=?, state=?, stage=?, attempt=?, lease_expires=?,
               stop_requested=?, stop_reason=?, updated_at=?, usage=?, artifacts=?
               WHERE job_id=?""",
            (
                job["actor"],
                job["state"],
                job["stage"],
                job["attempt"],
                job["lease_expires"],
                int(job["stop_requested"]),
                job["stop_reason"],
                ts,
                json.dumps(job["usage"]),
                json.dumps(job["artifacts"]),
                job["job_id"],
            ),
        )

    def _check_admissible(self, job, now, *, actor=None, check_lease=True, unattended=False):
        if job["stop_requested"] or job["state"] == "stopped":
            reason = job["stop_reason"] or "Stop requested"
            raise BudgetExceeded(f"Job stopped: {reason}")
        if job["state"] != "running":
            raise JobError(f"Job is in state {job['state']!r}, expected 'running'")
        if actor is not None and job["actor"] != actor:
            raise Conflict(f"Job {job['job_id']} is owned by {job['actor']!r}, not {actor!r}")
        if check_lease and now > job["lease_expires"]:
            raise Conflict(f"Lease expired for job {job['job_id']}; resume before continuing")
        if unattended and (
            job["budget"]["cost_meter"] == "unknown" or not job["budget"]["unattended_allowed"]
        ):
            raise BudgetExceeded("Cost meter is unknown; unattended execution is disabled")
        if job["attempt"] > job["budget"]["max_attempts"]:
            raise BudgetExceeded("Attempt budget exhausted")
        if now - job["created_at"] > job["budget"]["max_seconds"]:
            raise BudgetExceeded("Elapsed time budget exhausted")

    def start(
        self,
        ticket_id,
        actor,
        *,
        base_sha=None,
        budget=None,
        lease_seconds=DEFAULT_LEASE_SECONDS,
        unattended=False,
        now=None,
    ):
        actor = tickets.field(actor, "Actor", 60)
        cfg = _validate_budget(budget)
        if unattended and (cfg["cost_meter"] == "unknown" or not cfg["unattended_allowed"]):
            raise BudgetExceeded("Cost meter is unknown; unattended execution is disabled")
        sha = base_sha or git_head()
        ts = time.time() if now is None else now
        job_id = _new_id("job")
        with self.transaction() as db:
            rows = self.queue._rows(db, key=ticket_id)
            if not rows:
                raise JobError(f"Unknown ticket {ticket_id}")
            item = rows[0]
            if item["state"] not in ("queued", "active"):
                raise Conflict(f"Ticket {ticket_id} is {item['state']} and cannot start a job")
            # Block starting a new job if an earlier job is still live OR blocked awaiting reconciliation.
            live = db.execute(
                "SELECT job_id, state FROM jobs WHERE ticket_id=? AND state IN ('running','paused','blocked')",
                (ticket_id,),
            ).fetchone()
            if live:
                raise Conflict(
                    f"Ticket {ticket_id} has unresolved job {live['job_id']} ({live['state']}); "
                    "reconcile or stop it before starting another job"
                )
            pending = db.execute(
                """SELECT e.op_key, e.job_id FROM external_ops e
                   JOIN jobs j ON j.job_id = e.job_id
                   WHERE j.ticket_id=? AND e.state='pending' LIMIT 1""",
                (ticket_id,),
            ).fetchone()
            if pending:
                raise Conflict(
                    f"Ticket {ticket_id} has pending external op {pending['op_key']} on {pending['job_id']}"
                )
            if item["state"] == "queued":
                self.queue._append(
                    db,
                    ticket_id,
                    "start",
                    "active",
                    actor,
                    actor,
                    f"Started bounded job {job_id} at {sha[:7]}",
                )
            usage = {
                "attempts": 1,
                "games_reserved": 0,
                "games_used": 0,
                "submits_reserved": 0,
                "submits_used": 0,
                "cost": "unknown" if cfg["cost_meter"] == "unknown" else 0,
            }
            db.execute(
                """INSERT INTO jobs(job_id,ticket_id,product,base_sha,actor,state,stage,attempt,
                   lease_expires,stop_requested,stop_reason,created_at,updated_at,budget,usage,artifacts)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    job_id,
                    ticket_id,
                    item["product"],
                    sha,
                    actor,
                    "running",
                    "init",
                    1,
                    ts + lease_seconds,
                    0,
                    "",
                    ts,
                    ts,
                    json.dumps(cfg),
                    json.dumps(usage),
                    json.dumps({}),
                ),
            )
            self._log(db, job_id, actor, "create", {"ticket": ticket_id, "base_sha": sha, "budget": cfg}, ts)
        return self.get(job_id)

    def get(self, job_id):
        with self.transaction(write=False) as db:
            job = self._get(db, job_id)
            job["events"] = [
                {**dict(r), "detail": json.loads(r["detail"])}
                for r in db.execute("SELECT * FROM job_events WHERE job_id=? ORDER BY seq DESC", (job_id,))
            ]
            job["external_ops"] = [
                {**dict(r), "payload": json.loads(r["payload"])}
                for r in db.execute("SELECT * FROM external_ops WHERE job_id=? ORDER BY created_at", (job_id,))
            ]
            return job

    def list(self, ticket_id=None, product=None):
        with self.transaction(write=False) as db:
            rows = db.execute(
                """SELECT * FROM jobs WHERE (? IS NULL OR ticket_id=?) AND (? IS NULL OR product=?)
                   ORDER BY created_at DESC""",
                (ticket_id, ticket_id, product, product),
            ).fetchall()
            return [self._decode(r) for r in rows]

    def heartbeat(self, job_id, actor, lease_seconds=DEFAULT_LEASE_SECONDS, now=None):
        ts = time.time() if now is None else now
        with self.transaction() as db:
            job = self._get(db, job_id)
            self._check_admissible(job, ts, actor=actor, check_lease=False)
            job["lease_expires"] = ts + lease_seconds
            self._save(db, job, ts)
            self._log(db, job_id, actor, "heartbeat", {"lease_expires": job["lease_expires"]}, ts)
            return job

    def request_stop(self, job_id, actor, reason, now=None):
        reason = tickets.field(reason, "Stop reason", 500)
        ts = time.time() if now is None else now
        with self.transaction() as db:
            job = self._get(db, job_id)
            if job["state"] in ("completed", "failed"):
                raise JobError(f"Cannot stop terminal job in state {job['state']!r}")
            job["stop_requested"] = True
            job["stop_reason"] = reason
            if job["state"] in LIVE_JOB_STATES:
                job["state"] = "stopped"
            self._save(db, job, ts)
            self._log(db, job_id, actor, "stop", {"reason": reason}, ts)
            return job

    def block(self, job_id, actor, reason, now=None):
        reason = tickets.field(reason, "Block reason", 500)
        ts = time.time() if now is None else now
        with self.transaction() as db:
            job = self._get(db, job_id)
            if job["state"] in TERMINAL_STATES:
                raise JobError(f"Cannot block terminal job in state {job['state']!r}")
            job["state"] = "blocked"
            job["stop_reason"] = reason
            self._save(db, job, ts)
            self._log(db, job_id, actor, "block", {"reason": reason}, ts)
            return job

    def resume(self, job_id, actor, lease_seconds=DEFAULT_LEASE_SECONDS, now=None):
        """Resume an interrupted or expired-lease job without duplicating external calls."""
        actor = tickets.field(actor, "Actor", 60)
        ts = time.time() if now is None else now
        stop_error = None
        with self.transaction() as db:
            job = self._get(db, job_id)
            if job["stop_requested"] or job["state"] == "stopped":
                raise BudgetExceeded(f"Job stopped: {job['stop_reason']}")
            if job["state"] in ("completed", "failed"):
                raise JobError(f"Cannot resume terminal job in state {job['state']}")
            if job["state"] == "running" and job["actor"] != actor and ts < job["lease_expires"]:
                raise Conflict(f"Lease still held by {job['actor']} until {job['lease_expires']}")
            pending = db.execute(
                "SELECT op_id, kind, op_key, payload FROM external_ops WHERE job_id=? AND state='pending'",
                (job_id,),
            ).fetchall()
            if pending:
                ops = [dict(r, payload=json.loads(r["payload"])) for r in pending]
                job["state"] = "blocked"
                job["stop_reason"] = (
                    f"Unresolved pending external operation(s): {[o['op_key'] for o in ops]}. "
                    "Reconcile remote status before retrying."
                )
                self._save(db, job, ts)
                self._log(db, job_id, actor, "block", {"pending_ops": ops}, ts)
                return {"action": "reconcile_required", "job": job, "pending_ops": ops}
            next_attempt = job["attempt"] + 1
            if next_attempt > job["budget"]["max_attempts"]:
                stop_error = "Attempt budget exhausted on resume"
            elif ts - job["created_at"] > job["budget"]["max_seconds"]:
                stop_error = "Elapsed time budget exhausted on resume"
            if stop_error:
                job["state"] = "stopped"
                job["stop_reason"] = stop_error
                self._save(db, job, ts)
                self._log(db, job_id, actor, "stop", {"reason": stop_error}, ts)
            else:
                job["actor"] = actor
                job["state"] = "running"
                job["attempt"] = next_attempt
                job["usage"]["attempts"] = next_attempt
                job["lease_expires"] = ts + lease_seconds
                job["stop_reason"] = ""
                self._save(db, job, ts)
                self._log(db, job_id, actor, "resume", {"attempt": next_attempt, "stage": job["stage"]}, ts)
                return {"action": "resumed", "job": job, "pending_ops": []}
        raise BudgetExceeded(stop_error)

    @staticmethod
    def _implementers(job):
        art = job["artifacts"]
        src_sha = art.get("candidate_source_sha256")
        hist = (art.get("candidate_history") or {}).get(src_sha) or {}
        names = [job["actor"], art.get("frozen_by")]
        names.extend(art.get("implementers") or [])
        names.extend(hist.get("implementers") or [])
        return {name for name in names if name}

    def _assert_release_ready(self, job, *, expected_src_sha=None, expected_rules=None):
        art = job["artifacts"]
        src_sha = art.get("candidate_source_sha256")
        bin_sha = art.get("candidate_binary_sha256")
        if not src_sha or not bin_sha:
            raise JobError("No frozen candidate artifacts to release")
        if expected_src_sha is not None and src_sha != expected_src_sha:
            raise JobError("Frozen candidate changed before release reservation")
        strat = art.get("strategy_check") or {}
        if (
            strat.get("verdict") != "PASS"
            or strat.get("binary_sha256") != bin_sha
            or strat.get("source_sha256") != src_sha
        ):
            raise JobError("Frozen candidate has not passed strategy verification")
        san = art.get("sanitizer_check")
        if san is not None and (san.get("verdict") != "PASS" or san.get("source_sha256") != src_sha):
            raise JobError("Frozen candidate has not passed sanitizer verification")
        preplay = art.get("preplay_plan")
        if not isinstance(preplay, dict):
            raise JobError("Frozen candidate lacks a recorded pre-play cohort freeze")
        preplay_rules = preplay.get("rules")
        preplay_cohort = preplay.get("cohort_sha256")
        if (
            not isinstance(preplay_rules, str)
            or not preplay_rules.strip()
            or not isinstance(preplay_cohort, str)
            or not preplay_cohort.strip()
            or preplay.get("candidate_sha256") != src_sha
        ):
            raise JobError("Pre-play cohort freeze is incomplete or mismatched")
        ev = art.get("paired_evaluation") or {}
        if ev.get("verdict") != "PASS" or ev.get("candidate_sha256") != src_sha:
            raise JobError("Frozen candidate has not passed paired evaluation")
        if ev.get("preplay_cohort_sha256") != preplay_cohort:
            raise JobError("Paired evaluation cohort does not match pre-play freeze")
        ev_rules = ev.get("rules")
        if not isinstance(ev_rules, str) or not ev_rules.strip() or ev_rules != preplay_rules:
            raise JobError("Paired evaluation rules do not match pre-play freeze")
        if expected_rules is not None and ev_rules != expected_rules:
            raise JobError("Rules changed relative to reviewed paired evidence")
        rev = art.get("review") or {}
        if (
            rev.get("verdict") != "approved"
            or rev.get("reviewer") in self._implementers(job)
            or rev.get("candidate_source_sha256") != src_sha
            or rev.get("candidate_binary_sha256") != bin_sha
            or rev.get("paired_manifest_sha256") != ev.get("manifest_sha256")
            or rev.get("paired_cohort_sha256") != preplay_cohort
            or rev.get("rules") != ev_rules
        ):
            raise JobError("Frozen candidate lacks an independent approved review of its paired evidence")
        return src_sha, ev_rules, rev

    def freeze_candidate(self, job_id, actor, source_path, binary_path, now=None):
        actor = tickets.field(actor, "Actor", 60)
        source = Path(source_path).resolve()
        binary = Path(binary_path).resolve()
        src_sha = digest(source.read_bytes())
        bin_sha = digest(binary.read_bytes())
        ts = time.time() if now is None else now
        with self.transaction() as db:
            job = self._get(db, job_id)
            self._check_admissible(job, ts, actor=actor)
            art = job["artifacts"]
            prev_src = art.get("candidate_source_sha256")
            prev_bin = art.get("candidate_binary_sha256")
            same_source = prev_src == src_sha
            same_binary = prev_bin == bin_sha
            history = art.setdefault("candidate_history", {})
            if prev_src:
                prev_hist = history.setdefault(prev_src, {})
                for key in ("preplay_plan", "sanitizer_check"):
                    if key in art and key not in prev_hist:
                        prev_hist[key] = art[key]
                prev_impl = prev_hist.setdefault("implementers", [])
                for existing_actor in [art.get("frozen_by"), *(art.get("implementers") or [])]:
                    if existing_actor and existing_actor not in prev_impl:
                        prev_impl.append(existing_actor)
            hist = history.setdefault(src_sha, {})
            impls = hist.setdefault("implementers", [])
            if actor not in impls:
                impls.append(actor)
            job["stage"] = "implement"
            art["candidate_source"] = str(source)
            art["candidate_source_sha256"] = src_sha
            art["candidate_binary"] = str(binary)
            art["candidate_binary_sha256"] = bin_sha
            art["frozen_by"] = impls[0]
            art["implementers"] = list(impls)
            if "preplay_plan" in hist:
                art["preplay_plan"] = hist["preplay_plan"]
            else:
                art.pop("preplay_plan", None)
            if "sanitizer_check" in hist:
                art["sanitizer_check"] = hist["sanitizer_check"]
            else:
                art.pop("sanitizer_check", None)
            if not (same_source and same_binary):
                for stale in ("strategy_check", "paired_evaluation", "review", "release"):
                    art.pop(stale, None)
            self._save(db, job, ts)
            self._log(
                db,
                job_id,
                actor,
                "artifact",
                {"stage": "freeze", "source_sha256": src_sha, "binary_sha256": bin_sha},
                ts,
            )
            return job

    @staticmethod
    def _assert_verify_current(job, verify_id):
        active = job["artifacts"].get("active_verify_id")
        if active != verify_id:
            raise Conflict(f"Verification {verify_id} superseded by {active}")

    def verify_candidate(
        self,
        job_id,
        actor,
        product=None,
        *,
        count=1000,
        seed=42,
        holdout=None,
        sanitize=False,
        sanitize_count=None,
        now=None,
    ):
        ts = time.time() if now is None else now
        verify_id = _new_id("ver")
        with self.transaction(write=False) as db:
            job = self._get(db, job_id)
            self._check_admissible(job, ts, actor=actor)
            art = job["artifacts"]
            if "candidate_source_sha256" not in art or "candidate_binary_sha256" not in art:
                raise JobError("Freeze candidate source and binary before verification")
            source = Path(art["candidate_source"])
            binary = Path(art["candidate_binary"])
            src_sha = art["candidate_source_sha256"]
            bin_sha = art["candidate_binary_sha256"]
            if digest(source.read_bytes()) != src_sha:
                raise JobError("Candidate source changed after freeze")
            if digest(binary.read_bytes()) != bin_sha:
                raise JobError("Candidate binary changed after freeze")
            prod = product or load_product(job["product"])
        with self.transaction() as db:
            job = self._get(db, job_id)
            self._check_admissible(job, ts, actor=actor)
            job["stage"] = "verify"
            job["artifacts"]["active_verify_id"] = verify_id
            job["artifacts"]["strategy_check"] = {
                "verdict": "PENDING",
                "verify_id": verify_id,
                "binary_sha256": bin_sha,
                "source_sha256": src_sha,
                "count": count,
                "seed": seed,
            }
            self._save(db, job, ts)
            self._log(db, job_id, actor, "stage", {"stage": "verify", "verdict": "PENDING", "verify_id": verify_id}, ts)
        try:
            report = checks.check(prod, binary, "strategy", count, seed, holdout=holdout)
        except BaseException as exc:
            err_ts = time.time() if now is None else now
            superseded = None
            try:
                with self.transaction() as db:
                    job = self._get(db, job_id)
                    self._check_admissible(job, err_ts, actor=actor, check_lease=False)
                    self._assert_verify_current(job, verify_id)
                    job["stage"] = "verify"
                    job["artifacts"]["strategy_check"] = {
                        "verdict": "FAIL",
                        "verify_id": verify_id,
                        "binary_sha256": bin_sha,
                        "source_sha256": src_sha,
                        "count": count,
                        "seed": seed,
                        "error": type(exc).__name__,
                        "reason": str(exc),
                    }
                    self._save(db, job, err_ts)
                    self._log(
                        db,
                        job_id,
                        actor,
                        "stage",
                        {"stage": "verify", "verdict": "FAIL", "verify_id": verify_id, "error": type(exc).__name__},
                        err_ts,
                    )
            except Conflict as conflict:
                superseded = conflict
            except Exception:
                pass
            if superseded is not None and not isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise superseded from exc
            raise
        san_report = None
        san_meta = None
        if sanitize:
            san_count = min(count, 1000) if sanitize_count is None else sanitize_count
            if type(san_count) is not int or san_count < 1:
                raise JobError("sanitize_count must be a positive integer")
            if digest(source.read_bytes()) != src_sha:
                raise JobError("Candidate source changed before sanitizer verification")
            pending_ts = time.time() if now is None else now
            pending_meta = {
                "verdict": "PENDING",
                "verify_id": verify_id,
                "source_sha256": src_sha,
                "count": san_count,
                "seed": seed,
            }
            with self.transaction() as db:
                job = self._get(db, job_id)
                self._check_admissible(job, pending_ts, actor=actor)
                self._assert_verify_current(job, verify_id)
                job["stage"] = "verify"
                job["artifacts"]["strategy_check"] = {
                    "verdict": report["verdict"],
                    "verify_id": verify_id,
                    "binary_sha256": report["candidate"]["sha256"],
                    "source_sha256": src_sha,
                    "count": count,
                    "seed": seed,
                    "holdout_sha256": report.get("holdout", {}).get("sha256"),
                }
                job["artifacts"]["sanitizer_check"] = pending_meta
                job["artifacts"].setdefault("candidate_history", {}).setdefault(src_sha, {})["sanitizer_check"] = pending_meta
                self._save(db, job, pending_ts)
                self._log(
                    db,
                    job_id,
                    actor,
                    "stage",
                    {"stage": "sanitize", "verdict": "PENDING", "verify_id": verify_id, "count": san_count},
                    pending_ts,
                )
            san_bin_sha = None
            try:
                with tempfile.TemporaryDirectory(prefix="cg-san-") as tmpdir:
                    san_bin = Path(tmpdir) / "candidate_san"
                    cmd = [
                        "g++",
                        "-std=c++17",
                        "-O1",
                        "-g",
                        "-Wall",
                        "-Wextra",
                        "-Wpedantic",
                        "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all",
                        "-fno-omit-frame-pointer",
                        str(source),
                        "-o",
                        str(san_bin),
                    ]
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                    if proc.returncode != 0:
                        raise JobError(f"Sanitizer build failed (exit {proc.returncode})")
                    san_bin_sha = digest(san_bin.read_bytes())
                    san_report = checks.check(
                        prod,
                        san_bin,
                        "strategy",
                        san_count,
                        seed,
                        holdout=holdout,
                        holdout_candidate_sha=bin_sha if holdout is not None else None,
                    )
                    san_meta = {
                        "verdict": san_report["verdict"],
                        "verify_id": verify_id,
                        "binary_sha256": san_report["candidate"]["sha256"],
                        "source_sha256": src_sha,
                        "count": san_count,
                        "seed": seed,
                        "holdout_sha256": san_report.get("holdout", {}).get("sha256"),
                    }
            except BaseException as exc:
                err_ts = time.time() if now is None else now
                fail_meta = {
                    "verdict": "FAIL",
                    "verify_id": verify_id,
                    "source_sha256": src_sha,
                    "count": san_count,
                    "seed": seed,
                    "error": type(exc).__name__,
                    "reason": str(exc),
                }
                if san_bin_sha is not None:
                    fail_meta["binary_sha256"] = san_bin_sha
                superseded = None
                try:
                    with self.transaction() as db:
                        job = self._get(db, job_id)
                        self._check_admissible(job, err_ts, actor=actor, check_lease=False)
                        self._assert_verify_current(job, verify_id)
                        job["stage"] = "verify"
                        job["artifacts"]["strategy_check"] = {
                            "verdict": report["verdict"],
                            "verify_id": verify_id,
                            "binary_sha256": report["candidate"]["sha256"],
                            "source_sha256": src_sha,
                            "count": count,
                            "seed": seed,
                            "holdout_sha256": report.get("holdout", {}).get("sha256"),
                        }
                        job["artifacts"]["sanitizer_check"] = fail_meta
                        job["artifacts"].setdefault("candidate_history", {}).setdefault(src_sha, {})["sanitizer_check"] = fail_meta
                        self._save(db, job, err_ts)
                        self._log(
                            db,
                            job_id,
                            actor,
                            "stage",
                            {"stage": "sanitize", "verdict": "FAIL", "verify_id": verify_id, "error": type(exc).__name__},
                            err_ts,
                        )
                except Conflict as conflict:
                    superseded = conflict
                except Exception:
                    pass
                if superseded is not None and not isinstance(exc, (KeyboardInterrupt, SystemExit)):
                    raise superseded from exc
                if isinstance(exc, (KeyboardInterrupt, SystemExit, JobError)):
                    raise
                raise JobError(f"Sanitizer check failed ({type(exc).__name__}): {exc}") from exc
            report["sanitizer"] = san_report
        ts2 = time.time() if now is None else now
        with self.transaction() as db:
            job = self._get(db, job_id)
            self._check_admissible(job, ts2, actor=actor)
            self._assert_verify_current(job, verify_id)
            if (
                job["artifacts"].get("candidate_source_sha256") != src_sha
                or job["artifacts"].get("candidate_binary_sha256") != bin_sha
                or digest(source.read_bytes()) != src_sha
                or digest(binary.read_bytes()) != bin_sha
            ):
                raise JobError("Candidate artifacts changed during verification")
            job["stage"] = "verify"
            job["artifacts"]["strategy_check"] = {
                "verdict": report["verdict"],
                "verify_id": verify_id,
                "binary_sha256": report["candidate"]["sha256"],
                "source_sha256": src_sha,
                "count": count,
                "seed": seed,
                "holdout_sha256": report.get("holdout", {}).get("sha256"),
            }
            self._log(db, job_id, actor, "stage", {"stage": "verify", "verdict": report["verdict"], "verify_id": verify_id}, ts2)
            if san_meta is not None:
                job["artifacts"]["sanitizer_check"] = san_meta
                job["artifacts"].setdefault("candidate_history", {}).setdefault(src_sha, {})["sanitizer_check"] = san_meta
                self._log(
                    db,
                    job_id,
                    actor,
                    "stage",
                    {"stage": "sanitize", "verdict": san_meta["verdict"], "verify_id": verify_id, "count": san_meta["count"]},
                    ts2,
                )
            self._save(db, job, ts2)
            return report

    def reserve_external(self, job_id, actor, kind, op_key, payload, now=None, *, validator=None):
        if kind not in ("test_game", "submit"):
            raise JobError(f"Unsupported external op kind: {kind}")
        if not isinstance(payload, dict):
            raise JobError("External operation payload must be a dict")
        payload = dict(payload)
        forbidden = sorted(SERVER_VERIFIED_OP_KEYS & set(payload))
        if forbidden:
            raise JobError(
                f"Reservation payload cannot set server-verified provenance fields: {forbidden}"
            )
        ts = time.time() if now is None else now
        op_id = _new_id("op")
        with self.transaction() as db:
            job = self._get(db, job_id)
            self._check_admissible(job, ts, actor=actor)
            if validator is not None:
                validator(job)
            if kind == "test_game" and isinstance(payload, dict) and payload.get("cohort_sha256") is not None:
                cohort_sha = payload["cohort_sha256"]
                preplay = job["artifacts"].get("preplay_plan")
                if not isinstance(preplay, dict) or preplay.get("cohort_sha256") != cohort_sha:
                    raise JobError("Test game reservation does not match recorded pre-play cohort freeze")
                role = payload.get("role")
                if role not in ("baseline", "candidate"):
                    raise JobError("Test game reservation has invalid role")
                if payload.get("source_sha256") != preplay.get(f"{role}_sha256"):
                    raise JobError("Test game reservation source digest does not match pre-play freeze")
                tgt = payload.get("target") or {}
                if not any(
                    p.get("game_id") == tgt.get("game_id")
                    and p.get("seat") == tgt.get("seat")
                    and p.get("opponent") == tgt.get("opponent")
                    and p.get("options") == tgt.get("options")
                    for p in preplay.get("pairs", [])
                ):
                    raise JobError("Test game target is not part of recorded pre-play cohort")
                prior_ops = db.execute(
                    "SELECT payload FROM external_ops WHERE job_id=? AND kind='test_game'",
                    (job_id,),
                ).fetchall()
                for prev_row in prior_ops:
                    prev_p = json.loads(prev_row["payload"])
                    prev_t = prev_p.get("target") or {}
                    if (
                        prev_t.get("game_id") == tgt.get("game_id")
                        and prev_p.get("role") == role
                        and prev_p.get("source_sha256") == payload.get("source_sha256")
                    ):
                        raise Conflict(
                            f"Duplicate test game reservation for game {tgt.get('game_id')} ({role})"
                        )
            pending = db.execute(
                "SELECT op_key FROM external_ops WHERE job_id=? AND kind=? AND state='pending'",
                (job_id, kind),
            ).fetchone()
            if pending:
                raise Conflict(f"Pending {kind} operation already exists: {pending['op_key']}")
            existing = db.execute(
                "SELECT op_id, state FROM external_ops WHERE op_key=?", (op_key,)
            ).fetchone()
            if existing:
                raise Conflict(f"Duplicate external operation key {op_key} ({existing['state']})")
            res_key = "games_reserved" if kind == "test_game" else "submits_reserved"
            max_key = "max_games" if kind == "test_game" else "max_submits"
            if job["usage"][res_key] >= job["budget"][max_key]:
                raise BudgetExceeded(
                    f"{max_key} budget exhausted ({job['usage'][res_key]}/{job['budget'][max_key]})"
                )
            job["usage"][res_key] += 1
            db.execute(
                "INSERT INTO external_ops VALUES(?,?,?,?,?,?,?,?)",
                (op_id, job_id, kind, op_key, "pending", ts, ts, json.dumps(payload)),
            )
            self._save(db, job, ts)
            self._log(db, job_id, actor, "reserve", {"op_id": op_id, "kind": kind, "op_key": op_key}, ts)
            return op_id

    def _update_external_payload(self, job_id, op_id, detail, now=None):
        ts = time.time() if now is None else now
        with self.transaction() as db:
            row = db.execute(
                "SELECT payload FROM external_ops WHERE op_id=? AND job_id=?", (op_id, job_id)
            ).fetchone()
            if row is None:
                raise JobError(f"Unknown external op {op_id}")
            payload = json.loads(row["payload"])
            payload.update(detail)
            db.execute(
                "UPDATE external_ops SET updated_at=?, payload=? WHERE op_id=?",
                (ts, json.dumps(payload), op_id),
            )

    def _finalize_external(self, job_id, actor, op_id, state, detail, *, count_usage=None, now=None):
        if state not in ("completed", "failed", "reconciled"):
            raise JobError(f"Invalid external op completion state: {state}")
        if not isinstance(detail, dict):
            raise JobError("Completion detail must be a dict")
        detail = dict(detail)
        ts = time.time() if now is None else now
        with self.transaction() as db:
            job = self._get(db, job_id)
            row = db.execute(
                "SELECT * FROM external_ops WHERE op_id=? AND job_id=?", (op_id, job_id)
            ).fetchone()
            if row is None:
                raise JobError(f"Unknown external op {op_id}")
            if row["state"] != "pending":
                raise Conflict(f"External op {op_id} is already finalized in state {row['state']!r}")
            payload = json.loads(row["payload"])
            payload.update(detail)
            db.execute(
                "UPDATE external_ops SET state=?, updated_at=?, payload=? WHERE op_id=?",
                (state, ts, json.dumps(payload), op_id),
            )
            should_count = (state in ("completed", "reconciled")) if count_usage is None else bool(count_usage)
            if should_count:
                used_key = "games_used" if row["kind"] == "test_game" else "submits_used"
                job["usage"][used_key] += 1
            self._save(db, job, ts)
            self._log(
                db,
                job_id,
                actor,
                "resolve_external",
                {"op_id": op_id, "kind": row["kind"], "state": state, "detail": detail},
                ts,
            )
            return job

    def complete_external(self, job_id, actor, op_id, state, detail, *, count_usage=None, now=None):
        if not isinstance(detail, dict):
            raise JobError("Completion detail must be a dict")
        detail = dict(detail)
        forbidden = sorted(RESERVED_OP_KEYS & set(detail))
        if forbidden:
            raise JobError(f"Completion detail cannot override reserved provenance fields: {forbidden}")
        return self._finalize_external(
            job_id, actor, op_id, state, detail, count_usage=count_usage, now=now
        )

    def run_test_game(
        self,
        job_id,
        actor,
        product,
        target,
        role,
        source_path,
        *,
        language="C++",
        cohort_sha256=None,
        expected_rules=None,
        expected_sha256=None,
        expected_sources=None,
        send=replay.request,
        dry_run=False,
    ):
        """Run one bounded, idempotently-reserved online test game and save a paired-compatible report."""
        if role not in ("baseline", "candidate"):
            raise JobError("role must be 'baseline' or 'candidate'")
        code, src_sha = _read_source_utf8(source_path)
        if expected_sha256 is not None and src_sha != expected_sha256:
            raise JobError(f"{role.capitalize()} source changed on disk before test game")
        for r_name, (r_path, r_sha) in (expected_sources or {}).items():
            if digest(Path(r_path).resolve().read_bytes()) != r_sha:
                raise JobError(f"{r_name.capitalize()} source changed on disk before test game")
        with self.transaction(write=False) as db:
            job = self._get(db, job_id)
            self._check_admissible(job, time.time(), actor=actor)
            if role == "candidate" and job["artifacts"].get("candidate_source_sha256") != src_sha:
                raise JobError("Candidate source digest does not match frozen job artifact")
        op_key = f"{job_id}:game:{target['game_id']}:{role}:{src_sha[:12]}"
        if dry_run:
            return {"dry_run": True, "op_key": op_key, "sha256": src_sha, "target": target}

        # Check read-only rules & request quota BEFORE reserving a game slot.
        puzzle = send(f"/puzzles/{product.ID}")
        rules_tag = puzzle["league"] + ":" + digest(puzzle["statement"].encode())
        if expected_rules is not None and rules_tag != expected_rules:
            self.block(
                job_id,
                actor,
                f"Rules changed before game reservation: {rules_tag} != {expected_rules}",
            )
            raise JobError("Rules changed during paired plan execution")
        rem = replay._requests_remaining(puzzle.get("limits"))
        if rem is None:
            raise JobError("Missing or malformed request quota in /puzzles response")
        if rem < 2:
            raise BudgetExceeded("Insufficient request quota to start and poll a test game")

        def _check_before_reserve(fresh_job):
            frozen_cand_path = fresh_job["artifacts"].get("candidate_source")
            frozen_cand_sha = fresh_job["artifacts"].get("candidate_source_sha256")
            if frozen_cand_path and frozen_cand_sha:
                resolved_frozen = Path(frozen_cand_path).resolve()
                if not resolved_frozen.is_file() or digest(resolved_frozen.read_bytes()) != frozen_cand_sha:
                    raise JobError("Frozen candidate source changed on disk before reservation")
                if role == "candidate" and resolved_frozen != Path(source_path).resolve():
                    raise JobError("Frozen candidate path changed before reservation")
                if (
                    expected_sources
                    and "candidate" in expected_sources
                    and Path(expected_sources["candidate"][0]).resolve() != resolved_frozen
                ):
                    raise JobError("Frozen candidate path changed before reservation")
            if cohort_sha256 is not None:
                preplay = fresh_job["artifacts"].get("preplay_plan")
                if not isinstance(preplay, dict) or preplay.get("cohort_sha256") != cohort_sha256:
                    raise JobError("Test game reservation does not match recorded pre-play cohort freeze")
                if fresh_job["artifacts"].get("candidate_source_sha256") != preplay.get("candidate_sha256"):
                    raise JobError("Frozen candidate does not match recorded pre-play cohort freeze")
            if role == "candidate" and fresh_job["artifacts"].get("candidate_source_sha256") != src_sha:
                raise JobError("Candidate source digest does not match frozen job artifact")
            if expected_sha256 is not None and digest(Path(source_path).resolve().read_bytes()) != expected_sha256:
                raise JobError(f"{role.capitalize()} source changed on disk before reservation")
            for r_name, (r_path, r_sha) in (expected_sources or {}).items():
                if digest(Path(r_path).resolve().read_bytes()) != r_sha:
                    raise JobError(f"{r_name.capitalize()} source changed on disk before reservation")

        op_id = self.reserve_external(
            job_id,
            actor,
            "test_game",
            op_key,
            {
                "target": target,
                "role": role,
                "source_sha256": src_sha,
                "language": language,
                "rules": rules_tag,
                "cohort_sha256": cohort_sha256,
            },
            validator=_check_before_reserve,
        )
        report = {
            "kind": "test-game",
            "product": product.ID,
            "original": target,
            "language": language,
            "sha256": src_sha,
            "rules": rules_tag,
        }
        try:
            if target.get("mode") == "match":
                payload = {
                    "language": language,
                    "code": code,
                    "opponents": [target["opponent"]],
                    "game_options": target["options"],
                }
            else:
                payload = {"language": language, "code": code, "replay_game_id": target["game_id"]}
            response = replay.test_game(product, payload, send=send)
            report["response"] = response
            candidate_fault = False
            log = response.get("log")
            seat = target.get("seat")
            if role == "candidate" and isinstance(log, dict) and type(seat) is int and seat in (0, 1):
                replay.verify_identity(log, target)
                game_id = log.get("game_id")
                if type(game_id) is int and game_id >= 1 and replay.is_candidate_fault(log, seat):
                    candidate_fault = True
                    report["summary"] = {
                        "game_id": game_id,
                        "scores": log.get("scores"),
                        "result": "fault",
                        "fault": True,
                    }
            if not candidate_fault:
                report["summary"] = product.summarize(response["log"], target)
            path, report_sha = save_report_with_digest(product.RUNS, "replay", report)
            detail = {
                "remote_game_id": report["summary"]["game_id"],
                "report": str(path),
                "report_sha256": report_sha,
                "provenance_verified": True,
            }
            if candidate_fault:
                detail["candidate_fault"] = True
            self._finalize_external(job_id, actor, op_id, "completed", detail)
            return {
                "report_path": str(path),
                "summary": report["summary"],
                "rules": rules_tag,
                "limits": response.get("limits"),
            }
        except Exception as exc:
            report["failure"] = type(exc).__name__
            path, _ = save_report_with_digest(product.RUNS, "replay", report)
            # Keep pending on ambiguous/timeout/polling errors so resume requires reconciliation;
            # only finalize as failed on explicit client-side validation errors (HTTP 400/404 or ValueError).
            msg = str(exc)
            definite_reject = any(
                code_str in msg for code_str in ("HTTP 400", "HTTP 403", "HTTP 404", "HTTP 409")
            )
            if definite_reject:
                self._finalize_external(
                    job_id, actor, op_id, "failed", {"error": type(exc).__name__, "report": str(path)}
                )
            else:
                self._update_external_payload(
                    job_id, op_id, {"error": type(exc).__name__, "report": str(path)}
                )
                self.block(
                    job_id,
                    actor,
                    f"Ambiguous test-game outcome ({type(exc).__name__}) for {op_key}; reconcile before retry",
                )
            raise

    def run_paired_plan(
        self,
        job_id,
        actor,
        product,
        plan_path,
        baseline_source,
        *,
        language="C++",
        delay_seconds=1.5,
        check_limits=True,
        send=replay.request,
        dry_run=False,
    ):
        """Execute missing games in a predeclared paired plan in alternating order, then screen."""
        plan_file = Path(plan_path).resolve()
        raw_plan = plan_file.read_bytes()
        raw_sha = digest(raw_plan)
        plan = json.loads(raw_plan)
        cohort_pairs = _cohort_pairs(plan)
        base_path = Path(baseline_source).resolve()
        base_sha = digest(base_path.read_bytes())
        with self.transaction(write=False) as db:
            job = self._get(db, job_id)
            self._check_admissible(job, time.time(), actor=actor)
            cand_path = Path(job["artifacts"]["candidate_source"]).resolve()
            cand_sha = job["artifacts"]["candidate_source_sha256"]
            existing_preplay = job["artifacts"].get("preplay_plan")
        if plan.get("baseline_sha256") != base_sha or plan.get("candidate_sha256") != cand_sha:
            raise JobError("Plan source hashes do not match baseline and frozen candidate")
        if digest(cand_path.read_bytes()) != cand_sha:
            raise JobError("Candidate source changed on disk before paired plan")
        missing = sum(
            1
            for p in plan["pairs"]
            for r in ("baseline", "candidate")
            if not (p.get(r) and Path(p[r]).is_file())
        )
        if dry_run:
            cohort_sha = _cohort_digest(plan)
            return {
                "dry_run": True,
                "missing_games": missing,
                "pairs": len(plan["pairs"]),
                "cohort_sha256": cohort_sha,
            }
        if existing_preplay is None and any(
            p.get(role) for p in plan["pairs"] for role in ("baseline", "candidate")
        ):
            raise JobError("Cannot freeze pre-play plan with pre-populated report paths")
        if isinstance(plan.get("rules"), str) and plan["rules"].strip():
            try:
                paired._check_plan(plan)
            except ValueError as exc:
                raise JobError(f"Invalid paired plan: {exc}") from exc
            if len(plan["pairs"]) < plan["min_pairs"]:
                raise JobError(
                    f"Invalid paired plan: {len(plan['pairs'])} pairs fewer than min_pairs {plan['min_pairs']}"
                )
        if missing > 0 and check_limits:
            limits = send(f"/limits?puzzle={product.ID}")
            _check_test_game_quota(limits, missing)
        if missing > 0:
            puzzle = send(f"/puzzles/{product.ID}")
            rem = replay._requests_remaining(puzzle.get("limits"))
            if rem is None:
                raise JobError("Missing or malformed request quota in /puzzles response")
            if rem < 2:
                raise BudgetExceeded("Insufficient request quota to read rules fingerprint")
            live_rules = puzzle["league"] + ":" + digest(puzzle["statement"].encode())
            if isinstance(plan.get("rules"), str) and plan["rules"].strip():
                if plan["rules"] != live_rules:
                    raise JobError(
                        f"Plan rules {plan['rules']} do not match live rules {live_rules}"
                    )
            else:
                plan["rules"] = live_rules
                _atomic_write_json(plan_file, plan)
                raw_plan = plan_file.read_bytes()
                raw_sha = digest(raw_plan)
        try:
            paired._check_plan(plan)
        except ValueError as exc:
            raise JobError(f"Invalid paired plan: {exc}") from exc
        if len(plan["pairs"]) < plan["min_pairs"]:
            raise JobError(
                f"Invalid paired plan: {len(plan['pairs'])} pairs fewer than min_pairs {plan['min_pairs']}"
            )
        if digest(base_path.read_bytes()) != base_sha:
            raise JobError("Baseline source changed on disk before paired plan freeze")
        if digest(cand_path.read_bytes()) != cand_sha:
            raise JobError("Candidate source changed on disk before paired plan freeze")
        cohort_sha = _cohort_digest(plan)
        if existing_preplay is not None:
            if existing_preplay.get("rules") != plan["rules"]:
                raise JobError("Paired plan rules do not match pre-play freeze")
            if existing_preplay.get("cohort_sha256") != cohort_sha:
                raise JobError("Paired plan cohort does not match pre-play freeze")
        if existing_preplay is None:
            recorded_at_ts = time.time()
            recorded_at = datetime.now(timezone.utc).isoformat()
            preplay = {
                "cohort_sha256": cohort_sha,
                "raw_sha256": raw_sha,
                "rules": plan["rules"],
                "pairs": cohort_pairs,
                "min_pairs": plan.get("min_pairs"),
                "min_gain": plan.get("min_gain"),
                "baseline_sha256": base_sha,
                "candidate_sha256": cand_sha,
                "recorded_at": recorded_at,
                "recorded_at_ts": recorded_at_ts,
            }
            with self.transaction() as db:
                job = self._get(db, job_id)
                self._check_admissible(job, time.time(), actor=actor)
                if (
                    job["artifacts"].get("candidate_source_sha256") != cand_sha
                    or Path(job["artifacts"]["candidate_source"]).resolve() != cand_path
                ):
                    raise JobError("Frozen candidate changed before paired plan freeze")
                if digest(base_path.read_bytes()) != base_sha:
                    raise JobError("Baseline source changed on disk before paired plan freeze")
                if digest(cand_path.read_bytes()) != cand_sha:
                    raise JobError("Candidate source changed on disk before paired plan freeze")
                prior = job["artifacts"].get("preplay_plan")
                if prior is not None:
                    if prior.get("rules") != plan["rules"] or prior.get("cohort_sha256") != cohort_sha:
                        raise JobError("Paired plan cohort does not match pre-play freeze")
                else:
                    job["artifacts"]["preplay_plan"] = preplay
                    job["artifacts"].setdefault("candidate_history", {}).setdefault(cand_sha, {})["preplay_plan"] = preplay
                    self._save(db, job)
                    self._log(
                        db,
                        job_id,
                        actor,
                        "preplay_plan",
                        {
                            "cohort_sha256": cohort_sha,
                            "raw_sha256": raw_sha,
                            "pairs": len(cohort_pairs),
                            "rules": plan["rules"],
                        },
                    )

        def _write_plan():
            _atomic_write_json(plan_file, plan)

        remaining_missing = missing
        sources = {"baseline": base_path, "candidate": cand_path}
        for index, pair in enumerate(plan["pairs"]):
            order = ("baseline", "candidate") if index % 2 == 0 else ("candidate", "baseline")
            target = {
                "game_id": pair["game_id"],
                "options": pair["options"],
                "seat": pair["seat"],
                "opponent": pair["opponent"],
                "scores": pair.get("scores", [0.0, 0.0]),
            }
            if pair.get("mode"):
                target["mode"] = pair["mode"]
            for role in order:
                if pair.get(role) and Path(pair[role]).is_file():
                    continue
                self.heartbeat(job_id, actor)
                res = self.run_test_game(
                    job_id,
                    actor,
                    product,
                    target,
                    role,
                    sources[role],
                    language=language,
                    cohort_sha256=cohort_sha,
                    expected_rules=plan["rules"],
                    expected_sha256=base_sha if role == "baseline" else cand_sha,
                    expected_sources={
                        "baseline": (base_path, base_sha),
                        "candidate": (cand_path, cand_sha),
                    },
                    send=send,
                )
                if res["rules"] != plan["rules"]:
                    self.block(
                        job_id,
                        actor,
                        f"Rules changed mid-plan: {res['rules']} != {plan['rules']}",
                    )
                    raise JobError("Rules changed during paired plan execution")
                pair[role] = res["report_path"]
                _write_plan()
                remaining_missing -= 1
                if remaining_missing > 0:
                    _check_returned_limits(res.get("limits"), remaining_missing)
                if delay_seconds > 0:
                    time.sleep(delay_seconds)
        return self.evaluate_paired(job_id, actor, product, plan_file)

    def _verify_paired_provenance(self, db, job_id, manifest, preplay, result=None, preloaded=None):
        cohort_sha = preplay.get("cohort_sha256")
        freeze_ts = preplay.get("recorded_at_ts", 0)
        ops = db.execute(
            "SELECT created_at, payload FROM external_ops WHERE job_id=? AND kind='test_game' AND state='completed'",
            (job_id,),
        ).fetchall()
        provenance = {}
        for row in ops:
            if freeze_ts and row["created_at"] < freeze_ts:
                continue
            payload = json.loads(row["payload"])
            if payload.get("cohort_sha256") != cohort_sha:
                continue
            if payload.get("provenance_verified") is not True:
                continue
            tgt = payload.get("target") or {}
            gid = tgt.get("game_id")
            role = payload.get("role")
            src = payload.get("source_sha256")
            if gid is not None and role and src:
                provenance[(gid, role, src)] = payload.get("report_sha256")
        loaded = {} if preloaded is None else dict(preloaded)
        for pair in manifest.get("pairs", []):
            gid = pair["game_id"]
            for role in ("baseline", "candidate"):
                path_str = pair.get(role)
                if not path_str:
                    continue
                src_sha = manifest.get(f"{role}_sha256")
                expected_sha = provenance.get((gid, role, src_sha))
                if not expected_sha:
                    raise JobError(
                        f"Paired report for game {gid} ({role}) lacks completed cohort provenance from this job"
                    )
                if (gid, role) in loaded:
                    raw = loaded[(gid, role)]
                else:
                    report_path = Path(path_str)
                    if not report_path.is_file():
                        raise JobError(
                            f"Paired report for game {gid} ({role}) lacks completed cohort provenance from this job"
                        )
                    raw = report_path.read_bytes()
                    loaded[(gid, role)] = raw
                if digest(raw) != expected_sha:
                    raise JobError(
                        f"Paired report for game {gid} ({role}) does not match recorded provenance digest"
                    )
        if result is not None:
            for pair in result.get("pairs", []):
                gid = pair["game_id"]
                for role in ("baseline", "candidate"):
                    if role not in pair:
                        continue
                    src_sha = manifest.get(f"{role}_sha256")
                    expected_sha = provenance.get((gid, role, src_sha))
                    if not expected_sha or expected_sha != pair[role].get("report_sha256"):
                        raise JobError(
                            f"Paired report for game {gid} ({role}) lacks completed cohort provenance from this job"
                        )
        return loaded

    def evaluate_paired(self, job_id, actor, product, manifest_path):
        manifest_file = Path(manifest_path).resolve()
        raw = manifest_file.read_bytes()
        manifest = json.loads(raw)
        cohort_sha = _cohort_digest(manifest)
        with self.transaction(write=False) as db:
            job = self._get(db, job_id)
            self._check_admissible(job, time.time(), actor=actor)
            frozen_src = job["artifacts"].get("candidate_source_sha256")
            if not frozen_src or manifest.get("candidate_sha256") != frozen_src:
                raise JobError("Paired manifest candidate_sha256 does not match frozen candidate")
            preplay = job["artifacts"].get("preplay_plan")
            if not isinstance(preplay, dict):
                raise JobError("Cannot evaluate paired manifest without a recorded pre-play cohort freeze")
            if manifest.get("rules") != preplay.get("rules"):
                raise JobError("Paired manifest rules do not match pre-play freeze")
            if cohort_sha != preplay.get("cohort_sha256"):
                raise JobError("Paired manifest cohort does not match pre-play freeze")
            preloaded = self._verify_paired_provenance(db, job_id, manifest, preplay)
        result = {"kind": "paired", "product": product.ID, "manifest_sha256": digest(raw)}
        result.update(paired.evaluate(product, manifest, preloaded=preloaded))
        report_path, report_sha = save_report_with_digest(product.RUNS, "paired", result)
        with self.transaction() as db:
            job = self._get(db, job_id)
            self._check_admissible(job, time.time(), actor=actor)
            preplay = job["artifacts"].get("preplay_plan")
            if not isinstance(preplay, dict):
                raise JobError("Cannot evaluate paired manifest without a recorded pre-play cohort freeze")
            if manifest.get("rules") != preplay.get("rules") or (
                result.get("policy", {}).get("rules") not in (None, preplay.get("rules"))
            ):
                raise JobError("Paired manifest rules do not match pre-play freeze")
            if cohort_sha != preplay.get("cohort_sha256"):
                raise JobError("Paired manifest cohort does not match pre-play freeze")
            self._verify_paired_provenance(db, job_id, manifest, preplay, result, preloaded=preloaded)
            job["stage"] = "evaluate"
            job["artifacts"]["paired_evaluation"] = {
                "verdict": result["verdict"],
                "manifest": str(manifest_file),
                "manifest_sha256": result["manifest_sha256"],
                "cohort_sha256": cohort_sha,
                "preplay_cohort_sha256": preplay["cohort_sha256"],
                "report": str(report_path),
                "report_sha256": report_sha,
                "rules": result.get("policy", {}).get("rules"),
                "candidate_sha256": result.get("policy", {}).get("candidate_sha256"),
                "baseline_sha256": result.get("policy", {}).get("baseline_sha256"),
                "complete": result.get("complete"),
                "mean_gain": result.get("mean_gain"),
            }
            self._save(db, job)
            self._log(
                db,
                job_id,
                actor,
                "stage",
                {"stage": "evaluate", "verdict": result["verdict"], "mean_gain": result.get("mean_gain")},
            )
        return result, report_path

    def record_review(self, job_id, reviewer, verdict, note, now=None):
        reviewer = tickets.field(reviewer, "Reviewer", 60)
        note = tickets.field(note, "Review note", 2000)
        if verdict not in ("approved", "changes_requested", "rejected"):
            raise JobError("Review verdict must be approved, changes_requested or rejected")
        ts = time.time() if now is None else now
        with self.transaction() as db:
            job = self._get(db, job_id)
            self._check_admissible(job, ts, check_lease=False)
            art = job["artifacts"]
            if reviewer in self._implementers(job):
                raise JobError("Independent reviewer must differ from the job actor and implementer")
            src_sha = art.get("candidate_source_sha256")
            bin_sha = art.get("candidate_binary_sha256")
            if not src_sha or not bin_sha:
                raise JobError("Cannot review a job without frozen candidate digests")
            strat = art.get("strategy_check") or {}
            san = art.get("sanitizer_check")
            preplay = art.get("preplay_plan")
            ev = art.get("paired_evaluation") or {}
            if verdict == "approved":
                if (
                    strat.get("verdict") != "PASS"
                    or strat.get("source_sha256") != src_sha
                    or strat.get("binary_sha256") != bin_sha
                ):
                    raise JobError("Cannot approve review before strategy verification passes")
                if san is not None and (
                    san.get("verdict") != "PASS" or san.get("source_sha256") != src_sha
                ):
                    raise JobError("Cannot approve review when sanitizer verification has not passed")
                if not isinstance(preplay, dict) or not (
                    isinstance(preplay.get("rules"), str)
                    and preplay["rules"].strip()
                    and isinstance(preplay.get("cohort_sha256"), str)
                    and preplay.get("candidate_sha256") == src_sha
                ):
                    raise JobError("Cannot approve review without a matching pre-play cohort freeze")
                if ev.get("verdict") != "PASS" or ev.get("candidate_sha256") != src_sha:
                    raise JobError("Cannot approve review before paired evaluation passes")
                if ev.get("preplay_cohort_sha256") != preplay["cohort_sha256"]:
                    raise JobError("Cannot approve review when paired cohort does not match pre-play freeze")
                if ev.get("rules") != preplay["rules"]:
                    raise JobError("Cannot approve review when paired rules do not match pre-play freeze")
            job["stage"] = "review"
            art["review"] = {
                "reviewer": reviewer,
                "verdict": verdict,
                "note": note,
                "time": ts,
                "candidate_source_sha256": src_sha,
                "candidate_binary_sha256": bin_sha,
                "paired_manifest_sha256": ev.get("manifest_sha256"),
                "paired_cohort_sha256": preplay.get("cohort_sha256") if isinstance(preplay, dict) else None,
                "rules": ev.get("rules"),
            }
            self._save(db, job, ts)
            self._log(db, job_id, reviewer, "review", {"verdict": verdict, "note": note}, ts)
            return job

    def release(
        self,
        job_id,
        actor,
        product,
        *,
        language="C++",
        authorized=False,
        send=submit_request,
        dry_run=False,
    ):
        """Reconcile and execute one ranked release with pre-submit intent and readback verification."""
        if not authorized:
            raise JobError("Explicit release authorization flag is required")
        with self.transaction(write=False) as db:
            job = self._get(db, job_id)
            self._check_admissible(job, time.time(), actor=actor)
            src_sha, expected_rules, rev = self._assert_release_ready(job)
            code, disk_sha = _read_source_utf8(job["artifacts"]["candidate_source"])
            if disk_sha != src_sha:
                raise JobError("Candidate source changed on disk before release")

        if dry_run:
            return {
                "dry_run": True,
                "product": product.ID,
                "source_sha256": src_sha,
                "expected_rules": expected_rules,
                "reviewer": rev["reviewer"],
            }

        # Confirm authenticated account, live rules, quota and prior submission BEFORE reserving.
        me = send("/me")
        if not isinstance(me, dict):
            raise JobError("Failed to verify authenticated CodinGame account via /me")
        puzzle = send(f"/puzzles/{product.ID}")
        live_rules = puzzle["league"] + ":" + digest(puzzle["statement"].encode())
        if live_rules != expected_rules:
            self.block(job_id, actor, f"Rules changed before release: {live_rules} != {expected_rules}")
            raise JobError("Rules or league changed before release")
        limits = send(f"/limits?puzzle={product.ID}")
        _check_submit_quota(limits)
        subs = send(f"/puzzles/{product.ID}/submissions").get("submissions", [])
        previous_id = subs[0]["submission_id"] if subs else None

        def _revalidate_before_reserve(fresh_job):
            self._assert_release_ready(
                fresh_job, expected_src_sha=src_sha, expected_rules=live_rules
            )
            _, latest_disk_sha = _read_source_utf8(fresh_job["artifacts"]["candidate_source"])
            if latest_disk_sha != src_sha:
                raise JobError("Candidate source changed on disk before release reservation")

        op_key = f"{job_id}:submit:{src_sha}"
        op_id = self.reserve_external(
            job_id,
            actor,
            "submit",
            op_key,
            {
                "product": product.ID,
                "language": language,
                "source_sha256": src_sha,
                "previous_submission_id": previous_id,
                "rules": live_rules,
            },
            validator=_revalidate_before_reserve,
        )
        try:
            posted = send(
                f"/puzzles/{product.ID}/submissions",
                {"language": language, "code": code},
            )
            new_id = int(posted["submission_id"])
            reconciled = False
        except Exception as exc:
            # Never blindly resubmit after a timeout or ambiguous error: inspect submissions first.
            try:
                after = send(f"/puzzles/{product.ID}/submissions").get("submissions", [])
            except Exception:
                self.block(
                    job_id,
                    actor,
                    f"Release POST failed ({type(exc).__name__}) and reconciliation could not read submissions",
                )
                raise
            latest_id = after[0]["submission_id"] if after else None
            if latest_id and latest_id != previous_id:
                new_id = int(latest_id)
                reconciled = True
            else:
                self.complete_external(job_id, actor, op_id, "failed", {"error": type(exc).__name__})
                self.block(job_id, actor, f"Release POST failed ({type(exc).__name__}); no new submission found")
                raise

        # Persist new_id immediately BEFORE readback so a transient readback error never loses it.
        self._update_external_payload(
            job_id, op_id, {"submission_id": new_id, "reconciled_after_error": reconciled}
        )
        try:
            readback = send(f"/puzzles/{product.ID}/submissions/{new_id}")
            readback_sha = digest(readback["code"].encode("utf-8"))
        except Exception as exc:
            self.block(
                job_id,
                actor,
                f"Readback failed ({type(exc).__name__}) for submission {new_id}; "
                f"previous submission was {previous_id}. Verify readback before any retry.",
            )
            raise

        if readback_sha != src_sha:
            self.complete_external(
                job_id,
                actor,
                op_id,
                "failed",
                {"submission_id": new_id, "readback_sha256": readback_sha, "mismatch": True},
                count_usage=True,
            )
            self.block(
                job_id,
                actor,
                f"Readback SHA mismatch on submission {new_id}: {readback_sha[:12]} != {src_sha[:12]}. "
                f"Previous submission was {previous_id}.",
            )
            raise JobError("Release readback SHA mismatch")

        self.complete_external(
            job_id,
            actor,
            op_id,
            "reconciled" if reconciled else "completed",
            {
                "submission_id": new_id,
                "previous_submission_id": previous_id,
                "readback_sha256": readback_sha,
                "reconciled_after_error": reconciled,
            },
        )
        with self.transaction() as db:
            job = self._get(db, job_id)
            job["stage"] = "release"
            job["artifacts"]["release"] = {
                "submission_id": new_id,
                "previous_submission_id": previous_id,
                "source_sha256": src_sha,
                "readback_sha256": readback_sha,
                "verified": True,
                "reconciled_after_error": reconciled,
                "rules": live_rules,
            }
            self._save(db, job)
            self._log(
                db,
                job_id,
                actor,
                "stage",
                {"stage": "release", "submission_id": new_id, "reconciled": reconciled},
            )
            return job["artifacts"]["release"]

    def complete(self, job_id, actor, note, now=None):
        note = tickets.field(note, "Completion note", 2000)
        ts = time.time() if now is None else now
        with self.transaction() as db:
            job = self._get(db, job_id)
            self._check_admissible(job, ts, actor=actor, check_lease=False)
            pending = db.execute(
                "SELECT op_key FROM external_ops WHERE job_id=? AND state='pending' LIMIT 1", (job_id,)
            ).fetchone()
            if pending:
                raise Conflict(f"Cannot complete job with pending external op {pending['op_key']}")
            job["state"] = "completed"
            job["stage"] = "done"
            self._save(db, job, ts)
            self._log(db, job_id, actor, "complete", {"note": note}, ts)
            return job


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor", default="coordinator")
    parser.add_argument("--db", type=Path, default=DATABASE)
    sub = parser.add_subparsers(dest="command", required=True)

    ls = sub.add_parser("list")
    ls.add_argument("--ticket")
    ls.add_argument("--product", choices=sorted(tickets.PRODUCTS))

    st = sub.add_parser("start")
    st.add_argument("ticket")
    st.add_argument("--max-attempts", type=int, default=DEFAULT_BUDGET["max_attempts"])
    st.add_argument("--max-seconds", type=int, default=DEFAULT_BUDGET["max_seconds"])
    st.add_argument("--max-games", type=int, default=DEFAULT_BUDGET["max_games"])
    st.add_argument("--max-submits", type=int, default=DEFAULT_BUDGET["max_submits"])
    st.add_argument("--unattended", action="store_true")

    show = sub.add_parser("status")
    show.add_argument("job_id")

    frz = sub.add_parser("freeze")
    frz.add_argument("job_id")
    frz.add_argument("source", type=Path)
    frz.add_argument("binary", type=Path)

    ver = sub.add_parser("verify")
    ver.add_argument("job_id")
    ver.add_argument("--count", type=int, default=1000)
    ver.add_argument("--seed", type=int, default=42)
    ver.add_argument("--holdout", type=Path)
    ver.add_argument("--sanitize", action="store_true")
    ver.add_argument("--sanitize-count", type=int)

    ev = sub.add_parser("paired")
    ev.add_argument("job_id")
    ev.add_argument("manifest", type=Path)

    rp = sub.add_parser("run-plan")
    rp.add_argument("job_id")
    rp.add_argument("plan", type=Path)
    rp.add_argument("--baseline", type=Path)
    rp.add_argument("--skip-limits-check", action="store_true")
    rp.add_argument("--dry-run", action="store_true")

    rev = sub.add_parser("review")
    rev.add_argument("job_id")
    rev.add_argument("--verdict", choices=["approved", "changes_requested", "rejected"], required=True)
    rev.add_argument("note")

    stp = sub.add_parser("stop")
    stp.add_argument("job_id")
    stp.add_argument("reason")

    res = sub.add_parser("resume")
    res.add_argument("job_id")

    rel = sub.add_parser("release")
    rel.add_argument("job_id")
    rel.add_argument("--authorized", action="store_true")
    rel.add_argument("--dry-run", action="store_true")

    comp = sub.add_parser("complete")
    comp.add_argument("job_id")
    comp.add_argument("note")

    args = parser.parse_args()
    store = JobStore(args.db)
    try:
        if args.command == "list":
            for j in store.list(args.ticket, args.product):
                print(
                    f"{j['job_id']}  {j['ticket_id']}  {j['product']}  {j['state']}  "
                    f"stage={j['stage']}  attempt={j['attempt']}/{j['budget']['max_attempts']}  "
                    f"games={j['usage']['games_used']}/{j['budget']['max_games']}  "
                    f"submits={j['usage']['submits_used']}/{j['budget']['max_submits']}"
                )
        elif args.command == "start":
            job = store.start(
                args.ticket,
                args.actor,
                budget={
                    "max_attempts": args.max_attempts,
                    "max_seconds": args.max_seconds,
                    "max_games": args.max_games,
                    "max_submits": args.max_submits,
                },
                unattended=args.unattended,
            )
            print(json.dumps(job, indent=2))
        elif args.command == "status":
            print(json.dumps(store.get(args.job_id), indent=2))
        elif args.command == "freeze":
            print(json.dumps(store.freeze_candidate(args.job_id, args.actor, args.source, args.binary), indent=2))
        elif args.command == "verify":
            print(
                json.dumps(
                    store.verify_candidate(
                        args.job_id,
                        args.actor,
                        count=args.count,
                        seed=args.seed,
                        holdout=args.holdout,
                        sanitize=args.sanitize,
                        sanitize_count=args.sanitize_count,
                    ),
                    indent=2,
                )
            )
        elif args.command == "paired":
            job = store.get(args.job_id)
            result, path = store.evaluate_paired(args.job_id, args.actor, load_product(job["product"]), args.manifest)
            print(json.dumps({"report": str(path), "verdict": result["verdict"], "mean_gain": result.get("mean_gain"), "reasons": result.get("reasons")}, indent=2))
        elif args.command == "run-plan":
            job = store.get(args.job_id)
            prod = load_product(job["product"])
            out = store.run_paired_plan(
                args.job_id,
                args.actor,
                prod,
                args.plan,
                args.baseline or prod.SOURCE,
                check_limits=not args.skip_limits_check,
                dry_run=args.dry_run,
            )
            if args.dry_run:
                print(json.dumps(out, indent=2))
            else:
                result, path = out
                print(json.dumps({"report": str(path), "verdict": result["verdict"], "mean_gain": result.get("mean_gain"), "reasons": result.get("reasons")}, indent=2))
        elif args.command == "review":
            print(json.dumps(store.record_review(args.job_id, args.actor, args.verdict, args.note), indent=2))
        elif args.command == "stop":
            print(json.dumps(store.request_stop(args.job_id, args.actor, args.reason), indent=2))
        elif args.command == "resume":
            print(json.dumps(store.resume(args.job_id, args.actor), indent=2))
        elif args.command == "release":
            job = store.get(args.job_id)
            out = store.release(
                args.job_id,
                args.actor,
                load_product(job["product"]),
                authorized=args.authorized,
                dry_run=args.dry_run,
            )
            print(json.dumps(out, indent=2))
        elif args.command == "complete":
            print(json.dumps(store.complete(args.job_id, args.actor, args.note), indent=2))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
