"""Measure standalone commands, deadline truncation and offline adapter parity."""
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"cr014"))
import bench as timing
from factory.arena import STRICT, SANITIZED, check_source_size, ensure_verified_binary

latency = timing.latency


def run(here=HERE):
    build = timing.BUILD.parent/here.name
    source = here/"candidate.cpp"
    fingerprint = timing.digest(source)
    size = check_source_size(source)
    build.mkdir(parents=True, exist_ok=True)
    driver = build/"driver.cpp"
    driver.write_text(latency._adapter_driver_source("CR005").replace(
        '#include "public_view.hpp"', '').replace(
        '#include "controls.hpp"', f'#include "{here}/adapter.hpp"').replace(
        "cr011::make_control(cr011::ControlId::CR005)", "cr011_make_external_candidate()"))
    jobs = {"default":(source, STRICT), "adapter":(driver, STRICT),
            "trace":(source, (*STRICT, "-DCR014_TRACE")),
            "fallback":(source, (*STRICT, "-DCR014_BUDGET_US=0")),
            "san":(source, (*SANITIZED, "-DCR014_BUDGET_US=100000000")),
            "control":(timing.HERE/"candidate.cpp", (*STRICT,"-DCR014_BUDGET_US=100000000"))}
    def compile_one(label):
        cpp,flags = jobs[label]
        return label, ensure_verified_binary(cpp, build/label, flags=flags)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as pool:
        bins = dict(pool.map(compile_one, jobs))
    scenarios = latency.build_scenarios(250)+[timing.crowd()]
    result = dict(sha256=fingerprint, source_bytes=size, scenarios={s.name:len(s.turns) for s in scenarios})
    outputs = {}
    for label in ("default", "adapter", "control", "fallback", "san"):
        stats, outputs[label] = latency._measure_binary(bins[label], scenarios)
        result["turns"] = latency._check_protocol_output(outputs[label], scenarios, label)
        print(label, stats["per_turn"], flush=True)
        if label in ("default","fallback"):
            result[label] = stats
            if not timing.timing_ok(stats):
                raise ValueError(f"{label} timing violation")
    if outputs["san"] != outputs["adapter"]:
        raise ValueError("sanitizer and adapter disagree at full depth")
    result["default_vs_full_changes"] = 0
    for i, s in enumerate(scenarios):
        for label in ("default","adapter","fallback"):
            for t, (a,b) in enumerate(zip(outputs[label][i],outputs["control"][i], strict=True)):
                if (t<25 and a!=b) or a.splitlines()[1]!=b.splitlines()[1]:
                    raise ValueError(f"{label} {s.name} opening or training changed")
                if label=="default":
                    result["default_vs_full_changes"] += a!=outputs["adapter"][i][t]
    searches = truncated = 0
    for _ in range(3):
        for s in scenarios:
            trial = subprocess.run([bins["trace"]],input=s.geometry+b"".join(s.turns),check=True,
                                   capture_output=True,timeout=30)
            depths = list(map(int,trial.stderr.splitlines()))
            if len(depths)!=len(s.turns):
                raise ValueError("trace length mismatch")
            for t,depth in enumerate(depths,1):
                if depth!=-1:
                    searches+=1
                    truncated+=depth<min(8,251-t)
    result["separate_trace"] = dict(searches=searches,truncated=truncated)
    if timing.digest(source)!=fingerprint:
        raise ValueError("source changed")
    result["checks"]="PASS" if not truncated and not result["default_vs_full_changes"] else "CUTOFF"
    (here/"verification.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result["checks"], result["default_vs_full_changes"], result["separate_trace"])


if __name__=="__main__":
    run()
