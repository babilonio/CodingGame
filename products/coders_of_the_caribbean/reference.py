"""Frozen nearest-barrel reference. Input ties retain referee order."""
import sys


def decide(ship, barrels):
    x, y, angle, speed, *_ = ship
    if not barrels:
        return "WAIT"

    def distance(barrel):
        tx, ty = barrel
        dx = x - y // 2 - tx + ty // 2
        dy = y - ty
        return (abs(dx) + abs(dx + dy) + abs(dy)) // 2

    target = min(barrels, key=distance)
    dx, dy = ((2, 0), (1, -2), (-1, -2), (-2, 0), (-1, 2), (1, 2))[angle]
    if speed == 0 and target == (x + dx, y + dy):
        return "FASTER"
    return "MOVE %d %d" % target


for count in sys.stdin:
    ships, barrels = [], []
    for _ in range(int(input())):
        _, kind, *args = input().split()
        entity = tuple(map(int, args))
        if kind == "SHIP" and entity[-1] == 1:
            ships.append(entity)
        elif kind == "BARREL":
            barrels.append(entity[:2])
    print(*(decide(ship, barrels) for ship in ships), sep="\n", flush=True)
