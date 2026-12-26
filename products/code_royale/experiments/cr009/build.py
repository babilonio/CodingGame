"""Rebuild in ignored output only."""
from evidence import HERE,OUT
import subprocess

ROOT=HERE.parents[3]
CXX=['g++','-std=c++17','-O2','-Wall','-Wextra','-Wpedantic','-Werror']

if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    subprocess.run(['sha256sum','-c',HERE/'controls.sha256'],cwd=ROOT,check=True)
    for name in ['mechanics','replay','arena','candidate']:
        source=(HERE.parent/'cr008' if name=='mechanics' else HERE)/(name+'.cpp')
        if not source.exists() and name=='candidate':
            continue
        flags=['-DQUALIFY'] if name=='arena' and not (HERE/'candidate.cpp').exists() else []
        subprocess.run([*CXX,*flags,source,'-o',OUT/name],check=True)
    subprocess.run([OUT/'mechanics'],check=True)
