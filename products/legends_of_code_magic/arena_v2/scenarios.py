"""Factory batch coverage across the three post-tutorial draft pools."""
import random

from .referee import Side, POOLS, card, draft_input, old


def batches(count, seed):
    rng = random.Random(seed)
    turns = []
    for i in range(count):
        pool = POOLS[("EASY", "LESS_EASY", "NORMAL")[i // 60 % 3]]
        if i % 60 < 30:
            turns.append(draft_input(rng.sample(pool, 3), i % 60, i // 60 % 2))
            continue
        def player():
            hp = rng.randint(1, 42)
            return Side(health=hp, rune=min(25, (hp-1)//5*5), maximum=rng.randint(1, 13),
                        deck=[None]*rng.randrange(27), shown=rng.randint(1, 5))

        me, foe = player(), player()
        foe.hand = dict.fromkeys(range(rng.randrange(9)))
        creatures = [n for n in pool if n <= 116]
        for zone, ids, start, size in ((me.hand, pool, 13, 8), (me.board, creatures, 1, 6),
                                       (foe.board, creatures, 2, 6)):
            for j, n in enumerate(rng.choices(ids, k=rng.randrange(size+1))):
                c = card(n, start+j*2)
                zone[c.id] = c
        turns.append(old.battle_input(me, foe))
    yield "", turns
