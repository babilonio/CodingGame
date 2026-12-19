"""Offline screening tests. The fake history differs from both fresh results."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from products.code_royale import adapter
from unittest.mock import patch

from factory.cli import main
from factory.paired import evaluate


class PairedTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.plan = dict(rules="bronze-v1", baseline_sha256="b" * 64, candidate_sha256="c" * 64,
                         min_pairs=1, min_gain=0.5, pairs=[])
        self.add_pair(10, seat=1)

    def add_pair(self, game_id, seat=0):
        pair = dict(game_id=game_id, options=f"seed={game_id}", seat=seat, opponent=17)
        original = dict(pair, scores=[20, 0], turns=52)
        self.plan["pairs"].append(pair)
        for offset, role in enumerate(("baseline", "candidate"), 1):
            agents = [{"index": seat, "me": True}, {"index": 1 - seat, "agent_id": 17}]
            frames = [{"frame": 0}, {"frame": 1, "agent": 0, "stdout": "WAIT\nTRAIN"},
                      {"frame": 2, "agent": 1, "stdout": "WAIT\nTRAIN"}]
            scores = [0, 0]
            if role == "candidate":
                scores[seat] = 15
            log = dict(game_id=game_id + offset, agents=agents, frames=frames,
                       game_options=pair["options"], scores=scores)
            report = dict(kind="test-game", rules=self.plan["rules"], original=original,
                          language="C++", sha256=self.plan[role + "_sha256"],
                          response=dict(status="done", log=log))
            path = self.root / f"{game_id}-{role}.json"
            path.write_text(json.dumps(report))
            pair[role] = str(path)

    def change(self, keys, value, role="candidate", pair=0):
        path = Path(self.plan["pairs"][pair][role])
        report = json.loads(path.read_text())
        node = report
        for key in keys[:-1]:
            node = node[key]
        node[keys[-1]] = value
        path.write_text(json.dumps(report))

    def check(self, expected):
        result = evaluate(adapter, self.plan)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["verdict"], expected, result)
        if expected != "PASS":
            self.assertTrue(result["reasons"])
        return result

    def test_cli_writes_all_decisions(self):
        plan = self.root / "plan.json"
        plan.write_text(json.dumps(self.plan))
        with patch("products.code_royale.adapter.RUNS", self.root / "runs"), patch.object(
            sys, "argv", ["royale", "paired", str(plan)]
        ):
            self.assertEqual(main(adapter), 0)
            self.change(("response", "log", "scores"), [25, 0])
            self.assertEqual(main(adapter), 1)
            plan.write_text("invalid json")
            self.assertEqual(main(adapter), 2)
        reports = list((self.root / "runs").glob("paired-*.json"))
        self.assertEqual(len(reports), 3)
        self.assertEqual({json.loads(p.read_text())["verdict"] for p in reports},
                         {"PASS", "FAIL", "INCONCLUSIVE"})

    def test_draw_to_win_in_seat_one(self):
        result = self.check("PASS")
        self.assertEqual(result["mean_gain"], 0.5)
        self.assertEqual(result["improved"], 1)

    def test_threshold_uses_all_pairs(self):
        self.add_pair(20)
        self.change(("response", "log", "scores"), [0, 5], pair=1)
        result = self.check("FAIL")
        self.assertEqual(result["mean_gain"], 0)
        self.assertEqual(result["worsened"], 1)

    def test_insufficient_evidence(self):
        self.plan["min_pairs"] = 2
        self.check("INCONCLUSIVE")

    def test_invalid_plan(self):
        for key, value in (("min_pairs", True), ("min_gain", float("nan")), ("rules", ""),
                           ("baseline_sha256", "c" * 64), ("pairs", [])):
            with self.subTest(key=key):
                self.assertEqual(evaluate(adapter, dict(self.plan, **{key: value}))["verdict"], "INCONCLUSIVE")

    def test_missing_and_malformed_evidence(self):
        path = Path(self.plan["pairs"][0]["baseline"])
        for bad in ("{}", "[]", "{"):
            path.write_text(bad)
            self.check("INCONCLUSIVE")
        path.unlink()
        self.check("INCONCLUSIVE")

    def test_mismatch_and_incomplete_trace(self):
        path = Path(self.plan["pairs"][0]["candidate"])
        before = path.read_text()
        for keys, value in [
            (("rules",), "wood"), (("failure",), "RuntimeError"), (("sha256",), "b" * 64), (("original", "seat"), 0),
            (("original", "game_id"), 11), (("response", "status"), "failed"),
            (("response", "log", "game_options"), "seed=11"),
            (("response", "log", "agents", 0, "me"), False),
            (("response", "log", "agents", 1, "agent_id"), 18),
            (("response", "log", "frames"), [{"agent": 1}]),
            (("response", "log", "frames", 2, "frame"), 1),
            (("response", "log", "frames", 2, "agent"), 0),
            (("response", "log", "scores"), [20, 45]),
            (("response", "log", "game_id"), 10),
            (("response", "log", "game_id"), 11),
        ]:
            with self.subTest(keys=keys):
                path.write_text(before)
                self.change(keys, value)
                self.check("INCONCLUSIVE")

    def test_duplicate_original_and_reused_replay(self):
        self.add_pair(20)
        self.change(("response", "log", "game_id"), 12, pair=1)
        self.check("INCONCLUSIVE")
        self.plan["pairs"][1] = self.plan["pairs"][0].copy()
        self.check("INCONCLUSIVE")

    def test_candidate_fault_overrides_missing_baseline(self):
        Path(self.plan["pairs"][0]["baseline"]).unlink()
        self.change(("response", "log", "scores"), [50, -1])
        self.check("FAIL")

    def test_mismatch_blocks_attribution(self):
        self.change(("response", "log", "scores"), [50, -1])
        self.change(("response", "log", "game_options"), "seed=11")
        self.check("INCONCLUSIVE")

    def test_missing_pair_cannot_be_dropped(self):
        self.add_pair(20)
        Path(self.plan["pairs"][1]["baseline"]).unlink()
        result = self.check("INCONCLUSIVE")
        self.assertEqual(result["complete"], 1)
        self.assertIsNone(result["mean_gain"])

    def test_candidate_frame_error(self):
        self.change(("response", "log", "frames", 2, "error"), {"message": "crash"})
        self.check("FAIL")

    def test_opponent_and_baseline_faults(self):
        self.change(("response", "log", "scores"), [-1, 25])
        self.check("INCONCLUSIVE")
        self.change(("response", "log", "scores"), [25, -1], role="baseline")
        self.check("INCONCLUSIVE")
