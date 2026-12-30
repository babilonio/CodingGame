"""Private CR-015 inputs. Network is opt-in and limited to GET."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CACHE = ROOT / "runs/cr018/replays"
RELEASE = json.loads((HERE / "../../history/cr015-legend.json").read_text())["releases"][0]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def cohort():
    db = ROOT / "runs/factory/cr015-Legend.sqlite3"
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        # Per-battle league is NULL in this export. Bind through the release
        # and exact rules fingerprint, including its league prefix.
        release = conn.execute(
            "SELECT * FROM releases WHERE product='code_royale' AND submission_id=42147867"
        ).fetchone()
        check(release and all(release[k] == RELEASE[k] for k in
              ("league", "rules", "source_sha256", "percentage")), "release mismatch")
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM battles WHERE product='code_royale' AND submission_id=42147867 "
            "AND rules=? ORDER BY game_id", (RELEASE["rules"],))]
    check(len(rows) == len({r["game_id"] for r in rows}) == 110, "cohort changed")
    for label in ("win", "loss", "draw"):
        check(sum(r["result"] == label for r in rows) == RELEASE["losses" if label == "loss" else label+"s"], "result mismatch")
    for r in rows:
        r["ending"] = json.loads(r["metrics"])["ending"]
        r["gap"] = int(r["enemy_score"] - r["own_score"])
        check(r["opponent_id"] is not None, "missing opponent")
    return rows


def sample(rows):
    # All losses, prioritizing close calls and deaths. Balance T250 wins by seat.
    losses = [r for r in rows if r["result"] == "loss"]
    losses.sort(key=lambda r: r["own_score"] > 0 and r["gap"] > 10)
    wins = []
    for seat in (0, 1):
        pool = [r for r in rows if r["result"] == "win" and r["seat"] == seat
                and r["ending"] == "HP at turn limit"]
        wins.extend(sorted(pool, key=lambda r: hashlib.sha256(
            f"cr018:{r['game_id']}".encode()).digest())[:8])
    check(len(losses) == 54 and len(wins) == 16, "sample changed")
    return losses + wins


def path(row):
    return CACHE / f"{int(row['game_id'])}.json"


def verify(row, game):
    seat = row["seat"]
    agents = {a["index"]: a for a in game["agents"]}
    check(game["game_id"] == row["game_id"] and agents[seat]["me"]
          and agents[1-seat]["agent_id"] == row["opponent_id"], "identity mismatch")
    check(game["scores"][seat] == row["own_score"]
          and game["scores"][1-seat] == row["enemy_score"], "score mismatch")
    frames = game["frames"][1:]
    check([f["agent"] for f in frames] == [0, 1] * row["turns"]
          and all(len(f["stdout"].splitlines()) >= 2 for f in frames), "turn mismatch")


def fetch():
    os.umask(0o077)
    CACHE.mkdir(parents=True, exist_ok=True)
    missing = [r for r in sample(cohort()) if not path(r).exists()]
    if not missing:
        return
    token = (Path.home() / ".config/codingame/token").read_text().strip()

    def get(endpoint):
        req = Request("https://www.codingame.com/api/v1/" + endpoint,
                      headers={"Authorization": "Bearer " + token})
        try:
            with urlopen(req, timeout=30) as response:
                raw = response.read()
        except HTTPError as exc:
            raise SystemExit(f"Stopped on HTTP {exc.code}, Retry-After "
                             f"{exc.headers.get('Retry-After', 'unspecified')}") from None
        obj = json.loads(raw)
        quota = obj["limits"]["requests"]
        check(quota["name"] == "requests_1m", "unknown limit")
        left = quota["remaining"]
        print("requests_1m remaining", left, flush=True)
        if left <= 20:
            raise SystemExit("Stopped at quota reserve")
        time.sleep(1.25)
        return obj, raw

    get("limits?puzzle=code-royale")
    check(get("me")[0].get("nickname"), "account check failed")
    puzzle = get("puzzles/code-royale")[0]
    check(puzzle["league"] + ":" + hashlib.sha256(puzzle["statement"].encode()).hexdigest()
          == RELEASE["rules"], "rules changed")
    check(get("puzzles/code-royale/progress")[0]["submission_id"] == 42147867,
          "current release changed")
    for row in missing:
        obj, raw = get(f"games/{int(row['game_id'])}?format=json")
        verify(row, obj)
        temp = path(row).with_suffix(".part")
        temp.write_bytes(raw)
        temp.replace(path(row))


if __name__ == "__main__":
    if sys.argv[1:] == ["--fetch"]:
        fetch()
    selected = sample(cohort())
    cached = [r for r in selected if path(r).exists()]
    for row in cached:
        verify(row, json.loads(path(row).read_bytes()))
    print(f"Verified {len(cached)}/{len(selected)} cached games")
