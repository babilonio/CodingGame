"""Offline qualification primitives. Products own referees, fixtures and policy."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping
from contextlib import contextmanager
import csv
from dataclasses import dataclass, field
from fractions import Fraction
import io
import json
import math
import operator
import os
from pathlib import Path
import random
import re
import select
from selectors import DefaultSelector, EVENT_READ, EVENT_WRITE
import shlex
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from time import monotonic
from types import MappingProxyType

from . import interactive
from .interactive import interact
from .runner import command, digest, path_lock


def _require(test, message):
    if not test:
        raise ValueError(message)


def _unique_object(items):
    result = dict(items)
    _require(len(result) == len(items), "duplicate JSON key")
    return result


def _read(path):
    return json.loads(Path(path).read_text(), object_pairs_hook=_unique_object)


def _encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "data"
        staged.write_bytes(data)
        staged.replace(path)


def _positive(value):
    return type(value) is int and value > 0


def _label(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]+", value)


def _sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


# Split membership is private. List digests alone cannot detect partial overlap.
def canonicalize_seed(seed: int, bits: int | None = None) -> int:
    _require(type(seed) is int, "expected integer seed")
    if bits is None:
        return seed
    _require(_positive(bits) and bits <= 64, "invalid seed width")
    return seed & ((1 << bits) - 1)


def _seed_hash(values):
    return digest("".join(f"{n}\n" for n in sorted(values)).encode())


def _check_balance(counts, stratum):
    if counts is not None:
        _require(isinstance(counts, Mapping) and counts and all(map(_positive, counts.values()))
                 and callable(stratum), "expected positive stratum counts and classifier")


class SplitRegistry:
    """Optional persistent spent_splits.json. Use a stable ID for custom RNG identities."""

    def __init__(self, path=None, *, bits=None, canonicalizer=None, identity=None):
        self.path = Path(path) if path is not None else None
        if canonicalizer is None:
            canonicalize_seed(0, bits)
            self.identity = "raw" if bits is None else f"mask-{bits}"
            self.canonical = lambda n: canonicalize_seed(n, bits)
        else:
            _require(bits is None and callable(canonicalizer), "ambiguous canonicalizer")
            _require(self.path is None or _label(identity), "persistent canonicalizer needs identity")
            self.identity = f"custom-{identity}"
            self.canonical = canonicalizer
        self.entries = {}
        self.used = set()
        self._reload()

    def _reload(self):
        if self.path is None:
            return
        if not self.path.exists():
            _require(not self.entries, "spent ledger disappeared")
            return
        data = _read(self.path)
        _require(isinstance(data, dict) and set(data) == {"identity", "splits"}
                 and data["identity"] == self.identity and isinstance(data["splits"], dict)
                 and data["splits"], "invalid ledger or changed seed identity")
        used = set()
        for name, entry in data["splits"].items():
            _require(_label(name) and isinstance(entry, dict)
                     and set(entry) == {"raw_sha256", "canonical_sha256", "members", "count",
                                        "members_sha256"}
                     and _sha(entry["raw_sha256"]) and _sha(entry["canonical_sha256"])
                     and _positive(entry["count"]), "invalid ledger entry")
            members = entry["members"]
            _require(isinstance(members, list) and all(map(_sha, members))
                     and len(set(members)) == len(members) == entry["count"]
                     and used.isdisjoint(members) and digest(_encode(members)) == entry["members_sha256"],
                     "invalid spent membership")
            used.update(members)
        _require(all(data["splits"].get(k) == v for k, v in self.entries.items()),
                 "spent ledger was rewritten")
        self.used, self.entries = used, data["splits"]

    def _member(self, seed):
        effective = canonicalize_seed(self.canonical(canonicalize_seed(seed)))
        return effective, _seed_hash([effective])

    def verify(self, splits, *, excluded=(), counts=None, stratum=None):
        self._reload()
        _require(isinstance(splits, Mapping) and splits, "empty split plan")
        _check_balance(counts, stratum)
        used = self.used | {self._member(n)[1] for n in excluded}
        entries = {}
        for name, values in splits.items():
            _require(_label(name) and name not in self.entries, "invalid or spent split name")
            raw = list(values)
            _require(raw, "empty split")
            effective, members = [], []
            for n in raw:
                canonical, key = self._member(n)
                _require(key not in used, "duplicate or excluded canonical seed")
                used.add(key)
                effective.append(canonical)
                members.append(key)
            if counts is not None:
                _require(Counter(map(stratum, raw)) == counts, "unbalanced split")
            members.sort()
            entries[name] = dict(count=len(raw), raw_sha256=_seed_hash(raw),
                                 canonical_sha256=_seed_hash(effective), members=members,
                                 members_sha256=digest(_encode(members)))
        return entries

    def register(self, name, seeds, **kwargs):
        """Check and spend one split, serializing concurrent writers."""
        def update():
            entry = self.verify({name: seeds}, **kwargs)[name]
            entries = {**self.entries, name: entry}
            if self.path is not None:
                _write(self.path, _encode(dict(identity=self.identity, splits=entries)))
            self.entries = entries
            self.used.update(entry["members"])
            return dict(entry, members=entry["members"].copy())

        if self.path is None:
            return update()
        with path_lock(self.path):
            return update()


def verify_splits(splits, *, registry=None, excluded=(), counts=None, stratum=None):
    """Check proposed named lists against each other and all exclusions without spending."""
    registry = registry or SplitRegistry()
    return registry.verify(splits, excluded=excluded, counts=counts, stratum=stratum)


def generate_split(size, rng_seed, *, registry=None, excluded=(), counts=None,
                   stratum=None, max_draws=1_000_000):
    """Deterministic bounded rejection sampling. Register the result before use."""
    _check_balance(counts, stratum)
    _require(_positive(size) and _positive(max_draws) and type(rng_seed) is int
             and (counts is None or sum(counts.values()) == size), "invalid split size or RNG")
    registry = registry or SplitRegistry()
    registry._reload()
    used = registry.used | {registry._member(n)[1] for n in excluded}
    rng = random.Random(rng_seed)
    result, totals = [], Counter()
    for _ in range(max_draws):
        n = rng.randrange(1 << 63)
        key = registry._member(n)[1]
        if key in used:
            continue
        if counts is not None:
            group = stratum(n)
            if totals[group] >= counts.get(group, 0):
                continue
            totals[group] += 1
        used.add(key)
        result.append(n)
        if len(result) == size:
            return result
    raise ValueError("split exhausted draw budget")


KEY = ("layout_id", "seat", "opponent", "family", "profile")
HALF_POINTS = {"0": 0, "0.5": 1, "1": 2}
BASE = {"turns": "count", "own_score": "int", "opp_score": "int",
        "cand_warnings": "count", "cand_faults": "flag",
        "opp_warnings": "count", "opp_faults": "flag"}
COHORT_FIELDS = {"exposed_turns": "count", "survived_horizon": "flag"}


@dataclass(frozen=True)
class MatrixSpec:
    """Complete Cartesian design. Layout IDs and opponent IDs are opaque aliases."""
    layouts: Mapping[str, str]  # ID -> stratum
    opponents: Mapping[str, str]  # ID -> family
    profiles: tuple[str, ...]
    seats: tuple[int, ...] = (0, 1)
    metrics: Mapping[str, str] = field(default_factory=dict)
    required_strata: tuple[str, ...] | None = None
    required_families: tuple[str, ...] | None = None
    score_order: str = "higher"
    row_validator: Callable | None = None

    def __post_init__(self):
        for attr in ("layouts", "opponents", "metrics"):
            values = getattr(self, attr)
            _require(isinstance(values, Mapping) and (values or attr == "metrics")
                     and all(_label(k) and _label(v) for k, v in values.items()),
                     f"invalid or empty {attr}")
            object.__setattr__(self, attr, MappingProxyType(dict(values)))
        groups = {"required_strata": set(self.layouts.values()),
                  "required_families": set(self.opponents.values())}
        for attr in ("profiles", "seats", *groups):
            values = getattr(self, attr)
            if attr in groups and values is None:
                values = sorted(groups[attr])
            valid = (lambda n: type(n) is int and n >= 0) if attr == "seats" else _label
            _require(isinstance(values, (tuple, list)) and values and all(map(valid, values))
                     and len(set(values)) == len(values), f"invalid or empty {attr}")
            object.__setattr__(self, attr, tuple(values))
            if attr in groups:
                _require(set(values) == groups[attr], f"empty or unknown group in {attr}")
        _require(self.score_order in ("higher", "lower") or
                 (self.score_order == "custom" and callable(self.row_validator)),
                 "custom outcome rules require a row validator")
        _require(set(self.metrics).isdisjoint(set(KEY) | set(BASE) | {"score"})
                 and set(self.metrics.values()) <= {"int", "flag", "count"}, "invalid metrics")
        if COHORT_FIELDS.keys() & self.metrics.keys():
            _require(COHORT_FIELDS.items() <= self.metrics.items(), "incomplete cohort schema")
        _require(self.row_validator is None or callable(self.row_validator), "bad row validator")

    @property
    def columns(self):
        return (*KEY, "score", *BASE, *self.metrics)

    def keys(self):
        for layout in self.layouts:
            for seat in self.seats:
                for opponent, family in self.opponents.items():
                    for profile in self.profiles:
                        yield layout, seat, opponent, family, profile

    @classmethod
    def load(cls, path, *, row_validator=None):
        return cls(**_read(path), row_validator=row_validator)


def validate_matrix(rows, spec: MatrixSpec):
    """Return independent rows in design order. Score stays a canonical token."""
    expected = dict.fromkeys(spec.keys())
    columns = set(spec.columns)
    kinds = {"seat": "count", **BASE, **spec.metrics}
    for item in rows:
        _require(isinstance(item, Mapping) and set(item) == columns, "matrix column mismatch")
        row = dict(item)
        for name, kind in kinds.items():
            value = row[name]
            _require(type(value) is int and (kind == "int" or value >= 0)
                     and (kind != "flag" or value <= 1), f"invalid {name}")
        _require(all(_label(row[k]) for k in KEY if k != "seat"), "bad matrix label")
        key = tuple(row[k] for k in KEY)
        _require(key in expected and expected[key] is None, "extra or duplicate matrix key")
        _require(row["turns"] > 0, "expected positive turns")
        _require(type(row["score"]) is str and row["score"] in HALF_POINTS, "bad score token")
        if spec.score_order != "custom":
            margin = row["own_score"] - row["opp_score"]
            if spec.score_order == "lower":
                margin = -margin
            _require(HALF_POINTS[row["score"]] == 1 + (margin > 0) - (margin < 0),
                     "outcome contradicts scores")
        if "exposed_turns" in row:
            _require(row["exposed_turns"] <= row["turns"]
                     and (not row["survived_horizon"] or row["exposed_turns"]),
                     "invalid exposure")
        if spec.row_validator is not None:
            result = spec.row_validator(MappingProxyType(row))
            _require(result is None or result is True, "product invariant failed")
        expected[key] = row
    _require(expected and None not in expected.values(), "empty or incomplete matrix")
    return list(expected.values())


def parse_matrix_csv(text, spec):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)

    def decoded():
        header = next(reader, [])
        _require(len(header) == len(spec.columns) and set(header) == set(spec.columns),
                 "matrix header mismatch")
        for fields in reader:
            _require(len(fields) == len(header), "matrix row length mismatch")
            row = dict(zip(header, fields))
            for name in ("seat", *BASE, *spec.metrics):
                _require(re.fullmatch(r"0|-?[1-9][0-9]*", row[name]), f"bad integer {name}")
                row[name] = int(row[name])
            yield row

    try:
        return validate_matrix(decoded(), spec)
    except csv.Error as exc:
        raise ValueError("malformed matrix CSV") from exc


def _binding(data, manifest_sha256):
    _require(_sha(manifest_sha256), "invalid manifest digest")
    return _encode(dict(sha256=digest(data), manifest_sha256=manifest_sha256))


def _sidecar(path):
    return path.with_name(path.name + ".sha256")


def save_matrix_with_sidecar(path, rows, spec, manifest_sha256):
    path = Path(path)
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, spec.columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(validate_matrix(rows, spec))
    data = buf.getvalue().encode()
    binding = _binding(data, manifest_sha256)
    with path_lock(path):
        _write(path, data)
        _write(_sidecar(path), binding)


def load_verified_matrix(path, spec, manifest_sha256):
    path = Path(path)
    data = path.read_bytes()
    _require(_sidecar(path).read_bytes() == _binding(data, manifest_sha256),
             "matrix or manifest digest mismatch")
    return parse_matrix_csv(data.decode(), spec)


STRICT = ("-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror")
SANITIZED = ("-std=c++17", "-O1", "-g", "-fsanitize=address,undefined",
             "-fno-sanitize-recover=all", "-fno-omit-frame-pointer", "-no-pie")
STRIP_ENV = ("CPATH", "CPLUS_INCLUDE_PATH", "C_INCLUDE_PATH", "COMPILER_PATH",
             "LIBRARY_PATH", "GCC_EXEC_PREFIX", "DEPENDENCIES_OUTPUT", "SUNPRO_DEPENDENCIES")


def _cpp(*args):
    env = {k: v for k, v in os.environ.items() if k not in STRIP_ENV}
    return subprocess.check_output(["g++", *args], env=env, text=True)


def _sources(source):
    sources = [source] if isinstance(source, (str, Path)) else list(source)
    _require(sources, "empty source list")
    return [Path(p).absolute() for p in sources]


def compute_cpp_manifest(source, seed_file=None, *, flags=STRICT):
    """Fingerprint one or more translation units with the actual preprocessor flags."""
    sources = _sources(source)
    flags = list(flags)
    files = set(sources)
    for path in sources:
        output = _cpp(*flags, "-MM", "-MT", "target", path)
        target, sep, body = output.replace("\\\n", " ").partition(":")
        _require(sep and target == "target" and body.strip(), "bad compiler dependency list")
        files.update(Path(name.replace("$$", "$")).absolute() for name in shlex.split(body))
    manifest = {
        "compiler_version": _cpp("--version").strip(), "flags": flags,
        "sources": [os.path.relpath(p) for p in sources],
        "files": {os.path.relpath(p): digest(p.read_bytes()) for p in sorted(files)},
        "seed_sha256": None if seed_file is None else digest(Path(seed_file).read_bytes()),
    }
    return dict(manifest, sha256=digest(_encode(manifest)))


def ensure_verified_binary(source, binary, seed_file=None, *, flags=STRICT):
    """Only reuse an executable whose bytes and current input manifest both match."""
    binary = Path(binary)
    sources, flags = _sources(source), tuple(flags)
    sidecar = _sidecar(binary)
    with path_lock(binary):
        manifest = compute_cpp_manifest(sources, seed_file, flags=flags)
        sha = manifest["sha256"]
        if binary.is_file() and os.access(binary, os.X_OK) and sidecar.is_file():
            data = binary.read_bytes()
            if data and sidecar.read_bytes() == _binding(data, sha):
                return binary
        binary.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=binary.parent) as tmp:
            output = Path(tmp) / "program"
            _cpp(*flags, *sources, "-o", output)
            data = output.read_bytes()
            _require(data and os.access(output, os.X_OK), "empty or non-executable build")
            _require(manifest == compute_cpp_manifest(sources, seed_file, flags=flags),
                     "dependencies changed during compilation")
            output.replace(binary)
            _write(sidecar, _binding(data, sha))
    return binary


def build_strict(source, binary):
    return ensure_verified_binary(source, binary, flags=STRICT)


def build_sanitized(source, binary):
    return ensure_verified_binary(source, binary, flags=SANITIZED)


def check_source_size(source, limit=100_000):
    size = Path(source).stat().st_size
    _require(_positive(limit) and 0 < size < limit, "empty or oversized standalone source")
    return size


def measure_protocol_latency(binary, scenarios, *, lines, validate, first_ms=1000, turn_ms=50):
    """Each scenario is an iterable of requests including setup with turn zero.
    ``lines`` may be a positive integer or a callable ``(turn_index, request) -> int``.
    validate(lines, request) must raise or return False for malformed responses.
    """
    first, later = [], []
    _require((_positive(lines) or callable(lines)) and callable(validate), "missing protocol contract")
    for session in scenarios:
        requests = list(session)
        _require(len(requests) >= 2, "need first and subsequent turns")
        replies = interact(command(binary), requests, lines=lines, first_timeout=first_ms / 1000,
                           turn_timeout=turn_ms / 1000, stderr_limit=0)
        for i, reply in enumerate(replies):
            _require(all(s.strip() and s.isprintable() for s in reply.lines)
                     and validate(reply.lines, requests[i]) is not False, "malformed response")
            (later if i else first).append(reply.elapsed_ms)
    _require(first, "empty latency suite")
    later.sort()
    return dict(turn0_max_ms=max(first), turn_p99_ms=later[math.ceil(99 * len(later) / 100) - 1],
                turn_max_ms=later[-1])


def _outcomes(pairs, spec):
    """Raw paired counts and rates. A missing denominator stays undefined."""
    wins = losses = retained = converted = 0
    for b, c in pairs:
        if b["score"] == "1":
            wins += 1
            retained += c["score"] == "1"
        elif b["score"] == "0":
            losses += 1
            converted += c["score"] != "0"
    result = dict(pair_count=len(pairs), baseline_wins=wins, baseline_losses=losses,
                  retained_wins=retained, converted=converted,
                  retention_rate=Fraction(retained, wins) if wins else None,
                  conversion_rate=Fraction(converted, losses) if losses else None)
    for index, name in enumerate(("baseline", "candidate")):
        # A zero total in an empty cohort must not satisfy a safety gate.
        result[name] = {field: sum(p[index][field] for p in pairs) if pairs else None
                        for field in (*BASE, *spec.metrics)}
    return result


def _cohorts(pairs, spec):
    exposed = [(b, c) for b, c in pairs if b["exposed_turns"]]
    common = [(b, c) for b, c in exposed if c["exposed_turns"]]
    full = [(b, c) for b, c in common if b["survived_horizon"] and c["survived_horizon"]]
    return {"all_baseline_exposed": _outcomes(exposed, spec),
            "common_surviving": _outcomes(common, spec),
            "full_horizon_survivors": _outcomes(full, spec)}


def _comparison(pairs, spec, resamples, rng_seed):
    """Integer weights give every family the same total at every layout."""
    _require(pairs and _positive(resamples) and type(rng_seed) is int, "invalid bootstrap")
    variants = Counter(spec.opponents.values())
    unit = math.lcm(*variants.values())
    totals = defaultdict(int)
    baseline = candidate = weight = 0
    for b, c in pairs:
        w = unit // variants[b["family"]]
        before, after = HALF_POINTS[b["score"]], HALF_POINTS[c["score"]]
        baseline += w * before
        candidate += w * after
        weight += w
        totals[b["layout_id"]] += w * (after - before)
    # Complete Cartesian groups have identical weight per layout. Resample
    # layouts with replacement, keeping every matched seat and variant together.
    values = list(totals.values())
    rng = random.Random(rng_seed)
    n = len(values)
    draws = sorted(sum(rng.choice(values) for _ in range(n)) for _ in range(resamples))
    tail = resamples // 40
    denom = 2 * weight
    return dict(layouts=n, baseline_score=Fraction(baseline, denom),
                candidate_score=Fraction(candidate, denom), gain=Fraction(candidate - baseline, denom),
                lower=Fraction(draws[tail], denom), upper=Fraction(draws[-1 - tail], denom),
                **_outcomes(pairs, spec))


def _paired(baseline, candidate, spec):
    return list(zip(validate_matrix(baseline, spec), validate_matrix(candidate, spec), strict=True))


def paired_comparison(baseline, candidate, spec, *, resamples=2000, rng_seed=0):
    """Paired gains in points per game with central 95% layout bootstrap intervals."""
    pairs = _paired(baseline, candidate, spec)
    report = {"overall": _comparison(pairs, spec, resamples, rng_seed)}
    for axis in ("profile", "family", "seat", "stratum"):
        groups = defaultdict(list)
        for b, c in pairs:
            label = spec.layouts[b["layout_id"]] if axis == "stratum" else str(b[axis])
            groups[label].append((b, c))
        report[axis] = {k: _comparison(group, spec, resamples, rng_seed)
                        for k, group in groups.items()}
    if "exposed_turns" in spec.metrics:
        report["cohorts"] = _cohorts(pairs, spec)
    return report


def leave_family_out(baseline, candidate, spec, *, resamples=2000, rng_seed=0):
    pairs = _paired(baseline, candidate, spec)
    families = sorted(set(spec.opponents.values()))
    _require(len(families) > 1, "need multiple independent families")
    return {f: _comparison([(b, c) for b, c in pairs if b["family"] != f],
                           spec, resamples, rng_seed) for f in families}


OPS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le, "==": operator.eq}


def _exact(value):
    _require(type(value) in (int, float, Fraction, str), "non-numeric gate value")
    return Fraction(str(value))


@dataclass(frozen=True)
class GateSpec:
    name: str
    metric: str
    op: str
    threshold: Fraction
    on_miss: str = "FAIL"

    def __post_init__(self):
        _require(_label(self.name) and isinstance(self.metric, str)
                 and all(map(_label, self.metric.split("."))) and self.op in OPS
                 and self.on_miss in ("HOLD", "FAIL"), "bad gate declaration")
        object.__setattr__(self, "threshold", _exact(self.threshold))


def evaluate_gates(report, gates):
    """Evaluate every frozen predicate, including missing or undefined metrics."""
    results = {}
    for gate in gates:
        _require(gate.name not in results, "duplicate gate")
        value = report
        for key in gate.metric.split("."):
            value = value.get(key) if isinstance(value, Mapping) else None
        try:
            _require(not isinstance(value, str), "invalid observation")
            value = _exact(value)
        except (ValueError, ZeroDivisionError):
            value, status = None, "FAIL"
        else:
            status = "PASS" if OPS[gate.op](value, gate.threshold) else gate.on_miss
        results[gate.name] = dict(status=status, metric=gate.metric, op=gate.op, on_miss=gate.on_miss,
                                  value=value, threshold=gate.threshold)
    _require(results, "empty gate suite")
    return {"verdict": _verdict(results), "gates": results}


def _verdict(gates):
    states = {v["status"] for v in gates.values()}
    return "FAIL" if "FAIL" in states else "HOLD" if "HOLD" in states else "PASS"


def _caught(evaluation):
    """Recheck serialized observations. Missing evidence is never a detected fault."""
    if not isinstance(evaluation, Mapping) or evaluation.get("verdict") != "FAIL":
        return set()
    gates = evaluation.get("gates")
    if not isinstance(gates, Mapping) or not gates:
        return set()
    caught = set()
    for name, result in gates.items():
        try:
            gate = GateSpec(name, result["metric"], result["op"], result["threshold"], result["on_miss"])
            value = _exact(result["value"])
            status = "PASS" if OPS[gate.op](value, gate.threshold) else gate.on_miss
            if status != result["status"]:
                return set()
            if status == "FAIL":
                caught.add(name)
        except (KeyError, ValueError, TypeError, ZeroDivisionError):
            return set()
    return caught


def verify_negative_controls(controls):
    """Each (fault, expected gate names, evaluation) must trip every named gate."""
    results = {}
    for fault, expected, evaluation in controls:
        _require(_label(fault) and fault not in results and isinstance(expected, (list, tuple, set))
                 and expected and all(map(_label, expected)), "invalid negative control")
        missed = set(expected) - _caught(evaluation)
        results[fault] = dict(missed=sorted(missed), status="FAIL" if missed else "PASS")
    _require(results, "empty negative controls")
    return {"verdict": _verdict(results), "controls": results}


def check_policy_distinctness(policies, probes, *, validate=None, normalize=None):
    """Verify deterministic, legal, pairwise-distinct policy signatures across sample probes.

    Each entry in ``policies`` is a callable taking ``probe_input`` and returning a response.
    Each policy is evaluated twice per probe from fresh input calls. A pair passes if at least
    one probe produces a different normalized response.
    """
    _require(isinstance(policies, Mapping) and len(policies) >= 2, "need at least two policies")
    probe_list = list(probes)
    _require(probe_list, "empty probe set")
    names = sorted(policies)
    for name in names:
        _require(_label(name) and callable(policies[name]), f"invalid policy {name!r}")

    norm = normalize if normalize is not None else (lambda value: value)
    signatures = {}
    for name in names:
        fn = policies[name]
        sig = []
        for probe_id, probe_input in probe_list:
            _require(_label(str(probe_id)), "invalid probe id")
            first = fn(probe_input)
            second = fn(probe_input)
            if validate is not None:
                _require(validate(probe_input, first) is not False, f"{name} illegal on {probe_id}")
                _require(validate(probe_input, second) is not False, f"{name} illegal on {probe_id}")
            n1, n2 = norm(first), norm(second)
            _require(n1 == n2, f"{name} nondeterministic on {probe_id}")
            sig.append((str(probe_id), n1))
        signatures[name] = sig

    collisions = []
    distinguishing = {}
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            diff_probe = next(
                (pid for (pid, va), (_, vb) in zip(signatures[a], signatures[b], strict=True) if va != vb),
                None,
            )
            key = f"{a}|{b}"
            if diff_probe is None:
                collisions.append(key)
            else:
                distinguishing[key] = diff_probe
    return {
        "verdict": "FAIL" if collisions else "PASS",
        "families": names,
        "probe_count": len(probe_list),
        "collisions": collisions,
        "distinguishing_probes": distinguishing,
    }


def sanitized_json(report):
    """Export aggregate evidence only. Private group, gate and metric names stay local."""
    public = {}
    if "verdict" in report:
        _require(report["verdict"] in ("PASS", "HOLD", "FAIL"), "bad verdict")
        public["verdict"] = report["verdict"]
    for field in ("gates", "controls"):
        if field in report:
            records = []
            for item in report[field].values():
                _require(item["status"] in ("PASS", "HOLD", "FAIL"), "bad status")
                record = {"status": item["status"]}
                if field == "gates":
                    _require(item["op"] in OPS, "bad comparison")
                    if "seed" not in item["metric"].lower():
                        record.update(op=item["op"], threshold=_exact(item["threshold"]),
                                      value=None if item["value"] is None else _exact(item["value"]))
                else:
                    record["missed_count"] = len(item["missed"])
                records.append(record)
            public[field] = records

    def summary(group):
        def numeric(value):
            _require(value is None or type(value) in (int, Fraction), "invalid aggregate")
            return value

        keys = ("layouts", "baseline_score", "candidate_score", "gain", "lower", "upper",
                "pair_count", "baseline_wins", "baseline_losses", "retained_wins",
                "converted", "conversion_rate", "retention_rate")
        data = {k: numeric(group[k]) for k in keys if k in group}
        for side in ("baseline", "candidate"):
            data[side] = {k: numeric(group[side][k]) for k in (*BASE, *COHORT_FIELDS)
                          if k in group[side]}
        return data

    if "overall" in report:
        public["overall"] = summary(report["overall"])
    for axis in ("family", "profile", "stratum", "seat", "leave_family_out"):
        if axis in report:
            public[axis] = [summary(g) for g in report[axis].values()]
    if "cohorts" in report:
        public["cohorts"] = {k: summary(report["cohorts"][k]) for k in (
            "all_baseline_exposed", "common_surviving", "full_horizon_survivors")}
    return json.dumps(public, indent=2, allow_nan=False, default=str)


@dataclass
class ProcessMonitor:
    replies: int = 0
    warnings: int = 0
    exited: bool = False

    def counters(self, turns: int) -> tuple[int, int]:
        return self.warnings, int(not self.exited or self.replies != turns)


@contextmanager
def strict_bot_session(
    cmd,
    *,
    expected_lines=1,
    validator=None,
    first_turn_ms=1000,
    turn_ms=50,
    max_bytes=4096,
):
    """Run a bot subprocess with strict per-turn framing, EOF drain, exit status and stderr warnings."""
    monitor = ProcessMonitor()
    launch = monotonic()
    with TemporaryFile() as err, DefaultSelector() as selector, subprocess.Popen(
        list(cmd), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, bufsize=0
    ) as proc:
        for pipe in (proc.stdin, proc.stdout):
            os.set_blocking(pipe.fileno(), False)
        selector.register(proc.stdout, EVENT_READ)

        def decide(turn, request):
            if select.select([proc.stdout], [], [], 0)[0]:
                raise interactive.InteractionError("Unsolicited output or premature EOF")
            count = expected_lines(turn, request) if callable(expected_lines) else expected_lines
            if type(count) is not int or count < 1:
                raise interactive.InteractionError(f"Invalid expected line count: {count!r}")
            deadline = (launch + first_turn_ms / 1000.0) if turn == 0 else (monotonic() + turn_ms / 1000.0)
            selector.register(proc.stdin, EVENT_WRITE)
            payload = request if isinstance(request, bytes) else request.encode("utf-8")
            data, _ = interactive._exchange(selector, proc, payload, count, deadline, max_bytes, 0)
            lines = data.decode("utf-8").splitlines()
            if validator is not None:
                validator(lines, request)
            monitor.replies += 1
            return lines

        try:
            yield decide, monitor
            proc.stdin.close()
            # Drain to EOF so trailing partial or delayed bytes fail the session.
            interactive._exchange(selector, proc, b"", 0, monotonic() + 1.0, max_bytes, 0)
            if proc.wait(timeout=1.0):
                raise interactive.InteractionError("Nonzero exit")
            monitor.exited = True
            err.seek(0)
            monitor.warnings = len(err.read().splitlines())
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    split = sub.add_parser("verify-splits", help="check proposed splits against exclusions")
    split.add_argument("plan", type=Path)
    split.add_argument("--ledger", type=Path)
    for action in ("score", "leave-family-out"):
        compare = sub.add_parser(action)
        compare.add_argument("spec", type=Path)
        compare.add_argument("baseline", type=Path)
        compare.add_argument("candidate", type=Path)
        compare.add_argument("--manifests", nargs=2, metavar=("BASE_SHA", "CAND_SHA"))
        compare.add_argument("--resamples", type=int, default=2000)
        compare.add_argument("--rng-seed", type=int, default=0)
        compare.add_argument("--gates", type=Path)
    sub.add_parser("verify-negatives").add_argument("controls", type=Path)
    manifest = sub.add_parser("check-manifest")
    manifest.add_argument("sources", type=Path, nargs="+")
    manifest.add_argument("--seed-file", type=Path, required=True)
    manifest.add_argument("--flags", default=" ".join(STRICT))
    manifest.add_argument("--expect")
    args = parser.parse_args(argv)
    try:
        if args.action == "verify-splits":
            plan = _read(args.plan)
            _require(isinstance(plan, dict) and ("strata" in plan) == ("counts" in plan),
                     "expected a split plan with both strata and counts or neither")
            _require(args.ledger is None or args.ledger.is_file(), "missing exclusion ledger")
            registry = SplitRegistry(args.ledger, bits=plan.pop("bits", None))
            labels = plan.pop("strata", None)
            classify = None if labels is None else lambda n: labels[str(n)]
            entries = verify_splits(**plan, registry=registry, stratum=classify)
            print(json.dumps({"verified": len(entries)}))
            return 0
        if args.action == "check-manifest":
            sha = compute_cpp_manifest(args.sources, args.seed_file, flags=shlex.split(args.flags))["sha256"]
            _require(args.expect is None or args.expect == sha, "manifest mismatch")
            print(json.dumps({"sha256": sha}))
            return 0
        if args.action == "verify-negatives":
            report = verify_negative_controls(_read(args.controls))
        else:
            spec = MatrixSpec.load(args.spec)
            paths = [args.baseline, args.candidate]
            if args.manifests:
                matrices = [load_verified_matrix(p, spec, sha) for p, sha in zip(paths, args.manifests)]
            else:
                _require(not any(_sidecar(p).exists() for p in paths), "supply both --manifests")
                matrices = [parse_matrix_csv(p.read_text(), spec) for p in paths]
            options = dict(resamples=args.resamples, rng_seed=args.rng_seed)
            if args.action == "score":
                report = paired_comparison(*matrices, spec, **options)
            else:
                report = {"leave_family_out": leave_family_out(*matrices, spec, **options)}
            if args.gates:
                report.update(evaluate_gates(report, [GateSpec(**g) for g in _read(args.gates)]))
        print(sanitized_json(report))
        return {"PASS": 0, "FAIL": 1, "HOLD": 2}[report.get("verdict", "PASS")]
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError,
            ZeroDivisionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
