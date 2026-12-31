"""Fail-closed, read-only offline audit for LOCM-003 (qualification-03 remains unspent)."""
import json

from . import panel, splits


def require(condition, label):
    if not condition:
        raise ValueError(f"Audit failed: {label}")


def audit():
    if not __debug__:
        raise RuntimeError("Run without -O")

    data, ledger = splits.verify()
    require(set(ledger.entries) == {splits.CAL, splits.DEV}, "spent split ledger")
    require(splits.SEALED not in ledger.entries, "qualification-03 spent")
    require(len(data[splits.SEALED]) == splits.SIZES[splits.SEALED], "qualification-03 size")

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
        "qualification": "unspent",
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
    print(json.dumps(audit(), indent=2))
