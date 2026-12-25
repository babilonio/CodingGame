"""Batch an exact Cartesian product. Workers have no shared bot state."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import itertools
import json
from pathlib import Path
import subprocess
from build import HERE, OUT

HEADER = 'seed,hp,seat,opponent,policy,turns,own,enemy,score,early,lost,delay,income,spent,hits,knights,archers,giants\n'


def run(split, policies, jobs, stress, destination):
    cfg = json.loads((HERE/f'{split}.json').read_text())
    rows = [' '.join(map(str, r))+'\n' for r in itertools.product(
        cfg['maps'], cfg['hp'], cfg['seats'], cfg['opponents'], policies)]
    args = [OUT/'arena'] + (['stress'] if stress else [])

    def worker(i):
        return subprocess.check_output(args, input=''.join(rows[i::jobs]), text=True).splitlines()

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = sorted(itertools.chain.from_iterable(pool.map(worker, range(jobs))))
    assert len(results) == len(rows)
    destination.write_text(HEADER+'\n'.join(results)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('split', choices=['development', 'holdout'])
    parser.add_argument('output', type=Path)
    parser.add_argument('policies', nargs='+')
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--stress', action='store_true')
    args = parser.parse_args()
    run(args.split, args.policies, args.jobs, args.stress, args.output)
