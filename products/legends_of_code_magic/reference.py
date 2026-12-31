"""Frozen point-value draft and greedy free trades, in protocol order."""
import sys


def decide(mana, cards):
    if not mana:
        def score(i):
            _, _, cost, attack, defense = cards[i]
            return 3 * attack + 2 * defense - 4 * cost
        return "PICK " + str(max(range(3), key=score))
    board = [c for c in cards if c[1] == 1]
    enemies = [c for c in cards if c[1] == -1]
    moves = []
    for uid, _, _, attack, defense in board:
        target = next((e for e in enemies if e[4] <= attack and e[3] < defense), None)
        moves.append(f"ATTACK {uid} {target[0] if target else -1}")
        if target:
            enemies.remove(target)
    space = 6 - len(board)
    for uid, loc, cost, _, _ in sorted(cards, key=lambda c: -c[2]):
        if not loc and cost <= mana and space:
            moves.append(f"SUMMON {uid}")
            space -= 1
            mana -= cost
    return ";".join(moves) or "PASS"


if __name__ == "__main__":
    for header in sys.stdin:
        mana = int(header.split()[1])
        input()
        for _ in range(int(input().split()[1])):
            input()
        cards = []
        for _ in range(int(input())):
            fields = input().split()
            cards.append(tuple(int(fields[i]) for i in (1, 2, 4, 5, 6)))
        print(decide(mana, cards), flush=True)
