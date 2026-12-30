"""Continuous four-body referee. Coordinates are complex numbers in screen space."""
from dataclasses import dataclass
from itertools import combinations
from math import atan2, cos, degrees, floor, pi, sin, sqrt
from random import Random


def dot(a, b):
    return a.real*b.real + a.imag*b.imag


def nearest(z):
    return complex(floor(z.real+.5), floor(z.imag+.5))


def coordinates(z):
    return f"{int(z.real)} {int(z.imag)}"


def track(seed):
    """Independent layouts, stratified by count. Explicit map overrides server RNG."""
    rng = Random(seed)
    points = []
    while len(points) < 3 + seed % 4:
        point = complex(rng.randint(900, 15100), rng.randint(900, 8100))
        if all(abs(point-p) >= 2400 for p in points):
            points.append(point)
    return points


def options(seed):
    return f"seed={seed}\npod_timeout=100\nmap={' '.join(map(coordinates, track(seed)))}\npod_per_player=2"


@dataclass
class Pod:
    pos: complex
    v: complex = 0j
    angle: float = 0.
    passed: int = 0
    shield: int = 0

    def accelerate(self, target, power, first):
        if power == "SHIELD":
            self.shield = 4
        d = target - self.pos
        if d == 0:
            return
        bearing = atan2(d.imag, d.real)
        delta = (bearing - self.angle + pi) % (2*pi) - pi
        if first or abs(delta) <= pi/10:
            self.angle = bearing
        else:
            self.angle += pi/10 if delta > 0 else -pi/10
        if not self.shield:
            self.v += complex(cos(self.angle), sin(self.angle))*power


def contact(a, b):
    r, v = b.pos-a.pos, b.v-a.v
    gap = dot(r, r) - 800**2
    if gap <= 0:
        return 0.
    approach = -dot(r, v)
    disc = approach**2 - dot(v, v)*gap
    if approach <= 0 or disc < 0:
        return 2.
    return (approach - sqrt(disc))/dot(v, v)


def rebound(a, b):
    delta = b.pos-a.pos
    dist = abs(delta)
    n = delta/dist if dist else 1+0j
    ia, ib = (.1 if p.shield == 4 else 1 for p in (a, b))
    half = dot(a.v-b.v, n)/(ia+ib)
    impulse = (half + max(120, half))*n
    a.v -= ia*impulse
    b.v += ib*impulse
    if dist <= 800.000001:
        correction = n*((800-dist)*.5 + 1e-5)
        a.pos -= correction
        b.pos += correction


def crossing(start, end, cp):
    """First entrance fraction, excluding a mere tangent."""
    d, q = end-start, cp-start
    c = dot(q, q)-600**2
    if c < 0:
        return 0.
    f, speed2 = dot(q, d), dot(d, d)
    disc = f*f-speed2*c
    if f > 0 and disc > 0:
        t = (f-sqrt(disc))/speed2
        if t < 1:
            return t
    return None


class Race:
    def __init__(self, points, laps=3, max_thrust=100):
        self.points, self.laps, self.max_thrust = points, laps, max_thrust
        d = points[1]-points[0]
        self.pods = [Pod(nearest(points[0] - 1j*d/abs(d)*offset))
                     for offset in (500, -500, 1500, -1500)]
        self.boost = [True, True]
        self.timeout = [100, 100]
        self.turn = 0
        self.scores = None
        self.collisions = 0

    def request(self, seat):
        n = len(self.points)
        data = "" if self.turn else f"{self.laps}\n{n}\n" + "".join(
            coordinates(cp)+"\n" for cp in self.points)
        for i in range(4):
            p = self.pods[i ^ (2*seat)]
            angle = floor(degrees(p.angle)+.5) % 360 if self.turn else -1
            data += f"{coordinates(p.pos)} {coordinates(p.v)} {angle} {(p.passed+1)%n}\n"
        return data

    def step(self, commands):
        if self.scores is not None or len(commands) != 4:
            raise ValueError("Invalid turn")
        self.timeout = [t-1 for t in self.timeout]
        for i, (p, cmd) in enumerate(zip(self.pods, commands)):
            x, y, power, *_ = cmd.split()
            if power == "BOOST":
                power = 650 if self.boost[i//2] else self.max_thrust
                self.boost[i//2] = False
            elif power != "SHIELD":
                power = int(power)
                if not 0 <= power <= self.max_thrust:
                    raise ValueError("Illegal thrust")
            p.accelerate(complex(int(x), int(y)), power, self.turn == 0)
        self.turn += 1
        left = 1.
        finish = [2., 2.]
        for _ in range(128):
            dt, hit = left, None
            for i, j in combinations(range(4), 2):
                t = contact(self.pods[i], self.pods[j])
                if t <= dt and (hit is None or t < dt):
                    dt, hit = t, (i, j)
            starts = [p.pos for p in self.pods]
            for p in self.pods:
                p.pos += p.v*dt
            if hit:
                rebound(*(self.pods[i] for i in hit))
                self.collisions += 1
            for i, p in enumerate(self.pods):
                if dt == left:
                    p.pos = nearest(p.pos)
                    p.v = complex(int(.85*p.v.real), int(.85*p.v.imag))
                    p.shield = max(0, p.shield-1)
                n = len(self.points)
                t = crossing(starts[i], p.pos, self.points[(1+p.passed) % n])
                if t is not None:
                    p.passed += 1
                    self.timeout[i//2] = 100
                    if p.passed == n*self.laps:
                        finish[i//2] = min(finish[i//2], 1-left + dt*t)
            left -= dt
            if left <= 0:
                break
        else:
            raise ArithmeticError("Collision cascade did not converge")
        if min(finish) <= 1:
            self.scores = [int(f <= min(finish)) for f in finish]
        elif min(self.timeout) <= 0:
            self.scores = [int(t > 0) for t in self.timeout]
        return self.scores
