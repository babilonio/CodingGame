"""CR-008 regressions and sealed holdout gate reconstruction with zero online dependency."""
from collections import Counter
import csv
import hashlib
import itertools
import json
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

from products.code_royale import adapter
from products.code_royale.contracts import strategy_cases, training_sequence
from products.code_royale.experiments.cr008.build import HERE, CXX
from products.code_royale.experiments.cr008.splits import LIVE_AND_DIAG_SEEDS, config, hp
from products.code_royale.scenarios import turn, QUEENS, MINE, READY, EMPTY


class CR008Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        for name in ("candidate", "mechanics", "replay"):
            subprocess.run([*CXX, "-Werror", HERE / f"{name}.cpp", "-o", cls.folder / name], check=True)

    def decide(self, geometry, states):
        data = geometry + "".join(states)
        replies = [subprocess.check_output([self.folder / "candidate"], input=data,
                                           text=True, timeout=5).splitlines() for _ in range(2)]
        self.assertEqual(*replies)
        pairs = adapter.responses(replies[0], len(states))
        for pair, state in zip(pairs, states):
            adapter.check_action(pair, state, geometry)
        return pairs

    def test_mechanics(self):
        subprocess.run([self.folder / "mechanics"], check=True, timeout=5)

    def test_diagnostic_geometry(self):
        for seed, digest in [
            (101, "255c242675ac4bdc4a10c7505647282799e5fa533bf54b9e4ea878649ce5b991"),
            (202, "530a114ede1ef3e898af795d7dbeda7cf36f4c495d4a13c44b7abb26805eb66f"),
        ]:
            geo, end = subprocess.check_output([self.folder / "replay"],
                                               input=f"{seed} 0\n".encode()).splitlines(True)
            self.assertEqual(hashlib.sha256(geo).hexdigest(), digest)
            self.assertEqual(end, b"0 80 80\n")

    def test_profile_limits(self):
        data = "101 0\n" + "WAIT\nTRAIN\n" * 500
        for model, turns in [([], 250), (["pinned"], 200)]:
            out = subprocess.check_output([self.folder / "replay", *model], input=data, text=True)
            self.assertEqual(out.splitlines()[-1], f"{turns} 80 80")

    def test_negative_counts(self):
        for data in ("-1\n", "0\n100 -1\n-1\n"):
            p = subprocess.run([self.folder / "candidate"], input=data, capture_output=True, text=True)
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

    def test_three_tower_and_heavy_two_tower_giant_siege(self):
        """CR-008 triggers Giant siege against 3 towers or 2 heavy towers (>=1250 HP), capped at 1 Giant."""
        geometry = "7\n" + "".join(f"{i} {180 + 220 * i} 300 70\n" for i in range(7))
        giants = [(0, 80, 3, 2, 0, 0, 2), (1, 80, 3, 2, 0, 0, 2)]
        mines = [(2, 80, 3, 0, 0, 3, -1), (3, 80, 3, 0, 0, 3, -1)]
        three_towers = [(i, -1, -1, 1, 1, 380, 350) for i in (4, 5, 6)]
        (_, train3), = self.decide(geometry, [turn(giants + mines + three_towers, QUEENS, 300)])
        self.assertEqual(train3, "TRAIN 1")

        two_heavy = [(4, -1, -1, 1, 1, 680, 470), (5, -1, -1, 1, 1, 650, 460), (6, *EMPTY)]
        (_, train2), = self.decide(geometry, [turn(giants + mines + two_heavy, QUEENS, 300)])
        self.assertEqual(train2, "TRAIN 1")

    def test_healthy_towers_do_not_hijack_giant_barracks(self):
        """Friendly towers with >=400 HP must not hijack BARRACKS-GIANT construction."""
        coords = [150, 310, 470, 260, 420, 580, 760, 1500, 1700]
        geometry = "9\n" + "".join(f"{i} {x} 300 70\n" for i, x in enumerate(coords))
        own_mines = [(0, 80, 3, 0, 0, 3, -1), (1, 80, 3, 0, 0, 3, -1)]
        own_bar = [(2, *READY)]
        own_towers = [(3, 80, 3, 1, 0, 520, 410), (4, 80, 3, 1, 0, 540, 418), (5, 80, 3, 1, 0, 580, 433)]
        free_site = [(6, 120, 3, -1, -1, -1, -1)]
        enemy_towers = [(7, -1, -1, 1, 1, 700, 477), (8, -1, -1, 1, 1, 700, 477)]
        sites = own_mines + own_bar + own_towers + free_site + enemy_towers
        (action, _), = self.decide(geometry, [turn(sites, QUEENS, 60)])
        self.assertEqual(action, "BUILD 6 BARRACKS-GIANT")

    def test_hp_aware_finale_and_income_reserve(self):
        geometry = "3\n10 200 300 70\n17 600 400 70\n24 130 600 70\n"
        state = turn([(10, *MINE), (17, *READY), (24, *EMPTY)], QUEENS, 80, 10)
        orders = self.decide(geometry, [state] * 250)
        self.assertEqual(orders[0], ("BUILD 10 MINE", "TRAIN 17"))
        self.assertEqual(orders[-1], ("BUILD 10 TOWER", "TRAIN"))

        # Trailing at T240 (remaining=11) with distant enemy Queen: CR-008 keeps training Knights
        # and keeps expanding economy instead of passively camping a tower.
        trailing_queens = [(200, 300, 0, -1, 50), (1720, 800, 1, -1, 70)]
        trailing_sites = [(10, 100, 3, 1, 0, 720, 480), (17, *READY), (24, 100, 3, -1, -1, -1, -1)]
        trailing_state = turn(trailing_sites, trailing_queens, 80, 24)
        trailing_orders = self.decide(geometry, [trailing_state] * 240)
        self.assertEqual(trailing_orders[-1], ("BUILD 24 MINE", "TRAIN 17"))

        # Leading at T240: CR-008 shelters on its tower and skips non-arriving Knights.
        leading_queens = [(200, 300, 0, -1, 70), (1720, 800, 1, -1, 50)]
        leading_state = turn(trailing_sites, leading_queens, 80, 24)
        leading_orders = self.decide(geometry, [leading_state] * 240)
        self.assertEqual(leading_orders[-1], ("BUILD 10 TOWER", "TRAIN"))

        sites = [(10, *MINE), (17, 100, 3, 1, 0, 300, 315), (24, *EMPTY)]
        wave = turn(sites, QUEENS + [(520, 200, 1, 0, 20)], touched=10)
        self.assertNotEqual(self.decide(geometry, [wave])[0][0], "BUILD 10 TOWER")
        crowded = turn(sites, QUEENS + [(250 + i, 300, 1, 0, 20) for i in range(33)], touched=10)
        self.assertEqual(self.decide(geometry, [crowded]), [("BUILD 10 TOWER", "TRAIN")])
        crowded = turn(sites, QUEENS + [(250 + i, 300, 1, 0, 20) for i in range(33)])
        self.assertEqual(self.decide(geometry, [crowded]), [("BUILD 17 TOWER", "TRAIN")])

    def test_recover_under_cover(self):
        geometry = "4\n0 200 300 70\n1 470 200 70\n2 180 560 70\n3 715 300 70\n"
        sites = [(0, 180, 3, 1, 0, 210, 267), (1, 220, 2, 1, 0, 600, 440),
                 (2, *READY), (3, *EMPTY)]
        self.assertEqual(self.decide(geometry, [turn(sites, QUEENS, 80, 0)]),
                         [("BUILD 0 MINE", "TRAIN 2")])
        sites[0] = (0, *MINE)
        sites[3] = (3, 220, 2, 1, 0, 600, 440)
        wave = turn(sites, QUEENS + [(540, 200, 1, 0, 20)], 80, 0)
        self.assertEqual(self.decide(geometry, [wave]), [("BUILD 0 MINE", "TRAIN 2")])

    def test_disjoint_balanced_seeds(self):
        cfg = config()
        all_new = cfg["dev"] + cfg["holdout"]
        self.assertEqual(len(set(all_new)), 176)
        for split, repeats in [("dev", 3), ("holdout", 8)]:
            self.assertEqual(sorted(map(hp, cfg[split])), sorted(list(range(25, 101, 5)) * repeats))
        prior = set(LIVE_AND_DIAG_SEEDS)
        cr007_live = {202612261, 173993932, 730005581, 303523289, 399739026, 195032638, 475527303, 202612262}
        self.assertTrue(cr007_live.issubset(prior))
        old6 = json.loads((HERE.parent / "cr006/manifest.json").read_text())
        prior.update(old6["dev"] + old6["holdout"])
        for name in ("development", "holdout"):
            prior.update(json.loads((HERE.parent / f"cr005/{name}.json").read_text())["maps"])
        for name in ("dev", "holdout"):
            prior.update(map(int, (HERE.parent / f"cr007/{name}.seeds").read_text().split()))
        self.assertTrue(prior.isdisjoint(all_new))

    def test_locks(self):
        for lock, base in [("controls", HERE.parents[3]), ("preregistered", HERE),
                           ("freeze", HERE), ("results", HERE)]:
            for line in (HERE / f"{lock}.sha256").read_text().splitlines():
                digest, name = line.split(maxsplit=1)
                self.assertEqual(hashlib.sha256((base / name).read_bytes()).hexdigest(), digest, name)

    def test_reserved_endpoints_and_preregistered_gates(self):
        """Recompute statistical, H2H, subgroup, survival, and enemy-HP gates from endpoints.csv."""
        cfg = config()
        results = json.loads((HERE / "holdout.json").read_text())
        with (HERE / "endpoints.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        expected = set(itertools.product(("live-Gold", "pinned"), cfg["holdout"],
                                         cfg["seats"], cfg["opponents"]))
        self.assertEqual(len(rows), len(expected))
        self.assertEqual({(r["model"], int(r["seed"]), int(r["seat"]), r["opponent"]) for r in rows}, expected)
        n_opps = len(cfg["opponents"])
        per_layout = 2 * n_opps
        for model, limit in [("live-Gold", 250), ("pinned", 200)]:
            data = results[model]
            fixtures = [r for r in rows if r["model"] == model]
            totals, groups, enemy_hps, own_hps = {}, {}, {}, {}
            for policy in [*cfg["controls"], "candidate"]:
                points, counts, layout = Counter(), Counter(), Counter()
                early = late = sum_own = sum_enemy = 0
                for r in fixtures:
                    seed = int(r["seed"])
                    self.assertEqual(int(r["hp"]), hp(seed))
                    own, enemy, turns, warn, other = (int(r[f"{policy}_{k}"]) for k in
                                                      ["own", "enemy", "turns", "warnings", "oppWarn"])
                    self.assertGreaterEqual(min(own, enemy), 0)
                    self.assertEqual(warn + other, 0)
                    self.assertTrue(1 <= turns <= limit and (min(own, enemy) == 0 or turns == limit))
                    early += own == 0 and turns <= 100
                    late += own == 0 and turns > 100
                    sum_own += own
                    sum_enemy += enemy
                    score = (own > enemy) + 0.5 * (own == enemy)
                    layout[seed] += score / per_layout
                    band = "low" if hp(seed) <= 45 else "middle" if hp(seed) <= 70 else "high"
                    for key in [r["opponent"], "seat" + r["seat"], band]:
                        points[key] += score
                        counts[key] += 1
                totals[policy] = layout
                groups[policy] = {k: points[k] / v for k, v in counts.items()}
                own_hps[policy] = sum_own / len(fixtures)
                enemy_hps[policy] = sum_enemy / len(fixtures)
                self.assertEqual((early, late), (data[policy]["early"], data[policy]["late"]))
                self.assertEqual(round(sum(layout.values()) / 128, 6), data[policy]["score"])
                self.assertEqual(round(own_hps[policy], 6), data[policy]["own_hp"])
                self.assertEqual(round(enemy_hps[policy], 6), data[policy]["enemy_hp"])
                for key, value in groups[policy].items():
                    self.assertEqual(round(value, 6), data[policy]["groups"][key]["score"])

            for name in cfg["controls"]:
                delta = [totals["candidate"][seed] - totals[name][seed] for seed in cfg["holdout"]]
                rng = random.Random(800996)
                draws = sorted(sum(rng.choices(delta, k=128)) / 128 for _ in range(10000))
                comp = data["comparison"][name]
                self.assertAlmostEqual(draws[249], comp["ci"][0], places=9)
                self.assertAlmostEqual(draws[9749], comp["ci"][1], places=9)
                self.assertAlmostEqual(sum(delta) / 128, comp["gain"], places=9)
                worst = min(groups["candidate"][k] - v for k, v in groups[name].items())
                self.assertAlmostEqual(worst, comp["gap"], delta=1e-6)
                self.assertAlmostEqual(enemy_hps["candidate"] - enemy_hps[name], comp["enemy_hp_delta"], delta=1e-5)
                if name == "42109365":
                    passes = (draws[249] >= 0.05 and groups["candidate"]["42109365"] > 0.55 and
                              worst >= -0.02 and
                              all(data["candidate"][k] <= data[name][k] for k in ("early", "late")))
                    self.assertEqual(passes, comp["passes"])
                    self.assertTrue(passes)
                elif name == "cr007":
                    passes = (draws[249] > 0.0 and groups["candidate"]["cr007"] > 0.55 and
                              enemy_hps["candidate"] < enemy_hps["cr007"])
                    self.assertEqual(passes, comp["passes"])
                    self.assertTrue(passes)


if __name__ == "__main__":
    unittest.main()
