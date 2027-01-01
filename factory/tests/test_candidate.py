"""Offline tests for declared release-candidate resolution and checks."""

import json
from pathlib import Path
import tempfile
import unittest

from factory import candidate
from factory.tickets import ROOT


class CandidateManifestTests(unittest.TestCase):
    def test_wondev_woman_declares_ww002(self):
        info = candidate.resolve("wondev_woman")
        self.assertTrue(info["declared"])
        self.assertEqual(info["id"], "WW-002")
        self.assertEqual(info["sha256"], "40d1cbd3061a3834a89cc971e1cd68d0a89cdd33a87176e59a9380bc47555f55")
        self.assertEqual(info["source"], ROOT / "products/wondev_woman/experiments/ww002/candidate.cpp")
        self.assertFalse(info["strict_expected"])
        self.assertEqual(info["binary"], ROOT / "build/wondev_woman/release")

    def test_undeclared_product_keeps_baseline(self):
        info = candidate.resolve("code_royale")
        self.assertFalse(info["declared"])
        self.assertEqual(info["source"], ROOT / "products/code_royale/bot.cpp")
        self.assertTrue(info["strict_expected"])
        self.assertEqual(info["binary"], ROOT / "build/code_royale/bot")

    def test_rejects_path_escape_and_digest_mismatch(self):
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
            outside = root / "secret.cpp"
            outside.write_text("int main(){return 0;}\n", encoding="utf-8")
            (product / "experiments").mkdir()
            source = product / "experiments" / "candidate.cpp"
            source.write_text("int main(){return 1;}\n", encoding="utf-8")
            (product / "candidate.json").write_text(json.dumps({
                "id": "DEMO",
                "source": "experiments/candidate.cpp",
                "sha256": "0" * 64,
            }), encoding="utf-8")
            with self.assertRaises(candidate.CandidateError):
                candidate.resolve("code_royale", root=root)
