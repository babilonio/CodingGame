"""Offline WW-002 evaluation against the greedy baseline and WW-001."""
import json
from pathlib import Path
import subprocess

from factory.runner import digest, save_report

from ...arena.session import play

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BUILD = ROOT / "build" / "wondev_woman"
RUNS = ROOT / "runs" / "wondev_woman"
FLAGS = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic"]

CANDIDATES = {
    "baseline": ROOT / "products/wondev_woman/bot.cpp",
    "ww001": ROOT / "products/wondev_woman/experiments/ww001/candidate.cpp",
    "ww002": HERE / "candidate.cpp",
}


def build(name):
    BUILD.mkdir(parents=True, exist_ok=True)
    binary = BUILD / name
    subprocess.run([*FLAGS, str(CANDIDATES[name]), "-o", str(binary)], check=True)
    return binary


def series(candidate, opponent, seeds, league):
    wins = losses = draws = faults = 0
    first, later = [], []
    games = []
    for seed in seeds:
        for seat in (0, 1):
            other = None if opponent is None else str(opponent)
            cmds = [str(candidate), other] if seat == 0 else [other, str(candidate)]
            result = play(seed, cmds, league=league)
            mine, other = result["scores"][seat], result["scores"][1 - seat]
            wins += mine > other
            losses += mine < other
            draws += mine == other
            faults += sum(result["faults"])
            times = result["times"][seat]
            if times:
                first.append(times[0])
                later.extend(times[1:])
            games.append(dict(seed=seed, seat=seat, scores=result["scores"],
                              faults=result["faults"], plies=result["plies"]))
    later_sorted = sorted(later)
    return dict(
        wins=wins, losses=losses, draws=draws, faults=faults, games=len(games),
        first_max_ms=round(max(first), 3) if first else None,
        later_max_ms=round(max(later), 3) if later else None,
        later_p99_ms=round(later_sorted[max(0, int(0.99 * (len(later_sorted) - 1)))], 3) if later_sorted else None,
        results=games,
    )


def better(challenger, incumbent):
    """A challenger wins the factory comparison only with more wins and no extra faults."""
    return (challenger["faults"] == 0 and incumbent["faults"] == 0
            and challenger["wins"] > incumbent["wins"]
            and challenger["losses"] <= incumbent["losses"])


def run(seeds=range(16), leagues=("gold",)):
    bins = {name: build(name) for name in CANDIDATES}
    report = {
        "kind": "ww002-evaluate",
        "candidate_sha256": digest(CANDIDATES["ww002"].read_bytes()),
        "ww001_sha256": digest(CANDIDATES["ww001"].read_bytes()),
        "series": {},
    }
    for league in leagues:
        report["series"][f"ww002_vs_baseline_{league}"] = series(bins["ww002"], None, seeds, league)
        report["series"][f"ww001_vs_baseline_{league}"] = series(bins["ww001"], None, seeds, league)
        report["series"][f"ww002_vs_ww001_{league}"] = series(bins["ww002"], bins["ww001"], seeds, league)
    gold = report["series"]["ww002_vs_baseline_gold"]
    report["verdict"] = "PASS" if (
        gold["faults"] == 0
        and gold["wins"] > gold["losses"]
        and (gold["later_max_ms"] or 0) < 50
        and (gold["first_max_ms"] or 0) < 1000
    ) else "FAIL"
    head = report["series"]["ww002_vs_ww001_gold"]
    report["vs_ww001"] = "ahead" if head["wins"] > head["losses"] else "behind" if head["wins"] < head["losses"] else "tied"
    RUNS.mkdir(parents=True, exist_ok=True)
    path = save_report(RUNS, "ww002-evaluate", report)
    print(json.dumps({k: v for k, v in report.items() if k != "series"}, indent=2))
    for name, row in report["series"].items():
        print(f"{name}: {row['wins']}W {row['losses']}L {row['draws']}D faults={row['faults']} "
              f"first_max={row['first_max_ms']} later_max={row['later_max_ms']} later_p99={row['later_p99_ms']}")
    print("Report", path)
    return report


if __name__ == "__main__":
    run()
