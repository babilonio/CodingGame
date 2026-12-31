"""Enforceable durable cost metering protocol and SQLite ledger (M5)."""

from contextlib import closing, contextmanager
from pathlib import Path
import secrets
import sqlite3
import time
from typing import Any, Protocol, runtime_checkable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "runs" / "factory" / "meters.sqlite3"


class MeterError(ValueError):
    """Invalid meter configuration, reservation or commit."""


class MeterExhausted(MeterError):
    """Meter is unknown/unenforceable or remaining budget cannot admit spend."""


@runtime_checkable
class CostMeter(Protocol):
    meter_id: str
    unit: str
    cap: int

    def remaining(self) -> int: ...

    def reserve(self, estimate: int, *, label: str = "") -> str: ...

    def commit(self, reservation_id: str, actual: int) -> None: ...

    def release(self, reservation_id: str) -> None: ...

    def is_enforceable(self) -> bool: ...

    def snapshot(self) -> dict[str, Any]: ...


class UnknownMeter:
    """Fail-closed sentinel representing an unconfigured or unenforceable cost meter."""

    meter_id = "unknown"
    unit = "unknown"
    cap = 0

    def remaining(self) -> int:
        return 0

    def reserve(self, estimate: int, *, label: str = "") -> str:
        raise MeterExhausted("Cost meter is unknown; unattended spend is disabled")

    def commit(self, reservation_id: str, actual: int) -> None:
        raise MeterExhausted("Cost meter is unknown")

    def release(self, reservation_id: str) -> None:
        return None

    def is_enforceable(self) -> bool:
        return False

    def snapshot(self) -> dict[str, Any]:
        return {
            "meter_id": self.meter_id,
            "unit": self.unit,
            "cap": self.cap,
            "committed": 0,
            "reserved": 0,
            "remaining": 0,
            "enforceable": False,
        }


class LedgerCostMeter:
    """SQLite-backed enforceable budget ledger with atomic reserve/commit/release."""

    def __init__(self, meter_id: str, *, unit: str, cap: int, db_path: Path = DEFAULT_DB):
        if not isinstance(meter_id, str) or not meter_id.strip() or meter_id.strip() == "unknown":
            raise MeterError("meter_id must be a non-empty string other than 'unknown'")
        if not isinstance(unit, str) or not unit.strip():
            raise MeterError("unit must be a non-empty string")
        if type(cap) is not int or cap <= 0:
            raise MeterError("cap must be a positive integer")
        self.meter_id = meter_id.strip()
        self.unit = unit.strip()
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        now = time.time()
        with self._transaction() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS meters(
                meter_id TEXT PRIMARY KEY,
                unit TEXT NOT NULL,
                cap INTEGER NOT NULL,
                committed INTEGER NOT NULL DEFAULT 0,
                reserved INTEGER NOT NULL DEFAULT 0,
                updated_at REAL NOT NULL)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS meter_reservations(
                res_id TEXT PRIMARY KEY,
                meter_id TEXT NOT NULL REFERENCES meters(meter_id),
                label TEXT NOT NULL,
                estimate INTEGER NOT NULL,
                actual INTEGER,
                state TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL)"""
            )
            existing = db.execute(
                "SELECT unit, cap FROM meters WHERE meter_id=?", (self.meter_id,)
            ).fetchone()
            if existing is None:
                db.execute(
                    "INSERT INTO meters(meter_id, unit, cap, committed, reserved, updated_at) VALUES(?,?,?,0,0,?)",
                    (self.meter_id, self.unit, cap, now),
                )
                self.cap = cap
            else:
                if existing["unit"] != self.unit:
                    raise MeterError(
                        f"Conflicting unit for meter {self.meter_id!r}: existing {existing['unit']!r} != {self.unit!r}"
                    )
                self.cap = int(existing["cap"])

    @contextmanager
    def _transaction(self, write: bool = True):
        with closing(sqlite3.connect(self.db_path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def is_enforceable(self) -> bool:
        return (
            isinstance(self.meter_id, str)
            and bool(self.meter_id)
            and self.meter_id != "unknown"
            and isinstance(self.unit, str)
            and bool(self.unit)
            and type(self.cap) is int
            and self.cap > 0
        )

    def snapshot(self) -> dict[str, Any]:
        return self.read_snapshot(self.db_path, self.meter_id, self.unit)

    @staticmethod
    def read_snapshot(path, meter_id, unit):
        """Inspect the original ledger without initializing or repairing it."""
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT unit, cap, committed, reserved FROM meters WHERE meter_id=?",
                (meter_id,),
            ).fetchone()
            if row is None or row["unit"] != unit:
                raise MeterError("Missing or incompatible meter")
            cap = int(row["cap"])
            committed = int(row["committed"])
            reserved = int(row["reserved"])
            return {
                "meter_id": meter_id,
                "unit": row["unit"],
                "cap": cap,
                "committed": committed,
                "reserved": reserved,
                "remaining": max(0, cap - committed - reserved),
                "enforceable": True,
            }

    def remaining(self) -> int:
        return self.snapshot()["remaining"]

    def reserve(self, estimate: int, *, label: str = "") -> str:
        if type(estimate) is not int or estimate <= 0:
            raise MeterError("estimate must be a positive integer")
        res_id = f"res-{time.time_ns()}-{secrets.token_hex(4)}"
        now = time.time()
        with self._transaction() as db:
            row = db.execute(
                "SELECT cap, committed, reserved FROM meters WHERE meter_id=?",
                (self.meter_id,),
            ).fetchone()
            cap = int(row["cap"])
            committed = int(row["committed"])
            reserved = int(row["reserved"])
            if committed + reserved + estimate > cap:
                raise MeterExhausted(
                    f"Meter {self.meter_id!r} exhausted: {cap - committed - reserved} {self.unit} remaining, {estimate} requested"
                )
            db.execute(
                """INSERT INTO meter_reservations(res_id, meter_id, label, estimate, actual, state, created_at, updated_at)
                   VALUES(?,?,?,?,NULL,'active',?,?)""",
                (res_id, self.meter_id, str(label)[:120], estimate, now, now),
            )
            db.execute(
                "UPDATE meters SET reserved=?, updated_at=? WHERE meter_id=?",
                (reserved + estimate, now, self.meter_id),
            )
        return res_id

    def commit(self, reservation_id: str, actual: int) -> None:
        if type(actual) is not int or actual < 0:
            raise MeterError("actual spend must be a non-negative integer")
        now = time.time()
        overrun = False
        cap = committed = 0
        with self._transaction() as db:
            res = db.execute(
                "SELECT estimate, state FROM meter_reservations WHERE res_id=? AND meter_id=?",
                (reservation_id, self.meter_id),
            ).fetchone()
            if res is None:
                raise MeterError(f"Unknown reservation {reservation_id!r} for meter {self.meter_id!r}")
            if res["state"] != "active":
                raise MeterError(f"Reservation {reservation_id!r} is already {res['state']!r}")
            row = db.execute(
                "SELECT cap, committed, reserved FROM meters WHERE meter_id=?",
                (self.meter_id,),
            ).fetchone()
            cap = int(row["cap"])
            new_reserved = max(0, int(row["reserved"]) - int(res["estimate"]))
            committed = int(row["committed"]) + actual
            db.execute(
                "UPDATE meter_reservations SET actual=?, state='committed', updated_at=? WHERE res_id=?",
                (actual, now, reservation_id),
            )
            db.execute(
                "UPDATE meters SET committed=?, reserved=?, updated_at=? WHERE meter_id=?",
                (committed, new_reserved, now, self.meter_id),
            )
            overrun = committed > cap
        if overrun:
            raise MeterExhausted(
                f"Meter {self.meter_id!r} exceeded cap after recording actual spend: {committed}/{cap} {self.unit}"
            )

    def release(self, reservation_id: str) -> None:
        now = time.time()
        with self._transaction() as db:
            res = db.execute(
                "SELECT estimate, state FROM meter_reservations WHERE res_id=? AND meter_id=?",
                (reservation_id, self.meter_id),
            ).fetchone()
            if res is None:
                raise MeterError(f"Unknown reservation {reservation_id!r} for meter {self.meter_id!r}")
            if res["state"] != "active":
                return
            row = db.execute(
                "SELECT reserved FROM meters WHERE meter_id=?",
                (self.meter_id,),
            ).fetchone()
            new_reserved = max(0, int(row["reserved"]) - int(res["estimate"]))
            db.execute(
                "UPDATE meter_reservations SET state='released', updated_at=? WHERE res_id=?",
                (now, reservation_id),
            )
            db.execute(
                "UPDATE meters SET reserved=?, updated_at=? WHERE meter_id=?",
                (new_reserved, now, self.meter_id),
            )
