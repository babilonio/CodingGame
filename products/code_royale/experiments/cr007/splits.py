"""Generate once, before development. Reject all prior seeds."""
from collections import Counter
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
PANEL = ['denial','siege','fortress','tempo','waves','economy','adaptive','42109365']
CONTROLS = ['42051591','42109100','42109365']


def hp(seed):
    return 25 + 5*((((seed ^ 0x5deece66d)*0x5deece66d + 11) % (1 << 48)) >> 44)


def generate():
    prior = HERE.parent
    old = json.loads((prior/'cr006/manifest.json').read_text())
    used = set(old['dev'] + old['holdout'])
    for name in ['development','holdout']:
        used.update(json.loads((prior/f'cr005/{name}.json').read_text())['maps'])
    rng = random.Random(700995)
    for name, count in [('dev',3), ('holdout',8)]:
        seeds = []
        counts = Counter()
        while len(seeds) < count*16:
            seed = rng.randrange(1,10**9)
            if seed not in used and counts[hp(seed)] < count:
                seeds.append(seed)
                counts[hp(seed)] += 1
                used.add(seed)
        yield name, seeds


def config():
    cfg = dict(seats=[0,1], opponents=PANEL, controls=CONTROLS)
    for name, seeds in generate():
        assert list(map(int,(HERE/f'{name}.seeds').read_text().split())) == seeds
        cfg[name] = seeds
    return cfg


if __name__ == '__main__':
    for name, seeds in generate():
        with (HERE/f'{name}.seeds').open('x') as out:
            print(*seeds, sep='\n', file=out)
