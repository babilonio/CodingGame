"""Private split preparation, public design, offline paired evaluation."""
import argparse
from itertools import combinations
from pathlib import Path
import json
import secrets
import subprocess

from factory import arena
from factory.runner import digest
from ..adapter import RUNS, HERE, CANDIDATE, SOURCE
from .referee import offers, streams, POOL
from .session import play

BUILD = CANDIDATE.parent
SPEC = json.loads((HERE / "arena/arena_spec.json").read_text())
SPLITS = RUNS / "splits.json"
LEDGER = RUNS / "spent_splits.json"
SOURCES = {"baseline": SOURCE, "panel": HERE / "arena/panel.cpp",
           "candidate": HERE / "experiments/locm001/candidate.cpp"}
FAMILIES = SPEC["opponents"]
DEV = "development-01"
SEALED = "qualification-01"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def stratum(seed):
    cheap = sum(POOL[n][0] <= 2 for row in offers(streams(seed)[0]) for n in row)
    return "rich" if cheap >= 20 else "scarce"


def prepare():
    data = {}
    for name, size in SPEC["sizes"].items():
        buckets = {k: [] for k in SPEC["required_strata"]}
        while any(len(v) < size//2 for v in buckets.values()):
            seed = secrets.randbits(47)
            bucket = buckets[stratum(seed)]
            if len(bucket) < size//2:
                bucket.append(seed)
        data[name] = sum(buckets.values(), [])
    with SPLITS.open("x") as f:
        json.dump(data, f)
    verify_splits()


def verify_splits():
    data = json.loads(SPLITS.read_text())
    require(set(data) == set(SPEC["sizes"]), "split names")
    expected = arena.SplitRegistry(bits=48).verify(data, excluded=range(10000))
    drafts = {offers(streams(x)[0]) for x in [0, 42, *range(100, 114)]}
    for name, size in SPEC["sizes"].items():
        seeds = data[name]
        for label in SPEC["required_strata"]:
            require(sum(stratum(x) == label for x in seeds) == size//2, "split balance")
        for seed in seeds:
            choices = offers(streams(seed)[0])
            require(choices not in drafts, "identical draft")
            drafts.add(choices)
    ledger = arena.SplitRegistry(LEDGER, bits=48)
    for name, entry in ledger.entries.items():
        require(entry == expected[name], "changed registered split")
    pending = {k: v for k, v in data.items() if k not in ledger.entries}
    if pending:
        ledger.verify(pending)
    return data, ledger


def build(names):
    if "baseline" in names:
        require(SOURCE.read_bytes() == archived(SOURCE), "rebuild Wood 3 at the LOCM-001 release revision")
    for name in names:
        arena.build_strict(SOURCES[name], BUILD/name)


def cmd(name):
    if name in FAMILIES:
        return [BUILD/"panel", str(list(FAMILIES).index(name))]
    return [BUILD/name]


def spend(name):
    data, ledger = verify_splits()
    if name not in ledger.entries:
        ledger.register(name, data[name])
    else:
        require(name != SEALED, "qualification already spent")
    return data[name]


def calibration():
    build(["baseline", "panel"])
    seeds = spend("calibration")
    rows = []
    for a, b in combinations(["baseline", *FAMILIES], 2):
        for seat in (0, 1):
            for seed in seeds:
                result = play(seed, [cmd(a), cmd(b)][::1-2*seat])
                rows.append([a, b, seat, seed, result["winner"] == seat,
                             result["faults"], result["warnings"]])
    (RUNS/"calibration.json").write_text(json.dumps(rows))
    return check_calibration(seeds)


def check_calibration(seeds):
    rows = json.loads((RUNS/"calibration.json").read_text())
    expected = [(a, b, i, s) for a, b in combinations(["baseline", *FAMILIES], 2)
                for i in (0, 1) for s in seeds]
    require([tuple(r[:4]) for r in rows] == expected, "calibration coverage")
    require(all(type(win) is bool and faults == warnings == [0, 0]
                for *_, win, faults, warnings in rows), "unclean calibration")
    report = {}
    for a, b in combinations(["baseline", *FAMILIES], 2):
        wins = [sum(r[4] for r in rows if r[:3] == [a, b, i]) for i in (0, 1)]
        report[a+" vs "+b] = wins
        if a == "baseline":
            lo, hi = SPEC["calibration_range"]
            require(lo <= sum(wins)/(2*len(seeds)) <= hi, f"unbalanced {b}: {wins}")
    return report


def clean(row):
    return (row["own_score"] + row["opp_score"] == 1
            and min(row["own_score"], row["opp_score"]) == 0
            and 61 <= row["turns"] <= 171
            and not any(row[k] for k in ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults")))


def matrix(seeds):
    return arena.MatrixSpec(layouts={f"L{i}": stratum(s) for i, s in enumerate(seeds)},
                            opponents=FAMILIES, profiles=SPEC["profiles"], seats=SPEC["seats"],
                            required_strata=SPEC["required_strata"], row_validator=clean)


def archived(path):
    # Shared product files migrated after release. Resolve their original
    # bytes from the immutable release tree, still checked against both reports.
    rev = "1a79d935172d7f63817b72dbc116d68317ed3a9a"
    return subprocess.check_output(["git", "show", f"{rev}:{path.relative_to(HERE.parents[1])}"])


def bindings(*, historical=False):
    result = {}
    arena.check_source_size(SOURCES["candidate"])
    for label, src in SOURCES.items():
        exe = BUILD / label
        manifest = arena.compute_cpp_manifest(src)
        sha = manifest.pop("sha256")
        if historical and label == "baseline":
            key, = manifest["files"]
            manifest["files"][key] = digest(archived(src))
            sha = digest(arena._encode(manifest))
        result[label] = digest(exe.read_bytes())
        require(json.loads((BUILD/(label+".sha256")).read_text()) ==
                dict(manifest_sha256=sha, sha256=result[label]), "build binding")
        result[label+"_manifest"] = sha
    for path in [SPLITS, HERE/"arena/arena_spec.json", RUNS/"calibration.json",
                 *sorted((HERE/"arena").glob("*.py")), HERE/"arena/Oracle.java",
                 HERE/"contracts.py", HERE/"adapter.py", HERE/"scenarios.py", HERE/"reference.py"]:
        migrated = path.name in {"panel.py", "adapter.py", "contracts.py", "reference.py"}
        result[path.name] = digest(archived(path) if historical and migrated else path.read_bytes())
    return result


def compare_matrices(data, spec):
    args = data["baseline"], data["candidate"], spec
    report = arena.paired_comparison(*args, **SPEC["bootstrap"])
    report["leave_family_out"] = arena.leave_family_out(*args, **SPEC["bootstrap"])
    report["cross"] = {}
    for family in FAMILIES.values():
        for label in SPEC["required_strata"]:
            sub = arena.MatrixSpec(
                layouts={k: v for k, v in spec.layouts.items() if v == label},
                opponents={k: v for k, v in FAMILIES.items() if v == family},
                profiles=spec.profiles, row_validator=clean)
            rows = [[r for r in side if r["family"] == family and r["layout_id"] in sub.layouts]
                    for side in args[:2]]
            report["cross"][label+"_"+family] = arena.paired_comparison(
                *rows, sub, **SPEC["bootstrap"])["overall"]
    policy = SPEC["qualification"]
    ok = report["overall"]["lower"] > policy["lower"] and all(
        group["gain"] >= policy["min_group_gain"]
        for axis in ("family", "seat", "stratum", "cross", "leave_family_out")
        for group in report[axis].values())
    report["verdict"] = "PASS" if ok else "HOLD"
    return json.loads(json.dumps(report, default=float))


def run(name, *, review=None, diagnostics=()):
    require(name in (DEV, SEALED), "unknown matrix")
    if name == SEALED:
        from .replay_parity import diagnostic
        require(review is not None, "missing independent review")
        approval = json.loads(Path(review).read_text())
        require(approval["verdict"] == "approved" and approval["split"] == SEALED
                and approval["reviewer"] == "kimi-3.1-pro-review"
                and approval["development_sha256"] == digest((RUNS/f"{DEV}.json").read_bytes())
                and approval["diagnostics_sha256"] == [digest(p.read_bytes()) for p in diagnostics],
                "independent qualification review required")
        diagnostic(diagnostics)
        require(audit(DEV)["verdict"] == "PASS", "development did not pass")
    else:
        build(SOURCES)
    before = bindings()
    check_calibration(verify_splits()[0]["calibration"])
    seeds = spend(name)
    spec = matrix(seeds)
    latencies = []
    for role in ("baseline", "candidate"):
        rows = []
        for key in spec.keys():
            layout, seat, opp, _, _ = key
            seed = seeds[int(layout[1:])]
            result = play(seed, [cmd(role), cmd(opp)][::1-2*seat])
            win = int(result["winner"] == seat)
            row = dict(zip(arena.KEY, key), score=str(win), own_score=win, opp_score=1-win,
                       turns=result["turns"], cand_warnings=result["warnings"][seat],
                       cand_faults=result["faults"][seat], opp_warnings=result["warnings"][1-seat],
                       opp_faults=result["faults"][1-seat])
            require(clean(row), f"game failed {row}")
            rows.append(row)
            if role == "candidate":
                latencies.append(result["times"][seat])
        arena.save_matrix_with_sidecar(RUNS/f"{name}.{role}.csv", rows, spec, before[role+"_manifest"])
    require(before == bindings(), "build changed during play")
    (RUNS/f"{name}.times.json").write_text(json.dumps(latencies))
    report = recompute(name, seeds, before)
    (RUNS/f"{name}.json").write_text(json.dumps(report, indent=2))
    print(report["verdict"], report["overall"], report["latency"])


def recompute(name, seeds, inputs):
    spec = matrix(seeds)
    rows = {role: arena.load_verified_matrix(RUNS/f"{name}.{role}.csv", spec,
                                            inputs[role+"_manifest"])
            for role in ("baseline", "candidate")}
    report = compare_matrices(rows, spec)
    times = json.loads((RUNS/f"{name}.times.json").read_text())
    for ts, row in zip(times, rows["candidate"], strict=True):
        require(len(ts) == (row["turns"]+1-row["seat"])//2 and all(t > 0 for t in ts), "timings")
    later = sorted(t for session in times for t in session[1:])
    report["latency"] = dict(games=len(times), turn0_max_ms=max(s[0] for s in times),
                             turn_p99_ms=later[(99*len(later)-1)//100], turn_max_ms=later[-1])
    require(report["latency"]["turn0_max_ms"] < 500 and later[-1] < 75, "latency headroom")
    report["inputs"] = inputs
    report["files"] = {suffix: digest((RUNS/f"{name}.{suffix}").read_bytes())
                       for suffix in ("baseline.csv", "candidate.csv", "times.json")}
    return report


def audit(name=DEV):
    data, ledger = verify_splits()
    require({"calibration", name} <= set(ledger.entries), "missing ledger")
    print(check_calibration(data["calibration"]))
    result = recompute(name, data[name], bindings(historical=True))
    raw = (RUNS/f"{name}.json").read_bytes()
    saved = expected = json.loads(raw)
    if name == DEV and result["inputs"] != saved["inputs"]:
        # LOCM-001 predates the server-order fix. Pin the original report and
        # both revised checkers, still comparing every other input and result.
        pins = json.loads((HERE/"experiments/locm001/development-rebind.json").read_bytes())
        require(digest(raw) == pins["report_sha256"], "changed development evidence")
        require(set(pins["inputs"]) == {"panel.py", "replay_parity.py"}, "unexpected rebind")
        expected = dict(saved, inputs={**saved["inputs"], **pins["inputs"]})
    require(result == expected, "changed report")
    print(result["verdict"], result["overall"], result["latency"], sorted(ledger.entries))
    return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "calibrate", "development", "audit", "qualify"])
    parser.add_argument("--review", type=Path)
    parser.add_argument("--diagnostics", type=Path, nargs=2, default=())
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    elif args.action == "calibrate":
        print(calibration())
    elif args.action == "development":
        run(DEV)
    elif args.action == "qualify":
        run(SEALED, review=args.review, diagnostics=args.diagnostics)
    else:
        audit()
