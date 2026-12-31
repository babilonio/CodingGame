"""Frozen nearest-zone-centre reference. Ties keep the lowest zone index."""
import sys


def decide(x, y, zones):
    best = None
    target = zones[0]
    for zx, zy in zones:
        dx, dy = x - zx, y - zy
        distance = dx * dx + dy * dy
        if best is None or distance < best:
            best, target = distance, (zx, zy)
    return target


def main():
    header = sys.stdin.readline()
    if not header:
        return
    P, ID, D, Z = map(int, header.split())
    zones = [tuple(map(int, sys.stdin.readline().split())) for _ in range(Z)]
    while True:
        for _ in range(Z):
            if not sys.stdin.readline():
                return
        drones = []
        for _ in range(P * D):
            row = sys.stdin.readline()
            if not row:
                return
            drones.append(tuple(map(int, row.split())))
        start = ID * D
        for i in range(D):
            x, y = drones[start + i]
            tx, ty = decide(x, y, zones)
            print(f"{tx} {ty}")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
