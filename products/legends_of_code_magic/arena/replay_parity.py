"""Offline-only inspection of JSON test-game logs. No connector or launcher."""
import argparse
import json
from pathlib import Path

from .referee import Game, streams

KEYS = ("draftChoicesSeed", "shufflePlayer0Seed", "shufflePlayer1Seed")


def game_options(seed):
    draft, first, second = streams(seed)
    # Frozen request order, also emitted by the local Java 17 SDK.
    return (f"draftChoicesSeed={draft}\nshufflePlayer0Seed={first}\n"
            f"seed={seed}\nshufflePlayer1Seed={second}")


def expected_game_options(seed):
    # Production Java 8 Properties reverses the two keys in bucket 9.
    draft, first, second = streams(seed)
    return (f"seed={seed}\nshufflePlayer0Seed={first}\n"
            f"draftChoicesSeed={draft}\nshufflePlayer1Seed={second}")


def options_seed(options):
    seed, = [line[5:] for line in options.splitlines() if line.startswith("seed=")]
    return int(seed)


def game_from_options(options):
    params = {}
    for line in options.splitlines():
        key, value = line.split("=", 1)
        if key in params or key not in (*KEYS, "seed") or not -(1<<63) <= int(value) < 1<<63:
            raise ValueError("Invalid game options")
        params[key] = int(value)
    seed = params["seed"]
    values = tuple(params.get(k, v) for k, v in zip(KEYS, streams(seed)))
    return Game(seed, seeds=values)


def exchanges(log):
    # The SDK inserts display-only frames before draft and between legal actions.
    for i, frame in enumerate(log["frames"]):
        if frame.get("frame") != i or "error" in frame or "timeout" in frame:
            raise ValueError("Broken frame sequence")
        if frame.get("stdout", "").strip():
            yield frame


def compare(log, seat, *, traced=True):
    game = game_from_options(log["game_options"])
    if "fail_cause" in log or seat not in (0, 1):
        raise ValueError("Failed game or unknown seat")
    checked = 0
    for frame in exchanges(log):
        if game.seat != frame["agent"] or game.winner is not None:
            raise ValueError("Unexpected player exchange")
        if traced and game.seat == seat:
            actual = [s.removeprefix("LOCM_IN ").rstrip() for s in frame.get("stderr", "").splitlines()
                      if s.startswith("LOCM_IN ")]
            if actual != game.frame().splitlines():
                raise ValueError(f"Trace mismatch at exchange {checked}, ply {game.ply}")
            checked += 1
        line, = frame["stdout"].splitlines()
        game.step(line)
    scores = log["scores"]
    if (game.winner is None or any(type(x) not in (float, int) for x in scores)
            or sorted(scores) != [0, 1] or scores[game.winner] != 1
            or game.warnings[seat] or (traced and checked <= 30)):
        raise ValueError("Incomplete, illegal or divergent game")
    return dict(turns=game.ply, checked=checked, opponent_warnings=game.warnings[1-seat])


def diagnostic(paths):
    games, seen, seeds = [], set(), set()
    for path in paths:
        raw = json.loads(path.read_text())
        response = raw.get("response", raw)
        log = response.get("log", response)
        seat, = [a["index"] for a in log["agents"] if a.get("me")]
        seed = options_seed(log["game_options"])
        if (seat != 0 or log["game_id"] in seen or seed in seeds
                or log["game_options"] != expected_game_options(seed)):
            raise ValueError("Seat, replay identity or serialized options mismatch")
        for frame in log["frames"]:
            if frame.get("agent") == seat and any(
                    line and not line.startswith("LOCM_IN ")
                    for line in frame.get("stderr", "").splitlines()):
                raise ValueError("Unexpected candidate stderr")
        result = compare(log, seat, traced=True)
        if result["checked"] < 32 or result["opponent_warnings"] != 0:
            raise ValueError("Insufficient trace coverage or opponent warnings")
        seen.add(log["game_id"])
        seeds.add(seed)
        games.append(result)
    if len(seen) != 2:
        raise ValueError("Expected two independent diagnostics")
    return dict(verdict="PASS", games=games)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs=2, type=Path)
    print(json.dumps(diagnostic(parser.parse_args().logs)))
