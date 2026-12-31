"""Strict, message-free submission dialect. The referee also accepts viewer text."""
from .arena_v2.referee import Side, card, KEYS
from .arena.referee import integer, parse_battle, pick

LINES = 1


def parse(data):
    lines = iter(data.splitlines())
    try:
        headers = [tuple(map(integer, next(lines).split())) for _ in range(2)]
        for hp, mana, deck, rune, draws in headers:
            if not (0 <= hp <= 1000 and 0 <= mana <= 13 and 0 <= deck <= 30
                    and rune in range(0, 26, 5) and 0 <= draws <= 22):
                raise ValueError("Invalid player")
        hand, actions = map(integer, next(lines).split())
        if not (0 <= hand <= 8 and 0 <= actions <= 22):
            raise ValueError("Invalid opponent counts")
        for _ in range(actions):
            base, action = next(lines).split(" ", 1)
            card(integer(base))
            if syntax(action)[0][0] not in ("SUMMON", "ATTACK", "USE") or ";" in action:
                raise ValueError("Invalid history")
        count = integer(next(lines))
        me, enemy = [Side(health=h[0], mana=h[1], rune=h[3]) for h in headers]
        draft = me.mana == 0
        if not 0 <= count <= 20 or draft and (count != 3 or hand or actions):
            raise ValueError("Invalid card count")
        choices, seen = [], set()
        for _ in range(count):
            fields = next(lines).split()
            number, uid, loc, kind, cost, attack, defense = map(integer, fields[:7])
            c = card(number, uid)
            keys, *effects = fields[7:]
            changes = tuple(map(integer, effects))
            if (kind != c.kind or c.cost != cost or len(keys) != 6
                    or any(x not in ("-", k) for x, k in zip(keys, KEYS))
                    or changes not in ((c.mine, c.theirs, c.draw), (0, 0, 0))):
                raise ValueError("Invalid card stats")
            if loc == 0:
                if c.line(0).split() != fields:
                    raise ValueError("Invalid base card")
            elif kind or not 1 <= defense <= 200 or not 0 <= attack <= 200:
                raise ValueError("Invalid creature")
            c.keys, c.attack = keys, attack
            c.mine, c.theirs, c.draw = changes
            if draft:
                if uid != -1 or loc or number in choices:
                    raise ValueError("Invalid offer")
                choices.append(number)
            else:
                if uid in seen or not 1 <= uid <= 60:
                    raise ValueError("Invalid instance")
                seen.add(uid)
                c.defense, c.ready = defense, loc == 1
                zone = {0: me.hand, 1: me.board, -1: enemy.board}[loc]
                zone[uid] = c
                if len(zone) > (8 if loc == 0 else 6):
                    raise ValueError("Zone overflow")
        if next(lines, None) is not None:
            raise ValueError("Extra input")
        return me, enemy, choices
    except (StopIteration, KeyError, IndexError) as exc:
        raise ValueError("Malformed frame") from exc


def split_input(data):
    parse(data)
    return "", data.rstrip("\r\n") + "\n"


def syntax(line):
    if not isinstance(line, str) or len(line.splitlines()) != 1 or "\n" in line or "\r" in line:
        raise ValueError("Invalid response framing")
    if line in ("PICK 0", "PICK 1", "PICK 2"):
        return [("PICK", int(line[-1]))]
    try:
        commands = parse_battle(line)
    except ValueError as exc:
        raise ValueError("Invalid response syntax") from exc
    if not commands or len(commands) != len(line.split(";")):
        raise ValueError("Invalid response sequence")
    for part, cmd in zip(line.split(";"), commands):
        if (part.strip() != " ".join(map(str, cmd))
                or any(not 1 <= n <= 60 and not (i == 2 and n == -1)
                       for i, n in enumerate(cmd[1:], 1))):
            raise ValueError("Invalid response arguments")
    return commands


def responses(output, count):
    if len(output) != count:
        raise ValueError("Invalid response count")
    for line in output:
        syntax(line)
    return [(line,) for line in output]


def check_action(lines, turn, geometry):
    me, enemy, choices = parse(turn)
    result, = responses(lines, 1)
    if choices:
        if result[0] != "PASS" and not result[0].startswith("PICK "):
            raise ValueError("Invalid draft command")
        pick(result[0], choices)
    else:
        for cmd in syntax(result[0]):
            if cmd[0] == "PICK" or not me.apply(enemy, cmd):
                raise ValueError("Illegal battle action")
    return result


def parse_case(case):
    geometry, turn = split_input(case["input"])
    if not isinstance(case["expected"], list):
        raise ValueError("Expected a list of commands")
    return turn, check_action(case["expected"], turn, geometry)
