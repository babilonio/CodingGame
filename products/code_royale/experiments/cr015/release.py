"""One reviewed CR-015 official-API submission. `check` is read-only."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from factory import job, replay
from factory.runner import digest

SOURCE = HERE/"candidate.cpp"
BASELINE = ROOT/"products/code_royale/releases/42109365.cpp"
REVIEW = HERE/"review_release.json"
QUALIFICATION = HERE/"final_qualification.json"
LIVE = HERE/"live.json"
PRIVATE = ROOT/"runs/cr015/release"
INTENT = PRIVATE/"submit_intent.json"
RESULT = HERE/"release.json"
EXPECTED = "9a37d06fb6eb04c02dc18abdf3358df2430097747426624b8a194853dee5754b"
BASE_SHA = "35cd81c66f0b4a6b40677bb5e1cbfad6dcd46c5c443ee1442fb6bc22f820ef57"
RULES = "Gold:f6e907bb97d774da936065518b390ab12ca00d5ffd45410b4ac7ecec32f7df37"
PREVIOUS = 42109365


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp)/path.name
        staged.write_text(json.dumps(data, indent=2, sort_keys=True)+"\n")
        os.replace(staged, path)


def preflight():
    raw = SOURCE.read_bytes()
    require(len(raw) == 37923 and b"\r" not in raw and digest(raw) == EXPECTED,
            "CR-015 source lock failed")
    require(digest(BASELINE.read_bytes()) == BASE_SHA, "rollback source changed")
    review = json.loads(REVIEW.read_text())
    require(review["verdict"] == "APPROVED" and review.get("manual_api_approved") is True
            and review["candidate_sha256"] == EXPECTED, "manual API review is not approved")
    qualification = json.loads(QUALIFICATION.read_text())
    live = json.loads(LIVE.read_text())
    require(qualification["verdict"] == "PASS" and not qualification["failed_gates"]
            and qualification["sha256"] == EXPECTED, "qualification did not pass")
    require(live["verdict"] == "PASS" and live["candidate_faults"] == 0
            and live["candidate_sha256"] == EXPECTED and live["submissions"] == 0,
            "live diagnostic did not pass")
    me = job.submit_request("/me")
    require(isinstance(me, dict), "account verification failed")
    puzzle = job.submit_request("/puzzles/code-royale")
    rules = puzzle["league"]+":"+digest(puzzle["statement"].encode())
    require(rules == RULES, "live rules changed")
    limits = job.submit_request("/limits?puzzle=code-royale")
    job._check_submit_quota(limits)
    submissions = job.submit_request("/puzzles/code-royale/submissions").get("submissions", [])
    previous = int(submissions[0]["submission_id"]) if submissions else None
    released = json.loads(RESULT.read_text()) if RESULT.exists() else None
    expected_current = released["submission_id"] if released else PREVIOUS
    require(previous == expected_current, f"unexpected current submission {previous}")
    if released:
        readback = job.submit_request(f"/puzzles/code-royale/submissions/{previous}")
        require(digest(readback["code"].encode("utf-8")) == EXPECTED,
                "current released source does not match the reviewed candidate")
    return dict(account_verified=True, candidate_sha256=EXPECTED, source_bytes=len(raw),
                previous_submission_id=previous, rules=rules,
                limits=replay._format_limits(limits), reviewer=review["model"],
                release_readback_verified=bool(released))


def check():
    result = preflight()
    result.update(dry_run=True, submissions=0)
    print(json.dumps(result, indent=2, sort_keys=True))


def submit():
    require(not INTENT.exists() and not RESULT.exists(),
            "submission intent already exists; reconcile before any further action")
    ready = preflight()
    save(PRIVATE/"preflight.json", ready)
    intent = dict(ready, status="pending", created_at=datetime.now(timezone.utc).isoformat(),
                  token_source="submit-token" if (Path.home()/".config/codingame/submit-token").is_file()
                  else "token")
    save(INTENT, intent)  # Durable before the one POST.
    code = SOURCE.read_text(encoding="utf-8")
    previous = ready["previous_submission_id"]
    reconciled = False
    try:
        posted = job.submit_request("/puzzles/code-royale/submissions",
                                    {"language":"C++", "code":code})
        submission_id = int(posted["submission_id"])
    except Exception:
        after = job.submit_request("/puzzles/code-royale/submissions").get("submissions", [])
        latest = int(after[0]["submission_id"]) if after else None
        require(latest and latest != previous,
                "Submission outcome is unresolved and no new submission was found; do not retry")
        submission_id = latest
        reconciled = True
    intent.update(status="posted", submission_id=submission_id,
                  reconciled_after_error=reconciled)
    save(INTENT, intent)  # Preserve the ID before attempting readback.
    readback = job.submit_request(f"/puzzles/code-royale/submissions/{submission_id}")
    readback_sha = digest(readback["code"].encode("utf-8"))
    if readback_sha != EXPECTED:
        intent.update(status="readback_mismatch", readback_sha256=readback_sha)
        save(INTENT, intent)
        raise RuntimeError(f"Readback mismatch on {submission_id}: {readback_sha}")
    result = dict(candidate="CR-015", submission_id=submission_id,
                  previous_submission_id=previous, source_sha256=EXPECTED,
                  readback_sha256=readback_sha, verified=True,
                  reconciled_after_error=reconciled, rules=ready["rules"],
                  reviewer=ready["reviewer"], mechanism="manual official API with Neon approval",
                  submissions=1)
    intent.update(status="completed", readback_sha256=readback_sha)
    save(INTENT, intent)
    archive = ROOT/f"products/code_royale/releases/{submission_id}.cpp"
    with archive.open("x", encoding="utf-8", newline="\n") as out:
        out.write(code)
    require(digest(archive.read_bytes()) == EXPECTED, "release archive mismatch")
    save(RESULT, result)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "submit"))
    args = parser.parse_args()
    check() if args.action == "check" else submit()
