"""Run only explicitly declared, offline-safe experiment tests for a product."""

import argparse
import json
import re
import unittest

from factory.tickets import PRODUCTS, ROOT


def modules(product, root=ROOT):
    if product not in PRODUCTS:
        raise ValueError("Unknown product")
    path = root / "products" / product / "experiment_tests.json"
    if not path.exists():
        return []
    names = json.loads(path.read_bytes())
    if (not isinstance(names, list)
            or any(not isinstance(n, str) or not re.fullmatch(r"[a-z]\w*\.test_\w+", n) for n in names)
            or len(set(names)) != len(names)):
        raise ValueError(f"Invalid offline test module declaration in {path}")
    return [f"products.{product}.experiments.{name}" for name in names]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product", choices=sorted(PRODUCTS))
    names = modules(parser.parse_args().product)
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
