"""Run from the root with PYTHONPATH=. after building the arena."""
import itertools
from math import ceil
import subprocess
from build import HERE, OUT, CXX
from factory.interactive import interact
from products.code_royale.adapter import check_action
from products.code_royale.scenarios import MAP, probes
from splits import config


def session(seed, seat, policy):
    dump = subprocess.check_output([OUT / "arena", "dump"],
                                   input=f"{seed} {seat} empress {policy} live-Gold\n", text=True)
    stream = iter(dump.splitlines(keepends=True))
    count = next(stream)
    geometry = count + "".join(itertools.islice(stream, int(count)))
    turns, expected = [], []
    for line in stream:
        sites = "".join(itertools.islice(stream, int(count)))
        size = next(stream)
        units = "".join(itertools.islice(stream, int(size)))
        turns.append(line + sites + size + units)
        expected.append([next(stream).strip(), next(stream).strip()])
    return geometry, turns, expected


def run(policy, geometry, turns, expected=None):
    timings = []
    for _ in range(2 if policy == "candidate" else 1):
        replies = interact([OUT / policy], [geometry + turns[0], *turns[1:]], lines=2,
                           first_timeout=1.0, turn_timeout=0.05)
        for turn, reply in zip(turns, replies):
            check_action(reply.lines, turn, geometry)
        actual = [r.lines for r in replies]
        if expected is not None and actual != expected:
            raise ValueError(f"{policy} protocol mismatch")
        expected = actual
        timings.append([r.elapsed_ms for r in replies])
    return timings


def distribution(values):
    values.sort()
    return dict(n=len(values), **{f"p{p}": round(values[ceil(len(values) * p / 100) - 1], 4)
                                 for p in (50, 95, 99, 100)})


if __name__ == "__main__":
    cfg = config()
    for name in cfg["controls"]:
        source = (HERE.parent / "cr007/candidate.cpp") if name == "cr007" else (HERE.parents[1] / "releases" / f"{name}.cpp")
        subprocess.run([*CXX, source, "-o", OUT / name], check=True)
        print(name, sum(len(run(name, *session(seed, seat, name))[0])
                        for seed in cfg["dev"][:4] for seat in (0, 1)))
    timings = []
    for seed, seat in itertools.product(cfg["dev"], cfg["seats"]):
        timings += run("candidate", *session(seed, seat, "candidate"))
    timings += run("candidate", MAP, list(probes(10000, 995)))
    first = distribution([r[0] for r in timings])
    later = distribution([x for r in timings for x in r[1:]])
    print("first", first, "later", later)
    assert first["p100"] < 1000 and later["p100"] < 20 and later["p99"] < 10
