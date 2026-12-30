"""Integration with the real Make targets in an isolated, disposable repository."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from factory import arena, publish
from factory.scaffold import scaffold


class ScaffoldTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_dry_run_and_rejections(self):
        paths = scaffold("demo_2", "demo-2", 1, root=self.root, dry_run=True)
        self.assertIn(Path("products/demo_2/reference.py"), paths)
        for slug in ("", "A", "_a", "1a", "a-b", "a.b", "../a", "a/b", "a\n"):
            with self.subTest(slug=slug), self.assertRaises(ValueError):
                scaffold(slug, "demo", 1, root=self.root)
        for puzzle, lines in (("../invalid", 1), ("demo", 0), ("demo", True), ("demo", 5000)):
            with self.assertRaises(ValueError):
                scaffold("demo", puzzle, lines, root=self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_existing_paths_and_symlinks(self):
        legacy = self.root / "legacy/demo.py"
        legacy.parent.mkdir()
        legacy.write_text("untouched")
        with self.assertRaises(FileExistsError):
            scaffold("demo", "demo", 1, root=self.root, with_reference=True)
        self.assertEqual(legacy.read_text(), "untouched")
        self.assertFalse((self.root / "products").exists())
        (self.root / "products").symlink_to(legacy.parent)
        with self.assertRaises(FileExistsError):
            scaffold("demo", "demo", 1, root=self.root)

    def test_phase2_and_hygiene(self):
        repo = Path(__file__).resolve().parents[2]
        shutil.copy(repo / "Makefile", self.root)
        # Do not recursively invoke this integration test in the child make.
        (self.root / "factory/tests").mkdir(parents=True)
        shutil.copy(repo / "factory/tests/test_runner.py", self.root / "factory/tests")
        for module in (repo / "factory").glob("*.py"):
            shutil.copy(module, self.root / "factory")
        env = dict(os.environ, PYTHONPATH="", CXX="g++", CXXFLAGS=" ".join(arena.STRICT))
        for key in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS"):
            env.pop(key, None)

        def run(*cmd):
            proc = subprocess.run(cmd, cwd=self.root, text=True, env=env, timeout=90,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            return proc.stdout

        for slug, lines, options in (("demo", 2, []), ("demo_b", 1, ["--with-reference"])):
            with self.subTest(slug=slug):
                files = run(sys.executable, "-m", "factory.scaffold", "new", slug,
                            "--root", self.root, "--puzzle-id", "demo-2", "--lines", str(lines),
                            "--first-ms", "1200", "--turn-ms", "100", *options).splitlines()
                self.assertEqual(len(files), 14)
                directory = self.root / "products" / slug
                ref = self.root / f"legacy/{slug}.py" if options else directory / "reference.py"
                self.assertTrue(ref.is_file())
                portal = json.loads((directory / "portal.json").read_text())
                self.assertEqual(portal["id"], "demo-2")
                self.assertIn("metrics", portal["evidence"])
                spec = arena.MatrixSpec.load(directory / "arena/arena_spec.json")
                self.assertEqual(len(list(spec.keys())), 8)
                self.assertEqual(publish.check_hygiene(files, repo_root=self.root),
                                 {"checked": 14, "issues": []})
                with self.assertRaises(FileExistsError):
                    scaffold(slug, "other", 3, root=self.root)
                output = run("make", f"PRODUCT={slug}", "phase2")
                for expected in ("Ran 3 tests", "PASS port", "PASS strategy",
                                 "0 differences across 1000 synthetic turns"):
                    self.assertIn(expected, output)
                self.assertEqual(output.count("Detected "), 4)
                reports = [json.loads(p.read_bytes()) for p in (self.root / "runs" / slug)
                           .glob("interactive-*.json")]
                self.assertEqual([r["verdict"] for r in reports].count("PASS"), 3)
                self.assertEqual(sum(r["verdict"] == "FAIL" and "mutation" in r for r in reports), 4)
                self.assertTrue(all((r["first_ms_limit"], r["turn_ms_limit"]) == (1200, 100)
                                    for r in reports))

    def test_variable_scaffold_phase2_cli_and_hygiene(self):
        repo = Path(__file__).resolve().parents[2]
        shutil.copy(repo / "Makefile", self.root)
        (self.root / "factory/tests").mkdir(parents=True)
        shutil.copy(repo / "factory/tests/test_runner.py", self.root / "factory/tests")
        for module in (repo / "factory").glob("*.py"):
            shutil.copy(module, self.root / "factory")
        env = dict(os.environ, PYTHONPATH="", CXX="g++", CXXFLAGS=" ".join(arena.STRICT))
        for key in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS"):
            env.pop(key, None)

        def run(*cmd):
            proc = subprocess.run(cmd, cwd=self.root, text=True, env=env, timeout=90,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            return proc.stdout

        files = run(sys.executable, "-m", "factory.scaffold", "new", "demo_var",
                    "--root", self.root, "--puzzle-id", "demo-var", "--lines", "variable",
                    "--first-ms", "1200", "--turn-ms", "100").splitlines()
        self.assertEqual(len(files), 14)
        self.assertEqual(publish.check_hygiene(files, repo_root=self.root),
                         {"checked": 14, "issues": []})
        portal = json.loads((self.root / "products/demo_var/portal.json").read_text())
        self.assertEqual(portal["evidence"]["metrics"], [["Lines per turn", "variable (1-3)"]])
        output = run("make", "PRODUCT=demo_var", "phase2")
        for expected in ("Ran 3 tests", "PASS port", "PASS strategy",
                         "0 differences across 1000 synthetic turns"):
            self.assertIn(expected, output)
        self.assertEqual(output.count("Detected "), 4)
        self.assertIn("('HIGH', 'HIGH', 'HIGH')",
                      run(sys.executable, "-m", "products.demo_var", "case", "boundary"))
        run(sys.executable, "-m", "products.demo_var", "probe", "5", "--seed", "42")
        bench = run(sys.executable, "-m", "products.demo_var", "benchmark",
                    "--count", "25", "--seed", "42")
        self.assertIn("0 differences across 25 synthetic turns", bench)
