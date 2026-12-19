"""Fixed protocol examples and reproducible, synthetic decision probes."""
from pathlib import Path
from random import Random

HERE = Path(__file__).parent
MAP = (HERE / "map42.txt").read_text()
QUEENS = [(200, 200, 0, -1, 100), (1720, 800, 1, -1, 100)]
EMPTY = (-1, -1, -1, -1, -1, -1)
READY = (100, 3, 2, 0, 0, 0)
TOWER = (100, 3, 1, 0, 300, 240)
MINE = (80, 3, 0, 0, 1, -1)


def lines(rows):
    return "".join(" ".join(map(str, row)) + "\n" for row in rows)


def turn(sites, units, gold=100, touched=-1):
    return lines([(gold, touched), *sites, (len(units),), *units])


def examples():
    # Expected actions lock down existing behavior, including the open CR-001 question.
    yield "opening", MAP + turn([(i, *EMPTY) for i in range(24)], QUEENS), (
        "BUILD 7 BARRACKS-KNIGHT", "TRAIN")
    geometry = "2\n0 100 200 70\n1 700 300 70\n"
    queens = [(100, 300, 0, -1, 100), QUEENS[1]]
    for label, x in [("under-attack", 220), ("safe", 1100)]:
        units = [*queens, (x, 300, 1, 0, 30)]
        yield label, geometry + turn([(0, *TOWER), (1, *EMPTY)], units, 80, 0), (
            "BUILD 1 BARRACKS-KNIGHT", "TRAIN")
    for distance in [419, 420]:
        units = [*queens, (100 + distance, 300, 1, 0, 30)]
        kind = "TOWER" if distance == 419 else "MINE"
        yield f"danger-{distance}", geometry + turn([(0, *READY), (1, *EMPTY)], units, 80, 0), (
            f"BUILD 1 {kind}", "TRAIN 0")
    for label, mine, action in [
        ("mine-upgrade", MINE, "BUILD 0 MINE"),
        ("mine-full", (80, 3, 0, 0, 3, -1), "WAIT"),
        ("mine-depleted", (0, 3, 0, 0, 1, -1), "WAIT"),
    ]:
        yield label, geometry + turn([(1, *READY), (0, *mine)], queens, 20, 0), (action, "TRAIN")
    sites = [(0, *READY), (1, *READY), (2, 80, 3, 2, 0, 1, 0),
             (3, -1, -1, 2, 1, 0, 0), (4, 80, 3, 2, 0, 0, 2)]
    geometry = "5\n0 100 200 70\n1 700 300 70\n2 900 300 70\n3 1150 300 70\n4 1400 300 70\n"
    for gold, train in [(0, ""), (79, ""), (80, " 1"), (159, " 1"), (160, " 1 0"), (500, " 1 0")]:
        yield f"gold-{gold}", geometry + turn(sites, queens, gold, 0), ("WAIT", "TRAIN" + train)


def probes(count=1000, seed=42):
    """Independent snapshots with shuffled site order. No game physics implied."""
    rng = Random(seed)
    states = [EMPTY, EMPTY, (0, 2, -1, -1, -1, -1), READY,
              (80, 3, 2, 0, 2, 0), (100, 4, 2, 1, 0, 0),
              MINE, (60, 4, 0, 0, 4, -1), TOWER, (-1, -1, 1, 1, 250, 220)]
    for _ in range(count):
        sites = [(i, *rng.choice(states)) for i in range(24)]
        rng.shuffle(sites)
        units = [(rng.randint(30, 1890), rng.randint(30, 970), owner, kind, 50)
                 for owner, kind in [(0, -1), (1, -1)] +
                 [(rng.randrange(2), rng.randrange(3)) for _ in range(rng.randrange(16))]]
        yield turn(sites, units, rng.randrange(400), rng.randrange(-1, 24))
