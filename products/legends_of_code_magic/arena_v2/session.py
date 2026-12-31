"""One strict process per player per game, including shutdown."""
from time import monotonic
from subprocess import TimeoutExpired

from factory.arena import strict_bot_session
from factory.interactive import InteractionError
from .referee import Game

ERRORS = (InteractionError, OSError, ValueError, TimeoutExpired)


def play(seed, mode, commands, *, record=False):
    game = Game(seed, mode)
    launches, sessions, players = [], [], []
    times = [[], []]
    faults = [False, False]
    trace = []
    try:
        for cmd in commands:
            launches.append(monotonic())
            session = strict_bot_session(cmd, first_turn_ms=1000, turn_ms=1000)
            players.append(session.__enter__())
            sessions.append(session)
        while game.winner is None:
            seat = game.seat
            frame = game.frame()
            index = len(times[seat])
            start = monotonic() if index else launches[seat]
            try:
                line, = players[seat][0](index, frame)
                elapsed = 1000 * (monotonic() - start)
                times[seat].append(elapsed)
                if elapsed > (1000 if index in (0, 30) else 100):
                    raise InteractionError("Turn deadline")
                if record:
                    trace.append((frame, line))
                game.step(line)
            except ERRORS:
                faults[seat] = True
                game.winner = 1 - seat
    finally:
        for seat, session in enumerate(sessions):
            try:
                session.__exit__(None, None, None)
            except ERRORS:
                faults[seat] = True
    for seat, (_, monitor) in enumerate(players):
        warnings, fault = monitor.counters(len(times[seat]))
        faults[seat] |= bool(warnings)
        faults[seat] |= bool(fault)
    return dict(winner=game.winner, turns=len(times[0])+len(times[1]), warnings=game.warnings,
                faults=list(map(int, faults)), times=times, trace=trace)
