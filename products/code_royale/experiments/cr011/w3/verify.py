"""Strict, sanitized, and adapter-equivalence checks on public scenarios."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE.parent / "w0/contracts"))
import latency_runner as latency
from factory.arena import build_strict, build_sanitized

BUILD = ROOT / "build/cr011/w3"


def verify():
    source = HERE / "candidate.cpp"
    BUILD.mkdir(parents=True, exist_ok=True)
    data = source.read_bytes()
    if len(data) >= 100_000:
        raise ValueError("standalone source too large")
    driver = BUILD / "driver.cpp"
    text = latency._adapter_driver_source("CR005")
    text = text.replace('#include "public_view.hpp"', '').replace(
        '#include "controls.hpp"', f'#include "{HERE / "adapter.hpp"}"').replace(
        "cr011::make_control(cr011::ControlId::CR005)", "cr011_make_external_candidate()")
    driver.write_text(text)
    tests = build_strict(HERE / "test_candidate.cpp", BUILD / "unit")
    subprocess.run([tests], check=True)
    strict = build_strict(source, BUILD / "candidate")
    adapter = build_strict(driver, BUILD / "adapter")
    sanitized = build_sanitized(source, BUILD / "sanitized")
    scenarios = latency.build_scenarios(250)
    stats, reference = latency._measure_binary(strict, scenarios)
    turns = latency._check_protocol_output(reference, scenarios, "CR011")
    for binary in (adapter, sanitized):
        _, outputs = latency._measure_binary(binary, scenarios)
        if outputs != reference:
            raise ValueError(f"{binary.name} output diverged")
    if stats["turn0_ms"] > 500 or stats["per_turn"]["p99"] > 25 or stats["per_turn"]["max"] > 35:
        raise ValueError(f"latency failure {stats}")
    return dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), turns=turns,
                sanitizer_and_parity=True, latency=stats)


def verify_arena():
    """Compare release and sanitized builds on two dev layouts per suite."""
    sys.path.insert(0, str(HERE.parent / "w2"))
    import cr011_arena as arena
    from factory.arena import SANITIZED, ensure_verified_binary

    arena.verify_split_integrity("dev", arena.DEV_SEEDS)
    flags = (*SANITIZED, '-DCR011_CANDIDATE_HEADER="../w3/adapter.hpp"')
    sanitized = ensure_verified_binary(
        (arena.RUNNER_SRC, arena.CONTROLS_SRC),
        arena.BUILD_DIR / "cr011-candidate-asan", flags=flags)
    strict, _ = arena.ensure_runner(arena.DEV_SEEDS, external=True)
    games = {}
    for suite, opponents in (("panel", arena.PANEL_OPPONENTS), ("h2h", arena.H2H_OPPONENTS)):
        args = ["--candidate", "external", "--suite", suite, "--profiles", ",".join(arena.PROFILES),
                "--seeds", str(arena.DEV_SEEDS), "--shard", "0/48"]
        output = subprocess.check_output([sanitized, *args])
        games[suite] = len(output.splitlines()) - 1
        if games[suite] != 2 * 2 * len(opponents) * len(arena.PROFILES):
            raise ValueError(f"{suite} incomplete sanitizer run")
        if output != subprocess.check_output([strict, *args]):
            raise ValueError(f"{suite} sanitizer results diverged")
    return games


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arena", action="store_true", help=verify_arena.__doc__)
    args = parser.parse_args()
    result = verify()
    if args.arena:
        result["sanitized_arena_games"] = verify_arena()
    print(json.dumps(result, indent=2))
