"""Idempotent post-release battle ingestion and cross-release attribution (Phase 4.1).

Stores compact per-battle metrics in runs/factory/telemetry.sqlite3 without
retaining raw replay frames, stdout/stderr, or opponent nicknames. Exports
anonymized cross-release summaries to products/<product>/history/attribution.json.
Run `python3 -m factory.observe --help`.
"""

import argparse
from contextlib import closing, contextmanager, nullcontext
import csv
from datetime import datetime, timezone
import importlib
import json
import math
import os
from pathlib import Path
import sqlite3
import tempfile
import time

from factory import replay, tickets
from factory.runner import digest, path_lock

_PROTECTED_RELEASE_FIELDS = (
    "ticket_id",
    "source_sha256",
    "rules",
    "league",
    "league_rank",
    "league_total",
    "rank",
    "total",
    "score",
    "boss_score",
    "in_progress",
    "percentage",
    "interval_start_utc",
    "interval_end_utc",
)
_IMMUTABLE_RELEASE_FIELDS = ("source_sha256", "rules", "league")

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "runs" / "factory" / "telemetry.sqlite3"


def _load_product(name):
    if name not in tickets.PRODUCTS:
        raise ValueError(f"Unknown product: {name}")
    return importlib.import_module(f"products.{name}.adapter")


def _atomic_write_json(path, payload):
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, allow_nan=False) + "\n"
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


def _rules_tag(puzzle):
    return puzzle["league"] + ":" + digest(puzzle["statement"].encode("utf-8"))


def _check_rules_league_match(rules, league):
    if rules and league:
        prefix = rules.split(":", 1)[0]
        if prefix != league:
            raise ValueError(f"Rules fingerprint {rules!r} does not match league {league!r}")


def _resolve_context(rules=None, env_fingerprint=None):
    if rules is not None and not isinstance(rules, str):
        raise ValueError("rules must be a string")
    if env_fingerprint is not None and not isinstance(env_fingerprint, str):
        raise ValueError("env_fingerprint must be a string")
    r = rules.strip() if rules and rules.strip() else None
    e = env_fingerprint.strip() if env_fingerprint and env_fingerprint.strip() else None
    if r is not None and e is not None and r != e:
        raise ValueError(f"Conflicting rules and env_fingerprint values: {r!r} != {e!r}")
    return r if r is not None else e


def _context_key(rules):
    return "" if rules is None else rules.strip()


def _parse_utc(value, label="timestamp"):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Invalid {label}: expected ISO-8601 UTC timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid {label}: {value!r}") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"Invalid {label}: timezone offset or 'Z' required")
    return dt.astimezone(timezone.utc)


def _validate_interval(start_utc, end_utc):
    start_dt = _parse_utc(start_utc, "interval_start_utc") if start_utc is not None else None
    end_dt = _parse_utc(end_utc, "interval_end_utc") if end_utc is not None else None
    if start_dt is not None and end_dt is not None and start_dt >= end_dt:
        raise ValueError(
            f"interval_start_utc ({start_utc}) must be before interval_end_utc ({end_utc})"
        )
    return start_dt, end_dt


def _connector_request_fn(connector, product_id):
    def _req(path):
        if path == f"/puzzles/{product_id}":
            return connector.get_env(product_id)["raw"]
        if path == f"/puzzles/{product_id}/progress":
            return connector.get_progress(product_id)["raw"]
        if path.startswith(f"/puzzles/{product_id}/battles"):
            limit = 100
            cursor = None
            if "limit=" in path:
                limit = int(path.split("limit=", 1)[1].split("&", 1)[0])
            if "before=" in path:
                cursor = int(path.split("before=", 1)[1].split("&", 1)[0])
            return connector.list_outcomes(product_id, cursor=cursor, limit=limit)
        if path.startswith("/games/"):
            gid = int(path.split("/", 2)[2].split("?", 1)[0])
            return connector.fetch_outcome(gid)
        raise ValueError(f"Unsupported connector observe path: {path}")

    return _req


def _parse_rate_limit(payload, fallback=None):
    limits = payload.get("limits") if isinstance(payload, dict) else None
    rem = replay._requests_remaining(limits)
    return fallback if rem is None else rem


class TelemetryStore:
    def __init__(self, path=DATABASE):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        releases_ddl = """CREATE TABLE {name}(
            product TEXT NOT NULL,
            submission_id INTEGER NOT NULL,
            rules TEXT NOT NULL DEFAULT '',
            ticket_id TEXT,
            source_sha256 TEXT,
            league TEXT,
            league_rank INTEGER,
            league_total INTEGER,
            rank INTEGER,
            total INTEGER,
            score REAL,
            boss_score REAL,
            in_progress INTEGER,
            percentage INTEGER,
            interval_start_utc TEXT,
            interval_end_utc TEXT,
            recorded_at REAL NOT NULL,
            PRIMARY KEY(product, submission_id, rules))"""
        with self.transaction() as db:
            rel_info = db.execute("PRAGMA table_info(releases)").fetchall()
            if not rel_info:
                db.execute(releases_ddl.format(name="releases"))
            else:
                pk_cols = [
                    r["name"]
                    for r in sorted((r for r in rel_info if r["pk"] > 0), key=lambda r: r["pk"])
                ]
                rel_cols = {r["name"] for r in rel_info}
                if pk_cols != ["product", "submission_id", "rules"]:
                    start_expr = "interval_start_utc" if "interval_start_utc" in rel_cols else "NULL"
                    end_expr = "interval_end_utc" if "interval_end_utc" in rel_cols else "NULL"
                    db.execute("DROP TABLE IF EXISTS releases_v2")
                    db.execute(releases_ddl.format(name="releases_v2"))
                    db.execute(
                        f"""INSERT INTO releases_v2(
                        product, submission_id, rules, ticket_id, source_sha256, league,
                        league_rank, league_total, rank, total, score, boss_score,
                        in_progress, percentage, interval_start_utc, interval_end_utc, recorded_at)
                        SELECT product, submission_id, COALESCE(NULLIF(TRIM(rules), ''), ''),
                               ticket_id, source_sha256, league, league_rank, league_total,
                               rank, total, score, boss_score, in_progress, percentage,
                               {start_expr}, {end_expr}, recorded_at
                        FROM releases"""
                    )
                    db.execute("DROP TABLE releases")
                    db.execute("ALTER TABLE releases_v2 RENAME TO releases")
                else:
                    if "interval_start_utc" not in rel_cols:
                        db.execute("ALTER TABLE releases ADD COLUMN interval_start_utc TEXT")
                    if "interval_end_utc" not in rel_cols:
                        db.execute("ALTER TABLE releases ADD COLUMN interval_end_utc TEXT")

            bat_info = db.execute("PRAGMA table_info(battles)").fetchall()
            if not bat_info:
                db.execute(
                    """CREATE TABLE battles(
                    product TEXT NOT NULL,
                    submission_id INTEGER NOT NULL,
                    game_id INTEGER NOT NULL,
                    rules TEXT NOT NULL DEFAULT '',
                    league TEXT,
                    result TEXT NOT NULL,
                    seat INTEGER NOT NULL,
                    own_score REAL NOT NULL,
                    enemy_score REAL NOT NULL,
                    turns INTEGER NOT NULL,
                    opponent_id INTEGER,
                    ended_utc TEXT,
                    metrics TEXT NOT NULL,
                    source TEXT NOT NULL,
                    ingested_at REAL NOT NULL,
                    PRIMARY KEY(product, submission_id, game_id))"""
                )
            else:
                db.execute("UPDATE battles SET rules='' WHERE rules IS NULL")
            db.execute(
                "CREATE INDEX IF NOT EXISTS battles_prod_sub ON battles(product, submission_id)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS battles_prod_sub_rules ON battles(product, submission_id, rules)"
            )

    @contextmanager
    def transaction(self, write=True):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def _check_source_sha_consistent_tx(self, db, product, sid, source_sha256):
        if not source_sha256:
            return
        rows = db.execute(
            """SELECT DISTINCT source_sha256 FROM releases
               WHERE product=? AND submission_id=? AND source_sha256 IS NOT NULL""",
            (product, sid),
        ).fetchall()
        for row in rows:
            if row["source_sha256"] != source_sha256:
                raise ValueError(
                    f"Conflicting source_sha256 for {product} submission {sid}: "
                    f"existing {row['source_sha256']!r} != {source_sha256!r}"
                )

    def _check_battle_rules_conflict_tx(self, db, product, sid, gid, rules_key):
        row = db.execute(
            "SELECT rules FROM battles WHERE product=? AND submission_id=? AND game_id=?",
            (product, sid, gid),
        ).fetchone()
        if row is None:
            return
        existing_rules = (row["rules"] or "").strip()
        if existing_rules != rules_key and (existing_rules or rules_key):
            raise ValueError(
                f"Conflicting rules for {product} submission {sid} game {gid}: "
                f"existing {existing_rules!r} != {rules_key!r}"
            )

    def _upsert_release_tx(
        self,
        db,
        product,
        submission_id,
        *,
        ticket_id=None,
        source_sha256=None,
        rules=None,
        env_fingerprint=None,
        league=None,
        league_rank=None,
        league_total=None,
        rank=None,
        total=None,
        score=None,
        boss_score=None,
        in_progress=None,
        percentage=None,
        interval_start_utc=None,
        interval_end_utc=None,
        recorded_at=None,
    ):
        sid = int(submission_id)
        ts = time.time() if recorded_at is None else recorded_at
        in_prog = None if in_progress is None else int(bool(in_progress))
        ctx = _resolve_context(rules=rules, env_fingerprint=env_fingerprint)
        rules_key = _context_key(ctx)
        _validate_interval(interval_start_utc, interval_end_utc)
        self._check_source_sha_consistent_tx(db, product, sid, source_sha256)
        existing = db.execute(
            "SELECT * FROM releases WHERE product=? AND submission_id=? AND rules=?",
            (product, sid, rules_key),
        ).fetchone()
        if existing is not None:
            for col, val in (("league", league), ("source_sha256", source_sha256)):
                if existing[col] and val and existing[col] != val:
                    raise ValueError(
                        f"Conflicting {col} for {product} submission {sid}: "
                        f"existing {existing[col]!r} != {val!r}"
                    )
            _check_rules_league_match(ctx or (existing["rules"] or None), league or existing["league"])
            merged_start = existing["interval_start_utc"] or interval_start_utc
            merged_end = interval_end_utc or existing["interval_end_utc"]
            _validate_interval(merged_start, merged_end)
            if existing["in_progress"] == 0 and in_prog == 1:
                in_prog = 0
                league_rank = existing["league_rank"]
                league_total = existing["league_total"]
                rank = existing["rank"]
                total = existing["total"]
                score = existing["score"]
                boss_score = existing["boss_score"]
                percentage = existing["percentage"]
        else:
            _check_rules_league_match(ctx, league)
        db.execute(
            """INSERT INTO releases(
            product, submission_id, rules, ticket_id, source_sha256, league,
            league_rank, league_total, rank, total, score, boss_score,
            in_progress, percentage, interval_start_utc, interval_end_utc, recorded_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(product, submission_id, rules) DO UPDATE SET
                ticket_id=COALESCE(releases.ticket_id, excluded.ticket_id),
                source_sha256=COALESCE(releases.source_sha256, excluded.source_sha256),
                league=COALESCE(releases.league, excluded.league),
                league_rank=CASE
                    WHEN releases.in_progress = 0 AND excluded.in_progress = 1 THEN releases.league_rank
                    ELSE COALESCE(excluded.league_rank, releases.league_rank)
                END,
                league_total=CASE
                    WHEN releases.in_progress = 0 AND excluded.in_progress = 1 THEN releases.league_total
                    ELSE COALESCE(excluded.league_total, releases.league_total)
                END,
                rank=CASE
                    WHEN releases.in_progress = 0 AND excluded.in_progress = 1 THEN releases.rank
                    ELSE COALESCE(excluded.rank, releases.rank)
                END,
                total=CASE
                    WHEN releases.in_progress = 0 AND excluded.in_progress = 1 THEN releases.total
                    ELSE COALESCE(excluded.total, releases.total)
                END,
                score=CASE
                    WHEN releases.in_progress = 0 AND excluded.in_progress = 1 THEN releases.score
                    ELSE COALESCE(excluded.score, releases.score)
                END,
                boss_score=CASE
                    WHEN releases.in_progress = 0 AND excluded.in_progress = 1 THEN releases.boss_score
                    ELSE COALESCE(excluded.boss_score, releases.boss_score)
                END,
                in_progress=CASE
                    WHEN releases.in_progress = 0 THEN 0
                    ELSE COALESCE(excluded.in_progress, releases.in_progress)
                END,
                percentage=CASE
                    WHEN releases.in_progress = 0 THEN releases.percentage
                    ELSE COALESCE(excluded.percentage, releases.percentage)
                END,
                interval_start_utc=COALESCE(releases.interval_start_utc, excluded.interval_start_utc),
                interval_end_utc=COALESCE(excluded.interval_end_utc, releases.interval_end_utc),
                recorded_at=excluded.recorded_at""",
            (
                product,
                sid,
                rules_key,
                ticket_id,
                source_sha256,
                league,
                league_rank,
                league_total,
                rank,
                total,
                score,
                boss_score,
                in_prog,
                percentage,
                interval_start_utc,
                interval_end_utc,
                ts,
            ),
        )

    def upsert_release(
        self,
        product,
        submission_id,
        *,
        ticket_id=None,
        source_sha256=None,
        rules=None,
        env_fingerprint=None,
        league=None,
        league_rank=None,
        league_total=None,
        rank=None,
        total=None,
        score=None,
        boss_score=None,
        in_progress=None,
        percentage=None,
        interval_start_utc=None,
        interval_end_utc=None,
        recorded_at=None,
    ):
        with self.transaction() as db:
            self._upsert_release_tx(
                db,
                product,
                submission_id,
                ticket_id=ticket_id,
                source_sha256=source_sha256,
                rules=rules,
                env_fingerprint=env_fingerprint,
                league=league,
                league_rank=league_rank,
                league_total=league_total,
                rank=rank,
                total=total,
                score=score,
                boss_score=boss_score,
                in_progress=in_progress,
                percentage=percentage,
                interval_start_utc=interval_start_utc,
                interval_end_utc=interval_end_utc,
                recorded_at=recorded_at,
            )

    def existing_game_ids(self, product, submission_id, *, rules=None, env_fingerprint=None):
        ctx = _resolve_context(rules=rules, env_fingerprint=env_fingerprint)
        with self.transaction(write=False) as db:
            if ctx is None:
                rows = db.execute(
                    "SELECT game_id FROM battles WHERE product=? AND submission_id=?",
                    (product, int(submission_id)),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT game_id FROM battles WHERE product=? AND submission_id=? AND rules=?",
                    (product, int(submission_id), _context_key(ctx)),
                ).fetchall()
            return {int(r["game_id"]) for r in rows}

    def ingest_logs(
        self,
        product_mod,
        product,
        submission_id,
        logs,
        *,
        rules=None,
        env_fingerprint=None,
        league=None,
        source="live",
        ended_map=None,
        now=None,
    ):
        """Idempotently extract and store compact battle metrics from replay logs."""
        sid = int(submission_id)
        ts = time.time() if now is None else now
        ended = ended_map or {}
        inserted = skipped = 0
        ctx = _resolve_context(rules=rules, env_fingerprint=env_fingerprint)
        rules_key = _context_key(ctx)
        _check_rules_league_match(ctx, league)
        with self.transaction() as db:
            for raw in logs:
                log = raw["log"] if isinstance(raw, dict) and "log" in raw and isinstance(raw["log"], dict) else raw
                gid = int(log["game_id"])
                self._check_battle_rules_conflict_tx(db, product, sid, gid, rules_key)
                agents = log.get("agents")
                if not isinstance(agents, list) or len(agents) < 2:
                    raise ValueError(f"Game {gid}: expected at least 2 agents")
                num_players = len(agents)
                indices = []
                for a in agents:
                    if not isinstance(a, dict) or type(a.get("index")) is not int:
                        raise ValueError(f"Game {gid}: invalid agent index")
                    indices.append(a["index"])
                if len(set(indices)) != num_players or set(indices) != set(range(num_players)):
                    raise ValueError(f"Game {gid}: agent indices must be unique 0..{num_players - 1}")
                mine = [a for a in agents if a.get("me") is True]
                others = [a for a in agents if a.get("me") is not True]
                if len(mine) != 1 or len(others) != num_players - 1:
                    raise ValueError(f"Game {gid}: expected exactly one own agent")
                seat = mine[0]["index"]
                if num_players == 2:
                    opp_raw = others[0].get("agent_id")
                    opp_id = opp_raw if type(opp_raw) is int else None
                else:
                    opp_id = None
                scores = log.get("scores")
                if (
                    not isinstance(scores, list)
                    or len(scores) != num_players
                    or any(type(s) not in (int, float) or not math.isfinite(s) for s in scores)
                ):
                    raise ValueError(f"Game {gid}: invalid scores for {num_players} players")
                own_score = float(scores[seat])
                enemy_score = max(float(scores[i]) for i in range(num_players) if i != seat)
                result = "win" if own_score > enemy_score else ("loss" if own_score < enemy_score else "draw")
                frames = log["frames"]
                if isinstance(frames, list) and any(
                    isinstance(f, dict) and type(f.get("agent")) is int for f in frames
                ):
                    turns = sum(
                        1 for f in frames if isinstance(f, dict) and type(f.get("agent")) is int and f["agent"] == seat
                    )
                else:
                    turns = (len(frames) - 1) // 2
                metrics = product_mod.analyze_battle(log, seat)
                ended_utc = log.get("ended_at") or ended.get(gid)
                cur = db.execute(
                    """INSERT OR IGNORE INTO battles(
                    product, submission_id, game_id, rules, league, result, seat,
                    own_score, enemy_score, turns, opponent_id, ended_utc,
                    metrics, source, ingested_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        product,
                        sid,
                        gid,
                        rules_key,
                        league,
                        result,
                        seat,
                        own_score,
                        enemy_score,
                        turns,
                        opp_id,
                        ended_utc,
                        json.dumps(metrics, sort_keys=True),
                        source,
                        ts,
                    ),
                )
                if cur.rowcount:
                    inserted += 1
                else:
                    skipped += 1
        return {"inserted": inserted, "skipped": skipped, "total": len(logs)}

    def ingest_csv(
        self,
        product,
        csv_path,
        *,
        product_mod=None,
        rules=None,
        env_fingerprint=None,
        league=None,
        submission_id=None,
        interval_start_utc=None,
        interval_end_utc=None,
        now=None,
    ):
        """Idempotently ingest historical battle rows from a product CSV archive."""
        mod = product_mod or _load_product(product)
        ts = time.time() if now is None else now
        ctx = _resolve_context(rules=rules, env_fingerprint=env_fingerprint)
        rules_key = _context_key(ctx)
        _validate_interval(interval_start_utc, interval_end_utc)
        inserted = skipped = excluded = 0
        seen_subs = {}
        with Path(csv_path).open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
        with self.transaction() as db:
            for row in rows:
                row_league = (row.get("league") or "").strip() or None
                if league is not None and row_league != league:
                    excluded += 1
                    continue
                if not all(
                    (row.get(k) or "").strip()
                    for k in ("seat", "own_score", "enemy_score", "own_turns")
                ):
                    excluded += 1
                    continue
                row_sid_raw = (row.get("submission_id") or "").strip()
                if submission_id is not None and row_sid_raw and int(row_sid_raw) != int(submission_id):
                    raise ValueError(
                        f"CSV row submission_id {row_sid_raw} conflicts with requested submission_id {submission_id}"
                    )
                sid = int(submission_id if submission_id is not None else row_sid_raw)
                _check_rules_league_match(ctx, row_league)
                if not rules_key and sid in seen_subs and seen_subs[sid] and row_league and seen_subs[sid] != row_league:
                    raise ValueError(
                        f"Mixed leagues in CSV for {product} submission {sid}: "
                        f"{seen_subs[sid]!r} != {row_league!r}"
                    )
                gid = int(row["game_id"])
                self._check_battle_rules_conflict_tx(db, product, sid, gid, rules_key)
                result = row["result"].strip()
                seat = int(row["seat"])
                own_score = float(row["own_score"])
                enemy_score = float(row["enemy_score"])
                turns = int(row["own_turns"])
                ended_utc = row.get("ended_utc") or None
                if hasattr(mod, "analyze_csv_row"):
                    metrics = mod.analyze_csv_row(row)
                else:
                    ending = (row.get("ending") or "").strip()
                    metrics = {"ending": ending} if ending else {}
                cur = db.execute(
                    """INSERT OR IGNORE INTO battles(
                    product, submission_id, game_id, rules, league, result, seat,
                    own_score, enemy_score, turns, opponent_id, ended_utc,
                    metrics, source, ingested_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        product,
                        sid,
                        gid,
                        rules_key,
                        row_league,
                        result,
                        seat,
                        own_score,
                        enemy_score,
                        turns,
                        None,
                        ended_utc,
                        json.dumps(metrics, sort_keys=True),
                        "csv",
                        ts,
                    ),
                )
                if cur.rowcount:
                    inserted += 1
                else:
                    skipped += 1
                seen_subs[sid] = row_league
            for sid, row_league in seen_subs.items():
                self._upsert_release_tx(
                    db,
                    product,
                    sid,
                    rules=ctx,
                    league=row_league,
                    interval_start_utc=interval_start_utc,
                    interval_end_utc=interval_end_utc,
                    recorded_at=ts,
                )
        return {
            "inserted": inserted,
            "skipped": skipped,
            "excluded": excluded,
            "total": len(rows),
            "submission_ids": sorted(seen_subs),
        }

    def ingest_live(
        self,
        product_mod,
        product,
        *,
        submission_id=None,
        game_ids=None,
        rules=None,
        env_fingerprint=None,
        interval_start_utc=None,
        interval_end_utc=None,
        request_fn=replay.request,
        connector=None,
        min_requests=4,
        max_games=None,
        before=None,
        max_pages=10,
    ):
        """Fetch and ingest live replay logs while skipping already-stored games and respecting quota."""
        if connector is not None and request_fn is replay.request:
            request_fn = _connector_request_fn(connector, product_mod.ID)
        if type(max_pages) is not int or max_pages < 1:
            raise ValueError("max_pages must be a positive integer")
        if type(min_requests) is not int or min_requests < 1:
            raise ValueError("min_requests must be a positive integer")
        if max_games is not None and (type(max_games) is not int or max_games < 1):
            raise ValueError("max_games must be a positive integer")
        if game_ids is not None and submission_id is None:
            raise ValueError("Explicit game_ids requires explicit submission_id")
        req_rules = _resolve_context(rules=rules, env_fingerprint=env_fingerprint)
        start_dt, end_dt = _validate_interval(interval_start_utc, interval_end_utc)
        ended_map = {}
        partial = False
        stopped_reason = None
        remaining = None
        quota_checked = False
        live_rules = req_rules
        league = None
        next_before = int(before) if before is not None else None

        if submission_id is not None and game_ids is not None:
            sid = int(submission_id)
            clean_gids = list(dict.fromkeys(int(g) for g in game_ids))
            with self.transaction(write=False) as db:
                if req_rules is not None:
                    live_rules = req_rules
                    rk = _context_key(live_rules)
                    rel_row = db.execute(
                        "SELECT league FROM releases WHERE product=? AND submission_id=? AND rules=?",
                        (product, sid, rk),
                    ).fetchone()
                    league = rel_row["league"] if rel_row is not None else None
                    _check_rules_league_match(live_rules, league)
                    for gid in clean_gids:
                        self._check_battle_rules_conflict_tx(db, product, sid, gid, rk)
                else:
                    rel_ctx = [
                        r["rules"]
                        for r in db.execute(
                            "SELECT DISTINCT rules FROM releases WHERE product=? AND submission_id=? AND rules != ''",
                            (product, sid),
                        ).fetchall()
                    ]
                    bat_ctx = [
                        r["rules"]
                        for r in db.execute(
                            "SELECT DISTINCT rules FROM battles WHERE product=? AND submission_id=? AND rules != ''",
                            (product, sid),
                        ).fetchall()
                    ]
                    contexts = sorted(set(rel_ctx) | set(bat_ctx))
                    if len(contexts) > 1:
                        raise ValueError(
                            f"Multiple contexts recorded for {product} submission {sid}: "
                            f"{contexts}; pass explicit --rules"
                        )
                    if len(contexts) == 1:
                        live_rules = contexts[0]
                        rk = _context_key(live_rules)
                        rel_row = db.execute(
                            "SELECT league FROM releases WHERE product=? AND submission_id=? AND rules=?",
                            (product, sid, rk),
                        ).fetchone()
                        league = rel_row["league"] if rel_row is not None else None
                        _check_rules_league_match(live_rules, league)
                        for gid in clean_gids:
                            self._check_battle_rules_conflict_tx(db, product, sid, gid, rk)
                    else:
                        live_rules = None
            if not live_rules:
                try:
                    puzzle = request_fn(f"/puzzles/{product_mod.ID}")
                except RuntimeError as exc:
                    if "HTTP 429" in str(exc):
                        return {
                            "submission_id": sid,
                            "rules": live_rules,
                            "inserted": 0,
                            "skipped": 0,
                            "remaining_ids": clean_gids,
                            "next_before": next_before,
                            "requests_remaining": remaining,
                            "partial": True,
                            "stopped_reason": "rate_limited",
                        }
                    raise
                remaining = _parse_rate_limit(puzzle, None)
                quota_checked = True
                if remaining is None or remaining < min_requests:
                    return {
                        "submission_id": sid,
                        "rules": live_rules,
                        "inserted": 0,
                        "skipped": 0,
                        "remaining_ids": clean_gids,
                        "next_before": next_before,
                        "requests_remaining": remaining,
                        "partial": True,
                        "stopped_reason": "unknown_request_quota" if remaining is None else "low_request_quota",
                    }
                try:
                    progress = request_fn(f"/puzzles/{product_mod.ID}/progress")
                except RuntimeError as exc:
                    if "HTTP 429" in str(exc):
                        return {
                            "submission_id": sid,
                            "rules": live_rules,
                            "inserted": 0,
                            "skipped": 0,
                            "remaining_ids": clean_gids,
                            "next_before": next_before,
                            "requests_remaining": remaining,
                            "partial": True,
                            "stopped_reason": "rate_limited",
                        }
                    raise
                remaining = _parse_rate_limit(progress, None)
                quota_checked = True
                if int(progress["submission_id"]) != sid:
                    raise ValueError(
                        f"Historical submission {sid} requires explicit --rules or prior release rules"
                    )
                live_rules = _rules_tag(puzzle)
                league = progress.get("league") or puzzle.get("league")
                _check_rules_league_match(live_rules, league)
                self.upsert_release(
                    product,
                    sid,
                    rules=live_rules,
                    league=league,
                    league_rank=progress.get("league_rank"),
                    league_total=progress.get("league_total"),
                    rank=progress.get("rank"),
                    total=progress.get("total"),
                    score=progress.get("score"),
                    boss_score=(progress.get("league_boss") or {}).get("score"),
                    in_progress=progress.get("in_progress"),
                    percentage=progress.get("percentage"),
                    interval_start_utc=interval_start_utc,
                    interval_end_utc=interval_end_utc,
                )
            else:
                self.upsert_release(
                    product,
                    sid,
                    rules=live_rules,
                    league=league,
                    interval_start_utc=interval_start_utc,
                    interval_end_utc=interval_end_utc,
                )
            game_ids = clean_gids
        else:
            try:
                puzzle = request_fn(f"/puzzles/{product_mod.ID}")
            except RuntimeError as exc:
                if "HTTP 429" in str(exc):
                    return {
                        "submission_id": submission_id,
                        "rules": live_rules,
                        "inserted": 0,
                        "skipped": 0,
                        "remaining_ids": [],
                        "next_before": next_before,
                        "requests_remaining": remaining,
                        "partial": True,
                        "stopped_reason": "rate_limited",
                    }
                raise
            actual_live_rules = _rules_tag(puzzle)
            if req_rules is not None and req_rules != actual_live_rules:
                raise ValueError(
                    f"Supplied rules {req_rules!r} do not match live puzzle rules {actual_live_rules!r}"
                )
            live_rules = actual_live_rules
            league = puzzle.get("league")
            _check_rules_league_match(live_rules, league)
            remaining = _parse_rate_limit(puzzle, None)
            quota_checked = True
            if remaining is None or remaining < min_requests:
                return {
                    "submission_id": submission_id,
                    "rules": live_rules,
                    "inserted": 0,
                    "skipped": 0,
                    "remaining_ids": [],
                    "next_before": next_before,
                    "requests_remaining": remaining,
                    "partial": True,
                    "stopped_reason": "unknown_request_quota" if remaining is None else "low_request_quota",
                }
            try:
                progress = request_fn(f"/puzzles/{product_mod.ID}/progress")
            except RuntimeError as exc:
                if "HTTP 429" in str(exc):
                    return {
                        "submission_id": submission_id,
                        "rules": live_rules,
                        "inserted": 0,
                        "skipped": 0,
                        "remaining_ids": [],
                        "next_before": next_before,
                        "requests_remaining": remaining,
                        "partial": True,
                        "stopped_reason": "rate_limited",
                    }
                raise
            remaining = _parse_rate_limit(progress, None)
            quota_checked = True
            live_sid = int(progress["submission_id"])
            if submission_id is None or int(submission_id) == live_sid:
                submission_id = live_sid
                prog_league = progress.get("league") or league
                _check_rules_league_match(live_rules, prog_league)
                self.upsert_release(
                    product,
                    live_sid,
                    rules=live_rules,
                    league=prog_league,
                    league_rank=progress.get("league_rank"),
                    league_total=progress.get("league_total"),
                    rank=progress.get("rank"),
                    total=progress.get("total"),
                    score=progress.get("score"),
                    boss_score=(progress.get("league_boss") or {}).get("score"),
                    in_progress=progress.get("in_progress"),
                    percentage=progress.get("percentage"),
                    interval_start_utc=interval_start_utc,
                    interval_end_utc=interval_end_utc,
                )
            elif int(submission_id) != live_sid and game_ids is None:
                raise ValueError(
                    f"Live battles endpoint serves submission {live_sid}, not {submission_id}; pass game_ids"
                )
            sid = int(submission_id)
            if game_ids is None:
                collected = []
                page = f"&before={int(before)}" if before is not None else ""
                cursor = before
                for page_idx in range(max_pages):
                    if remaining is None or remaining < min_requests:
                        already = self.existing_game_ids(product, sid)
                        rem_ids = [g for g in dict.fromkeys(collected) if g not in already]
                        return {
                            "submission_id": sid,
                            "rules": live_rules,
                            "inserted": 0,
                            "skipped": 0,
                            "remaining_ids": rem_ids,
                            "next_before": cursor,
                            "requests_remaining": remaining,
                            "partial": True,
                            "stopped_reason": "unknown_request_quota" if remaining is None else "low_request_quota",
                        }
                    try:
                        res = request_fn(f"/puzzles/{product_mod.ID}/battles?limit=100{page}")
                    except RuntimeError as exc:
                        if "HTTP 429" in str(exc):
                            already = self.existing_game_ids(product, sid)
                            rem_ids = [g for g in dict.fromkeys(collected) if g not in already]
                            return {
                                "submission_id": sid,
                                "rules": live_rules,
                                "inserted": 0,
                                "skipped": 0,
                                "remaining_ids": rem_ids,
                                "next_before": cursor,
                                "requests_remaining": remaining,
                                "partial": True,
                                "stopped_reason": "rate_limited",
                            }
                        raise
                    remaining = _parse_rate_limit(res, None)
                    quota_checked = True
                    if int(res["submission_id"]) != sid:
                        raise ValueError("Submission changed while paging battles")
                    for item in res.get("battles", []):
                        if not item.get("done"):
                            continue
                        if not any(a.get("me") for a in item.get("players", [])):
                            continue
                        if start_dt is not None or end_dt is not None:
                            ended_raw = item.get("ended_at")
                            if not ended_raw:
                                continue
                            try:
                                ended_dt = _parse_utc(ended_raw, "ended_at")
                            except ValueError:
                                continue
                            if start_dt is not None and ended_dt < start_dt:
                                continue
                            if end_dt is not None and ended_dt >= end_dt:
                                continue
                        gid = int(item["game_id"])
                        collected.append(gid)
                        if item.get("ended_at"):
                            ended_map[gid] = item["ended_at"]
                    if "next_before" not in res:
                        cursor = None
                        next_before = None
                        break
                    cursor = int(res["next_before"])
                    page = f"&before={cursor}"
                    if page_idx == max_pages - 1:
                        partial = True
                        stopped_reason = "page_limit_reached"
                        next_before = cursor
                game_ids = list(dict.fromkeys(collected))

        already = self.existing_game_ids(product, sid)
        pending = [int(g) for g in game_ids if int(g) not in already]
        skipped = len(game_ids) - len(pending)
        overflow = []
        if max_games is not None and len(pending) > max_games:
            overflow = pending[max_games:]
            pending = pending[:max_games]
        inserted = 0
        remaining_ids = []
        for idx, gid in enumerate(pending):
            if quota_checked and (remaining is None or remaining < min_requests):
                partial = True
                stopped_reason = "unknown_request_quota" if remaining is None else "low_request_quota"
                remaining_ids = pending[idx:] + overflow
                break
            try:
                payload = request_fn(f"/games/{gid}?format=json")
            except RuntimeError as exc:
                if "HTTP 429" in str(exc):
                    partial = True
                    stopped_reason = "rate_limited"
                    remaining_ids = pending[idx:] + overflow
                    break
                raise
            log_obj = (
                payload["log"]
                if isinstance(payload, dict) and "log" in payload and isinstance(payload["log"], dict)
                else payload
            )
            if int(log_obj["game_id"]) != gid:
                raise ValueError(
                    f"Requested game {gid} but received game {log_obj['game_id']}"
                )
            remaining = _parse_rate_limit(payload, None)
            quota_checked = True
            res = self.ingest_logs(
                product_mod,
                product,
                sid,
                [payload],
                rules=live_rules,
                league=league,
                source="live",
                ended_map=ended_map,
            )
            inserted += res["inserted"]
            skipped += res["skipped"]
        if overflow and not remaining_ids:
            remaining_ids = overflow
        if overflow:
            partial = True
        if (
            stopped_reason != "rate_limited"
            and quota_checked
            and (remaining is None or remaining < min_requests)
            and (remaining_ids or next_before is not None)
        ):
            partial = True
            stopped_reason = "unknown_request_quota" if remaining is None else "low_request_quota"
        elif not stopped_reason and overflow:
            stopped_reason = "max_games_reached"
        return {
            "submission_id": sid,
            "rules": live_rules,
            "inserted": inserted,
            "skipped": skipped,
            "remaining_ids": remaining_ids,
            "next_before": next_before,
            "requests_remaining": remaining,
            "partial": partial,
            "stopped_reason": stopped_reason,
        }

    def attribution_report(self, product, *, rules=None, env_fingerprint=None, league=None, submission_id=None, brief=False):
        """Aggregate per-release, per-context metrics and rules-matched deltas without raw logs or nicknames."""
        filter_rules = _resolve_context(rules=rules, env_fingerprint=env_fingerprint)
        filter_key = _context_key(filter_rules) if filter_rules is not None else None
        with self.transaction(write=False) as db:
            if filter_key is None:
                rel_rows = {
                    (int(r["submission_id"]), (r["rules"] or "").strip()): dict(r)
                    for r in db.execute(
                        "SELECT * FROM releases WHERE product=? ORDER BY submission_id ASC, rules ASC",
                        (product,),
                    )
                }
                battle_rows = [
                    dict(r)
                    for r in db.execute(
                        "SELECT * FROM battles WHERE product=? ORDER BY submission_id ASC, rules ASC, game_id ASC",
                        (product,),
                    )
                ]
            else:
                rel_rows = {
                    (int(r["submission_id"]), (r["rules"] or "").strip()): dict(r)
                    for r in db.execute(
                        "SELECT * FROM releases WHERE product=? AND rules=? ORDER BY submission_id ASC, rules ASC",
                        (product, filter_key),
                    )
                }
                battle_rows = [
                    dict(r)
                    for r in db.execute(
                        "SELECT * FROM battles WHERE product=? AND rules=? ORDER BY submission_id ASC, rules ASC, game_id ASC",
                        (product, filter_key),
                    )
                ]
        grouped = {}
        for row in battle_rows:
            key = (int(row["submission_id"]), (row["rules"] or "").strip())
            grouped.setdefault(key, []).append(row)

        def _slice_sort_key(key):
            sid, rules_key = key
            rel = rel_rows.get(key, {})
            games = grouped.get(key, [])
            min_ended = min((g["ended_utc"] for g in games if g.get("ended_utc")), default="")
            order_ts = rel.get("interval_start_utc") or min_ended or ""
            return (sid, 0 if order_ts else 1, order_ts, rules_key)

        all_keys = sorted(set(rel_rows) | set(grouped), key=_slice_sort_key)
        entries = []
        last_by_rules = {}
        for key in all_keys:
            sid, rules_key = key
            rel = rel_rows.get(key, {})
            games = grouped.get(key, [])
            distinct_leagues = {lg for lg in [rel.get("league"), *(g["league"] for g in games)] if lg}
            if len(distinct_leagues) > 1:
                raise ValueError(
                    f"Mixed leagues for {product} submission {sid}: {sorted(distinct_leagues)}"
                )
            rules_val = rules_key or None
            league_val = next(iter(distinct_leagues), None)
            _check_rules_league_match(rules_val, league_val)
            if league is not None and league_val != league:
                continue
            n = len(games)
            wins = sum(1 for g in games if g["result"] == "win")
            losses = sum(1 for g in games if g["result"] == "loss")
            draws = sum(1 for g in games if g["result"] == "draw")
            win_rate = round(wins / n, 4) if n else None
            avg_turns = round(sum(g["turns"] for g in games) / n, 2) if n else None
            by_seat = {}
            seat_ids = sorted({0, 1} | {int(g["seat"]) for g in games})
            for seat in seat_ids:
                sg = [g for g in games if g["seat"] == seat]
                sn = len(sg)
                sw = sum(1 for g in sg if g["result"] == "win")
                sl = sum(1 for g in sg if g["result"] == "loss")
                sd = sum(1 for g in sg if g["result"] == "draw")
                by_seat[str(seat)] = {
                    "battles": sn,
                    "wins": sw,
                    "losses": sl,
                    "draws": sd,
                    "win_rate": round(sw / sn, 4) if sn else None,
                }
            numeric_buckets = {}
            endings = {}
            for g in games:
                m = json.loads(g["metrics"])
                for mkey, val in m.items():
                    if isinstance(val, bool):
                        numeric_buckets.setdefault(mkey, []).append(1.0 if val else 0.0)
                    elif type(val) in (int, float):
                        numeric_buckets.setdefault(mkey, []).append(float(val))
                    elif mkey == "ending" and isinstance(val, str):
                        endings[val] = endings.get(val, 0) + 1
            metrics_avg = {
                mkey: round(sum(vals) / len(vals), 4)
                for mkey, vals in sorted(numeric_buckets.items())
            }
            metric_samples = {mkey: len(vals) for mkey, vals in sorted(numeric_buckets.items())}
            entry = {
                "submission_id": sid,
                "ticket_id": rel.get("ticket_id"),
                "source_sha256": rel.get("source_sha256"),
                "rules": rules_val,
                "league": league_val,
                "league_rank": rel.get("league_rank"),
                "league_total": rel.get("league_total"),
                "rank": rel.get("rank"),
                "total": rel.get("total"),
                "score": rel.get("score"),
                "boss_score": rel.get("boss_score"),
                "in_progress": bool(rel["in_progress"]) if rel.get("in_progress") is not None else None,
                "percentage": rel.get("percentage"),
            }
            if rel.get("interval_start_utc") is not None:
                entry["interval_start_utc"] = rel["interval_start_utc"]
            if rel.get("interval_end_utc") is not None:
                entry["interval_end_utc"] = rel["interval_end_utc"]
            entry.update(
                {
                    "battles": n,
                    "wins": wins,
                    "losses": losses,
                    "draws": draws,
                    "win_rate": win_rate,
                    "avg_turns": avg_turns,
                    "by_seat": by_seat,
                    "metrics": metrics_avg,
                    "metric_samples": metric_samples,
                    "endings": dict(sorted(endings.items())),
                    "delta_vs_previous": None,
                }
            )
            prev = last_by_rules.get(rules_val) if rules_val else None
            if prev is not None:
                delta = {"previous_submission_id": prev["submission_id"]}
                if entry["score"] is not None and prev["score"] is not None:
                    delta["score"] = round(entry["score"] - prev["score"], 4)
                if entry["league_rank"] is not None and prev["league_rank"] is not None:
                    delta["league_rank"] = entry["league_rank"] - prev["league_rank"]
                if win_rate is not None and prev["win_rate"] is not None:
                    delta["win_rate"] = round(win_rate - prev["win_rate"], 4)
                if avg_turns is not None and prev["avg_turns"] is not None:
                    delta["avg_turns"] = round(avg_turns - prev["avg_turns"], 2)
                metric_deltas = {}
                for mkey in sorted(set(metrics_avg) & set(prev["metrics"])):
                    metric_deltas[mkey] = round(metrics_avg[mkey] - prev["metrics"][mkey], 4)
                if metric_deltas:
                    delta["metrics"] = metric_deltas
                entry["delta_vs_previous"] = delta
            if rules_val:
                last_by_rules[rules_val] = entry
            if submission_id is not None and sid != submission_id:
                continue
            if brief:
                entry = {k: entry[k] for k in ("submission_id", "ticket_id", "rules", "league", "league_rank",
                                              "league_total", "rank", "total", "score", "boss_score", "in_progress",
                                              "percentage", "battles", "wins", "draws", "losses", "win_rate")}
            entries.append(entry)
        return {"product": product, "releases": entries}

    def export_attribution(
        self,
        product,
        *,
        out_path=None,
        repo_root=ROOT,
        allow_shrink=False,
        rules=None,
        env_fingerprint=None,
        league=None,
        submission_id=None,
    ):
        root = Path(repo_root).resolve()
        dest = (
            Path(out_path)
            if out_path is not None
            else root / "products" / product / "history" / "attribution.json"
        )
        if rules is None and env_fingerprint is None and league is None and submission_id is None:
            report = self.attribution_report(product)
        else:
            report = self.attribution_report(
                product, rules=rules, env_fingerprint=env_fingerprint, league=league, submission_id=submission_id
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        with path_lock(dest):
            if dest.is_file() and not allow_shrink:
                existing = json.loads(dest.read_text(encoding="utf-8"))
                old_rels = existing.get("releases") if isinstance(existing, dict) else None
                new_rels = report["releases"]
                if isinstance(old_rels, list) and old_rels:
                    if not new_rels:
                        raise ValueError(
                            "Refusing to overwrite non-empty attribution snapshot with empty report"
                        )
                    old_map = {
                        (int(r["submission_id"]), (r.get("rules") or "").strip()): r
                        for r in old_rels
                    }
                    new_map = {
                        (int(r["submission_id"]), (r.get("rules") or "").strip()): r
                        for r in new_rels
                    }
                    if len(new_rels) < len(old_rels):
                        raise ValueError(
                            f"Refusing to shrink attribution snapshot from {len(old_rels)} to {len(new_rels)} releases"
                        )
                    old_sids = {sid for sid, _ in old_map}
                    new_sids = {sid for sid, _ in new_map}
                    if max(new_sids) < max(old_sids):
                        raise ValueError(
                            f"Refusing to overwrite attribution snapshot with older submission {max(new_sids)} < {max(old_sids)}"
                        )
                    matched = {}
                    missing_keys = []
                    for old_key, old_r in old_map.items():
                        sid, old_rules = old_key
                        if old_key in new_map:
                            matched[old_key] = new_map[old_key]
                        elif old_rules == "":
                            upgraded = [
                                r for (nsid, nrules), r in new_map.items() if nsid == sid and nrules
                            ]
                            if len(upgraded) == 1:
                                matched[old_key] = upgraded[0]
                            else:
                                missing_keys.append(old_key)
                        else:
                            missing_keys.append(old_key)
                    if missing_keys:
                        raise ValueError(
                            f"Refusing to drop existing release(s) {sorted(missing_keys)} from attribution snapshot"
                        )
                    for old_key, old_r in old_map.items():
                        sid, _ = old_key
                        new_r = matched[old_key]
                        if new_r.get("battles", 0) < old_r.get("battles", 0):
                            raise ValueError(
                                f"Refusing to shrink battle count for submission {sid} "
                                f"from {old_r.get('battles', 0)} to {new_r.get('battles', 0)}"
                            )
                        for field in _PROTECTED_RELEASE_FIELDS:
                            if old_r.get(field) is not None and new_r.get(field) is None:
                                raise ValueError(
                                    f"Refusing to clear {field} for submission {sid} in attribution snapshot"
                                )
                        for field in _IMMUTABLE_RELEASE_FIELDS:
                            if old_r.get(field) is not None and new_r.get(field) != old_r.get(field):
                                raise ValueError(
                                    f"Refusing to overwrite {field} for submission {sid} in attribution snapshot"
                                )
                        if old_r.get("in_progress") is False and new_r.get("in_progress") is not False:
                            raise ValueError(
                                f"Refusing to regress settled status for submission {sid} in attribution snapshot"
                            )
                        if (
                            old_r.get("percentage") is not None
                            and new_r.get("percentage") is not None
                            and new_r["percentage"] < old_r["percentage"]
                            and new_r.get("battles", 0) <= old_r.get("battles", 0)
                        ):
                            raise ValueError(
                                f"Refusing to regress percentage for submission {sid} in attribution snapshot"
                            )
                        new_samples = new_r.get("metric_samples") or {}
                        for k, cnt in (old_r.get("metric_samples") or {}).items():
                            if new_samples.get(k, 0) < cnt:
                                raise ValueError(
                                    f"Refusing to shrink metric samples for {k} on submission {sid}"
                                )
                        old_endings = old_r.get("endings") or {}
                        new_endings = new_r.get("endings") or {}
                        if sum(old_endings.values()) > sum(new_endings.values()):
                            raise ValueError(
                                f"Refusing to shrink ending sample count for submission {sid} in attribution snapshot"
                            )
                        for ending_key, cnt in old_endings.items():
                            if new_endings.get(ending_key, 0) < cnt:
                                raise ValueError(
                                    f"Refusing to shrink ending count for {ending_key!r} on submission {sid} in attribution snapshot"
                                )
            _atomic_write_json(dest, report)
        return {"path": str(dest), "releases": len(report["releases"])}

    def sync_submission(
        self,
        product_mod,
        product,
        submission_id,
        *,
        archive_dir=None,
        ticket_id=None,
        source_sha256=None,
        league_rules=None,
        jobs_db=tickets.DATABASE,
        connector=None,
        scheduler=None,
        export=False,
        out_path=None,
        allow_shrink=False,
        sleep_fn=time.sleep,
    ):
        """Archive a submission's battles and ingest context-keyed slices split by league_history."""
        if connector is None:
            from factory import connector as connector_mod

            connector = connector_mod.make_connector("codingame")
        explicit_rules = {}
        for k, v in (league_rules or {}).items():
            if not isinstance(v, str) or ":" not in v:
                raise ValueError(f"Invalid league_rules entry for {k!r}: {v!r}")
            lg, h = v.split(":", 1)
            if lg != k or not h.strip():
                raise ValueError(f"Mismatched league_rules entry: {k!r} -> {v!r}")
            explicit_rules[k] = v
        def _lock():
            return path_lock(scheduler.lock_path) if scheduler is not None else nullcontext()
        sid = int(submission_id)
        dest_dir = Path(archive_dir) if archive_dir is not None else (product_mod.RUNS / f"submission-{sid}")
        dest_dir.mkdir(parents=True, exist_ok=True)
        parse_ts = lambda ts: datetime.fromisoformat(ts.replace("Z", "+00:00"))

        def _call(fn):
            with _lock():
                res = fn()
            if isinstance(res, dict):
                q = (res.get("limits") or {}).get("requests")
                if isinstance(q, dict) and q.get("remaining", 99) < 16:
                    sleep_fn(max(1, int(q.get("resets_in_seconds", 5)) + 2))
            return res

        releases = _call(lambda: connector.list_releases(product_mod.ID))
        sub = next((r for r in releases if r.get("submission_id") == sid), None)
        if sub is None:
            raise ValueError(f"Submission {sid} not found for {product_mod.ID}")
        rb = _call(lambda: connector.readback_artifact(product_mod.ID, sid))
        if source_sha256 is not None and rb.get("sha256") != source_sha256:
            raise ValueError(
                f"Readback SHA mismatch for submission {sid}: {rb.get('sha256')} != {source_sha256}"
            )
        prog = _call(lambda: connector.get_progress(product_mod.ID))
        env = _call(lambda: connector.get_env(product_mod.ID))
        statement_hash = env["env_fingerprint"].split(":", 1)[1] if ":" in env.get("env_fingerprint", "") else ""

        (dest_dir / "submission.json").write_text(json.dumps(sub, indent=2) + "\n", encoding="utf-8")
        (dest_dir / "progress.json").write_text(json.dumps(prog, indent=2) + "\n", encoding="utf-8")
        (dest_dir / f"{env['tier']}.json").write_text(json.dumps(env, indent=2) + "\n", encoding="utf-8")

        rows = {}
        before = None
        seen_cursors = set()
        while True:
            page = _call(
                lambda b=before: connector.list_outcomes(product_mod.ID, cursor=b, submission_id=sid, limit=100)
            )
            page_sid = page.get("submission_id") if isinstance(page, dict) else None
            if page_sid is not None and int(page_sid) != sid:
                raise ValueError(f"Battle page submission mismatch: {page_sid} != {sid}")
            for row in page.get("battles") or []:
                if row.get("done"):
                    rows[str(row["game_id"])] = row
            before = page.get("next_before")
            if not before:
                break
            if before in seen_cursors:
                raise ValueError(f"Battle pagination cursor cycle detected at {before!r}")
            seen_cursors.add(before)
        (dest_dir / "battles.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

        logs_by_id = {}
        for gid_str in rows:
            gid_int = int(gid_str)
            cache = dest_dir / f"{gid_str}.json"
            if cache.is_file():
                payload = json.loads(cache.read_text(encoding="utf-8"))
                log_obj = payload["log"] if isinstance(payload, dict) and isinstance(payload.get("log"), dict) else payload
                if not isinstance(log_obj, dict) or log_obj.get("game_id") is None or int(log_obj["game_id"]) != gid_int:
                    raise ValueError(f"Cached replay game_id mismatch for {gid_int}: got {log_obj.get('game_id') if isinstance(log_obj, dict) else None!r}")
            else:
                payload = _call(lambda g=gid_int: connector.fetch_outcome(g))
                log_obj = payload["log"] if isinstance(payload, dict) and isinstance(payload.get("log"), dict) else payload
                if not isinstance(log_obj, dict) or log_obj.get("game_id") is None or int(log_obj["game_id"]) != gid_int:
                    raise ValueError(f"Fetched replay game_id mismatch for {gid_int}: got {log_obj.get('game_id') if isinstance(log_obj, dict) else None!r}")
                cache.write_text(json.dumps(payload), encoding="utf-8")
            logs_by_id[gid_int] = payload

        start_ts = sub.get("submitted_at")
        raw_hist = ((prog.get("raw") or {}).get("league_history")) or []
        if start_ts and raw_hist:
            start_dt = parse_ts(start_ts)
            prior = [r["league"] for r in raw_hist if parse_ts(r["entered_at"]) <= start_dt]
            initial_league = prior[-1] if prior else env["tier"]
            history = [(initial_league, start_ts)] + [
                (r["league"], r["entered_at"]) for r in raw_hist if parse_ts(r["entered_at"]) > start_dt
            ]
        else:
            history = [(env["tier"], start_ts)]

        def _discover_rules_from_evidence(league_name):
            found = set()
            if jobs_db is not None and Path(jobs_db).is_file():
                try:
                    with closing(sqlite3.connect(f"file:{Path(jobs_db)}?mode=ro", uri=True)) as jdb:
                        jdb.row_factory = sqlite3.Row
                        jrows = jdb.execute(
                            "SELECT artifacts FROM jobs WHERE product=?", (product,)
                        ).fetchall()
                        for jr in jrows:
                            art = json.loads(jr["artifacts"])
                            cand_sha = art.get("candidate_source_sha256")
                            if rb.get("sha256") and cand_sha != rb.get("sha256"):
                                continue
                            gm = art.get("gate_manifest") or {}
                            fp_val = gm.get("env_fingerprint")
                            if isinstance(fp_val, str) and fp_val.startswith(f"{league_name}:"):
                                found.add(fp_val)
                            pre = art.get("preplay_plan") or {}
                            fp_pre = pre.get("rules")
                            if isinstance(fp_pre, str) and fp_pre.startswith(f"{league_name}:"):
                                found.add(fp_pre)
                except sqlite3.Error:
                    pass
            receipt = product_mod.RUNS / "release-receipt.json"
            if receipt.is_file():
                try:
                    rc = json.loads(receipt.read_text(encoding="utf-8"))
                    if rc.get("release_id") == sid and isinstance(rc.get("env_fingerprint"), str):
                        if rc["env_fingerprint"].startswith(f"{league_name}:"):
                            found.add(rc["env_fingerprint"])
                except (OSError, ValueError):
                    pass
            return found

        resolved_fps = []
        for league, _since in history:
            if league == env["tier"]:
                fp = env["env_fingerprint"]
                if league in explicit_rules and explicit_rules[league] != fp:
                    raise ValueError(
                        f"Conflicting rules for current league {league!r}: "
                        f"explicit {explicit_rules[league]} != live {fp}"
                    )
            elif league in explicit_rules:
                fp = explicit_rules[league]
            else:
                matches = _discover_rules_from_evidence(league)
                if len(matches) == 1:
                    fp = next(iter(matches))
                elif len(matches) > 1:
                    raise ValueError(
                        f"Conflicting historical rules fingerprints for {league!r}: {sorted(matches)}; "
                        f"pass --league-rules {league}:<sha256>"
                    )
                else:
                    raise ValueError(
                        f"Unresolved historical rules fingerprint for league {league!r}; "
                        f"pass --league-rules {league}:<sha256>"
                    )
            resolved_fps.append(fp)

        slices = []
        seen = set()
        for idx, (league, since) in enumerate(history):
            until = history[idx + 1][1] if idx + 1 < len(history) else None
            fp = resolved_fps[idx]
            gids = {}
            for gid_str, row in rows.items():
                ended = row.get("ended_at")
                if not ended:
                    continue
                if since and parse_ts(ended) < parse_ts(since):
                    continue
                if until and parse_ts(ended) >= parse_ts(until):
                    continue
                gids[int(gid_str)] = ended
            seen.update(gids)
            is_current_league = prog.get("tier") == league and prog.get("release_id") == sid
            meta = {"ticket_id": ticket_id, "source_sha256": rb.get("sha256"), "interval_start_utc": since, "interval_end_utc": until}
            if is_current_league:
                meta.update(
                    league_rank=prog.get("tier_rank"),
                    league_total=prog.get("tier_total"),
                    score=prog.get("score"),
                    boss_score=prog.get("boss_score"),
                    rank=prog.get("rank"),
                    total=prog.get("total"),
                    in_progress=prog.get("in_progress"),
                    percentage=prog.get("percentage"),
                )
            self.upsert_release(product, sid, rules=fp, league=league, **meta)
            logs = [logs_by_id[gid] for gid in gids]
            ing = self.ingest_logs(
                product_mod, product, sid, logs, rules=fp, league=league, ended_map=gids
            )
            slices.append({"league": league, "rules": fp, "since": since, "until": until, **ing})

        result = {
            "submission_id": sid,
            "product": product,
            "source_sha256": rb.get("sha256"),
            "archive_dir": str(dest_dir),
            "completed_battles": len(rows),
            "matched_battles": len(seen),
            "unmatched_battles": len(rows) - len(seen),
            "slices": slices,
        }
        if export or out_path is not None:
            result["export"] = self.export_attribution(product, out_path=out_path, allow_shrink=allow_shrink)
        return result

    def repair_rules(
        self,
        product,
        submission_id,
        old_rules,
        new_rules,
        *,
        dry_run=False,
        export=False,
        out_path=None,
        allow_shrink=False,
    ):
        """Transactionally and idempotently rewrite a misattributed slice rules fingerprint."""
        sid = int(submission_id)
        if not old_rules or ":" not in old_rules or not new_rules or ":" not in new_rules:
            raise ValueError("old_rules and new_rules must be '<League>:<sha256>'")
        old_lg = old_rules.split(":", 1)[0]
        new_lg = new_rules.split(":", 1)[0]
        if old_lg != new_lg:
            raise ValueError(f"Refusing cross-league rules repair: {old_lg!r} != {new_lg!r}")
        if old_rules == new_rules:
            return {"product": product, "submission_id": sid, "changed": False, "already_migrated": True}
        with self.transaction() as db:
            old_rel = db.execute(
                "SELECT * FROM releases WHERE product=? AND submission_id=? AND rules=?",
                (product, sid, old_rules),
            ).fetchone()
            new_rel = db.execute(
                "SELECT * FROM releases WHERE product=? AND submission_id=? AND rules=?",
                (product, sid, new_rules),
            ).fetchone()
            old_cnt = db.execute(
                "SELECT COUNT(*) FROM battles WHERE product=? AND submission_id=? AND rules=?",
                (product, sid, old_rules),
            ).fetchone()[0]
            new_cnt = db.execute(
                "SELECT COUNT(*) FROM battles WHERE product=? AND submission_id=? AND rules=?",
                (product, sid, new_rules),
            ).fetchone()[0]
            if old_rel is None and old_cnt == 0:
                if new_rel is not None:
                    res = {
                        "product": product,
                        "submission_id": sid,
                        "from_rules": old_rules,
                        "to_rules": new_rules,
                        "battles": new_cnt,
                        "changed": False,
                        "already_migrated": True,
                    }
                    if export or out_path is not None:
                        res["export"] = self.export_attribution(
                            product, out_path=out_path, allow_shrink=allow_shrink
                        )
                    return res
                raise ValueError(f"No release or battles found for {product} {sid} under {old_rules}")
            if new_rel is not None or new_cnt > 0:
                raise ValueError(
                    f"Target rules {new_rules} already exists for {product} {sid} (battles={new_cnt})"
                )
            if dry_run:
                return {
                    "product": product,
                    "submission_id": sid,
                    "from_rules": old_rules,
                    "to_rules": new_rules,
                    "battles": old_cnt,
                    "dry_run": True,
                    "changed": False,
                }
            db.execute(
                "UPDATE releases SET rules=? WHERE product=? AND submission_id=? AND rules=?",
                (new_rules, product, sid, old_rules),
            )
            db.execute(
                "UPDATE battles SET rules=? WHERE product=? AND submission_id=? AND rules=?",
                (new_rules, product, sid, old_rules),
            )
            after_cnt = db.execute(
                "SELECT COUNT(*) FROM battles WHERE product=? AND submission_id=? AND rules=?",
                (product, sid, new_rules),
            ).fetchone()[0]
            if after_cnt != old_cnt:
                raise RuntimeError(f"Battle count changed during repair: {old_cnt} -> {after_cnt}")
        res = {
            "product": product,
            "submission_id": sid,
            "from_rules": old_rules,
            "to_rules": new_rules,
            "battles": after_cnt,
            "changed": True,
            "already_migrated": False,
        }
        if export or out_path is not None:
            res["export"] = self.export_attribution(product, out_path=out_path, allow_shrink=allow_shrink)
        return res


def poll_progress(
    product_mod,
    *,
    submission_id=None,
    connector=None,
    scheduler=None,
    trace_dir=None,
    interval=24.0,
    max_seconds=550.0,
    stop_on_settled=True,
    sleep_fn=time.sleep,
    clock_fn=time.monotonic,
):
    """Poll submission progress politely until settled or max_seconds elapses."""
    if connector is None:
        from factory import connector as connector_mod

        connector = connector_mod.make_connector("codingame")
    def _lock():
        return path_lock(scheduler.lock_path) if scheduler is not None else nullcontext()
    dest = Path(trace_dir) if trace_dir is not None else (product_mod.RUNS / "live")
    dest.mkdir(parents=True, exist_ok=True)
    start = clock_fn()
    seen_tier = None
    last = None
    polls = 0
    while True:
        with _lock():
            prog = connector.get_progress(product_mod.ID)
            if submission_id is not None and prog.get("release_id") != int(submission_id):
                raise ValueError(
                    f"Active release_id {prog.get('release_id')} != expected {submission_id}"
                )
            now = datetime.now(timezone.utc).isoformat()
            (dest / "progress.json").write_text(json.dumps(prog), encoding="utf-8")
            with (dest / "trace").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps([now, prog]) + "\n")
            if prog.get("tier") != seen_tier:
                env = connector.get_env(product_mod.ID)
                (dest / f"{env['tier']}.json").write_text(json.dumps(env), encoding="utf-8")
                seen_tier = prog.get("tier")
                releases = connector.list_releases(product_mod.ID)
                if releases:
                    (dest / "submission.json").write_text(
                        json.dumps(releases[0], indent=2) + "\n", encoding="utf-8"
                    )
        last = prog
        polls += 1
        settled = prog.get("percentage") == 100 and prog.get("in_progress") is False
        if stop_on_settled and settled:
            break
        if clock_fn() - start >= max_seconds:
            break
        q = (prog.get("limits") or {}).get("requests") or {}
        wait_s = max(interval, float(q.get("resets_in_seconds", 0)) + 1.0 if q.get("remaining", 99) < 10 else 0.0)
        sleep_fn(wait_s)
    return {
        "polls": polls,
        "release_id": last.get("release_id") if last else None,
        "tier": last.get("tier") if last else None,
        "percentage": last.get("percentage") if last else None,
        "in_progress": last.get("in_progress") if last else None,
        "score": last.get("score") if last else None,
        "tier_rank": last.get("tier_rank") if last else None,
        "tier_total": last.get("tier_total") if last else None,
        "trace_dir": str(dest),
    }


def live_status(product, connector, save_rules=None):
    """Project connector responses onto public status fields. Never return raw responses."""
    env = connector.get_env(product.ID)
    progress = connector.get_progress(product.ID)
    limits = connector.get_limits(product.ID)
    status = {"product": product.ID, "tier": env["tier"], "env_fingerprint": env["env_fingerprint"]}
    status["progress"] = {
        key: progress[key] for key in ("release_id", "tier", "in_progress", "percentage", "score", "rank",
                                       "total", "tier_rank", "tier_total", "boss_score")
        if key in progress and type(progress[key]) in (str, int, float, bool, type(None))
    }
    quota = {}
    for key in ("requests", "test_games", "submits"):
        windows = limits.get(key)
        if isinstance(windows, dict):
            windows = [windows]
        if isinstance(windows, list):
            quota[key] = [{k: w[k] for k in ("remaining", "limit", "window_seconds", "resets_in_seconds")
                           if type(w.get(k)) in (int, float)} for w in windows if isinstance(w, dict)]
    status["limits"] = quota
    if save_rules is not None:
        statement = env["statement"]
        sha = digest(statement.encode())
        if env["env_fingerprint"] != f"{env['tier']}:{sha}":
            raise ValueError("Statement does not match environment fingerprint")
        path = Path(save_rules) / f"rules-{digest(env['env_fingerprint'].encode())}.json"
        _atomic_write_json(path, {"env_fingerprint": env["env_fingerprint"],
                                  "tier": env["tier"], "statement": statement})
        status["rules_file"] = str(path)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    ing = sub.add_parser("ingest")
    ing.add_argument("product", choices=sorted(tickets.PRODUCTS))
    ing.add_argument("--db", type=Path, default=DATABASE)
    ing.add_argument("--submission-id", type=int)
    ing.add_argument("--csv", type=Path)
    ing.add_argument("--game-ids-from", type=Path)
    ing.add_argument("--rules")
    ing.add_argument("--env-fingerprint")
    ing.add_argument("--since", dest="interval_start_utc")
    ing.add_argument("--until", dest="interval_end_utc")
    ing.add_argument("--league")
    ing.add_argument("--max-games", type=int)
    ing.add_argument("--before", type=int)
    ing.add_argument("--max-pages", type=int, default=10)
    ing.add_argument("--min-requests", type=int, default=4)

    status = sub.add_parser("status")
    status.add_argument("product", choices=sorted(tickets.PRODUCTS))
    status.add_argument("--connector", default="codingame")
    status.add_argument("--save-rules", type=Path)

    rep = sub.add_parser("report")
    rep.add_argument("--brief", action="store_true")
    rep.add_argument("--submission-id", type=int)
    rep.add_argument("product", choices=sorted(tickets.PRODUCTS))
    rep.add_argument("--db", type=Path, default=DATABASE)
    rep.add_argument("--rules")
    rep.add_argument("--env-fingerprint")
    rep.add_argument("--league")
    rep.add_argument("--write", action="store_true")
    rep.add_argument("--out", type=Path)
    rep.add_argument("--allow-shrink", action="store_true")

    pl = sub.add_parser("poll")
    pl.add_argument("product", choices=sorted(tickets.PRODUCTS))
    pl.add_argument("--submission-id", type=int)
    pl.add_argument("--trace-dir", type=Path)
    pl.add_argument("--interval", type=float, default=24.0)
    pl.add_argument("--max-seconds", type=float, default=550.0)
    pl.add_argument("--connector", default="codingame")
    pl.add_argument("--scheduler", action="store_true")

    sy = sub.add_parser("sync-submission")
    sy.add_argument("product", choices=sorted(tickets.PRODUCTS))
    sy.add_argument("submission_id", type=int)
    sy.add_argument("--db", type=Path, default=DATABASE)
    sy.add_argument("--jobs-db", type=Path, default=tickets.DATABASE)
    sy.add_argument("--archive-dir", type=Path)
    sy.add_argument("--ticket-id")
    sy.add_argument("--source-sha256")
    sy.add_argument("--league-rules", action="append", default=[])
    sy.add_argument("--connector", default="codingame")
    sy.add_argument("--scheduler", action="store_true")
    sy.add_argument("--write", action="store_true")
    sy.add_argument("--out", type=Path)
    sy.add_argument("--allow-shrink", action="store_true")

    rr = sub.add_parser("repair-rules")
    rr.add_argument("product", choices=sorted(tickets.PRODUCTS))
    rr.add_argument("submission_id", type=int)
    rr.add_argument("--db", type=Path, default=DATABASE)
    rr.add_argument("--from-rules", required=True)
    rr.add_argument("--to-rules", required=True)
    rr.add_argument("--dry-run", action="store_true")
    rr.add_argument("--write", action="store_true")
    rr.add_argument("--out", type=Path)
    rr.add_argument("--allow-shrink", action="store_true")

    args = parser.parse_args()
    try:
        if args.command == "status":
            from factory import connector as connector_mod

            out = live_status(_load_product(args.product), connector_mod.make_connector(args.connector), args.save_rules)
            print(json.dumps(out, indent=2))
            return
        if args.command == "report" and args.brief and (args.write or args.out):
            parser.error("--brief is for stdout only, omit it when exporting attribution")
        if args.command != "poll":
            store = TelemetryStore(args.db)
        if args.command == "poll":
            from factory import connector as connector_mod, scheduler as scheduler_mod

            conn = connector_mod.make_connector(args.connector)
            sched = scheduler_mod.ResourceScheduler() if args.scheduler else None
            out = poll_progress(
                _load_product(args.product),
                submission_id=args.submission_id,
                connector=conn,
                scheduler=sched,
                trace_dir=args.trace_dir,
                interval=args.interval,
                max_seconds=args.max_seconds,
            )
        elif args.command == "sync-submission":
            from factory import connector as connector_mod, scheduler as scheduler_mod

            lr_map = {}
            for item in args.league_rules:
                if ":" not in item:
                    parser.error(f"Expected LEAGUE:SHA256 for --league-rules, got {item!r}")
                lg, _sha = item.split(":", 1)
                if lg in lr_map and lr_map[lg] != item:
                    parser.error(f"Conflicting --league-rules for {lg!r}")
                lr_map[lg] = item
            conn = connector_mod.make_connector(args.connector)
            sched = scheduler_mod.ResourceScheduler() if args.scheduler else None
            out = store.sync_submission(
                _load_product(args.product),
                args.product,
                args.submission_id,
                archive_dir=args.archive_dir,
                ticket_id=args.ticket_id,
                source_sha256=args.source_sha256,
                league_rules=lr_map or None,
                jobs_db=args.jobs_db,
                connector=conn,
                scheduler=sched,
                export=args.write,
                out_path=args.out,
                allow_shrink=args.allow_shrink,
            )
        elif args.command == "repair-rules":
            out = store.repair_rules(
                args.product,
                args.submission_id,
                args.from_rules,
                args.to_rules,
                dry_run=args.dry_run,
                export=args.write,
                out_path=args.out,
                allow_shrink=args.allow_shrink,
            )
        elif args.command == "ingest":
            if args.csv is not None:
                out = store.ingest_csv(
                    args.product,
                    args.csv,
                    rules=args.rules,
                    env_fingerprint=args.env_fingerprint,
                    league=args.league,
                    submission_id=args.submission_id,
                    interval_start_utc=args.interval_start_utc,
                    interval_end_utc=args.interval_end_utc,
                )
            else:
                game_ids = None
                if args.game_ids_from is not None:
                    raw = json.loads(args.game_ids_from.read_text(encoding="utf-8"))
                    game_ids = raw["game_ids"] if isinstance(raw, dict) and "game_ids" in raw else raw
                out = store.ingest_live(
                    _load_product(args.product),
                    args.product,
                    submission_id=args.submission_id,
                    game_ids=game_ids,
                    rules=args.rules,
                    env_fingerprint=args.env_fingerprint,
                    interval_start_utc=args.interval_start_utc,
                    interval_end_utc=args.interval_end_utc,
                    min_requests=args.min_requests,
                    max_games=args.max_games,
                    before=args.before,
                    max_pages=args.max_pages,
                )
        else:
            if args.write or args.out is not None:
                out = store.export_attribution(
                    args.product,
                    out_path=args.out,
                    allow_shrink=args.allow_shrink,
                    rules=args.rules,
                    env_fingerprint=args.env_fingerprint,
                    league=args.league,
                    submission_id=args.submission_id,
                )
            else:
                out = store.attribution_report(
                    args.product,
                    brief=args.brief,
                    rules=args.rules,
                    env_fingerprint=args.env_fingerprint,
                    league=args.league,
                    submission_id=args.submission_id,
                )
        print(json.dumps(out, indent=None if getattr(args, "brief", False) else 2))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
