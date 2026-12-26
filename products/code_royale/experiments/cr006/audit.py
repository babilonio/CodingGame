"""Check the published layout totals and gates without replaying the holdout."""
import csv
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent


def audit():
    cfg = json.loads((HERE/"manifest.json").read_text())
    results = json.loads((HERE/"holdout.json").read_text())
    with (HERE/"layout_points.csv").open() as stream:
        all_rows = list(csv.DictReader(stream))
    assert len(all_rows) == 256
    assert set(results) == {"live-Gold", "pinned"}
    for model, result in results.items():
        rows = [r for r in all_rows if r["model"] == model]
        assert [int(r["seed"]) for r in rows] == cfg["holdout"]
        assert sorted(int(r["hp"]) for r in rows) == sorted(list(range(25, 101, 5))*8)
        for policy in [*cfg["controls"], "candidate"]:
            w, d, loss = result[policy]["wdl"]
            assert w+d+loss == 2048 and 2*w+d == sum(int(r[policy]) for r in rows)
            assert result[policy]["score"] == round((w+.5*d)/2048, 6)
        for policy in cfg["controls"]:
            delta = [int(r["candidate"])-int(r[policy]) for r in rows]
            rng = random.Random(600995)
            draws = sorted(sum(delta[int(128*rng.random())] for _ in range(128))
                           for _ in range(10000))
            comparison = result["comparison"][policy]
            assert comparison["gain"] == sum(delta)/4096
            assert comparison["ci"] == [draws[249]/4096, draws[9749]/4096]
            groups = [*cfg["opponents"], "low", "middle", "high"]
            def score(name, group):
                w, d, loss = result[name]["groups"][group]["wdl"]
                return (w+.5*d)/(w+d+loss)
            gap = min(score("candidate", g)-score(policy, g) for g in groups)
            assert abs(gap-comparison["gap"]) < 1e-6
            early = (result["candidate"]["early"]-result[policy]["early"])/2048
            assert early == comparison["early"]
            assert not any(result["candidate"][k] for k in ("faults", "opponent_faults", "warnings"))
            assert (draws[249] > 0 and gap >= -.05 and early <= .02) == comparison["passes"]
            print(model, policy, "pass" if comparison["passes"] else "hold")


if __name__ == "__main__":
    audit()
