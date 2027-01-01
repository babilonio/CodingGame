import hashlib
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
V1_SHA256 = "40d1cbd3061a3834a89cc971e1cd68d0a89cdd33a87176e59a9380bc47555f55"


class Ww002ImportTests(unittest.TestCase):
    def test_imported_candidate_matches_submission_digest(self):
        data = (HERE / "candidate.cpp").read_bytes()
        self.assertEqual(len(data), 24483)
        self.assertEqual(hashlib.sha256(data).hexdigest(), V1_SHA256)

    def test_ww001_stays_frozen(self):
        ww001 = HERE.parent / "ww001" / "candidate.cpp"
        digest = hashlib.sha256(ww001.read_bytes()).hexdigest()
        self.assertEqual(digest, "d6b414e870dab6290d5f476c8bbc6df907ee4577bee3a4eb3f5f9b037a9525ef")
