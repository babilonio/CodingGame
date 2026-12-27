// CR-010 Wave 3 Track 4 mechanism telemetry probe.
// Offline only. Build with the same CR010_T4_* macros as variants.hpp.
// Compiler: g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror
// with -DCR010_T4_DENY=... -DCR010_T4_RESILIENCE=... -DCR010_T4_ARCHER=...
// Usage: telemetry [seeds_file] [gold|converged|both]
// Emits one JSON object on stdout.

#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#include "variants.hpp"
#include "../../cr008/sim.hpp"
#include "../../cr008/panel.hpp"
#include "../../cr009/panel.hpp"
#include "../empress_v3/empress_v3.hpp"

#define strategy ref009_tel
#include "../../cr009/candidate.cpp"
#undef strategy

#include <array>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <vector>

namespace {
using royale::Game;
using royale::Order;

Order opponent_order(const Game& g, int seat, const std::string& opponent,
                     panel::Opponent& old_panel, ring::Opponent& ring_panel,
                     cr010_v3::EmpressV3& ind_bot) {
    if (opponent == "wall" || opponent == "blitz")
        return old_panel.play(g, seat, opponent);
    if (opponent == "empress" || opponent == "rampart" || opponent == "grow")
        return ring_panel.play(g, seat, opponent);
    if (opponent == "empress_v3") {
        cr010_v3::View v;
        v.turn = g.turn + 1;
        v.remaining = 250 - g.turn;
        v.gold = g.gold[seat];
        v.touched = g.touched(seat);
        v.seat = seat;
        g.observe(
            seat,
            [&](const royale::Site& s) {
                cr010_v3::Site o;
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
                cr010_v3::Unit o;
                o.x = u.x;
                o.y = u.y;
                o.side = u.side;
                o.type = u.type;
                o.hp = u.hp;
                v.units.push_back(o);
            });
        cr010_v3::Decision dec = ind_bot.play(v);
        return {dec.action, dec.train};
    }
    throw std::invalid_argument("unknown telemetry opponent: " + opponent);
}

struct Summary {
    double games = 0;
    double own_hp = 0, enemy_hp = 0, score = 0;
    double early_deaths = 0, late_deaths = 0;
    double enemy_income = 0, ctrl_income = 0;
    double enemy_knight_orders = 0, ctrl_knight_orders = 0;
    double enemy_orders = 0, ctrl_orders = 0;
    double enemy_mines_demolished = 0, denied_gold = 0;
    double enemy_barracks_demolished = 0;
    double excursions = 0, excursion_turns = 0;
    double queen_mine_dem = 0, queen_bar_dem = 0;
    double hp_damage_excursions = 0, aborts = 0;
    double archer_barracks_builds = 0, archer_purchases = 0;
    double archer_ready_turns = 0, archer_cash100 = 0, archer_cash180 = 0;
    double giant_barracks_builds = 0, giant_purchases = 0;
    double enemy_giant_purchases = 0;
    double own_repairs = 0, own_tower_builds = 0;
    double turns_total = 0, action_changed = 0, train_changed = 0;
    double cand_warnings = 0, cand_faults = 0, opp_warnings = 0, opp_faults = 0;

    void add(const Summary& o) {
        games += o.games;
        own_hp += o.own_hp;
        enemy_hp += o.enemy_hp;
        score += o.score;
        early_deaths += o.early_deaths;
        late_deaths += o.late_deaths;
        enemy_income += o.enemy_income;
        ctrl_income += o.ctrl_income;
        enemy_knight_orders += o.enemy_knight_orders;
        ctrl_knight_orders += o.ctrl_knight_orders;
        enemy_orders += o.enemy_orders;
        ctrl_orders += o.ctrl_orders;
        enemy_mines_demolished += o.enemy_mines_demolished;
        denied_gold += o.denied_gold;
        enemy_barracks_demolished += o.enemy_barracks_demolished;
        excursions += o.excursions;
        excursion_turns += o.excursion_turns;
        queen_mine_dem += o.queen_mine_dem;
        queen_bar_dem += o.queen_bar_dem;
        hp_damage_excursions += o.hp_damage_excursions;
        aborts += o.aborts;
        archer_barracks_builds += o.archer_barracks_builds;
        archer_purchases += o.archer_purchases;
        archer_ready_turns += o.archer_ready_turns;
        archer_cash100 += o.archer_cash100;
        archer_cash180 += o.archer_cash180;
        giant_barracks_builds += o.giant_barracks_builds;
        giant_purchases += o.giant_purchases;
        enemy_giant_purchases += o.enemy_giant_purchases;
        own_repairs += o.own_repairs;
        own_tower_builds += o.own_tower_builds;
        turns_total += o.turns_total;
        action_changed += o.action_changed;
        train_changed += o.train_changed;
        cand_warnings += o.cand_warnings;
        cand_faults += o.cand_faults;
        opp_warnings += o.opp_warnings;
        opp_faults += o.opp_faults;
    }
};

royale::Profile select_profile(const std::string& profile) {
    if (profile == "gold") return royale::liveGold;
    if (profile == "converged") return royale::Profile{250, 25, 999};
    throw std::invalid_argument("unknown profile: " + profile);
}

Summary run_candidate(long long seed, int seat, const std::string& opponent,
                      const std::string& profile) {
    Game g(seed, select_profile(profile));
    strategy::Player cand;
    ref009_tel::Player mirror;
    panel::Opponent old_panel;
    ring::Opponent ring_panel;
    cr010_v3::EmpressV3 ind_bot;
    Summary r;
    while (!g.done()) {
        std::vector<strategy::Site> csites;
        std::vector<strategy::Unit> cunits;
        std::vector<ref009_tel::Site> msites;
        std::vector<ref009_tel::Unit> munits;
        g.observe(
            seat,
            [&](const royale::Site& s) {
                csites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap,
                                  s.kind, s.side, s.a, s.b});
                msites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap,
                                  s.kind, s.side, s.a, s.b});
            },
            [&](const royale::Unit& u) {
                cunits.push_back({{u.x, u.y}, u.side, u.type, u.hp});
                munits.push_back({{u.x, u.y}, u.side, u.type, u.hp});
            });
        int gold = g.gold[seat];
        int touched = g.touched(seat);
        auto [ca, ct] = cand.play(csites, cunits, gold, touched);
        auto [ma, mt] = mirror.play(msites, munits, gold, touched);
        ++r.turns_total;
        if (ca != ma) ++r.action_changed;
        if (ct != mt) ++r.train_changed;

        Order own{ca, ct};
        const int foe = 1 - seat;
        Order opp = opponent_order(g, foe, opponent, old_panel, ring_panel, ind_bot);
        std::array<Order, 2> orders;
        orders[seat] = own;
        orders[foe] = opp;

        std::array<bool, 48> pre_enemy_bar{};
        for (const auto& s : g.sites)
            if (s.side == foe && s.kind == 2 && s.id >= 0 && s.id < 48)
                pre_enemy_bar[std::size_t(s.id)] = true;
        g.step(orders);
        for (std::size_t i = 0; i < g.sites.size(); ++i) {
            const auto& s = g.sites[i];
            if (i < pre_enemy_bar.size() && pre_enemy_bar[i] &&
                (s.side != foe || s.kind != 2))
                ++r.enemy_barracks_demolished;
        }
        const auto& own_e = g.events[seat];
        const auto& foe_e = g.events[foe];
        r.enemy_mines_demolished += foe_e.demolished;
        r.denied_gold += own_e.denied;
        r.enemy_income += foe_e.paid;
        r.enemy_knight_orders += foe_e.purchases[0];
        r.enemy_orders += foe_e.bought;
        r.enemy_giant_purchases += foe_e.purchases[2];
        if (own_e.build == 3) ++r.archer_barracks_builds;
        if (own_e.build == 4) ++r.giant_barracks_builds;
        if (own_e.repair) ++r.own_repairs;
        if (own_e.build == 1 && !own_e.repair) ++r.own_tower_builds;
        r.archer_purchases += own_e.purchases[1];
        r.giant_purchases += own_e.purchases[2];
        r.cand_warnings += double(own_e.warnings.size());
        r.opp_warnings += double(foe_e.warnings.size());
        if (g.fault[seat]) r.cand_faults = 1;
        if (g.fault[foe]) r.opp_faults = 1;
    }
    r.games = 1;
    r.own_hp = g.score(seat);
    r.enemy_hp = g.score(1 - seat);
    r.score = r.own_hp == r.enemy_hp ? 0.5 : (r.own_hp > r.enemy_hp ? 1.0 : 0.0);
    r.early_deaths = (r.own_hp == 0 && g.turn <= 100) ? 1.0 : 0.0;
    r.late_deaths = (r.own_hp == 0 && g.turn > 100) ? 1.0 : 0.0;
    r.excursions = cand.telExcursions;
    r.excursion_turns = cand.telExcursionTurns;
    r.queen_mine_dem = cand.telMineDemolitions;
    r.queen_bar_dem = cand.telBarDemolitions;
    r.hp_damage_excursions = cand.telExcursionHpLost;
    r.aborts = cand.telAborts;
    r.archer_ready_turns = cand.telArcherReadyTurns;
    r.archer_cash100 = cand.telArcherCash100;
    r.archer_cash180 = cand.telArcherCash180;
    return r;
}

Summary run_control(long long seed, int seat, const std::string& opponent,
                    const std::string& profile) {
    Game g(seed, select_profile(profile));
    ref009_tel::Player ref;
    panel::Opponent old_panel;
    ring::Opponent ring_panel;
    cr010_v3::EmpressV3 ind_bot;
    Summary r;
    while (!g.done()) {
        std::vector<ref009_tel::Site> sites;
        std::vector<ref009_tel::Unit> units;
        g.observe(
            seat,
            [&](const royale::Site& s) {
                sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap,
                                 s.kind, s.side, s.a, s.b});
            },
            [&](const royale::Unit& u) {
                units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
            });
        auto [ra, rt] = ref.play(sites, units, g.gold[seat], g.touched(seat));
        Order own{ra, rt};
        const int foe = 1 - seat;
        Order opp = opponent_order(g, foe, opponent, old_panel, ring_panel, ind_bot);
        std::array<Order, 2> orders;
        orders[seat] = own;
        orders[foe] = opp;
        g.step(orders);
        const auto& foe_e = g.events[foe];
        r.enemy_income += foe_e.paid;
        r.enemy_knight_orders += foe_e.purchases[0];
        r.enemy_orders += foe_e.bought;
        r.opp_warnings += double(foe_e.warnings.size());
        if (g.fault[foe]) r.opp_faults = 1;
    }
    r.games = 1;
    r.own_hp = g.score(seat);
    r.enemy_hp = g.score(1 - seat);
    r.score = r.own_hp == r.enemy_hp ? 0.5 : (r.own_hp > r.enemy_hp ? 1.0 : 0.0);
    return r;
}

void print_num(std::ostream& out, const char* key, double v, bool comma = true) {
    out << '"' << key << "\": " << std::fixed << std::setprecision(4) << v;
    if (comma) out << ',';
}

void print_summary(std::ostream& out, const Summary& s) {
    double n = s.games > 0 ? s.games : 1.0;
    double turns = s.turns_total > 0 ? s.turns_total : 1.0;
    out << '{';
    print_num(out, "games", s.games);
    print_num(out, "own_hp_mean", s.own_hp / n);
    print_num(out, "enemy_hp_mean", s.enemy_hp / n);
    print_num(out, "score_mean", s.score / n);
    print_num(out, "early_deaths", s.early_deaths);
    print_num(out, "late_deaths", s.late_deaths);
    print_num(out, "denial_excursions_started", s.excursions);
    print_num(out, "denial_excursion_turns", s.excursion_turns);
    print_num(out, "accepted_mine_demolitions", s.enemy_mines_demolished);
    print_num(out, "accepted_barracks_demolitions", s.enemy_barracks_demolished);
    print_num(out, "queen_mine_demolitions_during_excursion", s.queen_mine_dem);
    print_num(out, "queen_barracks_demolitions_during_excursion", s.queen_bar_dem);
    print_num(out, "denied_gold", s.denied_gold);
    print_num(out, "hp_damage_during_excursions", s.hp_damage_excursions);
    print_num(out, "denial_aborts", s.aborts);
    print_num(out, "enemy_income_candidate_total", s.enemy_income);
    print_num(out, "enemy_income_control_total", s.ctrl_income);
    print_num(out, "enemy_income_delta_total", s.enemy_income - s.ctrl_income);
    print_num(out, "enemy_income_mean_delta", (s.enemy_income - s.ctrl_income) / n);
    print_num(out, "enemy_knight_orders_candidate_total", s.enemy_knight_orders);
    print_num(out, "enemy_knight_orders_control_total", s.ctrl_knight_orders);
    print_num(out, "enemy_knight_orders_delta_total",
              s.enemy_knight_orders - s.ctrl_knight_orders);
    print_num(out, "enemy_knight_orders_mean_delta",
              (s.enemy_knight_orders - s.ctrl_knight_orders) / n);
    print_num(out, "enemy_orders_candidate_total", s.enemy_orders);
    print_num(out, "enemy_orders_control_total", s.ctrl_orders);
    print_num(out, "enemy_orders_delta_total", s.enemy_orders - s.ctrl_orders);
    print_num(out, "archer_barracks_builds", s.archer_barracks_builds);
    print_num(out, "archer_purchases", s.archer_purchases);
    print_num(out, "archer_ready_turns", s.archer_ready_turns);
    print_num(out, "archer_cash100_turns", s.archer_cash100);
    print_num(out, "archer_cash180_turns", s.archer_cash180);
    print_num(out, "giant_barracks_builds", s.giant_barracks_builds);
    print_num(out, "giant_purchases", s.giant_purchases);
    print_num(out, "enemy_giant_purchases", s.enemy_giant_purchases);
    print_num(out, "own_repairs", s.own_repairs);
    print_num(out, "own_tower_builds", s.own_tower_builds);
    print_num(out, "mirror_turns", s.turns_total);
    print_num(out, "actions_changed_vs_cr009", s.action_changed);
    print_num(out, "actions_changed_per_game", s.action_changed / n);
    print_num(out, "actions_changed_pct_of_turns", 100.0 * s.action_changed / turns);
    print_num(out, "trains_changed_vs_cr009", s.train_changed);
    print_num(out, "trains_changed_pct_of_turns", 100.0 * s.train_changed / turns);
    print_num(out, "cand_warnings", s.cand_warnings);
    print_num(out, "cand_faults", s.cand_faults);
    print_num(out, "opp_warnings", s.opp_warnings);
    print_num(out, "opp_faults", s.opp_faults, false);
    out << '}';
}

}  // namespace

int main(int argc, char** argv) {
    std::string seeds_path =
        argc > 1 ? argv[1] : "products/code_royale/experiments/cr009/dev.seeds";
    std::string profile_arg = argc > 2 ? argv[2] : "both";
    std::vector<std::string> profiles;
    if (profile_arg == "both") profiles = {"gold", "converged"};
    else profiles = {profile_arg};
    std::vector<long long> seeds;
    {
        std::ifstream in(seeds_path);
        if (!in) {
            std::cerr << "telemetry: cannot open seeds file: " << seeds_path << '\n';
            return 2;
        }
        long long s;
        while (in >> s) seeds.push_back(s);
    }
    const std::vector<std::string> opponents = {
        "empress", "rampart", "grow", "wall", "blitz", "empress_v3"};
    std::map<std::string, Summary> by_profile;
    std::map<std::string, Summary> overall;
    std::map<std::string, std::map<std::string, Summary>> by_opp;
    Summary total;
    for (const auto& profile : profiles) {
        for (const auto& opp : opponents) {
            Summary opp_sum;
            for (long long seed : seeds) {
                for (int seat = 0; seat < 2; ++seat) {
                    Summary cand = run_candidate(seed, seat, opp, profile);
                    Summary ctrl = run_control(seed, seat, opp, profile);
                    cand.ctrl_income = ctrl.enemy_income;
                    cand.ctrl_knight_orders = ctrl.enemy_knight_orders;
                    cand.ctrl_orders = ctrl.enemy_orders;
                    by_profile[profile].add(cand);
                    by_opp[opp][profile].add(cand);
                    opp_sum.add(cand);
                    total.add(cand);
                }
            }
            overall[opp].add(opp_sum);
        }
    }
    std::cout << "{\n";
    std::cout << "  \"config\": {\"deny\": " << CR010_T4_DENY
              << ", \"resilience\": " << CR010_T4_RESILIENCE
              << ", \"archer\": " << CR010_T4_ARCHER << "},\n";
    std::cout << "  \"seeds\": " << seeds.size() << ",\n";
    std::cout << "  \"profiles\": [";
    for (std::size_t i = 0; i < profiles.size(); ++i) {
        if (i) std::cout << ", ";
        std::cout << '"' << profiles[i] << '"';
    }
    std::cout << "],\n";
    std::cout << "  \"overall\": ";
    print_summary(std::cout, total);
    std::cout << ",\n  \"by_profile\": {\n";
    for (std::size_t pi = 0; pi < profiles.size(); ++pi) {
        std::cout << "    \"" << profiles[pi] << "\": ";
        print_summary(std::cout, by_profile[profiles[pi]]);
        std::cout << (pi + 1 < profiles.size() ? ",\n" : "\n");
    }
    std::cout << "  },\n  \"by_opponent\": {\n";
    for (std::size_t oi = 0; oi < opponents.size(); ++oi) {
        const auto& opp = opponents[oi];
        std::cout << "    \"" << opp << "\": {";
        for (std::size_t pi = 0; pi < profiles.size(); ++pi) {
            if (pi) std::cout << ", ";
            std::cout << '"' << profiles[pi] << "\": ";
            print_summary(std::cout, by_opp[opp][profiles[pi]]);
        }
        std::cout << "}" << (oi + 1 < opponents.size() ? ",\n" : "\n");
    }
    std::cout << "  }\n}\n";
    return 0;
}
