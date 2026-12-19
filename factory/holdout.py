"""Reviewer-owned, single-turn fixtures pinned to a candidate executable."""
import json
from pathlib import Path

from factory.runner import digest


def load_cases(path, candidate_hash, record, parse_case):
    raw = Path(path).read_bytes()
    record["sha256"] = digest(raw)
    try:
        plan = json.loads(raw)
        if plan["candidate_sha256"] != candidate_hash:
            raise OSError("Holdout was frozen for a different candidate")
        cases = plan["cases"]
        if not isinstance(cases, list) or not cases:
            raise ValueError("Empty holdout")
        parsed = [parse_case(case) for case in cases]
        if len({tuple(data.split()) for data, _ in parsed}) != len(parsed):
            raise ValueError("Duplicate input")
        record["count"] = len(parsed)
        return parsed
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise OSError("Invalid holdout manifest or fixture") from exc
