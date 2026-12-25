"""Offline checks for the self-contained factory guide and its source references."""

import ast
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

from factory import publish


ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "docs" / "factory-atlas"
SCRIPTS = ("data.js", "blueprint.js", "atlas.js")


class FactoryAtlasTests(unittest.TestCase):
    def test_self_contained_site(self):
        for name in ("index.html", "atlas.css", "README.md", *SCRIPTS):
            with self.subTest(file=name):
                self.assertTrue((SITE / name).is_file())
                self.assertGreater((SITE / name).stat().st_size, 0)
        html = (SITE / "index.html").read_text()
        self.assertEqual(re.findall(r'<script defer src="([^"]+)"', html), list(SCRIPTS))
        self.assertIn('href="atlas.css"', html)
        self.assertIn("connect-src 'none'", html)
        for path in SITE.rglob("*"):
            if path.suffix in {".js", ".css", ".svg", ".html"}:
                with self.subTest(file=path.name):
                    text = path.read_text()
                    self.assertNotRegex(text, r'''(?i)https?:|["'(=]\s*//|@import\b|@font-face\b''')
                    self.assertNotRegex(text, r"\b(fetch|XMLHttpRequest|WebSocket|import)\s*\(")

    def test_javascript(self):
        node = shutil.which("node")
        for path in SITE.glob("*.js"):
            with self.subTest(file=path.name):
                if node:
                    subprocess.run([node, "--check", str(path)], check=True)
                else:
                    # Lightweight sanity checks on Python-only checkouts.
                    text = path.read_text()
                    self.assertNotRegex(text, r"(?m)^(<<<<<<<|=======|>>>>>>>)")
                    self.assertEqual(text.count("`") % 2, 0)
                    for left, right in ("()", "[]", "{}"):
                        self.assertEqual(text.count(left), text.count(right))

    def test_source_references(self):
        source = "\n".join(path.read_text() for path in SITE.glob("*.js"))
        paths = set(re.findall(r"\b(?:factory|products)/[\w./-]+\.(?:py|md|json)\b", source))
        self.assertTrue({"factory/job.py", "factory/observe.py", "factory/publish.py"} <= paths)
        for path in sorted(paths):
            with self.subTest(reference=path):
                self.assertTrue((ROOT / path).is_file())

    def test_factory_symbols(self):
        # Resolve the classes/functions cited after each shared module path
        # without importing a runner or opening any execution stores.
        source = "\n".join(path.read_text() for path in SITE.glob("*.js"))
        references = re.findall(r"(factory/[\w/]+\.py) · ([\w., ]+)", source)
        self.assertTrue(references)
        trees = {path: ast.parse((ROOT / path).read_text()) for path in {module for module, _ in references}}
        for path, names in references:
            for name in names.split(", "):
                with self.subTest(module=path, symbol=name):
                    scope = trees[path]
                    for part in name.split("."):
                        scope = next((node for node in scope.body
                                      if isinstance(node, (ast.ClassDef, ast.FunctionDef))
                                      and node.name == part), None)
                        self.assertIsNotNone(scope)

    def test_coverage_matches_plan(self):
        plan = (ROOT / "factory/IMPLEMENTATION_PLAN.md").read_text()
        expected = [
            [cell.strip() for cell in line.split("|")[1:4]]
            for line in plan.splitlines() if re.match(r"^\| \d+\.\d+", line)
        ]
        data = (SITE / "data.js").read_text().split("const outcomes =", 1)[1]
        rows, _ = json.JSONDecoder().raw_decode(data.lstrip())
        self.assertEqual(len(expected), 22)
        self.assertEqual(rows, expected)

    def test_site_hygiene(self):
        paths = [path for path in SITE.rglob("*") if path.is_file()]
        self.assertEqual(publish.check_hygiene(paths)["issues"], [])


if __name__ == "__main__":
    unittest.main()
