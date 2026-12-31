"""One-shot independent-review-gated qualification-03 runner for LOCM-003."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from math import isfinite
from pathlib import Path

from factory import arena
from . import panel, splits

EXP = splits.EXP
WORK = splits.WORK
SEALED = splits.SEALED
RUNS = splits.RUNS
PLAN = RUNS / "LOCM-003.plan.json"
GATES = EXP / "gates.json"
DEV_REPORT = WORK / f"{splits.DEV}.json"


def _expected_review():
    return {
        "reviewer": "kimi-3.1-pro-review",
        "verdict": "approved",
        "split": SEALED,
        "candidate_sha256": panel.CAND,
        "gates_sha256": splits.sha(GATES),
        "development_sha256": splits.sha(DEV_REPORT),
        "plan_sha256": splits.sha(PLAN),
    }


def _evaluate(seeds, inputs):
    spec = panel.design(seeds)
    baseline, candidate = [panel.load(SEALED, role, spec, inputs) for role in ("baseline", "candidate")]
    result = arena.paired_comparison(baseline, candidate, spec)
    result["leave_family_out"] = arena.leave_family_out(baseline, candidate, spec)
    times = splits.read(WORK / f"{SEALED}.times.json")
    for ts, row in zip(times, candidate, strict=True):
        splits.require(
            len(ts) == (row["turns"] + 1 - row["seat"]) // 2
            and len(ts) > 30
            and all(isfinite(t) and t > 0 for t in ts),
            "missing timings",
        )
    later = sorted(t for ts in times for i, t in enumerate(ts) if i not in (0, 30))
    timing = dict(
        games=len(times),
        turn0_max=max(ts[0] for ts in times),
        battle0_max=max(ts[30] for ts in times),
        later=len(later),
        p99=later[(99 * len(later) - 1) // 100],
        maximum=later[-1],
    )
    splits.require(
        max(timing["turn0_max"], timing["battle0_max"]) < 1000
        and timing["p99"] < 45
        and timing["maximum"] < 75,
        "latency",
    )
    splits.require(
        result["overall"]["candidate_score"] > 0.5
        and result["overall"]["lower"] > 0
        and all(
            group["lower"] > 0
            for axis in ("seat", "family", "stratum", "leave_family_out")
            for group in result[axis].values()
        ),
        "insufficient gain",
    )
    result.update(sealed=True, split=SEALED, verdict="PASS", latency_ms=timing, inputs=inputs)
    return json.loads(json.dumps(result, default=float))


def run(review_path: Path):
    data, ledger = splits.verify()
    splits.require(set(ledger.entries) == {splits.CAL, splits.DEV}, "unexpected ledger state")
    splits.require(SEALED not in ledger.entries, f"{SEALED} already spent")
    splits.require(not list(WORK.glob(f"{SEALED}*")), f"{SEALED} output exists")
    inputs = panel.bindings()
    splits.require(inputs == splits.read(WORK / "freeze.json"), "freeze.json drift")
    review = splits.read(review_path)
    splits.require(review == _expected_review(), "independent qualification review mismatch")

    seeds = data[SEALED]
    spec = panel.design(seeds)
    ledger.register(SEALED, seeds)
    with ProcessPoolExecutor(6) as pool:
        for role in ("baseline", "candidate"):
            jobs = ((role, key, seeds[int(key[0][1:])]) for key in spec.keys())
            rows, times = zip(*pool.map(panel.match, jobs, chunksize=8))
            arena.save_matrix_with_sidecar(
                WORK / f"{SEALED}.{role}.csv", rows, spec, inputs[role]["manifest"]
            )
            if role == "candidate":
                splits.save(WORK / f"{SEALED}.times.json", times)
            print(SEALED, role, len(rows), flush=True)
    splits.require(panel.bindings() == inputs, "inputs changed during qualification")
    result = _evaluate(seeds, inputs)
    splits.save(WORK / f"{SEALED}.json", result)
    print(json.dumps({"verdict": result["verdict"], "overall": result["overall"], "latency_ms": result["latency_ms"]}, indent=2))
    return result


def verify_post():
    if not __debug__:
        raise RuntimeError("Run without -O")
    data = splits.read(splits.SPLITS)
    expected_reg = arena.SplitRegistry(bits=48).verify(data, excluded=splits.excluded())
    splits.require(splits.read(WORK / "reserved.json") == expected_reg, "reservation mismatch")
    ledger = arena.SplitRegistry(splits.LEDGER, bits=48)
    splits.require(set(ledger.entries) == {splits.CAL, splits.DEV, SEALED}, "ledger missing qualification-03")
    for name in (splits.CAL, splits.DEV, SEALED):
        splits.require(ledger.entries[name] == expected_reg[name], f"ledger drift {name}")
    inputs = panel.bindings()
    splits.require(inputs == splits.read(WORK / "freeze.json"), "freeze.json drift")
    recomputed = _evaluate(data[SEALED], inputs)
    stored = splits.read(WORK / f"{SEALED}.json")
    splits.require(recomputed == stored, "qualification-03 recomputation mismatch")
    return {"verdict": "PASS", "split": SEALED, "overall": recomputed["overall"], "latency_ms": recomputed["latency_ms"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run")
    p_run.add_argument("--review", type=Path, required=True)
    sub.add_parser("verify")
    args = parser.parse_args()
    if args.cmd == "run":
        run(args.review)
    else:
        print(json.dumps(verify_post(), indent=2))


if __name__ == "__main__":
    main()
