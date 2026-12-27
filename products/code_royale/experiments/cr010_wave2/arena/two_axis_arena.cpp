// CR-010 Wave 2 unified Two-Axis Evaluation Arena.
//
// Compile with -DCANDIDATE_HEADER='"path/to/candidate.cpp"' to evaluate any
// single-file #define LOCAL_ARENA bot exposing namespace strategy::Player with
// Player::play(sites, units, gold, touched) -> pair<string,string>.
//
// Jobs arrive on stdin, one per line:
//   <axis> <seed> <seat> <opponent> <profile>
// axis 1 = opponent panel (empress, rampart, grow, wall, blitz, empress_v2)
// axis 2 = direct head-to-head vs cr005, cr007, cr008, cr009
// profile = gold (250 turns, 25 Knight HP, birthPasses=1) or
//           converged (250 turns, 25 Knight HP, birthPasses=999)
//
// Output: CSV rows on stdout, one per game.

#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#include "../../cr008/sim.hpp"

#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif

// Reference controls used on Axis 2.
#define strategy ref005
#include "../../../releases/42109365.cpp"
#undef strategy
#define strategy ref007
#include "../../cr007/candidate.cpp"
#undef strategy
#define strategy ref008
#include "../../cr008/candidate.cpp"
#undef strategy
#define strategy ref009
#include "../../cr009/candidate.cpp"
#undef strategy

// Candidate under evaluation.
#ifndef CANDIDATE_HEADER
#define CANDIDATE_HEADER "../../../releases/42109365.cpp"
#endif
#define strategy candidate_bot
#include CANDIDATE_HEADER
#undef strategy

#include "../../cr009/panel.hpp"
#include "empress_v2.hpp"

namespace {

using royale::Game;
using royale::Order;

struct CandidateDriver : candidate_bot::Player {
    using S = candidate_bot::Site;
    using U = candidate_bot::Unit;
};
struct Ref005Driver : ref005::Player {
    using S = ref005::Site;
    using U = ref005::Unit;
};
struct Ref007Driver : ref007::Player {
    using S = ref007::Site;
    using U = ref007::Unit;
};
struct Ref008Driver : ref008::Player {
    using S = ref008::Site;
    using U = ref008::Unit;
};
struct Ref009Driver : ref009::Player {
    using S = ref009::Site;
    using U = ref009::Unit;
};

template <class T>
Order drive_bot(const Game& g, int seat, T& player) {
    std::vector<typename T::S> sites;
    std::vector<typename T::U> units;
    g.observe(
        seat,
        [&](const auto& s) {
            sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap, s.kind,
                             s.side, s.a, s.b});
        },
        [&](const auto& u) {
            units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
        });
    auto [action, train] = player.play(sites, units, g.gold[seat], g.touched(seat));
    return {action, train};
}

struct PanelAdapter {
    panel::Opponent old_panel;
    ring::Opponent ring_panel;
    Order play(const Game& g, int seat, const std::string& opponent) {
        if (opponent == "wall" || opponent == "blitz")
            return old_panel.play(g, seat, opponent);
        return ring_panel.play(g, seat, opponent);
    }
};

struct EmpressV2Adapter {
    cr010_v2::EmpressV2 bot;
    Order play(const Game& g, int seat) {
        cr010_v2::View v;
        v.turn = g.turn + 1;
        v.remaining = 250 - g.turn;
        v.gold = g.gold[seat];
        v.touched = g.touched(seat);
        v.seat = seat;
        g.observe(
            seat,
            [&](const royale::Site& s) {
                cr010_v2::Site o;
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
            [&](const royale::Unit& u) {
                cr010_v2::Unit o;
                o.x = u.x;
                o.y = u.y;
                o.side = u.side;
                o.type = u.type;
                o.hp = u.hp;
                v.units.push_back(o);
            });
        cr010_v2::Decision dec = bot.play(v);
        return {dec.action, dec.train};
    }
};

int count_train_requests(const std::string& train) {
    std::istringstream in(train);
    std::string token;
    if (!(in >> token) || token != "TRAIN") return 0;
    int count = 0;
    while (in >> token) ++count;
    return count;
}

royale::Profile select_profile(const std::string& profile) {
    if (profile == "converged") return royale::Profile{250, 25, 999};
    return royale::liveGold;
}

struct Result {
    long long seed = 0;
    int seat = 0;
    int axis = 0;
    std::string opponent;
    std::string profile;
    int turns = 0;
    int own_hp = 0;
    int enemy_hp = 0;
    double score = 0.0;
    int early = 0;
    int late = 0;
    int late_k = 0;
    int late_requests = 0;
    int knights = 0;
    int giants = 0;
    int archers = 0;
    int orders = 0;
    int batches = 0;
    int gold = 0;
    int hits = 0;
    int warnings = 0;
    int faults = 0;
};

void accumulate_step(const Game& g, int seat, int turn_before,
                     const Order& own_order, Result& r) {
    if (turn_before >= 180)
        r.late_requests += count_train_requests(own_order.train);
    const auto& own = g.events[seat];
    const auto& foe = g.events[1 - seat];
    r.orders += own.bought;
    r.batches += own.spawned;
    r.knights += own.purchases[0];
    r.archers += own.purchases[1];
    r.giants += own.purchases[2];
    r.gold += own.paid;
    r.hits += own.hits;
    r.warnings += int(own.warnings.size() + foe.warnings.size());
    if (g.turn > 180) r.late_k += own.purchases[0];
}

void finish_result(const Game& g, int seat, Result& r, bool faulted) {
    r.turns = g.turn;
    r.own_hp = g.score(seat);
    r.enemy_hp = g.score(1 - seat);
    r.score = r.own_hp == r.enemy_hp ? 0.5 : (r.own_hp > r.enemy_hp ? 1.0 : 0.0);
    r.early = (r.own_hp == 0 && r.turns <= 100) ? 1 : 0;
    r.late = (r.own_hp == 0 && r.turns > 100) ? 1 : 0;
    r.faults = faulted ? 1 : 0;
}

Result run_axis1(long long seed, int seat, const std::string& opponent,
                 const std::string& profile) {
    Game g(seed, select_profile(profile));
    CandidateDriver bot;
    PanelAdapter panel_opponent;
    EmpressV2Adapter empress_v2;
    Result r;
    r.seed = seed;
    r.seat = seat;
    r.axis = 1;
    r.opponent = opponent;
    r.profile = profile;
    bool faulted = false;
    while (!g.done()) {
        std::array<Order, 2> orders;
        orders[seat] = drive_bot(g, seat, bot);
        int foe = 1 - seat;
        if (opponent == "empress_v2")
            orders[foe] = empress_v2.play(g, foe);
        else
            orders[foe] = panel_opponent.play(g, foe, opponent);
        const int turn_before = g.turn;
        g.step(orders);
        accumulate_step(g, seat, turn_before, orders[seat], r);
        if (g.fault[0] || g.fault[1]) faulted = true;
    }
    finish_result(g, seat, r, faulted);
    return r;
}

template <class RefDriver>
Result run_axis2_ref(long long seed, int seat, const std::string& opponent,
                     const std::string& profile) {
    Game g(seed, select_profile(profile));
    CandidateDriver bot;
    RefDriver ref;
    Result r;
    r.seed = seed;
    r.seat = seat;
    r.axis = 2;
    r.opponent = opponent;
    r.profile = profile;
    bool faulted = false;
    while (!g.done()) {
        std::array<Order, 2> orders;
        orders[seat] = drive_bot(g, seat, bot);
        orders[1 - seat] = drive_bot(g, 1 - seat, ref);
        const int turn_before = g.turn;
        g.step(orders);
        accumulate_step(g, seat, turn_before, orders[seat], r);
        if (g.fault[0] || g.fault[1]) faulted = true;
    }
    finish_result(g, seat, r, faulted);
    return r;
}

Result run_axis2(long long seed, int seat, const std::string& opponent,
                 const std::string& profile) {
    if (opponent == "cr005" || opponent == "42109365")
        return run_axis2_ref<Ref005Driver>(seed, seat, "cr005", profile);
    if (opponent == "cr007")
        return run_axis2_ref<Ref007Driver>(seed, seat, "cr007", profile);
    if (opponent == "cr008")
        return run_axis2_ref<Ref008Driver>(seed, seat, "cr008", profile);
    if (opponent == "cr009")
        return run_axis2_ref<Ref009Driver>(seed, seat, "cr009", profile);
    throw std::invalid_argument("unknown axis 2 reference: " + opponent);
}

}  // namespace

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::cout << "seed,seat,axis,opponent,profile,turns,own_hp,enemy_hp,score,"
                 "early,late,late_k,late_requests,knights,giants,archers,orders,"
                 "batches,gold,hits,warnings,faults\n";
    int axis = 0, seat = 0;
    long long seed = 0;
    std::string opponent, profile;
    try {
        while (std::cin >> axis >> seed >> seat >> opponent >> profile) {
            Result r;
            if (axis == 1)
                r = run_axis1(seed, seat, opponent, profile);
            else if (axis == 2)
                r = run_axis2(seed, seat, opponent, profile);
            else
                throw std::invalid_argument("unknown axis: " + std::to_string(axis));
            std::cout << r.seed << ',' << r.seat << ',' << r.axis << ','
                      << r.opponent << ',' << r.profile << ',' << r.turns << ','
                      << r.own_hp << ',' << r.enemy_hp << ',' << r.score << ','
                      << r.early << ',' << r.late << ',' << r.late_k << ','
                      << r.late_requests << ',' << r.knights << ',' << r.giants
                      << ',' << r.archers << ',' << r.orders << ',' << r.batches
                      << ',' << r.gold << ',' << r.hits << ',' << r.warnings
                      << ',' << r.faults << '\n';
        }
    } catch (const std::exception& exc) {
        std::cerr << "two_axis_arena: " << exc.what() << '\n';
        return 2;
    }
    return 0;
}
