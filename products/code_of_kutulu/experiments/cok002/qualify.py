"""Independent-review-gated qualification-02 runner for COK-002.

qualification-02 is reserved but UNSPENT. Read-only ``verify_unspent`` checks
the fresh reservation, ledger and gate structure without launching games. The
review-gated ``run`` path refuses to execute without an exact independent GLM
approval file, binds every frozen input, evaluates all four seats and all six
opponent fields (including explicit per-seat/per-field 95% lower bounds), and
uses ``seats=matrix_spec.seats`` for cross-stratum reports.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from factory import arena
from factory.runner import digest
from ...adapter import RUNS, SOURCE
from . import panel, splits

DIR = Path(__file__).resolve().parent
ROOT = DIR.parents[3]
CANDIDATE = DIR / "candidate.cpp"
COK001_CANDIDATE = DIR.parent / "cok001" / "candidate.cpp"
SPEC_FILE = DIR / "qualification.json"
BUILD = ROOT / "build" / "cok002"
SEALED = "qualification-02"
REVIEWER = "glm-5.3-review"
REVIEWER_MUST_DIFFER = "deepseek-v4.1-flash-impl"


def require(condition, message):
    if not condition:
        raise ValueError(f"COK-002 qualification failed: {message}")


def spec():
    return json.loads(SPEC_FILE.read_text())


def gates():
    return [arena.GateSpec(**item) for item in spec()["gates"]]


def verify_unspent():
    data, ledger = splits.verify()
    cfg = spec()
    require(set(ledger.entries) == {"calibration-02", "development-02"}, "spent ledger")
    require(SEALED not in ledger.entries, "qualification-02 already spent")
    require(SEALED in data and len(data[SEALED]) == cfg["layouts"] == splits.SIZES[SEALED],
            "reservation size")
    require(cfg["split"] == SEALED and cfg["min_gain"] == 0.125, "spec header")
    require(tuple(cfg["seats"]) == (0, 1, 2, 3), "spec seats")
    require(tuple(cfg["opponents"]) == tuple(panel.OPPONENTS), "spec opponents")
    require(cfg["unspent_reservation_required"] is True, "reservation policy")
    require(not (splits.WORK / SEALED).exists(), "qualification-02 output exists")
    require(not (RUNS / SEALED).exists(), "legacy qualification-02 output exists")
    for seat in ("0", "1", "2", "3"):
        require(any(g["metric"] == f"seat.{seat}.gain" for g in cfg["gates"]),
                f"missing seat {seat} gain gate")
        require(any(g["metric"] == f"seat.{seat}.lower" for g in cfg["gates"]),
                f"missing seat {seat} lower gate")
    for family in panel.OPPONENTS:
        require(any(g["metric"] == f"family.{family}.gain" for g in cfg["gates"]),
                f"missing family {family} gain gate")
        require(any(g["metric"] == f"family.{family}.lower" for g in cfg["gates"]),
                f"missing family {family} lower gate")
        require(any(g["metric"] == f"leave_family_out.{family}.lower" for g in cfg["gates"]),
                f"missing leave-family-out {family} gate")
        for stratum in ("open", "dense"):
            require(any(g["metric"] == f"cross.{stratum}-{family}.gain" for g in cfg["gates"]),
                    f"missing cross {stratum}-{family} gate")
    require(len(cfg["gates"]) >= 46, "at least 46 gates required")
    return {"verdict": "PASS", "split": SEALED, "spent": False,
            "gates": len(cfg["gates"]), "layouts": len(data[SEALED]),
            "opponents": list(panel.OPPONENTS), "seats": list(cfg["seats"])}


def expected_review():
    cfg = spec()
    return {
        "reviewer": REVIEWER,
        "verdict": "approved",
        "split": SEALED,
        "implementer_actor": REVIEWER_MUST_DIFFER,
        "candidate_sha256": digest(CANDIDATE.read_bytes()),
        "gates_sha256": digest((DIR / "gates.json").read_bytes()),
        "qualification_spec_sha256": digest(SPEC_FILE.read_bytes()),
        "development_report_sha256": digest((splits.WORK / "development-02" / "report.json").read_bytes()),
        "development_manifest_sha256": digest((splits.WORK / "development-02" / "manifest.json").read_bytes()),
        "splits_sha256": digest(splits.SPLITS.read_bytes()),
        "min_gain": cfg["min_gain"],
    }


def controls():
    checks = gates()
    passing = {}
    for gate in checks:
        node = passing
        *parents, field = gate.metric.split(".")
        for parent in parents:
            node = node.setdefault(parent, {})
        node[field] = 0 if gate.op == "==" else int(gate.op in (">", ">="))
    if arena.evaluate_gates(passing, checks)["verdict"] != "PASS":
        raise ValueError("Invalid qualification gate control")
    tests = []
    for gate in checks:
        node = passing
        *parents, field = gate.metric.split(".")
        for parent in parents:
            node = node[parent]
        previous = node[field]
        node[field] = 1 if gate.op == "==" else -1
        tests.append((gate.name, [gate.name], arena.evaluate_gates(passing, checks)))
        node[field] = previous
    result = arena.verify_negative_controls(tests)
    require(result["verdict"] == "PASS", "gate controls")
    return result


def design(seeds):
    from .development import spec_for
    return spec_for(seeds)


def _cross_report(base, cand, matrix_spec, sampling):
    report = {}
    for stratum in ("open", "dense"):
        layouts = {k: v for k, v in matrix_spec.layouts.items() if v == stratum}
        for family in panel.OPPONENTS:
            sub = arena.MatrixSpec(layouts, {family: family}, matrix_spec.profiles,
                                   seats=matrix_spec.seats, metrics=matrix_spec.metrics)
            tables = [[row for row in rows if row["layout_id"] in layouts
                       and row["family"] == family] for rows in (base, cand)]
            report[f"{stratum}-{family}"] = arena.paired_comparison(
                *tables, sub, **sampling)["overall"]
    return report


def evaluate(seeds, inputs, folder):
    spec_obj = spec()
    matrix_spec = design(seeds)
    sampling = spec_obj["sampling"]
    base = arena.load_verified_matrix(folder / "baseline.csv", matrix_spec, inputs)
    cand = arena.load_verified_matrix(folder / "candidate.csv", matrix_spec, inputs)
    report = arena.paired_comparison(base, cand, matrix_spec, **sampling)
    report["leave_family_out"] = arena.leave_family_out(base, cand, matrix_spec, **sampling)
    report["cross"] = _cross_report(base, cand, matrix_spec, sampling)
    report["evaluation"] = arena.evaluate_gates(report, gates())
    report["negative_controls"] = controls()
    report["verdict"] = report["evaluation"]["verdict"]
    report["split"] = SEALED
    report["seats"] = list(matrix_spec.seats)
    report["opponents"] = list(panel.OPPONENTS)
    report["explicit_subgroups"] = ["seat", "family", "leave_family_out", "stratum", "cross"]
    return report


def run(review_path):
    verify_unspent()
    review = json.loads(Path(review_path).read_bytes())
    require(review == expected_review(), "independent qualification review mismatch")
    require(review["reviewer"] == REVIEWER, "reviewer must be GLM-5.3")
    require(review["reviewer"] != REVIEWER_MUST_DIFFER, "self review")
    require(review["implementer_actor"] == REVIEWER_MUST_DIFFER, "implementer actor")
    require(review["verdict"] == "approved", "review verdict")
    data = splits.prepare()
    seeds = data[SEALED]
    folder = splits.WORK / SEALED
    require(not folder.exists() and not (RUNS / SEALED).exists(), "qualification-02 output exists")
    binaries = {
        "baseline": arena.build_strict(SOURCE, BUILD / "baseline"),
        "candidate": arena.build_strict(CANDIDATE, BUILD / "candidate"),
        "cok001_reference": arena.build_strict(COK001_CANDIDATE, BUILD / "cok001_candidate"),
    }
    matrix_spec = design(seeds)
    manifest = {
        "split_sha256": digest(splits.SPLITS.read_bytes()),
        "seeds_sha256": digest(json.dumps(seeds).encode()),
        "candidate_sha256": digest(CANDIDATE.read_bytes()),
        "baseline_sha256": digest(SOURCE.read_bytes()),
        "cok001_reference_sha256": digest(COK001_CANDIDATE.read_bytes()),
        "qualification_spec_sha256": digest(SPEC_FILE.read_bytes()),
        "gates_sha256": digest((DIR / "gates.json").read_bytes()),
        "binaries": {role: digest(path.read_bytes()) for role, path in binaries.items()},
    }
    frozen = json.dumps(manifest, sort_keys=True, indent=2).encode()
    manifest_sha = digest(frozen)
    ledger = arena.SplitRegistry(splits.LEDGER)
    ledger.register(SEALED, seeds)
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_bytes(frozen)
    from .development import task
    tasks = []
    for role in ("baseline", "candidate"):
        for key in matrix_spec.keys():
            seed = seeds[int(key[0][1:])]
            tasks.append((role, key[2], key, seed, binaries[role],
                          binaries["cok001_reference"]))
    with ProcessPoolExecutor(5) as pool:
        results = list(pool.map(task, tasks, chunksize=4))
    rows = {"baseline": [], "candidate": []}
    for (role, *_rest), row in zip(tasks, results):
        rows[role].append(row)
    for role in ("baseline", "candidate"):
        arena.save_matrix_with_sidecar(folder / f"{role}.csv", rows[role],
                                       matrix_spec, manifest_sha)
    report = evaluate(seeds, manifest_sha, folder)
    (folder / "report.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
    require(report["verdict"] == "PASS", "qualification gates")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify-unspent")
    run_cmd = sub.add_parser("run")
    run_cmd.add_argument("--review", type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == "verify-unspent":
        print(json.dumps(verify_unspent(), indent=2))
    else:
        result = run(args.review)
        print(json.dumps({"verdict": result["verdict"]}, indent=2))


if __name__ == "__main__":
    main()
