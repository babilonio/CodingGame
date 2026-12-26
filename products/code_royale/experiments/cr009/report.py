"""Recompute paired results from compact endpoints without running games."""
import csv
import json
import random
from statistics import mean
import sys
from evidence import HERE
from splits import config,PANEL,hp
from summarize import rows

FIELDS='turns own enemy batches knights gold hits lateK warnings oppwarnings'.split()
KEYS='model seed seat opponent'.split()


def read_pairs(path):
    with path.open() as f:
        for x in csv.DictReader(f):
            yield (x['model'],int(x['seed']),int(x['seat']),x['opponent']), [
                {k:int(x[p+k]) for k in FIELDS} for p in ('b_', 'c_')]


def pair(data,policy):
    def index(name):
        subset=[x for x in data if x['policy']==name]
        by_key={tuple(x[k] for k in KEYS):x for x in subset}
        assert len(by_key)==len(subset) and all(x['hp']==hp(int(x['seed'])) for x in subset)
        return by_key
    base,cand=index('42109365'),index(policy)
    assert base.keys()==cand.keys()
    return [(k,[base[k],cand[k]]) for k in base]


def score(x):
    return (x['own']>x['enemy'])+.5*(x['own']==x['enemy'])


def rate(pairs):
    exposure=[sum(x[i]['turns']-180 for x in pairs) for i in [0,1]]
    late=[sum(x[i]['lateK'] for x in pairs) for i in [0,1]]
    ratio=late[1]*exposure[0]/(late[0]*exposure[1]) if late[0] and exposure[1] else 0
    return dict(n=len(pairs),turns=exposure,lateK=late,ratio=ratio)


def describe(items):
    pairs=[x for _,x in items]
    scores=[mean(score(x[i]) for x in pairs) for i in [0,1]]
    wins=[x for x in pairs if score(x[0])==1]
    kept=sum(score(x[1])==1 for x in wins)
    return dict(n=len(pairs),score=scores,gain=mean(score(c)-score(b) for b,c in pairs),wins=len(wins),kept=kept,
                retained=kept/len(wins) if wins else 0)


def analyze(items):
    groups={'all':items,'goldField':[x for x in items if x[0][3]!='empress']}
    for opp in PANEL:
        groups[opp]=[x for x in items if x[0][3]==opp]
    for seat in (0,1):
        groups[f'seat{seat}']=[x for x in items if x[0][2]==seat]
    for name,lo,hi in [('low',25,45),('mid',50,70),('high',75,100)]:
        groups[name]=[x for x in items if lo<=hp(int(x[0][1]))<=hi]
    stats={k:describe(v) for k,v in groups.items()}
    for key in ['all','empress']:
        eligible=[x for _,x in groups[key] if min(r['turns'] for r in x)>180]
        stats[key]['pressure']=rate(eligible)
        if key=='all':
            stats[key]['winPressure']=rate([x for x in eligible if score(x[0])==1])
    for i,side in enumerate(['baseline','candidate']):
        rr=[x[i] for _,x in items]
        stats['all'][side]=dict(
            wdl=[sum(score(r)==s for r in rr) for s in [1,.5,0]],
            early=sum(r['own']==0 and r['turns']<=100 for r in rr),
            late=sum(r['own']==0 and r['turns']>100 for r in rr),
            faults=sum(min(r['own'],r['enemy'])<0 for r in rr),
            **{k:sum(r[k] for r in rr) for k in FIELDS})
    return stats


def development(name):
    data=rows(name)
    for policy in dict.fromkeys(x['policy'] for x in data):
        stats=analyze(pair(data,policy))
        a,b=stats['all'],stats['empress']
        print(policy,*(round(x,3) for x in [a['gain'],b['gain'],min(x['gain'] for x in stats.values()),
              a['retained'],b['retained'],a['pressure']['ratio'],b['pressure']['ratio'],a['winPressure']['ratio']]))


def interval(items):
    layouts={}
    for (_,seed,_,_),x in items:
        layouts.setdefault(seed,[]).append(score(x[1])-score(x[0]))
    values=[sum(scores) for scores in layouts.values()]
    rng=random.Random(900996)
    samples=sorted(sum(rng.choices(values,k=len(values)))/len(items) for _ in range(10000))
    return [samples[249],samples[9749]]


def gates(summary):
    primary=summary['gold']
    allgames=primary['all']
    boss=primary['empress']
    b,c=allgames['baseline'],allgames['candidate']
    checks={
        'gain':allgames['gain']>=.05 and allgames['ci'][0]>0,
        'margins':all(x['gain']>=-.02 for x in primary.values()),
        'boss':boss['score'][1]>=.50 and boss['gain']>=.03,
        'sensitivity':summary['converged']['all']['gain']>0 and summary['converged']['empress']['gain']>=0,
        'retention':min(allgames['retained'],boss['retained'])>=.80,
        'survival':all(c[k]<=b[k] for k in ['early','late']) and c['own']>=b['own'],
        'enemy':c['enemy']<=b['enemy']+allgames['n'],
        'production':all(100*c[k]>=95*b[k] for k in ['batches','knights','gold','hits']),
        'pressure':allgames['pressure']['ratio']>=.95 and boss['pressure']['ratio']>=.90
                   and allgames['winPressure']['ratio']>=.90,
        'clean':all(not s['all'][side][metric] for s in summary.values()
                    for side in ['baseline','candidate'] for metric in ['faults','warnings','oppwarnings'])
    }
    return checks


def results(items):
    cfg=config()
    expected={(m,s,p,o) for m in ['gold','converged'] for s in cfg['holdout']
              for p in cfg['seats'] for o in PANEL}
    assert len(items)==len(expected) and {k for k,_ in items}==expected
    summary={}
    for model in ['gold','converged']:
        subset=[x for x in items if x[0][0]==model]
        s=analyze(subset)
        s['all']['ci']=interval(subset)
        summary[model]=s
    summary['gates']=gates(summary)
    return summary


def export():
    items=pair(rows('holdout'),'candidate')
    path=HERE/'pairs.csv'
    with path.open('x') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow([*KEYS,*(p+k for p in ('b_','c_') for k in FIELDS)])
        for (m,seed,seat,opp),x in items:
            writer.writerow([m,int(seed),int(seat),opp,*(int(r[k]) for r in x for k in FIELDS)])
    return results(list(read_pairs(path)))


if __name__=='__main__':
    if sys.argv[1:]==['--export']:
        result=export()
        with (HERE/'results.json').open('x') as f:
            json.dump(result,f,indent=2)
            f.write('\n')
        print(result['gates'])
    elif sys.argv[1:]==['--verify']:
        assert results(list(read_pairs(HERE/'pairs.csv')))==json.loads((HERE/'results.json').read_text())
        print('Recomputed all paired metrics and statistical gates.')
    else:
        development(sys.argv[1])
