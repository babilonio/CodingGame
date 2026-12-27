// CR-010 Wave 3 hardened canonical Two-Axis evaluation arena.
//
// Strict C++17 runner. Compile with
//   -DCANDIDATE_HEADER='"path/to/candidate.cpp"'
// to evaluate any single-file #define LOCAL_ARENA bot exposing namespace
// strategy::Player with Player::play(sites, units, gold, touched) ->
// pair<string,string>.
//
// Independent Empress macro interface (all defaults preserve Wave 2):
//   -DIND_EMPREss_HEADER='"../../cr010_wave2/arena/empress_v2.hpp"'
//   -DIND_EMPREss_NS=cr010_v2
//   -DIND_EMPREss_CLASS=EmpressV2
//   -DIND_EMPREss_NAME='"empress_v2"'
// (The all-uppercase IND_EMPRESS_* spellings are also accepted.)
//
// Jobs arrive on stdin, one per line:
//   <axis> <seed> <seat> <opponent> <profile>
// axis 1 = opponent panel (empress, rampart, grow, wall, blitz,
//          IND_EMPREss_NAME default empress_v2)
// axis 2 = direct head-to-head vs cr005, cr007, cr008, cr009
// profile = gold (250 turns, 25 Knight HP, birthPasses=1) or
//           converged (250 turns, 25 Knight HP, birthPasses=999)
// seat = 0 or 1
//
// Unknown axis, opponent, profile or seat is a hard error (non-zero exit with
// a message on stderr); no silent fallback is ever used.
//
// Output: CSV rows on stdout, one per game, with the header defined below.

#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <sstream>
#include <stdexcept>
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

// Pluggable independent Empress macro interface. Accept both the exact
// IND_EMPREss_* spelling from the Wave 3 ticket and the all-uppercase variant.
#ifdef IND_EMPREss_HEADER
#define CR010_W3_IND_HEADER IND_EMPREss_HEADER
#elif defined(IND_EMPRESS_HEADER)
#define CR010_W3_IND_HEADER IND_EMPRESS_HEADER
#else
#define CR010_W3_IND_HEADER "../../cr010_wave2/arena/empress_v2.hpp"
#endif

#ifdef IND_EMPREss_NS
#define CR010_W3_IND_NS IND_EMPREss_NS
#elif defined(IND_EMPRESS_NS)
#define CR010_W3_IND_NS IND_EMPRESS_NS
#else
#define CR010_W3_IND_NS cr010_v2
#endif

#ifdef IND_EMPREss_CLASS
#define CR010_W3_IND_CLASS IND_EMPREss_CLASS
#elif defined(IND_EMPRESS_CLASS)
#define CR010_W3_IND_CLASS IND_EMPRESS_CLASS
#else
#define CR010_W3_IND_CLASS EmpressV2
#endif

#ifdef IND_EMPREss_NAME
#define CR010_W3_IND_NAME IND_EMPREss_NAME
#elif defined(IND_EMPRESS_NAME)
#define CR010_W3_IND_NAME IND_EMPRESS_NAME
#else
#define CR010_W3_IND_NAME "empress_v2"
#endif

#include CR010_W3_IND_HEADER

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
        if (opponent == "empress" || opponent == "rampart" || opponent == "grow")
            return ring_panel.play(g, seat, opponent);
        throw std::invalid_argument("unregistered axis 1 panel opponent: " + opponent);
    }
};

struct IndependentEmpressAdapter {
    CR010_W3_IND_NS::CR010_W3_IND_CLASS bot;
    Order play(const Game& g, int seat) {
        CR010_W3_IND_NS::View v;
        v.turn = g.turn + 1;
        v.remaining = 250 - g.turn;
        v.gold = g.gold[seat];
        v.touched = g.touched(seat);
        v.seat = seat;
        g.observe(
            seat,
            [&](const royale::Site& s) {
                CR010_W3_IND_NS::Site o;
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
                CR010_W3_IND_NS::Unit o;
                o.x = u.x;
                o.y = u.y;
                o.side = u.side;
                o.type = u.type;
                o.hp = u.hp;
                v.units.push_back(o);
            });
        CR010_W3_IND_NS::Decision dec = bot.play(v);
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
    if (profile == "gold") return royale::liveGold;
    if (profile == "converged") return royale::Profile{250, 25, 999};
    throw std::invalid_argument("unknown profile: " + profile);
}

bool is_profile(const std::string& profile) {
    return profile == "gold" || profile == "converged";
}

bool is_axis1_opponent(const std::string& opponent) {
    static const std::array<const char*, 5> kPanel = {
        "empress", "rampart", "grow", "wall", "blitz"};
    for (const char* name : kPanel)
        if (opponent == name) return true;
    return opponent == CR010_W3_IND_NAME;
}

bool is_axis2_reference(const std::string& opponent) {
    static const std::array<const char*, 4> kRefs = {
        "cr005", "cr007", "cr008", "cr009"};
    for (const char* name : kRefs)
        if (opponent == name) return true;
    return false;
}

struct Job {
    int axis = 0;
    long long seed = 0;
    int seat = 0;
    std::string opponent;
    std::string profile;
};

void validate_job(const Job& job) {
    if (job.seat != 0 && job.seat != 1)
        throw std::invalid_argument("unknown seat: " + std::to_string(job.seat));
    if (!is_profile(job.profile))
        throw std::invalid_argument("unknown profile: " + job.profile);
    if (job.axis == 1) {
        if (!is_axis1_opponent(job.opponent))
            throw std::invalid_argument("unknown axis 1 opponent: " + job.opponent);
    } else if (job.axis == 2) {
        if (!is_axis2_reference(job.opponent))
            throw std::invalid_argument("unknown axis 2 reference: " + job.opponent);
    } else {
        throw std::invalid_argument("unknown axis: " + std::to_string(job.axis));
    }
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
    int giant_tower_hits = 0;
    int builds_mine = 0;
    int builds_tower = 0;
    int builds_bar_k = 0;
    int builds_bar_g = 0;
    int repairs = 0;
    int travels = 0;
    int idle_cash_turns = 0;
    int cand_warnings = 0;
    int cand_faults = 0;
    int opp_warnings = 0;
    int opp_faults = 0;
};

struct PreStep {
    int gold[2]{};
    std::vector<int> kind;
    std::vector<int> side;
    std::vector<int> a;
    std::vector<int> r;
};

PreStep snapshot_pre(const Game& g) {
    PreStep pre;
    pre.gold[0] = g.gold[0];
    pre.gold[1] = g.gold[1];
    const std::size_t n = g.sites.size();
    pre.kind.reserve(n);
    pre.side.reserve(n);
    pre.a.reserve(n);
    pre.r.reserve(n);
    for (const auto& s : g.sites) {
        pre.kind.push_back(s.kind);
        pre.side.push_back(s.side);
        pre.a.push_back(s.a);
        pre.r.push_back(s.r);
    }
    return pre;
}

// Count Giant strikes on enemy Towers during the just-finished step.
// A Tower's only HP changes inside a step are: an enemy repair (+<=100 capped
// at 800, observable from Events{repair,site}), Giant strikes (-80 each),
// and the end-of-step decay (-4, observable from act()). Surviving Tower HP
// deltas therefore recover the exact strike count. For a Tower cleared in the
// step, use the minimum strike count implied by its HP plus surviving Giant
// contacts on the cleared site (the best observable bound without touching
// sim.hpp).
int count_giant_tower_hits(const PreStep& pre, const Game& g, int seat) {
    const int other = 1 - seat;
    const auto& foe = g.events[other];
    const int n = int(g.sites.size());
    std::vector<unsigned char> attack_tower(n, 0);
    std::vector<unsigned char> surviving_enemy_tower(n, 0);
    std::vector<int> attack_start(n, 0);
    for (int i = 0; i < n; ++i) {
        if (i >= int(pre.kind.size())) break;
        const int id = g.sites[i].id;
        const bool pre_enemy = pre.kind[i] == 1 && pre.side[i] == other;
        const bool new_enemy =
            !pre_enemy && foe.build == 1 && !foe.repair && foe.site == id;
        if (pre_enemy || new_enemy) {
            attack_tower[i] = 1;
            int a0 = pre_enemy ? pre.a[i] : 200;
            if (pre_enemy && foe.repair && foe.site == id)
                a0 = std::min(800, a0 + 100);
            attack_start[i] = a0;
        }
        if (g.sites[i].kind == 1 && g.sites[i].side == other &&
            (pre_enemy || new_enemy)) {
            surviving_enemy_tower[i] = 1;
        }
    }
    int total = 0;
    std::vector<int> inferred(n, 0);
    for (int i = 0; i < n; ++i) {
        if (!attack_tower[i] || !surviving_enemy_tower[i]) continue;
        const int before_decay = g.sites[i].a + 4;
        const int delta = attack_start[i] - before_decay;
        if (delta > 0 && delta % 80 == 0) {
            inferred[i] = delta / 80;
            total += inferred[i];
        }
    }
    std::vector<int> survivor_targets(n, 0);
    for (const auto& u : g.creeps[seat]) {
        if (u.type != 2) continue;
        for (int i = 0; i < n; ++i) {
            if (!attack_tower[i]) continue;
            const auto& s = g.sites[i];
            const double rsum = double(u.r) + double(s.r) + 5.0;
            if (royale::d2(u, s) < rsum * rsum) {
                ++survivor_targets[i];
                break;
            }
        }
    }
    for (int i = 0; i < n; ++i) {
        if (!attack_tower[i] || surviving_enemy_tower[i]) continue;
        const int a0 = attack_start[i];
        const int kmin = a0 <= 4 ? 0 : (a0 - 4 + 79) / 80;
        total += std::max(kmin, survivor_targets[i]);
    }
    return total;
}

void accumulate_step(const PreStep& pre, const Game& g, int seat,
                     const Order& own_order, Result& r) {
    if (g.turn > 0 && g.turn - 1 >= 180)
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
    r.cand_warnings += int(own.warnings.size());
    r.opp_warnings += int(foe.warnings.size());
    if (g.fault[seat]) r.cand_faults = 1;
    if (g.fault[1 - seat]) r.opp_faults = 1;
    if (g.turn > 180) r.late_k += own.purchases[0];

    if (own.build == 0) ++r.builds_mine;
    if (own.build == 1 && !own.repair) ++r.builds_tower;
    if (own.build == 2) ++r.builds_bar_k;
    if (own.build == 4) ++r.builds_bar_g;
    if (own.repair) ++r.repairs;
    if (own.travel) ++r.travels;
    if (pre.gold[seat] >= royale::cost[0] && own.spent == 0)
        ++r.idle_cash_turns;
    r.giant_tower_hits += count_giant_tower_hits(pre, g, seat);
}

void finish_result(const Game& g, int seat, Result& r) {
    r.turns = g.turn;
    r.own_hp = g.score(seat);
    r.enemy_hp = g.score(1 - seat);
    r.score = r.own_hp == r.enemy_hp ? 0.5 : (r.own_hp > r.enemy_hp ? 1.0 : 0.0);
    r.early = (r.own_hp == 0 && r.turns <= 100) ? 1 : 0;
    r.late = (r.own_hp == 0 && r.turns > 100) ? 1 : 0;
}

Result run_axis1(long long seed, int seat, const std::string& opponent,
                 const std::string& profile) {
    Game g(seed, select_profile(profile));
    CandidateDriver bot;
    PanelAdapter panel_opponent;
    IndependentEmpressAdapter independent;
    Result r;
    r.seed = seed;
    r.seat = seat;
    r.axis = 1;
    r.opponent = opponent;
    r.profile = profile;
    while (!g.done()) {
        std::array<Order, 2> orders;
        orders[seat] = drive_bot(g, seat, bot);
        const int foe = 1 - seat;
        if (opponent == CR010_W3_IND_NAME)
            orders[foe] = independent.play(g, foe);
        else
            orders[foe] = panel_opponent.play(g, foe, opponent);
        const PreStep pre = snapshot_pre(g);
        g.step(orders);
        accumulate_step(pre, g, seat, orders[seat], r);
    }
    finish_result(g, seat, r);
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
    while (!g.done()) {
        std::array<Order, 2> orders;
        orders[seat] = drive_bot(g, seat, bot);
        orders[1 - seat] = drive_bot(g, 1 - seat, ref);
        const PreStep pre = snapshot_pre(g);
        g.step(orders);
        accumulate_step(pre, g, seat, orders[seat], r);
    }
    finish_result(g, seat, r);
    return r;
}

Result run_axis2(long long seed, int seat, const std::string& opponent,
                 const std::string& profile) {
    if (opponent == "cr005")
        return run_axis2_ref<Ref005Driver>(seed, seat, "cr005", profile);
    if (opponent == "cr007")
        return run_axis2_ref<Ref007Driver>(seed, seat, "cr007", profile);
    if (opponent == "cr008")
        return run_axis2_ref<Ref008Driver>(seed, seat, "cr008", profile);
    if (opponent == "cr009")
        return run_axis2_ref<Ref009Driver>(seed, seat, "cr009", profile);
    throw std::invalid_argument("unknown axis 2 reference: " + opponent);
}

void print_row(const Result& r) {
    const char* score_text = r.score == 0.0 ? "0" : (r.score == 1.0 ? "1" : "0.5");
    std::cout << r.seed << ',' << r.seat << ',' << r.axis << ',' << r.opponent
              << ',' << r.profile << ',' << r.turns << ',' << r.own_hp << ','
              << r.enemy_hp << ',' << score_text << ',' << r.early << ','
              << r.late << ',' << r.late_k << ',' << r.late_requests << ','
              << r.knights << ',' << r.giants << ',' << r.archers << ','
              << r.orders << ',' << r.batches << ',' << r.gold << ','
              << r.hits << ',' << r.giant_tower_hits << ',' << r.builds_mine
              << ',' << r.builds_tower << ',' << r.builds_bar_k << ','
              << r.builds_bar_g << ',' << r.repairs << ',' << r.travels << ','
              << r.idle_cash_turns << ',' << r.cand_warnings << ','
              << r.cand_faults << ',' << r.opp_warnings << ',' << r.opp_faults
              << '\n';
}

}  // namespace

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    try {
        std::vector<Job> jobs;
        std::string line;
        std::size_t line_no = 0;
        while (std::getline(std::cin, line)) {
            ++line_no;
            if (line.find_first_not_of(" \t\r\n") == std::string::npos) continue;
            std::istringstream in(line);
            Job job;
            std::string extra;
            if (!(in >> job.axis >> job.seed >> job.seat >> job.opponent >>
                  job.profile)) {
                throw std::invalid_argument("malformed job at line " +
                                            std::to_string(line_no));
            }
            if (in >> extra) {
                throw std::invalid_argument("unexpected token at line " +
                                            std::to_string(line_no) + ": " +
                                            extra);
            }
            validate_job(job);
            jobs.push_back(job);
        }
        std::cout << "seed,seat,axis,opponent,profile,turns,own_hp,enemy_hp,"
                     "score,early,late,late_k,late_requests,knights,giants,"
                     "archers,orders,batches,gold,hits,giant_tower_hits,"
                     "builds_mine,builds_tower,builds_bar_k,builds_bar_g,"
                     "repairs,travels,idle_cash_turns,cand_warnings,"
                     "cand_faults,opp_warnings,opp_faults\n";
        for (const Job& job : jobs) {
            Result r;
            if (job.axis == 1)
                r = run_axis1(job.seed, job.seat, job.opponent, job.profile);
            else
                r = run_axis2(job.seed, job.seat, job.opponent, job.profile);
            print_row(r);
        }
    } catch (const std::exception& exc) {
        std::cerr << "two_axis_arena: " << exc.what() << '\n';
        return 2;
    }
    return 0;
}
