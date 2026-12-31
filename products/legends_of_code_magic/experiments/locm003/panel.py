"""One-shot full-rules development matrix. There is no qualification runner."""
from concurrent.futures import ProcessPoolExecutor
import json
from math import isfinite

from factory import arena
from ...arena_v2.session import play
from .splits import CAL, DEV, EXP, WORK, SPLITS, HERE, read, require, save, sha, stratum, verify

BASE = "ef153ea0e57174b621f4975f3cb9bb76a8521397d15f8924592905120092512b"
CAND = "f7425da3c6089a63eee74ad62bba2abe87c4b86cef616a5fbebdf47dd8ba5cc9"
FAMILIES = ("tempo","fortress","artifacts")
SOURCES = {"baseline":EXP.parent/"locm002/candidate.cpp", "candidate":EXP/"candidate.cpp",
           "sparring":EXP/"sparring.cpp", "probe":EXP/"probe.cpp", "sanitized":EXP/"candidate.cpp"}


def bindings():
    require(sha(SOURCES["baseline"])==BASE and sha(SOURCES["candidate"])==CAND,"source drift")
    inputs = dict(splits=sha(SPLITS), reservation=sha(WORK/"reserved.json"),
                  size=arena.check_source_size(SOURCES["candidate"]))
    for label, src in SOURCES.items():
        flags = arena.SANITIZED if label=="sanitized" else arena.STRICT
        manifest = arena.compute_cpp_manifest(src,flags=flags)["sha256"]
        binary = sha(WORK/label)
        require(read(WORK/(label+".sha256")) == dict(manifest_sha256=manifest,sha256=binary),
                "binary binding")
        inputs[label] = dict(manifest=manifest,binary=binary,source=sha(src))
    files = [HERE/"arena/referee.py",HERE/"arena_v2/cards.tsv",EXP/"panel.py",EXP/"splits.py",
             *sorted((HERE/"arena_v2").glob("*.py"))]
    inputs["files"] = {str(f.relative_to(HERE)):sha(f) for f in files}
    return inputs


def command(label):
    if label in FAMILIES:
        return [WORK/"sparring",str(FAMILIES.index(label))]
    return [WORK/("baseline" if label=="incumbent" else label)]


def match(args):
    role, key, seed = args
    _, seat, opp, _, _ = key
    result = play(seed,"NORMAL",[command(role),command(opp)][::1-2*seat])
    require(not any(result["faults"]+result["warnings"]),f"dirty game {role} {key}")
    won = int(result["winner"]==seat)
    row = dict(zip(arena.KEY,key), score=str(won), own_score=won, opp_score=1-won,
               turns=result["turns"],cand_warnings=result["warnings"][seat],
               cand_faults=result["faults"][seat],opp_warnings=result["warnings"][1-seat],
               opp_faults=result["faults"][1-seat])
    return row,result["times"][seat]


def design(seeds, calibration=False):
    opponents = FAMILIES if calibration else (*FAMILIES,"incumbent")
    return arena.MatrixSpec(layouts={f"L{i}":stratum(s) for i,s in enumerate(seeds)},
                            opponents={k:k for k in opponents},profiles=["NORMAL"],
                            required_strata=["dense","sparse"])


def load(name, role, spec, inputs):
    rows = arena.load_verified_matrix(WORK/f"{name}.{role}.csv",spec,inputs[role]["manifest"])
    for row in rows:
        require(61<=row["turns"]<=171 and {row["own_score"],row["opp_score"]}=={0,1}
                and not any(row[k] for k in ("cand_warnings","opp_warnings","cand_faults","opp_faults")),
                "invalid result")
    return rows


def calibration(seeds, inputs):
    rows = load(CAL,"baseline",design(seeds[:192],True),inputs)
    result = {}
    for family in FAMILIES:
        result[family] = [sum(r["opp_score"] for r in rows if r["family"]==family and r["seat"]==i)
                          for i in (0,1)]
        require(all(48<=n<192 for n in result[family]),"insufficient challenge")
    return result


def report(data, inputs):
    spec = design(data[DEV])
    baseline, candidate = [load(DEV,role,spec,inputs) for role in ("baseline","candidate")]
    result = arena.paired_comparison(baseline,candidate,spec)
    result["leave_family_out"] = arena.leave_family_out(baseline,candidate,spec)
    times = read(WORK/f"{DEV}.times.json")
    for ts, row in zip(times,candidate,strict=True):
        require(len(ts)==(row["turns"]+1-row["seat"])//2 and len(ts)>30 and
                all(isfinite(t) and t>0 for t in ts),"missing timings")
    later = sorted(t for ts in times for i,t in enumerate(ts) if i not in (0,30))
    timing = dict(games=len(times),turn0_max=max(ts[0] for ts in times),
                  battle0_max=max(ts[30] for ts in times),later=len(later),
                  p99=later[(99*len(later)-1)//100],maximum=later[-1])
    require(max(timing["turn0_max"],timing["battle0_max"])<1000 and timing["p99"]<45
            and timing["maximum"]<75,"latency")
    require(result["overall"]["candidate_score"]>0.5 and result["overall"]["lower"]>0 and
            all(group["lower"]>0 for axis in ("seat","family","stratum","leave_family_out")
                for group in result[axis].values()),"insufficient gain")
    result.update(verdict="PASS",latency_ms=timing,inputs=inputs,
                  calibration_opponent_wins=calibration(data[CAL],inputs))
    return json.loads(json.dumps(result,default=float))


def run():
    data, ledger = verify()
    require(set(ledger.entries)=={CAL},"already spent")
    for label, src in SOURCES.items():
        build = arena.build_sanitized if label=="sanitized" else arena.build_strict
        build(src,WORK/label)
    inputs = bindings()
    save(WORK/"freeze.json",inputs)
    with ProcessPoolExecutor(5) as pool:
        for name,role in ((CAL,"baseline"),(DEV,"baseline"),(DEV,"candidate")):
            seeds = data[name] if name==DEV else data[name][:192]
            spec = design(seeds,name==CAL)
            if name==DEV and role=="baseline":
                print(calibration(data[CAL],inputs),flush=True)
                ledger.register(DEV,seeds)
            jobs = ((role,key,seeds[int(key[0][1:])]) for key in spec.keys())
            rows,times = zip(*pool.map(match,jobs,chunksize=8))
            arena.save_matrix_with_sidecar(WORK/f"{name}.{role}.csv",rows,spec,inputs[role]["manifest"])
            if role=="candidate":
                save(WORK/f"{name}.times.json",times)
            print(name,role,len(rows),flush=True)
    require(bindings()==inputs,"inputs changed")
    result = report(data,inputs)
    save(WORK/f"{DEV}.json",result)
    print(result["overall"],result["latency_ms"])


if __name__=="__main__":
    run()
