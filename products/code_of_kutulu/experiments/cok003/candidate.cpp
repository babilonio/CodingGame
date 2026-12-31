// COK-003. The online search and offline replay driver share the same transition.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <string>
#include <vector>

namespace kutulu {
using namespace std;
constexpr int N = 480, INF = 4096, WAIT = -1, PLAN = -2, LIGHT = -3, YELL = -4;
enum Phase { SPAWNING, WANDERING, STALKING, RUSHING, STUNNED };
using Actions = array<int, 4>;
struct Board {
    int w, h, n, lonely, group, delay, life;
    vector<string> rows;
    vector<int> shelters, spawns;
    int nb[N][4], degree[N];
    short dist[N][N], man[N][N];
    bool los[N][N];
    int cell(int x, int y) const { return x >= 0 && x < w && y >= 0 && y < h ? y * w + x : -1; }
    bool open(int p) const { return p >= 0 && p < n && rows[p / w][p % w] != '#'; }
    void init() {
        n = w * h;
        shelters.clear();
        spawns.clear();
        const int dx[] = {0, 1, 0, -1}, dy[] = {-1, 0, 1, 0};
        for (int i = 0; i < n; ++i) {
            char c = rows[i / w][i % w];
            if (c == 'U')
                shelters.push_back(i);
            if (c == 'w')
                spawns.push_back(i);
            degree[i] = 0;
            for (int d = 0; d < 4; ++d) {
                int q = cell(i % w + dx[d], i / w + dy[d]);
                nb[i][d] = open(q) ? q : -1;
                degree[i] += open(q);
            }
            for (int j = 0; j < n; ++j) {
                dist[i][j] = INF;
                man[i][j] = abs(i % w - j % w) + abs(i / w - j / w);
                los[i][j] = false;
            }
        }
        for (int i = 0; i < n; ++i)
            if (open(i)) {
                int queue[N] = {i}, end = 1;
                dist[i][i] = 0;
                for (int j = 0; j < end; ++j) {
                    int p = queue[j];
                    for (int q : nb[p])
                        if (q >= 0 && dist[i][q] == INF) {
                            dist[i][q] = dist[i][p] + 1;
                            queue[end++] = q;
                        }
                }
                for (int d = 0; d < 4; ++d)
                    for (int q = i; q >= 0; q = nb[q][d])
                        los[i][q] = true;
            }
    }
    int step(int from, int to, int rot = 0) const {
        if (!open(to) || dist[from][to] == INF)
            return from;
        for (int k = 0; k < 4; ++k) {
            int q = nb[from][(k + rot) & 3];
            if (q >= 0 && dist[q][to] < dist[from][to])
                return q;
        }
        return from;
    }
} b;

// java.util.Random, including the bounded draw rejection rule.
struct Random {
    uint64_t state = 0;
    int draw(int bound) {
        for (;;) {
            state = (state * 25214903917ULL + 11) & ((1ULL << 48) - 1);
            uint64_t x = state >> 17;
            if ((bound & (bound - 1)) == 0)
                return int((x * bound) >> 31);
            if (x - x % bound + bound - 1 < (1ULL << 31))
                return int(x % bound);
        }
    }
};
struct Player {
    int pos = 0, hp = 0, plans = 0, lights = 0, plan = 0, light = 0;
    int used = 0, locked = 0;
    bool spawned = false;
    bool busy() const { return plan || light || locked; }
};
struct Mob {
    int id, pos, timer, phase, target, last;
    bool slash;
};
struct State {
    Player p[4];
    int turn = 0, next = 4, count = 0, energy[8] = {};
    Random rng;
    Mob mobs[84]{};
    int alive() const {
        int n = 0;
        for (auto &a : p)
            n += a.hp > 0;
        return n;
    }
    bool stuck(int i) const {
        for (auto &a : p)
            if (a.locked & (1 << i))
                return true;
        return false;
    }
    int victims(int i) const {
        int mask = 0;
        for (int j = 0; j < 4; ++j)
            if (i != j && p[j].hp && b.man[p[i].pos][p[j].pos] <= 1)
                mask |= 1 << j;
        return mask & ~p[i].used;
    }
    void add(int pos, int owner) {
        if (count >= 84)
            return;
        rng.draw(4);
        mobs[count++] = {next++, pos, owner >= 0 ? 6 : b.delay, SPAWNING, owner, pos, owner >= 0};
    }
    void spawn() {
        int far = -1;
        for (int i = 0; i < 4; ++i)
            if (p[i].hp && !p[i].spawned && p[i].hp < 200) {
                add(p[i].pos, i);
                p[i].spawned = true;
            }
        if (turn % 5)
            return;
        int nearest[8], k = 0;
        for (int q : b.spawns) {
            int d = INF;
            for (auto &a : p)
                if (a.hp)
                    d = min<int>(d, b.man[q][a.pos]);
            nearest[k++] = d;
            far = max(far, d);
        }
        k = 0;
        for (int q : b.spawns)
            if (nearest[k++] == far)
                add(q, -1);
    }
};
struct Events {
    int shelter[4] = {}, heal[4] = {}, wander[4] = {}, slash[4] = {}, fooled[4] = {},
        passive[4] = {};
    int invalid = 0, blocked = 0, fatal[4] = {};
};

// LIGHT adds a fixed entry cost, even under overlapping torches. Stable
// distance buckets preserve the referee's FIFO tie order at unequal costs.
struct Paths {
    int cost[N], first[N];
    void weighted(int src, int turn, const int *light, int n, const State &s, int living) {
        int head[6], tail[6], link[N];
        fill(head, head + 6, -1);
        fill(cost, cost + b.n, INF);
        head[0] = tail[0] = src;
        link[src] = -1;
        cost[src] = 0;
        first[src] = src;
        int left = 1;
        for (int d = 0; left; ++d) {
            int slot = d % 6;
            for (int p = head[slot]; p != -1; p = link[p]) {
                // On first settled explorer, all equal-cost targets have
                // already been queued (strictly positive entry costs).
                for (int j = 0; j < 4; ++j)
                    if ((living & (1 << j)) && s.p[j].pos == p)
                        return;
                --left;
                for (int k = 0; k < 4; ++k) {
                    int q = b.nb[p][(turn + k) & 3];
                    if (q < 0 || cost[q] != INF)
                        continue;
                    int w = 1;
                    for (int j = 0; j < n; ++j)
                        if (b.dist[light[j]][q] <= 5) {
                            w = 5;
                            break;
                        }
                    cost[q] = d + w;
                    first[q] = p == src ? q : first[p];
                    int bucket = cost[q] % 6;
                    if (head[bucket] == -1)
                        head[bucket] = q;
                    else
                        link[tail[bucket]] = q;
                    tail[bucket] = q;
                    link[q] = -1;
                    ++left;
                }
            }
            head[slot] = -1;
        }
    }
};
bool acquire(const State &s, Mob &m, int living) {
    if (m.target >= 0 && !s.p[m.target].hp)
        m.last = m.target = -1;
    if (m.target >= 0 && b.los[m.pos][s.p[m.target].pos]) {
        m.last = s.p[m.target].pos;
        return true;
    }
    int best = INF;
    bool tie = false;
    m.target = -1;
    for (int i = 0; i < 4; ++i)
        if ((living & (1 << i)) && b.los[m.pos][s.p[i].pos]) {
            int d = b.man[m.pos][s.p[i].pos];
            if (d < best) {
                best = d;
                m.target = i;
                tie = false;
            } else if (d == best)
                tie = true;
        }
    if (tie)
        m.target = m.last = -1;
    if (m.target >= 0)
        m.last = s.p[m.target].pos;
    return m.target >= 0;
}
void chase(State &s, Mob &m, int mask, const int *light, int n) {
    int order[4], size = 0, start = 0;
    for (int i = 0; i < 4; ++i)
        if (mask & (1 << i)) {
            order[size] = i;
            if (i == m.target) {
                swap(order[size], order[0]);
                start = 1;
            }
            ++size;
        }
    for (int i = start; i < size - 1; ++i)
        swap(order[i], order[i + s.rng.draw(size - i)]);
    Paths paths;
    if (n)
        paths.weighted(m.pos, s.turn, light, n, s, mask);
    int best = INF, t = -1;
    for (int i = 0; i < size; ++i) {
        int q = s.p[order[i]].pos, d = n ? paths.cost[q] : b.dist[m.pos][q];
        if (d < best) {
            best = d;
            t = order[i];
        }
    }
    if (t >= 0) {
        m.target = t;
        int q = s.p[t].pos;
        m.pos = n ? paths.first[q] : b.step(m.pos, q, s.turn);
    }
}

void advance(State &s, Actions acts, Events *ev = nullptr) {
    s.spawn();
    int living = 0, blocked = 0, light[4], nl = 0, people = 0;
    for (int i = 0; i < 4; ++i) {
        if (s.p[i].hp) {
            living |= 1 << i;
            ++people;
        }
        blocked |= s.p[i].locked;
    }
    // Simultaneous yells. An existing stun prevents a yell, a fresh one does not.
    int fresh[4] = {};
    for (int i = 0; i < 4; ++i)
        if (s.p[i].hp && acts[i] == YELL && !(blocked & (1 << i))) {
            fresh[i] = s.victims(i);
            s.p[i].used |= fresh[i];
            if (ev)
                ev->fooled[i] = fresh[i];
        }
    for (int v : fresh)
        blocked |= v;
    if (ev)
        ev->blocked = blocked & living;
    for (int i = 0; i < 4; ++i) {
        Player &a = s.p[i];
        if (a.hp && !(blocked & (1 << i))) {
            int act = acts[i];
            if (act >= 0)
                a.pos = act;
            if (act == PLAN || act == LIGHT) {
                if (!a.busy() && act == PLAN && a.plans) {
                    a.plan = 4;
                    --a.plans;
                } else if (!a.busy() && act == LIGHT && a.lights) {
                    a.light = 2;
                    --a.lights;
                } else if (ev)
                    ev->invalid |= 1 << i;
            }
        }
        a.locked = fresh[i];
    }
    for (int i = 0; i < 4; ++i) {
        Player &a = s.p[i];
        if (!a.hp)
            continue;
        if (a.light) {
            light[nl++] = a.pos;
            --a.light;
        }
        if (a.plan) {
            --a.plan;
            for (int j = 0; j < 4; ++j)
                if (s.p[j].hp && b.dist[a.pos][s.p[j].pos] <= 2) {
                    a.hp = min(250, a.hp + 3);
                    if (ev)
                        ev->heal[i] += 3;
                    if (i != j) {
                        s.p[j].hp = min(250, s.p[j].hp + 3);
                        if (ev)
                            ev->heal[j] += 3;
                    }
                }
        }
    }
    for (size_t k = 0; k < b.shelters.size(); ++k)
        if (s.energy[k]) {
            for (int i = 0; i < 4; ++i)
                if (s.p[i].hp && s.p[i].pos == b.shelters[k]) {
                    s.p[i].hp = min(250, s.p[i].hp + 5);
                    if (ev)
                        ev->shelter[i] += 5;
                    s.energy[k] = max(0, s.energy[k] - 1);
                }
        }
    int kept = 0;
    for (int k = 0; k < s.count; ++k) {
        Mob m = s.mobs[k];
        bool attack = false;
        switch (m.phase) {
        case SPAWNING:
            if (--m.timer <= 0) {
                m.phase = m.slash ? RUSHING : WANDERING;
                m.timer = b.life;
            }
            break;
        case STUNNED:
            if (--m.timer <= 0) {
                m.phase = WANDERING;
                m.timer = b.life;
            }
            break;
        case STALKING:
            acquire(s, m, living);
            if (--m.timer <= 0) {
                m.phase = RUSHING;
                m.timer = b.life;
            }
            break;
        case RUSHING:
            acquire(s, m, living);
            if (m.last >= 0)
                m.pos = m.last;
            m.target = m.last = -1;
            m.phase = STUNNED;
            m.timer = 6;
            attack = true;
            break;
        default:
            if (m.slash && acquire(s, m, living)) {
                m.phase = STALKING;
                m.timer = 2;
            } else {
                chase(s, m, living, light, nl);
                if (!m.slash) {
                    attack = true;
                    --m.timer;
                }
            }
        }
        bool hit = false;
        if (attack)
            for (int i = 0; i < 4; ++i)
                if ((living & (1 << i)) && s.p[i].pos == m.pos) {
                    hit = true;
                    if (ev && s.p[i].hp > 0 && s.p[i].hp <= 20)
                        ev->fatal[i] = m.slash ? 2 : 1;
                    s.p[i].hp = max(0, s.p[i].hp - 20);
                    if (ev)
                        ++(m.slash ? ev->slash : ev->wander)[i];
                }
        if (m.slash || (!hit && m.timer > 0))
            s.mobs[kept++] = m;
    }
    s.count = kept;
    for (int i = 0; i < 4; ++i)
        if (living & (1 << i)) {
            Player &a = s.p[i];
            int loss = people == 1 ? 50 : b.lonely;
            for (int j = 0; j < 4; ++j)
                if (i != j && (living & (1 << j)) && b.man[a.pos][s.p[j].pos] <= 2)
                    loss = b.group;
            a.hp = max(0, a.hp - loss);
            if (ev)
                ev->passive[i] = loss;
            if (!a.hp)
                a.light = a.plan = 0;
        }
    if (s.turn && s.turn % 50 == 0)
        fill_n(s.energy, b.shelters.size(), 10);
    ++s.turn;
}
} // namespace kutulu
#ifndef KUTULU_LIBRARY
namespace kutulu {
int danger(const State &s, int q, int id) {
    int risk = 0;
    for (int k = 0; k < s.count; ++k) {
        auto &m = s.mobs[k];
        int d = b.dist[q][m.pos];
        if (!m.slash) {
            int eta = d + (m.phase == SPAWNING ? m.timer : 0);
            if (eta <= 1)
                risk += 30;
            else if (eta == 2)
                risk += 6;
            else if (eta == 3)
                risk += 2;
        } else if (m.phase != STUNNED) {
            int eta = m.phase == RUSHING ? 0 : m.phase == WANDERING ? 3 : m.timer;
            if (b.los[q][m.pos] || (q == m.last && m.phase != WANDERING))
                risk += (eta == 0   ? 25
                         : eta == 1 ? 10
                         : eta == 2 ? 4
                                    : 1) *
                        (m.target == id ? 2 : 1);
        }
    }
    return risk;
}
int toward(const State &s, int id, int q) {
    int best = INF;
    for (int j = 0; j < 4; ++j)
        if (j != id && s.p[j].hp)
            best = min<int>(best, b.dist[q][s.p[j].pos]);
    return min(best, 24);
}
double refuge(const State &s, int q) {
    double best = 0;
    int refill = 51 - (s.turn % 50);
    if (s.turn % 50 == 0 && s.turn)
        refill = 1;
    for (size_t k = 0; k < b.shelters.size(); ++k) {
        int d = b.dist[q][b.shelters[k]];
        if (d >= INF)
            continue;
        int energy = s.energy[k];
        if (energy > 0)
            best = max(best, min(energy * 4., 21.) - 1.95 * d);
        if (refill <= 14)
            best = max(best, 15. - 0.65 * refill - 1.7 * max(0, d - refill / 2));
    }
    return best;
}
int predict(const State &s, int id, int style) {
    auto &a = s.p[id];
    int p = a.pos;
    if (!a.hp || s.stuck(id) || style == 0)
        return WAIT;
    int best = p;
    double score = -1e9;
    for (int k = -1; k < 4; ++k) {
        int q = k < 0 ? p : b.nb[p][k];
        if (q < 0)
            continue;
        int d = toward(s, id, q);
        double v =
            -1.3 * danger(s, q, id) - min(12, d) * 0.7 + (d <= 2 ? 3 : 0) + b.degree[q] * 0.55;
        if (style == 2)
            v += refuge(s, q);
        if (style == 3)
            v -= 2.0 * d;
        if (v > score) {
            best = q;
            score = v;
        }
    }
    if (style == 2 && !a.busy() && a.plans && a.hp < 202 && toward(s, id, p) <= 2 &&
        danger(s, p, id) < 7)
        return PLAN;
    return best == p ? WAIT : best;
}
struct Memory {
    State prev;
    int pending[4] = {};
    int fit[4][4] = {};
    int style[4] = {};
    void observe(State &s) {
        for (int i = 0; i < 4; ++i) {
            auto &p = s.p[i];
            p.used |= prev.p[i].used;
            p.locked |= pending[i];
            p.used |= pending[i];
            pending[i] = 0;
            p.spawned = prev.p[i].spawned || (prev.p[i].hp > 0 && prev.p[i].hp < 200);
            if (!p.hp || !prev.p[i].hp) {
                style[i] = 2;
                continue;
            }
            int best = -1;
            for (int k : {2, 1, 3, 0}) {
                int q = predict(prev, i, k);
                int &score = fit[i][k];
                score = score * 9 / 10 + ((q < 0 ? prev.p[i].pos : q) == p.pos ? 10 : 0);
                if (score > best) {
                    style[i] = k;
                    best = score;
                }
            }
        }
        for (int k = 0; k < s.count; ++k) {
            auto &m = s.mobs[k];
            s.next = max(s.next, m.id + 1);
            if (!m.slash)
                continue;
            for (int j = 0; j < prev.count; ++j)
                if (prev.mobs[j].id == m.id) {
                    auto &old = prev.mobs[j];
                    m.last = old.last;
                    if (old.phase == STALKING) {
                        Mob update = old;
                        int living = 0;
                        for (int j = 0; j < 4; ++j)
                            if (s.p[j].hp)
                                living |= 1 << j;
                        acquire(s, update, living);
                        m.last = update.last;
                    }
                }
            if (m.phase == STUNNED)
                m.last = -1;
            if (m.phase == STALKING && m.target >= 0)
                m.last = s.p[m.target].pos;
        }
        prev = s;
    }
};

double value(const State &s, int id) {
    auto &a = s.p[id];
    int rivals = 0, leader = 0, total = 0;
    for (int i = 0; i < 4; ++i)
        if (i != id && s.p[i].hp) {
            ++rivals;
            leader = max(leader, s.p[i].hp);
            total += s.p[i].hp;
        }
    if (!a.hp)
        return rivals ? -10000 + s.turn * 10. - leader : 2000.;
    if (!rivals)
        return 5000. + a.hp;
    int q = a.pos, d = toward(s, id, q);
    double reserve = min(1., a.hp / 45.);
    double v = a.hp + reserve * (a.plans * 14. + a.lights * 1.6) + a.plan * 3.6;
    v -= 0.235 * leader + 0.07 * total;
    v += refuge(s, q) * 0.81 - 0.64 * max(0, d - 2) * (b.lonely - b.group + 0.5);
    v += 0.8 * b.degree[q] - (b.degree[q] < 2 ? 3 : 0);
    // Discount threats well beyond the horizon, but avoid running into dead ends.
    v -= 0.3 * min(36, danger(s, q, id));
    for (int i = 0; i < 4; ++i)
        if (i != id && s.p[i].hp) {
            auto &o = s.p[i];
            int range = b.dist[q][o.pos];
            if (range <= 2)
                v += 0.8 * (a.plan + o.plan);
            if (range <= 1 && !(o.used & (1 << id)))
                v -= 1.4 + (danger(s, q, id) >= 5 ? 4 : 0);
            if (o.locked & (1 << id))
                v -= 2;
        }
    return v;
}

struct Branch {
    State state;
    double history = 0, score = 0;
    int first = WAIT;
};
using Clock = chrono::steady_clock;
int choose(const State &root, int id, const Memory &mem, Clock::time_point deadline) {
    if (root.stuck(id) || root.alive() <= 1)
        return WAIT;
    constexpr int width = 18;
    vector<Branch> beam(1), next;
    beam[0].state = root;
    beam.reserve(width);
    next.reserve(width * 8);
    int fallback = WAIT;
    for (int depth = 0; depth < 7; ++depth) {
        next.clear();
        for (auto &parent : beam) {
            if (Clock::now() >= deadline)
                return fallback;
            auto &s = parent.state;
            auto &a = s.p[id];
            if (!a.hp || s.alive() <= 1 || s.turn > 200) {
                next.push_back(parent);
                continue;
            }
            Actions acts{};
            for (int j = 0; j < 4; ++j)
                if (j != id)
                    acts[j] = predict(s, j, mem.style[j]);
            int options[8] = {WAIT}, count = 1;
            if (!s.stuck(id)) {
                for (int q : b.nb[a.pos])
                    if (q >= 0)
                        options[count++] = q;
                if (!a.busy()) {
                    if (a.plans && a.hp < 242)
                        options[count++] = PLAN;
                    if (a.lights && s.count && danger(s, a.pos, id) < 30)
                        options[count++] = LIGHT;
                }
                if (s.victims(id))
                    options[count++] = YELL;
            }
            for (int k = 0; k < count; ++k) {
                if (Clock::now() >= deadline)
                    return fallback;
                int act = acts[id] = options[k];
                next.push_back(parent);
                auto &child = next.back();
                if (!depth)
                    child.first = act;
                advance(child.state, acts);
                auto &me = child.state.p[id];
                double score = value(child.state, id);
                // Intermediate safety and actual damage break endpoint ties. Penalize
                // exposing a new YELL opportunity when the opponent can force a hit.
                double step = me.hp - a.hp;
                if (act == YELL)
                    step -= 1.5;
                if (act == LIGHT)
                    step -= 1;
                if (act == PLAN)
                    step += a.hp < 55 ? 5 : 1;
                if (me.hp && danger(child.state, me.pos, id) >= 6) {
                    for (int j = 0; j < 4; ++j)
                        if (j != id && child.state.p[j].hp && (child.state.victims(j) & (1 << id)))
                            step -= 8;
                }
                child.history += step * (7 - depth) * 0.047;
                child.score = score + child.history;
            }
        }
        stable_sort(next.begin(), next.end(),
                    [](const Branch &a, const Branch &c) { return a.score > c.score; });
        if (next.empty())
            return fallback;
        fallback = next.front().first;
        beam.clear();
        // Keep distinct routes and resource profiles rather than many permutations
        // of waits leading to the same square.
        for (auto &node : next) {
            auto &a = node.state.p[id];
            int duplicates = 0;
            for (auto &other : beam) {
                auto &o = other.state.p[id];
                if (a.pos == o.pos && a.plans == o.plans && a.light == o.light && a.used == o.used)
                    ++duplicates;
            }
            if (duplicates < 2)
                beam.push_back(node);
            if (beam.size() == width)
                break;
        }
    }
    return fallback;
}
string name(int act) {
    if (act >= 0)
        return "MOVE " + to_string(act % b.w) + " " + to_string(act / b.w);
    return act == PLAN ? "PLAN" : act == LIGHT ? "LIGHT" : act == YELL ? "YELL" : "WAIT";
}

// Unindexed explorer streams do not supply a reliable four-seat identity.
// Use a movement-only policy without storing per-seat history on those inputs.
int simple(int pos, const vector<int> &others, const State &s) {
    auto threat = [&](int q) {
        int best = INF;
        for (int i = 0; i < s.count; ++i)
            best = min<int>(best, b.man[q][s.mobs[i].pos]);
        return best;
    };
    int dangerHere = threat(pos), target = -1, near = INF;
    for (int q : others)
        if (b.man[pos][q] < near) {
            near = b.man[pos][q];
            target = q;
        }
    if (dangerHere > 3 && (near <= 2 || target < 0))
        return WAIT;
    int best = WAIT;
    for (int d : {0, 3, 1, 2}) {
        int q = b.nb[pos][d];
        if (q < 0)
            continue;
        if (threat(pos) <= 3) {
            if (threat(q) > dangerHere) {
                best = q;
                dangerHere = threat(q);
            }
        } else if (target >= 0 && b.man[q][target] < near) {
            best = q;
            near = b.man[q][target];
        }
    }
    return best;
}
int run() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    if (!(cin >> b.w >> b.h) || b.w <= 0 || b.w > 24 || b.h <= 0 || b.h > 20)
        return 0;
    b.rows.resize(b.h);
    for (auto &row : b.rows)
        if (!(cin >> row) || int(row.size()) != b.w)
            return 0;
    if (!(cin >> b.lonely >> b.group >> b.delay >> b.life))
        return 0;
    b.init();
    if (b.shelters.size() > 8 || b.spawns.size() > 8)
        return 0;
    Memory mem;
    int count;
    for (int turn = 0; cin >> count; ++turn) {
        auto deadline = Clock::now() + chrono::milliseconds(12);
        State s;
        s.turn = turn;
        s.rng.state = uint64_t(turn + 17) * 379327;
        int me = -1, pos = -1;
        bool indexed = true;
        vector<int> others;
        for (int k = 0; k < count; ++k) {
            string type;
            int id, x, y, a, c, d;
            if (!(cin >> type >> id >> x >> y >> a >> c >> d))
                return 0;
            int q = b.cell(x, y);
            if (type == "EFFECT_YELL" && c >= 0 && c < 4 && d >= 0 && d < 4) {
                s.p[c].used |= 1 << d;
                s.p[c].locked |= 1 << d;
                continue;
            }
            if (!b.open(q))
                continue;
            if (type == "EXPLORER") {
                if (!k) {
                    me = id;
                    pos = q;
                } else
                    others.push_back(q);
                if (id < 0 || id >= 4) {
                    indexed = false;
                    continue;
                }
                s.p[id] = {q, a, c, d};
            } else if (type == "SLASHER" || type == "WANDERER") {
                if (s.count < 84)
                    s.mobs[s.count++] = {
                        id, q, a, c, d >= 0 && d < 4 ? d : -1, q, type == "SLASHER"};
            } else if (type == "EFFECT_SHELTER") {
                for (size_t i = 0; i < b.shelters.size(); ++i)
                    if (b.shelters[i] == q)
                        s.energy[i] = a;
            } else if (c >= 0 && c < 4) {
                if (type == "EFFECT_PLAN")
                    s.p[c].plan = a;
                if (type == "EFFECT_LIGHT")
                    s.p[c].light = a;
            }
        }
        int answer = WAIT;
        if (pos >= 0 && indexed && me >= 0 && me < 4) {
            mem.observe(s);
            answer = choose(s, me, mem, deadline);
            // YELL persists for its caster even when the victim dies and the effect is hidden.
            mem.pending[me] = answer == YELL ? s.victims(me) : 0;
        } else if (pos >= 0)
            answer = simple(pos, others, s);
        cout << name(answer) << '\n' << flush;
    }
    return 0;
}
} // namespace kutulu
int main() { return kutulu::run(); }
#endif
