"""Audit committed measurements without invoking a player or the referee."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
from statistics import mean

from evaluate import read, report

HERE = Path(__file__).resolve().parent


def seeds(split):
    return [int(z) for z in (HERE/(split+'.seeds')).read_text().split()]


def audit(split, policies):
    data = (HERE/(split+'.csv')).read_text()
    with contextlib.redirect_stdout(io.StringIO()) as recorded:
        report(data, seeds(split), policies)
    assert recorded.getvalue() == (HERE/(split+'.txt')).read_text()
    return read(data)


def main():
    for manifest in ('freeze.sha256','results.sha256'):
        subprocess.run(['sha256sum','-c',manifest], cwd=HERE, check=True)
    maps = seeds('qualification')+seeds('dev')+seeds('holdout')
    assert len(set(maps)) == len(maps) == 384
    audit('qualification',['baseline'])
    rows = audit('holdout',['baseline','main','direct','historical'])
    for name in ['baseline','main','direct','historical']:
        group = [r for r in rows.values() if r['policy']==name]
        scores = [r['mp'] for r in group]
        print(name, *(scores.count(v) for v in (1,.5,0)), round(mean(scores),6))
        if name!='baseline':
            assert not any(r['blocked'] or r['failed'] or r['cycle'] for r in group)
    ledger = json.loads((HERE/'economy.json').read_text())
    assert len(ledger)==12
    assert (HERE/'qualification.txt').read_text().endswith('qualified True\n')
    assert (HERE/'holdout.txt').read_text().endswith('panel + direct gates True\n')


if __name__ == '__main__':
    main()
