"""Measure the nearest Knight correction on the same Gold games."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/"cr015"
sys.path.insert(0,str(BASE))
from evaluate import c, old


def run(group, workers=3):
    spec = c.design(group, ("gold",))
    prior = json.loads((BASE/f"{group}_gold.json").read_text())
    key = c.sha256(json.dumps([prior["manifest"],group,spec.profiles]).encode()).hexdigest()
    base = c.load_verified_matrix(c.RUNS.parent/BASE.name/f"ordered-{group}-{key[:16]}.csv",spec,key)
    if prior["sha256"] != c.digest(BASE/"candidate.cpp") or c.diagnostics(base)!=prior["candidate"]:
        raise ValueError("unexpected control results")
    sha = c.digest(HERE/"candidate.cpp")
    trial, manifest = c.play_bench("nearest",group,spec,workers,HERE/"bench.cpp",(),
                                   c.BUILD.parent/HERE.name,c.RUNS.parent/HERE.name)
    if sha!=c.digest(HERE/"candidate.cpp"):
        raise ValueError("candidate changed")
    result = dict(different_rows=sum(a!=b for a,b in zip(base,trial,strict=True)),group=group,sha256=sha,manifest=manifest,control_sha256=prior["sha256"],
                  dev_sha256=c.digest(c.arena.DEV_SEEDS),control=c.diagnostics(base),
                  candidate=c.diagnostics(trial),comparison=c.comparison(base,trial,spec))
    (HERE/f"{group}_gold.json").write_text(json.dumps(result,indent=2)+"\n")
    print(group,result["comparison"]["overall"],flush=True)
    return list(zip(base,trial,strict=True))


if __name__=="__main__":
    os.chdir(HERE)
    pairs = run("focus")+run("transfer")
    report = old.pooled(pairs)
    (HERE/"pooled_gold.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report)
