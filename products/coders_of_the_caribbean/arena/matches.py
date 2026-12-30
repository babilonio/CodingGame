"""Private splits, two-seat matches and opponent calibration."""
from contextlib import contextmanager, ExitStack
from itertools import combinations
import json
import os
from pathlib import Path
import secrets
import select
import subprocess
from time import monotonic

from factory import arena
from factory.runner import digest
from ..adapter import RUNS, CANDIDATE
from ..contracts import check_action
from .panel import Policy
from .referee import play, referee

BUILD = CANDIDATE.parent
BASE = RUNS / "previous.cpp"
BASE_SHA = "c2a7527b83f2f4669665d66e762d768f57a76e721301c47693ae0fc1ca7ccc56"
FAMILIES = ("battery", "convoy", "pursuit")
MASK = (1 << 48) - 1


def baseline():
    if digest(BASE.read_bytes()) != BASE_SHA:
        raise ValueError("Wrong active source")
    return arena.ensure_verified_binary(BASE, BUILD / "active", flags=("-std=c++17", "-O2"))


def stratum(seed):
    # First java.util.Random.nextInt(3), including rejection of the top two values.
    state = (seed ^ 0x5DEECE66D) & MASK
    while True:
        state = (state * 0x5DEECE66D + 11) & MASK
        value = state >> 17
        if value < (1 << 31) - 2:
            return str(1 + value % 3)


def split(name, per_size):
    registry = arena.SplitRegistry(RUNS / "spent_splits.json", bits=48)
    if "historical" not in registry.entries:
        old = set()
        for path in RUNS.glob("[0-9]*.json"):
            data = json.loads(path.read_text())
            options = data.get("log", data)["game_options"]
            old.add(int(dict(row.split("=") for row in options.splitlines())["seed"]))
        if len(old) != 153:
            raise ValueError("Incomplete historical exclusion")
        registry.register("historical", sorted(old))
    args = dict(counts={str(i): per_size for i in range(1, 4)}, stratum=stratum)
    seeds = arena.generate_split(3 * per_size, secrets.randbits(64), registry=registry, **args)
    registry.register(name, seeds, **args)
    folder = RUNS / name
    folder.mkdir()
    (folder / "seeds.json").write_text(json.dumps(seeds))
    return folder, seeds


@contextmanager
def player(bot):
    if isinstance(bot, str):
        yield Policy(bot)
        return
    with subprocess.Popen([bot], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, bufsize=0) as proc:
        def decide(turn, request):
            if select.select([proc.stdout], [], [], 0)[0]:
                raise RuntimeError("Extra order or bot exit")
            deadline = monotonic() + (1.0 if turn == 0 else .050)
            proc.stdin.write(request.encode())
            data = b""
            n = int(request.splitlines()[0])
            while data.count(b"\n") < n:
                if not select.select([proc.stdout], [], [], max(0, deadline - monotonic()))[0]:
                    raise TimeoutError("Bot timeout")
                chunk = os.read(proc.stdout.fileno(), 4096)
                if not chunk or len(data) + len(chunk) > 4096:
                    raise RuntimeError("Bot exit or excessive output")
                data += chunk
            lines = data.decode().splitlines()
            # The existing live release emits ignored, out-of-map cannon shots.
            if bot != BUILD / "active":
                check_action(lines, request, "")
            return lines
        try:
            yield decide
        finally:
            # The old live source does not terminate on EOF.
            proc.kill()
            proc.wait()


def match(engine, seed, left, right):
    with ExitStack() as stack:
        bots = [stack.enter_context(player(bot)) for bot in (left, right)]

        def orders(seat, turn, request):
            if turn == 0 and request.splitlines()[0] != stratum(seed):
                raise ValueError("Wrong fleet stratum")
            return bots[seat](turn, request)

        return play(engine, f"seed={seed}", orders)


def calibrate(name):
    active = baseline()
    folder, seeds = split(name, 6)
    report = {}
    with referee() as engine:
        for first, second in combinations((*FAMILIES, active), 2):
            outcomes = [0, 0, 0]
            for seed in seeds:
                for seat in (0, 1):
                    players = (first, second) if seat == 0 else (second, first)
                    _, scores = match(engine, seed, *players)
                    delta = scores[seat] - scores[1-seat]
                    outcomes[0 if delta > 0 else 1 if delta == 0 else 2] += 1
            label = f"{first} vs {second if isinstance(second, str) else 'active'}"
            report[label] = outcomes
            print(label, outcomes, flush=True)
    (folder / "calibration.json").write_text(json.dumps(report, indent=2))
    if any(report[f"{f} vs active"][0] / (2 * len(seeds)) < .20 for f in FAMILIES):
        raise ValueError("Exclude weak families before qualification")


if __name__ == "__main__":
    import sys
    calibrate(sys.argv[1])
