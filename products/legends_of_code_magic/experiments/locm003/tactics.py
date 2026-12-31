"""Enumerate legal continuations in lost positions, independent of either beam."""
from copy import copy
from collections import Counter

from .forensics import archive, board_kill
from .splits import WORK, save
from ...arena_v2.referee import Game


def key(side):
    return (side.health,side.rune,side.draws,side.mana,tuple(side.hand),
            tuple(sorted((c.id,c.attack,c.defense,c.keys,c.ready,c.spent)
                         for c in side.board.values())))


def position(side):
    clone = copy(side)
    clone.board = {i:copy(c) for i,c in side.board.items()}
    clone.hand = {i:copy(c) for i,c in side.hand.items()}
    clone.actions = []
    return clone


def explore(me, foe, final):
    seen = set()
    possible = {"lethal":False, "defense":not final}

    def visit(a,b):
        if b.health<=0:
            possible["lethal"] = True
            return
        if a.health<=0:
            return
        signature = key(a),key(b)
        if signature in seen:
            return
        seen.add(signature)
        if not possible["defense"]:
            enemy = position(b)
            for c in enemy.board.values():
                c.ready = True
            possible["defense"] = not board_kill(enemy,a)
        # Loose upper bound includes all buffs and Charge effects even if
        # unaffordable, and treats all blocked damage as reaching face.
        power = sum(c.attack for c in a.board.values() if not c.spent)
        for c in a.hand.values():
            power += max(c.attack,0) + max(0,-c.theirs) + (max(0,-c.defense) if c.kind==3 else 0)
        if possible["defense"] and power<b.health:
            return
        for cmd in a.legal(b):
            x,y = position(a),position(b)
            x.apply(y,cmd)
            visit(x,y)
            if all(possible.values()):
                break

    visit(me,foe)
    return possible


def analyze():
    rows = []
    for row,(mode,seeds,trace) in archive():
        if row["won"]:
            continue
        game = Game(None,mode,seeds=seeds)
        turns = []
        events = Counter()
        last = max(i for i,(frame,_) in enumerate(trace) if i%2==row["seat"] and
                   i>=60 and int(frame.split()[0])>0)
        for i,(_,action) in enumerate(trace):
            own = game.seat==row["seat"]
            if game.ply>=0:
                a,b = game.players[::1-2*game.seat]
                if own and a.health>0:
                    turns.append(explore(a,b,i==last))
                    events["shortHand"] += len(a.hand)<=2
                    events["enemyWide"] += len(b.board)>=3
                if own and a.health<=0:
                    events["fatigue"] += 1
            game.step(action)
        rows.append(dict(id=row["id"],turns=len(turns),missed=sum(t["lethal"] for t in turns),
                         defense=turns[-1]["defense"],**events))
    return rows


if __name__=="__main__":
    rows = analyze()
    save(WORK/"tactics.json",rows)
    print(sum(r["turns"] for r in rows),sum(r["missed"] for r in rows))
