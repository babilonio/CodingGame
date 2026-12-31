"""Read-only LOCM-003 audit. Default mode requires an unspent qualification split."""
import argparse
from collections import Counter
import json
import re

from ...arena import referee
from ...arena.oracle import REVISION
from ..locm002 import evidence
from . import forensics, panel, splits


def require(condition, label):
    if not condition:
        raise ValueError(f"Audit failed: {label}")


def check_splits(post):
    if not post:
        data, ledger = splits.verify()
        require(set(ledger.entries) == {splits.CAL, splits.DEV}, "spent split ledger")
        return data

    # Never call the qualification runner here. Recompute the completed
    # matrix from its sidecars and check the independent pre-play binding.
    from . import qualify
    require(splits.read(splits.WORK / "qualification_review.json") == qualify._expected_review(),
            "qualification review")
    require(qualify.verify_post()["verdict"] == "PASS", "qualification verification")
    data = splits.read(splits.SPLITS)
    require(set(data) == set(splits.SIZES), "split names")
    drafts = set()
    for name, seeds in data.items():
        require(len(seeds) == splits.SIZES[name], "split size")
        require(sum(splits.stratum(s) == "dense" for s in seeds) == len(seeds)//2, "balance")
        for seed in seeds:
            choices = splits.layout(seed)
            require(choices not in drafts, "duplicate draft")
            drafts.add(choices)
    return data


def check_training(seeds):
    lines = []
    for seed in seeds:
        lines.append(" ".join(str(n) for row in splits.layout(seed) for n in row))
        for rng in referee.streams(seed)[1:]:
            order = list(range(30))
            referee.Random48(rng).shuffle(order)
            lines.append(" ".join(map(str, order)))
    require((splits.WORK / "layouts").read_text().splitlines() == lines, "calibration inputs")
    for role, name in (("candidate", "value"), ("sparring", "prior")):
        rows = (splits.WORK / f"{role}.log").read_text().splitlines()[-160:]
        require([int(r.split()[0]) for r in rows] == list(range(1, 161)), "fit coverage")
        prior = [0] + [round(float(r.split()[-1])*100) for r in rows]
        literal = panel.SOURCES[role].read_text().split(f"constexpr int {name}[", 1)[1]
        table = literal.split("{", 1)[1].split("}", 1)[0]
        require(list(map(int, re.findall(r"-?\d+", table))) == prior, "draft weights")


def check_archives():
    rows = splits.read(splits.WORK / "forensics.json")
    for record, (row, case) in zip(rows, forensics.archive(), strict=True):
        expected = row | forensics.stats(case, row["seat"])
        require(record == dict(expected, cap=0, maxNodes=record["maxNodes"])
                and record["maxNodes"] <= 12500, "ranked archive drift")
    losses = [r for r in rows if not r["won"]]
    require(Counter((r["league"], r["seat"]) for r in losses) ==
            {("Silver", 0): 7, ("Silver", 1): 21, ("Bronze", 0): 5, ("Bronze", 1): 1},
            "loss population")
    tactics = splits.read(splits.WORK / "tactics.json")
    require([t["id"] for t in tactics] == [r["id"] for r in losses], "tactical coverage")
    return dict(games=len(rows), losses=len(losses), actionable_turns=sum(t["turns"] for t in tactics),
                missed_lethal=sum(t["missed"] for t in tactics),
                board_lethal=sum(r["visibleKill"] for r in losses),
                avoidable_board_lethal=sum(r["visibleKill"] and t["defense"]
                                           for r, t in zip(losses, tactics, strict=True)),
                fatigue=sum(t.get("fatigue", 0) for t in tactics))


def check_java():
    full = splits.read(splits.WORK / "full-java.json")
    require(full["verdict"] == "PASS" and full["cards_played"] == 160
            and full["abilities"] == list("BCDGLW")
            and all(full[key] > 0 for key in ("green", "red", "blue", "blue_face",
                                               "broken_rune_frames", "empty_deck_frames")),
            "oracle coverage")
    ranked = splits.read(splits.WORK / "ranked-java.json")
    for report, count in ((ranked, 320), (full["java"], 252)):
        require(report["games"] == count and report["divergences"] == 0
                and report["revision"] == REVISION
                and report["harness_sha256"] == splits.sha(evidence.EXP / "Oracle.java")
                and report["checker_sha256"] == splits.sha(evidence.EXP / "evidence.py")
                and report["cardlist_sha256"] == splits.sha(
                    splits.RUNS / "ref/src/main/resources/cardlist.txt"), "oracle provenance")


def audit(*, post=False):
    if not __debug__:
        raise RuntimeError("Run without -O")

    data = check_splits(post)
    for name, digest in splits.read(splits.EXP / "offline-digests.json").items():
        require(splits.sha(splits.WORK / name) == digest, f"offline evidence {name}")
    check_training(data[splits.CAL])
    check_java()
    archives = check_archives()
    inputs = panel.bindings()
    frozen = splits.read(splits.WORK / "freeze.json")
    require(inputs == frozen, "freeze.json drift")
    require(inputs["candidate"]["source"] == panel.CAND, "candidate source digest")
    require(inputs["baseline"]["source"] == panel.BASE, "baseline source digest")
    require(inputs["size"] == 18206 and inputs["size"] <= 100000, "candidate size")

    expected = splits.read(splits.WORK / f"{splits.DEV}.json")
    recomputed = panel.report(data, inputs)
    require(recomputed == expected, "development-03 recomputation mismatch")
    require(recomputed["verdict"] == "PASS", "development-03 verdict")
    overall = recomputed["overall"]
    require(overall["pair_count"] == 3072, "development-03 pair count")
    for role in ("baseline", "candidate"):
        for field in ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults"):
            require(overall[role][field] == 0, f"development-03 {role} {field}")
    timing = recomputed["latency_ms"]
    require(
        timing["turn0_max"] < 1000
        and timing["battle0_max"] < 1000
        and timing["p99"] < 45
        and timing["maximum"] < 75,
        "development-03 latency",
    )

    parity = splits.read(splits.WORK / "parity.json")
    require(parity["source"] == inputs["candidate"]["source"], "parity source")
    require(parity["binary"] == inputs["probe"]["binary"], "parity probe binary")
    require(
        parity["ranked"]["games"] == 320 and parity["ranked"]["divergences"] == 0,
        "ranked replay parity",
    )
    require(
        parity["full"]["games"] == 252
        and parity["full"]["cards"] == 160
        and parity["full"]["divergences"] == 0,
        "full-rules oracle parity",
    )

    for label, count, bin_key in (
        ("strategy", 5000, "candidate"),
        ("sanitizer", 1000, "sanitized"),
    ):
        doc = splits.read(splits.WORK / f"{label}.json")
        report = doc["report"]
        require(doc["source"] == inputs["candidate"]["source"], f"{label} source")
        require(report["verdict"] == "PASS", f"{label} verdict")
        require(report["count"] == count, f"{label} count")
        require(report["candidate"]["sha256"] == inputs[bin_key]["binary"], f"{label} binary")

    stress = splits.read(splits.WORK / "stress.json")
    require(stress["source"] == inputs["candidate"]["source"], "stress source")
    require(stress["binary"] == inputs["candidate"]["binary"], "stress binary")
    require(
        stress["turn0_max_ms"] < 1000
        and stress["turn_p99_ms"] < 45
        and stress["turn_max_ms"] < 75,
        "stress latency",
    )

    return {
        "verdict": "PASS",
        "qualification": "spent and verified" if post else "unspent",
        "archives": archives,
        "qualification_layouts": len(data[splits.SEALED]),
        "candidate_source_sha256": inputs["candidate"]["source"],
        "candidate_binary_sha256": inputs["candidate"]["binary"],
        "baseline_source_sha256": inputs["baseline"]["source"],
        "size_bytes": inputs["size"],
        "overall": {
            "candidate_wins": overall["candidate"]["own_score"],
            "baseline_wins": overall["baseline"]["own_score"],
            "pair_count": overall["pair_count"],
            "gain": overall["gain"],
            "lower": overall["lower"],
            "upper": overall["upper"],
        },
        "seat0": {
            "candidate_wins": recomputed["seat"]["0"]["candidate"]["own_score"],
            "baseline_wins": recomputed["seat"]["0"]["baseline"]["own_score"],
            "pair_count": recomputed["seat"]["0"]["pair_count"],
            "gain": recomputed["seat"]["0"]["gain"],
            "lower": recomputed["seat"]["0"]["lower"],
            "upper": recomputed["seat"]["0"]["upper"],
        },
        "seat1": {
            "candidate_wins": recomputed["seat"]["1"]["candidate"]["own_score"],
            "baseline_wins": recomputed["seat"]["1"]["baseline"]["own_score"],
            "pair_count": recomputed["seat"]["1"]["pair_count"],
            "gain": recomputed["seat"]["1"]["gain"],
            "lower": recomputed["seat"]["1"]["lower"],
            "upper": recomputed["seat"]["1"]["upper"],
        },
        "incumbent": {
            "candidate_wins": recomputed["family"]["incumbent"]["candidate"]["own_score"],
            "pair_count": recomputed["family"]["incumbent"]["pair_count"],
            "gain": recomputed["family"]["incumbent"]["gain"],
            "lower": recomputed["family"]["incumbent"]["lower"],
            "upper": recomputed["family"]["incumbent"]["upper"],
        },
        "latency_ms": timing,
        "stress_ms": {
            "turn0_max_ms": stress["turn0_max_ms"],
            "turn_p99_ms": stress["turn_p99_ms"],
            "turn_max_ms": stress["turn_max_ms"],
        },
        "parity": parity,
        "safety": {"strategy": 5000, "sanitizer": 1000},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--post-qualification", action="store_true",
                        help="Require a completed, reviewed qualification and verify its saved evidence")
    print(json.dumps(audit(post=parser.parse_args().post_qualification), indent=2))
