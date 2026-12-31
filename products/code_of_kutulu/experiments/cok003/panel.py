"""Full-rules match driver. Compiled bots get only their seat's stdin."""

import argparse
import json
import subprocess
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack

from factory import arena
from factory.runner import digest

from ...adapter import _battle_action
from . import splits
from .fixtures import BUILD, HERE, ROOT, WORK, config, rows, setup

BASE = HERE.parent / "cok002/candidate.cpp"
CAND = HERE / "candidate.cpp"
FAMILIES = ("incumbent", "camper", "trapper", "endurance", "kiter", "rusher")
METRICS = ("slash", "wander", "shelter", "heal", "plan", "light", "yell")
ROLES = ("baseline", "candidate")
STRATA = ("shelter", "bare")
SAMPLING = {"resamples": 4000, "rng_seed": 91}


def build():
    if (
        digest(BASE.read_bytes())
        != "0d8db800a54a65ad9029023211167262dfe2470dca2a3656efb53c605f413074"
    ):
        raise ValueError("Incumbent drift")
    arena.check_source_size(CAND)
    for name, src in (
        ("baseline", BASE),
        ("candidate", CAND),
        ("referee", HERE / "referee.cpp"),
    ):
        arena.build_strict(src, BUILD / name)


def geometry(seed, wood=False):
    return setup(seed, wood).rsplit(" ", 1)[0].replace("S", ".") + "\n"


def request(entities, seat):
    explorers = [x for x in entities if x.startswith("EXPLORER")]
    others = [x for x in entities if not x.startswith("EXPLORER")]
    explorers.sort(key=lambda x: (int(x.split()[1]) - seat) % 4)
    if not explorers[0].startswith(f"EXPLORER {seat} "):
        raise ValueError("dead seat")
    return str(len(entities)) + "\n" + "\n".join(explorers + others) + "\n"


def validate(lines, _):
    if len(lines) != 1:
        raise ValueError("multiline")
    return bool(_battle_action(lines[0]))


def task(args):
    role, key, seed = args
    seat, field = key[1:3]
    counts = Counter()
    common = geometry(seed)
    with (
        subprocess.Popen(
            [BUILD / "referee"],
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as ref,
        ExitStack() as stack,
    ):

        def send(text):
            ref.stdin.write(text)
            ref.stdin.flush()

        def line():
            row = ref.stdout.readline()
            if not row:
                raise ValueError("referee EOF")
            return row.strip()

        def entities():
            return list(iter(line, "."))

        send(setup(seed))
        state = entities()
        bots = {}
        for i in range(4):
            if i == seat or field == "incumbent":
                bots[i] = stack.enter_context(
                    arena.strict_bot_session(
                        [BUILD / (role if i == seat else "baseline")],
                        validator=validate,
                    )
                )
        for t in range(201):
            moves = []
            for x in state:
                if not x.startswith("EXPLORER"):
                    continue
                i = int(x.split()[1])
                if i in bots:
                    act = bots[i][0](t, ("" if t else common) + request(state, i))[0]
                    if i == seat:
                        counts[act.split()[0].lower()] += 1
                else:
                    act = "@" + field
                moves.append(act)
            send("\n".join(moves) + "\n")
            for i in range(4):
                event = line().split()
                if event[0] != "@" + str(i) or event[-2:] != ["0", "0"]:
                    raise ValueError(("invalid action", role, key, t, i, event))
                if i == seat:
                    for k, v in zip(("heal", "shelter", "slash", "wander"), event[1:5]):
                        counts[k] += int(v)
            state = entities()
            if not any(x.startswith("EXPLORER") for x in state):
                break
        final = line()
        if not final.startswith("="):
            raise ValueError("missing final scores")
        scores = list(map(int, final[1:].split()))
        ref.stdin.close()
        if ref.wait(timeout=2):
            raise ValueError("referee failure")
    warnings = faults = 0
    for i, (_, monitor) in bots.items():
        w, f = monitor.counters(monitor.replies)
        if i == seat:
            cw, cf = w, f
        else:
            warnings += w
            faults += f
    own = scores.pop(seat)
    rival = max(scores)
    return dict(
        zip(arena.KEY, key),
        score="1" if own > rival else "0.5" if own == rival else "0",
        turns=t + 1,
        own_score=own,
        opp_score=rival,
        cand_warnings=cw,
        cand_faults=cf,
        opp_warnings=warnings,
        opp_faults=faults,
        **{k: counts[k] for k in METRICS},
    )


def spec(seeds):
    layouts = {
        f"L{i}": "shelter" if "U" in "".join(rows(config(x)[0])) else "bare"
        for i, x in enumerate(seeds)
    }
    return arena.MatrixSpec(
        layouts,
        {f: f for f in FAMILIES},
        ("full",),
        seats=(0, 1, 2, 3),
        metrics={k: "count" for k in METRICS},
    )


def gates():
    result = [
        arena.GateSpec("gain", "overall.gain", ">=", "0.125"),
        arena.GateSpec("lower", "overall.lower", ">", 0),
    ]
    for role in ROLES:
        for field in ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults"):
            result.append(
                arena.GateSpec(role + "-" + field, f"overall.{role}.{field}", "==", 0)
            )
    for axis, keys in [
        ("seat", range(4)),
        ("family", FAMILIES),
        ("stratum", STRATA),
        ("leave_family_out", FAMILIES),
    ]:
        for key in keys:
            for metric in ("gain", "lower"):
                result.append(
                    arena.GateSpec(
                        f"{axis}-{key}-{metric}", f"{axis}.{key}.{metric}", ">", 0
                    )
                )
    return result


def manifest(name):
    files = [
        BASE,
        CAND,
        HERE / "referee.cpp",
        HERE / "rivals.hpp",
        HERE / "fixtures.py",
        HERE / "panel.py",
        HERE / "splits.py",
        HERE.parents[1] / "adapter.py",
        splits.SPLITS,
        BUILD / "referee",
        BUILD / "candidate",
        BUILD / "baseline",
    ]
    return {
        "split": name,
        "reservation": splits.read(splits.RESERVED)[name]["raw_sha256"],
        "files": {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in files},
    }


def evaluate(folder, seeds):
    design = spec(seeds)
    frozen = folder / "manifest.json"
    if seeds != splits.read(splits.SPLITS)[folder.name] or splits.read(
        frozen
    ) != manifest(folder.name):
        raise ValueError("manifest drift")
    sha = digest(frozen.read_bytes())
    pair = [
        arena.load_verified_matrix(folder / (role + ".csv"), design, sha)
        for role in ROLES
    ]
    report = arena.paired_comparison(*pair, design, **SAMPLING)
    report["leave_family_out"] = arena.leave_family_out(*pair, design, **SAMPLING)
    report["evaluation"] = arena.evaluate_gates(report, gates())
    report["manifest_sha256"] = sha
    report["verdict"] = report["evaluation"]["verdict"]
    report["split"] = folder.name
    report["outcomes"] = {
        role: dict(Counter(x["score"] for x in table))
        for role, table in zip(ROLES, pair)
    }
    return report


def run(name):
    build()
    seeds = splits.spend(name)
    folder = WORK / name
    folder.mkdir(exist_ok=True)
    frozen = folder / "manifest.json"
    splits.save(frozen, manifest(name))
    sha = digest(frozen.read_bytes())
    design = spec(seeds)
    tasks = [
        (role, key, seeds[int(key[0][1:])])
        for key in list(design.keys())
        for role in ROLES
    ]
    with ProcessPoolExecutor(5) as pool:
        results = list(pool.map(task, tasks, chunksize=4))
    for i, role in enumerate(ROLES):
        arena.save_matrix_with_sidecar(
            folder / (role + ".csv"), results[i::2], design, sha
        )
    report = evaluate(folder, seeds)
    splits.save(folder / "report.json", report)
    print(json.dumps(report["overall"], default=str))
    print(
        report["verdict"],
        [k for k, v in report["evaluation"]["gates"].items() if v["status"] != "PASS"],
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=(splits.CAL, splits.DEV))
    name = parser.parse_args().split
    report = run(name)
    if name == splits.DEV and report["verdict"] != "PASS":
        raise SystemExit(1)
