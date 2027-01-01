"""Local Wondev Woman referee matching the public contest rules.

Gold defaults: two units per player, PUSH&BUILD, fog of war at Chebyshev
distance 1, scoring on every MOVE onto height 3, sequential turns, 200 rounds.
Map generation is deterministic from a seed and is not claimed to match the
live CodinGame generator.
"""
from collections import deque
import random

DIRS = (
    ("NW", -1, -1), ("N", 0, -1), ("NE", 1, -1),
    ("W", -1, 0), ("E", 1, 0),
    ("SW", -1, 1), ("S", 0, 1), ("SE", 1, 1),
)
DIR = {name: (dx, dy) for name, dx, dy in DIRS}
FINAL_HEIGHT = 4
VIEW_DISTANCE = 1
MAX_ROUNDS = 200
SQUARE = "0 0;1 0;2 0;3 0;4 0;0 1;1 1;2 1;3 1;4 1;0 2;1 2;2 2;3 2;4 2;0 3;1 3;2 3;3 3;4 3;0 4;1 4;2 4;3 4;4 4"
DIAMOND = "3 0;2 1;3 1;4 1;1 2;2 2;3 2;4 2;5 2;0 3;1 3;2 3;3 3;4 3;5 3;6 3;1 4;2 4;3 4;4 4;5 4;2 5;3 5;4 5;3 6"

LEAGUES = {
    "wood": dict(units=1, push=False, fog=False, win_on_max=True),
    "wood2": dict(units=1, push=False, fog=False, win_on_max=False),
    "wood1": dict(units=2, push=True, fog=False, win_on_max=False),
    "gold": dict(units=2, push=True, fog=True, win_on_max=False),
}


def chebyshev(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def neighbor(pos, direction):
    dx, dy = DIR[direction]
    return pos[0] + dx, pos[1] + dy


def valid_push_direction(target, push):
    if len(target) == 2:
        return push in (target, target[0], target[1])
    return target in push


def _cells(spec):
    return [tuple(map(int, part.split())) for part in spec.split(";")]


def _count_islands(cells, size):
    remaining = set(cells)
    total = 0
    while remaining:
        total += 1
        start = remaining.pop()
        fifo = deque([start])
        while fifo:
            x, y = fifo.popleft()
            for _, dx, dy in DIRS:
                nxt = (x + dx, y + dy)
                if nxt in remaining:
                    remaining.remove(nxt)
                    fifo.append(nxt)
    return total


def generate_random_map(rng, size=6):
    coords = set()
    iterations = 0
    cells_needed = 25 + rng.randrange(10)
    islands = 0
    while (len(coords) < cells_needed or islands > 1) and iterations < 1000:
        x, y = rng.randrange(size), rng.randrange(size)
        coords.add((x, y))
        coords.add((size - 1 - x, y))
        islands = _count_islands(coords, size)
        iterations += 1
    return sorted(coords)


def layout(seed, league="gold"):
    if league not in LEAGUES:
        raise ValueError("Unknown league")
    rng = random.Random(int(seed))
    kind = rng.randrange(3)
    if kind == 0:
        cells = _cells(SQUARE)
    elif kind == 1:
        cells = _cells(DIAMOND)
    else:
        cells = generate_random_map(rng)
    size = 1 + max(max(x, y) for x, y in cells)
    occupied = list(cells)
    rng.shuffle(occupied)
    rules = LEAGUES[league]
    units = rules["units"]
    starts = []
    for _ in range(2 * units):
        starts.append(occupied.pop())
    return dict(size=size, cells=tuple(sorted(cells)), starts=tuple(starts),
                league=league, **rules)


class Game:
    def __init__(self, seed, league="gold"):
        spec = layout(seed, league)
        self.seed = int(seed)
        self.league = league
        self.size = spec["size"]
        self.units_per_player = spec["units"]
        self.can_push = spec["push"]
        self.fog = spec["fog"]
        self.win_on_max = spec["win_on_max"]
        self.height = [[None] * self.size for _ in range(self.size)]
        for x, y in spec["cells"]:
            self.height[y][x] = 0
        self.pos = [list(spec["starts"][:self.units_per_player]),
                    list(spec["starts"][self.units_per_player:])]
        self.scores = [0, 0]
        self.dead = [False, False]
        self.won = [False, False]
        self.round = 0
        self.ply = 0
        self.to_move = 0
        self.done = False
        self.history = []

    def inside(self, x, y):
        return 0 <= x < self.size and 0 <= y < self.size

    def cell(self, pos):
        x, y = pos
        if not self.inside(x, y):
            return None
        return self.height[y][x]

    def unit_at(self, pos):
        for seat in (0, 1):
            for index, unit in enumerate(self.pos[seat]):
                if unit == pos:
                    return seat, index
        return None

    def visible(self, observer, target_seat, index):
        if not self.fog or observer == target_seat:
            return True
        target = self.pos[target_seat][index]
        return any(chebyshev(unit, target) <= VIEW_DISTANCE for unit in self.pos[observer])

    def legal_actions(self, seat):
        actions = []
        for index in range(self.units_per_player):
            for move, _, _ in DIRS:
                for place, _, _ in DIRS:
                    if self._try_move(seat, index, move, place) is not None:
                        actions.append(f"MOVE&BUILD {index} {move} {place}")
                    if self.can_push and self._try_push(seat, index, move, place) is not None:
                        actions.append(f"PUSH&BUILD {index} {move} {place}")
        actions.sort()
        return actions

    def _try_move(self, seat, index, move, place):
        origin = self.pos[seat][index]
        target = neighbor(origin, move)
        target_h = self.cell(target)
        if target_h is None or target_h >= FINAL_HEIGHT:
            return None
        if target_h > self.cell(origin) + 1:
            return None
        if self.unit_at(target) is not None:
            return None
        place_at = neighbor(target, place)
        place_h = self.cell(place_at)
        if place_h is None or place_h >= FINAL_HEIGHT:
            return None
        occupant = self.unit_at(place_at)
        place_valid = True
        if occupant is not None and occupant != (seat, index):
            if self.fog and not self.visible(seat, occupant[0], occupant[1]):
                place_valid = False
            else:
                return None
        return dict(kind="MOVE", unit=index, target=target, place=place_at,
                    place_valid=place_valid, score=target_h == FINAL_HEIGHT - 1)

    def _try_push(self, seat, index, move, place):
        if not valid_push_direction(move, place):
            return None
        origin = self.pos[seat][index]
        target = neighbor(origin, move)
        occupant = self.unit_at(target)
        if occupant is None or occupant[0] == seat:
            return None
        push_to = neighbor(target, place)
        to_h = self.cell(push_to)
        from_h = self.cell(target)
        if to_h is None or to_h >= FINAL_HEIGHT or to_h > from_h + 1:
            return None
        blocked = self.unit_at(push_to)
        move_valid = place_valid = True
        if blocked is not None:
            if self.fog and not self.visible(seat, blocked[0], blocked[1]):
                move_valid = place_valid = False
            else:
                return None
        return dict(kind="PUSH", unit=index, pushed=occupant, target=target,
                    push_to=push_to, place_valid=place_valid, move_valid=move_valid)

    def init_text(self):
        return f"{self.size}\n{self.units_per_player}\n"

    def view_text(self, seat):
        lines = []
        for y in range(self.size):
            row = []
            for x in range(self.size):
                height = self.height[y][x]
                row.append("." if height is None else str(height))
            lines.append("".join(row))
        other = 1 - seat
        for index, (x, y) in enumerate(self.pos[seat]):
            lines.append(f"{x} {y}")
        for index, (x, y) in enumerate(self.pos[other]):
            if self.visible(seat, other, index):
                lines.append(f"{x} {y}")
            else:
                lines.append("-1 -1")
        legal = self.legal_actions(seat)
        lines.append(str(len(legal)))
        lines.extend(legal)
        return "\n".join(lines) + "\n"

    def request(self, seat, *, first=False):
        view = self.view_text(seat)
        return self.init_text() + view if first else view

    def apply(self, seat, command):
        if self.done or seat != self.to_move or self.dead[seat]:
            raise ValueError("Out of turn")
        text = command.strip()
        if text.upper().startswith("ACCEPT-DEFEAT"):
            self.dead[seat] = True
            self.done = True
            return
        parts = text.split()
        if len(parts) < 4:
            self.dead[seat] = True
            self.done = True
            raise ValueError("Invalid command")
        kind, index_s, move, place = parts[0].upper(), parts[1], parts[2].upper(), parts[3].upper()
        try:
            index = int(index_s)
        except ValueError as exc:
            self.dead[seat] = True
            self.done = True
            raise ValueError("Invalid unit") from exc
        if not 0 <= index < self.units_per_player or move not in DIR or place not in DIR:
            self.dead[seat] = True
            self.done = True
            raise ValueError("Invalid command")
        if kind == "MOVE&BUILD":
            result = self._try_move(seat, index, move, place)
        elif kind == "PUSH&BUILD" and self.can_push:
            result = self._try_push(seat, index, move, place)
        else:
            result = None
        if result is None:
            self.dead[seat] = True
            self.done = True
            raise ValueError("Illegal action")
        if result["kind"] == "MOVE":
            self.pos[seat][index] = result["target"]
            if result["place_valid"]:
                x, y = result["place"]
                self.height[y][x] += 1
            if result["score"]:
                self.scores[seat] += 1
                if self.win_on_max:
                    self.won[seat] = True
        else:
            if result["move_valid"]:
                pseat, pindex = result["pushed"]
                self.pos[pseat][pindex] = result["push_to"]
            if result["place_valid"]:
                x, y = result["target"]
                self.height[y][x] += 1
        self.history.append((seat, text))
        self._after_action()

    def _after_action(self):
        self.ply += 1
        if self.win_on_max and (any(self.won) or any(self.dead)):
            self.done = True
            return
        if all(self.dead):
            self.done = True
            return
        nxt = 1 - self.to_move
        if self.dead[nxt] and not self.dead[self.to_move]:
            if self.scores[self.to_move] > self.scores[nxt]:
                self.done = True
                return
        elif self.dead[self.to_move] and not self.dead[nxt]:
            if self.scores[nxt] > self.scores[self.to_move]:
                self.done = True
                return
        self.to_move = nxt
        if self.to_move == 0:
            self.round += 1
            if self.round >= MAX_ROUNDS:
                self.done = True
                return
        if not self.legal_actions(self.to_move):
            if not self.legal_actions(1 - self.to_move):
                self.done = True
                return
            self.to_move = 1 - self.to_move
            if self.to_move == 0:
                self.round += 1
                if self.round >= MAX_ROUNDS:
                    self.done = True

    def parse_view(self, seat):
        from ..contracts import parse_turn
        return parse_turn(self.view_text(seat), self.size, self.units_per_player)

    def result_scores(self):
        scores = list(self.scores)
        if self.win_on_max:
            for seat in (0, 1):
                if self.won[seat]:
                    scores[seat] = 1
                elif self.dead[seat]:
                    scores[seat] = 0
        return scores
