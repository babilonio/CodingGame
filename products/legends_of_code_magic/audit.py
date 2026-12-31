"""Read-only LOCM-001 handoff audit. Never starts agents or registers layouts."""
from collections import Counter
import json
from pathlib import Path

from factory import audit as factory_audit, campaign, job, paired
from factory.runner import digest
from .adapter import HERE, RUNS, SOURCE
from .arena import panel
from .arena.oracle import REVISION
from .arena.panel import require
from .arena.replay_parity import game_options

EXP = HERE / "experiments/locm001"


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


def inspect_plan(art, gates):
    path = RUNS/"LOCM-001.plan.json"
    diag = RUNS/"diagnostic.targets.json"
    for name, p in (("live-paired", path), ("qualification", panel.SPLITS), ("live-parity", diag)):
        require(digest(p.read_bytes()) == gates[name]["config_sha256"], f"{name} digest")
    plan, probe = read(path), read(diag)
    paired._check_plan(plan)
    require(plan["rules"] == probe["rules"] == art["gate_manifest"]["env_fingerprint"], "rules")
    require(plan["baseline_sha256"] == digest(SOURCE.read_bytes())
            and plan["candidate_sha256"] == art["candidate_source_sha256"], "plan source")
    trace = (panel.BUILD/"diagnostic.cpp").read_bytes()
    require(trace == b"#define TRACE_INPUT\n" + panel.SOURCES["candidate"].read_bytes()
            and digest(trace) == probe["source_sha256"], "diagnostic build")
    require(plan["min_pairs"] == len(plan["pairs"]) == 12 and plan["min_gain"] == 0.05, "policy")
    targets = probe["targets"] + plan["pairs"]
    require(len(targets) == 14 and len({t["game_id"] for t in targets}) == 14, "match keys")
    seeds = set()
    for t in targets:
        options = dict(line.split("=", 1) for line in t["options"].splitlines())
        seed = int(options["seed"])
        require(seed in range(10000) and seed not in seeds, "private split overlap or duplicate")
        seeds.add(seed)
        require(t["mode"] == "match" and t["seat"] == 0 and t["options"] == game_options(seed)
                and "baseline" not in t and "candidate" not in t, "match target")
    pool = read(RUNS/"opponents.json")["opponents"]
    top = {p["agent_id"] for p in pool if p.get("boss") or p.get("rank", 999) <= 5}
    require(Counter(t["opponent"] for t in plan["pairs"]) == {n: 2 for n in top}, "target coverage")
    require(read(RUNS/"dryrun.json") == dict(dry_run=True, pairs=12, missing_games=24,
                                             cohort_sha256=job._cohort_digest(plan)), "dry run")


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
    print("PASS offline handoff. No sealed or live spend. Independent review pending.")


if __name__ == "__main__":
    main()
