"""Private matched multiplayer matrix. Development and sealed use identical logic."""

import random
import secrets
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations

from factory import arena

from ...arena import session
from ..god001.panel import _check_binary, latency_scenarios, rel
from .gold import (
    BASE,
    BUILD,
    EXP,
    INCUMBENT,
    ROOT,
    RUN,
    WORK,
    GoldGame,
    archive,
    read,
    require,
    save,
    sha,
)

SPLITS = WORK / "splits.json"
LEDGER = WORK / "spent_splits.json"
RIVALS = BUILD / "god002_rivals"
BOT = BUILD / "god002_candidate"
NAMES = ("incumbent", "sentinel", "sweep", "relay")
COMMANDS = {
    "incumbent": [INCUMBENT],
    "sentinel": [RIVALS, "sentinel"],
    "sweep": [RIVALS, "sweep"],
    "relay": [RIVALS, "relay"],
    "candidate": [BOT],
}
COUNTS = {"calibration-02": 2, "development-02": 4, "qualification-02": 8}


def params(seed):
    # Gold has exactly 2P zones and odd D. Balance every P x D cell.
    return (2 + seed % 3, 3 + 2 * (seed // 3 % 5))


def game(seed):
    p, d = params(seed)
    return GoldGame.create(seed, p, d, 2 * p)


def exclusions():
    prior = RUN / "god001"
    old = read(prior / "splits.json")
    reg = arena.SplitRegistry(prior / "spent_splits.json")
    require(reg.entries == arena.verify_splits(old), "incumbent exclusions")
    history = [o["gameSeed"] for _, _, o, _, _ in archive()]
    require(len(set(history)) == 390, "historical seeds")
    return (
        history
        + [s for values in old.values() for s in values]
        + [
            1798711491692,
            *range(730000001, 730000005),
            *range(731000001, 731000019),
            *range(732000001, 732000013),
        ]
    )


def counts(n):
    return {(p, d): n for p in (2, 3, 4) for d in (3, 5, 7, 9, 11)}


def splits(create=False):
    excluded = exclusions()
    registry = arena.SplitRegistry(LEDGER, bits=48)
    if create:
        require(not SPLITS.exists() and not registry.entries, "existing splits")
        data = {}
        for label, n in COUNTS.items():
            data[label] = arena.generate_split(
                15 * n,
                secrets.randbits(63),
                registry=registry,
                excluded=excluded,
                counts=counts(n),
                stratum=params,
            )
            if label != "qualification-02":
                registry.register(label, data[label])
        save(SPLITS, data)
    data = read(SPLITS)
    require(set(data) == set(COUNTS), "split names")
    expected = arena.SplitRegistry(bits=48).verify(data, excluded=excluded)
    for name, n in COUNTS.items():
        require(Counter(map(params, data[name])) == counts(n), "imbalanced split")
    expected.pop("qualification-02")
    require(
        registry.entries == expected and not list(WORK.glob("qualification-02*")),
        "ledger or sealed split changed",
    )
    return data


def build(candidate=True):
    arena.build_strict(BASE, INCUMBENT)
    arena.build_strict(EXP / "rivals.cpp", RIVALS)
    if candidate:
        arena.check_source_size(EXP / "candidate.cpp")
        arena.build_strict(EXP / "candidate.cpp", BOT)


def inputs(candidate=True):
    binaries = [(BASE, INCUMBENT), (EXP / "rivals.cpp", RIVALS)]
    if candidate:
        binaries.append((EXP / "candidate.cpp", BOT))
    controls = [
        EXP / "panel.py",
        EXP / "gold.py",
        SPLITS,
        RUN / "god001/spent_splits.json",
        ROOT / "factory/replay.py",
        ROOT / "factory/paired.py",
        ROOT / "factory/arena.py",
        ROOT / "factory/interactive.py",
        ROOT / "factory/runner.py",
    ]
    controls += [
        EXP.parents[1] / f
        for f in (
            "__init__.py",
            "adapter.py",
            "contracts.py",
            "arena/referee.py",
            "arena/session.py",
            "arena/replay_parity.py",
            "experiments/god001/panel.py",
        )
    ]
    controls.extend(s for s, _ in binaries)
    return {
        "files": {rel(f): sha(f) for f in controls},
        "builds": {rel(b): list(_check_binary(s, b)) for s, b in binaries},
    }


def probes(seeds):
    def act(name, g):
        r = subprocess.run(
            COMMANDS[name],
            input=g.request(0),
            text=True,
            check=True,
            timeout=2,
            capture_output=True,
        )
        require(not r.stderr, "probe warning")
        return session.validate_orders(r.stdout.splitlines(), g.D)

    return arena.check_policy_distinctness(
        {name: lambda g, n=name: act(n, g) for name in NAMES},
        [(str(i), game(s)) for i, s in enumerate(seeds)],
    )


def fixtures(seeds, calibration):
    for seed in seeds:
        p, _ = params(seed)
        if calibration:
            for lineup in combinations(NAMES, p):
                for seat in range(p):
                    yield seed, seat, list(lineup[seat:] + lineup[:seat])
            continue
        for seat in range(p):
            for i in range(len(NAMES)):
                others = list((NAMES[i:] + NAMES[:i])[: p - 1])
                for role in ("incumbent", "candidate"):
                    lineup = others.copy()
                    lineup.insert(seat, role)
                    yield seed, seat, lineup


def match(args):
    seed, seat, names = args
    g = game(seed)
    row = session.play(seed, [COMMANDS[n] for n in names], game=g)
    times = row.pop("times")
    row.update(
        seat=seat,
        lineup=names,
        first=max(v[0] for v in times if v),
        later=max(max(v[1:], default=0) for v in times),
    )
    return row


def verify_rows(rows, seeds, calibration=False):
    for row, (seed, seat, names) in zip(rows, fixtures(seeds, calibration), strict=True):
        p, d = params(seed)
        require(
            [row[k] for k in ("seed", "seat", "lineup", "P", "D", "Z")]
            == [seed, seat, names, len(names), d, p * 2],
            "matrix identity",
        )
        require(
            row["turns"] == 200
            and row["aborted"] is False
            and row["warnings"] == row["faults"] == [0] * len(names)
            and 0 < row["first"] < 1000
            and 0 < row["later"] < 100,
            "dirty match",
        )
        require(
            len(row["scores"]) == len(names)
            and all(type(x) is int and x >= 0 for x in row["scores"])
            and sum(row["scores"]) <= 400 * p
            and len(row["owners"]) == 2 * p
            and all(-1 <= x < len(names) for x in row["owners"]),
            "bad outcome",
        )


def score(row, seat):
    own = row["scores"][seat]
    rival = max(row["scores"][:seat] + row["scores"][seat + 1 :])
    return (own > rival) + 0.5 * (own == rival)


def calibrate(rows, seeds):
    verify_rows(rows, seeds, True)
    result = defaultdict(Counter)
    for row in rows:
        names = row["lineup"]
        key = "-".join(sorted(names))
        result[key]["games"] += 1
        winners = [n for n, s in zip(names, row["scores"]) if s == max(row["scores"])]
        result[key][winners[0] if len(winners) == 1 else "tie"] += 1
    for name in NAMES[1:]:
        r = result["incumbent-" + name]
        require(r[name] >= 0.20 * r["games"], "weak rival " + name)
    return {k: dict(v) for k, v in result.items()}


def play(seeds, calibration=False):
    with ProcessPoolExecutor(5) as pool:
        return list(pool.map(match, fixtures(seeds, calibration), chunksize=2))


def summarize(pairs):
    layouts = defaultdict(list)
    base = defaultdict(list)
    for seed, b, c in pairs:
        layouts[seed].append(c - b)
        base[seed].append(b)
    values = [sum(v) / len(v) for v in layouts.values()]
    require(bool(values), "empty group")
    rng = random.Random(72)
    n = len(values)
    sample = sorted(sum(rng.choices(values, k=n)) / n for _ in range(2000))
    baseline = sum(sum(v) / len(v) for v in base.values()) / n
    return {
        "pairs": len(pairs),
        "layouts": n,
        "baseline": baseline,
        "candidate": baseline + sum(values) / n,
        "gain": sum(values) / n,
        "lower": sample[49],
        "upper": sample[1950],
        "baseline_wins": sum(b == 1 for _, b, c in pairs),
        "retained": sum(b == c == 1 for _, b, c in pairs),
        "baseline_losses": sum(b == 0 for _, b, c in pairs),
        "converted": sum(b == 0 and c == 1 for _, b, c in pairs),
        "wins": sum(c == 1 for _, b, c in pairs),
        "ties": sum(c == 0.5 for _, b, c in pairs),
    }


def evaluate(rows, seeds):
    verify_rows(rows, seeds)
    groups = defaultdict(list)
    for b, c in zip(rows[::2], rows[1::2], strict=True):
        seat, p = c["seat"], c["P"]
        lineup = c["lineup"][:seat] + c["lineup"][seat + 1 :]
        family = lineup[0]
        cell = f"p{p}"
        keys = [
            "overall",
            cell,
            f"{cell}.seat{seat}",
            f"family.{family}",
            f"{cell}.{family}",
            f"d{c['D']}",
        ]
        if "incumbent" not in lineup:
            keys += ["nonmirror", f"{cell}.nonmirror"]
        for name in NAMES:
            if name not in lineup:
                keys.append("without." + name)
        for key in keys:
            groups[key].append((c["seed"], score(b, seat), score(c, seat)))
    metrics = {k: summarize(v) for k, v in sorted(groups.items())}
    # Independent layouts are the sampling units. Weight each layout (and
    # hence each P) equally. Repeated seats are never independent replicates.
    predicates = {
        "overall": metrics["overall"]["lower"] > 0,
        "nonmirror": metrics["nonmirror"]["lower"] > 0,
        "player_counts": all(metrics[f"p{p}"]["gain"] > 0 for p in (2, 3, 4)),
        "seats": all(v["gain"] >= 0 for k, v in metrics.items() if ".seat" in k),
        "families": all(metrics["family." + f]["gain"] > 0 for f in NAMES),
        "omit_family": all(metrics["without." + f]["gain"] > 0 for f in NAMES),
        "cells": all(metrics[f"p{p}.{f}"]["gain"] >= -0.1 for p in (2, 3, 4) for f in NAMES),
    }
    return {
        "verdict": "PASS" if all(predicates.values()) else "HOLD",
        "gates": predicates,
        "groups": metrics,
        "warnings": sum(sum(r["warnings"]) for r in rows),
        "faults": sum(sum(r["faults"]) for r in rows),
        "first_max": max(r["first"] for r in rows),
        "later_max": max(r["later"] for r in rows),
    }


def controls(rows, seeds):
    for label, broken in [
        ("missing", rows[:-1]),
        ("duplicate", [rows[1], *rows[1:]]),
        ("warning", [dict(rows[0], warnings=[1] * rows[0]["P"]), *rows[1:]]),
        ("fault", [dict(rows[0], faults=[1] * rows[0]["P"]), *rows[1:]]),
        ("truncated", [dict(rows[0], turns=199), *rows[1:]]),
    ]:
        try:
            verify_rows(broken, seeds)
        except ValueError as exc:
            expected = {"missing": "zip()", "duplicate": "matrix identity"}.get(
                label, "dirty match"
            )
            require(expected in str(exc), "wrong rejection " + label)
        else:
            raise ValueError("accepted " + label)
    return "PASS"


def latency():
    runs = []
    for requests, d in latency_scenarios():
        runs.append(
            arena.measure_protocol_latency(
                BOT,
                [requests],
                lines=lambda i, request, d=d: d,
                validate=lambda lines, request, d=d: session.validate_orders(lines, d),
                first_ms=1000,
                turn_ms=100,
            )
        )
    caps = {k: max(v[k] for v in runs) for k in runs[0]}
    require(
        caps["turn0_max_ms"] < 1000 and caps["turn_p99_ms"] < 50 and caps["turn_max_ms"] < 100,
        "turn budget",
    )
    return dict(verdict="PASS", inputs=inputs(), sessions=runs, **caps)


def calibration_report(rows, seeds):
    distinct = probes(seeds)
    require(distinct["verdict"] == "PASS", "policy collision")
    return {
        "inputs": inputs(False),
        "distinct": distinct,
        "results": calibrate(rows, seeds),
        "rows": rows,
        "verdict": "PASS",
    }


def matrix_report(label, seeds, rows):
    return dict(
        split=label,
        inputs=inputs(),
        rows_sha256=sha(WORK / label / "rows.json"),
        calibration_sha256=sha(WORK / "calibration.json"),
        controls=controls(rows, seeds),
        **evaluate(rows, seeds),
    )


def run(label, seeds):
    before = inputs()
    rows = play(seeds)
    save(WORK / label / "rows.json", rows)
    require(before == inputs(), "changed inputs")
    report = matrix_report(label, seeds, rows)
    save(WORK / label / "report.json", report)
    print(label, report["verdict"], report["groups"]["overall"])
    require(report["verdict"] == "PASS", "matrix gate")


def qualify(path):
    from .audit import audit

    evidence = audit()
    require(
        read(path)
        == {
            "reviewer": "kimi-3.1-pro-review",
            "verdict": "approved",
            "split": "qualification-02",
            "bindings": evidence["bindings"],
        },
        "independent review required",
    )
    seeds = splits()["qualification-02"]
    arena.SplitRegistry(LEDGER, bits=48).register(
        "qualification-02", seeds, counts=counts(COUNTS["qualification-02"]), stratum=params
    )
    run("qualification-02", seeds)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["build"]:
        build()
    elif args == ["calibration"]:
        seeds = splits()["calibration-02"]
        save(WORK / "calibration.json", calibration_report(play(seeds, True), seeds))
    elif args == ["development"]:
        run("development-02", splits()["development-02"])
    elif args == ["latency"]:
        save(WORK / "latency.json", latency())
    elif len(args) == 3 and args[:2] == ["qualification", "--review"]:
        qualify(args[2])
    else:
        sys.exit("build | calibration | development | latency | qualification --review FILE")
