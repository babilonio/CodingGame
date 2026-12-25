"""Private cached inputs only. Emit aggregate command and outcome evidence."""
import argparse
import collections
import itertools
import json
from pathlib import Path
import sqlite3

SEEDS = (1212, 1010, 909, 307325112, 30599140, 1313, 1414)


def orders(log, seat):
    return [f['stdout'].splitlines()[:2] for f in log['frames']
            if f.get('agent') == seat and 'stdout' in f]


def stats(commands):
    groups = collections.Counter()
    trains = []
    longest = 0
    streak = 0
    for i, (action, train) in enumerate(commands):
        key = action.split()[2][0] if action.startswith('BUILD') else action[0]
        if action.startswith('MOVE'):
            key = 'walk'
        groups[key] += 1
        streak = streak + 1 if key == 'walk' else 0
        longest = max(longest, streak)
        if train.strip() != 'TRAIN':
            trains.append(i)
    return [groups[k] for k in ('M', 'T', 'B', 'walk')] + [longest, trains]


def replay(root):
    pairs = collections.defaultdict(list)
    for path in sorted(root.glob('replay-*.json')):
        data = json.loads(path.read_text())
        orig = data['original']
        if orig['options'] in {f'seed={s}' for s in SEEDS}:
            log = data['response']['log']
            side = orig['seat']
            pairs[orig['options']].append((data['sha256'][:7], log['scores'][::1-2*side],
                                           orders(log, side), orders(log, 1-side)))
    for seed, pair in sorted(pairs.items()):
        a, b = sorted(pair, reverse=True)
        print(seed, 'first difference', next((t for t, (x, y) in enumerate(zip(a[2], b[2]))
                                              if x != y), 'none'))
        for label, scores, ours, theirs in (a, b):
            print(label, scores, len(ours), stats(ours), stats(theirs)[-1])
            print(' '.join(f'{k}*{len(list(g))}' for k, g in itertools.groupby(
                (x.split()[1]+x.split()[2][0] if x.startswith('BUILD') else 'w')
                for x, _ in ours[:55])))


def telemetry(path):
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1', uri=True) as db:
        for row in db.execute("""
            SELECT result,count(*),round(avg(turns),1),sum(turns<=100 AND own_score=0),
                   round(avg(json_extract(metrics,'$.trains')),2),
                   round(avg(json_extract(metrics,'$.max_move_streak')),2),
                   sum(turns=250)
              FROM battles WHERE submission_id=42051591 GROUP BY result"""):
            print(*row)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('cache', type=Path)
    root = parser.parse_args().cache
    replay(root)
    telemetry(root.parent/'factory/telemetry.sqlite3')
