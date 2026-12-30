"""Reconcile the archived Silver release's live ship traces and game outcomes."""
from collections import Counter
import json
import re

from factory.runner import digest
from .referee import RUNS, SHA, BRIDGE, referee, replay

TRACE = re.compile(r"Turn of Ship (\d+) (\d+) (\d+) (\d+) \((\d+), (\d+)\)")


def audit():
    totals = Counter()
    seeds = set()
    with referee() as engine:
        for path in sorted(RUNS.glob("[0-9]*.json")):
            data = json.loads(path.read_bytes())
            log = data.get("log", data)
            seat, = [a["index"] for a in log["agents"] if a.get("me")]
            config = dict(row.split("=") for row in log["game_options"].splitlines())
            seeds.add(int(config["seed"]))

            def inspect(actor, turn, request, frame):
                if actor != seat:
                    return
                actual = [tuple(map(int, row)) for row in TRACE.findall(frame.get("stderr", ""))]
                lines = request.splitlines()
                expected = []
                for i, line in enumerate(lines[2:2 + int(lines[0])]):
                    x, y, angle, speed, rum, _ = map(int, line.split()[2:])
                    expected.append((i, angle, speed, rum, x, y))
                if actual != expected:
                    raise ValueError(f"Ship state mismatch in {path.stem} on turn {turn}")
                totals["ship_states"] += len(actual)

            totals["turns"] += replay(engine, log, inspect=inspect)
            totals["matches"] += 1
            totals["ship_count_" + config["shipsPerPlayer"]] += 1
            totals["timeouts"] += sum("Timeout:" in f.get("referee", "") for f in log["frames"])
    if totals["matches"] != 153 or len(seeds) != 153:
        raise ValueError("Incomplete Silver archive")
    return dict(totals, referee_sha256=SHA, bridge_sha256=digest(BRIDGE.read_bytes()),
                distinct_seeds=len(seeds))


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
