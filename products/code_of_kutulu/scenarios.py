"""Deterministic Wood 3 protocol examples and reproducible sessions."""
import random

from .contracts import LINES  # noqa: F401  (re-exported through adapter)


OPEN10 = (
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
)
UNKNOWN10 = (
    "....U.....",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
)
CORRIDOR10 = (
    "..........",
    "..........",
    "..........",
    "..........",
    "..........",
    "....#.#...",
    "..........",
    "..........",
    "..........",
    "..........",
)
PARAMS = (3, 1, 3, 40)


def _geometry(rows, params=PARAMS):
    return f"{len(rows[0])}\n{len(rows)}\n" + "\n".join(rows) + "\n" + \
        " ".join(str(value) for value in params) + "\n"


def _turn(entities):
    out = [str(len(entities))]
    out.extend(" ".join(str(field) for field in entity) for entity in entities)
    return "\n".join(out) + "\n"


def _explorer(eid, x, y, sanity=250):
    return ("EXPLORER", eid, x, y, sanity, 0, 0)


def _wanderer(eid, x, y, timer=40, state=1, target=7):
    return ("WANDERER", eid, x, y, timer, state, target)


def examples():
    yield "grouped-wait", _geometry(OPEN10) + _turn([
        _explorer(7, 2, 2), _explorer(2, 3, 2), _explorer(3, 8, 8), _explorer(4, 9, 9),
    ]), ("WAIT",)
    yield "approach", _geometry(OPEN10) + _turn([
        _explorer(7, 1, 1), _explorer(2, 4, 1), _explorer(3, 9, 9), _explorer(4, 8, 9),
    ]), ("MOVE 2 1",)
    yield "wanderer-boundary", _geometry(CORRIDOR10) + _turn([
        _explorer(7, 5, 5), _explorer(2, 0, 0), _explorer(3, 9, 0), _explorer(4, 0, 9),
        _wanderer(100, 5, 2),
    ]), ("MOVE 5 6",)
    yield "wanderer-far-grouped", _geometry(OPEN10) + _turn([
        _explorer(7, 2, 2), _explorer(2, 2, 4), _explorer(3, 8, 8), _explorer(4, 9, 9),
        _wanderer(100, 7, 7),
    ]), ("WAIT",)
    yield "unknown-tolerated", _geometry(UNKNOWN10) + _turn([
        _explorer(7, 2, 2), _explorer(2, 3, 2), _explorer(3, 8, 8), _explorer(4, 9, 9),
        ("GHOST", 99, 2, 3, 0, 0, 0),
    ]), ("WAIT",)


def strategy_cases():
    yield from examples()
    yield "flexible-wall", _geometry(OPEN10) + _turn([
        _explorer(7, 1, 1), _explorer(2, 9, 8), _explorer(3, 9, 9), _explorer(4, 8, 9),
        _wanderer(100, 4, 4), ("SHELTER", 101, 5, 5, 7, 0, -1),
    ]), None


def sequence():
    geometry = _geometry(CORRIDOR10)
    turns = [
        _turn([
            _explorer(7, 5, 5), _explorer(2, 5, 8), _explorer(3, 0, 0), _explorer(4, 0, 9),
            _wanderer(100, 5, 2, 40, 1, 7),
        ]),
        _turn([
            _explorer(7, 5, 6), _explorer(2, 5, 8), _explorer(3, 0, 0), _explorer(4, 0, 9),
            _wanderer(100, 9, 9, 39, 1, 7),
        ]),
        _turn([
            _explorer(7, 5, 6), _explorer(2, 5, 8), _explorer(3, 0, 0), _explorer(4, 0, 9),
            _wanderer(100, 9, 8, 38, 1, 7),
        ]),
    ]
    expected = [("MOVE 5 6",), ("WAIT",), ("WAIT",)]
    return geometry, turns, expected


def _random_geometry(rng):
    width = rng.randint(10, 24)
    height = rng.randint(10, 20)
    rows = [["#" if rng.random() < 0.14 else "." for _ in range(width)]
            for _ in range(height)]
    cells = [(x, y) for y in range(height) for x in range(width) if rows[y][x] != "#"]
    if len(cells) < 8:
        for y in range(min(height, 4)):
            for x in range(min(width, 4)):
                rows[y][x] = "."
        cells = [(x, y) for y in range(height) for x in range(width) if rows[y][x] != "#"]
    spawn_count = rng.randint(0, 8)
    for x, y in rng.sample(cells, min(spawn_count, len(cells))):
        rows[y][x] = "w"
    for _ in range(rng.randint(0, 6)):
        x, y = rng.choice(cells)
        if rows[y][x] == ".":
            rows[y][x] = "U"
    params = (rng.choice([1, 2, 3, 4]), rng.choice([1, 2]), rng.randint(1, 5), rng.randint(10, 50))
    return width, height, ["".join(row) for row in rows], cells, params


def _random_turn(rng, cells):
    own_id = rng.randint(1, 40)
    ids = [own_id]
    while len(ids) < 4:
        value = rng.randint(1, 60)
        if value not in ids:
            ids.append(value)
    entities = []
    for index, eid in enumerate(ids):
        x, y = rng.choice(cells)
        entities.append(_explorer(eid, x, y, rng.randint(1, 250)))
    extra = rng.randint(0, 4)
    for _ in range(extra):
        eid = rng.randint(61, 200)
        x, y = rng.choice(cells)
        entities.append(_wanderer(
            eid, x, y, rng.randint(0, 40), rng.choice([0, 1]), rng.choice([-1, *ids])
        ))
    if rng.random() < 0.20:
        entities.append(("RELIC", rng.randint(201, 250), rng.choice(cells)[0],
                         rng.choice(cells)[1], rng.randint(0, 9), 0, -1))
    return _turn(entities)


def batches(count, seed):
    if count < 1:
        return
    rng = random.Random(seed)
    remaining = count
    while remaining > 0:
        size = min(100, remaining)
        width, height, rows, cells, params = _random_geometry(rng)
        geometry = _geometry(rows, params)
        turns = [_random_turn(rng, cells) for _ in range(size)]
        yield geometry, turns
        remaining -= size
