"""Silver order grammar and preconditions checked independently of the C++ policy."""
from functools import lru_cache
import re

from .scenarios import FRUITS

ORDER = re.compile(
    r"WAIT|MSG [^;\r\n]+|MOVE [0-9]+ [0-9]+ [0-9]+|(?:HARVEST|DROP|CHOP|MINE) [0-9]+"
    r"|(?:PLANT|PICK) [0-9]+ (?:PLUM|LEMON|APPLE|BANANA)|TRAIN(?: [0-9]+){4}"
)


def orders(line):
    if not isinstance(line, str) or len(line.splitlines()) != 1:
        raise ValueError("Expected one line")
    seen = set()
    for part in line.split(";"):
        if not ORDER.fullmatch(part.strip()):
            raise ValueError("Unrecognized action")
        op, *args = part.split()
        if op in ("WAIT", "MSG"):
            continue
        actor = "shack" if op == "TRAIN" else int(args[0])
        if actor in seen:
            raise ValueError("Duplicate action")
        seen.add(actor)
        yield op, args


def responses(output, count):
    if len(output) != count:
        raise ValueError(f"Expected {count} lines")
    for line in output:
        list(orders(line))
    return output


def split_input(data):
    rows = data.splitlines(keepends=True)
    _, height = map(int, rows[0].split())
    return "".join(rows[:height+1]), "".join(rows[height+1:])


@lru_cache(maxsize=32)
def terrain(geometry):
    shape, *grid = geometry.splitlines()
    w, h = map(int, shape.split())
    if not 8 <= h <= 11 or w != 2*h or len(grid) != h or any(len(row) != w for row in grid):
        raise ValueError("Wrong map dimensions")
    cells = {(x, y): char for y, row in enumerate(grid) for x, char in enumerate(row)}
    if set(cells.values()) - set("01.~#+") or "+" not in cells.values():
        raise ValueError("Expected a Silver map with iron")
    home, = [p for p in cells if cells[p] == "0"]
    enemy, = [p for p in cells if cells[p] == "1"]
    return cells, (home, enemy)


def state(data, cells):
    rows = iter(data.splitlines())

    def numbers(n):
        values = list(map(int, next(rows, "").split()))
        if len(values) != n or min(values) < 0:
            raise ValueError("Invalid input row")
        return values

    stock = numbers(6)
    numbers(6)
    trees = {}
    for _ in range(numbers(1)[0]):
        kind, *parts = next(rows, "").split()
        x, y, size, health, fruits, cd = map(int, parts)
        if (kind not in FRUITS or cells.get((x, y)) != "." or (x, y) in trees or
                not 1 <= size <= 4 or health <= 0 or not 0 <= fruits <= 3 or cd < 0):
            raise ValueError("Invalid tree")
        trees[x, y] = fruits
    units, ids, occupied = {}, set(), set()
    for _ in range(numbers(1)[0]):
        uid, owner, x, y, speed, capacity, harvest, chop, *load = numbers(14)
        pos = x, y
        if (uid in ids or owner not in (0, 1) or (owner, pos) in occupied or
                cells.get(pos) not in (".", str(owner)) or sum(load) > capacity):
            raise ValueError("Invalid troll")
        ids.add(uid)
        occupied.add((owner, pos))
        if owner == 0:
            units[uid] = pos, capacity - sum(load), harvest, chop, load
    if next(rows, None) is not None or not units or len(ids) == len(units):
        raise ValueError("Expected one complete turn with both teams")
    return stock, trees, units


def adjacent(p, q):
    return abs(p[0]-q[0]) + abs(p[1]-q[1]) == 1


def check_action(lines, turn, geometry):
    line, = lines
    cells, shacks = terrain(geometry)
    home = shacks[0]
    stock, trees, units = state(turn, cells)
    training = None
    for op, args in orders(line):
        if op == "TRAIN":
            training = list(map(int, args))
            continue
        uid = int(args[0])
        if uid not in units:
            raise ValueError("Unknown or enemy troll")
        pos, free, harvest, chop, load = units[uid]
        if op == "MOVE":
            # The referee can route toward a non-walkable target.
            valid = tuple(map(int, args[1:])) in cells
        elif op == "HARVEST":
            valid = free and harvest and trees.get(pos)
        elif op == "DROP":
            valid = sum(load) and adjacent(pos, home)
        elif op == "MINE":
            valid = free and chop and any(kind == "+" and adjacent(pos, p) for p, kind in cells.items())
        elif op == "CHOP":
            valid = chop and pos in trees
        elif op == "PLANT":
            valid = cells[pos] == "." and pos not in trees and load[FRUITS.index(args[1])]
        elif op == "PICK":
            fruit = FRUITS.index(args[1])
            valid = (pos == home or adjacent(pos, home)) and free and stock[fruit]
            stock[fruit] -= 1
        if not valid:
            raise ValueError(f"{op} precondition failed for troll {uid}")
    # The referee applies PICK before TRAIN and credits DROP only afterwards.
    if training is not None:
        for i, attribute in zip((0, 1, 2, 4), training, strict=True):
            if stock[i] < len(units) + attribute**2:
                raise ValueError("TRAIN exceeds available stock")
    return line


def parse_case(case):
    data = case["input"].rstrip("\r\n") + "\n"
    geometry, turn = split_input(data)
    if not isinstance(case["expected"], list):
        raise ValueError("Expected one command line in an array")
    return data, check_action(case["expected"], turn, geometry)
