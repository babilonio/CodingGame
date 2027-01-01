"""Candidate mutation runs must apply at least one defect."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from factory import mutations


class CandidateMutationTests(unittest.TestCase):
    def test_zero_mutations_fail_when_required(self):
        product = SimpleNamespace(
            SOURCE=__file__,
            CANDIDATE=__file__,
            MUTATIONS=[],
        )
        with patch.object(mutations, "check"):
            with self.assertRaisesRegex(RuntimeError, "No mutations ran"):
                mutations.run(product, require_applied=True)
