// Three independent draft and battle policies, sharing only I/O and data types.
#include <algorithm>
#include <array>
#include <iostream>
#include <string>
#include <vector>
using namespace std;

struct Unit { int id, cost, a, d; };
using Zone = vector<Unit>;
struct Turn {
    int hp, mana, foe;
    Zone hand, mine, theirs;
    string moves;
    void hit(Unit u, int target) {
        moves += "ATTACK " + to_string(u.id) + " " + to_string(target) + ";";
        if (target == -1) foe -= u.a;
    }
    void play(Unit u) {
        moves += "SUMMON " + to_string(u.id) + ";";
        mana -= u.cost;
    }
};

int draft(const Zone& offer, int policy) {
    auto rate = [policy](Unit u) {
        if (policy == 0) return 7*u.a + u.d - 6*u.cost;
        if (policy == 1) return 4*u.a + 4*u.d - 6*u.cost - abs(u.a-u.d);
        return (u.a*5 + u.d*3)*10/(u.cost+2) - abs(4-u.cost);
    };
    return int(max_element(offer.begin(), offer.end(), [&](Unit a, Unit b) {
        return rate(a) < rate(b);
    }) - offer.begin());
}

void race(Turn& t) {
    for (Unit u : t.mine) {
        t.hit(u, -1);
        if (t.foe <= 0) return;
    }
    int space = 6 - int(t.mine.size());
    sort(t.hand.begin(), t.hand.end(), [](Unit a, Unit b){ return a.a > b.a; });
    for (Unit u : t.hand) if (space && u.cost <= t.mana) {
        t.play(u);
        --space;
    }
}

void control(Turn& t) {
    int space = 6 - int(t.mine.size()), power = 0;
    for (Unit u : t.mine) power += u.a;
    if (power >= t.foe) return race(t);
    sort(t.mine.begin(), t.mine.end(), [](Unit a, Unit b){ return a.a < b.a; });
    for (Unit u : t.mine) {
        int best = 0;
        Unit* victim = nullptr;
        for (auto& v : t.theirs) if (v.d > 0) {
            int value = (v.d <= u.a ? 3*v.a + v.d : min(v.d, u.a))
                      - (v.a >= u.d ? 2*u.a + u.d : v.a);
            if (value > best) best = value, victim = &v;
        }
        t.hit(u, victim ? victim->id : -1);
        if (victim) {
            victim->d -= u.a;
            space += victim->a >= u.d;
        }
    }
    sort(t.hand.begin(), t.hand.end(), [](Unit a, Unit b){ return a.a+a.d > b.a+b.d; });
    for (auto u : t.hand) if (space && u.cost <= t.mana) {
        t.play(u);
        --space;
    }
}

// Exhaust every subset of summons, then search a beam of partial target assignments.
void plan(Turn& t) {
    int mask = 0, value = 0;
    for (int set = 1; set < (1 << t.hand.size()); ++set) {
        int score = 0, mana = t.mana;
        if (__builtin_popcount(set) + t.mine.size() > 6) continue;
        for (size_t i = 0; i < t.hand.size(); ++i) if (set & (1 << i)) {
            score += 3*t.hand[i].a + 2*t.hand[i].d;
            mana -= t.hand[i].cost;
        }
        if (mana >= 0 && score > value) value = score, mask = set;
    }
    for (size_t i = 0; i < t.hand.size(); ++i) if (mask & (1 << i)) t.play(t.hand[i]);
    struct Node { Turn state; int score; };
    vector<Node> beam{{t, 0}};
    for (Unit u : t.mine) {
        vector<Node> children;
        for (auto& n : beam) {
            Node face = n;
            face.state.hit(u, -1);
            if (face.state.foe <= 0) { t = face.state; return; }
            face.score += u.a*2;
            children.push_back(face);
            for (size_t i = 0; i < n.state.theirs.size(); ++i) {
                Node next = n;
                auto& v = next.state.theirs[i];
                if (v.d <= 0) continue;
                next.state.hit(u, v.id);
                v.d -= u.a;
                next.score += (v.d <= 0 ? 5*v.a+4 : u.a) - (v.a >= u.d ? 3*u.a : v.a);
                children.push_back(next);
            }
        }
        stable_sort(children.begin(), children.end(), [](const Node& a, const Node& b) {
            return a.score > b.score;
        });
        if (children.size() > 12) children.resize(12);
        beam.swap(children);
    }
    t = beam.front().state;
}

int main(int argc, char** argv) {
    if (argc != 2) return 1;
    int policy = stoi(argv[1]);
    Turn t;
    int x, n;
    while (cin >> t.hp >> t.mana >> x >> x >> x >> t.foe >> x >> x >> x >> x >> x >> n) {
        string line;
        getline(cin, line);
        while (n--) getline(cin, line);
        cin >> n;
        while (n--) {
            Unit u;
            int loc;
            cin >> x >> u.id >> loc >> x >> u.cost >> u.a >> u.d >> line >> x >> x >> x;
            (loc == 0 ? t.hand : loc == 1 ? t.mine : t.theirs).push_back(u);
        }
        if (!t.mana) cout << "PICK " << draft(t.hand, policy) << endl;
        else {
            if (policy == 0) race(t);
            else if (policy == 1) control(t);
            else plan(t);
            if (!t.moves.empty()) t.moves.pop_back();
            cout << (t.moves.empty() ? "PASS" : t.moves) << endl;
        }
        t = Turn{};
    }
}
