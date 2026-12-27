// CR-010 Wave 3 Track 3 compact mechanism telemetry and latency probe.
// Offline only; uses cr009/dev.seeds, gold profile, 48 layouts x 2 seats
// against empress_v3 and the frozen cr009 reference (192 games per config).
#ifndef CR010_T3_TELEMETRY
#define CR010_T3_TELEMETRY
#endif
#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#include "variants.hpp"

#include <array>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

#include "../../cr008/sim.hpp"
#include "../empress_v3/empress_v3.hpp"

#define strategy ref009
#include "../../cr009/candidate.cpp"
#undef strategy

namespace {

using strategy::Site;
using strategy::Unit;
using strategy::Player;

void observe_candidate(const royale::Game &g, int seat,
                       std::vector<Site> &sites, std::vector<Unit> &units) {
    sites.clear();
    units.clear();
    g.observe(
        seat,
        [&](const royale::Site &s) {
            Site o;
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
            Unit o;
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            units.push_back(o);
        });
}

void observe_ref(const royale::Game &g, int seat,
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

royale::Order empress_play(cr010_v3::EmpressV3 &bot, const royale::Game &g,
                           int seat) {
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
    cr010_v3::Decision dec = bot.play(v);
    return {dec.action, dec.train};
}

royale::Order ref_play(ref009::Player &bot, const royale::Game &g, int seat) {
    std::vector<ref009::Site> sites;
    std::vector<ref009::Unit> units;
    observe_ref(g, seat, sites, units);
    auto orders = bot.play(sites, units, g.gold[seat], g.touched(seat));
    return {orders.first, orders.second};
}

struct Agg {
    long long turns = 0;
    long long evade_calls = 0;
    long long productive_added = 0;
    long long productive_selections = 0;
    long long stationary_repairs = 0;
    long long safe_repairs = 0;
    long long corner_entries = 0;
    double tower_cover_sum = 0.0;
    long long tower_cover_samples = 0;
    long long cover_zero = 0;
    long long cover_overlap = 0;
    int early_deaths = 0;
    int late_deaths = 0;
    int warnings = 0;
    int faults = 0;
    int opp_warnings = 0;
    int opp_faults = 0;
    long long action_changed = 0;
    long long train_changed = 0;
    long long games_action_changed = 0;
    std::vector<double> latency;
};

double percentile(const std::vector<double> &sorted, double q) {
    if (sorted.empty()) return 0.0;
    size_t idx = size_t(std::ceil(q * double(sorted.size()))) - 1;
    if (idx >= sorted.size()) idx = sorted.size() - 1;
    return sorted[idx];
}

}  // namespace

int main(int argc, char **argv) {
    const std::string seeds_path =
        argc > 1 ? argv[1] : "products/code_royale/experiments/cr009/dev.seeds";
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

    std::cout << std::fixed << std::setprecision(6);
    std::cout << "{\n";
    std::cout << "  \"schema\": \"cr010-wave3-track3-telemetry-v1\",\n";
    std::cout << "  \"profile\": \"gold\",\n";
    std::cout << "  \"seeds_file\": \"" << seeds_path << "\",\n";
    std::cout << "  \"seeds_count\": " << seeds.size() << ",\n";
    std::cout << "  \"seats\": [0, 1],\n";
    std::cout << "  \"opponents\": [\"empress_v3\", \"cr009\"],\n";
    std::cout << "  \"n_games_per_config\": " << (seeds.size() * 4) << ",\n";
    std::cout << "  \"configs\": [\n";

    for (int cfgid = 0; cfgid <= 7; ++cfgid) {
        Agg agg;
        const auto cfg = strategy::track3_config_for(cfgid);
        for (int seat = 0; seat < 2; ++seat) {
            for (int sd : seeds) {
                for (int oi = 0; oi < 2; ++oi) {
                    royale::Game g(sd, royale::liveGold);
                    Player bot(cfg);
                    Player shadow(strategy::track3_config_for(0));
                    cr010_v3::EmpressV3 emp;
                    ref009::Player ref;
                    bool changed_game = false;
                    while (!g.done()) {
                        std::vector<Site> sites;
                        std::vector<Unit> units;
                        observe_candidate(g, seat, sites, units);
                        const auto t0 = std::chrono::steady_clock::now();
                        auto orders = bot.play(sites, units, g.gold[seat],
                                               g.touched(seat));
                        const auto t1 = std::chrono::steady_clock::now();
                        agg.latency.push_back(
                            std::chrono::duration<double, std::milli>(t1 - t0).count());
                        if (cfgid != 0) {
                            auto shadow_orders = shadow.play(
                                sites, units, g.gold[seat], g.touched(seat));
                            if (shadow_orders.first != orders.first) {
                                ++agg.action_changed;
                                changed_game = true;
                            }
                            if (shadow_orders.second != orders.second)
                                ++agg.train_changed;
                        }
                        royale::Order opp =
                            oi == 0 ? empress_play(emp, g, 1 - seat)
                                    : ref_play(ref, g, 1 - seat);
                        std::array<royale::Order, 2> step_orders;
                        step_orders[seat] = {orders.first, orders.second};
                        step_orders[1 - seat] = opp;
                        g.step(step_orders);
                        agg.warnings += int(g.events[seat].warnings.size());
                        agg.opp_warnings += int(g.events[1 - seat].warnings.size());
                        if (g.fault[seat]) agg.faults = 1;
                        if (g.fault[1 - seat]) agg.opp_faults = 1;
                        ++agg.turns;
                    }
                    if (g.score(seat) <= 0) {
                        if (g.turn <= 100) ++agg.early_deaths;
                        else ++agg.late_deaths;
                    }
                    if (changed_game) ++agg.games_action_changed;
                    agg.evade_calls += bot.telemetry.evade_calls;
                    agg.productive_added += bot.telemetry.productive_headings_added;
                    agg.productive_selections +=
                        bot.telemetry.productive_heading_selections;
                    agg.stationary_repairs += bot.telemetry.stationary_repairs;
                    agg.safe_repairs += bot.telemetry.safe_repairs;
                    agg.corner_entries += bot.telemetry.corner_entries;
                    agg.tower_cover_sum += bot.telemetry.tower_cover_sum;
                    agg.tower_cover_samples += bot.telemetry.tower_cover_samples;
                    agg.cover_zero += bot.telemetry.cover_zero_positions;
                    agg.cover_overlap += bot.telemetry.cover_overlap_positions;
                }
            }
        }
        std::sort(agg.latency.begin(), agg.latency.end());
        double lat_sum = 0.0;
        for (double v : agg.latency) lat_sum += v;
        const double lat_mean =
            agg.latency.empty() ? 0.0 : lat_sum / double(agg.latency.size());
        const double avg_cover =
            agg.tower_cover_samples > 0
                ? agg.tower_cover_sum / double(agg.tower_cover_samples)
                : 0.0;
        const double zero_cover_rate =
            agg.tower_cover_samples > 0
                ? double(agg.cover_zero) / double(agg.tower_cover_samples)
                : 0.0;
        const double overlap_cover_rate =
            agg.tower_cover_samples > 0
                ? double(agg.cover_overlap) / double(agg.tower_cover_samples)
                : 0.0;
        const double action_change_rate =
            agg.turns > 0 ? double(agg.action_changed) / double(agg.turns) : 0.0;

        std::cout << "    {\n";
        std::cout << "      \"id\": " << cfgid << ",\n";
        std::cout << "      \"name\": \"" << strategy::track3_config_name(cfgid)
                  << "\",\n";
        std::cout << "      \"turns\": " << agg.turns << ",\n";
        std::cout << "      \"evade_calls\": " << agg.evade_calls << ",\n";
        std::cout << "      \"productive_headings_added\": " << agg.productive_added
                  << ",\n";
        std::cout << "      \"productive_heading_selections\": "
                  << agg.productive_selections << ",\n";
        std::cout << "      \"stationary_repairs_taken\": "
                  << agg.stationary_repairs << ",\n";
        std::cout << "      \"safe_stationary_repairs_taken\": "
                  << agg.safe_repairs << ",\n";
        std::cout << "      \"avg_tower_cover\": " << avg_cover << ",\n";
        std::cout << "      \"cover_zero_position_rate\": " << zero_cover_rate
                  << ",\n";
        std::cout << "      \"cover_overlap_position_rate\": "
                  << overlap_cover_rate << ",\n";
        std::cout << "      \"corner_entries\": " << agg.corner_entries << ",\n";
        std::cout << "      \"early_deaths\": " << agg.early_deaths << ",\n";
        std::cout << "      \"late_deaths\": " << agg.late_deaths << ",\n";
        std::cout << "      \"action_changed_turns\": " << agg.action_changed
                  << ",\n";
        std::cout << "      \"action_changed_rate\": " << action_change_rate
                  << ",\n";
        std::cout << "      \"train_changed_turns\": " << agg.train_changed
                  << ",\n";
        std::cout << "      \"games_with_action_change\": "
                  << agg.games_action_changed << ",\n";
        std::cout << "      \"latency_ms_p50\": "
                  << percentile(agg.latency, 0.50) << ",\n";
        std::cout << "      \"latency_ms_p95\": "
                  << percentile(agg.latency, 0.95) << ",\n";
        std::cout << "      \"latency_ms_p99\": "
                  << percentile(agg.latency, 0.99) << ",\n";
        std::cout << "      \"latency_ms_max\": "
                  << percentile(agg.latency, 1.0) << ",\n";
        std::cout << "      \"latency_ms_mean\": " << lat_mean << ",\n";
        std::cout << "      \"warnings\": " << agg.warnings << ",\n";
        std::cout << "      \"faults\": " << agg.faults << ",\n";
        std::cout << "      \"opp_warnings\": " << agg.opp_warnings << ",\n";
        std::cout << "      \"opp_faults\": " << agg.opp_faults << "\n";
        std::cout << "    }" << (cfgid == 7 ? "\n" : ",\n");
    }
    std::cout << "  ]\n";
    std::cout << "}\n";
    return 0;
}
