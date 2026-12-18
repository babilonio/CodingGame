"""One explicitly requested CodinGame test game. No submission or IDE APIs."""
import json
from pathlib import Path
import time
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError

from python.factory.runner import digest, save_report
from .local import ROOT

API = "https://www.codingame.com/api/v1"
HISTORY = json.loads(Path(__file__).with_name("history.json").read_text())
SOURCES = {"cpp": ("C++", ROOT / "royale/bot.cpp"), "python": ("Python3", ROOT / "python/code_royale.py")}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(path, payload=None):
    token = Path.home() / ".config/codingame/token"
    if not token.is_file():
        raise RuntimeError("The CodinGame token is missing at ~/.config/codingame/token")
    headers = {"Authorization": "Bearer " + token.read_text().strip(),
               "Content-Type": "application/json"}
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(API + path + "?wait=30&format=json", data=body, headers=headers)
    try:
        with build_opener(NoRedirect()).open(req, timeout=45) as response:
            return json.load(response)
    except HTTPError as exc:
        wait = exc.headers.get("Retry-After")
        message = f"HTTP {exc.code}"
        if wait:
            message += f". Wait at least {wait} seconds before retrying"
        try:
            message += " " + json.load(exc).get("hint", "")
        except (ValueError, AttributeError):
            pass
        raise RuntimeError(message) from exc


def test_game(payload, send=request):
    result = send("/puzzles/code-royale/test-games", payload)
    for poll in range(5):
        limits = result["limits"]
        print("Remaining", {k: v["remaining"] for k, v in limits.items()})
        if result["status"] == "done":
            return result
        if result["status"] == "failed":
            raise RuntimeError(result.get("hint", "Test game failed"))
        game_id = int(result["test_game_id"])
        if poll == 4 or limits["requests"]["remaining"] < 2:
            raise RuntimeError(f"Stopped polling test game {game_id}. Check its status before retrying.")
        time.sleep(3)
        result = send(f"/test-games/{game_id}")
    raise RuntimeError("Polling limit exceeded")


def summarize(log, original):
    seat = original["seat"]
    agents = {a["index"]: a for a in log["agents"]}
    if (len(agents) != 2 or not agents[seat].get("me") or
            agents[1 - seat]["agent_id"] != original["opponent"] or
            log["game_options"] != original["options"]):
        raise ValueError("Seat, opponent or game options differ from the recorded match")
    scores = log["scores"]
    ours = [f for f in log["frames"] if f.get("agent") == seat]
    if not ours or "fail_cause" in log or any("error" in f for f in ours) or min(scores) < 0:
        raise ValueError("Replay has a failure or incomplete trace. Inspect the saved response.")
    margin = scores[seat] - scores[1 - seat]
    previous = original["scores"]
    return {"game_id": log["game_id"], "scores": scores, "turns": len(ours),
            "result": "won" if margin > 0 else "lost" if margin < 0 else "draw",
            "margin_change": margin - (previous[seat] - previous[1 - seat])}


def replay(game_id, version):
    original = next(row for row in HISTORY if row["game_id"] == game_id)
    language, source = SOURCES[version]
    code = source.read_text()
    response = test_game({"language": language, "code": code, "replay_game_id": game_id})
    report = {"kind": "test-game", "original": original, "language": language,
              "sha256": digest(code.encode()), "response": response}
    print("Report", save_report(ROOT / "runs", "replay", report))
    print(json.dumps(summarize(response["log"], original), indent=2))
