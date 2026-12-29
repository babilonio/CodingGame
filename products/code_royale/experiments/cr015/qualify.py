"""One sealed CR-015 qualification after fresh validation. No live operations."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import secrets

import fresh as validation
from fresh import HERE, arena, c, exclusions, prior, read, require, sha
from factory.arena import SplitRegistry, generate_split, load_verified_matrix
from factory.runner import path_lock

FREEZE = validation.FREEZE
REVIEW = validation.REVIEW
VALIDATION = HERE/"validation.json"
SPLIT = HERE/"final_qualification_split.json"
RESULT = HERE/"final_qualification.json"
RUNS = validation.RUNS
HISTORY = RUNS/"qualification_exclusions.json"
SEEDS = RUNS/"final_qualification.seeds"
LEDGER = RUNS/"qualification_spent_splits.json"
LABEL = "cr015_final_qualification"
COUNTS = {hp:30 for hp in range(25,101,5)}
SIZE = sum(COUNTS.values())
EXCLUDED = 3077
EXCLUSION_SHA256 = "8d7c24684c08102d2b7fdff9d6fa81af23e6bbe332cb640b9e821cd9f05d628e"
pin, publish_once = prior.pin, prior.publish_once
checked_runner = validation.checked_runner
check_review = validation.check_review


def check_validation():
    frozen = read(FREEZE)
    report = read(VALIDATION)
    check_review(read(REVIEW), frozen)
    old_used = validation.historical(False)
    old_seeds = validation.allocate(old_used, allow_new=False)
    require(report["verdict"] == "PASS" and not report["failed_gates"]
            and report["split"] == "validation" and report["layouts"] == len(old_seeds)
            and sum(report["games"].values()) == 30720
            and report["candidate_sha256" if "candidate_sha256" in report else "sha256"]
                == frozen["candidate_sha256"]
            and report["freeze_sha256"] == sha(FREEZE)
            and report["review_sha256"] == sha(REVIEW)
            and report["split_sha256"] == sha(validation.SEEDS),
            "fresh validation did not pass on the frozen inputs")
    return old_used, old_seeds


def historical(allow_new):
    old_used, old_seeds = check_validation()
    expected = old_used | set(map(prior.history.splits.effective_seed_48, old_seeds))
    require(len(expected) == EXCLUDED
            and prior.history.splits._sha256_seed_list(expected) == EXCLUSION_SHA256,
            "qualification exclusion baseline changed")
    if not HISTORY.exists():
        require(allow_new and not any(p.exists() for p in (SEEDS,LEDGER,SPLIT,RESULT)),
                "missing pre-allocation qualification history")
        used = exclusions()
        require(used == expected, "historical layouts changed before qualification")
    else:
        used = set(read(HISTORY))
    require(used == expected, "qualification exclusion history changed")
    if not SEEDS.exists() and allow_new:
        pin(HISTORY, sorted(used))
    return used


def allocate(used, *, allow_new):
    params = dict(excluded=used, counts=COUNTS, stratum=arena.hp_for_seed)
    registry = SplitRegistry(LEDGER, bits=48)
    if not SEEDS.exists():
        require(allow_new and not registry.entries and not SPLIT.exists() and not RESULT.exists(),
                "missing qualification split")
        seeds = generate_split(SIZE, secrets.randbits(128), registry=registry, **params)
        publish_once(SEEDS, "".join(f"{v}\n" for v in seeds))
    seeds = arena.read_seeds(SEEDS)
    entry = SplitRegistry(bits=48).verify({"final_qualification": seeds}, **params)["final_qualification"]
    if not registry.entries:
        require(allow_new and not SPLIT.exists() and not RESULT.exists(),
                "missing private qualification ledger")
        registry.register("final_qualification", seeds, **params)
    require(registry.entries == {"final_qualification": entry}, "qualification allocation changed")
    require(SPLIT.exists() or (allow_new and not RESULT.exists()), "missing public qualification ledger")
    pin(SPLIT, dict(name="final_qualification", layouts=SIZE, per_starting_hp=30, status="spent",
        excluded_before_allocation=len(used), ordered_sha256=sha(SEEDS),
        raw_sha256=entry["raw_sha256"], effective48_sha256=entry["canonical_sha256"],
        freeze_sha256=sha(FREEZE), review_sha256=sha(REVIEW), validation_sha256=sha(VALIDATION),
        driver_sha256=sha(Path(__file__))))
    return seeds


def matrix(binary, manifest, seeds, suite, bot, workers, allow_new):
    profiles = arena.PROFILES
    path = arena.RUNS_DIR / f"{LABEL}__{suite}__{'_'.join(profiles)}__{bot}.csv"
    if not path.exists():
        require(allow_new and not RESULT.exists(), "qualification matrix missing")
        arena.run_or_load_matrix(binary=binary, manifest_sha=manifest, candidate=bot,
            suite=suite, profiles=profiles, split_name=LABEL, seed_path=SEEDS,
            seeds=seeds, workers=workers)
    identity = [manifest, bot, suite, profiles, LABEL, sha(SEEDS), arena.METRIC_SCHEMA]
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    rows = load_verified_matrix(path, arena.make_spec(seeds, suite, profiles), key)
    print(suite, bot, len(rows), "games verified", flush=True)
    return rows, sha(path)


def run(action,workers):
    os.chdir(HERE)
    binary,manifest = checked_runner()
    if action == "check":
        check_validation()
        print("Verified frozen runner and passed fresh validation",manifest)
        return True
    allow_new = action == "run"
    used = historical(allow_new)
    seeds = allocate(used,allow_new=allow_new)
    print("Registered final qualification layouts",len(seeds),flush=True)
    inputs, counts, digests = [], {}, {}
    for suite in ("panel", "h2h"):
        for bot in ("CR005", "external"):
            rows, digest = matrix(binary, manifest, seeds, suite, bot, workers, allow_new)
            inputs.append(rows)
            counts[suite+"_"+bot] = len(rows)
            digests[suite+"_"+bot] = digest
        inputs.append(arena.make_spec(seeds, suite, arena.PROFILES))
    require(sum(counts.values()) == 92160, "incomplete qualification matrix")
    report = arena.compute_enriched_report(*inputs, **read(FREEZE)["bootstrap"])
    ev = arena.evaluate_gates(report, arena.release_gates())
    result = arena.summarize_evaluation("CR015", report, ev)
    direct = Counter(r["score"] for r in inputs[4] if r["profile"] == "gold"
                     and r["opponent"] == "ctrl_cr005")
    require(checked_runner() == (binary, manifest) and
            allocate(used, allow_new=False) == seeds, "qualification inputs changed")
    result.update(split="final_qualification", layouts=SIZE, games=counts,
        sha256=read(FREEZE)["candidate_sha256"], freeze_sha256=sha(FREEZE), split_sha256=sha(SEEDS),
        review_sha256=sha(REVIEW), validation_sha256=sha(VALIDATION),
        runner_manifest_sha256=manifest, matrices=digests,
        direct_gold=dict(wins=direct["1"], draws=direct["0.5"], losses=direct["0"]))
    require(allow_new or RESULT.exists(), "missing saved qualification result")
    pin(RESULT, result)
    print(result["verdict"], result["failed_gates"], flush=True)
    return result["verdict"] == "PASS"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "run", "verify"])
    parser.add_argument("--workers", type=int, default=11)
    args = parser.parse_args()
    require(1 <= args.workers <= SIZE, "invalid workers")
    RUNS.mkdir(parents=True, exist_ok=True)
    with path_lock(RESULT):
        raise SystemExit(0 if run(args.action, args.workers) else 1)
