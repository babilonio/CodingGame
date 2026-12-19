import json
from pathlib import Path
import tempfile
import unittest

from factory.checks import check
from factory.runner import command, digest, execute
from products.troll_farm import adapter
from products.troll_farm.scenarios import MAP, batches, troll, turn


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_game_length_and_prefix_reproduction(self):
        full = list(batches(651, 13))
        self.assertEqual([len(turns) for _, turns in full], [300, 300, 51])
        self.assertEqual(full, list(batches(651, 13)))
        self.assertNotEqual(full, list(batches(651, 14)))
        geometry, partial = list(batches(305, 13))[-1]
        self.assertEqual((geometry, partial), (full[1][0], full[1][1][:5]))

    def test_late_chop_boundary(self):
        state = turn(troll(), trees=[("APPLE", 2, 1, 4, 20, 0, 8)])
        for path in (adapter.REFERENCE, adapter.CANDIDATE):
            output, _ = execute(command(path), MAP + state * 181)
            self.assertNotEqual(output[179], "CHOP 0")
            self.assertEqual(output[180], "CHOP 0")

    def test_mining_for_future_training(self):
        workers = [troll(4,4)] + [troll(i, 7, uid=i+2) for i in range(6)]
        state = turn(*workers, stock=(18,18,18,0,7,0))
        for path in (adapter.REFERENCE, adapter.CANDIDATE):
            output, _ = execute(command(path), MAP + turn(*workers) * 76 + state * 2)
            self.assertNotIn("MINE 0", output[76])
            self.assertEqual(output[77].split(";")[0], "MINE 0")

    def test_strategy_can_change_a_route(self):
        # Change one route in a disposable copy of the reference.
        path = self.root / "variant.py"
        path.write_text(adapter.REFERENCE.read_text().replace(
            'print(";".join(actions) if actions else "WAIT")',
            'print(";".join(actions).replace("MOVE 0 8 2", "MOVE 0 8 1") if actions else "WAIT")'))
        self.assertEqual(check(adapter, path, "strategy", 4, 42, self.root)["verdict"], "PASS")
        with self.assertRaisesRegex(ValueError, "route: expected"):
            check(adapter, path, "port", 4, 42, self.root)

    def test_frozen_holdout_and_redaction(self):
        p = self.root / "suite.json"
        case = dict(input=MAP+turn(troll(uid=731,load=(0,0,0,1,0,0))), expected=["DROP 731"])
        manifest = dict(candidate_sha256=digest(adapter.CANDIDATE.read_bytes()), cases=[case])
        def run():
            p.write_text(json.dumps(manifest))
            return check(adapter, adapter.CANDIDATE, "strategy", 3, 8, self.root, holdout=p)
        self.assertEqual(run()["holdout"]["passed"], 1)
        case["expected"] = ["MOVE 731 4 2"]
        with self.assertRaisesRegex(ValueError, "Holdout case"):
            run()
        manifest["candidate_sha256"] = "0"*64
        with self.assertRaises(OSError):
            run()
        for report in self.root.glob("interactive-*.json"):
            self.assertNotIn("MOVE 731", report.read_text())
            self.assertNotIn("DROP 731", report.read_text())
