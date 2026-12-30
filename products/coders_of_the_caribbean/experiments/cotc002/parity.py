"""Reproduce the live release, with event counters added to the pinned referee."""
from collections import Counter
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from factory import arena
from factory.runner import digest
from products.coders_of_the_caribbean.arena import referee
from products.coders_of_the_caribbean.arena.matches import BUILD, RUNS
from products.coders_of_the_caribbean.adapter import HERE

BASE = HERE / "experiments/cotc001/candidate.cpp"
LIVE = RUNS / "live1"


def instrument():
    code = referee.source()
    # Observe just before each effect. No changes to movement, combat or scoring.
    for marker, event in [
        ("game.prepare(round);", 'System.err.println("turn " + round);'),
        ("ship.damage(MINE_DAMAGE);", 'System.err.println("contact " + ship.owner);'),
        ("ship.damage(NEAR_MINE_DAMAGE);", 'System.err.println("splash " + ship.owner);'),
        ("ship.damage(LOW_DAMAGE);", 'System.err.println("hull " + ship.owner);'),
        ("ship.damage(HIGH_DAMAGE);", 'System.err.println("center " + ship.owner);'),
        ("ship.heal(barrel.health);", 'System.err.println("barrel " + ship.owner + " " + Math.min(100 - ship.health, barrel.health));'),
        ("// Revert last move", 'if (ship.speed > 0) System.err.println("stop " + ship.owner);'),
        ("ship.newOrientation = ship.orientation;\n                ship.newBowCoordinate",
         'if (ship.newOrientation != ship.orientation) System.err.println("blocked_turn " + ship.owner);'),
    ]:
        if code.count(marker) != 1:
            raise ValueError(marker)
        code = code.replace(marker, event + "\n" + marker)
    # Capture the post-action fleet, then both moves and rotation. Use Java's
    # parsed commands, so even the opponent's MOVE steering can be checked.
    fields = 's.position.x+" "+s.position.y+" "+s.orientation+" "+s.speed'
    code = code.replace("applyActions();", 'applyActions(); System.err.println("motion " + ships.size());'
                        'for (Ship s: ships) System.err.println("motion " + ' + fields +
                        ' + " " + s.newOrientation);')
    code = code.replace("checkCollisions();", 'checkCollisions(); for (Ship s: ships)'
                        'System.err.println("motion " + ' + fields + ');')
    # The host ends play after an agent timeout, even when a ship picks up
    # rum during the last update and the referee still reports positive HP.
    return (code.replace("game.prepare(round);", "boolean timeout = false; game.prepare(round);")
            .replace("game.setPlayerTimeout(", "timeout = true; game.setPlayerTimeout(")
            .replace("game.updateGame(round);", "game.updateGame(round); if (timeout) break;"))


def audit():
    program = arena.build_strict(BASE, BUILD / "cotc001")
    if digest(program.read_bytes()) != json.loads(BASE.with_name("evidence.json").read_bytes())["candidate_binary_sha256"]:
        raise ValueError("Incumbent binary mismatch")
    rows = json.loads((LIVE / "battles.json").read_text())
    totals = Counter()
    cases = []
    with TemporaryDirectory(dir=BUILD) as tmp:
        path = Path(tmp) / "Bridge.java"
        path.write_text(instrument())
        events = Path(tmp) / "events"
        with events.open("w") as err, subprocess.Popen(
            ["java", "-Xmx384m", path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=err, text=True, bufsize=1
        ) as engine:
            try:
                for gid in sorted(rows):
                    log = json.loads((LIVE / (gid + ".json")).read_bytes())
                    seat, = [a["index"] for a in log["agents"] if a.get("me")]
                    turns, orders = [], []

                    def inspect(actor, turn, request, frame):
                        if actor == seat:
                            turns.append(request)
                            orders.append(frame.get("stdout", ""))

                    length = referee.replay(engine, log, inspect=inspect)
                    out = subprocess.check_output([program], input="".join(turns), text=True, timeout=10)
                    if out.splitlines() != [line for order in orders for line in order.splitlines()]:
                        raise ValueError("Live orders differ in " + gid)
                    totals["turns"] += length
                    totals["matched_orders"] += len(out.splitlines())
                    totals["matches"] += 1
                    scores = [int(log["scores"][s]) for s in (seat, 1-seat)]
                    result = "wins" if scores[0] > scores[1] else "losses" if scores[0] < scores[1] else "draws"
                    totals[result] += 1
                    cases.append((seat, result, length, scores, int(turns[0].splitlines()[0])))
                engine.stdin.close()
                if engine.wait(timeout=10):
                    raise ValueError("Referee exit")
            finally:
                engine.kill()
        events_by_game = []
        motion = []
        for line in events.read_text().splitlines():
            if line.startswith("motion "):
                motion.append(line[7:])
                continue
            kind, value, *extra = line.split()
            if kind == "turn":
                if value == "0":
                    events_by_game.append(Counter())
                continue
            seat = cases[len(events_by_game)-1][0]
            key = ("our_" if int(value) == seat else "their_") + kind
            events_by_game[-1][key] += 1
            if extra:
                events_by_game[-1][key + "_rum"] += int(extra[0])
    physics = arena.build_strict(Path(__file__).with_name("physics.cpp"), BUILD / "fleet-physics")
    checked = subprocess.check_output([physics], input="\n".join(motion), text=True, timeout=10)
    if int(checked) != totals["turns"]:
        raise ValueError("Incomplete motion trace")
    totals["motion_stages"] = 3 * int(checked)
    losses = []
    groups = {r: Counter() for r in ("wins", "draws", "losses")}
    for (_, result, turns, scores, size), counts in zip(cases, events_by_game, strict=True):
        groups[result].update(counts)
        if result != "wins":
            losses.append(dict(turns=turns, scores=scores, ships=size, events=counts))
    return dict(referee_sha256=referee.SHA, totals=totals, groups=groups, non_wins=losses)


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
