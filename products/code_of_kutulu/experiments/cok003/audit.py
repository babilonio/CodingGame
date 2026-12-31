"""Read-only pre-qualification audit. No bot or network requests."""

import json
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

from factory import audit as factory_audit
from factory import job, paired
from factory.runner import digest

from . import bindings, panel, qualify, splits
from .fixtures import ARCHIVE, BUILD, HERE, ROOT, RUNS, WORK, logs
from .oracle import PIN

PINS = HERE / "pins.json"
DB = RUNS / "tickets.sqlite3"
REPORTS = {
    "strategy": WORK / "strategy.json",
    "sanitizer": WORK / "sanitizer.json",
    "latency": WORK / "latency.json",
    "bronze-parity": WORK / "parity.json",
    "development-03": WORK / splits.DEV / "report.json",
}


def require(ok, where):
    if not ok:
        raise ValueError(f"COK-003 audit failure at {where}")


def pins():
    files = [
        *HERE.glob("*.py"),
        *HERE.glob("*.cpp"),
        HERE / "rivals.hpp",
        HERE / "Oracle.java",
        HERE / "ticket.json",
        bindings.GATES,
        bindings.PLAN,
        HERE.parents[1] / "tests/test_adapter.py",
        HERE.parent / "cok002/rebind.json",
        HERE.parent / "cok002/pins.json",
        RUNS / "live/rules_bronze.json",
        RUNS / "live/rules_wood_1.json",
        splits.RESERVED,
        splits.LEDGER,
        WORK / "dry-run.json",
        WORK / "full-sanitized.json",
        *REPORTS.values(),
        WORK / splits.CAL / "report.json",
    ]
    for name in (splits.CAL, splits.DEV):
        files.append(WORK / name / "manifest.json")
        files.extend((WORK / name).glob("*.csv*"))
    hashes = panel.manifest(splits.DEV)["files"]
    hashes.update({str(f.relative_to(ROOT)): digest(f.read_bytes()) for f in files})
    return {
        "job_id": bindings.JOB,
        "campaign": "cok-legend-01",
        "public_referee": PIN,
        "archives_sha256": bindings.binding(*sorted(ARCHIVE.glob("[0-9]*.json"))),
        "files": dict(sorted(hashes.items())),
    }


def audit():
    require(__debug__, "optimization disabled")
    require(pins() == splits.read(PINS), "artifact binding")
    reserved = qualify.verify_unspent()
    data, _ = splits.verify()
    raw = splits.read(RUNS / "live/rules_bronze.json")
    require("Bronze:" + digest(raw["statement"].encode()) == bindings.RULES, "rules")
    require(splits.read(bindings.GATES) == bindings.gates(), "manifest config")
    plan = splits.read(bindings.PLAN)
    paired._check_plan(plan)
    require(plan == bindings.plan(), "pre-play plan")
    dry = splits.read(WORK / "dry-run.json")
    require(
        dry
        == {
            "dry_run": True,
            "missing_games": 24,
            "pairs": 12,
            "cohort_sha256": job._cohort_digest(plan),
        },
        "cohort",
    )
    historical = splits.read(HERE.parent / "cok002/rebind.json")
    original = subprocess.check_output(
        ["git", "show", bindings.BASE_COMMIT + ":" + historical["path"]], cwd=ROOT
    )
    require(
        digest(original)
        == historical["current_sha256"]
        == splits.read(HERE.parent / "cok002/pins.json")["sha256"]["adapter_source"],
        "historical rebind",
    )
    require(
        digest(panel.BASE.read_bytes()) == historical["preserved"]["candidate_source"],
        "incumbent",
    )
    require(
        digest((BUILD / "baseline").read_bytes())
        == historical["preserved"]["candidate_binary"],
        "incumbent executable",
    )
    archive = splits.read(REPORTS["bronze-parity"])["leagues"]
    for tier, count in [("Bronze", 80), ("Wood 1", 56)]:
        group = [g for _, league, _, g in logs() if tier == league]
        require(archive[tier]["games"] == len(group) == count, "coverage")
        require(
            archive[tier]["entities"] > 0 and archive[tier]["incumbent_actions"] > 0,
            "parity",
        )
    for split in (splits.CAL, splits.DEV):
        result = panel.evaluate(WORK / split, data[split])
        require(
            result["verdict"] == "PASS"
            and json.loads(json.dumps(result, default=str))
            == splits.read(WORK / split / "report.json"),
            split,
        )
    latency = splits.read(REPORTS["latency"])
    require(
        latency["turn_p99_ms"] < 15
        and latency["turn_max_ms"] < 30
        and latency["turn0_max_ms"] < 500,
        "latency",
    )
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT * FROM jobs WHERE job_id=?", (bindings.JOB,)
        ).fetchone()
        require(
            row["actor"] == qualify.IMPLEMENTER
            and row["base_sha"] == bindings.BASE_COMMIT
            and row["ticket_id"] == "COK-003",
            "ownership",
        )
        require(
            not db.execute(
                "SELECT 1 FROM external_ops WHERE job_id=?", (bindings.JOB,)
            ).fetchone(),
            "external spend",
        )
        art = json.loads(row["artifacts"])
        require(
            art["frozen_by"] == qualify.IMPLEMENTER
            and not any(
                k in art
                for k in ("review", "release", "preplay_plan", "paired_evaluation")
            ),
            "review boundary",
        )
        require(
            art["gate_manifest"] == bindings.gates()
            and set(art["gate_results"]) == set(REPORTS),
            "gate coverage",
        )
        for entry in art["gate_manifest"]["gates"][:5]:
            key = entry["gate_id"]
            gate = art["gate_results"][key]
            require(
                gate["config_sha256"] == entry.get("config_sha256")
                and Path(gate["report_path"]) == REPORTS[key]
                and gate["verdict"] == splits.read(REPORTS[key])["verdict"] == "PASS",
                key,
            )
        for key, n in [("strategy", 5000), ("sanitizer", 1000)]:
            check = art[key + "_check"]
            report = splits.read(REPORTS[key])
            require(
                check["count"] == report["count"] == n
                and check["verdict"] == "PASS"
                and check["binary_sha256"] == report["candidate"]["sha256"],
                key,
            )
    state = factory_audit.audit_job(bindings.JOB, db_path=DB)
    require(
        state["verdict"] == "PASS" and state["release_ready"] is False, "job readiness"
    )
    return {
        "verdict": "PASS",
        "job": bindings.JOB,
        "release_ready": False,
        "qualification": reserved,
        "dry_run": dry,
        "development": result["overall"],
        "historical_adapter_at_base": "PASS",
    }


if __name__ == "__main__":
    print(json.dumps(audit(), default=str, indent=2))
