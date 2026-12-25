"""One-step queen resets. No hidden unit, income or site state resets."""
import math
import re
import subprocess
import sys
import json
from pathlib import Path
from statistics import mean

pattern = re.compile(r'g=(\d+) inc=(\d+) mg=\d+ ts=(-?\d+) q=(\d+),(\d+),(\d+) '
                     r'eq=(\d+),(\d+),(\d+) my=\d+/(\d+)\((\d+)-(\d+)\).*? k=(\d+)\(min=(-?\d+)')


older = re.compile(r'g=(\d+) ts=(-?\d+) q=(\d+),(\d+),(\d+) eq=(\d+),(\d+),(\d+) '
                   r's=\d+/(\d+)/(\d+)/\d+ .*? u=\d+:(\d+),\d+,\d+ kd=(-?\d+)')


def parse(text, old):
    if not old:
        return list(map(int, pattern.search(text).groups()))
    a = list(map(int, older.search(text).groups()))
    return [a[0], a[8], *a[1:8], a[9], None, None, *a[10:]]


def check(path, binary, alt, old=False):
    data = json.loads(path.read_text())
    frames = data.get('response', data)['log']['frames'][1:]
    if 'GEO' not in frames[0].get('stderr', ''):
        frames = [f for i in range(0, len(frames), 2) for f in (frames[i+1], frames[i])]
    geo = frames[0]['stderr'].splitlines()[0].split()[1:]
    rows = [parse(f['stderr'], old) for f in frames[::2]]
    data = [str(len(geo)), *(re.sub('[:,]', ' ', item) for item in geo)]
    for i, row in enumerate(rows):
        data += [' '.join(map(str, row[:9])), frames[2*i]['stdout'], frames[2*i+1]['stdout']]
    out = subprocess.check_output([binary, *alt], input='\n'.join(data)+'\n', text=True)
    preds = [list(map(int, line.split())) for line in out.splitlines()]
    assert len(preds) == len(rows)
    metrics = {}
    for prev, row, pred in zip(rows, rows[1:], preds):
        def add(key, val):
            metrics.setdefault(key, []).append(val)
        add('touch', row[2] == pred[1])
        add('gold', row[0] == pred[2])
        add('income', row[1] == pred[3])
        add('towers', row[9] == pred[4] if old else row[9:12] == pred[4:7])
        add('knights', row[12] == pred[7])
        if row[12] and pred[7]:
            add('nearest MAE', abs(row[13]-pred[8]))
        for off in (0, 3):
            i = 3+off
            err = math.dist(row[i:i+2], pred[i+6:i+8])
            add('position MAE', err)
            add('within 2', err <= 2)
            add('hp', row[i+2] == pred[i+8])
            if row[i+2] < prev[i+2]:
                add('hp on damage', row[i+2] == pred[i+8])
                add('damage MAE', abs(row[i+2]-pred[i+8]))
    if old:
        return metrics
    print(path.stem, alt, {k: (len(v), round(mean(v), 4)) for k, v in metrics.items()})


if __name__ == '__main__':
    for seed in (101, 202):
        for args in ([], ['alternate']):
            check(Path(sys.argv[1])/f'cr003/diag/trace_boss_{seed}.json', sys.argv[2], args)

    extra = {}
    for path in sorted((Path(sys.argv[1])/'cr002/diag').glob('diag_*.json')):
        metrics = check(path, sys.argv[2], ['alternate'], True)
        for key, values in metrics.items():
            extra.setdefault(key, []).extend(values)
    print('additional diagnostics', {k: (len(v), round(mean(v), 4)) for k, v in extra.items()})
