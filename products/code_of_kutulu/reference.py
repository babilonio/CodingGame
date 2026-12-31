"""Frozen deterministic Wood 3 baseline for Code of Kutulu.

Policy: flee the nearest wanderer when Manhattan distance <= 3 by moving to a
walkable neighbor/stay that strictly maximizes minimum wanderer distance;
otherwise wait when grouped within Manhattan <= 2 of another explorer, and
greedily step toward the nearest other explorer when alone.
"""
import sys

DIRS = ((0, -1), (-1, 0), (1, 0), (0, 1))
INF = 10 ** 9


def make_view(width, height, grid, params, entities):
    own = None
    others = []
    wanderers = []
    for etype, eid, x, y, p0, p1, p2 in entities:
        if etype == "EXPLORER":
            if own is None:
                own = (eid, x, y, p0)
            else:
                others.append((eid, x, y, p0))
        elif etype == "WANDERER":
            wanderers.append((eid, x, y, p0, p1, p2))
    if own is None:
        raise ValueError("Missing own explorer")
    spawns = tuple((x, y) for y, row in enumerate(grid)
                   for x, cell in enumerate(row) if cell == "w")
    return width, height, grid, params, own, others, wanderers, spawns


def decide(view):
    width, height, grid, params, own, others, wanderers, spawns = view
    _, ox, oy, _ = own
    has_wanderer = False
    min_wanderer = INF
    for _, wx, wy, _, _, _ in wanderers:
        distance = abs(wx - ox) + abs(wy - oy)
        if not has_wanderer or distance < min_wanderer:
            min_wanderer = distance
            has_wanderer = True
    threat = min_wanderer if has_wanderer else INF
    flee = has_wanderer and threat <= 3
    if flee:
        best_distance = min_wanderer
        best_x, best_y = ox, oy
        moved = False
        for dx, dy in DIRS:
            nx, ny = ox + dx, oy + dy
            if not (0 <= nx < width and 0 <= ny < height) or grid[ny][nx] == "#":
                continue
            candidate = INF
            for _, wx, wy, _, _, _ in wanderers:
                distance = abs(wx - nx) + abs(wy - ny)
                if distance < candidate:
                    candidate = distance
            if candidate > best_distance:
                best_distance = candidate
                best_x, best_y = nx, ny
                moved = True
        if moved:
            return f"MOVE {best_x} {best_y}"
        return "WAIT"
    for _, tx, ty, _ in others:
        if abs(tx - ox) + abs(ty - oy) <= 2:
            return "WAIT"
    if others:
        target = None
        best_manhattan = INF
        for other in others:
            distance = abs(other[1] - ox) + abs(other[2] - oy)
            if distance < best_manhattan:
                best_manhattan = distance
                target = other
        tx, ty = target[1], target[2]
        best_distance = best_manhattan
        best_x = best_y = None
        for dx, dy in DIRS:
            nx, ny = ox + dx, oy + dy
            if not (0 <= nx < width and 0 <= ny < height) or grid[ny][nx] == "#":
                continue
            distance = abs(tx - nx) + abs(ty - ny)
            if distance < best_distance:
                best_distance = distance
                best_x, best_y = nx, ny
        if best_x is not None:
            return f"MOVE {best_x} {best_y}"
    return "WAIT"


def main():
    stream = sys.stdin
    first = stream.readline()
    if not first:
        return
    width = int(first.split()[0])
    height = int(stream.readline().split()[0])
    grid = [stream.readline().rstrip("\r\n") for _ in range(height)]
    params = tuple(int(token) for token in stream.readline().split()[:4])
    while True:
        line = stream.readline()
        if not line:
            break
        count = int(line.strip())
        entities = []
        for _ in range(count):
            parts = stream.readline().split()
            entities.append((parts[0], *(int(value) for value in parts[1:7])))
        view = make_view(width, height, grid, params, entities)
        print(decide(view), flush=True)


if __name__ == "__main__":
    main()
