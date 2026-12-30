"""Recompute the COTC-002 review evidence without spending games or layouts."""
import json
import subprocess

from factory import arena, job
from factory.runner import digest
from ...scenarios import wire
from . import config, parity, qualify
from .config import read
from .matches import CANDIDATE, DIRECTORY, FAMILIES, RUNS, binaries, stratum


def require(result, label):
    if not result:
        raise ValueError(f"Evidence mismatch: {label}")


def check_splits():
    ledger = arena.SplitRegistry(RUNS / "spent_splits.json", bits=48)
    ranked = sorted({int(dict(line.split("=") for line in read(parity.LIVE / (gid + ".json"))
                              ["game_options"].splitlines())["seed"])
                     for gid in read(parity.LIVE / "battles.json")})
    independent = arena.SplitRegistry(bits=48)
    require(independent.register("ranked-01", ranked) == ledger.entries["ranked-01"], "ranked")
    for name, count in (("calibration-03", 6), ("development-06", 16)):
        seeds = read(RUNS / name / "seeds.json")
        entry = independent.register(name, seeds, stratum=stratum,
                                     counts={str(i): count for i in (1, 2, 3)})
        require(entry == ledger.entries[name], name)
    return seeds


def check_rows(matrices, spec):
    cases = []
    baseline = matrices["baseline"]
    neutral = arena.paired_comparison(baseline, baseline, spec, resamples=100)
    neutral["leave_family_out"] = arena.leave_family_out(baseline, baseline, spec, resamples=100)
    cases.append(("identical", ["gain"], arena.evaluate_gates(neutral, qualify.gates())))
    for side in matrices:
        for field in ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults"):
            rows = matrices[side]
            changed = dict(matrices)
            changed[side] = [dict(rows[0], **{field: 1}), *rows[1:]]
            report = arena.paired_comparison(changed["baseline"], changed["candidate"], spec,
                                             resamples=100)
            report["leave_family_out"] = arena.leave_family_out(
                changed["baseline"], changed["candidate"], spec, resamples=100)
            name = side + "-" + field
            cases.append((name, [name], arena.evaluate_gates(report, qualify.gates())))
    require(arena.verify_negative_controls(cases)["verdict"] == "PASS", "injected row controls")


def check():
    evidence = read(DIRECTORY / "evidence.json")
    for rel, expected in evidence["private_digests"].items():
        require(digest((RUNS / rel).read_bytes()) == expected, rel)
    plan = config.live_plan()
    require(plan == read(RUNS / "COTC-002.plan.json"), "screen")
    require(job._cohort_digest(plan) == evidence["cohort_sha256"], "cohort")
    gates = config.gates(plan)
    require(gates == read(DIRECTORY / "gates.json"), "gate inputs")
    require(job._gate_manifest_digest(gates) == evidence["gate_manifest_sha256"], "gate digest")
    programs = binaries()
    sha = digest(CANDIDATE.read_bytes())
    binary_sha = digest(programs["candidate"].read_bytes())
    require(sha == evidence["candidate_source_sha256"] == plan["candidate_sha256"], "source")
    require(binary_sha == evidence["candidate_binary_sha256"], "binary")
    record = job.JobStore().get(evidence["job_id"])["artifacts"]
    require(record["gate_manifest"] == gates and record["candidate_source_sha256"] == sha
            and record["candidate_binary_sha256"] == binary_sha, "job")
    for key in ("strategy", "sanitizer"):
        result = record[key + "_check"]
        require(result == evidence[key] and result["source_sha256"] == sha
                and result["verdict"] == "PASS", key)
    for key in ("parity", "latency"):
        result = record["gate_results"][key]
        require(result["verdict"] == "PASS" and result["candidate_source_sha256"] == sha
                and result["report_sha256"] == evidence["private_digests"][key + "2.json"], key)
    require(read(RUNS / "latency2.json") == evidence["latency"], "timings")
    require(parity.audit() == read(RUNS / "parity2.json") == evidence["parity"], "motion and replay")
    chase = wire(1, ["0 SHIP 10 10 0 2 80 1", "1 SHIP 6 10 0 2 65 0"])
    commands = subprocess.check_output([programs["candidate"]], input=chase * 6, text=True).splitlines()
    require(commands[0] == "MINE" and "MINE" not in commands[1:5], "mine and cooldown")
    calibration = read(RUNS / "calibration-03/calibration.json")["wdl"]
    require(calibration == evidence["calibration_wdl"], "calibration")
    for family in FAMILIES[1:]:
        require(min(calibration["incumbent vs " + family][::2]) >= 6, family)
    seeds = check_splits()
    folder = RUNS / "development-06"
    spec = arena.MatrixSpec.load(folder / "spec.json", row_validator=qualify.valid)
    require(dict(spec.layouts) == {f"L{i}": stratum(s) for i, s in enumerate(seeds)}, "layouts")
    require(qualify.manifest(folder, programs) == read(folder / "manifest.json"), "build inputs")
    binding = digest((folder / "manifest.json").read_bytes())
    matrices = {key: arena.load_verified_matrix(folder / f"{key}.csv", spec, binding)
                for key in ("baseline", "candidate")}
    check_rows(matrices, spec)
    report = qualify.score(matrices, spec)
    report.update(sealed=False, manifest_sha256=binding, negative_controls=qualify.controls())
    stored = read(folder / "report.json")
    require(json.loads(json.dumps(report, default=str)) == stored, "development statistics")
    require(stored["evaluation"]["verdict"] == "PASS" and
            stored["overall"] == evidence["development"]["overall"], "development summary")
    print("PASS job bindings, replay and motion parity, mine cooldown, split ledger, panel, "
          "development matrices, controls and screen plan")


if __name__ == "__main__":
    check()
