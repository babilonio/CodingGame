"""Small decision contracts and deterministic Silver snapshots, independent of bot.cpp."""
from random import Random

FRUITS = ("PLUM", "LEMON", "APPLE", "BANANA")
EMPTY = (0,) * 6
MAP = """16 8
................
.0..............
...~............
.......#........
.....+..........
................
..............1.
................
"""


def troll(x=2, y=1, *, uid=0, owner=0, skills=(2, 3, 2, 1), load=EMPTY):
    return (uid, owner, x, y, *skills, *load)


def turn(*units, trees=(), stock=EMPTY, rivals=None):
    if rivals is None:
        rivals = [troll(14, 6, uid=1, owner=1)]
    rows = (stock, EMPTY, [len(trees)], *trees, [len(units) + len(rivals)], *units, *rivals)
    return "".join(" ".join(map(str, row)) + "\n" for row in rows)


def examples():
    ripe = ("PLUM", 2, 1, 4, 12, 3, 1)
    full = (0, 0, 0, 0, 0, 3)
    one = (0, 1, 0, 0, 0, 0)
    cases = [
        ("harvest", turn(troll(), trees=[ripe]), "HARVEST 0"),
        ("full-load", turn(troll(load=full), trees=[ripe]), "DROP 0"),
        ("top-off", turn(troll(load=one), trees=[ripe]), "HARVEST 0"),
        ("bank", turn(troll(load=one)), "DROP 0"),
        ("return", turn(troll(6, 1, load=full)), "MOVE 0 2 1"),
        ("route", turn(troll(1, 1), trees=[("BANANA", 8, 2, 4, 6, 2, 1)]), "MOVE 0 8 2"),
        ("no-iron", turn(troll(), stock=(3, 3, 3, 0, 0, 0)), "MOVE 0 8 4"),
        ("train", turn(troll(), stock=(3, 3, 3, 0, 1, 0)), "MOVE 0 8 4;TRAIN 1 1 1 0"),
        ("seed", turn(troll(), stock=(0, 0, 4, 0, 0, 0)), "PICK 0 APPLE"),
        ("two-workers", turn(troll(uid=6), troll(1, 2, uid=4, load=one),
                             trees=[ripe]), "HARVEST 6;DROP 4"),
        ("contest", turn(troll(), trees=[ripe], rivals=[troll(2, 1, uid=1, owner=1)]),
         "HARVEST 0"),
        ("no-fruit", turn(troll(), trees=[("PLUM", 2, 1, 1, 6, 0, 8)]), "MOVE 0 8 4"),
    ]
    for name, state, expected in cases:
        yield name, MAP + state, expected


def strategy_cases():
    for name, data, expected in examples():
        yield name, data, None if name in {"route", "no-fruit"} else expected


def sequence():
    # A worker reserves a seed, walks to water and plants it, then harvests a nearby tree.
    apple = (0, 0, 1, 0, 0, 0)
    turns = [turn(troll(), stock=(0, 0, 4, 0, 0, 0)),
             turn(troll(load=apple), stock=(0, 0, 3, 0, 0, 0)),
             turn(troll(2, 2, load=apple), stock=(0, 0, 3, 0, 0, 0)),
             turn(troll(2, 1), trees=[("PLUM", 2, 1, 4, 12, 3, 2)])]
    return MAP, turns, ["PICK 0 APPLE", "MOVE 0 2 2", "PLANT 0 APPLE", "HARVEST 0"]


def batches(count, seed):
    """Use a fresh process every 300 turns. Prefixes are stable for the probe command."""
    rng = Random(seed)
    while count:
        height = rng.randint(8, 11)
        width = 2 * height
        cells = [(x, y) for y in range(height) for x in range(width)]
        rng.shuffle(cells)
        terrain = {cells.pop(): c for c in "01+++~~~~~######"}
        grid = ["".join(terrain.get((x, y), ".") for x in range(width)) for y in range(height)]
        geometry = f"{width} {height}\n" + "\n".join(grid) + "\n"
        batch = []
        for _ in range(min(count, 300)):
            trees = []
            for x, y in rng.sample(cells, rng.randrange(3, 19)):
                size = rng.randint(1, 4)
                kind = rng.randrange(4)
                health = (4 + 2*size, 4 + 2*size, 8 + 3*size, 2 + size)[kind]
                trees.append((FRUITS[kind], x, y, size, rng.randint(1, health),
                              rng.randrange(4) if size == 4 else 0, rng.randrange(7)))
            sides = []
            for owner in (0, 1):
                units = []
                for i, pos in enumerate(rng.sample(cells, rng.randint(1, 11))):
                    capacity = rng.randint(1, 5)
                    skills = (rng.randint(1, 4), capacity, rng.randint(1, 3), rng.randrange(4))
                    load = [0] * 6
                    if rng.random() < .38:
                        load[rng.randrange(6)] = rng.randint(1, capacity)
                    units.append(troll(*pos, uid=2*i+owner, owner=owner, skills=skills, load=load))
                sides.append(units)
            stock = [rng.randrange(22) for _ in range(6)]
            batch.append(turn(*sides[0], trees=trees, stock=stock, rivals=sides[1]))
        yield geometry, batch
        count -= len(batch)
