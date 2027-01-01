"""Append-only, reviewable arena evidence for one product.

Records submissions, league progression and boss test games in
products/<product>/history/arena-log.json. Offline by default. `--online`
reads CodinGame progress or completed test-game results and never submits
ranked code or starts a test game.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from importlib import import_module
import json
from pathlib import Path
import re
import sys

from factory.runner import digest
from factory.tickets import PRODUCTS, ROOT

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
LOG_NAME = "arena-log.json"
SCHEMA_VERSION = 1


class ArenaLogError(ValueError):
    """Invalid arena-log entry or unsafe publication payload."""


def log_path(product, root=ROOT):
    if product not in PRODUCTS:
        raise ArenaLogError(f"Unknown product {product!r}")
    return Path(root) / "products" / product / "history" / LOG_NAME


def empty_log(product):
    return {
        "schema_version": SCHEMA_VERSION,
        "product": product,
        "submissions": [],
        "leagues": [],
        "test_games": [],
    }


def load(product, root=ROOT):
    path = log_path(product, root)
    if not path.is_file():
        return empty_log(product)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ArenaLogError(f"{path} is not valid JSON") from exc
    validate_log(data, product)
    return data


def validate_log(data, product):
    if not isinstance(data, dict):
        raise ArenaLogError("arena log must be a JSON object")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise ArenaLogError("unsupported arena-log schema_version")
    if data.get("product") != product:
        raise ArenaLogError("arena-log product mismatch")
    for key in ("submissions", "leagues", "test_games"):
        if not isinstance(data.get(key), list):
            raise ArenaLogError(f"arena-log {key} must be a list")
    _reject_private(data)
    return data


def _reject_private(node):
    forbidden = {"frames", "stdout", "stderr", "nickname", "log", "token"}
    if isinstance(node, dict):
        for key, value in node.items():
            if key in forbidden:
                raise ArenaLogError(f"arena log contains forbidden key {key!r}")
            _reject_private(value)
    elif isinstance(node, list):
        for item in node:
            _reject_private(item)
    elif isinstance(node, str):
        if "/home/" in node or "/Users/" in node or "Bearer " in node:
            raise ArenaLogError("arena log contains a private path or credential")


def save(product, data, root=ROOT):
    validate_log(data, product)
    path = log_path(product, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return path


def _require_sha(value, name="sha256"):
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise ArenaLogError(f"{name} must be 64 lowercase hex characters")
    return value


def _source_digest(source, root=ROOT):
    path = Path(source)
    if not path.is_absolute():
        path = Path(root) / path
    if not path.is_file():
        raise ArenaLogError(f"source file is missing: {source}")
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(Path(root).resolve())
    except ValueError as exc:
        raise ArenaLogError("source must stay inside the repository") from exc
    return str(relative).replace("\\", "/"), digest(resolved.read_bytes())


def append_submission(product, entry, root=ROOT):
    data = load(product, root)
    source, sha = _source_digest(entry["source"], root)
    recorded = {
        "submission_id": int(entry["submission_id"]),
        "source": source,
        "sha256": sha,
        "language": str(entry["language"]),
        "league": str(entry["league"]),
        "date": str(entry["date"]),
    }
    if entry.get("sha256") and entry["sha256"] != sha:
        raise ArenaLogError("supplied sha256 does not match the source file")
    for key in ("channel", "factory_job", "independent_review", "notes"):
        if key in entry and entry[key] is not None:
            recorded[key] = entry[key]
    if recorded["submission_id"] <= 0:
        raise ArenaLogError("submission_id must be positive")
    data["submissions"].append(recorded)
    save(product, data, root)
    return recorded


def append_league(product, entry, root=ROOT):
    data = load(product, root)
    recorded = {"league": str(entry["league"])}
    for key in (
        "rank", "league_size", "score", "boss", "boss_score", "boss_rank",
        "global_rank", "global_size", "percentage", "promoted_at", "observed_at",
        "timezone", "eligible", "battles", "wins", "losses", "draws",
        "boss_wins", "boss_losses", "boss_draws", "faults", "notes",
        "submission_id",
    ):
        if key in entry and entry[key] is not None:
            recorded[key] = entry[key]
    data["leagues"].append(recorded)
    save(product, data, root)
    return recorded


def append_test_games(product, entry, root=ROOT):
    data = load(product, root)
    sha = entry.get("sha256")
    source = entry.get("source")
    if source:
        source, computed = _source_digest(source, root)
        if sha and sha != computed:
            raise ArenaLogError("supplied sha256 does not match the source file")
        sha = computed
    else:
        sha = _require_sha(sha)
        source = None
    recorded = {
        "sha256": sha,
        "wins": int(entry["wins"]),
        "losses": int(entry["losses"]),
        "draws": int(entry.get("draws", 0)),
    }
    if source:
        recorded["source"] = source
    for key in (
        "opponent", "league", "games", "seats", "seeds", "timeouts", "crashes",
        "invalid_actions", "notes", "test_game_ids",
    ):
        if key in entry and entry[key] is not None:
            recorded[key] = entry[key]
    if min(recorded["wins"], recorded["losses"], recorded["draws"]) < 0:
        raise ArenaLogError("test-game counts must be non-negative")
    data["test_games"].append(recorded)
    save(product, data, root)
    return recorded


def _puzzle_id(product):
    adapter = import_module(f"products.{product}.adapter")
    return adapter.ID


def _boss_fields(progress):
    raw = progress.get("raw") if isinstance(progress.get("raw"), dict) else progress
    boss = None
    if isinstance(raw, dict):
        boss = raw.get("league_boss") or raw.get("boss")
    name = score = rank = None
    if isinstance(boss, dict):
        name = boss.get("pseudo") or boss.get("name") or boss.get("nickname")
        score = boss.get("score")
        rank = boss.get("rank") or boss.get("league_rank")
    if score is None and isinstance(progress, dict):
        score = progress.get("boss_score")
    # League boss labels are arena fixtures, not player nicknames. Drop values
    # that look like private handles only when they contain whitespace emails.
    if isinstance(name, str) and ("@" in name or name.startswith("http")):
        name = None
    return name, score, rank


def import_online(product, *, request_fn=None, test_game_ids=(), submission_id=None, root=ROOT):
    """Read progress and optional completed test games. Never submit or start a game."""
    if request_fn is None:
        from factory.replay import request as request_fn
    puzzle = _puzzle_id(product)
    progress = request_fn(f"/puzzles/{puzzle}/progress")
    if not isinstance(progress, dict):
        raise ArenaLogError("progress response must be a JSON object")
    live_id = progress.get("submission_id") or progress.get("release_id")
    if submission_id is not None and live_id is not None and int(live_id) != int(submission_id):
        raise ArenaLogError(f"live submission {live_id} does not match {submission_id}")
    boss, boss_score, boss_rank = _boss_fields(progress)
    league_entry = {
        "league": progress.get("league") or progress.get("tier"),
        "rank": progress.get("league_rank", progress.get("tier_rank")),
        "league_size": progress.get("league_total", progress.get("tier_total")),
        "score": progress.get("score"),
        "boss": boss,
        "boss_score": boss_score,
        "boss_rank": boss_rank,
        "global_rank": progress.get("rank"),
        "global_size": progress.get("total"),
        "percentage": progress.get("percentage"),
        "observed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "submission_id": int(live_id) if live_id is not None else submission_id,
        "notes": "Imported from CodinGame progress; no submission was made.",
    }
    recorded = {"league": append_league(product, league_entry, root), "test_games": []}
    for game_id in test_game_ids:
        result = request_fn(f"/test-games/{int(game_id)}")
        recorded["test_games"].append(_record_test_game(product, result, root=root))
    return recorded


def _record_test_game(product, result, root=ROOT):
    if not isinstance(result, dict):
        raise ArenaLogError("test-game response must be a JSON object")
    if result.get("done") is False:
        raise ArenaLogError("test game is still running")
    scores = result.get("scores")
    if not isinstance(scores, list) or len(scores) < 2:
        raise ArenaLogError("completed test game is missing scores")
    mine, theirs = scores[0], scores[1]
    wins = int(mine > theirs)
    losses = int(mine < theirs)
    draws = int(mine == theirs)
    notes = []
    if result.get("timeout"):
        notes.append("timeout")
    entry = {
        "sha256": result.get("sha256") or ("0" * 64),
        "wins": wins,
        "losses": losses,
        "draws": draws,
        "games": 1,
        "test_game_ids": [result.get("game_id") or result.get("id")],
        "notes": "; ".join(notes) if notes else "Imported completed test-game result; no game was started.",
    }
    if not SHA256_RE.fullmatch(str(entry["sha256"])):
        entry["sha256"] = "0" * 64
        entry["notes"] += " Source digest was not present on the test-game payload."
    return append_test_games(product, entry, root)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    sub = parser.add_subparsers(dest="command", required=True)
    show = sub.add_parser("show")
    show.add_argument("product", choices=sorted(PRODUCTS))
    subm = sub.add_parser("append-submission")
    subm.add_argument("product", choices=sorted(PRODUCTS))
    subm.add_argument("--submission-id", type=int, required=True)
    subm.add_argument("--source", required=True)
    subm.add_argument("--language", required=True)
    subm.add_argument("--league", required=True)
    subm.add_argument("--date", required=True)
    subm.add_argument("--sha256")
    subm.add_argument("--channel")
    subm.add_argument("--factory-job", choices=["true", "false"])
    subm.add_argument("--independent-review", choices=["true", "false"])
    subm.add_argument("--notes")
    league = sub.add_parser("append-league")
    league.add_argument("product", choices=sorted(PRODUCTS))
    league.add_argument("--league", required=True)
    league.add_argument("--rank", type=int)
    league.add_argument("--league-size", type=int)
    league.add_argument("--score", type=float)
    league.add_argument("--boss")
    league.add_argument("--boss-score", type=float)
    league.add_argument("--boss-rank", type=int)
    league.add_argument("--global-rank", type=int)
    league.add_argument("--global-size", type=int)
    league.add_argument("--percentage", type=float)
    league.add_argument("--promoted-at")
    league.add_argument("--observed-at")
    league.add_argument("--timezone", default="CET")
    league.add_argument("--eligible", choices=["true", "false"])
    league.add_argument("--battles", type=int)
    league.add_argument("--wins", type=int)
    league.add_argument("--losses", type=int)
    league.add_argument("--draws", type=int)
    league.add_argument("--boss-wins", type=int)
    league.add_argument("--boss-losses", type=int)
    league.add_argument("--faults")
    league.add_argument("--notes")
    league.add_argument("--submission-id", type=int)
    games = sub.add_parser("append-test-games")
    games.add_argument("product", choices=sorted(PRODUCTS))
    games.add_argument("--source")
    games.add_argument("--sha256")
    games.add_argument("--wins", type=int, required=True)
    games.add_argument("--losses", type=int, required=True)
    games.add_argument("--draws", type=int, default=0)
    games.add_argument("--opponent")
    games.add_argument("--league")
    games.add_argument("--games", type=int)
    games.add_argument("--seats", type=int)
    games.add_argument("--timeouts", type=int)
    games.add_argument("--crashes", type=int)
    games.add_argument("--invalid-actions", type=int)
    games.add_argument("--notes")
    online = sub.add_parser("import", help="read progress or completed test games; never submit")
    online.add_argument("product", choices=sorted(PRODUCTS))
    online.add_argument("--online", action="store_true", required=True)
    online.add_argument("--submission-id", type=int)
    online.add_argument("--test-game", type=int, action="append", default=[])
    args = parser.parse_args(argv)
    root = args.root
    try:
        if args.command == "show":
            print(json.dumps(load(args.product, root), indent=2))
            return 0
        if args.command == "append-submission":
            entry = {
                "submission_id": args.submission_id,
                "source": args.source,
                "language": args.language,
                "league": args.league,
                "date": args.date,
                "sha256": args.sha256,
                "channel": args.channel,
                "notes": args.notes,
            }
            if args.factory_job is not None:
                entry["factory_job"] = args.factory_job == "true"
            if args.independent_review is not None:
                entry["independent_review"] = args.independent_review == "true"
            print(json.dumps(append_submission(args.product, entry, root), indent=2))
            return 0
        if args.command == "append-league":
            entry = {
                "league": args.league,
                "rank": args.rank,
                "league_size": args.league_size,
                "score": args.score,
                "boss": args.boss,
                "boss_score": args.boss_score,
                "boss_rank": args.boss_rank,
                "global_rank": args.global_rank,
                "global_size": args.global_size,
                "percentage": args.percentage,
                "promoted_at": args.promoted_at,
                "observed_at": args.observed_at,
                "timezone": args.timezone,
                "battles": args.battles,
                "wins": args.wins,
                "losses": args.losses,
                "draws": args.draws,
                "boss_wins": args.boss_wins,
                "boss_losses": args.boss_losses,
                "faults": args.faults,
                "notes": args.notes,
                "submission_id": args.submission_id,
            }
            if args.eligible is not None:
                entry["eligible"] = args.eligible == "true"
            print(json.dumps(append_league(args.product, entry, root), indent=2))
            return 0
        if args.command == "append-test-games":
            if not args.source and not args.sha256:
                raise ArenaLogError("append-test-games requires --source or --sha256")
            entry = {
                "source": args.source,
                "sha256": args.sha256,
                "wins": args.wins,
                "losses": args.losses,
                "draws": args.draws,
                "opponent": args.opponent,
                "league": args.league,
                "games": args.games,
                "seats": args.seats,
                "timeouts": args.timeouts,
                "crashes": args.crashes,
                "invalid_actions": args.invalid_actions,
                "notes": args.notes,
            }
            print(json.dumps(append_test_games(args.product, entry, root), indent=2))
            return 0
        recorded = import_online(
            args.product,
            test_game_ids=args.test_game,
            submission_id=args.submission_id,
            root=root,
        )
        print(json.dumps(recorded, indent=2))
        return 0
    except (ArenaLogError, OSError, ValueError, RuntimeError) as exc:
        print(f"Arena log failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
