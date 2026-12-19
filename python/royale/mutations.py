"""Reproducible negative controls for the strategy screen, in disposable copies."""
import os
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

from .checks import check
from .local import CANDIDATE, ROOT

# Require a specific failure so a broken build or unrelated crash cannot count.
MUTATIONS = [
    ("missing flush", "<< endl;", r"<< '\n';", "turn 0: Response deadline"),
    ("knight cost", "KnightCost = 80", "KnightCost = 81", "danger-419: expected"),
    ("danger boundary", "queen) < 420", "queen) <= 420", "danger-420: expected"),
    ("stale later turns", "cout << queenAction", r"""
        static int turns = 0;
        if (++turns > 1) { cout << "WAIT\nTRAIN" << endl; continue; }
        cout << queenAction""", "training sequence: expected"),
]


def main():
    source = (ROOT / "royale/bot.cpp").read_text()
    compiler = shlex.split(os.environ.get("CXX", "g++"))
    flags = shlex.split(os.environ.get("CXXFLAGS", "-std=c++17 -O2"))
    check(CANDIDATE, "strategy", 100, 42)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "bot.cpp"
        binary = path.with_suffix("")
        for name, old, new, reason in MUTATIONS:
            if source.count(old) != 1:
                raise RuntimeError(f"Refresh mutation for {name}: expected one anchor")
            path.write_text(source.replace(old, new))
            subprocess.run([*compiler, *flags, str(path), "-o", str(binary)], check=True)
            try:
                check(binary, "strategy", 100, 42)
            except (ValueError, RuntimeError) as error:
                if reason not in str(error):
                    raise
                print(f"Detected {name}: {error}")
            else:
                raise RuntimeError(f"Undetected mutation: {name}")


if __name__ == "__main__":
    main()
