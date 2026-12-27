"""Offline CR-010 Wave 1 benchmark runner.

Builds the strict-warning benchmark binary into build/cr010_wave1/opponents/
and evaluates all four new opponents on the CR-009 development seeds only
(48 layouts x 2 seats x 5 reference bots = 1920 games).
"""
import argparse
import concurrent.futures
import itertools
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build" / "cr010_wave1" / "opponents"
OURS = ["empress_fortress", "gold_tempo", "gold_denial_mixed", "gold_adaptive_macro"]
REFS = ["42109365", "cr006", "cr007", "cr008", "cr009"]
CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    subprocess.run([*CXX, str(HERE / "bench.cpp"), "-o", str(BUILD / "bench")], check=True)


def seeds():
    return [int(x) for x in (HERE.parents[1] / "cr009" / "dev.seeds").read_text().split()]


def run_chunk(lines):
    exe = str(BUILD / "bench")
    return subprocess.check_output([exe], input="".join(lines), text=True)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--workers", type=int, default=8)
    cli.add_argument("--out", default=str(HERE / "bench_results.csv"))
    args = cli.parse_args()
    build()
    seed_list = seeds()
    header = None
    rows = []
    timings = {}
    for our in OURS:
        jobs = []
        for seed, seat, ref in itertools.product(seed_list, (0, 1), REFS):
            jobs.append(f"{seed} {seat} {our} {ref} gold\n")
        chunks = [jobs[i:i + 48] for i in range(0, len(jobs), 48)]
        start = time.perf_counter()
        out_lines = []
        local_header = None
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            for result in pool.map(run_chunk, chunks):
                lines = result.splitlines()
                if not lines:
                    continue
                if local_header is None:
                    local_header = lines[0]
                out_lines.extend(lines[1:])
        elapsed = time.perf_counter() - start
        timings[our] = (elapsed, len(jobs))
        if header is None:
            header = local_header
        elif header != local_header:
            raise RuntimeError("benchmark header changed between runs")
        rows.extend(out_lines)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(header + "\n" + "\n".join(rows) + "\n")
    print(f"wrote {len(rows)} rows to {out_path}")
    for name, (elapsed, count) in timings.items():
        print(f"{name:20s} {count:4d} games  {elapsed:7.3f}s  {count / elapsed:8.1f} games/s")


if __name__ == "__main__":
    main()
