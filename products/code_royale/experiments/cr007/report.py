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
        return dict(wdl=[scores.count(s) for s in (1, .5, 0)], score=avg("score", group))

    data = summary(rows)
    for k in ("early", "late", "warnings", "oppWarn"):
        data[k] = sum(r[k] for r in rows)
    data["faults"] = sum(r["own"] < 0 for r in rows)
    data["opponent_faults"] or a["oppWarn"] = sum(r["enemy"] < 0 for r in rows)
    for k in "drought attempted bought spawned hits paid denied waits K A G".split():
        data[k] = avg(k)
    endings = [r["own"]-r["enemy"] for r in rows if min(r["own"], r["enemy"]) > 0]
    data["hp_endings"] = len(endings)
    data["mean_margin"] = round(mean(endings), 4) if endings else None
    data["close_losses"] = sum(-3 <= d < 0 for d in endings)
    collapsed = [r for r in rows if r["collapse"] >= 0]
    data["collapse"] = len(collapsed)
    data["recovered"] = sum(0 <= r["recovery"] <= 30 for r in collapsed)
    data["censored"] = sum(r["recovery"] < 0 and r["turns"]-r["collapse"] < 30 for r in collapsed)
    groups = defaultdict(list)
    for (_, seat, opp), r in fixtures.items():
        groups[opp].append(r)
        groups["seat"+str(seat)].append(r)
        groups["low" if r["hp"] <= 45 else "middle" if r["hp"] <= 70 else "high"].append(r)
    data["groups"] = {name: summary(group) for name, group in groups.items()}
    return data


def comparison(ours, other, a, b):
    effects = defaultdict(list)
    for key in ours:
        effects[key[0]].append(ours[key]["score"]-other[key]["score"])
    values = [mean(effects[s]) for s in CFG["holdout"]]
    rng = random.Random(700996)
    draws = sorted(sum(rng.choices(values, k=len(values)))/len(values) for _ in range(10000))
    gaps = {k: a["groups"][k]["score"]-b["groups"][k]["score"]
            for k in [*CFG["opponents"], "low", "middle", "high", "seat0", "seat1"]}
    worst = min(gaps, key=gaps.get)
    early = (a["early"]-b["early"])/len(ours)
    return dict(gain=mean(values), ci=[draws[249], draws[9749]], early=early,
                worst=worst, gap=gaps[worst],
                passes=draws[249] >= .03 and early <= 0 and a["late"] <= b["late"] and gaps[worst] >= -.02
                and not (a["faults"] or a["warnings"] or a["opponent_faults"] or a["oppWarn"]))


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.stem == "holdout":
        results = {}
        for model, policies in matches(path, "holdout").items():
            data = {n: stats(games) for n, games in policies.items()}
            data["comparison"] = {n: comparison(policies["candidate"], policies[n], data["candidate"], data[n])
                                  for n in CFG["controls"]}
            results[model] = data
        print(json.dumps(results, indent=2))
    else:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        fields = "score early late collapse recovered warnings faults drought bought spawned hits paid denied waits K A G".split()
        groups = [*CFG["opponents"], "low", "middle", "high", "seat0", "seat1"]
        writer.writerow(["policy", *fields, *groups])
        for name, fixtures in matches(path, "dev")["live-Gold"].items():
            d = stats(fixtures)
            writer.writerow([name, *(d[k] for k in fields), *(d["groups"][k]["score"] for k in groups)])
