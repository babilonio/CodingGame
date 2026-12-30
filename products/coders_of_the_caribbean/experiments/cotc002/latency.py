"""Measure dense requests as well as variable surviving-ship counts."""
import json

from factory import arena
from factory.runner import digest
from ... import adapter
from .matches import BUILD, CANDIDATE


def measure():
    binary = arena.build_strict(CANDIDATE, BUILD / "fleet-candidate")
    sessions = []
    for seed in range(10):
        turns = next(adapter.batches(180, 1300 + seed))[1]
        sessions.append(turns)
        sessions.append([t for t in turns if t.startswith("3\n") and int(t.splitlines()[1]) >= 40])
    # All six ships have five legal steering actions, nearby targets, and
    # free mine sites. Keep the synthetic engagement inside the 200-turn cap.
    rows = [f"{i*2+side} SHIP {8+side*6} {5+i*5} {3*side} 1 50 {1-side}"
            for side in range(2) for i in range(3)]
    rows += [f"{10+i} BARREL {i%13+5} {2+16*(i//13)} 15 0 0 0" for i in range(26)]
    sessions.append(["3\n32\n" + "\n".join(rows) + "\n"] * 180)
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
