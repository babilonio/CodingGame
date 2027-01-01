// WW-010: WW-008 plus always-on lock avoidance, push pressure, and optional node-budget search.
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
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
static bool ALLOW_PUSH = false;
static int NODE_CHECK = 0;
static int EVAL_NODES = 0;
static int NODES_USED = 0;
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
static uint8_t PAIR_SEEN[MAXC * MAXC];
static uint64_t Z_H[MAXC][6];
static uint64_t Z_U[2][2][MAXC];
static uint64_t Z_SIDE;
static uint64_t Z_SCORE[2][64];
static bool Z_READY = false;
static constexpr int TT_BITS = 16;
static constexpr int TT_SIZE = 1 << TT_BITS;
struct TTEntry {
    uint64_t key;
    int depth;
    int value;
    int flag;  // 0 exact, 1 lower, 2 upper
    Action move;
    bool has_move;
};
static TTEntry TT[TT_SIZE];
static Action KILLER[16][2];
static int HISTORY[2][2][8][8];

static uint64_t splitmix(uint64_t& x) {
    x += 0x9e3779b97f4a7c15ULL;
    uint64_t z = x;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

static void init_zobrist() {
    if (Z_READY) return;
    uint64_t seed = 0xC0FFEE1234ULL;
    for (int i = 0; i < MAXC; ++i)
        for (int h = 0; h < 6; ++h) Z_H[i][h] = splitmix(seed);
    for (int p = 0; p < 2; ++p)
        for (int u = 0; u < 2; ++u)
            for (int i = 0; i < MAXC; ++i) Z_U[p][u][i] = splitmix(seed);
    Z_SIDE = splitmix(seed);
    for (int p = 0; p < 2; ++p)
        for (int s = 0; s < 64; ++s) Z_SCORE[p][s] = splitmix(seed);
    Z_READY = true;
}

static uint64_t hash_state(const State& s) {
    uint64_t key = s.side ? Z_SIDE : 0;
    for (int i = 0; i < CELLS; ++i) {
        const int h = s.h[i] < 0 ? 5 : s.h[i];
        key ^= Z_H[i][h];
    }
    for (int p = 0; p < 2; ++p)
        for (int u = 0; u < s.n; ++u)
            key ^= Z_U[p][u][s.y[p][u] * SIZE + s.x[p][u]];
    key ^= Z_SCORE[0][s.score[0] & 63];
    key ^= Z_SCORE[1][s.score[1] & 63];
    return key;
}

static inline int cid(int x, int y) { return y * SIZE + x; }
static inline bool inb(int x, int y) { return x >= 0 && y >= 0 && x < SIZE && y < SIZE; }
static inline int cheb(int x1, int y1, int x2, int y2) {
    return std::max(std::abs(x1 - x2), std::abs(y1 - y2));
}

static int dir_id(const std::string& name) {
    for (int i = 0; i < 8; ++i) if (name == DNAME[i]) return i;
    return -1;
}

static inline bool valid_push(int target, int push) {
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

static inline int unit_at(const State& s, int x, int y) {
    for (int p = 0; p < 2; ++p)
        for (int u = 0; u < s.n; ++u)
            if (s.x[p][u] == x && s.y[p][u] == y) return (p << 2) | u;
    return -1;
}

static inline bool visible_to(const State& s, int observer, int p, int u) {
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

static inline bool apply(State& s, int seat, const Action& a, bool fog_self) {
    return a.type == 0 ? apply_move(s, seat, a, fog_self) : apply_push(s, seat, a, fog_self);
}

// Fast move generator without copying State.
static void gen_moves(const State& s, int seat, std::vector<Action>& out, bool fog_self) {
    out.clear();
    for (int u = 0; u < s.n; ++u) {
        const int x = s.x[seat][u], y = s.y[seat][u];
        const int ch = s.h[cid(x, y)];
        const int self_id = (seat << 2) | u;
        for (int d1 = 0; d1 < 8; ++d1) {
            const int tx = x + DX[d1], ty = y + DY[d1];
            if (!inb(tx, ty)) continue;
            const int th = s.h[cid(tx, ty)];
            if (th < 0 || th >= 4) continue;
            const int occ1 = unit_at(s, tx, ty);
            if (occ1 < 0) {
                if (th <= ch + 1) {
                    for (int d2 = 0; d2 < 8; ++d2) {
                        const int px = tx + DX[d2], py = ty + DY[d2];
                        if (!inb(px, py)) continue;
                        const int ph = s.h[cid(px, py)];
                        if (ph < 0 || ph >= 4) continue;
                        const int occ2 = unit_at(s, px, py);
                        if (occ2 >= 0 && occ2 != self_id) {
                            const int op = occ2 >> 2, ou = occ2 & 3;
                            if (!(fog_self && op != seat && !visible_to(s, seat, op, ou))) continue;
                        }
                        out.push_back({0, u, d1, d2});
                    }
                }
            } else if (ALLOW_PUSH && (occ1 >> 2) != seat) {
                for (int d2 = 0; d2 < 8; ++d2) {
                    if (!valid_push(d1, d2)) continue;
                    const int px = tx + DX[d2], py = ty + DY[d2];
                    if (!inb(px, py)) continue;
                    const int to_h = s.h[cid(px, py)];
                    if (to_h < 0 || to_h >= 4 || to_h > th + 1) continue;
                    const int occ2 = unit_at(s, px, py);
                    if (occ2 >= 0) {
                        const int bp = occ2 >> 2, bu = occ2 & 3;
                        if (!(fog_self && bp != seat && !visible_to(s, seat, bp, bu))) continue;
                    }
                    out.push_back({1, u, d1, d2});
                }
            }
        }
    }
}

static int count_legal(const State& s, int seat) {
    int count = 0;
    for (int u = 0; u < s.n; ++u) {
        const int x = s.x[seat][u], y = s.y[seat][u];
        const int ch = s.h[cid(x, y)];
        const int self_id = (seat << 2) | u;
        for (int d1 = 0; d1 < 8; ++d1) {
            const int tx = x + DX[d1], ty = y + DY[d1];
            if (!inb(tx, ty)) continue;
            const int th = s.h[cid(tx, ty)];
            if (th < 0 || th >= 4) continue;
            const int occ1 = unit_at(s, tx, ty);
            if (occ1 < 0) {
                if (th <= ch + 1) {
                    for (int d2 = 0; d2 < 8; ++d2) {
                        const int px = tx + DX[d2], py = ty + DY[d2];
                        if (!inb(px, py)) continue;
                        const int ph = s.h[cid(px, py)];
                        if (ph < 0 || ph >= 4) continue;
                        const int occ2 = unit_at(s, px, py);
                        if (occ2 >= 0 && occ2 != self_id) continue;
                        ++count;
                    }
                }
            } else if (ALLOW_PUSH && (occ1 >> 2) != seat) {
                for (int d2 = 0; d2 < 8; ++d2) {
                    if (!valid_push(d1, d2)) continue;
                    const int px = tx + DX[d2], py = ty + DY[d2];
                    if (!inb(px, py)) continue;
                    const int to_h = s.h[cid(px, py)];
                    if (to_h < 0 || to_h >= 4 || to_h > th + 1) continue;
                    if (unit_at(s, px, py) >= 0) continue;
                    ++count;
                }
            }
        }
    }
    return count;
}

static inline int mobility(const State& s, int seat, int u) {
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
            const int cur_id = cid(x, y);
            const int ch = s.h[cur_id];
            const int nd = dist[p][cur_id] + 1;
            for (int d = 0; d < 8; ++d) {
                const int nx = x + DX[d], ny = y + DY[d];
                if (!inb(nx, ny)) continue;
                const int nid = cid(nx, ny);
                const int nh = s.h[nid];
                if (nh < 0 || nh >= 4 || nh > ch + 1) continue;
                if (dist[p][nid] <= nd) continue;
                dist[p][nid] = nd;
                qx[qt] = nx;
                qy[qt] = ny;
                ++qt;
            }
        }
    }
    mine = theirs = 0;
    for (int i = 0; i < CELLS; ++i) {
        if (s.h[i] < 0 || s.h[i] >= 4) continue;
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
    const int my_legal = count_legal(s, root);
    const int op_legal = count_legal(s, opp);
    value += 20 * (my_legal - op_legal);
    if (my_legal == 0 && op_legal > 0) {
        value -= 20000;
        if (s.score[root] >= s.score[opp]) value -= 20000;
    }
    if (op_legal == 0 && my_legal > 0) value += 800 + 24 * my_legal;
    if (s.score[root] >= s.score[opp] && my_legal < 10) value -= 160 * (10 - my_legal);
    return value;
}

static inline int move_score(const State& s, int seat, const Action& a) {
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
        value += 40;
        const int tx = s.x[seat][a.unit] + DX[a.d1];
        const int ty = s.y[seat][a.unit] + DY[a.d1];
        if (inb(tx, ty)) {
            value += s.h[cid(tx, ty)] * 10;
            if (s.h[cid(tx, ty)] == 3) value += 700;
        }
    }
    return value;
}

static inline bool same_action(const Action& a, const Action& b) {
    return a.type == b.type && a.unit == b.unit && a.d1 == b.d1 && a.d2 == b.d2;
}

static int order_score(const State& s, int seat, const Action& a, const Action* tt_move, int depth) {
    int value = move_score(s, seat, a);
    if (tt_move && same_action(a, *tt_move)) value += 20000;
    const int slot = depth < 15 ? depth : 15;
    if (same_action(a, KILLER[slot][0])) value += 8000;
    else if (same_action(a, KILLER[slot][1])) value += 4000;
    value += HISTORY[a.type][a.unit][a.d1][a.d2];
    return value;
}

static int alphabeta(State s, int depth, int alpha, int beta, int root) {
    ++NODES_USED;
    if (EVAL_NODES > 0) {
        if (NODES_USED >= EVAL_NODES) {
            TIMEOUT = true;
            return 0;
        }
    } else if ((++NODE_CHECK & 127) == 0 && Clock::now() >= DEADLINE) {
        TIMEOUT = true;
        return 0;
    }
    if (depth == 0) return evaluate(s, root);
    const int alpha0 = alpha, beta0 = beta;
    const uint64_t key = hash_state(s);
    TTEntry& slot_tt = TT[key & (TT_SIZE - 1)];
    Action tt_move{};
    bool have_tt_move = false;
    if (slot_tt.key == key) {
        if (slot_tt.has_move) {
            tt_move = slot_tt.move;
            have_tt_move = true;
        }
        if (slot_tt.depth >= depth) {
            if (slot_tt.flag == 0) return slot_tt.value;
            if (slot_tt.flag == 1 && slot_tt.value > alpha) alpha = slot_tt.value;
            if (slot_tt.flag == 2 && slot_tt.value < beta) beta = slot_tt.value;
            if (alpha >= beta) return slot_tt.value;
        }
    }
    std::vector<Action> moves;
    moves.reserve(64);
    gen_moves(s, s.side, moves, false);
    if (moves.empty()) {
        s.side ^= 1;
        gen_moves(s, s.side, moves, false);
        if (moves.empty()) return evaluate(s, root);
        return alphabeta(s, depth, alpha, beta, root);
    }
    const int seat = s.side;
    std::sort(moves.begin(), moves.end(), [&](const Action& a, const Action& b) {
        return order_score(s, seat, a, have_tt_move ? &tt_move : nullptr, depth)
             > order_score(s, seat, b, have_tt_move ? &tt_move : nullptr, depth);
    });
    const bool maximizing = s.side == root;
    int best = maximizing ? -INF : INF;
    Action best_move = moves[0];
    for (const Action& mv : moves) {
        State nxt = s;
        apply(nxt, s.side, mv, false);
        const int value = alphabeta(nxt, depth - 1, alpha, beta, root);
        if (TIMEOUT) return 0;
        if (maximizing) {
            if (value > best) {
                best = value;
                best_move = mv;
            }
            if (best > alpha) alpha = best;
        } else {
            if (value < best) {
                best = value;
                best_move = mv;
            }
            if (best < beta) beta = best;
        }
        if (beta <= alpha) {
            const int slot = depth < 15 ? depth : 15;
            if (!same_action(KILLER[slot][0], mv)) {
                KILLER[slot][1] = KILLER[slot][0];
                KILLER[slot][0] = mv;
            }
            HISTORY[mv.type][mv.unit][mv.d1][mv.d2] += depth * depth;
            break;
        }
    }
    if (!TIMEOUT) {
        slot_tt.key = key;
        slot_tt.depth = depth;
        slot_tt.value = best;
        slot_tt.move = best_move;
        slot_tt.has_move = true;
        if (best <= alpha0) slot_tt.flag = 2;
        else if (best >= beta0) slot_tt.flag = 1;
        else slot_tt.flag = 0;
    }
    return best;
}

static bool search_root(State s, int depth, const std::vector<Action>& legal_actions, Action& best_move, int root) {
    if (legal_actions.empty()) return false;
    std::vector<Action> moves = legal_actions;
    std::sort(moves.begin(), moves.end(), [&](const Action& a, const Action& b) {
        int sa = order_score(s, root, a, HAVE_BEST ? &BEST_ROOT : nullptr, depth);
        int sb = order_score(s, root, b, HAVE_BEST ? &BEST_ROOT : nullptr, depth);
        if (HAVE_BEST && same_action(a, BEST_ROOT)) sa += 10000;
        if (HAVE_BEST && same_action(b, BEST_ROOT)) sb += 10000;
        return sa > sb;
    });
    int alpha = -INF, beta = INF, best = -INF;
    Action pick = moves[0];
    for (const Action& mv : moves) {
        State nxt = s;
        if (!apply(nxt, root, mv, true)) {
            nxt.side ^= 1;
        }
        const int value = alphabeta(nxt, depth - 1, alpha, beta, root);
        if (TIMEOUT) return false;
        if (value > best) {
            best = value;
            pick = mv;
        }
        if (best > alpha) alpha = best;
    }
    best_move = pick;
    return true;
}

static inline uint32_t pack_pair(int x0, int y0, int x1, int y1) {
    return uint32_t(x0) | (uint32_t(y0) << 4) | (uint32_t(x1) << 8) | (uint32_t(y1) << 12);
}

static inline void unpack_pair(uint32_t p, int& x0, int& y0, int& x1, int& y1) {
    x0 = p & 15;
    y0 = (p >> 4) & 15;
    x1 = (p >> 8) & 15;
    y1 = (p >> 12) & 15;
}

static inline bool occupied_by_me(const int mx[2], const int my[2], int n, int x, int y) {
    for (int i = 0; i < n; ++i) if (mx[i] == x && my[i] == y) return true;
    return false;
}

static inline bool fog_cell_ok(const int mx[2], const int my[2], int n, int x, int y, int h) {
    if (!inb(x, y) || h < 0 || h >= 4) return false;
    if (occupied_by_me(mx, my, n, x, y)) return false;
    for (int i = 0; i < n; ++i)
        if (cheb(mx[i], my[i], x, y) <= 1) return false;
    return true;
}

static void reset_pairs(const State& obs, const int visx[2], const int visy[2]) {
    PAIRS.clear();
    if (UNITS == 1) {
        if (visx[0] >= 0) {
            PAIRS.push_back(pack_pair(visx[0], visy[0], 0, 0));
            return;
        }
        for (int y = 0; y < SIZE; ++y)
            for (int x = 0; x < SIZE; ++x)
                if (fog_cell_ok(obs.x[0], obs.y[0], UNITS, x, y, obs.h[cid(x, y)]))
                    PAIRS.push_back(pack_pair(x, y, 0, 0));
        return;
    }
    if (visx[0] >= 0 && visx[1] >= 0) {
        PAIRS.push_back(pack_pair(visx[0], visy[0], visx[1], visy[1]));
        return;
    }
    std::vector<std::pair<int, int>> c0, c1;
    if (visx[0] >= 0) c0.push_back({visx[0], visy[0]});
    else {
        for (int y = 0; y < SIZE; ++y)
            for (int x = 0; x < SIZE; ++x)
                if (fog_cell_ok(obs.x[0], obs.y[0], UNITS, x, y, obs.h[cid(x, y)]))
                    c0.push_back({x, y});
    }
    if (visx[1] >= 0) c1.push_back({visx[1], visy[1]});
    else {
        for (int y = 0; y < SIZE; ++y)
            for (int x = 0; x < SIZE; ++x)
                if (fog_cell_ok(obs.x[0], obs.y[0], UNITS, x, y, obs.h[cid(x, y)]))
                    c1.push_back({x, y});
    }
    for (auto [x0, y0] : c0) {
        for (auto [x1, y1] : c1) {
            if (x0 == x1 && y0 == y1) continue;
            PAIRS.push_back(pack_pair(x0, y0, x1, y1));
            if (PAIRS.size() >= 256) return;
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

static void update_pairs(const State& obs, const int visx[2], const int visy[2], Clock::time_point pair_deadline) {
    if (UNITS == 1 && visx[0] >= 0) {
        PAIRS.clear();
        PAIRS.push_back(pack_pair(visx[0], visy[0], 0, 0));
        return;
    }
    if (UNITS == 2 && visx[0] >= 0 && visx[1] >= 0) {
        PAIRS.clear();
        PAIRS.push_back(pack_pair(visx[0], visy[0], visx[1], visy[1]));
        return;
    }
    if (!HAVE_PREV || PAIRS.empty()) {
        reset_pairs(obs, visx, visy);
        return;
    }
    std::memset(PAIR_SEEN, 0, sizeof(PAIR_SEEN));
    std::vector<uint32_t> next;
    next.reserve(256);
    std::vector<Action> enemy_moves;
    enemy_moves.reserve(96);
    bool aborted = false;
    for (size_t idx = 0; idx < PAIRS.size(); ++idx) {
        if ((idx & 7) == 0 && Clock::now() >= pair_deadline) {
            aborted = true;
            break;
        }
        int x0, y0, x1, y1;
        unpack_pair(PAIRS[idx], x0, y0, x1, y1);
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
            if (same_obs(s, obs, visx, visy)) {
                int id0 = cid(s.x[1][0], s.y[1][0]);
                int id1 = UNITS == 2 ? cid(s.x[1][1], s.y[1][1]) : 0;
                int flat = id0 * CELLS + id1;
                if (!PAIR_SEEN[flat]) {
                    PAIR_SEEN[flat] = 1;
                    next.push_back(pack_pair(s.x[1][0], s.y[1][0], UNITS == 2 ? s.x[1][1] : 0,
                                             UNITS == 2 ? s.y[1][1] : 0));
                }
            }
            continue;
        }
        for (const Action& mv : enemy_moves) {
            State t = s;
            apply(t, 1, mv, true);
            if (!same_obs(t, obs, visx, visy)) continue;
            int id0 = cid(t.x[1][0], t.y[1][0]);
            int id1 = UNITS == 2 ? cid(t.x[1][1], t.y[1][1]) : 0;
            int flat = id0 * CELLS + id1;
            if (!PAIR_SEEN[flat]) {
                PAIR_SEEN[flat] = 1;
                next.push_back(pack_pair(t.x[1][0], t.y[1][0], UNITS == 2 ? t.x[1][1] : 0,
                                         UNITS == 2 ? t.y[1][1] : 0));
                if (next.size() >= 256) break;
            }
        }
        if (next.size() >= 256) break;
    }
    if (next.empty() || (aborted && next.size() < 4)) reset_pairs(obs, visx, visy);
    else PAIRS.swap(next);
}

static void place_enemies(State& s, const int visx[2], const int visy[2]) {
    if (PAIRS.empty()) return;
    uint32_t chosen = PAIRS[0];
    int worst = INF;
    const int limit = std::min<int>(PAIRS.size(), 16);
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

static Action greedy_legal(const std::vector<Action>& legal, const State& s) {
    Action best = legal[0];
    int best_score = -INF;
    for (const auto& a : legal) {
        int value = move_score(s, 0, a);
        if (a.type == 0) {
            const int tx = s.x[0][a.unit] + DX[a.d1];
            const int ty = s.y[0][a.unit] + DY[a.d1];
            if (inb(tx, ty) && s.h[cid(tx, ty)] == 3) value += 1000;
        }
        State nxt = s;
        if (apply(nxt, 0, a, true)) {
            const int left = count_legal(nxt, 0);
            value += 4 * left;
            if (left == 0) value -= 2000;
        }
        if (value > best_score) {
            best_score = value;
            best = a;
        }
    }
    return best;
}

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    if (!(std::cin >> SIZE >> UNITS)) return 0;
    CELLS = SIZE * SIZE;
    ALLOW_PUSH = (UNITS >= 2);
    init_zobrist();
    bool first = true;
    while (true) {
        State obs;
        obs.size = SIZE;
        obs.n = UNITS;
        obs.side = 0;
        obs.score[0] = MY_SCORE;
        obs.score[1] = EN_SCORE;
        for (int i = 0; i < CELLS; ++i) obs.h[i] = -1;
        std::string row0;
        if (!(std::cin >> row0)) return 0;
        const auto turn_start = Clock::now();
        for (int x = 0; x < SIZE; ++x) obs.h[cid(x, 0)] = row0[x] == '.' ? -1 : row0[x] - '0';
        for (int y = 1; y < SIZE; ++y) {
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
        std::vector<Action> legal;
        legal.reserve(count);
        for (int i = 0; i < count; ++i) {
            std::string atype, d1s, d2s;
            int idx = 0;
            if (!(std::cin >> atype >> idx >> d1s >> d2s)) return 0;
            Action a{atype[0] == 'P' ? 1 : 0, idx, dir_id(d1s), dir_id(d2s)};
            if (a.type == 1) ALLOW_PUSH = true;
            legal.push_back(a);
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

        if (const char* raw = std::getenv("WW_EVAL_NODES")) {
            EVAL_NODES = std::max(0, std::atoi(raw));
        }
        const int budget_ms = first ? 500 : 32;
        DEADLINE = turn_start + std::chrono::milliseconds(budget_ms);
        const auto pair_deadline = turn_start + std::chrono::milliseconds(first ? 60 : 6);

        update_pairs(obs, visx, visy, pair_deadline);
        place_enemies(obs, visx, visy);
        for (int u = 0; u < UNITS; ++u) {
            if (obs.x[1][u] < 0) {
                obs.x[1][u] = visx[u] >= 0 ? visx[u] : obs.x[0][0];
                obs.y[1][u] = visy[u] >= 0 ? visy[u] : obs.y[0][0];
            }
        }

        TIMEOUT = false;
        NODE_CHECK = 0;
        NODES_USED = 0;
        std::memset(TT, 0, sizeof(TT));
        std::memset(KILLER, 0, sizeof(KILLER));
        std::memset(HISTORY, 0, sizeof(HISTORY));
        std::string chosen = "ACCEPT-DEFEAT";
        if (!legal.empty()) {
            Action best = greedy_legal(legal, obs);
            if (legal.size() > 1) {
                HAVE_BEST = false;
                for (int depth = 1; depth <= 12; ++depth) {
                    Action pick{};
                    if (!search_root(obs, depth, legal, pick, 0) || TIMEOUT) break;
                    best = pick;
                    HAVE_BEST = true;
                    BEST_ROOT = pick;
                    if (EVAL_NODES > 0) {
                        if (NODES_USED >= EVAL_NODES) break;
                    } else if (Clock::now() >= DEADLINE) {
                        break;
                    }
                }
            }
            auto worst_left = [&](const Action& a) {
                int worst = INF;
                const int limit = PAIRS.empty() ? 1 : std::min<int>(PAIRS.size(), 16);
                for (int i = 0; i < limit; ++i) {
                    State nxt = obs;
                    if (!PAIRS.empty()) {
                        int x0, y0, x1, y1;
                        unpack_pair(PAIRS[i], x0, y0, x1, y1);
                        nxt.x[1][0] = x0;
                        nxt.y[1][0] = y0;
                        if (UNITS == 2) {
                            nxt.x[1][1] = x1;
                            nxt.y[1][1] = y1;
                        }
                    }
                    apply(nxt, 0, a, true);
                    worst = std::min(worst, count_legal(nxt, 0));
                }
                return worst;
            };
            if (worst_left(best) == 0) {
                Action alt = best;
                int best_left = 0;
                int best_value = -INF;
                for (const Action& a : legal) {
                    const int left = worst_left(a);
                    int value = left * 30 + move_score(obs, 0, a);
                    if (a.type == 0) {
                        const int tx = obs.x[0][a.unit] + DX[a.d1];
                        const int ty = obs.y[0][a.unit] + DY[a.d1];
                        if (inb(tx, ty) && obs.h[cid(tx, ty)] == 3) value += 1000;
                    }
                    if (left > best_left || (left == best_left && value > best_value)) {
                        best_left = left;
                        best_value = value;
                        alt = a;
                    }
                }
                if (best_left > 0) best = alt;
            }
            chosen = format_action(best);
            if (best.type == 0) {
                const int tx = obs.x[0][best.unit] + DX[best.d1];
                const int ty = obs.y[0][best.unit] + DY[best.d1];
                if (inb(tx, ty) && obs.h[cid(tx, ty)] == 3) MY_SCORE += 1;
            }
            LAST_MOVE = best;
            HAVE_LAST = true;
        }

        for (int i = 0; i < CELLS; ++i) PREV_H[i] = obs.h[i];
        for (int u = 0; u < UNITS; ++u) {
            PREV_MX[u] = obs.x[0][u];
            PREV_MY[u] = obs.y[0][u];
        }
        HAVE_PREV = true;
        first = false;
        std::cout << chosen << '\n' << std::flush;
    }
}
