"""Deterministic local Game of Drones referee for P=2..4.

Movement model (to be confirmed against live trace logs): positions are
stored internally as IEEE-754 doubles.  A drone moves toward its integer
destination by at most 100 units along the exact unit vector; if the remaining
distance is at most 100 it lands on the destination.  Displayed input/output
coordinates are rounded half-up (Java ``Math.round``).  Zone control uses
inclusive Euclidean distance <= 100 from the internal position.

Zone ownership rule: count each player's drones inside the circle, take the
unique strict maximum; if there is no unique maximum (including all-zero
counts or any tie) ownership is unchanged.  Each player scores one point per
owned zone after every one of the 200 rounds.
"""
from hashlib import sha256
import math
import random

WIDTH, HEIGHT = 4000, 1800
ROUNDS = 200
ZONE_RADIUS = 100
DRONE_SPEED = 100
MIN_PLAYERS, MAX_PLAYERS = 2, 4
MIN_DRONES, MAX_DRONES = 3, 11
MIN_ZONES, MAX_ZONES = 4, 8


def params(seed):
    h = sha256(f"game-of-drones:{int(seed)}".encode()).digest()
    P = (2, 2, 2, 3, 3, 4)[h[0] % 6]
    D = MIN_DRONES + (h[1] % (MAX_DRONES - MIN_DRONES + 1))
    Z = MIN_ZONES + (h[2] % (MAX_ZONES - MIN_ZONES + 1))
    if Z <= P:
        Z = P + 1
    return P, D, Z


def stratum(seed):
    return f"p{params(seed)[0]}"


def layout(seed):
    P, D, Z = params(seed)
    rng = random.Random(f"game-of-drones-layout:{int(seed)}")
    zones = []
    while len(zones) < Z:
        x, y = rng.randrange(120, WIDTH - 120), rng.randrange(120, HEIGHT - 120)
        if all((x - zx) ** 2 + (y - zy) ** 2 >= 350 ** 2 for zx, zy in zones):
            zones.append((x, y))
    starts = []
    while len(starts) < D:
        point = (rng.randrange(WIDTH), rng.randrange(HEIGHT))
        if point not in starts:
            starts.append(point)
    return dict(P=P, D=D, Z=Z, zones=tuple(zones), starts=tuple(starts))


def display(value):
    """Java Math.round semantics for non-negative finite doubles."""
    return int(math.floor(value + 0.5))


class Game:
    def __init__(self, seed):
        spec = layout(seed)
        self.seed = int(seed)
        self.P, self.D, self.Z = spec["P"], spec["D"], spec["Z"]
        self.zones = [list(point) for point in spec["zones"]]
        self.owners = [-1] * self.Z
        self.positions = [[[float(x), float(y)] for x, y in spec["starts"]]
                          for _ in range(self.P)]
        self.scores = [0] * self.P
        self.round = 0

    @classmethod
    def from_observation(cls, P, D, zones, owners, positions, *, scores=None, round_index=0):
        game = object.__new__(cls)
        game.seed = None
        game.P, game.D = P, D
        game.Z = len(zones)
        game.zones = [[int(x), int(y)] for x, y in zones]
        game.owners = [int(x) for x in owners]
        game.positions = [[[float(x), float(y)] for x, y in row] for row in positions]
        game.scores = list(scores) if scores is not None else [0] * P
        game.round = int(round_index)
        return game

    @property
    def done(self):
        return self.round >= ROUNDS

    def geometry(self, seat):
        if not 0 <= seat < self.P:
            raise ValueError("Invalid seat")
        rows = [f"{self.P} {seat} {self.D} {self.Z}"]
        rows.extend(f"{x} {y}" for x, y in self.zones)
        return "\n".join(rows) + "\n"

    def turn_text(self):
        rows = [str(owner) for owner in self.owners]
        for p in range(self.P):
            for x, y in self.positions[p]:
                rows.append(f"{display(x)} {display(y)}")
        return "\n".join(rows) + "\n"

    def request(self, seat):
        turn = self.turn_text()
        return (self.geometry(seat) + turn) if self.round == 0 else turn

    def step(self, orders):
        if self.done:
            raise ValueError("Game already finished")
        if not isinstance(orders, (list, tuple)) or len(orders) != self.P:
            raise ValueError("Wrong player order count")
        parsed = []
        for p in range(self.P):
            row = orders[p]
            if not isinstance(row, (list, tuple)) or len(row) != self.D:
                raise ValueError("Wrong drone order count")
            targets = []
            for item in row:
                if not isinstance(item, (list, tuple)) or len(item) != 2:
                    raise ValueError("Invalid target")
                tx, ty = item
                if type(tx) is not int or type(ty) is not int:
                    raise ValueError("Target coordinates must be integers")
                if not (0 <= tx < WIDTH and 0 <= ty < HEIGHT):
                    raise ValueError("Target outside map")
                targets.append((tx, ty))
            parsed.append(targets)
        for p in range(self.P):
            for d, (tx, ty) in enumerate(parsed[p]):
                x, y = self.positions[p][d]
                dx, dy = tx - x, ty - y
                distance = math.hypot(dx, dy)
                if distance <= DRONE_SPEED:
                    self.positions[p][d] = [float(tx), float(ty)]
                else:
                    scale = DRONE_SPEED / distance
                    self.positions[p][d] = [x + dx * scale, y + dy * scale]
        for z, (zx, zy) in enumerate(self.zones):
            counts = [0] * self.P
            for p in range(self.P):
                for x, y in self.positions[p]:
                    dx, dy = x - zx, y - zy
                    if dx * dx + dy * dy <= ZONE_RADIUS * ZONE_RADIUS + 1e-9:
                        counts[p] += 1
            top = max(counts)
            leaders = [p for p, count in enumerate(counts) if count == top]
            if len(leaders) == 1:
                self.owners[z] = leaders[0]
        for p in range(self.P):
            self.scores[p] += sum(owner == p for owner in self.owners)
        self.round += 1
