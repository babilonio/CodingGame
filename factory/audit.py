"""Domain-agnostic read-only job and publication auditor (M7).

Verifies frozen digests, gate manifests/results, paired provenance, pending ops,
and published sanitized artifacts without mutating any store or launching games.
Run without -O: `python3 -B -m factory.audit <job_id>`.
"""

import argparse
import json
from pathlib import Path
import sqlite3

from factory import job as job_mod, paired, publish, scheduler as scheduler_mod, tickets
from factory.runner import digest

ROOT = Path(__file__).resolve().parents[1]


class AuditError(ValueError):
    """Read-only job or publication integrity verification failed."""


def _require(cond, message):
    if not cond:
        raise AuditError(message)


def audit_job(
    job_id,
    *,
    db_path=tickets.DATABASE,
    scheduler_db=scheduler_mod.DATABASE,
    repo_root=ROOT,
    require_no_pending=True,
    strict_publication=False,
):
    """Audit a job record, its on-disk reports, paired provenance, and published summaries."""
    root = Path(repo_root).resolve()
    db_file = Path(db_path).resolve()
    _require(db_file.is_file(), f"Job database missing: {db_file}")

    with tickets.read_only(db_file) as db:
        row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        _require(row is not None, f"Unknown job: {job_id}")
        record = job_mod.JobStore._decode(row)
        try:
            tickets.validate_catalog(db, record["product"], root)
        except ValueError as exc:
            raise AuditError(str(exc)) from exc
        ops = [
            {**dict(r), "payload": json.loads(r["payload"])}
            for r in db.execute(
                "SELECT * FROM external_ops WHERE job_id=? ORDER BY created_at", (job_id,)
            ).fetchall()
        ]
        product_pending = db.execute(
            """SELECT e.op_key, e.job_id FROM external_ops e
               JOIN jobs j ON j.job_id = e.job_id
               WHERE e.state='pending' AND j.product=? AND j.state!='stopped'""",
            (record["product"],),
        ).fetchall()

    record["external_ops"] = ops
    if require_no_pending:
        own_pending = [o["op_key"] for o in ops if o["state"] == "pending"]
        _require(not own_pending, f"Job {job_id} has pending external ops: {own_pending}")
        _require(
            not product_pending,
            f"Product {record['product']} has active pending ops: {[r['op_key'] for r in product_pending]}",
        )
        sched_file = Path(scheduler_db).resolve()
        if sched_file.is_file():
            with tickets.read_only(sched_file) as sdb:
                sched_pending = sdb.execute(
                    "SELECT op_id, state FROM account_ops WHERE state IN ('pending','blocked_manual')"
                ).fetchall()
            _require(
                not sched_pending,
                f"Scheduler has unresolved ops: {[(r['op_id'], r['state']) for r in sched_pending]}",
            )

    art = record["artifacts"]
    checks = ["ticket_catalog"]

    src_path = art.get("candidate_source")
    src_sha = art.get("candidate_source_sha256")
    bin_path = art.get("candidate_binary")
    bin_sha = art.get("candidate_binary_sha256")
    if src_path and src_sha:
        sp = Path(src_path)
        _require(sp.is_file(), f"Frozen candidate source missing: {sp}")
        _require(digest(sp.read_bytes()) == src_sha, "Candidate source SHA-256 mismatch")
        checks.append("candidate_source")
    if bin_path and bin_sha:
        bp = Path(bin_path)
        _require(bp.is_file(), f"Frozen candidate binary missing: {bp}")
        _require(digest(bp.read_bytes()) == bin_sha, "Candidate binary SHA-256 mismatch")
        checks.append("candidate_binary")

    manifest = art.get("gate_manifest")
    manifest_sha = art.get("gate_manifest_sha256")
    if manifest is not None:
        normalized = job_mod._validate_gate_manifest(manifest)
        _require(
            job_mod._gate_manifest_digest(normalized) == manifest_sha,
            "Gate manifest SHA-256 mismatch",
        )
        checks.append("gate_manifest")
        for gid, gres in sorted((art.get("gate_results") or {}).items()):
            _require(gres.get("gate_manifest_sha256") == manifest_sha, f"Gate {gid} manifest mismatch")
            _require(gres.get("env_fingerprint") == normalized["env_fingerprint"], f"Gate {gid} env mismatch")
            if src_sha:
                _require(gres.get("candidate_source_sha256") == src_sha, f"Gate {gid} source mismatch")
            if bin_sha:
                _require(gres.get("candidate_binary_sha256") == bin_sha, f"Gate {gid} binary mismatch")
            rep_path = gres.get("report_path")
            if rep_path:
                rp = Path(rep_path)
                _require(rp.is_file(), f"Gate {gid} report missing: {rp}")
                _require(digest(rp.read_bytes()) == gres.get("report_sha256"), f"Gate {gid} report SHA mismatch")
            checks.append(f"gate:{gid}")

    pre = art.get("preplay_plan")
    ev = art.get("paired_evaluation")
    if isinstance(manifest, dict) and isinstance(pre, dict):
        for spec in manifest.get("gates") or []:
            if spec.get("kind") == "live_paired" and spec.get("config_sha256"):
                _require(
                    pre.get("raw_sha256") == spec["config_sha256"],
                    f"Gate {spec['gate_id']!r} pre-play raw_sha256 does not match frozen config_sha256",
                )
    plan_data = None
    report_data = None
    if ev is not None:
        _require(isinstance(pre, dict) and isinstance(ev, dict), "Missing pre-play freeze for paired evidence")
        man_path = Path(ev["manifest"])
        rep_path = Path(ev["report"])
        _require(man_path.is_file(), f"Paired manifest missing: {man_path}")
        _require(rep_path.is_file(), f"Paired report missing: {rep_path}")
        man_raw = man_path.read_bytes()
        rep_raw = rep_path.read_bytes()
        _require(digest(man_raw) == ev["manifest_sha256"], "Paired manifest SHA mismatch")
        _require(digest(rep_raw) == ev["report_sha256"], "Paired report SHA mismatch")
        plan_data = json.loads(man_raw)
        report_data = json.loads(rep_raw)
        _require(
            pre.get("cohort_sha256") == ev.get("cohort_sha256") == ev.get("preplay_cohort_sha256") == job_mod._cohort_digest(plan_data),
            "Paired cohort SHA mismatch",
        )
        store_ro = job_mod.JobStore(db_file, read_only=True)
        _require(pre.get("rules") == ev.get("rules") == plan_data.get("rules"), "Paired rules mismatch")
        _require(src_sha == ev.get("candidate_sha256") == plan_data.get("candidate_sha256"), "Paired source mismatch")
        _require(all(report_data.get(k) == ev.get(k) for k in ("verdict", "complete", "mean_gain")),
                 "Paired evaluation mismatch")
        prod_mod = job_mod.load_product(record["product"])
        with tickets.read_only(db_file) as db:
            loaded = store_ro._verify_paired_provenance(db, job_id, plan_data, pre)
            recomputed = paired.evaluate(prod_mod, plan_data, preloaded=loaded)
            store_ro._verify_paired_provenance(db, job_id, plan_data, pre, recomputed, preloaded=loaded)
        _require(
            dict(recomputed, kind="paired", product=prod_mod.ID, manifest_sha256=ev["manifest_sha256"]) == report_data,
            "Recomputed paired report does not match saved report",
        )
        checks.append("paired_provenance")

    exp_dir = root / "products" / record["product"] / "experiments"
    gates_pub = exp_dir / f"{record['ticket_id']}.gates.json"
    if strict_publication:
        _require(manifest is not None or ev is not None, "No evidence to publish")
        history = exp_dir.parent / "history" / "tickets.json"
        _require(history.is_file() and record["ticket_id"] in json.loads(history.read_bytes()),
                 "Missing published ticket history")
        checks.append("published_ticket_history")
        if manifest is not None:
            _require(gates_pub.is_file(), "Missing published gates.json")
    if gates_pub.is_file() and manifest is not None:
        pub_g = json.loads(gates_pub.read_text(encoding="utf-8"))
        _require(pub_g.get("job_id") == job_id, "Published gates.json job_id mismatch")
        _require(pub_g.get("gate_manifest_sha256") == manifest_sha, "Published gates.json manifest SHA mismatch")
        _require(pub_g.get("gate_manifest") == normalized, "Published gate manifest mismatch")
        for key in ("ticket_id", "product"):
            _require(pub_g.get(key) == record[key], f"Published gates.json {key} mismatch")
        for key in ("candidate_source_sha256", "candidate_binary_sha256"):
            _require(pub_g.get(key) == art.get(key), f"Published gates.json {key} mismatch")
        expected_results = {
            gid: {k: v for k, v in rec.items() if k != "report_path"}
            for gid, rec in (art.get("gate_results") or {}).items()
        }
        _require(pub_g.get("gate_results") == expected_results, "Published gates.json gate_results mismatch")
        pub_rev = pub_g.get("review")
        job_rev = art.get("review")
        if job_rev is None:
            _require(pub_rev is None, "Published gates.json has unexpected review")
        else:
            _require(isinstance(pub_rev, dict), "Published gates.json missing review")
            for key in ("reviewer", "verdict", "note", "time", "candidate_source_sha256",
                        "candidate_binary_sha256", "gate_manifest_sha256", "gate_result_digests",
                        "paired_manifest_sha256", "paired_cohort_sha256", "rules"):
                _require(key in pub_rev and pub_rev[key] == job_rev.get(key),
                         f"Published gates.json review.{key} mismatch")
            if job_rev.get("verdict") == "approved":
                verifier = job_mod.JobStore(db_file, read_only=True)
                rules, _, digests = verifier._verify_gate_bundle(record)
                _require(pub_rev["gate_result_digests"] == digests, "Reviewed gate digests are stale")
                _require(pub_rev["rules"] == rules, "Reviewed rules are stale")
                _require(pub_rev["paired_manifest_sha256"] == (ev or {}).get("manifest_sha256")
                         and pub_rev["paired_cohort_sha256"] == (pre or {}).get("cohort_sha256"),
                         "Reviewed paired evidence is stale")
        checks.append("published_gates")

    summary_pub = exp_dir / f"{record['ticket_id']}.paired-summary.json"
    if plan_data is not None:
        paired_pub = exp_dir / f"{record['ticket_id']}.paired.json"
        plan_pub = exp_dir / f"{record['ticket_id']}.plan.json"
        if strict_publication or paired_pub.exists() or plan_pub.exists():
            expected_pair, expected_plan = publish.paired_artifacts(
                plan_data, report_data, record["ticket_id"], record["product"])
            for path, expected in ((paired_pub, expected_pair), (plan_pub, expected_plan)):
                if strict_publication or path.exists():
                    _require(path.is_file(), f"Missing published {path.name}")
                    _require(json.loads(path.read_bytes()) == expected, f"Published {path.name} mismatch")
                    checks.append(f"published:{path.name}")
        readme = publish.experiment_readme(root, record)
        text = readme.read_bytes().decode() if readme.is_file() else ""
        marked = publish.marked_summary(text)
        if strict_publication or marked:
            _require(summary_pub.is_file(), "Missing published paired-summary.json")
        if summary_pub.is_file():
            raw_summary = summary_pub.read_bytes()
            pub_s = json.loads(raw_summary)
            _require(isinstance(pub_s, dict), "Invalid paired-summary.json")
            for key in ("by_option", "by_opponent"):
                _require(isinstance(pub_s.get(key, {}), dict), f"Invalid {key} grouping")
            expected_s = publish.summarize_paired_report(
                plan_data, report_data, job_record=record,
                original_plan_sha256=pre.get("raw_sha256"), report_sha256=ev.get("report_sha256"),
                group_option=pub_s.get("by_option", {}).get("option"),
                group_opponent=pub_s.get("by_opponent", {}).get("opponent_id"),
            )
            _require(pub_s == expected_s, "Published paired-summary.json mismatch")
            checks.append("published_paired_summary")
            if marked:
                expected_text = publish.render_readme(text, expected_s, digest(raw_summary))
                _require(text == expected_text, "Generated README paired summary mismatch")
                checks.append("published_readme")

    release_ready = False
    try:
        store_ro = job_mod.JobStore(db_file, read_only=True)
        store_ro._assert_release_ready(record)
        release_ready = True
    except job_mod.JobError:
        release_ready = False

    return {
        "verdict": "PASS",
        "release_ready": release_ready,
        "job_id": job_id,
        "ticket_id": record["ticket_id"],
        "product": record["product"],
        "state": record["state"],
        "stage": record["stage"],
        "checks": checks,
    }


def main(argv=None):
    if not __debug__:
        raise RuntimeError("Run factory.audit without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job_id")
    parser.add_argument("--db", type=Path, default=tickets.DATABASE)
    parser.add_argument("--scheduler-db", type=Path, default=scheduler_mod.DATABASE)
    parser.add_argument("--allow-pending", action="store_true")
    parser.add_argument("--strict-publication", action="store_true")
    args = parser.parse_args(argv)
    try:
        out = audit_job(
            args.job_id,
            db_path=args.db,
            scheduler_db=args.scheduler_db,
            require_no_pending=not args.allow_pending,
            strict_publication=args.strict_publication,
        )
        print(json.dumps(out, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
