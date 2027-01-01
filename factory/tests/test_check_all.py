"""Offline tests for check-all reporting and exit status."""

import unittest
from unittest.mock import patch

from factory import check_all


class CheckAllTests(unittest.TestCase):
    def test_reports_every_product_and_fails_closed(self):
        calls = []

        def fake_make(product, target):
            calls.append((product, target))
            return product != "code_royale" or target != "phase2"

        with patch.object(check_all, "PRODUCTS", {"code_royale", "wondev_woman"}), \
             patch.object(check_all, "run_make", side_effect=fake_make), \
             patch("sys.stdout"):
            status = check_all.main()
        self.assertEqual(status, 1)
        self.assertIn(("code_royale", "phase2"), calls)
        self.assertIn(("wondev_woman", "phase2"), calls)
        self.assertIn(("wondev_woman", "candidate"), calls)

    def test_all_pass_returns_zero(self):
        with patch.object(check_all, "PRODUCTS", {"troll_farm"}), \
             patch.object(check_all, "run_make", return_value=True), \
             patch("sys.stdout"):
            self.assertEqual(check_all.main(), 0)
