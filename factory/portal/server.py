"""Private, dependency-free factory monitor. No generic command, file or API proxy."""

import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
import os
from pathlib import Path
import re
import signal
import statistics
import subprocess
import tarfile
import tempfile
import threading
import time
from urllib.parse import urlsplit, parse_qs
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
if not __package__:
    sys.path.insert(0, str(REPO))
from factory import replay, tickets

DATA = REPO / "runs" / "portal"
BRANCH = "master"
PRODUCTS = {
    p.parent.name: json.loads(p.read_bytes())
    for p in sorted((REPO / "products").glob("*/portal.json"))
    if re.fullmatch("[a-z][a-z0-9_]*", p.parent.name)
}


def published_evaluations(folder):
    """A published screen can precede a review. Never read private replay reports."""
    evaluations = {}
    for file in sorted(folder.glob("*.paired.json")):
        match = re.fullmatch(r"([A-Z][A-Z0-9]*-[0-9]+)\.paired\.json", file.name)
        if match:
            ticket = match[1]
            evaluations[ticket] = {
                **json.loads(file.read_bytes()),
                "has_review": (folder / f"{ticket}.md").is_file(),
            }
    return evaluations


for product, metadata in PRODUCTS.items():
    metadata["evaluations"] = published_evaluations(REPO / "products" / product / "experiments")
DEFAULT = next(iter(PRODUCTS))


def revision():
    return subprocess.check_output(
        ["git", "rev-parse", "--verify", "refs/heads/" + BRANCH], cwd=REPO, text=True, timeout=5
    ).strip()


def commands(product):
    make = ["make", "PRODUCT=" + product]
    check = ["python3", "-m", "products." + product, "check", "--mode"]
    return [
        make + ["build"],
        check + ["port"],
        check + ["strategy"],
        make + ["test"],
        make + ["mutations"],
    ]


LOCK = threading.Lock()
active = None
cooldown = 0


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False))
    tmp.replace(path)


def read(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return default


def stamp(path):
    t = datetime.strptime(path.stem.split("-")[-1], "%Y%m%dT%H%M%S.%fZ")
    return t.replace(tzinfo=timezone.utc).timestamp()


def offline_reports(product):
    # Allowlist fields. Never expose raw logs, expected outputs or the contents of runs/.
    seen = set()
    rows = []
    locations = [REPO / "runs" / product, DATA / product / "archive"]
    for location in locations:
        for p in location.glob("*.json"):
            if p.name in seen or not re.fullmatch(
                r"(interactive|local|paired|replay)-\d{8}T\d{6}\.\d{6}Z.json", p.name
            ):
                continue
            try:
                r = read(p)
                if not r or r.get("product", PRODUCTS[product]["id"]) != PRODUCTS[product]["id"]:
                    continue
                t = stamp(p)
                kind = r["kind"]
                detail = {}
                state = r.get("verdict", "INCONCLUSIVE")
                if kind == "interactive":
                    candidate = r["candidate"]
                    label = "Port parity" if r["mode"] == "port" else "Strategy check"
                    note = f"{r['count']:,} turns · seed {r['seed']}"
                    detail = {
                        "Candidate SHA-256": candidate["sha256"],
                        "Seed": r["seed"],
                        "Requested turns": r["count"],
                    }
                    if candidate.get("synthetic"):
                        syn = candidate["synthetic"]
                        if "first_ms" in syn:
                            detail["First reply"] = f"{syn['first_ms']} ms"
                            detail["Slowest later reply"] = (
                                str(syn.get("max_later_ms", "—")) + " ms"
                            )
                    if "holdout" in r:
                        label = "Private scenarios"
                        h = r["holdout"]
                        note = f"{h.get('passed',0)} of {h.get('count','?')} cases passed"
                        detail["Suite SHA-256"] = h["sha256"]
                    # Explicitly distinguish the known defect trials from genuine failures.
                    if r.get("mutation") or p.name in TRIALS:
                        label = r.get("mutation") or TRIALS[p.name]
                        note = "Deliberate defect · strategy screen"
                        state = "DETECTED" if state == "FAIL" else state
                    if p.name == "interactive-20261219T064656.681504Z.json":
                        note = "Incorrect test expectation · corrected on rerun"
                elif kind == "synthetic":
                    c = r["candidate"]["batch_ms"]
                    ref = r["reference"]["batch_ms"]
                    label = "Benchmark" if len(c) > 1 else "Batch comparison"
                    state = "COMPLETE" if "changes" in r else "FAIL"
                    note = (
                        f"{r['count']:,} turns · {len(r.get('changes',[]))} differences"
                        if "changes" in r
                        else "Incomplete batch"
                    )
                    detail = {"Seed": r["seed"], "Input SHA-256": r["input_sha256"]}
                    if c and ref:
                        detail.update(
                            {
                                "C++ / candidate median": f"{statistics.median(c):.3f} ms",
                                "Python median": f"{statistics.median(ref):.3f} ms",
                            }
                        )
                elif kind == "paired":
                    label, note = "Paired evaluation", f"{r.get('complete',0)} complete pairs"
                    if r.get("mean_gain") is not None:
                        detail = {
                            "Improved": r["improved"],
                            "Unchanged": r["unchanged"],
                            "Worsened": r["worsened"],
                            "Mean gain": f"{r['mean_gain']:+.3f} match points",
                            "Minimum gain": r["policy"]["min_gain"],
                        }
                elif kind == "test-game":
                    label, note = "Online replay", "Test game"
                    summary = r.get("summary")
                    state = "COMPLETE" if summary else "INCONCLUSIVE"
                    if isinstance(summary, dict):
                        seat = r["original"]["seat"]
                        scores = summary.get("scores")
                        is_fault = bool(summary.get("fault")) or summary.get("result") == "fault"
                        valid_scores = (
                            type(seat) is int
                            and seat in (0, 1)
                            and isinstance(scores, list)
                            and len(scores) == 2
                            and all(type(n) in (int, float) for n in scores)
                        )
                        if is_fault:
                            state = "FAIL"
                            score_part = f" · {scores[seat]:g}–{scores[1 - seat]:g}" if valid_scores else ""
                            note = f"{r['language']} · Candidate fault{score_part}"
                            detail = {
                                "Test game": summary["game_id"],
                                "Original": r["original"]["game_id"],
                                "Seat": seat,
                                "Result": "fault",
                                "Source SHA-256": r["sha256"],
                            }
                        else:
                            note = f"{r['language']} · {scores[seat]:g}–{scores[1 - seat]:g} · {summary['turns']} turns"
                            detail = {
                                "Test game": summary["game_id"],
                                "Original": r["original"]["game_id"],
                                "Seat": seat,
                                "Source SHA-256": r["sha256"],
                            }
                else:
                    continue
                seen.add(p.name)
                rows.append(
                    dict(id=p.stem, label=label, note=note, state=state, time=t, details=detail)
                )
            except (KeyError, ValueError, TypeError, AttributeError, IndexError):
                continue
    return rows


TRIALS = read(DATA / "trials.json", {})


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(product, path):
    key = (Path.home() / ".config/codingame/token").read_text().strip()
    req = Request(
        "https://www.codingame.com/api/v1/puzzles/" + PRODUCTS[product]["id"] + path,
        headers={"Authorization": "Bearer " + key},
    )
    with build_opener(NoRedirect()).open(req, timeout=10) as res:
        return json.load(res)


def arena_snapshot(product, reader=None):
    read_api = reader or fetch
    progress = read_api(product, "/progress")
    sid = int(progress["submission_id"])
    remaining = replay._requests_remaining(progress.get("limits"))
    if remaining is None or remaining < 4:
        raise ValueError("Quota")
    games = {}
    unmarked = set()
    page = ""
    for _ in range(min(10, remaining - 2)):
        # A migrated contest entry may have no addressable submission by ID.
        # Page the current battles and verify their submission on every page.
        result = read_api(product, "/battles?limit=100" + page)
        if result["submission_id"] != sid:
            raise ValueError("Submission changed")
        for game in result["battles"]:
            gid = int(game["game_id"])
            if not any(a.get("me") for a in game["players"]):
                unmarked.add(gid)
                continue
            others = [a for a in game["players"] if not a.get("me")]
            if not others:
                raise ValueError("Missing opposing player")
            outcome = "pending"
            if game["done"]:
                my_pos = game["my_position"]
                min_pos = min(p["position"] for p in game["players"])
                if my_pos > min_pos:
                    outcome = "loss"
                elif any(o["position"] == my_pos for o in others):
                    outcome = "draw"
                else:
                    outcome = "win"
            opponent_label = (
                others[0].get("nickname", "Opponent")[:64] if len(others) == 1 else "Opponent"
            )
            games[gid] = dict(
                id=gid,
                result=outcome,
                opponent=opponent_label,
                time=game.get("ended_at"),
            )
        if "next_before" not in result:
            break
        if "limits" in result:
            page_rem = replay._requests_remaining(result.get("limits"))
            if page_rem is None or page_rem < 2:
                raise ValueError("Quota")
        page = "&before=" + str(int(result["next_before"]))
    else:
        raise ValueError("Incomplete page")
    snapshot = {
        k: progress.get(k)
        for k in (
            "league",
            "league_rank",
            "league_total",
            "percentage",
            "in_progress",
            "rank",
            "total",
            "score",
            "language",
            "submission_id",
        )
    }
    snapshot.update(
        time=time.time(),
        excluded=len(unmarked),
        games=sorted(games.values(), key=lambda g: g["id"], reverse=True),
        boss=progress.get("league_boss", {}).get("score"),
    )
    return snapshot


# One shared read budget per account. A visible page signals demand for a product.
refresh_lock = threading.Lock()
retry_after = 0


def update_arena(product):
    global retry_after
    folder = DATA / product
    with refresh_lock:
        now = time.time()
        meta = read(folder / "reader.json", {})
        if now < max(retry_after, meta.get("next", 0)):
            return
        meta.update(attempt=now, next=now + 75)
        save(folder / "reader.json", meta)
        try:
            snapshot = arena_snapshot(product)
            save(folder / "arena.json", snapshot)
            meta["failed"] = False
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            meta["failed"] = True
            if isinstance(exc, HTTPError) and exc.code == 429:
                delay = exc.headers.get("Retry-After", "120")
                retry_after = time.time() + (int(delay) if delay.isdigit() else 120)
        meta.update(next=max(time.time() + 75, retry_after), finished=time.time())
        save(folder / "reader.json", meta)


def read_arena(product):
    folder = DATA / product
    ping = folder / "viewed"
    now = time.time()
    if not ping.exists() or now - ping.stat().st_mtime > 3:
        ping.touch()
    latest = read(folder / "arena.json")
    archived = latest is None
    if archived:
        latest = read(REPO / "products" / product / "history" / "arena.json")
    meta = read(folder / "reader.json", {})
    due = now >= max(retry_after, meta.get("next", 0))
    if due and "--cached" not in sys.argv and not refresh_lock.locked():
        threading.Thread(target=update_arena, args=(product,), daemon=True).start()
    refreshing = due or meta.get("attempt", 0) > meta.get("finished", 0)
    stale = bool(meta.get("failed")) or (
        latest is not None and (archived or now - latest["time"] > 105)
    )
    return dict(snapshot=latest, refreshing=refreshing, stale=stale)


def save_run(run):
    save(DATA / run["product"] / (run["id"] + ".json"), run)


def summarize(n, output, path, product):
    if n == 0:
        return f'C++17 · {(path/"build"/product/"bot").stat().st_size/1024:.1f} KiB'
    if n in (1, 2):
        hit = re.search(r"PASS \w+: (\d+) cases and (\d+) interactive turns", output)
        return f"{hit[1]} cases · {int(hit[2]):,} turns"
    if n == 3:
        counts = re.findall(r"Ran (\d+) tests?", output)
        if len(counts) != 2:
            raise ValueError("Missing suite results")
        return f"{sum(map(int, counts))} tests passed · {counts[0]} shared + {counts[1]} product"
    return f"{len(re.findall('^Detected ',output,re.M))} defects detected"


def execute_run(run):
    global active, cooldown
    index = 0
    try:
        with tempfile.TemporaryDirectory(prefix="factory-", dir=DATA) as d:
            root = Path(d)
            # Pull only the reviewed, immutable tree. No working-tree edits or user-supplied commands.
            raw = subprocess.check_output(
                ["git", "archive", "--format=tar", run["sha"]], cwd=REPO, timeout=10
            )
            with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
                archive.extractall(root, filter="data")
            env = dict(
                PATH=os.environ["PATH"], HOME=d, TMPDIR=d, LANG="C.UTF-8", PYTHONNOUSERSITE="1"
            )
            for index, cmd in enumerate(commands(run["product"])):
                stage = run["steps"][index]
                with LOCK:
                    stage.update(state="RUNNING", start=time.time())
                    save_run(run)
                proc = subprocess.Popen(
                    cmd,
                    cwd=root,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    start_new_session=True,
                )
                try:
                    output = proc.communicate(timeout=80)[0]
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.communicate()
                    raise
                if proc.returncode:
                    raise RuntimeError("Check failed")
                note = summarize(index, output, root, run["product"])
                with LOCK:
                    stage.update(state="PASS", end=time.time(), note=note)
                    save_run(run)
        with LOCK:
            run.update(state="PASS", end=time.time())
    except Exception as exc:
        with LOCK:
            run["steps"][index].update(
                state="FAIL",
                end=time.time(),
                note="Timed out" if isinstance(exc, subprocess.TimeoutExpired) else "Stage failed",
            )
            run.update(state="FAIL", end=time.time())
    finally:
        with LOCK:
            save_run(run)
            active = None
            cooldown = time.monotonic() + 5


def start_run(product, ticket=None, version=None):
    global active
    with LOCK:
        if active or cooldown > time.monotonic():
            return False
        run = dict(
            id=f"run-{time.time_ns()}",
            time=time.time(),
            state="RUNNING",
            sha=revision(),
            product=product,
            steps=[dict(state="WAITING") for c in commands(product)],
        )
        if ticket is not None:
            run["ticket"] = ticket
            queue.update(product, ticket, "check", "portal", version=version, run=run)
        save_run(run)
        active = run
        threading.Thread(target=execute_run, args=(active,), daemon=True).start()
    return True


def state(product):
    a = read_arena(product)
    archive = read(REPO / "products" / product / "history" / "portal.json", {})
    # A local copy of a report or check supersedes the archived copy with the same ID.
    rows = {r["id"]: r for r in archive.get("reports", [])}
    rows.update((r["id"], r) for r in offline_reports(product))
    sha = revision()
    with LOCK:
        items = queue.snapshot(product)
        saved = {r["id"]: r for r in archive.get("runs", [])}
        files = {path.stem: path for path in (DATA / product).glob("run-*.json")}
        linked = {event["run"] for item in items for event in item["events"] if event["run"]}
        runs = []
        for index, key in enumerate(sorted(saved.keys() | files.keys(), reverse=True)):
            if index < 100 or key in linked:
                record = read(files[key], saved.get(key)) if key in files else saved[key]
                if record:
                    runs.append(record)
        for r in runs:
            if r["state"] == "RUNNING" and (not active or r["id"] != active["id"]):
                r["state"] = "INCONCLUSIVE"
                for step in r["steps"]:
                    if step["state"] == "RUNNING":
                        step["state"] = "INCONCLUSIVE"
        remain = max(0, cooldown - time.monotonic())
        running = active and active["product"]
    attribution = read(REPO / "products" / product / "history" / "attribution.json")
    return dict(
        tickets=items,
        arena=a,
        attribution=attribution,
        runs=runs,
        history=sorted(rows.values(), key=lambda x: x["time"], reverse=True)[:200],
        now=time.time(),
        cooldown=remain,
        sha=sha,
        branch=BRANCH,
        product=product,
        products=PRODUCTS,
        running=running,
        commands=[" ".join(cmd) for cmd in commands(product)],
    )


FILES = {
    "/": "index.html",
    "/app.js": "app.js",
    "/style.css": "style.css",
    "/art.js": "art.js",
    "/story.md": "story.md",
    "/favicon.svg": "favicon.svg",
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def product(self):
        return parse_qs(urlsplit(self.path).query).get("product", [DEFAULT])[0]

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path == "/api/state":
            if self.product() not in PRODUCTS:
                return self.reply(404, b"{}")
            return self.reply(200, json.dumps(state(self.product()), allow_nan=False).encode())
        if path in FILES:
            file = HERE / "public" / FILES[path]
            if file.is_file():
                return self.reply(
                    200, file.read_bytes(), mimetypes.guess_type(str(file))[0] or "text/plain"
                )
        self.reply(404, b"{}")

    def do_POST(self):
        path = self.path.partition("?")[0]
        action = {"/api/check": "offline-check", "/api/tickets": "ticket"}.get(path)
        if (
            not action
            or self.product() not in PRODUCTS
            or self.headers.get("X-Factory-Action") != action
            or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"
            or self.headers.get("Transfer-Encoding")
        ):
            return self.reply(403, b"{}")
        try:
            if action == "offline-check":
                if self.headers.get("Content-Length", "0") != "0":
                    return self.reply(403, b"{}")
                return self.reply(202 if start_run(self.product()) else 409, b"{}")
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 32768 or self.headers.get_content_type() != "application/json":
                return self.reply(400, b"{}")
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError("Expected a JSON object.")
            product = self.product()
            if payload.get("action") == "create":
                if set(payload) != {"action", "item"}:
                    raise ValueError("Expected a ticket.")
                queue.create(product, payload["item"], "portal")
            else:
                key = payload.get("id")
                version = payload.get("version")
                if (
                    not isinstance(key, str)
                    or type(version) is not int
                    or payload.keys() - {"action", "id", "version", "note"}
                ):
                    raise ValueError("Expected a ticket ID and version.")
                if payload.get("action") == "check":
                    return self.reply(202 if start_run(product, key, version) else 409, b"{}")
                queue.update(
                    product, key, payload.get("action"), "portal", payload.get("note", ""), version
                )
        except tickets.Conflict as exc:
            return self.reply(409, json.dumps({"error": str(exc)}).encode())
        except (json.JSONDecodeError, UnicodeError, RecursionError):
            return self.reply(400, b"{}")
        except ValueError as exc:
            return self.reply(400, json.dumps({"error": str(exc)}).encode())
        self.reply(200, b"{}")


def collect():
    while True:
        for product in PRODUCTS:
            ping = DATA / product / "viewed"
            if ping.exists() and time.time() - ping.stat().st_mtime < 15:
                update_arena(product)
        time.sleep(2)


if __name__ == "__main__":
    os.umask(0o077)
    for product in PRODUCTS:
        (DATA / product).mkdir(mode=0o700, parents=True, exist_ok=True)
    if "--collect" in sys.argv:
        collect()
    else:
        queue = tickets.Queue()
        address = "0.0.0.0" if "--preview" in sys.argv else "127.0.0.1"
        ThreadingHTTPServer((address, 3000), Handler).serve_forever()
