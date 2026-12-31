"""Read-only pre-qualification audit. No bot launches, game requests or registrations."""
import json
from pathlib import Path

from factory import audit as factory_audit, job
from ...adapter import HERE, RUNS, batches
from ...arena.oracle import REVISION
from ...arena import panel as historical
from ...arena.panel import require
from . import evidence, panel
from .panel import CAL, DEV, FULL, SEALED, BUILD, EXP, WORK, SOURCES, read, sha

JOB = "job-1798707250331648870-788a1ff9"
OFFLINE = {"strategy","sanitizer","wood2-parity","full-rules-oracle","latency"}


def development():
    data, ledger = panel.verify()
    require(set(ledger.entries)=={CAL,DEV,FULL} and not list(WORK.glob(SEALED+".*")),
            "unexpected qualification spend or missing development")
    result = {"calibration":panel.calibration(data[CAL])}
    for name in (DEV,FULL):
        report = panel.audit(name)
        def compact(group):
            return {k:group[k] for k in ("pair_count","baseline_wins","gain","lower","upper")} | dict(
                wins=group["candidate"]["own_score"], baseline_skips=group["baseline"]["cand_warnings"],
                warnings=group["candidate"]["cand_warnings"], faults=group["candidate"]["cand_faults"])
        result[name] = dict(verdict=report["verdict"], report_sha256=sha(WORK/f"{name}.json"),
                            overall=compact(report["overall"]),latency=report["latency"],
                            **{axis:{label:compact(g) for label,g in report[axis].items()}
                               for axis in ("family","seat","stratum","leave_family_out")})
    return result


def pins():
    paths = [HERE/"adapter.py", HERE/"contracts.py", HERE/"scenarios.py", HERE/"arena/panel.py",
             HERE/"arena/replay_parity.py", EXP/"evidence.py", EXP/"Oracle.java",
             EXP/"gates.json", EXP/"ticket.json", EXP/"development.json", EXP/"audit.py"]
    return {str(p.relative_to(HERE)):sha(p) for p in paths}


def inspect():
    if not __debug__:
        raise RuntimeError("Run without -O")
    db = RUNS/"tickets.sqlite3"
    result = factory_audit.audit_job(JOB,db_path=db)
    require(result["ticket_id"]=="LOCM-002" and not result["release_ready"], "wrong handoff")
    with factory_audit._ro_connect(db) as conn:
        record = job.JobStore._decode(conn.execute("SELECT * FROM jobs WHERE job_id=?", (JOB,)).fetchone())
        require(not conn.execute("SELECT 1 FROM external_ops WHERE job_id=?", (JOB,)).fetchone(),"external op")
        ticket = conn.execute("SELECT spec FROM tickets WHERE id='LOCM-002'").fetchone()
        require(json.loads(ticket["spec"]) == read(EXP/"ticket.json"),"ticket mismatch")
    with factory_audit._ro_connect(RUNS/"campaigns.sqlite3") as conn:
        camp = json.loads(conn.execute("SELECT spec FROM campaigns WHERE campaign_id='locm-legend-01'")
                          .fetchone()["spec"])
        require(camp["active_ticket_id"]=="LOCM-002" and camp["env_fingerprint"]==evidence.RULES
                and camp["active_artifact"]["source_sha256"]==sha(SOURCES["baseline"])==evidence.INCUMBENT
                and camp["active_artifact"]["release_id"]==42161193, "campaign drift")
    art = record["artifacts"]
    require(record["actor"]==art["frozen_by"]=="astra-implementation" and record["state"]=="running"
            and art["lease_seconds"]==86400 and [record["budget"][k] for k in
            ("max_attempts","max_games","max_submits")]==[2,24,1],"job bounds")
    require(not any(record["usage"][k] for k in ("games_reserved","games_used","submits_reserved","submits_used"))
            and not {"review","release","paired_evaluation","preplay_plan"} & set(art),"review barrier")
    require(art["candidate_source_sha256"]==sha(SOURCES["candidate"]) and
            art["candidate_binary_sha256"]==sha(BUILD/"candidate"),"wrong candidate")
    require(art["gate_manifest"]==read(EXP/"gates.json")
            and art["gate_manifest"]["env_fingerprint"]==evidence.RULES,"manifest")
    gates = {g["gate_id"]:g for g in art["gate_manifest"]["gates"]}
    done = art["gate_results"]
    require(set(done)==OFFLINE and set(gates)-OFFLINE=={"qualification","live-paired"}
            and all(g["required"] for g in gates.values()) and all(g["verdict"]=="PASS" for g in done.values()),
            "gate coverage")
    require(sha(panel.SPLITS)==gates["qualification"]["config_sha256"]
            and sha(evidence.PLAN)==gates["live-paired"]["config_sha256"]==sha(WORK/"dryrun.plan.json")
            and read(evidence.PLAN)==evidence.plan(),"configuration digest")
    dry = read(WORK/"dryrun.json")
    require(dry==dict(dry_run=True,pairs=12,missing_games=24,cohort_sha256=job._cohort_digest(evidence.plan())),
            "dry run")
    reports = {key:read(Path(g["report_path"])) for key,g in done.items()}
    for key, n in (("strategy",5000),("sanitizer",1000)):
        check = art[key+"_check"]
        report = reports[key]
        require(check["verdict"]==report["verdict"]=="PASS" and check["count"]==report["count"]==n
                and check["source_sha256"]==art["candidate_source_sha256"]
                and check["binary_sha256"]==report["candidate"]["sha256"]
                and check["verify_id"]==art["active_verify_id"],"verification binding")
        inputs = [evidence.digest((geometry+"".join(turns)).encode())
                  for geometry,turns in batches(n,report["seed"])]
        for label in ("candidate","repeat"):
            require([b["input_sha256"] for b in report[label]["batches"]]==inputs,"batch coverage")
    require(reports["latency"] == read(EXP/"development.json") == development(),"offline summaries")
    ranked = reports["wood2-parity"]
    require({k:v for k,v in ranked.items() if k!="java"} ==
            json.loads(json.dumps(evidence.ranked(oracle=False))),"archive mismatch")
    full = reports["full-rules-oracle"]
    require(full["cards_played"]==160 and full["abilities"]==list("BCDGLW") and
            all(full[k]>0 for k in ("green","red","blue","blue_face","broken_rune_frames","empty_deck_frames")),
            "full coverage")
    for report, count in ((ranked,40),(full,252)):
        java = report["java"]
        require(report["verdict"]=="PASS" and java["games"]==count and java["divergences"]==0 and
                java["revision"]==REVISION and java["harness_sha256"]==sha(EXP/"Oracle.java") and
                java["checker_sha256"]==sha(EXP/"evidence.py") and
                java["cardlist_sha256"]==sha(RUNS/"ref/src/main/resources/cardlist.txt"),"oracle provenance")
    require(read(EXP/"pins.json")==dict(files=pins(), reports={k:v["report_sha256"] for k,v in done.items()}),
            "handoff inputs")
    for name in (historical.DEV,historical.SEALED):
        historical.audit(name)
    return dict(verdict="PASS",job_id=JOB,release_ready=False,offline=sorted(done),
                qualification="unspent",live_games=0,submissions=0,cohort_sha256=dry["cohort_sha256"])


if __name__ == "__main__":
    print(json.dumps(inspect(),indent=2))
