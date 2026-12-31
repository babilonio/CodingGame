"""Measure strict Wood 3 protocol latency for COK-002 (first_ms=1000, turn_ms=50)."""
import json
from pathlib import Path

from factory import arena
from factory.runner import digest
from ...adapter import RUNS
from ...arena import panel
from ...contracts import responses
from ...scenarios import batches
from . import splits

DIR = Path(__file__).resolve().parent
CANDIDATE = DIR / "candidate.cpp"
ROOT = DIR.parents[3]
BUILD = ROOT / "build" / "cok002"
REPORT = splits.WORK / "latency.json"


def _stress_sessions():
    rows = tuple("." * 24 for _ in range(20))
    geometry = "24\n20\n" + "\n".join(rows) + "\n3 1 3 40\n"
    for session in range(10):
        turns = []
        for turn in range(100):
            entities = [
                ("EXPLORER", 7, 2 + session, 2, 250, 0, 0),
                ("EXPLORER", 2, 18, 15, 250, 0, 0),
                ("EXPLORER", 3, 6, 12, 250, 0, 0),
                ("EXPLORER", 4, 14, 5, 250, 0, 0),
            ]
            for index in range(20):
                x = (index * 7 + session * 3 + turn) % 24
                y = (index * 5 + session + turn // 3) % 20
                entities.append(("WANDERER", 100 + index, x, y, 40, 1, 7))
            turns.append(str(len(entities)) + "\n" +
                         "\n".join(" ".join(map(str, row)) for row in entities) + "\n")
        yield [geometry + turns[0], *turns[1:]]


def sessions():
    for geometry, turns in batches(4000, 12345):
        yield [geometry + turns[0], *turns[1:]]
    yield from _stress_sessions()


def run():
    binary = arena.build_strict(CANDIDATE, BUILD / "candidate")
    request_sets = list(sessions())
    result = arena.measure_protocol_latency(
        binary, request_sets, lines=1,
        validate=lambda lines, request: responses(lines, 1) is not False,
        first_ms=1000, turn_ms=50,
    )
    ok = (result["turn0_max_ms"] < 500 and result["turn_p99_ms"] < 25
          and result["turn_max_ms"] < 40)
    report = {
        **result,
        "verdict": "PASS" if ok else "HOLD",
        "first_ms": 1000,
        "turn_ms": 50,
        "targets": {"turn0_max_ms": 500, "turn_p99_ms": 25, "turn_max_ms": 40},
        "turns": sum(len(session) for session in request_sets),
        "sessions": len(request_sets),
        "binary_sha256": digest(binary.read_bytes()),
        "candidate_sha256": digest(CANDIDATE.read_bytes()),
    }
    splits.WORK.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if not ok:
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    run()
