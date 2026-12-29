"""Offline standalone timing and command checks. No network or match allocation."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BUILD = ROOT / "build/cr014"
OLD = HERE.parent / "cr013"
sys.path.insert(0, str(HERE.parent / "cr012"))
from verify import crowd, latency
from factory.replay import verify_identity


def failures():
    plan = json.loads((ROOT / "runs/cr013/live/plan.json").read_text())
    for i, pair in enumerate(plan["pairs"], 1):
        report = json.loads(Path(pair["candidate"]).read_text())
        if not report["summary"].get("fault"):
            continue
        log = report["response"]["log"]
        verify_identity(log, pair)
        seat = pair["seat"]
        if report["sha256"] != plan["candidate_sha256"] or log["scores"][seat] != -1:
            raise ValueError("unexpected failure")
        frames = log["frames"]
        turns = len(frames) // 2
        data = f"{int(pair['options'][5:])} {seat} {turns}\n"
        recorded = []
        for j, frame in enumerate(frames[1:-2]):
            action, train = frame["stdout"].splitlines()[:2]
            order = f"{action}\n{train}\n"
            data += order
            if j % 2 == seat:
                recorded.append(order.encode())
        stream = subprocess.check_output([BUILD / "reconstruct"], input=data.encode())
        geom, *blocks = stream.rstrip(b"\n").split(b"\n\n")
        if len(blocks) != turns or len(recorded) != turns - 1:
            raise ValueError("incomplete replay")
        yield latency.Scenario(f"pair{i}", geom+b"\n", [b+b"\n" for b in blocks],
                               tuple(range(int(geom.splitlines()[0])))), recorded


def last_turn(binary, scenario, repeats=9):
    samples = []
    for _ in range(repeats):
        proc = latency._InteractiveProcess([str(binary)])
        try:
            proc.write(scenario.geometry)
            for block in scenario.turns:
                start = time.monotonic()
                proc.write(block)
                proc.readline(3)
                proc.readline(3)
                elapsed = (time.monotonic()-start)*1000
            samples.append(elapsed)
            if proc.close_and_wait() != (0, b"", b""):
                raise RuntimeError("unexpected replay output")
        except Exception:
            proc.abort()
            raise
    return dict(median_ms=round(statistics.median(samples), 3), max_ms=round(max(samples), 3))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    jobs = {
        "reconstruct": (HERE / "reconstruct.cpp", "-O2"),
        "old-O2": (OLD / "candidate.cpp", "-O2"),
        "old-O0": (OLD / "candidate.cpp", "-O0"),
    }
    for label, flags in {
        "new-O2": ["-O2"],
        "new-O0": ["-O0"],
        "slow": ["-O0", "-DCR014_NO_OPT"],
        "zero": ["-O2", "-DCR014_BUDGET_US=0"],
    }.items():
        jobs[label] = (HERE / "candidate.cpp", *flags)
        jobs[label+"-trace"] = (*jobs[label], "-DCR014_TRACE")

    def compile_one(item):
        label, (source, *flags) = item
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Wpedantic",
                        "-Werror", *flags, source, "-o", BUILD / label], check=True)

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(compile_one, jobs.items()))


def depths(label, scenarios):
    """Separate instrumented pass. Depth statistics exclude non-raid turns."""
    counts = Counter()
    cuts = 0
    for s in scenarios:
        result = subprocess.run([BUILD / (label+"-trace")], check=True, timeout=30,
                                input=s.geometry+b"".join(s.turns), capture_output=True)
        values = list(map(int, result.stderr.splitlines()))
        if len(values) != len(s.turns):
            raise RuntimeError("trace length mismatch")
        for t, depth in enumerate(values, 1):
            if depth == -1:
                continue
            horizon = min(8, 251-t)
            if not 1 <= depth <= horizon or (label == "zero" and depth != 1):
                raise RuntimeError("invalid cutoff")
            counts[depth] += 1
            cuts += depth < horizon
    if not counts or (label in ("slow", "zero") and not cuts):
        raise RuntimeError("no deadline coverage")
    return dict(searches=sum(counts.values()), truncated=cuts, depth=dict(sorted(counts.items())))


def timing_ok(stats):
    return (stats["turn0_ms"] < 500 and stats["per_turn"]["p99"] < 25
            and stats["per_turn"]["max"] < 35)


def main():
    source = HERE / "candidate.cpp"
    fingerprint = digest(source)
    old_hash = digest(OLD / "candidate.cpp")
    if old_hash != "9d7a135068b7d2766e55b2da13264f7bd644899d127ccd5ce6f6bd81c79023d4":
        raise RuntimeError("reference changed")
    if source.stat().st_size >= 100000:
        raise RuntimeError("source too large")
    build()
    cases = list(failures())
    if [len(s.turns) for s, _ in cases] != [26, 38, 29, 26]:
        raise RuntimeError("unexpected failure set")
    synthetic = latency.build_scenarios(250)+[crowd()]
    scenarios = synthetic+[s for s, _ in cases]
    report = dict(sha256=fingerprint, source_bytes=source.stat().st_size,
                  reference_sha256=old_hash,
                  compiler=subprocess.check_output(["g++", "-dumpfullversion"], text=True).strip(),
                  synthetic={s.name:len(s.turns) for s in synthetic},
                  results={}, replay_repeats=9, reconstructions={})
    issues = []
    for label in ["old-O2", "new-O2", "new-O0", "slow", "zero"]:
        stats, outputs = latency._measure_binary(BUILD / label, scenarios)
        turns = latency._check_protocol_output(outputs, scenarios, label)
        if label == "old-O2":
            reference = outputs
        differences = {}
        for s, before, after in zip(scenarios, reference, outputs, strict=True):
            if before[:25] != after[:25]:
                raise RuntimeError("opening changed")
            changed = 0
            for block, a, b in zip(s.turns, before, after, strict=True):
                if a.splitlines()[1] != b.splitlines()[1]:
                    raise RuntimeError("training changed")
                if b.startswith(b"BUILD ") and int(b.split()[1]) != int(block.split()[1]):
                    raise RuntimeError("built outside contact")
                changed += a != b
            differences[s.name] = changed
        result = dict(turns=turns, latency_ms=stats, changed_commands=differences)
        report["results"][label] = result
        print(label, stats["per_turn"], sum(differences.values()), flush=True)
        if label == "new-O2" and any(differences.values()):
            issues.append("optimized command mismatch")
        if label != "old-O2" and not timing_ok(stats):
            issues.append(label+" latency")
    for i, (s, recorded) in enumerate(cases, len(synthetic)):
        missed = [j for j, (a, b) in enumerate(zip(recorded, reference[i][:-1], strict=True), 1)
                  if a != b]
        metrics = {}
        for label in ["old-O2", "new-O2", "old-O0", "new-O0", "slow"]:
            metrics[label] = last_turn(BUILD / label, s, report["replay_repeats"])
            if label not in ("old-O0", "old-O2") and metrics[label]["max_ms"] >= 35:
                issues.append(s.name+" "+label+" latency")
        report["reconstructions"][s.name] = dict(turn=len(s.turns),
                                                mismatched_prior_turns=missed,
                                                last_turn=metrics)
        print(s.name, metrics, flush=True)
    for label in ["new-O2", "new-O0", "slow", "zero"]:
        trace = depths(label, scenarios)
        report["results"][label]["separate_trace"] = trace
        if label == "new-O2" and trace["truncated"]:
            issues.append("optimized trace cutoff")
        print(label, trace, flush=True)
    if digest(source) != fingerprint or digest(OLD / "candidate.cpp") != old_hash:
        raise RuntimeError("source changed during run")
    report.update(issues=issues, offline_latency_check="FAIL" if issues else "PASS")
    (HERE / "timings.json").write_text(json.dumps(report, indent=2)+"\n")
    if issues:
        raise SystemExit(issues)


if __name__ == "__main__":
    main()
