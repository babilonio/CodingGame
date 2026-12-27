// CR-010 Wave 3 W3-I3 compact telemetry, latency and early-death trace probe.
// Offline only; uses cr009/dev.seeds and the full Axis 1 matrix
// (6 opponents x 48 layouts x 2 seats x 2 physics profiles = 1152 games per
// config). Compiler:
//   g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror telemetry.cpp -o tel
// Usage: telemetry [seeds_file] [config_id]
//   config_id omitted => all 8 configs; otherwise only that config id.
// Emits one JSON object on stdout with per-config aggregates, latency
// percentiles, mechanism counters and early_death_trace entries (T <= 100).

#ifndef CR010_TG_TELEMETRY
#define CR010_TG_TELEMETRY
#endif
#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#include "variants.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#include "../../cr008/sim.hpp"
#include "../../cr009/panel.hpp"
#include "../empress_v3/empress_v3.hpp"

#define strategy ref009
#include "../../cr009/candidate.cpp"
#undef strategy

namespace {

using royale::Game;
using royale::Order;

struct TraceEntry {
    long long seed = 0;
    int seat = 0;
    std::string opponent;
    std::string profile;
    int start_hp = 0;
    int death_turn = 0;
    int towers_at_death = 0;
    long long tg_firings = 0;
};

struct Agg {
    long long games = 0;
    long long turns = 0;
    long long early_deaths = 0;
    long long late_deaths = 0;
    long long warnings = 0;
    long long faults = 0;
    long long opp_warnings = 0;
    long long opp_faults = 0;
    long long action_changed = 0;
    long long train_changed = 0;
    long long games_action_changed = 0;
    long long tg_firings = 0;
    long long tg_site_firings = 0;
    long long tg_cluster_firings = 0;
    long long tg_edge_firings = 0;
    long long h3_pressure_count1_turns = 0;
    long long h3_gate_window_turns = 0;
    long long h3_triggered_turns = 0;
    long long deny_excursions = 0;
    long long deny_excursion_turns = 0;
    long long deny_aborts = 0;
    long long deny_mine_demolitions = 0;
    long long deny_bar_demolitions = 0;
    long long deny_hp_lost = 0;
    std::vector<double> latency;
    std::vector<TraceEntry> early_death_trace;
};

void observe_candidate(const Game &g, int seat,
                       std::vector<strategy::Site> &sites,
                       std::vector<strategy::Unit> &units) {
    sites.clear();
    units.clear();
    g.observe(
        seat,
        [&](const royale::Site &s) {
            strategy::Site o;
            o.x = s.x;
            o.y = s.y;
            o.id = s.id;
            o.r = s.r;
            o.gold = s.gold;
            o.cap = s.cap;
            o.kind = s.kind;
            o.side = s.side;
            o.value = s.a;
            o.sub = s.b;
            sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            strategy::Unit o;
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            units.push_back(o);
        });
}

void observe_ref(const Game &g, int seat,
                 std::vector<ref009::Site> &sites,
                 std::vector<ref009::Unit> &units) {
    sites.clear();
    units.clear();
    g.observe(
        seat,
        [&](const royale::Site &s) {
            ref009::Site o;
            o.x = s.x;
            o.y = s.y;
            o.id = s.id;
            o.r = s.r;
            o.gold = s.gold;
            o.cap = s.cap;
            o.kind = s.kind;
            o.side = s.side;
            o.value = s.a;
            o.sub = s.b;
            sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            ref009::Unit o;
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            units.push_back(o);
        });
}

Order opponent_order(const Game &g, int seat, const std::string &opponent,
                     panel::Opponent &old_panel, ring::Opponent &ring_panel,
                     cr010_v3::EmpressV3 &ind_bot) {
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
            [&](const royale::Site &s) {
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
            [&](const royale::Unit &u) {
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

royale::Profile select_profile(const std::string &profile) {
    if (profile == "gold") return royale::liveGold;
    if (profile == "converged") return royale::Profile{250, 25, 999};
    throw std::invalid_argument("unknown profile: " + profile);
}

// Thread CPU time per play() call: deterministic compute latency, excluding
// host scheduler preemption noise on shared CI runners.
double cpu_ms_now() {
    timespec ts{};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts);
    return double(ts.tv_sec) * 1000.0 + double(ts.tv_nsec) / 1e6;
}

double percentile(const std::vector<double> &sorted, double q) {
    if (sorted.empty()) return 0.0;
    size_t idx = size_t(std::ceil(q * double(sorted.size()))) - 1;
    if (idx >= sorted.size()) idx = sorted.size() - 1;
    return sorted[idx];
}

std::string json_escape(const std::string &s) {
    std::string out;
    for (char c : s) {
        if (c == '\\' || c == '"') out.push_back('\\');
        out.push_back(c);
    }
    return out;
}

Agg run_config(int cfgid, const std::vector<int> &seeds,
               const std::string &seeds_path) {
    Agg agg;
    const auto cfg = strategy::tower_geom_guard_config_for(cfgid);
    static const std::array<const char*, 6> kPanel = {
        "empress", "rampart", "grow", "wall", "blitz", "empress_v3"};
    static const std::array<const char*, 2> kProfiles = {"gold", "converged"};
    for (const char *profile : kProfiles) {
        for (const char *opponent : kPanel) {
            for (int seed : seeds) {
                for (int seat = 0; seat < 2; ++seat) {
                    Game g(seed, select_profile(profile));
                    strategy::Player bot(cfg);
                    ref009::Player shadow;
                    panel::Opponent old_panel;
                    ring::Opponent ring_panel;
                    cr010_v3::EmpressV3 ind_bot;
                    bool changed_game = false;
                    while (!g.done()) {
                        std::vector<strategy::Site> sites;
                        std::vector<strategy::Unit> units;
                        observe_candidate(g, seat, sites, units);
                        std::vector<ref009::Site> rsites;
                        std::vector<ref009::Unit> runits;
                        if (cfgid != 0) observe_ref(g, seat, rsites, runits);
                        const int gold = g.gold[seat];
                        const int touched = g.touched(seat);
                        const double t0 = cpu_ms_now();
                        auto orders = bot.play(sites, units, gold, touched);
                        const double t1 = cpu_ms_now();
                        agg.latency.push_back(t1 - t0);
                        if (cfgid != 0) {
                            auto ref_orders = shadow.play(rsites, runits, gold, touched);
                            if (ref_orders.first != orders.first) {
                                ++agg.action_changed;
                                changed_game = true;
                            }
                            if (ref_orders.second != orders.second)
                                ++agg.train_changed;
                        }
                        Order opp = opponent_order(g, 1 - seat, opponent,
                                                   old_panel, ring_panel, ind_bot);
                        std::array<Order, 2> step_orders;
                        step_orders[seat] = {orders.first, orders.second};
                        step_orders[1 - seat] = opp;
                        g.step(step_orders);
                        agg.warnings += int(g.events[seat].warnings.size());
                        agg.opp_warnings += int(g.events[1 - seat].warnings.size());
                        if (g.fault[seat]) agg.faults = 1;
                        if (g.fault[1 - seat]) agg.opp_faults = 1;
                        ++agg.turns;
                    }
                    ++agg.games;
                    if (changed_game) ++agg.games_action_changed;
                    const int own_hp = g.score(seat);
                    if (own_hp == 0) {
                        if (g.turn <= 100) {
                            ++agg.early_deaths;
                            int towers = 0;
                            for (const auto &s : g.sites)
                                if (s.side == seat && s.kind == 1) ++towers;
                            TraceEntry e;
                            e.seed = seed;
                            e.seat = seat;
                            e.opponent = opponent;
                            e.profile = profile;
                            e.start_hp = bot.startHp;
                            e.death_turn = g.turn;
                            e.towers_at_death = towers;
                            e.tg_firings = bot.telemetry.tower_geom_firings;
                            agg.early_death_trace.push_back(e);
                        } else {
                            ++agg.late_deaths;
                        }
                    }
                    agg.tg_firings += bot.telemetry.tower_geom_firings;
                    agg.tg_site_firings += bot.telemetry.tower_geom_site_firings;
                    agg.tg_cluster_firings += bot.telemetry.tower_geom_cluster_firings;
                    agg.tg_edge_firings += bot.telemetry.tower_geom_edge_firings;
                    agg.h3_pressure_count1_turns +=
                        bot.telemetry.h3_pressure_count1_turns;
                    agg.h3_gate_window_turns += bot.telemetry.h3_gate_window_turns;
                    agg.h3_triggered_turns += bot.telemetry.h3_triggered_turns;
                    agg.deny_excursions += bot.telemetry.deny_excursions;
                    agg.deny_excursion_turns += bot.telemetry.deny_excursion_turns;
                    agg.deny_aborts += bot.telemetry.deny_aborts;
                    agg.deny_mine_demolitions += bot.telemetry.deny_mine_demolitions;
                    agg.deny_bar_demolitions += bot.telemetry.deny_bar_demolitions;
                    agg.deny_hp_lost += bot.telemetry.deny_hp_lost;
                }
            }
        }
    }
    std::sort(agg.early_death_trace.begin(), agg.early_death_trace.end(),
              [](const TraceEntry &a, const TraceEntry &b) {
                  if (a.profile != b.profile) return a.profile < b.profile;
                  if (a.seed != b.seed) return a.seed < b.seed;
                  if (a.seat != b.seat) return a.seat < b.seat;
                  return a.opponent < b.opponent;
              });
    (void)seeds_path;
    return agg;
}

void print_config_json(int cfgid, const Agg &agg, const std::string &seeds_path,
                       int seeds_count, bool last) {
    std::vector<double> lat = agg.latency;
    std::sort(lat.begin(), lat.end());
    double sum = 0.0;
    for (double v : lat) sum += v;
    const double mean = lat.empty() ? 0.0 : sum / double(lat.size());
    const double rate = agg.turns > 0
        ? double(agg.action_changed) / double(agg.turns) : 0.0;
    std::cout << std::fixed << std::setprecision(6);
    std::cout << "    {\n";
    std::cout << "      \"id\": " << cfgid << ",\n";
    std::cout << "      \"name\": \"" << strategy::tower_geom_guard_config_name(cfgid)
              << "\",\n";
    std::cout << "      \"seeds_file\": \"" << json_escape(seeds_path) << "\",\n";
    std::cout << "      \"seeds_count\": " << seeds_count << ",\n";
    std::cout << "      \"games\": " << agg.games << ",\n";
    std::cout << "      \"turns\": " << agg.turns << ",\n";
    std::cout << "      \"early_deaths\": " << agg.early_deaths << ",\n";
    std::cout << "      \"late_deaths\": " << agg.late_deaths << ",\n";
    std::cout << "      \"tower_geom_firings\": " << agg.tg_firings << ",\n";
    std::cout << "      \"tower_geom_site_firings\": " << agg.tg_site_firings << ",\n";
    std::cout << "      \"tower_geom_cluster_firings\": " << agg.tg_cluster_firings << ",\n";
    std::cout << "      \"tower_geom_edge_firings\": " << agg.tg_edge_firings << ",\n";
    std::cout << "      \"h3_pressure_count1_turns\": " << agg.h3_pressure_count1_turns << ",\n";
    std::cout << "      \"h3_gate_window_turns\": " << agg.h3_gate_window_turns << ",\n";
    std::cout << "      \"h3_triggered_turns\": " << agg.h3_triggered_turns << ",\n";
    std::cout << "      \"deny_excursions\": " << agg.deny_excursions << ",\n";
    std::cout << "      \"deny_excursion_turns\": " << agg.deny_excursion_turns << ",\n";
    std::cout << "      \"deny_aborts\": " << agg.deny_aborts << ",\n";
    std::cout << "      \"deny_mine_demolitions\": " << agg.deny_mine_demolitions << ",\n";
    std::cout << "      \"deny_bar_demolitions\": " << agg.deny_bar_demolitions << ",\n";
    std::cout << "      \"deny_hp_lost\": " << agg.deny_hp_lost << ",\n";
    std::cout << "      \"action_changed_turns\": " << agg.action_changed << ",\n";
    std::cout << "      \"action_changed_rate\": " << rate << ",\n";
    std::cout << "      \"train_changed_turns\": " << agg.train_changed << ",\n";
    std::cout << "      \"games_with_action_change\": " << agg.games_action_changed << ",\n";
    std::cout << "      \"latency_ms_p50\": " << percentile(lat, 0.50) << ",\n";
    std::cout << "      \"latency_ms_p95\": " << percentile(lat, 0.95) << ",\n";
    std::cout << "      \"latency_ms_p99\": " << percentile(lat, 0.99) << ",\n";
    std::cout << "      \"latency_ms_max\": " << percentile(lat, 1.0) << ",\n";
    std::cout << "      \"latency_ms_mean\": " << mean << ",\n";
    std::cout << "      \"warnings\": " << agg.warnings << ",\n";
    std::cout << "      \"faults\": " << agg.faults << ",\n";
    std::cout << "      \"opp_warnings\": " << agg.opp_warnings << ",\n";
    std::cout << "      \"opp_faults\": " << agg.opp_faults << ",\n";
    std::cout << "      \"early_death_trace\": [";
    if (!agg.early_death_trace.empty()) std::cout << "\n";
    for (size_t i = 0; i < agg.early_death_trace.size(); ++i) {
        const auto &e = agg.early_death_trace[i];
        std::cout << "        {\"seed\": " << e.seed
                  << ", \"seat\": " << e.seat
                  << ", \"opponent\": \"" << e.opponent << "\""
                  << ", \"profile\": \"" << e.profile << "\""
                  << ", \"start_hp\": " << e.start_hp
                  << ", \"death_turn\": " << e.death_turn
                  << ", \"towers_at_death\": " << e.towers_at_death
                  << ", \"tg_firings\": " << e.tg_firings << "}"
                  << (i + 1 == agg.early_death_trace.size() ? "\n" : ",\n");
    }
    std::cout << (agg.early_death_trace.empty() ? "]\n" : "      ]\n");
    std::cout << "    }" << (last ? "\n" : ",\n");
}

}  // namespace

int main(int argc, char **argv) {
    const std::string seeds_path =
        argc > 1 ? argv[1] : "products/code_royale/experiments/cr009/dev.seeds";
    int only_config = -1;
    if (argc > 2) {
        try {
            only_config = std::stoi(argv[2]);
        } catch (const std::exception &) {
            std::cerr << "telemetry: invalid config id: " << argv[2] << '\n';
            return 2;
        }
        if (only_config < 0 || only_config > 7) {
            std::cerr << "telemetry: config id out of range: " << only_config << '\n';
            return 2;
        }
    }
    std::ifstream fin(seeds_path);
    if (!fin) {
        std::cerr << "telemetry: cannot open seeds file: " << seeds_path << '\n';
        return 2;
    }
    std::vector<int> seeds;
    int seed = 0;
    while (fin >> seed) seeds.push_back(seed);
    if (seeds.empty()) {
        std::cerr << "telemetry: empty seeds file\n";
        return 2;
    }
    std::vector<int> configs;
    if (only_config >= 0) configs.push_back(only_config);
    else for (int i = 0; i < 8; ++i) configs.push_back(i);

    std::cout << "{\n";
    std::cout << "  \"schema\": \"cr010-wave3-tower-geom-guards-telemetry-v1\",\n";
    std::cout << "  \"profile_set\": [\"gold\", \"converged\"],\n";
    std::cout << "  \"opponents\": [\"empress\", \"rampart\", \"grow\", \"wall\", "
                 "\"blitz\", \"empress_v3\"],\n";
    std::cout << "  \"seeds_file\": \"" << json_escape(seeds_path) << "\",\n";
    std::cout << "  \"seeds_count\": " << seeds.size() << ",\n";
    std::cout << "  \"games_per_config\": " << (seeds.size() * 2 * 6 * 2) << ",\n";
    std::cout << "  \"configs\": [\n";
    for (size_t i = 0; i < configs.size(); ++i) {
        const int cfgid = configs[i];
        Agg agg = run_config(cfgid, seeds, seeds_path);
        print_config_json(cfgid, agg, seeds_path, int(seeds.size()),
                          i + 1 == configs.size());
    }
    std::cout << "  ]\n";
    std::cout << "}\n";
    return 0;
}
