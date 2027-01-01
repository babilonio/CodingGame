import hashlib
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
WW008_SHA256 = "726586f4e2aa9d53f7eb5633d6dc33b7473baa6c3bb2e658a6d1e0910763ce6f"


class Ww008CandidateTests(unittest.TestCase):
    def test_candidate_digest_matches_qualified_source(self):
        data = (HERE / "candidate.cpp").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), WW008_SHA256)

    def test_plan_freezes_qualification_seeds(self):
        plan = (HERE / "plan.json").read_text()
        self.assertIn('"seed_start": 48', plan)
        self.assertIn('"seed_end": 79', plan)
        self.assertIn(WW008_SHA256, plan)
