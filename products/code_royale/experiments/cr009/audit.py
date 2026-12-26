"""Cross-check score intervals and inspect conversions using saved pairs only."""
import csv
from collections import Counter
import json
from pathlib import Path
import random

HERE=Path(__file__).resolve().parent
result=json.loads((HERE/'results.json').read_text())
with (HERE/'pairs.csv').open() as f:
    data=list(csv.DictReader(f))


def points(row,side):
    margin=int(row[side+'_own'])-int(row[side+'_enemy'])
    return (margin>=0)+(margin>0)


def inspect(model,boss):
    games=[x for x in data if x['model']==model and (not boss or x['opponent']=='empress')]
    group='empress' if boss else 'all'
    s=result[model][group]
    layout=Counter()
    transitions=Counter()
    for x in games:
        old,new=points(x,'b'),points(x,'c')
        layout[x['seed']]+=new-old
        transitions[old,new]+=1
    assert len(layout)==160 and len(games)==s['n']
    assert sum(layout.values())/(2*len(games))==s['gain']
    assert transitions[2,2]==s['kept']
    rng=random.Random(900996)
    sums=list(layout.values())
    samples=sorted(sum(sums[int(rng.random()*160)] for _ in range(160)) for _ in range(10000))
    ci=[samples[i]/(2*len(games)) for i in [249,9749]]
    if not boss:
        assert ci==s['ci']
    print(model,group,'CI',ci,'L to W',transitions[0,2],'W to L',transitions[2,0],'W to D',transitions[2,1])
    lost=[x for x in games if points(x,'b')==2 and points(x,'c')==0]
    for metric in ('gold','lateK','hits'):
        print(metric,*(sum(int(x[p+'_'+metric]) for x in lost) for p in ('b','c')))


for profile in ('gold','converged'):
    inspect(profile,False)
    inspect(profile,True)
