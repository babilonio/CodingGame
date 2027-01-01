"""Strict local matches between subprocess bots and in-process policies."""
from contextlib import ExitStack
from time import perf_counter

from factory.arena import strict_bot_session
from factory.interactive import InteractionError

from ..contracts import check_action
from .greedy import choose
from .referee import Game

ERRORS = (InteractionError, OSError, ValueError)


def greedy_action(game, seat):
    grid, coords, legal = game.parse_view(seat)
    return choose(grid, coords[:game.units_per_player], legal)


def play(seed, commands, *, league="gold", first_ms=1000, turn_ms=50):
    game = Game(seed, league)
    started = [False, False]
    turns = [0, 0]
    times = [[], []]
    faults = [0, 0]
    with ExitStack() as stack:
        bots = [None, None]

        def launch(seat):
            cmd = commands[seat]
            if cmd is None or bots[seat] is not None:
                return
            geometry = game.init_text()

            def validator(lines, request, geometry=geometry):
                turn = request[len(geometry):] if request.startswith(geometry) else request
                return check_action(lines, turn, geometry)

            bots[seat] = stack.enter_context(strict_bot_session(
                cmd if isinstance(cmd, (list, tuple)) else [str(cmd)],
                expected_lines=1, validator=validator,
                first_turn_ms=first_ms, turn_ms=turn_ms,
            ))

        try:
            while not game.done:
                seat = game.to_move
                launch(seat)
                request = game.request(seat, first=not started[seat])
                started[seat] = True
                t0 = perf_counter()
                if bots[seat] is None:
                    action = greedy_action(game, seat)
                else:
                    decide, _ = bots[seat]
                    lines = decide(turns[seat], request)
                    turns[seat] += 1
                    action = lines[0]
                times[seat].append((perf_counter() - t0) * 1000)
                game.apply(seat, action)
        except ERRORS:
            faults[game.to_move] = 1
            game.done = True
    scores = game.result_scores()
    if faults[0] and not faults[1]:
        scores = [0, max(1, scores[1])]
    elif faults[1] and not faults[0]:
        scores = [max(1, scores[0]), 0]
    return dict(seed=seed, league=league, scores=scores, plies=game.ply,
                faults=faults, times=times, dead=list(game.dead))
