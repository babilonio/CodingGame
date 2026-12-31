"""Gold layout reconstruction and offline, turn-by-turn differential replay."""

import json
import subprocess
from collections import Counter
from math import dist
from pathlib import Path

from factory import audit, paired, replay

from ... import adapter
from ...arena import referee, replay_parity
from ..god001.panel import BUILD, ROOT, read, require, save, sha

EXP = Path(__file__).resolve().parent
RUN = ROOT / "runs/game_of_drones"
ARCHIVE = RUN / "submission-42161909"
WORK = RUN / "god002"
PLAN = RUN / "GOD-002.plan.json"
BASE = EXP.parent / "god001/candidate.cpp"
INCUMBENT = BUILD / "god002_incumbent"
RULES = "Gold:6f1a5b2fb22b80a8c4cd5e9612a0513a7bbdf5232810acdf8aaf2e680f0c1e10"
JOB = "job-1798737190376484014-b046da17"


def layout(seed, z, d):
    """Java Random, inferred from archived traces. A stalled map keeps zone 0."""
    state = (seed ^ 0x5DEECE66D) % (1 << 48)

    def draw(bound):
        nonlocal state
        while True:
            state = (state * 0x5DEECE66D + 11) % (1 << 48)
            n = state >> 17
            if n - n % bound + bound <= 1 << 31:
                return n % bound

    draw(1)
    zones, misses = [], 0
    for _ in range(100000):
        if misses == 501:
            zones, misses = zones[:1], 0
        xy = draw(3450) + 100, draw(1350) + 350
        if all(dist(xy, other) >= 700 for other in zones):
            zones.append(xy)
            misses = 0
        else:
            misses += 1
        if len(zones) == z:
            break
    require(len(zones) == z, "layout exhausted")
    starts = []
    while len(starts) < d:
        xy = draw(4000), draw(1800)
        if all(dist(xy, zone) > 100 for zone in zones):
            starts.append(xy)
    return zones, starts


def visible(point):
    return tuple(map(referee.display, point))


class GoldGame(referee.Game):
    @classmethod
    def create(cls, seed, p, d, z):
        zones, starts = layout(seed, z, d)
        game = cls.from_observation(p, d, zones, [-1] * z, [starts] * p)
        game.seed = seed
        return game

    def step(self, orders):
        # Keep the frozen referee's order validation, speed cap and double
        # integration. An order to the displayed point leaves subpixels alone.
        old = [row[:] for row in self.positions]
        owners, scores = self.owners[:], self.scores[:]
        super().step(orders)
        self.base_owners = self.owners
        self.owners, self.scores = owners, scores
        self.counts = [[0] * self.P for _ in self.zones]
        for p, row in enumerate(self.positions):
            for i, point in enumerate(row):
                if visible(old[p][i]) == tuple(orders[p][i]):
                    row[i] = old[p][i]
                x, y = visible(row[i])
                for j, (cx, cy) in enumerate(self.zones):
                    if (x - cx) ** 2 + (y - cy) ** 2 <= 10000:
                        self.counts[j][p] += 1
        for j, counts in enumerate(self.counts):
            top = max(counts)
            if counts.count(top) == 1:
                owners[j] = counts.index(top)
            if owners[j] >= 0:
                scores[owners[j]] += 1


def archive():
    with audit._ro_connect(RUN / "telemetry.sqlite3") as db:
        rows = db.execute("""SELECT game_id,league,rules,seat,result FROM battles
            WHERE product='game_of_drones' AND submission_id=42161909 ORDER BY game_id""").fetchall()
    require(len(rows) == 390, "incomplete archive")
    for gid, league, rules, seat, result in rows:
        log = read(ARCHIVE / f"{gid}.json")
        options = replay_parity.parse_game_options(log["game_options"])
        require(
            log["game_id"] == gid
            and replay_parity.format_game_options(**options) == log["game_options"],
            "archive identity",
        )
        if league == "Gold":
            require(rules == RULES, "Gold fingerprint")
        yield league, log, options, seat, result


def target(log, seat):
    ids = [
        a["agent_id"] for a in sorted(log["agents"], key=lambda a: a["index"]) if a["index"] != seat
    ]
    pair = {
        "game_id": log["game_id"],
        "seat": seat,
        "options": log["game_options"],
        "scores": log["scores"],
        "mode": "replay",
    }
    pair.update({"opponent": ids[0]} if len(ids) == 1 else {"opponents": ids})
    replay.verify_identity(log, pair)
    adapter.verify_identity(log, pair)
    return pair


def summary(game, eliminated):
    rows = [
        f"${i} no longer plays in this game. (current Score = {v})"
        if eliminated.get(i, 201) < game.round
        else f"${i} score: {v}"
        for i, v in enumerate(game.scores)
    ]
    rows += [
        f"Zone {i} " + ("is neutral" if v < 0 else f"belongs to ${v}")
        for i, v in enumerate(game.owners)
    ]
    return "\n".join(rows)


def reconstruct(log, opt, seat, result):
    pair = target(log, seat)
    check = adapter.summarize(log, pair)
    require((result, check["result"]) in [("win", "won"), ("loss", "lost")], "outcome")
    p, turns, eliminated = replay_parity._rounds(log, seat)
    game = GoldGame.create(opt["gameSeed"], p, opt["nbDrones"], opt["nbZones"])
    require(len(turns) == 200 and log["frames"][0]["summary"] == summary(game, {}), "opening")
    leader = max((i for i in range(p) if i != seat), key=log["scores"].__getitem__)
    stats, margins, requests, own = Counter(), [], [], []
    last = []
    for t, frames in enumerate(turns):
        requests.append(game.request(seat))
        own.append(frames[seat]["stdout"])
        orders = []
        for i in range(p):
            if eliminated.get(i, 201) <= t:
                orders.append(list(map(visible, game.positions[i])))
            else:
                # The referee accepts optional messages after the coordinates.
                lines = frames[i]["stdout"].splitlines()
                orders.append([tuple(map(int, line.split()[:2])) for line in lines])
        aims = [min(range(game.Z), key=lambda j: dist(x, game.zones[j])) for x in orders[seat]]
        stats["retargets"] += sum(a != b for a, b in zip(last, aims))
        last = aims
        before = game.owners[:]
        game.step(orders)
        require(
            [f["summary"] for f in frames.values() if "summary" in f]
            == [summary(game, eliminated)],
            f"score or owner drift {log['game_id']} turn {t}",
        )
        margins.append(game.scores[seat] - max(s for i, s in enumerate(game.scores) if i != seat))
        for j, counts in enumerate(game.counts):
            our = counts[seat]
            high = max(c for i, c in enumerate(counts) if i != seat)
            stats["rounded_owner_changes"] += game.base_owners[j] != game.owners[j]
            if game.owners[j] != seat:
                stats["tied_attacks"] += our > 0 and our == high
                stats["outnumbered_drone_turns"] += our if our < high else 0
                stats["multiway_fights"] += our > 0 and sum(c > 0 for c in counts) >= 3
            else:
                stats["surplus_drone_turns"] += max(0, our - max(1, high))
            if before[j] == seat != game.owners[j]:
                stats["lost_zones"] += 1
                stats["vacated_losses"] += our == 0
                stats["one_short"] += our + 1 == high
                stats["to_top_rival"] += game.owners[j] == leader
                stats["late_flips"] += t >= 160
    actual = subprocess.run(
        [INCUMBENT], input="".join(requests), capture_output=True, check=True, text=True, timeout=5
    )
    require(not actual.stderr and actual.stdout == "\n".join(own) + "\n", "incumbent divergence")
    require(game.scores == log["scores"], "terminal scores")
    mode = (
        "win"
        if result == "win"
        else "late_lead_lost"
        if margins[159] >= 0
        else "midgame_reversal"
        if margins[79] >= 0
        else "early_lead_lost"
        if margins[39] >= 0
        else "behind_at_all_checkpoints"
    )
    return dict(
        p=p,
        seat=seat,
        result=result,
        mode=mode,
        margin=margins[-1],
        close_loss=-20 <= margins[-1] < 0,
        eliminations=len(eliminated),
        turns=len(turns),
        drone_turns=game.D * 200,
        **stats,
    )


def forensics():
    groups = {}
    for league, log, options, seat, result in archive():
        if league != "Gold":
            continue
        row = reconstruct(log, options, seat, result)
        key = f"p{row.pop('p')}_{row.pop('result')}"
        row.pop("seat")
        row[row.pop("mode")] = 1
        groups.setdefault(key, Counter()).update(row, games=1)
    require(
        [groups[f"p{p}_loss"]["games"] for p in (2, 3, 4)] == [12, 23, 23]
        and sum(g["games"] for g in groups.values()) == 110,
        "Gold coverage",
    )
    return {
        "verdict": "PASS",
        "rules": RULES,
        "baseline": sha(BASE),
        "binary": sha(INCUMBENT),
        "groups": {k: dict(v) for k, v in sorted(groups.items())},
    }


def live_plan():
    # Match the historical seat, ordered lineup and options exactly through
    # replay_game_id. Avoid opponent eliminations. Select within each cell by
    # least exposure to that D and those opponents, then increasing game ID.
    groups = {}
    for league, log, opt, seat, result in archive():
        if league != "Gold":
            continue
        p, _, eliminated = replay_parity._rounds(log, seat)
        if eliminated:
            continue
        pair = target(log, seat)
        adapter.summarize(log, pair)
        groups.setdefault((p, seat, result), []).append((opt["nbDrones"], pair))
    pairs, rivals, drones = [], Counter(), Counter()
    for p, per_seat in [(2, 3), (3, 4), (4, 3)]:
        for i in range(per_seat):
            for seat in range(p):
                result = "win" if (i + seat) % 2 == 0 else "loss"
                choices = groups[p, seat, result]

                def priority(item, p=p):
                    d, pair = item
                    return (
                        drones[p, d],
                        sum(rivals[a] for a in replay.pair_opponents(pair)),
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
