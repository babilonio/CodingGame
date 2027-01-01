"""Resolve and check a product's declared release candidate.

Port parity stays on products/<name>/bot.cpp. When products/<name>/candidate.json
exists, `make PRODUCT=<name> candidate` compiles that source and runs strategy,
applicable mutations, and optional product legality/latency/self-play hooks
against the declared file.
"""

from __future__ import annotations

import argparse
from importlib import import_module
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

from factory.checks import check
from factory.mutations import run as mutate
from factory.runner import digest
from factory.tickets import PRODUCTS, ROOT

SHA256_LEN = 64


class CandidateError(ValueError):
    """The declared release candidate is missing, unsafe or does not match its digest."""


def _product_dir(product, root=ROOT):
    if product not in PRODUCTS:
        raise CandidateError(f"Unknown product {product!r}")
    return Path(root) / "products" / product


def _safe_source(product_dir, relative):
    if not isinstance(relative, str) or not relative or relative.startswith(("/", "\\")):
        raise CandidateError("candidate source must be a relative path inside the product")
    path = (product_dir / relative).resolve()
    try:
        path.relative_to(product_dir.resolve())
    except ValueError as exc:
        raise CandidateError("candidate source must stay inside the product directory") from exc
    if not path.is_file():
        raise CandidateError(f"candidate source is missing: {relative}")
    return path


def resolve(product, root=ROOT):
    """Return the source, digest and binary path for the product under test."""
    product_dir = _product_dir(product, root)
    manifest_path = product_dir / "candidate.json"
    baseline = product_dir / "bot.cpp"
    if not manifest_path.is_file():
        source = baseline
        declared = False
        expected = None
        ident = "baseline"
    else:
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise CandidateError(f"{manifest_path} is not valid JSON") from exc
        if not isinstance(data, dict):
            raise CandidateError("candidate.json must be a JSON object")
        extra = set(data) - {"id", "source", "sha256"}
        if extra:
            raise CandidateError(f"candidate.json has unsupported keys: {sorted(extra)}")
        source = _safe_source(product_dir, data.get("source"))
        expected = data.get("sha256")
        if (
            not isinstance(expected, str) or len(expected) != SHA256_LEN
            or any(c not in "0123456789abcdef" for c in expected)
        ):
            raise CandidateError("candidate.json sha256 must be 64 lowercase hex characters")
        ident = data.get("id") or source.stem
        if not isinstance(ident, str) or not ident.strip():
            raise CandidateError("candidate.json id must be a non-empty string")
        declared = True
    sha = digest(source.read_bytes())
    if declared and sha != expected:
        raise CandidateError(f"candidate source digest {sha} does not match declared {expected}")
    binary = Path(root) / "build" / product / ("release" if declared else "bot")
    return {
        "product": product,
        "declared": declared,
        "id": ident,
        "source": source,
        "sha256": sha,
        "binary": binary,
        "strict_expected": not declared or source.resolve() == baseline.resolve(),
    }


def compile_candidate(info, *, cxx=None, cxxflags=None):
    source = Path(info["source"])
    binary = Path(info["binary"])
    binary.parent.mkdir(parents=True, exist_ok=True)
    compiler = shlex.split(cxx or os.environ.get("CXX", "g++"))
    flags = shlex.split(cxxflags or os.environ.get("CXXFLAGS", "-std=c++17 -O2 -Wall -Wextra -Wpedantic"))
    subprocess.run([*compiler, *flags, str(source), "-o", str(binary)], check=True)
    return binary


def load_adapter(product):
    return import_module(f"products.{product}.adapter")


def check_product(product, *, count=1000, seed=42, root=ROOT):
    info = resolve(product, root=root)
    adapter = load_adapter(product)
    binary = compile_candidate(info)
    print(f"Release candidate {info['id']}: {info['source'].relative_to(root)} sha256 {info['sha256']}")
    check(adapter, binary, "strategy", count, seed, strict_expected=info["strict_expected"])
    mutations = None
    require_applied = False
    if info["declared"]:
        mutations = getattr(adapter, "CANDIDATE_MUTATIONS", None)
        require_applied = not getattr(adapter, "ALLOW_NO_CANDIDATE_MUTATIONS", False)
        if mutations is None:
            mutations = adapter.MUTATIONS
    mutate(adapter, source=info["source"], binary=binary,
           strict_expected=info["strict_expected"], mutations=mutations,
           require_applied=require_applied)
    hook = getattr(adapter, "check_release_candidate", None)
    if callable(hook):
        hook(info["source"], binary)
    elif info["declared"]:
        print("No product legality/latency/self-play hook; interactive strategy covered deadlines and legal orders")
    print(f"PASS candidate {product} {info['id']}")
    return info


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    show = sub.add_parser("show", help="print the resolved release candidate")
    show.add_argument("product", choices=sorted(PRODUCTS))
    run = sub.add_parser("check", help="compile and check the release candidate")
    run.add_argument("product", choices=sorted(PRODUCTS))
    run.add_argument("--count", type=int, default=1000)
    run.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    try:
        if args.command == "show":
            info = resolve(args.product)
            printable = {k: (str(v) if isinstance(v, Path) else v) for k, v in info.items()}
            print(json.dumps(printable, indent=2))
            return 0
        if not 1 <= args.count <= 100000:
            parser.error("--count must be between 1 and 100000")
        check_product(args.product, count=args.count, seed=args.seed)
        return 0
    except (CandidateError, OSError, ValueError, RuntimeError) as exc:
        print(f"Check failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
