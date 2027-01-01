"""Measure WW-002 protocol latency on local Gold referee transcripts."""
import json
from pathlib import Path

from factory import arena
from factory.runner import digest

from ...arena.greedy import choose
from ...arena.referee import Game
from ...contracts import check_action

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BUILD = ROOT / "build" / "wondev_woman"
CANDIDATE = HERE / "candidate.cpp"
BINARY = BUILD / "ww002"


def sessions(seeds=range(8), league="gold"):
    for seed in seeds:
        game = Game(seed, league)
        requests = []
        first = True
        while not game.done and len(requests) < 40:
            seat = game.to_move
            view_request = game.request(seat, first=first and seat == 0)
            if seat == 0:
                requests.append(game.request(0, first=first))
                first = False
            grid, coords, legal = game.parse_view(seat)
            action = choose(grid, coords[:game.units_per_player], legal)
            game.apply(seat, action)
        if len(requests) >= 2:
            yield requests


def run():
    BUILD.mkdir(parents=True, exist_ok=True)
    import subprocess
    subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic",
                    str(CANDIDATE), "-o", str(BINARY)], check=True)
    geometry_holder = {}

    def validate(lines, request):
        text = request if isinstance(request, str) else request.decode()
        rows = text.splitlines()
        if rows and rows[0].isdigit() and len(rows[0]) < 3 and len(rows) > 2 and rows[1].isdigit():
            geometry_holder["g"] = f"{rows[0]}\n{rows[1]}\n"
            turn = text[len(geometry_holder["g"]):]
        else:
            turn = text
        return check_action(lines, turn, geometry_holder["g"]) is not False

    result = arena.measure_protocol_latency(
        BINARY, sessions(), lines=1, validate=validate, first_ms=1000, turn_ms=50)
    ok = result["turn0_max_ms"] < 1000 and result["turn_p99_ms"] < 40 and result["turn_max_ms"] < 50
    report = {
        **result,
        "verdict": "PASS" if ok else "HOLD",
        "candidate_sha256": digest(CANDIDATE.read_bytes()),
        "binary_sha256": digest(BINARY.read_bytes()),
    }
    print(json.dumps(report, indent=2))
    if not ok:
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    run()
