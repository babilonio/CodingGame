"""One-lane VERY_EASY rules. Java engine revision in arena/README.md."""
from dataclasses import dataclass, field
import re

# base ID -> (cost, attack, defense). No keywords or triggered effects in Wood 3.
POOL = {
    3: (1, 2, 2), 4: (2, 1, 5), 5: (2, 4, 1), 6: (2, 3, 2),
    8: (2, 2, 3), 9: (3, 3, 4), 11: (3, 5, 2), 12: (3, 2, 5),
    14: (4, 9, 1), 15: (4, 4, 5), 16: (4, 6, 2), 17: (4, 4, 5),
    18: (4, 7, 4), 19: (5, 5, 6), 20: (5, 8, 2), 21: (5, 6, 5),
    22: (6, 7, 5), 23: (7, 8, 8), 56: (4, 2, 7), 57: (4, 1, 8),
    60: (7, 4, 8), 61: (9, 10, 10), 109: (5, 5, 6),
}


class Random48:
    def __init__(self, seed):
        self.state = (seed ^ 0x5DEECE66D) & ((1 << 48) - 1)

    def bits(self, n):
        self.state = (self.state * 0x5DEECE66D + 11) & ((1 << 48) - 1)
        return self.state >> (48 - n)

    def next_long(self):
        def signed32():
            return (self.bits(32) ^ (1 << 31)) - (1 << 31)
        return ((signed32() << 32) + signed32() + (1 << 63)) % (1 << 64) - (1 << 63)

    def index(self, n):
        if not n & (n - 1):
            return n * self.bits(31) >> 31
        while True:
            x = self.bits(31)
            if x - x % n + n - 1 < 1 << 31:
                return x % n

    def shuffle(self, cards):
        for i in range(len(cards), 1, -1):
            j = self.index(i)
            cards[i - 1], cards[j] = cards[j], cards[i - 1]


def streams(seed):
    rng = Random48(seed)
    return tuple(rng.next_long() for _ in range(3))


def offers(draft_seed):
    rng = Random48(draft_seed)

    def sample(pool, count):
        result = []
        while len(result) < count:
            value = pool[rng.index(len(pool))]
            if value not in result:
                result.append(value)
        return tuple(result)

    shuffled = sample(tuple(POOL), len(POOL))
    return tuple(sample(shuffled, 3) for _ in range(30))


@dataclass
class Card:
    number: int
    id: int
    cost: int
    attack: int
    defense: int
    ready: bool = False

    def line(self, location):
        return (f"{self.number} {self.id} {location} 0 {self.cost} {self.attack} "
                f"{self.defense} ------ 0 0 0")


def card(number, uid=-1):
    return Card(number, uid, *POOL[number])


@dataclass
class Side:
    deck: list = field(default_factory=list)
    hand: dict = field(default_factory=dict)
    board: dict = field(default_factory=dict)
    actions: list = field(default_factory=list)
    health: int = 30
    mana: int = 0
    maximum: int = 0
    bonus: bool = False
    rune: int = 25
    draws: int = 1
    shown: int = 1

    def header(self):
        return f"{self.health} {self.maximum} {len(self.deck)} {self.rune} {self.shown}"

    def draw(self, count, turn):
        for _ in range(count):
            if not self.deck or turn >= 50:
                self.health = self.rune
                self.rune = max(0, self.rune - 5)
            elif len(self.hand) == 8:
                break
            else:
                c = self.deck.pop(0)
                self.hand[c.id] = c

    def begin(self, turn):
        self.actions.clear()
        self.maximum = min(12 + self.bonus, self.maximum + 1)
        if self.bonus and self.mana == 0:
            self.bonus = False
            self.maximum -= 1
        self.mana = self.maximum
        for c in self.board.values():
            c.ready = True
        self.draw(self.draws, turn)
        self.shown, self.draws = self.draws, 1

    def damage(self, amount):
        self.health -= amount
        while self.rune and self.health <= self.rune:
            self.rune -= 5
            self.draws += 1

    def apply(self, enemy, command):
        op, *args = command
        if op == "PASS":
            return True
        uid = args[0]
        if op == "SUMMON":
            c = self.hand.get(uid)
            if not c or len(self.board) >= 6 or c.cost > self.mana:
                return False
            self.mana -= c.cost
            self.board[uid] = self.hand.pop(uid)
        elif op == "ATTACK":
            c = self.board.get(uid)
            dst = args[1]
            if not c or not c.ready or (dst != -1 and dst not in enemy.board):
                return False
            c.ready = False
            if dst == -1:
                enemy.damage(c.attack)
            else:
                target = enemy.board[dst]
                c.defense -= target.attack
                target.defense -= c.attack
                if c.defense <= 0:
                    del self.board[uid]
                if target.defense <= 0:
                    del enemy.board[dst]
        else:
            return False
        self.actions.append(f"{c.number} " + " ".join(map(str, command)))
        return True


def integer(token):
    if not re.fullmatch(r"[+-]?[0-9]+", token) or not -(1 << 31) <= int(token) < (1 << 31):
        raise ValueError("Invalid integer")
    return int(token)


def pick(line, choices):
    op, *args = line.split(" ", 2)
    if op == "PASS":
        return choices[0]
    if args and op in ("PICK", "CHOOSE"):
        n = integer(args[0])
        if op == "PICK" and n in range(3):
            return choices[n]
        if op == "CHOOSE" and n in choices:
            return n
    raise ValueError("Invalid draft choice")


def parse_battle(line):
    # Parse the entire sequence before applying anything. Java ignores empty
    # fields between commands and arbitrary viewer text after the arguments.
    result = []
    for part in line.split(";"):
        if not part.strip():
            continue
        op, *args = part.strip().split(" ")
        n = {"PASS": 0, "SUMMON": 1, "ATTACK": 2, "USE": 2}.get(op)
        if n is None or len(args) < n:
            raise ValueError("Invalid battle action")
        result.append((op, *map(integer, args[:n])))
    return result


def draft_input(choices, turn, seat):
    return (f"30 0 {turn} 25 0\n30 0 {turn + seat} 25 0\n0 0\n3\n"
            + "".join(card(n).line(0) + "\n" for n in choices))


def battle_input(me, enemy):
    cards = [c.line(loc) for zone, loc in ((me.hand, 0), (me.board, 1), (enemy.board, -1))
             for c in zone.values()]
    return "\n".join([me.header(), enemy.header(), f"{len(enemy.hand)} {len(enemy.actions)}",
                      *enemy.actions, str(len(cards)), *cards]) + "\n"


class Game:
    """One exchange per step, including the final post-fatigue request."""
    def __init__(self, seed, *, seeds=None):
        self.seeds = seeds or streams(seed)
        self.choices = offers(self.seeds[0])
        self.chosen = [[], []]
        self.players = []
        self.warnings = [0, 0]
        self.ply = -60
        self.winner = None

    @property
    def seat(self):
        return self.ply % 2

    def prepare(self):
        for seat, numbers in enumerate(self.chosen):
            deck = numbers.copy()
            Random48(self.seeds[seat + 1]).shuffle(deck)
            side = Side(deck=[card(n, 2*i + seat + 1) for i, n in enumerate(deck)],
                        maximum=seat, mana=seat, bonus=bool(seat))
            side.draw(4 + seat, 0)
            self.players.append(side)

    def frame(self):
        if self.winner is not None:
            raise ValueError("Game over")
        if self.ply < 0:
            t = 30 + self.ply // 2
            return draft_input(self.choices[t], t, self.seat)
        return battle_input(self.players[self.seat], self.players[1 - self.seat])

    def step(self, line):
        if self.winner is not None:
            raise ValueError("Game over")
        seat = self.seat
        if self.ply < 0:
            self.chosen[seat].append(pick(line, self.choices[30 + self.ply // 2]))
            if self.ply == -1:
                self.prepare()
        else:
            me, enemy = self.players[seat], self.players[1 - seat]
            commands = parse_battle(line)
            if me.health <= 0:
                self.winner = 1 - seat
            for cmd in commands:
                if self.winner is not None:
                    break
                if not me.apply(enemy, cmd):
                    self.warnings[seat] += 1
                if enemy.health <= 0:
                    self.winner = seat
            me.shown = me.draws
        self.ply += 1
        if self.ply >= 0 and self.winner is None:
            self.players[self.seat].begin(self.ply // 2)
