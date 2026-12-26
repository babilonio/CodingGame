"""Summarize private recorded pairs. Only aggregate outputs belong in Git."""
import csv
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[3] / 'build/cr009'
STATS = ('first orders batches knights giants archers hits gold warnings late lateK lateGold '
         'lateHits lateZero lateRepairs lateReady peakBars peakTowers heavy firstTower peakMines lateNoBar').split()
HEADER = STATS + ['opp'+x for x in STATS]


def load(root):
    for screen, stamp in [(7, '171030.686736'), (8, '181651.855268')]:
        plan = json.loads((root / f'cr00{screen}-v1.plan.json').read_text())
        report = json.loads((root / f'paired-20261226T{stamp}Z.json').read_text())
        for j,(p, q) in enumerate(zip(plan['pairs'],report['pairs'], strict=True)):
            assert p['options'] == q['options'] and p['seat'] == q['seat']
            for version,tag in [(5,'baseline'),(screen,'candidate')]:
                raw = (root / Path(p[tag]).name).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == q[tag]['report_sha256']
                data = json.loads(raw)
                log = data.get('response',data)['log']
                assert log['scores'] == q[tag]['scores']
                seed = int(log['game_options'].split('=')[1])
                frames = log['frames'][1:]
                assert all(f['agent']==i%2 for i,f in enumerate(frames))
                assert len(frames)==2*q[tag]['turns']
                commands = [f['stdout'].strip() for f in frames]
                assert all(len(s.splitlines())==2 for s in commands)
                seat = p['seat']
                late = commands[360+seat::2]
                counts = [sum(x.startswith("BUILD ") and x.splitlines()[0].endswith(k) for x in late)
                          for k in ("MINE", "TOWER")]
                starts = [next(i for i,x in enumerate(commands[1-seat::2],1) if pred(x))
                          for pred in (lambda x: len(x.splitlines()[1].split())>1,
                                       lambda x: x.startswith('BUILD ') and 'TOWER' in x)]
                requests = sum(len(x.splitlines()[1].split())-1 for x in commands[1-seat::2])
                yield (screen,j,version,seed,seat,*(int(log['scores'][s]) for s in (seat,1-seat)),len(frames)//2,
                       *(sum(len(x.splitlines()[1].split())-1 for x in commands[360+s::2]) for s in (seat,1-seat)),*counts,*starts,requests),commands


def audit(root):
    games = list(load(root))
    for hp,passes in [(25,1),(25,999),(30,999),(30,1),(25,0),(25,2)]:
        stream = ''
        for (_,_,version,seed,seat,_,_,n,*_),cmds in games:
            stream += f'{seed} {seat} {version} {hp} {passes} {n}\n'+'\n'.join(cmds)+'\n'
        rows = subprocess.check_output([OUT/'replay'],text=True,input=stream).splitlines()
        for (fields,_),row in zip(games,rows,strict=True):
            keys = 'hp passes screen pair policy seed seat own enemy turns requests oppRequests mines towers start tower total sim a b div miss'.split()+HEADER
            yield dict(zip(keys,[hp,passes,*fields,*map(int,row.split(','))],strict=True))


if __name__ == '__main__':
    rows=list(audit(Path(sys.argv[1])))
    with (OUT/'evidence.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    def sign(a,b):
        return (a>b)-(a<b)
    for profile in sorted({(x['hp'],x['passes']) for x in rows}):
        rr=[x for x in rows if (x['hp'],x['passes'])==profile]
        print(profile, 'error, exact HP, duration, outcome, prefix, mismatches, warnings',
              sum(abs(x['a']-x['own'])+abs(x['b']-x['enemy']) for x in rr),
              sum((x['a'],x['b'])==(x['own'],x['enemy']) for x in rr),
              sum(x['sim']==x['turns'] and (x['sim']==250 or min(x['a'],x['b'])==0) for x in rr),
              sum(sign(x['a'],x['b'])==sign(x['own'],x['enemy']) for x in rr),
              statistics.median(x['div']-1 if x['div'] else x['sim'] for x in rr),
              sum(x['miss'] for x in rr),sum(x['warnings']+x['oppwarnings'] for x in rr))
