"""One independent simulator process per map. Keep both seats and all rivals together."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from io import StringIO
import json
from pathlib import Path
import random
from statistics import mean
import subprocess

HERE = Path(__file__).resolve().parent
DEV = """ranked main react reserve space static roll unguarded dry dense plum lemon apple banana
preserve none late avoid deny keep wild space+roll react+unguarded static+none
preserve+keep none+roll dry+dense avoid+deny stuck once plain small greedy low medium high small+dry low+late""".split()
FIELDS = "seed seat policy opponent own other turn wood first last drops blocked longest idle failed planted mined denied shared apple".split()


def read_csv(data):
    rows = []
    for r in csv.DictReader(StringIO(data), fieldnames=FIELDS):
        row = {k: v if k in ("policy", "opponent") else int(v) for k, v in r.items()}
        row["points"] = float(row["own"] > row["other"]) + .5 * (row["own"] == row["other"])
        row["fruit"] = row["own"] - row["wood"]
        rows.append(row)
    return rows


def summary(rows):
    x = {k: round(mean(r[k] for r in rows), 5) for k in rows[0]
         if k not in ("seed", "seat", "policy", "opponent", "last")}
    x["wdl"] = [sum(r["points"] == p for r in rows) for p in (1, .5, 0)]
    x["interval"] = round(sum(r["last"] - r["first"] for r in rows) /
                          max(1, sum(max(0, r["drops"] - 1) for r in rows)), 4)
    return x


def report(rows, policies, seeds):
    rivals = ["base", "ranked", "fruit", "lumber", "clear", "mine"]
    expected = {(seed, side, policy, rival) for seed in seeds for side in range(2)
                for policy in policies for rival in rivals}
    assert len(rows) == len(expected) and expected == {
        (r["seed"], r["seat"], r["policy"], r["opponent"]) for r in rows}
    out = {}
    for p in policies:
        group = [r for r in rows if r["policy"] == p]
        out[p] = summary(group)
        print(p, *(out[p][k] for k in "points own other wood idle blocked failed planted mined apple".split()))
    if policies != ["ranked", "main"]:
        return out
    groups = {}
    for seat in (None, 0, 1):
        for opp in [None, *rivals]:
            sample = [r for r in rows if (seat is None or seat == r["seat"]) and
                      (opp is None or opp == r["opponent"])]
            scores = {p: mean(r["points"] for r in sample if r["policy"] == p) for p in policies}
            groups[f"{seat}/{opp}"] = [round(v, 6) for v in
                                      (scores["ranked"], scores["main"], scores["main"]-scores["ranked"])]
    deltas = [sum(r["points"] * (1 if r["policy"] == "main" else -1)
                  for r in rows if r["seed"] == seed) / 12 for seed in seeds]
    rng = random.Random(995)
    sims = sorted(sum(rng.choices(deltas, k=len(seeds))) / len(seeds) for _ in range(10000))
    out.update(groups=groups, gain=mean(deltas), ci=[sims[249], sims[9749]],
               negative_maps=sum(x < 0 for x in deltas))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("split", choices=["dev", "holdout"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--policies", nargs="+")
    args = parser.parse_args()
    seeds = list(map(int, (HERE / (args.split+".seeds")).read_text().split()))
    policies = args.policies or DEV
    if args.split == "holdout":
        assert not args.policies
        policies = ["ranked", "main"]
        subprocess.run(["sha256sum", "-c", "freeze.sha256"], cwd=HERE, check=True)
    def run(seed):
        return subprocess.check_output([args.binary, *policies], input=f"{seed}\n", text=True)
    with args.output.open("x") as f, ThreadPoolExecutor(8) as pool:
        for batch in pool.map(run, seeds):
            f.write(batch)
    result = report(read_csv(args.output.read_text()), policies, seeds)
    args.output.with_suffix(".json").write_text(json.dumps(result, indent=2)+"\n")
