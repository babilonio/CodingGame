"""Cross-check candidate transitions on the same sequences sent to upstream Java."""
from copy import deepcopy
from subprocess import check_output
from unittest.mock import patch

from factory import arena
from factory.runner import digest
from ...arena_v2.referee import Game, KEYS
from ..locm002 import evidence
from .forensics import archive
from .splits import WORK, EXP, read, require, save, sha


def state(me, foe, hand):
    fields = [me.mana, sum(1<<j for j,i in enumerate(hand) if i in me.hand)]
    for p in (me, foe):
        fields.extend((p.health,p.rune,p.draws))
    for p in (me, foe):
        fields.append(len(p.board))
        for i,c in sorted(p.board.items()):
            keys = sum(1<<j for j,k in enumerate(KEYS) if k in c.keys)
            fields.extend((i,c.attack,c.defense,keys,int(p is me and c.ready),int(p is me and c.spent)))
    return " ".join(map(str,fields))


def check(cases):
    inputs, expected = [], []
    cards = set()
    for mode, seeds, trace in cases:
        game = Game(None,mode,seeds=seeds)
        for frame, action in trace:
            require(frame == game.frame(), "frame drift")
            if game.ply<0:
                game.step(action)
                continue
            me, foe = deepcopy(game.players[::1-2*game.seat])
            hand = list(me.hand)
            game.step(action)
            actions = [c for c,accepted,_ in game.events if accepted]
            if actions:
                inputs.extend([frame,str(len(actions))])
            for cmd in actions:
                op = ("SUMMON","USE","ATTACK").index(cmd[0])
                cards.add((me.board if op==2 else me.hand)[cmd[1]].number)
                inputs.append(f"{op} {cmd[1]} {cmd[2] if op else -1}")
                require(me.apply(foe,cmd),"action drift")
                expected.append(state(me,foe,hand))
    output = check_output([WORK/"probe"],input="\n".join(inputs)+"\n",text=True)
    for i,(actual,wanted) in enumerate(zip(output.splitlines(),expected,strict=True)):
        require(actual==wanted, f"candidate divergence {i}: {actual} vs {wanted}")
    return dict(cards=len(cards), games=len(cases), actions=len(expected), divergences=0,
                sha256=digest(output.encode()))


def main():
    arena.build_strict(EXP/"probe.cpp",WORK/"probe")
    ranked = [case for _,case in archive()]
    full = []
    compare = evidence.compare

    def capture(cases):
        full.extend(cases)
        return compare(cases)

    with patch.object(evidence,"BUILD",WORK), patch.object(evidence,"compare",capture):
        require(evidence.full()==read(WORK/"full-java.json"),"full Java drift")
        require(compare(ranked)==read(WORK/"ranked-java.json"),"ranked Java drift")
    result = dict(ranked=check(ranked), full=check(full), source=sha(EXP/"candidate.cpp"),
                  binary=sha(WORK/"probe"))
    require(result["full"]["cards"]==160,"card coverage")
    print(result)
    save(WORK/"parity.json",result)


if __name__ == "__main__":
    main()
