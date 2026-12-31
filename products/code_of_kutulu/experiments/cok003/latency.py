"""Measure non-batched, strictly framed decisions on reconstructed battle inputs."""

import json
import subprocess

from factory import arena
from factory.runner import digest

from .fixtures import BUILD, WORK, logs, setup
from .oracle import rounds
from .panel import CAND, geometry, request, validate
from .splits import save


def sessions():
    games = list(logs())
    payload = "".join(
        setup(seed, league == "Wood 1")
        + "".join(f.get("stdout", "DQ") + "\n" for f in log["frames"][1:])
        for seed, league, _, log in games
    )
    stream = iter(
        subprocess.check_output(
            [BUILD / "referee"], input=payload, text=True
        ).splitlines()
    )
    for seed, league, seat, log in games:
        inputs = []
        entities = list(iter(lambda: next(stream), "."))
        for t, turn in enumerate(rounds(log)):
            if any(f["agent"] == seat for f in turn):
                header = geometry(seed, league == "Wood 1") if t == 0 else ""
                inputs.append(header + request(entities, seat))
            for _ in range(4):
                if not next(stream).startswith("@"):
                    raise ValueError("bad event")
            entities = list(iter(lambda: next(stream), "."))
        if not next(stream).startswith("="):
            raise ValueError("bad score")
        yield inputs
    # Deliberately heavy simultaneous lights, rushes and active minions.
    grid = "24\n20\n" + ("." * 24 + "\n") * 20 + "6 2 6 40\n"
    for k in range(4):
        session = []
        for t in range(48):
            units = [f"EXPLORER {i} {i * 3 + 5} 10 150 2 3" for i in range(4)]
            units += ["EFFECT_LIGHT -1 8 10 1 1 -1", "EFFECT_LIGHT -1 14 10 1 3 -1"]
            units += [f"SLASHER {4 + i} {i + 6} 12 35 3 {i}" for i in range(4)]
            units += [
                f"WANDERER {8 + i} {(7 * i + t) % 24} {(11 * i + k) % 20} 33 1 -1"
                for i in range(20)
            ]
            session.append((grid if t == 0 else "") + request(units, k))
        yield session


def run():
    binary = BUILD / "candidate"
    data = list(sessions())
    result = arena.measure_protocol_latency(binary, data, lines=1, validate=validate)
    limits = {"turn0_max_ms": 500, "turn_p99_ms": 15, "turn_max_ms": 30}
    ok = all(result[k] < v for k, v in limits.items())
    report = dict(
        result,
        targets=limits,
        turns=sum(map(len, data)),
        sessions=len(data),
        binary_sha256=digest(binary.read_bytes()),
        candidate_sha256=digest(CAND.read_bytes()),
        verdict="PASS" if ok else "HOLD",
    )
    save(WORK / "latency.json", report)
    print(json.dumps(report, indent=2))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    run()
