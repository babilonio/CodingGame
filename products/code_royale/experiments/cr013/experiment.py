"""CR-013 matched development run. No qualification or live entry points."""
import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / "cr012"
sys.path.insert(0, str(PREV))
import compare as c
import verify

BUILD = c.BUILD.parent / "cr013"
RUNS = c.RUNS.parent / "cr013"
EXTRA = dict.fromkeys(("mine_tower", "mine_other", "demolitions", "fresh_delay"), "count")


def substitute(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"unexpected instrumentation anchor {old}")
    return text.replace(old, new)


def prepare():
    # Keep frozen C++ inputs intact. Only observe events after the referee step.
    BUILD.mkdir(parents=True, exist_ok=True)
    adapter = (PREV / "adapter.hpp").read_text()
    adapter = adapter.replace('"../cr011/', f'"{c.OLD}/')
    adapter = substitute(adapter, '#include "candidate.cpp"', f'''#ifdef CR013_BASE
#include "{PREV}/candidate.cpp"
#else
#include "{HERE}/candidate.cpp"
#endif''')
    (BUILD / "adapter013.hpp").write_text(adapter)
    runner = (c.OLD / "w2/arena_runner.cpp").read_text()
    runner = substitute(runner, 'game.step(orders);', '''game.step(orders);
        events013.after(t, raid.turn, seat, prev_mines, game.telemetry.back(),
                        game.events[seat].demolished);''')
    (BUILD / "runner013.hpp").write_text(runner)


def play(mode, group, workers):
    spec = c.design(group, ("gold",))
    extended = replace(spec, metrics={**spec.metrics, **EXTRA})
    flags = (f"-I{BUILD}", f"-I{c.OLD}/w2")
    if mode == "joint":
        flags += ("-DCR013_BASE",)
    rows, manifest = c.play_bench(mode, group, extended, workers, HERE / "bench.cpp",
                                  flags, BUILD, RUNS)
    print(group, mode, len(rows), flush=True)
    return rows, manifest


def original(rows):
    return [{k:v for k,v in row.items() if k not in EXTRA} for row in rows]


def check_replay(rows, saved):
    if original(rows) != saved:
        raise ValueError("instrumentation changed historical games")


def effects(rows):
    out = c.diagnostics(rows)
    out["totals"].update({field: sum(r[field] for r in rows)
                          for field in ("mine_tower", "mine_other", "demolitions")})
    raids = [r for r in rows if r["raid_turn"]]
    hits = [r for r in raids if r["fresh_delay"]]
    if any(r["fresh_delay"] and (not r["raid_turn"] or
           r["fresh_delay"] > r["turns"] - r["raid_turn"] + 1) for r in rows):
        raise ValueError("Knight damage outside observation window")
    out.update(fresh_hits_40=sum(r["fresh_delay"] <= 40 for r in hits),
               fresh_hits_any=len(hits), mean_delay_among_hits=c.mean(hits, "fresh_delay"))
    turns = sum(r["turns"] for r in rows)
    out["knight_damage_per_100_turns"] = round(100*out["totals"]["k_damage"]/turns, 6)
    return out


def pooled(pairs):
    """Secondary summary across opponents on the same maps, with equal game weights."""
    layouts = {}
    seen = set()
    for b, t in pairs:
        key = (b["layout_id"], b["seat"], b["opponent"])
        if key in seen or key != (t["layout_id"], t["seat"], t["opponent"]):
            raise ValueError("unmatched or repeated game")
        seen.add(key)
        layouts.setdefault(key[0], []).append(float(t["score"])-float(b["score"]))
    if len(layouts) != 96 or any(len(v) != 24 for v in layouts.values()):
        raise ValueError("incomplete layout")
    values = [sum(v)/24 for v in layouts.values()]
    rng = random.Random(12013)
    draws = sorted(sum(rng.choices(values, k=96))/96 for _ in range(10000))
    return dict(exploratory=True, games=len(seen), gain=round(sum(values)/96, 6),
                lower=round(draws[250], 6), upper=round(draws[-251], 6),
                improved_layouts=sum(x > 0 for x in values),
                unchanged_layouts=values.count(0), worse_layouts=sum(x < 0 for x in values))


def report(group, workers):
    spec = c.design(group, ("gold",))
    prior = json.loads((PREV / f"{group}_gold.json").read_text())
    sha = c.digest(HERE / "candidate.cpp")
    checks = json.loads((HERE / "verification.json").read_text())
    if checks["checks"] != "PASS" or checks["sha256"] != sha:
        raise ValueError("verify the candidate before reporting")
    if prior["source_sha256"] != c.digest(PREV / "candidate.cpp"):
        raise ValueError("CR-012 control changed")
    # Manifests include paths relative to the experiment working directory.
    os.chdir(PREV)
    try:
        frozen, manifests = {}, {}
        for mode in ("r11", "joint"):
            frozen[mode], manifests[mode] = c.play(mode, group, spec, workers)
            if c.diagnostics(frozen[mode]) != {k:v for k,v in prior["policies"][mode].items()
                                               if k != "by_raid"}:
                raise ValueError(f"{mode} results differ from the frozen report")
    finally:
        os.chdir(HERE)
    base, manifests["instrumented"] = play("joint", group, workers)
    check_replay(base, frozen["joint"])
    trial, manifests["protected"] = play("protected", group, workers)
    result = dict(stage="development", group=group, profile="gold", replay_matches=len(base),
                  sha256=sha, control_sha256=prior["source_sha256"], manifests=manifests,
                  split_sha256=c.digest(c.arena.DEV_SEEDS), r11_sha256=c.digest(c.REFERENCE),
                  joint=effects(base), protected=effects(trial))
    for mode, control in frozen.items():
        stats = c.comparison(control, original(trial), spec)
        result["vs_"+mode] = stats
        print(group, mode, stats["overall"], flush=True)
    if sha != c.digest(HERE / "candidate.cpp"):
        raise ValueError("candidate changed during run")
    (HERE / f"{group}_gold.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    return list(zip(base, trial, strict=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["verify", "joint", "protected", "report"])
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.workers <= 96:
        parser.error("use 1 to 96 workers")
    os.chdir(HERE)
    prepare()
    if args.action == "verify":
        verify.run(HERE, BUILD, BUILD / "adapter013.hpp")
    elif args.action in ("joint", "protected"):
        for group in ("focus", "transfer"):
            play(args.action, group, args.workers)
    else:
        pairs = []
        for group in ("focus", "transfer"):
            pairs.extend(report(group, args.workers))
        (HERE / "pooled_gold.json").write_text(json.dumps(pooled(pairs), indent=2)+"\n")
