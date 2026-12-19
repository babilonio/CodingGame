"""Game-independent, bounded subprocess runs and machine-readable evidence."""
import sys
import hashlib
import json
from pathlib import Path
import subprocess
from time import perf_counter_ns
from datetime import datetime, timezone


def digest(data):
    return hashlib.sha256(data).hexdigest()


def execute(command, data, timeout=10):
    start = perf_counter_ns()
    try:
        process = subprocess.run(command, input=data, capture_output=True,
                                 text=True, timeout=timeout, check=True)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{command[0]} exceeded {timeout}s") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"{command[0]} exited {exc.returncode}: {exc.stderr[-500:]}") from exc
    elapsed = (perf_counter_ns() - start) / 1e6
    return process.stdout.splitlines(), elapsed


def compare(reference, candidate):
    if len(reference) != len(candidate):
        raise ValueError(f"Expected {len(reference)} responses, received {len(candidate)}")
    return [{"index": i, "reference": a, "candidate": b}
            for i, (a, b) in enumerate(zip(reference, candidate)) if a != b]


def save_report(directory, name, report):
    directory = Path(directory)
    directory.mkdir(exist_ok=True, parents=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    path = directory / f"{name}-{stamp}.json"
    with path.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    return path


def command(path):
    path = Path(path).resolve()
    return [sys.executable, str(path)] if path.suffix == ".py" else [str(path)]
