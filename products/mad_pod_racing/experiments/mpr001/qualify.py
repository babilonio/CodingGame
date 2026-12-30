"""One-shot matrix. Qualification requires the coordinator's independent review clearance."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import json
from pathlib import Path

from factory import arena
from factory.runner import digest
from ...adapter import HERE, RUNS, SOURCE
from ...arena.calibrate import BUILD, PANEL, FAMILIES, programs
from ...arena.matches import match
from ...arena.splits import reserve

DIR = Path(__file__).parent
CANDIDATE = DIR/"candidate.cpp"
SOURCES = {"baseline": SOURCE, "candidate": CANDIDATE, "panel": PANEL}
STRATA = ("3", "4", "5", "6")
SAMPLING = dict(resamples=4000, rng_seed=91)
CAL = RUNS/"calibration-02"


def configuration():
    inputs = [*SOURCES.values(), HERE/"contracts.py", HERE/"arena/arena_spec.json",
              *sorted((HERE/"arena").glob("*.py")), DIR/"qualify.py",
              CAL/"calibration.json", RUNS/"history.json"]
    return digest(json.dumps([digest(p.read_bytes()) for p in inputs]).encode())


def manifest(folder):
    builds = {}
    for key, source in SOURCES.items():
        binary = BUILD/key
        build = arena.compute_cpp_manifest(source)
        data = (BUILD/(key+".sha256")).read_bytes()
        binding = json.loads(data)
        sha = digest(binary.read_bytes())
        if binding != dict(sha256=sha, manifest_sha256=build["sha256"]):
            raise ValueError(f"Stale {key} build")
        builds[key] = dict(build=build, binary=sha)
    calibration = json.loads((CAL/"calibration.json").read_bytes())
    if calibration["verdict"] != "PASS" or any(
        builds["baseline" if name == "baseline" else "panel"]["binary"] != expected
        for name,expected in calibration["binaries"].items()
    ):
        raise ValueError("Calibration mismatch")
    return dict(builds=builds, config=configuration(), sampling=SAMPLING,
                split=digest((folder/"seeds.json").read_bytes()))


def gates():
    result = [arena.GateSpec("overall", "overall.lower", ">", 0)]
    for role, field in product(("baseline","candidate"),
                               ("cand_warnings","cand_faults","opp_warnings","opp_faults")):
        result.append(arena.GateSpec(role+"-"+field, f"overall.{role}.{field}", "==", 0))
    for axis, labels in (("seat", ("0","1")), ("stratum", STRATA), ("family", FAMILIES),
                         ("leave_family_out", FAMILIES)):
        for label in labels:
            stat = "lower" if axis == "leave_family_out" else "gain"
            result.append(arena.GateSpec(axis+"-"+label, f"{axis}.{label}.{stat}", ">", 0))
    for size, family in product(STRATA, FAMILIES):
        key = size+"-"+family
        result.append(arena.GateSpec(key, f"cross.{key}.gain", ">=", 0))
    return result


def controls():
    checks = gates()
    passing = {}
    for g in checks:
        node = passing
        *parents, field = g.metric.split(".")
        for parent in parents:
            node = node.setdefault(parent, {})
        node[field] = int(g.op == ">")
    if arena.evaluate_gates(passing, checks)["verdict"] != "PASS":
        raise ValueError("Invalid control")
    tests = []
    for g in checks:
        node = passing
        *parents, field = g.metric.split(".")
        for parent in parents:
            node = node[parent]
        previous = node[field]
        node[field] = {">":0, "==":1, ">=":-1}[g.op]
        tests.append((g.name, [g.name], arena.evaluate_gates(passing, checks)))
        node[field] = previous
    result = arena.verify_negative_controls(tests)
    if result["verdict"] != "PASS":
        raise ValueError("Undetected fault")
    return result


def spec_for(seeds):
    template = json.loads((HERE/"arena/arena_spec.json").read_bytes())
    template["layouts"] = {f"L{i}":str(3+s%4) for i,s in enumerate(seeds)}
    return arena.MatrixSpec(**template, row_validator=lambda r:
        1 <= r["turns"] <= 3600 and (r["own_score"],r["opp_score"]) in
        {(0,1),(1,0),(0,0),(1,1)})


def game(args):
    key, seed, cmds = args
    seat = key[1]
    race, counts = match(seed, cmds[::1-2*seat])
    a,b = race.scores[::1-2*seat]
    (cw,cf),(ow,of) = counts[::1-2*seat]
    return dict(zip(arena.KEY,key), score=("0","0.5","1")[1+a-b], turns=race.turn,
                own_score=a, opp_score=b, cand_warnings=cw,cand_faults=cf,
                opp_warnings=ow,opp_faults=of,collisions=race.collisions)


def score(folder, spec, sha):
    base, cand = [arena.load_verified_matrix(folder/(role+".csv"),spec,sha)
                  for role in ("baseline","candidate")]
    report = arena.paired_comparison(base,cand,spec,**SAMPLING)
    report["leave_family_out"] = arena.leave_family_out(base,cand,spec,**SAMPLING)
    report["cross"] = {}
    for size,family in product(STRATA,FAMILIES):
        layouts = {k:v for k,v in spec.layouts.items() if v==size}
        sub = arena.MatrixSpec(layouts,{family:family},spec.profiles,metrics=spec.metrics)
        tables = [[r for r in rows if r["layout_id"] in layouts and r["family"]==family]
                  for rows in (base,cand)]
        report["cross"][size+"-"+family] = arena.paired_comparison(*tables,sub,**SAMPLING)["overall"]
    report["evaluation"] = arena.evaluate_gates(report,gates())
    report.update(manifest_sha256=sha, negative_controls=controls())
    return report


def run(number, sealed):
    controls()
    name = ("qualification-" if sealed else "development-") + number
    if sealed:
        from .audit import audit
        audit()
    bots = programs()
    arena.check_source_size(CANDIDATE)
    bots["candidate"] = [arena.build_strict(CANDIDATE, BUILD/"candidate")]
    folder = RUNS/name
    seeds = reserve(name, 12 if sealed else 5)
    spec = spec_for(seeds)
    frozen = manifest(folder)
    data = json.dumps(frozen,sort_keys=True).encode()
    (folder/"manifest.json").write_bytes(data)
    with ProcessPoolExecutor(5) as pool:
        for role in ("baseline","candidate"):
            tasks = [(key,seeds[int(key[0][1:])],[bots[role],bots[key[2]]]) for key in spec.keys()]
            rows = list(pool.map(game,tasks))
            arena.save_matrix_with_sidecar(folder/(role+".csv"),rows,spec,digest(data))
    if frozen != manifest(folder):
        raise ValueError("Input drift")
    report = score(folder,spec,digest(data))
    (folder/"report.json").write_text(json.dumps(report,indent=2,default=str))
    print(report["evaluation"]["verdict"],report["overall"])
    print([k for k,v in report["evaluation"]["gates"].items() if v["status"]!="PASS"])
    return report["evaluation"]["verdict"] == "PASS"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", choices=["01"])
    parser.add_argument("--sealed", action="store_true", help="Spend reviewed qualification split")
    args = parser.parse_args()
    raise SystemExit(0 if run(args.number,args.sealed) else 1)
