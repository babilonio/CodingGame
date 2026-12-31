"""Calibrated 4-player Wood 3 sparring panel and game runners."""
from functools import lru_cache
import random

from factory import arena
from factory.arena import strict_bot_session
from .. import reference
from ..contracts import ACTION_RE, responses
from .referee import Game, View, layout, stratum

DIRS = ((0, -1), (-1, 0), (1, 0), (0, 1))
DIRS_KITER = ((0, 1), (1, 0), (-1, 0), (0, -1))
DIRS_TURTLE = ((-1, 0), (1, 0), (0, -1), (0, 1))
DIRS_SHADOW = ((1, 0), (0, 1), (-1, 0), (0, -1))
INF = 10 ** 9
FAMILIES = ("kiter", "turtle", "shadow")
OPPONENTS = ("baseline", *FAMILIES)


def _walkable(grid, width, height, x, y):
    return 0 <= x < width and 0 <= y < height and grid[y][x] != "#"


def _degree(view, x, y):
    width, height, grid = view[0], view[1], view[2]
    return sum(1 for dx, dy in DIRS if _walkable(grid, width, height, x + dx, y + dy))


def _min_wanderer(view, x, y):
    wanderers = view[6]
    if not wanderers:
        return INF
    return min(abs(wx - x) + abs(wy - y) for _, wx, wy, _, _, _ in wanderers)


def _min_spawn(view, x, y):
    spawns = view[7]
    if not spawns:
        return 1000
    return min(abs(sx - x) + abs(sy - y) for sx, sy in spawns)


def _group_step(view, order):
    width, height, grid, own, others = view[0], view[1], view[2], view[4], view[5]
    _, ox, oy, _ = own
    for _, tx, ty, _ in others:
        if abs(tx - ox) + abs(ty - oy) <= 2:
            return "WAIT"
    if not others:
        return "WAIT"
    target = None
    best = INF
    for other in others:
        distance = abs(other[1] - ox) + abs(other[2] - oy)
        if distance < best:
            best = distance
            target = other
    tx, ty = target[1], target[2]
    best_distance = best
    best_x = best_y = None
    for dx, dy in order:
        nx, ny = ox + dx, oy + dy
        if not _walkable(grid, width, height, nx, ny):
            continue
        distance = abs(tx - nx) + abs(ty - ny)
        if distance < best_distance:
            best_distance = distance
            best_x, best_y = nx, ny
    if best_x is not None:
        return f"MOVE {best_x} {best_y}"
    return "WAIT"


def _flee(view, radius, order, use_spawns=False):
    width, height, grid, own = view[0], view[1], view[2], view[4]
    _, ox, oy, _ = own
    current = _min_wanderer(view, ox, oy)
    if current == INF or current > radius:
        return None
    def key(x, y):
        wander = _min_wanderer(view, x, y)
        spawn_score = -_min_spawn(view, x, y) if use_spawns else 0
        return (wander, spawn_score, _degree(view, x, y))
    best_key = key(ox, oy)
    best = (ox, oy)
    for dx, dy in order:
        nx, ny = ox + dx, oy + dy
        if not _walkable(grid, width, height, nx, ny):
            continue
        candidate = key(nx, ny)
        if candidate > best_key:
            best_key = candidate
            best = (nx, ny)
    if best == (ox, oy):
        return "WAIT"
    return f"MOVE {best[0]} {best[1]}"


def kiter(view):
    result = _flee(view, 5, DIRS, use_spawns=True)
    if result is not None:
        return result
    return _group_step(view, DIRS_KITER)


def turtle(view):
    result = _flee(view, 2, DIRS_TURTLE, use_spawns=False)
    if result is not None:
        return result
    return _group_step(view, DIRS_TURTLE)


def shadow(view):
    result = _flee(view, 4, DIRS_SHADOW, use_spawns=True)
    if result is not None:
        return result
    return _group_step(view, DIRS_SHADOW)


POLICIES = {
    "baseline": reference.decide,
    "kiter": kiter,
    "turtle": turtle,
    "shadow": shadow,
}


def _view(rows, own, others, wanderers, spawns=()):
    grid = tuple(rows)
    width, height = len(grid[0]), len(grid)
    spawn_cells = spawns or tuple((x, y) for y, row in enumerate(grid)
                                  for x, cell in enumerate(row) if cell == "w")
    return View(width, height, grid, (3, 1, 3, 40), own,
                tuple(others), tuple(wanderers), tuple(spawn_cells))


def probes():
    open_rows = ("." * 10,) * 10
    far = [(2, 0, 0, 250), (3, 9, 9, 250), (4, 0, 9, 250)]
    return [
        ("wanderer-3", _view(open_rows, (7, 5, 5, 250),
                             [(2, 8, 5, 250), *far[1:]], [(100, 5, 2, 40, 1, 7)])),
        ("wanderer-4", _view(open_rows, (7, 5, 5, 250),
                             [(2, 8, 5, 250), *far[1:]], [(100, 5, 1, 40, 1, 7)])),
        ("wanderer-5", _view(open_rows, (7, 5, 5, 250),
                             [(2, 5, 8, 250), *far[1:]], [(100, 5, 0, 40, 1, 7)])),
        ("wanderer-6", _view(open_rows, (7, 5, 5, 250),
                             [(2, 5, 8, 250), *far[1:]], [(100, 5, -1, 40, 1, 7)])),
        ("grouped", _view(open_rows, (7, 2, 2, 250),
                          [(2, 3, 2, 250), *far[1:]], [])),
        ("approach-tie", _view(open_rows, (7, 5, 5, 250),
                               [(2, 5, 8, 250), *far[1:]], [])),
        ("spawn-near", _view(open_rows, (7, 2, 2, 250),
                             [(2, 7, 7, 250), *far[1:]], [(100, 5, 5, 0, 0, -1)],
                             spawns=((5, 5), (9, 9)))),
        ("spawn-far", _view(open_rows, (7, 8, 8, 250),
                            [(2, 1, 1, 250), *far[1:]], [], spawns=((1, 1), (8, 0)))),
    ]


def distinctness():
    return arena.check_policy_distinctness(
        POLICIES, probes(),
        validate=lambda view, response: bool(ACTION_RE.fullmatch(response)),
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


def play_role(seed, seat, binary, opponent):
    game = Game(seed)
    policy = POLICIES[opponent]
    validator = lambda lines, request: responses(lines, 1)
    with strict_bot_session(
        [str(binary)], expected_lines=1, validator=validator,
        first_turn_ms=1000, turn_ms=50,
    ) as (decide, monitor):
        while not game.finished:
            actions = {}
            role_action = None
            if game.explorers[seat].alive:
                request = game.request_text(seat, initial=(game.turn == 0))
                lines = decide(game.turn, request)
                role_action = lines[0]
            for other_seat in range(4):
                if other_seat != seat and game.explorers[other_seat].alive:
                    actions[other_seat] = policy(game.view(other_seat))
            if role_action is not None:
                actions[seat] = role_action
            game.step(actions)
    warnings, faults = monitor.counters(monitor.replies)
    return game, warnings, faults
