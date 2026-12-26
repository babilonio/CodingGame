"""CR-007 regressions with no private input or online dependency."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from products.code_royale import adapter
from products.code_royale.contracts import strategy_cases, training_sequence
from products.code_royale.experiments.cr007.build import HERE, CXX
from products.code_royale.scenarios import turn, QUEENS, MINE, READY, EMPTY


class CR007Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        for name in ("candidate", "mechanics", "replay"):
            subprocess.run([*CXX, HERE/f"{name}.cpp", "-o", cls.folder/name], check=True)

    def decide(self, geometry, states):
        data = geometry+"".join(states)
        replies = [subprocess.check_output([self.folder/"candidate"], input=data,
                                           text=True, timeout=5).splitlines() for _ in range(2)]
        self.assertEqual(*replies)
        pairs = adapter.responses(replies[0], len(states))
        for pair, state in zip(pairs, states):
            adapter.check_action(pair, state, geometry)
        return pairs

    def test_mechanics(self):
        subprocess.run([self.folder/"mechanics"], check=True, timeout=5)

    def test_diagnostic_geometry(self):
        for seed, digest in [
            (101, "255c242675ac4bdc4a10c7505647282799e5fa533bf54b9e4ea878649ce5b991"),
            (202, "530a114ede1ef3e898af795d7dbeda7cf36f4c495d4a13c44b7abb26805eb66f"),
        ]:
            geo, end = subprocess.check_output([self.folder/"replay"],
                                                input=f"{seed} 0\n".encode()).splitlines(True)
            self.assertEqual(hashlib.sha256(geo).hexdigest(), digest)
            self.assertEqual(end, b"0 80 80\n")

    def test_profile_limits(self):
        data = "101 0\n"+"WAIT\nTRAIN\n"*500
        for model, turns in [([], 250), (["pinned"], 200)]:
            out = subprocess.check_output([self.folder/"replay", *model], input=data, text=True)
            self.assertEqual(out.splitlines()[-1], f"{turns} 80 80")

    def test_negative_counts(self):
        for data in ("-1\n", "0\n100 -1\n-1\n"):
            p = subprocess.run([self.folder/"candidate"], input=data, capture_output=True, text=True)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (1, "", ""))

    def test_strategy_contract(self):
        for label, data, expected in strategy_cases():
            with self.subTest(case=label):
                geometry, request = adapter.split_input(data)
                answer, = self.decide(geometry, [request])
                if expected:
                    self.assertEqual(answer, expected)
        geometry, states, expected = training_sequence()
        self.assertEqual(self.decide(geometry, states), expected)

    def test_one_giant_per_turn(self):
        geometry = "8\n"+"".join(f"{i} {180+200*i} 300 70\n" for i in range(8))
        giants = [(i, 80, 3, 2, 0, 0, 2) for i in (0, 1)]
        mines = [(i, 80, 3, 0, 0, 3, -1) for i in (2, 3)]
        towers = [(i, -1, -1, 1, 1, 380, 350) for i in (4, 5, 6, 7)]
        (_, train), = self.decide(geometry, [turn(giants+mines+towers, QUEENS, 300)])
        self.assertEqual(train, "TRAIN 1")

    def test_endgame_and_income_reserve(self):
        geometry = "3\n10 200 300 70\n17 600 400 70\n24 130 600 70\n"
        state = turn([(10, *MINE), (17, *READY), (24, *EMPTY)], QUEENS, 80, 10)
        orders = self.decide(geometry, [state]*250)
        self.assertEqual(orders[0], ("BUILD 10 MINE", "TRAIN 17"))
        self.assertEqual(orders[-1], ("BUILD 10 TOWER", "TRAIN"))
        sites = [(10, *MINE), (17, 100, 3, 1, 0, 300, 315), (24, *EMPTY)]
        wave = turn(sites, QUEENS+[(520, 200, 1, 0, 20)], touched=10)
        self.assertNotEqual(self.decide(geometry, [wave])[0][0], "BUILD 10 TOWER")
        crowded = turn(sites, QUEENS+[(250+i, 300, 1, 0, 20) for i in range(33)], touched=10)
        # A nearby lethal wave takes priority over the reserve rule.
        self.assertEqual(self.decide(geometry, [crowded]), [("BUILD 10 TOWER", "TRAIN")])
        crowded = turn(sites, QUEENS+[(250+i, 300, 1, 0, 20) for i in range(33)])
        self.assertEqual(self.decide(geometry, [crowded]), [("BUILD 17 TOWER", "TRAIN")])

    def test_recover_under_cover(self):
        geometry = "4\n0 200 300 70\n1 470 200 70\n2 180 560 70\n3 715 300 70\n"
        sites = [(0, 180, 3, 1, 0, 210, 267), (1, 220, 2, 1, 0, 600, 440),
                 (2, *READY), (3, *EMPTY)]
        self.assertEqual(self.decide(geometry, [turn(sites, QUEENS, 80, 0)]),
                         [("BUILD 0 MINE", "TRAIN 2")])
        sites[0] = (0, *MINE)
        sites[3] = (3, 220, 2, 1, 0, 600, 440)
        wave = turn(sites, QUEENS+[(540, 200, 1, 0, 20)], 80, 0)
        self.assertEqual(self.decide(geometry, [wave]), [("BUILD 0 MINE", "TRAIN 2")])

    def test_disjoint_balanced_seeds(self):
        from products.code_royale.experiments.cr007.splits import config, hp
        cfg = config()
        self.assertEqual(len(set(cfg["dev"]+cfg["holdout"])), 176)
        for split, repeats in [("dev", 3), ("holdout", 8)]:
            self.assertEqual(sorted(map(hp, cfg[split])), sorted(list(range(25, 101, 5))*repeats))
        old = json.loads((HERE.parent/"cr006/manifest.json").read_text())
        previous = set(old["dev"]+old["holdout"])
        for name in ("development", "holdout"):
            previous.update(json.loads((HERE.parent/f"cr005/{name}.json").read_text())["maps"])
        self.assertTrue(previous.isdisjoint(cfg["dev"]+cfg["holdout"]))

    def test_locks(self):
        for lock, base in [("controls", HERE.parents[3]), ("preregistered", HERE), ("freeze", HERE)]:
            for line in (HERE/f"{lock}.sha256").read_text().splitlines():
                digest, name = line.split(maxsplit=1)
                self.assertEqual(hashlib.sha256((base/name).read_bytes()).hexdigest(), digest, name)

    def test_reserved_endpoints(self):
        """Recompute statistical and survival gates from saved terminal states without playing."""
        import csv
        import itertools
        import random
        from collections import Counter
        from products.code_royale.experiments.cr007.splits import config, hp
        cfg = config()
        results = json.loads((HERE/"holdout.json").read_text())
        with (HERE/"endpoints.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        expected = set(itertools.product(("live-Gold", "pinned"), cfg["holdout"],
                                         cfg["seats"], cfg["opponents"]))
        self.assertEqual(len(rows), len(expected))
        self.assertEqual({(r["model"], int(r["seed"]), int(r["seat"]), r["opponent"]) for r in rows}, expected)
        for model, limit in [("live-Gold", 250), ("pinned", 200)]:
            data = results[model]
            fixtures = [r for r in rows if r["model"] == model]
            totals = {}
            groups = {}
            for policy in [*cfg["controls"], "candidate"]:
                points, counts, layout = Counter(), Counter(), Counter()
                early = late = 0
                for r in fixtures:
                    seed = int(r["seed"])
                    self.assertEqual(int(r["hp"]), hp(seed))
                    own, enemy, turns, warn, other = (int(r[f"{policy}_{k}"]) for k in
                                                       ["own", "enemy", "turns", "warnings", "oppWarn"])
                    self.assertGreaterEqual(min(own, enemy), 0)
                    self.assertEqual(warn+other, 0)
                    self.assertTrue(1 <= turns <= limit and (min(own, enemy) == 0 or turns == limit))
                    early += own == 0 and turns <= 100
                    late += own == 0 and turns > 100
                    score = (own > enemy) + 0.5*(own == enemy)
                    layout[seed] += score/16
                    band = "low" if hp(seed) <= 45 else "middle" if hp(seed) <= 70 else "high"
                    for key in [r["opponent"], "seat"+r["seat"], band]:
                        points[key] += score
                        counts[key] += 1
                totals[policy] = layout
                groups[policy] = {k: points[k]/v for k, v in counts.items()}
                self.assertEqual((early, late), (data[policy]["early"], data[policy]["late"]))
                self.assertEqual(round(sum(layout.values())/128, 6), data[policy]["score"])
                for key, value in groups[policy].items():
                    self.assertEqual(round(value, 6), data[policy]["groups"][key]["score"])
            for name in cfg["controls"]:
                delta = [totals["candidate"][seed]-totals[name][seed] for seed in cfg["holdout"]]
                rng = random.Random(700996)
                draws = sorted(sum(rng.choices(delta, k=128))/128 for _ in range(10000))
                comp = data["comparison"][name]
                self.assertEqual([draws[249], draws[9749]], comp["ci"])
                self.assertEqual(sum(delta)/128, comp["gain"])
                worst = min(groups["candidate"][k]-v for k, v in groups[name].items())
                self.assertAlmostEqual(worst, comp["gap"], delta=1e-6)
                passes = (draws[249] >= 0.03 and worst >= -0.02 and
                          all(data["candidate"][k] <= data[name][k] for k in ("early", "late")))
                self.assertEqual(passes, comp["passes"])
                if model == "live-Gold" and name == "42109365":
                    self.assertTrue(passes)

    def test_first_diagnostic_errors(self):
        import csv
        with (HERE/"turn_diffs.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 96)
        for seed in ("77", "480132855"):
            turns = [r for r in rows if r["seed"] == seed]
            self.assertEqual([next(int(r["turn"]) for r in turns if r[k]) for k in ("before","after")], [7, 8])
