"""Faithful 4-player Wood 3 local referee for Code of Kutulu.

Unconfirmed live assumptions (to be checked against one live trace):
- shortest-path tie-breaking uses direction priority up, left, right, down;
- the first wanderer begins spawning on turn 0 with timer wandererSpawnTime and
  the next spawner appears when the previous one becomes wandering;
- explorers move, then wanderers move toward the nearest explorer by Manhattan
  distance, then spooks, timers, and passive sanity decay resolve in that order;
- a wandering wanderer spooks every explorer on its cell and disappears;
- ties in survival turns are draws with no identifier tie-break.
"""
from array import array
from collections import deque, namedtuple
from dataclasses import dataclass
import random
from functools import lru_cache

from ..contracts import LINES  # noqa: F401  (protocol is one line)

DIRS = ((0, -1), (-1, 0), (1, 0), (0, 1))
WOOD3 = (3, 1, 3, 40)

View = namedtuple("View", "width height grid params own others wanderers spawns")


@dataclass(frozen=True)
class Layout:
    seed: int
    width: int
    height: int
    rows: tuple
    params: tuple
    stratum: str
    spawns: tuple
    starts: tuple


@dataclass
class Explorer:
    seat: int
    id: int
    x: int
    y: int
    sanity: int = 250
    alive: bool = True
    spooks: int = 0
    survival: int = 0
    death_turn: int = None


@dataclass
class Wanderer:
    id: int
    x: int
    y: int
    timer: int
    state: int  # 0 spawning, 1 wandering
    target: int = -1


def stratum(seed):
    return "dense" if (seed >> 2) & 1 else "open"


def _neighbors(width, height, rows):
    n = width * height
    nbrs = [[] for _ in range(n)]
    for y in range(height):
        for x in range(width):
            if rows[y][x] == "#":
                continue
            base = y * width + x
            for dx, dy in DIRS:
                nx, ny = x + dx, y + dy
                if 0 <= nx < width and 0 <= ny < height and rows[ny][nx] != "#":
                    nbrs[base].append(ny * width + nx)
    return nbrs


def _connected(width, height, rows, nbrs):
    cells = [y * width + x for y in range(height) for x in range(width) if rows[y][x] != "#"]
    if len(cells) < 8:
        return False
    seen = {cells[0]}
    queue = deque([cells[0]])
    while queue:
        cell = queue.popleft()
        for nxt in nbrs[cell]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return len(seen) == len(cells)


@lru_cache(maxsize=64)
def layout(seed):
    rng = random.Random(seed)
    width = rng.randint(10, 24)
    height = rng.randint(10, 20)
    prob = 0.26 if stratum(seed) == "dense" else 0.12
    rows = None
    for attempt in range(200):
        candidate = [["#" if rng.random() < prob else "." for _ in range(width)]
                     for _ in range(height)]
        nbrs = _neighbors(width, height, candidate)
        if _connected(width, height, candidate, nbrs):
            rows = candidate
            break
        if attempt % 40 == 39:
            prob *= 0.7
    if rows is None:
        rows = [["." for _ in range(width)] for _ in range(height)]
    cells = [(x, y) for y in range(height) for x in range(width) if rows[y][x] != "#"]
    spawn_count = rng.randint(0, min(8, len(cells)))
    for x, y in rng.sample(cells, spawn_count):
        rows[y][x] = "w"
    spawns = tuple((x, y) for y in range(height) for x in range(width) if rows[y][x] == "w")
    pool = [(x, y) for x, y in cells if rows[y][x] != "w"]
    if len(pool) < 4:
        pool = list(cells)
    rng.shuffle(pool)
    starts = tuple(pool[:4])
    return Layout(
        seed=seed,
        width=width,
        height=height,
        rows=tuple("".join(row) for row in rows),
        params=WOOD3,
        stratum=stratum(seed),
        spawns=spawns,
        starts=starts,
    )


@lru_cache(maxsize=16)
def step_table(seed):
    info = layout(seed)
    width, height, rows = info.width, info.height, info.rows
    n = width * height
    nbrs = _neighbors(width, height, rows)
    walk = [rows[y][x] != "#" for y in range(height) for x in range(width)]
    table = []
    for target in range(n):
        row = array("h", [-1]) * n
        if walk[target]:
            dist = [-1] * n
            dist[target] = 0
            queue = deque([target])
            while queue:
                cell = queue.popleft()
                for nxt in nbrs[cell]:
                    if dist[nxt] < 0:
                        dist[nxt] = dist[cell] + 1
                        queue.append(nxt)
            for start in range(n):
                if dist[start] > 0:
                    for nxt in nbrs[start]:
                        if dist[nxt] == dist[start] - 1:
                            row[start] = nxt
                            break
        table.append(row)
    return tuple(table)


def _manhattan(ax, ay, bx, by):
    return abs(ax - bx) + abs(ay - by)


class Game:
    def __init__(self, seed, params=WOOD3):
        self.seed = seed
        self.info = layout(seed)
        self.width = self.info.width
        self.height = self.info.height
        self.grid = self.info.rows
        self.params = tuple(params)
        self.lonely, self.group, self.spawn_time, self.life_time = self.params
        self.geometry = (f"{self.width}\n{self.height}\n" + "\n".join(self.grid) +
                         "\n" + " ".join(map(str, self.params)) + "\n")
        self.turn = 0
        self.finished = False
        self.explorers = [
            Explorer(seat, 10 + seat, self.info.starts[seat][0], self.info.starts[seat][1])
            for seat in range(4)
        ]
        self.wanderers = []
        self.next_id = 1000
        self._table = step_table(seed)
        if self.info.spawns:
            self._spawn_wanderer()

    def _alive(self):
        return [e for e in self.explorers if e.alive]

    def _spawn_wanderer(self):
        if not self.info.spawns:
            return
        alive = self._alive()
        best = None
        best_distance = -1
        for sx, sy in self.info.spawns:
            distance = min((_manhattan(sx, sy, e.x, e.y) for e in alive), default=0)
            if distance > best_distance:
                best_distance = distance
                best = (sx, sy)
        if best is None:
            return
        self.wanderers.append(Wanderer(self.next_id, best[0], best[1],
                                       self.spawn_time, 0, -1))
        self.next_id += 1

    def _nearest_alive(self, x, y):
        best = None
        best_distance = 10 ** 9
        for e in self._alive():
            distance = abs(e.x - x) + abs(e.y - y)
            if distance < best_distance:
                best_distance = distance
                best = e
        return best

    def _entity_lines(self, seat):
        own = self.explorers[seat]
        if not own.alive:
            raise ValueError("Dead seat has no view")
        lines = [f"EXPLORER {own.id} {own.x} {own.y} {own.sanity} 0 0"]
        for e in self.explorers:
            if e.seat != seat and e.alive:
                lines.append(f"EXPLORER {e.id} {e.x} {e.y} {e.sanity} 0 0")
        for w in sorted(self.wanderers, key=lambda item: item.id):
            target = -1
            if w.state == 1:
                target = self._nearest_alive(w.x, w.y).id
                w.target = target
            lines.append(f"WANDERER {w.id} {w.x} {w.y} {w.timer} {w.state} {target}")
        return lines

    def turn_text(self, seat):
        lines = self._entity_lines(seat)
        return str(len(lines)) + "\n" + "\n".join(lines) + "\n"

    def request_text(self, seat, initial=False):
        body = self.turn_text(seat)
        return self.geometry + body if initial else body

    def view(self, seat):
        own = self.explorers[seat]
        own_tuple = (own.id, own.x, own.y, own.sanity)
        others = tuple((e.id, e.x, e.y, e.sanity)
                       for e in self.explorers if e.seat != seat and e.alive)
        wanderers = []
        for w in sorted(self.wanderers, key=lambda item: item.id):
            if w.state == 1:
                target = self._nearest_alive(w.x, w.y).id
                w.target = target
            else:
                target = -1
            wanderers.append((w.id, w.x, w.y, w.timer, w.state, target))
        return View(self.width, self.height, self.grid, self.params, own_tuple,
                    others, tuple(wanderers), self.info.spawns)

    @staticmethod
    def parse_action(action):
        parts = action.strip().split()
        if not parts:
            raise ValueError("Invalid action")
        if parts[0] == "WAIT":
            return None
        if parts[0] == "MOVE" and len(parts) >= 3:
            try:
                return int(parts[1]), int(parts[2])
            except ValueError as exc:
                raise ValueError("Invalid MOVE target") from exc
        raise ValueError("Invalid action")

    def step(self, actions):
        if self.finished:
            raise ValueError("Game already finished")
        # 1. Simultaneous explorer movement.
        old_positions = [(e.x, e.y) for e in self.explorers]
        new_positions = list(old_positions)
        for seat, e in enumerate(self.explorers):
            if not e.alive:
                continue
            action = actions.get(seat) if isinstance(actions, dict) else actions[seat]
            target = self.parse_action(action)
            if target is None:
                continue
            tx, ty = target
            if not (0 <= tx < self.width and 0 <= ty < self.height):
                continue
            start = old_positions[seat][1] * self.width + old_positions[seat][0]
            dest = ty * self.width + tx
            nxt = self._table[dest][start]
            if nxt >= 0:
                new_positions[seat] = (nxt % self.width, nxt // self.width)
        for seat, e in enumerate(self.explorers):
            if e.alive:
                e.x, e.y = new_positions[seat]
        # 2. Wanderer movement toward nearest alive explorer.
        spooked = [0, 0, 0, 0]
        removed = set()
        positions = {e.id: (e.x, e.y) for e in self.explorers if e.alive}
        for w in self.wanderers:
            if w.state != 1:
                continue
            target_e = self._nearest_alive(w.x, w.y)
            if target_e is None:
                continue
            w.target = target_e.id
            start = w.y * self.width + w.x
            dest = target_e.y * self.width + target_e.x
            nxt = self._table[dest][start]
            if nxt >= 0:
                w.x, w.y = nxt % self.width, nxt // self.width
        # 3. Spook resolution on shared cells.
        for w in self.wanderers:
            if w.state != 1:
                continue
            hit = False
            for e in self.explorers:
                if e.alive and e.x == w.x and e.y == w.y:
                    spooked[e.seat] += 1
                    e.spooks += 1
                    hit = True
            if hit:
                removed.add(id(w))
        self.wanderers = [w for w in self.wanderers if id(w) not in removed]
        # 4. Timers, conversions, and next spawn wave.
        for w in self.wanderers:
            w.timer -= 1
        converted = []
        for w in self.wanderers:
            if w.state == 0 and w.timer <= 0:
                w.state = 1
                w.timer = self.life_time
            elif w.state == 1 and w.timer <= 0:
                converted.append(id(w))
        self.wanderers = [w for w in self.wanderers if id(w) not in converted]
        if self.info.spawns and not any(w.state == 0 for w in self.wanderers):
            self._spawn_wanderer()
        # 5. Passive sanity decay and elimination.
        alive_before = [e for e in self.explorers if e.alive]
        for e in alive_before:
            grouped = any(o is not e and
                          _manhattan(o.x, o.y, e.x, e.y) <= 2 for o in alive_before)
            loss = self.group if grouped else self.lonely
            loss += 20 * spooked[e.seat]
            e.sanity -= loss
        for e in self.explorers:
            if e.alive and e.sanity <= 0:
                e.alive = False
                e.death_turn = self.turn
            elif e.alive:
                e.survival += 1
        self.turn += 1
        if sum(1 for e in self.explorers if e.alive) <= 1:
            self.finished = True
        return self.finished

    def scores(self):
        return [e.survival for e in self.explorers]
