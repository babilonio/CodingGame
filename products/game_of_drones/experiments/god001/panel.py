"""Offline calibration, development, latency and reserved-qualification harness."""
import argparse
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
import random
import secrets

from factory import arena
from factory.interactive import interact
from factory.runner import command, digest
from ... import contracts
from ...arena import panel as policies
from ...arena import referee, session

ROOT = Path(__file__).resolve().parents[4]
PRODUCT = ROOT / "products/game_of_drones"
EXP = Path(__file__).resolve().parent
WORK = ROOT / "runs/game_of_drones/god001"
BUILD = ROOT / "build/game_of_drones"
SOURCES = {"baseline": PRODUCT / "bot.cpp", "candidate": EXP / "candidate.cpp"}
BINARIES = {"baseline": BUILD / "baseline", "candidate": BUILD / "candidate"}
DIAG_SOURCE = BUILD / "diagnostic.cpp"
DIAG_BINARY = BUILD / "diagnostic"
SPLITS = WORK / "splits.json"
LEDGER = WORK / "spent_splits.json"
RULES = "Wood 2:b01a914a040e4dfd6ad8cf901e6e896d2b9194d7207cf957a08f4cea9cd341d2"
FAMILIES = ("swarm", "defend", "auction")
CONTROL_FILES = [
    PRODUCT / "adapter.py",
    PRODUCT / "contracts.py",
    PRODUCT / "scenarios.py",
    PRODUCT / "arena/referee.py",
    PRODUCT / "arena/panel.py",
    PRODUCT / "arena/session.py",
    PRODUCT / "arena/replay_parity.py",
    EXP / "panel.py",
]
COUNTS = {
    "calibration": {"p2s": 3, "p2l": 3, "p3": 3, "p4": 3},
    "development-01": {"p2s": 6, "p2l": 6, "p3": 6, "p4": 6},
    "qualification-01": {"p2s": 12, "p2l": 12, "p3": 12, "p4": 12},
}
RESAMPLING = dict(resamples=2000, rng_seed=43)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    return digest(Path(path).read_bytes())


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=float) + "\n")


def rel(path):
    path = Path(path)
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def stratum(seed):
    P, D, _ = referee.params(seed)
    if P == 2:
        return "p2s" if D <= 6 else "p2l"
    return f"p{P}"


def serialize(data):
    return json.loads(json.dumps(data, default=float))


def prepare_splits():
    require(not SPLITS.exists(), "splits.json already exists")
    WORK.mkdir(parents=True, exist_ok=True)
    registry = arena.SplitRegistry(LEDGER, bits=None)
    data = {}
    for name, counts in COUNTS.items():
        seeds = arena.generate_split(
            sum(counts.values()), secrets.randbits(63), registry=registry,
            counts=counts, stratum=stratum)
        data[name] = seeds
        if name != "qualification-01":
            registry.register(name, seeds, counts=counts, stratum=stratum)
    SPLITS.write_text(json.dumps(data, indent=2) + "\n")
    verify_splits()
    return data


def verify_splits(*, allow_spent=False):
    require(SPLITS.is_file(), "missing private splits.json")
    data = read(SPLITS)
    require(set(data) == set(COUNTS), "split names")
    independent = arena.SplitRegistry(bits=None)
    entries = {}
    for name, counts in COUNTS.items():
        seeds = data[name]
        require(isinstance(seeds, list) and len(seeds) == sum(counts.values()),
                f"{name} size")
        require(all(type(seed) is int for seed in seeds), f"{name} seeds")
        require(Counter(stratum(seed) for seed in seeds) == Counter(counts),
                f"{name} strata")
        entries[name] = independent.register(name, seeds, counts=counts, stratum=stratum)
    ledger = arena.SplitRegistry(LEDGER, bits=None)
    require(set(ledger.entries) in ({"calibration", "development-01"},
                                    {"calibration", "development-01", "qualification-01"}),
            "unexpected ledger names")
    for name in ("calibration", "development-01"):
        require(ledger.entries.get(name) == entries[name], f"{name} ledger mismatch")
    if not allow_spent:
        require("qualification-01" not in ledger.entries, "qualification already spent")
        require(not (ledger.used & set(entries["qualification-01"]["members"])),
                "qualification seeds overlap spent ledger")
        require(not list(WORK.glob("qualification-01*")), "qualification output exists")
    return data, ledger


def build():
    arena.check_source_size(SOURCES["candidate"])
    arena.build_strict(SOURCES["baseline"], BINARIES["baseline"])
    arena.build_strict(SOURCES["candidate"], BINARIES["candidate"])
    payload = b"#define TRACE_INPUT\n" + SOURCES["candidate"].read_bytes()
    DIAG_SOURCE.write_bytes(payload)
    arena.build_strict(DIAG_SOURCE, DIAG_BINARY)
    return verify_build()


def _check_binary(source, binary):
    manifest = arena.compute_cpp_manifest(source, flags=arena.STRICT)
    data = binary.read_bytes()
    sidecar = binary.with_name(binary.name + ".sha256")
    require(sidecar.is_file(), f"missing binary sidecar for {binary.name}")
    require(json.loads(sidecar.read_text()) ==
            dict(sha256=digest(data), manifest_sha256=manifest["sha256"]),
            f"binary binding mismatch for {binary.name}")
    return manifest["sha256"], digest(data)


def bindings():
    files = {rel(path): sha(path) for path in CONTROL_FILES}
    candidate_manifest, candidate_binary = _check_binary(
        SOURCES["candidate"], BINARIES["candidate"])
    baseline_manifest, baseline_binary = _check_binary(
        SOURCES["baseline"], BINARIES["baseline"])
    require(DIAG_SOURCE.is_file(), "missing diagnostic.cpp")
    require(DIAG_SOURCE.read_bytes() ==
            b"#define TRACE_INPUT\n" + SOURCES["candidate"].read_bytes(),
            "diagnostic.cpp is not the exact TRACE_INPUT wrapper")
    require(b"GOD_IN " not in BINARIES["candidate"].read_bytes(),
            "trace hook compiled into frozen candidate")
    require(b"GOD_IN " in DIAG_BINARY.read_bytes(),
            "trace hook missing from diagnostic binary")
    return {
        "files": files,
        "candidate_source": sha(SOURCES["candidate"]),
        "baseline_source": sha(SOURCES["baseline"]),
        "candidate_binary": candidate_binary,
        "baseline_binary": baseline_binary,
        "candidate_manifest": candidate_manifest,
        "baseline_manifest": baseline_manifest,
        "diagnostic_source": sha(DIAG_SOURCE),
        "diagnostic_binary": sha(DIAG_BINARY),
        "splits": sha(SPLITS),
    }


def verify_build():
    arena.check_source_size(SOURCES["candidate"])
    require(b"#ifdef TRACE_INPUT" in SOURCES["candidate"].read_bytes(),
            "missing compile-time trace hook")
    for path in (BINARIES["candidate"], BINARIES["baseline"], DIAG_BINARY):
        require(path.is_file(), f"missing binary {path.name}")
    return bindings()


def valid_row(row):
    return (0 <= row["own_score"] <= 1600 and 0 <= row["opp_score"] <= 1600
            and 1 <= row["turns"] <= 200
            and row["exposed_turns"] == min(row["turns"], 30)
            and row["survived_horizon"] == int(row["turns"] >= 30))


def play_match(seed, role, opponent, seat):
    bot = str(BINARIES[role])
    opp = str(BINARIES["baseline"]) if opponent == "baseline" else opponent
    players = [bot, opp] if seat == 0 else [opp, bot]
    result = session.play(seed, players)
    require(not result["aborted"], "aborted match")
    require(result["turns"] == referee.ROUNDS, "incomplete match")
    require(not any(result["warnings"]), "warning in match")
    require(not any(result["faults"]), "fault in match")
    return result


def _multi_contestants(count):
    pool = ["baseline", *FAMILIES]
    return pool[:count]


def contestant(name):
    return str(BINARIES["baseline"]) if name == "baseline" else name


def multiplayer_rows(seeds, pins, *, include_candidate=True):
    rows = []
    for index, seed in enumerate(seeds):
        P, D, Z = referee.params(seed)
        require(P >= 2, "bad multiplayer layout")
        if include_candidate:
            pool = [*FAMILIES, "baseline"]
            seat = index % P
            others = [pool[(index + j) % len(pool)] for j in range(P - 1)]
            players = []
            it = iter(others)
            for s in range(P):
                players.append("candidate" if s == seat else next(it))
        else:
            pool = _multi_contestants(P)
            seat = index % P
            offset = index % P
            players = [pool[(offset + s) % len(pool)] for s in range(P)]
        specs = [str(BINARIES["candidate"]) if name == "candidate" else contestant(name)
                 for name in players]
        result = session.play(seed, specs)
        require(not result["aborted"] and result["turns"] == referee.ROUNDS,
                "multiplayer incomplete match")
        require(not any(result["warnings"]), "multiplayer warning")
        require(not any(result["faults"]), "multiplayer fault")
        row = {
            "layout": f"M{index}", "stratum": stratum(seed), "P": P, "D": D, "Z": Z,
            "seat": seat, "players": players, "scores": result["scores"],
            "warnings": result["warnings"], "faults": result["faults"],
            "turns": result["turns"],
        }
        if include_candidate:
            score = result["scores"][seat]
            others_max = max(result["scores"][s] for s in range(P) if s != seat)
            row["candidate_score"] = score
            row["result"] = "won" if score > others_max else (
                "draw" if score == others_max else "lost")
        rows.append(row)
    summary = {
        "games": len(rows),
        "p2": sum(r["P"] == 2 for r in rows),
        "p3": sum(r["P"] == 3 for r in rows),
        "p4": sum(r["P"] == 4 for r in rows),
        "warnings": sum(sum(r["warnings"]) for r in rows),
        "faults": sum(sum(r["faults"]) for r in rows),
    }
    if include_candidate:
        summary["won"] = sum(r["result"] == "won" for r in rows)
        summary["draw"] = sum(r["result"] == "draw" for r in rows)
        summary["lost"] = sum(r["result"] == "lost" for r in rows)
    return rows, summary


def calibration():
    data, _ = verify_splits()
    pins = bindings()
    calibration_seeds = data["calibration"]
    p2_seeds = [s for s in calibration_seeds if referee.params(s)[0] == 2]
    contestants = ["baseline", *FAMILIES]
    rows = []
    for a, b in combinations(contestants, 2):
        for seat in (0, 1):
            for layout, seed in enumerate(p2_seeds):
                players = [contestant(a), contestant(b)] if seat == 0 else [contestant(b), contestant(a)]
                result = session.play(seed, players)
                require(not result["aborted"] and result["turns"] == referee.ROUNDS
                        and not any(result["warnings"]) and not any(result["faults"]),
                        "calibration match invalid")
                if seat == 0:
                    score_a, score_b = result["scores"]
                else:
                    score_b, score_a = result["scores"]
                rows.append({"a": a, "b": b, "seat": seat, "layout": layout,
                             "score_a": score_a, "score_b": score_b})
    wins = {}
    for a, b in combinations(contestants, 2):
        pair_rows = [r for r in rows if {r["a"], r["b"]} == {a, b}]
        require(len(pair_rows) == 2 * len(p2_seeds), "calibration coverage")
        key = f"{a} vs {b}"
        wins[key] = {
            a: sum((r["score_a"] > r["score_b"]) if r["a"] == a else
                   (r["score_b"] > r["score_a"]) for r in pair_rows),
            b: sum((r["score_b"] > r["score_a"]) if r["a"] == a else
                   (r["score_a"] > r["score_b"]) for r in pair_rows),
            "draw": sum(r["score_a"] == r["score_b"] for r in pair_rows),
            "games": len(pair_rows),
        }
    for family in FAMILIES:
        key = f"baseline vs {family}"
        table = wins.get(key) or wins.get(f"{family} vs baseline")
        require(table is not None, "missing baseline pair")
        win_count = table[family]
        require(win_count >= 0.20 * table["games"],
                f"weak family {family}: {win_count}/{table['games']}")
    multi_seeds = [s for s in calibration_seeds if referee.params(s)[0] > 2]
    multi_rows, multi_summary = multiplayer_rows(multi_seeds, pins, include_candidate=False)
    require(multi_summary["games"] == len(multi_seeds), "multi calibration coverage")
    report = {
        "inputs": pins,
        "p2": {"layouts": len(p2_seeds), "rows": rows},
        "wins": wins,
        "multi": {"rows": multi_rows, "summary": multi_summary},
    }
    require(calibration_summary(report) ==
            {"wins": wins, "p2_games": len(rows), "multi": multi_summary},
            "calibration summary mismatch")
    save(WORK / "calibration.json", report)
    print("calibration", json.dumps({
        "pairs": len(wins), "rows": len(rows), "multi": multi_summary}, sort_keys=True))
    return report


def calibration_summary(report):
    rows = report["p2"]["rows"]
    p2_layouts = report["p2"]["layouts"]
    contestants = ["baseline", *FAMILIES]
    expected = []
    for a, b in combinations(contestants, 2):
        for seat in (0, 1):
            for layout in range(p2_layouts):
                expected.append((a, b, seat, layout))
    actual = [(r["a"], r["b"], r["seat"], r["layout"]) for r in rows]
    require(actual == expected, "calibration row coverage")
    wins = {}
    for a, b in combinations(contestants, 2):
        key = f"{a} vs {b}"
        pair_rows = [r for r in rows if r["a"] == a and r["b"] == b]
        wins[key] = {
            a: sum(r["score_a"] > r["score_b"] for r in pair_rows),
            b: sum(r["score_b"] > r["score_a"] for r in pair_rows),
            "draw": sum(r["score_a"] == r["score_b"] for r in pair_rows),
            "games": len(pair_rows),
        }
    multi = report["multi"]
    expected_summary = {
        "games": len(multi["rows"]),
        "p2": sum(r["P"] == 2 for r in multi["rows"]),
        "p3": sum(r["P"] == 3 for r in multi["rows"]),
        "p4": sum(r["P"] == 4 for r in multi["rows"]),
        "warnings": sum(sum(r["warnings"]) for r in multi["rows"]),
        "faults": sum(sum(r["faults"]) for r in multi["rows"]),
    }
    require(multi["summary"] == expected_summary, "multi calibration summary")
    return {"wins": wins, "p2_games": len(rows), "multi": expected_summary}


def dev_gates():
    gates = [
        arena.GateSpec("gain", "overall.gain", ">", 0),
        arena.GateSpec("gain-lower", "overall.lower", ">", 0),
    ]
    for role in ("baseline", "candidate"):
        for field in ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults"):
            gates.append(arena.GateSpec(f"{role}-{field}", f"overall.{role}.{field}", "==", 0))
    for family in sorted([*FAMILIES, "baseline"]):
        gates.append(arena.GateSpec(f"family-{family}-gain", f"family.{family}.gain", ">", 0))
        gates.append(arena.GateSpec(f"omit-{family}-lower", f"leave_family_out.{family}.lower", ">", 0))
    for seat in ("0", "1"):
        gates.append(arena.GateSpec(f"seat-{seat}-gain", f"seat.{seat}.gain", ">", 0))
    for label in ("p2s", "p2l"):
        gates.append(arena.GateSpec(f"stratum-{label}-gain", f"stratum.{label}.gain", ">", 0))
    return gates


def negative_controls(report, spec, gates):
    """Synthetic passing report, single-metric flips, and a zero-gain neutral."""
    passing = {}
    for gate in gates:
        node = passing
        *parents, key = gate.metric.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[key] = 1 if gate.op == ">" else 0
    require(arena.evaluate_gates(passing, gates)["verdict"] == "PASS",
            "broken passing control")
    cases = []
    for gate in gates:
        node = passing
        *parents, key = gate.metric.split(".")
        for part in parents:
            node = node[part]
        old = node[key]
        node[key] = 1 - old
        cases.append((gate.name, [gate.name], arena.evaluate_gates(passing, gates)))
        node[key] = old
    neutral = arena.paired_comparison(report["_base"], report["_base"], spec, **RESAMPLING)
    neutral["leave_family_out"] = arena.leave_family_out(
        report["_base"], report["_base"], spec, **RESAMPLING)
    neutral_eval = arena.evaluate_gates(neutral, gates)
    expected = [name for name, result in neutral_eval["gates"].items()
                if result["status"] != "PASS"]
    require("gain" in expected and neutral_eval["verdict"] == "FAIL",
            "zero-gain neutral control did not fail")
    cases.append(("identical", expected, neutral_eval))
    return arena.verify_negative_controls(cases)


def manifest_for(folder):
    seeds = SPLITS
    files = [*CONTROL_FILES, SOURCES["candidate"], SOURCES["baseline"],
             seeds, folder / "spec.json"]
    builds = {}
    for role in ("baseline", "candidate"):
        builds[role] = {
            "build": arena.compute_cpp_manifest(SOURCES[role], flags=arena.STRICT),
            "binary": sha(BINARIES[role]),
        }
    return {"builds": builds,
            "files": {rel(path): sha(path) for path in files}}


def _match_latency(times):
    first = [row[0] for row in times if row]
    later = [value for row in times for value in row[1:]]
    return {"games": len(times), "turn0_max_ms": max(first) if first else 0.0,
            "later_max_ms": max(later) if later else 0.0}


def development_report(folder, spec, raw_manifest, pins, calibration_hash):
    manifest_sha = digest(raw_manifest)
    matrices = {
        role: arena.load_verified_matrix(folder / f"{role}.csv", spec, manifest_sha)
        for role in ("baseline", "candidate")
    }
    args = matrices["baseline"], matrices["candidate"], spec
    report = arena.paired_comparison(*args, **RESAMPLING)
    report["leave_family_out"] = arena.leave_family_out(*args, **RESAMPLING)
    report["_base"] = matrices["baseline"]
    controls = negative_controls(report, spec, dev_gates())
    controls.pop("_base", None)
    del report["_base"]
    report["evaluation"] = arena.evaluate_gates(report, dev_gates())
    times = read(folder / "times.json")
    return serialize({
        "sealed": False,
        "manifest_sha256": manifest_sha,
        "inputs": pins,
        "calibration": calibration_hash,
        "files": {
            "baseline.csv": sha(folder / "baseline.csv"),
            "baseline.csv.sha256": sha(folder / "baseline.csv.sha256"),
            "candidate.csv": sha(folder / "candidate.csv"),
            "candidate.csv.sha256": sha(folder / "candidate.csv.sha256"),
            "spec.json": sha(folder / "spec.json"),
            "times.json": sha(folder / "times.json"),
        },
        "negative_controls": controls,
        "evaluation": report["evaluation"],
        "overall": report["overall"],
        "family": report["family"],
        "seat": report["seat"],
        "stratum": report["stratum"],
        "profile": report["profile"],
        "leave_family_out": report["leave_family_out"],
        "cohorts": report["cohorts"],
        "match_latency": _match_latency(times),
    })


def run_matrix(name, seeds, pins, *, force=False):
    require(name in ("development-01", "qualification-01"), "unknown matrix")
    folder = WORK / name
    if folder.exists():
        require(force, f"{name} already exists")
    folder.mkdir(parents=True, exist_ok=True)
    p2_seeds = [s for s in seeds if referee.params(s)[0] == 2]
    layouts = {f"L{i}": stratum(seed) for i, seed in enumerate(p2_seeds)}
    opponents = {"swarm": "swarm", "defend": "defend", "auction": "auction",
                 "baseline": "baseline"}
    spec_doc = {
        "layouts": layouts, "opponents": opponents, "profiles": ["wood2_p2"],
        "seats": [0, 1], "required_strata": sorted(set(layouts.values())),
        "required_families": sorted(set(opponents.values())),
        "metrics": {"exposed_turns": "count", "survived_horizon": "flag"},
    }
    (folder / "spec.json").write_text(json.dumps(spec_doc, indent=2) + "\n")
    manifest = manifest_for(folder)
    raw_manifest = json.dumps(manifest, sort_keys=True).encode()
    (folder / "manifest.json").write_bytes(raw_manifest)
    manifest_sha = digest(raw_manifest)
    spec = arena.MatrixSpec.load(folder / "spec.json", row_validator=valid_row)
    times = []
    for role in ("baseline", "candidate"):
        rows = []
        role_times = []
        for key in spec.keys():
            layout, seat, opponent, _, _ = key
            result = play_match(p2_seeds[int(layout[1:])], role, opponent, seat)
            us, them = result["scores"][seat], result["scores"][1 - seat]
            score = "1" if us > them else "0" if us < them else "0.5"
            rows.append(dict(
                zip(arena.KEY, key), turns=result["turns"], own_score=us, opp_score=them,
                score=score, cand_warnings=result["warnings"][seat],
                cand_faults=result["faults"][seat], opp_warnings=result["warnings"][1 - seat],
                opp_faults=result["faults"][1 - seat],
                exposed_turns=min(result["turns"], 30),
                survived_horizon=int(result["turns"] >= 30)))
            if role == "candidate":
                role_times.append([round(value, 4) for value in result["times"][seat]])
        arena.save_matrix_with_sidecar(folder / f"{role}.csv", rows, spec, manifest_sha)
        if role == "candidate":
            times = role_times
    require(manifest == manifest_for(folder), "inputs changed during matrix")
    (folder / "times.json").write_text(json.dumps(times) + "\n")
    calibration_hash = sha(WORK / "calibration.json")
    report = development_report(folder, spec, raw_manifest, pins, calibration_hash)
    save(folder / "report.json", report)
    return folder, report


def development(force=False):
    data, _ = verify_splits()
    pins = bindings()
    require((WORK / "calibration.json").is_file(), "calibration missing")
    folder, report = run_matrix("development-01", data["development-01"], pins, force=force)
    multi_seeds = [s for s in data["development-01"] if referee.params(s)[0] > 2]
    rows, summary = multiplayer_rows(multi_seeds, pins, include_candidate=True)
    require(summary["faults"] == 0 and summary["warnings"] == 0, "multiplayer dirty")
    require(summary["p2"] == 0 and summary["p3"] > 0 and summary["p4"] > 0,
            "multiplayer P3/P4 coverage")
    require(summary["won"] + summary["draw"] >= math.ceil(0.75 * summary["games"]),
            "multiplayer strength")
    multi_report = serialize({"inputs": pins, "rows": rows, "summary": summary})
    save(folder / "multiplayer.json", multi_report)
    require(report["evaluation"]["verdict"] == "PASS", "development gates not PASS")
    print("development-01", json.dumps({
        "verdict": report["evaluation"]["verdict"],
        "overall": report["overall"], "latency": report["match_latency"],
        "multiplayer": summary}, default=float, sort_keys=True))
    return report


def latency_scenarios():
    configs = [(2, 3, 4), (2, 5, 5), (2, 8, 6), (2, 11, 8),
               (3, 3, 4), (3, 6, 5), (3, 9, 7), (3, 11, 8),
               (4, 3, 5), (4, 5, 6), (4, 8, 7), (4, 11, 8)]
    grid = [(400, 500), (1200, 500), (2000, 500), (2800, 500),
            (400, 1300), (1200, 1300), (2000, 1300), (2800, 1300)]
    for index, (P, D, Z) in enumerate(configs):
        rng = random.Random(9000 + index)
        zones = grid[:Z]
        starts = [(rng.randrange(4000), rng.randrange(1800)) for _ in range(D)]
        game = referee.Game.from_observation(P, D, zones, [-1] * Z,
                                             [list(starts) for _ in range(P)])
        seat = index % P
        requests = []
        for turn in range(16):
            requests.append(game.geometry(seat) + game.turn_text() if turn == 0
                            else game.turn_text())
            orders = []
            for p in range(P):
                row = []
                for d in range(D):
                    zone = game.zones[(p + d + turn) % Z]
                    row.append((int(zone[0]), int(zone[1])))
                orders.append(row)
            game.step(orders)
        yield requests, D


def latency():
    pins = bindings()
    first, later = [], []
    sessions = turns = 0
    for requests, D in latency_scenarios():
        replies = interact(command(BINARIES["candidate"]), requests, lines=D,
                           first_timeout=1.0, turn_timeout=0.1, stderr_limit=0)
        for index, reply in enumerate(replies):
            contracts.validate_orders(reply.lines, D)
            (first if index == 0 else later).append(reply.elapsed_ms)
        sessions += 1
        turns += len(replies)
    later.sort()
    require(first and later, "empty latency suite")
    result = {
        "candidate_sha256": pins["candidate_source"],
        "binary_sha256": pins["candidate_binary"],
        "inputs": pins,
        "sessions": sessions,
        "turns": turns,
        "turn0_max_ms": max(first),
        "turn_p99_ms": later[math.ceil(99 * len(later) / 100) - 1],
        "turn_max_ms": later[-1],
        "limits": {"first_ms": 1000, "turn_ms": 100,
                   "target_p99_ms": 50, "target_max_ms": 100},
    }
    result["verdict"] = "PASS" if (
        result["turn0_max_ms"] < 1000 and result["turn_p99_ms"] < 50
        and result["turn_max_ms"] < 100) else "FAIL"
    save(WORK / "latency.json", result)
    print("latency", json.dumps({k: result[k] for k in (
        "verdict", "sessions", "turns", "turn0_max_ms", "turn_p99_ms", "turn_max_ms")}))
    require(result["verdict"] == "PASS", "latency gate failed")
    return result


def qualification(review_path):
    data, ledger = verify_splits()
    pins = bindings()
    review = read(review_path)
    require(review == {
        "reviewer": "glm-5.3-review", "verdict": "approved", "split": "qualification-01",
        "candidate_sha256": sha(SOURCES["candidate"]),
        "gates_sha256": sha(EXP / "gates.json"),
        "development_sha256": sha(WORK / "development-01/report.json"),
    }, "independent qualification review required")
    require(not list(WORK.glob("qualification-01*")), "qualification already spent")
    ledger.register("qualification-01", data["qualification-01"],
                    counts=COUNTS["qualification-01"], stratum=stratum)
    folder, report = run_matrix("qualification-01", data["qualification-01"], pins)
    multi_seeds = [s for s in data["qualification-01"] if referee.params(s)[0] > 2]
    rows, summary = multiplayer_rows(multi_seeds, pins, include_candidate=True)
    require(summary["faults"] == 0 and summary["warnings"] == 0, "multiplayer dirty")
    save(folder / "multiplayer.json", serialize({"inputs": pins, "rows": rows,
                                                 "summary": summary}))
    print("qualification-01", json.dumps({
        "verdict": report["evaluation"]["verdict"], "overall": report["overall"]},
        default=float, sort_keys=True))
    require(report["evaluation"]["verdict"] == "PASS", "qualification gates not PASS")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "splits", "calibration",
                                           "development", "latency", "qualification"])
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        print(json.dumps(build(), indent=2))
    elif args.action == "splits":
        prepare_splits()
        print("splits verified")
    elif args.action == "calibration":
        calibration()
    elif args.action == "development":
        development(force=args.force)
    elif args.action == "latency":
        latency()
    else:
        require(args.review is not None, "--review is required")
        qualification(args.review)


if __name__ == "__main__":
    main()
