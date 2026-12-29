"""Evaluate revision 10 without modifying earlier frozen inputs or caches."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import secrets
import sys

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
sys.path[:0] = [str(PROJECT / "w5"), str(PROJECT / "w3")]
import validate as previous
from validate import arena, splits, sha, require, write_once, STAGES
import verify
from factory.arena import (SplitRegistry, generate_split, verify_splits,
                           compute_cpp_manifest, ensure_verified_binary, STRICT, SANITIZED)

SOURCE = HERE / "candidate.cpp"
SOURCES = (arena.RUNNER_SRC, arena.CONTROLS_SRC)
PRIVATE = arena.RUNS_DIR.parent / "r10"
HEADER = '-DCR011_CANDIDATE_HEADER="../r10/adapter.hpp"'
DEV = HERE / "dev.json"
FREEZE = HERE / "freeze.json"
EXPECTED = "819ef7df17271b50de0ac6046dbf32b49c58a5116c993bde7eb717f694d00db9"


def runner(flags=STRICT):
    opts = dict(seed_file=arena.DEV_SEEDS, flags=(*flags, HEADER))
    manifest = compute_cpp_manifest(SOURCES, **opts)["sha256"]
    path = arena.BUILD_DIR / ("r10-" + manifest[:16])
    binary = ensure_verified_binary(SOURCES, path, **opts)
    require(manifest == compute_cpp_manifest(SOURCES, **opts)["sha256"], "build changed")
    return binary, manifest


def standalone():
    # The original verifier derives all build and input locations from these two paths.
    verify.HERE = HERE
    verify.BUILD = arena.ROOT / "build/cr011/r10"
    return verify.verify()


def freeze():
    """Bind validation to the exact source, runner, tests, gates and development verdict."""
    dev = json.loads(DEV.read_text())
    require(sha(SOURCE) == EXPECTED == dev["standalone"]["sha256"], "candidate changed")
    require(dev["verdict"] == "PASS" and not dev["failed_gates"], "dev failed")
    binary, manifest = runner()
    require(manifest == dev["runner_manifest_sha256"], "development runner changed")
    gates = {g.name: [g.op, str(g.threshold)] for g in arena.release_gates()}
    require(gates == {n: [v["op"], v["threshold"]] for n, v in dev["gates"].items()},
            "gate mismatch")
    files = [Path(__file__).resolve(), Path(previous.__file__), Path(splits.__file__),
             Path(arena.__file__), arena.ROOT / "factory/arena.py",
             PROJECT / "w3/verify.py", HERE / "test_candidate.cpp", DEV,
             HERE / "adapter.hpp", SOURCE, arena.SPENT_SPLITS, PROJECT / "PLAN.md"]
    data = dict(candidate_sha256=EXPECTED, runner_manifest_sha256=manifest,
                binary_sha256=sha(binary), gates=gates, layouts=STAGES,
                profiles=list(arena.PROFILES), seats=[0, 1],
                files={str(f.relative_to(arena.ROOT)): sha(f) for f in files})
    if not FREEZE.exists():
        write_once(FREEZE, data)
    require(data == json.loads(FREEZE.read_text()), "frozen inputs changed")
    return binary, manifest


def exclusions():
    """Exclude historical layouts and every other revision's allocated seed files."""
    used = previous.exclusions()
    for path in sorted(PRIVATE.parent.glob("*/*.seeds")):
        if path.parent != PRIVATE:
            used.update(map(splits.effective_seed_48, arena.read_seeds(path)))
    return used


def check_stage(name):
    if name == "final_qualification":
        validation = json.loads((HERE / "validation.json").read_text())
        require(validation["freeze_sha256"] == sha(FREEZE) and validation["verdict"] == "PASS"
                and not validation["failed_gates"], "validation did not pass")


def allocate(name):
    """Allocate once, or resume only the identical ordered split and frozen policy."""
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
        write_once(public, dict(name=name, layouts=size,
                                excluded_before_allocation=len(used) + len(registry.used) - size,
                                raw_sha256=entry["raw_sha256"],
                                effective48_sha256=entry["canonical_sha256"],
                                ordered_sha256=sha(seed_path), freeze_sha256=sha(FREEZE),
                                per_starting_hp=size // 16, status="spent"))
    record = json.loads(public.read_text())
    require(sha(seed_path) == record["ordered_sha256"] and record["freeze_sha256"] == sha(FREEZE),
            "split inputs changed")
    values = arena.read_seeds(seed_path)
    entry = verify_splits({name: values}, registry=SplitRegistry(bits=48), **params)[name]
    require(entry == registry.entries[name] and entry["raw_sha256"] == record["raw_sha256"]
            and entry["canonical_sha256"] == record["effective48_sha256"], "split mismatch")
    return values, seed_path


def evaluate(name, binary, manifest, seeds, path, workers):
    pairs, sizes = [], {}
    for suite in ("panel", "h2h"):
        for bot in ("CR005", "external"):
            rows = arena.run_or_load_matrix(binary=binary, manifest_sha=manifest,
                candidate=bot, suite=suite, profiles=arena.PROFILES, split_name="r10_" + name,
                seed_path=path, seeds=seeds, workers=workers)
            pairs.append(rows)
            sizes[suite + "_" + bot] = len(rows)
            print(name, suite, bot, len(rows), flush=True)
        pairs.append(arena.make_spec(seeds, suite, arena.PROFILES))
    report = arena.compute_enriched_report(*pairs)
    verdict = arena.evaluate_gates(report, arena.release_gates())
    result = arena.summarize_evaluation("CR011-r10", report, verdict)
    direct = Counter(r["score"] for r in pairs[4] if r["profile"] == "gold"
                     and r["opponent"] == "ctrl_cr005")
    result.update(split=name, layouts=len(seeds), games=sizes, standalone=standalone(),
                  runner_manifest_sha256=manifest, split_sha256=sha(path),
                  direct_gold=dict(wins=direct["1"], draws=direct["0.5"], losses=direct["0"]))
    require(runner() == (binary, manifest), "runner changed during evaluation")
    return result


def qualify(name, binary, manifest, workers, out):
    if out.exists():
        result = json.loads(out.read_text())
        require(result["freeze_sha256"] == sha(FREEZE), "report mismatch")
        return result
    values, path = allocate(name)
    result = evaluate(name, binary, manifest, values, path, workers)
    require(allocate(name)[0] == values, "layout drift")
    result["freeze_sha256"] = sha(FREEZE)
    write_once(out, result)
    return result


def run(name, workers):
    os.chdir(PROJECT)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    out = HERE / (name + ".json")
    if name == "dev":
        seeds = arena.verify_split_integrity("dev", arena.DEV_SEEDS)
        binary, manifest = runner()
        result = evaluate(name, binary, manifest, seeds, arena.DEV_SEEDS, workers)
        write_once(out, result)
        return result
    binary, manifest = freeze()
    return qualify(name, binary, manifest, workers, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("dev", *STAGES))
    parser.add_argument("--workers", type=int, default=11)
    args = parser.parse_args()
    result = run(args.stage, args.workers)
    print(result["verdict"], result["failed_gates"])
    sys.exit(0 if result["verdict"] == "PASS" else 1)
