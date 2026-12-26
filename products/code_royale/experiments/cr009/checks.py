"""Invoke the product CLI with reports directed into this experiment only."""
import json
import subprocess
import sys
from build import OUT, ROOT, HERE, CXX


def strategy(program):
    entry = (
        "import runpy,sys; from pathlib import Path; "
        "from products.code_royale import adapter; "
        "adapter.RUNS=Path(sys.argv.pop(1)); "
        "runpy.run_module('products.code_royale',run_name='__main__')"
    )
    folder = OUT / (program + "-reports")
    folder.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-B", "-c", entry, folder, "check", "--mode", "strategy",
                    "--candidate", OUT / program, "--count", "10000", "--seed", "995"],
                   cwd=ROOT, check=True)
    data = json.loads(max(folder.glob("interactive-*.json"), key=lambda p: p.stat().st_mtime_ns).read_text())
    assert data["verdict"] == "PASS"

    def hashes(run):
        return [r["output_sha256"] for r in [*run["cases"].values(), run["sequence"], *run["batches"]]]

    assert hashes(data["candidate"]) == hashes(data["repeat"])
    return hashes(data["candidate"])


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for program, flags in [("candidate", []),
                           ("sanitized", ["-O1", "-g", "-fno-omit-frame-pointer",
                                          "-fsanitize=address,undefined",
                                          "-fno-sanitize-recover=all", "-no-pie"])]:
        subprocess.run([*CXX, "-Werror", *flags, HERE / "candidate.cpp", "-o", OUT / program], check=True)
    a, b = strategy("candidate"), strategy("sanitized")
    assert a == b
    print(len(a), "matching hashes, probe SHA-256", a[-1])
