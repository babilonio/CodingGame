"""Game-independent, bounded subprocess runs and machine-readable evidence."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from time import perf_counter_ns
from datetime import datetime, timezone

_PATH_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS = {}


def _lock_path(path):
    key = str(Path(path).resolve())
    uid = os.getuid() if hasattr(os, "getuid") else 0
    for base in (Path("/tmp"), Path(tempfile.gettempdir())):
        if base.is_dir() and os.access(base, os.W_OK | os.X_OK):
            lock_dir = base / f"codinggame-factory-locks-{uid}"
            lock_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            return lock_dir / f"{digest(key.encode('utf-8'))}.lock"
    raise OSError("No writable directory available for factory path locks")


@contextmanager
def path_lock(path):
    """Serialize read-compare-replace on a destination across threads and processes."""
    key = str(Path(path).resolve())
    with _PATH_LOCKS_GUARD:
        tlock = _PATH_LOCKS.setdefault(key, threading.Lock())
    lock_path = _lock_path(path)
    with tlock, lock_path.open("a+b") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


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


def save_report_with_digest(directory, name, report):
    directory = Path(directory)
    directory.mkdir(exist_ok=True, parents=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    path = directory / f"{name}-{stamp}.json"
    raw = (json.dumps(report, indent=2) + "\n").encode("utf-8")
    with path.open("xb") as stream:
        stream.write(raw)
    return path, digest(raw)


def save_report(directory, name, report):
    path, _ = save_report_with_digest(directory, name, report)
    return path


def command(path):
    path = Path(path).resolve()
    return [sys.executable, str(path)] if path.suffix == ".py" else [str(path)]
