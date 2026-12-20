"""Idempotent post-release battle ingestion and cross-release attribution (Phase 4.1).

Stores compact per-battle metrics in runs/factory/telemetry.sqlite3 without
retaining raw replay frames, stdout/stderr, or opponent nicknames. Exports
anonymized cross-release summaries to products/<product>/history/attribution.json.
Run `python3 -m factory.observe --help`.
"""

import argparse
from contextlib import closing, contextmanager
import csv
import importlib
import json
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


def _parse_rate_limit(payload, fallback=None):
    limits = payload.get("limits") if isinstance(payload, dict) else None
    rem = replay._requests_remaining(limits)
    return fallback if rem is None else rem


class TelemetryStore:
    def __init__(self, path=DATABASE):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.transaction() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS releases(
                product TEXT NOT NULL,
                submission_id INTEGER NOT NULL,
                ticket_id TEXT,
                source_sha256 TEXT,
                rules TEXT,
                league TEXT,
                league_rank INTEGER,
                league_total INTEGER,
                rank INTEGER,
                total INTEGER,
                score REAL,
                boss_score REAL,
                in_progress INTEGER,
                percentage INTEGER,
                recorded_at REAL NOT NULL,
                PRIMARY KEY(product, submission_id))"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS battles(
                product TEXT NOT NULL,
                submission_id INTEGER NOT NULL,
                game_id INTEGER NOT NULL,
                rules TEXT,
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
            db.execute(
                "CREATE INDEX IF NOT EXISTS battles_prod_sub ON battles(product, submission_id)"
            )

    @contextmanager
    def transaction(self, write=True):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def _check_rules_consistent_tx(self, db, product, sid, rules):
        if not rules:
            return
        rel = db.execute(
            "SELECT rules FROM releases WHERE product=? AND submission_id=?",
            (product, sid),
        ).fetchone()
        if rel is not None and rel["rules"] and rel["rules"] != rules:
            raise ValueError(
                f"Conflicting rules for {product} submission {sid}: existing {rel['rules']!r} != {rules!r}"
            )
        battle_rules = [
            r["rules"]
            for r in db.execute(
                "SELECT DISTINCT rules FROM battles WHERE product=? AND submission_id=? AND rules IS NOT NULL",
                (product, sid),
            ).fetchall()
        ]
        if any(br != rules for br in battle_rules):
            raise ValueError(
                f"Conflicting battle rules for {product} submission {sid}: existing {battle_rules!r} != {rules!r}"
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
        league=None,
        league_rank=None,
        league_total=None,
        rank=None,
        total=None,
        score=None,
        boss_score=None,
        in_progress=None,
        percentage=None,
        recorded_at=None,
    ):
        sid = int(submission_id)
        ts = time.time() if recorded_at is None else recorded_at
        in_prog = None if in_progress is None else int(bool(in_progress))
        existing = db.execute(
            "SELECT * FROM releases WHERE product=? AND submission_id=?",
            (product, sid),
        ).fetchone()
        if existing is not None:
            for col, val in (("rules", rules), ("league", league), ("source_sha256", source_sha256)):
                if existing[col] and val and existing[col] != val:
                    raise ValueError(
                        f"Conflicting {col} for {product} submission {sid}: "
                        f"existing {existing[col]!r} != {val!r}"
                    )
            _check_rules_league_match(rules or existing["rules"], league or existing["league"])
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
            _check_rules_league_match(rules, league)
        if rules:
            self._check_rules_consistent_tx(db, product, sid, rules)
        db.execute(
            """INSERT INTO releases(
            product, submission_id, ticket_id, source_sha256, rules, league,
            league_rank, league_total, rank, total, score, boss_score,
            in_progress, percentage, recorded_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(product, submission_id) DO UPDATE SET
                ticket_id=COALESCE(releases.ticket_id, excluded.ticket_id),
                source_sha256=COALESCE(releases.source_sha256, excluded.source_sha256),
                rules=COALESCE(releases.rules, excluded.rules),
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
                recorded_at=excluded.recorded_at""",
            (
                product,
                sid,
                ticket_id,
                source_sha256,
                rules,
                league,
                league_rank,
                league_total,
                rank,
                total,
                score,
                boss_score,
                in_prog,
                percentage,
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
        league=None,
        league_rank=None,
        league_total=None,
        rank=None,
        total=None,
        score=None,
        boss_score=None,
        in_progress=None,
        percentage=None,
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
                league=league,
                league_rank=league_rank,
                league_total=league_total,
                rank=rank,
                total=total,
                score=score,
                boss_score=boss_score,
                in_progress=in_progress,
                percentage=percentage,
                recorded_at=recorded_at,
            )

    def existing_game_ids(self, product, submission_id):
        with self.transaction(write=False) as db:
            rows = db.execute(
                "SELECT game_id FROM battles WHERE product=? AND submission_id=?",
                (product, int(submission_id)),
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
        _check_rules_league_match(rules, league)
        with self.transaction() as db:
            self._check_rules_consistent_tx(db, product, sid, rules)
            for raw in logs:
                log = raw["log"] if isinstance(raw, dict) and "log" in raw and isinstance(raw["log"], dict) else raw
                gid = int(log["game_id"])
                agents = log.get("agents") or []
                mine = [a for a in agents if a.get("me") is True]
                others = [a for a in agents if not a.get("me")]
                if len(mine) != 1 or len(others) != 1:
                    raise ValueError(f"Game {gid}: expected exactly one own and one opposing agent")
                seat = int(mine[0]["index"])
                if seat not in (0, 1):
                    raise ValueError(f"Game {gid}: invalid seat {seat}")
                opp_raw = others[0].get("agent_id")
                opp_id = int(opp_raw) if type(opp_raw) is int else None
                scores = log["scores"]
                own_score, enemy_score = float(scores[seat]), float(scores[1 - seat])
                result = "win" if own_score > enemy_score else ("loss" if own_score < enemy_score else "draw")
                frames = log["frames"]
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
                        rules,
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
        league=None,
        submission_id=None,
        now=None,
    ):
        """Idempotently ingest historical battle rows from a product CSV archive."""
        mod = product_mod or _load_product(product)
        ts = time.time() if now is None else now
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
                _check_rules_league_match(rules, row_league)
                if sid in seen_subs and seen_subs[sid] and row_league and seen_subs[sid] != row_league:
                    raise ValueError(
                        f"Mixed leagues in CSV for {product} submission {sid}: "
                        f"{seen_subs[sid]!r} != {row_league!r}"
                    )
                self._check_rules_consistent_tx(db, product, sid, rules)
                gid = int(row["game_id"])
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
                        rules,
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
                self._upsert_release_tx(db, product, sid, rules=rules, league=row_league, recorded_at=ts)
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
        request_fn=replay.request,
        min_requests=4,
        max_games=None,
        before=None,
        max_pages=10,
    ):
        """Fetch and ingest live replay logs while skipping already-stored games and respecting quota."""
        if type(max_pages) is not int or max_pages < 1:
            raise ValueError("max_pages must be a positive integer")
        if type(min_requests) is not int or min_requests < 1:
            raise ValueError("min_requests must be a positive integer")
        if max_games is not None and (type(max_games) is not int or max_games < 1):
            raise ValueError("max_games must be a positive integer")
        if game_ids is not None and submission_id is None:
            raise ValueError("Explicit game_ids requires explicit submission_id")
        ended_map = {}
        partial = False
        stopped_reason = None
        remaining = None
        quota_checked = False
        live_rules = rules
        league = None
        next_before = int(before) if before is not None else None

        if submission_id is not None and game_ids is not None:
            sid = int(submission_id)
            clean_gids = list(dict.fromkeys(int(g) for g in game_ids))
            with self.transaction(write=False) as db:
                rel_row = db.execute(
                    "SELECT rules, league FROM releases WHERE product=? AND submission_id=?",
                    (product, sid),
                ).fetchone()
                if rules:
                    self._check_rules_consistent_tx(db, product, sid, rules)
            existing_rules = rel_row["rules"] if rel_row is not None else None
            existing_league = rel_row["league"] if rel_row is not None else None
            live_rules = rules or existing_rules
            league = existing_league
            _check_rules_league_match(live_rules, league)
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
                )
            else:
                self.upsert_release(product, sid, rules=live_rules, league=league)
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
            if rules is not None and rules != actual_live_rules:
                raise ValueError(
                    f"Supplied rules {rules!r} do not match live puzzle rules {actual_live_rules!r}"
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

    def attribution_report(self, product):
        """Aggregate per-release metrics and rules-matched deltas without raw logs or nicknames."""
        with self.transaction(write=False) as db:
            rel_rows = {
                int(r["submission_id"]): dict(r)
                for r in db.execute(
                    "SELECT * FROM releases WHERE product=? ORDER BY submission_id ASC",
                    (product,),
                )
            }
            battle_rows = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM battles WHERE product=? ORDER BY submission_id ASC, game_id ASC",
                    (product,),
                )
            ]
        grouped = {}
        for row in battle_rows:
            grouped.setdefault(int(row["submission_id"]), []).append(row)
        all_sids = sorted(set(rel_rows) | set(grouped))
        entries = []
        last_by_rules = {}
        for sid in all_sids:
            rel = rel_rows.get(sid, {})
            games = grouped.get(sid, [])
            n = len(games)
            wins = sum(1 for g in games if g["result"] == "win")
            losses = sum(1 for g in games if g["result"] == "loss")
            draws = sum(1 for g in games if g["result"] == "draw")
            win_rate = round(wins / n, 4) if n else None
            avg_turns = round(sum(g["turns"] for g in games) / n, 2) if n else None
            by_seat = {}
            for seat in (0, 1):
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
                for key, val in m.items():
                    if isinstance(val, bool):
                        numeric_buckets.setdefault(key, []).append(1.0 if val else 0.0)
                    elif type(val) in (int, float):
                        numeric_buckets.setdefault(key, []).append(float(val))
                    elif key == "ending" and isinstance(val, str):
                        endings[val] = endings.get(val, 0) + 1
            metrics_avg = {
                key: round(sum(vals) / len(vals), 4)
                for key, vals in sorted(numeric_buckets.items())
            }
            metric_samples = {key: len(vals) for key, vals in sorted(numeric_buckets.items())}
            distinct_rules = {r for r in [rel.get("rules"), *(g["rules"] for g in games)] if r}
            if len(distinct_rules) > 1:
                raise ValueError(
                    f"Mixed rules fingerprints for {product} submission {sid}: {sorted(distinct_rules)}"
                )
            distinct_leagues = {lg for lg in [rel.get("league"), *(g["league"] for g in games)] if lg}
            if len(distinct_leagues) > 1:
                raise ValueError(
                    f"Mixed leagues for {product} submission {sid}: {sorted(distinct_leagues)}"
                )
            rules = next(iter(distinct_rules), None)
            league = next(iter(distinct_leagues), None)
            _check_rules_league_match(rules, league)
            entry = {
                "submission_id": sid,
                "ticket_id": rel.get("ticket_id"),
                "source_sha256": rel.get("source_sha256"),
                "rules": rules,
                "league": league,
                "league_rank": rel.get("league_rank"),
                "league_total": rel.get("league_total"),
                "rank": rel.get("rank"),
                "total": rel.get("total"),
                "score": rel.get("score"),
                "boss_score": rel.get("boss_score"),
                "in_progress": bool(rel["in_progress"]) if rel.get("in_progress") is not None else None,
                "percentage": rel.get("percentage"),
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
            prev = last_by_rules.get(rules) if rules else None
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
                for key in sorted(set(metrics_avg) & set(prev["metrics"])):
                    metric_deltas[key] = round(metrics_avg[key] - prev["metrics"][key], 4)
                if metric_deltas:
                    delta["metrics"] = metric_deltas
                entry["delta_vs_previous"] = delta
            if rules:
                last_by_rules[rules] = entry
            entries.append(entry)
        return {"product": product, "releases": entries}

    def export_attribution(self, product, *, out_path=None, repo_root=ROOT, allow_shrink=False):
        root = Path(repo_root).resolve()
        dest = (
            Path(out_path)
            if out_path is not None
            else root / "products" / product / "history" / "attribution.json"
        )
        report = self.attribution_report(product)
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
                    old_map = {int(r["submission_id"]): r for r in old_rels}
                    new_map = {int(r["submission_id"]): r for r in new_rels}
                    if len(new_rels) < len(old_rels):
                        raise ValueError(
                            f"Refusing to shrink attribution snapshot from {len(old_rels)} to {len(new_rels)} releases"
                        )
                    if max(new_map) < max(old_map):
                        raise ValueError(
                            f"Refusing to overwrite attribution snapshot with older submission {max(new_map)} < {max(old_map)}"
                        )
                    missing_sids = sorted(set(old_map) - set(new_map))
                    if missing_sids:
                        raise ValueError(
                            f"Refusing to drop existing release(s) {missing_sids} from attribution snapshot"
                        )
                    for sid, old_r in old_map.items():
                        new_r = new_map[sid]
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
    ing.add_argument("--league")
    ing.add_argument("--max-games", type=int)
    ing.add_argument("--before", type=int)
    ing.add_argument("--max-pages", type=int, default=10)
    ing.add_argument("--min-requests", type=int, default=4)

    rep = sub.add_parser("report")
    rep.add_argument("product", choices=sorted(tickets.PRODUCTS))
    rep.add_argument("--db", type=Path, default=DATABASE)
    rep.add_argument("--write", action="store_true")
    rep.add_argument("--out", type=Path)
    rep.add_argument("--allow-shrink", action="store_true")

    args = parser.parse_args()
    store = TelemetryStore(args.db)
    try:
        if args.command == "ingest":
            if args.csv is not None:
                out = store.ingest_csv(
                    args.product,
                    args.csv,
                    rules=args.rules,
                    league=args.league,
                    submission_id=args.submission_id,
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
                    min_requests=args.min_requests,
                    max_games=args.max_games,
                    before=args.before,
                    max_pages=args.max_pages,
                )
        else:
            if args.write or args.out is not None:
                out = store.export_attribution(args.product, out_path=args.out, allow_shrink=args.allow_shrink)
            else:
                out = store.attribution_report(args.product)
        print(json.dumps(out, indent=2))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
