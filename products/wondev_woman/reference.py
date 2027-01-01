"""Frozen greedy baseline: score, climb, then first remaining legal action."""
import sys

DELTA = {
    "N": (0, -1), "NE": (1, -1), "E": (1, 0), "SE": (1, 1),
    "S": (0, 1), "SW": (-1, 1), "W": (-1, 0), "NW": (-1, -1),
}


def height(grid, x, y):
    if not (0 <= y < len(grid) and 0 <= x < len(grid[0])):
        return None
    cell = grid[y][x]
    return None if cell == "." else int(cell)


def score_action(action, grid, mine):
    kind, index, move, place = action.split()[:4]
    index = int(index)
    x, y = mine[index]
    if kind == "MOVE&BUILD":
        dx, dy = DELTA[move]
        tx, ty = x + dx, y + dy
        px, py = tx + DELTA[place][0], ty + DELTA[place][1]
        dest = height(grid, tx, ty) or 0
        built = height(grid, px, py)
        value = dest * 20 + (8 if dest > (height(grid, x, y) or 0) else 0)
        if dest == 3:
            value += 1000
        if built == 2:
            value += 3
        return value
    dx, dy = DELTA[move]
    tx, ty = x + dx, y + dy
    dest = height(grid, tx, ty) or 0
    return 12 + dest


def choose(grid, mine, legal):
    if not legal:
        return "ACCEPT-DEFEAT"
    best = legal[0]
    best_score = score_action(best, grid, mine)
    for action in legal[1:]:
        value = score_action(action, grid, mine)
        if value > best_score:
            best, best_score = action, value
    return best


def main():
    size = int(sys.stdin.readline())
    units = int(sys.stdin.readline())
    while True:
        grid = [sys.stdin.readline().rstrip("\n") for _ in range(size)]
        if not grid[0]:
            return
        mine = [tuple(map(int, sys.stdin.readline().split())) for _ in range(units)]
        for _ in range(units):
            sys.stdin.readline()
        count = int(sys.stdin.readline())
        legal = [sys.stdin.readline().rstrip("\n") for _ in range(count)]
        print(choose(grid, mine, legal), flush=True)


if __name__ == "__main__":
    main()
