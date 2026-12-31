"""Read-only offline audit for COK-001; no network, no writes, no game launches."""
import json
from pathlib import Path
import sqlite3

from factory import arena, job as job_mod
from factory.runner import digest
from ...arena import panel, splits

DIR = Path(__file__).resolve().parent
ROOT = DIR.parents[3]
RUNS = ROOT / "runs" / "code_of_kutulu"
PINS = DIR / "pins.json"

EXPECTED_FILES = {
    "candidate_source": "products/code_of_kutulu/experiments/cok001/candidate.cpp",
    "candidate_binary": "build/code_of_kutulu/candidate",
    "baseline_source": "products/code_of_kutulu/bot.cpp",
    "baseline_binary": "build/code_of_kutulu/baseline",
    "diagnostic_source": "build/code_of_kutulu/diagnostic.cpp",
    "diagnostic_binary": "build/code_of_kutulu/diagnostic",
    "gates": "products/code_of_kutulu/experiments/cok001/gates.json",
    "splits": "runs/code_of_kutulu/splits.json",
    "reserved": "runs/code_of_kutulu/reserved.json",
    "ledger": "runs/code_of_kutulu/spent_splits.json",
    "calibration_report": "runs/code_of_kutulu/calibration/report.json",
    "latency_report": "runs/code_of_kutulu/latency.json",
    "development_report": "runs/code_of_kutulu/development-01/report.json",
    "development_manifest": "runs/code_of_kutulu/development-01/manifest.json",
    "gate_strategy_report": "runs/code_of_kutulu/gates/strategy.json",
    "gate_sanitizer_report": "runs/code_of_kutulu/gates/sanitizer.json",
}


def require(condition, message):
    if not condition:
        raise ValueError(f"COK-001 audit failed: {message}")


def read(path):
    return json.loads(Path(path).read_text())


def read_job(job_id):
    db = RUNS / "tickets.sqlite3"
    require(db.is_file(), "tickets database missing")
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        require(row is not None, "job missing")
        job = dict(row)
        job["artifacts"] = json.loads(job["artifacts"])
        job["usage"] = json.loads(job["usage"])
        job["budget"] = json.loads(job["budget"])
        ops = conn.execute("SELECT op_key,state FROM external_ops WHERE job_id=?", (job_id,)).fetchall()
        job["external_ops"] = [dict(op) for op in ops]
    return job


def check_job(pins, files, hashes):
    job = read_job(pins["job_id"])
    require(job["ticket_id"] == pins["ticket_id"] == "COK-001", "ticket id")
    require(job["product"] == "code_of_kutulu", "job product")
    require(job["actor"] == "deepseek-v4.1-flash-impl", "job actor")
    require(job["state"] == "running" and job["stage"] == "verify", "job barrier state")
    require(job["usage"]["games_used"] == 0 and job["usage"]["submits_used"] == 0, "used live quota")
    require(not job["external_ops"], "external ops recorded")
    art = job["artifacts"]
    require(art.get("candidate_source_sha256") == hashes["candidate_source"], "job source binding")
    require(art.get("candidate_binary_sha256") == hashes["candidate_binary"], "job binary binding")
    gates = job_mod._validate_gate_manifest(read(ROOT / files["gates"]))
    require(job_mod._gate_manifest_digest(gates) == art.get("gate_manifest_sha256"),
            "job gate manifest binding")
    results = art.get("gate_results") or {}
    require(set(results) == {"strategy", "sanitizer", "latency"}, "unexpected recorded gates")
    expected_reports = {
        "strategy": hashes["gate_strategy_report"],
        "sanitizer": hashes["gate_sanitizer_report"],
        "latency": hashes["latency_report"],
    }
    for gate_id, record in results.items():
        require(record["verdict"] == "PASS", f"gate {gate_id}")
        require(record["candidate_source_sha256"] == hashes["candidate_source"], f"{gate_id} source")
        require(record["candidate_binary_sha256"] == hashes["candidate_binary"], f"{gate_id} binary")
        require(record["report_sha256"] == expected_reports[gate_id], f"{gate_id} report")
    require("preplay_plan" not in art and "paired_evaluation" not in art, "premature live plan")
    campaign_db = RUNS / "campaigns.sqlite3"
    require(campaign_db.is_file(), "campaign database missing")
    with sqlite3.connect(campaign_db.as_uri() + "?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT spec FROM campaigns WHERE campaign_id=?", (pins["campaign_id"],)).fetchone()
        require(row is not None, "campaign missing")
        campaign = json.loads(row["spec"])
    require(campaign["product"] == "code_of_kutulu", "campaign product")
    require(campaign["objective"]["goal_predicate"]["target_value"] == "Gold", "campaign goal")
    require(campaign["objective"]["goal_predicate"]["require_settled"] is True, "settled goal")
    require(campaign["objective"]["authority"] == {"release_authorized": False,
                                                   "rollback_authorized": False}, "authority")
    require(campaign["active_ticket_id"] == "COK-001", "campaign ticket")
    return job


def audit():
    if not __debug__:
        raise RuntimeError("Run COK-001 audit without -O")
    pins = read(PINS)
    require(set(pins["files"]) == set(EXPECTED_FILES), "pin file map")
    require(pins["files"] == EXPECTED_FILES, "pin paths")
    require(pins["env_fingerprint"] ==
            "Wood 3:617227b314bc065ea5b361694af16a9d9c6cb7955443e098e98631b1901dab8e",
            "fingerprint")
    hashes = {}
    for key, rel in pins["files"].items():
        path = ROOT / rel
        require(path.is_file(), f"missing {key}")
        hashes[key] = digest(path.read_bytes())
        require(hashes[key] == pins["sha256"][key], f"digest drift {key}")
    candidate = (ROOT / pins["files"]["candidate_source"]).read_bytes()
    require(0 < len(candidate) < 100000, "candidate source size")
    diagnostic = (ROOT / pins["files"]["diagnostic_source"]).read_bytes()
    require(diagnostic == b"#define TRACE_INPUT\n" + candidate, "diagnostic source mismatch")
    candidate_bin = (ROOT / pins["files"]["candidate_binary"]).read_bytes()
    diagnostic_bin = (ROOT / pins["files"]["diagnostic_binary"]).read_bytes()
    for marker in (b"TRACE_INPUT", b"COK_IN"):
        require(marker not in candidate_bin, f"frozen binary leaked {marker!r}")
        require(marker in diagnostic_bin, f"diagnostic binary missing {marker!r}")
    gates = job_mod._validate_gate_manifest(read(ROOT / pins["files"]["gates"]))
    require({g["gate_id"] for g in gates["gates"]} ==
            {"strategy", "sanitizer", "latency", "live-parity", "qualification", "live-paired"},
            "gate ids")
    require(gates["env_fingerprint"] == pins["env_fingerprint"], "gate fingerprint")
    job = check_job(pins, pins["files"], hashes)
    data, ledger = splits.verify()
    require(set(ledger.entries) == {"calibration", "development-01"}, "spent ledger")
    require(len(data["qualification-01"]) == splits.SIZES["qualification-01"], "reserved split")
    calibration = read(ROOT / pins["files"]["calibration_report"])
    require(calibration["verdict"] == "PASS" and calibration["faults"] == 0
            and calibration["warnings"] == 0, "calibration")
    require(calibration["distinctness"]["verdict"] == "PASS", "distinctness")
    require(calibration["splits_sha256"] == hashes["splits"], "calibration split")
    require(set(calibration["families"]) == set(panel.FAMILIES), "calibration families")
    require(all(0.20 <= row["rate"] <= 0.95 for row in calibration["families"].values()),
            "calibration strength")
    development = read(ROOT / pins["files"]["development_report"])
    require(development["verdict"] == "PASS", "development verdict")
    require(development["evaluation"]["verdict"] == "PASS", "development gates")
    require(all(g["status"] == "PASS" for g in development["evaluation"]["gates"].values()),
            "development gate status")
    require(development["negative_controls"]["verdict"] == "PASS", "gate controls")
    require(development["manifest_sha256"] == hashes["development_manifest"], "development manifest")
    frozen = read(ROOT / pins["files"]["development_manifest"])
    require(frozen["split_sha256"] == hashes["splits"], "development split")
    require(frozen["binaries"] == {"baseline": hashes["baseline_binary"],
                                   "candidate": hashes["candidate_binary"]}, "development binaries")
    for rel, expected in frozen["files"].items():
        path = ROOT / rel
        require(path.is_file() and digest(path.read_bytes()) == expected, f"development input {rel}")
    latency = read(ROOT / pins["files"]["latency_report"])
    require(latency["verdict"] == "PASS" and latency["first_ms"] == 1000
            and latency["turn_ms"] == 50, "latency contract")
    require(latency["candidate_sha256"] == hashes["candidate_source"], "latency source")
    require(latency["binary_sha256"] == hashes["candidate_binary"], "latency binary")
    require(latency["turn0_max_ms"] < 1000 and latency["turn_p99_ms"] < 40
            and latency["turn_max_ms"] < 50, "latency bounds")
    return {
        "verdict": "PASS",
        "job_id": job["job_id"],
        "campaign_id": pins["campaign_id"],
        "ticket_id": pins["ticket_id"],
        "live_parity": "PENDING_GLM_5_3_APPROVAL_ONE_OPTIONLESS_DISCOVERY_GAME",
        "qualification_01": "RESERVED_UNSPENT",
        "live_games": 0,
        "submissions": 0,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
