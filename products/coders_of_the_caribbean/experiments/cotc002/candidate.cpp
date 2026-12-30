// COTC-002. Individual route beams followed by simultaneous fleet rollouts.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <map>
#include <string>
#include <vector>
using namespace std;

constexpr int W = 23, H = 21, stride = W + 6, N = stride * (H + 6);
constexpr int horizon = 6;
int at(int x, int y) { return (y + 3) * stride + x + 3; }
int X(int p) { return p % stride - 3; }
int Y(int p) { return p / stride - 3; }
bool inside(int p) { return X(p) >= 0 && X(p) < W && Y(p) >= 0 && Y(p) < H; }
int nearCell[N][6];
unsigned char dist[N][N];
void init() {
    for (int p = 0; p < N; ++p) {
        int shift = Y(p) & 1;
        int offset[] = {1,  shift - stride,     shift - 1 - stride,
                        -1, shift - 1 + stride, shift + stride};
        for (int a = 0; a < 6; ++a)
            nearCell[p][a] = p + offset[a];
        for (int q = 0; q < N; ++q) {
            int dx = X(p) - ((Y(p) - shift) / 2) - X(q) + (Y(q) - (Y(q) & 1)) / 2;
            int dy = Y(p) - Y(q);
            dist[p][q] = max({abs(dx), abs(dy), abs(dx + dy)});
        }
    }
}

enum Action { COAST, UP, DOWN, LEFT, RIGHT };
struct Pose {
    int p, dir, speed;
    int bow() const { return nearCell[p][dir]; }
    int stern() const { return nearCell[p][(dir + 3) % 6]; }
    array<int, 3> hull() const { return {p, bow(), stern()}; }
    void step() {
        if (inside(bow()))
            p = bow();
        else
            speed = 0;
    }
    void advance() {
        for (int i = 0; i < speed; ++i)
            step();
    }
};
struct Ship {
    int id, hp;
    Pose pose;
};
using Fleet = array<Pose, 6>;
using Orders = array<int, 6>;

bool contains(Pose h, int p) { return h.p == p || h.bow() == p || h.stern() == p; }
bool overlaps(Pose a, Pose b) {
    return contains(a, b.p) || contains(a, b.bow()) || contains(a, b.stern());
}
int separation(Pose a, int p) { return min({dist[a.p][p], dist[a.bow()][p], dist[a.stern()][p]}); }

// Referee.moveShips/rotateShips. Mark every collision before reverting any
// proposal. Each effective pass cancels at least one move or rotation.
template <class Contact> void resolve(Fleet &f, int n, const Orders &order, Contact contact) {
    for (int i = 0; i < n; ++i)
        f[i].speed += (order[i] == UP) - (order[i] == DOWN);
    for (int stage = 1; stage <= 3; ++stage) {
        Fleet next = f;
        bool rotation = stage == 3;
        for (int i = 0; i < n; ++i) {
            auto &p = next[i];
            if (rotation)
                p.dir = (p.dir + (order[i] == LEFT ? 1 : order[i] == RIGHT ? 5 : 0)) % 6;
            else if (p.speed >= stage)
                p.step();
        }
        for (int pass = 0; pass < n; ++pass) {
            unsigned cancelled = 0;
            for (int i = 0; i < n; ++i)
                for (int j = 0; j < n; ++j)
                    if (i != j) {
                        if (rotation ? overlaps(next[i], next[j])
                                     : contains(next[j], next[i].bow())) {
                            cancelled |= 1u << i;
                            break;
                        }
                    }
            bool changed = false;
            for (int i = 0; i < n; ++i)
                if (cancelled & (1u << i)) {
                    changed |= next[i].p != f[i].p || next[i].dir != f[i].dir;
                    next[i] = f[i];
                    next[i].speed = 0;
                }
            if (!changed)
                break; // also terminates on inconsistent synthetic inputs
        }
        f = next;
        contact(f, stage);
    }
}

Pose project(Pose p, int a) {
    p.speed += (a == UP) - (a == DOWN);
    p.advance();
    p.dir = (p.dir + (a == LEFT ? 1 : a == RIGHT ? 5 : 0)) % 6;
    return p;
}
bool legal(Pose p, int a) { return !(a == UP && p.speed == 2) && !(a == DOWN && !p.speed); }
struct Target {
    int p = -1, eta = 0, victim = -1;
    double value = 0;
};
struct Plan {
    Pose h;
    array<Pose, horizon + 1> path{};
    array<int, horizon + 1> action{};
    uint64_t taken = 0;
    int hp = 0;
    double value = 0, rank = 0;
};
struct Option {
    Plan plan;
    Target shot;
    int mine = -1;
    double value = 0;
};
struct Barrel {
    int pos, rum, race;
};
struct Memory {
    map<int, int> fire, drop;
    array<bool, N> mines{};
};
struct Board {
    int turn, ours = 0, n = 0;
    array<Ship, 6> ship{};
    vector<Barrel> barrels;
    int barrel[N]{}, impact[horizon + 1][N]{}, traffic[horizon + 1][N]{};
    bool mine[N]{};
    vector<int> blasts[horizon + 1];
    bool ahead = false;
    Memory &mem;
    Board(int t, Memory &memory) : turn(t), mem(memory) {}
    void read(int count, int entities) {
        ours = count;
        for (int i = 0; i < entities; ++i) {
            int id, x, y, a, b, c, o;
            string type;
            cin >> id >> type >> x >> y >> a >> b >> c >> o;
            int p = at(x, y);
            if (type == "SHIP")
                ship[n++] = {id, c, {p, a, b}};
            else if (type == "BARREL" && barrels.size() < 64) {
                barrels.push_back({p, a, 50});
                barrel[p] = int(barrels.size());
            } else if (type == "MINE")
                mine[p] = true;
            else if (type == "CANNONBALL" && b > 0 && b <= horizon) {
                ++impact[b][p];
                blasts[b].push_back(p);
            }
        }
        for (int p = 0; p < N; ++p)
            if (mem.mines[p]) {
                bool seen = false;
                for (int i = 0; i < ours; ++i)
                    seen |= dist[ship[i].pose.p][p] <= 5;
                if (!seen)
                    mine[p] = true;
            }
        copy(mine, mine + N, mem.mines.begin());
        int hp[2]{}, best[2]{};
        for (int i = 0; i < n; ++i) {
            int side = i >= ours;
            hp[side] += ship[i].hp;
            best[side] = max(best[side], ship[i].hp);
            if (!side)
                continue;
            Pose h = ship[i].pose;
            for (auto &b : barrels)
                b.race = min(b.race, (separation(h, b.pos) + 1) / 2);
            for (int k = 1; k <= horizon; ++k) {
                h.advance();
                for (int q : h.hull())
                    ++traffic[k][q];
            }
        }
        ahead = turn < 130 ? best[0] > best[1] : hp[0] > hp[1];
    }

    // Estimate a likely dodge or barrel turn for the first enemy move.
    int response(int i, int variant) const {
        Pose h = ship[i].pose;
        if (!variant)
            return COAST;
        double best = -1e9;
        int order = COAST;
        for (int a = 0; a < 5; ++a)
            if (legal(h, a)) {
                Pose q = project(h, a);
                double value = q.speed + (a == COAST ? .45 : 0);
                int d = 30;
                for (auto b : barrels)
                    d = min(d, int(dist[q.bow()][b.pos]));
                if (variant == 1)
                    value -= 1.6 * d;
                else {
                    int r = 30;
                    for (int j = 0; j < ours; ++j)
                        r = min(r, int(dist[q.p][ship[j].pose.p]));
                    value += .7 * min(r, 10) + (a == RIGHT || a == LEFT);
                }
                for (int p : q.hull())
                    value -= 40 * impact[1][p] + 25 * mine[p];
                if (value > best) {
                    best = value;
                    order = a;
                }
            }
        return order;
    }
    Target aim(int i) const {
        Target best;
        int from = ship[i].pose.bow();
        for (int j = ours; j < n; ++j) {
            const Ship &e = ship[j];
            double score[N]{};
            int seek = response(j, 1), evade = response(j, 2);
            for (int a = 0; a < 5; ++a)
                if (legal(e.pose, a)) {
                    Pose p = project(e.pose, a);
                    double weight =
                        (a == COAST ? .32 : .055) + (a == seek ? .26 : 0) + (a == evade ? .12 : 0);
                    for (int q : p.hull())
                        if (impact[1][q] || mine[q])
                            weight *= .1;
                    for (int k = 2; k <= 5; ++k) {
                        p.advance();
                        auto add = [&](int q, double damage) {
                            int d = dist[from][q];
                            if (!inside(q) || d > 10 || 2 + (d + 1) / 3 != k)
                                return;
                            double payoff = damage + (damage >= e.hp - k ? 18 : 0);
                            score[q] +=
                                weight * payoff / (1. + .47 * (k - 2)) * (impact[k][q] ? .25 : 1.);
                        };
                        for (int q : p.hull()) {
                            add(q, q == p.p ? 50 : 25);
                            // Splash applies once per adjacent hull, without recursive explosions.
                            for (int d = 0; d < 6; ++d) {
                                int m = nearCell[q][d];
                                if (!mine[m] || contains(p, m))
                                    continue;
                                if (q != p.p && dist[m][p.p] <= 1)
                                    continue;
                                if (q == p.stern() && dist[m][p.bow()] <= 1)
                                    continue;
                                add(m, 10);
                            }
                        }
                    }
                }
            for (int q = 0; q < N; ++q)
                if (score[q] > 0) {
                    int k = 2 + (dist[from][q] + 1) / 3;
                    double value = .19 * score[q] + .35;
                    if (value > best.value)
                        best = {q, k, j, value};
                }
        }
        return best;
    }
    int trap(int i, double &utility) const {
        Pose h = ship[i].pose;
        int p = nearCell[h.stern()][(h.dir + 3) % 6];
        if (!inside(p) || barrel[p] || mine[p])
            return -1;
        for (int j = 0; j < n; ++j)
            if (contains(ship[j].pose, p))
                return -1;
        int closest = 30;
        for (int j = ours; j < n; ++j)
            closest = min(closest, separation(ship[j].pose, p));
        utility = traffic[1][p]   ? 18
                  : traffic[2][p] ? 9
                  : closest <= 2  ? 4
                  : closest <= 4  ? 1.5
                                  : 0;
        if (h.speed == 0 || traffic[1][h.stern()])
            utility *= .4;
        if (impact[1][p] && closest <= 2 && h.speed)
            utility += 4;
        return utility > 0 ? p : -1;
    }
    double position(Pose h, uint64_t taken, int hp) const {
        double potential = 0;
        for (size_t j = 0; j < barrels.size(); ++j)
            if (!(taken & (1ULL << j))) {
                auto b = barrels[j];
                int d = dist[h.bow()][b.pos];
                potential = max(potential, (hp < 60 ? 15. : 10.) - 1.25 * d + .15 * b.rum);
            }
        int enemy = 40;
        for (int j = ours; j < n; ++j)
            enemy = min(enemy, int(dist[h.p][ship[j].pose.p]));
        if (potential < 1)
            potential += (ahead ? 1.15 * min(enemy, 14) : -1. * abs(enemy - 4));
        return potential - .07 * dist[h.p][at(11, 10)] + .45 * h.speed;
    }
    void collect(Plan &r, int k, double weight) const {
        for (int p : r.h.hull()) {
            if (mine[p])
                r.value -= 34 * weight;
            int j = barrel[p] - 1;
            if (j < 0 || (r.taken & (1ULL << j)))
                continue;
            r.taken |= 1ULL << j;
            int gain = min(100 - r.hp, barrels[j].rum);
            double denial = barrels[j].race <= k + 2 ? 6 : .5;
            if (ours == 1 && r.hp > 90 && barrels[j].race > k + 2)
                denial -= .6 * (barrels[j].rum - gain);
            double reward =
                (gain * (r.hp < 30 ? 1.55 : 1.) + denial) * (barrels[j].race + 1 < k ? .55 : 1);
            // Discount a future pickup that a teammate can claim immediately.
            if (k > 1)
                for (int ally = 0; ally < ours; ++ally)
                    if (separation(ship[ally].pose, p) <= 1)
                        reward *= .15;
            r.hp += gain;
            r.value += weight * reward;
        }
    }
    int depth() const { return clamp(200 - turn, 1, horizon); }
    vector<Option> plans(int i) const {
        auto s = ship[i];
        vector<Option> choices;
        Target shot = turn >= mem.fire[s.id] ? aim(i) : Target{};
        double mineValue = 0;
        int drop = turn >= mem.drop[s.id] ? trap(i, mineValue) : -1;
        // Cells the enemy can shell now if they lead our current course.
        // Penalize lines that have no escape (including a forced coast at speed 2).
        int threat[horizon + 1][N]{};
        Pose lead = s.pose;
        for (int k = 1; k <= 5; ++k) {
            lead.advance();
            for (int j = ours; j < n; ++j) {
                for (int p : lead.hull()) {
                    int d = dist[ship[j].pose.bow()][p];
                    if (d <= 10 && inside(p) && 2 + (d + 1) / 3 == k)
                        threat[k][p] += p == lead.p ? 5 : 2;
                }
            }
        }
        vector<Plan> beam(1), next;
        beam[0].h = s.pose;
        beam[0].hp = s.hp;
        next.reserve(350);
        double weight = 1;
        for (int k = 1; k <= depth(); ++k, weight *= .82) {
            next.clear();
            for (const Plan &parent : beam)
                for (int a = 0; a < 5; ++a)
                    if (legal(parent.h, a)) {
                        Plan r = parent;
                        auto &h = r.h;
                        r.action[k] = a;
                        r.hp = max(0, r.hp - 1);
                        h.speed += (a == UP) - (a == DOWN);
                        for (int m = 0; m < h.speed; ++m) {
                            h.step();
                            collect(r, k, weight);
                        }
                        if (a == LEFT || a == RIGHT) {
                            h.dir = (h.dir + (a == LEFT ? 1 : 5)) % 6;
                            collect(r, k, weight);
                        }
                        for (int p : h.hull()) {
                            int damage = impact[k][p] * (p == h.p ? 50 : 25);
                            r.value -=
                                weight * (damage * 1.35 + (traffic[k][p] ? (k == 1 ? 3. : 6.) : 0));
                            r.hp = max(0, r.hp - damage);
                            r.value -= weight * threat[k][p] * (p == h.p ? 1. : .4);
                        }
                        for (int p : blasts[k])
                            if (mine[p] && separation(h, p) <= 1)
                                r.value -= weight * 12;
                        if (!r.hp && parent.hp)
                            r.value -= weight * 45;
                        int range = 30;
                        for (int j = ours; j < n; ++j)
                            range = min(range, int(dist[ship[j].pose.bow()][h.p]));
                        // A stationary hull or a predictable run at short range invites center
                        // shots.
                        r.value += weight * (.34 * h.speed - (h.speed == 0) * 1.3);
                        if (range < 6 && ahead)
                            r.value -= weight * (6 - range) * .85;
                        if (range < 5 && k == 1 && h.speed == 2 && a == COAST)
                            r.value -= 4;
                        if (range <= 7)
                            r.value -=
                                weight * (7 - range) *
                                ((h.speed == 0 ? 1.6 : .15) + (a == COAST && k > 1 ? .5 : 0));
                        r.rank = r.value + weight * position(h, r.taken, r.hp);
                        r.path[k] = h;
                        next.push_back(r);
                    }
            sort(next.begin(), next.end(),
                 [](const Plan &a, const Plan &b) { return a.rank > b.rank; });
            beam.clear();
            unsigned char seen[N][6][3]{};
            int counts[5]{};
            for (auto &r : next) {
                int first = r.action[1];
                auto &mask = seen[r.h.p][r.h.dir][r.h.speed];
                if (counts[first] >= 14 || (mask & (1 << first)))
                    continue;
                mask |= 1 << first;
                ++counts[first];
                beam.push_back(r);
            }
        }
        bool used[5]{};
        for (auto &r : beam) {
            int first = r.action[1];
            if (used[first])
                continue;
            used[first] = true;
            choices.push_back({r, {}, -1, r.rank});
            if (first == COAST) {
                if (shot.p >= 0 && shot.eta <= depth() &&
                    separation(r.path[shot.eta], shot.p) > (mine[shot.p] ? 1 : 0))
                    choices.push_back({r, shot, -1, r.rank + shot.value});
                if (drop >= 0) {
                    bool clear = true;
                    for (int k = 1; k <= depth(); ++k)
                        clear &= !contains(r.path[k], drop);
                    if (clear)
                        choices.push_back({r, {}, drop, r.rank + mineValue});
                }
            }
        }
        return choices;
    }
    using Choice = array<const Option *, 3>;
    // Score the joint routes against three enemy responses. Reprice departures
    // from the solo paths, especially blocked escapes into shells and mines.
    double rollout(const Choice &chosen, const Orders &enemy) const {
        Fleet fleet{};
        for (int i = 0; i < n; ++i)
            fleet[i] = ship[i].pose;
        bool liveMine[N];
        copy(mine, mine + N, liveMine);
        for (int i = 0; i < ours; ++i)
            if (chosen[i]->mine >= 0)
                liveMine[chosen[i]->mine] = true;
        double value = 0;
        uint64_t collected = 0;
        double weight = 1;
        for (int k = 1; k <= min(3, depth()); ++k, weight *= .66) {
            Orders orders = k == 1 ? enemy : Orders{};
            for (int i = 0; i < ours; ++i) {
                int a = chosen[i]->plan.action[k];
                orders[i] = legal(fleet[i], a) ? a : COAST;
            }
            auto detonate = [&](int p, int victim) {
                liveMine[p] = false;
                for (int j = 0; j < n; ++j) {
                    int damage = j == victim ? 25 : separation(fleet[j], p) <= 1 ? 10 : 0;
                    value += weight * damage * (j < ours ? -1.35 : .65);
                }
            };
            resolve(fleet, n, orders, [&](const Fleet &f, int) {
                for (int i = 0; i < n; ++i)
                    for (int p : f[i].hull()) {
                        if (liveMine[p])
                            detonate(p, i);
                        int b = barrel[p] - 1;
                        if (b < 0 || (collected & (1ULL << b)))
                            continue;
                        collected |= 1ULL << b;
                        int gain = min(100 - ship[i].hp + k, barrels[b].rum);
                        value += weight * (gain + 2) * (i < ours ? .32 : -.55);
                    }
            });
            for (int p : blasts[k])
                if (liveMine[p])
                    detonate(p, -1);
            for (int i = 0; i < ours; ++i) {
                Pose a = fleet[i], b = chosen[i]->plan.path[k];
                if (a.p != b.p || a.dir != b.dir || a.speed != b.speed) {
                    value -= weight * (k == 1 ? 12 : 4);
                    for (int p : a.hull())
                        value -= weight * impact[k][p] * (a.p == p ? 62 : 32);
                }
                auto shot = chosen[i]->shot;
                if (shot.eta != k)
                    continue;
                for (int j = 0; j < n; ++j)
                    if (contains(fleet[j], shot.p)) {
                        int damage = fleet[j].p == shot.p ? 50 : 25;
                        value += weight * (j < ours ? -2. : .12) * damage;
                    }
                if (liveMine[shot.p])
                    detonate(shot.p, -1);
            }
        }
        return value;
    }
    void play() {
        array<vector<Option>, 3> options;
        for (int i = 0; i < ours; ++i)
            options[i] = plans(i);
        array<Orders, 3> hypotheses{};
        for (int mode = 0; mode < 3; ++mode)
            for (int i = ours; i < n; ++i)
                hypotheses[mode][i] = response(i, mode);
        Choice best{}, pick{};
        double high = -1e30;
        auto visit = [&](auto &self, int i, double total) -> void {
            if (i == ours) {
                double v = total + .44 * rollout(pick, hypotheses[0]) +
                           .37 * rollout(pick, hypotheses[1]) + .19 * rollout(pick, hypotheses[2]);
                if (v > high) {
                    high = v;
                    best = pick;
                }
                return;
            }
            for (const auto &candidate : options[i]) {
                double value = candidate.value;
                bool conflict = false;
                for (int j = 0; j < i; ++j) {
                    const auto &prior = *pick[j];
                    // One ship can lay a mine under an inbound shell. Reward the
                    // combination only if the predicted enemy will be in splash range.
                    for (int side = 0; side < 2; ++side) {
                        int m = side ? prior.mine : candidate.mine;
                        auto hit = side ? candidate.shot : prior.shot;
                        if (m >= 0 && hit.p == m)
                            for (int d = 0; d < 6; ++d)
                                if (traffic[hit.eta][nearCell[m][d]]) {
                                    value += 3;
                                    break;
                                }
                    }
                    if (candidate.mine >= 0 && candidate.mine == prior.mine)
                        conflict = true;
                    if (candidate.plan.taken & prior.plan.taken)
                        value -= 4;
                    auto a = candidate.shot, b = prior.shot;
                    if (a.p >= 0 && b.p >= 0 && a.victim == b.victim) {
                        value += ship[a.victim].hp <= 55 ? 2 : 1;
                        if (a.p == b.p && a.eta == b.eta)
                            value -= .65 * min(a.value, b.value);
                    }
                    for (int k = 1; k <= depth(); ++k) {
                        int target = candidate.shot.eta == k ? a.p : -1;
                        if (target >= 0 && contains(prior.plan.path[k], target))
                            value -= 50;
                        if (b.eta == k && contains(candidate.plan.path[k], b.p))
                            value -= 50;
                        if (overlaps(candidate.plan.path[k], prior.plan.path[k]))
                            value -= 15. / k;
                    }
                }
                if (!conflict) {
                    pick[i] = &candidate;
                    self(self, i + 1, total + value);
                }
            }
        };
        visit(visit, 0, 0);
        for (int i = 0; i < ours; ++i) {
            auto &o = *best[i];
            int id = ship[i].id;
            if (o.shot.p >= 0) {
                cout << "FIRE " << X(o.shot.p) << " " << Y(o.shot.p) << '\n';
                mem.fire[id] = turn + 2;
            } else if (o.mine >= 0) {
                cout << "MINE\n";
                mem.drop[id] = turn + 5;
            } else {
                const char *names[] = {"WAIT", "FASTER", "SLOWER", "PORT", "STARBOARD"};
                cout << names[o.plan.action[1]] << '\n';
            }
        }
        cout.flush();
    }
};
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    init();
    Memory memory;
    int count, n, turn = 0;
    while (cin >> count >> n) {
        Board board(turn++, memory);
        board.read(count, n);
        board.play();
    }
    return 0;
}
