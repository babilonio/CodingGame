"""Offline tests for declared release-candidate resolution and checks."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from factory import candidate
from factory.job import _verify_strict_expected
from factory.tickets import ROOT
from products.wondev_woman import adapter as wondev


class CandidateManifestTests(unittest.TestCase):
    def test_wondev_woman_declares_release_candidate(self):
        manifest = json.loads((ROOT / "products/wondev_woman/candidate.json").read_text())
        info = candidate.resolve("wondev_woman")
        self.assertTrue(info["declared"])
        self.assertEqual(info["id"], manifest["id"])
        self.assertEqual(info["sha256"], manifest["sha256"])
        self.assertEqual(info["source"], ROOT / "products/wondev_woman" / manifest["source"])
        self.assertFalse(info["strict_expected"])
        self.assertEqual(info["binary"], ROOT / "build/wondev_woman/release")

    def test_job_verify_uses_candidate_aware_checks(self):
        source = ROOT / "products/wondev_woman/experiments/ww008/candidate.cpp"
        baseline = ROOT / "products/wondev_woman/bot.cpp"
        self.assertFalse(_verify_strict_expected("wondev_woman", source))
        self.assertTrue(_verify_strict_expected("wondev_woman", baseline))
        self.assertTrue(_verify_strict_expected("code_royale", ROOT / "products/code_royale/bot.cpp"))

    def test_undeclared_product_keeps_baseline(self):
        info = candidate.resolve("code_royale")
        self.assertFalse(info["declared"])
        self.assertEqual(info["source"], ROOT / "products/code_royale/bot.cpp")
        self.assertTrue(info["strict_expected"])
        self.assertEqual(info["binary"], ROOT / "build/code_royale/bot")

    def test_rejects_path_escape_missing_digest_and_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            product = root / "products" / "code_royale"
            product.mkdir(parents=True)
            (product / "bot.cpp").write_text("int main(){}\n", encoding="utf-8")
            (product / "candidate.json").write_text(json.dumps({
                "source": "../secret.cpp",
                "sha256": "0" * 64,
            }), encoding="utf-8")
            with self.assertRaises(candidate.CandidateError):
                candidate.resolve("code_royale", root=root)
            (product / "experiments").mkdir()
            source = product / "experiments" / "candidate.cpp"
            source.write_text("int main(){return 1;}\n", encoding="utf-8")
            (product / "candidate.json").write_text(json.dumps({
                "id": "DEMO",
                "source": "experiments/candidate.cpp",
            }), encoding="utf-8")
            with self.assertRaises(candidate.CandidateError):
                candidate.resolve("code_royale", root=root)
            (product / "candidate.json").write_text(json.dumps({
                "id": "DEMO",
                "source": "experiments/candidate.cpp",
                "sha256": "0" * 64,
            }), encoding="utf-8")
            with self.assertRaises(candidate.CandidateError):
                candidate.resolve("code_royale", root=root)

    def test_essential_score_move_allows_build_direction(self):
        expected = ("MOVE&BUILD 0 E W",)
        self.assertTrue(wondev.match_candidate_decision(
            "score-now", expected, ("MOVE&BUILD 0 E SW",)))
        self.assertFalse(wondev.match_candidate_decision(
            "score-now", expected, ("MOVE&BUILD 0 N SW",)))
        self.assertTrue(wondev.match_candidate_decision(
            "gold-open", ("PUSH&BUILD 0 NE E",), ("MOVE&BUILD 0 SE SW",)))

    def test_check_product_requires_candidate_mutations(self):
        info = {
            "product": "wondev_woman",
            "declared": True,
            "id": "WW-002",
            "source": ROOT / "products/wondev_woman/experiments/ww002/candidate.cpp",
            "sha256": "40d1cbd3061a3834a89cc971e1cd68d0a89cdd33a87176e59a9380bc47555f55",
            "binary": ROOT / "build/wondev_woman/release",
            "strict_expected": False,
        }
        with patch.object(candidate, "resolve", return_value=info), \
             patch.object(candidate, "compile_candidate", return_value=info["binary"]), \
             patch.object(candidate, "load_adapter", return_value=wondev), \
             patch("factory.candidate.check") as check_mock, \
             patch("factory.candidate.mutate") as mutate_mock, \
             patch.object(wondev, "check_release_candidate"):
            candidate.check_product("wondev_woman")
            check_mock.assert_called()
            kwargs = mutate_mock.call_args.kwargs
            self.assertEqual(kwargs["mutations"], wondev.CANDIDATE_MUTATIONS)
            self.assertTrue(kwargs["require_applied"])
            self.assertFalse(kwargs["strict_expected"])
