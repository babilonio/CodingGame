"""Private, per-checkout work queue. Run python3 -m factory.tickets --help."""

import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import time

from factory.runner import path_lock

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "runs" / "factory" / "tickets.sqlite3"
PRODUCTS = {p.parent.name for p in (ROOT / "products").glob("*/bot.cpp")}
TRANSITIONS = {
    "queued": {"start": "active", "block": "blocked"},
    "active": {"review": "review", "block": "blocked", "requeue": "queued"},
    "review": {"complete": "done", "revise": "active", "block": "blocked"},
    "blocked": {"requeue": "queued"},
    "done": {"reopen": "queued"},
}


class Conflict(ValueError):
    """The selected ticket is no longer available for the requested action."""


def field(value, name, limit):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise ValueError(f"{name} requires 1–{limit} characters.")
    return value.strip()


def validate(item):
    if not isinstance(item, dict) or item.keys() - {
        "id",
        "title",
        "priority",
        "criteria",
        "evidence",
        "replays",
    }:
        raise ValueError("Invalid ticket fields.")
    key = field(item.get("id"), "ID", 24)
    if not re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]+", key):
        raise ValueError("Use an ID such as ABC-001.")
    priority = item.get("priority", 2)
    if type(priority) is not int or priority not in (1, 2, 3):
        raise ValueError("Choose priority 1, 2 or 3.")
    replays = item.get("replays", [])
    if (
        not isinstance(replays, list)
        or len(replays) > 10
        or any(type(i) is not int or not 0 < i < 2**53 for i in replays)
    ):
        raise ValueError("Invalid replay IDs.")
    return dict(
        id=key,
        priority=priority,
        title=field(item.get("title"), "Title", 120),
        evidence=field(item.get("evidence"), "Evidence", 2000),
        criteria=field(item.get("criteria"), "Acceptance criteria", 2000),
        replays=replays,
    )


def read_catalog(path):
    specs = json.loads(path.read_bytes())
    if not isinstance(specs, list):
        raise ValueError(f"Expected ticket list in {path}")
    catalog = {}
    for spec in specs:
        item = validate(spec)
        if item["id"] in catalog:
            raise Conflict(f"Duplicate ticket {item['id']} in {path}")
        catalog[item["id"]] = item
    return catalog


def validate_catalog(db, product, root):
    """Compare normalized specs without seeding, updating or creating a store."""
    path = Path(root) / "products" / product / "tickets.json"
    if not path.is_file():
        raise Conflict(f"Missing ticket seed file {path}")
    catalog = read_catalog(path)
    local = {key: validate(json.loads(spec)) for key, spec in db.execute(
        "SELECT id, spec FROM tickets WHERE product=?", (product,)
    )}
    if local != catalog:
        changed = sorted(k for k in local.keys() | catalog if local.get(k) != catalog.get(k))
        raise Conflict(f"Ticket catalog mismatch for {product}: {changed}")


@contextmanager
def read_only(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        yield db


class Queue:
    def __init__(self, path=DATABASE, products=PRODUCTS):
        self.path = Path(path)
        self.root = ROOT
        self.products = frozenset(products)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.transaction() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS tickets(
                id TEXT PRIMARY KEY, product TEXT NOT NULL, priority INTEGER NOT NULL,
                spec TEXT NOT NULL)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS events(
                seq INTEGER PRIMARY KEY, ticket TEXT NOT NULL REFERENCES tickets(id),
                time REAL NOT NULL, action TEXT NOT NULL, state TEXT NOT NULL,
                actor TEXT NOT NULL, owner TEXT, note TEXT NOT NULL,
                run TEXT UNIQUE, sha TEXT)"""
            )
            db.execute("CREATE INDEX IF NOT EXISTS timeline ON events(ticket, seq)")
            fresh = db.execute("SELECT 1 FROM tickets LIMIT 1").fetchone() is None
            seeds = []
            for product in sorted(self.products):
                folder = ROOT / "products" / product
                source = folder / "tickets.json"
                archive = folder / "history" / "tickets.json"
                history = json.loads(archive.read_bytes()) if fresh and archive.exists() else {}
                if source.exists():
                    for item in read_catalog(source).values():
                        events = history.pop(item["id"], None)
                        seeds.append((product, item, events))
                if history:
                    raise ValueError(f"Unknown ticket in {archive}")

            # Preserve the global event sequence before assigning IDs to new seeds,
            # remapping only cross-product seq collisions above the archived maximum.
            ordered = sorted(
                seeds,
                key=lambda row: (
                    row[2][0]["seq"]
                    if row[2] and isinstance(row[2][0].get("seq"), int) and not isinstance(row[2][0].get("seq"), bool)
                    else float("inf"),
                    row[0],
                    row[1]["id"],
                ),
            )
            seen = set()
            for product, item, events in seeds:
                for event in events or ():
                    seq = event.get("seq")
                    if type(seq) is not int or (product, seq) in seen:
                        raise ValueError(f"Invalid event history for {item['id']}: duplicate or invalid seq")
                    seen.add((product, seq))
            taken = set()
            next_seq = (
                max(
                    (
                        event["seq"]
                        for _, _, evs in ordered
                        if evs
                        for event in evs
                        if isinstance(event.get("seq"), int) and not isinstance(event.get("seq"), bool)
                    ),
                    default=0,
                )
                + 1
            )
            for product, item, events in ordered:
                if events is not None:
                    rebased = []
                    prev_orig = 0
                    prev_assigned = 0
                    for event in events:
                        orig = event.get("seq")
                        if (
                            not isinstance(orig, int)
                            or isinstance(orig, bool)
                            or orig <= prev_orig
                        ):
                            raise ValueError(f"Invalid event history for {item['id']}")
                        if orig not in taken and orig > prev_assigned:
                            assigned = orig
                        else:
                            assigned = max(next_seq, prev_assigned + 1)
                            next_seq = assigned + 1
                        taken.add(assigned)
                        prev_orig = orig
                        prev_assigned = assigned
                        rebased.append({**event, "seq": assigned})
                    events = rebased
                self._create(db, product, item, "factory", seed=True, events=events)

    @contextmanager
    def transaction(self, write=True):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            # Reserve the writer before selecting the next ticket or checking a version.
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    @staticmethod
    def _append(db, key, action, state, actor, owner=None, note="", run=None, sha=None):
        db.execute(
            """INSERT INTO events(ticket,time,action,state,actor,owner,note,run,sha)
                     VALUES(?,?,?,?,?,?,?,?,?)""",
            (key, time.time(), action, state, field(actor, "Actor", 60), owner, note, run, sha),
        )
        return key

    def _create(self, db, product, item, actor, seed=False, events=None):
        if product not in self.products:
            raise ValueError("Unknown product.")
        key = item["id"]
        existing = db.execute("SELECT product FROM tickets WHERE id=?", (key,)).fetchone()
        if existing:
            if seed and existing["product"] == product:
                return key
            raise Conflict("Ticket ID already exists.")
        db.execute(
            "INSERT INTO tickets VALUES(?,?,?,?)",
            (key, product, item["priority"], json.dumps(item)),
        )
        if events is None:
            return self._append(db, key, "create", "queued", actor)
        previous = 0
        state = None
        for event in events:
            action = event["action"]
            if state is None:
                expected = "queued" if action == "create" else None
            elif action in ("note", "check"):
                expected = state
            else:
                expected = TRANSITIONS[state].get(action)
            if (
                event["ticket"] != key
                or event["seq"] <= previous
                or not expected
                or event["state"] != expected
            ):
                raise ValueError(f"Invalid event history for {key}")
            previous, state = event["seq"], expected
            db.execute(
                """INSERT INTO events(seq,ticket,time,action,state,actor,owner,note,run,sha)
                   VALUES(:seq,:ticket,:time,:action,:state,:actor,:owner,:note,:run,:sha)""",
                event,
            )
        if not previous:
            raise ValueError(f"Empty event history for {key}")
        return key

    def create(self, product, item, actor, *, sync_catalog=False):
        item = validate(item)
        if not sync_catalog:
            with self.transaction() as db:
                return self._create(db, product, item, actor)
        if product not in self.products:
            raise ValueError("Unknown product.")
        key = item["id"]
        path = self.root / "products" / product / "tickets.json"
        with path_lock(path), self.transaction() as db:
            catalog = read_catalog(path) if path.exists() else {}
            row = db.execute("SELECT product, spec FROM tickets WHERE id=?", (key,)).fetchone()
            if key in catalog and catalog[key] != item:
                raise Conflict(f"Conflicting catalog spec for {key}")
            if row and (row["product"] != product or validate(json.loads(row["spec"])) != item):
                raise Conflict(f"Conflicting local spec for {key}")
            if not row:
                self._create(db, product, item, actor)
            if key not in catalog:
                path.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                    temp_path = Path(tmp.name)
                    tmp.write((json.dumps([*catalog.values(), item], indent=2, ensure_ascii=False) + "\n").encode())
                try:
                    temp_path.replace(path)
                finally:
                    temp_path.unlink(missing_ok=True)
        return key

    @staticmethod
    def _rows(db, product=None, key=None):
        rows = db.execute(
            """SELECT t.product,t.spec,e.state,e.owner,e.seq AS version
            FROM tickets t JOIN events e ON e.seq=(SELECT max(seq) FROM events WHERE ticket=t.id)
            WHERE (? IS NULL OR t.product=?) AND (? IS NULL OR t.id=?)
            ORDER BY CASE e.state WHEN 'active' THEN 0 WHEN 'review' THEN 1
            WHEN 'queued' THEN 2 WHEN 'blocked' THEN 3 ELSE 4 END,t.priority,t.rowid""",
            (product, product, key, key),
        )
        return [
            dict(
                json.loads(r["spec"]),
                product=r["product"],
                state=r["state"],
                owner=r["owner"],
                version=r["version"],
            )
            for r in rows
        ]

    def snapshot(self, product=None, key=None):
        with self.transaction(write=False) as db:
            items = self._rows(db, product, key)
            for item in items:
                item["actions"] = list(TRANSITIONS[item["state"]])
                item["events"] = [
                    dict(row)
                    for row in db.execute(
                        "SELECT * FROM events WHERE ticket=? ORDER BY seq DESC", (item["id"],)
                    )
                ]
            return items

    def start_next(self, actor, product=None):
        with self.transaction() as db:
            for item in self._rows(db, product):
                if item["state"] == "queued":
                    return self._append(
                        db, item["id"], "start", "active", actor, field(actor, "Actor", 60)
                    )
            raise Conflict("No queued tickets.")

    def update(self, product, key, action, actor, note="", version=None, *, run=None):
        key = field(key, "ID", 24)
        action = field(action, "Action", 20)
        with self.transaction() as db:
            rows = self._rows(db, product, key)
            if not rows:
                raise ValueError("Unknown ticket for this product.")
            item = rows[0]
            if version is not None and (type(version) is not int or item["version"] != version):
                raise Conflict("Ticket changed. Refresh and retry.")
            state, owner = item["state"], item["owner"]
            if run is not None:
                if action != "check" or run["product"] != product or run["ticket"] != key:
                    raise ValueError("Run does not match ticket.")
                return self._append(
                    db, key, action, state, actor, owner, run=run["id"], sha=run["sha"]
                )
            if action != "note":
                if action not in TRANSITIONS[state]:
                    available = ", ".join([*TRANSITIONS[state], "note"])
                    raise Conflict(f"Action unavailable in state {state}. Available actions: {available}")
                state = TRANSITIONS[state][action]
                if action == "start":
                    owner = field(actor, "Actor", 60)
                if state == "queued":
                    owner = None
            if action != "start" or note != "":
                note = field(note, "Note", 2000)
            return self._append(db, key, action, state, actor, owner, note)


def _merge_flag(parser, top_val, sub_val, name):
    if top_val is not None and sub_val is not None and top_val != sub_val:
        parser.error(f"Conflicting {name} values: {top_val!r} vs {sub_val!r}")
    return sub_val if sub_val is not None else top_val


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product", choices=sorted(PRODUCTS))
    parser.add_argument("--actor")
    parser.add_argument("--db", type=Path, default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(cmd):
        cmd.add_argument("--product", dest="sub_product", choices=sorted(PRODUCTS), default=argparse.SUPPRESS)
        cmd.add_argument("--actor", dest="sub_actor", default=argparse.SUPPRESS)
        cmd.add_argument("--db", dest="sub_db", type=Path, default=argparse.SUPPRESS)
        return cmd

    add_common(sub.add_parser("list"))
    add_common(sub.add_parser("next", help="Claim the first queued ticket"))
    show = add_common(sub.add_parser("show"))
    show.add_argument("id")
    create = add_common(sub.add_parser("create"))
    create.add_argument("file", type=Path, help="A single JSON ticket object")
    create.add_argument("--sync-catalog", action="store_true")
    change = add_common(sub.add_parser("update"))
    change.add_argument("id")
    change.add_argument("action", choices=sorted({"note"}.union(*TRANSITIONS.values())))
    change.add_argument("note", nargs="?", default="")
    change.add_argument("--version", type=int)
    args = parser.parse_args()
    product = _merge_flag(parser, args.product, getattr(args, "sub_product", None), "--product")
    actor = _merge_flag(parser, args.actor, getattr(args, "sub_actor", None), "--actor") or "cli"
    db_path = _merge_flag(parser, args.db, getattr(args, "sub_db", None), "--db") or DATABASE
    try:
        queue = Queue(db_path)
        if args.command == "list":
            for t in queue.snapshot(product):
                print(
                    f"{t['id']}  P{t['priority']}  {t['product']}  {t['state']}  {t['owner'] or '-'}  {t['title']}"
                )
            return
        if args.command == "next":
            print(queue.start_next(actor, product))
        elif args.command == "create":
            if not product:
                parser.error("--product is required to create a ticket")
            print(queue.create(product, json.loads(args.file.read_text()), actor, sync_catalog=args.sync_catalog))
        else:
            rows = queue.snapshot(product, args.id)
            if not rows:
                parser.error("Unknown ticket")
            item = rows[0]
            if args.command == "show":
                print(json.dumps(item, indent=2, ensure_ascii=False))
            else:
                print(
                    queue.update(
                        item["product"],
                        args.id,
                        args.action,
                        actor,
                        args.note,
                        item["version"] if args.version is None else args.version,
                    )
                )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
