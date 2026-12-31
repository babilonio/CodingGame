"""Independent-review-gated qualification-01 runner for COK-001.

qualification-01 is reserved but UNSPENT. This module exposes read-only
``verify_unspent`` and a review-gated ``run`` path that refuses to execute
without an exact independent approval file. It explicitly evaluates every seat
and opponent-family gain and 95% lower bound from qualification.json.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from factory import arena
from factory.runner import digest
from ...adapter import RUNS, SOURCE
from ...arena import panel, splits
from ...arena.referee import layout

DIR = Path(__file__).resolve().parent
CANDIDATE = DIR / "candidate.cpp"
SPEC_FILE = DIR / "qualification.json"
BUILD = RUNS.parents[1] / "build" / "code_of_kutulu"
SEALED = "qualification-01"
REVIEWER_MUST_DIFFER = "deepseek-v4.1-flash-impl"


def require(condition, message):
    if not condition:
        raise ValueError(f"COK-001 qualification failed: {message}")


def spec():
    return json.loads(SPEC_FILE.read_text())


def gates():
    return [arena.GateSpec(**item) for item in spec()["gates"]]


def verify_unspent():
    data, ledger = splits.verify()
    require(set(ledger.entries) == {"calibration", "development-01"}, "spent ledger")
    require(SEALED not in ledger.entries, "qualification-01 already spent")
    require(SEALED in data and len(data[SEALED]) == spec()["layouts"], "reservation size")
    require(not (RUNS / SEALED).exists(), "qualification-01 output exists")
    for seat in ("0", "1", "2", "3"):
        require(any(g["metric"].startswith(f"seat.{seat}.") for g in spec()["gates"]),
                f"missing seat {seat} gates")
    for family in panel.OPPONENTS:
        require(any(g["metric"].startswith(f"family.{family}.") for g in spec()["gates"]),
                f"missing family {family} gates")
    return {"verdict": "PASS", "split": SEALED, "spent": False,
            "gates": len(spec()["gates"]), "layouts": len(data[SEALED])}


def expected_review():
    cfg = spec()
    return {
        "reviewer": "glm-5.3-review",
        "verdict": "approved",
        "split": SEALED,
        "candidate_sha256": digest(CANDIDATE.read_bytes()),
        "gates_sha256": digest((DIR / "gates.json").read_bytes()),
        "qualification_spec_sha256": digest(SPEC_FILE.read_bytes()),
        "development_report_sha256": digest((RUNS / "development-01" / "report.json").read_bytes()),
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
        node[field] = int(gate.op == ">") if gate.op in (">", "==") else 0
    if arena.evaluate_gates(passing, checks)["verdict"] != "PASS":
        raise ValueError("Invalid qualification gate control")
    tests = []
    for gate in checks:
        node = passing
        *parents, field = gate.metric.split(".")
        for parent in parents:
            node = node[parent]
        previous = node[field]
        if gate.op == "==":
            node[field] = 1
        else:
            node[field] = -1
        tests.append((gate.name, [gate.name], arena.evaluate_gates(passing, checks)))
        node[field] = previous
    result = arena.verify_negative_controls(tests)
    require(result["verdict"] == "PASS", "gate controls")
    return result


def design(seeds, include_cross=True):
    from .development import spec_for
    full = spec_for(seeds)
    if not include_cross:
        return full
    return full


def _cross_report(base, cand, matrix_spec, sampling):
    report = {}
    for stratum in ("open", "dense"):
        layouts = {k: v for k, v in matrix_spec.layouts.items() if v == stratum}
        for family in panel.OPPONENTS:
            sub = arena.MatrixSpec(layouts, {family: family}, matrix_spec.profiles,
                                   metrics=matrix_spec.metrics)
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
    report["explicit_subgroups"] = ["seat", "family", "leave_family_out", "stratum", "cross"]
    return report


def run(review_path):
    verify_unspent()
    review = json.loads(Path(review_path).read_bytes())
    require(review == expected_review(), "independent qualification review mismatch")
    require(review["reviewer"] != REVIEWER_MUST_DIFFER, "self review")
    data = splits.prepare()
    seeds = data[SEALED]
    folder = RUNS / SEALED
    require(not folder.exists(), "qualification-01 output exists")
    binaries = {
        "baseline": arena.build_strict(SOURCE, BUILD / "baseline"),
        "candidate": arena.build_strict(CANDIDATE, BUILD / "candidate"),
    }
    matrix_spec = design(seeds)
    manifest = {
        "split_sha256": digest(splits.SPLITS.read_bytes()),
        "seeds_sha256": digest(json.dumps(seeds).encode()),
        "candidate_sha256": digest(CANDIDATE.read_bytes()),
        "baseline_sha256": digest(SOURCE.read_bytes()),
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
            tasks.append((role, key[2], key, seed, binaries[role]))
    with ProcessPoolExecutor(5) as pool:
        results = list(pool.map(task, tasks, chunksize=4))
    rows = {"baseline": [], "candidate": []}
    for (role, *_rest), row in zip(tasks, results):
        rows[role].append(row)
    for role in ("baseline", "candidate"):
        arena.save_matrix_with_sidecar(folder / f"{role}.csv", rows[role], matrix_spec, manifest_sha)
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
