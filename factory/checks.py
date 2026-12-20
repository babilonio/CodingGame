"""Reusable port, strategy and private fixture checks."""
from pathlib import Path
import sys

from .interactive import interact
from .runner import command, digest, save_report
from .holdout import load_cases


def _session(product, program, geometry, turns, record):
    requests = [geometry + turns[0], *turns[1:]]
    record["input_sha256"] = digest("".join(requests).encode())
    replies = interact(command(program), requests, lines=product.LINES, first_timeout=product.FIRST_MS / 1000,
                       turn_timeout=product.TURN_MS / 1000)
    record["first_ms"] = round(replies[0].elapsed_ms, 3)
    if len(replies) > 1:
        record["max_later_ms"] = round(max(r.elapsed_ms for r in replies[1:]), 3)
    actions = []
    for index, (reply, turn) in enumerate(zip(replies, turns, strict=True)):
        try:
            actions.append(product.check_action(reply.lines, turn, geometry))
        except ValueError as exc:
            raise ValueError(f"turn {index}: {exc}") from exc
    record["output_sha256"] = digest("".join(line + "\n" for r in replies for line in r.lines).encode())
    return actions


def _single(product, path, data, record):
    geometry, turn = product.split_input(data)
    decision, = _session(product, path, geometry, [turn], record)
    return decision


def _check_program(product, path, mode, batches, report):
    cases = product.strategy_cases() if mode == "strategy" else product.examples()
    for label, data, expected in cases:
        entry = report["cases"][label] = {}
        decision = _single(product, path, data, entry)
        entry["decision"] = decision
        if expected is not None and decision != expected:
            raise ValueError(f"{label}: expected {expected}, received {decision}")
    geometry, inputs, expected = product.sequence()
    report["sequence"] = {}
    actual = _session(product, path, geometry, inputs, report["sequence"])
    report["sequence"]["decisions"] = actual
    if actual != expected:
        raise ValueError(f"sequence: expected {expected}, received {actual}")
    results = []
    report["batches"] = []
    for geometry, turns in batches:
        record = {}
        report["batches"].append(record)
        results.extend(_session(product, path, geometry, turns, record))
    report["synthetic"] = {
        "first_ms": max(b["first_ms"] for b in report["batches"]),
        "max_later_ms": max(b.get("max_later_ms", 0) for b in report["batches"]),
    }
    return results


def _check_holdout(product, path, cases, report):
    report["passed"] = 0
    for index, (data, expected) in enumerate(cases):
        try:
            actual = _single(product, path, data, {})
        except (RuntimeError, ValueError):
            raise ValueError(f"Holdout case {index}: invalid response") from None
        if actual != expected:
            raise ValueError(f"Holdout case {index}: unexpected decision")
        report["passed"] += 1


def check(
    product,
    candidate,
    mode,
    count,
    seed,
    directory=None,
    *,
    holdout=None,
    holdout_candidate_sha=None,
    mutation=None,
):
    """Port checks compare both programs. Strategy checks repeat the same candidate."""
    if mode not in ("port", "strategy") or not 1 <= count <= 100000:
        raise ValueError("Invalid mode or turn count")
    report = {"kind": "interactive", "product": product.ID, "mode": mode, "count": count, "seed": seed,
              "python": sys.version.split()[0], "first_ms_limit": product.FIRST_MS,
              "turn_ms_limit": product.TURN_MS, "verdict": "INCONCLUSIVE"}
    if mutation:
        report["mutation"] = mutation
    try:
        batches = list(product.batches(count, seed))
        if sum(len(turns) for _, turns in batches) != count:
            raise ValueError("Wrong number of probes")
        candidate = Path(candidate)
        other = "reference" if mode == "port" else "repeat"
        programs = {"candidate": candidate, other: product.REFERENCE if mode == "port" else candidate}
        for label, path in programs.items():
            report[label] = dict(file=path.name, sha256=digest(path.read_bytes()), cases={})
        if mode == "strategy" and report["candidate"]["sha256"] != report[other]["sha256"]:
            raise OSError("Candidate changed between runs")
        if holdout is not None:
            report["holdout"] = {}
            expected_holdout_sha = holdout_candidate_sha or report["candidate"]["sha256"]
            cases = load_cases(holdout, expected_holdout_sha, report["holdout"], product.parse_case)
            if holdout_candidate_sha is not None:
                report["holdout"]["pinned_sha256"] = expected_holdout_sha
        results = []
        for label, path in programs.items():
            report["stage"] = label
            try:
                results.append(_check_program(product, path, mode, batches, report[label]))
            finally:
                if digest(path.read_bytes()) != report[label]["sha256"]:
                    raise OSError(f"{label} changed during validation")
        report["stage"] = "comparison"
        if mode == "strategy":
            for name, case in report["candidate"]["cases"].items():
                if case["decision"] != report[other]["cases"][name]["decision"]:
                    raise ValueError(f"{name}: candidate changed its decision on repeat")
        first, second = results
        if first != second:
            index = next(i for i, (a, b) in enumerate(zip(first, second)) if a != b)
            raise ValueError(f"turn {index}: candidate {first[index]} differs from {other} {second[index]}")
        try:
            if holdout is not None:
                report["stage"] = "holdout"
                _check_holdout(product, candidate, cases, report["holdout"])
        finally:
            if digest(candidate.read_bytes()) != report["candidate"]["sha256"]:
                raise OSError("Candidate changed during validation")
        report["stage"] = "complete"
        report["verdict"] = "PASS"
    except (ValueError, RuntimeError) as exc:
        report.update(verdict="FAIL", reason=str(exc))
        raise
    except OSError as exc:
        report["reason"] = str(exc)
        raise
    finally:
        print("Report", save_report(directory or product.RUNS, "interactive", report))
    print(f"PASS {mode}: {len(report['candidate']['cases'])} cases and {count} interactive turns")
    if holdout is not None:
        print(f"PASS holdout: {len(cases)} cases")
    return report
