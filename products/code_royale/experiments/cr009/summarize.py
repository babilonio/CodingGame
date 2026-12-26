"""Development only. All rates except score are per game."""
import csv
from statistics import mean
import sys
from evidence import OUT
from splits import PANEL


def rows(name):
    with (OUT/f'{name}.csv').open() as f:
        return [{k:v if k in ('policy','model','opponent') else float(v)
                 for k,v in x.items()} for x in csv.DictReader(f)]


def summarize(name):
    data=rows(name)
    writer=csv.writer(sys.stdout,lineterminator='\n')
    fields='score own enemy early death orders batches gold knights giants hits late lateK lateGold lateHits lateZero'.split()
    if name=='qualify':
        fields+=' oppfirst oppfirstTower opporders opplate opppeakBars opppeakTowers oppheavy opppeakMines oppgold oppgiants'.split()
    writer.writerow(['policy','opp','n','warnings','faults',*fields])
    for policy in dict.fromkeys(x['policy'] for x in data):
        for opp in ['all',*PANEL]:
            rr=[x for x in data if x['policy']==policy and opp in ('all',x['opponent'])]
            writer.writerow([policy,opp,len(rr),int(sum(x['warnings']+x['oppwarnings'] for x in rr)),
                             sum(min(x['own'],x['enemy'])<0 for x in rr),
                             *(round(mean(x[k] for x in rr),4) for k in fields)])


if __name__=='__main__':
    summarize(sys.argv[1])
