"""Run the frozen WW-008 paired plan against WW-002, WW-001 and greedy."""
import json
from pathlib import Path

from ..local_paired import freeze_plan, run_plan

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PLAN_PATH = HERE / "plan.json"
SOURCES = {
    "ww001": ROOT / "products/wondev_woman/experiments/ww001/candidate.cpp",
    "ww002": ROOT / "products/wondev_woman/experiments/ww002/candidate.cpp",
    "ww008": HERE / "candidate.cpp",
}


def run():
    plan = json.loads(PLAN_PATH.read_text())
    digest = freeze_plan(PLAN_PATH, plan)
    print("Frozen plan", digest, flush=True)
    return run_plan(plan, SOURCES, report_name="ww008-paired")


if __name__ == "__main__":
    run()
