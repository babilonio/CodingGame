"""Instrumented subprocess matches for the second campaign attempt."""
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from itertools import combinations
import json
import os
import select
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ, EVENT_WRITE
import subprocess
from tempfile import TemporaryFile
from time import monotonic

from factory import arena, interactive
from factory.runner import digest
from ...arena.matches import BUILD, RUNS, split, stratum
from ...arena.referee import play, referee
from ...contracts import check_action
from .parity import BASE

DIRECTORY = Path(__file__).parent
CANDIDATE = DIRECTORY / "candidate.cpp"
FAMILIES = ("incumbent", "hunter", "trapper")
PANEL = DIRECTORY / "panel.cpp"


def builds(candidate=True):
    programs = {"incumbent": (BASE, arena.STRICT)}
    for family in FAMILIES[1:]:
        programs[family] = (PANEL, (*arena.STRICT, "-DHUNTER=" + str(int(family == "hunter"))))
    if candidate:
        programs["candidate"] = (CANDIDATE, arena.STRICT)
    return programs


def binaries(candidate=True):
    result = {key: arena.ensure_verified_binary(src, BUILD / ("fleet-" + key), flags=flags)
              for key, (src, flags) in builds(candidate).items()}
    if digest(result["incumbent"].read_bytes()) != json.loads(
            BASE.with_name("evidence.json").read_bytes())["candidate_binary_sha256"]:
        raise ValueError("Incumbent binary mismatch")
    return result


@dataclass
class Monitor:
    replies: int = 0
    warnings: int = 0
    exited: bool = False

    def counters(self, turns):
        return self.warnings, int(not self.exited or self.replies != turns)


@contextmanager
def player(command, monitor):
    # Pump the two pipes with the same strict exchange as the Phase 2 runner.
    launch = monotonic()
    with TemporaryFile() as err, DefaultSelector() as selector, subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, bufsize=0
    ) as proc:
        for pipe in (proc.stdin, proc.stdout):
            os.set_blocking(pipe.fileno(), False)
        selector.register(proc.stdout, EVENT_READ)

        def decide(turn, request):
            if select.select([proc.stdout], [], [], 0)[0]:
                raise interactive.InteractionError("Unsolicited output or premature EOF")
            deadline = (launch + 1) if turn == 0 else monotonic() + .050
            selector.register(proc.stdin, EVENT_WRITE)
            data, _ = interactive._exchange(selector, proc, request.encode(),
                                            int(request.splitlines()[0]), deadline, 4096, 0)
            lines = data.decode().splitlines()
            check_action(lines, request, "")
            monitor.replies += 1
            return lines

        try:
            yield decide
            proc.stdin.close()
            # Drain to EOF, including a partial line or delayed bytes on the final turn.
            interactive._exchange(selector, proc, b"", 0, monotonic() + 1, 4096, 0)
            if proc.wait(timeout=1):
                raise interactive.InteractionError("Nonzero exit")
            monitor.exited = True
            err.seek(0)
            monitor.warnings = len(err.read().splitlines())
        finally:
            proc.kill()
            proc.wait()


def match(engine, seed, left, right):
    meters = [Monitor(), Monitor()]
    with ExitStack() as stack:
        bots = [stack.enter_context(player([bot], meter))
                for bot, meter in zip((left, right), meters)]

        def orders(seat, turn, request):
            if turn == 0 and request.splitlines()[0] != stratum(seed):
                raise ValueError("Wrong fleet stratum")
            return bots[seat](turn, request)

        turns, scores = play(engine, f"seed={seed}", orders)
    return turns, scores, [m.counters(turns) for m in meters]


def calibrate():
    programs = binaries(False)
    folder, seeds = split("calibration-03", 6)
    report = {}
    with referee() as engine:
        for a, b in combinations(FAMILIES, 2):
            outcomes = [0, 0, 0]
            for seed in seeds:
                for seat in (0, 1):
                    players = (a, b) if not seat else (b, a)
                    _, scores, counters = match(engine, seed, *(programs[x] for x in players))
                    if any(w or f for w, f in counters):
                        raise ValueError("Calibration warning or fault")
                    delta = scores[seat] - scores[1-seat]
                    outcomes[0 if delta > 0 else 1 if delta == 0 else 2] += 1
            report[f"{a} vs {b}"] = outcomes
            print(a, b, outcomes, flush=True)
    data = dict(wdl=report, binaries={k: digest(v.read_bytes()) for k, v in programs.items()},
                harness=digest((DIRECTORY / "matches.py").read_bytes()))
    (folder / "calibration.json").write_text(json.dumps(data, indent=2))
    if any(min(report["incumbent vs " + key][::2]) < 6 for key in FAMILIES[1:]):
        raise ValueError("Require at least six wins each way against the release")


if __name__ == "__main__":
    calibrate()
