// CR-010 Wave 2 offense fast evaluator.
//
// Input lines (stdin):
//   <variant> <mode> <seed> <seat> <opponent> <profile>
// Modes:
//   panel  -> opponent is one of empress,rampart,grow,wall,blitz (cr009/panel.hpp)
//   h2h    -> opponent is one of cr005,cr007,cr008,cr009 (reference bots)
//   ef     -> opponent is independent cr010_wave1 empress_fortress
// Profiles:
//   gold      -> royale::liveGold (250 turns, 25 Knight HP, 1 birth sweep)
//   converged -> royale::Profile{250,25,999}
//
// Output: one CSV row per game with candidate and opponent telemetry.
#include <array>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "../../cr008/sim.hpp"

#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#include "variants.hpp"
#include "../../cr009/panel.hpp"

#define strategy ref007
#include "../../cr007/candidate.cpp"
#undef strategy
#define strategy ref008
#include "../../cr008/candidate.cpp"
#undef strategy
#define strategy ref009
#include "../../cr009/candidate.cpp"
#undef strategy

#include "../../cr010_wave1/opponents/independent_opponents.hpp"

using namespace std;
using royale::Game;
using royale::Order;

struct D005 : cr005::Player {
    using S = cr005::Site;
    using U = cr005::Unit;
};
struct D007 : ref007::Player {
    using S = ref007::Site;
    using U = ref007::Unit;
};
struct D008 : ref008::Player {
    using S = ref008::Site;
    using U = ref008::Unit;
};
struct D009 : ref009::Player {
    using S = ref009::Site;
    using U = ref009::Unit;
};
struct W2Driver : w2::Player {
    using S = cr005::Site;
    using U = cr005::Unit;
    explicit W2Driver(const w2::Config &cfg) : w2::Player(cfg) {}
};

template <class T>
Order drive(const Game &g, int p, T &player) {
    vector<typename T::S> sites;
    vector<typename T::U> units;
    g.observe(
        p,
        [&](const auto &s) {
            sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap, s.kind,
                             s.side, s.a, s.b});
        },
        [&](const auto &u) {
            units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
        });
    auto [action, train] = player.play(sites, units, g.gold[p], g.touched(p));
    return {action, train};
}

Order drive_ef(const Game &g, int p, cr010_opp::EmpressFortress &opp) {
    cr010_opp::View v;
    v.turn = g.turn + 1;
    v.remaining = 250 - g.turn;
    v.gold = g.gold[p];
    v.touched = g.touched(p);
    v.seat = p;
    g.observe(
        p,
        [&](const royale::Site &s) {
            cr010_opp::Site o;
            o.id = s.id;
            o.x = s.x;
            o.y = s.y;
            o.r = s.r;
            o.gold = s.gold;
            o.cap = s.cap;
            o.kind = s.kind;
            o.side = s.side;
            o.a = s.a;
            o.b = s.b;
            v.sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            cr010_opp::Unit o;
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            v.units.push_back(o);
        });
    auto d = opp.play(v);
    return {d.action, d.train};
}

int count_train_requests(const string &train) {
    istringstream in(train);
    string token;
    if (!(in >> token) || token != "TRAIN") return 0;
    int count = 0;
    while (in >> token) ++count;
    return count;
}

struct Result {
    string variant, mode, profile, opponent;
    int seed = 0, seat = 0;
    int turns = 0, own_hp = 0, enemy_hp = 0;
    double score = 0.0;
    int early = 0, late = 0;
    int own_knights = 0, own_giants = 0, own_archers = 0;
    int own_orders = 0, own_batches = 0, own_late_k = 0;
    int own_late_requests = 0, opp_late_requests = 0;
    int opp_knights = 0, opp_giants = 0;
    int warnings = 0, faults = 0;
};

int main(int argc, char **argv) {
    if (argc > 1 && string(argv[1]) == "--list") {
        for (const auto &name : w2::variant_names()) cout << name << '\n';
        return 0;
    }
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string variant, mode, profile, opponent;
    int seed = 0, seat = 0;
    try {
        while (cin >> variant >> mode >> seed >> seat >> opponent >> profile) {
            if (seat != 0 && seat != 1) throw invalid_argument("seat must be 0 or 1");
            if (profile != "gold" && profile != "converged")
                throw invalid_argument("unknown profile: " + profile);
            royale::Profile prof =
                profile == "gold" ? royale::liveGold : royale::Profile{250, 25, 999};
            Game g(seed, prof);

            w2::Config cfg;
            bool baseline = variant == "baseline";
            if (!baseline) cfg = w2::config_for(variant);

            D005 r5;
            D005 r5Opp;
            D007 r7;
            D008 r8;
            D009 r9;
            W2Driver varBot(cfg);
            panel::Opponent oldPanel;
            ring::Opponent ringPanel;
            cr010_opp::EmpressFortress efOpponent;

            Result result;
            result.variant = variant;
            result.mode = mode;
            result.profile = profile;
            result.seed = seed;
            result.seat = seat;
            result.opponent = opponent;

            bool faulted = false;
            const int other = 1 - seat;
            while (!g.done()) {
                array<Order, 2> cmd;
                const int turn_before = g.turn;
                if (baseline) cmd[seat] = drive(g, seat, r5);
                else cmd[seat] = drive(g, seat, varBot);

                if (mode == "panel") {
                    if (opponent == "wall" || opponent == "blitz") {
                        cmd[other] = oldPanel.play(g, other, opponent);
                    } else {
                        cmd[other] = ringPanel.play(g, other, opponent);
                    }
                } else if (mode == "h2h") {
                    if (opponent == "cr005") cmd[other] = drive(g, other, r5Opp);
                    else if (opponent == "cr007") cmd[other] = drive(g, other, r7);
                    else if (opponent == "cr008") cmd[other] = drive(g, other, r8);
                    else if (opponent == "cr009") cmd[other] = drive(g, other, r9);
                    else throw invalid_argument("unknown h2h opponent: " + opponent);
                } else if (mode == "ef") {
                    cmd[other] = drive_ef(g, other, efOpponent);
                } else {
                    throw invalid_argument("unknown mode: " + mode);
                }

                if (turn_before >= 180) {
                    result.own_late_requests += count_train_requests(cmd[seat].train);
                    result.opp_late_requests += count_train_requests(cmd[other].train);
                }
                g.step(cmd);
                const auto &own = g.events[seat];
                const auto &foe = g.events[other];
                result.own_orders += own.bought;
                result.own_batches += own.spawned;
                result.own_knights += own.purchases[0];
                result.own_archers += own.purchases[1];
                result.own_giants += own.purchases[2];
                result.opp_knights += foe.purchases[0];
                result.opp_giants += foe.purchases[2];
                result.warnings += int(own.warnings.size() + foe.warnings.size());
                if (g.fault[0] || g.fault[1]) faulted = true;
                if (g.turn > 180) result.own_late_k += own.purchases[0];
            }
            result.turns = g.turn;
            result.own_hp = g.score(seat);
            result.enemy_hp = g.score(other);
            result.score = result.own_hp == result.enemy_hp
                               ? 0.5
                               : (result.own_hp > result.enemy_hp ? 1.0 : 0.0);
            result.early = result.own_hp == 0 && result.turns <= 100;
            result.late = result.own_hp == 0 && result.turns > 100;
            result.faults = faulted ? 1 : 0;

            cout << result.variant << ',' << result.mode << ',' << result.profile << ','
                 << result.seed << ',' << result.seat << ',' << result.opponent << ','
                 << result.turns << ',' << result.own_hp << ',' << result.enemy_hp << ','
                 << result.score << ',' << result.early << ',' << result.late << ','
                 << result.own_knights << ',' << result.own_giants << ','
                 << result.own_archers << ',' << result.own_orders << ','
                 << result.own_batches << ',' << result.own_late_k << ','
                 << result.own_late_requests << ',' << result.opp_late_requests << ','
                 << result.opp_knights << ',' << result.opp_giants << ','
                 << result.warnings << ',' << result.faults << '\n';
        }
    } catch (const exception &exc) {
        cerr << "eval: " << exc.what() << '\n';
        return 2;
    }
    return 0;
}
