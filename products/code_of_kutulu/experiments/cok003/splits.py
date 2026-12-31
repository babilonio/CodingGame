"""Private 48-bit Java seed reservations. Do not materialize sealed games."""

import json
import re
import secrets

from factory import arena
from factory.runner import digest

from .fixtures import ARCHIVE, HERE, RUNS, WORK, config

CAL = "calibration-03"
DEV = "development-03"
SEALED = "qualification-03"
SIZES = {CAL: 8, DEV: 32, SEALED: 48, "live-03": 12}
SPLITS = WORK / "splits.json"
LEDGER = WORK / "spent_splits.json"
RESERVED = WORK / "reserved.json"


def save(path, data):
    path.write_text(json.dumps(data, indent=2, default=str) + "\n")


def read(path):
    return json.loads(path.read_bytes())


def exclusions():
    history = WORK / "history"
    pins = read(HERE.parent / "cok002/pins.json")["sha256"]
    excluded = set()
    for path, key in (
        (history / "splits.json", "cok001_splits"),
        (history / "cok002/splits.json", "splits"),
    ):
        if digest(path.read_bytes()) != pins[key]:
            raise ValueError("Historical split mismatch")
        for seeds in read(path).values():
            excluded.update(seeds)
    paths = [
        history / name
        for name in (
            "COK-001.plan.json",
            "COK-002.plan.json",
            "diagnostic.targets.json",
        )
    ]
    paths.extend((RUNS / "diagnostic_probe").glob("probe*.json"))
    battles = list(ARCHIVE.glob("[0-9]*.json"))
    if len(battles) != 211 or len(paths) != 6:
        raise ValueError("Incomplete exclusion set")
    for path in paths + battles:
        values = re.findall(r'"seed=(-?\d+)"', path.read_text())
        if not values:
            raise ValueError(path.name)
        excluded.update(map(int, values))
    return excluded


def prepare():
    if SPLITS.exists():
        return verify()[0]
    excluded = exclusions()
    seen = {x % (1 << 48) for x in excluded}
    conditions = set()
    data = {}
    for name, count in SIZES.items():
        seeds = data[name] = []
        while len(seeds) < count:
            seed = secrets.randbits(47)
            index, params, _ = config(seed)
            if seed in seen or (index, params) in conditions:
                continue
            if name in (DEV, SEALED) and index != len(seeds) % 16:
                continue
            if name in (CAL, "live-03") and index in {config(x)[0] for x in seeds}:
                continue
            conditions.add((index, params))
            seeds.append(seed)
            seen.add(seed)
    save(RESERVED, arena.SplitRegistry(bits=48).verify(data, excluded=excluded))
    save(SPLITS, data)
    return data


def verify():
    data = read(SPLITS)
    if {k: len(v) for k, v in data.items()} != SIZES:
        raise ValueError("Split sizes")
    reserved = arena.SplitRegistry(bits=48).verify(data, excluded=exclusions())
    if reserved != read(RESERVED):
        raise ValueError("Split reservation drift")
    ledger = arena.SplitRegistry(LEDGER, bits=48)
    if (
        set(ledger.entries) - {CAL, DEV}
        or (WORK / SEALED).exists()
        or (RUNS / SEALED).exists()
    ):
        raise ValueError("Unexpected spend")
    if any(reserved[k] != v for k, v in ledger.entries.items()):
        raise ValueError("Ledger drift")
    return data, ledger


def spend(name):
    if name not in (CAL, DEV):
        raise ValueError("Reserved split")
    prepare()
    data, ledger = verify()
    if name not in ledger.entries:
        ledger.register(name, data[name])
    return data[name]


if __name__ == "__main__":
    data, ledger = verify()
    print(
        "Historical exclusions",
        len(exclusions()),
        "spent",
        sorted(ledger.entries),
        "reserved",
        SEALED,
    )
