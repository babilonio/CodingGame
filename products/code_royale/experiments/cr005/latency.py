"""Run from the root with PYTHONPATH=. after building the arena."""
import itertools
import json
from math import ceil
import subprocess
import sys
from pathlib import Path
from build import HERE, OUT, SOURCES, CXX
from factory.interactive import interact
from products.code_royale.adapter import check_action
from products.code_royale.scenarios import MAP, probes


def session(seed, hp, seat, policy):
    dump = subprocess.check_output([OUT/'protocol', str(seed), str(hp), str(seat), policy], text=True)
    stream = iter(dump.splitlines(keepends=True))
    count = next(stream)
    geometry = count + ''.join(itertools.islice(stream, int(count)))
    turns, expected = [], []
    for line in stream:
        sites = ''.join(itertools.islice(stream, int(count)))
        size = next(stream)
        units = ''.join(itertools.islice(stream, int(size)))
        turns.append(line+sites+size+units)
        expected.append([next(stream).strip(), next(stream).strip()])
    return geometry, turns, expected


def run(policy, geometry, turns, expected=None):
    timings = []
    for _ in range(2 if policy == 'candidate' else 1):
        replies = interact([OUT/policy], [geometry+turns[0], *turns[1:]], lines=2,
                           first_timeout=1.0, turn_timeout=0.05)
        for turn, reply in zip(turns, replies):
            check_action(reply.lines, turn, geometry)
        actual = [r.lines for r in replies]
        if expected is not None and actual != expected:
            raise ValueError(f'{policy} protocol mismatch')
        expected = actual
        timings.append([r.elapsed_ms for r in replies])
    return timings


def distribution(values):
    values.sort()
    return dict(n=len(values), **{f'p{p}': round(values[ceil(len(values)*p/100)-1], 4)
                                 for p in (50, 95, 99, 100)})


if __name__ == '__main__':
    subprocess.run([*CXX, '-I', OUT, HERE/'protocol.cpp', '-o', OUT/'protocol'], check=True)
    cfg = json.loads((HERE/'development.json').read_text())
    for name, (path, _) in SOURCES.items():
        subprocess.run([*CXX, path or Path(sys.argv[1]), '-o', OUT/name], check=True)
        print(name, sum(len(run(name, *session(seed, 55, seat, name))[0])
                        for seed in cfg['maps'][:4] for seat in (0, 1)))
    timings = []
    for seed, hp, seat in itertools.product(cfg['maps'], cfg['hp'], cfg['seats']):
        timings += run('candidate', *session(seed, hp, seat, 'candidate'))
    timings += run('candidate', MAP, list(probes(10000, 995)))
    first = distribution([r[0] for r in timings])
    later = distribution([x for r in timings for x in r[1:]])
    print('first', first, 'later', later)
    assert first['p100'] < 1000 and later['p100'] < 50 and later['p99'] < 35
