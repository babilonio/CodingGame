"""Deterministic Wondev Woman examples drawn from the local referee."""
from .arena.greedy import choose
from .arena.referee import Game
from .contracts import parse_turn


def _case_from_game(game, seat):
    data = game.request(seat, first=True)
    grid, coords, legal = parse_turn(game.view_text(seat), game.size, game.units_per_player)
    action = choose(grid, coords[:game.units_per_player], legal)
    return data, (action,)


def _opening(seed=7, league="gold"):
    return Game(seed, league)


def _score_game():
    game = Game(7, "gold")
    # Force a scoring chance: unit already on height 2 beside a height 3 cell.
    game.height = [[0] * game.size for _ in range(game.size)]
    for y in range(game.size):
        for x in range(game.size):
            if game.height[y][x] is None:
                continue
    # Rebuild a compact 5x5 island if the seed map is larger.
    if game.size != 5:
        game.size = 5
        game.height = [[0] * 5 for _ in range(5)]
    game.pos = [[(1, 1), (3, 3)], [(0, 4), (4, 0)]]
    game.height[1][1] = 2
    game.height[1][2] = 3
    game.to_move = 0
    return game


def examples():
    gold = _opening(7, "gold")
    wood = _opening(3, "wood")
    score = _score_game()
    yield "gold-open", *_case_from_game(gold, 0)
    yield "wood-open", *_case_from_game(wood, 0)
    yield "score-now", *_case_from_game(score, 0)


def strategy_cases():
    yield from examples()
    fog = _opening(11, "gold")
    data = fog.request(0, first=True)
    yield "fog-open", data, None


def sequence():
    game = Game(7, "gold")
    geometry = game.init_text()
    turns = []
    expected = []
    # Player 0 only sees its own requests; feed three of its turns by simulating greedy replies.
    seen = 0
    first = True
    while seen < 3 and not game.done:
        seat = game.to_move
        view = game.view_text(seat)
        request = geometry + view if first and seat == 0 else view
        grid, coords, legal = parse_turn(view, game.size, game.units_per_player)
        action = choose(grid, coords[:game.units_per_player], legal)
        if seat == 0:
            turns.append(view if not first else view)
            if first:
                # sequence() geometry is separate; first turn is the view only.
                turns[-1] = view
                first = False
            expected.append((action,))
            seen += 1
        game.apply(seat, action)
    return geometry, turns, expected


def batches(count, seed):
    produced = 0
    cursor = seed
    while produced < count:
        game = Game(cursor, "gold")
        geometry = game.init_text()
        turns = []
        # Collect player-0 views from a greedy game. Each batch is one seat's stream.
        first = True
        views = []
        while not game.done and len(views) < max(1, count - produced):
            seat = game.to_move
            view = game.view_text(seat)
            grid, coords, legal = parse_turn(view, game.size, game.units_per_player)
            action = choose(grid, coords[:game.units_per_player], legal)
            if seat == 0:
                views.append(view)
            game.apply(seat, action)
        if not views:
            cursor += 1
            continue
        take = views[: count - produced]
        yield geometry, take
        produced += len(take)
        cursor += 1
