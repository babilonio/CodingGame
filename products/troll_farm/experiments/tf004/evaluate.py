"""Paired panel benchmark, standard library only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from io import StringIO
from pathlib import Path
from random import Random
from statistics import mean
import subprocess

HERE = Path(__file__).resolve().parent
FIELDS = ('seed seat policy family own opp turns wood blocked failed idle mined iron '
          'planted apples age cycle hires first shared otherFailed').split()


def read(data):
    rows = {}
    for raw in csv.DictReader(StringIO(data), fieldnames=FIELDS):
        row = {k: v if k == 'policy' else int(v) for k,v in raw.items()}
        key = tuple(row[k] for k in FIELDS[:4])
        assert key not in rows
        row['mp'] = (row['own'] > row['opp']) + .5*(row['own'] == row['opp'])
        rows[key] = row
    return rows


def interval(values):
    rng = Random(995)
    means = sorted(sum(rng.choices(values, k=len(values)))/len(values) for _ in range(10000))
    return [round(x,6) for x in (mean(values),means[249],means[9749])]


def report(data, seeds, names):
    rows = read(data)
    expected = {(z,s,n,f) for z in seeds for s in range(2) for n in names
                for f in ([4] if n == 'direct' else [5,6] if n == 'historical' else range(4))}
    assert rows.keys() == expected
    for n in names:
        r = [v for k,v in rows.items() if k[2] == n]
        print(n, ' '.join(f'{k}={mean(x[k] for x in r):.4f}' for k in ['mp','own','opp','wood',
              'idle','mined','iron','planted','apples','hires','first','shared']),
              *(f'{k}={sum(x[k] for x in r)}' for k in ('blocked','failed','cycle','otherFailed')),
              'maxAge',max(x['age'] for x in r))
    def groups(n, fs, ss):
        return [mean(rows[z,s,n,f]['mp'] for s in ss for f in fs) for z in seeds]
    if names == ['baseline'] or 'direct' in names:
        qualifying = names == ['baseline']
        deltas = []
        for f in [None,0,1,2,3]:
            for s in [None,0,1]:
                fs, ss = range(4) if f is None else [f], range(2) if s is None else [s]
                b = groups('baseline', fs, ss)
                a = [1-v for v in b] if qualifying else groups('main', fs, ss)
                delta = [x-y for x,y in zip(a,b)]
                deltas.append(mean(delta))
                print(f,s,*(round(mean(x),6) for x in [b,a,delta]))
                if f is None and s is None:
                    ci = interval(a if qualifying else delta)
                    print('map CI', ci)
        if qualifying:
            print('qualified', ci[0]>=.65 and ci[1]>.5 and sum(v>0 for v in deltas[3::3])>=2)
        else:
            direct = interval(groups('direct',[4],range(2)))
            print('direct CI', direct)
            print('panel + direct gates',ci[1]>0 and min(deltas)>=-.05 and direct[0]>.5
                  and not any(x['cycle'] or x['failed'] or x['blocked'] for x in rows.values()
                              if x['policy'] != 'baseline'))


def play(args):
    binary,names,seed = args
    return subprocess.check_output([binary,*names], input=f'{seed}\n', text=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('binary')
    parser.add_argument('split', choices=['qualification','dev','holdout'])
    parser.add_argument('csv', type=Path)
    parser.add_argument('variants', nargs='*')
    parser.add_argument('--audit', action='store_true')
    args = parser.parse_args()
    seeds = list(map(int,(HERE / (args.split+'.seeds')).read_text().split()))
    names = {'qualification':['baseline'], 'dev':args.variants,
             'holdout':['baseline','main','direct','historical']}[args.split]
    assert names and len(seeds) == len(set(seeds))
    if not args.audit:
        if args.split == 'holdout':
            subprocess.run(['sha256sum','-c','freeze.sha256'],cwd=HERE,check=True)
        with args.csv.open('x') as out, ProcessPoolExecutor(8) as pool:
            for chunk in pool.map(play, [(args.binary,names,z) for z in seeds]):
                out.write(chunk)
    report(args.csv.read_text(),seeds,names)
