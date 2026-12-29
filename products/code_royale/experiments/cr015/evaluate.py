"""Reproduce the Gold development comparison without reserving any new games."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cr013"))
import experiment as old
c = old.c


def run(group, workers=10):
    spec = c.design(group, ("gold",))
    control = old.HERE
    archived = json.loads((control / f"{group}_gold.json").read_text())
    extended = old.replace(spec, metrics={**spec.metrics, **old.EXTRA})
    key = c.sha256(json.dumps([archived["manifests"]["protected"],group,spec.profiles]).encode()).hexdigest()
    base = c.load_verified_matrix(old.RUNS / f"protected-{group}-{key[:16]}.csv", extended, key)
    if old.effects(base) != archived["protected"]:
        raise ValueError("unexpected control results")
    base = old.original(base)
    sha = c.digest(HERE / "candidate.cpp")
    trial, manifest = c.play_bench("ordered", group, spec, workers, HERE / "bench.cpp",
                                   (), c.BUILD.parent / HERE.name, c.RUNS.parent / HERE.name)
    if sha != c.digest(HERE / "candidate.cpp"):
        raise ValueError("candidate changed")
    result = dict(group=group, sha256=sha, manifest=manifest, control_sha256=archived["sha256"],
                  dev_sha256=c.digest(c.arena.DEV_SEEDS), control=c.diagnostics(base),
                  candidate=c.diagnostics(trial), comparison=c.comparison(base, trial, spec))
    (HERE / f"{group}_gold.json").write_text(json.dumps(result, indent=2)+"\n")
    print(group, result["comparison"]["overall"], flush=True)
    return list(zip(base, trial, strict=True))


if __name__ == "__main__":
    os.chdir(HERE)
    pairs = run("focus")+run("transfer")
    report = old.pooled(pairs)
    (HERE/"pooled_gold.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report)
