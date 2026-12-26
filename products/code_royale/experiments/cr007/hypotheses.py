"""One-factor referee checks using the original CR-006 port and local evidence."""
from collections import Counter
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import validate

HERE = Path(__file__).resolve().parent
OUT = validate.OUT
OLD = HERE.parent / 'cr006'
# Apply one factor at a time, keeping map generation fixed.
changes = {
    'before': (),
    'positive': ('p?-i:i', 'i'),
    'center': ('p?-i:i', '0'),
    'no_step': ('q[1-p],30', 'q[1-p],0'),
    'one_pass': ('i<999', 'i<(stable?1:999)'),
    'round_move': ('auto all=bodies();\n        vector<Unit*>', 'for(auto& u:q)u.set(u.snap());auto all=bodies();\n        vector<Unit*>'),
    'team_order': ('return all;', 'rotate(all.begin()+creeps[0].size(),all.end()-26,all.end()-25);return all;'),
    'full_fix': ('            sweep(all,0,stable?int(all.size()-sites.size()):-1);', '            fix();'),
    'no_slack': ('(total?1:20)', '(total?(a->m&&b->m?0:1):20)'),
    'one_step': ('step<5;', 'step<1;'),
    'age_birth': ('?profile.knight:', '?profile.knight-1:'),
    "batch_end": ("        fix();\n    }\n    void act", "    }\n    void act"),
    "positive_one": ("p?-i:i", "i"),
    "one_team": ("return all;", "rotate(all.begin()+creeps[0].size(),all.end()-26,all.end()-25);return all;"),
    'tower_first': ('s.a=200;s.b=0;', 's.a=200;s.b=int(sqrt(200000/acos(-1.)+s.r*s.r));'),
}

def compile_model(name):
    folder = OUT / name
    folder.mkdir(exist_ok=True, parents=True)
    s = (OLD/'sim.hpp').read_text()
    if name != 'before':
        a, b = changes[name]
        assert a in s
        s = s.replace(a,b)
    if name == "batch_end":
        s=s.replace("for(auto& s:sites) act(s);", "for(auto& s:sites) act(s); if(events[0].spawned || events[1].spawned) sweep(all=bodies());")
    if name in ("positive_one","one_team"):
        s=s.replace("i<999", "i<(stable?1:999)")
    if name == 'one_step':
        s = s.replace('u.type?15:20', 'u.type?75:100').replace('towards(*target,10)', 'towards(*target,50)')
    (folder/'sim.hpp').write_text(s)
    (folder/'replay.cpp').write_text((HERE/'replay.cpp').read_text())
    subprocess.run(['g++', '-O2', '-std=c++17', 'replay.cpp', '-o', 'replay'], cwd=folder, check=True)

def evaluate(name,root):
    validate.OUT = OUT / name
    diag = sorted([*(root/'cr002/diag').glob('diag_*.json'), *(root/'cr003/diag').glob('trace_*.json')])
    assert len(diag)==8
    errors = Counter()
    prefix=[]
    with contextlib.redirect_stdout(io.StringIO()):
        for path in diag:
            actual, final, warn, states, first, err = validate.replay(path,'live-Gold')
            prefix.append(min((t for t,_,_ in first.values()),default=len(states)+1)-1)
            errors.update(err)
            errors['missing']+=actual[0]-len(states)
    print(name, prefix, sum(prefix), 'hp',errors['hp']+errors['ehp'],'damage',errors['damage'],'missing',errors['missing'])

if __name__ == '__main__':
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as pool:
        for name, _ in zip(changes, pool.map(compile_model, changes)):
            evaluate(name, Path(sys.argv[1]))
