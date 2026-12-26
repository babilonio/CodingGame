"""Summarize opponent activity against the Gold control, on development only."""
import csv
import sys
from pathlib import Path
from statistics import mean
from report import matches, CFG

games = matches(Path(sys.argv[1]), 'dev')['live-Gold']['42109365']
writer = csv.writer(sys.stdout, lineterminator='\n')
fields = 'oppFirst oppKB oppK oppA oppG oppMulti oppRaid oppIncome'.split()
writer.writerow(['opponent','control_score','warnings','faults',*fields])
for name in CFG['opponents']:
    rows = [v for k,v in games.items() if k[2]==name]
    writer.writerow([name,round(mean(r['score'] for r in rows),4),
                     sum(r['warnings']+r['oppWarn'] for r in rows),
                     sum(min(r['own'], r['enemy'])<0 for r in rows),
                     *(round(mean(r[k] for r in rows),2) for k in fields)])
