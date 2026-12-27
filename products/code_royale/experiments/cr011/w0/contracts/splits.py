#!/usr/bin/env python3
"""Generate the fresh CR-011 calibration and development seed splits.

The exclusion registry combines every historical public split, the CR-009
live/diagnostic seeds, ``git grep seed=`` across ``HEAD`` and ``ab8f1f8``, and
an optional read-only recursive scan of a caller-supplied ``--runs-dir``.
All comparisons use the effective 48-bit Java RNG identity
``seed & ((1 << 48) - 1)``.

No private path, filename or seed is written to any output file. The optional
runs directory is accepted on the CLI only and contributes solely to the
aggregate excluded count.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
EXPERIMENTS = ROOT / "products" / "code_royale" / "experiments"
MASK_48 = (1 << 48) - 1
HP_VALUES = list(range(25, 101, 5))
LAYOUTS_PER_HP = 6
CALIBRATION_LAYOUTS = len(HP_VALUES) * LAYOUTS_PER_HP  # 96
DEV_LAYOUTS = len(HP_VALUES) * LAYOUTS_PER_HP  # 96
CALIBRATION_RNG_SEED = 2026122711
DEV_RNG_SEED = 2026122712
RESERVED_SPLITS = [
    {"name": "cr011/validation", "layouts": 160, "status": "reserved_unopened"},
    {
        "name": "cr011/final_qualification",
        "layouts": 480,
        "status": "reserved_unopened",
    },
]
HASH_SCHEME = (
    "sha256 of newline-terminated sorted unique decimal seeds "
    "(raw values and effective 48-bit values separately)"
)


def effective_seed_48(seed: int) -> int:
    return int(seed) & MASK_48


def hp_for_seed(seed: int) -> int:
    return 25 + 5 * (
        (((seed ^ 0x5DEECE66D) * 0x5DEECE66D + 11) % (1 << 48)) >> 44
    )


def _sha256_seed_list(values) -> str:
    unique = sorted({int(v) for v in values})
    text = "".join(f"{v}\n" for v in unique)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _entry(name: str, raw_values) -> dict:
    raw = [int(v) for v in raw_values]
    return {
        "name": name,
        "layouts": len(set(raw)),
        "raw_sha256": _sha256_seed_list(raw),
        "effective48_sha256": _sha256_seed_list(
            {effective_seed_48(v) for v in raw}
        ),
        "_raw_values": raw,  # stripped before serialization
    }


def _read_json_maps(path: Path) -> list[int]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [int(v) for v in data["maps"]]


def _read_seed_file(path: Path) -> list[int]:
    tokens = path.read_text(encoding="utf-8").split()
    return [int(tok) for tok in tokens]


def _read_cr009_live_and_diag() -> list[int]:
    text = (EXPERIMENTS / "cr009" / "splits.py").read_text(encoding="utf-8")
    marker = "LIVE_AND_DIAG_SEEDS = {"
    if marker not in text:
        raise ValueError("could not find LIVE_AND_DIAG_SEEDS in cr009/splits.py")
    body = text.split(marker, 1)[1].split("}", 1)[0]
    return [int(v) for v in re.findall(r"\d+", body)]


def _git_seed_values(ref: str) -> list[int]:
    proc = subprocess.run(
        ["git", "grep", "-n", "seed=", ref],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"git grep failed for {ref}: {proc.stderr.strip()}")
    return [int(m) for m in re.findall(r"seed=(\d+)", proc.stdout)]


def public_source_entries() -> list[dict]:
    entries: list[dict] = []
    entries.append(
        _entry(
            "cr005/development",
            _read_json_maps(EXPERIMENTS / "cr005" / "development.json"),
        )
    )
    entries.append(
        _entry(
            "cr005/holdout",
            _read_json_maps(EXPERIMENTS / "cr005" / "holdout.json"),
        )
    )
    manifest = json.loads(
        (EXPERIMENTS / "cr006" / "manifest.json").read_text(encoding="utf-8")
    )
    entries.append(_entry("cr006/dev", manifest["dev"]))
    entries.append(_entry("cr006/holdout", manifest["holdout"]))
    for experiment in ("cr007", "cr008", "cr009"):
        for split in ("dev", "holdout"):
            entries.append(
                _entry(
                    f"{experiment}/{split}",
                    _read_seed_file(EXPERIMENTS / experiment / f"{split}.seeds"),
                )
            )
    entries.append(_entry("cr009/live_and_diag", _read_cr009_live_and_diag()))
    entries.append(
        _entry(
            "cr010/holdout",
            _read_seed_file(EXPERIMENTS / "cr010" / "holdout.seeds"),
        )
    )
    entries.append(_entry("git:HEAD", _git_seed_values("HEAD")))
    entries.append(_entry("git:ab8f1f8", _git_seed_values("ab8f1f8")))
    return entries


MAX_PRIVATE_SCAN_BYTES = 5 * 1024 * 1024


def scan_runs_dir(runs_dir: Path) -> set[int]:
    """Read-only recursive seed extraction from local run files.

    Unreadable entries and files larger than 5 MiB raise instead of being
    silently skipped, and signed seed tokens are parsed safely.
    """
    runs_dir = Path(runs_dir)
    if not runs_dir.is_dir():
        raise ValueError(f"runs directory does not exist: {runs_dir}")
    seeds: set[int] = set()
    token_post = re.compile(rb'"seed"\s*:\s*([+-]?[0-9]+)')
    token_eq = re.compile(rb"seed=([+-]?[0-9]+)")

    def on_walk_error(exc: OSError) -> None:
        raise ValueError(f"cannot scan private runs directory: {exc}") from exc

    for dirpath, _dirnames, filenames in os.walk(runs_dir, onerror=on_walk_error):
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            try:
                if not path.is_file():
                    raise ValueError(
                        f"private scan entry is not a regular file: {path}"
                    )
                size = path.stat().st_size
                if size > MAX_PRIVATE_SCAN_BYTES:
                    raise ValueError(
                        f"private scan file exceeds 5 MiB limit "
                        f"({size} bytes): {path}"
                    )
                blob = path.read_bytes()
            except ValueError:
                raise
            except OSError as exc:
                raise ValueError(
                    f"cannot read private scan file: {path}: {exc}"
                ) from exc
            if len(blob) > MAX_PRIVATE_SCAN_BYTES:
                raise ValueError(
                    f"private scan file grew beyond 5 MiB limit: {path}"
                )
            for match in token_eq.finditer(blob):
                seeds.add(int(match.group(1)))
            for match in token_post.finditer(blob):
                seeds.add(int(match.group(1)))
    return seeds


def collect_exclusion(runs_dir: Path | None = None):
    entries = public_source_entries()
    excluded_eff: set[int] = set()
    for entry in entries:
        for value in entry["_raw_values"]:
            excluded_eff.add(effective_seed_48(value))
    private_eff_added = 0
    if runs_dir is not None:
        private_eff = {
            effective_seed_48(v) for v in scan_runs_dir(Path(runs_dir))
        }
        private_eff_added = len(private_eff - excluded_eff)
        excluded_eff |= private_eff
    public_entries = []
    for entry in entries:
        public_entries.append(
            {
                "name": entry["name"],
                "layouts": entry["layouts"],
                "raw_sha256": entry["raw_sha256"],
                "effective48_sha256": entry["effective48_sha256"],
            }
        )
    return public_entries, excluded_eff, private_eff_added


def generate_split(
    *,
    name: str,
    layouts: int,
    rng_seed: int,
    excluded_eff: set[int],
    used_eff: set[int],
) -> list[int]:
    if layouts != len(HP_VALUES) * LAYOUTS_PER_HP:
        raise ValueError("unexpected split layout count")
    rng = random.Random(rng_seed)
    seeds: list[int] = []
    counts: Counter[int] = Counter()
    while len(seeds) < layouts:
        seed = rng.randrange(1, 10**9)
        eff = effective_seed_48(seed)
        if eff in excluded_eff or eff in used_eff:
            continue
        hp = hp_for_seed(seed)
        if counts[hp] >= LAYOUTS_PER_HP:
            continue
        seeds.append(seed)
        counts[hp] += 1
        used_eff.add(eff)
    return seeds


def _write_seed_file(path: Path, seeds) -> None:
    path.write_text("".join(f"{int(s)}\n" for s in seeds), encoding="utf-8")


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_outputs(runs_dir: Path | None = None):
    public_entries, excluded_eff, private_added = collect_exclusion(runs_dir)
    used_eff: set[int] = set()
    calibration = generate_split(
        name="calibration",
        layouts=CALIBRATION_LAYOUTS,
        rng_seed=CALIBRATION_RNG_SEED,
        excluded_eff=excluded_eff,
        used_eff=used_eff,
    )
    dev = generate_split(
        name="dev",
        layouts=DEV_LAYOUTS,
        rng_seed=DEV_RNG_SEED,
        excluded_eff=excluded_eff,
        used_eff=used_eff,
    )
    allocated = [
        {
            "name": "cr011/calibration",
            "status": "allocated",
            "layouts": len(calibration),
            "hp_balance": "6x16",
            "rng_seed": CALIBRATION_RNG_SEED,
            "raw_sha256": _sha256_seed_list(calibration),
            "effective48_sha256": _sha256_seed_list(
                {effective_seed_48(v) for v in calibration}
            ),
        },
        {
            "name": "cr011/dev",
            "status": "allocated",
            "layouts": len(dev),
            "hp_balance": "6x16",
            "rng_seed": DEV_RNG_SEED,
            "raw_sha256": _sha256_seed_list(dev),
            "effective48_sha256": _sha256_seed_list(
                {effective_seed_48(v) for v in dev}
            ),
        },
    ]
    ledger = {
        "schema": "cr011-spent-splits-v1",
        "effective_mask": "0xffffffffffff",
        "hash_scheme": HASH_SCHEME,
        "excluded_unique_effective48": len(excluded_eff),
        "spent_splits": public_entries,
        "allocated_splits": allocated,
        "reserved_splits": RESERVED_SPLITS,
    }
    summary = {
        "excluded_unique_effective48": len(excluded_eff),
        "public_spent_splits": len(public_entries),
        "private_scan_effective48_added": private_added,
        "calibration_rng_seed": CALIBRATION_RNG_SEED,
        "dev_rng_seed": DEV_RNG_SEED,
        "calibration_layouts": len(calibration),
        "dev_layouts": len(dev),
        "calibration_hp_counts": {
            str(hp): sum(1 for s in calibration if hp_for_seed(s) == hp)
            for hp in HP_VALUES
        },
        "dev_hp_counts": {
            str(hp): sum(1 for s in dev if hp_for_seed(s) == hp)
            for hp in HP_VALUES
        },
        "calibration_sha256": _sha256_seed_list(calibration),
        "dev_sha256": _sha256_seed_list(dev),
    }
    return calibration, dev, ledger, summary


def write_outputs(out_dir: Path, runs_dir: Path | None = None) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    calibration, dev, ledger, summary = build_outputs(runs_dir)
    calibration_path = out_dir / "calibration.seeds"
    dev_path = out_dir / "dev.seeds"
    ledger_path = out_dir / "spent_splits.json"
    _write_seed_file(calibration_path, calibration)
    _write_seed_file(dev_path, dev)
    ledger_path.write_text(
        json.dumps(ledger, indent=2, sort_keys=False) + "\n", encoding="utf-8"
    )
    manifest_lines = [
        f"{_file_sha256(calibration_path)}  calibration.seeds",
        f"{_file_sha256(dev_path)}  dev.seeds",
        f"{_file_sha256(ledger_path)}  spent_splits.json",
    ]
    (out_dir / "splits.sha256").write_text(
        "\n".join(manifest_lines) + "\n", encoding="utf-8"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runs-dir",
        type=Path,
        default=None,
        help="optional read-only local runs directory to scan for exclusions",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=HERE,
        help="directory for calibration.seeds, dev.seeds and ledger files",
    )
    args = parser.parse_args(argv)
    summary = write_outputs(args.out_dir, args.runs_dir)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
