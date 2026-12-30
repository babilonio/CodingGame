"""Private seed ledger with independent geometry and seed exclusions."""
from hashlib import sha256
import json
from secrets import randbelow

from factory.arena import SplitRegistry
from factory.runner import path_lock
from ..adapter import RUNS
from .referee import track

LEDGER = RUNS/"spent_splits.json"


def fingerprint(points):
    # Reject rotations and reversals of the same layout, even order permutations.
    return sha256(repr(sorted((int(z.real), int(z.imag)) for z in points)).encode()).hexdigest()


def verify():
    ledger = SplitRegistry(LEDGER)
    history = json.loads((RUNS/"history.json").read_bytes())
    seen = {row["layout"] for row in history}
    excluded = {row["seed"] for row in history}
    for name, entry in ledger.entries.items():
        seeds = json.loads((RUNS/name/"seeds.json").read_bytes())
        if SplitRegistry().verify({name: seeds}, excluded=excluded)[name] != entry:
            raise ValueError("Changed seed file")
        keys = {fingerprint(track(seed)) for seed in seeds}
        if len(keys) != len(seeds) or not seen.isdisjoint(keys):
            raise ValueError("Overlapping layouts")
        seen.update(keys)
    return seen


def reserve(name, per_stratum):
    with path_lock(RUNS/"split.lock"):
        ledger = SplitRegistry(LEDGER)
        seen = verify()
        if name in ledger.entries:
            raise ValueError("Split already used")
        seeds = []
        for i in range(4):
            while sum(s % 4 == i for s in seeds) < per_stratum:
                seed = 4*(1+randbelow(240000000))+i
                key = fingerprint(track(seed))
                if key in seen:
                    continue
                ledger.verify({name: seeds+[seed]})
                seen.add(key)
                seeds.append(seed)
        folder = RUNS/name
        folder.mkdir(parents=True)
        (folder/"seeds.json").write_text(json.dumps(seeds))
        ledger.register(name, seeds, counts={i: per_stratum for i in range(4)}, stratum=lambda s:s%4)
        verify()
        return seeds
