"""Reconstruct both Gold archives and compare commitment and capture patterns."""

import json
import subprocess
from collections import Counter, defaultdict
from math import dist
from pathlib import Path

from factory import audit, paired, replay

from ... import adapter
from ...arena import replay_parity
from ..god002 import gold as prior
from ..god002.gold import (
    BUILD,
    RULES,
    RUN,
    GoldGame,
    read,
    require,
    save,
    sha,
    summary,
    target,
    visible,
)

EXP = Path(__file__).resolve().parent
WORK = RUN / "god003"
BASE = EXP.parent / "god002/candidate.cpp"
INCUMBENT = BUILD / "god002_candidate"
PLAN = RUN / "GOD-003.plan.json"
JOB = "job-1798741913128478280-f9044213"
BOSS = 1444671
RECURRING = {4710787, 1550185, 4434316, 3015113, 5540420}


def archive():
    with audit._ro_connect(RUN / "telemetry.sqlite3") as db:
        rows = db.execute("""SELECT game_id,league,rules,seat,result FROM battles
            WHERE product='game_of_drones' AND submission_id=42164948 ORDER BY game_id""").fetchall()
    require(len(rows) == len({r[0] for r in rows}) == 110, "coverage")
    for gid, league, rules, seat, result in rows:
        log = read(RUN / f"submission-42164948/{gid}.json")
        options = replay_parity.parse_game_options(log["game_options"])
        require(
            league == "Gold"
            and rules == RULES
            and log["game_id"] == gid
            and replay_parity.format_game_options(**options) == log["game_options"],
            "archive identity",
        )
        yield log, options, seat, result


def reconstruct(log, opt, seat, result, profiles):
    pair = target(log, seat)
    check = adapter.summarize(log, pair)
    require((result, check["result"]) in [("win", "won"), ("loss", "lost")], "outcome")
    p, turns, eliminated = replay_parity._rounds(log, seat)
    ids = {a["index"]: a["agent_id"] for a in log["agents"]}
    game = GoldGame.create(opt["gameSeed"], p, opt["nbDrones"], opt["nbZones"])
    require(
        seat not in eliminated
        and len(turns) == 200
        and log["frames"][0]["summary"] == summary(game, {}),
        "opening",
    )
    stats = Counter(
        games=1,
        turns=len(turns),
        drone_turns=game.D * 200,
        opponent_eliminations=len(eliminated),
    )
    last, requests, own = {}, [], []
    for t, frames in enumerate(turns):
        requests.append(game.request(seat))
        own.append(frames[seat]["stdout"])
        orders = []
        for i in range(p):
            if eliminated.get(i, 201) <= t:
                orders.append(list(map(visible, game.positions[i])))
            else:
                orders.append(
                    [
                        tuple(map(int, line.split()[:2]))
                        for line in frames[i]["stdout"].splitlines()
                    ]
                )
        before = game.owners[:]
        possible = [
            sum(dist(visible(x), z) <= 199 for x in game.positions[seat])
            for z in game.zones
        ]
        game.step(orders)
        require(
            [f["summary"] for f in frames.values() if "summary" in f]
            == [summary(game, eliminated)],
            f"drift {log['game_id']} turn {t}",
        )
        for i in range(p):
            if eliminated.get(i, 201) <= t:
                continue
            label = (
                "own"
                if i == seat
                else "boss"
                if ids[i] == BOSS
                else "recurring"
                if ids[i] in RECURRING
                else "others"
            )
            a = profiles[label]
            aims = [
                min(range(game.Z), key=lambda j: dist(x, game.zones[j]))
                for x in orders[i]
            ]
            a["orders"] += game.D
            a["switch"] += sum(x != y for x, y in zip(last.get(i, []), aims))
            last[i] = aims
            a["stack_orders"] += sum(n for n in Counter(aims).values() if n >= 2)
            for j, counts in enumerate(game.counts):
                n = counts[i]
                rival = max(counts[:i] + counts[i + 1 :])
                if before[j] != i and game.owners[j] == i:
                    a["takes"] += 1
                    a["squad_takes"] += n >= 2
                    a["opposed_takes"] += rival > 0
                a["held_ties"] += n > 0 and n == rival and game.owners[j] == i
                if i != seat:
                    continue
                if game.owners[j] != seat:
                    stats["tied_attack_turns"] += n > 0 and n == rival
                    stats["outnumbered"] += n if n < rival else 0
                    stats["boss_tied"] += (
                        n > 0 and n == rival and ids.get(game.owners[j]) == BOSS
                    )
                if before[j] == seat != game.owners[j]:
                    stats["lost"] += 1
                    stats["empty"] += n == 0
                    stats["reachable_defense"] += possible[j] >= rival
                    stats["lost_to_boss"] += ids[game.owners[j]] == BOSS
        if t + 1 in (40, 80, 160, 200):
            margin = game.scores[seat] - max(
                game.scores[:seat] + game.scores[seat + 1 :]
            )
            stats[f"behind_{t + 1}"] += margin < 0
            stats[f"margin_{t + 1}"] += margin
    actual = subprocess.run(
        [INCUMBENT],
        input="".join(requests),
        capture_output=True,
        check=True,
        text=True,
        timeout=5,
    )
    require(
        not actual.stderr and actual.stdout == "\n".join(own) + "\n",
        "incumbent divergence",
    )
    require(game.scores == log["scores"], "terminal scores")
    stats["close_loss"] += -20 <= margin < 0
    stats["boss_first"] += any(
        ids[i] == BOSS and s == max(game.scores) for i, s in enumerate(game.scores)
    )
    return stats


def forensics():
    groups, profiles = defaultdict(Counter), defaultdict(Counter)
    for log, opt, seat, result in archive():
        row = reconstruct(log, opt, seat, result, profiles)
        key = f"p{len(log['agents'])}_{result}"
        groups[key].update(row)
        if BOSS in replay.pair_opponents(target(log, seat)):
            groups["boss_" + key].update(row)
    require(
        [
            groups[prefix + f"p{p}_{outcome}"]["games"]
            for prefix in ("", "boss_")
            for p in (2, 3, 4)
            for outcome in ("win", "loss")
        ]
        == [27, 12, 16, 19, 17, 19, 5, 2, 9, 15, 10, 18],
        "strata",
    )
    return {
        "verdict": "PASS",
        "rules": RULES,
        "baseline": sha(BASE),
        "binary": sha(INCUMBENT),
        "groups": dict(groups),
        "profiles": dict(profiles),
        "prior": prior.forensics(),
    }


def live_plan():
    groups = defaultdict(list)
    for log, opt, seat, result in archive():
        p, _, eliminated = replay_parity._rounds(log, seat)
        if eliminated:
            continue
        pair = target(log, seat)
        adapter.summarize(log, pair)
        groups[p, seat, result].append((opt["nbDrones"], pair))
    pairs, rivals, drones = [], Counter(), Counter()
    # Six, twelve and twelve pairs. Only one 3P loss at seat 0.
    for p, losses in [(2, [1, 2]), (3, [1, 3, 2]), (4, [2, 1, 2, 1])]:
        for seat, n in enumerate(losses):
            for i in range(4 if p == 3 else 3):
                choices = groups[p, seat, "loss" if i < n else "win"]

                def priority(item, p=p):
                    d, pair = item
                    ids = replay.pair_opponents(pair)
                    return (
                        BOSS not in ids,
                        -sum(a in RECURRING for a in ids),
                        drones[p, d],
                        sum(rivals[a] for a in ids),
                        pair["game_id"],
                    )

                item = min(choices, key=priority)
                choices.remove(item)
                d, pair = item
                drones[p, d] += 1
                rivals.update(replay.pair_opponents(pair))
                pairs.append(pair)
    plan = {
        "rules": RULES,
        "baseline_sha256": sha(BASE),
        "candidate_sha256": sha(EXP / "candidate.cpp"),
        "min_pairs": 30,
        "min_gain": 0.1,
        "pairs": pairs,
    }
    paired._check_plan(plan)
    return plan


if __name__ == "__main__":
    report = forensics()
    save(WORK / "gold.json", report)
    print(json.dumps(report, indent=2))
