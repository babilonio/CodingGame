"""Reproducible negative controls for the strategy screen, in disposable copies."""
import os
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

from .checks import check


def run(product):
    source = product.SOURCE.read_text()
    compiler = shlex.split(os.environ.get("CXX", "g++"))
    flags = shlex.split(os.environ.get("CXXFLAGS", "-std=c++17 -O2"))
    check(product, product.CANDIDATE, "strategy", 100, 42)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "bot.cpp"
        binary = path.with_suffix("")
        for name, old, new, reason in product.MUTATIONS:
            if source.count(old) != 1:
                raise RuntimeError(f"Refresh mutation for {name}: expected one anchor")
            path.write_text(source.replace(old, new))
            subprocess.run([*compiler, *flags, str(path), "-o", str(binary)], check=True)
            try:
                check(product, binary, "strategy", 100, 42, mutation=name)
            except (ValueError, RuntimeError) as error:
                if reason not in str(error):
                    raise
                print(f"Detected {name}: {error}")
            else:
                raise RuntimeError(f"Undetected mutation: {name}")
