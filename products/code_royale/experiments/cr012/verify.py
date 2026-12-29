"""Reproduce the CR-011 protocol tests and compare decisions on identical inputs."""
import json
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from compare import HERE, OLD, BUILD, MODES, REFERENCE, digest
from factory.arena import STRICT, SANITIZED, check_source_size, ensure_verified_binary

sys.path.insert(0, str(OLD / "w0/contracts"))
import latency_runner as latency


def crowd():
    """Additional high-load snapshot stream, not intended as a match replay."""
    scenario = latency.build_scenario("late", 120)
    scenario.name = "crowd"
    for t in range(len(scenario.turns)):
        sites, units, gold, _ = latency._turn_state("late", t)
        queen = next(u for u in units if u["type"] < 0 and not u["side"])
        # Twenty-four more Knights around a buildable contact. Include future
        # spawns and low-HP towers. Stress the bounded branch and entity limits.
        queen.update(x=300, y=400)
        for i in range(24):
            angle = 2*math.pi*i/24 + t/20
            units.append(dict(x=300+round(210*math.cos(angle)),
                              y=400+round(210*math.sin(angle)), side=1, type=0, hp=25))
        sites[1].update(side=-1, kind=-1, value=-1, sub=-1, gold=100, cap=3)
        for i in (4, 5, 6):
            sites[i].update(side=1, kind=2, sub=0, value=1+i%3, gold=-1, cap=-1)
        for s in sites:
            if s["side"] and (s["x"]-300)**2+(s["y"]-400)**2 >= 90000:
                s["gold"] = s["cap"] = -1
                if s["kind"] == 0:
                    s["value"] = -1
        scenario.turns[t] = latency._encode_turn(sites, units, gold, 1)
    return scenario


def run(here=HERE, build=BUILD, adapter=HERE / "adapter.hpp"):
    os.chdir(here)
    build.mkdir(parents=True, exist_ok=True)
    source = here / "candidate.cpp"
    fingerprint = digest(source)
    size = check_source_size(source)
    driver = build / "driver.cpp"
    code = latency._adapter_driver_source("CR005")
    driver.write_text(code.replace('#include "public_view.hpp"', '').replace(
        '#include "controls.hpp"', f'#include "{adapter}"').replace(
        "cr011::make_control(cr011::ControlId::CR005)", "cr011_make_external_candidate()"))

    def compile_one(item):
        label, cpp, flags = item
        return label, ensure_verified_binary(cpp, build / label, flags=flags)

    jobs = [("reference", REFERENCE, STRICT), ("default", source, STRICT),
            ("sanitized", source, SANITIZED)]
    for mode in ("compat", "movement", "joint"):
        flags = (*STRICT, MODES[mode])
        jobs.extend([(mode, source, flags), (mode + "-adapter", driver, flags)])
    with ThreadPoolExecutor(max_workers=4) as pool:
        bins = dict(pool.map(compile_one, jobs))
    scenarios = latency.build_scenarios(250) + [crowd()]
    results = dict(sha256=fingerprint, source_bytes=size,
                   scenarios={s.name:len(s.turns) for s in scenarios}, latency_ms={})
    outputs = {}
    for label, binary in bins.items():
        stats, decisions = latency._measure_binary(binary, scenarios)
        results["turns"] = latency._check_protocol_output(decisions, scenarios, label)
        outputs[label] = decisions
        if label in ("movement", "joint", "default"):
            results["latency_ms"][label] = stats
            if stats["turn0_ms"] > 500 or stats["per_turn"]["p99"] > 25 or stats["per_turn"]["max"] > 35:
                raise RuntimeError(f"{label} timing failure {stats}")

    for mode in ("compat", "movement", "joint"):
        if outputs[mode] != outputs[mode + "-adapter"]:
            raise RuntimeError(f"{mode} adapter mismatch")
        for before, after in zip(outputs["reference"], outputs[mode], strict=True):
            if before[:25] != after[:25]:
                raise RuntimeError(f"{mode} changed the opening")
            if any(a.splitlines()[1] != b.splitlines()[1] for a,b in zip(before, after, strict=True)):
                raise RuntimeError(f"{mode} changed training")
    if outputs["compat"] != outputs["reference"]:
        raise RuntimeError("mode 0 control mismatch")
    if not outputs["sanitized"] == outputs["joint"] == outputs["default"]:
        raise RuntimeError("default, joint and sanitized builds disagree")
    if digest(source) != fingerprint:
        raise RuntimeError("source changed during verification")
    results["checks"] = "PASS"
    print(json.dumps(results, indent=2))
    (here / "verification.json").write_text(json.dumps(results, indent=2)+"\n")


if __name__ == "__main__":
    run()
