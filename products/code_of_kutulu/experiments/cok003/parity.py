"""Three-way comparison of archive, public Java referee and candidate's C++ physics."""

import json
import subprocess
from collections import Counter

from factory import arena

from ...adapter import analyze_battle
from .fixtures import BUILD, WORK, compile_cpp, config, logs, rows, setup
from .oracle import oracle, rounds
from .panel import BASE, geometry, request


def check(ok, where):
    if not ok:
        raise ValueError(f"parity mismatch: {where}")


def state(stream):
    return sorted(iter(lambda: next(stream), "."))


def run():
    incumbent = arena.build_strict(BASE, BUILD / "baseline")
    games = list(logs())
    payload = "".join(
        setup(seed, league == "Wood 1")
        + "".join(f.get("stdout", "DQ") + "\n" for f in log["frames"][1:])
        for seed, league, _, log in games
    )
    cpp = iter(
        subprocess.check_output(
            [compile_cpp("referee")], input=payload, text=True
        ).splitlines()
    )
    java = iter(oracle())
    result = {}
    for seed, league, me, log in games:
        m, params, _ = config(seed, league == "Wood 1")
        grid = rows(m)
        stats = result.setdefault(league, Counter())
        stats["games"] += 1
        stats[f"{len(grid[0])}x{len(grid)}"] += 1
        stats["nondefault"] += params != (3, 1, 3, 40)
        for label, value, default in zip(
            ("lonely", "group", "delay", "life"), params, (3, 1, 3, 40)
        ):
            stats[label + "_nondefault"] += value != default
            stats[f"{label}_{value}"] += 1
        outcome = analyze_battle(log, me)["result"]
        stats[outcome] += 1
        initial = state(cpp)
        living = {0, 1, 2, 3}
        check(next(java) == " ".join(map(str, params)), "parameters")
        check([next(java) for _ in grid] == grid, "map")
        check(initial == state(java) and len(initial) == 4, "initial units")
        scores = list(map(int, log["scores"]))
        winner = log["ranking"][0]
        check(
            log["ranking"] == sorted(living, key=lambda i: (-scores[i], i)), "ranking"
        )
        inputs = [geometry(seed, league == "Wood 1")]
        outputs = []
        entities = initial
        totals = [Counter() for _ in range(4)]
        tips = []
        for t, turn in enumerate(rounds(log)):
            where = log["game_id"], t
            check([f["agent"] for f in turn] == sorted(living), where)
            if me in living:
                inputs.append(request(entities, me))
                outputs.append(next(f["stdout"] for f in turn if f["agent"] == me))
            stats["turns"] += 1
            effects = []
            for i in range(4):
                line = next(cpp)
                check(line.startswith("@" + str(i)), where)
                effects.append(list(map(int, line.split()[1:])))
            entities = state(cpp)
            expected = state(java)
            events = sorted(x[1:] for x in expected if x.startswith("!"))
            actual = sorted(x for f in turn for x in f.get("summary", "").splitlines())
            check(actual == events, (where, actual, events))
            java_entities = [x for x in expected if not x.startswith("!")]
            check(
                entities == java_entities, (where, set(entities) ^ set(java_entities))
            )
            stats["entities"] += len(entities)
            still = {int(x.split()[1]) for x in entities if x.startswith("EXPLORER")}
            for i in sorted(living - still):
                reason = "timeout!" if scores[i] == -1 else " frightened to death"
                tips.append((turn[-1]["frame"], f"${i} {reason}"))
            living = still
            messages = []
            for f in turn:
                i = f["agent"]
                h, u, s, w, p, y, fatal, delta, z, bad, invalid = effects[i]
                a = totals[i]
                a.update(
                    plan_heal=h, shelter=u, slash=s, wander=w, passive=p, stunned=z
                )
                a["slash_fatal"] += fatal == 2
                a["wander_fatal"] += fatal == 1
                a["light_added_hits"] += max(delta, 0)
                a["light_saved_hits"] += max(-delta, 0)
                command = f.get("stdout", "DQ").split()[0].upper()
                if not bad and not z:
                    a[command] += 1
                if s and t == scores[i]:
                    a["slash_last"] += 1
                if w and t == scores[i]:
                    a["wander_last"] += 1
                if z and (s or w):
                    a["stun_hits"] += s + w
                if z:
                    messages.append(f"${i} is taken aback and won't act this turn")
                elif bad:
                    messages.append(f"Invalid effect from ${i}")
                elif invalid:
                    messages.append(f"Invalid move from ${i}")
                for j in range(4):
                    if y & (1 << j):
                        messages.append(f"${j} fooled by ${i}")
            check(sorted(messages) == actual, (where, messages, actual))
        rerun = subprocess.run(
            [incumbent],
            input="".join(inputs),
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        check(
            not rerun.stderr and rerun.stdout.splitlines() == outputs,
            (log["game_id"], "incumbent actions"),
        )
        stats["incumbent_actions"] += len(outputs)
        for stream in (cpp, java):
            check(
                next(stream) == "=" + " ".join(map(str, scores)),
                (log["game_id"], "scores"),
            )
        check(
            sorted(tips) == sorted((x["frame"], x["text"]) for x in log["tooltips"]),
            ("tips", log["game_id"]),
        )
        if outcome == "lost":
            us, them = totals[me], totals[winner]
            stats["loss_shelter_maps"] += any("U" in row for row in grid)
            stats["loss_shelter_deficit"] += us["shelter"] < them["shelter"]
            stats["loss_stunned"] += bool(us["stunned"])
            stats["loss_winner_plan"] += bool(them["PLAN"])
            stats["loss_winner_light"] += bool(them["LIGHT"])
            for k in (
                "plan_heal",
                "shelter",
                "slash",
                "wander",
                "passive",
                "stunned",
                "stun_hits",
                "slash_fatal",
                "wander_fatal",
                "light_added_hits",
                "light_saved_hits",
                "slash_last",
                "wander_last",
                "PLAN",
                "LIGHT",
                "YELL",
            ):
                stats["loss_own_" + k] += us[k]
                stats["loss_winner_" + k] += them[k]
    check(not list(cpp) and not list(java), "trailing state")
    check(
        {k: v["games"] for k, v in result.items()} == {"Bronze": 80, "Wood 1": 56},
        "coverage",
    )
    return {"verdict": "PASS", "leagues": result}


if __name__ == "__main__":
    report = json.dumps(run(), indent=2, sort_keys=True) + "\n"
    (WORK / "parity.json").write_text(report)
    print(report)
