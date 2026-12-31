"""COK-002 4-player Wood 3 panel, including chaser and COK-001 reference."""
from contextlib import ExitStack
from pathlib import Path

from factory import arena
from factory.arena import strict_bot_session
from ... import reference
from ...adapter import RUNS
from ...arena import panel as base_panel
from ...arena.referee import Game, View, layout, stratum
from ...contracts import ACTION_RE, responses

DIRS_CHASER = ((0, -1), (1, 0), (0, 1), (-1, 0))


def _chaser_group_step(view):
    width, height, grid, own, others = view[0], view[1], view[2], view[4], view[5]
    _, ox, oy, _ = own
    for _, tx, ty, _ in others:
        if abs(tx - ox) + abs(ty - oy) <= 2:
            return "WAIT"
    if not others:
        return "WAIT"
    target = None
    best = 10 ** 9
    for other in others:
        distance = abs(other[1] - ox) + abs(other[2] - oy)
        if distance < best:
            best = distance
            target = other
    tx, ty = target[1], target[2]
    best_distance = best
    best_x = best_y = None
    for dx, dy in DIRS_CHASER:
        nx, ny = ox + dx, oy + dy
        if not (0 <= nx < width and 0 <= ny < height) or grid[ny][nx] == "#":
            continue
        distance = abs(tx - nx) + abs(ty - ny)
        if distance < best_distance:
            best_distance = distance
            best_x, best_y = nx, ny
    if best_x is not None:
        return f"MOVE {best_x} {best_y}"
    return "WAIT"


def chaser(view):
    """Grouping-only family: ignores wanderers and closes to Manhattan <=2."""
    return _chaser_group_step(view)


FAMILIES = ("kiter", "turtle", "chaser", "shadow")
OPPONENTS = ("baseline", "kiter", "turtle", "chaser", "shadow", "cok001")
POLICIES = {
    "baseline": reference.decide,
    "kiter": base_panel.kiter,
    "turtle": base_panel.turtle,
    "shadow": base_panel.shadow,
    "chaser": chaser,
}


def probes():
    open_rows = ("." * 10,) * 10
    far = [(2, 0, 0, 250), (3, 9, 9, 250), (4, 0, 9, 250)]
    extra = [
        ("wanderer-2", base_panel._view(
            open_rows, (7, 5, 5, 250), [(2, 8, 5, 250), *far[1:]],
            [(100, 5, 3, 40, 1, 7)])),
        ("wanderer-3-opposite", base_panel._view(
            open_rows, (7, 5, 5, 250), [(2, 2, 5, 250), *far[1:]],
            [(100, 5, 2, 40, 1, 7)])),
    ]
    return base_panel.probes() + extra


def distinctness():
    return arena.check_policy_distinctness(
        POLICIES, probes(),
        validate=lambda view, response: bool(ACTION_RE.fullmatch(response)),
    )


def spec_for(seeds):
    return arena.MatrixSpec(
        layouts={f"L{i}": layout(seed).stratum for i, seed in enumerate(seeds)},
        opponents={field: field for field in OPPONENTS},
        profiles=("wood3",), seats=(0, 1, 2, 3), metrics={"spooks": "count"},
    )


def play_python(seed, policies):
    game = Game(seed)
    while not game.finished:
        actions = {}
        for seat in range(4):
            if game.explorers[seat].alive:
                actions[seat] = policies[seat](game.view(seat))
        game.step(actions)
    return game


def play_role(seed, seat, role_binary, field, cok001_binary=None):
    game = Game(seed)
    validator = lambda lines, request: responses(lines, 1)
    if field == "cok001":
        if cok001_binary is None:
            raise ValueError("cok001_binary required for cok001 field")
        with ExitStack() as stack:
            sessions = {}
            for s in range(4):
                binary = role_binary if s == seat else cok001_binary
                sessions[s] = stack.enter_context(strict_bot_session(
                    [str(binary)], expected_lines=1, validator=validator,
                    first_turn_ms=1000, turn_ms=50,
                ))
            while not game.finished:
                actions = {}
                for s in range(4):
                    if not game.explorers[s].alive:
                        continue
                    decide, _ = sessions[s]
                    request = game.request_text(s, initial=(game.turn == 0))
                    actions[s] = decide(game.turn, request)[0]
                game.step(actions)
        role_w, role_f = sessions[seat][1].counters(sessions[seat][1].replies)
        opp_w = sum(sessions[s][1].counters(sessions[s][1].replies)[0]
                    for s in range(4) if s != seat)
        opp_f = sum(sessions[s][1].counters(sessions[s][1].replies)[1]
                    for s in range(4) if s != seat)
        return game, role_w, role_f, opp_w, opp_f
    policy = POLICIES[field]
    with ExitStack() as stack:
        decide, monitor = stack.enter_context(strict_bot_session(
            [str(role_binary)], expected_lines=1, validator=validator,
            first_turn_ms=1000, turn_ms=50,
        ))
        while not game.finished:
            actions = {}
            role_action = None
            if game.explorers[seat].alive:
                request = game.request_text(seat, initial=(game.turn == 0))
                role_action = decide(game.turn, request)[0]
            for other_seat in range(4):
                if other_seat != seat and game.explorers[other_seat].alive:
                    actions[other_seat] = policy(game.view(other_seat))
            if role_action is not None:
                actions[seat] = role_action
            game.step(actions)
    role_w, role_f = monitor.counters(monitor.replies)
    return game, role_w, role_f, 0, 0
