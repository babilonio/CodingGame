// COTC-001. Receding-horizon route search with time-indexed fleet reservations.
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
constexpr int horizon = 6, width = 40;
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
struct Barrel {
    int pos, value;
};
struct Shot {
    int pos = -1, eta = 0;
    double utility = 0;
};
struct Route {
    Pose pose;
    int first = COAST;
    double score = 0, rank = 0;
    uint64_t collected = 0;
    array<Pose, horizon + 1> path{};
};
struct Board {
    vector<Ship> allies, foes;
    vector<Barrel> barrels;
    int barrel[N]{}, impact[horizon + 1][N]{}, busy[horizon + 1][N]{};
    bool mine[N]{};
    uint64_t claimed = 0;
    bool ahead = false;
    void reserve(const Pose &pose, int t, int delta) {
        for (int p : pose.hull())
            busy[t][p] += delta;
    }
    void predict(Pose pose, int delta) {
        for (int t = 1; t <= horizon; ++t) {
            pose.advance();
            reserve(pose, t, delta);
        }
    }
    // A shell travels after launch. Arrival at eta sees eta+1 enemy moves.
    Shot aim(const Ship &ship) const {
        Shot result;
        int from = ship.pose.bow();
        for (const Ship &e : foes) {
            Pose motion = e.pose;
            motion.advance();
            for (int t = 1; t <= 4; ++t) {
                motion.advance();
                for (int p : motion.hull()) {
                    int d = dist[from][p];
                    if (!inside(p) || d > 10 || 1 + (d + 1) / 3 != t)
                        continue;
                    double u = (p == motion.p ? 11.0 : 5.0) / (1 + .42 * (t - 1));
                    if (!motion.speed)
                        u *= 1.35;
                    if (e.hp <= 50)
                        u *= 1.2;
                    if (impact[t + 1][p])
                        u *= .35;
                    if (busy[t + 1][p] >= 4)
                        continue;
                    if (u > result.utility)
                        result = {p, t, u};
                }
            }
        }
        return result;
    }

    void collect(Route &r, int t, double discount) const {
        for (int p : r.pose.hull()) {
            if (mine[p])
                r.score -= discount * 30;
            int i = barrel[p] - 1;
            if (i < 0)
                continue;
            uint64_t bit = uint64_t(1) << i;
            if (r.collected & bit)
                continue;
            r.collected |= bit;
            double reward = barrels[i].value + 4;
            if (claimed & bit)
                reward *= .08;
            if (t > 1 && busy[t - 1][p] > 0)
                reward *= .5;
            r.score += discount * reward;
        }
    }

    double position(const Route &r) const {
        int p = r.pose.p, d = 40, enemy = 40;
        for (size_t i = 0; i < barrels.size(); ++i) {
            if (!((r.collected | claimed) & (uint64_t(1) << i)))
                d = min(d, int(dist[r.pose.bow()][barrels[i].pos]));
        }
        for (const Ship &e : foes)
            enemy = min(enemy, int(dist[p][e.pose.p]));
        double value = .5 * r.pose.speed - .07 * dist[p][at(11, 10)];
        if (d < 40)
            value += max(0., 8 - .85 * d);
        else if (ahead)
            value += min(enemy, 12) * .85;
        else
            value -= abs(enemy - 5) * .8;
        return value;
    }

    Route search(const Ship &s, Shot shot) const {
        Route fallback;
        fallback.pose = s.pose;
        Pose coast = s.pose;
        for (int t = 1; t <= horizon; ++t) {
            coast.advance();
            fallback.path[t] = coast;
        }
        vector<Route> beam(1), next;
        beam[0].pose = s.pose;
        next.reserve(width * 5);
        double discount = 1;
        for (int t = 1; t <= horizon; ++t, discount *= .79) {
            next.clear();
            for (const Route &parent : beam)
                for (int a = COAST; a <= RIGHT; ++a) {
                    Route r = parent;
                    Pose &m = r.pose;
                    if (a == UP && m.speed == 2)
                        continue;
                    if (a == DOWN && m.speed == 0)
                        continue;
                    if (t == 1) {
                        r.first = a;
                        if (a == COAST)
                            r.score += shot.utility;
                    }
                    m.speed += (a == UP) - (a == DOWN);
                    for (int i = 0; i < m.speed; ++i) {
                        m.step();
                        collect(r, t, discount);
                    }
                    if (a == LEFT || a == RIGHT) {
                        m.dir = (m.dir + (a == LEFT ? 1 : 5)) % 6;
                        collect(r, t, discount);
                    }
                    for (int p : m.hull()) {
                        int risk = busy[t][p];
                        if (risk)
                            r.score -= discount * (risk >= 4 ? 40 : 12);
                        r.score -= discount * impact[t][p] * (p == m.p ? 55 : 28);
                    }
                    if (r.first == COAST && shot.pos >= 0 && t == shot.eta + 1 &&
                        dist[m.p][shot.pos] <= 1)
                        r.score -= 25;
                    r.path[t] = m;
                    r.score += discount * (.33 * m.speed - .6 * (m.speed == 0));
                    r.rank = r.score + discount * position(r);
                    next.push_back(r);
                }
            if (next.empty())
                return fallback;
            stable_sort(next.begin(), next.end(),
                        [](const Route &a, const Route &b) { return a.rank > b.rank; });
            beam.clear();
            // Keep the strongest route to each (center, heading, speed).
            bool seen[N][6][3]{};
            for (const auto &r : next) {
                auto m = r.pose;
                if (seen[m.p][m.dir][m.speed])
                    continue;
                seen[m.p][m.dir][m.speed] = true;
                beam.push_back(r);
                if (beam.size() == width)
                    break;
            }
        }
        return beam.front();
    }
};

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    init();
    int count, n, turn = 0;
    map<int, int> ready;
    array<bool, N> memory{};
    while (cin >> count >> n) {
        Board b;
        int hp = 0;
        while (n--) {
            int id, x, y, a, v, c, owner;
            string type;
            if (!(cin >> id >> type >> x >> y >> a >> v >> c >> owner))
                return 1;
            int p = at(x, y);
            if (type == "SHIP") {
                (owner ? b.allies : b.foes).push_back({id, c, {p, a, v}});
                hp += owner ? c : -c;
            } else if (type == "BARREL" && b.barrels.size() < 64) {
                b.barrels.push_back({p, a});
                b.barrel[p] = int(b.barrels.size());
            } else if (type == "MINE")
                b.mine[p] = true;
            else if (type == "CANNONBALL" && v > 0 && v <= horizon)
                ++b.impact[v][p];
        }
        for (int p = 0; p < N; ++p) {
            if (memory[p]) {
                bool visible = false;
                for (auto s : b.allies)
                    visible |= dist[s.pose.p][p] <= 5;
                if (!visible)
                    b.mine[p] = true;
            }
            memory[p] = b.mine[p];
        }
        b.ahead = hp > 0;
        for (auto e : b.foes)
            b.predict(e.pose, 1);
        for (auto s : b.allies)
            b.predict(s.pose, 4);
        for (auto s : b.allies) {
            b.predict(s.pose, -4);
            Shot shot = turn >= ready[s.id] ? b.aim(s) : Shot{};
            Route route = b.search(s, shot);
            for (size_t i = 0; i < b.barrels.size(); ++i) {
                auto bit = uint64_t(1) << i;
                if ((route.collected & bit) && dist[s.pose.p][b.barrels[i].pos] <= 5)
                    b.claimed |= bit;
            }
            for (int t = 1; t <= horizon; ++t)
                b.reserve(route.path[t], t, 4);
            if (route.first == COAST && shot.pos >= 0) {
                cout << "FIRE " << X(shot.pos) << ' ' << Y(shot.pos) << '\n';
                ready[s.id] = turn + 2;
                ++b.impact[shot.eta + 1][shot.pos];
            } else {
                const char *names[] = {"WAIT", "FASTER", "SLOWER", "PORT", "STARBOARD"};
                cout << names[route.first] << '\n';
            }
        }
        cout.flush();
        ++turn;
    }
}
