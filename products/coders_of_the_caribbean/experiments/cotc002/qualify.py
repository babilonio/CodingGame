"""One-shot, balanced local comparison. Does not launch live games."""
import argparse
import json


from factory import arena
from factory.runner import digest
from ...adapter import HERE, RUNS
from .matches import CANDIDATE, DIRECTORY, FAMILIES, binaries, builds, match, split, stratum
from ...arena.referee import referee, source

RESAMPLING = dict(resamples=2000, rng_seed=43)


def gates():
    result = [arena.GateSpec("gain", "overall.lower", ">", 0)]
    for role in ("baseline", "candidate"):
        for field in ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults"):
            result.append(arena.GateSpec(f"{role}-{field}", f"overall.{role}.{field}", "==", 0))
    for axis, labels in (("seat", ["0", "1"]), ("stratum", ["1", "2", "3"]),
                         ("family", FAMILIES), ("leave_family_out", FAMILIES)):
        for label in labels:
            metric = "lower" if axis == "leave_family_out" else "gain"
            result.append(arena.GateSpec(f"{axis}-{label}", f"{axis}.{label}.{metric}", ">", 0))
    return result


def controls():
    """Each control changes one observation from an otherwise passing report."""
    report = {}
    checks = gates()
    for gate in checks:
        node = report
        *parents, key = gate.metric.split(".")
        for parent in parents:
            node = node.setdefault(parent, {})
        node[key] = int(gate.op == ">")
    if arena.evaluate_gates(report, checks)["verdict"] != "PASS":
        raise ValueError("Broken positive control")
    cases = []
    for gate in checks:
        node = report
        *parents, key = gate.metric.split(".")
        for parent in parents:
            node = node[parent]
        previous = node[key]
        node[key] = 1 - previous
        cases.append((gate.name, [gate.name], arena.evaluate_gates(report, checks)))
        node[key] = previous
    return arena.verify_negative_controls(cases)


def valid(row):
    return (0 <= row["own_score"] <= 300 and 0 <= row["opp_score"] <= 300
            and 1 <= row["turns"] <= 200
            and row["exposed_turns"] == min(row["turns"], 30)
            and row["survived_horizon"] == int(row["turns"] >= 30))


def manifest(folder, programs):
    seeds = folder / "seeds.json"
    files = [DIRECTORY / name for name in ("matches.py", "qualify.py", "arena_spec.json")]
    files += [HERE / "contracts.py", folder / "spec.json", RUNS / "calibration-03/calibration.json",
              RUNS / "parity2.json", HERE / "arena/referee.py", HERE / "arena/matches.py"]
    calibrated = json.loads((RUNS / "calibration-03/calibration.json").read_bytes())
    if calibrated["harness"] != digest((DIRECTORY / "matches.py").read_bytes()):
        raise ValueError("Calibration harness drift")
    records = {}
    for key, (src, flags) in builds().items():
        sha = digest(programs[key].read_bytes())
        if key in FAMILIES and sha != calibrated["binaries"][key]:
            raise ValueError("Panel drift")
        records[key] = dict(build=arena.compute_cpp_manifest(src, seeds, flags=flags), binary=sha)
    return dict(builds=records, referee=digest(source().encode()), resampling=RESAMPLING,
                files={str(i) + "-" + p.name: digest(p.read_bytes()) for i, p in enumerate(files)})


def score(matrices, spec):
    args = matrices["baseline"], matrices["candidate"], spec
    report = arena.paired_comparison(*args, **RESAMPLING)
    report["leave_family_out"] = arena.leave_family_out(*args, **RESAMPLING)
    report["evaluation"] = arena.evaluate_gates(report, gates())
    return report


def run(name, sealed):
    controls_report = controls()
    if controls_report["verdict"] != "PASS":
        raise ValueError("Gate controls failed")
    programs = binaries()
    arena.check_source_size(CANDIDATE)
    folder, seeds = split(("qualification-" if sealed else "development-") + name, 32 if sealed else 16)
    layouts = {f"L{i}": seed for i, seed in enumerate(seeds)}
    template = json.loads((DIRECTORY / "arena_spec.json").read_text())
    template["layouts"] = {key: stratum(seed) for key, seed in layouts.items()}
    (folder / "spec.json").write_text(json.dumps(template, indent=2))
    spec = arena.MatrixSpec.load(folder / "spec.json", row_validator=valid)
    frozen = manifest(folder, programs)
    raw = json.dumps(frozen, sort_keys=True).encode()
    (folder / "manifest.json").write_bytes(raw)
    matrices = {}
    with referee() as engine:
        for role, binary in (("baseline", programs["incumbent"]), ("candidate", programs["candidate"])):
            rows = []
            for key in spec.keys():
                layout, seat, opponent, _, _ = key
                players = (binary, programs[opponent]) if seat == 0 else (programs[opponent], binary)
                turns, scores, counters = match(engine, layouts[layout], *players)
                us, them = scores[seat], scores[1-seat]
                # Protocol failures abort and retire the whole split.
                cw, cf = counters[seat]
                ow, of = counters[1-seat]
                rows.append(dict(zip(arena.KEY, key), turns=turns, own_score=us, opp_score=them,
                                 score="1" if us > them else "0" if us < them else "0.5",
                                 cand_warnings=cw, cand_faults=cf, opp_warnings=ow, opp_faults=of,
                                 exposed_turns=min(turns, 30), survived_horizon=int(turns >= 30)))
            path = folder / (role + ".csv")
            arena.save_matrix_with_sidecar(path, rows, spec, digest(raw))
            matrices[role] = arena.load_verified_matrix(path, spec, digest(raw))
    if frozen != manifest(folder, programs):
        raise ValueError("Inputs changed during evaluation")
    report = score(matrices, spec)
    report.update(sealed=sealed, manifest_sha256=digest(raw), negative_controls=controls_report)
    (folder / "report.json").write_text(json.dumps(report, default=str, indent=2))
    print(folder.name, report["evaluation"]["verdict"])
    for group, part in [("overall", report["overall"]), *report["family"].items()]:
        print(group, {k: round(float(part[k]), 3) for k in
                      ("baseline_score", "candidate_score", "gain", "lower")})
    return report["evaluation"]["verdict"] == "PASS"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--sealed", action="store_true", help="Spend reviewed qualification split")
    args = parser.parse_args()
    raise SystemExit(0 if run(args.name, args.sealed) else 1)
