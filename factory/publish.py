"""Automated publishing, redaction and repository hygiene checks (Phase 3.3e).

Dependency-free helper for exporting ticket histories, sanitizing paired
evaluation artifacts, snapshotting settled arena rankings, and blocking
private paths, raw logs, opponent nicknames or live credentials from Git.
Run `python3 -m factory.publish --help`.
"""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from factory import job as job_mod, replay, tickets
from factory.portal import server as portal_server
from factory.runner import digest, path_lock

ROOT = Path(__file__).resolve().parents[1]
EVENT_COLS = ("seq", "ticket", "time", "action", "state", "actor", "owner", "note", "run", "sha")
HOME_PATH_RE = re.compile(r"(?:/home/|/Users/)[A-Za-z0-9._-]+|C:\\+Users\\+[A-Za-z0-9._-]+")
BEARER_TOKEN_RE = re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{8,}")
RAW_LOG_KEY_RE = re.compile(r'"(?:frames|stdout|stderr|log)"\s*:')
PUBLISHED_JSON_RE = re.compile(r"^products/.+\.json$")
ARENA_JSON_RE = re.compile(r"^products/[^/]+/history/arena\.json$")
PAIRED_OR_PLAN_RE = re.compile(r"^products/[^/]+/experiments/.+\.(?:paired|plan)\.json$")
FORBIDDEN_JSON_KEYS = frozenset({"frames", "stdout", "stderr", "nickname", "log"})
FORBIDDEN_METRIC_KEYS = frozenset({"nickname", "opponent", "frames", "stdout", "stderr", "log"})
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SQLITE_MAGIC = b"SQLite format 3\x00"
FORBIDDEN_SUFFIXES = (
    ".sqlite3",
    ".sqlite3-wal",
    ".sqlite3-shm",
    ".sqlite3-journal",
    ".sqlite-journal",
    ".db-journal",
)
TOKEN_FILES = ("token", "play-token", "submit-token")


class HygieneError(ValueError):
    """Published artifact or staged file violated privacy, redaction or safety rules."""


def _atomic_write_json(path, payload):
    return _atomic_write_text(path, json.dumps(payload, indent=2, allow_nan=False) + "\n")


def _atomic_write_text(path, text):
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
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
    return text


def _load_live_secrets():
    base = Path.home() / ".config" / "codingame"
    secrets = []
    for name in TOKEN_FILES:
        path = base / name
        if path.is_file():
            try:
                value = path.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if len(value) >= 8:
                secrets.append(value)
    return secrets


def _rel_posix(path, repo_root):
    root = Path(repo_root).resolve()
    p = Path(path)
    if p.is_absolute():
        try:
            return p.resolve().relative_to(root).as_posix()
        except ValueError:
            return p.as_posix()
    return p.as_posix().lstrip("./")


def _check_path_rule(rel):
    if rel.startswith("runs/") or rel.startswith("build/"):
        return f"{rel}: forbidden generated directory"
    if rel.endswith(FORBIDDEN_SUFFIXES):
        return f"{rel}: forbidden SQLite database file"
    return None


def _walk_json_hygiene(rel, node, *, secrets, forbidden_names, issues):
    if isinstance(node, dict):
        for key, val in node.items():
            if key in FORBIDDEN_JSON_KEYS:
                issues.append(f"{rel}: contains forbidden JSON key {key!r}")
            if isinstance(key, str):
                _walk_json_hygiene(rel, key, secrets=secrets, forbidden_names=forbidden_names, issues=issues)
            _walk_json_hygiene(rel, val, secrets=secrets, forbidden_names=forbidden_names, issues=issues)
    elif isinstance(node, list):
        for item in node:
            _walk_json_hygiene(rel, item, secrets=secrets, forbidden_names=forbidden_names, issues=issues)
    elif isinstance(node, str):
        if HOME_PATH_RE.search(node):
            issues.append(f"{rel}: contains absolute user-home path in JSON string")
        if BEARER_TOKEN_RE.search(node):
            issues.append(f"{rel}: contains auth-header token in JSON string")
        if RAW_LOG_KEY_RE.search(node):
            issues.append(f"{rel}: contains serialized replay field in JSON string")
        for secret in secrets:
            if secret in node:
                issues.append(f"{rel}: contains live credential in JSON string")
                break
        for name in forbidden_names:
            if name and name in node:
                issues.append(f"{rel}: contains forbidden opponent name in JSON string")
                break


def _check_json_hygiene(rel, text, *, secrets, forbidden_names):
    issues = []

    def _no_dups(pairs):
        obj = {}
        for key, val in pairs:
            if key in obj:
                issues.append(f"{rel}: contains duplicate JSON key")
            obj[key] = val
        return obj

    try:
        data = json.loads(text, object_pairs_hook=_no_dups)
    except ValueError:
        return [f"{rel}: invalid published JSON"]
    _walk_json_hygiene(rel, data, secrets=secrets, forbidden_names=forbidden_names, issues=issues)
    if ARENA_JSON_RE.match(rel):
        games = data.get("games") if isinstance(data, dict) else None
        if not isinstance(games, list) or any(
            not isinstance(g, dict) or g.get("opponent") != "Opponent" for g in games
        ):
            issues.append(f"{rel}: arena snapshot contains non-anonymized opponent")
    if PAIRED_OR_PLAN_RE.match(rel):
        pairs = data.get("pairs") if isinstance(data, dict) else None
        if not isinstance(pairs, list):
            issues.append(f"{rel}: paired/plan artifact contains non-integer opponent")
        else:
            for p in pairs:
                try:
                    replay.pair_opponents(p)
                except ValueError:
                    issues.append(f"{rel}: paired/plan artifact contains non-integer opponent")
                    break
    # Deduplicate while preserving order.
    return list(dict.fromkeys(issues))


def _check_text_hygiene(rel, text, *, secrets, forbidden_names):
    issues = []
    if HOME_PATH_RE.search(text):
        issues.append(f"{rel}: contains absolute user-home path")
    if BEARER_TOKEN_RE.search(text):
        issues.append(f"{rel}: contains auth-header token")
    for secret in secrets:
        if secret in text:
            issues.append(f"{rel}: contains live credential")
            break
    if PUBLISHED_JSON_RE.match(rel):
        if RAW_LOG_KEY_RE.search(text):
            issues.append(f"{rel}: contains raw replay field")
        issues.extend(_check_json_hygiene(rel, text, secrets=secrets, forbidden_names=forbidden_names))
    for name in forbidden_names:
        if name and name in text:
            issues.append(f"{rel}: contains forbidden opponent name")
            break
    return list(dict.fromkeys(issues))


def check_hygiene(paths=None, *, staged=False, repo_root=ROOT, forbidden_names=()):
    """Verify paths and contents against private-artifact and secret leakage rules."""
    root = Path(repo_root).resolve()
    secrets = _load_live_secrets()
    names = tuple(n for n in forbidden_names if isinstance(n, str) and n)
    entries = []
    if staged:
        listed = subprocess.check_output(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"],
            cwd=root,
        )
        for raw in listed.split(b"\0"):
            if not raw:
                continue
            rel = raw.decode("utf-8")
            blob = subprocess.check_output(["git", "show", f":{rel}"], cwd=root)
            entries.append((rel, blob))
    elif paths is not None:
        for item in paths:
            p = Path(item)
            full = p if p.is_absolute() else root / p
            rel = _rel_posix(full, root)
            entries.append((rel, full.read_bytes() if full.is_file() else b""))
    else:
        listed = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
        for raw in listed.split(b"\0"):
            if not raw:
                continue
            rel = raw.decode("utf-8")
            full = root / rel
            if full.is_file():
                entries.append((rel, full.read_bytes()))

    issues = []
    for rel, blob in entries:
        path_issue = _check_path_rule(rel)
        if path_issue:
            issues.append(path_issue)
            continue
        if blob.startswith(SQLITE_MAGIC):
            issues.append(f"{rel}: forbidden SQLite database file")
            continue
        if PUBLISHED_JSON_RE.match(rel):
            if b"\x00" in blob:
                issues.append(f"{rel}: published JSON must be valid UTF-8")
                continue
            try:
                text = blob.decode("utf-8")
            except UnicodeDecodeError:
                issues.append(f"{rel}: published JSON must be valid UTF-8")
                continue
            issues.extend(_check_text_hygiene(rel, text, secrets=secrets, forbidden_names=names))
            continue
        if b"\x00" in blob:
            # Skip binary blobs after checking secret bytes.
            for secret in secrets:
                if secret.encode("utf-8") in blob:
                    issues.append(f"{rel}: contains live credential")
                    break
            continue
        text = blob.decode("utf-8", errors="ignore")
        issues.extend(_check_text_hygiene(rel, text, secrets=secrets, forbidden_names=names))
    if issues:
        raise HygieneError("Hygiene check failed:\n- " + "\n- ".join(issues))
    return {"checked": len(entries), "issues": []}


def _snapshot_summary(queue, product):
    return {
        row["id"]: (row["state"], row["owner"], row["version"])
        for row in queue.snapshot(product)
    }


def _verify_restore(product, exported, expected, repo_root):
    root = Path(repo_root).resolve()
    source_path = root / "products" / product / "tickets.json"
    if not source_path.is_file():
        raise HygieneError(f"Missing ticket seed file {source_path}")
    specs = json.loads(source_path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="cg-restore-") as tmpdir:
        tmp_db = Path(tmpdir) / "tickets.sqlite3"
        queue = tickets.Queue(tmp_db, products=())
        queue.products = frozenset({product})
        history = {k: list(v) for k, v in exported.items()}
        seeds = []
        for spec in specs:
            item = tickets.validate(spec)
            events = history.pop(item["id"], None)
            seeds.append((product, item, events))
        if history:
            raise HygieneError(f"Export contains unknown tickets: {sorted(history)}")
        with queue.transaction() as db:
            for prod, item, events in sorted(
                seeds, key=lambda row: row[2][0]["seq"] if row[2] else float("inf")
            ):
                queue._create(db, prod, item, "factory", seed=True, events=events)
        restored = _snapshot_summary(queue, product)
    if restored != expected:
        raise HygieneError(
            f"Ticket restore mismatch for {product}: expected {expected}, restored {restored}"
        )


def _check_catalog(db, product, root):
    try:
        tickets.validate_catalog(db, product, root)
    except ValueError as exc:
        raise HygieneError(str(exc)) from exc


def _publication_record(db_path, job_id, root):
    with tickets.read_only(db_path) as db:
        row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            raise HygieneError(f"Unknown job {job_id}")
        record = job_mod.JobStore._decode(row)
        _check_catalog(db, record["product"], root)
        return record


def export_tickets(product, *, db_path=tickets.DATABASE, out_path=None, repo_root=ROOT):
    """Export product ticket history in ascending global seq and verify clean SQLite restore."""
    if product not in tickets.PRODUCTS:
        raise HygieneError(f"Unknown product: {product}")
    root = Path(repo_root).resolve()
    dest = Path(out_path) if out_path is not None else root / "products" / product / "history" / "tickets.json"
    exported = {}
    with tickets.read_only(db_path) as db:
        _check_catalog(db, product, root)
        expected = {
            row["id"]: (row["state"], row["owner"], row["version"])
            for row in tickets.Queue._rows(db, product=product)
        }
        rows = db.execute(
            """SELECT e.seq, e.ticket, e.time, e.action, e.state, e.actor, e.owner, e.note, e.run, e.sha
               FROM events e JOIN tickets t ON t.id = e.ticket
               WHERE t.product = ? ORDER BY e.seq ASC""",
            (product,),
        ).fetchall()
    for row in rows:
        item = {col: row[col] for col in EVENT_COLS}
        exported.setdefault(item["ticket"], []).append(item)
    _verify_restore(product, exported, expected, root)
    rel = _rel_posix(dest, root)
    text = json.dumps(exported, indent=2, allow_nan=False) + "\n"
    issues = _check_text_hygiene(rel, text, secrets=_load_live_secrets(), forbidden_names=())
    if issues:
        raise HygieneError("Exported ticket history failed hygiene:\n- " + "\n- ".join(issues))
    _atomic_write_json(dest, exported)
    return {"path": str(dest), "tickets": len(exported), "events": len(rows), "restored": True}


def _sanitize_side(side, *, expected_players=2):
    if not isinstance(side, dict):
        raise HygieneError("Paired report side entry must be an object")
    gid = side.get("game_id")
    if type(gid) is not int or gid <= 0:
        raise HygieneError("Paired report side entry has invalid game_id")
    result = side.get("result")
    if result not in ("won", "lost", "draw"):
        raise HygieneError("Paired report side entry has invalid result")
    scores = side.get("scores")
    if (
        not isinstance(scores, list)
        or len(scores) != expected_players
        or any(type(v) not in (int, float) for v in scores)
    ):
        raise HygieneError("Paired report side entry has invalid scores")
    turns = side.get("turns")
    if type(turns) is not int or turns <= 0:
        raise HygieneError("Paired report side entry has invalid turns")
    sha = side.get("report_sha256")
    if not isinstance(sha, str) or not SHA256_RE.match(sha):
        raise HygieneError("Paired report side entry has invalid report_sha256")
    out = {
        "game_id": gid,
        "result": result,
        "scores": list(scores),
        "turns": turns,
        "report_sha256": sha,
    }
    if "metrics" in side:
        metrics = side["metrics"]
        if not isinstance(metrics, dict):
            raise HygieneError("Paired report metrics must be a flat object")
        clean_metrics = {}
        for key, val in metrics.items():
            if not isinstance(key, str) or key in FORBIDDEN_METRIC_KEYS:
                raise HygieneError("Paired report contains forbidden metric key")
            if type(val) not in (bool, int, float, str):
                raise HygieneError("Paired report metric value must be a scalar")
            clean_metrics[key] = val
        out["metrics"] = clean_metrics
    return out


def paired_artifacts(plan, report, ticket_id, prod_name):
    """Derive both public documents without writing files or reading credentials."""
    if report.get("verdict") not in ("PASS", "FAIL", "INCONCLUSIVE"):
        raise HygieneError("Paired report has invalid verdict")
    policy = report.get("policy")
    if not isinstance(policy, dict):
        raise HygieneError("Paired report is missing policy object")
    for key in ("rules", "baseline_sha256", "candidate_sha256", "min_pairs", "min_gain"):
        if policy.get(key) != plan.get(key):
            raise HygieneError(f"Paired report policy mismatch on {key!r}")
    plan_pairs = plan.get("pairs")
    report_pairs = report.get("pairs")
    if not isinstance(plan_pairs, list) or not isinstance(report_pairs, list):
        raise HygieneError("Paired plan or report is missing pairs list")
    if len(plan_pairs) != len(report_pairs):
        raise HygieneError("Paired plan and report pair counts do not match")

    clean_pairs = []
    for plan_pair, row in zip(plan_pairs, report_pairs, strict=True):
        if not isinstance(plan_pair, dict) or not isinstance(row, dict):
            raise HygieneError("Paired plan/report entry must be an object")
        for key in ("game_id", "options", "seat"):
            if plan_pair.get(key) != row.get(key):
                raise HygieneError(f"Paired plan/report mismatch on {key!r}")
        if (
            ("opponent" in plan_pair) != ("opponent" in row)
            or ("opponents" in plan_pair) != ("opponents" in row)
            or plan_pair.get("opponent") != row.get("opponent")
            or plan_pair.get("opponents") != row.get("opponents")
        ):
            raise HygieneError("Paired plan/report mismatch on opponent specification")
        if plan_pair.get("expected_options") != row.get("expected_options"):
            raise HygieneError("Paired plan/report mismatch on 'expected_options'")
        if "expected_options" in plan_pair and (
            not isinstance(plan_pair["expected_options"], str)
            or not plan_pair["expected_options"].strip()
        ):
            raise HygieneError("Paired plan expected_options must be a non-empty string")
        try:
            opps = replay.pair_opponents(row)
        except ValueError as exc:
            raise HygieneError("Paired pair opponent must be a numeric agent ID") from exc
        if type(row.get("game_id")) is not int or row["game_id"] <= 0:
            raise HygieneError("Paired pair has invalid game_id")
        if type(row.get("seat")) is not int or not 0 <= row["seat"] <= len(opps):
            raise HygieneError("Paired pair has invalid seat")
        entry = {
            "game_id": row["game_id"],
            "options": row["options"],
            "seat": row["seat"],
        }
        if "opponent" in row:
            entry["opponent"] = row["opponent"]
        else:
            entry["opponents"] = list(row["opponents"])
        if plan_pair.get("mode"):
            entry["mode"] = plan_pair["mode"]
        if "expected_options" in plan_pair:
            entry["expected_options"] = plan_pair["expected_options"]
        for role in ("baseline", "candidate"):
            if role in row and row[role] is not None:
                entry[role] = _sanitize_side(row[role], expected_players=len(opps) + 1)
        if "gain" in row:
            entry["gain"] = row["gain"]
        clean_pairs.append(entry)

    clean_paired = {
        "verdict": report["verdict"],
        "reasons": list(report.get("reasons", [])),
        "pairs": clean_pairs,
        "complete": report.get("complete"),
        "improved": report.get("improved"),
        "unchanged": report.get("unchanged"),
        "worsened": report.get("worsened"),
        "mean_gain": report.get("mean_gain"),
        "policy": dict(report.get("policy", {})),
    }

    clean_plan_pairs = []
    for index, pair in enumerate(plan_pairs):
        gid = pair["game_id"]
        try:
            pair_opps = replay.pair_opponents(pair)
        except ValueError as exc:
            raise HygieneError("Paired pair opponent must be a numeric agent ID") from exc
        entry = {
            "game_id": gid,
            "options": pair["options"],
            "seat": pair["seat"],
        }
        if "opponent" in pair:
            entry["opponent"] = pair["opponent"]
        else:
            entry["opponents"] = list(pair["opponents"])
        entry["scores"] = pair.get("scores", [0.0] * (len(pair_opps) + 1))
        if pair.get("mode"):
            entry["mode"] = pair["mode"]
        if "expected_options" in pair:
            if not isinstance(pair["expected_options"], str) or not pair["expected_options"].strip():
                raise HygieneError("Paired plan expected_options must be a non-empty string")
            entry["expected_options"] = pair["expected_options"]
        entry["baseline"] = f"runs/{prod_name}/{ticket_id}/{gid}-baseline.json"
        entry["candidate"] = f"runs/{prod_name}/{ticket_id}/{gid}-candidate.json"
        entry["order"] = (
            list(pair["order"])
            if isinstance(pair.get("order"), list)
            else (["baseline", "candidate"] if index % 2 == 0 else ["candidate", "baseline"])
        )
        clean_plan_pairs.append(entry)

    clean_plan = {
        "rules": plan.get("rules"),
        "baseline_sha256": plan.get("baseline_sha256"),
        "candidate_sha256": plan.get("candidate_sha256"),
        "min_pairs": plan.get("min_pairs"),
        "min_gain": plan.get("min_gain"),
        "pairs": clean_plan_pairs,
    }

    return clean_paired, clean_plan


def _sanitize_paired_objects(
    product_mod,
    plan,
    report,
    *,
    ticket_id,
    out_paired,
    out_plan,
    product=None,
    repo_root=ROOT,
):
    """Write redacted paired evaluation and relative plan files from already-loaded objects."""
    root = Path(repo_root).resolve()
    prod_name = product or product_mod.RUNS.name
    clean_paired, clean_plan = paired_artifacts(plan, report, ticket_id, prod_name)
    secrets = _load_live_secrets()
    for dest, payload in ((out_paired, clean_paired), (out_plan, clean_plan)):
        rel = _rel_posix(dest, root)
        text = json.dumps(payload, indent=2, allow_nan=False) + "\n"
        issues = _check_text_hygiene(rel, text, secrets=secrets, forbidden_names=())
        if issues:
            raise HygieneError("Sanitized paired artifact failed hygiene:\n- " + "\n- ".join(issues))
    _atomic_write_json(out_paired, clean_paired)
    _atomic_write_json(out_plan, clean_plan)
    return {
        "paired_path": str(out_paired),
        "plan_path": str(out_plan),
        "pairs": len(clean_paired["pairs"]),
        "verdict": clean_paired["verdict"],
    }


def sanitize_paired(
    product_mod,
    plan_path,
    paired_report_path,
    *,
    ticket_id,
    out_paired,
    out_plan,
    product=None,
    repo_root=ROOT,
):
    """Write redacted paired evaluation and relative plan files matching published schema."""
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    report = json.loads(Path(paired_report_path).read_text(encoding="utf-8"))
    return _sanitize_paired_objects(
        product_mod,
        plan,
        report,
        ticket_id=ticket_id,
        out_paired=out_paired,
        out_plan=out_plan,
        product=product,
        repo_root=repo_root,
    )


def snapshot_arena(
    product,
    *,
    out_path=None,
    fetch=None,
    anonymize=True,
    allow_in_progress=False,
    repo_root=ROOT,
):
    """Fetch, optionally anonymize, and safely store the product arena snapshot."""
    if product not in portal_server.PRODUCTS:
        raise HygieneError(f"Unknown product: {product}")
    root = Path(repo_root).resolve()
    dest = Path(out_path) if out_path is not None else root / "products" / product / "history" / "arena.json"
    snap = portal_server.arena_snapshot(product, reader=fetch)
    if anonymize:
        for game in snap.get("games", []):
            game["opponent"] = "Opponent"
        if not all(g.get("opponent") == "Opponent" for g in snap.get("games", [])):
            raise HygieneError("Arena snapshot anonymization invariant failed")
    rel = _rel_posix(dest, root)
    text = json.dumps(snap, indent=2, allow_nan=False) + "\n"
    issues = _check_text_hygiene(rel, text, secrets=_load_live_secrets(), forbidden_names=())
    if issues:
        raise HygieneError("Arena snapshot failed hygiene:\n- " + "\n- ".join(issues))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with path_lock(dest):
        if dest.is_file():
            existing = json.loads(dest.read_text(encoding="utf-8"))
            old_sid = existing.get("submission_id")
            new_sid = snap.get("submission_id")
            if type(old_sid) is int and type(new_sid) is int and new_sid < old_sid:
                raise HygieneError(
                    f"Refusing to overwrite submission {old_sid} arena snapshot with older {new_sid}"
                )
            if (
                existing.get("in_progress") is False
                and snap.get("in_progress") is True
                and not allow_in_progress
            ):
                raise HygieneError(
                    "Refusing to overwrite settled arena snapshot with in-progress snapshot"
                )
        _atomic_write_json(dest, snap)
    return {
        "path": str(dest),
        "submission_id": snap.get("submission_id"),
        "league": snap.get("league"),
        "league_rank": snap.get("league_rank"),
        "league_total": snap.get("league_total"),
        "score": snap.get("score"),
        "boss": snap.get("boss"),
        "in_progress": snap.get("in_progress"),
        "percentage": snap.get("percentage"),
        "games": len(snap.get("games", [])),
        "anonymized": anonymize,
    }


def publish_job(
    job_id,
    *,
    db_path=tickets.DATABASE,
    repo_root=ROOT,
    include_arena=False,
    allow_in_progress=False,
    fetch_arena=None,
):
    """Publish redacted paired/gate-bundle evaluation artifacts and verified ticket history for a job."""
    root = Path(repo_root).resolve()
    record = _publication_record(db_path, job_id, root)
    product = record["product"]
    ticket_id = record["ticket_id"]
    art = record["artifacts"]
    ev = art.get("paired_evaluation")
    has_paired = isinstance(ev, dict) and bool(ev.get("manifest")) and bool(ev.get("report"))
    gate_manifest = art.get("gate_manifest")
    has_gates = isinstance(gate_manifest, dict)
    if not has_paired and not has_gates:
        raise HygieneError(f"Job {job_id} has no paired_evaluation or gate_manifest artifacts to publish")
    exp_dir = root / "products" / product / "experiments"
    result = {"job_id": job_id, "ticket": ticket_id}

    if has_paired:
        manifest_raw = Path(ev["manifest"]).read_bytes()
        manifest_sha = digest(manifest_raw)
        if ev.get("manifest_sha256") != manifest_sha:
            raise HygieneError("Paired manifest digest does not match job evaluation record")
        report_raw = Path(ev["report"]).read_bytes()
        report_sha = digest(report_raw)
        if not ev.get("report_sha256") or ev["report_sha256"] != report_sha:
            raise HygieneError("Paired report digest does not match job evaluation record")
        manifest_data = json.loads(manifest_raw)
        report_data = json.loads(report_raw)
        if report_data.get("manifest_sha256") != ev.get("manifest_sha256"):
            raise HygieneError("Paired report manifest_sha256 does not match job evaluation record")
        if report_data.get("verdict") != ev.get("verdict"):
            raise HygieneError("Paired report verdict does not match job evaluation record")
        if report_data.get("complete") != ev.get("complete"):
            raise HygieneError("Paired report completeness does not match job evaluation record")
        if report_data.get("mean_gain") != ev.get("mean_gain"):
            raise HygieneError("Paired report mean_gain does not match job evaluation record")
        if (report_data.get("policy") or {}).get("rules") != ev.get("rules"):
            raise HygieneError("Paired report rules do not match job evaluation record")
        if ev.get("candidate_sha256") != art.get("candidate_source_sha256"):
            raise HygieneError("Paired evaluation candidate digest does not match frozen candidate")
        preplay = art.get("preplay_plan")
        if isinstance(preplay, dict):
            if ev.get("preplay_cohort_sha256") != preplay.get("cohort_sha256"):
                raise HygieneError("Paired evaluation preplay cohort does not match recorded freeze")
            if job_mod._cohort_digest(manifest_data) != preplay.get("cohort_sha256"):
                raise HygieneError("Paired manifest cohort does not match recorded pre-play freeze")
        prod_mod = job_mod.load_product(product)
        result["paired"] = _sanitize_paired_objects(
            prod_mod,
            manifest_data,
            report_data,
            ticket_id=ticket_id,
            out_paired=exp_dir / f"{ticket_id}.paired.json",
            out_plan=exp_dir / f"{ticket_id}.plan.json",
            product=product,
            repo_root=root,
        )

    if has_gates:
        try:
            normalized_manifest = job_mod._validate_gate_manifest(gate_manifest)
        except ValueError as exc:
            raise HygieneError(f"Invalid gate manifest on job {job_id}: {exc}") from exc
        expected_manifest_sha = job_mod._gate_manifest_digest(normalized_manifest)
        if art.get("gate_manifest_sha256") != expected_manifest_sha:
            raise HygieneError("Gate manifest digest does not match job record")
        raw_results = art.get("gate_results") or {}
        clean_results = {}
        for gid, rec in sorted(raw_results.items()):
            if not isinstance(rec, dict):
                raise HygieneError(f"Malformed gate result record for {gid!r}")
            rep_path = rec.get("report_path")
            rep_sha = rec.get("report_sha256")
            if rep_path:
                rp = Path(rep_path)
                if not rp.is_file() or digest(rp.read_bytes()) != rep_sha:
                    raise HygieneError(f"Gate {gid!r} report missing or digest mismatch")
            clean_results[gid] = {
                "gate_id": rec.get("gate_id", gid),
                "kind": rec.get("kind"),
                "verdict": rec.get("verdict"),
                "candidate_source_sha256": rec.get("candidate_source_sha256"),
                "candidate_binary_sha256": rec.get("candidate_binary_sha256"),
                "env_fingerprint": rec.get("env_fingerprint"),
                "gate_manifest_sha256": rec.get("gate_manifest_sha256"),
                "config_sha256": rec.get("config_sha256"),
                "report_sha256": rep_sha,
                "recorded_by": rec.get("recorded_by"),
                "recorded_at": rec.get("recorded_at"),
                "metadata": rec.get("metadata") or {},
            }
        raw_rev = art.get("review")
        clean_review = None
        if isinstance(raw_rev, dict):
            clean_review = {
                "reviewer": raw_rev.get("reviewer"),
                "verdict": raw_rev.get("verdict"),
                "note": raw_rev.get("note"),
                "time": raw_rev.get("time"),
                "candidate_source_sha256": raw_rev.get("candidate_source_sha256"),
                "candidate_binary_sha256": raw_rev.get("candidate_binary_sha256"),
                "gate_manifest_sha256": raw_rev.get("gate_manifest_sha256"),
                "gate_result_digests": raw_rev.get("gate_result_digests"),
                "paired_manifest_sha256": raw_rev.get("paired_manifest_sha256"),
                "paired_cohort_sha256": raw_rev.get("paired_cohort_sha256"),
                "rules": raw_rev.get("rules"),
            }
        clean_gates = {
            "ticket_id": ticket_id,
            "job_id": job_id,
            "product": product,
            "candidate_source_sha256": art.get("candidate_source_sha256"),
            "candidate_binary_sha256": art.get("candidate_binary_sha256"),
            "gate_manifest": normalized_manifest,
            "gate_manifest_sha256": expected_manifest_sha,
            "gate_results": clean_results,
            "review": clean_review,
        }
        out_gates = exp_dir / f"{ticket_id}.gates.json"
        rel = _rel_posix(out_gates, root)
        text = json.dumps(clean_gates, indent=2, allow_nan=False) + "\n"
        issues = _check_text_hygiene(rel, text, secrets=_load_live_secrets(), forbidden_names=())
        if issues:
            raise HygieneError("Sanitized gate bundle artifact failed hygiene:\n- " + "\n- ".join(issues))
        _atomic_write_json(out_gates, clean_gates)
        result["gates"] = {
            "path": str(out_gates),
            "gate_manifest_sha256": expected_manifest_sha,
            "recorded_gates": len(clean_results),
        }

    result["tickets"] = export_tickets(product, db_path=db_path, repo_root=root)
    if include_arena:
        result["arena"] = snapshot_arena(
            product, fetch=fetch_arena, allow_in_progress=allow_in_progress, repo_root=root
        )
    return result


def _parse_options_map(options_text):
    out = {}
    if not isinstance(options_text, str):
        return out
    for line in options_text.splitlines():
        if "=" in line:
            key, val = line.split("=", 1)
            out[key.strip()] = val.strip()
    return out


def _pair_wdl(rows, role):
    results = [(row.get(role) or {}).get("result") for row in rows]
    return [results.count("won"), results.count("draw"), results.count("lost")]


def _count_role_faults(plan_pairs, report_pairs, role):
    faults = 0
    for plan_pair, rep_pair in zip(plan_pairs, report_pairs, strict=True):
        side = rep_pair.get(role) or {}
        if side.get("result") == "fault" or side.get("fault") is True:
            faults += 1
            continue
        rep_path = plan_pair.get(role)
        seat = plan_pair.get("seat")
        if isinstance(rep_path, str) and type(seat) is int and seat >= 0:
            rp = Path(rep_path)
            if rp.is_file():
                raw = json.loads(rp.read_text(encoding="utf-8"))
                log = (raw.get("response") or {}).get("log")
                if isinstance(log, dict) and replay.is_candidate_fault(log, seat):
                    faults += 1
    return faults


def summarize_paired_report(
    plan_data,
    report_data,
    *,
    job_record=None,
    ticket_id=None,
    original_plan_sha256=None,
    report_sha256=None,
    group_option=None,
    group_opponent=None,
):
    """Build a sanitized aggregate paired summary directly from verified plan and report data."""
    plan_pairs = plan_data.get("pairs")
    report_pairs = report_data.get("pairs")
    if not isinstance(plan_pairs, list) or not isinstance(report_pairs, list):
        raise HygieneError("Plan and paired report must contain pair lists")
    if len(plan_pairs) != len(report_pairs) or not plan_pairs:
        raise HygieneError("Plan and paired report pair counts must match and be non-empty")

    by_seat_rows = {}
    by_opt_rows = {}
    by_opponent = {}
    if group_opponent is not None and type(group_opponent) is not int:
        raise HygieneError("Opponent ID must be an integer")
    for orig, row in zip(plan_pairs, report_pairs, strict=True):
        if orig.get("game_id") != row.get("game_id") or orig.get("seat") != row.get("seat"):
            raise HygieneError("Plan and paired report pair identity mismatch")
        seat_key = str(orig["seat"])
        by_seat_rows.setdefault(seat_key, []).append(row)
        if group_opponent is not None:
            present = group_opponent in replay.pair_opponents(orig)
            by_opponent.setdefault("present" if present else "absent", []).append(row)
        if group_option:
            opts = _parse_options_map(orig.get("options"))
            if group_option not in opts:
                raise HygieneError(f"Pair {orig.get('game_id')} missing option {group_option!r}")
            by_opt_rows.setdefault(opts[group_option], []).append(row)

    base_wdl = _pair_wdl(report_pairs, "baseline")
    cand_wdl = _pair_wdl(report_pairs, "candidate")
    base_faults = _count_role_faults(plan_pairs, report_pairs, "baseline")
    cand_faults = _count_role_faults(plan_pairs, report_pairs, "candidate")

    def _group_stats(rows):
        return {
            "pairs": len(rows),
            "baseline_wdl": _pair_wdl(rows, "baseline"),
            "candidate_wdl": _pair_wdl(rows, "candidate"),
            "mean_gain": (sum(r["gain"] for r in rows) / len(rows)
                          if all(r.get("gain") is not None for r in rows) else None),
        }

    art = (job_record or {}).get("artifacts") or {}
    preplay = art.get("preplay_plan") or {}
    ev = art.get("paired_evaluation") or {}
    summary = {
        "verdict": report_data.get("verdict"),
        "reasons": report_data.get("reasons", []),
        "complete": report_data.get("complete"),
        "improved": report_data.get("improved"),
        "unchanged": report_data.get("unchanged"),
        "worsened": report_data.get("worsened"),
        "mean_gain": report_data.get("mean_gain"),
        "policy": report_data.get("policy"),
        "ticket_id": ticket_id or (job_record or {}).get("ticket_id"),
        "job_id": (job_record or {}).get("job_id"),
        "cohort_sha256": ev.get("cohort_sha256") or job_mod._cohort_digest(plan_data),
        "original_plan_sha256": original_plan_sha256 or preplay.get("raw_sha256"),
        "report_sha256": report_sha256 or ev.get("report_sha256"),
        "games_used": (
            (job_record or {}).get("usage", {}).get("games_used")
            if job_record is not None
            else 2 * len(report_pairs)
        ),
        "baseline": {"wins": base_wdl[0], "draws": base_wdl[1], "losses": base_wdl[2], "faults": base_faults},
        "candidate": {"wins": cand_wdl[0], "draws": cand_wdl[1], "losses": cand_wdl[2], "faults": cand_faults},
        "by_seat": {k: _group_stats(v) for k, v in sorted(by_seat_rows.items())},
    }
    if group_option:
        summary["by_option"] = {
            "option": group_option,
            "groups": {k: _group_stats(v) for k, v in sorted(by_opt_rows.items())},
        }
    if group_opponent is not None:
        summary["by_opponent"] = {
            "opponent_id": group_opponent,
            "groups": {k: _group_stats(v) for k, v in sorted(by_opponent.items())},
        }
    return summary


SUMMARY_BEGIN = "<!-- factory:paired-summary:v1 BEGIN -->"
SUMMARY_END = "<!-- factory:paired-summary:v1 END -->"


def experiment_readme(root, record):
    slug = record["ticket_id"].lower().replace("-", "")
    return root / "products" / record["product"] / "experiments" / slug / "README.md"


def marked_summary(text):
    if SUMMARY_BEGIN not in text and SUMMARY_END not in text:
        return False
    if (text.count(SUMMARY_BEGIN) != 1 or text.count(SUMMARY_END) != 1
            or text.index(SUMMARY_BEGIN) > text.index(SUMMARY_END)):
        raise HygieneError("Invalid paired-summary README markers")
    return True


def render_readme(text, summary, summary_sha):
    """Replace only the delimited block, preserving all other prose verbatim."""
    if not marked_summary(text):
        return text
    def format_gain(value):
        return "unavailable" if value is None else f"{value:+.6f}"

    lines = [SUMMARY_BEGIN, "", "### Paired results", "",
             f"{summary['verdict']} · {summary['complete']} complete pairs · "
             f"mean gain {format_gain(summary['mean_gain'])}", "",
             "| Role | Wins | Draws | Losses | Faults |", "| --- | ---: | ---: | ---: | ---: |"]
    for role in ("baseline", "candidate"):
        counts = summary[role]
        lines.append(f"| {role.title()} | {counts['wins']} | {counts['draws']} | "
                     f"{counts['losses']} | {counts['faults']} |")
    lines += ["", "| Group | Pairs | Baseline W/D/L | Candidate W/D/L | Mean gain |",
              "| --- | ---: | ---: | ---: | ---: |"]
    groups = [("Seat", summary["by_seat"])]
    if "by_option" in summary:
        groups.append((summary["by_option"]["option"], summary["by_option"]["groups"]))
    if "by_opponent" in summary:
        groups.append((f"Opponent {summary['by_opponent']['opponent_id']}", summary["by_opponent"]["groups"]))
    for label, rows in groups:
        for key, row in rows.items():
            name = f"{label} {key}".replace("|", r"\|").replace("<", "&lt;").replace("\n", " ")
            base = "/".join(map(str, row["baseline_wdl"]))
            cand = "/".join(map(str, row["candidate_wdl"]))
            lines.append(f"| {name} | {row['pairs']} | {base} | {cand} | {format_gain(row['mean_gain'])} |")
    lines += ["", "### Evidence digests", "", "| Scope | Evidence | SHA-256 |", "| --- | --- | --- |"]
    for scope, label, sha in (
        ("Revision-bound", "Frozen baseline source", summary["policy"]["baseline_sha256"]),
        ("Revision-bound", "Frozen candidate source", summary["policy"]["candidate_sha256"]),
        ("Current tracked", f"{summary['ticket_id']}.paired-summary.json", summary_sha),
        ("Private", "Original plan", summary["original_plan_sha256"]),
        ("Private", "Paired report", summary["report_sha256"]),
    ):
        if not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
            raise HygieneError(f"Missing digest for {label}")
        lines.append(f"| {scope} | {label} | `{sha}` |")
    lines += ["", SUMMARY_END]
    return text.split(SUMMARY_BEGIN)[0] + "\n".join(lines) + text.split(SUMMARY_END)[1]


def publish_paired_summary(job_id, *, db_path=tickets.DATABASE, out_path=None, group_option=None, group_opponent=None, repo_root=ROOT):
    """Verify a job's paired artifacts and write a sanitized aggregate paired summary."""
    root = Path(repo_root).resolve()
    record = _publication_record(db_path, job_id, root)
    art = record["artifacts"]
    ev = art.get("paired_evaluation")
    if not isinstance(ev, dict) or not ev.get("manifest") or not ev.get("report"):
        raise HygieneError(f"Job {job_id} has no paired_evaluation artifacts to summarize")
    manifest_raw = Path(ev["manifest"]).read_bytes()
    if ev.get("manifest_sha256") != digest(manifest_raw):
        raise HygieneError("Paired manifest digest does not match job evaluation record")
    report_raw = Path(ev["report"]).read_bytes()
    report_sha = digest(report_raw)
    if ev.get("report_sha256") != report_sha:
        raise HygieneError("Paired report digest does not match job evaluation record")
    manifest_data = json.loads(manifest_raw)
    report_data = json.loads(report_raw)
    if report_data.get("manifest_sha256") != ev.get("manifest_sha256"):
        raise HygieneError("Paired report manifest_sha256 does not match job evaluation record")
    if report_data.get("verdict") != ev.get("verdict"):
        raise HygieneError("Paired report verdict does not match job evaluation record")
    preplay = art.get("preplay_plan")
    if isinstance(preplay, dict):
        if job_mod._cohort_digest(manifest_data) != preplay.get("cohort_sha256"):
            raise HygieneError("Paired manifest cohort does not match recorded pre-play freeze")
    summary = summarize_paired_report(
        manifest_data,
        report_data,
        job_record=record,
        ticket_id=record["ticket_id"],
        original_plan_sha256=preplay.get("raw_sha256") if isinstance(preplay, dict) else None,
        report_sha256=report_sha,
        group_option=group_option,
        group_opponent=group_opponent,
    )
    dest = Path(out_path) if out_path is not None else (
        root / "products" / record["product"] / "experiments" / f"{record['ticket_id']}.paired-summary.json"
    )
    rel = _rel_posix(dest, root)
    text = json.dumps(summary, indent=2, allow_nan=False) + "\n"
    issues = _check_text_hygiene(rel, text, secrets=_load_live_secrets(), forbidden_names=())
    if issues:
        raise HygieneError("Sanitized paired summary failed hygiene:\n- " + "\n- ".join(issues))
    readme = experiment_readme(root, record)
    with path_lock(readme):
        original = readme.read_bytes().decode() if out_path is None and readme.is_file() else ""
        updated = render_readme(original, summary, digest(text.encode()))
        if updated != original:
            issues = _check_text_hygiene(_rel_posix(readme, root), updated,
                                         secrets=_load_live_secrets(), forbidden_names=())
            if issues:
                raise HygieneError("Generated README failed hygiene")
        _atomic_write_json(dest, summary)
        if updated != original:
            _atomic_write_text(readme, updated)
    return {"path": str(dest), "verdict": summary["verdict"], "mean_gain": summary["mean_gain"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    tk = sub.add_parser("tickets")
    tk.add_argument("product", choices=sorted(tickets.PRODUCTS))
    tk.add_argument("--db", type=Path, default=tickets.DATABASE)
    tk.add_argument("--out", type=Path)

    ar = sub.add_parser("arena")
    ar.add_argument("product", choices=sorted(portal_server.PRODUCTS))
    ar.add_argument("--out", type=Path)
    ar.add_argument("--allow-in-progress", action="store_true")
    ar.add_argument("--keep-names", action="store_true")

    pr = sub.add_parser("paired")
    pr.add_argument("product", choices=sorted(tickets.PRODUCTS))
    pr.add_argument("ticket_id")
    pr.add_argument("plan", type=Path)
    pr.add_argument("paired_report", type=Path)
    pr.add_argument("--out-paired", type=Path)
    pr.add_argument("--out-plan", type=Path)

    hy = sub.add_parser("hygiene")
    hy.add_argument("paths", nargs="*")
    hy.add_argument("--staged", action="store_true")
    hy.add_argument("--forbidden-name", action="append", default=[])

    jb = sub.add_parser("job")
    jb.add_argument("job_id")
    jb.add_argument("--db", type=Path, default=tickets.DATABASE)
    jb.add_argument("--include-arena", action="store_true")
    jb.add_argument("--allow-in-progress", action="store_true")

    ps = sub.add_parser("paired-summary")
    ps.add_argument("job_id")
    ps.add_argument("--db", type=Path, default=tickets.DATABASE)
    ps.add_argument("--out", type=Path)
    ps.add_argument("--group-option")
    ps.add_argument("--group-opponent", type=int)

    args = parser.parse_args()
    try:
        if args.command == "tickets":
            out = export_tickets(args.product, db_path=args.db, out_path=args.out)
        elif args.command == "arena":
            out = snapshot_arena(
                args.product,
                out_path=args.out,
                anonymize=not args.keep_names,
                allow_in_progress=args.allow_in_progress,
            )
        elif args.command == "paired":
            prod_mod = job_mod.load_product(args.product)
            exp_dir = ROOT / "products" / args.product / "experiments"
            out = sanitize_paired(
                prod_mod,
                args.plan,
                args.paired_report,
                ticket_id=args.ticket_id,
                out_paired=args.out_paired or (exp_dir / f"{args.ticket_id}.paired.json"),
                out_plan=args.out_plan or (exp_dir / f"{args.ticket_id}.plan.json"),
                product=args.product,
            )
        elif args.command == "hygiene":
            out = check_hygiene(
                None if (args.staged or not args.paths) else args.paths,
                staged=args.staged,
                forbidden_names=args.forbidden_name,
            )
        elif args.command == "job":
            out = publish_job(
                args.job_id,
                db_path=args.db,
                include_arena=args.include_arena,
                allow_in_progress=args.allow_in_progress,
            )
        elif args.command == "paired-summary":
            out = publish_paired_summary(
                args.job_id,
                db_path=args.db,
                out_path=args.out,
                group_option=args.group_option,
                group_opponent=args.group_opponent,
            )
        print(json.dumps(out, indent=2))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
