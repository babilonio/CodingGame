"""Export anonymized offline endpoints and first-twelve-turn diagnostic differences."""
import contextlib
import csv
import io
from pathlib import Path
import sys
from build import HERE, OUT
from report import matches, CFG
from validate import replay, read, expected


def endpoints():
    names = [*CFG['controls'], 'candidate']
    fields = ['turns','own','enemy','warnings','oppWarn']
    with (HERE/'endpoints.csv').open('w') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['model','seed','seat','opponent','hp',*(f'{n}_{f}' for n in names for f in fields)])
        for model, records in matches(OUT/'holdout.csv','holdout').items():
            for key, row in records['candidate'].items():
                writer.writerow([model,*key,row['hp'],*(records[n][key][f] for n in names for f in fields)])


def diffs(root):
    with (HERE/'turn_diffs.csv').open('w') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['seed','turn','before','after'])
        paths = sorted([*(root/'cr002/diag').glob('diag_*.json'), *(root/'cr003/diag').glob('trace_*.json')])
        assert len(paths) == 8
        for path in paths:
            data = read(path)
            frames = data['frames'][1:]
            seat = next(i for i in range(2) if 'GEO' in frames[i].get('stderr',''))
            with contextlib.redirect_stdout(io.StringIO()):
                runs = [replay(path, m)[3] for m in ['before','live-Gold']]
            for i, frame in enumerate(frames[seat::2][:12]):
                obs = expected(frame['stderr'])
                errors = [' '.join(f'{k}={v}/{r[i][k]}' for k,v in obs.items() if v != r[i][k]) for r in runs]
                writer.writerow([int(data['game_options'].split('=')[1]),i+1,*errors])


if __name__ == '__main__':
    endpoints()
    if len(sys.argv)>1:
        diffs(Path(sys.argv[1]))
