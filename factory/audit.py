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


def _ro_connect(db_path: Path):
    conn = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def audit_job(
    job_id,
    *,
    db_path=tickets.DATABASE,
    scheduler_db=scheduler_mod.DATABASE,
    repo_root=ROOT,
    require_no_pending=True,
):
    """Audit a job record, its on-disk reports, paired provenance, and published summaries."""
    root = Path(repo_root).resolve()
    db_file = Path(db_path).resolve()
    _require(db_file.is_file(), f"Job database missing: {db_file}")

    with _ro_connect(db_file) as db:
        row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        _require(row is not None, f"Unknown job: {job_id}")
        record = job_mod.JobStore._decode(row)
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
            with _ro_connect(sched_file) as sdb:
                sched_pending = sdb.execute(
                    "SELECT op_id, state FROM account_ops WHERE state IN ('pending','blocked_manual')"
                ).fetchall()
            _require(
                not sched_pending,
                f"Scheduler has unresolved ops: {[(r['op_id'], r['state']) for r in sched_pending]}",
            )

    art = record["artifacts"]
    checks = []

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
    if isinstance(pre, dict) and isinstance(ev, dict):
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
        store_ro = object.__new__(job_mod.JobStore)
        prod_mod = job_mod.load_product(record["product"])
        with _ro_connect(db_file) as db:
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
    if gates_pub.is_file() and manifest is not None:
        pub_g = json.loads(gates_pub.read_text(encoding="utf-8"))
        _require(pub_g.get("job_id") == job_id, "Published gates.json job_id mismatch")
        _require(pub_g.get("gate_manifest_sha256") == manifest_sha, "Published gates.json manifest SHA mismatch")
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
            for key in ("reviewer", "verdict", "candidate_source_sha256", "candidate_binary_sha256", "gate_manifest_sha256"):
                _require(pub_rev.get(key) == job_rev.get(key), f"Published gates.json review.{key} mismatch")
        checks.append("published_gates")

    summary_pub = exp_dir / f"{record['ticket_id']}.paired-summary.json"
    if summary_pub.is_file() and plan_data is not None and report_data is not None:
        pub_s = json.loads(summary_pub.read_text(encoding="utf-8"))
        group_opt = (pub_s.get("by_option") or {}).get("option") if isinstance(pub_s.get("by_option"), dict) else None
        expected_s = publish.summarize_paired_report(
            plan_data,
            report_data,
            job_record=record,
            ticket_id=record["ticket_id"],
            original_plan_sha256=pre.get("raw_sha256"),
            report_sha256=ev.get("report_sha256"),
            group_option=group_opt,
        )
        for key in (
            "verdict",
            "complete",
            "improved",
            "unchanged",
            "worsened",
            "mean_gain",
            "policy",
            "ticket_id",
            "job_id",
            "cohort_sha256",
            "original_plan_sha256",
            "report_sha256",
            "games_used",
            "baseline",
            "candidate",
            "by_seat",
        ):
            _require(pub_s.get(key) == expected_s.get(key), f"Published paired-summary.json {key} mismatch")
        if "by_option" in pub_s or "by_option" in expected_s:
            _require(
                pub_s.get("by_option") == expected_s.get("by_option"),
                "Published paired-summary.json by_option mismatch",
            )
        checks.append("published_paired_summary")

    release_ready = False
    rev = art.get("review")
    if (
        manifest is not None
        and isinstance(rev, dict)
        and rev.get("verdict") == "approved"
        and rev.get("candidate_source_sha256") == src_sha
        and rev.get("candidate_binary_sha256") == bin_sha
        and rev.get("gate_manifest_sha256") == manifest_sha
    ):
        try:
            store_ro = object.__new__(job_mod.JobStore)
            store_ro._validate_gate_bundle(record, manifest, manifest_sha)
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
    args = parser.parse_args(argv)
    try:
        out = audit_job(
            args.job_id,
            db_path=args.db,
            scheduler_db=args.scheduler_db,
            require_no_pending=not args.allow_pending,
        )
        print(json.dumps(out, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
