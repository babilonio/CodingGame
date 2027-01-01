// Gold Wondev Woman bot: fog pair tracking + iterative-deepening alpha-beta.
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <string>
#include <utility>
#include <vector>

using Clock = std::chrono::steady_clock;

static constexpr int MAXS = 7;
static constexpr int MAXC = 49;
static constexpr int INF = 1000000000;
static constexpr int DX[8] = {-1, 0, 1, -1, 1, -1, 0, 1};
static constexpr int DY[8] = {-1, -1, -1, 0, 0, 1, 1, 1};
static const char* DNAME[8] = {"NW", "N", "NE", "W", "E", "SW", "S", "SE"};

struct Action {
    int type;  // 0 MOVE, 1 PUSH
    int unit;
    int d1;
    int d2;
};

struct State {
    int size = 6;
    int n = 2;
    int h[MAXC]{};
    int x[2][2]{};
    int y[2][2]{};
    int score[2] = {0, 0};
    int side = 0;
};

static int SIZE = 6, UNITS = 2, CELLS = 36;
static int NODE_CHECK = 0;
static Clock::time_point DEADLINE;
static bool TIMEOUT = false;
static Action BEST_ROOT{};
static bool HAVE_BEST = false;
static Action LAST_MOVE{};
static bool HAVE_LAST = false;
static int PREV_H[MAXC];
static int PREV_MX[2], PREV_MY[2];
static bool HAVE_PREV = false;
static std::vector<uint32_t> PAIRS;
static int MY_SCORE = 0, EN_SCORE = 0;
static bool SEEN_ENEMY_ON3[2] = {false, false};

static int cid(int x, int y) { return y * SIZE + x; }
static bool inb(int x, int y) { return x >= 0 && y >= 0 && x < SIZE && y < SIZE; }
static int cheb(int x1, int y1, int x2, int y2) {
    return std::max(std::abs(x1 - x2), std::abs(y1 - y2));
}

static int dir_id(const std::string& name) {
    for (int i = 0; i < 8; ++i) if (name == DNAME[i]) return i;
    return -1;
}

static bool valid_push(int target, int push) {
    const bool tdiag = DX[target] != 0 && DY[target] != 0;
    if (tdiag) {
        if (push == target) return true;
        const bool horiz = DX[push] == DX[target] && DY[push] == 0;
        const bool vert = DY[push] == DY[target] && DX[push] == 0;
        return horiz || vert;
    }
    if (DX[target] != 0) return DX[push] == DX[target];
    return DY[push] == DY[target];
}

static int unit_at(const State& s, int x, int y) {
    for (int p = 0; p < 2; ++p)
        for (int u = 0; u < s.n; ++u)
            if (s.x[p][u] == x && s.y[p][u] == y) return (p << 2) | u;
    return -1;
}

static bool visible_to(const State& s, int observer, int p, int u) {
    for (int i = 0; i < s.n; ++i)
        if (cheb(s.x[observer][i], s.y[observer][i], s.x[p][u], s.y[p][u]) <= 1) return true;
    return false;
}

static bool apply_move(State& s, int seat, const Action& a, bool fog_self) {
    const int u = a.unit;
    const int x = s.x[seat][u], y = s.y[seat][u];
    const int tx = x + DX[a.d1], ty = y + DY[a.d1];
    if (!inb(tx, ty)) return false;
    const int th = s.h[cid(tx, ty)];
    if (th < 0 || th >= 4 || th > s.h[cid(x, y)] + 1) return false;
    if (unit_at(s, tx, ty) >= 0) return false;
    const int px = tx + DX[a.d2], py = ty + DY[a.d2];
    if (!inb(px, py)) return false;
    const int ph = s.h[cid(px, py)];
    if (ph < 0 || ph >= 4) return false;
    const int occ = unit_at(s, px, py);
    bool place = true;
    if (occ >= 0 && occ != ((seat << 2) | u)) {
        const int op = occ >> 2, ou = occ & 3;
        if (fog_self && op != seat && !visible_to(s, seat, op, ou)) place = false;
        else return false;
    }
    s.x[seat][u] = tx;
    s.y[seat][u] = ty;
    if (place) s.h[cid(px, py)] += 1;
    if (th == 3) s.score[seat] += 1;
    s.side ^= 1;
    return true;
}

static bool apply_push(State& s, int seat, const Action& a, bool fog_self) {
    if (!valid_push(a.d1, a.d2)) return false;
    const int u = a.unit;
    const int tx = s.x[seat][u] + DX[a.d1], ty = s.y[seat][u] + DY[a.d1];
    if (!inb(tx, ty)) return false;
    const int occ = unit_at(s, tx, ty);
    if (occ < 0 || (occ >> 2) == seat) return false;
    const int px = tx + DX[a.d2], py = ty + DY[a.d2];
    if (!inb(px, py)) return false;
    const int to_h = s.h[cid(px, py)];
    const int from_h = s.h[cid(tx, ty)];
    if (to_h < 0 || to_h >= 4 || to_h > from_h + 1) return false;
    const int blocked = unit_at(s, px, py);
    bool ok = true;
    if (blocked >= 0) {
        const int bp = blocked >> 2, bu = blocked & 3;
        if (fog_self && bp != seat && !visible_to(s, seat, bp, bu)) ok = false;
        else return false;
    }
    if (ok) {
        s.x[occ >> 2][occ & 3] = px;
        s.y[occ >> 2][occ & 3] = py;
        s.h[cid(tx, ty)] += 1;
    }
    s.side ^= 1;
    return true;
}

static bool apply(State& s, int seat, const Action& a, bool fog_self) {
    return a.type == 0 ? apply_move(s, seat, a, fog_self) : apply_push(s, seat, a, fog_self);
}

static void gen_moves(const State& s, int seat, std::vector<Action>& out, bool fog_self) {
    out.clear();
    for (int u = 0; u < s.n; ++u) {
        for (int d1 = 0; d1 < 8; ++d1) {
            for (int d2 = 0; d2 < 8; ++d2) {
                Action mv{0, u, d1, d2};
                State tmp = s;
                if (apply_move(tmp, seat, mv, fog_self)) out.push_back(mv);
                Action ps{1, u, d1, d2};
                tmp = s;
                if (apply_push(tmp, seat, ps, fog_self)) out.push_back(ps);
            }
        }
    }
}

static int mobility(const State& s, int seat, int u) {
    int count = 0;
    const int x = s.x[seat][u], y = s.y[seat][u];
    const int ch = s.h[cid(x, y)];
    for (int d = 0; d < 8; ++d) {
        const int nx = x + DX[d], ny = y + DY[d];
        if (!inb(nx, ny)) continue;
        const int nh = s.h[cid(nx, ny)];
        if (nh < 0 || nh >= 4 || nh > ch + 1) continue;
        if (unit_at(s, nx, ny) >= 0) continue;
        ++count;
    }
    return count;
}

static void voronoi(const State& s, int& mine, int& theirs) {
    int dist[2][MAXC];
    for (int p = 0; p < 2; ++p)
        for (int i = 0; i < CELLS; ++i) dist[p][i] = 99;
    int qx[MAXC], qy[MAXC];
    for (int p = 0; p < 2; ++p) {
        int qh = 0, qt = 0;
        for (int u = 0; u < s.n; ++u) {
            const int id = cid(s.x[p][u], s.y[p][u]);
            dist[p][id] = 0;
            qx[qt] = s.x[p][u];
            qy[qt] = s.y[p][u];
            ++qt;
        }
        while (qh < qt) {
            const int x = qx[qh], y = qy[qh];
            ++qh;
            const int ch = s.h[cid(x, y)];
            for (int d = 0; d < 8; ++d) {
                const int nx = x + DX[d], ny = y + DY[d];
                if (!inb(nx, ny)) continue;
                const int nh = s.h[cid(nx, ny)];
                if (nh < 0 || nh >= 4 || nh > ch + 1) continue;
                const int id = cid(nx, ny);
                if (dist[p][id] <= dist[p][cid(x, y)] + 1) continue;
                dist[p][id] = dist[p][cid(x, y)] + 1;
                qx[qt] = nx;
                qy[qt] = ny;
                ++qt;
            }
        }
    }
    mine = theirs = 0;
    for (int i = 0; i < CELLS; ++i) {
        if (s.h[i] < 0) continue;
        if (dist[0][i] < dist[1][i]) ++mine;
        else if (dist[1][i] < dist[0][i]) ++theirs;
    }
}

static int evaluate(const State& s, int root) {
    const int opp = root ^ 1;
    int vor_me = 0, vor_op = 0;
    voronoi(s, vor_me, vor_op);
    if (root == 1) std::swap(vor_me, vor_op);
    int value = 1200 * (s.score[root] - s.score[opp]);
    value += 9 * (vor_me - vor_op);
    for (int u = 0; u < s.n; ++u) {
        const int mh = std::max(0, s.h[cid(s.x[root][u], s.y[root][u])]);
        const int eh = std::max(0, s.h[cid(s.x[opp][u], s.y[opp][u])]);
        value += 14 * mh - 14 * eh;
        const int mm = mobility(s, root, u);
        const int em = mobility(s, opp, u);
        value += 6 * mm - 6 * em;
        if (mm == 0) value -= 80;
        if (em == 0) value += 80;
        if (mh == 3) value += 25;
        if (eh == 3) value -= 25;
        for (int d = 0; d < 8; ++d) {
            const int nx = s.x[root][u] + DX[d], ny = s.y[root][u] + DY[d];
            if (inb(nx, ny) && s.h[cid(nx, ny)] == 3) value += 4;
            const int ex = s.x[opp][u] + DX[d], ey = s.y[opp][u] + DY[d];
            if (inb(ex, ey) && s.h[cid(ex, ey)] == 3) value -= 4;
        }
    }
    return value;
}

static int move_score(const State& s, int seat, const Action& a) {
    int value = 0;
    if (a.type == 0) {
        const int tx = s.x[seat][a.unit] + DX[a.d1];
        const int ty = s.y[seat][a.unit] + DY[a.d1];
        const int th = inb(tx, ty) ? s.h[cid(tx, ty)] : 0;
        value += th * 20;
        if (th == 3) value += 500;
        const int px = tx + DX[a.d2], py = ty + DY[a.d2];
        if (inb(px, py) && s.h[cid(px, py)] == 2) value += 8;
    } else {
        value += 15;
        const int tx = s.x[seat][a.unit] + DX[a.d1];
        const int ty = s.y[seat][a.unit] + DY[a.d1];
        if (inb(tx, ty)) value += s.h[cid(tx, ty)] * 6;
    }
    return value;
}

static bool same_action(const Action& a, const Action& b) {
    return a.type == b.type && a.unit == b.unit && a.d1 == b.d1 && a.d2 == b.d2;
}

static int alphabeta(State s, int depth, int alpha, int beta, int root) {
    if ((++NODE_CHECK & 255) == 0 && Clock::now() >= DEADLINE) {
        TIMEOUT = true;
        return 0;
    }
    std::vector<Action> moves;
    gen_moves(s, s.side, moves, false);
    if (moves.empty()) {
        s.side ^= 1;
        gen_moves(s, s.side, moves, false);
        if (moves.empty() || depth == 0) return evaluate(s, root);
        return alphabeta(s, depth, alpha, beta, root);
    }
    if (depth == 0) return evaluate(s, root);
    std::sort(moves.begin(), moves.end(), [&](const Action& a, const Action& b) {
        return move_score(s, s.side, a) > move_score(s, s.side, b);
    });
    const bool maximizing = s.side == root;
    int best = maximizing ? -INF : INF;
    Action local = moves[0];
    for (const Action& mv : moves) {
        State nxt = s;
        apply(nxt, s.side, mv, false);
        const int value = alphabeta(nxt, depth - 1, alpha, beta, root);
        if (TIMEOUT) return 0;
        if (maximizing) {
            if (value > best) {
                best = value;
                local = mv;
            }
            alpha = std::max(alpha, best);
        } else {
            if (value < best) {
                best = value;
                local = mv;
            }
            beta = std::min(beta, best);
        }
        if (beta <= alpha) break;
    }
    if (s.side == root && depth > 0) {
        // Root move is recorded by the caller through search_root.
    }
    (void)local;
    return best;
}

static bool search_root(State s, int depth, Action& best_move, int root) {
    std::vector<Action> moves;
    gen_moves(s, root, moves, true);
    if (moves.empty()) return false;
    std::sort(moves.begin(), moves.end(), [&](const Action& a, const Action& b) {
        int sa = move_score(s, root, a), sb = move_score(s, root, b);
        if (HAVE_BEST && same_action(a, BEST_ROOT)) sa += 10000;
        if (HAVE_BEST && same_action(b, BEST_ROOT)) sb += 10000;
        return sa > sb;
    });
    int alpha = -INF, beta = INF, best = -INF;
    Action pick = moves[0];
    for (const Action& mv : moves) {
        State nxt = s;
        apply(nxt, root, mv, true);
        const int value = alphabeta(nxt, depth - 1, alpha, beta, root);
        if (TIMEOUT) return false;
        if (value > best) {
            best = value;
            pick = mv;
        }
        alpha = std::max(alpha, best);
    }
    best_move = pick;
    return true;
}

static uint32_t pack_pair(int x0, int y0, int x1, int y1) {
    return uint32_t(x0) | (uint32_t(y0) << 4) | (uint32_t(x1) << 8) | (uint32_t(y1) << 12);
}

static void unpack_pair(uint32_t p, int& x0, int& y0, int& x1, int& y1) {
    x0 = p & 15;
    y0 = (p >> 4) & 15;
    x1 = (p >> 8) & 15;
    y1 = (p >> 12) & 15;
}

static bool occupied_by_me(const int mx[2], const int my[2], int n, int x, int y) {
    for (int i = 0; i < n; ++i) if (mx[i] == x && my[i] == y) return true;
    return false;
}

static bool fog_cell_ok(const int mx[2], const int my[2], int n, int x, int y, int h) {
    if (!inb(x, y) || h < 0) return false;
    if (occupied_by_me(mx, my, n, x, y)) return false;
    for (int i = 0; i < n; ++i)
        if (cheb(mx[i], my[i], x, y) <= 1) return false;
    return true;
}

static void reset_pairs(const State& obs, const int visx[2], const int visy[2]) {
    PAIRS.clear();
    std::vector<std::pair<int, int>> cells;
    for (int y = 0; y < SIZE; ++y)
        for (int x = 0; x < SIZE; ++x)
            if (obs.h[cid(x, y)] >= 0 && !occupied_by_me(obs.x[0], obs.y[0], UNITS, x, y))
                cells.push_back({x, y});
    if (UNITS == 1) {
        if (visx[0] >= 0) PAIRS.push_back(pack_pair(visx[0], visy[0], 0, 0));
        else {
            for (auto [x, y] : cells)
                if (fog_cell_ok(obs.x[0], obs.y[0], UNITS, x, y, obs.h[cid(x, y)]))
                    PAIRS.push_back(pack_pair(x, y, 0, 0));
        }
        return;
    }
    for (auto [x0, y0] : cells) {
        if (visx[0] >= 0 && (x0 != visx[0] || y0 != visy[0])) continue;
        if (visx[0] < 0 && !fog_cell_ok(obs.x[0], obs.y[0], UNITS, x0, y0, obs.h[cid(x0, y0)])) continue;
        for (auto [x1, y1] : cells) {
            if (x0 == x1 && y0 == y1) continue;
            if (visx[1] >= 0 && (x1 != visx[1] || y1 != visy[1])) continue;
            if (visx[1] < 0 && !fog_cell_ok(obs.x[0], obs.y[0], UNITS, x1, y1, obs.h[cid(x1, y1)])) continue;
            PAIRS.push_back(pack_pair(x0, y0, x1, y1));
        }
    }
}

static bool same_obs(const State& s, const State& obs, const int visx[2], const int visy[2]) {
    for (int i = 0; i < CELLS; ++i) if (s.h[i] != obs.h[i]) return false;
    for (int u = 0; u < UNITS; ++u) {
        if (s.x[0][u] != obs.x[0][u] || s.y[0][u] != obs.y[0][u]) return false;
        const bool vis = visible_to(s, 0, 1, u);
        if (visx[u] >= 0) {
            if (!vis || s.x[1][u] != visx[u] || s.y[1][u] != visy[u]) return false;
        } else if (vis) {
            return false;
        }
    }
    return true;
}

static void update_pairs(const State& obs, const int visx[2], const int visy[2]) {
    if (!HAVE_PREV || PAIRS.empty()) {
        reset_pairs(obs, visx, visy);
        return;
    }
    std::vector<uint32_t> next;
    next.reserve(PAIRS.size() * 4);
    std::vector<Action> enemy_moves;
    for (uint32_t packed : PAIRS) {
        int x0, y0, x1, y1;
        unpack_pair(packed, x0, y0, x1, y1);
        State s;
        s.size = SIZE;
        s.n = UNITS;
        s.side = 0;
        for (int i = 0; i < CELLS; ++i) s.h[i] = PREV_H[i];
        for (int u = 0; u < UNITS; ++u) {
            s.x[0][u] = PREV_MX[u];
            s.y[0][u] = PREV_MY[u];
        }
        s.x[1][0] = x0;
        s.y[1][0] = y0;
        s.x[1][1] = x1;
        s.y[1][1] = y1;
        if (HAVE_LAST) apply(s, 0, LAST_MOVE, true);
        gen_moves(s, 1, enemy_moves, true);
        if (enemy_moves.empty()) {
            if (same_obs(s, obs, visx, visy))
                next.push_back(pack_pair(s.x[1][0], s.y[1][0], UNITS == 2 ? s.x[1][1] : 0,
                                         UNITS == 2 ? s.y[1][1] : 0));
            continue;
        }
        for (const Action& mv : enemy_moves) {
            State t = s;
            apply(t, 1, mv, true);
            if (!same_obs(t, obs, visx, visy)) continue;
            const uint32_t key = pack_pair(t.x[1][0], t.y[1][0], UNITS == 2 ? t.x[1][1] : 0,
                                           UNITS == 2 ? t.y[1][1] : 0);
            if (std::find(next.begin(), next.end(), key) == next.end()) next.push_back(key);
        }
    }
    if (next.empty()) reset_pairs(obs, visx, visy);
    else PAIRS.swap(next);
}

static void place_enemies(State& s, const int visx[2], const int visy[2]) {
    if (PAIRS.empty()) return;
    uint32_t chosen = PAIRS[0];
    int worst = INF;
    const int limit = std::min<int>(PAIRS.size(), 24);
    for (int i = 0; i < limit; ++i) {
        int x0, y0, x1, y1;
        unpack_pair(PAIRS[i], x0, y0, x1, y1);
        State t = s;
        t.x[1][0] = x0;
        t.y[1][0] = y0;
        if (UNITS == 2) {
            t.x[1][1] = x1;
            t.y[1][1] = y1;
        }
        const int value = evaluate(t, 0);
        if (value < worst) {
            worst = value;
            chosen = PAIRS[i];
        }
    }
    int x0, y0, x1, y1;
    unpack_pair(chosen, x0, y0, x1, y1);
    if (visx[0] >= 0) {
        s.x[1][0] = visx[0];
        s.y[1][0] = visy[0];
    } else {
        s.x[1][0] = x0;
        s.y[1][0] = y0;
    }
    if (UNITS == 2) {
        if (visx[1] >= 0) {
            s.x[1][1] = visx[1];
            s.y[1][1] = visy[1];
        } else {
            s.x[1][1] = x1;
            s.y[1][1] = y1;
        }
    }
}

static std::string format_action(const Action& a) {
    std::string out = a.type == 0 ? "MOVE&BUILD " : "PUSH&BUILD ";
    out += std::to_string(a.unit);
    out += " ";
    out += DNAME[a.d1];
    out += " ";
    out += DNAME[a.d2];
    return out;
}

static Action parse_action(const std::string& line) {
    Action a{0, 0, 0, 0};
    std::string kind, d1, d2;
    int unit = 0;
    // line like MOVE&BUILD 0 N NE
    size_t p1 = line.find(' ');
    size_t p2 = line.find(' ', p1 + 1);
    size_t p3 = line.find(' ', p2 + 1);
    kind = line.substr(0, p1);
    unit = std::stoi(line.substr(p1 + 1, p2 - p1 - 1));
    d1 = line.substr(p2 + 1, p3 - p2 - 1);
    d2 = line.substr(p3 + 1);
    a.type = kind[0] == 'P' ? 1 : 0;
    a.unit = unit;
    a.d1 = dir_id(d1);
    a.d2 = dir_id(d2);
    return a;
}

static std::string greedy_legal(const std::vector<std::string>& legal, const State& s) {
    if (legal.empty()) return "ACCEPT-DEFEAT";
    std::string best = legal[0];
    int best_score = -INF;
    for (const auto& line : legal) {
        Action a = parse_action(line);
        int value = move_score(s, 0, a);
        if (a.type == 0) {
            const int tx = s.x[0][a.unit] + DX[a.d1];
            const int ty = s.y[0][a.unit] + DY[a.d1];
            if (inb(tx, ty) && s.h[cid(tx, ty)] == 3) value += 1000;
        }
        if (value > best_score) {
            best_score = value;
            best = line;
        }
    }
    return best;
}

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    if (!(std::cin >> SIZE >> UNITS)) return 0;
    CELLS = SIZE * SIZE;
    bool first = true;
    auto start_clock = Clock::now();
    while (true) {
        State obs;
        obs.size = SIZE;
        obs.n = UNITS;
        obs.side = 0;
        obs.score[0] = MY_SCORE;
        obs.score[1] = EN_SCORE;
        for (int i = 0; i < CELLS; ++i) obs.h[i] = -1;
        for (int y = 0; y < SIZE; ++y) {
            std::string row;
            if (!(std::cin >> row)) return 0;
            for (int x = 0; x < SIZE; ++x) obs.h[cid(x, y)] = row[x] == '.' ? -1 : row[x] - '0';
        }
        for (int u = 0; u < UNITS; ++u) {
            if (!(std::cin >> obs.x[0][u] >> obs.y[0][u])) return 0;
        }
        int visx[2] = {-1, -1}, visy[2] = {-1, -1};
        for (int u = 0; u < UNITS; ++u) {
            if (!(std::cin >> visx[u] >> visy[u])) return 0;
        }
        int count = 0;
        if (!(std::cin >> count)) return 0;
        std::string dummy;
        std::getline(std::cin, dummy);
        std::vector<std::string> legal(count);
        for (int i = 0; i < count; ++i) {
            if (!std::getline(std::cin, legal[i])) return 0;
        }

        if (HAVE_PREV) {
            for (int u = 0; u < UNITS; ++u) {
                if (visx[u] >= 0 && obs.h[cid(visx[u], visy[u])] == 3 && !SEEN_ENEMY_ON3[u]) {
                    EN_SCORE += 1;
                    SEEN_ENEMY_ON3[u] = true;
                } else if (visx[u] >= 0 && obs.h[cid(visx[u], visy[u])] != 3) {
                    SEEN_ENEMY_ON3[u] = false;
                }
            }
        }
        obs.score[1] = EN_SCORE;

        update_pairs(obs, visx, visy);
        place_enemies(obs, visx, visy);
        for (int u = 0; u < UNITS; ++u) {
            if (obs.x[1][u] < 0) {
                obs.x[1][u] = visx[u] >= 0 ? visx[u] : obs.x[0][0];
                obs.y[1][u] = visy[u] >= 0 ? visy[u] : obs.y[0][0];
            }
        }

        const int budget_ms = first ? 800 : 32;
        DEADLINE = Clock::now() + std::chrono::milliseconds(budget_ms);
        TIMEOUT = false;
        NODE_CHECK = 0;
        std::string chosen = greedy_legal(legal, obs);
        Action best = legal.empty() ? Action{0, 0, 0, 0} : parse_action(legal[0]);
        HAVE_BEST = false;
        if (!legal.empty()) {
            for (int depth = 1; depth <= 10; ++depth) {
                Action pick{};
                if (!search_root(obs, depth, pick, 0) || TIMEOUT) break;
                best = pick;
                HAVE_BEST = true;
                BEST_ROOT = pick;
                chosen = format_action(pick);
                if (Clock::now() >= DEADLINE) break;
            }
        }
        bool allowed = legal.empty() && chosen == "ACCEPT-DEFEAT";
        for (const auto& line : legal) {
            if (line == chosen) allowed = true;
        }
        if (!allowed) chosen = greedy_legal(legal, obs);

        if (!legal.empty()) {
            Action played = parse_action(chosen);
            if (played.type == 0) {
                const int tx = obs.x[0][played.unit] + DX[played.d1];
                const int ty = obs.y[0][played.unit] + DY[played.d1];
                if (inb(tx, ty) && obs.h[cid(tx, ty)] == 3) MY_SCORE += 1;
            }
            LAST_MOVE = played;
            HAVE_LAST = true;
        }

        for (int i = 0; i < CELLS; ++i) PREV_H[i] = obs.h[i];
        // Store the pre-move grid for the next fog update: the next observation
        // already includes our build, so keep the grid as seen now and apply LAST_MOVE.
        for (int u = 0; u < UNITS; ++u) {
            PREV_MX[u] = obs.x[0][u];
            PREV_MY[u] = obs.y[0][u];
        }
        HAVE_PREV = true;
        first = false;
        (void)start_clock;
        std::cout << chosen << '\n' << std::flush;
    }
}
