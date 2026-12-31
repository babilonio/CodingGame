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


def _format_limits(limits):
    if not isinstance(limits, dict):
        return {}
    out = {}
    for key, val in limits.items():
        if isinstance(val, dict) and "remaining" in val:
            out[key] = val["remaining"]
        elif isinstance(val, list):
            formatted = {}
            for idx, item in enumerate(val):
                if not isinstance(item, dict) or "remaining" not in item:
                    continue
                raw_name = item.get("name")
                raw_win = item.get("window_seconds")
                if isinstance(raw_name, str) and raw_name:
                    label = raw_name
                elif type(raw_win) is int:
                    label = f"{raw_win}s"
                else:
                    label = f"{idx}s"
                rem_val = item["remaining"]
                if label in formatted:
                    prev_val = formatted[label]
                    if type(prev_val) is int and type(rem_val) is int:
                        formatted[label] = min(prev_val, rem_val)
                    elif type(prev_val) is int:
                        formatted[label] = rem_val
                else:
                    formatted[label] = rem_val
            out[key] = formatted
    return out


def _requests_remaining(limits):
    if not isinstance(limits, dict):
        return None
    candidates = []
    if "requests" in limits:
        candidates.append(limits["requests"])
    nested = limits.get("limits")
    if isinstance(nested, dict) and "requests" in nested:
        candidates.append(nested["requests"])
    if not candidates:
        return None
    parsed = []
    for candidate in candidates:
        if isinstance(candidate, dict):
            if type(candidate.get("remaining")) is not int:
                return None
            parsed.append(candidate["remaining"])
        elif isinstance(candidate, list):
            if not candidate:
                return None
            for item in candidate:
                if not isinstance(item, dict) or type(item.get("remaining")) is not int:
                    return None
                parsed.append(item["remaining"])
        else:
            return None
    return min(parsed)


def _is_valid_test_game_window(item):
    return (
        isinstance(item, dict)
        and type(item.get("remaining")) is int
        and type(item.get("window_seconds")) is int
        and item["window_seconds"] > 0
    )


def _window_key(item):
    name = item.get("name")
    win_s = item["window_seconds"]
    if isinstance(name, str) and name:
        return ("name", name, win_s)
    return ("window_seconds", win_s)


def _record_test_games_quota(state, key, val):
    if key != "test_games":
        valid_named = (
            isinstance(val, dict)
            and type(val.get("remaining")) is int
            and (
                "window_seconds" not in val
                or (type(val["window_seconds"]) is int and val["window_seconds"] > 0)
            )
        )
        entry = state.setdefault(
            key, {"named": True, "val": None, "has_malformed": False, "malformed": None}
        )
        if valid_named:
            entry["val"] = val
        else:
            entry["has_malformed"] = True
            entry["malformed"] = val
        return

    entry = state.setdefault(
        key, {"named": False, "windows": {}, "malformed": [], "last_was_dict": False}
    )
    if isinstance(val, dict):
        entry["last_was_dict"] = True
        if _is_valid_test_game_window(val):
            entry["windows"][_window_key(val)] = val
        else:
            entry["malformed"].append(val)
    elif isinstance(val, list) and val:
        entry["last_was_dict"] = False
        poll_windows = {}
        for item in val:
            if not _is_valid_test_game_window(item):
                entry["malformed"].append(item)
                continue
            k = _window_key(item)
            if k not in poll_windows or item["remaining"] < poll_windows[k]["remaining"]:
                poll_windows[k] = item
        for k, item in poll_windows.items():
            entry["windows"][k] = item
    else:
        entry["last_was_dict"] = False
        entry["malformed"].append(val)


def _finalize_test_games_quota(entry):
    if entry["named"]:
        if entry["has_malformed"]:
            return entry["malformed"]
        return entry["val"]
    values = list(entry["windows"].values())
    if entry["malformed"]:
        return values + list(entry["malformed"])
    if len(values) == 1 and entry["last_was_dict"] and isinstance(values[0], dict):
        return values[0]
    return values


def test_game(product, payload, send=request):
    result = send(f"/puzzles/{product.ID}/test-games", payload)
    saved_test_games = {}
    for poll in range(5):
        limits = result.get("limits")
        if isinstance(limits, dict):
            for key, val in limits.items():
                if key.startswith("test_games"):
                    _record_test_games_quota(saved_test_games, key, val)
        print("Remaining", _format_limits(limits))
        if result["status"] == "done":
            if saved_test_games and isinstance(limits, dict):
                merged = dict(limits)
                for key, entry in saved_test_games.items():
                    merged[key] = _finalize_test_games_quota(entry)
                return dict(result, limits=merged)
            return result
        if result["status"] == "failed":
            raise RuntimeError(result.get("hint", "Test game failed"))
        game_id = int(result["test_game_id"])
        rem = _requests_remaining(limits)
        if poll == 4 or rem is None or rem < 2:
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
    expected_options = original.get("expected_options", original["options"])
    if not isinstance(expected_options, str) or not expected_options.strip():
        raise ValueError("Invalid expected_options")
    if (agents[seat].get("me") is not True or agents[1 - seat].get("me") or
            agents[1 - seat]["agent_id"] != original["opponent"] or
            log["game_options"] != expected_options):
        raise ValueError("Seat, opponent or game options differ from the recorded match")


def is_candidate_fault(log, seat):
    """Return True when a replay log confirms an agent fault for integer seat 0 or 1."""
    if not isinstance(log, dict) or type(seat) is not int or seat not in (0, 1):
        return False
    scores = log.get("scores")
    negative = (
        isinstance(scores, list)
        and len(scores) == 2
        and type(scores[seat]) in (int, float)
        and scores[seat] == -1
    )
    frames = log.get("frames")
    has_err = isinstance(frames, list) and any(
        isinstance(f, dict)
        and type(f.get("agent")) is int
        and f["agent"] == seat
        and "error" in f
        for f in frames
    )
    return negative or has_err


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


def rules(product, *, connector=None):
    if connector is not None:
        env = connector.get_env(product.ID)
        return env["env_fingerprint"], _requests_remaining(env.get("limits"))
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
