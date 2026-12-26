"""Reproduce the preliminary probes and final ablations on dev only."""
import csv
import subprocess
from build import HERE,OUT,CXX
import run
from report import analyze,pair
from summarize import rows
from concurrent.futures import ThreadPoolExecutor
from itertools import product

PROBES={
    'conserve':'c.conserve=1;c.substeps=0;',
    'shelter':'c.shelter=1;c.substeps=0;',
    'both':'c.conserve=c.shelter=1;c.substeps=0;',
    'chase':'c.after=0;',
    'chaseShelter':'c.after=0;c.shelter=1;',
    'chaseDeepShelter':'c.after=0;c.shelter=1;c.depth=5;',
    'harvest':'c.after=0;c.shelter=c.conserve=1;',
    'behind':'c.deficit=1;',
    'tie':'c.deficit=0;',
    'deepBehind':'c.deficit=1;c.depth=5;',
    'secondHalf':'c.deficit=1;c.after=125;',
    'deepHalf':'c.deficit=1;c.after=125;c.depth=5;',
    'deficit':'c.deficit=5;',
}
FINAL=['42109365','off','commit','production','candidate','temporary','deep','smaller']


def probe():
    folder=OUT/'explore'
    folder.mkdir(exist_ok=True)
    subprocess.run(['patch','-s','-o',folder/'candidate.cpp',HERE/'candidate.cpp',HERE/'explore.patch'],check=True)
    (folder/'arena.cpp').write_bytes((HERE/'arena.cpp').read_bytes())
    branches=''.join(f'if(name=="{k}"){{{v}return c;}}\n' for k,v in PROBES.items())
    (folder/'variants.hpp').write_text('strategy::Plan variant(const string& name){\n'
        'strategy::Plan c;c.unblock=c.commit=0;\n'+branches+'throw invalid_argument(name);}\n')
    subprocess.run([*CXX,'-I',HERE,folder/'arena.cpp','-o',folder/'arena'],check=True)
    cfg=run.config()
    jobs=[' '.join(map(str,x))+' gold\n' for x in product(cfg['dev'],cfg['seats'],cfg['opponents'],PROBES)]

    def worker(chunk):
        return subprocess.check_output([folder/'arena'],input=''.join(chunk),text=True)
    with (OUT/'probes.csv').open('w') as f, ThreadPoolExecutor(10) as pool:
        print(','.join(run.HEADER),file=f)
        for out in pool.map(worker,[jobs[i:i+48] for i in range(0,len(jobs),48)]):
            f.write(out)


def write_summary():
    data=rows('dev')+rows('probes')
    with (OUT/'ablations.csv').open('w') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow('policy score boss worstGain winRetention bossRetention early late gold knights contacts rate bossRate winRate'.split())
        for name in [FINAL[0],*PROBES,*FINAL[1:]]:
            stats=analyze(pair(data,name))
            a,b=stats['all'],stats['empress']
            c=a['candidate']
            assert not c['warnings']+c['oppwarnings']+c['faults']
            writer.writerow([name,*(round(x,5) for x in [a['score'][1],b['score'][1],min(y['gain'] for y in stats.values()),
                a['retained'],b['retained'],c['early'],c['late'],c['gold']/a['n'],c['knights']/a['n'],c['hits']/a['n'],
                a['pressure']['ratio'],b['pressure']['ratio'],a['winPressure']['ratio']])])


if __name__=='__main__':
    subprocess.run(['python3',HERE/'run.py',*FINAL],check=True)
    probe()
    write_summary()
