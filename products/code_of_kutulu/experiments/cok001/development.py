"""Offline 4-player development matrix for COK-001 across all seats and families."""
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from factory import arena
from factory.runner import digest
from ...adapter import RUNS, SOURCE
from ...arena import panel, splits
from ...arena.referee import layout

DIR = Path(__file__).resolve().parent
ANCHOR = RUNS / "code_of_kutulu.anchor"
CANDIDATE = DIR / "candidate.cpp"
BUILD = RUNS.parents[1] / "build" / "code_of_kutulu"
DEV = RUNS / "development-01"
SAMPLING = dict(resamples=4000, rng_seed=91)


def build_binaries():
    return {
        "baseline": arena.build_strict(SOURCE, BUILD / "baseline"),
        "candidate": arena.build_strict(CANDIDATE, BUILD / "candidate"),
    }


def spec_for(seeds):
    template = json.loads((DIR.parents[1] / "arena" / "arena_spec.json").read_text())
    template["layouts"] = {f"L{i}": layout(seed).stratum for i, seed in enumerate(seeds)}
    return arena.MatrixSpec(**template)


def gates():
    result = [arena.GateSpec("overall-gain", "overall.gain", ">", 0),
              arena.GateSpec("overall-lower", "overall.lower", ">", 0)]
    for role in ("baseline", "candidate"):
        for field in ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults"):
            result.append(arena.GateSpec(f"{role}-{field}", f"overall.{role}.{field}", "==", 0))
    for seat in ("0", "1", "2", "3"):
        result.append(arena.GateSpec(f"seat-{seat}", f"seat.{seat}.gain", ">", 0))
    for family in panel.OPPONENTS:
        result.append(arena.GateSpec(f"family-{family}", f"family.{family}.gain", ">", 0))
    for family in panel.OPPONENTS:
        result.append(arena.GateSpec(f"lfo-{family}", f"leave_family_out.{family}.lower", ">", 0))
    for stratum_name in ("open", "dense"):
        result.append(arena.GateSpec(f"stratum-{stratum_name}", f"stratum.{stratum_name}.gain", ">", 0))
    return result


def controls():
    checks = gates()
    passing = {}
    for gate in checks:
        node = passing
        *parents, field = gate.metric.split(".")
        for parent in parents:
            node = node.setdefault(parent, {})
        node[field] = int(gate.op == ">")
    if arena.evaluate_gates(passing, checks)["verdict"] != "PASS":
        raise ValueError("Invalid gate control")
    tests = []
    for gate in checks:
        node = passing
        *parents, field = gate.metric.split(".")
        for parent in parents:
            node = node[parent]
        previous = node[field]
        node[field] = {">": 0, "==": 1}[gate.op]
        tests.append((gate.name, [gate.name], arena.evaluate_gates(passing, checks)))
        node[field] = previous
    result = arena.verify_negative_controls(tests)
    if result["verdict"] != "PASS":
        raise ValueError("Undetected gate control fault")
    return result


def task(args):
    role, field, key, seed, binary = args
    seat = key[1]
    game, warnings, faults = panel.play_role(seed, seat, binary, field)
    scores = game.scores()
    own = scores[seat]
    opp = max(scores[other] for other in range(4) if other != seat)
    token = "1" if own > opp else ("0.5" if own == opp else "0")
    row = dict(zip(arena.KEY, key))
    row.update(
        score=token,
        turns=game.turn,
        own_score=own,
        opp_score=opp,
        cand_warnings=warnings,
        cand_faults=faults,
        opp_warnings=0,
        opp_faults=0,
        spooks=game.explorers[seat].spooks,
    )
    return row


def manifest(seeds, binaries):
    inputs = [SOURCE, CANDIDATE, DIR / "development.py", *sorted((DIR.parents[1] / "arena").glob("*.py"))]
    return {
        "split_sha256": digest(splits.SPLITS.read_bytes()),
        "seeds_sha256": digest(json.dumps(seeds).encode()),
        "files": {str(path.relative_to(DIR.parents[3])): digest(path.read_bytes()) for path in inputs},
        "binaries": {role: digest(path.read_bytes()) for role, path in binaries.items()},
    }


def run():
    seeds = splits.spend("development-01")
    binaries = build_binaries()
    spec = spec_for(seeds)
    frozen = manifest(seeds, binaries)
    frozen_bytes = json.dumps(frozen, sort_keys=True, indent=2).encode()
    DEV.mkdir(parents=True, exist_ok=True)
    (DEV / "manifest.json").write_bytes(frozen_bytes)
    manifest_sha = digest(frozen_bytes)
    rows = {}
    tasks = []
    for role in ("baseline", "candidate"):
        for key in spec.keys():
            seed = seeds[int(key[0][1:])]
            tasks.append((role, key[2], key, seed, binaries[role]))
    with ProcessPoolExecutor(5) as pool:
        results = list(pool.map(task, tasks, chunksize=4))
    per_role = {"baseline": [], "candidate": []}
    for (role, *_rest), row in zip(tasks, results):
        per_role[role].append(row)
    for role in ("baseline", "candidate"):
        rows[role] = per_role[role]
        arena.save_matrix_with_sidecar(DEV / f"{role}.csv", rows[role], spec, manifest_sha)
    if manifest(seeds, binaries) != frozen:
        raise ValueError("Development input drift")
    base = arena.load_verified_matrix(DEV / "baseline.csv", spec, manifest_sha)
    cand = arena.load_verified_matrix(DEV / "candidate.csv", spec, manifest_sha)
    report = arena.paired_comparison(base, cand, spec, **SAMPLING)
    report["leave_family_out"] = arena.leave_family_out(base, cand, spec, **SAMPLING)
    report["evaluation"] = arena.evaluate_gates(report, gates())
    report["negative_controls"] = controls()
    report["manifest_sha256"] = manifest_sha
    report["distinctness"] = panel.distinctness()
    report["verdict"] = report["evaluation"]["verdict"]
    (DEV / "report.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
    print(report["verdict"], "overall", report["overall"]["baseline_score"],
          report["overall"]["candidate_score"], "gain", report["overall"]["gain"],
          "lower", report["overall"]["lower"])
    print("failed", [k for k, v in report["evaluation"]["gates"].items() if v["status"] != "PASS"])
    return report["verdict"] == "PASS"


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
