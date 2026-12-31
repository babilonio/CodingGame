"""Recompute Wood 2 archive evidence and compare observations with upstream Java."""
from collections import Counter
import json
from copy import deepcopy
import random
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

from factory import audit, paired
from factory.replay import verify_identity
from factory.runner import digest
from ...adapter import RUNS, analyze_battle
from ...arena.oracle import REVISION
from ...arena.replay_parity import game_from_options, options_seed, expected_game_options
from ...arena_v2.referee import Game, POOLS, card
from ...arena_v2.replay import reconstruct, INCUMBENT
from .panel import EXP, WORK, SOURCES, BUILD, read, require, save, sha

RULES = "Wood 2:486c66af697f86825baef8ccedcf52c496373a9df39820af3fbee0e7648d600b"
PLAN = RUNS/"LOCM-002.plan.json"


def archive():
    require(read(RUNS/"env_wood2.json")["env_fingerprint"] == RULES, "rules")
    with audit._ro_connect(RUNS/"telemetry.sqlite3") as conn:
        rows = conn.execute("""SELECT * FROM battles WHERE submission_id=42161193
                               AND rules=? ORDER BY game_id""", (RULES,)).fetchall()
    require(len(rows) == 40, "archive size")
    for row in rows:
        path = RUNS/"submission-42161193"/f"{row['game_id']}.json"
        log = read(path)
        seat = row["seat"]
        target = dict(game_id=row["game_id"], seat=seat, opponent=row["opponent_id"],
                      options=log["game_options"], scores=log["scores"])
        verify_identity(log, target)
        require(log["game_id"] == row["game_id"] and
                log["scores"][::1-2*seat] == [row["own_score"], row["enemy_score"]] and
                (len(log["frames"])-1)//2 == row["turns"] and
                analyze_battle(log, seat) == json.loads(row["metrics"]), "telemetry disagreement")
        yield target, log, sha(path)


def plan():
    buckets = {(win,s):[] for win in (False,True) for s in (0,1)}
    # All nine losses are concentrated in three opponents. Keep three
    # per seat, then take six different non-DQ winners outside that group.
    rows = list(archive())
    lost_to = {t["opponent"] for t,g,_ in rows if g["scores"][t["seat"]] == 0 and -1 not in g["scores"]}
    require(len(lost_to)==3, "loss population changed")
    winners = set()
    for target, log, _ in rows:
        seat = target["seat"]
        won = bool(log["scores"][seat])
        if -1 in log["scores"] or won and target["opponent"] in lost_to | winners:
            continue
        bucket = buckets[won,seat]
        if len(bucket)<3:
            # Java 8 Properties reverses seed/shufflePlayer0Seed in bucket
            # nine when reloading the serialized ranked parameters.
            expected = expected_game_options(options_seed(target["options"]))
            require(sorted(expected.splitlines()) == sorted(target["options"].splitlines()), "streams")
            bucket.append(dict(target, expected_options=expected))
            if won:
                winners.add(target["opponent"])
    require(all(len(b)==3 for b in buckets.values()), "balanced cohort unavailable")
    pairs = [buckets[bool(i%2), (i//2+i)%2][i//4] for i in range(12)]
    require(len({t["opponent"] for t in pairs})==9, "cohort diversity")
    result = dict(rules=RULES, baseline_sha256=INCUMBENT, candidate_sha256=sha(SOURCES["candidate"]),
                  min_pairs=12, min_gain=0.125, pairs=pairs)
    paired._check_plan(result)
    return result


def compare(cases):
    ref = RUNS/"ref"
    require(subprocess.check_output(["git","-C",ref,"rev-parse","HEAD"],text=True).strip()==REVISION,
            "upstream revision")
    subprocess.run(["git","-C",ref,"diff","--exit-code","HEAD","--","src/main"],check=True)
    root = ref/"src/main"
    engine = root/"java/com/codingame/game/engine"
    expected = [card(n).line(0) for n in range(1,161)]
    inputs = []
    for mode, seeds, trace in cases:
        game = Game(None, mode, seeds=seeds)
        inputs.append(" ".join(map(str, (mode,len(trace),*seeds))))
        for frame, action in trace:
            require(frame == game.frame(), "frame replay")
            inputs.append(action)
            expected.extend(frame.splitlines())
            game.step(action)
            expected.extend("OK "+" ".join(map(str,c)) for c,ok,_ in game.events if ok)
        winner = -1 if game.winner is None else game.winner
        expected.append(f"END {winner} {game.warnings[0]} {game.warnings[1]}")
    with TemporaryDirectory(dir=BUILD) as directory:
        work = Path(directory)
        player, manager = work/"Player.java", work/"MultiplayerGameManager.java"
        player.write_text("package com.codingame.game; public class Player {}")
        manager.write_text("""package com.codingame.gameengine.core;
            public abstract class MultiplayerGameManager<T> {
                public abstract Long getSeed();
                public abstract java.util.Properties getGameParameters();
            }""")
        sources = [p for p in engine.glob("*.java") if p.name != "EngineReferee.java"]
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-d", work,
                        *sources, player, manager, EXP/"Oracle.java"], check=True)
        output = subprocess.check_output(["java", "-cp", f"{work}:{root}/resources", "Oracle"],
                                         input="\n".join(inputs)+"\n", text=True)
    for i, (actual, wanted) in enumerate(zip(output.splitlines(), expected, strict=True)):
        if actual != wanted:
            raise ValueError(f"Mismatch at line {i}: {actual!r} != {wanted!r}")
    return dict(lines=len(expected), games=len(cases), revision=REVISION, divergences=0,
                frames_sha256=digest(output.encode()), cardlist_sha256=sha(root/"resources/cardlist.txt"),
                harness_sha256=sha(EXP/"Oracle.java"), checker_sha256=sha(EXP/"evidence.py"))


def ranked(oracle=True):
    rows, cases = [], []
    for target, log, fingerprint in archive():
        seat = target["seat"]
        trace = []
        result = reconstruct(log, seat, mode="EASY", trace=trace)
        require(len(trace) == result["turns"]+result["draft"], "turn divergence")
        if oracle:
            mine = trace[seat::2]
            outputs = subprocess.check_output([BUILD/"baseline"], input="".join(f for f,_ in mine),
                                              text=True).splitlines()
            require(outputs == [a for _,a in mine], "incumbent output mismatch")
        cases.append(("EASY", game_from_options(log["game_options"]).seeds, trace))
        rows.append(dict(game_id=log["game_id"], seat=seat, scores=log["scores"],
                         archive_sha256=fingerprint, **result))
    losses = [r for r in rows if r["scores"][r["seat"]]==0 and not r["dq"]]
    require([r["game_id"] for r in losses] == read(EXP/"ticket.json")["replays"], "loss list")
    def totals(group):
        return {k:sum(r.get(k,0) for r in group) for k in
                ("draft","turns","performed","attack_attempts","attacks_applied","guard_skips",
                 "summon_skips","warnings","dq","rune_below_25")}
    result = dict(verdict="PASS", rules=RULES, games=rows, overall=totals(rows), losses=totals(losses),
                  pool=POOLS["EASY"], baseline_sha256=sha(BUILD/"baseline"))
    if oracle:
        result["java"] = compare(cases)
    return result


def full():
    cases, used, abilities = [], set(), set()
    stats = Counter()
    for mode, count in (("NORMAL", 220), ("LESS_EASY", 32)):
        for seed in range(count):
            game = Game(seed, mode)
            rng = random.Random(seed)
            trace = []
            while game.winner is None:
                frame = game.frame()
                if game.ply < 0:
                    line = f"PICK {rng.randrange(3)}"
                else:
                    me, enemy = game.players[game.seat], game.players[1-game.seat]
                    if not me.deck:
                        stats["empty_deck_frames"] += 1
                    if me.rune < 25:
                        stats["broken_rune_frames"] += 1
                    actions = []
                    # Build a random legal sequence with a separate mutable position.
                    a, b = deepcopy((me,enemy))
                    while seed and a.health>0 and b.health>0 and (options:=list(a.legal(b))):
                        move = rng.choice(options)
                        c = (a.board if move[0]=="ATTACK" else a.hand)[move[1]]
                        if mode=="NORMAL":
                            used.add(c.number)
                            abilities.update(c.keys.replace("-",""))
                            if move[0]=="USE":
                                stats[("creature","green","red","blue")[c.kind]] += 1
                                stats["blue_face"] += move[2]==-1
                        require(a.apply(b,move), "illegal generated move")
                        actions.append(" ".join(map(str,move)))
                    line = ";".join(actions) or "PASS"
                trace.append((frame,line))
                game.step(line)
            cases.append((mode, game.seeds, trace))
    require(len(used)==160 and abilities==set("BCDGLW") and stats["empty_deck_frames"]
            and stats["blue_face"] and stats["broken_rune_frames"], f"coverage: {set(POOLS['NORMAL'])-used}")
    return dict(verdict="PASS", java=compare(cases), modes=dict(Counter(x[0] for x in cases)),
                cards_played=len(used), abilities=sorted(abilities), **stats)


if __name__ == "__main__":
    for key, check in (("wood2-parity",ranked),("full-rules-oracle",full)):
        result = check()
        print({k:v for k,v in result.items() if k not in ("games","pool")}, flush=True)
        save(WORK/f"{key}.json", result)
