"""Synthetic qualification split tests. No private layouts or games are used."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import qualify as q


class QualificationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fields = ("FREEZE", "SEEDS", "LEDGER", "SPLIT", "RESULT", "REVIEW",
                  "HISTORY", "VALIDATION")
        paths = {k: Path(tmp.name)/k for k in fields}
        config = patch.multiple(q, **paths, COUNTS={0:2, 1:2}, SIZE=4)
        config.start()
        self.addCleanup(config.stop)
        hp = patch.object(q.arena, "hp_for_seed", lambda n:n%2)
        hp.start()
        self.addCleanup(hp.stop)
        for path in (q.FREEZE, q.REVIEW, q.VALIDATION):
            path.write_text("test record")
        q.SEEDS.write_text("0\n1\n2\n3\n")

    def test_resume_and_reorder(self):
        original = q.allocate(set(), allow_new=True)
        self.assertEqual(original, q.allocate(set(), allow_new=False))
        q.SEEDS.write_text("1\n0\n2\n3\n")
        with self.assertRaisesRegex(ValueError, "record mismatch"):
            q.allocate(set(), allow_new=True)

    def test_historical_alias(self):
        with self.assertRaisesRegex(ValueError, "excluded canonical"):
            q.allocate({1<<48}, allow_new=True)
        self.assertFalse(q.LEDGER.exists())

    def test_wrong_balance(self):
        q.SEEDS.write_text("0\n2\n4\n5\n")
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            q.allocate(set(), allow_new=True)

    def test_no_redraw_after_interruption(self):
        q.allocate(set(), allow_new=True)
        q.SEEDS.unlink()
        with self.assertRaisesRegex(ValueError, "missing qualification split"):
            q.allocate(set(), allow_new=True)
        self.assertFalse(q.SEEDS.exists())

    def test_verify_does_not_spend(self):
        with self.assertRaisesRegex(ValueError, "missing private qualification ledger"):
            q.allocate(set(), allow_new=False)
        self.assertFalse(q.LEDGER.exists())

    def test_missing_matrix_does_not_play_on_verify(self):
        with patch.object(q.arena, "RUNS_DIR", q.RESULT.parent), \
                patch.object(q.arena, "run_or_load_matrix") as play:
            with self.assertRaisesRegex(ValueError, "qualification matrix missing"):
                q.matrix(None, "test", [], "panel", "external", 1, False)
            play.assert_not_called()

    def test_history_snapshot_and_tamper(self):
        used = {5,6,8}
        q.SEEDS.unlink()
        with patch.object(q, "check_validation", return_value=({5,6}, [8])), \
                patch.object(q, "exclusions", return_value=used), \
                patch.object(q.prior.history.splits, "effective_seed_48", side_effect=lambda n:n), \
                patch.object(q.prior.history.splits, "_sha256_seed_list", return_value="digest"), \
                patch.multiple(q, EXCLUDED=3, EXCLUSION_SHA256="digest"):
            self.assertEqual(q.historical(True), used)
            q.HISTORY.write_text("[4,6,8]")
            with self.assertRaisesRegex(ValueError, "exclusion history changed"):
                q.historical(False)


if __name__ == "__main__":
    unittest.main()
