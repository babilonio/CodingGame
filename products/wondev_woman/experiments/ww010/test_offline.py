import hashlib
from pathlib import Path
import subprocess
import unittest

from factory.interactive import interact

from products.wondev_woman.tests.test_loss_positions import lock_endgame, remaining_legal

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BINARY = ROOT / "build" / "wondev_woman" / "ww010-offline"
WW010_SHA256 = "6d91f03765d3a93e772285d93205e6469c8a0be6f78b0ed960c532149c73cc4f"


class Ww010OfflineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BINARY.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic",
             str(HERE / "candidate.cpp"), "-o", str(BINARY)],
            check=True,
        )

    def test_digest(self):
        digest = hashlib.sha256((HERE / "candidate.cpp").read_bytes()).hexdigest()
        self.assertEqual(digest, WW010_SHA256)

    def test_lock_endgames_keep_a_reply(self):
        cases = (
            (["144341", "343414", "312444", "144444", "444433", "344434"],
             [[(0, 5), (2, 2)], [(4, 1), (0, 3)]]),
            (["243324", "441444", "434434", "444444", "414224", "343234"],
             [[(2, 0), (3, 0)], [(1, 2), (4, 4)]]),
        )
        for rows, pos in cases:
            game = lock_endgame(rows, pos)
            reply = interact([str(BINARY)], [game.request(0, first=True)],
                             lines=1, first_timeout=1.0, turn_timeout=0.05)
            action = reply[0].lines[0]
            self.assertIn(action, game.legal_actions(0), action)
            self.assertGreater(remaining_legal(game, action), 0, action)
