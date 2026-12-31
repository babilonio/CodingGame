"""Supplement factory's movement-only synthetic stream with real skill/effect turns."""

import subprocess

from factory import arena
from factory.runner import digest

from .fixtures import BUILD, WORK
from .latency import sessions
from .panel import CAND, validate
from .splits import save


def run():
    binary = arena.build_sanitized(CAND, BUILD / "full-sanitized")
    turns = 0
    actions = set()
    # Full Bronze sessions plus the simultaneous-LIGHT stress inputs.
    for session in list(sessions())[-24:]:
        reply = subprocess.run(
            [binary],
            input="".join(session),
            text=True,
            capture_output=True,
            timeout=12,
            check=True,
        )
        if reply.stderr:
            raise ValueError(reply.stderr)
        for text, request in zip(reply.stdout.splitlines(), session, strict=True):
            validate([text], request)
            actions.add(text.split()[0])
            turns += 1
    if turns < 1000 or actions != {"WAIT", "MOVE", "PLAN", "LIGHT", "YELL"}:
        raise ValueError("full-rules coverage")
    report = {
        "verdict": "PASS",
        "turns": turns,
        "actions": sorted(actions),
        "candidate_sha256": digest(CAND.read_bytes()),
        "binary_sha256": digest(binary.read_bytes()),
    }
    save(WORK / "full-sanitized.json", report)
    print(report)


if __name__ == "__main__":
    run()
