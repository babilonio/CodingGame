// CR-010 Wave 3 Track I4 mechanism telemetry probe.
// Offline only, dev seeds only. Emits one JSON object on stdout.
// Usage: telemetry [seeds_file] [config_id|all]
#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#ifndef CR010_MN_TELEMETRY
#define CR010_MN_TELEMETRY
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
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

using royale::Game;
using royale::Order;
using royale::Unit;
using royale::Site;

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

struct PreStep {
    int gold[2]{};
    std::vector<int> kind;
    std::vector<int> side;
    std::vector<int> a;
};

PreStep snapshot_pre(const Game& g) {
    PreStep pre;
    pre.gold[0] = g.gold[0];
    pre.gold[1] = g.gold[1];
    const std::size_t n = g.sites.size();
    pre.kind.reserve(n);
    pre.side.reserve(n);
    pre.a.reserve(n);
    for (const auto& s : g.sites) {
        pre.kind.push_back(s.kind);
        pre.side.push_back(s.side);
        pre.a.push_back(s.a);
    }
    return pre;
}

// Same observable Giant-tower-strike count as the canonical arena.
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
    for (int i = 0; i < n; ++i) {
        if (!attack_tower[i] || !surviving_enemy_tower[i]) continue;
        const int before_decay = g.sites[i].a + 4;
        const int delta = attack_start[i] - before_decay;
        if (delta > 0 && delta % 80 == 0) total += delta / 80;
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

royale::Profile select_profile(const std::string& profile) {
    if (profile == "gold") return royale::liveGold;
    if (profile == "converged") return royale::Profile{250, 25, 999};
    throw std::invalid_argument("unknown profile: " + profile);
}

struct Summary {
    double games = 0;
    double turns_total = 0;
    double own_hp = 0, enemy_hp = 0, score = 0;
    double early_deaths = 0, late_deaths = 0;
    double mined_gold = 0, control_mined_gold = 0, mined_gold_delta = 0;
    double friendly_mine_revisits_completed = 0;
    double safe_transit_steers = 0, safe_transit_hostile = 0;
    double safe_transit_stall = 0, safe_transit_low_progress = 0;
    double mine_revisit_build_orders = 0;
    double giant_site_picks = 0, giant_site_tower_dist_sum = 0;
    double giant_barracks_builds = 0, giant_barracks_tower_samples = 0;
    double giant_barracks_tower_dist_sum = 0;
    double giant_tower_hits = 0;
    double knight_hits = 0, batches = 0, orders = 0, knights = 0, giants = 0;
    double action_changed = 0, train_changed = 0, games_action_changed = 0;
    double cand_warnings = 0, cand_faults = 0, opp_warnings = 0, opp_faults = 0;
    std::vector<double> latency;

    void add(const Summary& o) {
        games += o.games;
        turns_total += o.turns_total;
        own_hp += o.own_hp;
        enemy_hp += o.enemy_hp;
        score += o.score;
        early_deaths += o.early_deaths;
        late_deaths += o.late_deaths;
        mined_gold += o.mined_gold;
        control_mined_gold += o.control_mined_gold;
        mined_gold_delta += o.mined_gold_delta;
        friendly_mine_revisits_completed += o.friendly_mine_revisits_completed;
        safe_transit_steers += o.safe_transit_steers;
        safe_transit_hostile += o.safe_transit_hostile;
        safe_transit_stall += o.safe_transit_stall;
        safe_transit_low_progress += o.safe_transit_low_progress;
        mine_revisit_build_orders += o.mine_revisit_build_orders;
        giant_site_picks += o.giant_site_picks;
        giant_site_tower_dist_sum += o.giant_site_tower_dist_sum;
        giant_barracks_builds += o.giant_barracks_builds;
        giant_barracks_tower_samples += o.giant_barracks_tower_samples;
        giant_barracks_tower_dist_sum += o.giant_barracks_tower_dist_sum;
        giant_tower_hits += o.giant_tower_hits;
        knight_hits += o.knight_hits;
        batches += o.batches;
        orders += o.orders;
        knights += o.knights;
        giants += o.giants;
        action_changed += o.action_changed;
        train_changed += o.train_changed;
        games_action_changed += o.games_action_changed;
        cand_warnings += o.cand_warnings;
        cand_faults += o.cand_faults;
        opp_warnings += o.opp_warnings;
        opp_faults += o.opp_faults;
        latency.insert(latency.end(), o.latency.begin(), o.latency.end());
    }
};

double percentile(const std::vector<double>& values, double q) {
    if (values.empty()) return 0.0;
    std::size_t idx = std::size_t(std::ceil(q * double(values.size()))) - 1;
    if (idx >= values.size()) idx = values.size() - 1;
    return values[idx];
}

Summary run_candidate(long long seed, int seat, const std::string& opponent,
                      const std::string& profile, int cfgid) {
    Game g(seed, select_profile(profile));
    strategy::Player cand(strategy::macro_nav_config_for(cfgid));
    ref009_tel::Player mirror;
    panel::Opponent old_panel;
    ring::Opponent ring_panel;
    cr010_v3::EmpressV3 ind_bot;
    Summary r;
    bool changed_game = false;
    while (!g.done()) {
        std::vector<strategy::Site> csites;
        std::vector<strategy::Unit> cunits;
        std::vector<ref009_tel::Site> msites;
        std::vector<ref009_tel::Unit> munits;
        g.observe(
            seat,
            [&](const royale::Site& s) {
                strategy::Site cs;
                cs.x = s.x;
                cs.y = s.y;
                cs.id = s.id;
                cs.r = s.r;
                cs.gold = s.gold;
                cs.cap = s.cap;
                cs.kind = s.kind;
                cs.side = s.side;
                cs.value = s.a;
                cs.sub = s.b;
                csites.push_back(cs);
                ref009_tel::Site ms;
                ms.x = s.x;
                ms.y = s.y;
                ms.id = s.id;
                ms.r = s.r;
                ms.gold = s.gold;
                ms.cap = s.cap;
                ms.kind = s.kind;
                ms.side = s.side;
                ms.value = s.a;
                ms.sub = s.b;
                msites.push_back(ms);
            },
            [&](const royale::Unit& u) {
                strategy::Unit cu;
                cu.x = u.x;
                cu.y = u.y;
                cu.side = u.side;
                cu.type = u.type;
                cu.hp = u.hp;
                cunits.push_back(cu);
                ref009_tel::Unit mu;
                mu.x = u.x;
                mu.y = u.y;
                mu.side = u.side;
                mu.type = u.type;
                mu.hp = u.hp;
                munits.push_back(mu);
            });
        const int gold = g.gold[seat];
        const int touched = g.touched(seat);
        const auto t0 = std::chrono::steady_clock::now();
        auto [ca, ct] = cand.play(csites, cunits, gold, touched);
        const auto t1 = std::chrono::steady_clock::now();
        r.latency.push_back(
            std::chrono::duration<double, std::milli>(t1 - t0).count());
        auto [ma, mt] = mirror.play(msites, munits, gold, touched);
        ++r.turns_total;
        if (ca != ma) {
            ++r.action_changed;
            changed_game = true;
        }
        if (ct != mt) ++r.train_changed;

        Order own{ca, ct};
        const int foe = 1 - seat;
        Order opp = opponent_order(g, foe, opponent, old_panel, ring_panel, ind_bot);
        std::array<Order, 2> orders;
        orders[seat] = own;
        orders[foe] = opp;

        const PreStep pre = snapshot_pre(g);
        std::vector<int> pre_cap(g.sites.size(), 0);
        for (std::size_t i = 0; i < g.sites.size(); ++i)
            pre_cap[i] = g.sites[i].cap;
        std::vector<std::pair<double, double>> enemy_towers_pre;
        for (const auto& s : g.sites) {
            if (s.kind == 1 && s.side == foe)
                enemy_towers_pre.push_back({s.x, s.y});
        }

        g.step(orders);

        const auto& own_e = g.events[seat];
        const auto& foe_e = g.events[foe];
        r.mined_gold += own_e.paid;
        r.knight_hits += own_e.hits;
        r.batches += own_e.spawned;
        r.orders += own_e.bought;
        r.knights += own_e.purchases[0];
        r.giants += own_e.purchases[2];
        r.giant_tower_hits += count_giant_tower_hits(pre, g, seat);
        r.cand_warnings += double(own_e.warnings.size());
        r.opp_warnings += double(foe_e.warnings.size());
        if (g.fault[seat]) r.cand_faults = 1;
        if (g.fault[foe]) r.opp_faults = 1;

        if (own_e.build == 4) {
            ++r.giant_barracks_builds;
            if (!enemy_towers_pre.empty()) {
                double best = 1e9;
                for (const auto& s : g.sites) {
                    if (s.id != own_e.site) continue;
                    for (const auto& p : enemy_towers_pre) {
                        const double dx = s.x - p.first;
                        const double dy = s.y - p.second;
                        best = std::min(best, std::sqrt(dx * dx + dy * dy));
                    }
                    break;
                }
                if (best < 1e8) {
                    ++r.giant_barracks_tower_samples;
                    r.giant_barracks_tower_dist_sum += best;
                }
            }
        }
        for (std::size_t i = 0; i < g.sites.size(); ++i) {
            if (i >= pre.kind.size()) break;
            if (pre.kind[i] == 0 && pre.side[i] == seat &&
                pre.a[i] < pre_cap[i] &&
                g.sites[i].kind == 0 && g.sites[i].side == seat &&
                g.sites[i].a > pre.a[i]) {
                ++r.friendly_mine_revisits_completed;
            }
        }
    }
    r.games = 1;
    r.own_hp = g.score(seat);
    r.enemy_hp = g.score(1 - seat);
    r.score = r.own_hp == r.enemy_hp ? 0.5 : (r.own_hp > r.enemy_hp ? 1.0 : 0.0);
    r.early_deaths = (r.own_hp == 0 && g.turn <= 100) ? 1.0 : 0.0;
    r.late_deaths = (r.own_hp == 0 && g.turn > 100) ? 1.0 : 0.0;
    if (changed_game) r.games_action_changed = 1;
    r.safe_transit_steers = cand.telemetry.safe_transit_steers;
    r.safe_transit_hostile = cand.telemetry.safe_transit_hostile;
    r.safe_transit_stall = cand.telemetry.safe_transit_stall;
    r.safe_transit_low_progress = cand.telemetry.safe_transit_low_progress;
    r.mine_revisit_build_orders = cand.telemetry.mine_revisit_build_orders;
    r.giant_site_picks = cand.telemetry.giant_site_picks;
    r.giant_site_tower_dist_sum = cand.telemetry.giant_site_nearest_tower_sum;
    return r;
}

double run_control_mined_gold(long long seed, int seat,
                              const std::string& opponent,
                              const std::string& profile) {
    Game g(seed, select_profile(profile));
    ref009_tel::Player ref;
    panel::Opponent old_panel;
    ring::Opponent ring_panel;
    cr010_v3::EmpressV3 ind_bot;
    double mined = 0;
    while (!g.done()) {
        std::vector<ref009_tel::Site> sites;
        std::vector<ref009_tel::Unit> units;
        g.observe(
            seat,
            [&](const royale::Site& s) {
                ref009_tel::Site o;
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
            [&](const royale::Unit& u) {
                ref009_tel::Unit o;
                o.x = u.x;
                o.y = u.y;
                o.side = u.side;
                o.type = u.type;
                o.hp = u.hp;
                units.push_back(o);
            });
        auto [ra, rt] = ref.play(sites, units, g.gold[seat], g.touched(seat));
        const int foe = 1 - seat;
        Order opp = opponent_order(g, foe, opponent, old_panel, ring_panel, ind_bot);
        std::array<Order, 2> orders;
        orders[seat] = {ra, rt};
        orders[foe] = opp;
        g.step(orders);
        mined += g.events[seat].paid;
    }
    return mined;
}

void print_num(std::ostream& out, const char* key, double v, bool comma = true) {
    out << '"' << key << "\": " << std::fixed << std::setprecision(6) << v;
    if (comma) out << ',';
}

void print_summary(std::ostream& out, const Summary& s) {
    const double n = s.games > 0 ? s.games : 1.0;
    const double turns = s.turns_total > 0 ? s.turns_total : 1.0;
    std::vector<double> lat = s.latency;
    std::sort(lat.begin(), lat.end());
    double lat_sum = 0;
    for (double v : lat) lat_sum += v;
    out << '{';
    print_num(out, "games", s.games);
    print_num(out, "turns_total", s.turns_total);
    print_num(out, "own_hp_mean", s.own_hp / n);
    print_num(out, "enemy_hp_mean", s.enemy_hp / n);
    print_num(out, "score_mean", s.score / n);
    print_num(out, "early_deaths", s.early_deaths);
    print_num(out, "late_deaths", s.late_deaths);
    print_num(out, "mined_gold_mean", s.mined_gold / n);
    print_num(out, "control_mined_gold_mean", s.control_mined_gold / n);
    print_num(out, "mean_mined_gold_delta_vs_cr009", s.mined_gold_delta / n);
    print_num(out, "friendly_mine_revisits_completed",
              s.friendly_mine_revisits_completed);
    print_num(out, "friendly_mine_revisits_completed_per_game",
              s.friendly_mine_revisits_completed / n);
    print_num(out, "safe_transit_steers", s.safe_transit_steers);
    print_num(out, "safe_transit_hostile_overrides", s.safe_transit_hostile);
    print_num(out, "safe_transit_stall_overrides", s.safe_transit_stall);
    print_num(out, "safe_transit_low_progress_overrides",
              s.safe_transit_low_progress);
    print_num(out, "mine_revisit_build_orders", s.mine_revisit_build_orders);
    print_num(out, "mine_revisit_build_orders_per_game",
              s.mine_revisit_build_orders / n);
    print_num(out, "giant_site_picks", s.giant_site_picks);
    print_num(out, "giant_site_mean_distance_to_nearest_hostile_tower",
              s.giant_site_picks > 0 ? s.giant_site_tower_dist_sum / s.giant_site_picks : 0.0);
    print_num(out, "giant_barracks_builds", s.giant_barracks_builds);
    print_num(out, "giant_barracks_tower_samples", s.giant_barracks_tower_samples);
    print_num(out, "giant_barracks_mean_distance_to_nearest_hostile_tower",
              s.giant_barracks_tower_samples > 0
                  ? s.giant_barracks_tower_dist_sum / s.giant_barracks_tower_samples
                  : 0.0);
    print_num(out, "giant_tower_hits", s.giant_tower_hits);
    print_num(out, "giant_tower_hits_per_game", s.giant_tower_hits / n);
    print_num(out, "knight_hits", s.knight_hits);
    print_num(out, "batches", s.batches);
    print_num(out, "contacts_per_batch",
              s.batches > 0 ? s.knight_hits / s.batches : 0.0);
    print_num(out, "orders", s.orders);
    print_num(out, "knights", s.knights);
    print_num(out, "giants", s.giants);
    print_num(out, "actions_changed_vs_cr009", s.action_changed);
    print_num(out, "actions_changed_per_game", s.action_changed / n);
    print_num(out, "actions_changed_pct_of_turns",
              100.0 * s.action_changed / turns);
    print_num(out, "games_with_action_change", s.games_action_changed);
    print_num(out, "trains_changed_vs_cr009", s.train_changed);
    print_num(out, "latency_ms_p50", percentile(lat, 0.50));
    print_num(out, "latency_ms_p95", percentile(lat, 0.95));
    print_num(out, "latency_ms_p99", percentile(lat, 0.99));
    print_num(out, "latency_ms_max", percentile(lat, 1.0));
    print_num(out, "latency_ms_mean", lat.empty() ? 0.0 : lat_sum / double(lat.size()));
    print_num(out, "cand_warnings", s.cand_warnings);
    print_num(out, "cand_faults", s.cand_faults);
    print_num(out, "opp_warnings", s.opp_warnings);
    print_num(out, "opp_faults", s.opp_faults, false);
    out << '}';
}

}  // namespace

int main(int argc, char** argv) {
    const std::string seeds_path =
        argc > 1 ? argv[1] : "products/code_royale/experiments/cr009/dev.seeds";
    const std::string cfg_arg = argc > 2 ? argv[2] : "all";
    std::vector<int> config_ids;
    if (cfg_arg == "all") {
        for (int id = 0; id <= 7; ++id) config_ids.push_back(id);
    } else {
        std::size_t used = 0;
        int id = 0;
        try {
            id = std::stoi(cfg_arg, &used);
        } catch (...) {
            std::cerr << "telemetry: invalid config id: " << cfg_arg << '\n';
            return 2;
        }
        if (used != cfg_arg.size() || id < 0 || id > 7) {
            std::cerr << "telemetry: invalid config id: " << cfg_arg << '\n';
            return 2;
        }
        config_ids.push_back(id);
    }
    std::vector<long long> seeds;
    {
        std::ifstream in(seeds_path);
        if (!in) {
            std::cerr << "telemetry: cannot open seeds file: " << seeds_path << '\n';
            return 2;
        }
        long long s = 0;
        while (in >> s) seeds.push_back(s);
    }
    if (seeds.empty()) {
        std::cerr << "telemetry: empty seeds file\n";
        return 2;
    }
    const std::vector<std::string> profiles = {"gold"};
    const std::vector<std::string> opponents = {
        "empress", "rampart", "grow", "wall", "blitz", "empress_v3"};
    std::map<std::string, double> control_cache;

    std::cout << "{\n";
    std::cout << "  \"schema\": \"cr010-wave3-macro-nav-telemetry-v1\",\n";
    std::cout << "  \"seeds\": " << seeds.size() << ",\n";
    std::cout << "  \"profiles\": [";
    for (std::size_t pi = 0; pi < profiles.size(); ++pi)
        std::cout << (pi ? ", " : "") << '"' << profiles[pi] << '"';
    std::cout << "],\n";
    std::cout << "  \"opponents\": [\"empress\", \"rampart\", \"grow\", \"wall\", "
                 "\"blitz\", \"empress_v3\"],\n";
    std::cout << "  \"configs\": [\n";

    for (std::size_t ci = 0; ci < config_ids.size(); ++ci) {
        const int cfgid = config_ids[ci];
        Summary by_profile[2];
        for (std::size_t pi = 0; pi < profiles.size(); ++pi) {
            Summary prof_sum;
            for (const auto& opp : opponents) {
                for (long long seed : seeds) {
                    for (int seat = 0; seat < 2; ++seat) {
                        Summary cand =
                            run_candidate(seed, seat, opp, profiles[pi], cfgid);
                        const std::string key = profiles[pi] + "|" + opp + "|" +
                            std::to_string(seed) + "|" + std::to_string(seat);
                        double ctrl = 0.0;
                        auto it = control_cache.find(key);
                        if (it == control_cache.end()) {
                            ctrl = run_control_mined_gold(
                                seed, seat, opp, profiles[pi]);
                            control_cache.emplace(key, ctrl);
                        } else {
                            ctrl = it->second;
                        }
                        cand.control_mined_gold = ctrl;
                        cand.mined_gold_delta = cand.mined_gold - ctrl;
                        prof_sum.add(cand);
                    }
                }
            }
            by_profile[pi] = prof_sum;
        }
        Summary total;
        for (std::size_t pi = 0; pi < profiles.size(); ++pi)
            total.add(by_profile[pi]);

        std::cout << "    {\n";
        std::cout << "      \"id\": " << cfgid << ",\n";
        std::cout << "      \"name\": \""
                  << strategy::macro_nav_config_name(cfgid) << "\",\n";
        std::cout << "      \"overall\": ";
        print_summary(std::cout, total);
        std::cout << ",\n      \"by_profile\": {\n";
        for (std::size_t pi = 0; pi < profiles.size(); ++pi) {
            std::cout << "        \"" << profiles[pi] << "\": ";
            print_summary(std::cout, by_profile[pi]);
            std::cout << (pi + 1 < profiles.size() ? ",\n" : "\n");
        }
        std::cout << "      }\n    }"
                  << (ci + 1 < config_ids.size() ? ",\n" : "\n");
    }
    std::cout << "  ]\n}\n";
    return 0;
}
