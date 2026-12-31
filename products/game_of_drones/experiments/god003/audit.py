"""Read-only review of the frozen implementation. No connector or sealed games."""

import argparse
import json
from pathlib import Path

from factory import arena, campaign, job
from factory import audit as factory_audit
from factory.runner import digest

from ... import adapter
from ..god001 import audit as previous
from . import gold, panel, transfer
from .gold import BASE, EXP, JOB, PLAN, RULES, RUN, WORK, read, require, sha

ACTOR = "astra-implementation"
DB = RUN / "tickets.sqlite3"
DEV = WORK / "development-03"
GATES = EXP / "gates.json"


def store_checks():
    result = factory_audit.audit_job(JOB, db_path=DB)
    require(
        result["verdict"] == "PASS" and result["release_ready"] is False,
        "factory audit",
    )
    with factory_audit._ro_connect(DB) as db:
        record = job.JobStore._decode(
            db.execute("SELECT * FROM jobs WHERE job_id=?", (JOB,)).fetchone()
        )
        require(
            db.execute(
                "SELECT count(*) FROM external_ops WHERE job_id=?", (JOB,)
            ).fetchone()[0]
            == 0,
            "external operation",
        )
        spec = json.loads(
            db.execute("SELECT spec FROM tickets WHERE id='GOD-003'").fetchone()[0]
        )
        latest = db.execute(
            "SELECT state,owner FROM events WHERE ticket='GOD-003' ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        require(tuple(latest) == ("active", ACTOR), "ownership")
    require(
        spec == read(EXP / "ticket.json")
        and [x for x in read(EXP.parents[1] / "tickets.json") if x["id"] == "GOD-003"]
        == [spec],
        "ticket",
    )
    with factory_audit._ro_connect(RUN / "campaigns.sqlite3") as db:
        camp = json.loads(
            db.execute(
                "SELECT spec FROM campaigns WHERE campaign_id='god-legend-01'"
            ).fetchone()[0]
        )
    require(
        camp["objective"] == campaign.validate_objective(read(EXP / "objective.json"))
        and camp["objective"]["goal_predicate"]
        == {
            "target_metric": "tier",
            "operator": "==",
            "target_value": "Legend",
            "require_settled": True,
            "min_settled_samples": 1,
        }
        and camp["objective"]["authority"]
        == {"release_authorized": False, "rollback_authorized": False}
        and camp["active_ticket_id"] == "GOD-003"
        and camp["env_fingerprint"] == RULES
        and camp["state"] == "EXECUTE_JOB"
        and camp["usage"]["tickets_used"] == 2
        and camp["usage"]["external_evals_used"] == 60
        and camp["usage"]["releases_used"] == 1
        and camp["active_artifact"]
        == {
            "release_id": 42164948,
            "source_sha256": sha(BASE),
            "archive_path": "runs/game_of_drones/releases/42164948.cpp",
        }
        and sha(RUN / "releases/42164948.cpp") == sha(BASE),
        "campaign",
    )
    art = record["artifacts"]
    require(
        record["ticket_id"] == "GOD-003"
        and record["product"] == "game_of_drones"
        and record["state"] == "running"
        and record["stage"] == "verify"
        and record["actor"] == art["frozen_by"] == ACTOR
        and [
            record["budget"][k]
            for k in ("max_attempts", "max_seconds", "max_games", "max_submits")
        ]
        == [2, 172800, 60, 1]
        and not any(
            record["usage"][f"{k}_{s}"]
            for k in ("games", "submits")
            for s in ("reserved", "used")
        )
        and not {"review", "release", "paired_evaluation", "preplay_plan"} & art.keys(),
        "review barrier",
    )
    require(
        Path(art["candidate_source"]) == EXP / "candidate.cpp"
        and Path(art["candidate_binary"]) == panel.BOT,
        "frozen paths",
    )
    manifest = job._validate_gate_manifest(read(GATES))
    require(
        manifest == art["gate_manifest"] and manifest["env_fingerprint"] == RULES,
        "manifest",
    )
    expected = {
        "strategy": None,
        "sanitizer": None,
        "gold-parity": EXP / "gold.py",
        "latency": EXP / "panel.py",
        "development-03": panel.SPLITS,
        "qualification-03": panel.SPLITS,
        "live-paired": PLAN,
    }
    require({g["gate_id"] for g in manifest["gates"]} == expected.keys(), "gate names")
    done = art["gate_results"]
    require(
        done.keys() == expected.keys() - {"qualification-03", "live-paired"},
        "offline gates",
    )
    for g in manifest["gates"]:
        key = g["gate_id"]
        cfg = sha(expected[key]) if expected[key] else None
        require(g["required"] and g.get("config_sha256") == cfg, "config")
        if key in done:
            require(
                done[key]["verdict"] == "PASS"
                and done[key]["config_sha256"] == cfg
                and done[key]["recorded_by"] == ACTOR
                and done[key]["candidate_source_sha256"] == sha(EXP / "candidate.cpp")
                and done[key]["candidate_binary_sha256"] == sha(panel.BOT)
                and done[key]["gate_manifest_sha256"] == art["gate_manifest_sha256"]
                and done[key]["report_sha256"] == sha(Path(done[key]["report_path"])),
                "gate result",
            )
    for name, file in (
        ("development-03", DEV / "report.json"),
        ("latency", WORK / "latency.json"),
        ("gold-parity", WORK / "gold.json"),
    ):
        require(done[name]["report_sha256"] == sha(file), "report binding")
    return art


def check_verification(art):
    for name, count in (("strategy", 5000), ("sanitizer", 1000)):
        report = read(art["gate_results"][name]["report_path"])
        check = art[name + "_check"]
        require(
            report["verdict"] == check["verdict"] == "PASS"
            and report["count"] == check["count"] == count
            and report["seed"] == check["seed"]
            and report["stage"] == "complete"
            and report["candidate"]["sha256"]
            == report["repeat"]["sha256"]
            == check["binary_sha256"]
            and check["source_sha256"] == sha(EXP / "candidate.cpp")
            and check["verify_id"] == art["active_verify_id"],
            "verify",
        )
        if name == "strategy":
            require(check["binary_sha256"] == sha(panel.BOT), "strategy binary")
        else:
            build = report["candidate"]["build"]
            require(
                "-fsanitize=address,undefined" in build["flags"]
                and "-fno-sanitize-recover=all" in build["flags"]
                and build["relative_source"] == panel.rel(EXP / "candidate.cpp"),
                "sanitizer",
            )
        hashes = [
            digest((g + "".join(ts)).encode())
            for g, ts in adapter.batches(count, report["seed"])
        ]
        for label in ("candidate", "repeat"):
            program = report[label]
            require(
                [b["input_sha256"] for b in program["batches"]] == hashes
                and len(program["cases"]) == 4
                and program["synthetic"]["first_ms"] < 1000
                and program["synthetic"]["max_later_ms"] < 100,
                "verification coverage",
            )
        require(
            [b["output_sha256"] for b in report["candidate"]["batches"]]
            == [b["output_sha256"] for b in report["repeat"]["batches"]],
            "determinism",
        )
    latency = read(WORK / "latency.json")
    require(
        latency["inputs"] == panel.inputs()
        and latency["verdict"] == "PASS"
        and len(latency["sessions"]) == 30,
        "latency coverage",
    )
    for key, cap in (("turn0_max_ms", 700), ("turn_p99_ms", 45), ("turn_max_ms", 75)):
        values = [x[key] for x in latency["sessions"]]
        require(min(values) > 0 and max(values) == latency[key] < cap, "latency")
    return {k: v for k, v in latency.items() if k.endswith("_ms")}


def audit():
    if not __debug__:
        raise RuntimeError("Run without -O")
    art = store_checks()
    previous.verify_rebind(previous.panel.verify_build())
    arena.check_source_size(EXP / "candidate.cpp")
    latency = check_verification(art)
    data = panel.splits()
    require(gold.forensics() == read(WORK / "gold.json"), "Gold differential")
    plan = gold.live_plan()
    require(plan == read(PLAN), "frozen cohort")
    cohort = job._cohort_digest(plan)
    require(
        read(RUN / "GOD-003.plan.dryrun.json")
        == {"dry_run": True, "pairs": 30, "missing_games": 60, "cohort_sha256": cohort}
        and (RUN / "GOD-003.cohort.txt").read_text().strip() == cohort,
        "dry run",
    )
    calibration = read(WORK / "calibration.json")
    require(
        calibration
        == panel.calibration_report(calibration["rows"], data["calibration-03"]),
        "calibration",
    )
    report = panel.matrix_report(
        "development-03", data["development-03"], read(DEV / "rows.json")
    )
    require(
        report == read(DEV / "report.json") and report["verdict"] == "PASS",
        "development",
    )
    sensitivity = read(WORK / "transfer.json")
    require(sensitivity == transfer.report(sensitivity["rows"]), "legacy panel")
    files = {
        "transfer": WORK / "transfer.json",
        "source": EXP / "candidate.cpp",
        "binary": panel.BOT,
        "baseline": BASE,
        "baseline_binary": gold.INCUMBENT,
        "gates": GATES,
        "plan": PLAN,
        "splits": panel.SPLITS,
        "development": DEV / "report.json",
        "rows": DEV / "rows.json",
        "calibration": WORK / "calibration.json",
        "gold": WORK / "gold.json",
        "latency": WORK / "latency.json",
        "audit": EXP / "audit.py",
        "panel": EXP / "panel.py",
        "rivals": EXP / "rivals.cpp",
        "rivals_binary": panel.RIVALS,
        "forensics": EXP / "gold.py",
        "ledger": panel.LEDGER,
        "strategy": Path(art["gate_results"]["strategy"]["report_path"]),
        "sanitizer": Path(art["gate_results"]["sanitizer"]["report_path"]),
    }
    return {
        "verdict": "PASS",
        "job": JOB,
        "release_ready": False,
        "qualification": "unspent",
        "live_games": 0,
        "submissions": 0,
        "reviews": 0,
        "latency": latency,
        "bindings": {
            **{k: sha(f) for k, f in files.items()},
            "cohort": cohort,
            "normalized_manifest": art["gate_manifest_sha256"],
        },
        "development": report["groups"]["overall"],
    }


def replay_development():
    """Re-run only unsealed rosters in memory, ignoring variable wall times."""
    data = panel.splits()
    for label, saved, calibration in (
        ("calibration-03", read(WORK / "calibration.json")["rows"], True),
        ("development-03", read(DEV / "rows.json"), False),
    ):
        rows = panel.play(data[label], calibration)
        panel.verify_rows(rows, data[label], calibration)
        for actual, expected in zip(rows, saved, strict=True):
            for key in ("first", "later"):
                actual.pop(key)
                expected.pop(key)
            require(actual == expected, "offline rerun drift")
    with panel.ProcessPoolExecutor(5) as pool:
        rows = list(pool.map(transfer.play, transfer.fixtures(), chunksize=2))
    require(rows == read(WORK / "transfer.json")["rows"], "legacy panel drift")
    return "PASS"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-development", action="store_true")
    args = parser.parse_args()
    result = audit()
    if args.replay_development:
        result["replay_development"] = replay_development()
    print(json.dumps(result, indent=2))
