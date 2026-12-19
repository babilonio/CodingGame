"""One explicitly requested CodinGame test game. No submission or IDE APIs."""
import json
from pathlib import Path
import time
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError

from factory.runner import digest, save_report

API = "https://www.codingame.com/api/v1"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(path, payload=None):
    token = Path.home() / ".config/codingame/token"
    play = token.with_name("play-token")
    if "/test-games" in path and play.is_file():
        token = play
    if not token.is_file():
        raise RuntimeError("The CodinGame token is missing at ~/.config/codingame/token")
    headers = {"Authorization": "Bearer " + token.read_text().strip(),
               "Content-Type": "application/json"}
    body = json.dumps(payload).encode() if payload is not None else None
    query = "?wait=30&format=json" if "/test-games" in path else ""
    req = Request(API + path + query, data=body, headers=headers)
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


def test_game(product, payload, send=request):
    result = send(f"/puzzles/{product.ID}/test-games", payload)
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


def verify_identity(log, original):
    seat = original["seat"]
    agents = log["agents"]
    if (type(seat) is not int or seat not in (0, 1) or len(agents) != 2 or
            any(type(a["index"]) is not int for a in agents) or
            {a["index"] for a in agents} != {0, 1}):
        raise ValueError("Invalid replay seats")
    agents = {a["index"]: a for a in agents}
    if (agents[seat].get("me") is not True or agents[1 - seat].get("me") or
            agents[1 - seat]["agent_id"] != original["opponent"] or
            log["game_options"] != original["options"]):
        raise ValueError("Seat, opponent or game options differ from the recorded match")


def two_player_summary(log, original, max_turns, responses, check_result):
    """Read an initial frame followed by complete alternating action pairs."""
    verify_identity(log, original)
    seat = original["seat"]
    scores = log["scores"]
    if ("fail_cause" in log or len(scores) != 2 or
            any(type(n) not in (int, float) or not 0 <= n < float("inf") for n in scores)):
        raise ValueError("Invalid scores or referee failure")
    frames = log["frames"]
    turns = (len(frames) - 1) // 2
    if not 1 <= turns <= max_turns or len(frames) != 2 * turns + 1:
        raise ValueError("Replay has incomplete turns")
    # The referee emits an initial frame, then one frame per seat in order.
    for index, frame in enumerate(frames):
        if type(frame.get("frame")) is not int or frame["frame"] != index or "error" in frame:
            raise ValueError("Replay contains a missing or failed frame")
        if index == 0:
            if "agent" in frame:
                raise ValueError("Expected initial referee frame")
            continue
        actor = frame.get("agent")
        output = frame.get("stdout")
        if (type(actor) is not int or actor != (index - 1) % 2 or
                not isinstance(output, str) or not output.strip()):
            raise ValueError("Replay has an incomplete player frame")
        if actor == seat:
            responses(output.splitlines(), 1)
    check_result(log, turns)
    margin = scores[seat] - scores[1 - seat]
    previous = original["scores"]
    return {"game_id": log["game_id"], "scores": scores, "turns": turns,
            "result": "won" if margin > 0 else "lost" if margin < 0 else "draw",
            "margin_change": margin - (previous[seat] - previous[1 - seat])}


def rules(product):
    puzzle = request(f"/puzzles/{product.ID}")
    tag = puzzle["league"] + ":" + digest(puzzle["statement"].encode())
    return tag, puzzle["limits"]["requests"]["remaining"]


def replay(product, game_id, version):
    original = next(row for row in product.HISTORY if row["game_id"] == game_id)
    language, source = {"cpp": ("C++", product.SOURCE), "python": ("Python3", product.REFERENCE)}[version]
    code = source.read_text()
    report = {"kind": "test-game", "product": product.ID, "original": original, "language": language,
              "sha256": digest(code.encode())}
    try:
        report["rules"], remaining = rules(product)
        if remaining < 2:
            raise RuntimeError("Insufficient request quota to start and poll a replay")
        response = test_game(product, {"language": language, "code": code, "replay_game_id": game_id})
        report["response"] = response
        report["summary"] = product.summarize(response["log"], original)
    except Exception as exc:
        # Keep server messages, credentials and arbitrary response bodies out of errors.
        report["failure"] = type(exc).__name__
        raise
    finally:
        print("Report", save_report(product.RUNS, "replay", report))
    print(json.dumps(report["summary"], indent=2))
