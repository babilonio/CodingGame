"""Build the standalone entry and the in-process evaluation harness, offline."""
import argparse
import difflib
import hashlib
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[3]/'build/cr005'
RELEASES = HERE.parents[1]/'releases'
SOURCES = {
    'ranked': (RELEASES/'42051591.cpp', 'f922371ba8dcdeefc0089373041b155f22c9f83695722b6cea4db4b08569a3f5'),
    'v4': (None, '57f0450c6c6bb4d2a56412a9c564b32a44fc9bca763c5a0b3e584fe64fe0b157'),
    'cr002': (RELEASES/'42047344.cpp', 'b3af6832ea1cc2831c96f3872e8f99e23bf5768777fabd467ab270ef15cb5508'),
}
CXX = [os.environ.get('CXX', 'g++'), '-std=c++17', '-O2', '-Wall', '-Wextra', '-Wpedantic']


def wrapper(name, raw):
    """Replace only protocol I/O. Preserve release decision and memory updates."""
    source = raw.decode()
    head, main = source.split('int main() {')
    logic = main[main.index('        if (mem.turn == 0) {' if name != 'cr002' else '        cout << queenAction'):]
    logic = logic[:logic.rindex('    }')].replace('cout << queenAction', 'out << queenAction')
    return f"""
namespace {name} {{
{head}
struct Player {{
    {'Memory mem;' if name != 'cr002' else ''}
    arena::Order play(const arena::Game &g,int p) {{
        vector<Site> sites;
        vector<Unit> units;
        int touched=g.touched(p), gold=g.gold[p], queenHP=g.units[p].hp;
        auto point=[](arena::Point v) {{return Point{{int(v.x),int(v.y)}};}};
        Point queen=point(g.units[p]), enemy=point(g.units[1-p]);
        for (auto &s:g.sites) {{
            bool see=arena::dist(g.units[p],s)<=300;
            sites.push_back({{point(s),s.r,s.id,see?s.gold:-1,see?s.cap:-1,s.kind,
                s.side<0?-1:s.side^p,s.kind==0 && s.side!=p?-1:s.value,s.sub}});
        }}
        for (auto &u:g.units) units.push_back({{point(u),u.side^p,u.type,u.hp}});
        stringstream out;
{logic}
        string action, train;
        getline(out,action);
        getline(out,train);
        return arena::Order(action, train);
    }}
}};
}}
"""


def build(v4=None):
    OUT.mkdir(exist_ok=True, parents=True)
    source = OUT/'cr005.cpp'
    control, digest = SOURCES['ranked']
    if hashlib.sha256(control.read_bytes()).hexdigest() != digest:
        raise ValueError('ranked source hash mismatch')
    candidate = (HERE/'candidate.cpp').read_bytes()
    patch = ''.join(difflib.unified_diff(
        control.read_text().splitlines(True), candidate.decode().splitlines(True),
        fromfile='a/cr005.cpp', tofile='b/cr005.cpp'))
    (OUT/'CR-005.patch').write_text(patch)
    source.write_bytes(control.read_bytes())
    subprocess.run(['git', 'apply', '--no-index', 'CR-005.patch'], cwd=OUT, check=True)
    if source.read_bytes() != candidate:
        raise ValueError('patch round-trip failed')
    subprocess.run([*CXX, source, '-o', OUT/'candidate'], check=True)
    if v4:
        wrappers = []
        for name, (path, expected) in SOURCES.items():
            raw = (path or v4).read_bytes()
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError(f'{name} hash mismatch')
            wrappers.append(wrapper(name, raw))
        (OUT/'controls.hpp').write_text(''.join(wrappers))
        subprocess.run([*CXX, '-I', OUT, HERE/'arena.cpp', '-o', OUT/'arena'], check=True)
        subprocess.run([*CXX, HERE/'check.cpp', '-o', OUT/'check'], check=True)
    print(hashlib.sha256(source.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--v4', type=Path)
    build(parser.parse_args().v4)
