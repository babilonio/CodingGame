"""Strict local match runner: subprocess binaries and in-process policies."""
import re
from subprocess import TimeoutExpired
from time import monotonic

from factory.arena import strict_bot_session
from factory.interactive import InteractionError

from ..contracts import HEIGHT, WIDTH
from .panel import FAMILIES, make_policy, observe
from .referee import Game

ERRORS = (InteractionError, OSError, ValueError, TimeoutExpired)
LINE = re.compile(r"[0-9]+ [0-9]+", re.ASCII)


def validate_orders(lines, count):
    if len(lines) != count:
        raise ValueError("Wrong drone count")
    for line in lines:
        if not LINE.fullmatch(line):
            raise ValueError("Invalid response syntax")
        x, y = map(int, line.split())
        if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            raise ValueError("Invalid response range")
    return tuple((int(line.split()[0]), int(line.split()[1])) for line in lines)


def validate_policy_orders(orders, count):
    if not isinstance(orders, (list, tuple)) or len(orders) != count:
        raise ValueError("Wrong policy order count")
    result = []
    for x, y in orders:
        if type(x) is not int or type(y) is not int or not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            raise ValueError("Illegal policy target")
        result.append((x, y))
    return tuple(result)


def play(seed, players, *, game=None):
    game = Game(seed) if game is None else game
    P, D = game.P, game.D
    if not isinstance(players, (list, tuple)) or len(players) != P:
        raise ValueError("Expected one player per seat")
    policies, commands = [], []
    for spec in players:
        if isinstance(spec, str) and spec in FAMILIES:
            policies.append(make_policy(spec))
            commands.append(None)
        elif hasattr(spec, "act"):
            policies.append(spec)
            commands.append(None)
        elif isinstance(spec, (list, tuple)):
            policies.append(None)
            commands.append([str(x) for x in spec])
        else:
            policies.append(None)
            commands.append([str(spec)])

    times = [[] for _ in range(P)]
    faults = [0] * P
    warnings = [0] * P
    sessions = [None] * P
    monitors = [None] * P
    deciders = [None] * P
    aborted = False
    try:
        for seat in range(P):
            if commands[seat] is None:
                continue
            session = strict_bot_session(
                commands[seat],
                expected_lines=D,
                validator=lambda lines, _request, d=D: validate_orders(lines, d),
                first_turn_ms=1000,
                turn_ms=100,
                max_bytes=4096,
            )
            decide, monitor = session.__enter__()
            sessions[seat], deciders[seat], monitors[seat] = session, decide, monitor
        while not game.done and not aborted:
            orders = []
            for seat in range(P):
                request = game.request(seat)
                start = monotonic()
                try:
                    if policies[seat] is not None:
                        targets = validate_policy_orders(
                            policies[seat].act(observe(game, seat)), D
                        )
                    else:
                        lines = deciders[seat](game.round, request)
                        targets = validate_orders(lines, D)
                    times[seat].append(1000.0 * (monotonic() - start))
                except ERRORS:
                    faults[seat] = 1
                    aborted = True
                    break
                orders.append(targets)
            if aborted:
                break
            game.step(orders)
    finally:
        for seat in range(P):
            if sessions[seat] is not None:
                try:
                    sessions[seat].__exit__(None, None, None)
                except ERRORS:
                    faults[seat] = 1
                monitor = monitors[seat]
                if monitor is not None:
                    w, fault = monitor.counters(len(times[seat]))
                    warnings[seat] += w
                    faults[seat] |= int(bool(fault))
    return {
        "seed": getattr(game, "seed", seed),
        "P": P,
        "D": D,
        "Z": game.Z,
        "turns": game.round,
        "scores": list(game.scores),
        "owners": list(game.owners),
        "warnings": warnings,
        "faults": faults,
        "times": times,
        "aborted": aborted,
    }
