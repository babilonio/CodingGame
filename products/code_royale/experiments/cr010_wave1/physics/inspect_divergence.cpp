// First-divergence and parity inspector for CR-010 Wave 1 physics audit.
// Reads the same text stream format as cr009/replay.cpp.
// Compile with -DCR010_BASELINE to select the audited cr008/sim.hpp port;
// otherwise includes sim_candidate.hpp (a drop-in replacement).
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#ifdef CR010_BASELINE
#include "../../cr008/sim.hpp"
#else
#include "sim_candidate.hpp"
#endif

#define LOCAL_ARENA
#define strategy ranked
#include "../../../releases/42109365.cpp"
#undef strategy
#define strategy seven
#include "../../cr007/candidate.cpp"
#undef strategy
#define strategy eight
#include "../../cr008/candidate.cpp"
#undef strategy

using namespace std;
using royale::Game;
using royale::Order;

struct rankedDriver : ranked::Player {
    using S = ranked::Site;
    using U = ranked::Unit;
};
struct sevenDriver : seven::Player {
    using S = seven::Site;
    using U = seven::Unit;
};
struct eightDriver : eight::Player {
    using S = eight::Site;
    using U = eight::Unit;
};

template<class T>
static Order drive(const Game& g, int p, T& player) {
    vector<typename T::S> sites;
    vector<typename T::U> units;
    g.observe(p, [&](auto s) {
        sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap,
                         s.kind, s.side, s.a, s.b});
    }, [&](auto u) {
        units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
    });
    auto [action, train] = player.play(sites, units, g.gold[p], g.touched(p));
    return {action, train};
}

static string category(const string& action) {
    size_t sp = action.find(' ');
    return sp == string::npos ? action : action.substr(0, sp);
}

static string quoted(const string& s) {
    string out = "\"";
    for (char c : s) {
        if (c == '"' || c == '\\') out.push_back('\\');
        out.push_back(c);
    }
    out.push_back('"');
    return out;
}

static void printStateBefore(const Game& g, int p, int turn,
                             const Order& live, const Order& pred) {
    double nearest = 1e30;
    int threats = 0;
    for (const auto& u : g.creeps[1 - p]) {
        if (u.type == 0) {
            nearest = min(nearest, sqrt(royale::d2(u, g.q[p])));
            ++threats;
        }
    }
    int towers[2]{}, bars[2]{}, mines[2]{};
    for (const auto& s : g.sites) {
        if (s.side == 0 || s.side == 1) {
            if (s.kind == 0) ++mines[s.side];
            else if (s.kind == 1) ++towers[s.side];
            else if (s.kind == 2) ++bars[s.side];
        }
    }
    int touched = g.touched(p);
    cout << "DIVERGE turn=" << turn
         << " live_action=" << quoted(live.action)
         << " live_train=" << quoted(live.train)
         << " sim_action=" << quoted(pred.action)
         << " sim_train=" << quoted(pred.train)
         << " live_kind=" << category(live.action)
         << " sim_kind=" << category(pred.action)
         << " trigger=";
    if (live.train != pred.train)
        cout << "training_or_gold";
    else if (category(live.action) != category(pred.action))
        cout << "action_branch_touch_gold_or_threat";
    else
        cout << "coordinate_or_evade_state_drift";
    cout << "\nSTATE gold=" << g.gold[p]
         << " touched=" << touched
         << " q=(" << g.q[p].x << "," << g.q[p].y << ") hp=" << g.q[p].hp
         << " eq=(" << g.q[1 - p].x << "," << g.q[1 - p].y
         << ") ehp=" << g.q[1 - p].hp
         << " nearest_enemy_knight=" << (threats ? nearest : -1.0)
         << " enemy_knights=" << threats
         << " own_towers=" << towers[p]
         << " enemy_towers=" << towers[1 - p]
         << " own_bars=" << bars[p]
         << " enemy_bars=" << bars[1 - p]
         << " own_mines=" << mines[p]
         << " enemy_mines=" << mines[1 - p] << "\n";
    if (touched >= 0 && touched < int(g.sites.size())) {
        const auto& s = g.sites[touched];
        cout << "TOUCHED id=" << s.id
             << " kind=" << s.kind
             << " side=" << (s.side == -1 ? -1 : (s.side ^ p))
             << " value=" << s.a
             << " sub=" << s.b
             << " gold=" << s.gold
             << " cap=" << s.cap
             << " radius=" << s.r
             << " distance=" << sqrt(royale::d2(s, g.q[p])) << "\n";
    }
    if (!g.events[p].warnings.empty()) {
        cout << "LAST_WARNINGS";
        for (const auto& w : g.events[p].warnings)
            cout << " " << quoted(w);
        cout << "\n";
    }
}

int main() {
    int seed, p, version, hp, passes;
    while (cin >> seed >> p >> version >> hp >> passes) {
        Game g(seed, {250, hp, passes});
        int n, div = 0, miss = 0, warnings = 0;
        cin >> n;
        cin.ignore();
        rankedDriver r;
        sevenDriver s;
        eightDriver t;
        for (int i = 1; i <= n; ++i) {
            array<Order, 2> cmd;
            for (auto& o : cmd) {
                getline(cin, o.action);
                getline(cin, o.train);
            }
            if (g.done()) continue;
            Order pred = version == 5 ? drive(g, p, r)
                       : version == 7 ? drive(g, p, s)
                                      : drive(g, p, t);
            if (pred.action != cmd[p].action || pred.train != cmd[p].train) {
                if (!div) {
                    div = i;
                    printStateBefore(g, p, i, cmd[p], pred);
                }
                ++miss;
            }
            g.step(cmd);
            warnings += int(g.events[0].warnings.size());
            warnings += int(g.events[1].warnings.size());
        }
        cout << "RESULT seed=" << seed << " seat=" << p
             << " version=" << version
             << " turns=" << g.turn
             << " own=" << g.score(p)
             << " enemy=" << g.score(1 - p)
             << " div=" << div
             << " miss=" << miss
             << " warnings=" << warnings << "\n";
    }
    return 0;
}
