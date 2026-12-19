"""
Anti-swarm arena variant.

Derived from the current Silver pressure bot, with targeted changes for cheap
fast-worker opponents:
1. Front-loads affordable carry/harvest workers before expensive chop training.
2. Biases early routing toward close fruit and water-orchard saturation.
3. Allows limited stacking on nearby bankable fruit instead of over-spreading.
4. Keeps the current one-action legality and pressure/raid scoring.
"""

import sys
from collections import deque

PLUM, LEMON, APPLE, BANANA, IRON, WOOD = 0, 1, 2, 3, 4, 5
TREE_TO_ITEM = {"PLUM": 0, "LEMON": 1, "APPLE": 2, "BANANA": 3}
ITEM_TO_TREE = {0: "PLUM", 1: "LEMON", 2: "APPLE", 3: "BANANA"}
DX = [0, 1, 0, -1]
DY = [1, 0, -1, 0]


class Bot:
    def __init__(self):
        self.width, self.height = map(int, input().split())
        self.grid = []
        for _ in range(self.height):
            self.grid.append(input())

        self.my_shack = None
        self.opp_shack = None
        self.walkable = [[False] * self.height for _ in range(self.width)]
        self.iron_cells = set()
        self.near_water = [[False] * self.height for _ in range(self.width)]
        self._bfs_cache = {}
        self.tree_cells = set()
        self.low_league = False

        for x in range(self.width):
            for y in range(self.height):
                ch = self.grid[y][x]
                if ch == '.':
                    self.walkable[x][y] = True
                elif ch == '0':
                    self.my_shack = (x, y)
                elif ch == '1':
                    self.opp_shack = (x, y)
                elif ch == '+':
                    self.iron_cells.add((x, y))

        self.low_league = len(self.iron_cells) == 0

        for x in range(self.width):
            for y in range(self.height):
                for d in range(4):
                    nx, ny = x + DX[d], y + DY[d]
                    if 0 <= nx < self.width and 0 <= ny < self.height and self.grid[ny][nx] == '~':
                        self.near_water[x][y] = True

        sx, sy = self.my_shack
        self.shack_nbrs = []
        for d in range(4):
            nx, ny = sx + DX[d], sy + DY[d]
            if 0 <= nx < self.width and 0 <= ny < self.height and self.walkable[nx][ny]:
                self.shack_nbrs.append((nx, ny))

        ox, oy = self.opp_shack
        self.opp_shack_nbrs = []
        for d in range(4):
            nx, ny = ox + DX[d], oy + DY[d]
            if 0 <= nx < self.width and 0 <= ny < self.height and self.walkable[nx][ny]:
                self.opp_shack_nbrs.append((nx, ny))

        self.shack_dist = self.bfs(sx, sy, True, self.shack_nbrs)
        self.opp_shack_dist = self.bfs(ox, oy, True, self.opp_shack_nbrs)

        # Good planting spots: water-adjacent in Bronze+, close to shack in Wood 1.
        self.plant_spots = []
        for x in range(self.width):
            for y in range(self.height):
                d = self.dist(self.shack_dist, x, y)
                good_low_league_spot = self.low_league and 0 < d <= 4
                good_full_league_spot = (not self.low_league) and self.near_water[x][y] and 0 < d <= 5
                if self.walkable[x][y] and (good_low_league_spot or good_full_league_spot):
                    self.plant_spots.append((x, y))
        self.planted_cells = set()
        self.max_plants = 4 if self.low_league else 2
        self.planters = {}

    def bfs(self, sx, sy, is_shack=False, shack_nbrs=None):
        key = (sx, sy)
        if key in self._bfs_cache:
            return self._bfs_cache[key]
        dist = [[-1] * self.height for _ in range(self.width)]
        queue = deque()
        if self.walkable[sx][sy]:
            dist[sx][sy] = 0
            queue.append((sx, sy))
        elif is_shack and shack_nbrs:
            for nx, ny in shack_nbrs:
                if dist[nx][ny] == -1:
                    dist[nx][ny] = 1
                    queue.append((nx, ny))
        while queue:
            x, y = queue.popleft()
            for d in range(4):
                nx, ny = x + DX[d], y + DY[d]
                if 0 <= nx < self.width and 0 <= ny < self.height and dist[nx][ny] == -1 and self.walkable[nx][ny]:
                    dist[nx][ny] = dist[x][y] + 1
                    queue.append((nx, ny))
        self._bfs_cache[key] = dist
        return dist

    def dist(self, d, x, y):
        if 0 <= x < self.width and 0 <= y < self.height and d[x][y] >= 0:
            return d[x][y]
        return 9999

    def turn(self, turn_num):
        my_inv = list(map(int, input().split()))
        opp_inv = list(map(int, input().split()))

        tree_count = int(input())
        trees = []
        self.tree_cells = set()
        for _ in range(tree_count):
            parts = input().split()
            t = {
                'type': parts[0], 'ti': TREE_TO_ITEM[parts[0]],
                'x': int(parts[1]), 'y': int(parts[2]),
                'size': int(parts[3]), 'health': int(parts[4]),
                'fruits': int(parts[5]), 'cd': int(parts[6]),
            }
            trees.append(t)
            self.tree_cells.add((t['x'], t['y']))

        troll_count = int(input())
        my_trolls = []
        opp_trolls = []
        all_trolls = []
        for _ in range(troll_count):
            p = list(map(int, input().split()))
            troll = {
                'id': p[0], 'player': p[1],
                'x': p[2], 'y': p[3],
                'speed': p[4], 'carry_cap': p[5],
                'harvest': p[6], 'chop': p[7],
                'carry': list(p[8:14]),
                'carry_total': sum(p[8:14]),
                'free_carry': p[5] - sum(p[8:14]),
            }
            all_trolls.append(troll)
            if troll['player'] == 0:
                my_trolls.append(troll)
            else:
                opp_trolls.append(troll)

        actions = []
        sx, sy = self.my_shack
        shack_dist = self.bfs(sx, sy, True, self.shack_nbrs)
        targeted_trees = {}

        for troll in my_trolls:
            action = self._decide(troll, trees, my_inv, all_trolls, opp_trolls,
                                  shack_dist, turn_num, targeted_trees)
            if action:
                actions.append(action)
                for part in action.split(';'):
                    cmd = part.strip().split()
                    if len(cmd) >= 4 and cmd[0] == 'MOVE':
                        try:
                            mx, my_ = int(cmd[2]), int(cmd[3])
                            targeted_trees[(mx, my_)] = targeted_trees.get((mx, my_), 0) + 1
                        except (ValueError, IndexError):
                            pass
                    if len(cmd) >= 3 and cmd[0] == 'PICK':
                        fi = TREE_TO_ITEM.get(cmd[2].upper())
                        if fi is not None and my_inv[fi] > 0:
                            my_inv[fi] -= 1

        train = self._consider_training(my_inv, my_trolls, turn_num)
        if train:
            actions.append(train)

        print(";".join(actions) if actions else "WAIT")
        sys.stdout.flush()

    def _near_shack(self, x, y):
        sx, sy = self.my_shack
        return abs(x - sx) + abs(y - sy) <= 1

    def _on_shack(self, x, y):
        return (x, y) == self.my_shack

    def _decide(self, troll, trees, my_inv, all_trolls, opp_trolls, shack_dist, turn, targeted):
        tid = troll['id']
        tx, ty = troll['x'], troll['y']
        free = troll['free_carry']
        harvest_pow = troll['harvest']
        chop_pow = troll['chop']
        speed = troll['speed']
        ct = troll['carry_total']
        carry = troll['carry']
        sx, sy = self.my_shack
        on_shack = self._on_shack(tx, ty)

        if on_shack:
            troll_dist = shack_dist
        else:
            troll_dist = self.bfs(tx, ty)

        planter_action = self._planter_action(troll, trees, my_inv, all_trolls, troll_dist, turn)
        if planter_action:
            return planter_action

        # --- PRIORITY 1: Efficient workers may fill a useful load before banking. ---
        can_top_off = harvest_pow >= 2 or (turn > 55 and troll['carry_cap'] >= 3)
        if ct > 0 and free > 0 and harvest_pow > 0 and can_top_off and self._safe_to_top_off(turn, speed, troll_dist):
            for tree in trees:
                if tree['x'] == tx and tree['y'] == ty and tree['fruits'] > 0:
                    load_goal = min(troll['carry_cap'], max(2, harvest_pow + 1))
                    if ct < load_goal:
                        return f"HARVEST {tid}"

        # --- PRIORITY 2: DROP if carrying items ---
        if ct > 0:
            # Already adjacent to shack — just DROP
            if self._near_shack(tx, ty):
                return f"DROP {tid}"
            return self._move_to_shack(tid, tx, ty, troll_dist)

        # --- PRIORITY 3: HARVEST if on tree with fruits and have capacity ---
        if free > 0 and harvest_pow > 0:
            for tree in trees:
                if tree['x'] == tx and tree['y'] == ty and tree['fruits'] > 0:
                    return f"HARVEST {tid}"

        # --- PRIORITY 4: PLANT if on good spot and carrying fruit ---
        can_plant_here = self.near_water[tx][ty] or self.low_league
        plant_deadline = 35 if self.low_league else 80
        if (turn <= plant_deadline and len(self.planted_cells) < self.max_plants
                and self.walkable[tx][ty] and can_plant_here
                and (tx, ty) not in self.tree_cells
                and (tx, ty) not in self.planted_cells):
            seed_order = [BANANA, PLUM, LEMON, APPLE] if self.low_league else [APPLE, PLUM, LEMON, BANANA]
            min_reserve = 1 if self.low_league else 3
            for fi in seed_order:
                if carry[fi] > 0 and my_inv[fi] > min_reserve:
                    self.planted_cells.add((tx, ty))
                    return f"PLANT {tid} {ITEM_TO_TREE[fi]}"

        # --- PRIORITY 5: CHOP if on tree and worth it ---
        if chop_pow > 0 and free > 0 and turn > 180:
            for tree in trees:
                if tree['x'] == tx and tree['y'] == ty and tree['health'] > 0:
                    wood_gain = min(tree['size'], free)
                    if wood_gain > 0:
                        # Don't chop productive trees unless very late
                        if tree['fruits'] > 0 and turn < 250:
                            continue
                        return f"CHOP {tid}"

        # Original chop logic as fallback (always chop if on tree late game)
        if chop_pow > 0 and turn > 220:
            for tree in trees:
                if tree['x'] == tx and tree['y'] == ty and tree['health'] > 0:
                    wood_gain = min(tree['size'], free)
                    if wood_gain > 0:
                        remaining_fruit = tree['fruits']
                        if wood_gain * 4 > remaining_fruit:
                            return f"CHOP {tid}"

        # --- PRIORITY 6: MINE if near iron and need it ---
        n_my = sum(1 for t in all_trolls if t['player'] == 0)
        if chop_pow > 0 and free > 0 and self._iron_shortfall_for_training(my_inv, n_my, turn) > 0:
            for ix, iy in self.iron_cells:
                if abs(tx - ix) + abs(ty - iy) <= 1:
                    return f"MINE {tid}"

        # --- PRIORITY 7: Find best target ---
        target = self._best_target(troll, trees, my_inv, all_trolls, shack_dist, turn, targeted)
        if target:
            bx, by = target
            return f"MOVE {tid} {bx} {by}"

        # --- PRIORITY 8: Fallback ---
        return f"MOVE {tid} {self.width // 2} {self.height // 2}"

    def _safe_to_top_off(self, turn, speed, troll_dist):
        game_end = 100 if self.low_league else 300
        best_back = 9999
        for nx, ny in self.shack_nbrs:
            best_back = min(best_back, self.dist(troll_dist, nx, ny))
        if best_back >= 9999:
            return False
        return turn + 1 + (best_back + max(speed, 1) - 1) // max(speed, 1) <= game_end - 3

    def _move_to_shack(self, tid, tx, ty, troll_dist):
        sx, sy = self.my_shack
        best_nbr = None
        best_d = 9999
        for nx, ny in self.shack_nbrs:
            d = self.dist(troll_dist, nx, ny)
            if d < best_d:
                best_d = d
                best_nbr = (nx, ny)
        if best_nbr and best_d < 9999:
            return f"MOVE {tid} {best_nbr[0]} {best_nbr[1]}"
        return f"MOVE {tid} {sx} {sy}"

    def _best_shack_exit_toward(self, target):
        best_nbr = None
        best_score = 9999
        tx, ty = target
        target_dist = self.bfs(tx, ty)
        for nx, ny in self.shack_nbrs:
            d = self.dist(target_dist, nx, ny)
            if d < best_score:
                best_score = d
                best_nbr = (nx, ny)
        return best_nbr

    def _choose_seed_type(self, inv, n_trolls):
        if self.low_league:
            reserves = {
                BANANA: 0,
                PLUM: n_trolls + 2,
                LEMON: n_trolls + 2,
                APPLE: n_trolls + 2,
            }
            for fi in (BANANA, PLUM, LEMON, APPLE):
                if inv[fi] > reserves[fi]:
                    return fi
            return None

        # Prefer apples for the water orchard, but do not starve the cheap
        # training fruits while racing early worker count.
        reserves = {
            APPLE: n_trolls + 2,
            PLUM: n_trolls + 2,
            LEMON: n_trolls + 2,
            BANANA: 2,
        }
        for fi in (APPLE, PLUM, LEMON, BANANA):
            if inv[fi] > reserves[fi]:
                return fi
        return None

    def _assign_plant_target(self, tid, tx, ty, inv, all_trolls, troll_dist, turn):
        plant_deadline = 32 if self.low_league else 66
        if turn > plant_deadline or len(self.planted_cells) >= self.max_plants:
            return None

        seed = self._choose_seed_type(inv, sum(1 for t in all_trolls if t['player'] == 0))
        if seed is None:
            return None

        reserved = {target for uid, (target, _) in self.planters.items() if uid != tid}
        occupied = {(t['x'], t['y']) for t in all_trolls}
        best = None
        best_score = 9999
        for px, py in self.plant_spots:
            pos = (px, py)
            if pos in self.tree_cells or pos in self.planted_cells or pos in reserved or pos in occupied:
                continue
            if not self.low_league and self._near_shack(px, py):
                continue
            d = self.dist(troll_dist, px, py)
            if d >= 9999:
                continue
            shack_d = self.dist(self.shack_dist, px, py)
            score = d * 1.1 + shack_d * 0.9
            if self.near_water[px][py]:
                score -= 0.4
            if score < best_score:
                best_score = score
                best = pos

        if best is None:
            return None

        self.planters[tid] = (best, seed)
        return self.planters[tid]

    def _planter_action(self, troll, trees, inv, all_trolls, troll_dist, turn):
        tid = troll['id']
        tx, ty = troll['x'], troll['y']
        carry = troll['carry']
        ct = troll['carry_total']
        free = troll['free_carry']

        abandon_turn = 45 if self.low_league else 88
        if turn > abandon_turn:
            self.planters.pop(tid, None)
            return None

        plan = self.planters.get(tid)
        if plan:
            target, seed = plan
            if target in self.tree_cells or target in self.planted_cells:
                self.planters.pop(tid, None)
                plan = None
            elif ct > 0 and carry[seed] == 0:
                self.planters.pop(tid, None)
                plan = None

        if plan is None and ct == 0 and free > 0:
            plan = self._assign_plant_target(tid, tx, ty, inv, all_trolls, troll_dist, turn)

        if not plan:
            return None

        target, seed = plan
        px, py = target
        if ct == 0:
            if self._near_shack(tx, ty) and not self._on_shack(tx, ty) and inv[seed] > 0:
                return f"PICK {tid} {ITEM_TO_TREE[seed]}"
            if self._on_shack(tx, ty):
                exit_cell = self._best_shack_exit_toward(target)
                if exit_cell:
                    return f"MOVE {tid} {exit_cell[0]} {exit_cell[1]}"
            return self._move_to_shack(tid, tx, ty, troll_dist)

        if carry[seed] > 0:
            if (tx, ty) == target and (tx, ty) not in self.tree_cells:
                self.planted_cells.add(target)
                self.planters.pop(tid, None)
                return f"PLANT {tid} {ITEM_TO_TREE[seed]}"
            return f"MOVE {tid} {px} {py}"

        return None

    def _opp_distance_to_tree(self, opp, tree_x, tree_y):
        d = abs(tree_x - opp['x']) + abs(tree_y - opp['y'])
        if (opp['x'], opp['y']) == self.opp_shack:
            return d + 1
        return d

    def _raid_contest_bonus(self, tree, troll, d_t, d_s, travel_to, travel_back,
                            all_trolls, turn, trolls_on):
        if self.low_league or tree['fruits'] <= 0:
            return 0.0
        if troll['free_carry'] <= 0 or troll['harvest'] <= 0:
            return 0.0
        if trolls_on >= 2:
            return 0.0

        tree_x, tree_y = tree['x'], tree['y']
        steal_value = min(tree['fruits'], troll['free_carry'], troll['harvest'])
        if steal_value <= 0:
            return 0.0

        opp_home_d = self.dist(self.opp_shack_dist, tree_x, tree_y)
        if opp_home_d >= 9999:
            opp_home_d = abs(tree_x - self.opp_shack[0]) + abs(tree_y - self.opp_shack[1])

        opponent_side = opp_home_d + 2 <= d_s
        deep_opponent_side = opp_home_d + 4 <= d_s
        likely_opp_orchard = self.near_water[tree_x][tree_y] and opp_home_d <= 5 and opponent_side
        bankable = d_s <= (13 if turn < 230 else 16) and turn + int(travel_to + travel_back) + 4 <= 298
        if not bankable:
            return 0.0

        best_opp_eta = 9999.0
        nearest_opp = 9999
        for opp in all_trolls:
            if opp['player'] != 1 or opp['free_carry'] <= 0 or opp['harvest'] <= 0:
                continue
            od = self._opp_distance_to_tree(opp, tree_x, tree_y)
            if od < 9999:
                best_opp_eta = min(best_opp_eta, od / max(opp['speed'], 1))
            nearest_opp = min(nearest_opp, abs(tree_x - opp['x']) + abs(tree_y - opp['y']))

        timing_gap = travel_to - best_opp_eta
        live_contest = best_opp_eta <= 5.0 and timing_gap <= 1.25
        close_steal = d_t <= max(3, troll['speed'] * 2) and nearest_opp <= 3
        value_bump = 0.05 if steal_value >= 2 else 0.0
        bonus = 0.0

        if live_contest and opponent_side:
            bonus = 0.30 + value_bump
            if deep_opponent_side or likely_opp_orchard:
                bonus += 0.05
        elif live_contest or close_steal:
            bonus = 0.18 + value_bump
        elif likely_opp_orchard and d_t <= max(6, troll['speed'] * 3):
            bonus = 0.18 + value_bump
        elif opponent_side and steal_value >= 2 and travel_to <= 4.0:
            bonus = 0.10

        if trolls_on == 1:
            if bonus < 0.30 or steal_value < 2:
                bonus *= 0.25
            else:
                bonus *= 0.55

        return bonus

    def _fruit_cycle_multiplier(self, ti, inv, turn):
        training_fruits = (PLUM, LEMON, APPLE)
        if self.low_league:
            if turn < 70 and ti in training_fruits and inv[ti] <= min(inv[i] for i in training_fruits) + 1:
                return 1.12
            return 1.0

        if turn < 120:
            lowest = min(inv[i] for i in training_fruits)
            if ti in training_fruits and inv[ti] <= lowest + 1:
                return 1.16
            if ti in training_fruits:
                return 1.05
            if ti == BANANA and lowest < 8:
                return 0.94
        elif turn < 205 and ti in training_fruits:
            return 1.04
        return 1.0

    def _bankable_stack_allowed(self, tree, d_s, travel_to, travel_back, all_trolls, turn, trolls_on):
        if self.low_league:
            return False
        if trolls_on < 2:
            return True
        if trolls_on >= 3 or tree['fruits'] < 2:
            return False
        if d_s > 9 or turn + int(travel_to + travel_back) + 4 > 296:
            return False
        nearest_opp = 9999
        for other in all_trolls:
            if other['player'] == 1:
                nearest_opp = min(nearest_opp, abs(tree['x'] - other['x']) + abs(tree['y'] - other['y']))
        return nearest_opp <= 3 or self.near_water[tree['x']][tree['y']]

    def _best_target(self, troll, trees, my_inv, all_trolls, shack_dist, turn, targeted):
        tx, ty = troll['x'], troll['y']
        free = troll['free_carry']
        harvest_pow = troll['harvest']
        speed = troll['speed']
        sx, sy = self.my_shack

        on_shack = self._on_shack(tx, ty)
        if on_shack:
            troll_dist = shack_dist
        else:
            troll_dist = self.bfs(tx, ty)

        def d_to(x, y):
            if on_shack:
                return self.dist(shack_dist, x, y) + 1
            return self.dist(troll_dist, x, y)

        best_score = -9999
        best_pos = None
        opp_positions = [(t['x'], t['y']) for t in all_trolls if t['player'] == 1]

        for tree in trees:
            tree_x, tree_y = tree['x'], tree['y']
            d_t = d_to(tree_x, tree_y)
            d_s = self.dist(shack_dist, tree_x, tree_y)

            if d_t >= 9999 or d_s >= 9999:
                continue

            # Current harvestable fruits
            harvestable = min(tree['fruits'], free, harvest_pow) if free > 0 and harvest_pow > 0 else 0

            # Future fruit prediction using cooldown
            future_fruits = 0
            if harvestable == 0 and free > 0 and harvest_pow > 0 and tree['size'] >= 2:
                eff_speed = max(speed, 1)
                turns_to_reach = max(1, d_t // eff_speed)
                if tree['cd'] > 0 and tree['cd'] <= turns_to_reach + 2:
                    if tree['size'] >= 4:
                        future_fruits = 1.0
                    elif tree['size'] >= 2:
                        future_fruits = 0.3
                elif tree['cd'] <= 0 and tree['fruits'] <= 0:
                    future_fruits = 0.2

            total_value = harvestable + future_fruits
            if total_value <= 0 and tree['fruits'] <= 0:
                continue

            # Round-trip efficiency
            eff_speed = max(speed, 1)
            travel_to = max(1, d_t / eff_speed)
            travel_back = max(1, d_s / eff_speed)
            total_time = travel_to + travel_back + 2

            score = total_value / max(total_time, 1)
            score *= self._fruit_cycle_multiplier(tree['ti'], my_inv, turn)

            # Reach bonus (same as baseline)
            if d_t <= speed:
                score += 2.0

            if not self.low_league and turn < 120:
                if d_s <= 5:
                    score += 0.18
                elif d_s <= 8:
                    score += 0.08
                if self.near_water[tree_x][tree_y] and d_s <= 7:
                    score += 0.10

            # Spread penalty
            key = (tree_x, tree_y)
            trolls_on = targeted.get(key, 0)
            if self.low_league and trolls_on > 0:
                continue
            if not self.low_league and not self._bankable_stack_allowed(
                    tree, d_s, travel_to, travel_back, all_trolls, turn, trolls_on):
                continue
            if trolls_on > 0:
                score *= 0.70 if trolls_on == 1 else 0.38

            occupied_by_friend = False
            for other in all_trolls:
                if (other['player'] == 0 and other['id'] != troll['id']
                        and other['x'] == tree_x and other['y'] == tree_y
                        and other['carry_total'] == 0):
                    occupied_by_friend = True
                    break
            if occupied_by_friend:
                if self.low_league:
                    continue
                score *= 0.62 if d_s <= 8 and tree['fruits'] >= 2 else 0.5

            # Territory: prefer closer to us than opponent
            opp_dist = abs(tree_x - self.opp_shack[0]) + abs(tree_y - self.opp_shack[1])
            my_dist = d_t
            if my_dist < opp_dist:
                score += 0.2

            # Bronze/Silver raid pressure: contest high-value fruit only when
            # timing and the return trip make the steal plausible.
            if not self.low_league:
                pressure_bonus = self._raid_contest_bonus(
                    tree, troll, d_t, d_s, travel_to, travel_back,
                    all_trolls, turn, trolls_on
                )
                if tree['fruits'] > 0 and opp_positions:
                    nearest_opp = min(abs(tree_x - ox) + abs(tree_y - oy) for ox, oy in opp_positions)
                    if nearest_opp <= 2 and d_s <= 12:
                        pressure_bonus = max(pressure_bonus, 0.12)
                    elif nearest_opp <= 4 and d_s <= 10:
                        pressure_bonus = max(pressure_bonus, 0.05)

                if d_s <= 12 and opp_dist + 1 < d_s:
                    pressure_bonus = max(pressure_bonus, 0.06)
                elif d_s <= 10 and opp_dist < d_s:
                    pressure_bonus = max(pressure_bonus, 0.03)

                score += pressure_bonus

            # Water bonus
            if self.near_water[tree_x][tree_y]:
                score += 0.1

            if score > best_score:
                best_score = score
                best_pos = (tree_x, tree_y)

        # Consider iron if needed
        n_my = len([t for t in all_trolls if t['player'] == 0])
        if troll['chop'] > 0 and free > 0 and self._iron_shortfall_for_training(my_inv, n_my, turn) > 0:
            for ix, iy in self.iron_cells:
                d = d_to(ix, iy)
                if d < 9999:
                    iron_score = 3.0 / max(d / max(speed, 1), 1)
                    if iron_score > best_score:
                        best_score = iron_score
                        best_pos = (ix, iy)

        return best_pos

    def _training_cost(self, n, m, c, h, ch):
        base = n
        return (base + m * m, base + c * c, base + h * h, base + ch * ch)

    def _planned_training_configs(self, n, turn):
        if self.low_league:
            if turn > 78:
                return []
            configs = [
                (1, 1, 1, 0),
                (1, 2, 1, 0), (1, 1, 2, 0), (1, 2, 2, 0),
                (2, 1, 1, 0), (2, 2, 1, 0), (2, 1, 2, 0), (2, 2, 2, 0),
            ]
            if turn >= 35 or n >= 5:
                configs.extend([(1, 3, 2, 0), (1, 2, 3, 0), (2, 3, 2, 0), (2, 2, 3, 0)])
            return configs

        if turn > 182:
            return []

        configs = [
            (1, 1, 1, 0),
            (1, 2, 1, 0), (1, 1, 2, 0), (1, 2, 2, 0),
            (2, 1, 1, 0), (2, 2, 1, 0), (2, 1, 2, 0), (2, 2, 2, 0),
        ]

        if turn >= 28 or n >= 4:
            configs.extend([(1, 3, 2, 0), (1, 2, 3, 0), (2, 3, 2, 0), (2, 2, 3, 0)])

        if turn >= 58:
            configs.extend([(3, 2, 2, 0), (2, 3, 3, 0), (3, 3, 2, 0)])

        if 78 <= turn <= 170 and n >= 7:
            for m, c, h in ((1, 2, 2), (2, 2, 2), (1, 3, 2), (2, 3, 2), (2, 2, 3), (3, 2, 2)):
                configs.append((m, c, h, 1))
        if 120 <= turn <= 160 and n >= 9:
            for m, c, h in ((2, 2, 2), (2, 3, 2), (2, 2, 3)):
                configs.append((m, c, h, 2))

        return configs

    def _iron_shortfall_for_training(self, inv, n, turn):
        if self.low_league or turn > 165:
            return 0

        best = 0
        for m, c, h, ch in self._planned_training_configs(n, turn):
            if ch <= 0:
                continue
            cost = self._training_cost(n, m, c, h, ch)
            fruit_ok = inv[PLUM] >= cost[0] and inv[LEMON] >= cost[1] and inv[APPLE] >= cost[2]
            if not fruit_ok:
                continue
            shortfall = cost[3] - inv[IRON]
            if 0 < shortfall <= 3 and (best == 0 or shortfall < best):
                best = shortfall
        return best

    def _training_score(self, inv, n, turn, config):
        m, c, h, ch = config
        cost = self._training_cost(n, m, c, h, ch)
        remaining = (100 if self.low_league else 300) - turn
        fruit_left = [inv[PLUM] - cost[0], inv[LEMON] - cost[1], inv[APPLE] - cost[2]]

        if min(fruit_left) < 0:
            return -9999
        if not self.low_league and inv[IRON] < cost[3]:
            return -9999

        scarcity_penalty = 0.0
        reserve_floor = 1 if turn < 70 else 2
        for left in fruit_left:
            if left < reserve_floor:
                scarcity_penalty += (reserve_floor - left) * (0.8 if turn < 70 else 1.3)
            elif left < n // 2:
                scarcity_penalty += 0.25 if turn < 70 else 0.4
            if turn < 40 and left < 2:
                scarcity_penalty += (2 - left) * 0.45

        target_count = 8 if self.low_league else 11
        if turn < 65:
            count_bonus = max(0, target_count - n) * 0.66
        elif turn < 115:
            count_bonus = max(0, target_count - n) * 0.24
        else:
            count_bonus = max(0, 9 - n) * 0.10

        if self.low_league:
            utility = m * 1.0 + c * 1.35 + h * 1.65 + count_bonus
        elif turn < 55:
            utility = m * 0.68 + c * 1.62 + h * 1.78 + ch * 0.15 + count_bonus
        elif turn < 118:
            utility = m * 0.92 + c * 1.48 + h * 1.66 + ch * 0.85 + count_bonus
        else:
            utility = m * 0.72 + c * 1.0 + h * 1.22 + ch * 1.75 + count_bonus

        if c >= h:
            utility += 0.22
        if h >= 2 and c >= 2:
            utility += 0.25
        if not self.low_league and turn < 22 and m > 1 and inv[APPLE] <= n + 2:
            utility -= 1.25

        payback = remaining / 300.0 if not self.low_league else remaining / 100.0
        if turn < 65:
            cost_weight = 0.28
        elif turn < 125:
            cost_weight = 0.36
        else:
            cost_weight = 0.58
        fruit_cost = cost[0] + cost[1] + cost[2]
        iron_cost = 0 if self.low_league else cost[3] * 0.6
        score = utility * payback - cost_weight * fruit_cost / max(n + 4, 1) - iron_cost / max(n + 6, 1)
        return score - scarcity_penalty

    def _consider_training(self, inv, trolls, turn):
        n = len(trolls)
        max_trolls = 8 if self.low_league else 11
        if n >= max_trolls:
            return None

        best = None
        best_score = -9999
        for config in self._planned_training_configs(n, turn):
            score = self._training_score(inv, n, turn, config)
            if score > best_score:
                best_score = score
                best = config

        if turn < 70:
            threshold = -0.58
        elif turn < 125:
            threshold = -0.30
        else:
            threshold = -0.15

        if best is not None and best_score > threshold:
            m, c, h, ch = best
            if not self.low_league and n >= 10:
                cost = self._training_cost(n, m, c, h, ch)
                if turn > 115 or min(inv[PLUM] - cost[0], inv[LEMON] - cost[1], inv[APPLE] - cost[2]) < 3:
                    return None
            return f"TRAIN {m} {c} {h} {ch}"

        return None


def main():
    bot = Bot()
    turn = 0
    while True:
        turn += 1
        bot.turn(turn)


if __name__ == "__main__":
    try:
        main()
    except EOFError:
        pass  # The local runner closes stdin after the last turn.
