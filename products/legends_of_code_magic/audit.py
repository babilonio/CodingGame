"""Read-only LOCM-001 handoff audit. Never starts agents or registers layouts."""
from collections import Counter
import json
from pathlib import Path

from factory import audit as factory_audit, campaign, job, paired
from factory.replay import verify_identity
from factory.runner import digest
from . import adapter
from .adapter import HERE, ROOT, RUNS, SOURCE
from .arena import panel
from .arena.oracle import REVISION
from .arena.panel import require
from .arena.replay_parity import diagnostic, expected_game_options, game_options, options_seed

EXP = HERE / "experiments/locm001"
PROBES = RUNS / "diagnostic_probe"
MANIFEST_SHA = "65870524c3fe5935d77f8c58a946af7c98fa2482459951011515445a197b0a5e"


def read(path):
    return json.loads(path.read_bytes())


def summary(report):
    """Allow only public local family labels and aggregate measurements."""
    def counts(group):
        return dict(pairs=group["pair_count"], baseline_wins=group["baseline_wins"],
                    candidate_wins=group["candidate"]["own_score"],
                    gain=group["gain"], lower=group["lower"], upper=group["upper"])
    return dict(verdict=report["verdict"], latency=report["latency"],
                overall=counts(report["overall"]), **{
                    k: {name: counts(group) for name, group in report[k].items()}
                    for k in ("family", "seat", "stratum", "cross", "leave_family_out")})


def with_expected(target):
    return {**target, "expected_options": expected_game_options(options_seed(target["options"]))}


def inspect_probes(manifest, probe):
    paths = [PROBES/"probe_boss.json", PROBES/"probe_top_wood3.json"]
    results = diagnostic(paths)["games"]
    for path, target, report, result in zip(paths, probe["targets"], manifest["reports"],
                                            results, strict=True):
        require(report["path"] == path.relative_to(ROOT).as_posix()
                and digest(path.read_bytes()) == report["report_sha256"], "raw probe digest")
        raw = read(path)
        require(raw["kind"] == "diagnostic-probe" and raw["product"] == adapter.ID
                and raw["language"] == "C++" and raw["original"] == target
                and raw["sha256"] == probe["source_sha256"]
                and raw["frozen_candidate_sha256"] == manifest["frozen_candidate_sha256"]
                and raw["rules"] == probe["rules"], "probe provenance")
        response = raw["response"]
        log = response["log"]
        require(report["target_game_id"] == target["game_id"]
                and report["opponent"] == target["opponent"]
                and report["status"] == response["status"] == "done"
                and report["test_game_id"] == response["test_game_id"]
                and report["remote_game_id"] == log["game_id"]
                and report["scores"] == log["scores"], "probe identity or outcome")
        original = with_expected(target)
        verify_identity(log, original)
        require(adapter.summarize(log, original) == dict(
            game_id=report["remote_game_id"], scores=report["scores"],
            turns=result["turns"], result="won"), "probe summary")


def inspect_plan(art, gates):
    path = RUNS/"LOCM-001.v2.plan.json"
    old = RUNS/"LOCM-001.plan.json"
    diag = RUNS/"diagnostic.targets.json"
    raw = (PROBES/"probe_manifest.json").read_bytes()
    require(digest(raw) == MANIFEST_SHA, "changed diagnostic manifest")
    manifest = json.loads(raw)
    require(manifest["frozen_candidate_sha256"] == art["candidate_source_sha256"]
            == digest(panel.SOURCES["candidate"].read_bytes())
            and manifest["frozen_binary_sha256"] == art["candidate_binary_sha256"]
            == digest((panel.BUILD/"candidate").read_bytes())
            and manifest["diagnostic_targets_sha256"] == digest(diag.read_bytes())
            and manifest["frozen_plan_sha256"] == digest(old.read_bytes()), "probe freeze")
    for name, p in (("live-paired", path), ("qualification", panel.SPLITS), ("live-parity", diag)):
        require(digest(p.read_bytes()) == gates[name]["config_sha256"], f"{name} digest")
    plan, original, probe = read(path), read(old), read(diag)
    require(plan == dict(original, pairs=[with_expected(t) for t in original["pairs"]]),
            "unexpected change to paired plan")
    paired._check_plan(plan)
    require(plan["rules"] == probe["rules"] == manifest["rules"]
            == art["gate_manifest"]["env_fingerprint"], "rules")
    require(plan["baseline_sha256"] == digest(SOURCE.read_bytes())
            and plan["candidate_sha256"] == art["candidate_source_sha256"], "plan source")
    trace = (panel.BUILD/"diagnostic.cpp").read_bytes()
    require(trace == b"#define TRACE_INPUT\n" + panel.SOURCES["candidate"].read_bytes()
            and digest(trace) == probe["source_sha256"] == manifest["diagnostic_source_sha256"],
            "diagnostic build")
    require(plan["min_pairs"] == len(plan["pairs"]) == 12 and plan["min_gain"] == 0.05, "policy")
    targets = probe["targets"] + plan["pairs"]
    require(len(targets) == 14 and len({t["game_id"] for t in targets}) == 14, "match keys")
    seeds = set()
    for t in targets:
        seed = options_seed(t["options"])
        require(seed in range(10000) and seed not in seeds, "private split overlap or duplicate")
        seeds.add(seed)
        require(t["mode"] == "match" and t["seat"] == 0 and t["options"] == game_options(seed)
                and "baseline" not in t and "candidate" not in t, "match target")
    pool = read(RUNS/"opponents.json")["opponents"]
    top = {p["agent_id"] for p in pool if p.get("boss") or p.get("rank", 999) <= 5}
    require(Counter(t["opponent"] for t in plan["pairs"]) == {n: 2 for n in top}, "target coverage")
    require(read(RUNS/"dryrun.v2.json") == dict(dry_run=True, pairs=12, missing_games=24,
                                                cohort_sha256=job._cohort_digest(plan)), "dry run")
    inspect_probes(manifest, probe)


def main():
    job_id = (RUNS/"job_id").read_text().strip()
    db = RUNS/"tickets.sqlite3"
    audit = factory_audit.audit_job(job_id, db_path=db)
    require(audit["ticket_id"] == "LOCM-001" and not audit["release_ready"], "wrong handoff")
    with factory_audit._ro_connect(db) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        record = job.JobStore._decode(row)
        require(not conn.execute("SELECT 1 FROM external_ops WHERE job_id=?", (job_id,)).fetchone(),
                "unexpected external operation")
    require(all(record["usage"][key] == 0 for key in
                ("games_reserved", "games_used", "submits_reserved", "submits_used")), "live spend")
    art = record["artifacts"]
    require("preplay_plan" not in art and "paired_evaluation" not in art, "paired play started")
    require(not art.get("review") and not art.get("release"), "past review barrier")
    require(art["gate_manifest"] == read(EXP/"gates.json"), "manifest mismatch")
    gates = {g["gate_id"]: g for g in art["gate_manifest"]["gates"]}
    done = art["gate_results"]
    require(set(done) == {"parity", "latency", "sanitizer", "strategy"}
            and all(g["verdict"] == "PASS" for g in done.values()), "offline gate state")
    require(set(gates)-set(done) == {"qualification", "live-parity", "live-paired"}
            and all(g["required"] for g in gates.values()), "missing review barrier")
    with factory_audit._ro_connect(RUNS/"campaigns.sqlite3") as conn:
        raw = conn.execute("SELECT spec FROM campaigns WHERE campaign_id=?",
                           ("locm-legend-01",)).fetchone()
        camp = json.loads(raw["spec"])
        require(camp["objective"] == campaign.validate_objective(read(HERE/"campaign.json"))
                and camp["active_ticket_id"] == record["ticket_id"]
                and camp["env_fingerprint"] == art["gate_manifest"]["env_fingerprint"],
                "campaign mismatch")
    inspect_plan(art, gates)
    for name, n in (("strategy", 5000), ("sanitizer", 1000)):
        check = art[name+"_check"]
        report = read(Path(done[name]["report_path"]))
        require(check["verdict"] == report["verdict"] == "PASS" and check["count"] == report["count"] == n
                and check["binary_sha256"] == report["candidate"]["sha256"]
                and check["source_sha256"] == art["candidate_source_sha256"], "verification")
    require(b"LOCM_IN " not in (panel.BUILD/"candidate").read_bytes(), "trace in frozen build")
    data, ledger = panel.verify_splits()
    require(set(ledger.entries) == {"calibration", panel.DEV} and panel.SEALED in data,
            "unexpected sealed spend")
    report = panel.audit()
    require(report["verdict"] == "PASS" and report == read(Path(done["latency"]["report_path"]))
            and report["inputs"]["candidate"] == art["candidate_binary_sha256"], "development")
    require(summary(report) == read(EXP/"development.json"), "aggregate export")
    oracle = read(Path(done["parity"]["report_path"]))
    require(oracle["inputs"] == report["inputs"] and oracle["revision"] == REVISION
            and oracle["games"] == 36 and oracle["verdict"] == "PASS", "Java evidence")
    print("PASS for two saved probes and unplayed v2 plan. No sealed, paired or submission spend.")
    print("Independent review pending. Live parity, qualification and live paired gates remain open.")


if __name__ == "__main__":
    main()
