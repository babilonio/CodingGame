"""Run phase2 for every product, then candidate checks when declared.

Reports every product, prints a closing pass/fail summary, and exits non-zero
if any product failed.
"""

from __future__ import annotations

import subprocess
import sys

from factory.tickets import PRODUCTS, ROOT


def run_make(product, target):
    result = subprocess.run(
        ["make", f"PRODUCT={product}", target],
        cwd=ROOT,
    )
    return result.returncode == 0


def main(argv=None):
    products = sorted(PRODUCTS)
    summary = []
    failed = False
    for product in products:
        print(f"==> {product} phase2", flush=True)
        phase2_ok = run_make(product, "phase2")
        print(("PASS" if phase2_ok else "FAIL") + f" {product} phase2", flush=True)
        candidate_ok = None
        if (ROOT / "products" / product / "candidate.json").is_file():
            print(f"==> {product} candidate", flush=True)
            candidate_ok = run_make(product, "candidate")
            print(("PASS" if candidate_ok else "FAIL") + f" {product} candidate", flush=True)
        product_ok = phase2_ok and (candidate_ok is not False)
        failed = failed or not product_ok
        summary.append((product, phase2_ok, candidate_ok, product_ok))
    print("check-all summary:")
    for product, phase2_ok, candidate_ok, product_ok in summary:
        parts = [f"phase2={'PASS' if phase2_ok else 'FAIL'}"]
        if candidate_ok is not None:
            parts.append(f"candidate={'PASS' if candidate_ok else 'FAIL'}")
        print(f"  {product}: {'PASS' if product_ok else 'FAIL'} ({', '.join(parts)})")
    if failed:
        print("check-all: one or more products failed")
        return 1
    print("check-all: all products passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
