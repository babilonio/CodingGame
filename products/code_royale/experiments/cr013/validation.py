"""One CR-013 validation split. No sealed or live entry points."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory

from experiment import BUILD, HERE, RUNS, c, prepare
from factory.arena import (STRICT, SplitRegistry, compute_cpp_manifest,
                           ensure_verified_binary, generate_split, load_verified_matrix)
from factory.runner import path_lock

sys.path.insert(0, str(c.OLD / "w5"))
import validate as history

arena = c.arena
require = history.require
sha = c.digest
CANDIDATE = "9d7a135068b7d2766e55b2da13264f7bd644899d127ccd5ce6f6bd81c79023d4"
FREEZE = HERE / "freeze.json"
SEEDS = RUNS / "validation.seeds"
LEDGER = RUNS / "spent_splits.json"
SPLIT = HERE / "validation_split.json"
RESULT = HERE / "validation.json"
REVIEW = HERE / "review.json"
LABEL = "cr013_validation"
COUNTS = {hp: 10 for hp in history.splits.HP_VALUES}
SIZE = 160


def read(path):
    return json.loads(path.read_text())


def publish_once(path, text):
    # Publish a complete file even if interrupted, without replacing an earlier one.
    with TemporaryDirectory(dir=path.parent) as temp:
        staged = Path(temp) / path.name
        staged.write_text(text)
        os.link(staged, path)


def pin(path, data):
    if not path.exists():
        publish_once(path, json.dumps(data, sort_keys=True, indent=2)+"\n")
    require(read(path) == data, f"frozen record mismatch: {path.name}")


def exclusions():
    used = history.exclusions()
    # Account for the older sealed runs even if a private file went missing.
    for rel in ("w5", "r8", "r9", "r10", "r11"):
        folder = arena.RUNS_DIR.parent / rel
        prior = SplitRegistry(folder / "spent_splits.json", bits=48)
        stages = {"validation", "final_qualification"} if rel == "r11" else {"validation"}
        require(stages <= prior.entries.keys(), "missing previous allocation")
        for stage in stages:
            path = folder / (stage + ".seeds")
            public = read(c.OLD / rel / (stage + "_split.json"))
            entry = SplitRegistry(bits=48).verify({stage: arena.read_seeds(path)})[stage]
            require(entry == prior.entries[stage] and sha(path) == public["ordered_sha256"]
                    and entry["canonical_sha256"] == public["effective48_sha256"],
                    "historical allocation mismatch")
    for path in (arena.ROOT / "runs").rglob("*.seeds"):
        if path != SEEDS:
            used.update(map(history.splits.effective_seed_48, arena.read_seeds(path)))
    require(len(used) >= 2749, "incomplete exclusion history")
    return used


def freeze(used):
    dev = read(HERE / "dev.json")
    checks = read(HERE / "verification.json")
    require(CANDIDATE == sha(HERE / "candidate.cpp") == checks["sha256"] == dev["sha256"],
            "changed candidate")
    require(checks["checks"] == "PASS" and dev["verdict"] == "PASS" and not dev["failed_gates"],
            "development or protocol failure")
    gates = {g.name: [g.op, str(g.threshold)] for g in arena.release_gates()}
    require(len(gates) == 46 and gates == {k: [v["op"], v["threshold"]]
            for k, v in dev["gates"].items() if v["status"] == "PASS"}, "gate drift")
    prepare()
    sources = (arena.RUNNER_SRC, arena.CONTROLS_SRC)
    flags = (*STRICT, f'-DCR011_CANDIDATE_HEADER="{BUILD}/adapter013.hpp"')
    opts = dict(flags=flags, seed_file=arena.DEV_SEEDS)
    manifest = compute_cpp_manifest(sources, **opts)["sha256"]
    require(manifest == dev["runner_manifest_sha256"], "development runner changed")
    binary = ensure_verified_binary(sources, BUILD / manifest[:16], **opts)
    files = [HERE / name for name in ("validation.py", "experiment.py", "development.py",
             "candidate.cpp", "check.sh", "test.cpp", "dev.json", "verification.json")]
    files += [Path(m.__file__) for m in (arena, history, history.splits, c)]
    files += [arena.ROOT / "factory" / name for name in ("arena.py", "runner.py")]
    files += [arena.SPENT_SPLITS, c.HERE / "adapter.hpp", c.HERE / "verify.py"]
    pin(FREEZE, dict(candidate_sha256=CANDIDATE, runner_manifest_sha256=manifest,
        binary_sha256=sha(binary), gates=gates, profiles=list(arena.PROFILES),
        panel=arena.PANEL_OPPONENTS, head_to_head=arena.H2H_OPPONENTS, seats=[0, 1],
        layouts=SIZE, per_starting_hp=10, excluded=len(used),
        exclusion_sha256=history.splits._sha256_seed_list(used),
        bootstrap=dict(resamples=10000, rng_seed=900996),
        files={str(f.relative_to(arena.ROOT)): sha(f) for f in files}))
    return binary, manifest


def allocate(used, *, allow_new):
    params = dict(excluded=used, counts=COUNTS, stratum=arena.hp_for_seed)
    registry = SplitRegistry(LEDGER, bits=48)
    if not SEEDS.exists():
        require(allow_new and not registry.entries and not SPLIT.exists() and not RESULT.exists(),
                "missing validation split")
        seeds = generate_split(SIZE, secrets.randbits(128), registry=registry, **params)
        publish_once(SEEDS, "".join(f"{v}\n" for v in seeds))
    seeds = arena.read_seeds(SEEDS)
    entry = SplitRegistry(bits=48).verify({"validation": seeds}, **params)["validation"]
    if not registry.entries:
        require(allow_new and not SPLIT.exists() and not RESULT.exists(), "missing private ledger")
        registry.register("validation", seeds, **params)
    require(registry.entries == {"validation": entry}, "allocation changed")
    require(SPLIT.exists() or (allow_new and not RESULT.exists()), "missing public ledger")
    pin(SPLIT, dict(name="validation", layouts=SIZE, per_starting_hp=10, status="spent",
        excluded_before_allocation=len(used), ordered_sha256=sha(SEEDS),
        raw_sha256=entry["raw_sha256"], effective48_sha256=entry["canonical_sha256"],
        freeze_sha256=sha(FREEZE), review_sha256=sha(REVIEW)))
    return seeds


def matrix(binary, manifest, seeds, suite, bot, workers, allow_new):
    profiles = arena.PROFILES
    path = arena.RUNS_DIR / f"{LABEL}__{suite}__{'_'.join(profiles)}__{bot}.csv"
    if not path.exists():
        require(allow_new and not RESULT.exists(), "validation matrix missing")
        arena.run_or_load_matrix(binary=binary, manifest_sha=manifest, candidate=bot,
            suite=suite, profiles=profiles, split_name=LABEL, seed_path=SEEDS,
            seeds=seeds, workers=workers)
    identity = [manifest, bot, suite, profiles, LABEL, sha(SEEDS), arena.METRIC_SCHEMA]
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    rows = load_verified_matrix(path, arena.make_spec(seeds, suite, profiles), key)
    print(suite, bot, len(rows), "games verified", flush=True)
    return rows, sha(path)


def run(action, workers):
    os.chdir(HERE)
    used = exclusions()
    require(action == "freeze" or FREEZE.exists(), "freeze first")
    binary, manifest = freeze(used)
    print("Frozen", CANDIDATE, "excluded", len(used), flush=True)
    if action == "freeze":
        return True
    review = read(REVIEW)
    require(review["verdict"] == "PASS" and review["candidate_sha256"] == CANDIDATE
            and review["development_sha256"] == sha(HERE / "dev.json"), "review not cleared")
    allow_new = action == "run"
    seeds = allocate(used, allow_new=allow_new)
    print("Spent validation layouts", len(seeds), flush=True)
    inputs, counts, digests = [], {}, {}
    for suite in ("panel", "h2h"):
        for bot in ("CR005", "external"):
            rows, digest = matrix(binary, manifest, seeds, suite, bot, workers, allow_new)
            inputs.append(rows)
            counts[suite+"_"+bot] = len(rows)
            digests[suite+"_"+bot] = digest
        inputs.append(arena.make_spec(seeds, suite, arena.PROFILES))
    require(sum(counts.values()) == 30720, "incomplete matrix")
    report = arena.compute_enriched_report(*inputs, **read(FREEZE)["bootstrap"])
    ev = arena.evaluate_gates(report, arena.release_gates())
    result = arena.summarize_evaluation("CR013", report, ev)
    direct = Counter(r["score"] for r in inputs[4] if r["profile"] == "gold"
                     and r["opponent"] == "ctrl_cr005")
    require(freeze(exclusions()) == (binary, manifest) and
            allocate(used, allow_new=False) == seeds, "inputs changed")
    result.update(split="validation", release_qualified=False, layouts=SIZE, games=counts,
        sha256=CANDIDATE, freeze_sha256=sha(FREEZE), split_sha256=sha(SEEDS),
        review_sha256=sha(REVIEW), runner_manifest_sha256=manifest, matrices=digests,
        direct_gold=dict(wins=direct["1"], draws=direct["0.5"], losses=direct["0"]))
    require(allow_new or RESULT.exists(), "missing saved result")
    pin(RESULT, result)
    print(result["verdict"], result["failed_gates"], flush=True)
    return result["verdict"] == "PASS"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "run", "verify"])
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    require(1 <= args.workers <= SIZE, "invalid workers")
    RUNS.mkdir(parents=True, exist_ok=True)
    with path_lock(RESULT):
        raise SystemExit(0 if run(args.action, args.workers) else 1)
