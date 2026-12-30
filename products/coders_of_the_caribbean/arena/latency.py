"""Measure dense requests as well as variable surviving-ship counts."""
import json

from factory import arena
from factory.runner import digest
from .. import adapter
from .qualify import BUILD, CANDIDATE


def measure():
    binary = arena.build_strict(CANDIDATE, BUILD / "cotc001")
    sessions = []
    for seed in range(10):
        turns = next(adapter.batches(180, 1300 + seed))[1]
        sessions.append(turns)
        sessions.append([t for t in turns if t.startswith("3\n") and int(t.splitlines()[1]) >= 40])
    metrics = arena.measure_protocol_latency(
        binary, sessions, lines=lambda i, turn: adapter.expected_lines(i, turn, ""),
        validate=lambda lines, turn: adapter.check_action(lines, turn, ""),
        first_ms=adapter.FIRST_MS, turn_ms=adapter.TURN_MS)
    if metrics["turn0_max_ms"] >= 1000 or max(metrics["turn_p99_ms"], metrics["turn_max_ms"]) >= 50:
        raise ValueError("Exceeded protocol budget")
    return dict(metrics, sessions=len(sessions), requests=sum(map(len, sessions)),
                source_bytes=arena.check_source_size(CANDIDATE),
                source_sha256=digest(CANDIDATE.read_bytes()), binary_sha256=digest(binary.read_bytes()))


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
