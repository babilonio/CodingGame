"""Offline fixtures from the public referee linked by the Bronze statement."""

import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BUILD = ROOT / "build/cok003"
RUNS = ROOT / "runs/code_of_kutulu"
WORK = RUNS / "cok003"
ARCHIVE = RUNS / "live/battles_42165847"
UPSTREAM = BUILD / "upstream/codeOfKutulu/src/main/java/codeofkutulu/mazes"
MAPS = [
    "FourOfAKind",
    "Hypersonic",
    "OriginOfSymmetry",
    "ShelterMe",
    "SlasherHell",
    "Typhoon",
    "Oasis",
    "Cross",
    "ShelterInPeril",
    "Corridors",
    "Roommates",
    "PacMan",
    "ChallengeFromBeyond",
    "Cog",
    "HillClimbing",
    "Pixelated",
]
WOOD = [11, 1, 6, 9, 2, 0]


def rows(index):
    source = (UPSTREAM / (MAPS[index] + ".java")).read_text()
    grid = re.findall(r'"([#.wUS]+)"', source)
    if (
        not grid
        or sum(row.count("S") for row in grid) != 4
        or len(set(map(len, grid))) != 1
    ):
        raise ValueError(MAPS[index])
    return grid


def config(seed, wood=False):
    state = seed ^ 25214903917

    def draw(n):
        nonlocal state
        while True:
            state = (state * 25214903917 + 11) & ((1 << 48) - 1)
            x = state >> 17
            if n & (n - 1) == 0:
                return x * n >> 31
            if x - x % n + n - 1 < 2**31:
                return x % n

    params = (3 + draw(4), 1 + draw(3), 3 + draw(4), 30 + draw(11))
    draw(1)
    number = state >> 16
    index = abs(number if number < 2**31 else number - 2**32)
    return (WOOD[index % 6] if wood else index % 16), params, state


def logs():
    with closing(
        sqlite3.connect(f"file:{RUNS}/telemetry.sqlite3?mode=ro", uri=True)
    ) as db:
        for i, league, seat in db.execute(
            "select game_id,league,seat from battles where submission_id=42165847 "
            "and league in ('Bronze','Wood 1') order by game_id"
        ):
            log = json.loads((ARCHIVE / f"{i}.json").read_bytes())
            if log["game_id"] != i or not log["agents"][seat]["me"]:
                raise ValueError("archive identity drift")
            yield int(log["game_options"].split("=")[1]), league, seat, log


def setup(seed, wood=False):
    index, params, rng = config(seed, wood)
    grid = rows(index)
    return (
        f"{len(grid[0])}\n{len(grid)}\n"
        + "\n".join(grid)
        + "\n"
        + " ".join(map(str, (*params, rng)))
        + "\n"
    )


def compile_cpp(name):
    from factory import arena

    return arena.build_strict(HERE / (name + ".cpp"), BUILD / name)
