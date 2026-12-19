"""Build the standalone TF-001 candidate without modifying the ranked source."""

import os
from pathlib import Path
import subprocess
import tempfile

from .. import adapter


def materialize():
    patch = Path(__file__).resolve().with_name("TF-001.patch")
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / "bot.cpp"
        copy.write_bytes(adapter.SOURCE.read_bytes())
        subprocess.run(["git", "apply", "--no-index", patch], cwd=temp, check=True)
        return copy.read_bytes()


def build(directory):
    directory = Path(directory).resolve()
    directory.mkdir(exist_ok=True, parents=True)
    source = directory / "tf001.cpp"
    binary = directory / "tf001"
    source.write_bytes(materialize())
    subprocess.run(
        [
            os.environ.get("CXX", "g++"),
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Wpedantic",
            "-O2",
            source,
            "-o",
            binary,
        ],
        check=True,
    )
    return binary


if __name__ == "__main__":
    print(build(adapter.CANDIDATE.parent))
