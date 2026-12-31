"""Deterministic, distinct opponent families for the offline arena."""
import math

from .referee import display

FAMILIES = ("swarm", "defend", "auction")


def observe(game, seat):
    return {
        "P": game.P,
        "D": game.D,
        "Z": game.Z,
        "seat": seat,
        "turn": game.round,
        "zones": tuple(tuple(z) for z in game.zones),
        "owners": tuple(game.owners),
        "positions": tuple(
            tuple((display(x), display(y)) for x, y in row) for row in game.positions
        ),
    }


def _inside(x, y, zone):
    dx, dy = x - zone[0], y - zone[1]
    return dx * dx + dy * dy <= 100 * 100


class SwarmPolicy:
    """Greedy nearest-zone swarm: one holder per owned zone, spreading extras."""

    family = "swarm"

    def act(self, obs):
        me, D, zones, owners = obs["seat"], obs["D"], obs["zones"], obs["owners"]
        own = obs["positions"][me]
        used = [False] * D
        targets = [None] * D
        claimed = set()
        for z, zone in enumerate(zones):
            if owners[z] != me:
                continue
            best = None
            for i, (x, y) in enumerate(own):
                if used[i]:
                    continue
                dist = math.hypot(x - zone[0], y - zone[1])
                if best is None or dist < best[0]:
                    best = (dist, i)
            if best is not None:
                used[best[1]] = True
                targets[best[1]] = zone
                claimed.add(z)
        for i in range(D):
            if used[i]:
                continue
            x, y = own[i]
            pool = [z for z in range(len(zones)) if z not in claimed] or list(range(len(zones)))
            z = min(pool, key=lambda zz: math.hypot(x - zones[zz][0], y - zones[zz][1]))
            used[i] = True
            targets[i] = zones[z]
            claimed.add(z)
        return [(int(x), int(y)) for x, y in targets]


class DefendPolicy:
    """Hold-and-reinforce: one guard per owned zone, extra guards when invaded."""

    family = "defend"

    def act(self, obs):
        me, D, zones, owners = obs["seat"], obs["D"], obs["zones"], obs["owners"]
        own = obs["positions"][me]
        enemies = [pos for p, row in enumerate(obs["positions"]) if p != me for pos in row]
        used = [False] * D
        targets = [None] * D
        enemy_inside = [sum(1 for ex, ey in enemies if _inside(ex, ey, zones[z]))
                        for z in range(len(zones))]
        for z, zone in enumerate(zones):
            if owners[z] != me:
                continue
            need = max(1, enemy_inside[z])
            for _ in range(need):
                best = None
                for i, (x, y) in enumerate(own):
                    if used[i]:
                        continue
                    dist = math.hypot(x - zone[0], y - zone[1])
                    if best is None or dist < best[0]:
                        best = (dist, i)
                if best is None:
                    break
                used[best[1]] = True
                targets[best[1]] = zone
        remaining = {z: max(1, enemy_inside[z] + 1)
                     for z in range(len(zones)) if owners[z] != me}
        for i in range(D):
            if used[i]:
                continue
            x, y = own[i]
            pool = [z for z in remaining if remaining[z] > 0] or list(remaining)
            if not pool:
                pool = [z for z in range(len(zones)) if owners[z] != me] or list(range(len(zones)))
            z = min(pool, key=lambda zz: math.hypot(x - zones[zz][0], y - zones[zz][1]))
            if z in remaining:
                remaining[z] -= 1
            used[i] = True
            targets[i] = zones[z]
        return [(int(x), int(y)) for x, y in targets]


class AuctionPolicy:
    """Threat-aware flip hunter: allocates minimum multi-drone capture packages."""

    family = "auction"

    def act(self, obs):
        me, D, P, zones, owners = obs["seat"], obs["D"], obs["P"], obs["zones"], obs["owners"]
        own = obs["positions"][me]
        inside = []
        for zone in zones:
            counts = [0] * P
            for p in range(P):
                for x, y in obs["positions"][p]:
                    if _inside(x, y, zone):
                        counts[p] += 1
            inside.append(counts)
        slots = []
        for z, zone in enumerate(zones):
            rival = max(inside[z][p] for p in range(P) if p != me)
            if owners[z] == me:
                need = max(1, min(D, rival))
                priority = 1.0
            else:
                need = max(1, min(D, rival + 1))
                priority = 1.35 if owners[z] == -1 else 1.15
            for slot in range(need):
                slots.append((priority, z, slot))
        slots.sort(key=lambda item: (-item[0], item[1], item[2]))
        used = [False] * D
        targets = [None] * D
        for _, z, _ in slots:
            best = None
            for i, (x, y) in enumerate(own):
                if used[i]:
                    continue
                dist = math.hypot(x - zones[z][0], y - zones[z][1])
                score = dist - 80.0 * max(inside[z][p] for p in range(P) if p != me)
                if best is None or score < best[0]:
                    best = (score, i)
            if best is None:
                break
            used[best[1]] = True
            targets[best[1]] = zones[z]
        owned = [z for z in range(len(zones)) if owners[z] == me]
        idle = [z for z in range(len(zones)) if owners[z] != me] or owned or list(range(len(zones)))
        for i in range(D):
            if targets[i] is None:
                x, y = own[i]
                z = min(idle, key=lambda zz: math.hypot(x - zones[zz][0], y - zones[zz][1]))
                targets[i] = zones[z]
        return [(int(x), int(y)) for x, y in targets]


POLICIES = {
    "swarm": SwarmPolicy,
    "defend": DefendPolicy,
    "auction": AuctionPolicy,
}


def make_policy(name):
    if name not in POLICIES:
        raise ValueError(f"Unknown opponent family: {name}")
    return POLICIES[name]()
