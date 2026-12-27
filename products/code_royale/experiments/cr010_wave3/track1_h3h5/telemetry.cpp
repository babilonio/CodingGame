// CR-010 Wave 3 Track 1 telemetry probe.
//
// Reads jobs "<config> <seed> <seat> <opponent> <profile>" on stdin and emits
// one CSV row per game. For every turn of a non-control configuration it also
// evaluates a copy of the bot reset to CR-009 configuration on the exact same
// pre-turn state to count decisions whose action or TRAIN line differs.
// Accepted builds, travel steps, tower losses and recovery time come from
// observable Game events/sites. Offline dev panel only; no network access.
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "../../cr008/sim.hpp"
#include "../empress_v3/empress_v3.hpp"

#define LOCAL_ARENA 1
#define TRACK1_TELEMETRY 1
#include "variants.hpp"
#include "../../cr009/panel.hpp"

namespace {

using royale::Game;
using royale::Order;
using royale::Profile;

Order drive_candidate(const Game& g, int seat, strategy::Player& bot) {
    std::vector<strategy::Site> sites;
    std::vector<strategy::Unit> units;
    g.observe(
        seat,
        [&](const auto& s) {
            sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap, s.kind,
                             s.side, s.a, s.b});
        },
        [&](const auto& u) {
            units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
        });
    auto [action, train] = bot.play(sites, units, g.gold[seat], g.touched(seat));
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
        throw std::invalid_argument("unsupported panel opponent: " + opponent);
    }
};

struct IndependentEmpressAdapter {
    cr010_v3::EmpressV3 bot;
    Order play(const Game& g, int seat) {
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
        cr010_v3::Decision dec = bot.play(v);
        return {dec.action, dec.train};
    }
};

bool is_panel_opponent(const std::string& opponent) {
    return opponent == "empress" || opponent == "rampart" ||
           opponent == "grow" || opponent == "wall" ||
           opponent == "blitz" || opponent == "empress_v3";
}

Profile select_profile(const std::string& profile) {
    if (profile == "gold") return royale::liveGold;
    if (profile == "converged") return Profile{250, 25, 999};
    throw std::invalid_argument("unknown profile: " + profile);
}

strategy::Config lookup_config(const std::string& name) {
    for (const auto& entry : strategy::factorial_configs()) {
        if (entry.first == name) return entry.second;
    }
    throw std::invalid_argument("unknown config: " + name);
}

struct Job {
    std::string config;
    long long seed = 0;
    int seat = 0;
    std::string opponent;
    std::string profile;
};

struct Row {
    std::string config;
    long long seed = 0;
    int seat = 0;
    std::string opponent;
    std::string profile;
    int turns = 0;
    int own_hp = 0;
    int enemy_hp = 0;
    double score = 0.0;
    int early = 0;
    int late = 0;
    long long builds_mine = 0;
    long long builds_tower = 0;
    long long builds_barracks = 0;
    long long builds_bar_k = 0;
    long long builds_bar_g = 0;
    long long repairs = 0;
    long long travels = 0;
    long long tower_losses = 0;
    int first_tower_loss_turn = 0;
    int tower_recovered = 0;
    int tower_recovery_turns = 0;
    int first_trailing_turn = 0;
    int recovered = 0;
    int recovery_turns = 0;
    long long trailing_turns = 0;
    long long action_diffs = 0;
    long long action_diffs_a = 0;
    long long action_diffs_b = 0;
    long long action_diffs_c = 0;
    long long h5_guard_turns = 0;
    long long h3_pressure_count1_turns = 0;
    long long h3_gate_window_turns = 0;
    long long h3_triggered_turns = 0;
    long long h5_standing_repair_candidates = 0;
    long long h5_standing_repair_blocked = 0;
    long long h5_remote_repair_candidates = 0;
    long long h5_remote_repair_blocked = 0;
    long long h5_fourth_tower_want_turns = 0;
    long long h5_fourth_tower_suppressed = 0;
    long long cand_warnings = 0;
    int cand_faults = 0;
    long long opp_warnings = 0;
    int opp_faults = 0;
};

Row run_job(const Job& job) {
    const strategy::Config cfg = lookup_config(job.config);
    const bool is_control =
        cfg.h3_second_gate == 5 && cfg.h5_repair_cap == 0 && cfg.h5_stop4 == 0;
    Game g(job.seed, select_profile(job.profile));
    strategy::Player bot(cfg);
    strategy::Telemetry tel;
    bot.telemetry = &tel;
    PanelAdapter panel_opponent;
    IndependentEmpressAdapter independent;
    Row r;
    r.config = job.config;
    r.seed = job.seed;
    r.seat = job.seat;
    r.opponent = job.opponent;
    r.profile = job.profile;

    int loss_turn = 0;
    int loss_prev_count = 0;
    bool loss_seen = false;

    while (!g.done()) {
        const int turn_now = g.turn + 1;
        if (turn_now >= 150 && g.q[job.seat].hp < g.q[1 - job.seat].hp) {
            ++r.trailing_turns;
            if (r.first_trailing_turn == 0) r.first_trailing_turn = turn_now;
        }
        if (r.first_trailing_turn > 0 && !r.recovered &&
            g.q[job.seat].hp >= g.q[1 - job.seat].hp) {
            r.recovered = 1;
            r.recovery_turns = turn_now - r.first_trailing_turn;
        }

        std::vector<unsigned char> pre_own_tower(g.sites.size(), 0);
        int pre_tower_count = 0;
        for (std::size_t i = 0; i < g.sites.size(); ++i) {
            if (g.sites[i].kind == 1 && g.sites[i].side == job.seat) {
                pre_own_tower[i] = 1;
                ++pre_tower_count;
            }
        }

        strategy::Player before = bot;
        before.telemetry = nullptr;
        const Order own_order = drive_candidate(g, job.seat, bot);
        const unsigned branch_mask = bot.last_branch_mask;
        if (!is_control) {
            strategy::Player ctrl = before;
            ctrl.telemetry = nullptr;
            ctrl.cfg.h3_second_gate = 5;
            ctrl.cfg.h5_repair_cap = 0;
            ctrl.cfg.h5_stop4 = 0;
            const Order ctrl_order = drive_candidate(g, job.seat, ctrl);
            if (own_order.action != ctrl_order.action ||
                own_order.train != ctrl_order.train) {
                ++r.action_diffs;
                if (branch_mask & 1u) ++r.action_diffs_a;
                if (branch_mask & 2u) ++r.action_diffs_b;
                if (branch_mask & 4u) ++r.action_diffs_c;
            }
        }

        std::array<Order, 2> orders;
        orders[job.seat] = own_order;
        const int foe = 1 - job.seat;
        if (job.opponent == "empress_v3")
            orders[foe] = independent.play(g, foe);
        else
            orders[foe] = panel_opponent.play(g, foe, job.opponent);
        g.step(orders);

        const auto& own = g.events[job.seat];
        const auto& opp = g.events[1 - job.seat];
        if (own.build == 0) ++r.builds_mine;
        if (own.build == 1 && !own.repair) ++r.builds_tower;
        if (own.build == 2 || own.build == 3 || own.build == 4) ++r.builds_barracks;
        if (own.build == 2) ++r.builds_bar_k;
        if (own.build == 4) ++r.builds_bar_g;
        if (own.repair) ++r.repairs;
        if (own.travel) ++r.travels;
        r.cand_warnings += static_cast<long long>(own.warnings.size());
        r.opp_warnings += static_cast<long long>(opp.warnings.size());
        if (g.fault[job.seat]) r.cand_faults = 1;
        if (g.fault[1 - job.seat]) r.opp_faults = 1;

        int lost_now = 0;
        int post_tower_count = 0;
        for (std::size_t i = 0; i < g.sites.size(); ++i) {
            const bool is_own_tower =
                g.sites[i].kind == 1 && g.sites[i].side == job.seat;
            if (is_own_tower) ++post_tower_count;
            if (i < pre_own_tower.size() && pre_own_tower[i] && !is_own_tower)
                ++lost_now;
        }
        if (lost_now > 0) r.tower_losses += lost_now;
        if (!loss_seen && lost_now > 0) {
            loss_seen = true;
            loss_turn = g.turn;
            loss_prev_count = pre_tower_count;
            r.first_tower_loss_turn = g.turn;
            if (post_tower_count >= loss_prev_count) {
                r.tower_recovered = 1;
                r.tower_recovery_turns = 0;
            }
        } else if (loss_seen && !r.tower_recovered &&
                   post_tower_count >= loss_prev_count) {
            r.tower_recovered = 1;
            r.tower_recovery_turns = g.turn - loss_turn;
        }
    }

    r.turns = g.turn;
    r.own_hp = g.score(job.seat);
    r.enemy_hp = g.score(1 - job.seat);
    r.score = r.own_hp == r.enemy_hp
        ? 0.5
        : (r.own_hp > r.enemy_hp ? 1.0 : 0.0);
    r.early = (r.own_hp == 0 && r.turns <= 100) ? 1 : 0;
    r.late = (r.own_hp == 0 && r.turns > 100) ? 1 : 0;
    if (r.first_trailing_turn > 0 && !r.recovered)
        r.recovery_turns = r.turns - r.first_trailing_turn;
    if (loss_seen && !r.tower_recovered)
        r.tower_recovery_turns = r.turns - loss_turn;

    r.h5_guard_turns = tel.h5_guard_turns;
    r.h3_pressure_count1_turns = tel.h3_pressure_count1_turns;
    r.h3_gate_window_turns = tel.h3_gate_window_turns;
    r.h3_triggered_turns = tel.h3_triggered_turns;
    r.h5_standing_repair_candidates = tel.h5_standing_repair_candidates;
    r.h5_standing_repair_blocked = tel.h5_standing_repair_blocked;
    r.h5_remote_repair_candidates = tel.h5_remote_repair_candidates;
    r.h5_remote_repair_blocked = tel.h5_remote_repair_blocked;
    r.h5_fourth_tower_want_turns = tel.h5_fourth_tower_want_turns;
    r.h5_fourth_tower_suppressed = tel.h5_fourth_tower_suppressed;
    return r;
}

void print_header() {
    std::cout
        << "config,seed,seat,opponent,profile,turns,own_hp,enemy_hp,score,"
           "early,late,builds_mine,builds_tower,builds_barracks,builds_bar_k,"
           "builds_bar_g,repairs,travels,tower_losses,first_tower_loss_turn,"
           "tower_recovered,tower_recovery_turns,first_trailing_turn,"
           "recovered,recovery_turns,trailing_turns,action_diffs,"
           "action_diffs_a,action_diffs_b,action_diffs_c,h5_guard_turns,"
           "h3_pressure_count1_turns,h3_gate_window_turns,h3_triggered_turns,"
           "h5_standing_repair_candidates,h5_standing_repair_blocked,"
           "h5_remote_repair_candidates,h5_remote_repair_blocked,"
           "h5_fourth_tower_want_turns,h5_fourth_tower_suppressed,"
           "cand_warnings,cand_faults,opp_warnings,opp_faults\n";
}

void print_row(const Row& r) {
    std::cout << r.config << ',' << r.seed << ',' << r.seat << ','
              << r.opponent << ',' << r.profile << ',' << r.turns << ','
              << r.own_hp << ',' << r.enemy_hp << ',' << r.score << ','
              << r.early << ',' << r.late << ',' << r.builds_mine << ','
              << r.builds_tower << ',' << r.builds_barracks << ','
              << r.builds_bar_k << ',' << r.builds_bar_g << ',' << r.repairs
              << ',' << r.travels << ',' << r.tower_losses << ','
              << r.first_tower_loss_turn << ',' << r.tower_recovered << ','
              << r.tower_recovery_turns << ',' << r.first_trailing_turn << ','
              << r.recovered << ',' << r.recovery_turns << ','
              << r.trailing_turns << ',' << r.action_diffs << ','
              << r.action_diffs_a << ',' << r.action_diffs_b << ','
              << r.action_diffs_c << ',' << r.h5_guard_turns << ','
              << r.h3_pressure_count1_turns << ','
              << r.h3_gate_window_turns << ',' << r.h3_triggered_turns << ','
              << r.h5_standing_repair_candidates << ','
              << r.h5_standing_repair_blocked << ','
              << r.h5_remote_repair_candidates << ','
              << r.h5_remote_repair_blocked << ','
              << r.h5_fourth_tower_want_turns << ','
              << r.h5_fourth_tower_suppressed << ',' << r.cand_warnings << ','
              << r.cand_faults << ',' << r.opp_warnings << ','
              << r.opp_faults << '\n';
}

}  // namespace

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    try {
        std::vector<Job> jobs;
        std::string line;
        while (std::getline(std::cin, line)) {
            if (line.find_first_not_of(" \t\r\n") == std::string::npos) continue;
            std::istringstream in(line);
            Job job;
            std::string extra;
            if (!(in >> job.config >> job.seed >> job.seat >> job.opponent >>
                  job.profile) ||
                (in >> extra)) {
                throw std::invalid_argument("malformed telemetry job: " + line);
            }
            if (job.seat != 0 && job.seat != 1)
                throw std::invalid_argument("unknown seat: " +
                                            std::to_string(job.seat));
            if (!is_panel_opponent(job.opponent))
                throw std::invalid_argument("unknown opponent: " + job.opponent);
            if (job.profile != "gold" && job.profile != "converged")
                throw std::invalid_argument("unknown profile: " + job.profile);
            lookup_config(job.config);
            jobs.push_back(job);
        }
        print_header();
        for (const Job& job : jobs) print_row(run_job(job));
    } catch (const std::exception& exc) {
        std::cerr << "track1_telemetry: " << exc.what() << '\n';
        return 2;
    }
    return 0;
}
