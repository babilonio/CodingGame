"""Reconstruct the settled population from a read-only telemetry connection."""
from collections import Counter
from contextlib import closing
from copy import deepcopy
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

from factory.replay import verify_identity
from ...arena.replay_parity import game_from_options
from ...arena_v2.referee import Game, card, old
from ...arena_v2.replay import reconstruct
from ..locm002 import evidence
from .splits import RUNS, WORK, EXP, read, require, save, sha

SOURCE = EXP.parent / "locm002/candidate.cpp"


def archive():
    with closing(sqlite3.connect((RUNS/"telemetry.sqlite3").as_uri()+"?mode=ro&immutable=1",
                                 uri=True)) as db:
        rows = db.execute("""SELECT game_id, seat, opponent_id, own_score, enemy_score, rules
                             FROM battles WHERE submission_id=42161339 AND
                             (rules LIKE 'Silver:%' OR rules LIKE 'Bronze:%') ORDER BY game_id""")
        for gid, seat, opp, own, other, rules in rows:
            path = RUNS / f"submission-42161339/{gid}.json"
            log = read(path)
            league = rules.split(":")[0]
            require(read(RUNS/f"env_{league.lower()}.json")["env_fingerprint"] == rules, "rules")
            verify_identity(log, dict(game_id=gid, seat=seat, opponent=opp,
                                      options=log["game_options"], scores=log["scores"]))
            require(log["game_id"] == gid and log["scores"][::1-2*seat] == [own, other], "scores")
            trace = []
            result = reconstruct(log, seat, mode="NORMAL", trace=trace)
            require(not result["warnings"] and not result["dq"], "candidate warning or DQ")
            seeds = game_from_options(log["game_options"]).seeds
            yield dict(id=gid, league=league, seat=seat, won=int(own), opp=opp,
                       sha256=sha(path)), ("NORMAL", seeds, trace)


def board_kill(a, b):
    # With no cards, face all if unguarded. Otherwise enumerate guard clear orders.
    if sum(c.attack for c in a.board.values() if c.ready) < b.health:
        return False
    if -1 in b.targets():
        return True
    for c in a.board.values():
        if not c.ready or not c.attack:
            continue
        for dst in b.targets():
            x, y = deepcopy((a, b))
            x.apply(y, ("ATTACK", c.id, dst))
            if y.health <= 0 or board_kill(x, y):
                return True
    return False


def deck(numbers):
    cards = [card(n) for n in numbers]
    return dict(cheap=sum(not c.kind and c.cost <= 2 for c in cards),
                heavy=sum(not c.kind and c.cost >= 5 for c in cards),
                **{k:sum(not c.kind and k in c.keys for c in cards) for k in "BCDGLW"},
                **{name:sum(c.kind == i for c in cards) for i,name in enumerate(("units","green","red","blue"))},
                draw=sum(c.draw for c in cards), cost=sum(c.cost for c in cards)/30)


def stats(case, seat):
    mode, seeds, trace = case
    game = Game(None, mode, seeds=seeds)
    result = Counter()
    for _, action in trace:
        if game.ply < 0:
            game.step(action)
            continue
        turn, actor = game.ply//2+1, game.seat
        a, b = game.players[actor], game.players[1-actor]
        own = actor == seat
        if not own:
            # Lethal with no hidden cards vs. lethal requiring a hand play.
            result["visibleKill"] = int(board_kill(a,b))
            result["preKillHP"] = b.health
            result["killPower"] = sum(c.attack for c in a.board.values())
            result["killGuard"] = sum("G" in c.keys for c in b.board.values())
            result["killMana"] = a.mana
        if own:
            result["turns"] = turn
            result["lastFoeHP"] = b.health
            result["wall"] = sum("G" in c.keys for c in b.board.values())
            result["lastPower"] = sum(c.attack for c in a.board.values())
            if turn <= 3:
                result[f"t{turn}available"] = int(any(not c.kind and c.cost <= a.mana for c in a.hand.values()))
                result[f"t{turn}mana"] = a.mana
        before = b.rune
        hand = a.hand.copy()
        attackers = {i:c.keys for i,c in a.board.items()}
        game.step(action)
        prefix = "" if own else "opp_"
        for cmd, ok, _ in game.events:
            if not ok:
                continue
            op, uid, *dst = cmd
            if op == "USE":
                result[prefix+("greenUse","redUse","blueFace" if dst[0]<0 else "blueUnit")[hand[uid].kind-1]] += 1
            if op == "ATTACK":
                result[prefix+("face" if dst[0]<0 else "trade")] += 1
                for k in "DLWB":
                    result[prefix+k+"Att"] += k in attackers.get(uid,"")
        if own:
            if turn <= 3:
                result[f"t{turn}spent"] = result[f"t{turn}mana"]-a.mana
                result[f"t{turn}summon"] = int(any(ok and cmd[0]=="SUMMON" for cmd,ok,_ in game.events))
                if seat and not a.mana and not result["coin"]:
                    result["coin"] = turn
            if turn in (3,5):
                result[f"t{turn}behind"] = int(len(a.board)<len(b.board))
                result[f"t{turn}power"] = sum(c.attack for c in a.board.values())-sum(c.attack for c in b.board.values())
            result["earlyRunes"] += (before-b.rune)//5 if turn<=5 else 0
            result["foeLeft"] = b.health
        elif turn == 5:
            result["incoming"] = sum(c.attack for c in a.board.values())
    result.update(deck(game.chosen[seat]))
    result.update({"opp_"+k:v for k,v in deck(game.chosen[1-seat]).items()})
    return dict(result)


def probe(cases):
    # Count expansions without altering the historical file or executable.
    with TemporaryDirectory(dir=WORK) as tmp:
        binary = tmp+"/baseline"
        src = SOURCE.read_text().replace("return answer.str();", 'cerr<<nodes<<"\\n"; return answer.str();')
        src = src.replace("chrono::milliseconds(32)", "chrono::seconds(5)")
        subprocess.run(["g++","-x","c++","-std=c++17","-O2","-","-o",binary],input=src,text=True,check=True)
        for row, (_, _, trace) in cases:
            mine = trace[row["seat"]::2]
            run = subprocess.run([binary],input="".join(f for f,_ in mine),capture_output=True,
                                 text=True,check=True)
            require(run.stdout.splitlines()==[a for _,a in mine],"baseline replay")
            nodes = list(map(int,run.stderr.splitlines()))
            row.update(cap=sum(n>12500 for n in nodes), maxNodes=max(nodes,default=0))


def main():
    cases = list(archive())
    probe(cases)
    for row, case in cases:
        row.update(stats(case,row["seat"]))
    save(WORK/"forensics.json",[r for r,_ in cases])
    evidence.BUILD = WORK
    save(WORK/"ranked-java.json",evidence.compare([case for _,case in cases]))
    save(WORK/"full-java.json",evidence.full())


if __name__ == "__main__":
    main()
