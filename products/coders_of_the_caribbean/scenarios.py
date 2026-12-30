"""Public decision fixtures plus reproducible variable-length fleet sessions."""
import random


def wire(n, rows):
    return f"{n}\n{len(rows)}\n" + "\n".join(rows) + "\n"


def bow(n):
    rows = [f"{i*2} SHIP 3 {3+6*i} 0 0 53 1" for i in range(n)]
    rows.append("1 SHIP 20 18 3 0 65 0")
    rows.extend(f"{10+i} BARREL 5 {3+6*i} 20 0 0 0" for i in range(n))
    return wire(n, rows)


def examples():
    yield "bow", bow(1), ("FASTER",)
    yield "dry", wire(1, ["0 SHIP 0 0 2 2 1 1", "1 SHIP 22 20 5 0 5 0"]), ("WAIT",)
    yield "tie", wire(1, ["0 SHIP 10 11 3 0 80 1", "1 SHIP 20 0 0 2 72 0",
                         "4 BARREL 10 9 10 0 0 0", "7 BARREL 10 13 30 0 0 0"]), ("MOVE 10 9",)
    yield "fleet", bow(3), ("FASTER",) * 3


def strategy_cases():
    for name, turn, orders in examples():
        yield name, turn, orders if name in ("bow", "fleet") else None
    yield "impact", wire(1, ["2 SHIP 0 2 0 1 34 1", "1 SHIP 10 3 2 0 10 0",
                            "8 MINE 3 2 0 0 0 0", "9 CANNONBALL 1 2 1 1 0 0",
                            "10 CANNONBALL 0 0 1 0 0 0"]), None


def sequence():
    counts = (3, 2, 1)
    return "", [bow(n) for n in counts], [("FASTER",) * n for n in counts]


def batches(count, seed):
    rng = random.Random(seed)
    cells = [(x, y) for x in range(23) for y in range(21)]
    turns = []
    for i in range(count):
        n = 3 - (i % 3)
        rows = []
        positions = iter(rng.sample(cells, 50))
        for owner in (1, 0):
            for j in range(n if owner else 3):
                x, y = next(positions)
                rows.append(f"{2*j+1-owner} SHIP {x} {y} {rng.randrange(6)} {rng.randrange(3)} "
                            f"{rng.randint(1,100)} {owner}")
        for kind, size in (("MINE", 8), ("BARREL", rng.randint(0, 26)), ("CANNONBALL", 8)):
            for _ in range(size):
                x, y = next(positions)
                a = rng.randint(1, 30) if kind == "BARREL" else 0
                b = rng.randrange(5) if kind == "CANNONBALL" else 0
                rows.append(f"{10+len(rows)} {kind} {x} {y} {a} {b} 0 0")
        turns.append(wire(n, rows))
    yield "", turns
