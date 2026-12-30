"""Gold raw protocol. Targets can be outside the track."""
import re

LINES = 2


def split_input(data):
    lines = data.splitlines()
    if len(lines) < 8:
        raise ValueError("Incomplete race")
    laps, n = map(int, lines[:2])
    if laps < 1 or not 2 <= n <= 8 or len(lines) != n + 6:
        raise ValueError("Bad track header")
    points = [tuple(map(int, row.split())) for row in lines[2:n+2]]
    if any(len(p) != 2 for p in points) or len(set(points)) != n:
        raise ValueError("Invalid checkpoints")
    for row in lines[-4:]:
        x, y, vx, vy, angle, cp = map(int, row.split())
        if not (0 <= cp < n and -1 <= angle <= 360):
            raise ValueError("Bad heading or checkpoint")
    return "\n".join(lines[:-4]) + "\n", "\n".join(lines[-4:]) + "\n"


def responses(output, count):
    if len(output) != LINES * count:
        raise ValueError("Invalid response count")
    for line in output:
        if not re.fullmatch(r"-?[0-9]+ -?[0-9]+ (?:[0-9]+|SHIELD|BOOST)", line):
            raise ValueError("Invalid response syntax")
        x, y, power = line.split()
        if any(not -(2**31) <= int(z) < 2**31 for z in (x, y)) or (power.isdigit() and int(power) > 100):
            raise ValueError("Invalid response range")
    return [tuple(output[i:i+LINES]) for i in range(0, len(output), LINES)]


def check_action(lines, turn, geometry):
    split_input(geometry + turn)
    return responses(lines, 1)[0]


def parse_case(case):
    geometry, turn = split_input(case["input"])
    if not isinstance(case["expected"], list):
        raise ValueError("Expected commands")
    return geometry + turn, check_action(case["expected"], turn, geometry)
