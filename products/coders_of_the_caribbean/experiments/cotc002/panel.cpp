// Two sparring policies. Both use a small independent search over hull paths.
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <map>
#include <string>
#include <vector>
using namespace std;
constexpr bool hunter = HUNTER;
struct Cell {
    int x, y;
    bool valid() const { return x >= 0 && x < 23 && y >= 0 && y < 21; }
    int key() const { return (y + 2) * 27 + x + 2; }
    Cell step(int d) const {
        int s = y & 1, dx[] = {1, s, s - 1, -1, s - 1, s}, dy[] = {0, -1, -1, 0, 1, 1};
        return {x + dx[d], y + dy[d]};
    }
    int range(Cell q) const {
        int a = x - (y - (y & 1)) / 2 - q.x + (q.y - (q.y & 1)) / 2, b = y - q.y;
        return max({abs(a), abs(b), abs(a + b)});
    }
};
struct Hull {
    Cell p;
    int d, v;
    Cell nose() const { return p.step(d); }
    array<Cell, 3> cells() const { return {p, nose(), p.step((d + 3) % 6)}; }
    void move() {
        if (nose().valid())
            p = nose();
        else
            v = 0;
    }
};
struct Boat {
    Hull h;
    int id, hp;
};
struct Node {
    Hull h;
    double score = 0, rank = 0;
    unsigned got = 0;
    int first = 0, healed = 0;
    array<Hull, 6> path{};
};
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int ships, n, t = 0;
    map<int, int> fire, drop;
    while (cin >> ships >> n) {
        vector<Boat> us, them;
        vector<pair<Cell, int>> rum;
        int damage[6][700]{}, index[700]{};
        bool mine[700]{}, occupied[700]{};
        int balance = 0;
        while (n--) {
            int id, a, b, c, o;
            string type;
            Cell p;
            cin >> id >> type >> p.x >> p.y >> a >> b >> c >> o;
            if (type == "SHIP") {
                Boat s{{p, a, b}, id, c};
                (o ? us : them).push_back(s);
                balance += o ? c : -c;
                for (Cell q : s.h.cells())
                    occupied[q.key()] = true;
            } else if (type == "MINE")
                mine[p.key()] = true;
            else if (type == "BARREL" && rum.size() < 32) {
                rum.emplace_back(p, a);
                index[p.key()] = int(rum.size());
            } else if (type == "CANNONBALL" && b > 0 && b <= 5)
                damage[b][p.key()] += 60;
        }
        // Stay clear of projected enemy hulls and close-range shots.
        for (auto e : them)
            for (int k = 1; k <= 5; ++k) {
                for (int i = 0; i < e.h.v; ++i)
                    e.h.move();
                for (auto q : e.h.cells())
                    damage[k][q.key()] += k <= 2 ? 17 : 5;
            }
        unsigned taken = 0;
        for (auto s : us) {
            Cell aim{}, aft = s.h.cells()[2].step((s.h.d + 3) % 6);
            double gun = 0;
            bool trap = !hunter && t >= drop[s.id] && aft.valid() && !occupied[aft.key()] &&
                        !mine[aft.key()] && !index[aft.key()];
            int chase = 50;
            for (auto e : them) {
                chase = min(chase, aft.range(e.h.p));
                for (int k = 1; k <= 5; ++k) {
                    for (int i = 0; i < e.h.v; i++)
                        e.h.move();
                    if (k == 1 || t < fire[s.id])
                        continue;
                    for (auto q : e.h.cells()) {
                        int d = s.h.nose().range(q);
                        if (!q.valid() || d > 10 || 2 + (d + 1) / 3 != k)
                            continue;
                        double u = (q.key() == e.h.p.key() ? 1. : .55) * (hunter ? 10 : 5) *
                                   (e.hp <= 50 ? 1.35 : 1.) / (1 + .38 * (k - 2));
                        if (u > gun && damage[k][q.key()] < 40) {
                            gun = u;
                            aim = q;
                        }
                    }
                }
            }
            trap = trap && chase <= 5 && gun < 6;
            vector<Node> beam{{s.h}}, next;
            double weight = 1;
            for (int k = 1; k <= 5; ++k, weight *= .81) {
                next.clear();
                for (auto parent : beam)
                    for (int a = 0; a < 5; ++a) {
                        Node z = parent;
                        auto &h = z.h;
                        h.v += (a == 1) - (a == 2);
                        if (h.v < 0 || h.v > 2)
                            continue;
                        if (k == 1) {
                            z.first = a;
                            if (!a)
                                z.score += trap ? 8 : gun;
                        }
                        auto collect = [&]() {
                            for (auto q : h.cells()) {
                                if (mine[q.key()])
                                    z.score -= weight * 34;
                                int j = index[q.key()] - 1;
                                if (j >= 0 && !((z.got | taken) & (1u << j))) {
                                    int heal = min(rum[j].second, 100 - s.hp + k - z.healed);
                                    z.healed += heal;
                                    z.score += weight * (heal + (hunter ? 4 : 7));
                                    z.got |= 1u << j;
                                }
                            }
                        };
                        for (int i = 0; i < h.v; ++i) {
                            h.move();
                            collect();
                        }
                        if (a >= 3) {
                            h.d = (h.d + (a == 3 ? 1 : 5)) % 6;
                            collect();
                        }
                        for (auto q : h.cells())
                            z.score -= weight * damage[k][q.key()];
                        int near = 30, prey = 30;
                        for (int i = 0; i < int(rum.size()); ++i)
                            if (!((taken | z.got) & (1u << i)))
                                near = min(near, h.nose().range(rum[i].first));
                        for (auto e : them)
                            prey = min(prey, h.p.range(e.h.p));
                        z.score += weight * (.5 * h.v - (h.v == 0));
                        double position = near < 30 ? max(0., 11. - near) : 0.;
                        if (balance < 0 || (hunter && !balance))
                            position -= .8 * abs(prey - 4);
                        else
                            position += 1.05 * min(12, prey);
                        if (prey < 6 && (h.v == 0 || (a == 0 && k > 1)))
                            z.score -= weight * (6 - prey);
                        z.rank = z.score + weight * position;
                        z.path[k] = h;
                        next.push_back(z);
                    }
                sort(next.begin(), next.end(), [](auto &a, auto &b) { return a.rank > b.rank; });
                bool seen[700][6][3]{};
                beam.clear();
                for (auto z : next) {
                    auto h = z.h;
                    auto &used = seen[h.p.key()][h.d][h.v];
                    if (!used) {
                        used = true;
                        beam.push_back(z);
                    }
                    if (beam.size() == 36)
                        break;
                }
            }
            auto best = beam.front();
            taken |= best.got;
            for (int k = 1; k <= 5; ++k)
                for (auto q : best.path[k].cells())
                    damage[k][q.key()] += 40;
            if (best.first == 0 && trap) {
                cout << "MINE\n";
                drop[s.id] = t + 5;
                mine[aft.key()] = true;
            } else if (best.first == 0 && gun) {
                cout << "FIRE " << aim.x << " " << aim.y << "\n";
                fire[s.id] = t + 2;
            } else {
                const char *names[] = {"WAIT", "FASTER", "SLOWER", "PORT", "STARBOARD"};
                cout << names[best.first] << "\n";
            }
        }
        cout.flush();
        ++t;
    }
}
