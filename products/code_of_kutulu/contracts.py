"""Wood 3 Code of Kutulu protocol: one action line per turn."""
import re

LINES = 1
ACTION_RE = re.compile(r"(?:WAIT|MOVE -?[0-9]+ -?[0-9]+)(?: .*)?")


def split_input(data):
    lines = data.splitlines()
    if len(lines) < 3:
        raise ValueError("Incomplete initialization")
    try:
        width = int(lines[0])
        height = int(lines[1])
    except ValueError as exc:
        raise ValueError("Invalid map dimensions") from exc
    if not (10 <= width <= 24 and 10 <= height <= 20):
        raise ValueError("Map dimensions outside Wood 3 limits")
    if len(lines) < height + 3:
        raise ValueError("Incomplete map rows or parameters")
    rows = lines[2:2 + height]
    if any(len(row) != width or not row.isprintable() or " " in row for row in rows):
        raise ValueError("Invalid map row")
    if sum(row.count("w") for row in rows) > 8:
        raise ValueError("Too many wanderer spawns")
    try:
        params = [int(token) for token in lines[2 + height].split()]
    except ValueError as exc:
        raise ValueError("Invalid header parameters") from exc
    if len(params) != 4:
        raise ValueError("Expected four header parameters")
    if len(lines) < height + 4:
        raise ValueError("Missing turn")
    geometry = "\n".join(lines[:height + 3]) + "\n"
    turn = "\n".join(lines[height + 3:]) + "\n"
    return geometry, turn


def parse_turn(turn, width, height):
    lines = turn.splitlines()
    if not lines:
        raise ValueError("Missing entity count")
    try:
        count = int(lines[0])
    except ValueError as exc:
        raise ValueError("Invalid entity count") from exc
    if count < 1 or len(lines) != count + 1:
        raise ValueError("Invalid entity list")
    entities = []
    for row in lines[1:]:
        parts = row.split()
        if len(parts) != 7:
            raise ValueError("Invalid entity row")
        try:
            numbers = [int(value) for value in parts[1:]]
        except ValueError as exc:
            raise ValueError("Invalid entity field") from exc
        entities.append((parts[0], *numbers))
    if entities[0][0] != "EXPLORER":
        raise ValueError("First entity must be own explorer")
    return entities


def responses(output, count):
    if type(count) is not int or count < 1 or len(output) != LINES * count:
        raise ValueError("Invalid response count")
    result = []
    for line in output:
        if not isinstance(line, str) or not ACTION_RE.fullmatch(line):
            raise ValueError("Invalid response")
        result.append((line,))
    return result


def check_action(lines, turn, geometry):
    rows = geometry.splitlines()
    if len(rows) < 3:
        raise ValueError("Invalid geometry")
    try:
        width = int(rows[0])
        height = int(rows[1])
    except ValueError as exc:
        raise ValueError("Invalid geometry") from exc
    parse_turn(turn, width, height)
    return responses(lines, 1)[0]


def parse_case(case):
    if not isinstance(case, dict) or not isinstance(case.get("input"), str):
        raise ValueError("Expected a case input")
    geometry, turn = split_input(case["input"])
    if not isinstance(case.get("expected"), list):
        raise ValueError("Expected a list of commands")
    return geometry + turn, check_action(case["expected"], turn, geometry)
