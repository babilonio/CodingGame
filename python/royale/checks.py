"""Offline, interactive validation of Code Royale candidates."""
from pathlib import Path
import sys

from python.factory.interactive import interact
from python.factory.runner import digest, save_report
from .contracts import strategy_cases, training_sequence, validate_turn
from .holdout import load_cases
from .local import REFERENCE, ROOT, command, responses
from .scenarios import MAP, examples, probes

FIRST_MS = 1000
TURN_MS = 50


def _check_action(reply, turn, site_count):
    action, train = responses(reply.lines, 1)[0]
    rows = turn.splitlines()
    gold = int(rows[0].split()[0])
    sites = (tuple(map(int, row.split())) for row in rows[1:1 + site_count])
    validate_turn(sites, gold, action, train)
    return action, train


def _session(program, geometry, turns, record):
    requests = [geometry + turns[0], *turns[1:]]
    record["input_sha256"] = digest("".join(requests).encode())
    replies = interact(command(program), requests, lines=2, first_timeout=FIRST_MS / 1000,
                       turn_timeout=TURN_MS / 1000)
    record["first_ms"] = round(replies[0].elapsed_ms, 3)
    if len(replies) > 1:
        record["max_later_ms"] = round(max(r.elapsed_ms for r in replies[1:]), 3)
    actions = []
    size = int(geometry.splitlines()[0])
    for index, (reply, turn) in enumerate(zip(replies, turns, strict=True)):
        try:
            actions.append(_check_action(reply, turn, size))
        except ValueError as exc:
            raise ValueError(f"turn {index}: {exc}") from exc
    record["output_sha256"] = digest("".join(f"{a}\n{t}\n" for a, t in actions).encode())
    return actions


def _single(path, data, record):
    rows = data.splitlines(keepends=True)
    end = 1 + int(rows[0])
    decision, = _session(path, "".join(rows[:end]), ["".join(rows[end:])], record)
    return decision


def _check_program(path, mode, turns, report):
    cases = strategy_cases() if mode == "strategy" else examples()
    for label, data, expected in cases:
        entry = report["cases"][label] = {}
        decision = _single(path, data, entry)
        entry["decision"] = decision
        if expected is not None and decision != expected:
            raise ValueError(f"{label}: expected {expected}, received {decision}")
    geometry, inputs, expected = training_sequence()
    report["training_sequence"] = {}
    actual = _session(path, geometry, inputs, report["training_sequence"])
    report["training_sequence"]["decisions"] = actual
    if actual != expected:
        raise ValueError(f"training sequence: expected {expected}, received {actual}")
    report["synthetic"] = {}
    return _session(path, MAP, turns, report["synthetic"])


def _check_holdout(path, cases, report):
    report["passed"] = 0
    for index, (data, expected) in enumerate(cases):
        try:
            actual = _single(path, data, {})
        except (RuntimeError, ValueError):
            raise ValueError(f"Holdout case {index}: invalid response") from None
        if actual != expected:
            raise ValueError(f"Holdout case {index}: unexpected decision")
        report["passed"] += 1


def check(candidate, mode, count, seed, directory=None, *, holdout=None):
    """Port checks compare both programs. Strategy checks repeat the same candidate."""
    if mode not in ("port", "strategy") or not 1 <= count <= 100000:
        raise ValueError("Invalid mode or turn count")
    report = {"kind": "interactive", "mode": mode, "count": count, "seed": seed,
              "python": sys.version.split()[0], "first_ms_limit": FIRST_MS,
              "turn_ms_limit": TURN_MS, "verdict": "INCONCLUSIVE"}
    try:
        turns = list(probes(count, seed))
        candidate = Path(candidate)
        other = "reference" if mode == "port" else "repeat"
        programs = {"candidate": candidate, other: REFERENCE if mode == "port" else candidate}
        for label, path in programs.items():
            report[label] = dict(file=path.name, sha256=digest(path.read_bytes()), cases={})
        if mode == "strategy" and report["candidate"]["sha256"] != report[other]["sha256"]:
            raise OSError("Candidate changed between runs")
        if holdout is not None:
            report["holdout"] = {}
            cases = load_cases(holdout, report["candidate"]["sha256"], report["holdout"])
        results = []
        for label, path in programs.items():
            report["stage"] = label
            try:
                results.append(_check_program(path, mode, turns, report[label]))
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
                _check_holdout(candidate, cases, report["holdout"])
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
        print("Report", save_report(directory or ROOT / "runs", "interactive", report))
    print(f"PASS {mode}: {len(report['candidate']['cases'])} cases and {count} interactive turns")
    if holdout is not None:
        print(f"PASS holdout: {len(cases)} cases")
    return report
