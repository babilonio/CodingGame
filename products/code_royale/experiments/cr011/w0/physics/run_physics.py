#!/usr/bin/env python3
"""Run the 50-game live Gold fidelity audit across all four physics profiles.

Usage:
    python3 run_physics.py --runs-dir /path/to/private/runs/code_royale

The input directory is supplied only on the command line. Output contains
aggregate metrics and source hashes only: no private paths, nicknames, seeds,
raw replay frames or command streams are written to the tracked JSON.
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[2]
ROOT = HERE.parents[5]
BUILD = ROOT / "build/cr011/w0/physics"
SOURCE = HERE / "audit_50_games.cpp"
CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
PROFILES = ("gold", "converged", "drift_a", "drift_b")
CATEGORIES = (
    "command_mismatch",
    "queen_hp_drift",
    "duration_mismatch",
    "warning_mismatch",
    "none",
)


def read_log(data):
    data = data.get("response", data)
    return data.get("log", data)


def load_screen(root, screen, stamp):
    plan = json.loads((root / f"cr00{screen}-v1.plan.json").read_text())
    report = json.loads((root / f"paired-20261226T{stamp}Z.json").read_text())
    for pair_index, (planned, recorded) in enumerate(
            zip(plan["pairs"], report["pairs"], strict=True)):
        assert planned["options"] == recorded["options"]
        assert planned["seat"] == recorded["seat"]
        for version, tag in ((5, "baseline"), (screen, "candidate")):
            raw = (root / Path(planned[tag]).name).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == recorded[tag]["report_sha256"]
            data = json.loads(raw)
            log = read_log(data)
            assert log["scores"] == recorded[tag]["scores"]
            seed = int(log["game_options"].split("=")[1])
            frames = log["frames"][1:]
            assert all(frame["agent"] == i % 2 for i, frame in enumerate(frames))
            assert len(frames) == 2 * recorded[tag]["turns"]
            commands = [frame["stdout"].strip() for frame in frames]
            assert all(len(command.splitlines()) == 2 for command in commands)
            seat = planned["seat"]
            yield {
                "dataset": f"cr00{screen}",
                "pair": pair_index,
                "version": version,
                "seed": seed,
                "seat": seat,
                "own": int(log["scores"][seat]),
                "enemy": int(log["scores"][1 - seat]),
                "turns": len(frames) // 2,
                "commands": commands,
            }


def load_raw(root):
    raw_dir = root / "cr006_raw"
    manifest = json.loads((raw_dir / "manifest.json").read_text())
    for entry in manifest["replays"]:
        data = json.loads((raw_dir / Path(entry["file"]).name).read_text())
        log = read_log(data)
        seed = int(log["game_options"].split("=")[1])
        frames = log["frames"][1:]
        assert all(frame["agent"] == i % 2 for i, frame in enumerate(frames))
        commands = [frame["stdout"].strip() for frame in frames]
        assert all(len(command.splitlines()) == 2 for command in commands)
        seat = entry["seat"]
        scores = log["scores"]
        yield {
            "dataset": "cr006_raw",
            "version": 5,
            "seed": seed,
            "seat": seat,
            "own": int(scores[seat]),
            "enemy": int(scores[1 - seat]),
            "turns": len(frames) // 2,
            "commands": commands,
        }


def load_cr010_completed(root):
    plan = json.loads((root / "CR-010/plan.json").read_text())
    completed = [
        pair for pair in plan["pairs"]
        if "baseline" in pair and "candidate" in pair
    ]
    assert len(completed) == 4, len(completed)
    for pair_index, pair in enumerate(completed):
        for version, tag in ((5, "baseline"), (10, "candidate")):
            data = json.loads(
                (root / Path(pair[tag]).name).read_text())
            log = read_log(data)
            seed = int(log["game_options"].split("=")[1])
            frames = log["frames"][1:]
            assert all(frame["agent"] == i % 2 for i, frame in enumerate(frames))
            commands = [frame["stdout"].strip() for frame in frames]
            assert all(len(command.splitlines()) == 2 for command in commands)
            seat = pair["seat"]
            scores = log["scores"]
            yield {
                "dataset": "cr010_pairs_0_3",
                "pair": pair_index,
                "role": tag,
                "version": version,
                "seed": seed,
                "seat": seat,
                "own": int(scores[seat]),
                "enemy": int(scores[1 - seat]),
                "turns": len(frames) // 2,
                "commands": commands,
            }


def load_games(root):
    games = list(load_screen(root, 7, "171030.686736"))
    games += list(load_screen(root, 8, "181651.855268"))
    games += list(load_raw(root))
    games += list(load_cr010_completed(root))
    if len(games) != 50:
        raise RuntimeError(f"expected 50 games, found {len(games)}")
    return games


def build_binary():
    BUILD.mkdir(parents=True, exist_ok=True)
    binary = BUILD / "audit_50_games"
    subprocess.run([*CXX, str(SOURCE), "-o", str(binary)], check=True)
    return binary


def run_profile(binary, profile, games):
    stream = ""
    for game in games:
        stream += (
            f"{game['seed']} {game['seat']} {game['version']} "
            f"{game['turns']}\n"
        )
        stream += "\n".join(game["commands"]) + "\n"
    completed = subprocess.run(
        [str(binary), profile],
        input=stream,
        text=True,
        capture_output=True,
        check=True,
    )
    rows = []
    for line in completed.stdout.splitlines():
        if not line.startswith("RESULT "):
            continue
        fields = {}
        for token in line.split()[1:]:
            key, value = token.split("=", 1)
            if key == "first_divergence_category":
                if value not in CATEGORIES:
                    raise RuntimeError(f"{profile}: unknown divergence category {value!r}")
                fields[key] = value
            else:
                fields[key] = int(value)
        rows.append(fields)
    if len(rows) != len(games):
        raise RuntimeError(f"{profile}: got {len(rows)} rows for {len(games)} games")
    for row, game in zip(rows, games, strict=True):
        assert row["seed"] == game["seed"]
        assert row["seat"] == game["seat"]
        assert row["version"] == game["version"]
    return rows


def sign(value):
    return (value > 0) - (value < 0)


def metrics(games, rows):
    pairs = list(zip(games, rows, strict=True))
    total_error = sum(
        abs(row["own"] - game["own"]) + abs(row["enemy"] - game["enemy"])
        for game, row in pairs
    )
    exact_hp = sum(
        (row["own"], row["enemy"]) == (game["own"], game["enemy"])
        for game, row in pairs
    )
    exact_duration = sum(
        row["turns"] == game["turns"]
        and (row["turns"] == 250 or min(row["own"], row["enemy"]) == 0)
        for game, row in pairs
    )
    outcome = sum(
        sign(row["own"] - row["enemy"]) == sign(game["own"] - game["enemy"])
        for game, row in pairs
    )
    prefix = statistics.median(
        row["div"] - 1 if row["div"] else row["turns"]
        for _, row in pairs
    ) if pairs else 0
    categories = {category: 0 for category in CATEGORIES}
    for _, row in pairs:
        category = row["first_divergence_category"]
        if category not in categories:
            raise RuntimeError(f"unknown first divergence category: {category!r}")
        categories[category] += 1
    return {
        "games": len(pairs),
        "summed_abs_hp_error": total_error,
        "exact_hp_pairs": exact_hp,
        "exact_duration": exact_duration,
        "outcome_sign": outcome,
        "median_matching_prefix": prefix,
        "first_divergence_category": categories,
        "total_decision_mismatches": sum(row["miss"] for _, row in pairs),
        "warnings": sum(row["warnings"] for _, row in pairs),
        "faults": sum(row["faults"] for _, row in pairs),
    }


def summarize(games, rows):
    groups = {
        "cr007": lambda game: game["dataset"] == "cr007",
        "cr008": lambda game: game["dataset"] == "cr008",
        "cr007_008": lambda game: game["dataset"] in ("cr007", "cr008"),
        "cr006_raw": lambda game: game["dataset"] == "cr006_raw",
        "cr010_pairs_0_3": lambda game: game["dataset"] == "cr010_pairs_0_3",
        "all_50": lambda game: True,
    }
    result = {}
    for name, keep in groups.items():
        indices = [i for i, game in enumerate(games) if keep(game)]
        result[name] = metrics(
            [games[i] for i in indices],
            [rows[i] for i in indices],
        )
    return result


def source_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--runs-dir",
        required=True,
        help="directory containing Gold plans, replays, cr006_raw and CR-010 plan",
    )
    parser.add_argument(
        "--out",
        default=str(HERE / "audit_50_games.json"),
        help="sanitized aggregate JSON output path",
    )
    parser.add_argument(
        "--binary",
        default=None,
        help="optional prebuilt audit binary (e.g. a sanitizer build)",
    )
    args = parser.parse_args()
    root = Path(args.runs_dir)
    if not root.is_dir():
        parser.error(f"runs directory not found: {root}")
    games = load_games(root)
    binary = Path(args.binary) if args.binary else build_binary()
    rows_by_profile = {
        profile: run_profile(binary, profile, games) for profile in PROFILES
    }
    summary = {
        "schema": "cr011-w0-physics-audit-v1",
        "offline": True,
        "profile_definitions": {
            "gold": {
                "turns": 250,
                "knight_hp": 25,
                "birth_passes": 1,
                "spawn_jitter_px": 0,
                "kind": "audited nominal Gold mechanics (exact cr008/sim.hpp parity)",
            },
            "converged": {
                "turns": 250,
                "knight_hp": 25,
                "birth_passes": 999,
                "spawn_jitter_px": 0,
                "kind": "alternative post-birth collision convergence (exact cr008/sim.hpp parity)",
            },
            "drift_a": {
                "turns": 250,
                "knight_hp": 25,
                "birth_passes": 1,
                "spawn_jitter_px": 1,
                "kind": "UNCERTAINTY STRESS TEST, not discovered live referee mechanics (rotation-equivariant Jacobi separation)",
            },
            "drift_b": {
                "turns": 250,
                "knight_hp": 25,
                "birth_passes": 0,
                "spawn_jitter_px": 2,
                "kind": "COMPLEMENTARY ADVERSE UNCERTAINTY STRESS TEST, not discovered live referee mechanics (rotation-equivariant Jacobi separation)",
            },
        },
        "corpora": {
            "cr007": 16,
            "cr008": 16,
            "cr007_008": 32,
            "cr006_raw": 10,
            "cr010_pairs_0_3": 8,
            "all_50": 50,
        },
        "fidelity": {
            profile: summarize(games, rows_by_profile[profile])
            for profile in PROFILES
        },
        "caveats": [
            "drift_a and drift_b are deterministic uncertainty stress tests, not discovered live-referee mechanics.",
            "All metrics are offline, aggregate and derived only from recorded public command streams.",
            "The nominal Gold audit is the fidelity baseline; shallower/converged/drift profiles do not replace it.",
        ],
        "hashes": {
            "cr008_sim_sha256": source_hash(EXPERIMENTS / "cr008/sim.hpp"),
            "sim_adapter_sha256": source_hash(HERE / "sim_adapter.hpp"),
            "mechanics_test_sha256": source_hash(HERE / "mechanics_test.cpp"),
            "audit_50_games_sha256": source_hash(SOURCE),
            "run_physics_sha256": source_hash(HERE / "run_physics.py"),
        },
    }
    Path(args.out).write_text(json.dumps(summary, indent=2) + "\n")
    for profile in PROFILES:
        print(f"profile={profile}")
        for group in ("cr007", "cr008", "cr007_008", "cr006_raw",
                      "cr010_pairs_0_3", "all_50"):
            m = summary["fidelity"][profile][group]
            print(
                f"  {group:16s} games={m['games']:2d} "
                f"hp_err={m['summed_abs_hp_error']:4d} "
                f"exact_hp={m['exact_hp_pairs']:2d} "
                f"exact_dur={m['exact_duration']:2d} "
                f"signs={m['outcome_sign']:2d} "
                f"prefix={m['median_matching_prefix']} "
                f"miss={m['total_decision_mismatches']:4d} "
                f"warn={m['warnings']:3d} faults={m['faults']}"
            )


if __name__ == "__main__":
    main()
