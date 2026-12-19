"""Summarize Code Royale paired replay evidence (scores, early deaths, orders)."""

import json
from pathlib import Path
import sys

from factory import paired
from .. import adapter


def game_metrics(report_path):
    report = json.loads(Path(report_path).read_bytes())
    response = report.get("response") or {}
    log = response.get("log")
    if not log or "summary" not in report:
        return {"error": report.get("failure", "incomplete"), "result": "error"}
    seat = report["original"]["seat"]
    scores = log["scores"]
    frames = log["frames"]
    turns = (len(frames) - 1) // 2
    own_cmds = [
        (f.get("stdout") or "").splitlines()[0]
        for f in frames
        if f.get("agent") == seat and (f.get("stdout") or "").splitlines()
    ]
    own_hp = scores[seat]
    enemy_hp = scores[1 - seat]
    return {
        "game_id": log["game_id"],
        "result": report["summary"]["result"],
        "own_hp": own_hp,
        "enemy_hp": enemy_hp,
        "turns": turns,
        "early_death": own_hp == 0 and turns <= 100,
        "moves": sum(1 for c in own_cmds if c.startswith("MOVE ")),
        "towers": sum(1 for c in own_cmds if c.endswith(" TOWER")),
        "mines": sum(1 for c in own_cmds if c.endswith(" MINE")),
    }


def summarize_plan(plan_path):
    plan = json.loads(Path(plan_path).read_bytes())
    verdict = paired.evaluate(adapter, plan)
    rows = []
    for pair, eval_row in zip(plan["pairs"], verdict.get("pairs", []), strict=False):
        entry = {
            "game_id": pair["game_id"],
            "options": pair["options"],
            "seat": pair["seat"],
            "opponent": pair["opponent"],
            "gain": eval_row.get("gain"),
        }
        if pair.get("baseline") and Path(pair["baseline"]).is_file():
            entry["baseline"] = game_metrics(pair["baseline"])
        if pair.get("candidate") and Path(pair["candidate"]).is_file():
            entry["candidate"] = game_metrics(pair["candidate"])
        rows.append(entry)
    return {
        "verdict": verdict["verdict"],
        "reasons": verdict["reasons"],
        "complete": verdict.get("complete", 0),
        "improved": verdict.get("improved", 0),
        "unchanged": verdict.get("unchanged", 0),
        "worsened": verdict.get("worsened", 0),
        "mean_gain": verdict.get("mean_gain"),
        "policy": verdict.get("policy"),
        "pairs": rows,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 -m products.code_royale.experiments.metrics <plan.json>")
    print(json.dumps(summarize_plan(sys.argv[1]), indent=2))
