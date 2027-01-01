"""Run the frozen WW-010 pool plan."""
import json
from pathlib import Path

from ..pool_eval import BUILD, ROOT, build, clearly_better, freeze_plan, plan_digest, series
from factory.runner import digest, save_report

HERE = Path(__file__).resolve().parent
PLAN_PATH = HERE / "plan.json"
SOURCES = {
    "ww002": ROOT / "products/wondev_woman/experiments/ww002/candidate.cpp",
    "ww008": ROOT / "products/wondev_woman/experiments/ww008/candidate.cpp",
    "ww010": HERE / "candidate.cpp",
}


def run():
    plan = json.loads(PLAN_PATH.read_text())
    digest_plan = freeze_plan(PLAN_PATH, plan)
    print("Frozen plan", digest_plan, flush=True)
    for name, expected in plan["sha256"].items():
        actual = digest(SOURCES[name].read_bytes())
        if actual != expected:
            raise RuntimeError(f"{name} digest {actual} != frozen {expected}")
    bins = {name: build(name, path) for name, path in SOURCES.items()}
    seeds = list(range(plan["seed_start"], plan["seed_end"] + 1))
    report = {
        "kind": "wondev-pool-eval",
        "plan": plan,
        "plan_sha256": plan_digest(plan),
        "series": {},
    }
    opponents = {
        "greedy": "greedy",
        "boss": "boss",
        "ww002": bins["ww002"],
        "ww008": bins["ww008"],
    }
    for name, opp in opponents.items():
        print("==", name, flush=True)
        report["series"][name] = series(bins["ww010"], opp, seeds, eval_nodes=plan["eval_nodes"])
        row = report["series"][name]
        print(f"{name}: {row['wins']}W {row['losses']}L {row['draws']}D "
              f"mean={row['mean_points']:.3f} ci95={row['ci95']} faults={row['faults']}",
              flush=True)
    report["clearly_better_than_ww008"] = clearly_better(report["series"]["ww008"])
    report["clearly_better_than_ww002"] = clearly_better(report["series"]["ww002"])
    path = save_report(ROOT / "runs" / "wondev_woman", "ww010-pool", report)
    print("Report", path)
    return report


if __name__ == "__main__":
    run()
