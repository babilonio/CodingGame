"""Code Royale adapter for paired, offline checks."""
import re
from pathlib import Path
import sys
from statistics import median

from python.factory.runner import compare, digest, execute, save_report
from .scenarios import MAP, probes

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "python/code_royale.py"
CANDIDATE = ROOT / "build/bot"


def command(path):
    path = Path(path).resolve()
    return [sys.executable, str(path)] if path.suffix == ".py" else [str(path)]


def responses(output, count):
    if len(output) != count * 2:
        raise ValueError(f"Expected {count * 2} output lines, received {len(output)}")
    result = []
    for i, (action, train) in enumerate(zip(output[::2], output[1::2])):
        if not re.fullmatch(r"WAIT|MOVE -?[0-9]+ -?[0-9]+|BUILD [0-9]+ (?:MINE|TOWER|BARRACKS-(?:KNIGHT|GIANT|ARCHER))", action):
            raise ValueError(f"Invalid queen action at index {i}: {action!r}")
        if not re.fullmatch(r"TRAIN(?: [0-9]+)*", train):
            raise ValueError(f"Invalid training command at index {i}: {train!r}")
        result.append((action, train))
    return result


def measure(candidate, count, seed, repeats):
    data = MAP + "".join(probes(count, seed))
    report = {"kind": "synthetic", "seed": seed, "count": count,
              "input_sha256": digest(data.encode()), "python": sys.version.split()[0]}
    report["status"] = "incomplete"
    try:
        count_changes = _measure(candidate, count, repeats, data, report)
        report["status"] = "complete"
        return count_changes
    except (OSError, RuntimeError, ValueError) as exc:
        report.update(status="failed", failure=type(exc).__name__)
        raise
    finally:
        print("Report", save_report(ROOT / "runs", "local", report))


def _measure(candidate, count, repeats, data, report):
    players = {"reference": REFERENCE, "candidate": candidate}
    outputs = {}
    for label, path in players.items():
        report[label] = {"file": path.name, "sha256": digest(path.read_bytes()), "batch_ms": []}
    for iteration in range(repeats):
        for label in list(players)[::(-1 if iteration % 2 else 1)]:
            report["last_attempt"] = {"program": label, "iteration": iteration}
            output, ms = execute(command(players[label]), data)
            actions = responses(output, count)
            if label in outputs and actions != outputs[label]:
                raise ValueError(f"{label} changed its decisions between identical runs")
            outputs[label] = actions
            report[label]["batch_ms"].append(round(ms, 3))
    for label in players:
        if digest(players[label].read_bytes()) != report[label]["sha256"]:
            raise OSError(f"{label} changed during measurement")
        middle = median(report[label]["batch_ms"])
        print(f"{label:10} median {middle:.3f} ms per batch including startup")
    changes = compare(outputs["reference"], outputs["candidate"])
    report["changes"] = changes
    print(f"{len(changes)} differences across {count} synthetic turns")
    if changes:
        print("First difference", changes[0])
    return len(changes)
