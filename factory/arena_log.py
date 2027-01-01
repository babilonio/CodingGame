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
import os
from pathlib import Path
import re
import sys
import tempfile

from factory.runner import digest, path_lock
from factory.tickets import PRODUCTS, ROOT

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
LOG_NAME = "arena-log.json"
SCHEMA_VERSION = 1
ZERO_SHA = "0" * 64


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


def _require_str(value, name):
    if not isinstance(value, str) or not value.strip() or value == "None":
        raise ArenaLogError(f"{name} must be a non-empty string")
    return value


def _optional_number(value, name):
    if value is None:
        return None
    if type(value) is bool or type(value) not in (int, float):
        raise ArenaLogError(f"{name} must be numeric")
    return value


def _optional_int(value, name):
    if value is None:
        return None
    if type(value) is not int:
        raise ArenaLogError(f"{name} must be an integer")
    return value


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
    seen_ids = set()
    for entry in data["submissions"]:
        _validate_submission(entry)
        sid = entry["submission_id"]
        if sid in seen_ids:
            raise ArenaLogError(f"duplicate submission_id {sid}")
        seen_ids.add(sid)
    for entry in data["leagues"]:
        _validate_league(entry)
    for entry in data["test_games"]:
        _validate_test_games(entry)
    _reject_private(data)
    return data


def _validate_submission(entry):
    if not isinstance(entry, dict):
        raise ArenaLogError("submission entry must be an object")
    if type(entry.get("submission_id")) is not int or entry["submission_id"] <= 0:
        raise ArenaLogError("submission_id must be a positive integer")
    _require_str(entry.get("source"), "source")
    _require_sha(entry.get("sha256"))
    _require_str(entry.get("language"), "language")
    _require_str(entry.get("league"), "league")
    _require_str(entry.get("date"), "date")


def _validate_league(entry):
    if not isinstance(entry, dict):
        raise ArenaLogError("league entry must be an object")
    _require_str(entry.get("league"), "league")
    for key in ("rank", "league_size", "boss_rank", "global_rank", "global_size",
                "battles", "wins", "losses", "draws", "boss_wins", "boss_losses",
                "boss_draws", "submission_id"):
        _optional_int(entry.get(key), key)
    for key in ("score", "boss_score", "percentage"):
        _optional_number(entry.get(key), key)
    if "eligible" in entry and type(entry["eligible"]) is not bool:
        raise ArenaLogError("eligible must be boolean")
    if "league_history" in entry and not isinstance(entry["league_history"], list):
        raise ArenaLogError("league_history must be a list")


def _validate_test_games(entry):
    if not isinstance(entry, dict):
        raise ArenaLogError("test-game entry must be an object")
    _require_sha(entry.get("sha256"))
    if entry["sha256"] == ZERO_SHA:
        raise ArenaLogError("test-game sha256 must be computed from a source file")
    for key in ("wins", "losses", "draws"):
        if type(entry.get(key)) is not int or entry[key] < 0:
            raise ArenaLogError(f"{key} must be a non-negative integer")
    games = entry.get("games")
    if games is not None:
        if type(games) is not int or games < 0:
            raise ArenaLogError("games must be a non-negative integer")
        if entry["wins"] + entry["losses"] + entry["draws"] != games:
            raise ArenaLogError("wins+losses+draws must equal games")
    if "league" in entry:
        _require_str(entry.get("league"), "league")
    if "source" in entry:
        _require_str(entry.get("source"), "source")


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
    text = json.dumps(data, indent=2, allow_nan=False) + "\n"
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(text)
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise
    return path


def _with_log(product, root, mutator):
    path = log_path(product, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path_lock(path):
        data = load(product, root)
        result = mutator(data)
        save(product, data, root)
        return result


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

    def mutate(data):
        if any(row["submission_id"] == recorded["submission_id"] for row in data["submissions"]):
            raise ArenaLogError(f"duplicate submission_id {recorded['submission_id']}")
        data["submissions"].append(recorded)
        return recorded

    return _with_log(product, root, mutate)


def _league_record(entry):
    recorded = {"league": str(entry["league"])}
    for key in (
        "rank", "league_size", "score", "boss", "boss_score", "boss_rank",
        "global_rank", "global_size", "percentage", "promoted_at", "observed_at",
        "timezone", "eligible", "battles", "wins", "losses", "draws",
        "boss_wins", "boss_losses", "boss_draws", "faults", "notes",
        "submission_id", "league_history", "import_key",
    ):
        if key in entry and entry[key] is not None:
            recorded[key] = entry[key]
    _validate_league(recorded)
    return recorded


def append_league(product, entry, root=ROOT):
    recorded = _league_record(entry)

    def mutate(data):
        latest = data["leagues"][-1] if data["leagues"] else None
        if recorded.get("import_key") and latest and latest.get("import_key") == recorded["import_key"]:
            return latest
        data["leagues"].append(recorded)
        return recorded

    return _with_log(product, root, mutate)


def _test_game_record(entry, root=ROOT):
    sha = entry.get("sha256")
    source = entry.get("source")
    if source:
        source, computed = _source_digest(source, root)
        if sha and sha != computed:
            raise ArenaLogError("supplied sha256 does not match the source file")
        sha = computed
    else:
        raise ArenaLogError("test-game entries require a source file path")
    recorded = {
        "sha256": sha,
        "source": source,
        "wins": int(entry["wins"]),
        "losses": int(entry["losses"]),
        "draws": int(entry.get("draws", 0)),
    }
    for key in (
        "opponent", "league", "games", "seats", "seeds", "timeouts", "crashes",
        "invalid_actions", "notes", "test_game_ids", "import_key",
    ):
        if key in entry and entry[key] is not None:
            recorded[key] = entry[key]
    if "games" not in recorded:
        recorded["games"] = recorded["wins"] + recorded["losses"] + recorded["draws"]
    _validate_test_games(recorded)
    return recorded


def _store_test_game(data, recorded):
    if recorded.get("import_key"):
        for row in data["test_games"]:
            if row.get("import_key") != recorded["import_key"]:
                continue
            if row.get("sha256") != recorded["sha256"] or row.get("source") != recorded.get("source"):
                raise ArenaLogError(
                    "test game already imported with a different source; not saved"
                )
            return row
    data["test_games"].append(recorded)
    return recorded


def append_test_games(product, entry, root=ROOT):
    recorded = _test_game_record(entry, root)
    return _with_log(product, root, lambda data: _store_test_game(data, recorded))


def _puzzle_id(product):
    adapter = import_module(f"products.{product}.adapter")
    return adapter.ID


def _as_number(value, name):
    if value is None:
        return None
    if type(value) is bool:
        raise ArenaLogError(f"{name} must be numeric")
    if type(value) in (int, float):
        return value
    if isinstance(value, str):
        try:
            number = float(value)
        except ValueError as exc:
            raise ArenaLogError(f"{name} must be numeric") from exc
        return int(number) if number.is_integer() and "." not in value else number
    raise ArenaLogError(f"{name} must be numeric")


def _boss_fields(progress):
    raw = progress.get("raw") if isinstance(progress.get("raw"), dict) else progress
    boss = None
    if isinstance(raw, dict):
        boss = raw.get("league_boss") or raw.get("boss")
    name = score = rank = None
    if isinstance(boss, dict):
        name = boss.get("name") or boss.get("pseudo")
        score = _as_number(boss.get("score"), "boss_score") if boss.get("score") is not None else None
        rank = boss.get("rank") or boss.get("league_rank")
    if score is None and isinstance(progress, dict) and progress.get("boss_score") is not None:
        score = _as_number(progress.get("boss_score"), "boss_score")
    if isinstance(name, str) and ("@" in name or name.startswith("http")):
        name = None
    return name, score, rank


def _sanitize_history(history):
    if history is None:
        return None
    if not isinstance(history, list):
        raise ArenaLogError("league_history must be a list")
    cleaned = []
    for item in history:
        if not isinstance(item, dict) or not isinstance(item.get("league"), str):
            raise ArenaLogError("league_history entries need a league name")
        row = {"league": item["league"]}
        if isinstance(item.get("entered_at"), str):
            row["entered_at"] = item["entered_at"]
        cleaned.append(row)
    return cleaned


def _progress_entry(progress, submission_id=None):
    if not isinstance(progress, dict) or not progress:
        raise ArenaLogError("progress response must be a non-empty JSON object")
    league = progress.get("league") or progress.get("tier")
    if not isinstance(league, str) or not league.strip():
        raise ArenaLogError("progress response is missing league")
    live_id = progress.get("submission_id") or progress.get("release_id")
    if submission_id is not None and live_id is not None and int(live_id) != int(submission_id):
        raise ArenaLogError(f"live submission {live_id} does not match {submission_id}")
    boss, boss_score, boss_rank = _boss_fields(progress)
    recorded = {
        "league": league,
        "rank": progress.get("league_rank", progress.get("tier_rank")),
        "league_size": progress.get("league_total", progress.get("tier_total")),
        "score": _as_number(progress.get("score"), "score") if progress.get("score") is not None else None,
        "boss": boss,
        "boss_score": boss_score,
        "boss_rank": boss_rank,
        "global_rank": progress.get("rank"),
        "global_size": progress.get("total"),
        "percentage": _as_number(progress.get("percentage"), "percentage")
        if progress.get("percentage") is not None else None,
        "eligible": progress.get("eligible_for_promotion", progress.get("eligible")),
        "league_history": _sanitize_history(progress.get("league_history")),
        "observed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "submission_id": int(live_id) if live_id is not None else submission_id,
        "notes": "Imported from CodinGame progress; no submission was made.",
    }
    key_parts = [
        recorded.get("submission_id"), recorded["league"], recorded.get("rank"),
        recorded.get("league_size"), recorded.get("score"), recorded.get("boss_score"),
        recorded.get("global_rank"), recorded.get("percentage"), recorded.get("eligible"),
    ]
    recorded["import_key"] = digest(json.dumps(key_parts, separators=(",", ":")).encode())
    return recorded


def _our_agent(agents):
    if not isinstance(agents, list) or not agents:
        raise ArenaLogError("test-game log is missing agents")
    ours = [agent for agent in agents if isinstance(agent, dict) and agent.get("me") is True]
    if len(ours) != 1 or type(ours[0].get("index")) is not int:
        raise ArenaLogError("test-game log must identify exactly one own agent")
    return ours[0]


def _numeric_scores(scores, seat):
    if not isinstance(scores, list) or seat >= len(scores):
        raise ArenaLogError("completed test game is missing scores")
    if any(type(score) not in (int, float) for score in scores):
        raise ArenaLogError("test-game scores must be numeric")
    return scores


def _failing_seats(log):
    seats = set()
    scores = log.get("scores")
    if isinstance(scores, list):
        for index, score in enumerate(scores):
            if score == -1:
                seats.add(index)
    for frame in log.get("frames") or []:
        if not isinstance(frame, dict):
            continue
        if frame.get("error") or frame.get("timeout"):
            if type(frame.get("agent")) is int:
                seats.add(frame["agent"])
    fail_cause = log.get("fail_cause")
    if isinstance(fail_cause, dict):
        agent = fail_cause.get("agent", fail_cause.get("index"))
        if type(agent) is int:
            seats.add(agent)
    return seats


def _outcome_from_log(log):
    agents = log.get("agents")
    ours = _our_agent(agents)
    seat = ours["index"]
    scores = log.get("scores")
    ranking = log.get("ranking")
    if "fail_cause" in log:
        failing = _failing_seats(log)
        if not failing:
            raise ArenaLogError("test game fail_cause could not be attributed to an agent")
        we_failed = seat in failing
        others_failed = any(index != seat for index in failing)
        if we_failed and others_failed:
            return 0, 0, 1, seat, agents
        if we_failed:
            return 0, 1, 0, seat, agents
        return 1, 0, 0, seat, agents
    if isinstance(scores, list) and seat < len(scores):
        scores = _numeric_scores(scores, seat)
        mine = scores[seat]
        best = max(scores)
        tied = scores.count(best) > 1
        if mine == best:
            return int(not tied), 0, int(tied), seat, agents
        return 0, 1, 0, seat, agents
    if isinstance(ranking, list) and ranking and all(type(item) is int for item in ranking):
        if seat not in ranking:
            raise ArenaLogError("own seat is missing from ranking")
        return int(ranking.index(seat) == 0), int(ranking.index(seat) != 0), 0, seat, agents
    raise ArenaLogError("completed test game is missing scores and ranking")


def _opponent_label(agents, seat, *, boss_id=None, boss_name=None):
    others = [agent for agent in agents if isinstance(agent, dict) and agent.get("index") != seat]
    if not others:
        return "Opponent"
    other = others[0]
    agent_id = other.get("agent_id")
    if type(agent_id) is int and boss_id is not None and agent_id == boss_id:
        return boss_name or "Boss"
    if agent_id == -2:
        return "default bot"
    if agent_id == -1:
        return "tested code"
    if type(agent_id) is int:
        return str(agent_id)
    return "Opponent"


def _game_league(result, log, fallback=None):
    for value in (log.get("league"), result.get("league"), fallback):
        if isinstance(value, str) and value.strip() and value != "None":
            return value
    return "unknown"


def _parse_test_game(result, *, source, league=None, boss_id=None, boss_name=None, root=ROOT):
    if not isinstance(result, dict):
        raise ArenaLogError("test-game response must be a JSON object")
    status = result.get("status")
    if status in ("running", "pending"):
        raise ArenaLogError("test game is still running")
    if status == "failed":
        raise ArenaLogError(result.get("failure") or "test game failed")
    if status != "done":
        raise ArenaLogError("test-game response is missing done status")
    log = result.get("log")
    if not isinstance(log, dict):
        raise ArenaLogError("completed test game is missing log")
    wins, losses, draws, seat, agents = _outcome_from_log(log)
    notes = []
    if log.get("fail_cause"):
        notes.append(str(log["fail_cause"]))
    game_id = log.get("game_id") or result.get("test_game_id")
    source_rel, sha = _source_digest(source, root)
    return {
        "source": source_rel,
        "sha256": sha,
        "wins": wins,
        "losses": losses,
        "draws": draws,
        "games": 1,
        "opponent": _opponent_label(agents, seat, boss_id=boss_id, boss_name=boss_name),
        "league": _game_league(result, log, league),
        "test_game_ids": [game_id],
        "import_key": f"test-game:{result.get('test_game_id') or game_id}",
        "notes": "; ".join(notes) if notes else "Imported completed test-game result; no game was started.",
    }


def import_online(product, *, request_fn=None, test_game_ids=(), submission_id=None,
                  source=None, league=None, root=ROOT):
    """Read progress and optional completed test games. Never submit or start a game."""
    if request_fn is None:
        from factory.replay import request as request_fn
    if test_game_ids and not source:
        raise ArenaLogError("online test-game import requires --source")
    puzzle = _puzzle_id(product)
    progress = request_fn(f"/puzzles/{puzzle}/progress")
    league_entry = _progress_entry(progress, submission_id)
    boss = progress.get("league_boss") if isinstance(progress, dict) else None
    boss_id = boss.get("agent_id") if isinstance(boss, dict) else None
    boss_name = league_entry.get("boss")
    parsed_games = []
    for game_id in test_game_ids:
        result = request_fn(f"/test-games/{int(game_id)}")
        parsed_games.append(_parse_test_game(
            result, source=source, league=league, boss_id=boss_id,
            boss_name=boss_name, root=root))
    recorded_league = _league_record(league_entry)

    def mutate(data):
        latest = data["leagues"][-1] if data["leagues"] else None
        if not (recorded_league.get("import_key") and latest
                and latest.get("import_key") == recorded_league.get("import_key")):
            data["leagues"].append(recorded_league)
        recorded_games = []
        for entry in parsed_games:
            recorded_games.append(_store_test_game(data, _test_game_record(entry, root)))
        return {"league": recorded_league, "test_games": recorded_games}

    return _with_log(product, root, mutate)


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
    games.add_argument("--source", required=True)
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
    online.add_argument("--source")
    online.add_argument("--league")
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
            source=args.source,
            league=args.league,
            root=root,
        )
        print(json.dumps(recorded, indent=2))
        return 0
    except (ArenaLogError, OSError, ValueError, RuntimeError) as exc:
        print(f"Arena log failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
