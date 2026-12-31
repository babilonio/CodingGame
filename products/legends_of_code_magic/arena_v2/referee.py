"""LOCM 1.0, single lane. Share the Java RNG, framing and turn clock with v1."""
from dataclasses import dataclass
from pathlib import Path

from ..arena import referee as old

KEYS = "BCDGLW"


@dataclass
class Card:
    number: int
    id: int
    kind: int
    cost: int
    attack: int
    defense: int
    keys: str
    mine: int
    theirs: int
    draw: int
    ready: bool = False
    spent: bool = False

    def line(self, location):
        abilities = "".join(k if k in self.keys else "-" for k in KEYS)
        return (f"{self.number} {self.id} {location} {self.kind} {self.cost} "
                f"{self.attack} {self.defense} {abilities} {self.mine} {self.theirs} {self.draw}")

    def copied(self):
        # CreatureOnBoard's Java copy constructor omits the on-play fields.
        self.mine = self.theirs = self.draw = 0

    def hit(self, amount, lethal=False):
        if amount > 0 and "W" in self.keys:
            self.keys = self.keys.replace("W", "")
            return 0
        self.defense -= amount
        if lethal and amount > 0:
            self.defense = 0
        return amount


def catalog():
    for line in Path(__file__).with_name("cards.tsv").read_text().splitlines():
        n, kind, cost, attack, defense, keys, mine, theirs, draw = line.split()
        yield int(n), (*map(int, (kind, cost, attack, defense)), keys.strip("-"), *map(int, (mine, theirs, draw)))


CARDS = dict(catalog())


def card(number, uid=-1):
    return Card(number, uid, *CARDS[number])


POOLS = {
    "VERY_EASY": tuple(old.POOL),
    "EASY": tuple(n for n in CARDS if not card(n).kind and not set(card(n).keys) & set("DLW")),
    "LESS_EASY": tuple(n for n in CARDS if not set(card(n).keys) & set("DLW")),
    "NORMAL": tuple(CARDS),
}


def offers(seed, mode):
    rng = old.Random48(seed)

    def sample(pool, size):
        result = []
        while len(result) < size:
            n = pool[rng.index(len(pool))]
            if n not in result:
                result.append(n)
        return tuple(result)

    pool = POOLS[mode]
    subset = sample(pool, min(60, len(pool)))
    return tuple(sample(subset, 3) for _ in range(30))


def draft_input(choices, turn, seat):
    return (f"30 0 {turn} 25 0\n30 0 {turn+seat} 25 0\n0 0\n3\n"
            + "".join(card(n).line(0) + "\n" for n in choices))


class Side(old.Side):
    def begin(self, turn):
        super().begin(turn)
        for c in self.board.values():
            c.spent = False

    def targets(self):
        guards = [c.id for c in self.board.values() if "G" in c.keys]
        return guards or [-1, *self.board]

    def legal(self, enemy):
        for c in self.hand.values():
            if c.cost > self.mana:
                continue
            if c.kind == 0:
                if len(self.board) < 6:
                    yield ("SUMMON", c.id)
            else:
                for dst in self.board if c.kind == 1 else enemy.board:
                    yield ("USE", c.id, dst)
                if c.kind == 3:
                    yield ("USE", c.id, -1)
        for c in self.board.values():
            if c.ready:
                for dst in enemy.targets():
                    yield ("ATTACK", c.id, dst)

    def apply(self, enemy, command):
        op, *args = command
        if op == "PASS":
            return True
        uid = args[0]
        if op == "ATTACK":
            c = self.board.get(uid)
            dst = args[1]
            if not c or not c.ready or dst not in enemy.targets():
                return False
            c.ready, c.spent = False, True
            c.copied()
            dealt = c.attack
            if dst == -1:
                enemy.damage(dealt)
            else:
                target = enemy.board[dst]
                target.copied()
                defense = target.defense
                dealt = target.hit(c.attack, "L" in c.keys)
                c.hit(target.attack, "L" in target.keys)
                if "B" in c.keys and dealt > defense:
                    enemy.damage(dealt - defense)
                if c.defense <= 0:
                    del self.board[uid]
                if target.defense <= 0:
                    del enemy.board[dst]
            if "D" in c.keys:
                self.health += dealt
        else:
            c = self.hand.get(uid)
            if not c or c.cost > self.mana:
                return False
            change = c.theirs
            if op == "SUMMON" and not c.kind and len(self.board) < 6:
                self.board[uid] = c
                c.ready = "C" in c.keys
            elif op == "USE" and c.kind:
                dst = args[1]
                board = self.board if c.kind == 1 else enemy.board
                if dst == -1 and c.kind == 3:
                    change += c.defense
                elif dst in board:
                    t = board[dst]
                    t.copied()
                    if c.kind == 1:
                        t.keys += c.keys
                        if "C" in c.keys:
                            t.ready = not t.spent
                    else:
                        t.keys = "".join(k for k in t.keys if k not in c.keys)
                    t.attack = max(0, t.attack + c.attack)
                    t.hit(-c.defense)
                    if t.defense <= 0:
                        del board[dst]
                else:
                    return False
            else:
                return False
            del self.hand[uid]
            self.mana -= c.cost
            self.damage(-c.mine)
            enemy.damage(-change)
            self.draws += c.draw
        self.actions.append(f"{c.number} " + " ".join(map(str, command)))
        return True


class Game(old.Game):
    def __init__(self, seed, mode="EASY", *, seeds=None):
        self.seeds = seeds or old.streams(seed)
        self.choices = offers(self.seeds[0], mode)
        self.chosen = [[], []]
        self.players = []
        self.warnings = [0, 0]
        self.ply = -60
        self.winner = None
        self.events = []

    def prepare(self):
        for seat, numbers in enumerate(self.chosen):
            deck = numbers.copy()
            old.Random48(self.seeds[seat + 1]).shuffle(deck)
            side = Side(deck=[card(n, 2*i + seat + 1) for i, n in enumerate(deck)],
                        maximum=seat, mana=seat, bonus=bool(seat))
            side.draw(4 + seat, 0)
            self.players.append(side)

    def frame(self):
        if self.ply < 0:
            t = 30 + self.ply // 2
            return draft_input(self.choices[t], t, self.seat)
        return super().frame()

    def step(self, line):
        self.events = []
        if self.ply < 0:
            return super().step(line)
        if self.winner is not None:
            raise ValueError("Game over")
        seat = self.seat
        me, enemy = self.players[seat], self.players[1-seat]
        if me.health <= 0:
            self.winner = 1-seat
        for cmd in old.parse_battle(line):
            if cmd[0] == "PASS":
                continue
            # EngineReferee drains warnings up to the next legal command
            # before checking for endgame, even after lethal.
            if self.winner is not None and cmd in me.legal(enemy):
                break
            guard = cmd[0] == "ATTACK" and cmd[1] in me.board and me.board[cmd[1]].ready and (
                -1 not in enemy.targets() and cmd[2] not in enemy.targets())
            accepted = me.apply(enemy, cmd)
            self.events.append((cmd, accepted, guard))
            if not accepted:
                self.warnings[seat] += 1
            if enemy.health <= 0:
                self.winner = seat
            elif me.health <= 0:
                self.winner = 1-seat
        me.shown = me.draws
        self.ply += 1
        if self.winner is None:
            self.players[self.seat].begin(self.ply // 2)
