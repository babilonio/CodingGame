// CR-010 Wave 3 W3-I6 final dev telemetry, unit checks and latency probe.
// Offline only, dev seeds only. Uses the full Axis 1 matrix
// (6 opponents x 48 layouts x 2 seats x 2 physics profiles = 1152 games per
// config). Compiler:
//   g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror telemetry.cpp -o tel
// Usage: telemetry [seeds_file] [config_id|all]
// Emits one JSON object on stdout with unit checks, per-config aggregates,
// per-profile aggregates, mechanism counters, contacts/batch, Giant tower
// hits, denial demolition/post-excursion safety telemetry, actions/trains
// changed vs frozen CR-009, early/late deaths and p99/max turn latency.

#ifndef CR010_W3F_TELEMETRY
#define CR010_W3F_TELEMETRY
#endif
#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#include "variants.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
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
    long long seed=0;
    int seat=0;
    std::string opponent;
    std::string profile;
    int start_hp=0;
    int death_turn=0;
    int towers_at_death=0;
    long long tg_firings=0;
};

struct Agg {
    long long games=0;
    long long turns=0;
    long long early_deaths=0;
    long long late_deaths=0;
    long long warnings=0, faults=0, opp_warnings=0, opp_faults=0;
    long long action_changed=0, train_changed=0, games_action_changed=0;
    long long mined_gold=0, knight_hits=0, batches=0, orders=0;
    long long knights=0, giants=0, giant_tower_hits=0;
    long long tg_firings=0, tg_site_firings=0;
    long long h3_pressure_count1_turns=0, h3_gate_window_turns=0,
        h3_triggered_turns=0;
    long long deny_excursions=0, deny_excursion_turns=0, deny_aborts=0;
    long long deny_mine_demolitions=0, deny_bar_demolitions=0;
    long long deny_excursion_hp_lost=0, deny_excursions_ended=0;
    long long deny_post_excursion_hp_lost=0,
        deny_post_excursion_loss_windows=0;
    long long max_excursion_turns=0;
    long long giant_site_picks=0;
    double giant_site_nearest_tower_sum=0.0;
    long long mine_revisit_build_orders=0;
    std::vector<double> latency;
    std::vector<TraceEntry> early_death_trace;

    void add(const Agg &o) {
        games+=o.games;
        turns+=o.turns;
        early_deaths+=o.early_deaths;
        late_deaths+=o.late_deaths;
        warnings+=o.warnings;
        faults+=o.faults;
        opp_warnings+=o.opp_warnings;
        opp_faults+=o.opp_faults;
        action_changed+=o.action_changed;
        train_changed+=o.train_changed;
        games_action_changed+=o.games_action_changed;
        mined_gold+=o.mined_gold;
        knight_hits+=o.knight_hits;
        batches+=o.batches;
        orders+=o.orders;
        knights+=o.knights;
        giants+=o.giants;
        giant_tower_hits+=o.giant_tower_hits;
        tg_firings+=o.tg_firings;
        tg_site_firings+=o.tg_site_firings;
        h3_pressure_count1_turns+=o.h3_pressure_count1_turns;
        h3_gate_window_turns+=o.h3_gate_window_turns;
        h3_triggered_turns+=o.h3_triggered_turns;
        deny_excursions+=o.deny_excursions;
        deny_excursion_turns+=o.deny_excursion_turns;
        deny_aborts+=o.deny_aborts;
        deny_mine_demolitions+=o.deny_mine_demolitions;
        deny_bar_demolitions+=o.deny_bar_demolitions;
        deny_excursion_hp_lost+=o.deny_excursion_hp_lost;
        deny_excursions_ended+=o.deny_excursions_ended;
        deny_post_excursion_hp_lost+=o.deny_post_excursion_hp_lost;
        deny_post_excursion_loss_windows+=o.deny_post_excursion_loss_windows;
        max_excursion_turns=std::max(max_excursion_turns,o.max_excursion_turns);
        giant_site_picks+=o.giant_site_picks;
        giant_site_nearest_tower_sum+=o.giant_site_nearest_tower_sum;
        mine_revisit_build_orders+=o.mine_revisit_build_orders;
        latency.insert(latency.end(),o.latency.begin(),o.latency.end());
        early_death_trace.insert(early_death_trace.end(),
                                 o.early_death_trace.begin(),
                                 o.early_death_trace.end());
    }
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
            o.x=s.x; o.y=s.y; o.id=s.id; o.r=s.r; o.gold=s.gold;
            o.cap=s.cap; o.kind=s.kind; o.side=s.side; o.value=s.a; o.sub=s.b;
            sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            strategy::Unit o;
            o.x=u.x; o.y=u.y; o.side=u.side; o.type=u.type; o.hp=u.hp;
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
            o.x=s.x; o.y=s.y; o.id=s.id; o.r=s.r; o.gold=s.gold;
            o.cap=s.cap; o.kind=s.kind; o.side=s.side; o.value=s.a; o.sub=s.b;
            sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            ref009::Unit o;
            o.x=u.x; o.y=u.y; o.side=u.side; o.type=u.type; o.hp=u.hp;
            units.push_back(o);
        });
}

Order opponent_order(const Game &g, int seat, const std::string &opponent,
                     panel::Opponent &old_panel, ring::Opponent &ring_panel,
                     cr010_v3::EmpressV3 &ind_bot) {
    if (opponent=="wall" || opponent=="blitz")
        return old_panel.play(g,seat,opponent);
    if (opponent=="empress" || opponent=="rampart" || opponent=="grow")
        return ring_panel.play(g,seat,opponent);
    if (opponent=="empress_v3") {
        cr010_v3::View v;
        v.turn=g.turn+1;
        v.remaining=250-g.turn;
        v.gold=g.gold[seat];
        v.touched=g.touched(seat);
        v.seat=seat;
        g.observe(
            seat,
            [&](const royale::Site &s) {
                cr010_v3::Site o;
                o.id=s.id; o.x=s.x; o.y=s.y; o.r=s.r; o.gold=s.gold;
                o.cap=s.cap; o.kind=s.kind; o.side=s.side; o.a=s.a; o.b=s.b;
                v.sites.push_back(o);
            },
            [&](const royale::Unit &u) {
                cr010_v3::Unit o;
                o.x=u.x; o.y=u.y; o.side=u.side; o.type=u.type; o.hp=u.hp;
                v.units.push_back(o);
            });
        cr010_v3::Decision dec=ind_bot.play(v);
        return {dec.action,dec.train};
    }
    throw std::invalid_argument("unknown telemetry opponent: "+opponent);
}

struct PreStep {
    std::vector<int> kind;
    std::vector<int> side;
    std::vector<int> a;
    std::vector<int> r;
};

PreStep snapshot_pre(const Game &g) {
    PreStep pre;
    const std::size_t n=g.sites.size();
    pre.kind.reserve(n);
    pre.side.reserve(n);
    pre.a.reserve(n);
    pre.r.reserve(n);
    for (const auto &s:g.sites) {
        pre.kind.push_back(s.kind);
        pre.side.push_back(s.side);
        pre.a.push_back(s.a);
        pre.r.push_back(s.r);
    }
    return pre;
}

// Same observable Giant-tower-strike count as the canonical arena.
int count_giant_tower_hits(const PreStep &pre, const Game &g, int seat) {
    const int other=1-seat;
    const auto &foe=g.events[other];
    const int n=int(g.sites.size());
    std::vector<unsigned char> attack_tower(n,0);
    std::vector<unsigned char> surviving_enemy_tower(n,0);
    std::vector<int> attack_start(n,0);
    for (int i=0;i<n;++i) {
        if (i>=int(pre.kind.size())) break;
        const int id=g.sites[i].id;
        const bool pre_enemy=pre.kind[i]==1 && pre.side[i]==other;
        const bool new_enemy=!pre_enemy && foe.build==1 && !foe.repair &&
            foe.site==id;
        if (pre_enemy || new_enemy) {
            attack_tower[i]=1;
            int a0=pre_enemy ? pre.a[i] : 200;
            if (pre_enemy && foe.repair && foe.site==id)
                a0=std::min(800,a0+100);
            attack_start[i]=a0;
        }
        if (g.sites[i].kind==1 && g.sites[i].side==other &&
            (pre_enemy || new_enemy))
            surviving_enemy_tower[i]=1;
    }
    int total=0;
    for (int i=0;i<n;++i) {
        if (!attack_tower[i] || !surviving_enemy_tower[i]) continue;
        const int before_decay=g.sites[i].a+4;
        const int delta=attack_start[i]-before_decay;
        if (delta>0 && delta%80==0) total+=delta/80;
    }
    std::vector<int> survivor_targets(n,0);
    for (const auto &u:g.creeps[seat]) {
        if (u.type!=2) continue;
        for (int i=0;i<n;++i) {
            if (!attack_tower[i]) continue;
            const auto &s=g.sites[i];
            const double rsum=double(u.r)+double(s.r)+5.0;
            if (royale::d2(u,s)<rsum*rsum) {
                ++survivor_targets[i];
                break;
            }
        }
    }
    for (int i=0;i<n;++i) {
        if (!attack_tower[i] || surviving_enemy_tower[i]) continue;
        const int a0=attack_start[i];
        const int kmin=a0<=4 ? 0 : (a0-4+79)/80;
        total+=std::max(kmin,survivor_targets[i]);
    }
    return total;
}

royale::Profile select_profile(const std::string &profile) {
    if (profile=="gold") return royale::liveGold;
    if (profile=="converged") return royale::Profile{250,25,999};
    throw std::invalid_argument("unknown profile: "+profile);
}

double cpu_ms_now() {
    timespec ts{};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID,&ts);
    return double(ts.tv_sec)*1000.0+double(ts.tv_nsec)/1e6;
}

double percentile(const std::vector<double> &sorted, double q) {
    if (sorted.empty()) return 0.0;
    std::size_t idx=std::size_t(std::ceil(q*double(sorted.size())))-1;
    if (idx>=sorted.size()) idx=sorted.size()-1;
    return sorted[idx];
}

std::string json_escape(const std::string &s) {
    std::string out;
    for (char c:s) {
        if (c=='\\' || c=='"') out.push_back('\\');
        out.push_back(c);
    }
    return out;
}

Agg run_profile(const std::string &profile, int cfgid,
                const std::vector<int> &seeds) {
    Agg agg;
    static const std::array<const char*,6> kPanel={
        "empress","rampart","grow","wall","blitz","empress_v3"};
    const auto cfg=strategy::config_for(cfgid);
    for (const char *opponent:kPanel) {
        for (int seed:seeds) {
            for (int seat=0;seat<2;++seat) {
                Game g(seed,select_profile(profile));
                strategy::Player bot(cfg);
                ref009::Player mirror;
                panel::Opponent old_panel;
                ring::Opponent ring_panel;
                cr010_v3::EmpressV3 ind_bot;
                bool changed_game=false;
                while (!g.done()) {
                    std::vector<strategy::Site> csites;
                    std::vector<strategy::Unit> cunits;
                    observe_candidate(g,seat,csites,cunits);
                    std::vector<ref009::Site> rsites;
                    std::vector<ref009::Unit> runits;
                    if (cfgid!=0) observe_ref(g,seat,rsites,runits);
                    const int gold=g.gold[seat];
                    const int touched=g.touched(seat);
                    const double t0=cpu_ms_now();
                    auto orders=bot.play(csites,cunits,gold,touched);
                    const double t1=cpu_ms_now();
                    agg.latency.push_back(t1-t0);
                    if (cfgid!=0) {
                        auto ref_orders=mirror.play(rsites,runits,gold,touched);
                        if (ref_orders.first!=orders.first) {
                            ++agg.action_changed;
                            changed_game=true;
                        }
                        if (ref_orders.second!=orders.second)
                            ++agg.train_changed;
                    }
                    Order opp=opponent_order(g,1-seat,opponent,
                                             old_panel,ring_panel,ind_bot);
                    std::array<Order,2> step_orders;
                    step_orders[seat]={orders.first,orders.second};
                    step_orders[1-seat]=opp;
                    const PreStep pre=snapshot_pre(g);
                    g.step(step_orders);
                    const auto &own_e=g.events[seat];
                    const auto &foe_e=g.events[1-seat];
                    ++agg.turns;
                    agg.mined_gold+=own_e.paid;
                    agg.knight_hits+=own_e.hits;
                    agg.batches+=own_e.spawned;
                    agg.orders+=own_e.bought;
                    agg.knights+=own_e.purchases[0];
                    agg.giants+=own_e.purchases[2];
                    agg.giant_tower_hits+=count_giant_tower_hits(pre,g,seat);
                    agg.warnings+=int(own_e.warnings.size());
                    agg.opp_warnings+=int(foe_e.warnings.size());
                    if (g.fault[seat]) agg.faults=1;
                    if (g.fault[1-seat]) agg.opp_faults=1;
                }
                ++agg.games;
                if (changed_game) ++agg.games_action_changed;
                const int own_hp=g.score(seat);
                if (own_hp==0) {
                    if (g.turn<=100) {
                        ++agg.early_deaths;
                        int towers=0;
                        for (const auto &s:g.sites)
                            if (s.side==seat && s.kind==1) ++towers;
                        TraceEntry e;
                        e.seed=seed;
                        e.seat=seat;
                        e.opponent=opponent;
                        e.profile=profile;
                        e.start_hp=bot.startHp;
                        e.death_turn=g.turn;
                        e.towers_at_death=towers;
                        e.tg_firings=bot.telemetry.tower_geom_firings;
                        agg.early_death_trace.push_back(e);
                    } else {
                        ++agg.late_deaths;
                    }
                }
                agg.tg_firings+=bot.telemetry.tower_geom_firings;
                agg.tg_site_firings+=bot.telemetry.tower_geom_site_firings;
                agg.h3_pressure_count1_turns+=
                    bot.telemetry.h3_pressure_count1_turns;
                agg.h3_gate_window_turns+=bot.telemetry.h3_gate_window_turns;
                agg.h3_triggered_turns+=bot.telemetry.h3_triggered_turns;
                agg.deny_excursions+=bot.telemetry.deny_excursions;
                agg.deny_excursion_turns+=bot.telemetry.deny_excursion_turns;
                agg.deny_aborts+=bot.telemetry.deny_aborts;
                agg.deny_mine_demolitions+=bot.telemetry.deny_mine_demolitions;
                agg.deny_bar_demolitions+=bot.telemetry.deny_bar_demolitions;
                agg.deny_excursion_hp_lost+=bot.telemetry.deny_excursion_hp_lost;
                agg.deny_excursions_ended+=bot.telemetry.deny_excursions_ended;
                agg.deny_post_excursion_hp_lost+=
                    bot.telemetry.deny_post_excursion_hp_lost;
                agg.deny_post_excursion_loss_windows+=
                    bot.telemetry.deny_post_excursion_loss_windows;
                agg.max_excursion_turns=std::max(
                    agg.max_excursion_turns,bot.telemetry.max_excursion_turns);
                agg.giant_site_picks+=bot.telemetry.giant_site_picks;
                agg.giant_site_nearest_tower_sum+=
                    bot.telemetry.giant_site_nearest_tower_sum;
                agg.mine_revisit_build_orders+=
                    bot.telemetry.mine_revisit_build_orders;
            }
        }
    }
    return agg;
}

struct CoverCase {
    double ft_x,ft_y,cover,s_x,s_y;
    bool expect_at_cover;
};

struct CoverUnitResult {
    bool passed=true;
    double max_abs_error=0.0;
    int cases=0;
    int cases_passed=0;
};

CoverUnitResult run_cover_point_unit_test() {
    CoverUnitResult res;
    const std::vector<CoverCase> tests={
        {100.0,100.0,260.0,600.0,100.0,true},
        {900.0,500.0,260.0,1200.0,900.0,true},
        {200.0,800.0,180.0,700.0,800.0,true},
        {300.0,300.0,250.0,500.0,300.0,false},
    };
    for (const auto &tc:tests) {
        strategy::Site ft{};
        ft.id=1; ft.x=tc.ft_x; ft.y=tc.ft_y; ft.r=30; ft.sub=int(tc.cover);
        strategy::Site s{};
        s.id=2; s.x=tc.s_x; s.y=tc.s_y; s.r=40;
        const double fd=strategy::dist(s,ft);
        const strategy::Point cp=strategy::Player::denyCoverPoint(ft,s);
        const double observed=strategy::dist(ft,cp);
        bool ok=true;
        if (tc.expect_at_cover) {
            const double err=std::fabs(observed-tc.cover);
            res.max_abs_error=std::max(res.max_abs_error,err);
            if (!(fd>tc.cover && err<=1e-6)) ok=false;
        } else {
            const double err=std::fabs(observed);
            res.max_abs_error=std::max(res.max_abs_error,err);
            if (!(fd<=tc.cover && err<=1e-6)) ok=false;
        }
        ++res.cases;
        if (ok) ++res.cases_passed;
        else res.passed=false;
    }
    return res;
}

bool run_excursion_deadline_unit_test(int &max_turns_out) {
    max_turns_out=strategy::Player::denyMaxTurns();
    bool ok=max_turns_out==5;
    for (int t=0;t<max_turns_out;++t)
        if (!strategy::Player::denyCanContinue(t)) ok=false;
    for (int t=max_turns_out;t<=max_turns_out+4;++t)
        if (strategy::Player::denyCanContinue(t)) ok=false;
    return ok;
}

void print_agg_fields(std::ostream &out, const Agg &a, bool include_latency) {
    const long long games=a.games>0 ? a.games : 1;
    const long long turns=a.turns>0 ? a.turns : 1;
    out << std::fixed << std::setprecision(6);
    out << "\"games\": " << a.games
        << ", \"turns\": " << a.turns
        << ", \"early_deaths\": " << a.early_deaths
        << ", \"late_deaths\": " << a.late_deaths
        << ", \"mined_gold_mean\": " << double(a.mined_gold)/double(games)
        << ", \"contacts\": " << a.knight_hits
        << ", \"batches\": " << a.batches
        << ", \"contacts_per_batch\": "
        << (a.batches>0 ? double(a.knight_hits)/double(a.batches) : 0.0)
        << ", \"orders\": " << a.orders
        << ", \"knights\": " << a.knights
        << ", \"giants\": " << a.giants
        << ", \"giant_tower_hits\": " << a.giant_tower_hits
        << ", \"giant_tower_hits_per_game\": "
        << double(a.giant_tower_hits)/double(games)
        << ", \"tower_geom_firings\": " << a.tg_firings
        << ", \"tower_geom_site_firings\": " << a.tg_site_firings
        << ", \"h3_pressure_count1_turns\": " << a.h3_pressure_count1_turns
        << ", \"h3_gate_window_turns\": " << a.h3_gate_window_turns
        << ", \"h3_triggered_turns\": " << a.h3_triggered_turns
        << ", \"deny_excursions\": " << a.deny_excursions
        << ", \"deny_excursion_turns\": " << a.deny_excursion_turns
        << ", \"max_excursion_turns\": " << a.max_excursion_turns
        << ", \"deny_aborts\": " << a.deny_aborts
        << ", \"deny_mine_demolitions\": " << a.deny_mine_demolitions
        << ", \"deny_bar_demolitions\": " << a.deny_bar_demolitions
        << ", \"deny_excursions_ended\": " << a.deny_excursions_ended
        << ", \"deny_excursion_hp_lost\": " << a.deny_excursion_hp_lost
        << ", \"deny_post_excursion_hp_lost\": "
        << a.deny_post_excursion_hp_lost
        << ", \"deny_post_excursion_loss_windows\": "
        << a.deny_post_excursion_loss_windows
        << ", \"deny_post_excursion_window_turns\": 4"
        << ", \"giant_site_picks\": " << a.giant_site_picks
        << ", \"giant_site_mean_nearest_hostile_tower_dist\": "
        << (a.giant_site_picks>0
                ? a.giant_site_nearest_tower_sum/double(a.giant_site_picks)
                : 0.0)
        << ", \"mine_revisit_build_orders\": " << a.mine_revisit_build_orders
        << ", \"actions_changed_vs_cr009\": " << a.action_changed
        << ", \"actions_changed_rate\": "
        << double(a.action_changed)/double(turns)
        << ", \"trains_changed_vs_cr009\": " << a.train_changed
        << ", \"games_with_action_change\": " << a.games_action_changed
        << ", \"warnings\": " << a.warnings
        << ", \"faults\": " << a.faults
        << ", \"opp_warnings\": " << a.opp_warnings
        << ", \"opp_faults\": " << a.opp_faults;
    if (include_latency) {
        std::vector<double> lat=a.latency;
        std::sort(lat.begin(),lat.end());
        double sum=0.0;
        for (double v:lat) sum+=v;
        out << ", \"latency_ms_p50\": " << percentile(lat,0.50)
            << ", \"latency_ms_p95\": " << percentile(lat,0.95)
            << ", \"latency_ms_p99\": " << percentile(lat,0.99)
            << ", \"latency_ms_max\": " << percentile(lat,1.0)
            << ", \"latency_ms_mean\": "
            << (lat.empty() ? 0.0 : sum/double(lat.size()));
    }
}

void print_early_trace(std::ostream &out, const Agg &a) {
    out << "[";
    if (!a.early_death_trace.empty()) out << "\n";
    for (std::size_t i=0;i<a.early_death_trace.size();++i) {
        const auto &e=a.early_death_trace[i];
        out << "        {\"seed\": " << e.seed
            << ", \"seat\": " << e.seat
            << ", \"opponent\": \"" << e.opponent << "\""
            << ", \"profile\": \"" << e.profile << "\""
            << ", \"start_hp\": " << e.start_hp
            << ", \"death_turn\": " << e.death_turn
            << ", \"towers_at_death\": " << e.towers_at_death
            << ", \"tg_firings\": " << e.tg_firings << "}"
            << (i+1==a.early_death_trace.size() ? "\n" : ",\n");
    }
    out << (a.early_death_trace.empty() ? "]" : "      ]");
}

}  // namespace

int main(int argc, char **argv) {
    const std::string seeds_path=
        argc>1 ? argv[1] : "products/code_royale/experiments/cr009/dev.seeds";
    int only_config=-1;
    if (argc>2) {
        try {
            only_config=std::stoi(argv[2]);
        } catch (const std::exception &) {
            std::cerr << "telemetry: invalid config id: " << argv[2] << '\n';
            return 2;
        }
        if (only_config<0 || only_config>7) {
            std::cerr << "telemetry: config id out of range: " << only_config
                      << '\n';
            return 2;
        }
    }
    std::ifstream fin(seeds_path);
    if (!fin) {
        std::cerr << "telemetry: cannot open seeds file: " << seeds_path << '\n';
        return 2;
    }
    std::vector<int> seeds;
    int seed=0;
    while (fin>>seed) seeds.push_back(seed);
    if (seeds.empty()) {
        std::cerr << "telemetry: empty seeds file\n";
        return 2;
    }
    std::vector<int> configs;
    if (only_config>=0) configs.push_back(only_config);
    else for (int i=0;i<8;++i) configs.push_back(i);

    const CoverUnitResult cover_test=run_cover_point_unit_test();
    int deadline_max_turns=0;
    const bool deadline_test_passed=
        run_excursion_deadline_unit_test(deadline_max_turns);
    long long observed_max_excursion_turns=0;
    std::vector<std::string> config_strings;
    for (std::size_t ci=0;ci<configs.size();++ci) {
        const int cfgid=configs[ci];
        Agg gold=run_profile("gold",cfgid,seeds);
        Agg conv=run_profile("converged",cfgid,seeds);
        Agg total;
        total.add(gold);
        total.add(conv);
        observed_max_excursion_turns=std::max(
            observed_max_excursion_turns,total.max_excursion_turns);
        std::ostringstream one;
        one << std::fixed << std::setprecision(6);
        one << "    {\n";
        one << "      \"id\": " << cfgid << ",\n";
        one << "      \"name\": \"" << strategy::config_name(cfgid) << "\",\n";
        one << "      ";
        print_agg_fields(one,total,true);
        one << ",\n      \"early_deaths_gold\": " << gold.early_deaths
            << ", \"early_deaths_converged\": " << conv.early_deaths
            << ", \"late_deaths_gold\": " << gold.late_deaths
            << ", \"late_deaths_converged\": " << conv.late_deaths << ",\n";
        one << "      \"by_profile\": {\n";
        one << "        \"gold\": {";
        print_agg_fields(one,gold,true);
        one << "},\n        \"converged\": {";
        print_agg_fields(one,conv,true);
        one << "}\n      },\n";
        one << "      \"early_death_trace\": ";
        print_early_trace(one,total);
        one << "\n    }" << (ci+1==configs.size() ? "\n" : ",\n");
        config_strings.push_back(one.str());
    }
    if (deadline_test_passed && observed_max_excursion_turns>5) {
        std::cerr << "telemetry: max_excursion_turns "
                  << observed_max_excursion_turns << " exceeds 5\n";
        return 3;
    }
    if (!cover_test.passed) {
        std::cerr << "telemetry: cover_point unit test failed\n";
        return 3;
    }
    if (!deadline_test_passed) {
        std::cerr << "telemetry: excursion deadline unit test failed\n";
        return 3;
    }
    std::cout << "{\n";
    std::cout << "  \"schema\": \"cr010-wave3-w3i6-final-dev-ablation-telemetry-v1\",\n";
    std::cout << "  \"seeds_file\": \"" << json_escape(seeds_path) << "\",\n";
    std::cout << "  \"seeds_count\": " << seeds.size() << ",\n";
    std::cout << "  \"profiles\": [\"gold\", \"converged\"],\n";
    std::cout << "  \"opponents\": [\"empress\", \"rampart\", \"grow\", "
                 "\"wall\", \"blitz\", \"empress_v3\"],\n";
    std::cout << "  \"games_per_config\": " << (seeds.size()*2*6*2) << ",\n";
    std::cout << "  \"unit_checks\": {\n";
    std::cout << "    \"cover_point\": {\"passed\": "
              << (cover_test.passed ? "true" : "false")
              << ", \"tolerance\": 1e-6, \"max_abs_error\": "
              << std::fixed << std::setprecision(12) << cover_test.max_abs_error
              << ", \"cases\": " << cover_test.cases
              << ", \"cases_passed\": " << cover_test.cases_passed << "},\n";
    std::cout << "    \"excursion_deadline\": {\"passed\": "
              << (deadline_test_passed ? "true" : "false")
              << ", \"deny_max_turns\": " << deadline_max_turns
              << ", \"can_continue_0_to_4\": true"
              << ", \"cannot_continue_5_plus\": true},\n";
    std::cout << "    \"observed_max_excursion_turns\": "
              << observed_max_excursion_turns << ",\n";
    std::cout << "    \"max_excursion_turns_le_5\": "
              << (observed_max_excursion_turns<=5 ? "true" : "false") << "\n";
    std::cout << "  },\n";
    std::cout << "  \"configs\": [\n";
    for (const auto &s:config_strings) std::cout << s;
    std::cout << "  ]\n}\n";
    return 0;
}
