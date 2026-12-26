"""Generate balanced development and holdout splits once, rejecting all prior and live seeds."""
from collections import Counter
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
PANEL = ["empress", "rampart", "grow", "wall", "blitz"]
CONTROLS = ["42109365"]
LIVE_AND_DIAG_SEEDS = {
    202612263, 257591191, 248849677, 62181232, 955663780, 528903439, 461710456, 202612264,
    77, 101, 202, 75845794, 84586376, 173993932, 190217893, 195032638,
    202612261, 202612262, 242969558, 258374845, 303523289, 399739026,
    475470296, 475527303, 480132855, 491847731, 530145547, 537952865,
    714979406, 726842334, 730005581, 789357941, 815234871, 844936335,
}


def hp(seed):
    return 25 + 5 * ((((seed ^ 0x5deece66d) * 0x5deece66d + 11) % (1 << 48)) >> 44)


def excluded():
    prior = HERE.parent
    used = set(LIVE_AND_DIAG_SEEDS)
    old6 = json.loads((prior / "cr006/manifest.json").read_text())
    used.update(old6["dev"] + old6["holdout"])
    for name in ("development", "holdout"):
        used.update(json.loads((prior / f"cr005/{name}.json").read_text())["maps"])
    for name in ("dev", "holdout"):
        used.update(map(int, (prior / f"cr007/{name}.seeds").read_text().split()))
        used.update(map(int, (prior / f"cr008/{name}.seeds").read_text().split()))
    return used


def generate():
    used = excluded()
    rng = random.Random(900995)
    for name, count in [("dev", 3), ("holdout", 10)]:
        seeds = []
        counts = Counter()
        while len(seeds) < count * 16:
            seed = rng.randrange(1, 10**9)
            if seed not in used and counts[hp(seed)] < count:
                seeds.append(seed)
                counts[hp(seed)] += 1
                used.add(seed)
        yield name, seeds


def config():
    cfg = dict(seats=[0, 1], opponents=PANEL, controls=CONTROLS)
    for name, seeds in generate():
        assert list(map(int, (HERE / f"{name}.seeds").read_text().split())) == seeds
        cfg[name] = seeds
    return cfg


if __name__ == "__main__":
    for name, seeds in generate():
        with (HERE / f"{name}.seeds").open("x") as out:
            print(*seeds, sep="\n", file=out)
