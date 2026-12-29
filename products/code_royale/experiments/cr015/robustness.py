"""Measure the change against the previous full search across all four profiles."""
import json
from pathlib import Path
from evaluate import c, HERE

arena = c.arena


def matrix(directory, suite, spec):
    dev = json.loads((directory/"dev.json").read_text())
    if (dev["sha256"] != c.digest(directory/"candidate.cpp") or
            dev["split_sha256"] != c.digest(arena.DEV_SEEDS)):
        raise ValueError("development source or layouts changed")
    split = directory.name+"_dev"
    identity = [dev["runner_manifest_sha256"],"external",suite,arena.PROFILES,split,
                dev["split_sha256"],arena.METRIC_SCHEMA]
    key = c.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    filename = f"{split}__{suite}__{'_'.join(arena.PROFILES)}__external.csv"
    return c.load_verified_matrix(arena.RUNS_DIR/filename, spec, key)


def main():
    seeds = arena.verify_split_integrity("dev",arena.DEV_SEEDS)
    result = {}
    for suite in ("panel","h2h"):
        spec = arena.make_spec(seeds,suite,arena.PROFILES)
        a = matrix(HERE.parent/"cr013",suite,spec)
        b = matrix(HERE,suite,spec)
        stats = c.paired_comparison(a,b,spec,resamples=10000,rng_seed=15015)
        result[suite] = {}
        for profile in arena.PROFILES:
            summary = {k:round(float(stats["profile"][profile][k]),6)
                       for k in ("baseline_score","candidate_score","gain","lower","upper")}
            for name,rows in (("before",a),("after",b)):
                summary["early_deaths_"+name] = sum(r["early_death"] for r in rows if r["profile"]==profile)
            result[suite][profile]=summary
            print(suite,profile,summary)
    (HERE/"robustness.json").write_text(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    main()
