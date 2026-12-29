"""One-shot CR-011 evaluation. Keep layout values and raw rows under runs/."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
sys.path[:0] = [str(PROJECT / "w2"), str(PROJECT / "w0/contracts")]
import cr011_arena as arena
import splits
from factory.arena import SplitRegistry, generate_split, verify_splits

PRIVATE = arena.RUNS_DIR.parent / "w5"
FREEZE = HERE / "freeze.json"
STAGES = {"validation": 160, "final_qualification": 480}
CANDIDATE = PROJECT / "w3/candidate.cpp"
EXPECTED = "af06d67c9477e4de00a66cc900f0ff3e748d6a3f811056a0e0e093ca3697669a"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_once(path, data):
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, sort_keys=True, indent=2)
        out.write("\n")


def freeze():
    dev = json.loads((PROJECT / "w3/dev_report.json").read_text())
    require(sha(CANDIDATE) == EXPECTED == dev["standalone"]["sha256"], "candidate changed")
    require(dev["verdict"] == "PASS" and not dev["failed_gates"], "dev failed")
    binary, manifest = arena.ensure_runner(arena.DEV_SEEDS, external=True)
    require(manifest == dev["runner_manifest_sha256"], "development runner changed")
    gates = {g.name: [g.op, str(g.threshold)] for g in arena.release_gates()}
    require(gates == {n: [v["op"], v["threshold"]] for n, v in dev["gates"].items()},
            "gate mismatch")
    files = [Path(__file__).resolve(), Path(splits.__file__), Path(arena.__file__),
             arena.ROOT / "factory/arena.py", PROJECT / "w3/verify.py",
             PROJECT / "w3/test_candidate.cpp", PROJECT / "w3/dev_report.json",
             arena.SPENT_SPLITS, PROJECT / "PLAN.md"]
    data = dict(candidate_sha256=EXPECTED, runner_manifest_sha256=manifest,
                binary_sha256=sha(binary), gates=gates, layouts=STAGES,
                profiles=list(arena.PROFILES), seats=[0, 1],
                files={str(f.relative_to(arena.ROOT)): sha(f) for f in files})
    if not FREEZE.exists():
        write_once(FREEZE, data)
    require(data == json.loads(FREEZE.read_text()), "frozen inputs changed")
    return binary, manifest


def exclusions():
    _, used, _ = splits.collect_exclusion(arena.ROOT / "runs/code_royale")
    used.update(splits.effective_seed_48(s) for s in splits.scan_runs_dir(arena.ROOT / "runs/factory"))
    for name, path in (("dev", arena.DEV_SEEDS), ("calibration", arena.CALIBRATION_SEEDS)):
        used.update(map(splits.effective_seed_48, arena.verify_split_integrity(name, path)))
    return used


def check_stage(name):
    if name == "final_qualification":
        previous = json.loads((HERE / "validation.json").read_text())
        require(previous["freeze_sha256"] == sha(FREEZE) and previous["verdict"] == "PASS"
                and not previous["failed_gates"], "validation did not pass")


def allocate(name):
    check_stage(name)
    size = STAGES[name]
    counts = {hp: size // 16 for hp in splits.HP_VALUES}
    registry = SplitRegistry(PRIVATE / "spent_splits.json", bits=48)
    if name == "final_qualification":
        require(registry.entries["validation"]["raw_sha256"] ==
                json.loads((HERE / "validation_split.json").read_text())["raw_sha256"],
                "missing validation ledger")
    used = exclusions()
    params = dict(excluded=used, counts=counts, stratum=splits.hp_for_seed)
    seed_path = PRIVATE / (name + ".seeds")
    public = HERE / (name + "_split.json")
    if not public.exists():
        require(name not in registry.entries and not seed_path.exists(), "incomplete split allocation")
        values = generate_split(size, secrets.randbits(128), registry=registry, **params)
        with seed_path.open("x") as out:
            out.writelines(f"{v}\n" for v in values)
        entry = registry.register(name, values, **params)
        write_once(public, dict(name=name, layouts=size, excluded_before_allocation=len(used) + len(registry.used) - size,
                                raw_sha256=entry["raw_sha256"], effective48_sha256=entry["canonical_sha256"],
                                ordered_sha256=sha(seed_path), freeze_sha256=sha(FREEZE),
                                per_starting_hp=size // 16, status="spent"))
    # Resume only on the exact same ordered layout file and policy.
    record = json.loads(public.read_text())
    require(sha(seed_path) == record["ordered_sha256"] and record["freeze_sha256"] == sha(FREEZE),
            "split inputs changed")
    values = arena.read_seeds(seed_path)
    entry = verify_splits({name: values}, registry=SplitRegistry(bits=48), **params)[name]
    require(entry == registry.entries[name] and entry["raw_sha256"] == record["raw_sha256"]
            and entry["canonical_sha256"] == record["effective48_sha256"], "split mismatch")
    return values, seed_path


def run(stage, workers):
    os.chdir(PROJECT)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    binary, manifest = freeze()
    out = HERE / (stage + ".json")
    if out.exists():
        report = json.loads(out.read_text())
        require(report["freeze_sha256"] == sha(FREEZE), "report mismatch")
        return report
    values, path = allocate(stage)
    pairs = []
    sizes = {}
    for suite in ("panel", "h2h"):
        for candidate in ("CR005", "external"):
            rows = arena.run_or_load_matrix(binary=binary, manifest_sha=manifest,
                candidate=candidate, suite=suite, profiles=arena.PROFILES, split_name=stage,
                seed_path=path, seeds=values, workers=workers)
            pairs.append(rows)
            sizes[suite + "_" + candidate] = len(rows)
            print(stage, suite, candidate, len(rows), "games complete", flush=True)
        pairs.append(arena.make_spec(values, suite, arena.PROFILES))
    report = arena.compute_enriched_report(*pairs)
    verdict = arena.evaluate_gates(report, arena.release_gates())
    result = arena.summarize_evaluation("CR011", report, verdict)
    standalone = json.loads(subprocess.check_output([sys.executable, PROJECT / "w3/verify.py"]))
    require(standalone["sha256"] == EXPECTED and freeze() == (binary, manifest), "source drift")
    require(allocate(stage)[0] == values, "layout drift")
    direct = Counter(r["score"] for r in pairs[4] if r["profile"] == "gold" and r["opponent"] == "ctrl_cr005")
    result.update(split=stage, layouts=len(values), games=sizes, standalone=standalone,
                  freeze_sha256=sha(FREEZE), split_sha256=sha(path),
                  direct_gold=dict(wins=direct["1"], draws=direct["0.5"], losses=direct["0"]))
    write_once(out, result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    result = run(args.stage, args.workers)
    print(result["verdict"], result["failed_gates"])
    sys.exit(0 if result["verdict"] == "PASS" else 1)
