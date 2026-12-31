"""Private disjoint split reservation and spent-split ledger."""
import json
from pathlib import Path
import secrets

from factory import arena
from factory.runner import digest
from .referee import layout, stratum
from ..adapter import RUNS

LEDGER = RUNS / "spent_splits.json"
SPLITS = RUNS / "splits.json"
RESERVED = RUNS / "reserved.json"
SIZES = {"calibration": 8, "development-01": 12, "qualification-01": 16}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2) + "\n")


def excluded():
    history = read(Path(__file__).resolve().parents[1] / "history.json")
    return {row["seed"] for row in history if isinstance(row, dict) and type(row.get("seed")) is int}


def _balanced(size, forced=None):
    buckets = {"open": [], "dense": []}
    if forced:
        for seed in forced:
            buckets[stratum(seed)].append(seed)
    while any(len(bucket) < size // 2 for bucket in buckets.values()):
        seed = secrets.randbits(61)
        bucket = buckets[stratum(seed)]
        if len(bucket) < size // 2:
            bucket.append(seed)
    return [value for pair in zip(buckets["open"], buckets["dense"]) for value in pair]


def prepare():
    if SPLITS.exists():
        return read(SPLITS)
    data = {name: _balanced(size) for name, size in SIZES.items()}
    for name, seeds in data.items():
        if len(seeds) != SIZES[name] or len(set(seeds)) != len(seeds):
            raise ValueError(f"Unbalanced generated split {name}")
    expected = arena.SplitRegistry().verify(data, excluded=excluded())
    layouts = set()
    for seeds in data.values():
        for seed in seeds:
            info = layout(seed)
            if info.rows in layouts:
                raise ValueError("Duplicate layout during split generation")
            layouts.add(info.rows)
    save(SPLITS, data)
    save(RESERVED, expected)
    return data


def verify():
    data = read(SPLITS)
    if set(data) != set(SIZES):
        raise ValueError("Split names mismatch")
    expected = arena.SplitRegistry().verify(data, excluded=excluded())
    if read(RESERVED) != expected:
        raise ValueError("Reservation mismatch")
    ledger = arena.SplitRegistry(LEDGER)
    allowed = {"calibration", "development-01"}
    if set(ledger.entries) - allowed:
        raise ValueError("Unexpected spent split")
    for name, entry in ledger.entries.items():
        if expected[name] != entry:
            raise ValueError(f"Ledger drift for {name}")
    if (RUNS / "qualification-01").exists():
        raise ValueError("qualification-01 output exists before approval")
    return data, ledger


def spend(name):
    data = prepare()
    expected = arena.SplitRegistry().verify(data, excluded=excluded())
    if read(RESERVED) != expected:
        raise ValueError("Reservation mismatch")
    ledger = arena.SplitRegistry(LEDGER)
    if name in ledger.entries:
        if ledger.entries[name] != expected[name]:
            raise ValueError("Existing split entry drift")
        return data[name]
    if name not in ("calibration", "development-01"):
        raise ValueError("Only calibration and development-01 may be spent now")
    ledger.register(name, data[name])
    return data[name]


def layout_digest(seed):
    return digest("\n".join(layout(seed).rows).encode())
