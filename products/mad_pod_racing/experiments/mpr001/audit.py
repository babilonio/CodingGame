"""Read-only prequalification evidence reconstruction, with private artifacts."""
from itertools import combinations
import json
from fractions import Fraction
from factory import arena, paired
from factory.runner import digest
from ...arena.referee import options
from ...arena.splits import LEDGER, verify
from .qualify import (DIR, SOURCE, CANDIDATE, RUNS, HERE, CAL, FAMILIES, configuration,
                      manifest, score, spec_for)

DEV = RUNS/"development-01"
PLAN = RUNS/"MPR-001.plan.json"
RULES = "Gold:e4007dd4d2b5186344089e28ec73f749a242ae0ce0aa36bf4ff66bcdf7859d88"


def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def gate_manifest():
    prefix = "products.mad_pod_racing.experiments.mpr001."
    def gate(key, kind, runner="factory.job", sha=None):
        config = {} if sha is None else dict(config_sha256=sha)
        return dict(gate_id=key,kind=kind,runner=runner,required=True,**config)

    def bind(*paths):
        return digest("".join([configuration(),*(digest(p.read_bytes()) for p in paths)]).encode())

    return dict(manifest_version=1,env_fingerprint=RULES,gates=[
        gate("strategy","verify"),gate("sanitizer","sanitizer"),
        gate("parity","custom",prefix+"parity",bind(DIR/"physics.cpp",DIR/"parity.py",
             DIR/"silver.py",DIR/"replay_parity.py",*sorted((HERE/"tests").glob("*.py")))),
        gate("latency","latency",prefix+"latency",bind(DIR/"latency.py",CAL/"seeds.json")),
        gate("matrix","offline_matrix",prefix+"qualify",configuration()),
        gate("paired","live_paired",sha=digest(PLAN.read_bytes()))])


def calibration():
    results = read(CAL/"results.json")
    report = read(CAL/"calibration.json")
    count = len(read(CAL/"seeds.json"))
    require(count==24 and report["games"]==len(results)==12*count,"Bad calibration size")
    for a,b in combinations(("baseline",*FAMILIES),2):
        for seat in (0,1):
            values = [v for x,y,s,v in results if (a,b,seat)==(x,y,s)]
            require(len(values)==count and set(values)<={0,.5,1},"Bad calibration rows")
            rate = sum(values)/count
            require(rate==report["rates"][a+"-"+b][seat] and 0<rate<1,"Calibration mismatch")
        if a=="baseline":
            require(.2<=1-sum(report["rates"][a+"-"+b])/2<=.95,"Weak or saturated family")
    return report


def audit():
    verify()
    ledger = arena.SplitRegistry(LEDGER)
    names = {"calibration","calibration-02","development-01","live-screen-01"}
    require(set(ledger.entries)==names,"Unexpected spent splits")
    plan = read(PLAN)
    paired._check_plan(plan)
    require(plan["rules"]==RULES and plan["min_pairs"]==len(plan["pairs"])==12 and
            plan["min_gain"]==.125 and plan["baseline_sha256"]==digest(SOURCE.read_bytes())
            and plan["candidate_sha256"]==digest(CANDIDATE.read_bytes()),"Wrong live plan")
    seeds = read(RUNS/"live-screen-01/seeds.json")
    for pair,seed in zip(plan["pairs"],seeds,strict=True):
        require(pair["mode"]=="match" and pair["seat"]==0 and pair["options"]==options(seed)
                and not ("candidate" in pair or "baseline" in pair),"Live target drift")
    require(read(DIR/"gates.json")==gate_manifest(),"Gate configuration drift")
    frozen = (DEV/"manifest.json").read_bytes()
    require(manifest(DEV)==json.loads(frozen),"Development input drift")
    seeds = read(DEV/"seeds.json")
    require(all(sum(s%4==i for s in seeds)==5 for i in range(4)),"Development strata")
    report = score(DEV,spec_for(seeds),digest(frozen))
    require(json.loads(json.dumps(report,default=str))==read(DEV/"report.json"),"Statistics drift")
    require(report["evaluation"]["verdict"]=="PASS","Development checks failed")
    require(read(DIR/"evidence.json")==evidence(report),"Changed published evidence")
    return dict(verdict="PASS", controls=len(report["negative_controls"]["controls"]),
                pairs=report["overall"]["pair_count"], reserved="qualification-01")


def evidence(report):
    def group(part):
        return {k:round(float(Fraction(part[k])),5) for k in
                ("baseline_score","candidate_score","gain","lower","upper")}
    metrics = {axis:{key:group(value) for key,value in report[axis].items()} for axis in
               ("family","stratum","seat","leave_family_out","cross")}
    return dict(candidate_sha256=digest(CANDIDATE.read_bytes()),source_bytes=CANDIDATE.stat().st_size,
                baseline_sha256=digest(SOURCE.read_bytes()),plan_sha256=digest(PLAN.read_bytes()),
                development=dict(metrics,overall=group(report["overall"]),pairs=report["overall"]["pair_count"],
                                 report_sha256=digest((DEV/"report.json").read_bytes())),
                calibration=calibration(),latency=read(RUNS/"latency.json"),parity=read(RUNS/"parity.json"),
                ledger_sha256=digest(LEDGER.read_bytes()))


if __name__=="__main__":
    print(json.dumps(audit()))
