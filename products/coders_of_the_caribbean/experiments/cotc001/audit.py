"""Read-only reproduction of the frozen development evidence in this checkout."""
import json

from factory import arena, job, paired
from factory.runner import digest
from ...arena.qualify import (BUILD, CANDIDATE, DIRECTORY, RUNS, controls,
                              gates, manifest, score, valid)
from ...arena.matches import stratum
from ...arena.parity import audit


def require(condition, label):
    if not condition:
        raise ValueError(f"Evidence mismatch: {label}")


def read(path):
    return json.loads(path.read_bytes())


def check_controls(matrices, spec):
    # Reproduce the zero-gain rejection and inject faults into actual rows.
    base = matrices["baseline"]
    neutral = arena.paired_comparison(base, base, spec, resamples=100)
    neutral["leave_family_out"] = arena.leave_family_out(base, base, spec, resamples=100)
    cases = [("identical", ["gain"], arena.evaluate_gates(neutral, gates()))]
    for role in matrices:
        for field in ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults"):
            changed = dict(matrices)
            rows = changed[role]
            changed[role] = [dict(rows[0], **{field: 1}), *rows[1:]]
            result = arena.paired_comparison(changed["baseline"], changed["candidate"], spec,
                                             resamples=100)
            result["leave_family_out"] = arena.leave_family_out(
                changed["baseline"], changed["candidate"], spec, resamples=100)
            name = role + "-" + field
            cases.append((name, [name], arena.evaluate_gates(result, gates())))
    require(arena.verify_negative_controls(cases)["verdict"] == "PASS", "row controls")


def check():
    evidence = read(CANDIDATE.with_name("evidence.json"))
    for rel, expected in evidence["private_digests"].items():
        require(digest((RUNS / rel).read_bytes()) == expected, rel)
    require(audit() == read(RUNS / "parity.json"), "parity")
    plan = read(RUNS / "COTC-001.plan.json")
    paired._check_plan(plan)
    require(job._cohort_digest(plan) == evidence["cohort_sha256"], "cohort")
    require(digest(CANDIDATE.read_bytes()) == plan["candidate_sha256"], "candidate")
    require(job._gate_manifest_digest(read(CANDIDATE.with_name("gates.json")))
            == evidence["gate_manifest_sha256"], "gates")
    configs = {g["gate_id"]: g.get("config_sha256") for g in
               read(CANDIDATE.with_name("gates.json"))["gates"]}
    for kind, names in {
        "parity": ["Bridge.java", "referee.py", "parity.py"],
        "latency": ["latency.py", "../contracts.py", "../scenarios.py"],
        "matrix": ["arena_spec.json", "qualify.py", "matches.py", "panel.py",
                   "Bridge.java", "referee.py", "../contracts.py"],
    }.items():
        hashes = {name: digest((DIRECTORY / name).read_bytes()) for name in names}
        require(digest(json.dumps(hashes, sort_keys=True).encode()) == configs[kind], kind)
    folder = RUNS / "development-03"
    builds = {"baseline": BUILD / "active", "candidate": BUILD / "cotc001"}
    frozen = manifest(folder, builds)
    require(frozen == read(folder / "manifest.json"), "build manifest")
    spec = arena.MatrixSpec.load(folder / "spec.json", row_validator=valid)
    seeds = read(folder / "seeds.json")
    registry = arena.SplitRegistry(RUNS / "spent_splits.json", bits=48)
    independent = arena.SplitRegistry(bits=48)
    entry = independent.register("check", seeds, counts={"1": 6, "2": 6, "3": 6}, stratum=stratum)
    require(entry == registry.entries["development-03"], "exclusion ledger")
    require(dict(spec.layouts) == {f"L{i}": stratum(s) for i, s in enumerate(seeds)}, "layout strata")
    sha = digest((folder / "manifest.json").read_bytes())
    matrices = {key: arena.load_verified_matrix(folder / f"{key}.csv", spec, sha) for key in builds}
    check_controls(matrices, spec)
    report = score(matrices, spec)
    report.update(sealed=False, manifest_sha256=sha, negative_controls=controls())
    require(json.loads(json.dumps(report, default=str)) == read(folder / "report.json"), "statistics")
    print("PASS replay parity, frozen files, seed exclusions, development matrices and paired plan")


if __name__ == "__main__":
    check()
