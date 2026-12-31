"""Variable-arity Game of Drones protocol.

Geometry lines (read once per process): P ID D Z followed by Z zone centres.
Turn lines (repeated): Z owners followed by P*D drone positions.  Each reply
is exactly D destination lines ``X Y`` inside the 4000x1800 map.
"""
import re

WIDTH, HEIGHT = 4000, 1800
MIN_PLAYERS, MAX_PLAYERS = 2, 4
MIN_DRONES, MAX_DRONES = 3, 11
MIN_ZONES, MAX_ZONES = 4, 8
ZONE_RADIUS = 100
MAX_SPEED = 100
ROUNDS = 200
ORDER = re.compile(r"[0-9]+ [0-9]+", re.ASCII)


def _ints(line, count, message):
    parts = line.split()
    if len(parts) != count:
        raise ValueError(message)
    try:
        values = tuple(int(part) for part in parts)
    except ValueError:
        raise ValueError(message) from None
    return values


def parse_geometry(geometry):
    lines = geometry.splitlines()
    if not lines or len(lines) < 2:
        raise ValueError("Incomplete geometry")
    P, ID, D, Z = _ints(lines[0], 4, "Invalid header")
    if not (MIN_PLAYERS <= P <= MAX_PLAYERS and 0 <= ID < P):
        raise ValueError("Invalid player count or id")
    if not (MIN_DRONES <= D <= MAX_DRONES and MIN_ZONES <= Z <= MAX_ZONES and Z > P):
        raise ValueError("Invalid drone or zone count")
    if len(lines) != Z + 1:
        raise ValueError("Invalid zone count")
    zones = []
    for row in lines[1:]:
        x, y = _ints(row, 2, "Invalid zone centre")
        if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            raise ValueError("Zone outside map")
        zones.append((x, y))
    for i in range(Z):
        for j in range(i + 1, Z):
            dx = zones[i][0] - zones[j][0]
            dy = zones[i][1] - zones[j][1]
            if dx * dx + dy * dy < (2 * ZONE_RADIUS) ** 2:
                raise ValueError("Overlapping zones")
    return P, ID, D, Z, tuple(zones)


def parse_turn(turn, P, D, Z):
    lines = turn.splitlines()
    if len(lines) != Z + P * D:
        raise ValueError("Invalid turn line count")
    owners = []
    for row in lines[:Z]:
        value, = _ints(row, 1, "Invalid zone owner")
        if not -1 <= value < P:
            raise ValueError("Invalid zone owner")
        owners.append(value)
    drones = []
    for row in lines[Z:]:
        x, y = _ints(row, 2, "Invalid drone position")
        if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            raise ValueError("Drone outside map")
        drones.append((x, y))
    return tuple(owners), tuple(drones)


def split_input(data):
    lines = data.splitlines()
    if len(lines) < 2:
        raise ValueError("Incomplete input")
    header = _ints(lines[0], 4, "Invalid header")
    Z = header[3]
    if len(lines) < 1 + Z + 1:
        raise ValueError("Incomplete input")
    geometry = "\n".join(lines[:1 + Z]) + "\n"
    turn = "\n".join(lines[1 + Z:]) + "\n"
    P, ID, D, Z, _ = parse_geometry(geometry)
    parse_turn(turn, P, D, Z)
    return geometry, turn


def expected_lines(turn_index, turn, geometry):
    P, ID, D, Z, _ = parse_geometry(geometry)
    parse_turn(turn, P, D, Z)
    return D


def validate_orders(lines, count):
    if len(lines) != count:
        raise ValueError("Wrong drone count")
    for line in lines:
        if not isinstance(line, str) or not ORDER.fullmatch(line):
            raise ValueError("Invalid response syntax")
        x, y = map(int, line.split())
        if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            raise ValueError("Invalid response range")
    return tuple(lines)


def responses(output, count):
    if count != 1 or not output:
        raise ValueError("Variable-arity protocol requires expected_lines or parse_batch for multi-turn output")
    for line in output:
        if not isinstance(line, str) or not ORDER.fullmatch(line):
            raise ValueError("Invalid response syntax")
        x, y = map(int, line.split())
        if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            raise ValueError("Invalid response range")
    return [tuple(output)]


def check_action(lines, turn, geometry):
    P, ID, D, Z, _ = parse_geometry(geometry)
    parse_turn(turn, P, D, Z)
    return validate_orders(lines, D)


def parse_case(case):
    geometry, turn = split_input(case["input"])
    if not isinstance(case["expected"], list):
        raise ValueError("Expected a list of commands")
    return geometry + turn, check_action(case["expected"], turn, geometry)
