"""Private 48-bit Java seed registry. Only calibration and development may run."""
import json
from pathlib import Path
import re
import secrets

from factory import arena
from ...adapter import RUNS, HERE
from ...arena.panel import require
from ...arena_v2.referee import offers, old, card
from ..locm002.panel import read, save, sha

EXP = Path(__file__).resolve().parent
WORK = RUNS / "locm003"
CAL, DEV, SEALED = "calibration-03", "development-03", "qualification-03"
SIZES = {CAL: 1024, DEV: 384, SEALED: 512}
SPLITS = WORK / "splits.json"
LEDGER = WORK / "spent_splits.json"


def excluded():
    seeds = set(range(10000))
    for root in (RUNS, RUNS / "locm002"):
        prior = read(root / "splits.json")
        entries = arena.SplitRegistry(bits=48).verify(prior)
        require(arena.SplitRegistry(root / "spent_splits.json", bits=48).entries == entries,
                "prior ledger mismatch")
        for group in prior.values():
            seeds.update(group)
    # Include ranked archives, local/replayed test games and plan options.
    for path in RUNS.rglob("*.json"):
        if WORK in path.parents or RUNS / "ref" in path.parents:
            continue
        seeds.update(map(int, re.findall(rb'(?:seed|Seed)=(-?\d+)', path.read_bytes())))
    return seeds


def layout(seed):
    return offers(old.streams(seed)[0], "NORMAL")


def stratum(seed):
    guards = sum("G" in card(n).keys and n <= 116 for row in layout(seed) for n in row)
    return "dense" if guards >= 16 else "sparse"


def verify():
    data = read(SPLITS)
    require(set(data) == set(SIZES), "split names")
    prior = excluded()
    expected = arena.SplitRegistry(bits=48).verify(data, excluded=prior)
    require(read(WORK / "reserved.json") == expected, "reservation mismatch")
    layouts = set()
    for name, seeds in data.items():
        require(len(seeds) == SIZES[name] and
                sum(stratum(s) == "dense" for s in seeds) == len(seeds)//2, "balance")
        for seed in seeds:
            choices = layout(seed)
            require(choices not in layouts, "duplicate draft")
            layouts.add(choices)
    ledger = arena.SplitRegistry(LEDGER, bits=48)
    require(all(k in (CAL, DEV) and expected[k] == v for k,v in ledger.entries.items()),
            "unexpected spend")
    require(not list(WORK.rglob(SEALED + "*")), "qualification output")
    return data, ledger


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True, parents=True)
    data = {}
    for name, size in SIZES.items():
        buckets = {"dense": [], "sparse": []}
        while any(len(b) < size//2 for b in buckets.values()):
            seed = secrets.randbits(47)
            bucket = buckets[stratum(seed)]
            if len(bucket) < size//2:
                bucket.append(seed)
        # Interleave to keep calibration prefixes balanced.
        data[name] = [s for row in zip(*buckets.values()) for s in row]
    reservation = arena.SplitRegistry(bits=48).verify(data, excluded=excluded())
    save(SPLITS, data)
    save(WORK / "reserved.json", reservation)
    data, ledger = verify()
    ledger.register(CAL, data[CAL])
