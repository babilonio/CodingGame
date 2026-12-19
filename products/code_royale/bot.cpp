// Single-file C++17 candidate. Match the reference bot's tie-breaking by input order.
#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <string>
#include <vector>

using namespace std;

enum Structure { Empty = -1, Mine, Tower, Barracks };
constexpr int Queen = -1, Knight = 0, Me = 0, Enemy = 1, KnightCost = 80;
struct Point { int x, y; };
struct Site : Point {
    int radius, id, gold, capacity, kind, owner, value, subtype;
};
struct Unit : Point { int owner, kind, hp; };

double separation(Point a, Point b) {
    return hypot(a.x - b.x, a.y - b.y);
}

using Sites = vector<const Site*>;

template<class Cost>
string build(const Sites& choices, Cost cost, const string& structure) {
    auto best = *min_element(choices.begin(), choices.end(),
        [&](auto a, auto b) { return cost(*a) < cost(*b); });
    return "BUILD " + to_string(best->id) + " " + structure;
}

string queenAction(const vector<Site>& sites, const vector<Unit>& units,
                   int touched, Point queen, Point enemy) {
    Sites towers, hostile, available, deposits;
    int income = 0;
    bool knights = false;
    for (const Site& s : sites) {
        if (s.owner == Enemy && s.kind == Tower) hostile.push_back(&s);
        if (s.owner != Me) continue;
        if (s.kind == Tower) towers.push_back(&s);
        if (s.kind == Mine) income += s.value;
        if (s.kind == Barracks && s.subtype == Knight) knights = true;
    }
    for (const Site& s : sites) {
        if (s.kind != Empty) continue;
        if (any_of(hostile.begin(), hostile.end(), [&](auto t) {
            return separation(*t, s) <= t->subtype + s.radius + 30;
        })) continue;
        available.push_back(&s);
        if (s.gold != 0 && separation(s, enemy) > 550) deposits.push_back(&s);
    }
    auto travel = [&](const Site& s) { return separation(s, queen) - s.radius - 30; };
    if (!knights && !available.empty()) return build(available, travel, "BARRACKS-KNIGHT");

    bool danger = any_of(units.begin(), units.end(), [&](const Unit& u) {
        return u.owner == Enemy && u.kind == Knight && separation(u, queen) < 420;
    });
    if (danger) {
        Sites shelters = towers;
        shelters.insert(shelters.end(), available.begin(), available.end());
        if (!shelters.empty()) return build(shelters, [&](const Site& s) {
            return travel(s) - (s.kind == Tower ? 150 : 0);
        }, "TOWER");
    }
    for (const Site& s : sites)
        if (s.owner == Me && s.id == touched && s.kind == Mine &&
            s.value < s.capacity && s.gold > 0) return "BUILD " + to_string(s.id) + " MINE";

    auto expansion = [&](const Site& s) {
        return travel(s) + 0.6 * max(0.0, 950 - separation(s, enemy));
    };
    if (towers.empty() && income >= 3 && !available.empty())
        return build(available, [&](const Site& s) {
            return travel(s) + 0.4 * separation(s, enemy);
        }, "TOWER");
    if (income < 10 && !deposits.empty()) return build(deposits, expansion, "MINE");
    if (towers.size() < 2 && !available.empty()) return build(available, expansion, "TOWER");
    if (!towers.empty()) return build(towers, [&](const Site& s) {
        return travel(s) + 0.5 * s.value;
    }, "TOWER");
    return "WAIT";
}

string training(const vector<Site>& sites, int gold, Point enemy) {
    Sites ready;
    for (const Site& s : sites)
        if (s.owner == Me && s.kind == Barracks && s.subtype == Knight && s.value == 0)
            ready.push_back(&s);
    stable_sort(ready.begin(), ready.end(), [&](auto a, auto b) {
        return separation(*a, enemy) < separation(*b, enemy);
    });
    string command = "TRAIN";
    for (auto s : ready) {
        if (gold < KnightCost) break;
        command += " " + to_string(s->id);
        gold -= KnightCost;
    }
    return command;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int count, gold, touched;
    if (!(cin >> count)) return 1;
    map<int, Site> geometry;
    for (int i = 0; i < count; ++i) {
        Site s{};
        if (!(cin >> s.id >> s.x >> s.y >> s.radius)) return 1;
        geometry[s.id] = s;
    }
    while (cin >> gold >> touched) {
        vector<Site> sites(count);
        for (auto& s : sites) {
            int id;
            if (!(cin >> id) || !geometry.count(id)) return 1;
            s = geometry.at(id);
            if (!(cin >> s.gold >> s.capacity >> s.kind >> s.owner >> s.value >> s.subtype)) return 1;
        }
        int n;
        if (!(cin >> n)) return 1;
        vector<Unit> units(n);
        Point queen{}, enemy{};
        for (auto& u : units) {
            if (!(cin >> u.x >> u.y >> u.owner >> u.kind >> u.hp)) return 1;
            if (u.kind == Queen) (u.owner == Me ? queen : enemy) = u;
        }
        cout << queenAction(sites, units, touched, queen, enemy) << '\n'
             << training(sites, gold, enemy) << endl;
    }
}
