// CR-010 Wave 3 W3-I5 telemetry probe for the 8 double-wave tempo configs.
//
// Reads job lines on stdin:
//   <config_index> <seed> <seat> <opponent> <profile>
// where config_index is 0..7 (see variants.hpp), opponent is "empress"
// (direct panel Empress) or "empress_v3", and profile is "gold" or
// "converged". Jobs may be split across processes; each process emits one
// JSON document with aggregates for the configs it saw.
//
// Per config it records:
//   * contacts/batch = knight_hits / knight_purchases overall (all opponents,
//     all profiles, plus profile/opponent scopes) and separately against
//     direct `empress` and `empress_v3`;
//   * simultaneous double-wave Knight bursts per game (turns whose candidate
//     TRAIN order includes >= 2 friendly Knight-barracks IDs);
//   * exact effective sync-hold turns (sync suppressed an affordable Knight
//     order) and raw sync-condition trigger turns;
//   * second Knight-barracks build rate and turn (accepted Events.build == 2);
//   * turns where candidate action / TRAIN line differs from frozen CR-009
//     run on the identical observation stream;
//   * p50/p95/p99/max/mean per-turn candidate play() wall latency;
//   * early/late deaths, accepted Knight purchases/hits and hygiene flags.
//
// Strict C++17, fully offline. Uses only cr008/sim.hpp for the mechanics.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "../../cr008/sim.hpp"

#define LOCAL_ARENA 1
#define CR010_DW_TELEMETRY 1
#include "variants.hpp"
#undef LOCAL_ARENA

#include "../../cr009/panel.hpp"
#include "../empress_v3/empress_v3.hpp"

using namespace std;

namespace {

using royale::Game;
using royale::Order;
using royale::Profile;

void observe_candidate(const Game &g, int seat,
                       vector<strategy::Site> &sites,
                       vector<strategy::Unit> &units) {
    g.observe(
        seat,
        [&](const royale::Site &s) {
            strategy::Site o{};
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
            strategy::Unit o{};
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            units.push_back(o);
        });
}

int count_knight_train_ids(const string &train, const vector<int> &ids) {
    istringstream in(train);
    string token;
    if (!(in >> token) || token != "TRAIN") return 0;
    int count = 0;
    while (in >> token) {
        int id = 0;
        if (!Game::integer(token, id)) continue;
        if (find(ids.begin(), ids.end(), id) != ids.end()) ++count;
    }
    return count;
}

Order drive_empress(const Game &g, int seat, ring::Opponent &opp) {
    return opp.play(g, seat, "empress");
}

struct EmpTraits {
    using View = cr010_v3::View;
    using Site = cr010_v3::Site;
    using Unit = cr010_v3::Unit;
};

Order drive_v3(const Game &g, int seat, cr010_v3::EmpressV3 &bot) {
    using Tr = EmpTraits;
    Tr::View v;
    v.turn = g.turn + 1;
    v.remaining = 250 - g.turn;
    v.gold = g.gold[seat];
    v.touched = g.touched(seat);
    v.seat = seat;
    g.observe(
        seat,
        [&](const royale::Site &s) {
            Tr::Site o;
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
            Tr::Unit o;
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            v.units.push_back(o);
        });
    auto dec = bot.play(v);
    return {dec.action, dec.train};
}

royale::Profile select_profile(const string &profile) {
    if (profile == "gold") return royale::liveGold;
    if (profile == "converged") return Profile{250, 25, 999};
    throw invalid_argument("unknown profile: " + profile);
}

struct Job {
    int config = 0;
    long long seed = 0;
    int seat = 0;
    string opponent;
    string profile;
};

struct GameStats {
    long long turns = 0;
    long long knight_hits = 0;
    long long knight_purchases = 0;
    long long burst_turns = 0;
    long long sync_hold_turns = 0;
    long long sync_trigger_turns = 0;
    long long bar_k_builds = 0;
    int second_bar_turn = 0;
    long long actions_changed = 0;
    long long trains_changed = 0;
    long long turns_compared = 0;
    long long turns_two_ready_knight_bars = 0;
    int own_hp = 0;
    int enemy_hp = 0;
    double score = 0.0;
    int early_death = 0;
    int late_death = 0;
    long long warnings = 0;
    long long faults = 0;
    long long opp_warnings = 0;
    long long opp_faults = 0;
};

GameStats run_job(const Job &job, vector<double> &latency_ms) {
    Game g(job.seed, select_profile(job.profile));
    const strategy::Config cfg = strategy::config_for(job.config);
    strategy::Player bot(cfg);
#ifdef CR010_DW_TELEMETRY
    strategy::Telemetry tel;
    bot.telemetry = &tel;
#endif
    strategy::Player mirror(strategy::config_for(0));
    ring::Opponent empress;
    cr010_v3::EmpressV3 v3;
    GameStats st;
    long long accepted_knight_bars = 0;

    while (!g.done()) {
        vector<strategy::Site> sites;
        vector<strategy::Unit> units;
        observe_candidate(g, job.seat, sites, units);

        vector<int> knight_bar_ids;
        int ready_knight_bars = 0;
        for (const auto &s : sites) {
            if (s.side == 0 && s.kind == 2 && s.sub == 0) {
                knight_bar_ids.push_back(s.id);
                if (s.value == 0) ++ready_knight_bars;
            }
        }
        if (ready_knight_bars >= 2) ++st.turns_two_ready_knight_bars;

        const int gold = g.gold[job.seat];
        const int touched = g.touched(job.seat);
        const auto t0 = chrono::steady_clock::now();
        auto cand = bot.play(sites, units, gold, touched);
        const auto t1 = chrono::steady_clock::now();
        latency_ms.push_back(
            chrono::duration<double, milli>(t1 - t0).count());

        ++st.turns_compared;
        if (job.config != 0) {
            auto ref = mirror.play(sites, units, gold, touched);
            if (cand.first != ref.first) ++st.actions_changed;
            if (cand.second != ref.second) ++st.trains_changed;
        }
        if (count_knight_train_ids(cand.second, knight_bar_ids) >= 2)
            ++st.burst_turns;

        array<Order, 2> orders;
        orders[job.seat] = {cand.first, cand.second};
        const int foe = 1 - job.seat;
        if (job.opponent == "empress")
            orders[foe] = drive_empress(g, foe, empress);
        else
            orders[foe] = drive_v3(g, foe, v3);
        g.step(orders);

        const auto &own = g.events[job.seat];
        const auto &opp = g.events[foe];
        st.knight_hits += own.hits;
        st.knight_purchases += own.purchases[0];
        if (own.build == 2) {
            ++st.bar_k_builds;
            ++accepted_knight_bars;
            if (st.second_bar_turn == 0 && accepted_knight_bars >= 2)
                st.second_bar_turn = g.turn;
        }
        st.warnings += static_cast<long long>(own.warnings.size());
        st.opp_warnings += static_cast<long long>(opp.warnings.size());
        if (g.fault[job.seat]) st.faults = 1;
        if (g.fault[foe]) st.opp_faults = 1;
        ++st.turns;
    }

    st.own_hp = g.score(job.seat);
    st.enemy_hp = g.score(job.seat == 0 ? 1 : 0);
    st.score = st.own_hp == st.enemy_hp
                   ? 0.5
                   : (st.own_hp > st.enemy_hp ? 1.0 : 0.0);
    if (st.own_hp == 0) {
        if (st.turns <= 100) st.early_death = 1;
        else st.late_death = 1;
    }
#ifdef CR010_DW_TELEMETRY
    st.sync_trigger_turns = tel.sync_trigger_turns;
    st.sync_hold_turns = tel.sync_hold_turns;
#endif
    return st;
}

struct Agg {
    long long games = 0;
    long long turns = 0;
    long long knight_hits = 0;
    long long knight_purchases = 0;
    long long burst_turns = 0;
    long long games_with_burst = 0;
    long long sync_hold_turns = 0;
    long long sync_trigger_turns = 0;
    long long bar_k_builds = 0;
    long long games_with_second_bar = 0;
    vector<int> second_bar_turns;
    long long turns_two_ready_knight_bars = 0;
    long long actions_changed = 0;
    long long trains_changed = 0;
    long long turns_compared = 0;
    long long games_with_action_change = 0;
    long long games_with_train_change = 0;
    int early_deaths = 0;
    int late_deaths = 0;
    long long warnings = 0;
    long long faults = 0;
    long long opp_warnings = 0;
    long long opp_faults = 0;
    long long own_hp_sum = 0;
    long long enemy_hp_sum = 0;
    double score_sum = 0.0;

    void add(const GameStats &s) {
        ++games;
        turns += s.turns;
        knight_hits += s.knight_hits;
        knight_purchases += s.knight_purchases;
        burst_turns += s.burst_turns;
        if (s.burst_turns > 0) ++games_with_burst;
        sync_hold_turns += s.sync_hold_turns;
        sync_trigger_turns += s.sync_trigger_turns;
        bar_k_builds += s.bar_k_builds;
        if (s.second_bar_turn > 0) {
            ++games_with_second_bar;
            second_bar_turns.push_back(s.second_bar_turn);
        }
        turns_two_ready_knight_bars += s.turns_two_ready_knight_bars;
        actions_changed += s.actions_changed;
        trains_changed += s.trains_changed;
        turns_compared += s.turns_compared;
        if (s.actions_changed > 0) ++games_with_action_change;
        if (s.trains_changed > 0) ++games_with_train_change;
        early_deaths += s.early_death;
        late_deaths += s.late_death;
        warnings += s.warnings;
        faults += s.faults;
        opp_warnings += s.opp_warnings;
        opp_faults += s.opp_faults;
        own_hp_sum += s.own_hp;
        enemy_hp_sum += s.enemy_hp;
        score_sum += s.score;
    }
};

struct ConfigAgg {
    int id = 0;
    Agg overall;
    map<string, Agg> opponents;
    map<string, Agg> profiles;
    map<string, Agg> opponent_profiles;
    vector<double> latency_ms;
};

double percentile(const vector<double> &sorted, double q) {
    if (sorted.empty()) return 0.0;
    size_t idx = size_t(ceil(q * double(sorted.size()))) - 1;
    if (idx >= sorted.size()) idx = sorted.size() - 1;
    return sorted[idx];
}

double median_value(vector<int> values) {
    if (values.empty()) return 0.0;
    sort(values.begin(), values.end());
    const size_t n = values.size();
    if (n % 2 == 1) return double(values[n / 2]);
    return 0.5 * double(values[n / 2 - 1] + values[n / 2]);
}

void print_number_or_null(bool has, double value) {
    if (has)
        cout << value;
    else
        cout << "null";
}

void print_agg(const Agg &a) {
    cout << "{\n";
    cout << "        \"games\": " << a.games << ",\n";
    cout << "        \"turns\": " << a.turns << ",\n";
    cout << "        \"turns_per_game\": "
         << (a.games ? double(a.turns) / double(a.games) : 0.0) << ",\n";
    cout << "        \"score_mean\": "
         << (a.games ? a.score_sum / double(a.games) : 0.0) << ",\n";
    cout << "        \"own_hp_mean\": "
         << (a.games ? double(a.own_hp_sum) / double(a.games) : 0.0) << ",\n";
    cout << "        \"enemy_hp_mean\": "
         << (a.games ? double(a.enemy_hp_sum) / double(a.games) : 0.0)
         << ",\n";
    cout << "        \"knight_hits\": " << a.knight_hits << ",\n";
    cout << "        \"knight_purchases\": " << a.knight_purchases << ",\n";
    cout << "        \"contacts_per_batch\": ";
    print_number_or_null(a.knight_purchases > 0,
                         a.knight_purchases > 0
                             ? double(a.knight_hits) / double(a.knight_purchases)
                             : 0.0);
    cout << ",\n";
    cout << "        \"double_wave_burst_turns\": " << a.burst_turns << ",\n";
    cout << "        \"double_wave_bursts_per_game\": "
         << (a.games ? double(a.burst_turns) / double(a.games) : 0.0)
         << ",\n";
    cout << "        \"games_with_double_wave_burst\": "
         << a.games_with_burst << ",\n";
    cout << "        \"double_wave_burst_game_rate\": "
         << (a.games ? double(a.games_with_burst) / double(a.games) : 0.0)
         << ",\n";
    cout << "        \"sync_hold_turns\": " << a.sync_hold_turns << ",\n";
    cout << "        \"sync_hold_turns_per_game\": "
         << (a.games ? double(a.sync_hold_turns) / double(a.games) : 0.0)
         << ",\n";
    cout << "        \"sync_trigger_turns\": " << a.sync_trigger_turns << ",\n";
    cout << "        \"sync_trigger_turns_per_game\": "
         << (a.games ? double(a.sync_trigger_turns) / double(a.games) : 0.0)
         << ",\n";
    cout << "        \"bar_k_builds\": " << a.bar_k_builds << ",\n";
    cout << "        \"bar_k_builds_per_game\": "
         << (a.games ? double(a.bar_k_builds) / double(a.games) : 0.0)
         << ",\n";
    cout << "        \"games_with_second_bar\": " << a.games_with_second_bar
         << ",\n";
    cout << "        \"second_bar_rate\": "
         << (a.games ? double(a.games_with_second_bar) / double(a.games) : 0.0)
         << ",\n";
    double bar_mean = 0.0;
    for (int t : a.second_bar_turns) bar_mean += double(t);
    if (!a.second_bar_turns.empty())
        bar_mean /= double(a.second_bar_turns.size());
    cout << "        \"second_bar_turn_mean\": ";
    print_number_or_null(!a.second_bar_turns.empty(), bar_mean);
    cout << ",\n";
    cout << "        \"second_bar_turn_median\": ";
    print_number_or_null(!a.second_bar_turns.empty(),
                         median_value(a.second_bar_turns));
    cout << ",\n";
    cout << "        \"turns_two_ready_knight_bars\": "
         << a.turns_two_ready_knight_bars << ",\n";
    cout << "        \"turns_two_ready_knight_bars_per_game\": "
         << (a.games
                 ? double(a.turns_two_ready_knight_bars) / double(a.games)
                 : 0.0)
         << ",\n";
    cout << "        \"actions_changed_turns\": " << a.actions_changed << ",\n";
    cout << "        \"actions_changed_per_game\": "
         << (a.games ? double(a.actions_changed) / double(a.games) : 0.0)
         << ",\n";
    cout << "        \"actions_changed_rate\": "
         << (a.turns_compared
                 ? double(a.actions_changed) / double(a.turns_compared)
                 : 0.0)
         << ",\n";
    cout << "        \"trains_changed_turns\": " << a.trains_changed << ",\n";
    cout << "        \"trains_changed_per_game\": "
         << (a.games ? double(a.trains_changed) / double(a.games) : 0.0)
         << ",\n";
    cout << "        \"trains_changed_rate\": "
         << (a.turns_compared
                 ? double(a.trains_changed) / double(a.turns_compared)
                 : 0.0)
         << ",\n";
    cout << "        \"games_with_action_change\": " << a.games_with_action_change
         << ",\n";
    cout << "        \"games_with_train_change\": " << a.games_with_train_change
         << ",\n";
    cout << "        \"early_deaths\": " << a.early_deaths << ",\n";
    cout << "        \"late_deaths\": " << a.late_deaths << ",\n";
    cout << "        \"warnings\": " << a.warnings << ",\n";
    cout << "        \"faults\": " << a.faults << ",\n";
    cout << "        \"opp_warnings\": " << a.opp_warnings << ",\n";
    cout << "        \"opp_faults\": " << a.opp_faults << "\n";
    cout << "      }";
}

void print_scope_map(const map<string, Agg> &scopes) {
    cout << "{\n";
    bool first = true;
    for (const auto &entry : scopes) {
        if (!first) cout << ",\n";
        first = false;
        cout << "      \"" << entry.first << "\": ";
        print_agg(entry.second);
    }
    cout << "\n    }";
}

}  // namespace

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    try {
        map<int, ConfigAgg> configs;
        string line;
        while (getline(cin, line)) {
            if (line.find_first_not_of(" \t\r\n") == string::npos) continue;
            istringstream in(line);
            Job job;
            string extra;
            if (!(in >> job.config >> job.seed >> job.seat >> job.opponent >>
                  job.profile) ||
                (in >> extra)) {
                throw invalid_argument("malformed telemetry job: " + line);
            }
            if (job.config < 0 || job.config > 7)
                throw invalid_argument("unknown config: " +
                                       to_string(job.config));
            if (job.seat != 0 && job.seat != 1)
                throw invalid_argument("unknown seat: " +
                                       to_string(job.seat));
            if (job.opponent != "empress" && job.opponent != "empress_v3")
                throw invalid_argument("unknown opponent: " + job.opponent);
            if (job.profile != "gold" && job.profile != "converged")
                throw invalid_argument("unknown profile: " + job.profile);
            ConfigAgg &ca = configs[job.config];
            ca.id = job.config;
            GameStats st = run_job(job, ca.latency_ms);
            ca.overall.add(st);
            ca.opponents[job.opponent].add(st);
            ca.profiles[job.profile].add(st);
            ca.opponent_profiles[job.opponent + "@" + job.profile].add(st);
        }

        cout << fixed << setprecision(6);
        cout << "{\n";
        cout << "  \"schema\": \"cr010-wave3-w3i5-dw-telemetry-v1\",\n";
        cout << "  \"configs\": {\n";
        bool first_cfg = true;
        for (auto &entry : configs) {
            ConfigAgg &ca = entry.second;
            if (!first_cfg) cout << ",\n";
            first_cfg = false;
            sort(ca.latency_ms.begin(), ca.latency_ms.end());
            double lat_sum = 0.0;
            for (double v : ca.latency_ms) lat_sum += v;
            const double lat_mean =
                ca.latency_ms.empty()
                    ? 0.0
                    : lat_sum / double(ca.latency_ms.size());
            cout << "    \"" << strategy::config_name(ca.id) << "\": {\n";
            cout << "      \"id\": " << ca.id << ",\n";
            cout << "      \"games\": " << ca.overall.games << ",\n";
            cout << "      \"overall\": ";
            print_agg(ca.overall);
            cout << ",\n";
            cout << "      \"by_opponent\": ";
            print_scope_map(ca.opponents);
            cout << ",\n";
            cout << "      \"by_profile\": ";
            print_scope_map(ca.profiles);
            cout << ",\n";
            cout << "      \"by_opponent_profile\": ";
            print_scope_map(ca.opponent_profiles);
            cout << ",\n";
            cout << "      \"latency\": {\n";
            cout << "        \"turn_calls\": " << ca.latency_ms.size()
                 << ",\n";
            cout << "        \"p50_ms\": " << percentile(ca.latency_ms, 0.50)
                 << ",\n";
            cout << "        \"p95_ms\": " << percentile(ca.latency_ms, 0.95)
                 << ",\n";
            cout << "        \"p99_ms\": " << percentile(ca.latency_ms, 0.99)
                 << ",\n";
            cout << "        \"max_ms\": " << percentile(ca.latency_ms, 1.0)
                 << ",\n";
            cout << "        \"mean_ms\": " << lat_mean << "\n";
            cout << "      }\n";
            cout << "    }";
        }
        cout << "\n  }\n}\n";
    } catch (const exception &exc) {
        cerr << "double_wave_telemetry: " << exc.what() << '\n';
        return 2;
    }
    return 0;
}
