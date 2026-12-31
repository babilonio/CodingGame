"""Frozen decisions and reproducible variable-line sessions."""
import random

from .contracts import HEIGHT, WIDTH

ZONES = ((500, 500), (3500, 500), (500, 1300), (3500, 1300))


def geometry(P, ID, D, zones):
    return f"{P} {ID} {D} {len(zones)}\n" + "".join(f"{x} {y}\n" for x, y in zones)


def turn(owners, drones):
    rows = "".join(f"{owner}\n" for owner in owners)
    rows += "".join(f"{x} {y}\n" for x, y in drones)
    return rows


def opening():
    drones = [(500, 350), (3500, 350), (500, 1150),
              (3500, 1300), (3400, 1300), (3600, 1300)]
    return geometry(2, 0, 3, ZONES), turn((-1, -1, -1, -1), drones)


def tie():
    drones = [(2000, 900), (100, 1700), (3900, 100),
              (0, 0), (3999, 1799), (2000, 0)]
    return geometry(2, 0, 3, ZONES), turn((-1, -1, -1, -1), drones)


def dense():
    zones = ((600, 400), (3400, 400), (600, 1400), (3400, 1400), (2000, 900))
    drones = [(0, 0), (10, 10), (20, 20),
              (100, 100), (110, 110), (120, 120),
              (600, 400), (3400, 400), (2000, 900),
              (3999, 1799), (3980, 1780), (3960, 1760)]
    return geometry(4, 2, 3, zones), turn((-1, 0, 1, -1, 2), drones)


def examples():
    g, t = opening()
    yield "opening", g + t, ("500 500", "3500 500", "500 1300")
    g, t = tie()
    yield "tie", g + t, ("500 500", "500 1300", "3500 500")
    g, t = dense()
    yield "dense", g + t, ("600 400", "3400 400", "2000 900")


def strategy_cases():
    g, t = opening()
    yield "opening", g + t, ("500 500", "3500 500", "500 1300")
    for name in ("tie", "dense"):
        for label, data, expected in examples():
            if label == name:
                yield name, data, None
    zones = ((500, 400), (1500, 400), (3500, 400), (500, 1400),
             (1500, 1400), (2500, 1400), (3500, 1400), (2000, 900))
    drones = [(10 * i, 1790 - 10 * i) for i in range(33)]
    yield "large", geometry(3, 1, 11, zones) + turn((-1,) * 8, drones), None


def sequence():
    g = geometry(2, 0, 3, ZONES)
    turns = [
        turn((-1, -1, -1, -1), [(500, 350), (3500, 350), (500, 1150),
                                (3500, 1300), (3400, 1300), (3600, 1300)]),
        turn((-1, -1, -1, -1), [(650, 350), (3350, 350), (650, 1150),
                                (3500, 1300), (3400, 1300), (3600, 1300)]),
        turn((-1, -1, -1, -1), [(450, 350), (3550, 350), (450, 1150),
                                (3500, 1300), (3400, 1300), (3600, 1300)]),
    ]
    expected = [
        ("500 500", "3500 500", "500 1300"),
        ("500 500", "3500 500", "500 1300"),
        ("500 500", "3500 500", "500 1300"),
    ]
    return g, turns, expected


def _zone_layout(rng, count):
    zones = []
    attempts = 0
    while len(zones) < count:
        attempts += 1
        if attempts > 20000:
            raise ValueError("Cannot place zones")
        x, y = rng.randrange(100, WIDTH - 100), rng.randrange(100, HEIGHT - 100)
        if all((x - zx) ** 2 + (y - zy) ** 2 >= 300 ** 2 for zx, zy in zones):
            zones.append((x, y))
    return tuple(zones)


def batches(count, seed):
    rng = random.Random(seed)
    remaining = count
    while remaining:
        P = rng.randint(2, 4)
        ID = rng.randrange(P)
        D = rng.randint(3, 11)
        Z = rng.randint(max(4, P + 1), 8)
        zones = _zone_layout(rng, Z)
        g = geometry(P, ID, D, zones)
        length = min(remaining, rng.randint(1, 60))
        turns = []
        for _ in range(length):
            owners = [rng.randrange(-1, P) for _ in range(Z)]
            drones = []
            for idx in range(P * D):
                if idx % 17 == 0:
                    x, y = (0, 0) if idx % 34 == 0 else (WIDTH - 1, HEIGHT - 1)
                else:
                    x = rng.randrange(WIDTH)
                    y = rng.randrange(HEIGHT)
                drones.append((x, y))
            turns.append(turn(owners, drones))
        yield g, turns
        remaining -= length
