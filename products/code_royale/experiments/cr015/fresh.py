"""One reviewed, full-depth CR-015 validation. No qualification or live operations."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import secrets

from freeze import HERE, arena, c, exclusions, prior, read, require, sha
from factory.arena import (STRICT, SplitRegistry, compute_cpp_manifest,
                           ensure_verified_binary, generate_split, load_verified_matrix)
from factory.runner import path_lock

FREEZE = HERE/"freeze.json"
FROZEN = "657820af29122c6926f56fa8ade1001f1389bddd22cf0cb2a463cceee4b5f185"
REVIEW = HERE/"review.json"
SPLIT = HERE/"validation_split.json"
RESULT = HERE/"validation.json"
RUNS = c.RUNS.parent/HERE.name
HISTORY = RUNS/"exclusions.json"
SEEDS = RUNS/"validation.seeds"
LEDGER = RUNS/"spent_splits.json"
LABEL = "cr015_validation"
COUNTS = {hp:10 for hp in range(25,101,5)}
SIZE = sum(COUNTS.values())
pin, publish_once = prior.pin, prior.publish_once


def checked_runner():
    require(sha(FREEZE)==FROZEN, "wrong development freeze")
    f = read(FREEZE)
    for name,expected in f["files"].items():
        require(sha(arena.ROOT/name)==expected, f"changed frozen input {name}")
    gates = {g.name:[g.op,str(g.threshold)] for g in arena.release_gates()}
    require(len(gates)==46 and gates==f["gates"] and list(arena.PROFILES)==f["profiles"]
            and arena.PANEL_OPPONENTS==f["panel"] and arena.H2H_OPPONENTS==f["head_to_head"],
            "evaluation settings changed")
    sources = (arena.RUNNER_SRC,arena.CONTROLS_SRC)
    opts = dict(flags=(*STRICT,f'-DCR011_CANDIDATE_HEADER="{HERE}/adapter.hpp"'),
                seed_file=arena.DEV_SEEDS)
    manifest = compute_cpp_manifest(sources,**opts)["sha256"]
    require(manifest==f["runner_manifest_sha256"], "runner manifest changed")
    binary = ensure_verified_binary(sources,c.BUILD.parent/HERE.name/manifest[:16],**opts)
    require(sha(binary)==f["binary_sha256"], "runner binary changed")
    return binary,manifest


def check_review(review, frozen):
    require(review["freeze_sha256"]==FROZEN and review["verdict"]=="PASS" and
            all(review[k]==frozen[k] for k in ("candidate_sha256","development_sha256",
                                               "runner_manifest_sha256")), "review binding mismatch")
    require({r["model"]:r["verdict"] for r in review["reviews"]}==
            {"opencode-go/kimi-k3.1-pro":"PASS","gemini-4-neon":"PASS"}
            and len(review["reviews"])==2,"reviews not cleared")


def historical(allow_new):
    # The historical scanner includes every *.seeds file. Snapshot its result
    # before allocation so later scans pick up this cohort without self-overlap.
    if not HISTORY.exists():
        require(allow_new and not any(p.exists() for p in (SEEDS,LEDGER,SPLIT,RESULT)),
                "missing pre-allocation history")
        used = exclusions()
    else:
        used = set(read(HISTORY))
    f = read(FREEZE)
    require(len(used)==f["excluded"] and
            prior.history.splits._sha256_seed_list(used)==f["exclusion_sha256"],
            "exclusion history changed")
    if not SEEDS.exists() and allow_new:
        require(used==exclusions(), "historical layouts changed before allocation")
        pin(HISTORY,sorted(used))
    return used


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
        freeze_sha256=sha(FREEZE), review_sha256=sha(REVIEW),
        driver_sha256=sha(Path(__file__))))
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


def run(action,workers):
    os.chdir(HERE)
    binary,manifest = checked_runner()
    if action=="check":
        print("Verified frozen development runner",manifest)
        return True
    f = read(FREEZE)
    check_review(read(REVIEW),f)
    allow_new = action=="run"
    used = historical(allow_new)
    seeds = allocate(used,allow_new=allow_new)
    print("Registered validation layouts",len(seeds),flush=True)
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
    result = arena.summarize_evaluation("CR015", report, ev)
    direct = Counter(r["score"] for r in inputs[4] if r["profile"] == "gold"
                     and r["opponent"] == "ctrl_cr005")
    require(checked_runner() == (binary, manifest) and
            allocate(used, allow_new=False) == seeds, "inputs changed")
    result.update(split="validation", release_qualified=False, layouts=SIZE, games=counts,
        sha256=f["candidate_sha256"], freeze_sha256=sha(FREEZE), split_sha256=sha(SEEDS),
        review_sha256=sha(REVIEW), runner_manifest_sha256=manifest, matrices=digests,
        direct_gold=dict(wins=direct["1"], draws=direct["0.5"], losses=direct["0"]))
    require(allow_new or RESULT.exists(), "missing saved result")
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
