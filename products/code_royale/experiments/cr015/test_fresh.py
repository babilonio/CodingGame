"""Synthetic split integrity tests. No validation files or games are used."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch

import fresh as v


class ValidationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fields = ("FREEZE", "SEEDS", "LEDGER", "SPLIT", "RESULT", "REVIEW", "HISTORY")
        paths = {k: Path(tmp.name)/k for k in fields}
        config = patch.multiple(v, **paths, COUNTS={0: 2, 1: 2}, SIZE=4)
        config.start()
        self.addCleanup(config.stop)
        hp = patch.object(v.arena, "hp_for_seed", lambda n: n % 2)
        hp.start()
        self.addCleanup(hp.stop)
        v.FREEZE.write_text("test freeze")
        v.REVIEW.write_text("test review")
        v.SEEDS.write_text("0\n1\n2\n3\n")

    def test_resume_and_reorder(self):
        original = v.allocate(set(), allow_new=True)
        self.assertEqual(original, v.allocate(set(), allow_new=False))
        v.SEEDS.write_text("1\n0\n2\n3\n")
        with self.assertRaisesRegex(ValueError, "record mismatch"):
            v.allocate(set(), allow_new=True)

    def test_historical_alias(self):
        with self.assertRaisesRegex(ValueError, "excluded canonical"):
            v.allocate({1 << 48}, allow_new=True)
        self.assertFalse(v.LEDGER.exists())

    def test_wrong_balance(self):
        v.SEEDS.write_text("0\n2\n4\n5\n")
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            v.allocate(set(), allow_new=True)

    def test_no_redraw_after_loss(self):
        v.allocate(set(), allow_new=True)
        v.SEEDS.unlink()
        with self.assertRaisesRegex(ValueError, "missing validation split"):
            v.allocate(set(), allow_new=True)
        self.assertFalse(v.SEEDS.exists())

    def test_changed_review(self):
        v.allocate(set(), allow_new=True)
        v.REVIEW.write_text("changed")
        with self.assertRaisesRegex(ValueError, "record mismatch"):
            v.allocate(set(), allow_new=False)

    def test_verify_does_not_spend(self):
        with self.assertRaisesRegex(ValueError, "missing private ledger"):
            v.allocate(set(), allow_new=False)
        self.assertFalse(v.LEDGER.exists())

    def test_history_snapshot_and_tamper(self):
        used = {5, 6, 8}
        v.SEEDS.unlink()
        v.FREEZE.write_text(json.dumps(dict(excluded=len(used),
            exclusion_sha256=v.prior.history.splits._sha256_seed_list(used))))
        with patch.object(v, "exclusions", return_value=used):
            self.assertEqual(v.historical(True), used)
        v.SEEDS.write_text("0\n1\n2\n3\n")
        self.assertEqual(v.historical(False), used)
        v.HISTORY.write_text("[4,6,8]")
        with self.assertRaisesRegex(ValueError, "exclusion history changed"):
            v.historical(False)
        v.HISTORY.unlink()
        with self.assertRaisesRegex(ValueError, "missing pre-allocation history"):
            v.historical(True)

    def test_both_reviews_bound_to_frozen_inputs(self):
        f = dict(candidate_sha256="bot", development_sha256="dev", runner_manifest_sha256="runner")
        r = dict(f, freeze_sha256=v.FROZEN, verdict="PASS",
                 reviews=[dict(model=m, verdict="PASS") for m in
                          ("opencode-go/kimi-k3.1-pro", "gemini-4-neon")])
        v.check_review(r, f)
        for key in (*f.keys(), "freeze_sha256", "verdict"):
            with self.assertRaisesRegex(ValueError, "review binding"):
                v.check_review({**r,key:"changed"}, f)
        r["reviews"][1]["verdict"] = "BLOCK"
        with self.assertRaisesRegex(ValueError, "reviews not cleared"):
            v.check_review(r, f)

    def test_missing_matrix_does_not_play_on_verify(self):
        with patch.object(v.arena, "RUNS_DIR", v.RESULT.parent), \
                patch.object(v.arena, "run_or_load_matrix") as play:
            with self.assertRaisesRegex(ValueError, "validation matrix missing"):
                v.matrix(None,"test",[],"panel","external",1,False)
            play.assert_not_called()


if __name__ == "__main__":
    unittest.main()
