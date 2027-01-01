"""Wondev Woman protocol: init size/units, then grid, units and legal actions."""
import re

LINES = 1
ACTION = re.compile(
    r"(?:MOVE&BUILD|PUSH&BUILD) [01] (?:NW|N|NE|W|E|SW|S|SE) (?:NW|N|NE|W|E|SW|S|SE)"
    r"(?: .*)?|ACCEPT-DEFEAT(?: .*)?",
    re.ASCII,
)
DIRS = {"NW", "N", "NE", "W", "E", "SW", "S", "SE"}


def split_input(data):
    lines = data.splitlines()
    if len(lines) < 2:
        raise ValueError("Incomplete init")
    try:
        size = int(lines[0])
        units = int(lines[1])
    except ValueError as exc:
        raise ValueError("Invalid init") from exc
    if not 5 <= size <= 7 or units not in (1, 2):
        raise ValueError("Invalid size or unit count")
    geometry = f"{size}\n{units}\n"
    turn = "\n".join(lines[2:]) + ("\n" if len(lines) > 2 else "")
    if turn:
        parse_turn(turn, size, units)
    return geometry, turn if turn else data[len(geometry):]


def parse_turn(turn, size, units):
    lines = turn.splitlines()
    need = size + 2 * units + 1
    if len(lines) < need:
        raise ValueError("Incomplete turn")
    grid = lines[:size]
    if any(len(row) != size or any(ch not in ".01234" for ch in row) for row in grid):
        raise ValueError("Invalid grid")
    coords = []
    for row in lines[size:size + 2 * units]:
        parts = row.split()
        if len(parts) != 2:
            raise ValueError("Invalid unit")
        x, y = map(int, parts)
        if (x, y) != (-1, -1) and not (0 <= x < size and 0 <= y < size):
            raise ValueError("Invalid unit")
        coords.append((x, y))
    try:
        count = int(lines[size + 2 * units])
    except ValueError as exc:
        raise ValueError("Invalid legal action count") from exc
    legal = lines[size + 2 * units + 1:]
    if count < 0 or len(legal) != count:
        raise ValueError("Legal action count mismatch")
    for action in legal:
        parts = action.split()
        if len(parts) != 4 or parts[0] not in ("MOVE&BUILD", "PUSH&BUILD"):
            raise ValueError("Invalid legal action")
        if parts[1] not in tuple(str(i) for i in range(units)) or parts[2] not in DIRS or parts[3] not in DIRS:
            raise ValueError("Invalid legal action")
    return grid, coords, legal


def responses(output, count):
    if len(output) != LINES * count:
        raise ValueError("Invalid response count")
    parsed = []
    for line in output:
        if not ACTION.fullmatch(line):
            raise ValueError("Invalid response")
        parsed.append((line,))
    return parsed


def check_action(lines, turn, geometry):
    size = int(geometry.splitlines()[0])
    units = int(geometry.splitlines()[1])
    _, _, legal = parse_turn(turn, size, units)
    action, = responses(lines, 1)
    command = action[0].split(" ")
    core = " ".join(command[:4]) if command[0] != "ACCEPT-DEFEAT" else "ACCEPT-DEFEAT"
    if not legal:
        if core != "ACCEPT-DEFEAT":
            raise ValueError("Expected ACCEPT-DEFEAT")
        return action
    if core not in legal:
        raise ValueError("Illegal action")
    return action


def parse_case(case):
    geometry, turn = split_input(case["input"])
    if not isinstance(case["expected"], list):
        raise ValueError("Expected a list of commands")
    return geometry + turn, check_action(case["expected"], turn, geometry)
