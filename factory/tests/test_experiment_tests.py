import json
from pathlib import Path
import tempfile
import unittest

from factory.experiment_tests import modules


class ExperimentTests(unittest.TestCase):
    def test_only_declared_local_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            product = "code_of_kutulu"
            path = root / "products" / product / "experiment_tests.json"
            path.parent.mkdir(parents=True)
            self.assertEqual(modules(product, root), [])
            for invalid in ("x", ["..foo"], ["other.x.test_steal"], ["x.test_a"] * 2, ["x.run"]):
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    modules(product, root)
            path.write_text('["x.test_a"]')
            self.assertEqual(modules(product, root), ["products.code_of_kutulu.experiments.x.test_a"])

    def test_product_opt_ins(self):
        for product, name in (("code_of_kutulu", "cok003.test_offline"),
                              ("coders_of_the_caribbean", "cotc002.test_protocol")):
            self.assertIn(f"products.{product}.experiments.{name}", modules(product))
