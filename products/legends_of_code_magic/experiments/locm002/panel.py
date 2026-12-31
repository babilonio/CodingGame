"""Fresh LOCM-002 splits and paired complete-game measurements."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import secrets

from factory import arena
from factory.runner import digest
from ...adapter import RUNS, HERE, CANDIDATE
from ...arena.panel import require
from ...arena.replay_parity import options_seed
from ...arena_v2.referee import offers, old, card
from ...arena_v2.replay import INCUMBENT
from ...arena_v2.session import play

EXP = Path(__file__).resolve().parent
WORK = RUNS/"locm002"
BUILD = CANDIDATE.parent/"locm002"
SOURCES = {"baseline": RUNS/"releases/42161193.cpp", "candidate": EXP/"candidate.cpp",
           "sparring": EXP/"sparring.cpp"}
CAL, DEV, FULL, SEALED = "calibration-02", "development-02", "full-02", "qualification-02"
SIZES = {CAL: 40, DEV: 96, FULL: 96, SEALED: 192}
FAMILIES = ("rush", "control", "lookahead")
SPLITS = WORK/"splits.json"
LEDGER = WORK/"spent_splits.json"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return digest(path.read_bytes())


def save(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2, default=float)
        f.write("\n")


def mode(name):
    return "NORMAL" if name == FULL else "EASY"


def stratum(seed, name):
    choices = offers(old.streams(seed)[0], mode(name))
    guards = sum("G" in card(n).keys and n <= 116 for row in choices for n in row)
    return "dense" if guards >= (16 if name == FULL else 27) else "sparse"


def verify():
    data = read(SPLITS)
    excluded = [*range(10000), *sum(read(RUNS/"splits.json").values(), [])]
    excluded += [options_seed(read(p)["game_options"]) for p in
                 (RUNS/"submission-42161193").glob("[0-9]*.json")]
    require(set(data) == set(SIZES), "split names")
    expected = arena.SplitRegistry(bits=48).verify(data, excluded=excluded)
    drafts = set()
    for name, seeds in data.items():
        require(len(seeds) == SIZES[name] and
                sum(stratum(s, name) == "dense" for s in seeds) == len(seeds)//2, "balance")
        for s in seeds:
            choices = offers(old.streams(s)[0], mode(name))
            require(choices not in drafts, "duplicate layout")
            drafts.add(choices)
    ledger = arena.SplitRegistry(LEDGER, bits=48)
    require(all(expected[k] == v for k, v in ledger.entries.items()), "ledger")
    return data, ledger


def prepare():
    data = {}
    for name, size in SIZES.items():
        buckets = {"dense": [], "sparse": []}
        while any(len(b) < size//2 for b in buckets.values()):
            seed = secrets.randbits(47)
            bucket = buckets[stratum(seed, name)]
            if len(bucket) < size//2:
                bucket.append(seed)
        data[name] = sum(buckets.values(), [])
    save(SPLITS, data)
    verify()


def build():
    arena.check_source_size(SOURCES["candidate"])
    for name, path in SOURCES.items():
        arena.build_strict(path, BUILD/name)


def bindings():
    require(sha(SOURCES["baseline"]) == INCUMBENT, "release mismatch")
    pins = {}
    for name, path in SOURCES.items():
        manifest = arena.compute_cpp_manifest(path)["sha256"]
        pins[name] = sha(BUILD/name)
        pins[name+"_manifest"] = manifest
        require(read(BUILD/(name+".sha256")) == dict(manifest_sha256=manifest, sha256=pins[name]),
                "binary binding")
    for path in [SPLITS, EXP/"panel.py", HERE/"arena/referee.py", HERE/"arena_v2/cards.tsv",
                 *sorted((HERE/"arena_v2").glob("*.py"))]:
        pins[path.name] = sha(path)
    return pins


def cmd(name):
    if name in FAMILIES:
        return [BUILD/"sparring", str(FAMILIES.index(name))]
    return [BUILD/name]


def match(seed, name, a, b, seat):
    result = play(seed, mode(name), [cmd(a), cmd(b)][::1-2*seat])
    require(not any(result["faults"]), "process fault")
    for who, warnings in zip([a, b][::1-2*seat], result["warnings"]):
        require(not warnings or who == "baseline", f"{who} warning")
    return result


def calibrate():
    build()
    data, ledger = verify()
    ledger.register(CAL, data[CAL])
    rows = []
    for a, b in combinations(["baseline", *FAMILIES], 2):
        for seat in (0, 1):
            for seed in data[CAL]:
                result = match(seed, CAL, a, b, seat)
                rows.append([a, b, seat, seed, result["winner"] == seat,
                             result["faults"], result["warnings"]])
    save(WORK/"calibration.json", dict(rows=rows, inputs=bindings()))
    print(calibration(data[CAL]))


def calibration(seeds):
    raw = read(WORK/"calibration.json")
    require(raw["inputs"] == bindings(), "calibration inputs")
    pairs = list(combinations(["baseline", *FAMILIES], 2))
    rows = raw["rows"]
    require([r[:4] for r in rows] == [[a,b,i,s] for a,b in pairs for i in (0,1) for s in seeds],
            "calibration coverage")
    for a, b, seat, _, won, faults, warnings in rows:
        require(type(won) is bool and faults == [0,0] and not warnings[1-seat]
                and (a == "baseline" or not warnings[seat]), "calibration faults")
    wins = {a+" vs "+b: sum(r[4] for r in rows if r[:2] == [a,b]) for a,b in pairs}
    require(all(0 < n < 2*len(seeds) for n in wins.values()), "degenerate pairing")
    return dict(games=len(rows), wins=wins, baseline_skips=sum(sum(r[-1]) for r in rows))


def matrix(seeds, name):
    return arena.MatrixSpec(layouts={f"L{i}": stratum(s, name) for i,s in enumerate(seeds)},
                            opponents={k:k for k in FAMILIES}, profiles=[mode(name)],
                            required_strata=["dense", "sparse"])


def report(name, seeds, pins):
    spec = matrix(seeds, name)
    rows = {}
    for role in ("baseline", "candidate"):
        rows[role] = arena.load_verified_matrix(WORK/f"{name}.{role}.csv", spec,
                                                pins[role+"_manifest"])
        for r in rows[role]:
            require(61 <= r["turns"] <= 171 and r["own_score"] + r["opp_score"] == 1
                    and not (r["cand_faults"] or r["opp_faults"] or r["opp_warnings"])
                    and (role == "baseline" or not r["cand_warnings"]), "dirty matrix")
    args = rows["baseline"], rows["candidate"], spec
    result = arena.paired_comparison(*args)
    result["leave_family_out"] = arena.leave_family_out(*args)
    times = read(WORK/f"{name}.times.json")
    for ts, row in zip(times, rows["candidate"], strict=True):
        require(len(ts) == (row["turns"]+1-row["seat"])//2 and all(t > 0 for t in ts), "timings")
    later = sorted(t for ts in times for t in ts[1:])
    latency = dict(games=len(times), first_max_ms=max(ts[0] for ts in times),
                   p99_ms=later[(99*len(later)-1)//100], max_ms=later[-1])
    require(latency["first_max_ms"] < 500 and later[-1] < 75, "latency headroom")
    result["latency"] = latency
    result["inputs"] = pins
    result["files"] = {ext:sha(WORK/f"{name}.{ext}") for ext in
                       ("baseline.csv", "candidate.csv", "times.json")}
    result["calibration"] = sha(WORK/"calibration.json")
    ok = result["overall"]["lower"] > 0 and result["overall"]["candidate_score"] > 0.5
    ok &= all(group["gain"] >= 0 for axis in ("family","seat","stratum","leave_family_out")
              for group in result[axis].values())
    result["verdict"] = "PASS" if ok else "HOLD"
    return json.loads(json.dumps(result, default=float))


def audit(name):
    data, ledger = verify()
    require({CAL, name} <= set(ledger.entries), "missing spend")
    calibration(data[CAL])
    result = report(name, data[name], bindings())
    require(result == read(WORK/f"{name}.json") and result["verdict"] == "PASS", "matrix audit")
    return result


def run(name, review=None):
    require(name in (DEV, FULL, SEALED), "unknown matrix")
    if name == SEALED:
        require(review is not None, "missing independent review")
        from .audit import inspect
        inspect()
        approval = read(review)
        require(approval == dict(reviewer="kimi-3.1-pro-review", verdict="approved", split=SEALED,
                                 gates_sha256=sha(EXP/"gates.json"), candidate_sha256=sha(SOURCES["candidate"]),
                                 development_sha256=sha(WORK/f"{DEV}.json"), full_sha256=sha(WORK/f"{FULL}.json")),
                "independent qualification review required")
    data, ledger = verify()
    calibration(data[CAL])
    pins = bindings()
    seeds = data[name]
    spec = matrix(seeds, name)
    ledger.register(name, seeds)
    times = []
    for role in ("baseline", "candidate"):
        rows = []
        for key in spec.keys():
            layout, seat, opponent, _, _ = key
            result = match(seeds[int(layout[1:])], name, role, opponent, seat)
            won = int(result["winner"] == seat)
            rows.append(dict(zip(arena.KEY, key), score=str(won), own_score=won, opp_score=1-won,
                             turns=result["turns"], cand_warnings=result["warnings"][seat],
                             cand_faults=result["faults"][seat], opp_warnings=result["warnings"][1-seat],
                             opp_faults=result["faults"][1-seat]))
            if role == "candidate":
                times.append(result["times"][seat])
        arena.save_matrix_with_sidecar(WORK/f"{name}.{role}.csv", rows, spec, pins[role+"_manifest"])
    require(pins == bindings(), "changed inputs")
    save(WORK/f"{name}.times.json", times)
    result = report(name, seeds, pins)
    save(WORK/f"{name}.json", result)
    print(result["verdict"], result["overall"], result["latency"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "calibrate", DEV, FULL, SEALED])
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    elif args.action == "calibrate":
        calibrate()
    else:
        run(args.action, args.review)
