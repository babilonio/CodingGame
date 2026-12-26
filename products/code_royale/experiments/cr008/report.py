"""Paired whole-layout inference. Reads completed matches and never invokes the arena."""
import csv
from collections import defaultdict
import itertools
import json
from pathlib import Path
import random
from statistics import mean
import sys

HERE = Path(__file__).resolve().parent
from splits import config
CFG = config()


def matches(path, split):
    expected = set(itertools.product(CFG[split], CFG["seats"], CFG["opponents"]))
    models = defaultdict(lambda: defaultdict(dict))
    with path.open() as stream:
        for record in csv.DictReader(stream):
            model, policy = record.pop("model"), record.pop("policy")
            name = record.pop("opponent")
            row = {k: float(v) if k == "score" else int(v) for k, v in record.items()}
            key = row["seed"], row["seat"], name
            assert key not in models[model][policy]
            models[model][policy][key] = row
    assert set(models) == ({"live-Gold", "pinned"} if split == "holdout" else {"live-Gold"})
    for policies in models.values():
        for fixtures in policies.values():
            assert set(fixtures) == expected
        if split == "holdout":
            assert set(policies) == {*CFG["controls"], "candidate"}
    return models


def stats(fixtures):
    rows = list(fixtures.values())

    def avg(field, group=rows):
        return round(mean(r[field] for r in group), 6)

    def summary(group):
        scores = [r["score"] for r in group]
        return dict(wdl=[scores.count(s) for s in (1, 0.5, 0)], score=avg("score", group))

    data = summary(rows)
    for k in ("early", "late", "warnings", "oppWarn"):
        data[k] = sum(r[k] for r in rows)
    data["faults"] = sum(r["own"] < 0 for r in rows)
    data["opponent_faults"] = sum(r["enemy"] < 0 for r in rows)
    data["own_hp"] = avg("own")
    data["enemy_hp"] = avg("enemy")
    for k in "drought attempted bought spawned hits paid denied waits K A G".split():
        data[k] = avg(k)
    endings = [r["own"] - r["enemy"] for r in rows if min(r["own"], r["enemy"]) > 0]
    data["hp_endings"] = len(endings)
    data["mean_margin"] = round(mean(endings), 4) if endings else None
    data["close_losses"] = sum(-3 <= d < 0 for d in endings)
    collapsed = [r for r in rows if r["collapse"] >= 0]
    data["collapse"] = len(collapsed)
    data["recovered"] = sum(0 <= r["recovery"] <= 30 for r in collapsed)
    data["censored"] = sum(r["recovery"] < 0 and r["turns"] - r["collapse"] < 30 for r in collapsed)
    groups = defaultdict(list)
    for (_, seat, opp), r in fixtures.items():
        groups[opp].append(r)
        groups["seat" + str(seat)].append(r)
        groups["low" if r["hp"] <= 45 else "middle" if r["hp"] <= 70 else "high"].append(r)
    data["groups"] = {name: summary(group) for name, group in groups.items()}
    return data


def comparison(name, ours, other, a, b):
    effects = defaultdict(list)
    for key in ours:
        effects[key[0]].append(ours[key]["score"] - other[key]["score"])
    values = [mean(effects[s]) for s in CFG["holdout"]]
    rng = random.Random(800996)
    draws = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(10000))
    gaps = {k: a["groups"][k]["score"] - b["groups"][k]["score"]
            for k in [*CFG["opponents"], "low", "middle", "high", "seat0", "seat1"]}
    worst = min(gaps, key=gaps.get)
    early = (a["early"] - b["early"]) / len(ours)
    clean = not (a["faults"] or a["warnings"] or a["opponent_faults"] or a["oppWarn"])
    h2h = a["groups"][name]["score"] if name in a["groups"] else None
    enemy_hp_delta = round(a["enemy_hp"] - b["enemy_hp"], 6)
    if name == "cr007":
        passes = (draws[249] > 0.0 and h2h is not None and h2h > 0.55 and
                  a["enemy_hp"] < b["enemy_hp"] and clean)
    else:
        min_ci = 0.05 if name == "42109365" else 0.03
        h2h_ok = (h2h > 0.55) if h2h is not None else True
        passes = (draws[249] >= min_ci and h2h_ok and early <= 0 and
                  a["late"] <= b["late"] and gaps[worst] >= -0.02 and clean)
    return dict(gain=mean(values), ci=[draws[249], draws[9749]], early=early,
                h2h=h2h, enemy_hp_delta=enemy_hp_delta,
                worst=worst, gap=gaps[worst], passes=passes)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.stem == "holdout":
        results = {}
        for model, policies in matches(path, "holdout").items():
            data = {n: stats(games) for n, games in policies.items()}
            data["comparison"] = {
                n: comparison(n, policies["candidate"], policies[n], data["candidate"], data[n])
                for n in CFG["controls"]
            }
            results[model] = data
        print(json.dumps(results, indent=2))
    else:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        fields = "score own_hp enemy_hp early late collapse recovered warnings faults drought bought spawned hits paid denied waits K A G".split()
        groups = [*CFG["opponents"], "low", "middle", "high", "seat0", "seat1"]
        writer.writerow(["policy", *fields, *groups])
        for name, fixtures in matches(path, "dev")["live-Gold"].items():
            d = stats(fixtures)
            writer.writerow([name, *(d[k] for k in fields), *(d["groups"][k]["score"] for k in groups)])
