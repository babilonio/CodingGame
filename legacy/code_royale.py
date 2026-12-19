"""Code Royale | Wood 1 | Python 3."""
import sys
from math import hypot
from typing import NamedTuple

EMPTY, MINE, TOWER, BARRACKS = -1, 0, 1, 2
QUEEN, KNIGHT = -1, 0
ME, ENEMY = 0, 1
KNIGHT_COST = 80


class Site(NamedTuple):
    id: int
    x: int
    y: int
    radius: int
    gold: int
    capacity: int
    kind: int
    owner: int
    value: int  # Income, tower health, or turns until training finishes
    subtype: int  # Tower range or barracks troop type

    def distance(self, unit):
        return hypot(self.x - unit.x, self.y - unit.y)


class Unit(NamedTuple):
    x: int
    y: int
    owner: int
    kind: int
    hp: int


def queen_action(sites, units, touched, queen, enemy):
    friendly = [s for s in sites if s.owner == ME]
    towers = [s for s in friendly if s.kind == TOWER]
    income = sum(s.value for s in friendly if s.kind == MINE)
    has_knights = any(s.kind == BARRACKS and s.subtype == KNIGHT for s in friendly)
    enemy_towers = [s for s in sites if s.owner == ENEMY and s.kind == TOWER]
    free = [s for s in sites if s.kind == EMPTY and
            all(t.distance(s) > t.subtype + s.radius + 30 for t in enemy_towers)]
    danger = min((hypot(u.x - queen.x, u.y - queen.y) for u in units
                  if u.owner == ENEMY and u.kind == KNIGHT), default=9999)

    def travel(s):
        return s.distance(queen) - s.radius - 30

    def build(s, kind):
        # BUILD also moves the queen into contact on the way to the site.
        return f"BUILD {s.id} {kind}"

    if not has_knights and free:
        return build(min(free, key=travel), "BARRACKS-KNIGHT")

    # Stay close to a working tower while the enemy wave is passing.
    if danger < 420:
        shelters = towers + free
        if shelters:
            return build(min(shelters, key=lambda s: travel(s) - 150 * (s.kind == TOWER)), "TOWER")

    for s in friendly:
        if s.id == touched and s.kind == MINE and s.value < s.capacity and s.gold > 0:
            return build(s, "MINE")

    # Prefer nearby sites on our side, even when starting on the right.
    def expansion_cost(s):
        return travel(s) + 0.6 * max(0, 950 - s.distance(enemy))

    if not towers and income >= 3 and free:
        return build(min(free, key=lambda s: travel(s) + 0.4 * s.distance(enemy)), "TOWER")

    deposits = [s for s in free if s.gold != 0 and s.distance(enemy) > 550]
    if income < 10 and deposits:
        return build(min(deposits, key=expansion_cost), "MINE")

    if len(towers) < 2 and free:
        return build(min(free, key=expansion_cost), "TOWER")
    if towers:
        return build(min(towers, key=lambda s: travel(s) + 0.5 * s.value), "TOWER")
    return "WAIT"


def training(sites, gold, enemy):
    ready = [s for s in sites if s.owner == ME and s.kind == BARRACKS
             and s.subtype == KNIGHT and s.value == 0]
    ready.sort(key=lambda s: s.distance(enemy))
    return " ".join(["TRAIN"] + [str(s.id) for s in ready[:gold // KNIGHT_COST]])


def main():
    lines = iter(sys.stdin)
    geometry = {}
    for _ in range(int(next(lines))):
        site_id, x, y, radius = map(int, next(lines).split())
        geometry[site_id] = (x, y, radius)
    for line in lines:
        gold, touched = map(int, line.split())
        sites = []
        for _ in geometry:
            site_id, *state = map(int, next(lines).split())
            sites.append(Site(site_id, *geometry[site_id], *state))
        units = [Unit(*map(int, next(lines).split())) for _ in range(int(next(lines)))]
        queens = {u.owner: u for u in units if u.kind == QUEEN}
        print(queen_action(sites, units, touched, queens[ME], queens[ENEMY]))
        print(training(sites, gold, queens[ENEMY]), flush=True)


if __name__ == "__main__":
    main()
