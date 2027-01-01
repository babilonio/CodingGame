import os
from pathlib import Path
import subprocess
import unittest

from factory.candidate import resolve
from products.wondev_woman.arena.session import play

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE_SRC = resolve("wondev_woman")["source"]
CANDIDATE_BIN = ROOT / "build/wondev_woman/release"
BASELINE_BIN = ROOT / "build/wondev_woman/bot"


def _ensure_bins():
    CANDIDATE_BIN.parent.mkdir(parents=True, exist_ok=True)
    flags = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic"]
    if not BASELINE_BIN.exists():
        subprocess.run([*flags, str(ROOT / "products/wondev_woman/bot.cpp"), "-o", str(BASELINE_BIN)],
                       check=True)
    subprocess.run([*flags, str(CANDIDATE_SRC), "-o", str(CANDIDATE_BIN)], check=True)


class SelfPlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _ensure_bins()

    def test_candidate_beats_greedy_without_faults(self):
        wins = losses = 0
        later = []
        for seed in range(6):
            for seat in (0, 1):
                cmds = [str(CANDIDATE_BIN), None] if seat == 0 else [None, str(CANDIDATE_BIN)]
                result = play(seed, cmds)
                self.assertEqual(result["faults"], [0, 0], result)
                cand = result["scores"][seat]
                opp = result["scores"][1 - seat]
                if cand > opp:
                    wins += 1
                elif cand < opp:
                    losses += 1
                later.extend(result["times"][seat][1:])
                if result["times"][seat]:
                    self.assertLess(result["times"][seat][0], 1000)
        self.assertGreaterEqual(wins, 10)
        self.assertEqual(losses, 0)
        if later:
            self.assertLess(max(later), 50)

    def test_candidate_survives_wood_protocol(self):
        result = play(3, [str(CANDIDATE_BIN), None], league="wood")
        self.assertEqual(result["faults"], [0, 0])
        self.assertGreaterEqual(result["plies"], 1)
