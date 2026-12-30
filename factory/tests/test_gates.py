"""Offline tests for pluggable versioned gate bundles (M3)."""

import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from factory import job, tickets
from factory.runner import digest


def _ticket_spec(key="G-001"):
    return dict(id=key, priority=1, title="Gate bundle", evidence="Matrix 1", criteria="Pass gates")


def _fake_product(root, *, puzzle_id="demo-puzzle"):
    def summarize(log, original):
        seat = original["seat"]
        scores = log["scores"]
        margin = scores[seat] - scores[1 - seat]
        return {
            "game_id": log["game_id"],
            "scores": scores,
            "turns": 10,
            "result": "won" if margin > 0 else ("lost" if margin < 0 else "draw"),
        }

    return SimpleNamespace(
        ID=puzzle_id,
        RUNS=root / "runs" / "demo",
        SOURCE=root / "base.cpp",
        summarize=summarize,
    )


def _make_send(puzzle_id, statement, cand_code, *, base_sha, cand_sha, submitted=None):
    rules = "Gold:" + digest(statement.encode("utf-8"))
    next_gid = [5000]
    subs = [] if submitted is None else list(submitted)

    def send(path, payload=None):
        if path == "/me":
            return {"user": "tester"}
        if path == f"/puzzles/{puzzle_id}":
            return {
                "league": "Gold",
                "statement": statement,
                "limits": {"requests": {"remaining": 50}},
            }
        if path == f"/limits?puzzle={puzzle_id}":
            return {
                "requests": {"remaining": 50},
                "submits": {"remaining": 5},
                "test_games": [{"name": "test_games_15m", "window_seconds": 900, "remaining": 20}],
            }
        if path == f"/puzzles/{puzzle_id}/test-games":
            gid = next_gid[0]
            next_gid[0] += 1
            is_cand = payload["code"] == cand_code
            scores = [10, 0] if is_cand else [0, 10]
            return {
                "status": "done",
                "test_game_id": gid,
                "limits": {
                    "requests": {"remaining": 40},
                    "test_games": [{"name": "test_games_15m", "window_seconds": 900, "remaining": 19}],
                },
                "log": {
                    "game_id": gid,
                    "scores": scores,
                    "game_options": "seed=1",
                    "agents": [
                        {"index": 0, "me": True},
                        {"index": 1, "me": False, "agent_id": 99},
                    ],
                },
            }
        if path == f"/puzzles/{puzzle_id}/submissions" and payload is None:
            return {"submissions": list(subs)}
        if path == f"/puzzles/{puzzle_id}/submissions" and payload is not None:
            new_id = 9001
            subs.insert(0, {"submission_id": new_id, "code": payload["code"]})
            return {"submission_id": new_id}
        if path.startswith(f"/puzzles/{puzzle_id}/submissions/"):
            sid = int(path.rsplit("/", 1)[1])
            found = next(s for s in subs if s["submission_id"] == sid)
            return {"submission_id": sid, "code": found["code"]}
        raise AssertionError(f"Unexpected path: {path}")

    return send, rules


class GateBundleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "runs" / "tickets.sqlite3"
        root_patch = patch.object(tickets, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.store = job.JobStore(self.db, ["demo"])
        self.store.queue.create("demo", _ticket_spec(), "factory")
        self.base_src = self.root / "base.cpp"
        self.base_src.write_text("int main(){return 1;}\n")
        self.src = self.root / "cand.cpp"
        self.src.write_text("int main(){return 0;}\n")
        self.bin = self.root / "cand"
        self.bin.write_bytes(b"ELF-DEMO-CAND")
        self.product = _fake_product(self.root)
        self.statement = "gold-statement"
        self.env_fp = "Gold:" + digest(self.statement.encode("utf-8"))
        self.matrix_rep = self.root / "matrix.json"
        self.matrix_rep.write_text('{"verdict":"PASS","games":92160}\n')
        self.latency_rep = self.root / "latency.json"
        self.latency_rep.write_text('{"turn_p99_ms":12.4}\n')
        self.custom_rep = self.root / "custom.json"
        self.custom_rep.write_text('{"ok":true}\n')
        self.cfg_sha = digest(b"frozen-gates-config")

    def _start_and_freeze(self, actor="coord"):
        j = self.store.start("G-001", actor, base_sha="a" * 40, budget={"max_games": 8, "max_submits": 1})
        self.store.freeze_candidate(j["job_id"], actor, self.src, self.bin)
        return j["job_id"]

    def test_manifest_validation_rejections(self):
        jid = self._start_and_freeze()
        valid_gate = {"gate_id": "mat", "kind": "offline_matrix", "required": True, "runner": "arena"}
        for bad in (
            [],
            {"manifest_version": 1, "env_fingerprint": self.env_fp, "gates": [valid_gate], "extra": 1},
            {"manifest_version": 2, "env_fingerprint": self.env_fp, "gates": [valid_gate]},
            {"manifest_version": 1, "env_fingerprint": " ", "gates": [valid_gate]},
            {"manifest_version": 1, "env_fingerprint": self.env_fp, "gates": []},
            {"manifest_version": 1, "env_fingerprint": self.env_fp, "gates": [dict(valid_gate, required=False)]},
            {"manifest_version": 1, "env_fingerprint": self.env_fp, "gates": [valid_gate, valid_gate]},
            {"manifest_version": 1, "env_fingerprint": self.env_fp, "gates": [dict(valid_gate, kind="unknown")]},
            {"manifest_version": 1, "env_fingerprint": self.env_fp, "gates": [dict(valid_gate, required=1)]},
            {"manifest_version": 1, "env_fingerprint": self.env_fp, "gates": [dict(valid_gate, config_sha256="bad")]},
            {"manifest_version": 1, "env_fingerprint": self.env_fp, "gates": [dict(valid_gate, gate_id="../bad")]},
            {"manifest_version": 1, "env_fingerprint": self.env_fp, "gates": [dict(valid_gate, extra=True)]},
        ):
            with self.subTest(bad=bad), self.assertRaises(job.JobError):
                self.store.freeze_gate_manifest(jid, "coord", bad)

    def test_multi_gate_release_without_legacy_strategy_check(self):
        jid = self._start_and_freeze()
        manifest = {
            "manifest_version": 1,
            "env_fingerprint": self.env_fp,
            "gates": [
                {
                    "gate_id": "matrix",
                    "kind": "offline_matrix",
                    "required": True,
                    "runner": "product.qualify",
                    "config_sha256": self.cfg_sha,
                },
                {"gate_id": "san", "kind": "sanitizer", "required": True, "runner": "asan_ubsan"},
                {"gate_id": "lat", "kind": "latency", "required": True, "runner": "protocol_latency"},
                {"gate_id": "live", "kind": "live_paired", "required": True, "runner": "factory.paired"},
                {"gate_id": "notes", "kind": "custom", "required": False, "runner": "extra_check"},
            ],
        }
        self.store.freeze_gate_manifest(jid, "coord", manifest)

        # live_paired cannot be manually recorded; missing config_sha256 / report are rejected.
        with self.assertRaisesRegex(job.JobError, "live_paired"):
            self.store.record_gate_result(jid, "coord", "live", "PASS", report_path=self.custom_rep)
        with self.assertRaisesRegex(job.JobError, "config_sha256"):
            self.store.record_gate_result(jid, "coord", "matrix", "PASS", report_path=self.matrix_rep)
        with self.assertRaisesRegex(job.JobError, "requires a report"):
            self.store.record_gate_result(jid, "coord", "lat", "PASS")

        # Missing required gates block approval.
        self.store.record_gate_result(
            jid, "coord", "matrix", "PASS", report_path=self.matrix_rep, config_sha256=self.cfg_sha
        )
        with self.assertRaisesRegex(job.JobError, "has no passing result"):
            self.store.record_review(jid, "reviewer", "approved", "too early")

        # Record sanitizer and latency; HOLD on optional gate still blocks approval.
        self.store.record_gate_result(jid, "coord", "san", "PASS")
        self.store.record_gate_result(jid, "coord", "lat", "PASS", report_path=self.latency_rep)
        self.store.record_gate_result(jid, "coord", "notes", "HOLD", report_path=self.custom_rep)

        send, rules = _make_send(
            self.product.ID,
            self.statement,
            self.src.read_text(),
            base_sha=digest(self.base_src.read_bytes()),
            cand_sha=digest(self.src.read_bytes()),
        )
        bad_plan = self.root / "bad.plan.json"
        bad_plan.write_text(
            json.dumps(
                {
                    "rules": "Silver:" + "0" * 64,
                    "baseline_sha256": digest(self.base_src.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.5,
                    "pairs": [{"game_id": 1, "seat": 0, "opponent": 99, "options": "seed=1"}],
                }
            )
        )
        with self.assertRaisesRegex(job.JobError, "gate manifest env_fingerprint"):
            self.store.run_paired_plan(jid, "coord", self.product, bad_plan, self.base_src, send=send)

        plan_file = self.root / "good.plan.json"
        plan_file.write_text(
            json.dumps(
                {
                    "rules": rules,
                    "baseline_sha256": digest(self.base_src.read_bytes()),
                    "candidate_sha256": digest(self.src.read_bytes()),
                    "min_pairs": 1,
                    "min_gain": 0.5,
                    "pairs": [{"game_id": 1, "seat": 0, "opponent": 99, "options": "seed=1"}],
                }
            )
        )
        result, _ = self.store.run_paired_plan(jid, "coord", self.product, plan_file, self.base_src, send=send)
        self.assertEqual(result["verdict"], "PASS")

        with self.assertRaisesRegex(job.JobError, "notes.*has not passed"):
            self.store.record_review(jid, "reviewer", "approved", "optional hold")

        self.store.record_gate_result(jid, "coord", "notes", "PASS", report_path=self.custom_rep)
        with self.assertRaisesRegex(job.JobError, "Independent reviewer"):
            self.store.record_review(jid, "coord", "approved", "self approve")

        reviewed = self.store.record_review(jid, "reviewer", "approved", "all gates verified")
        self.assertEqual(set(reviewed["artifacts"]["review"]["gate_result_digests"]), {"matrix", "san", "lat", "live", "notes"})
        self.assertNotIn("strategy_check", reviewed["artifacts"])

        rel = self.store.release(jid, "coord", self.product, authorized=True, send=send)
        self.assertTrue(rel["verified"])
        self.assertEqual(rel["submission_id"], 9001)
        self.assertEqual(rel["source_sha256"], digest(self.src.read_bytes()))

    def test_offline_only_manifest_release_and_invalidation_guards(self):
        jid = self._start_and_freeze()
        manifest = {
            "manifest_version": 1,
            "env_fingerprint": self.env_fp,
            "gates": [
                {"gate_id": "matrix", "kind": "offline_matrix", "required": True, "runner": "arena"},
                {"gate_id": "lat", "kind": "latency", "required": True, "runner": "latency"},
            ],
        }
        self.store.freeze_gate_manifest(jid, "coord", manifest)
        self.store.record_gate_result(jid, "coord", "matrix", "PASS", report_path=self.matrix_rep)
        self.store.record_gate_result(jid, "coord", "lat", "PASS", report_path=self.latency_rep)
        self.store.record_review(jid, "reviewer", "approved", "offline bundle approved")

        send, _ = _make_send(
            self.product.ID,
            self.statement,
            self.src.read_text(),
            base_sha=digest(self.base_src.read_bytes()),
            cand_sha=digest(self.src.read_bytes()),
        )

        # Tampering with an on-disk gate report blocks release.
        self.matrix_rep.write_text('{"verdict":"TAMPERED"}\n')
        with self.assertRaisesRegex(job.JobError, "report changed"):
            self.store.release(jid, "coord", self.product, authorized=True, send=send)
        self.matrix_rep.write_text('{"verdict":"PASS","games":92160}\n')

        # Recording a new result invalidates prior review.
        self.store.record_gate_result(jid, "coord", "lat", "PASS", report_path=self.latency_rep)
        self.assertNotIn("review", self.store.get(jid)["artifacts"])

        # Re-freezing identical manifest keeps gate results; changing manifest clears them.
        self.store.freeze_gate_manifest(jid, "coord", manifest)
        self.assertEqual(set(self.store.get(jid)["artifacts"]["gate_results"]), {"matrix", "lat"})
        changed_manifest = dict(manifest, gates=manifest["gates"][:1])
        self.store.freeze_gate_manifest(jid, "coord", changed_manifest)
        self.assertEqual(self.store.get(jid)["artifacts"]["gate_results"], {})

        # Re-freezing a changed candidate also clears gate results and review.
        self.store.record_gate_result(jid, "coord", "matrix", "PASS", report_path=self.matrix_rep)
        self.store.record_review(jid, "reviewer", "approved", "matrix approved")
        new_src = self.root / "cand2.cpp"
        new_src.write_text("int main(){return 2;}\n")
        self.store.freeze_candidate(jid, "coord", new_src, self.bin)
        art = self.store.get(jid)["artifacts"]
        self.assertEqual(art["gate_results"], {})
        self.assertNotIn("review", art)

        # Complete offline-only release for the new candidate.
        self.store.record_gate_result(jid, "coord", "matrix", "PASS", report_path=self.matrix_rep)
        self.store.record_review(jid, "reviewer", "approved", "offline only ok")
        rel = self.store.release(jid, "coord", self.product, authorized=True, send=send)
        self.assertTrue(rel["verified"])
        self.assertEqual(rel["source_sha256"], digest(new_src.read_bytes()))


if __name__ == "__main__":
    unittest.main()
