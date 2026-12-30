"""Isolated subprocesses. Fail the experiment on any protocol fault."""
from contextlib import ExitStack
from time import perf_counter_ns

from factory.arena import strict_bot_session
from factory.interactive import InteractionError
from ..contracts import responses
from .referee import Race, track


def match(seed, commands, timing=None):
    race = Race(track(seed))
    active = None
    try:
        with ExitStack() as stack:
            bots = []
            for active, cmd in enumerate(commands):
                bots.append(stack.enter_context(strict_bot_session(
                    cmd, expected_lines=2, turn_ms=75,
                    validator=lambda lines, _: responses(lines, 1))))
            while race.scores is None:
                moves = []
                for active, (decide, _) in enumerate(bots):
                    request = race.request(active)
                    start = perf_counter_ns()
                    moves.extend(decide(race.turn, request))
                    if timing is not None and active == timing["seat"]:
                        timing["ms"].append((perf_counter_ns()-start)/1e6)
                race.step(moves)
            active = None
    except (InteractionError, ValueError, OSError) as exc:
        # EOF drain / delayed output cannot safely be scored as a clean game.
        if active is None:
            raise RuntimeError("Race rejected at EOF") from exc
        race.scores = [int(i != active) for i in range(2)]
        raise RuntimeError(f"Elimination seat {active} turn {race.turn}: {exc}") from exc
    return race, [monitor.counters(race.turn) for _, monitor in bots]
