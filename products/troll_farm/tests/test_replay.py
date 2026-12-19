import json
from pathlib import Path
import tempfile
import unittest

from factory.paired import evaluate
from factory.replay import test_game as play
from products.troll_farm import adapter


class Replay(unittest.TestCase):
    def setUp(self):
        self.target = dict(game_id=11, options="seed=-2", seat=1, opponent=42, scores=[0, 0])
        self.log = dict(game_id=12, game_options="seed=-2", scores=[128, 200], ranking=[1, 0],
                        agents=[dict(index=1, me=True), dict(index=0, agent_id=42)],
                        frames=[dict(frame=0), dict(frame=1, agent=0, stdout="WAIT"),
                                dict(frame=2, agent=1, stdout="MOVE 3 2 7;DROP 5")])

    def test_early_result_and_draw(self):
        self.assertEqual(adapter.summarize(self.log, self.target)["result"], "won")
        self.log["scores"] = [128, 128]
        self.assertEqual(adapter.summarize(self.log, self.target)["result"], "draw")

    def test_reject_invalid_log(self):
        for change in [dict(game_options="seed=2"), dict(agents=[]), dict(scores=[-1, 0]),
                       dict(ranking=[0,1]), dict(scores=[float("inf"), 9]), dict(frames=[]),
                       dict(frames=self.log["frames"][:-1]), dict(fail_cause="timeout")]:
            with self.assertRaises(ValueError):
                adapter.summarize(dict(self.log, **change), self.target)
        self.log["frames"][2]["stdout"] = "BUILD 7 TOWER\nTRAIN"
        with self.assertRaises(ValueError):
            adapter.summarize(self.log, self.target)

    def test_paired_screen(self):
        with tempfile.TemporaryDirectory() as tmp:
            pair = dict(self.target)
            plan = dict(pairs=[pair], min_pairs=1, min_gain=.5, rules="Silver:example",
                        baseline_sha256="b"*64, candidate_sha256="c"*64)
            for role in ("baseline", "candidate"):
                path = Path(tmp) / role
                pair[role] = str(path)
                log = self.log if role == "candidate" else dict(
                    self.log, scores=[200, 128], ranking=[0, 1], game_id=13)
                report = dict(kind="test-game", product=adapter.ID, language="C++", original=self.target,
                              rules=plan["rules"], sha256=plan[role+"_sha256"],
                              response=dict(status="done", log=log))
                path.write_text(json.dumps(report))
            self.assertEqual(evaluate(adapter, plan)["verdict"], "PASS")
            path.write_text(json.dumps(dict(report, product="other-game")))
            self.assertEqual(evaluate(adapter, plan)["verdict"], "INCONCLUSIVE")
            self.log["scores"][1] = -1
            path.write_text(json.dumps(report))
            self.assertEqual(evaluate(adapter, plan)["verdict"], "FAIL")

    def test_uses_puzzle_endpoint(self):
        def fake(url, payload):
            self.assertEqual(url, "/puzzles/spring-challenge-2026-troll-farm/test-games")
            return dict(limits={}, status="done", log=self.log)
        self.assertEqual(play(adapter, {}, fake)["log"], self.log)
