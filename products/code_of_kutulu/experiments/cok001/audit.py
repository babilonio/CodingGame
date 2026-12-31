"""Read-only offline audit for COK-001; no network, no writes, no game launches."""
import json
from pathlib import Path
import re
import sqlite3

from factory import arena, job as job_mod, paired
from factory.replay import verify_identity
from factory.runner import digest
from ... import adapter
from ...arena import panel, replay_parity, splits
from . import qualify

DIR = Path(__file__).resolve().parent
ROOT = DIR.parents[3]
RUNS = ROOT / "runs" / "code_of_kutulu"
PINS = DIR / "pins.json"
PROBE = RUNS / "diagnostic_probe" / "probe_optionless.json"
PLAN = RUNS / "COK-001.plan.json"
TARGETS = RUNS / "diagnostic.targets.json"

EXPECTED_FILES = {
    "candidate_source": "products/code_of_kutulu/experiments/cok001/candidate.cpp",
    "candidate_binary": "build/code_of_kutulu/candidate",
    "baseline_source": "products/code_of_kutulu/bot.cpp",
    "baseline_binary": "build/code_of_kutulu/baseline",
    "diagnostic_source": "build/code_of_kutulu/diagnostic.cpp",
    "diagnostic_binary": "build/code_of_kutulu/diagnostic",
    "adapter_source": "products/code_of_kutulu/adapter.py",
    "replay_parity_source": "products/code_of_kutulu/arena/replay_parity.py",
    "referee_source": "products/code_of_kutulu/arena/referee.py",
    "qualify_source": "products/code_of_kutulu/experiments/cok001/qualify.py",
    "qualification_spec": "products/code_of_kutulu/experiments/cok001/qualification.json",
    "gates": "products/code_of_kutulu/experiments/cok001/gates.json",
    "splits": "runs/code_of_kutulu/splits.json",
    "reserved": "runs/code_of_kutulu/reserved.json",
    "ledger": "runs/code_of_kutulu/spent_splits.json",
    "probe": "runs/code_of_kutulu/diagnostic_probe/probe_optionless.json",
    "probe_diag_1": "runs/code_of_kutulu/diagnostic_probe/probe_diag_1.json",
    "probe_diag_2": "runs/code_of_kutulu/diagnostic_probe/probe_diag_2.json",
    "diagnostic_live_report": "runs/code_of_kutulu/diagnostic_probe/live_parity_report.json",
    "diagnostic_targets": "runs/code_of_kutulu/diagnostic.targets.json",
    "live_plan": "runs/code_of_kutulu/COK-001.plan.json",
    "calibration_report": "runs/code_of_kutulu/calibration/report.json",
    "latency_report": "runs/code_of_kutulu/latency.json",
    "development_report": "runs/code_of_kutulu/development-01/report.json",
    "development_manifest": "runs/code_of_kutulu/development-01/manifest.json",
    "gate_strategy_report": "runs/code_of_kutulu/gates/strategy.json",
    "gate_sanitizer_report": "runs/code_of_kutulu/gates/sanitizer.json",
    "gate_live_parity_report": "runs/code_of_kutulu/gates/live-parity.json",
}


def require(condition, message):
    if not condition:
        raise ValueError(f"COK-001 audit failed: {message}")


def read(path):
    return json.loads(Path(path).read_text())


def bind(paths):
    return digest("".join(digest(Path(p).read_bytes()) for p in paths).encode())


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
    require(set(results) == {"strategy", "sanitizer", "latency", "live-parity"},
            "unexpected recorded gates")
    expected_reports = {
        "strategy": hashes["gate_strategy_report"],
        "sanitizer": hashes["gate_sanitizer_report"],
        "latency": hashes["latency_report"],
        "live-parity": hashes["gate_live_parity_report"],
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


def _seed_from_options(options):
    require(isinstance(options, str), "options type")
    m = re.fullmatch(r"seed=(-?[0-9]+)", options)
    require(m is not None, "options seed format")
    seed = int(m.group(1))
    require(-(2 ** 63) <= seed < 2 ** 63, "seed range")
    return seed


def check_plan_targets(files, hashes, data):
    plan = read(ROOT / files["live_plan"])
    paired._check_plan(plan)
    require(plan["rules"] == "Wood 3:617227b314bc065ea5b361694af16a9d9c6cb7955443e098e98631b1901dab8e",
            "plan rules")
    require(plan["baseline_sha256"] == hashes["baseline_source"]
            and plan["candidate_sha256"] == hashes["candidate_source"], "plan source binding")
    require(plan["min_pairs"] == len(plan["pairs"]) == 12 and plan["min_gain"] == 0.125, "plan size")
    split_seeds = {s for values in data.values() for s in values}
    probe_seed = _seed_from_options(read(ROOT / files["probe"])["response"]["log"]["game_options"])
    plan_seeds = []
    game_ids = set()
    triples = set()
    for pair in plan["pairs"]:
        require(pair.get("mode") == "match" and pair["seat"] == 0, "plan pair mode/seat")
        opponents = pair["opponents"]
        require(isinstance(opponents, list) and len(opponents) == 3
                and len(set(opponents)) == 3 and all(type(x) is int for x in opponents),
                "plan opponents")
        require(opponents == sorted(opponents), "plan opponent ordering")
        require(isinstance(pair.get("scores"), list) and len(pair["scores"]) == 4, "plan scores")
        require(pair["game_id"] not in game_ids, "duplicate plan game id")
        game_ids.add(pair["game_id"])
        triples.add(tuple(opponents))
        seed = _seed_from_options(pair["options"])
        require(seed not in split_seeds and seed != probe_seed, "plan seed overlap")
        plan_seeds.append(seed)
    require(len(set(plan_seeds)) == 12 and len(triples) == 12, "plan distinctness")
    require(sum(1947734 in pair["opponents"] for pair in plan["pairs"]) == 6, "boss balance")
    require(len({x for pair in plan["pairs"] for x in pair["opponents"]}) >= 12,
            "top opponent coverage")
    require(job_mod._cohort_digest(plan) == read(PINS)["cohort_sha256"], "cohort digest")
    targets = read(ROOT / files["diagnostic_targets"])
    require(targets["product"] == "code-of-kutulu" and targets["ticket_id"] == "COK-001", "target header")
    items = targets.get("targets")
    require(isinstance(items, list) and 1 <= len(items) <= 2, "diagnostic target count")
    diag_seeds = []
    for item in items:
        require(item.get("mode") == "match" and item.get("seat") == 0, "target mode/seat")
        opps = item.get("opponents")
        require(isinstance(opps, list) and len(opps) == 3 and opps == sorted(opps)
                and len(set(opps)) == 3, "target opponents")
        seed = _seed_from_options(item["options"])
        require(seed not in split_seeds and seed != probe_seed and seed not in plan_seeds,
                "target seed overlap")
        diag_seeds.append(seed)
    require(len(set(diag_seeds)) == len(diag_seeds), "target seeds distinct")
    return plan, probe_seed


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
    by_id = {g["gate_id"]: g for g in gates["gates"]}
    require(by_id["latency"]["config_sha256"] ==
            digest((ROOT / "products/code_of_kutulu/experiments/cok001/latency.py").read_bytes()),
            "latency config")
    require(by_id["live-parity"]["config_sha256"] == bind([
        ROOT / pins["files"]["replay_parity_source"], ROOT / pins["files"]["referee_source"],
        ROOT / "products/code_of_kutulu/contracts.py", ROOT / pins["files"]["probe"],
        ROOT / pins["files"]["probe_diag_1"], ROOT / pins["files"]["probe_diag_2"]]),
        "live-parity config")
    require(by_id["qualification"]["config_sha256"] == bind([
        ROOT / pins["files"]["qualify_source"], ROOT / pins["files"]["qualification_spec"],
        ROOT / pins["files"]["splits"]]), "qualification config")
    require(by_id["live-paired"]["config_sha256"] == hashes["live_plan"], "live-paired config")
    job = check_job(pins, pins["files"], hashes)
    data, ledger = splits.verify()
    require(set(ledger.entries) == {"calibration", "development-01"}, "spent ledger")
    require(len(data["qualification-01"]) == splits.SIZES["qualification-01"], "reserved split")
    unspent = qualify.verify_unspent()
    require(unspent["verdict"] == "PASS" and unspent["spent"] is False, "qualification unspent")
    spec = read(ROOT / pins["files"]["qualification_spec"])
    metrics = {g["metric"] for g in spec["gates"]}
    for seat in range(4):
        require(f"seat.{seat}.gain" in metrics and f"seat.{seat}.lower" in metrics,
                f"qualification seat {seat} gates")
    for family in panel.OPPONENTS:
        require(f"family.{family}.gain" in metrics and f"family.{family}.lower" in metrics,
                f"qualification family {family} gates")
    plan, probe_seed = check_plan_targets(pins["files"], hashes, data)
    parity = replay_parity.check_log(read(ROOT / pins["files"]["probe"]))
    require(parity["verdict"] == "PASS" and parity["scores"] == [88, 69, 87, 56]
            and parity["turns"] == 89 and parity["seed"] == probe_seed, "probe parity")
    parity_1 = replay_parity.check_log(read(ROOT / pins["files"]["probe_diag_1"]))
    require(parity_1["verdict"] == "PASS" and parity_1["scores"] == [108, 107, 38, 89]
            and parity_1["turns"] == 109 and parity_1["movement_tie_steps"] >= 44,
            "probe diag 1 parity")
    parity_2 = replay_parity.check_log(read(ROOT / pins["files"]["probe_diag_2"]))
    require(parity_2["verdict"] == "PASS" and parity_2["scores"] == [93, 92, 66, 91]
            and parity_2["turns"] == 94 and parity_2["movement_tie_steps"] >= 10,
            "probe diag 2 parity")
    live_report = read(ROOT / pins["files"]["gate_live_parity_report"])
    require(live_report["verdict"] == "PASS" and len(live_report["probes"]) == 3
            and all(p["verdict"] == "PASS" and p["negative_controls"]["verdict"] == "PASS"
                    for p in live_report["probes"]), "live parity report")
    saved = read(ROOT / pins["files"]["diagnostic_live_report"])
    require(saved == live_report, "saved diagnostic live parity report drift")
    probe_log = read(ROOT / pins["files"]["probe"])["response"]["log"]
    original = {
        "game_id": probe_log["game_id"], "options": probe_log["game_options"], "seat": 0,
        "opponents": read(ROOT / pins["files"]["probe"])["opponents"],
        "scores": [0.0, 0.0, 0.0, 0.0],
    }
    summary = adapter.summarize(probe_log, original)
    require(summary["result"] == "won" and summary["scores"] == [88, 69, 87, 56]
            and summary["turns"] == 89, "adapter summarize probe")
    require(adapter.analyze_battle(probe_log, 0)["result"] == "won", "analyze battle probe")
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
        "probe_seed": probe_seed,
        "probe_parity": "PASS",
        "cohort_sha256": pins["cohort_sha256"],
        "qualification_01": "RESERVED_UNSPENT",
        "live_games_during_followup": 0,
        "submissions": 0,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
