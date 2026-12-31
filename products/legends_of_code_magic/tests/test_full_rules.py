import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from products.legends_of_code_magic import adapter
from products.legends_of_code_magic.arena.replay_parity import game_options
from products.legends_of_code_magic.arena_v2.referee import Side, card, POOLS, old
from products.legends_of_code_magic.arena_v2.replay import baseline_operation, INCUMBENT
from products.legends_of_code_magic.experiments.locm002.panel import run, SEALED


def position(hand=(), board=(), enemy=()):
    a, b = Side(maximum=13, mana=13), Side(maximum=12)
    for zone, ids, start in ((a.hand,hand,13), (a.board,board,1), (b.board,enemy,2)):
        for i, n in enumerate(ids):
            c = card(n, start+2*i)
            c.ready = zone is a.board
            zone[c.id] = c
    return a, b


class Combat(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(list(map(len, POOLS.values())), [23,86,121,160])
        self.assertIn(91, POOLS["EASY"])
        self.assertNotIn(116, POOLS["LESS_EASY"])
        self.assertIn(155, POOLS["LESS_EASY"])

    def test_charge_guard_breakthrough_drain(self):
        a,b = position([116], enemy=[95,3])
        self.assertTrue(a.apply(b, ("SUMMON",13)))
        for dst in (-1,4):
            self.assertFalse(a.apply(b, ("ATTACK",13,dst)))
        self.assertTrue(a.apply(b, ("ATTACK",13,2)))
        self.assertEqual((a.health,b.health,b.draws,b.rune),(38,25,2,20))
        self.assertEqual(a.board[13].defense,8)
        self.assertNotIn("W",a.board[13].keys)
        self.assertNotIn(2,b.board)

    def test_ward_then_lethal_and_zero(self):
        a,b = position(board=[55,48,48],enemy=[68])
        for uid in (1,3,5):
            self.assertTrue(a.apply(b, ("ATTACK",uid,2)))
            if uid!=5:
                self.assertEqual("W" in b.board[2].keys,uid==1)
        self.assertFalse(b.board)

    def test_items_and_exhaustion(self):
        a,b = position([3,140,140,148,155,158],enemy=[64,7])
        frame = old.battle_input(a,b)
        line = "SUMMON 13;USE 15 13;USE 19 2;ATTACK 13 -1;USE 17 13;USE 21 -1;USE 23 4"
        adapter.check_action([line],frame,"")
        for bad in ("USE 15 -1","USE 19 -1","USE 19 13","USE 21 13","USE 15 4",
                    line+";ATTACK 13 -1"):
            with self.assertRaises(ValueError):
                adapter.check_action([bad],frame,"")
        for cmd in old.parse_battle(line):
            self.assertTrue(a.apply(b,cmd))
        self.assertEqual((b.health,b.draws,b.board[4].defense),(24,2,2))
        self.assertNotIn(2,b.board)
        self.assertNotIn("W",b.board[4].keys)
        self.assertFalse(a.board[13].ready)
        adapter.split_input(old.battle_input(b,a))

    def test_draw_changes_and_fatigue(self):
        a,b = position([36,25,73])
        a.health = 26
        for uid in (13,15,17):
            self.assertTrue(a.apply(b, ("SUMMON",uid)))
        self.assertEqual((a.draws,a.health,a.rune,b.health),(4,28,20,28))
        a.begin(1)
        self.assertEqual((a.shown,a.health,a.rune,a.draws),(4,5,0,1))
        a.begin(2)
        self.assertEqual(a.health,0)

    def test_no_review_no_registration(self):
        with self.assertRaisesRegex(ValueError,"missing independent review"):
            run(SEALED)


class Disqualification(unittest.TestCase):
    def setUp(self):
        self.original = dict(game_id=72, seat=0, opponent=2, options=game_options(42))
        frames = [dict(frame=i, agent=i%2, stdout="PASS") for i in range(61)]
        frames.append(dict(frame=61, agent=1, stdout="PICK 7"))
        self.log = dict(frames=frames, game_id=100, game_options=game_options(42),
                        scores=[0.,-1.], agents=[dict(index=0, me=True),dict(index=1,agent_id=2)])

    def test_opponent_dq(self):
        self.assertEqual(adapter.summarize(self.log,self.original)["result"],"won")
        self.log["frames"][-1] = dict(frame=61, agent=1, timeout=True)
        self.assertEqual(adapter.summarize(self.log,self.original)["result"],"won")
        self.log["frames"][-1] = dict(frame=61, agent=1, stdout="PASS")
        with self.assertRaises(ValueError):
            adapter.summarize(self.log,self.original)

    def test_candidate_errors(self):
        for fault in [dict(error="failure"),dict(timeout=True),dict(stdout="PICK 7"),
                      dict(stdout="ATTACK 1 -1"),dict(stdout="SUMMON 60")]:
            frames = self.log["frames"].copy()
            frames[60] = {**frames[60],**fault}
            with self.assertRaises(ValueError):
                adapter.summarize(dict(self.log,frames=frames),self.original)
        for scores in ([-1,0],[0,0],[True,0]):
            with self.assertRaises(ValueError):
                adapter.summarize(dict(self.log,scores=scores),self.original)

    def test_role_requires_matching_source_and_operation(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/"test.db"
            with sqlite3.connect(db) as conn:
                conn.execute("CREATE TABLE external_ops(kind,state,payload)")
                for state,role,source,remote,allowed in (
                    ("pending","candidate",INCUMBENT,100,False),
                    ("pending","baseline","bad",100,False),
                    ("completed","baseline",INCUMBENT,101,False),
                    ("completed","baseline",INCUMBENT,100,True),
                    ("pending","baseline",INCUMBENT,None,True)):
                    conn.execute("DELETE FROM external_ops")
                    op = dict(target=self.original,role=role,source_sha256=source,remote_game_id=remote)
                    conn.execute("INSERT INTO external_ops VALUES('test_game',?,?)",(state,json.dumps(op)))
                    conn.commit()
                    self.assertEqual(baseline_operation(db,self.original,100),allowed)
            conn.close()
