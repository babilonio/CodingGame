"""Run named development variants or the single sealed holdout evaluation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import itertools
import subprocess
from build import HERE, OUT, ROOT
from splits import config

HEADER = ("model seed hp seat opponent policy turns own enemy score early late drought "
          "attempted bought spawned hits paid denied collapse recovery warnings waits "
          "K A G oppK oppA oppG oppMulti oppRaid oppIncome oppWarn oppKB oppFirst").split()


def worker(lines):
    return subprocess.check_output([OUT / "arena"], input="".join(lines), text=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("policies", nargs="*")
    cli.add_argument("--holdout", action="store_true")
    cli.add_argument("--name", default="dev")
    cli.add_argument("--workers", type=int, default=10)
    args = cli.parse_args()
    cfg = config()
    if not args.holdout and (args.name == "holdout" or not args.name.isidentifier()):
        cli.error("Invalid development run name")
    if args.holdout:
        if (HERE / "holdout.json").exists():
            cli.error("Reserved split already spent")
        subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", "."], cwd=HERE, check=True)
        subprocess.run(["git", "ls-files", "--error-unmatch", "candidate.cpp", "freeze.sha256"], cwd=HERE, check=True)
        subprocess.run(["sha256sum", "-c", "preregistered.sha256"], cwd=HERE, check=True)
        subprocess.run(["sha256sum", "-c", HERE / "controls.sha256"], cwd=ROOT, check=True)
        if args.policies:
            cli.error("No variants on holdout")
        subprocess.run(["sha256sum", "-c", "freeze.sha256"], cwd=HERE, check=True)
        args.policies = [*cfg["controls"], "candidate"]
        args.name = "holdout"
        subprocess.run(["python3", HERE / "build.py"], cwd=HERE, check=True)
    seeds = cfg["holdout" if args.holdout else "dev"]
    profiles = ["live-Gold", "pinned"] if args.holdout else ["live-Gold"]
    jobs = [" ".join(map(str, row)) + "\n" for row in itertools.product(
        seeds, cfg["seats"], cfg["opponents"], args.policies or ["candidate"], profiles)]
    with (OUT / f"{args.name}.csv").open("x" if args.holdout else "w") as out:
        print(",".join(HEADER), file=out)
        with ThreadPoolExecutor(args.workers) as pool:
            for chunk in pool.map(worker, [jobs[i:i + 48] for i in range(0, len(jobs), 48)]):
                out.write(chunk)
