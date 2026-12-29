"""Synthetic split integrity tests. No validation files or games are used."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import validation as v


class ValidationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fields = ("FREEZE", "SEEDS", "LEDGER", "SPLIT", "RESULT", "REVIEW")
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


if __name__ == "__main__":
    unittest.main()
