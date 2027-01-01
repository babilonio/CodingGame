"""Regression positions extracted from Gold WonderBoss loss patterns."""
from pathlib import Path
import subprocess
import unittest

from factory.candidate import resolve
from factory.interactive import interact

from products.wondev_woman.arena.referee import Game

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE = resolve("wondev_woman")["source"]
BINARY = ROOT / "build/wondev_woman/loss-positions"


def _compile():
    BINARY.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic",
         str(CANDIDATE), "-o", str(BINARY)],
        check=True,
    )


def _ask(game):
    reply = interact([str(BINARY)], [game.request(0, first=True)],
                     lines=1, first_timeout=1.0, turn_timeout=0.05)
    first = reply[0]
    return first.lines[0] if hasattr(first, "lines") else first


def _blank():
    game = Game(0, "gold")
    game.size = 6
    game.height = [[0] * 6 for _ in range(6)]
    game.units_per_player = 2
    game.can_push = True
    game.fog = True
    return game


def score_now():
    game = _blank()
    game.height[2][2] = 3
    game.height[2][3] = 3
    game.pos = [[(2, 2), (5, 5)], [(0, 0), (0, 1)]]
    return game


def keep_exit():
    game = _blank()
    game.height = [[4] * 6 for _ in range(6)]
    for x, y, h in (
        (2, 2, 3), (1, 2, 3), (3, 2, 3),
        (1, 1, 2), (1, 3, 2), (3, 1, 2), (3, 3, 2),
        (0, 5, 1), (5, 0, 0), (5, 1, 0), (4, 0, 0),
    ):
        game.height[y][x] = h
    game.pos = [[(2, 2), (0, 5)], [(5, 0), (5, 1)]]
    game.scores = [9, 0]
    return game


def lock_endgame(rows, pos):
    game = _blank()
    game.height = [[int(ch) for ch in row] for row in rows]
    game.pos = pos
    game.scores = [12, 3]
    return game


def push_off_three():
    game = _blank()
    game.height[2][2] = 2
    game.height[2][3] = 3
    game.height[2][4] = 1
    game.pos = [[(2, 2), (0, 0)], [(3, 2), (5, 5)]]
    return game


def remaining_legal(game, action):
    nxt = _blank()
    nxt.size = game.size
    nxt.height = [row[:] for row in game.height]
    nxt.pos = [[tuple(unit) for unit in seat] for seat in game.pos]
    nxt.scores = list(game.scores)
    nxt.to_move = 0
    nxt.apply(0, action)
    return len(nxt.legal_actions(0))


class LossPositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _compile()

    def test_takes_immediate_score(self):
        action = _ask(score_now())
        self.assertTrue(action.startswith("MOVE&BUILD 0 E"), action)

    def test_keeps_a_legal_exit_while_leading(self):
        game = keep_exit()
        action = _ask(game)
        self.assertIn(action, game.legal_actions(0), action)
        self.assertGreater(remaining_legal(game, action), 0, action)

    def test_pushes_enemy_off_height_three(self):
        action = _ask(push_off_three())
        self.assertTrue(action.startswith("PUSH&BUILD 0"), action)



if __name__ == "__main__":
    unittest.main()
