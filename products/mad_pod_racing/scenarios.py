"""Frozen decisions and random sessions including out-of-bounds pods."""
import random

TRACK = "3\n3\n1000 1000\n9000 1000\n12000 8000\n"
ENEMY = "1000 4500 0 0 0 2\n3000 4500 0 0 0 2\n"


def sequence():
    turns = [f"{1000+t*500} 1000 {t*100} 0 0 1\n2000 8000 0 0 0 2\n" + ENEMY for t in range(3)]
    return TRACK, turns, [("9000 1000 BOOST", "12000 8000 100"),
                          ("8700 1000 100", "12000 8000 100"),
                          ("8400 1000 100", "12000 8000 100")]


def examples():
    header, turns, actions = sequence()
    yield "launch", header + turns[0], actions[0]
    yield "drift", TRACK + "17000 1000 -500 90 0 0\n1000 -50 0 -10 90 0\n" + ENEMY, (
        "2500 730 0", "1000 1030 100")


def strategy_cases():
    yield next(examples())
    for name, data, _ in list(examples())[1:]:
        yield name, data, None
    yield "pack", TRACK + "".join(f"{i*800} 3000 400 0 359 1\n" for i in range(4)), None


def batches(count, seed):
    rng = random.Random(seed)
    while count:
        n = rng.randint(2, 8)
        header = f"3\n{n}\n" + "".join(f"{i*2000+800} {rng.randrange(9000)}\n" for i in range(n))
        turns = []
        for t in range(min(count, 150)):
            turns.append("".join(f"{rng.randrange(-3000,19000)} {rng.randrange(-2000,11000)} "
                                 f"{rng.randint(-1100,1100)} {rng.randint(-1100,1100)} "
                                 f"{rng.randrange(360) if t else -1} {rng.randrange(n)}\n"
                                 for _ in range(4)))
        yield header, turns
        count -= len(turns)
