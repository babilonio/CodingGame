"""Deterministic opponents. Each instance lives for exactly one game."""
from ..contracts import distance, neighbor, inside


def dist(a, b):
    return distance(*a[:2], *b[:2])


def advance(ship, steps):
    point = ship[:2]
    for _ in range(steps):
        new = neighbor(*point, ship[2])
        if not inside(*new):
            break
        point = new
    return point


def cmd(name, target):
    return f"{name} {target[0]} {target[1]}"


class Policy:
    def __init__(self, family):
        self.family = family
        self.ready = {}

    def __call__(self, turn, request):
        friends, enemies, rum, danger = [], [], [], set()
        for row in request.splitlines()[2:]:
            ident, kind, *args = row.split()
            unit = tuple(map(int, args))
            if kind == "SHIP":
                if unit[-1]:
                    friends.append((ident, unit))
                else:
                    enemies.append(unit)
            elif kind == "BARREL":
                rum.append(unit)
            elif kind == "MINE" or (kind == "CANNONBALL" and unit[3] == 1):
                danger.add(unit[:2])
        result = []
        for ident, ship in friends:
            enemy = min(enemies, key=lambda e: dist(e, ship))
            target = min(rum, key=lambda b: 5 * dist(ship, b) - b[2], default=enemy)
            bow = neighbor(*ship[:3])
            # Pursuit closes on weak enemies and shoots at their current centers.
            if self.family == "pursuit":
                prey = min(enemies, key=lambda e: 5 * dist(e, ship) + e[4])
                if turn >= self.ready.get(ident, 0) and dist(prey, bow) <= 10:
                    self.ready[ident] = turn + 2
                    result.append(cmd("FIRE", prey))
                else:
                    result.append(cmd("MOVE", prey if ship[4] > 45 else target))
                continue
            # Convoy assigns barrels greedily and brakes when coasting into danger.
            if self.family == "convoy":
                if target in rum:
                    rum.remove(target)
                if ship[3] and any(advance(ship, k) in danger for k in range(1, ship[3] + 2)):
                    result.append("SLOWER")
                    continue
                if rum and dist(enemy, ship) > 5:
                    result.append(cmd("MOVE", target))
                    continue
            # Battery leads moving targets at all ranges, even during barrel races.
            if self.family not in ("convoy", "battery"):
                raise ValueError("Unknown panel family")
            eta = 2 + (dist(bow, enemy) + 1) // 3
            aim = advance(enemy, enemy[3] * eta)
            if turn >= self.ready.get(ident, 0) and dist(bow, aim) <= 10:
                self.ready[ident] = turn + 2
                result.append(cmd("FIRE", aim))
            else:
                result.append(cmd("MOVE", target))
        return result
