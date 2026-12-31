import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from factory.replay import verify_identity
from products.legends_of_code_magic.arena.referee import (
    Game, Side, card, streams, parse_battle, pick
)
from products.legends_of_code_magic.arena.replay_parity import (
    compare, diagnostic, expected_game_options, game_options,
)
from products.legends_of_code_magic.arena.session import play
from products.legends_of_code_magic import adapter


class Rules(unittest.TestCase):
    def battle(self):
        g = Game(42)
        for i in range(60):
            self.assertEqual(g.seat, i % 2)
            self.assertEqual(len(set(g.choices[i//2])), 3)
            me, foe, *rest = g.frame().splitlines()
            self.assertEqual(int(me.split()[2]), i//2)
            self.assertEqual(int(foe.split()[2]), (i+1)//2)
            self.assertEqual(rest[:2], ["0 0", "3"])
            g.step("PICK 0" if i % 2 else "PASS")
        return g

    def test_java_rng_and_deal(self):
        self.assertEqual(streams(0)[0], -4962768465676381896)
        g = self.battle()
        self.assertEqual(g.chosen[0], g.chosen[1])
        a, b = g.players
        self.assertEqual(list(a.hand), [1, 3, 5, 7, 9])
        self.assertEqual(list(b.hand), [2, 4, 6, 8, 10])
        self.assertEqual((a.mana, b.mana), (1, 1))
        g.step("PASS")
        self.assertEqual((b.mana, len(b.hand)), (2, 6))
        g.step("PASS")
        g.step("PASS")
        self.assertEqual(b.mana, 3)
        b.mana = 0
        g.step("PASS")
        g.step("PASS")
        self.assertEqual(b.mana, 3)
        self.assertFalse(b.bonus)

    def test_cap_and_hand_overflow(self):
        g = self.battle()
        for _ in range(32):
            g.step("PASS")
        self.assertEqual([p.maximum for p in g.players], [12, 13])
        for p in g.players:
            self.assertEqual((len(p.hand), len(p.deck)), (8, 22))

    def test_runes_and_fatigue(self):
        p = Side(deck=[card(3, i) for i in range(1, 4)])
        p.damage(10)
        self.assertEqual((p.health, p.rune, p.draws), (20, 15, 3))
        p.begin(1)
        self.assertEqual((p.draws, p.shown, len(p.hand)), (1, 3, 3))
        p.begin(2)
        self.assertEqual((p.health, p.rune, p.draws), (15, 10, 1))
        p.draw(3, 3)
        self.assertEqual(p.health, 0)
        g = self.battle()
        while g.winner is None:
            g.step("PASS")
        self.assertEqual((g.winner, g.ply), (1, 111))
        with self.assertRaises(ValueError):
            g.step("PASS")

    def test_sickness_mutual_kill_and_board_cap(self):
        a, b = Side(mana=13), Side()
        for uid in range(1, 8):
            a.hand[uid] = card(3, uid)
            self.assertEqual(a.apply(b, ("SUMMON", uid)), uid < 7)
        self.assertEqual(a.mana, 7)
        self.assertFalse(a.apply(b, ("ATTACK", 1, -1)))
        b.board[8] = card(3, 8)
        a.board[1].ready = True
        self.assertTrue(a.apply(b, ("ATTACK", 1, 8)))
        self.assertFalse(b.board)
        self.assertNotIn(1, a.board)
        self.assertTrue(a.apply(b, ("SUMMON", 7)))
        self.assertEqual(a.actions[-2], "3 ATTACK 1 8")

    def test_damaged_survivor_and_exhaustion(self):
        a, b = Side(), Side()
        a.board[1] = card(18, 1)
        a.board[1].ready = True
        b.board[2] = card(3, 2)
        self.assertTrue(a.apply(b, ("ATTACK", 1, 2)))
        self.assertEqual(a.board[1].defense, 2)
        self.assertFalse(a.apply(b, ("ATTACK", 1, -1)))
        g = self.battle()
        g.players[0].board = a.board
        a.board[1].ready = True
        g.players[1].health = 7
        g.step("ATTACK 1 -1; PASS")
        self.assertEqual(g.winner, 0)

    def test_soft_and_hard_errors(self):
        g = self.battle()
        g.step("SUMMON 59;USE 2 -1; ATTACK 7 -1 text; ;PASS")
        self.assertEqual(g.warnings, [3, 0])
        with self.assertRaises(ValueError):
            g.step("SUMMON 2;ILLEGAL")
        self.assertEqual(parse_battle("ATTACK 2 -1 go;"), [("ATTACK", 2, -1)])
        self.assertEqual(pick("CHOOSE 3", (4, 3, 5)), 3)
        with self.assertRaises(ValueError):
            pick("PICK 3", (3, 4, 5))

    def traced_log(self, seed):
        g = Game(seed)
        frames = [{"frame": 0}]
        while g.winner is None:
            err = "".join("LOCM_IN " + line + "\n" for line in g.frame().splitlines())
            frames.append(dict(frame=len(frames), agent=g.seat, stdout="PASS", stderr=err))
            g.step("PASS")
        return dict(frames=frames, game_id=seed, game_options=expected_game_options(seed),
                    scores=[0., 1.], agents=[dict(index=0, me=True), dict(index=1, agent_id=2)])

    def test_trace_and_tamper(self):
        log = self.traced_log(42)
        frames = log["frames"]
        self.assertEqual(compare(log, 0)["checked"], 86)
        original = dict(seat=0, opponent=2, options=game_options(42),
                        expected_options=expected_game_options(42))
        verify_identity(log, original)
        self.assertEqual(adapter.summarize(log, original)["result"], "lost")
        for options in (game_options(42), expected_game_options(42) + "\n"):
            for check in (verify_identity, adapter.summarize):
                with self.subTest(check=check.__name__, options=options), self.assertRaises(ValueError):
                    check(dict(log, game_options=options), original)
        frames[63]["stderr"] = ""
        with self.assertRaisesRegex(ValueError, "Trace mismatch"):
            compare(log, 0)
        frames.pop()
        with self.assertRaises(ValueError):
            adapter.summarize(log, original)

    def test_diagnostic_requires_server_order_and_clean_trace(self):
        with TemporaryDirectory() as root:
            paths = [Path(root)/f"{seed}.json" for seed in (42, 43)]
            log = self.traced_log(42)
            paths[0].write_text(json.dumps(log))
            paths[1].write_text(json.dumps(self.traced_log(43)))
            self.assertEqual(diagnostic(paths)["verdict"], "PASS")
            for checked, warnings in ((31, 0), (32, 1)):
                with patch("products.legends_of_code_magic.arena.replay_parity.compare",
                           return_value=dict(checked=checked, opponent_warnings=warnings)):
                    with self.assertRaisesRegex(ValueError, "coverage or opponent warnings"):
                        diagnostic(paths)
            paths[0].write_text(json.dumps(dict(log, game_options=game_options(42))))
            with self.assertRaisesRegex(ValueError, "serialized options"):
                diagnostic(paths)
            log["frames"][1]["stderr"] += "warning\n"
            paths[0].write_text(json.dumps(log))
            with self.assertRaisesRegex(ValueError, "candidate stderr"):
                diagnostic(paths)


class Processes(unittest.TestCase):
    def exercise(self, source):
        return play(42, [[sys.executable, "-uc", script] for script in
                         (source, "import sys; sys.stdin.read()")])

    def test_hard_faults(self):
        for source in ("print('BAD')", "input();print('PICK 3')",
                       "input();print('PASS\\nPASS')", "raise SystemExit(2)"):
            with self.subTest(source=source):
                result = self.exercise(source)
                self.assertEqual(result["faults"], [1, 0])
                self.assertEqual(result["winner"], 1)

    def test_timeout(self):
        result = self.exercise("import time; input(); time.sleep(2)")
        self.assertEqual(result["faults"], [1, 0])

    def test_stderr(self):
        script = """import sys
print('warning', file=sys.stderr)
for i in range(30):
    for _ in range(7): input()
    print('PASS')
sys.stdin.read()
"""
        result = play(42, [[sys.executable, "-uc", script]]*2)
        self.assertEqual(result["warnings"], [1, 1])
        self.assertEqual(result["faults"], [1, 0])
