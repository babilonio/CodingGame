"""Reviewer-owned, single-turn fixtures pinned to a candidate executable."""
import json
from pathlib import Path

from python.factory.runner import digest
from .contracts import validate_turn
from .local import responses


def _case(case):
    data = case["input"]
    rows = [tuple(map(int, row.split())) for row in data.splitlines()]
    size, = rows[0]
    geometry = rows[1:size + 1]
    gold, touched = rows[size + 1]
    sites = rows[size + 2:2 * size + 2]
    count, = rows[2 * size + 2]
    units = rows[2 * size + 3:]
    site_ids = {row[0] for row in geometry}
    if (size < 1 or len(site_ids) != size or any(len(row) != 4 for row in geometry)
            or gold < 0 or (touched != -1 and touched not in site_ids)
            or any(len(row) != 7 for row in sites) or {row[0] for row in sites} != site_ids
            or len(units) != count or any(len(row) != 5 for row in units)
            or sorted(row[2] for row in units if row[3] == -1) != [0, 1]):
        raise ValueError("Invalid turn")
    if not isinstance(case["expected"], list):
        raise ValueError("Expected a pair of commands")
    expected, = responses(case["expected"], 1)
    validate_turn(sites, gold, *expected)
    return data.rstrip("\r\n") + "\n", expected


def load_cases(path, candidate_hash, record):
    raw = Path(path).read_bytes()
    record["sha256"] = digest(raw)
    try:
        plan = json.loads(raw)
        if plan["candidate_sha256"] != candidate_hash:
            raise OSError("Holdout was frozen for a different candidate")
        cases = plan["cases"]
        if not isinstance(cases, list) or not cases:
            raise ValueError("Empty holdout")
        parsed = [_case(case) for case in cases]
        if len({tuple(data.split()) for data, _ in parsed}) != len(parsed):
            raise ValueError("Duplicate input")
        record["count"] = len(parsed)
        return parsed
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise OSError("Invalid holdout manifest or fixture") from exc
