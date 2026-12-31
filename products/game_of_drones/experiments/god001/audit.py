"""Fail-closed, read-only pre-qualification audit for GOD-001."""
import json
from math import ceil
from pathlib import Path

from factory import arena, audit as factory_audit, job, paired
from factory.runner import digest

from ... import adapter
from . import panel

JOB = "job-1798710789524608468-51ebebc3"
ROOT = panel.ROOT
RUNS = ROOT / "runs/game_of_drones"
EXP = panel.EXP
WORK = panel.WORK
BUILD = panel.BUILD
PLAN = RUNS / "GOD-001.plan.json"
DIAG = RUNS / "diagnostic.targets.json"
DRY = RUNS / "GOD-001.plan.dryrun.json"


def require(condition, label):
    if not condition:
        raise ValueError(f"Audit failed: {label}")


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    return digest(Path(path).read_bytes())


def multi_summary(rows):
    require(isinstance(rows, list) and rows, "multiplayer rows")
    for row in rows:
        require(row["turns"] == 200 and not any(row["warnings"]) and not any(row["faults"])
                and row["P"] in (2, 3, 4) and len(row["scores"]) == row["P"]
                and row["seat"] in range(row["P"]), "multiplayer row")
        require(row["players"][row["seat"]] == "candidate", "multiplayer seat")
        score = row["scores"][row["seat"]]
        others = max(row["scores"][s] for s in range(row["P"]) if s != row["seat"])
        require(row["candidate_score"] == score, "multiplayer score")
        require(row["result"] == ("won" if score > others else
                                  "draw" if score == others else "lost"), "multiplayer result")
    return {
        "games": len(rows),
        "p2": sum(r["P"] == 2 for r in rows),
        "p3": sum(r["P"] == 3 for r in rows),
        "p4": sum(r["P"] == 4 for r in rows),
        "warnings": sum(sum(r["warnings"]) for r in rows),
        "faults": sum(sum(r["faults"]) for r in rows),
        "won": sum(r["result"] == "won" for r in rows),
        "draw": sum(r["result"] == "draw" for r in rows),
        "lost": sum(r["result"] == "lost" for r in rows),
    }


def audit():
    if not __debug__:
        raise RuntimeError("Run without -O")
    db = RUNS / "tickets.sqlite3"
    result = factory_audit.audit_job(JOB, db_path=db)
    require(result["verdict"] == "PASS" and result["ticket_id"] == "GOD-001"
            and result["product"] == "game_of_drones"
            and result["release_ready"] is False, "factory audit")
    with factory_audit._ro_connect(db) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (JOB,)).fetchone()
        record = job.JobStore._decode(row)
        require(not conn.execute("SELECT 1 FROM external_ops WHERE job_id=?", (JOB,)).fetchone(),
                "external op recorded")
        ticket = conn.execute("SELECT product, spec FROM tickets WHERE id='GOD-001'").fetchone()
        require(ticket is not None and ticket["product"] == "game_of_drones", "ticket missing")
        require(json.loads(ticket["spec"]) == read(EXP / "ticket.json"), "ticket spec")
        latest = conn.execute(
            "SELECT state, owner FROM events WHERE ticket='GOD-001' ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        require(latest["state"] == "active"
                and latest["owner"] == "deepseek-v4.1-flash-impl", "ticket ownership")
    seeds = [spec for spec in read(panel.PRODUCT / "tickets.json") if spec["id"] == "GOD-001"]
    require(len(seeds) == 1 and seeds[0] == read(EXP / "ticket.json"), "ticket seed sync")

    art = record["artifacts"]
    require(record["actor"] == art["frozen_by"] == "deepseek-v4.1-flash-impl", "implementer")
    require(record["state"] == "running" and record["stage"] == "verify", "job state")
    require(art["lease_seconds"] == 86400, "lease")
    require([record["budget"][k] for k in ("max_attempts", "max_games", "max_submits")]
            == [2, 24, 1], "job bounds")
    require(not any(record["usage"][k] for k in
                    ("games_reserved", "games_used", "submits_reserved", "submits_used")),
            "external budget spent")
    require(not {"review", "release", "paired_evaluation", "preplay_plan"} & set(art),
            "review barrier")

    pins = panel.verify_build()
    arena.check_source_size(panel.SOURCES["candidate"])
    require(art["candidate_source_sha256"] == pins["candidate_source"], "frozen source")
    require(art["candidate_binary_sha256"] == pins["candidate_binary"], "frozen binary")

    manifest = read(EXP / "gates.json")
    normalized = job._validate_gate_manifest(manifest)
    require(art["gate_manifest"] == normalized, "gate manifest")
    require(art["gate_manifest_sha256"] == job._gate_manifest_digest(normalized),
            "gate manifest digest")
    require(normalized["env_fingerprint"] == panel.RULES, "rules fingerprint")
    gates = {g["gate_id"]: g for g in normalized["gates"]}
    done = art["gate_results"]
    require(set(done) == {"strategy", "sanitizer", "latency"}, "offline gate set")
    require(set(gates) - set(done) == {"live-parity", "qualification", "live-paired"},
            "open gate set")
    require(all(g["required"] for g in gates.values()), "required gates")
    require(all(d["verdict"] == "PASS" for d in done.values()), "gate verdicts")
    require(gates["live-parity"]["config_sha256"] == sha(DIAG), "live-parity config")
    require(gates["qualification"]["config_sha256"] == sha(panel.SPLITS),
            "qualification config")
    require(gates["live-paired"]["config_sha256"] == sha(PLAN), "live-paired config")

    reports = {key: read(Path(value["report_path"])) for key, value in done.items()}
    for key, count in (("strategy", 5000), ("sanitizer", 1000)):
        check = art[key + "_check"]
        report = reports[key]
        require(check["verdict"] == report["verdict"] == "PASS"
                and check["count"] == report["count"] == count
                and check["source_sha256"] == art["candidate_source_sha256"]
                and check["binary_sha256"] == report["candidate"]["sha256"]
                and check["verify_id"] == art["active_verify_id"], f"{key} binding")
        seed = report["seed"]
        inputs = [digest((geometry + "".join(turns)).encode())
                  for geometry, turns in adapter.batches(count, seed)]
        for label in ("candidate", "repeat"):
            require([b["input_sha256"] for b in report[label]["batches"]] == inputs,
                    f"{key} batch coverage")
    latency = reports["latency"]
    require(latency == read(WORK / "latency.json"), "latency report changed")
    require(latency["verdict"] == "PASS"
            and latency["candidate_sha256"] == pins["candidate_source"]
            and latency["binary_sha256"] == pins["candidate_binary"]
            and latency["inputs"] == pins
            and latency["sessions"] >= 12 and latency["turns"] >= 180
            and latency["turn0_max_ms"] < 1000
            and latency["turn_p99_ms"] < 50
            and latency["turn_max_ms"] < 100, "latency gate")

    data, ledger = panel.verify_splits()
    require(set(ledger.entries) == {"calibration", "development-01"},
            "unexpected spent splits")
    require(not list(WORK.glob("qualification-01*")), "qualification spent")
    split_seeds = {seed for values in data.values() for seed in values}

    calibration = read(WORK / "calibration.json")
    require(calibration["inputs"] == pins, "calibration inputs")
    summary = panel.calibration_summary(calibration)
    require(summary == {"wins": calibration["wins"],
                        "p2_games": len(calibration["p2"]["rows"]),
                        "multi": calibration["multi"]["summary"]}, "calibration summary")
    for family in panel.FAMILIES:
        table = (calibration["wins"].get(f"baseline vs {family}")
                 or calibration["wins"].get(f"{family} vs baseline"))
        require(table is not None and table[family] >= 0.20 * table["games"],
                f"weak family {family}")

    folder = WORK / "development-01"
    spec = arena.MatrixSpec.load(folder / "spec.json", row_validator=panel.valid_row)
    raw_manifest = (folder / "manifest.json").read_bytes()
    require(json.loads(raw_manifest) == panel.manifest_for(folder), "development manifest")
    report = panel.development_report(folder, spec, raw_manifest, pins,
                                      sha(WORK / "calibration.json"))
    require(report == read(folder / "report.json"), "development report")
    require(report["sealed"] is False, "development sealed flag")
    require(report["evaluation"]["verdict"] == "PASS"
            and report["negative_controls"]["verdict"] == "PASS", "development verdict")
    overall = report["overall"]
    for role in ("baseline", "candidate"):
        require(overall[role]["cand_warnings"] == 0 and overall[role]["cand_faults"] == 0
                and overall[role]["opp_warnings"] == 0 and overall[role]["opp_faults"] == 0,
                f"development faults {role}")

    multi = read(folder / "multiplayer.json")
    require(multi["inputs"] == pins, "multiplayer inputs")
    multi_sum = multi_summary(multi["rows"])
    require(multi_sum == multi["summary"], "multiplayer summary")
    require(multi_sum["warnings"] == 0 and multi_sum["faults"] == 0
            and multi_sum["p3"] > 0 and multi_sum["p4"] > 0
            and multi_sum["p2"] == 0
            and multi_sum["won"] + multi_sum["draw"] >= ceil(0.75 * multi_sum["games"]),
            "multiplayer gate")

    plan = read(PLAN)
    paired._check_plan(plan)
    require(plan["rules"] == panel.RULES
            and plan["baseline_sha256"] == pins["baseline_source"]
            and plan["candidate_sha256"] == pins["candidate_source"]
            and plan["min_pairs"] == 12 and plan["min_gain"] == 0.125
            and len(plan["pairs"]) == 12, "plan bindings")
    plan_seeds, game_ids, opponents = [], set(), set()
    for pair in plan["pairs"]:
        require(pair.get("mode") == "match" and pair.get("seat") in (0, 1)
                and type(pair.get("opponent")) is int and pair["opponent"] > 0,
                "plan pair")
        require("baseline" not in pair and "candidate" not in pair, "plan pre-populated")
        require(pair["options"].startswith("seed="), "plan seed option")
        seed = int(pair["options"].split("=", 1)[1])
        require(seed not in split_seeds and seed not in plan_seeds, "plan seed overlap")
        plan_seeds.append(seed)
        require(pair["game_id"] not in game_ids, "plan game id duplicate")
        game_ids.add(pair["game_id"])
        opponents.add(pair["opponent"])
    require(1424850 in opponents and len(opponents) >= 5, "plan opponent coverage")
    require(read(DRY) == dict(dry_run=True, pairs=12, missing_games=24,
                              cohort_sha256=job._cohort_digest(plan)), "dry run")
    require(not any(o["state"] == "pending" for o in result.get("external_ops", [])),
            "pending op")

    diagnostic = read(DIAG)
    require(diagnostic["env_fingerprint"] == panel.RULES
            and diagnostic["status"] == "UNPLAYED"
            and diagnostic["candidate_source_sha256"] == pins["candidate_source"]
            and diagnostic["diagnostic_source_sha256"] == pins["diagnostic_source"]
            and diagnostic["diagnostic_binary_sha256"] == pins["diagnostic_binary"],
            "diagnostic binding")
    targets = diagnostic["targets"]
    require(isinstance(targets, list) and len(targets) == 2, "diagnostic count")
    diag_ids, diag_seeds, diag_opponents = set(), set(), set()
    for target in targets:
        require(target["mode"] == "match" and target["seat"] == 0
                and type(target["opponent"]) is int and target["opponent"] > 0
                and target["options"].startswith("seed="), "diagnostic target")
        seed = int(target["options"].split("=", 1)[1])
        require(seed not in split_seeds and seed not in plan_seeds
                and seed not in diag_seeds, "diagnostic seed overlap")
        diag_seeds.add(seed)
        require(target["game_id"] not in diag_ids, "diagnostic game id")
        diag_ids.add(target["game_id"])
        diag_opponents.add(target["opponent"])
    require(1424850 in diag_opponents and len(diag_opponents) == 2, "diagnostic opponents")
    require(not (RUNS / "diagnostic-results.json").exists(), "diagnostic already stored")

    campaign_db = RUNS / "campaigns.sqlite3"
    with factory_audit._ro_connect(campaign_db) as conn:
        row = conn.execute("SELECT spec FROM campaigns WHERE campaign_id='god-gold-01'").fetchone()
        require(row is not None, "campaign missing")
        camp = json.loads(row["spec"])
    require(camp["product"] == "game_of_drones"
            and camp["objective"]["goal_predicate"] == {
                "target_metric": "tier", "operator": "==", "target_value": "Gold",
                "require_settled": True, "min_settled_samples": 1}
            and camp["objective"]["authority"] == {"release_authorized": False,
                                                   "rollback_authorized": False}
            and camp["active_ticket_id"] == "GOD-001"
            and camp["usage"]["tickets_used"] == 1
            and camp["usage"]["releases_used"] == 0
            and camp["active_artifact"] is None, "campaign binding")

    return {
        "verdict": "PASS",
        "job_id": JOB,
        "ticket_id": "GOD-001",
        "release_ready": False,
        "rules": panel.RULES,
        "qualification": "unspent",
        "diagnostics": "unplayed",
        "live_games": 0,
        "submissions": 0,
        "offline_gates": sorted(done),
        "open_gates": sorted(set(gates) - set(done)),
        "candidate_source_sha256": pins["candidate_source"],
        "candidate_binary_sha256": pins["candidate_binary"],
        "baseline_sha256": pins["baseline_source"],
        "diagnostic_source_sha256": pins["diagnostic_source"],
        "splits_sha256": pins["splits"],
        "plan_sha256": sha(PLAN),
        "cohort_sha256": job._cohort_digest(plan),
        "gates_sha256": sha(EXP / "gates.json"),
        "development_sha256": sha(folder / "report.json"),
        "latency_sha256": sha(WORK / "latency.json"),
        "latency": {k: latency[k] for k in (
            "turn0_max_ms", "turn_p99_ms", "turn_max_ms")},
        "development_overall": report["overall"],
        "multiplayer": multi_sum,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
