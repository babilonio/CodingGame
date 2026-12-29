"""Run the existing 46 checks only on the original development layouts."""
from collections import Counter
import json
import os

from evaluate import HERE, c, run as paired_games

BUILD = c.BUILD.parent / HERE.name
from factory.arena import STRICT, compute_cpp_manifest, ensure_verified_binary

arena = c.arena


def run(workers=11):
    os.chdir(HERE)
    check = json.loads((HERE / "verification.json").read_text())
    source = HERE / "candidate.cpp"
    if c.digest(source) != check["sha256"] or check["checks"] != "PASS":
        raise ValueError("unverified development build")
    expected = {}
    for group in ("focus","transfer"):
        for _, row in paired_games(group, workers):
            expected[row["layout_id"], row["seat"], row["opponent"]] = row
    seeds = arena.verify_split_integrity("dev", arena.DEV_SEEDS)
    sources = (arena.RUNNER_SRC, arena.CONTROLS_SRC)
    flags = (*STRICT, f'-DCR011_CANDIDATE_HEADER="{HERE}/adapter.hpp"')
    opts = dict(flags=flags, seed_file=arena.DEV_SEEDS)
    manifest = compute_cpp_manifest(sources, **opts)["sha256"]
    binary = ensure_verified_binary(sources, BUILD / manifest[:16], **opts)
    inputs, counts, gold = [], {}, []
    for suite in ("panel", "h2h"):
        for bot in ("CR005", "external"):
            rows = arena.run_or_load_matrix(binary=binary, manifest_sha=manifest,
                candidate=bot, suite=suite, profiles=arena.PROFILES, split_name="cr015_dev",
                seed_path=arena.DEV_SEEDS, seeds=seeds, workers=workers)
            inputs.append(rows)
            counts[suite+"_"+bot] = len(rows)
            print(suite, bot, len(rows), flush=True)
            if bot == "external":
                gold.extend(r for r in rows if r["profile"] == "gold")
        inputs.append(arena.make_spec(seeds, suite, arena.PROFILES))
    def key(r):
        return r["layout_id"], r["seat"], r["opponent"]
    if len(expected) != len(gold) or any(
            any(expected[key(r)][k] != v for k,v in r.items()) for r in gold):
        raise ValueError("Gold match differed between runners")
    report = arena.compute_enriched_report(*inputs)
    verdict = arena.evaluate_gates(report, arena.release_gates())
    result = arena.summarize_evaluation("CR015", report, verdict)
    direct = Counter(r["score"] for r in gold if r["opponent"] == "ctrl_cr005")
    result.update(split="dev", layouts=len(seeds), games=counts, release_qualified=False,
                  sha256=check["sha256"], runner_manifest_sha256=manifest,
                  split_sha256=c.digest(arena.DEV_SEEDS), matched_gold_rows=len(expected),
                  direct_gold=dict(wins=direct["1"], draws=direct["0.5"], losses=direct["0"]))
    if compute_cpp_manifest(sources, **opts)["sha256"] != manifest:
        raise ValueError("runner changed during evaluation")
    (HERE / "dev.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print(result["verdict"], result["failed_gates"])
    return result["verdict"] == "PASS"


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
