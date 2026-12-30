"""Account-wide external resource scheduler, quota backoff, reconciliation and rollback (M4).

Serializes external evaluations, releases and rollbacks across concurrent campaigns
sharing one account via a global file lock and SQLite account_ops ledger.
Run `python3 -m factory.scheduler --help`.
"""

import argparse
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time

from factory import connector as connector_mod, replay
from factory.runner import digest, path_lock

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "runs" / "factory" / "scheduler.sqlite3"
LOCK_FILE = ROOT / "runs" / "factory" / "external.lock"
RETRY_AFTER_RE = re.compile(r"Wait at least\s+([0-9]+)\s+seconds", re.IGNORECASE)
EVAL_ID_RE = re.compile(r"test game\s+([0-9]+)", re.IGNORECASE)


class SchedulerError(ValueError):
    """Invalid scheduler operation or failed precondition."""


class QuotaWait(SchedulerError):
    """An external quota window or rate limit requires waiting before retrying."""

    def __init__(self, reason, *, wait_seconds=60, window="unknown", limits=None):
        super().__init__(reason)
        self.reason = reason
        self.wait_seconds = int(wait_seconds)
        self.window = window
        self.limits = limits


class ReconciliationRequired(SchedulerError):
    """An unresolved external operation blocks new mutating calls until reconciled."""

    def __init__(self, op_id, op_key, detail, *, status="reconcile_required"):
        super().__init__(f"{status}: {op_key} ({op_id}): {detail}")
        self.op_id = op_id
        self.op_key = op_key
        self.status = status
        self.detail = detail


def _retry_after_seconds(exc, default=60):
    match = RETRY_AFTER_RE.search(str(exc))
    if match:
        return max(1, int(match.group(1)))
    return default


def _is_rate_limited(exc):
    return "HTTP 429" in str(exc)


def _new_op_id():
    return f"acctop-{time.time_ns()}-{secrets.token_hex(4)}"


def _quota_windows(raw, label):
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, list) and raw:
        return raw
    raise SchedulerError(f"Missing {label} quota windows in /limits response")


def _window_wait(window):
    reset = window.get("resets_in_seconds")
    if type(reset) is int and reset > 0:
        return reset
    win_s = window.get("window_seconds")
    if type(win_s) is int and win_s > 0:
        return win_s
    return 60


def _inspect_quota(limits, *, kind, needed=1, min_requests=4):
    if not isinstance(limits, dict):
        raise SchedulerError("Malformed /limits response")
    rem = replay._requests_remaining(limits)
    if rem is None:
        raise QuotaWait(
            "Missing request quota in /limits response",
            wait_seconds=60,
            window="requests",
            limits=limits,
        )
    if rem < min_requests:
        raise QuotaWait(
            f"Insufficient request quota: {rem} remaining, {min_requests} required",
            wait_seconds=60,
            window="requests",
            limits=limits,
        )
    if kind == "eval":
        windows = _quota_windows(limits.get("test_games"), "test_games")
        for window in windows:
            if (
                not isinstance(window, dict)
                or type(window.get("remaining")) is not int
                or type(window.get("window_seconds")) is not int
                or window["window_seconds"] <= 0
            ):
                raise SchedulerError("Malformed test_games quota window in /limits response")
            name = window.get("name", f"{window['window_seconds']}s")
            required = needed if window["window_seconds"] >= 300 else 1
            if window["remaining"] < required:
                raise QuotaWait(
                    f"Insufficient quota in {name}: {window['remaining']} remaining, {required} required",
                    wait_seconds=_window_wait(window),
                    window=name,
                    limits=limits,
                )
    elif kind in ("submit", "rollback"):
        windows = _quota_windows(limits.get("submits"), "submits")
        for window in windows:
            if not isinstance(window, dict) or type(window.get("remaining")) is not int:
                raise SchedulerError("Malformed submit quota window in /limits response")
            name = window.get("name", "submits")
            if window["remaining"] < 1:
                raise QuotaWait(
                    f"Submit quota exhausted in {name}",
                    wait_seconds=_window_wait(window),
                    window=name,
                    limits=limits,
                )
    else:
        raise SchedulerError(f"Unsupported quota kind: {kind!r}")
    return limits


class ResourceScheduler:
    """Global account-level serializer and idempotent external-op ledger."""

    def __init__(self, db_path=DATABASE, lock_path=None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock_path = (
            Path(lock_path)
            if lock_path is not None
            else self.db_path.resolve().with_name("external.lock")
        )
        self.lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.transaction() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS account_ops(
                op_id TEXT PRIMARY KEY,
                account TEXT NOT NULL,
                campaign_id TEXT,
                product TEXT NOT NULL,
                kind TEXT NOT NULL,
                op_key TEXT UNIQUE NOT NULL,
                state TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 1,
                reconcile_attempts INTEGER NOT NULL DEFAULT 0,
                payload TEXT NOT NULL,
                result TEXT,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL)"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS account_ops_acct_state ON account_ops(account, state)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS account_ops_prod_kind_state ON account_ops(product, kind, state)"
            )

    @contextmanager
    def transaction(self, write=True):
        with closing(sqlite3.connect(self.db_path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    @staticmethod
    def _decode_row(row):
        return {
            "op_id": row["op_id"],
            "account": row["account"],
            "campaign_id": row["campaign_id"],
            "product": row["product"],
            "kind": row["kind"],
            "op_key": row["op_key"],
            "state": row["state"],
            "attempts": row["attempts"],
            "reconcile_attempts": row["reconcile_attempts"],
            "payload": json.loads(row["payload"]),
            "result": json.loads(row["result"]) if row["result"] is not None else None,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_ops(self, *, account=None, product=None, state=None):
        clauses = []
        params = []
        if account is not None:
            clauses.append("account=?")
            params.append(account)
        if product is not None:
            clauses.append("product=?")
            params.append(product)
        if state is not None:
            clauses.append("state=?")
            params.append(state)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.transaction(write=False) as db:
            rows = db.execute(
                f"SELECT * FROM account_ops{where} ORDER BY created_at ASC, op_id ASC",
                params,
            ).fetchall()
            return [self._decode_row(r) for r in rows]

    def pending_ops(self, *, account="default", product=None):
        clauses = ["account=?", "state IN ('pending', 'blocked_manual')"]
        params = [account]
        if product is not None:
            clauses.append("product=?")
            params.append(product)
        with self.transaction(write=False) as db:
            rows = db.execute(
                f"SELECT * FROM account_ops WHERE {' AND '.join(clauses)} ORDER BY created_at ASC, op_id ASC",
                params,
            ).fetchall()
            return [self._decode_row(r) for r in rows]

    def _assert_clear_tx(self, db, account):
        row = db.execute(
            "SELECT op_id, op_key, state FROM account_ops WHERE account=? AND state IN ('pending', 'blocked_manual') ORDER BY created_at ASC LIMIT 1",
            (account,),
        ).fetchone()
        if row is not None:
            status = "blocked_manual" if row["state"] == "blocked_manual" else "reconcile_required"
            raise ReconciliationRequired(
                row["op_id"],
                row["op_key"],
                f"Unresolved operation blocks new external calls for account {account!r}",
                status=status,
            )

    def _update_op_payload(self, op_id, patch):
        now = time.time()
        with self.transaction() as db:
            row = db.execute("SELECT payload FROM account_ops WHERE op_id=?", (op_id,)).fetchone()
            payload = json.loads(row["payload"]) if row is not None else {}
            payload.update(patch)
            db.execute(
                "UPDATE account_ops SET payload=?, updated_at=? WHERE op_id=?",
                (json.dumps(payload, sort_keys=True), now, op_id),
            )

    def _finish_op(self, op_id, state, result=None, *, payload_patch=None, reconcile_attempts=None):
        now = time.time()
        with self.transaction() as db:
            row = db.execute(
                "SELECT payload, reconcile_attempts FROM account_ops WHERE op_id=?",
                (op_id,),
            ).fetchone()
            payload = json.loads(row["payload"])
            if payload_patch:
                payload.update(payload_patch)
            rec_attempts = row["reconcile_attempts"] if reconcile_attempts is None else reconcile_attempts
            db.execute(
                """UPDATE account_ops
                   SET state=?, payload=?, result=?, reconcile_attempts=?, updated_at=?
                   WHERE op_id=?""",
                (
                    state,
                    json.dumps(payload, sort_keys=True),
                    json.dumps(result, sort_keys=True) if result is not None else None,
                    rec_attempts,
                    now,
                    op_id,
                ),
            )

    def check_quota(self, connector, product_id, *, kind, needed=1, min_requests=4):
        try:
            limits = connector.get_limits(product_id)
        except RuntimeError as exc:
            if _is_rate_limited(exc):
                raise QuotaWait(
                    str(exc), wait_seconds=_retry_after_seconds(exc), window="rate_limit"
                ) from exc
            raise
        return _inspect_quota(limits, kind=kind, needed=needed, min_requests=min_requests)

    def execute_eval(
        self,
        connector,
        product_id,
        payload,
        *,
        op_key,
        campaign_id=None,
        account="default",
        expected_env_fingerprint=None,
        check_quota=True,
        needed=1,
        min_requests=2,
    ):
        """Run one external evaluation serialized across all campaigns for this account."""
        with path_lock(self.lock_path):
            with self.transaction(write=False) as db:
                existing = db.execute(
                    "SELECT * FROM account_ops WHERE op_key=?", (op_key,)
                ).fetchone()
                if existing is not None:
                    decoded = self._decode_row(existing)
                    if decoded["state"] in ("completed", "reconciled"):
                        return decoded["result"]
                    if decoded["state"] in ("pending", "blocked_manual"):
                        status = "blocked_manual" if decoded["state"] == "blocked_manual" else "reconcile_required"
                        raise ReconciliationRequired(
                            decoded["op_id"], op_key, "Existing operation is unresolved", status=status
                        )
                self._assert_clear_tx(db, account)
            if check_quota:
                self.check_quota(
                    connector, product_id, kind="eval", needed=needed, min_requests=min_requests
                )
            if expected_env_fingerprint is not None:
                env = connector.get_env(product_id)
                if env["env_fingerprint"] != expected_env_fingerprint:
                    raise SchedulerError(
                        f"Environment changed before eval: {env['env_fingerprint']} != {expected_env_fingerprint}"
                    )
            op_id = _new_op_id()
            ts = time.time()
            with self.transaction() as db:
                self._assert_clear_tx(db, account)
                db.execute(
                    """INSERT INTO account_ops(
                    op_id, account, campaign_id, product, kind, op_key, state,
                    attempts, reconcile_attempts, payload, result, created_at, updated_at)
                    VALUES(?,?,?,?,?,?,?,1,0,?,NULL,?,?)""",
                    (
                        op_id,
                        account,
                        campaign_id,
                        product_id,
                        "eval",
                        op_key,
                        "pending",
                        json.dumps({"product_id": product_id}, sort_keys=True),
                        ts,
                        ts,
                    ),
                )
            try:
                response = connector.run_eval(product_id, payload)
            except Exception as exc:
                if _is_rate_limited(exc):
                    self._finish_op(op_id, "failed", {"error": "rate_limited"})
                    raise QuotaWait(
                        str(exc), wait_seconds=_retry_after_seconds(exc), window="rate_limit"
                    ) from exc
                match = EVAL_ID_RE.search(str(exc))
                if match:
                    self._update_op_payload(op_id, {"eval_id": int(match.group(1))})
                raise ReconciliationRequired(op_id, op_key, f"{type(exc).__name__}: {exc}") from exc
            self._finish_op(op_id, "completed", response)
            return response

    def execute_submit(
        self,
        connector,
        product_id,
        source_or_code,
        *,
        op_key,
        expected_sha256,
        expected_env_fingerprint,
        authorized=False,
        kind="submit",
        language="C++",
        campaign_id=None,
        account="default",
        check_quota=True,
        reason="",
    ):
        """Submit or roll back an artifact under global lock with intent, reconciliation and readback."""
        if not authorized:
            raise SchedulerError("Explicit authorization is required for submit/rollback")
        if kind not in ("submit", "rollback"):
            raise SchedulerError(f"Unsupported submit kind: {kind!r}")
        if isinstance(source_or_code, (Path, os.PathLike)):
            src_path = Path(source_or_code).resolve()
            if not src_path.is_file():
                raise SchedulerError(f"Artifact file not found: {src_path}")
            raw = src_path.read_bytes()
            code = raw.decode("utf-8")
        elif isinstance(source_or_code, str):
            code = source_or_code
            raw = code.encode("utf-8")
        else:
            raise SchedulerError("source_or_code must be a Path or UTF-8 string")
        actual_sha = digest(raw)
        if actual_sha != expected_sha256:
            raise SchedulerError(
                f"Artifact digest mismatch before {kind}: {actual_sha[:12]} != {expected_sha256[:12]}"
            )
        with path_lock(self.lock_path):
            with self.transaction(write=False) as db:
                existing = db.execute(
                    "SELECT * FROM account_ops WHERE op_key=?", (op_key,)
                ).fetchone()
                if existing is not None:
                    decoded = self._decode_row(existing)
                    if decoded["state"] in ("completed", "reconciled"):
                        return decoded["result"]
                    if decoded["state"] in ("pending", "blocked_manual"):
                        status = "blocked_manual" if decoded["state"] == "blocked_manual" else "reconcile_required"
                        raise ReconciliationRequired(
                            decoded["op_id"], op_key, "Existing operation is unresolved", status=status
                        )
                self._assert_clear_tx(db, account)
            me = connector.whoami()
            if not isinstance(me, dict):
                raise SchedulerError("Failed to verify authenticated account via connector.whoami()")
            env = connector.get_env(product_id)
            if env["env_fingerprint"] != expected_env_fingerprint:
                raise SchedulerError(
                    f"Environment changed before {kind}: {env['env_fingerprint']} != {expected_env_fingerprint}"
                )
            if check_quota:
                self.check_quota(connector, product_id, kind=kind, min_requests=4)
            subs = connector.list_releases(product_id)
            previous_id = subs[0]["submission_id"] if subs else None
            op_id = _new_op_id()
            ts = time.time()
            intent = {
                "product_id": product_id,
                "language": language,
                "source_sha256": actual_sha,
                "previous_release_id": previous_id,
                "env_fingerprint": expected_env_fingerprint,
                "reason": reason,
            }
            with self.transaction() as db:
                self._assert_clear_tx(db, account)
                db.execute(
                    """INSERT INTO account_ops(
                    op_id, account, campaign_id, product, kind, op_key, state,
                    attempts, reconcile_attempts, payload, result, created_at, updated_at)
                    VALUES(?,?,?,?,?,?,?,1,0,?,NULL,?,?)""",
                    (
                        op_id,
                        account,
                        campaign_id,
                        product_id,
                        kind,
                        op_key,
                        "pending",
                        json.dumps(intent, sort_keys=True),
                        ts,
                        ts,
                    ),
                )
            reconciled = False
            try:
                posted = connector.submit_artifact(
                    product_id, {"language": language, "code": code}
                )
                new_id = int(posted["release_id"])
            except Exception as exc:
                try:
                    after = connector.list_releases(product_id)
                except Exception as rec_exc:
                    raise ReconciliationRequired(
                        op_id,
                        op_key,
                        f"{kind} failed ({type(exc).__name__}) and reconciliation list failed ({type(rec_exc).__name__})",
                    ) from exc
                latest_id = after[0]["submission_id"] if after else None
                if latest_id is not None and latest_id != previous_id:
                    new_id = int(latest_id)
                    reconciled = True
                else:
                    self._finish_op(op_id, "failed", {"error": type(exc).__name__})
                    if _is_rate_limited(exc):
                        raise QuotaWait(
                            str(exc), wait_seconds=_retry_after_seconds(exc), window="rate_limit"
                        ) from exc
                    raise
            self._update_op_payload(
                op_id, {"release_id": new_id, "reconciled_after_error": reconciled}
            )
            try:
                readback = connector.readback_artifact(product_id, new_id)
                readback_sha = readback["sha256"]
            except Exception as exc:
                raise ReconciliationRequired(
                    op_id,
                    op_key,
                    f"Readback failed ({type(exc).__name__}) for release {new_id}",
                ) from exc
            if readback_sha != actual_sha:
                self._finish_op(
                    op_id,
                    "blocked_manual",
                    {"release_id": new_id, "readback_sha256": readback_sha, "mismatch": True},
                )
                raise ReconciliationRequired(
                    op_id,
                    op_key,
                    f"Readback SHA mismatch for release {new_id}: {readback_sha[:12]} != {actual_sha[:12]}",
                    status="blocked_manual",
                )
            receipt = {
                "op_id": op_id,
                "kind": kind,
                "release_id": new_id,
                "previous_release_id": previous_id,
                "source_sha256": actual_sha,
                "readback_sha256": readback_sha,
                "verified": True,
                "reconciled_after_error": reconciled,
                "env_fingerprint": expected_env_fingerprint,
                "reason": reason,
            }
            self._finish_op(op_id, "reconciled" if reconciled else "completed", receipt)
            return receipt

    def rollback(
        self,
        connector,
        product_id,
        archive_path,
        *,
        expected_sha256,
        expected_env_fingerprint,
        authorized=False,
        op_key=None,
        language="C++",
        campaign_id=None,
        account="default",
        reason="policy rollback",
        check_quota=True,
    ):
        """Restore a verified archived prior artifact with exact readback verification."""
        path = Path(archive_path).resolve()
        if not path.is_file():
            raise SchedulerError(f"Archived rollback artifact not found: {path}")
        key = op_key or f"rollback:{product_id}:{expected_sha256[:12]}:{time.time_ns()}"
        return self.execute_submit(
            connector,
            product_id,
            path,
            op_key=key,
            expected_sha256=expected_sha256,
            expected_env_fingerprint=expected_env_fingerprint,
            authorized=authorized,
            kind="rollback",
            language=language,
            campaign_id=campaign_id,
            account=account,
            check_quota=check_quota,
            reason=reason,
        )

    def reconcile_pending(self, connector, *, account="default", max_attempts=3):
        """Attempt bounded idempotent reconciliation for pending ops on an account."""
        if type(max_attempts) is not int or max_attempts < 1:
            raise SchedulerError("max_attempts must be a positive integer")
        summary = {"resolved": [], "failed": [], "pending": [], "blocked_manual": []}
        with path_lock(self.lock_path):
            with self.transaction(write=False) as db:
                rows = [
                    self._decode_row(r)
                    for r in db.execute(
                        "SELECT * FROM account_ops WHERE account=? AND state='pending' ORDER BY created_at ASC, op_id ASC",
                        (account,),
                    ).fetchall()
                ]
            for op in rows:
                op_id = op["op_id"]
                kind = op["kind"]
                payload = op["payload"]
                product_id = payload.get("product_id", op["product"])
                if op["reconcile_attempts"] >= max_attempts:
                    self._finish_op(op_id, "blocked_manual", {"error": "reconcile_budget_exhausted"})
                    summary["blocked_manual"].append(op_id)
                    continue
                next_attempt = op["reconcile_attempts"] + 1
                if kind in ("submit", "rollback"):
                    release_id = payload.get("release_id")
                    prev_id = payload.get("previous_release_id")
                    expected_sha = payload.get("source_sha256")
                    if release_id is None:
                        try:
                            subs = connector.list_releases(product_id)
                        except Exception as exc:
                            state = "blocked_manual" if next_attempt >= max_attempts else "pending"
                            self._finish_op(
                                op_id,
                                state,
                                {"error": f"list_failed:{type(exc).__name__}"},
                                reconcile_attempts=next_attempt,
                            )
                            summary[state].append(op_id)
                            continue
                        latest_id = subs[0]["submission_id"] if subs else None
                        if latest_id is None or latest_id == prev_id:
                            self._finish_op(
                                op_id,
                                "failed",
                                {"reconciled_absent": True},
                                reconcile_attempts=next_attempt,
                            )
                            summary["failed"].append(op_id)
                            continue
                        release_id = int(latest_id)
                        self._update_op_payload(op_id, {"release_id": release_id})
                    try:
                        readback = connector.readback_artifact(product_id, release_id)
                        readback_sha = readback["sha256"]
                    except Exception as exc:
                        state = "blocked_manual" if next_attempt >= max_attempts else "pending"
                        self._finish_op(
                            op_id,
                            state,
                            {"error": f"readback_failed:{type(exc).__name__}", "release_id": release_id},
                            reconcile_attempts=next_attempt,
                        )
                        summary[state].append(op_id)
                        continue
                    if readback_sha != expected_sha:
                        self._finish_op(
                            op_id,
                            "blocked_manual",
                            {
                                "release_id": int(release_id),
                                "readback_sha256": readback_sha,
                                "mismatch": True,
                            },
                            reconcile_attempts=next_attempt,
                        )
                        summary["blocked_manual"].append(op_id)
                        continue
                    receipt = {
                        "op_id": op_id,
                        "kind": kind,
                        "release_id": int(release_id),
                        "previous_release_id": prev_id,
                        "source_sha256": expected_sha,
                        "readback_sha256": readback_sha,
                        "verified": True,
                        "reconciled_after_error": True,
                        "env_fingerprint": payload.get("env_fingerprint"),
                        "reason": payload.get("reason", ""),
                    }
                    self._finish_op(op_id, "reconciled", receipt, reconcile_attempts=next_attempt)
                    summary["resolved"].append(op_id)
                elif kind == "eval":
                    eval_id = payload.get("eval_id")
                    if eval_id is None:
                        self._finish_op(
                            op_id,
                            "blocked_manual",
                            {"error": "missing_eval_id"},
                            reconcile_attempts=next_attempt,
                        )
                        summary["blocked_manual"].append(op_id)
                        continue
                    try:
                        polled = connector.poll_eval(eval_id)
                    except Exception as exc:
                        state = "blocked_manual" if next_attempt >= max_attempts else "pending"
                        self._finish_op(
                            op_id,
                            state,
                            {"error": f"poll_failed:{type(exc).__name__}", "eval_id": eval_id},
                            reconcile_attempts=next_attempt,
                        )
                        summary[state].append(op_id)
                        continue
                    status = polled.get("status")
                    if status == "done":
                        self._finish_op(op_id, "reconciled", polled, reconcile_attempts=next_attempt)
                        summary["resolved"].append(op_id)
                    elif status == "failed":
                        self._finish_op(op_id, "failed", polled, reconcile_attempts=next_attempt)
                        summary["failed"].append(op_id)
                    else:
                        state = "blocked_manual" if next_attempt >= max_attempts else "pending"
                        self._finish_op(
                            op_id,
                            state,
                            {"status": status, "eval_id": eval_id},
                            reconcile_attempts=next_attempt,
                        )
                        summary[state].append(op_id)
                else:
                    self._finish_op(
                        op_id,
                        "blocked_manual",
                        {"error": f"unsupported_kind:{kind}"},
                        reconcile_attempts=next_attempt,
                    )
                    summary["blocked_manual"].append(op_id)
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DATABASE)
    parser.add_argument("--lock", type=Path)
    parser.add_argument("--account", default="default")
    sub = parser.add_subparsers(dest="command", required=True)

    ls = sub.add_parser("list")
    ls.add_argument("--product")
    ls.add_argument("--state")

    rec = sub.add_parser("reconcile")
    rec.add_argument("--max-attempts", type=int, default=3)

    rb = sub.add_parser("rollback")
    rb.add_argument("product_id")
    rb.add_argument("archive", type=Path)
    rb.add_argument("--sha256", required=True)
    rb.add_argument("--env-fingerprint", required=True)
    rb.add_argument("--reason", default="policy rollback")
    rb.add_argument("--authorized", action="store_true")

    args = parser.parse_args()
    sched = ResourceScheduler(args.db, lock_path=args.lock)
    conn = connector_mod.make_connector("codingame")
    try:
        if args.command == "list":
            out = sched.list_ops(account=args.account, product=args.product, state=args.state)
        elif args.command == "reconcile":
            out = sched.reconcile_pending(
                conn, account=args.account, max_attempts=args.max_attempts
            )
        elif args.command == "rollback":
            out = sched.rollback(
                conn,
                args.product_id,
                args.archive,
                expected_sha256=args.sha256,
                expected_env_fingerprint=args.env_fingerprint,
                authorized=args.authorized,
                account=args.account,
                reason=args.reason,
            )
        print(json.dumps(out, indent=2))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
