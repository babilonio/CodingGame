"""Pin development evidence for review. No map allocation, games or submission."""
import os
from pathlib import Path
from evaluate import HERE, c
import validation as prior
from factory.arena import STRICT, compute_cpp_manifest, ensure_verified_binary

arena = c.arena
read, require, sha = prior.read, prior.require, c.digest


def exclusions():
    used = prior.exclusions()
    old = prior.read(prior.SPLIT)
    require(sha(prior.SEEDS)==old["ordered_sha256"], "missing previous validation cohort")
    used.update(map(prior.history.splits.effective_seed_48, arena.read_seeds(prior.SEEDS)))
    for stage, key in (("cr013","pairs"),("cr014","targets")):
        plan = read(c.RUNS.parent / stage / "live/plan.json")
        for row in plan[key]:
            seed = int(row["options"].removeprefix("seed="))
            used.add(prior.history.splits.effective_seed_48(seed))
    require(len(used)>=2917, "incomplete layout history")
    return used


def main():
    os.chdir(HERE)
    dev = read(HERE/"dev.json")
    protocol = read(HERE/"verification.json")
    candidate = sha(HERE/"candidate.cpp")
    require(dev["sha256"]==candidate==protocol["sha256"], "different candidate")
    require(protocol["checks"]=="PASS" and dev["verdict"]=="PASS" and
            dev["matched_gold_rows"]==2304 and sum(dev["games"].values())==18432,
            "incomplete development evidence")
    gates = {g.name:[g.op,str(g.threshold)] for g in arena.release_gates()}
    require(len(gates)==46 and gates=={name:[g["op"],g["threshold"]]
            for name,g in dev["gates"].items() if g["status"]=="PASS"}, "gate drift")
    sources = (arena.RUNNER_SRC,arena.CONTROLS_SRC)
    opts = dict(flags=(*STRICT,f'-DCR011_CANDIDATE_HEADER="{HERE}/adapter.hpp"'),
                seed_file=arena.DEV_SEEDS)
    manifest = compute_cpp_manifest(sources,**opts)["sha256"]
    require(manifest==dev["runner_manifest_sha256"], "runner changed")
    binary = ensure_verified_binary(sources,c.BUILD.parent/HERE.name/manifest[:16],**opts)
    used = exclusions()
    names = ("candidate.cpp","adapter.hpp","bench.cpp","test.cpp","check.sh","PLAN.md",
             "protocol.py","evaluate.py","development.py","robustness.py","sensitivity.py",
             "freeze.py","first_pass.json","verification.json","dev.json","robustness.json",
             "focus_gold.json","transfer_gold.json","pooled_gold.json","sensitivity.json")
    files = [HERE/name for name in names]
    files += [Path(m.__file__) for m in (arena,prior,prior.history,prior.history.splits,c)]
    files += [arena.ROOT/"factory"/name for name in ("arena.py","runner.py")]
    files += [prior.HERE/"experiment.py", HERE.parent/"cr014/bench.py", c.HERE/"verify.py"]
    record = dict(candidate_sha256=candidate, runner_manifest_sha256=manifest,
                  binary_sha256=sha(binary), development_sha256=sha(HERE/"dev.json"),
                  profiles=list(arena.PROFILES), panel=arena.PANEL_OPPONENTS,
                  head_to_head=arena.H2H_OPPONENTS, seats=[0,1], gates=gates,
                  bootstrap=dict(resamples=10000,rng_seed=900996),
                  excluded=len(used), exclusion_sha256=prior.history.splits._sha256_seed_list(used),
                  files={str(f.relative_to(arena.ROOT)):sha(f) for f in files})
    prior.pin(HERE/"freeze.json",record)
    print("Development inputs verified", candidate, len(used), "excluded layouts")


if __name__=="__main__":
    main()
