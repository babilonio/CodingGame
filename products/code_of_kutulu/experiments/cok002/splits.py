"""Private disjoint splits for COK-002 under runs/code_of_kutulu/cok002."""
import json
from pathlib import Path
import secrets

from factory import arena
from ...adapter import RUNS
from ...arena.referee import layout, stratum

WORK = RUNS / "cok002"
LEDGER = WORK / "spent_splits.json"
SPLITS = WORK / "splits.json"
RESERVED = WORK / "reserved.json"
SIZES = {"calibration-02": 8, "development-02": 24, "qualification-02": 32}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2) + "\n")


def excluded_seeds():
    excluded = set()
    old_splits = RUNS / "splits.json"
    if old_splits.exists():
        for values in read(old_splits).values():
            excluded.update(values)
    history = read(Path(__file__).resolve().parents[2] / "history.json")
    for row in history:
        if isinstance(row, dict) and type(row.get("seed")) is int:
            excluded.add(row["seed"])
    return excluded


def _excluded_live_and_plan():
    seeds = set()
    probe_dir = RUNS / "diagnostic_probe"
    for name in ("probe_optionless.json", "probe_diag_1.json", "probe_diag_2.json"):
        path = probe_dir / name
        if path.exists():
            log = read(path)["response"]["log"]
            opts = log.get("game_options", "")
            if opts.startswith("seed="):
                seeds.add(int(opts.split("=", 1)[1]))
    for name in ("COK-001.plan.json", "diagnostic.targets.json"):
        path = RUNS / name
        if path.exists():
            data = read(path)
            rows = data.get("pairs", data.get("targets", []))
            for row in rows:
                opts = row.get("options", "")
                if isinstance(opts, str) and opts.startswith("seed="):
                    seeds.add(int(opts.split("=", 1)[1]))
    return seeds


def all_excluded():
    return excluded_seeds() | _excluded_live_and_plan()


def prepare():
    if SPLITS.exists():
        return read(SPLITS)
    excluded = all_excluded()
    seen_layouts = {layout(seed).rows for seed in excluded}
    data = {}
    total = {"open": 0, "dense": 0}
    for name, size in SIZES.items():
        buckets = {"open": [], "dense": []}
        while any(len(bucket) < size // 2 for bucket in buckets.values()):
            seed = secrets.randbits(61)
            if seed in excluded or seed in {s for vals in data.values() for s in vals}:
                continue
            bucket = stratum(seed)
            if len(buckets[bucket]) >= size // 2:
                continue
            rows = layout(seed).rows
            if rows in seen_layouts:
                continue
            seen_layouts.add(rows)
            buckets[bucket].append(seed)
            total[bucket] += 1
        data[name] = [s for pair in zip(buckets["open"], buckets["dense"]) for s in pair]
    expected = arena.SplitRegistry().verify(data, excluded=excluded)
    save(SPLITS, data)
    save(RESERVED, expected)
    WORK.mkdir(parents=True, exist_ok=True)
    return data


def verify():
    data = read(SPLITS)
    if set(data) != set(SIZES):
        raise ValueError("COK-002 split names mismatch")
    expected = arena.SplitRegistry().verify(data, excluded=all_excluded())
    if read(RESERVED) != expected:
        raise ValueError("COK-002 reservation mismatch")
    ledger = arena.SplitRegistry(LEDGER)
    allowed = {"calibration-02", "development-02"}
    if set(ledger.entries) - allowed:
        raise ValueError("Unexpected COK-002 spent split")
    for name, entry in ledger.entries.items():
        if expected[name] != entry:
            raise ValueError("COK-002 ledger drift")
    if (WORK / "qualification-02").exists():
        raise ValueError("qualification-02 output exists")
    layouts = set()
    for name, seeds in data.items():
        for seed in seeds:
            rows = layout(seed).rows
            if rows in layouts:
                raise ValueError("Duplicate COK-002 layout")
            layouts.add(rows)
    return data, ledger


def spend(name):
    data = prepare()
    expected = arena.SplitRegistry().verify(data, excluded=all_excluded())
    if read(RESERVED) != expected:
        raise ValueError("COK-002 reservation mismatch")
    ledger = arena.SplitRegistry(LEDGER)
    if name in ledger.entries:
        if ledger.entries[name] != expected[name]:
            raise ValueError("Existing COK-002 split entry drift")
        return data[name]
    if name not in ("calibration-02", "development-02"):
        raise ValueError("Only calibration-02 and development-02 may be spent now")
    ledger.register(name, data[name])
    return data[name]
