"""Calibrate the 4-player sparring panel against the frozen baseline policy."""
from concurrent.futures import ProcessPoolExecutor
import json

from factory.runner import digest
from ..adapter import RUNS, REFERENCE, SOURCE
from . import panel, splits

FAMILIES = panel.FAMILIES
CAL = RUNS / "calibration"


def _game(args):
    seed, family, rotation = args
    baseline_seats = {(rotation + 0) % 4, (rotation + 1) % 4}
    policies = [
        panel.POLICIES["baseline" if seat in baseline_seats else family]
        for seat in range(4)
    ]
    game = panel.play_python(seed, policies)
    return {
        "seed": seed,
        "family": family,
        "rotation": rotation,
        "baseline_seats": sorted(baseline_seats),
        "survival": game.scores(),
        "spooks": [explorer.spooks for explorer in game.explorers],
        "turns": game.turn,
        "faults": 0,
        "warnings": 0,
    }


def run():
    data = splits.prepare()
    seeds = splits.spend("calibration")
    if splits.read(splits.SPLITS)["calibration"] != seeds:
        raise ValueError("Calibration seed drift")
    distinct = panel.distinctness()
    if distinct["verdict"] != "PASS":
        raise SystemExit("Policy distinctness failed")
    tasks = [(seed, family, rotation)
             for seed in seeds for family in FAMILIES for rotation in range(4)]
    with ProcessPoolExecutor(5) as pool:
        results = list(pool.map(_game, tasks, chunksize=4))
    outcomes = {family: {"wins": 0, "draws": 0, "losses": 0} for family in FAMILIES}
    by_seat = {family: {str(seat): {"wins": 0, "draws": 0, "losses": 0} for seat in range(4)}
               for family in FAMILIES}
    for row in results:
        family = row["family"]
        baseline_seats = row["baseline_seats"]
        family_seats = [seat for seat in range(4) if seat not in baseline_seats]
        for f_seat in family_seats:
            for b_seat in baseline_seats:
                if row["survival"][f_seat] > row["survival"][b_seat]:
                    outcomes[family]["wins"] += 1
                    by_seat[family][str(f_seat)]["wins"] += 1
                elif row["survival"][f_seat] == row["survival"][b_seat]:
                    outcomes[family]["draws"] += 1
                    by_seat[family][str(f_seat)]["draws"] += 1
                else:
                    outcomes[family]["losses"] += 1
                    by_seat[family][str(f_seat)]["losses"] += 1
    families = {}
    ok = True
    for family in FAMILIES:
        record = outcomes[family]
        total = record["wins"] + record["draws"] + record["losses"]
        rate = (record["wins"] + 0.5 * record["draws"]) / total if total else 0.0
        families[family] = {**record, "pairs": total, "rate": rate,
                            "by_family_seat": by_seat[family]}
        ok &= total > 0 and 0.20 <= rate <= 0.95
    report = {
        "split": "calibration",
        "layouts": len(seeds),
        "games": len(results),
        "families": families,
        "distinctness": distinct,
        "verdict": "PASS" if ok else "HOLD",
        "warnings": sum(row["warnings"] for row in results),
        "faults": sum(row["faults"] for row in results),
        "reference_sha256": digest(REFERENCE.read_bytes()),
        "source_sha256": digest(SOURCE.read_bytes()),
        "splits_sha256": digest(splits.SPLITS.read_bytes()),
    }
    CAL.mkdir(parents=True, exist_ok=True)
    (CAL / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    (CAL / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if report["verdict"] != "PASS":
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    run()
