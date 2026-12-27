"""Compile and benchmark CR-010 Wave 1 candidate parity on Gold replays.

Usage: python3 benchmark_parity.py --runs-dir /path/to/runs/code_royale

Reads only public replay structure and command streams from the local runs
directory. Outputs only aggregate metrics; no nicknames or raw replay data
are written into the tracked summary.
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build/cr010_wave1/physics"
INSPECT = HERE / "inspect_divergence.cpp"
CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]


def read_log(data):
    data = data.get("response", data)
    return data.get("log", data)


def load_screen(root):
    for screen, stamp in [(7, "171030.686736"), (8, "181651.855268")]:
        plan = json.loads((root / f"cr00{screen}-v1.plan.json").read_text())
        report = json.loads((root / f"paired-20261226T{stamp}Z.json").read_text())
        for j, (p, q) in enumerate(zip(plan["pairs"], report["pairs"], strict=True)):
            assert p["options"] == q["options"] and p["seat"] == q["seat"]
            for version, tag in [(5, "baseline"), (screen, "candidate")]:
                raw = (root / Path(p[tag]).name).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == q[tag]["report_sha256"]
                data = json.loads(raw)
                log = data.get("response", data)["log"]
                assert log["scores"] == q[tag]["scores"]
                seed = int(log["game_options"].split("=")[1])
                frames = log["frames"][1:]
                assert all(f["agent"] == i % 2 for i, f in enumerate(frames))
                assert len(frames) == 2 * q[tag]["turns"]
                commands = [f["stdout"].strip() for f in frames]
                assert all(len(s.splitlines()) == 2 for s in commands)
                seat = p["seat"]
                yield {
                    "dataset": f"screen{screen}", "version": version,
                    "seed": seed, "seat": seat,
                    "own": int(log["scores"][seat]),
                    "enemy": int(log["scores"][1 - seat]),
                    "turns": len(frames) // 2, "commands": commands,
                }


def load_raw(root):
    raw_dir = root / "cr006_raw"
    manifest = json.loads((raw_dir / "manifest.json").read_text())
    for entry in manifest["replays"]:
        data = json.loads((raw_dir / Path(entry["file"]).name).read_text())
        log = read_log(data)
        seed = int(log["game_options"].split("=")[1])
        frames = log["frames"][1:]
        assert all(f["agent"] == i % 2 for i, f in enumerate(frames))
        commands = [f["stdout"].strip() for f in frames]
        assert all(len(s.splitlines()) == 2 for s in commands)
        seat = entry["seat"]
        scores = log["scores"]
        yield {
            "dataset": "raw", "version": 5, "seed": seed, "seat": seat,
            "own": int(scores[seat]), "enemy": int(scores[1 - seat]),
            "turns": len(frames) // 2, "commands": commands,
        }


def build_binaries():
    BUILD.mkdir(parents=True, exist_ok=True)
    candidate = BUILD / "inspect_candidate"
    baseline = BUILD / "inspect_baseline"
    subprocess.run([*CXX, str(INSPECT), "-o", str(candidate)], check=True)
    subprocess.run([*CXX, "-DCR010_BASELINE", str(INSPECT), "-o", str(baseline)],
                   check=True)
    return baseline, candidate


def run_inspect(binary, games):
    stream = ""
    for g in games:
        stream += (f"{g['seed']} {g['seat']} {g['version']} 25 1 {g['turns']}\n"
                   + "\n".join(g["commands"]) + "\n")
    output = subprocess.check_output([str(binary)], input=stream, text=True)
    rows = []
    for line in output.splitlines():
        if not line.startswith("RESULT "):
            continue
        fields = {}
        for token in line.split()[1:]:
            key, value = token.split("=", 1)
            fields[key] = int(value)
        rows.append(fields)
    assert len(rows) == len(games), (len(rows), len(games))
    assert all(r["seed"] == g["seed"] and r["seat"] == g["seat"]
               and r["version"] == g["version"] for r, g in zip(rows, games))
    return rows


def metrics(games, rows):
    pairs = list(zip(games, rows, strict=True))
    total_error = sum(abs(r["own"] - g["own"]) + abs(r["enemy"] - g["enemy"])
                      for g, r in pairs)
    exact_hp = sum((r["own"], r["enemy"]) == (g["own"], g["enemy"])
                   for g, r in pairs)
    exact_duration = sum(
        r["turns"] == g["turns"] and
        (r["turns"] == 250 or min(r["own"], r["enemy"]) == 0)
        for g, r in pairs)
    def sign(a, b):
        return (a > b) - (a < b)
    outcome = sum(sign(r["own"], r["enemy"]) == sign(g["own"], g["enemy"])
                  for g, r in pairs)
    prefix = statistics.median(
        r["div"] - 1 if r["div"] else r["turns"] for g, r in pairs)
    mismatches = sum(r["miss"] for g, r in pairs)
    warnings = sum(r["warnings"] for g, r in pairs)
    return {
        "games": len(pairs),
        "summed_abs_hp_error": total_error,
        "exact_hp_pairs": exact_hp,
        "exact_duration": exact_duration,
        "outcome_sign": outcome,
        "median_matching_prefix": prefix,
        "total_decision_mismatches": mismatches,
        "warnings": warnings,
    }


def summarize(games, rows):
    groups = {
        "screen7": lambda g: g["dataset"] == "screen7",
        "screen8": lambda g: g["dataset"] == "screen8",
        "screen32": lambda g: g["dataset"] in ("screen7", "screen8"),
        "cr006_raw": lambda g: g["dataset"] == "raw",
        "all42": lambda g: True,
    }
    out = {}
    for name, keep in groups.items():
        idx = [i for i, g in enumerate(games) if keep(g)]
        out[name] = metrics([games[i] for i in idx], [rows[i] for i in idx])
    return out


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--runs-dir", required=True,
                     help="directory containing Gold plans, replays, cr006_raw")
    cli.add_argument("--out", default=str(HERE / "parity_summary.json"),
                     help="JSON summary path (tracked aggregate output)")
    args = cli.parse_args()
    root = Path(args.runs_dir)
    if not root.is_dir():
        cli.error(f"runs directory not found: {root}")
    games = list(load_screen(root)) + list(load_raw(root))
    baseline_bin, candidate_bin = build_binaries()
    baseline_rows = run_inspect(baseline_bin, games)
    candidate_rows = run_inspect(candidate_bin, games)
    summary = {
        "baseline_sha256": hashlib.sha256(
            (HERE.parents[1] / "cr008/sim.hpp").read_bytes()).hexdigest(),
        "candidate_sha256": hashlib.sha256(
            (HERE / "sim_candidate.hpp").read_bytes()).hexdigest(),
        "profile": {"turns": 250, "knight_hp": 25, "birth_passes": 1},
        "metrics": {
            "baseline": summarize(games, baseline_rows),
            "candidate": summarize(games, candidate_rows),
        },
    }
    Path(args.out).write_text(json.dumps(summary, indent=2) + "\n")
    for label in ("screen7", "screen8", "screen32", "cr006_raw", "all42"):
        b = summary["metrics"]["baseline"][label]
        c = summary["metrics"]["candidate"][label]
        print(f"{label:9s} baseline={b} candidate={c}")


if __name__ == "__main__":
    main()
