"""Push-heavy Gold policy inspired by WonderBoss test-game logs.

This is not the live boss. It scores when it can, pushes an adjacent enemy
off a scoring cell, and otherwise keeps a legal move with remaining mobility.
"""
from .referee import DIR


def _height(grid, x, y):
    if not (0 <= y < len(grid) and 0 <= x < len(grid[0])):
        return None
    cell = grid[y][x]
    return None if cell == "." else int(cell)


def _apply_preview(grid, mine, enemy, action):
    kind, index, move, place = action.split()[:4]
    index = int(index)
    x, y = mine[index]
    dx, dy = DIR[move]
    board = [list(row) for row in grid]
    units = [list(mine[0]), list(mine[1]) if len(mine) > 1 else None]
    if kind == "MOVE&BUILD":
        tx, ty = x + dx, y + dy
        px, py = tx + DIR[place][0], ty + DIR[place][1]
        units[index] = [tx, ty]
        if 0 <= py < len(board) and 0 <= px < len(board[0]) and board[py][px] != ".":
            board[py][px] = str(min(4, int(board[py][px]) + 1))
        scored = _height(grid, tx, ty) == 3
        return board, units, scored
    tx, ty = x + dx, y + dy
    return board, units, False


def _mobility(board, units, unit):
    x, y = units[unit]
    h = 0 if board[y][x] == "." else int(board[y][x])
    count = 0
    occupied = {tuple(u) for u in units if u}
    for dx, dy in DIR.values():
        nx, ny = x + dx, y + dy
        nh = _height([''.join(row) for row in board], nx, ny)
        if nh is None or nh >= 4 or nh > h + 1:
            continue
        if (nx, ny) in occupied:
            continue
        count += 1
    return count


def choose(grid, mine, enemy, legal):
    if not legal:
        return "ACCEPT-DEFEAT"
    best = legal[0]
    best_score = -10**9
    for action in legal:
        kind, index, move, place = action.split()[:4]
        index = int(index)
        x, y = mine[index]
        value = 0
        if kind == "MOVE&BUILD":
            tx, ty = x + DIR[move][0], y + DIR[move][1]
            dest = _height(grid, tx, ty) or 0
            value += dest * 18
            if dest == 3:
                value += 1200
            board, units, _ = _apply_preview(grid, mine, enemy, action)
            left = _mobility(board, units, 0) + (_mobility(board, units, 1) if units[1] else 0)
            value += 25 * left
            if left == 0:
                value -= 4000
        else:
            tx, ty = x + DIR[move][0], y + DIR[move][1]
            dest = _height(grid, tx, ty) or 0
            value += 80 + dest * 10
            if dest == 3:
                value += 900
        if value > best_score:
            best_score = value
            best = action
    return best
