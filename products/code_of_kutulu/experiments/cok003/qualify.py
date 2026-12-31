"""One-shot reserved matrix. Default operation only checks the reservation."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from factory import arena
from factory.runner import digest

from . import panel, splits
from .fixtures import HERE, WORK

REVIEWER = "gemini-4-neon-review"
IMPLEMENTER = "astra-implementation"


def verify_unspent():
    data, ledger = splits.verify()
    if set(ledger.entries) != {splits.CAL, splits.DEV}:
        raise ValueError("Expected only calibration and development spend")
    if len(data[splits.SEALED]) != 48 or len(panel.gates()) != 46:
        raise ValueError("Qualification design drift")
    if panel.manifest(splits.DEV) != splits.read(WORK / splits.DEV / "manifest.json"):
        raise ValueError("Frozen panel drift")
    return {
        "split": splits.SEALED,
        "spent": False,
        "layouts": 48,
        "gates": 46,
        "reviewer": REVIEWER,
    }


def run(review_path):
    verify_unspent()
    from .audit import audit

    audit()
    review = splits.read(review_path)
    if (
        review.get("reviewer") != REVIEWER
        or REVIEWER == IMPLEMENTER
        or review.get("split") != splits.SEALED
        or review.get("verdict") != "approved"
        or review.get("pins_sha256") != digest((HERE / "pins.json").read_bytes())
    ):
        raise ValueError("Independent approval for this exact packet required")
    data, ledger = splits.verify()
    seeds = data[splits.SEALED]
    folder = WORK / splits.SEALED
    ledger.register(splits.SEALED, seeds)
    folder.mkdir()
    manifest = folder / "manifest.json"
    splits.save(manifest, panel.manifest(splits.SEALED))
    sha = digest(manifest.read_bytes())
    design = panel.spec(seeds)
    tasks = [
        (role, key, seeds[int(key[0][1:])])
        for key in list(design.keys())
        for role in panel.ROLES
    ]
    with ProcessPoolExecutor(5) as pool:
        results = list(pool.map(panel.task, tasks, chunksize=4))
    for i, role in enumerate(panel.ROLES):
        arena.save_matrix_with_sidecar(
            folder / (role + ".csv"), results[i::2], design, sha
        )
    report = panel.evaluate(folder, seeds)
    report["approval_sha256"] = digest(review_path.read_bytes())
    splits.save(folder / "report.json", report)
    if report["verdict"] != "PASS":
        raise ValueError("Qualification did not pass")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(run(args.review) if args.review else verify_unspent(), default=str)
    )
