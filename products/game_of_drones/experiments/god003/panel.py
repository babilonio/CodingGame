"""Private matched multiplayer matrix. Development and sealed use identical logic."""

import re
import secrets
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations

from factory import arena

from ...arena import session
from ..god001.panel import _check_binary, rel
from ..god002 import panel as previous
from ..god002.gold import ROOT
from ..god002.panel import counts, game, params, score, summarize
from .gold import (
    BASE,
    BUILD,
    EXP,
    INCUMBENT,
    RUN,
    WORK,
    archive,
    read,
    require,
    save,
    sha,
)

SPLITS = WORK / "splits.json"
LEDGER = WORK / "spent_splits.json"
RIVALS = BUILD / "god003_rivals"
BOT = BUILD / "god003_candidate"
NAMES = ("incumbent", "fort", "raid", "pivot")
COMMANDS = {
    "incumbent": [INCUMBENT],
    "fort": [RIVALS, "fort"],
    "raid": [RIVALS, "raid"],
    "pivot": [RIVALS, "pivot"],
    "candidate": [BOT],
}
COUNTS = {"calibration-03": 2, "development-03": 8, "qualification-03": 24}


def exclusions():
    prior = RUN / "god002"
    old = read(prior / "splits.json")
    reg = arena.SplitRegistry(prior / "spent_splits.json", bits=48)
    require(reg.entries == arena.SplitRegistry(bits=48).verify(old), "prior ledger")
    used = set(previous.exclusions())
    used.update(s for seeds in old.values() for s in seeds)
    used.update(o["gameSeed"] for _, o, _, _ in archive())
    # Include historical match plans, actual diagnostic echoes and latency probes.
    for pattern in (
        "GOD-00[12]*plan*.json",
        "god001/live_bootstrap_report.json",
        "diagnostic_probe/*.json",
        "diagnostic.targets.json",
        "replay-*.json",
    ):
        for path in RUN.glob(pattern):
            used.update(map(int, re.findall(r"gameSeed=(\d+)", path.read_text())))
    used.update(range(9000, 9012))
    used.add(42)
    return sorted(used)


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
            if label != "qualification-03":
                registry.register(label, data[label])
        save(SPLITS, data)
    data = read(SPLITS)
    require(set(data) == set(COUNTS), "split names")
    expected = arena.SplitRegistry(bits=48).verify(data, excluded=excluded)
    for name, n in COUNTS.items():
        require(Counter(map(params, data[name])) == counts(n), "imbalanced split")
    expected.pop("qualification-03")
    require(
        registry.entries == expected and not list(WORK.glob("qualification-03*")),
        "ledger or sealed split changed",
    )
    return data


def build(candidate=True):
    _check_binary(BASE, INCUMBENT)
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
        RUN / "god002/spent_splits.json",
        RUN / "god002/splits.json",
        EXP.parent / "god002/gold.py",
        EXP.parent / "god002/panel.py",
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
    for row, (seed, seat, names) in zip(
        rows, fixtures(seeds, calibration), strict=True
    ):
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
            and 0 < row["first"] < 700
            and 0 < row["later"] < 75,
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
        r = result["-".join(sorted(("incumbent", name)))]
        require(r[name] >= 0.20 * r["games"], "weak rival " + name)
    return {k: dict(v) for k, v in result.items()}


def play(seeds, calibration=False):
    with ProcessPoolExecutor(8) as pool:
        return list(pool.map(match, fixtures(seeds, calibration), chunksize=2))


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
        "seats": all(v["gain"] > 0 for k, v in metrics.items() if ".seat" in k),
        "families": all(metrics["family." + f]["gain"] > 0 for f in NAMES),
        "omit_family": all(metrics["without." + f]["gain"] > 0 for f in NAMES),
        "cells": all(
            metrics[f"p{p}.{f}"]["gain"] >= -0.1 for p in (2, 3, 4) for f in NAMES
        ),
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
    for seed in splits()["calibration-03"]:
        g = game(seed)
        d = g.D
        requests = []
        for t in range(200):
            requests.append(g.request(seed % g.P))
            g.step(
                [
                    [g.zones[(p + i + t // 9) % g.Z] for i in range(d)]
                    for p in range(g.P)
                ]
            )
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
        caps["turn0_max_ms"] < 700
        and caps["turn_p99_ms"] < 45
        and caps["turn_max_ms"] < 75,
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
            "split": "qualification-03",
            "bindings": evidence["bindings"],
        },
        "independent review required",
    )
    seeds = splits()["qualification-03"]
    arena.SplitRegistry(LEDGER, bits=48).register(
        "qualification-03",
        seeds,
        counts=counts(COUNTS["qualification-03"]),
        stratum=params,
    )
    run("qualification-03", seeds)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["build"]:
        build()
    elif args == ["calibration"]:
        seeds = splits()["calibration-03"]
        save(WORK / "calibration.json", calibration_report(play(seeds, True), seeds))
    elif args == ["development"]:
        run("development-03", splits()["development-03"])
    elif args == ["latency"]:
        save(WORK / "latency.json", latency())
    elif len(args) == 3 and args[:2] == ["qualification", "--review"]:
        qualify(args[2])
    else:
        sys.exit(
            "build | calibration | development | latency | qualification --review FILE"
        )
