"""One Silver turn. Commands follow the order of the surviving friendly ships."""
import re

ORDER = re.compile(r"(?:WAIT|MINE|PORT|STARBOARD|FASTER|SLOWER|(?:MOVE|FIRE) (\d{1,2}) (\d{1,2}))", re.ASCII)


def inside(x, y):
    return 0 <= x < 23 and 0 <= y < 21


def neighbor(x, y, orientation):
    dx = (1, y % 2, y % 2 - 1, -1, y % 2 - 1, y % 2)
    return x + dx[orientation], y + (0, -1, -1, 0, 1, 1)[orientation]


def distance(x, y, tx, ty):
    dq = (x - y // 2) - (tx - ty // 2)
    return max(abs(dq), abs(y - ty), abs(dq + y - ty))


def fleet(turn):
    lines = turn.splitlines()
    if len(lines) < 3 or int(lines[1]) != len(lines) - 2:
        raise ValueError("Invalid entity count")
    ids, ships = set(), []
    enemies = 0
    for line in lines[2:]:
        ident, kind, *args = line.split()
        ident = int(ident)
        x, y, a, b, c, owner = map(int, args)
        if ident < 0 or ident in ids or not inside(x, y):
            raise ValueError("Invalid entity ID or position")
        ids.add(ident)
        if kind == "SHIP":
            if not (0 <= a < 6 and 0 <= b <= 2 and 1 <= c <= 100 and owner in (0, 1)):
                raise ValueError("Invalid ship")
            if owner:
                ships.append((x, y, a, b))
            else:
                enemies += 1
        elif kind == "BARREL":
            if not 1 <= a <= 30:
                raise ValueError("Invalid rum")
        elif kind == "CANNONBALL":
            # The referee leaves impacts visible with zero turns remaining.
            if a < 0 or not 0 <= b <= 4:
                raise ValueError("Invalid cannonball")
        elif kind != "MINE":
            raise ValueError("Unknown entity")
    if len(ships) != int(lines[0]) or not 1 <= len(ships) <= 3 or not 1 <= enemies <= 3:
        raise ValueError("Invalid fleet count")
    return ships


def split_input(data):
    fleet(data)
    return "", "\n".join(data.splitlines()) + "\n"


def expected_lines(turn_index, turn, geometry):
    return len(fleet(turn))


def responses(output, count):
    if count != 1 or not 1 <= len(output) <= 3:
        raise ValueError("Invalid response count")
    for line in output:
        match = ORDER.fullmatch(line)
        if not match or (match[1] and not inside(int(match[1]), int(match[2]))):
            raise ValueError("Invalid response")
    return [tuple(output)]


def check_action(lines, turn, geometry):
    ships = fleet(turn)
    orders, = responses(lines, 1)
    if len(orders) != len(ships):
        raise ValueError("Wrong ship count")
    for order, (x, y, heading, speed) in zip(orders, ships):
        if order.startswith("FIRE "):
            tx, ty = map(int, order.split()[1:])
            if distance(*neighbor(x, y, heading), tx, ty) > 10:
                raise ValueError("Out of range")
        if order == "MINE":
            aft = (heading + 3) % 6
            if not inside(*neighbor(*neighbor(x, y, aft), aft)):
                raise ValueError("Mine outside map")
        if (order == "FASTER" and speed == 2) or (order == "SLOWER" and speed == 0):
            raise ValueError("Ineffective speed command")
    return orders


def parse_case(case):
    geometry, turn = split_input(case["input"])
    if not isinstance(case["expected"], list):
        raise ValueError("Expected a list of commands")
    return turn, check_action(case["expected"], turn, geometry)
