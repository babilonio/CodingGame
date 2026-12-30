"""Round-robin, mirrored starts. Each family must score 20–95% vs baseline."""
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import json
from factory import arena
from factory.runner import digest
from ..adapter import HERE, RUNS, CANDIDATE, SOURCE
from .matches import match
from .splits import reserve

BUILD = CANDIDATE.parent
PANEL = HERE/"arena/panel.cpp"
FAMILIES = ("drift", "ram", "rollout")


def programs():
    panel = arena.build_strict(PANEL, BUILD/"panel")
    return {"baseline":[arena.build_strict(SOURCE, BUILD/"baseline")],
            **{name:[panel, name] for name in FAMILIES}}


def play(item):
    seed, a, b, seat, cmds = item
    race, counters = match(seed, cmds)
    if any(w or f for w, f in counters):
        raise ValueError("Unclean game")
    return a, b, seat, .5 + .5*(race.scores[seat]-race.scores[1-seat])


def run(name):
    bots = programs()
    seeds = reserve(name, 6)
    games = [(seed, a, b, seat, [bots[a], bots[b]][::1-2*seat])
             for a, b in combinations(bots, 2) for seed in seeds for seat in (0,1)]
    with ProcessPoolExecutor(5) as pool:
        rows = list(pool.map(play, games))
    rates = {}
    ok = True
    for a,b in combinations(bots, 2):
        seats = [sum(v for x,y,s,v in rows if (x,y,s)==(a,b,i))/len(seeds) for i in (0,1)]
        rates[a+"-"+b] = seats
        if a == "baseline":
            ok &= .20 <= 1-sum(seats)/2 <= .95 and all(0 < v < 1 for v in seats)
    report = dict(games=len(games), rates=rates, warnings=0, faults=0,
                  verdict="PASS" if ok else "HOLD",
                  binaries={k:digest(v[0].read_bytes()) for k,v in bots.items()})
    (RUNS/name/"results.json").write_text(json.dumps(rows))
    (RUNS/name/"calibration.json").write_text(json.dumps(report,indent=2))
    print(report)
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--number", type=int, default=1)
    number = parser.parse_args().number
    run("calibration" if number == 1 else f"calibration-{number:02d}")
