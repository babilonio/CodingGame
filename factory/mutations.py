"""Reproducible negative controls for the strategy screen, in disposable copies."""
import os
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

from .checks import check


def run(product, source=None, binary=None, *, strict_expected=True, allow_skip=False):
    source_path = Path(source) if source is not None else Path(product.SOURCE)
    text = source_path.read_text()
    compiler = shlex.split(os.environ.get("CXX", "g++"))
    flags = shlex.split(os.environ.get("CXXFLAGS", "-std=c++17 -O2"))
    candidate = Path(binary) if binary is not None else Path(product.CANDIDATE)
    check(product, candidate, "strategy", 100, 42, strict_expected=strict_expected)
    applied = 0
    with TemporaryDirectory() as directory:
        path = Path(directory) / "bot.cpp"
        mutated = path.with_suffix("")
        for name, old, new, reason in product.MUTATIONS:
            if text.count(old) != 1:
                if allow_skip:
                    print(f"Skipped {name}: mutation anchor is missing or not unique in {source_path.name}")
                    continue
                raise RuntimeError(f"Refresh mutation for {name}: expected one anchor")
            path.write_text(text.replace(old, new))
            subprocess.run([*compiler, *flags, str(path), "-o", str(mutated)], check=True)
            try:
                check(product, mutated, "strategy", 100, 42, mutation=name,
                      strict_expected=strict_expected)
            except (ValueError, RuntimeError) as error:
                if reason not in str(error):
                    raise
                print(f"Detected {name}: {error}")
            else:
                raise RuntimeError(f"Undetected mutation: {name}")
            applied += 1
    if applied == 0:
        print(f"No product mutations apply to {source_path}")
    return applied
