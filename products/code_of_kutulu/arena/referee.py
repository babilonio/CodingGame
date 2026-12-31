"""Live-confirmed 4-player Wood 3 referee for Code of Kutulu.

The 2026-12-31 optionless discovery trace (game 957558972, signed 64-bit
seed option) confirmed:
- turn 0 has no wanderers; spawn waves occur at the end of turns 0, 5, 10, ...
  (5-turn cadence for Wood 3) at every spawn point tied for maximum minimum
  Manhattan distance to the start-of-turn alive explorers;
- spawning minions appear with countdown 2, 1 then become wandering with the
  full wandererLifeTime; life timers count down each turn;
- explorers move first, then wanderers choose the nearest alive explorer by
  shortest-path distance and step along BFS path; target display is -1 when a
  target dies or a minion has just converted;
- BFS direction priority is not fixed in live play: across three diagnostic
  traces the same position/target chose different shortest-path branches; local
  deterministic games use up, right, down, left while replay parity accepts and
  follows the live shortest-path choice;
- spooks resolve after both sides move and hit every explorer on the cell;
- passive sanity decay uses post-movement grouping positions and resolves after
  spooks; the game continues until every explorer is eliminated, with score
  equal to the zero-based elimination turn.

Residual assumptions requiring future live traces: exact target tie-breaking
among equal-distance explorers (live trace appears tie-tolerant), spawn cadence
for other leagues, explorer multi-step MOVE tie-breaking (probe exercised only
adjacent legal moves and invalid targets), and ranking tie resolution.
"""
from array import array
from collections import deque, namedtuple
from dataclasses import dataclass
import random
from functools import lru_cache

DIRS = ((0, -1), (1, 0), (0, 1), (-1, 0))  # up, right, down, left
WOOD3 = (3, 1, 3, 40)
SPAWN_PERIOD = 5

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


@lru_cache(maxsize=32)
def _build_tables(key):
    width, height, rows = key
    n = width * height
    nbrs = _neighbors(width, height, rows)
    walk = [rows[y][x] != "#" for y in range(height) for x in range(width)]
    steps = []
    dists = []
    for target in range(n):
        step_row = array("h", [-1]) * n
        dist_row = array("h", [-1]) * n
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
            for i, value in enumerate(dist):
                dist_row[i] = value
            for start in range(n):
                if dist[start] > 0:
                    for nxt in nbrs[start]:
                        if dist[nxt] == dist[start] - 1:
                            step_row[start] = nxt
                            break
        steps.append(step_row)
        dists.append(dist_row)
    return tuple(steps), tuple(dists), tuple(nbrs), tuple(walk)


def tables_for_rows(rows):
    return _build_tables((len(rows[0]), len(rows), tuple(rows)))


@lru_cache(maxsize=32)
def _layout_tables(seed):
    info = layout(seed)
    return tables_for_rows(info.rows), info


def step_table(seed):
    return _layout_tables(seed)[0][0]


def _manhattan(ax, ay, bx, by):
    return abs(ax - bx) + abs(ay - by)


class Game:
    def __init__(self, seed=None, params=WOOD3, *, rows=None, starts=None, width=None, height=None,
                 next_id=1000):
        self.seed = seed
        if seed is not None:
            (tables, info) = _layout_tables(seed)
            self.info = info
            self.width = info.width
            self.height = info.height
            self.grid = info.rows
            self.spawns = info.spawns
            start_list = [(10 + seat, x, y, 250) for seat, (x, y) in enumerate(info.starts)]
        else:
            if rows is None:
                raise ValueError("rows required without seed")
            self.info = None
            self.grid = tuple(rows)
            self.width = len(self.grid[0]) if width is None else width
            self.height = len(self.grid) if height is None else height
            self.spawns = tuple((x, y) for y, row in enumerate(self.grid)
                                for x, cell in enumerate(row) if cell == "w")
            tables = tables_for_rows(self.grid)
            if starts is None:
                raise ValueError("starts required without seed")
            start_list = list(starts)
        self.steps, self.dists, self.nbrs, self.walk = tables
        self.params = tuple(params)
        self.lonely, self.group, self.spawn_time, self.life_time = self.params
        self.geometry = (f"{self.width}\n{self.height}\n" + "\n".join(self.grid) +
                         "\n" + " ".join(map(str, self.params)) + "\n")
        self.turn = 0
        self.finished = False
        self.explorers = [
            Explorer(seat, eid, x, y, sanity)
            for seat, (eid, x, y, sanity) in enumerate(start_list)
        ]
        self.wanderers = []
        self.next_id = next_id

    def _alive(self):
        return [e for e in self.explorers if e.alive]

    def _cell(self, x, y):
        return y * self.width + x

    def _alive_target(self, w):
        if w.target == -1:
            return None
        for explorer in self.explorers:
            if explorer.alive and explorer.id == w.target:
                return explorer
        return None

    def _spawn_wave(self, start_positions):
        if not self.spawns:
            return
        if not start_positions:
            return
        best_distance = -1
        chosen = []
        for sx, sy in self.spawns:
            distance = min(_manhattan(sx, sy, x, y) for x, y in start_positions)
            if distance > best_distance:
                best_distance = distance
                chosen = [(sx, sy)]
            elif distance == best_distance:
                chosen.append((sx, sy))
        initial_timer = max(0, self.spawn_time - 1)
        for sx, sy in chosen:
            self.wanderers.append(Wanderer(self.next_id, sx, sy,
                                           initial_timer, 0, -1))
            self.next_id += 1

    def _entity_lines(self, seat):
        own = self.explorers[seat]
        if not own.alive:
            raise ValueError("Dead seat has no view")
        lines = [f"EXPLORER {own.id} {own.x} {own.y} {own.sanity} 2 3"]
        for e in self.explorers:
            if e.seat != seat and e.alive:
                lines.append(f"EXPLORER {e.id} {e.x} {e.y} {e.sanity} 2 3")
        for w in sorted(self.wanderers, key=lambda item: item.id):
            target = -1
            if w.state == 1 and self._alive_target(w) is not None:
                target = w.target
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
            target = -1
            if w.state == 1 and self._alive_target(w) is not None:
                target = w.target
            wanderers.append((w.id, w.x, w.y, w.timer, w.state, target))
        return View(self.width, self.height, self.grid, self.params, own_tuple,
                    others, tuple(wanderers), self.spawns)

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

    def wanderer_targets_and_steps(self, w):
        """Return nearest-alive target set and allowed shortest-path cells."""
        wcell = self._cell(w.x, w.y)
        alive = [e for e in self.explorers if e.alive]
        distances = []
        for e in alive:
            distance = self.dists[self._cell(e.x, e.y)][wcell]
            distances.append((65535 if distance < 0 else distance, e))
        if not distances:
            return [], set()
        best_distance = min(item[0] for item in distances)
        nearest = [e for distance, e in distances if distance == best_distance]
        allowed = set()
        for target_e in nearest:
            dest = self._cell(target_e.x, target_e.y)
            distance = self.dists[dest][wcell]
            if distance <= 0:
                allowed.add((w.x, w.y))
                continue
            for nb in self.nbrs[wcell]:
                if self.dists[dest][nb] == distance - 1:
                    allowed.add((nb % self.width, nb // self.width))
        return nearest, allowed

    def step(self, actions, *, wanderer_policy=None):
        if self.finished:
            raise ValueError("Game already finished")
        alive_start = self._alive()
        start_positions = [(e.x, e.y) for e in alive_start]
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
            if self.walk[self._cell(tx, ty)] is False:
                continue
            start = old_positions[seat][1] * self.width + old_positions[seat][0]
            dest = ty * self.width + tx
            nxt = self.steps[dest][start]
            if nxt >= 0 and nxt != start:
                new_positions[seat] = (nxt % self.width, nxt // self.width)
        for seat, e in enumerate(self.explorers):
            if e.alive:
                e.x, e.y = new_positions[seat]
        # 2. Wanderer movement: nearest alive explorer by shortest-path
        # distance after explorer movement. Live tie choices are arbitrary
        # shortest-path branches; local deterministic games use direction
        # priority up, right, down, left and lowest explorer id.
        spooked = [0, 0, 0, 0]
        removed = set()
        for w in self.wanderers:
            if w.state != 1:
                continue
            wcell = self._cell(w.x, w.y)
            nearest, allowed = self.wanderer_targets_and_steps(w)
            if not nearest:
                continue
            if wanderer_policy is not None:
                chosen = wanderer_policy(self, w, nearest, allowed)
                if chosen not in allowed:
                    raise ValueError(f"Wanderer {w.id} non-shortest choice {chosen}")
                chosen_target = None
                for target_e in nearest:
                    dest = self._cell(target_e.x, target_e.y)
                    old_distance = self.dists[dest][wcell]
                    new_distance = self.dists[dest][self._cell(*chosen)]
                    if (old_distance <= 0 and chosen == (w.x, w.y)) or (
                            old_distance > 0 and new_distance == old_distance - 1):
                        if chosen_target is None or target_e.id < chosen_target.id:
                            chosen_target = target_e
                w.target = (chosen_target or nearest[0]).id
                w.x, w.y = chosen
            else:
                target_e = min(nearest, key=lambda e: e.id)
                w.target = target_e.id
                nxt = self.steps[self._cell(target_e.x, target_e.y)][wcell]
                if nxt >= 0:
                    w.x, w.y = nxt % self.width, nxt // self.width
        # 3. Spook resolution: every explorer on a wandering wanderer's cell.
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
                removed.add(w.id)
        if removed:
            self.wanderers = [w for w in self.wanderers if w.id not in removed]
        # 4. Timers, conversions and spawn wave.
        expired = set()
        for w in self.wanderers:
            w.timer -= 1
            if w.state == 0 and w.timer <= 0:
                w.state = 1
                w.timer = self.life_time
                w.target = -1
            elif w.state == 1 and w.timer <= 0:
                expired.add(w.id)
        if expired:
            self.wanderers = [w for w in self.wanderers if w.id not in expired]
        if self.turn % SPAWN_PERIOD == 0:
            self._spawn_wave(start_positions)
        # 5. Passive sanity decay on post-movement positions.
        alive_now = self._alive()
        for e in alive_now:
            grouped = any(o is not e and
                          _manhattan(o.x, o.y, e.x, e.y) <= 2 for o in alive_now)
            loss = (self.group if grouped else self.lonely) + 20 * spooked[e.seat]
            e.sanity -= loss
        for e in self.explorers:
            if e.alive and e.sanity <= 0:
                e.alive = False
                e.death_turn = self.turn
        # Live score is the zero-based index of the last turn acted.
        for e in alive_start:
            e.survival = self.turn
        self.turn += 1
        # Probe 957558972: after one explorer remains, that survivor takes one
        # final turn and the game ends (a hidden turn cap cannot be excluded
        # from a single trace).
        if not any(e.alive for e in self.explorers) or len(alive_start) == 1:
            self.finished = True
        return self.finished

    def scores(self):
        return [e.survival for e in self.explorers]

    def ranking(self):
        return sorted(range(4), key=lambda seat: (-self.explorers[seat].survival,
                                                   self.explorers[seat].id))
