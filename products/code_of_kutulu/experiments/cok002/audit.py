"""Read-only offline audit for COK-002; no network, no writes, no game launches."""
import json
from pathlib import Path
import re
import sqlite3

from factory import arena, job as job_mod, paired
from factory.runner import digest
from ... import adapter
from ...arena import replay_parity
from . import panel, qualify, splits

DIR = Path(__file__).resolve().parent
ROOT = DIR.parents[3]
RUNS = ROOT / "runs" / "code_of_kutulu"
PINS = DIR / "pins.json"

EXPECTED_FILES = {
    "candidate_source": "products/code_of_kutulu/experiments/cok002/candidate.cpp",
    "candidate_binary": "build/cok002/candidate",
    "baseline_source": "products/code_of_kutulu/bot.cpp",
    "baseline_binary": "build/cok002/baseline",
    "cok001_reference_source": "products/code_of_kutulu/experiments/cok001/candidate.cpp",
    "cok001_reference_binary": "build/cok002/cok001_candidate",
    "adapter_source": "products/code_of_kutulu/adapter.py",
    "adapter_rebind": "products/code_of_kutulu/experiments/cok002/rebind.json",
    "contracts_source": "products/code_of_kutulu/contracts.py",
    "reference_source": "products/code_of_kutulu/reference.py",
    "replay_parity_source": "products/code_of_kutulu/arena/replay_parity.py",
    "referee_source": "products/code_of_kutulu/arena/referee.py",
    "panel_source": "products/code_of_kutulu/experiments/cok002/panel.py",
    "splits_source": "products/code_of_kutulu/experiments/cok002/splits.py",
    "development_source": "products/code_of_kutulu/experiments/cok002/development.py",
    "latency_source": "products/code_of_kutulu/experiments/cok002/latency.py",
    "qualify_source": "products/code_of_kutulu/experiments/cok002/qualify.py",
    "qualification_spec": "products/code_of_kutulu/experiments/cok002/qualification.json",
    "gates": "products/code_of_kutulu/experiments/cok002/gates.json",
    "ticket_spec": "products/code_of_kutulu/experiments/cok002/ticket.json",
    "tickets_seed": "products/code_of_kutulu/tickets.json",
    "ticket_history": "products/code_of_kutulu/history/tickets.json",
    "splits": "runs/code_of_kutulu/cok002/splits.json",
    "reserved": "runs/code_of_kutulu/cok002/reserved.json",
    "ledger": "runs/code_of_kutulu/cok002/spent_splits.json",
    "probe": "runs/code_of_kutulu/diagnostic_probe/probe_optionless.json",
    "probe_diag_1": "runs/code_of_kutulu/diagnostic_probe/probe_diag_1.json",
    "probe_diag_2": "runs/code_of_kutulu/diagnostic_probe/probe_diag_2.json",
    "diagnostic_live_report": "runs/code_of_kutulu/diagnostic_probe/live_parity_report.json",
    "cok001_splits": "runs/code_of_kutulu/splits.json",
    "cok001_live_plan": "runs/code_of_kutulu/COK-001.plan.json",
    "cok001_targets": "runs/code_of_kutulu/diagnostic.targets.json",
    "live_plan": "runs/code_of_kutulu/COK-002.plan.json",
    "calibration_report": "runs/code_of_kutulu/cok002/calibration-02/report.json",
    "latency_report": "runs/code_of_kutulu/cok002/latency.json",
    "development_report": "runs/code_of_kutulu/cok002/development-02/report.json",
    "development_manifest": "runs/code_of_kutulu/cok002/development-02/manifest.json",
    "gate_strategy_report": "runs/code_of_kutulu/cok002/gates/strategy.json",
    "gate_sanitizer_report": "runs/code_of_kutulu/cok002/gates/sanitizer.json",
    "gate_live_parity_report": "runs/code_of_kutulu/cok002/gates/live-parity.json",
}


def require(condition, message):
    if not condition:
        raise ValueError(f"COK-002 audit failed: {message}")


def read(path):
    return json.loads(Path(path).read_text())


def bind(paths):
    return digest("".join(digest(Path(p).read_bytes()) for p in paths).encode())


def bind_legacy_adapter(paths, adapter_path, legacy_sha):
    adapter = Path(adapter_path).resolve()
    parts = []
    for path in paths:
        item = Path(path)
        parts.append(legacy_sha if item.resolve() == adapter else digest(item.read_bytes()))
    return digest("".join(parts).encode())


def verify_rebind(pins, hashes):
    rebind = read(ROOT / pins["files"]["adapter_rebind"])
    require(set(rebind) == {"path", "original_sha256", "current_sha256", "reason", "preserved"},
            "rebind schema")
    require(rebind["path"] == pins["files"]["adapter_source"], "rebind path")
    require(rebind["original_sha256"] == "6182f2e39c0bbe76b943c2c31e4ab98aff51eda44e94c3553ece7d75a0ad8e24",
            "rebind original adapter")
    require(rebind["current_sha256"] == hashes["adapter_source"]
            == pins["sha256"]["adapter_source"], "rebind current adapter")
    require(isinstance(rebind["reason"], str) and rebind["reason"].strip(), "rebind reason")
    preserved = rebind["preserved"]
    require(isinstance(preserved, dict) and set(preserved) == {
        "candidate_source", "candidate_binary", "baseline_source", "baseline_binary",
        "qualification_spec", "live_plan", "splits"}, "rebind preserved schema")
    for key, expected in preserved.items():
        require(hashes[key] == expected == pins["sha256"][key], f"rebind frozen artifact {key}")
    return rebind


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
        ticket = conn.execute("SELECT product,spec FROM tickets WHERE id=?", (pins_ticket(),)).fetchone()
        require(ticket is not None, "ticket missing")
        job["ticket_product"] = ticket["product"]
        job["ticket_spec"] = json.loads(ticket["spec"])
    return job


def pins_ticket():
    return read(PINS)["ticket_id"]


def check_job(pins, files, hashes):
    job = read_job(pins["job_id"])
    require(job["ticket_id"] == pins["ticket_id"] == "COK-002", "ticket id")
    require(job["product"] == "code_of_kutulu" and job["ticket_product"] == "code_of_kutulu", "job product")
    require(job["actor"] == "deepseek-v4.1-flash-impl", "job actor")
    require(job["state"] == "running" and job["stage"] == "verify", "job barrier state")
    require(job["budget"]["max_games"] == 24 and job["budget"]["max_submits"] == 1, "job budgets")
    require(job["usage"]["games_used"] == 0 and job["usage"]["submits_used"] == 0, "used live quota")
    require(job["usage"]["games_reserved"] == 0 and job["usage"]["submits_reserved"] == 0, "reserved live quota")
    require(not job["external_ops"], "external ops recorded")
    require(job["ticket_spec"] == read(ROOT / files["ticket_spec"]), "ticket spec drift")
    art = job["artifacts"]
    require(Path(art["candidate_source"]).resolve() == (ROOT / files["candidate_source"]).resolve(),
            "job candidate source path")
    require(Path(art["candidate_binary"]).resolve() == (ROOT / files["candidate_binary"]).resolve(),
            "job candidate binary path")
    require(art.get("candidate_source_sha256") == hashes["candidate_source"], "job source binding")
    require(art.get("candidate_binary_sha256") == hashes["candidate_binary"], "job binary binding")
    gates = job_mod._validate_gate_manifest(read(ROOT / files["gates"]))
    manifest_sha = job_mod._gate_manifest_digest(gates)
    require(manifest_sha == art.get("gate_manifest_sha256"), "job gate manifest binding")
    require(gates == job_mod._validate_gate_manifest(art.get("gate_manifest")), "stored gate manifest")
    results = art.get("gate_results") or {}
    require(set(results) == {"strategy", "sanitizer", "latency", "live-parity", "development-02"},
            "unexpected recorded gates")
    expected_reports = {
        "strategy": ("gate_strategy_report", hashes["gate_strategy_report"]),
        "sanitizer": ("gate_sanitizer_report", hashes["gate_sanitizer_report"]),
        "latency": ("latency_report", hashes["latency_report"]),
        "live-parity": ("gate_live_parity_report", hashes["gate_live_parity_report"]),
        "development-02": ("development_report", hashes["development_report"]),
    }
    by_id = {g["gate_id"]: g for g in gates["gates"]}
    for gate_id, record in results.items():
        require(record["verdict"] == "PASS", f"gate {gate_id}")
        require(record["candidate_source_sha256"] == hashes["candidate_source"], f"{gate_id} source")
        require(record["candidate_binary_sha256"] == hashes["candidate_binary"], f"{gate_id} binary")
        key, expected_sha = expected_reports[gate_id]
        require(record["report_sha256"] == expected_sha, f"{gate_id} report")
        require(Path(record["report_path"]).resolve() == (ROOT / files[key]).resolve(), f"{gate_id} report path")
        require(record["recorded_by"] == "deepseek-v4.1-flash-impl", f"{gate_id} actor")
        if "config_sha256" in by_id[gate_id]:
            require(record["config_sha256"] == by_id[gate_id]["config_sha256"], f"{gate_id} config")
        else:
            require(record["config_sha256"] is None, f"{gate_id} unexpected config")
    require("preplay_plan" not in art and "paired_evaluation" not in art, "premature live plan")
    require("review" not in art and "release" not in art, "premature review/release")
    strategy_check = art.get("strategy_check") or {}
    require(strategy_check.get("verdict") == "PASS" and strategy_check.get("count") == 5000,
            "strategy check artifact")
    san_check = art.get("sanitizer_check") or {}
    require(san_check.get("verdict") == "PASS" and san_check.get("count") == 1000
            and san_check.get("source_sha256") == hashes["candidate_source"], "sanitizer check artifact")
    strategy_report = read(ROOT / files["gate_strategy_report"])
    require(strategy_report["verdict"] == "PASS" and strategy_report["count"] == 5000
            and strategy_report["candidate"]["sha256"] == hashes["candidate_binary"]
            and "sanitizer" not in strategy_report, "strategy report")
    sanitizer_report = read(ROOT / files["gate_sanitizer_report"])
    require(sanitizer_report["verdict"] == "PASS" and sanitizer_report["count"] == 1000
            and sanitizer_report["candidate"]["file"] == "candidate_san"
            and san_check.get("binary_sha256") == sanitizer_report["candidate"]["sha256"],
            "sanitizer report")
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
    require(campaign["active_ticket_id"] == "COK-002", "campaign ticket")
    return job, gates, by_id


def _seed_from_options(options):
    require(isinstance(options, str), "options type")
    match = re.fullmatch(r"seed=(-?[0-9]+)", options)
    require(match is not None, "options seed format")
    seed = int(match.group(1))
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
    excluded = set()
    for values in data.values():
        excluded.update(values)
    old_splits = read(ROOT / files["cok001_splits"])
    for values in old_splits.values():
        excluded.update(values)
    probe_seeds = set()
    for key, name in (("probe", "probe_optionless.json"),
                      ("probe_diag_1", "probe_diag_1.json"),
                      ("probe_diag_2", "probe_diag_2.json")):
        log = read(ROOT / files[key])["response"]["log"]
        seed = _seed_from_options(log["game_options"])
        for values in old_splits.values():
            require(seed not in values, f"{name} seed overlap with old splits")
        probe_seeds.add(seed)
    old_plan = read(ROOT / files["cok001_live_plan"])
    old_plan_seeds = {_seed_from_options(pair["options"]) for pair in old_plan["pairs"]}
    targets = read(ROOT / files["cok001_targets"])
    target_seeds = {_seed_from_options(item["options"]) for item in targets.get("targets", [])}
    excluded |= probe_seeds | old_plan_seeds | target_seeds
    old_game_ids = {pair["game_id"] for pair in old_plan["pairs"]}
    old_game_ids |= {read(ROOT / files[key])["response"]["log"]["game_id"]
                     for key in ("probe", "probe_diag_1", "probe_diag_2")}
    plan_seeds = []
    game_ids = set()
    triples = set()
    for pair in plan["pairs"]:
        require(pair.get("mode") == "match" and pair["seat"] == 0, "plan pair mode/seat")
        opponents = pair["opponents"]
        require(isinstance(opponents, list) and len(opponents) == 3
                and len(set(opponents)) == 3 and all(type(x) is int and x > 0 for x in opponents),
                "plan opponents")
        require(opponents == sorted(opponents), "plan opponent ordering")
        require(isinstance(pair.get("scores"), list) and pair["scores"] == [0.0, 0.0, 0.0, 0.0],
                "plan scores")
        require(pair["game_id"] > 0 and pair["game_id"] not in game_ids
                and pair["game_id"] not in old_game_ids, "duplicate/historical plan game id")
        game_ids.add(pair["game_id"])
        triples.add(tuple(opponents))
        seed = _seed_from_options(pair["options"])
        require(seed not in excluded, "plan seed overlap with offline/probe/COK-001 seeds")
        require("baseline" not in pair and "candidate" not in pair, "plan is not pre-play fresh")
        plan_seeds.append(seed)
    require(len(set(plan_seeds)) == 12 and len(triples) == 12, "plan distinctness")
    require(sum(1947734 in pair["opponents"] for pair in plan["pairs"]) == 6, "boss balance")
    require(len({x for pair in plan["pairs"] for x in pair["opponents"]}) >= 12,
            "top opponent coverage")
    require(job_mod._cohort_digest(plan) == read(PINS)["cohort_sha256"], "cohort digest")
    return plan, probe_seeds


def audit():
    if not __debug__:
        raise RuntimeError("Run COK-002 audit without -O")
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
    rebind = verify_rebind(pins, hashes)
    job, gates, by_id = check_job(pins, pins["files"], hashes)
    require({g["gate_id"] for g in gates["gates"]} ==
            {"strategy", "sanitizer", "latency", "live-parity", "development-02",
             "qualification", "live-paired"}, "gate ids")
    require(gates["env_fingerprint"] == pins["env_fingerprint"], "gate fingerprint")
    require("seats=matrix_spec.seats" in (ROOT / pins["files"]["qualify_source"]).read_text(),
            "qualify cross seats binding")
    require(by_id["latency"]["config_sha256"] == hashes["latency_source"], "latency config")
    require(by_id["live-parity"]["config_sha256"] == bind([
        ROOT / pins["files"]["replay_parity_source"], ROOT / pins["files"]["referee_source"],
        ROOT / pins["files"]["contracts_source"], ROOT / pins["files"]["probe"],
        ROOT / pins["files"]["probe_diag_1"], ROOT / pins["files"]["probe_diag_2"]]),
        "live-parity config")
    require(by_id["development-02"]["config_sha256"] == bind_legacy_adapter([
        ROOT / pins["files"]["development_source"], ROOT / pins["files"]["panel_source"],
        ROOT / pins["files"]["splits_source"], ROOT / pins["files"]["candidate_source"],
        ROOT / pins["files"]["baseline_source"], ROOT / pins["files"]["cok001_reference_source"],
        ROOT / pins["files"]["referee_source"], ROOT / pins["files"]["adapter_source"],
        ROOT / pins["files"]["contracts_source"]],
        ROOT / pins["files"]["adapter_source"], rebind["original_sha256"]),
        "development config")
    require(by_id["qualification"]["config_sha256"] == bind([
        ROOT / pins["files"]["qualify_source"], ROOT / pins["files"]["qualification_spec"],
        ROOT / pins["files"]["splits"]]), "qualification config")
    require(by_id["live-paired"]["config_sha256"] == hashes["live_plan"], "live-paired config")
    data, ledger = splits.verify()
    require(set(ledger.entries) == {"calibration-02", "development-02"}, "spent ledger")
    require(len(data["qualification-02"]) == splits.SIZES["qualification-02"] == 32,
            "reserved split")
    unspent = qualify.verify_unspent()
    require(unspent["verdict"] == "PASS" and unspent["spent"] is False
            and unspent["gates"] >= 46, "qualification unspent")
    spec = read(ROOT / pins["files"]["qualification_spec"])
    require(spec["split"] == "qualification-02" and spec["layouts"] == 32
            and spec["seats"] == [0, 1, 2, 3] and spec["opponents"] == list(panel.OPPONENTS)
            and spec["min_gain"] == 0.125 and len(spec["gates"]) >= 46, "qualification spec")
    metrics = {g["metric"] for g in spec["gates"]}
    for seat in range(4):
        require(f"seat.{seat}.gain" in metrics and f"seat.{seat}.lower" in metrics,
                f"qualification seat {seat} gates")
    for family in panel.OPPONENTS:
        require(f"family.{family}.gain" in metrics and f"family.{family}.lower" in metrics,
                f"qualification family {family} gates")
        require(f"leave_family_out.{family}.lower" in metrics,
                f"qualification leave-family-out {family} gates")
        for stratum in ("open", "dense"):
            require(f"cross.{stratum}-{family}.gain" in metrics,
                    f"qualification cross {stratum}-{family} gates")
    plan, probe_seeds = check_plan_targets(pins["files"], hashes, data)
    probe_seed = _seed_from_options(read(ROOT / pins["files"]["probe"])["response"]["log"]["game_options"])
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
    require(calibration["reference_sha256"] == hashes["reference_source"], "calibration reference")
    require(calibration["source_sha256"] == hashes["baseline_source"], "calibration baseline")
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
    require(development["candidate_source_sha256"] == hashes["candidate_source"],
            "development candidate source")
    require(development["distinctness"]["verdict"] == "PASS", "development distinctness")
    require(development["overall"]["pair_count"] == len(data["development-02"]) * 4 * len(panel.OPPONENTS),
            "development pair count")
    frozen = read(ROOT / pins["files"]["development_manifest"])
    require(frozen["split_sha256"] == hashes["splits"], "development split")
    require(frozen["seeds_sha256"] == digest(json.dumps(data["development-02"]).encode()),
            "development seeds")
    require(frozen["binaries"] == {
        "baseline": hashes["baseline_binary"],
        "candidate": hashes["candidate_binary"],
        "cok001_reference": hashes["cok001_reference_binary"],
    }, "development binaries")
    for rel, expected in frozen["files"].items():
        path = ROOT / rel
        require(path.is_file(), f"development input {rel}")
        if rel == pins["files"]["adapter_source"]:
            require(expected == rebind["original_sha256"]
                    and hashes["adapter_source"] == rebind["current_sha256"],
                    "development adapter rebind")
        else:
            require(digest(path.read_bytes()) == expected, f"development input {rel}")
    for rel in ("products/code_of_kutulu/experiments/cok002/candidate.cpp",
                "products/code_of_kutulu/bot.cpp",
                "products/code_of_kutulu/experiments/cok001/candidate.cpp",
                "products/code_of_kutulu/experiments/cok002/development.py",
                "products/code_of_kutulu/experiments/cok002/panel.py",
                "products/code_of_kutulu/experiments/cok002/splits.py",
                "products/code_of_kutulu/arena/referee.py",
                "products/code_of_kutulu/adapter.py"):
        require(rel in frozen["files"], f"development manifest missing {rel}")
    latency = read(ROOT / pins["files"]["latency_report"])
    require(latency["verdict"] == "PASS" and latency["first_ms"] == 1000
            and latency["turn_ms"] == 50, "latency contract")
    require(latency["candidate_sha256"] == hashes["candidate_source"], "latency source")
    require(latency["binary_sha256"] == hashes["candidate_binary"], "latency binary")
    require(latency["turns"] == 5000 and latency["sessions"] == 50, "latency suite")
    require(latency["turn0_max_ms"] < 500 and latency["turn_p99_ms"] < 25
            and latency["turn_max_ms"] < 40, "latency bounds")
    published = read(ROOT / pins["files"]["ticket_history"])
    require("COK-001" in published and "COK-002" in published, "published ticket history")
    require(any(event.get("action") == "start" and event.get("state") == "active"
                and event.get("actor") == "deepseek-v4.1-flash-impl"
                for event in published["COK-002"]), "published COK-002 start event")
    require(published["COK-002"][0]["action"] == "create", "published COK-002 create")
    seed_specs = {item["id"]: item for item in read(ROOT / pins["files"]["tickets_seed"])}
    require(seed_specs.get("COK-002") == read(ROOT / pins["files"]["ticket_spec"]),
            "tickets seed COK-002 mismatch")
    return {
        "verdict": "PASS",
        "job_id": job["job_id"],
        "campaign_id": pins["campaign_id"],
        "ticket_id": pins["ticket_id"],
        "probe_seed": probe_seed,
        "probe_parity": "PASS",
        "cohort_sha256": pins["cohort_sha256"],
        "qualification_02": "RESERVED_UNSPENT",
        "gates": len(spec["gates"]),
        "development_layouts": len(data["development-02"]),
        "development_pairs": development["overall"]["pair_count"],
        "recorded_gates": ["strategy", "sanitizer", "latency", "live-parity", "development-02"],
        "adapter_rebind": "PASS",
        "live_games_during_followup": 0,
        "submissions": 0,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
