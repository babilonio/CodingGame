"""Reproduce the Gold validation counts in README.md from verified private rows."""
from collections import Counter
from fractions import Fraction
import json

import fresh as v


def breakdown(driver=None):
    v = driver or globals()["v"]
    report = v.read(v.RESULT)
    frozen = v.read(v.FREEZE)
    review = v.read(v.REVIEW)
    v.check_review(review, frozen)
    for row in review["reviews"]:
        path = v.HERE / row["report"]
        v.require(v.sha(path) == row["sha256"], "review report changed")
        detail = v.read(path)
        v.require(detail["model"] == row["model"] and detail["verdict"] == row["verdict"]
                  and detail.get("evidence", detail)["candidate_sha256"] == frozen["candidate_sha256"],
                  "independent review mismatch")
    v.require(report["freeze_sha256"] == v.sha(v.FREEZE)
              and report["review_sha256"] == v.sha(v.REVIEW)
              and report["split_sha256"] == v.sha(v.SEEDS), "validation binding mismatch")
    seeds = v.arena.read_seeds(v.SEEDS)
    spec = v.arena.make_spec(seeds, "panel", v.arena.PROFILES)
    output = {}
    for bot, label in (("CR005", "CR-005"), ("external", "CR-015")):
        rows, digest = v.matrix(None, report["runner_manifest_sha256"], seeds, "panel",
                                bot, 1, allow_new=False)
        v.require(digest == report["matrices"]["panel_"+bot], "panel changed")
        gold = [r for r in rows if r["profile"] == "gold"]
        early = [r for r in gold if r["early_death"]]
        counts = {}
        for group, subset in (("all", early), ("low", [r for r in early
                                  if spec.layouts[r["layout_id"]] == "low_25_45"])):
            counts[group] = dict(raw=len(subset), weighted=sum(
                1 if r["family"] == "boss_fortress" else 2 for r in subset),
                by_opponent=dict(Counter(r["opponent"] for r in subset)))
        fortress = {}
        for opponent in ("compact_fortress_boss", "independent_stress_boss"):
            games = [r for r in gold if r["opponent"] == opponent]
            fortress[opponent] = dict(games=len(games),
                points=sum(float(r["score"]) for r in games),
                losses=sum(r["score"] == "0" for r in games),
                losses_at_limit=sum(r["score"] == "0" and r["turns"] == 250 for r in games))
        output[label] = dict(early_deaths=counts, fortress=fortress)

    base, trial = output["CR-005"], output["CR-015"]
    for group, gate in (("all", "early_death_delta"), ("low", "low_early_delta")):
        delta = trial["early_deaths"][group]["weighted"] - base["early_deaths"][group]["weighted"]
        v.require(delta == Fraction(report["gates"][gate]["value"]), "early death mismatch")
    gain = sum(x["points"] for x in trial["fortress"].values()) - sum(
        x["points"] for x in base["fortress"].values())
    total = sum(x["games"] for x in trial["fortress"].values())
    v.require(Fraction(gain)/total == Fraction(report["gates"]["boss_gold_gain"]["value"]),
              "fortress score mismatch")
    return output


if __name__ == "__main__":
    print(json.dumps(breakdown(), indent=2))
