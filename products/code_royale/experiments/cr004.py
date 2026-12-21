"""Build the standalone CR-004 candidate on top of ranked release 42051591."""

import os
from pathlib import Path
import subprocess
import tempfile

from .. import adapter

BASE_RELEASE = adapter.HERE / "releases" / "42051591.cpp"


def materialize():
    patch = Path(__file__).resolve().with_name("CR-004.patch")
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / "42051591.cpp"
        copy.write_bytes(BASE_RELEASE.read_bytes())
        subprocess.run(["git", "apply", "--no-index", patch], cwd=temp, check=True)
        return copy.read_bytes()


def build(directory):
    directory = Path(directory).resolve()
    directory.mkdir(exist_ok=True, parents=True)
    source = directory / "cr004.cpp"
    binary = directory / "cr004"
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
