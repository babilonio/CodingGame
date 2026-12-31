"""Small protected decisions plus diverse legal protocol states."""
import random

from .arena.referee import POOL, Side, battle_input, card, draft_input


def state(mana, hand=(), board=(), enemy=(), hp=30):
    me, foe = Side(maximum=mana), Side(health=hp)
    for zone, numbers, start in ((me.hand, hand, 13), (me.board, board, 1), (foe.board, enemy, 2)):
        for i, n in enumerate(numbers):
            c = card(n, start + i * 2)
            zone[c.id] = c
    return battle_input(me, foe)


def examples():
    yield "opening", draft_input((4, 18, 57), 0, 0), ("PICK 1",)
    yield "exact-mana", state(2, [6]), ("SUMMON 13",)
    yield "too-costly", state(1, [4]), ("PASS",)
    yield "face", state(3, board=[3]), ("ATTACK 1 -1",)
    yield "free-trade", state(4, board=[18], enemy=[3]), ("ATTACK 1 2",)


def strategy_cases():
    yield from examples()
    yield "lethal", state(5, board=[18], enemy=[61], hp=7), ("ATTACK 1 -1",)
    yield "full", state(13, [3]*8, [3]*6, [4]*6), None


def sequence():
    turns = [state(1, [6]), state(2, [6]), state(3, board=[6])]
    return "", turns, [("PASS",), ("SUMMON 13",), ("ATTACK 1 -1",)]


def batches(count, seed):
    rng = random.Random(seed)
    pool = list(POOL)
    turns = []
    for i in range(count):
        if i % 60 < 30:
            turns.append(draft_input(rng.sample(pool, 3), i % 60, i // 60 % 2))
        else:
            turns.append(state(rng.randint(1, 13), rng.choices(pool, k=rng.randrange(9)),
                               rng.choices(pool, k=rng.randrange(7)), rng.choices(pool, k=rng.randrange(7)),
                               rng.randint(1, 30)))
    yield "", turns
