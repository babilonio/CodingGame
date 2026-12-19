"""Compare and time two programs on identical batches."""
import sys
from statistics import median

from .runner import compare, digest, execute, save_report, command


def measure(product, candidate, count, seed, repeats, directory=None):
    batches = [(geometry + "".join(turns), len(turns))
               for geometry, turns in product.batches(count, seed)]
    report = {"kind": "synthetic", "product": product.ID, "seed": seed, "count": count,
              "input_sha256": digest("".join(data for data, _ in batches).encode()), "python": sys.version.split()[0]}
    report["status"] = "incomplete"
    try:
        count_changes = _measure(product, candidate, count, repeats, batches, report)
        report["status"] = "complete"
        return count_changes
    except (OSError, RuntimeError, ValueError) as exc:
        report.update(status="failed", failure=type(exc).__name__)
        raise
    finally:
        print("Report", save_report(directory or product.RUNS, "local", report))


def _measure(product, candidate, count, repeats, batches, report):
    players = {"reference": product.REFERENCE, "candidate": candidate}
    outputs = {}
    for label, path in players.items():
        report[label] = {"file": path.name, "sha256": digest(path.read_bytes()), "batch_ms": []}
    for iteration in range(repeats):
        for label in list(players)[::(-1 if iteration % 2 else 1)]:
            report["last_attempt"] = {"program": label, "iteration": iteration}
            actions = []
            ms = 0
            for data, length in batches:
                output, elapsed = execute(command(players[label]), data)
                actions.extend(product.responses(output, length))
                ms += elapsed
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
