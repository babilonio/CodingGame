"""Supplemental sensitivity check on development layouts against older rivals."""

import json
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations

from ...arena import session
from ..god001.panel import _check_binary
from ..god002 import panel as old
from . import panel
from .gold import EXP, WORK, require, save, sha


def fixtures():
    for seed in panel.splits()["development-03"]:
        p, _ = panel.params(seed)
        for lineup in combinations(old.NAMES[1:], p - 1):
            for role in ("incumbent", "candidate"):
                yield seed, [role, *lineup]


def play(item):
    seed, names = item
    row = session.play(
        seed,
        [panel.COMMANDS[names[0]], *(old.COMMANDS[n] for n in names[1:])],
        game=panel.game(seed),
    )
    row.pop("times")
    return dict(row, lineup=names)


def report(rows):
    groups = {p: [] for p in (2, 3, 4)}
    for (seed, names), row in zip(fixtures(), rows, strict=True):
        p, d = panel.params(seed)
        require(
            (row["seed"], row["P"], row["D"], row["Z"], row["lineup"])
            == (seed, p, d, 2 * p, names)
            and row["turns"] == 200
            and not row["aborted"]
            and row["faults"] == row["warnings"] == [0] * p,
            "legacy panel row",
        )
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        groups[a["P"]].append((a["seed"], panel.score(a, 0), panel.score(b, 0)))
    return {
        "script": sha(EXP / "transfer.py"),
        "inputs": panel.inputs(),
        "old_rivals": list(_check_binary(old.EXP / "rivals.cpp", old.RIVALS)),
        "groups": {str(p): panel.summarize(v) for p, v in groups.items()},
        "rows": rows,
    }


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:
        result = report(list(pool.map(play, fixtures(), chunksize=2)))
    save(WORK / "transfer.json", result)
    print(json.dumps(result["groups"], indent=2))
