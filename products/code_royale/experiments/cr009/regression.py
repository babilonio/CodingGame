"""Small deterministic preflight on development endpoints."""
from collections import Counter
import subprocess
from build import CXX,HERE,OUT
from report import pair,analyze
from splits import config,hp,excluded
from summarize import rows

cfg=config()
for name,count in [('dev',3),('holdout',10)]:
    assert Counter(map(hp,cfg[name]))=={k:count for k in range(25,101,5)}
assert len(set(cfg['dev']+cfg['holdout']))==208
assert not excluded().intersection(cfg['dev']+cfg['holdout'])
subprocess.run([*CXX,HERE/'tests.cpp','-o',OUT/'tests'],check=True)
subprocess.run([OUT/'tests'],check=True)
data=rows('dev')
pairs=pair(data,'off')
assert len(pairs)==480
for (_,seed,_,_), (a,b) in pairs:
    assert hp(int(seed))==a['hp']
    assert a==dict(b,policy='42109365')
stats=analyze(pair(data,'candidate'))
assert stats['all']['kept']==195 and stats['empress']['kept']==55
assert abs(stats['all']['gain']-33.5/480)<1e-10
assert (OUT/'ablations.csv').read_bytes()==(HERE/'ablations.csv').read_bytes()
print('Splits, disabled-feature control, development scores and ablations passed.')
