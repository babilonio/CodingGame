// CR-010 Wave 3 qualification harness for EmpressV3 (offline only).
//
// Modes:
//   --unit-test                  synthetic unit tests + small simulated smoke
//   --smoke [--seeds FILE]       multi-seed smoke games (both seats/profiles)
//   --evaluate [--seeds FILE]    full dev-seed qualification matrix -> JSON
//
// The harness includes cr008/sim.hpp and the reference bots; the engine
// header empress_v3.hpp itself is self-contained and includes none of them.
#define LOCAL_ARENA 1
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include "../../cr008/sim.hpp"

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

#include "../../cr010_wave2/arena/empress_v2.hpp"
#include "../empress_v3/empress_v3.hpp"

namespace {

using royale::Game;
using royale::Order;

// ---------------------------------------------------------------------------
// Drivers
// ---------------------------------------------------------------------------
struct D005 : ref005::Player { using S = ref005::Site; using U = ref005::Unit; };
struct D007 : ref007::Player { using S = ref007::Site; using U = ref007::Unit; };
struct D008 : ref008::Player { using S = ref008::Site; using U = ref008::Unit; };
struct D009 : ref009::Player { using S = ref009::Site; using U = ref009::Unit; };

template <class Ref>
Order drive_ref(const Game& g, int seat, Ref& bot) {
    std::vector<typename Ref::S> sites;
    std::vector<typename Ref::U> units;
    g.observe(seat,
        [&](const royale::Site& s) {
            sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap, s.kind,
                             s.side, s.a, s.b});
        },
        [&](const royale::Unit& u) {
            units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
        });
    auto [action, train] = bot.play(sites, units, g.gold[seat], g.touched(seat));
    return {action, train};
}

template <class Bot> struct EmpTraits;
template <> struct EmpTraits<cr010_v3::EmpressV3> {
    using View = cr010_v3::View;
    using Site = cr010_v3::Site;
    using Unit = cr010_v3::Unit;
};
template <> struct EmpTraits<cr010_v2::EmpressV2> {
    using View = cr010_v2::View;
    using Site = cr010_v2::Site;
    using Unit = cr010_v2::Unit;
};

template <class Bot>
Order drive_emp(const Game& g, int seat, Bot& bot) {
    using Tr = EmpTraits<Bot>;
    typename Tr::View v;
    v.turn = g.turn + 1;
    v.remaining = 250 - g.turn;
    v.gold = g.gold[seat];
    v.touched = g.touched(seat);
    v.seat = seat;
    g.observe(seat,
        [&](const royale::Site& s) {
            typename Tr::Site o;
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
            typename Tr::Unit o;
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

// ---------------------------------------------------------------------------
// Command validation / parsing
// ---------------------------------------------------------------------------
struct ParsedAction {
    bool valid = false;
    bool wait = false;
    bool is_move = false;
    bool is_build = false;
    std::string build_kind;
    int build_id = -1;
    int x = 0, y = 0;
};

bool parse_int_token(const std::string& tok, int& out) {
    if (tok.empty()) return false;
    size_t used = 0;
    try {
        int v = std::stoi(tok, &used);
        if (used != tok.size()) return false;
        out = v;
    } catch (...) {
        return false;
    }
    return true;
}

ParsedAction parse_action(const std::string& action) {
    ParsedAction p;
    if (action.empty()) return p;
    if (action.find("  ") != std::string::npos) return p;
    if (action.front() == ' ' || action.back() == ' ') return p;
    std::istringstream in(action);
    std::string cmd, a, b;
    if (!(in >> cmd)) return p;
    if (cmd == "WAIT") {
        if (in >> a) return p;
        p.valid = true;
        p.wait = true;
        return p;
    }
    if (cmd == "MOVE") {
        if (!(in >> a >> b)) return p;
        if (in >> cmd) return p;
        int x = 0, y = 0;
        if (!parse_int_token(a, x) || !parse_int_token(b, y)) return p;
        if (x < 30 || x > 1890 || y < 30 || y > 970) return p;
        p.valid = true;
        p.is_move = true;
        p.x = x;
        p.y = y;
        return p;
    }
    if (cmd == "BUILD") {
        if (!(in >> a >> b)) return p;
        if (in >> cmd) return p;
        int id = -1;
        if (!parse_int_token(a, id) || id < 0 || id >= 24) return p;
        static const char* kinds[] = {
            "MINE", "TOWER", "BARRACKS-KNIGHT",
            "BARRACKS-ARCHER", "BARRACKS-GIANT"
        };
        bool ok = false;
        for (const char* k : kinds) {
            if (b == k) { ok = true; break; }
        }
        if (!ok) return p;
        p.valid = true;
        p.is_build = true;
        p.build_kind = b;
        p.build_id = id;
        return p;
    }
    return p;
}

struct TrainParse {
    bool valid = false;
    int count = 0;
    std::vector<int> ids;
};

TrainParse parse_train(const std::string& train) {
    TrainParse p;
    if (train.empty()) return p;
    if (train.find("  ") != std::string::npos) return p;
    if (train.front() == ' ' || train.back() == ' ') return p;
    std::istringstream in(train);
    std::string tok;
    if (!(in >> tok) || tok != "TRAIN") return p;
    while (in >> tok) {
        int id = -1;
        if (!parse_int_token(tok, id) || id < 0 || id >= 24) return p;
        p.ids.push_back(id);
        ++p.count;
    }
    std::set<int> uniq(p.ids.begin(), p.ids.end());
    if (uniq.size() != p.ids.size()) return p;
    p.valid = true;
    return p;
}

// ---------------------------------------------------------------------------
// Per-game metrics
// ---------------------------------------------------------------------------
struct Metrics {
    int games = 0;
    int wins = 0, draws = 0, losses = 0;
    double sum_score = 0.0;
    double sum_own_hp = 0.0, sum_enemy_hp = 0.0;
    double sum_turns = 0.0;
    int faulted_games = 0;
    int emp_faults = 0, emp_warnings = 0;
    int opp_faults = 0, opp_warnings = 0;
    int invalid_commands = 0;
    int duplicated_train_ids = 0;
    int wait_requests = 0;
    int total_move_requests = 0;
    int total_build_requests = 0;
    int mine_requests = 0;
    int tower_requests = 0;
    int kbar_requests = 0;
    int abar_requests = 0;
    int gbar_requests = 0;
    int other_action_requests = 0;
    int total_train_requests = 0;
    int late_train_requests = 0;
    long long exposed_turns = 0;
    long long late_exposed_turns = 0;
    int full_games = 0;
    int full_train_requests = 0;
    int full_late_train_requests = 0;
    double full_score_sum = 0.0;
    double sum_accepted_mines = 0.0;
    double sum_accepted_towers = 0.0;
    double sum_accepted_kbars = 0.0;
    double sum_accepted_knight_batches = 0.0;
    double sum_knights_trained = 0.0;
    double sum_peak_towers = 0.0;
    double sum_peak_mines = 0.0;
    double sum_peak_kbars = 0.0;
    double sum_unique_tower_sites = 0.0;
    double sum_unique_tower_request_sites = 0.0;
    double sum_unique_mine_sites = 0.0;
    double sum_unique_kbar_sites = 0.0;
    double sum_heavy_tower_turns = 0.0;
    double sum_low_income_turns = 0.0;
    double sum_income_turns = 0.0;
    double sum_tower_requests_per_site = 0.0;
    int peak_tower_min = 99, peak_tower_max = 0;
    std::map<int, int> peak_tower_hist;
    std::vector<double> first_mine_turn;
    std::vector<double> first_barracks_turn;
    std::vector<double> first_tower_turn;
    std::vector<double> first_train_turn;
    std::vector<int> turn_min_peak;
    int early_deaths = 0, late_deaths = 0;
    int owner_deaths = 0;

    void add_first(std::vector<double>& v, int turn1) {
        if (turn1 > 0) v.push_back(double(turn1));
    }
};

double gm(const Metrics& m, double sum) {
    return m.games > 0 ? sum / double(m.games) : 0.0;
}

struct GameOutcome {
    Game game;
    Metrics metrics;
    bool valid = false;
};

// Overload used by game runners: tracks per-game train counts correctly.
template <class EmpBot, class RefBot>
void play_emp_vs_ref(long long seed, int seat, const std::string& profile_name,
                     EmpBot& emp, RefBot& ref, Metrics& m) {
    royale::Profile prof = profile_name == "converged"
        ? royale::Profile{250, 25, 999}
        : royale::liveGold;
    Game g(seed, prof);
    bool emp_faulted = false;
    int first_mine = 0, first_bar = 0, first_tower = 0, first_train = 0;
    int game_train = 0, game_late_train = 0;
    std::set<int> unique_towers, unique_tower_req, unique_mines, unique_kbars;
    int peak_towers = 0, peak_mines = 0, peak_kbars = 0;
    int heavy = 0, low_income = 0;

    while (!g.done()) {
        std::array<Order, 2> orders;
        int foe = 1 - seat;
        orders[seat] = drive_emp(g, seat, emp);
        orders[foe] = drive_ref(g, foe, ref);
        int turn_before = g.turn;
        int turn1 = turn_before + 1;

        ParsedAction pa = parse_action(orders[seat].action);
        if (!pa.valid) ++m.invalid_commands;
        if (pa.valid && pa.wait) ++m.wait_requests;
        if (pa.is_move) ++m.total_move_requests;
        if (pa.is_build) {
            ++m.total_build_requests;
            if (pa.build_kind == "MINE") {
                ++m.mine_requests;
                if (!first_mine) first_mine = turn1;
            } else if (pa.build_kind == "TOWER") {
                ++m.tower_requests;
                unique_tower_req.insert(pa.build_id);
                if (!first_tower) first_tower = turn1;
            } else if (pa.build_kind == "BARRACKS-KNIGHT") {
                ++m.kbar_requests;
                if (!first_bar) first_bar = turn1;
            } else if (pa.build_kind == "BARRACKS-ARCHER") {
                ++m.abar_requests;
            } else if (pa.build_kind == "BARRACKS-GIANT") {
                ++m.gbar_requests;
            }
        }
        if (pa.valid && !pa.is_move && !pa.is_build && !pa.wait) {
            ++m.other_action_requests;
        }
        TrainParse tp = parse_train(orders[seat].train);
        if (!tp.valid) {
            ++m.invalid_commands;
        } else {
            if (tp.count > 0 && !first_train) first_train = turn1;
            game_train += tp.count;
            if (turn_before >= 180) game_late_train += tp.count;
        }

        g.step(orders);
        const auto& ee = g.events[seat];
        const auto& eo = g.events[1 - seat];
        if (g.fault[seat]) emp_faulted = true;
        m.emp_faults += g.fault[seat] ? 1 : 0;
        m.opp_faults += g.fault[1 - seat] ? 1 : 0;
        m.emp_warnings += int(ee.warnings.size());
        m.opp_warnings += int(eo.warnings.size());
        m.sum_accepted_mines += ee.build == 0 ? 1.0 : 0.0;
        m.sum_accepted_towers += ee.build == 1 ? 1.0 : 0.0;
        m.sum_accepted_kbars += ee.build == 2 ? 1.0 : 0.0;
        m.sum_accepted_knight_batches += double(ee.purchases[0]);
        m.sum_knights_trained += double(ee.purchases[0]) * 4.0;

        int towers = 0, mines = 0, kbars = 0, income = 0;
        for (const auto& s : g.sites) {
            if (s.side != seat) continue;
            if (s.kind == 1) {
                ++towers;
                unique_towers.insert(s.id);
                if (s.a >= 600) ++heavy;
            } else if (s.kind == 0) {
                ++mines;
                income += std::max(0, s.a);
                unique_mines.insert(s.id);
            } else if (s.kind == 2 && s.b == 0) {
                ++kbars;
                unique_kbars.insert(s.id);
            }
        }
        peak_towers = std::max(peak_towers, towers);
        peak_mines = std::max(peak_mines, mines);
        peak_kbars = std::max(peak_kbars, kbars);
        if (income < 6) ++low_income;
        m.sum_income_turns += double(std::max(0, income));
    }

    int own_hp = g.score(seat);
    int enemy_hp = g.score(1 - seat);
    double score = own_hp == enemy_hp ? 0.5 : (own_hp > enemy_hp ? 1.0 : 0.0);
    int turns = g.turn;

    m.games += 1;
    if (score == 1.0) ++m.wins;
    else if (score == 0.5) ++m.draws;
    else ++m.losses;
    m.sum_score += score;
    m.sum_own_hp += double(own_hp);
    m.sum_enemy_hp += double(enemy_hp);
    m.sum_turns += double(turns);
    m.total_train_requests += game_train;
    m.late_train_requests += game_late_train;
    if (turns == 250) {
        ++m.full_games;
        m.full_train_requests += game_train;
        m.full_late_train_requests += game_late_train;
        m.full_score_sum += score;
    }
    if (own_hp <= 0) {
        ++m.owner_deaths;
        if (turns <= 100) ++m.early_deaths;
        else ++m.late_deaths;
    }
    if (emp_faulted) ++m.faulted_games;
    m.exposed_turns += turns;
    m.late_exposed_turns += turns > 180 ? (turns - 180) : 0;
    m.first_mine_turn.push_back(first_mine ? double(first_mine) : 0.0);
    m.first_barracks_turn.push_back(first_bar ? double(first_bar) : 0.0);
    m.first_tower_turn.push_back(first_tower ? double(first_tower) : 0.0);
    m.first_train_turn.push_back(first_train ? double(first_train) : 0.0);
    m.sum_peak_towers += double(peak_towers);
    m.sum_peak_mines += double(peak_mines);
    m.sum_peak_kbars += double(peak_kbars);
    m.peak_tower_min = std::min(m.peak_tower_min, peak_towers);
    m.peak_tower_max = std::max(m.peak_tower_max, peak_towers);
    m.peak_tower_hist[peak_towers]++;
    m.sum_unique_tower_sites += double(unique_towers.size());
    m.sum_unique_tower_request_sites += double(unique_tower_req.size());
    m.sum_unique_mine_sites += double(unique_mines.size());
    m.sum_unique_kbar_sites += double(unique_kbars.size());
    m.sum_heavy_tower_turns += double(heavy);
    m.sum_low_income_turns += double(low_income);
}

double mean_positive(const std::vector<double>& v) {
    double s = 0.0;
    int n = 0;
    for (double x : v) {
        if (x > 0.0) { s += x; ++n; }
    }
    return n > 0 ? s / double(n) : 0.0;
}

double mean_positive_with_zero(const std::vector<double>& v) {
    // Mean over all games, treating missing as 0 (not reached).
    double s = 0.0;
    for (double x : v) s += x;
    return v.empty() ? 0.0 : s / double(v.size());
}

std::string fmt(double v) {
    std::ostringstream os;
    os << std::fixed << std::setprecision(4) << v;
    return os.str();
}

void write_metrics_json(std::ostream& os, const Metrics& m, int indent) {
    std::string pad(indent, ' ');
    std::string pad2(indent + 2, ' ');
    double denom = m.games > 0 ? double(m.games) : 1.0;
    double full_denom = m.full_games > 0 ? double(m.full_games) : 1.0;
    os << "{\n";
    os << pad2 << "\"n_games\": " << m.games << ",\n";
    os << pad2 << "\"score\": " << fmt(gm(m, m.sum_score)) << ",\n";
    os << pad2 << "\"wins\": " << m.wins << ", \"draws\": " << m.draws
       << ", \"losses\": " << m.losses << ",\n";
    os << pad2 << "\"mean_own_hp\": " << fmt(gm(m, m.sum_own_hp)) << ",\n";
    os << pad2 << "\"mean_enemy_hp\": " << fmt(gm(m, m.sum_enemy_hp)) << ",\n";
    os << pad2 << "\"mean_turns\": " << fmt(gm(m, m.sum_turns)) << ",\n";
    os << pad2 << "\"early_deaths\": " << m.early_deaths
       << ", \"late_deaths\": " << m.late_deaths
       << ", \"queen_deaths\": " << m.owner_deaths << ",\n";
    os << pad2 << "\"trains\": {\n";
    os << pad2 << "  \"total_requests\": " << m.total_train_requests << ",\n";
    os << pad2 << "  \"late_t181_requests\": " << m.late_train_requests << ",\n";
    os << pad2 << "  \"mean_per_game\": " << fmt(double(m.total_train_requests) / denom) << ",\n";
    os << pad2 << "  \"late_mean_per_game\": " << fmt(double(m.late_train_requests) / denom) << ",\n";
    os << pad2 << "  \"full_length_games\": " << m.full_games << ",\n";
    os << pad2 << "  \"full_length_mean\": " << fmt(double(m.full_train_requests) / full_denom) << ",\n";
    os << pad2 << "  \"full_length_late_mean\": " << fmt(double(m.full_late_train_requests) / full_denom) << ",\n";
    os << pad2 << "  \"full_length_score\": " << fmt(m.full_games ? m.full_score_sum / full_denom : 0.0) << ",\n";
    os << pad2 << "  \"exposed_turns\": " << m.exposed_turns << ",\n";
    os << pad2 << "  \"late_exposed_turns\": " << m.late_exposed_turns << ",\n";
    os << pad2 << "  \"requests_per_100_exposed_turns\": "
       << fmt(m.exposed_turns > 0 ? 100.0 * double(m.total_train_requests) / double(m.exposed_turns) : 0.0) << ",\n";
    os << pad2 << "  \"late_requests_per_100_exposed_turns\": "
       << fmt(m.exposed_turns > 0 ? 100.0 * double(m.late_train_requests) / double(m.exposed_turns) : 0.0) << ",\n";
    os << pad2 << "  \"late_requests_per_100_late_exposed_turns\": "
       << fmt(m.late_exposed_turns > 0 ? 100.0 * double(m.late_train_requests) / double(m.late_exposed_turns) : 0.0) << ",\n";
    os << pad2 << "  \"accepted_batches_mean\": " << fmt(gm(m, m.sum_accepted_knight_batches)) << ",\n";
    os << pad2 << "  \"accepted_knights_mean\": " << fmt(gm(m, m.sum_knights_trained)) << "\n";
    os << pad2 << "},\n";
    os << pad2 << "\"peak_towers\": {\"mean\": " << fmt(gm(m, m.sum_peak_towers))
       << ", \"min\": " << (m.peak_tower_min == 99 ? 0 : m.peak_tower_min)
       << ", \"max\": " << m.peak_tower_max << ", \"histogram\": {";
    bool first_hist = true;
    for (const auto& kv : m.peak_tower_hist) {
        if (!first_hist) os << ", ";
        first_hist = false;
        os << "\"" << kv.first << "\": " << kv.second;
    }
    os << "}},\n";
    os << pad2 << "\"heavy_tower_turns_mean\": " << fmt(gm(m, m.sum_heavy_tower_turns)) << ",\n";
    os << pad2 << "\"unique_tower_sites_mean\": " << fmt(gm(m, m.sum_unique_tower_sites)) << ",\n";
    os << pad2 << "\"unique_tower_request_sites_mean\": " << fmt(gm(m, m.sum_unique_tower_request_sites)) << ",\n";
    os << pad2 << "\"peak_knight_barracks_mean\": " << fmt(gm(m, m.sum_peak_kbars)) << ",\n";
    os << pad2 << "\"unique_knight_barracks_sites_mean\": " << fmt(gm(m, m.sum_unique_kbar_sites)) << ",\n";
    os << pad2 << "\"peak_mines_mean\": " << fmt(gm(m, m.sum_peak_mines)) << ",\n";
    os << pad2 << "\"unique_mine_sites_mean\": " << fmt(gm(m, m.sum_unique_mine_sites)) << ",\n";
    os << pad2 << "\"requests\": {\n";
    os << pad2 << "  \"move_mean\": " << fmt(double(m.total_move_requests) / denom) << ",\n";
    os << pad2 << "  \"wait_mean\": " << fmt(double(m.wait_requests) / denom) << ",\n";
    os << pad2 << "  \"mine_mean\": " << fmt(double(m.mine_requests) / denom) << ",\n";
    os << pad2 << "  \"tower_mean\": " << fmt(double(m.tower_requests) / denom) << ",\n";
    os << pad2 << "  \"barracks_knight_mean\": " << fmt(double(m.kbar_requests) / denom) << ",\n";
    os << pad2 << "  \"barracks_archer_mean\": " << fmt(double(m.abar_requests) / denom) << ",\n";
    os << pad2 << "  \"barracks_giant_mean\": " << fmt(double(m.gbar_requests) / denom) << ",\n";
    os << pad2 << "  \"total_build_mean\": " << fmt(double(m.total_build_requests) / denom) << ",\n";
    os << pad2 << "  \"accepted_mine_mean\": " << fmt(gm(m, m.sum_accepted_mines)) << ",\n";
    os << pad2 << "  \"accepted_tower_mean\": " << fmt(gm(m, m.sum_accepted_towers)) << ",\n";
    os << pad2 << "  \"accepted_barracks_knight_mean\": " << fmt(gm(m, m.sum_accepted_kbars)) << "\n";
    os << pad2 << "},\n";
    os << pad2 << "\"income\": {\"mean_turns\": " << fmt(gm(m, m.sum_income_turns))
       << ", \"low_below_6_turns_mean\": " << fmt(gm(m, m.sum_low_income_turns)) << "},\n";
    os << pad2 << "\"first_request_turns\": {\n";
    os << pad2 << "  \"mine_reached_mean\": " << fmt(mean_positive(m.first_mine_turn))
       << ", \"mine_all_games_mean\": " << fmt(mean_positive_with_zero(m.first_mine_turn)) << ",\n";
    os << pad2 << "  \"barracks_knight_reached_mean\": " << fmt(mean_positive(m.first_barracks_turn))
       << ", \"barracks_knight_all_games_mean\": " << fmt(mean_positive_with_zero(m.first_barracks_turn)) << ",\n";
    os << pad2 << "  \"tower_reached_mean\": " << fmt(mean_positive(m.first_tower_turn))
       << ", \"tower_all_games_mean\": " << fmt(mean_positive_with_zero(m.first_tower_turn)) << ",\n";
    os << pad2 << "  \"train_reached_mean\": " << fmt(mean_positive(m.first_train_turn))
       << ", \"train_all_games_mean\": " << fmt(mean_positive_with_zero(m.first_train_turn)) << "\n";
    os << pad2 << "},\n";
    os << pad2 << "\"hygiene\": {\"faults\": " << (m.emp_faults + m.opp_faults)
       << ", \"empress_faults\": " << m.emp_faults
       << ", \"empress_warnings\": " << m.emp_warnings
       << ", \"opponent_faults\": " << m.opp_faults
       << ", \"opponent_warnings\": " << m.opp_warnings
       << ", \"invalid_commands\": " << m.invalid_commands
       << ", \"wait_requests\": " << m.wait_requests
       << ", \"archer_requests\": " << m.abar_requests
       << ", \"giant_requests\": " << m.gbar_requests << "}\n";
    os << pad << "}";
}

// ---------------------------------------------------------------------------
// Unit tests
// ---------------------------------------------------------------------------
int g_unit_failures = 0;

void expect(bool cond, const std::string& msg) {
    if (!cond) {
        ++g_unit_failures;
        std::cerr << "UNIT FAIL: " << msg << "\n";
    } else {
        std::cout << "UNIT PASS: " << msg << "\n";
    }
}

cr010_v3::Site make_site(int id, double x, double y, int r, int gold, int cap,
                         int kind, int side, int a, int b) {
    cr010_v3::Site s;
    s.id = id;
    s.x = x;
    s.y = y;
    s.r = r;
    s.gold = gold;
    s.cap = cap;
    s.kind = kind;
    s.side = side;
    s.a = a;
    s.b = b;
    return s;
}

cr010_v3::View base_view(int turn, int gold, unsigned seat = 0) {
    cr010_v3::View v;
    v.turn = turn;
    v.remaining = 251 - turn;
    v.gold = gold;
    v.seat = int(seat);
    v.touched = -1;
    // Own and enemy queens mirrored.
    cr010_v3::Unit q;
    q.x = seat == 0 ? 200.0 : 1720.0;
    q.y = seat == 0 ? 200.0 : 800.0;
    q.side = 0; q.type = -1; q.hp = 100;
    v.units.push_back(q);
    cr010_v3::Unit eq;
    eq.x = seat == 0 ? 1720.0 : 200.0;
    eq.y = seat == 0 ? 800.0 : 200.0;
    eq.side = 1; eq.type = -1; eq.hp = 100;
    v.units.push_back(eq);
    return v;
}

void add_touch_site(cr010_v3::View& v, const cr010_v3::Site& s) {
    v.sites.push_back(s);
    double dist = std::hypot(s.x - 200.0, s.y - 200.0);
    if (dist < double(s.r) + 35.0) v.touched = s.id;
}

void run_synthetic_unit_tests() {
    using namespace cr010_v3;
    // 1. Busy-barracks filtering (Bug 1).
    {
        EmpressV3 bot;
        View v = base_view(20, 80);
        v.sites.push_back(make_site(3, 900, 400, 60, 0, 0, 2, 0, 3, 0));
        v.sites.push_back(make_site(4, 1200, 400, 60, 0, 0, 2, 0, 0, 0));
        v.sites.push_back(make_site(5, 1300, 600, 60, 0, 0, 2, 0, 0, 0));
        v.sites.push_back(make_site(6, 1000, 700, 60, 0, 0, 2, 0, 0, 1));
        v.sites.push_back(make_site(7, 1100, 700, 60, 0, 0, 2, 0, 0, 2));
        Decision d = bot.play(v);
        expect(d.train == "TRAIN 4" || d.train == "TRAIN 5",
               "bug1 busy barracks excluded; only one ready knight queued at 80 gold (" + d.train + ")");
        expect(d.train.find(" 3") == std::string::npos,
               "bug1 busy barracks site id 3 never appears in TRAIN");
        expect(d.train.find(" 6") == std::string::npos &&
               d.train.find(" 7") == std::string::npos,
               "0 archer/giant barracks never trained");
    }
    {
        EmpressV3 bot;
        View v = base_view(20, 160);
        v.sites.push_back(make_site(3, 900, 400, 60, 0, 0, 2, 0, 1, 0));
        v.sites.push_back(make_site(4, 1200, 400, 60, 0, 0, 2, 0, 0, 0));
        v.sites.push_back(make_site(5, 1300, 600, 60, 0, 0, 2, 0, 0, 0));
        Decision d = bot.play(v);
        TrainParse tp = parse_train(d.train);
        std::set<int> tr(tp.ids.begin(), tp.ids.end());
        expect(tp.valid && tp.count == 2 && tr == std::set<int>({4, 5}),
               "bug1 two ready barracks both queued at 160 gold, busy excluded (" + d.train + ")");
    }
    {
        EmpressV3 bot;
        View v = base_view(20, 200);
        v.sites.push_back(make_site(3, 900, 400, 60, 0, 0, 2, 0, 4, 0));
        v.sites.push_back(make_site(4, 1200, 400, 60, 0, 0, 2, 0, 0, 0));
        Decision d = bot.play(v);
        expect(d.train == "TRAIN 4",
               "bug1 only ready barracks trained even with surplus gold (" + d.train + ")");
    }

    // 2. Depleted neutral site eligibility (Bug 4).
    {
        EmpressV3 bot;
        View v = base_view(15, 0);
        add_touch_site(v, make_site(7, 292, 200, 60, 0, 2, -1, -1, 0, -1));
        v.sites.push_back(make_site(0, 600, 600, 60, 150, 3, 0, 0, 3, -1));
        v.sites.push_back(make_site(3, 900, 500, 60, 0, 0, 2, 0, 0, 0));
        Decision d = bot.play(v);
        expect(d.action == "BUILD 7 TOWER",
               "bug4 depleted gold==0 site still eligible for TOWER (" + d.action + ")");
    }
    {
        EmpressV3 bot;
        View v = base_view(10, 0);
        add_touch_site(v, make_site(8, 292, 200, 60, 0, 2, -1, -1, 0, -1));
        v.sites.push_back(make_site(0, 700, 600, 60, 150, 3, 0, 0, 3, -1));
        Decision d = bot.play(v);
        expect(d.action == "BUILD 8 BARRACKS-KNIGHT",
               "bug4 depleted gold==0 site still eligible for BARRACKS-KNIGHT (" + d.action + ")");
    }
    {
        EmpressV3 bot;
        View v = base_view(5, 100);
        add_touch_site(v, make_site(7, 292, 200, 60, 0, 2, -1, -1, 0, -1));
        v.sites.push_back(make_site(0, 700, 600, 60, 150, 3, 0, 0, 1, -1));
        Decision d = bot.play(v);
        expect(d.action.find("MINE") == std::string::npos ||
               d.action.find("BUILD 7 MINE") == std::string::npos,
               "bug4 depleted gold==0 site excluded from MINE (" + d.action + ")");
    }

    // 3. Income recovery ahead of routine tower repair (Bug 3).
    {
        EmpressV3 bot;
        View v = base_view(40, 0);
        add_touch_site(v, make_site(0, 292, 200, 60, 160, 3, 0, 0, 1, -1));
        v.sites.push_back(make_site(1, 1000, 700, 60, 0, 0, 1, 0, 250, -1));
        v.sites.push_back(make_site(2, 700, 400, 60, 0, 0, 2, 0, 0, 0));
        Decision d = bot.play(v);
        expect(d.action == "BUILD 0 MINE",
               "bug3 low income (<6) upgrades touched mine before distant tower repair (" + d.action + ")");
    }

    // 4. Kiting validity with nearby enemy knights.
    {
        EmpressV3 bot;
        View v = base_view(60, 0);
        v.sites.push_back(make_site(1, 600, 400, 60, 0, 0, 1, 0, 600, -1));
        for (int i = 0; i < 4; ++i) {
            Unit k;
            k.x = 320.0 + 20.0 * i;
            k.y = 230.0 + 15.0 * i;
            k.side = 1; k.type = 0; k.hp = 25;
            v.units.push_back(k);
        }
        Decision d = bot.play(v);
        ParsedAction pa = parse_action(d.action);
        expect(pa.valid && pa.is_move,
               "kiting returns a valid MOVE command (" + d.action + ")");
        TrainParse tp = parse_train(d.train);
        expect(tp.valid, "train formatting valid under kiting (" + d.train + ")");
    }
}

template <class Ref>
int run_smoke_games(const std::vector<long long>& seeds, bool both_profiles,
                    bool verbose) {
    int failures = 0;
    const std::vector<std::string> profiles = both_profiles
        ? std::vector<std::string>{"gold", "converged"}
        : std::vector<std::string>{"gold"};
    for (long long seed : seeds) {
        for (int seat = 0; seat < 2; ++seat) {
            for (const std::string& profile : profiles) {
                royale::Profile prof = profile == "converged"
                    ? royale::Profile{250, 25, 999}
                    : royale::liveGold;
                Game g(seed, prof);
                cr010_v3::EmpressV3 emp;
                Ref ref;
                bool bad = false;
                while (!g.done()) {
                    std::array<Order, 2> orders;
                    int foe = 1 - seat;
                    orders[seat] = drive_emp(g, seat, emp);
                    orders[foe] = drive_ref(g, foe, ref);
                    ParsedAction pa = parse_action(orders[seat].action);
                    TrainParse tp = parse_train(orders[seat].train);
                    if (!pa.valid || pa.wait || !tp.valid ||
                        pa.build_kind == "BARRACKS-ARCHER" ||
                        pa.build_kind == "BARRACKS-GIANT") {
                        bad = true;
                    }
                    g.step(orders);
                    const auto& ee = g.events[seat];
                    if (g.fault[0] || g.fault[1] || !ee.warnings.empty()) bad = true;
                }
                if (bad) ++failures;
                if (verbose) {
                    std::cout << "SMOKE seed=" << seed << " seat=" << seat
                              << " profile=" << profile << " turns=" << g.turn
                              << " hp=" << g.score(seat) << "/" << g.score(1 - seat)
                              << " status=" << (bad ? "FAIL" : "OK") << "\n";
                }
            }
        }
    }
    return failures;
}

void run_unit_tests(const std::string& seeds_path) {
    g_unit_failures = 0;
    std::ifstream sf(seeds_path);
    std::vector<long long> seeds;
    long long sd = 0;
    while (sf >> sd) seeds.push_back(sd);
    if (seeds.size() < 2) seeds = {188919497LL, 443557112LL};
    run_synthetic_unit_tests();
    int smoke_failures = run_smoke_games<D005>(
        {seeds[0], seeds[1]}, true, false);
    expect(smoke_failures == 0,
           "simulated smoke (2 seeds x 2 seats x 2 profiles vs CR-005): "
           "0 warnings, 0 faults, valid commands, 0 waits, 0 archer/giant");
    if (g_unit_failures != 0) {
        std::cerr << "UNIT TESTS FAILED: " << g_unit_failures << "\n";
        std::exit(1);
    }
    std::cout << "UNIT TESTS PASSED\n";
}

// ---------------------------------------------------------------------------
// Evaluation JSON
// ---------------------------------------------------------------------------
struct NamedMetrics {
    std::string engine;
    std::string opponent;
    std::string profile;
    Metrics m;
};

template <class EmpBot, class RefBot>
Metrics run_matrix_vs(const std::vector<long long>& seeds,
                      const std::string& profile) {
    Metrics total;
    for (long long seed : seeds) {
        for (int seat = 0; seat < 2; ++seat) {
            EmpBot emp;
            RefBot ref;
            Metrics one;
            play_emp_vs_ref(seed, seat, profile, emp, ref, one);
            // play_emp_vs_ref increments metrics already; merge into total.
            total.games += one.games;
            total.wins += one.wins;
            total.draws += one.draws;
            total.losses += one.losses;
            total.sum_score += one.sum_score;
            total.sum_own_hp += one.sum_own_hp;
            total.sum_enemy_hp += one.sum_enemy_hp;
            total.sum_turns += one.sum_turns;
            total.early_deaths += one.early_deaths;
            total.late_deaths += one.late_deaths;
            total.owner_deaths += one.owner_deaths;
            total.faulted_games += one.faulted_games;
            total.emp_faults += one.emp_faults;
            total.emp_warnings += one.emp_warnings;
            total.opp_faults += one.opp_faults;
            total.opp_warnings += one.opp_warnings;
            total.invalid_commands += one.invalid_commands;
            total.wait_requests += one.wait_requests;
            total.total_move_requests += one.total_move_requests;
            total.total_build_requests += one.total_build_requests;
            total.mine_requests += one.mine_requests;
            total.tower_requests += one.tower_requests;
            total.kbar_requests += one.kbar_requests;
            total.abar_requests += one.abar_requests;
            total.gbar_requests += one.gbar_requests;
            total.other_action_requests += one.other_action_requests;
            total.total_train_requests += one.total_train_requests;
            total.late_train_requests += one.late_train_requests;
            total.exposed_turns += one.exposed_turns;
            total.late_exposed_turns += one.late_exposed_turns;
            total.full_games += one.full_games;
            total.full_train_requests += one.full_train_requests;
            total.full_late_train_requests += one.full_late_train_requests;
            total.full_score_sum += one.full_score_sum;
            total.sum_accepted_mines += one.sum_accepted_mines;
            total.sum_accepted_towers += one.sum_accepted_towers;
            total.sum_accepted_kbars += one.sum_accepted_kbars;
            total.sum_accepted_knight_batches += one.sum_accepted_knight_batches;
            total.sum_knights_trained += one.sum_knights_trained;
            total.sum_peak_towers += one.sum_peak_towers;
            total.sum_peak_mines += one.sum_peak_mines;
            total.sum_peak_kbars += one.sum_peak_kbars;
            total.sum_unique_tower_sites += one.sum_unique_tower_sites;
            total.sum_unique_tower_request_sites += one.sum_unique_tower_request_sites;
            total.sum_unique_mine_sites += one.sum_unique_mine_sites;
            total.sum_unique_kbar_sites += one.sum_unique_kbar_sites;
            total.sum_heavy_tower_turns += one.sum_heavy_tower_turns;
            total.sum_low_income_turns += one.sum_low_income_turns;
            total.sum_income_turns += one.sum_income_turns;
            total.peak_tower_min = std::min(total.peak_tower_min, one.peak_tower_min);
            total.peak_tower_max = std::max(total.peak_tower_max, one.peak_tower_max);
            for (const auto& kv : one.peak_tower_hist) {
                total.peak_tower_hist[kv.first] += kv.second;
            }
            total.first_mine_turn.insert(total.first_mine_turn.end(),
                one.first_mine_turn.begin(), one.first_mine_turn.end());
            total.first_barracks_turn.insert(total.first_barracks_turn.end(),
                one.first_barracks_turn.begin(), one.first_barracks_turn.end());
            total.first_tower_turn.insert(total.first_tower_turn.end(),
                one.first_tower_turn.begin(), one.first_tower_turn.end());
            total.first_train_turn.insert(total.first_train_turn.end(),
                one.first_train_turn.begin(), one.first_train_turn.end());
        }
    }
    return total;
}

std::vector<long long> load_seeds(const std::string& path) {
    std::ifstream in(path);
    if (!in) {
        throw std::runtime_error("cannot open seeds file: " + path);
    }
    std::vector<long long> seeds;
    long long s = 0;
    while (in >> s) seeds.push_back(s);
    return seeds;
}

void write_evaluation_json(const std::string& path,
                           const std::vector<long long>& seeds) {
    std::vector<NamedMetrics> results;
    auto add = [&](const std::string& engine, const std::string& opp,
                   const std::string& profile, Metrics&& m) {
        results.push_back({engine, opp, profile, std::move(m)});
    };
    for (const char* profile_c : {"gold", "converged"}) {
        std::string profile(profile_c);
        add("empress_v3", "cr005", profile,
            run_matrix_vs<cr010_v3::EmpressV3, D005>(seeds, profile));
        add("empress_v2", "cr005", profile,
            run_matrix_vs<cr010_v2::EmpressV2, D005>(seeds, profile));
    }
    for (const char* profile_c : {"gold", "converged"}) {
        std::string profile(profile_c);
        add("empress_v3", "cr007", profile,
            run_matrix_vs<cr010_v3::EmpressV3, D007>(seeds, profile));
        add("empress_v3", "cr008", profile,
            run_matrix_vs<cr010_v3::EmpressV3, D008>(seeds, profile));
        add("empress_v3", "cr009", profile,
            run_matrix_vs<cr010_v3::EmpressV3, D009>(seeds, profile));
    }

    std::ostringstream os;
    os << "{\n";
    os << "  \"schema\": \"cr010-wave3-empress-v3-qualification-v1\",\n";
    os << "  \"seeds_count\": " << seeds.size() << ",\n";
    os << "  \"profiles\": [\"gold\", \"converged\"],\n";
    os << "  \"live_boss_reference\": {\n";
    os << "    \"sample_games\": 8,\n";
    os << "    \"total_train_requests_mean\": 14.25,\n";
    os << "    \"late_t181_train_requests_mean\": 3.25,\n";
    os << "    \"peak_towers_mean\": 5.62,\n";
    os << "    \"unique_tower_sites_mean\": 8.0,\n";
    os << "    \"heavy_tower_turns_mean\": 285.0,\n";
    os << "    \"first_mine_turn_mean\": 1.0,\n";
    os << "    \"first_barracks_knight_turn_median\": 10.5,\n";
    os << "    \"first_train_turn_median\": 11.5,\n";
    os << "    \"first_tower_turn_median\": 15.5,\n";
    os << "    \"barracks_archer_requests\": 0,\n";
    os << "    \"barracks_giant_requests\": 0,\n";
    os << "    \"wait_requests\": 0\n";
    os << "  },\n";
    os << "  \"results\": [\n";
    for (size_t i = 0; i < results.size(); ++i) {
        const auto& r = results[i];
        os << "    {\n";
        os << "      \"engine\": \"" << r.engine << "\",\n";
        os << "      \"opponent\": \"" << r.opponent << "\",\n";
        os << "      \"profile\": \"" << r.profile << "\",\n";
        os << "      \"metrics\": ";
        write_metrics_json(os, r.m, 6);
        os << "\n    }" << (i + 1 < results.size() ? "," : "") << "\n";
    }
    os << "  ]\n";
    os << "}\n";

    if (path.empty()) {
        std::cout << os.str();
    } else {
        std::ofstream out(path);
        if (!out) throw std::runtime_error("cannot write output: " + path);
        out << os.str();
    }
}

}  // namespace

int main(int argc, char** argv) {
    std::string mode;
    std::string seeds_path = "products/code_royale/experiments/cr009/dev.seeds";
    std::string out_path;
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--unit-test" || arg == "--smoke" || arg == "--evaluate") {
            mode = arg;
        } else if (arg == "--seeds" && i + 1 < argc) {
            seeds_path = argv[++i];
        } else if (arg == "--out" && i + 1 < argc) {
            out_path = argv[++i];
        } else {
            std::cerr << "unknown argument: " << arg << "\n";
            return 2;
        }
    }
    try {
        if (mode == "--unit-test") {
            run_unit_tests(seeds_path);
            return 0;
        }
        if (mode == "--smoke") {
            auto seeds = load_seeds(seeds_path);
            if (seeds.size() < 2) seeds = {188919497LL, 443557112LL};
            std::vector<long long> pick = {seeds[0], seeds[1]};
            int failures = 0;
            failures += run_smoke_games<D005>(pick, true, true);
            failures += run_smoke_games<D007>(pick, true, false);
            failures += run_smoke_games<D008>(pick, true, false);
            failures += run_smoke_games<D009>(pick, true, false);
            if (failures != 0) {
                std::cerr << "SMOKE FAILURES: " << failures << "\n";
                return 1;
            }
            std::cout << "SMOKE PASSED\n";
            return 0;
        }
        if (mode == "--evaluate") {
            auto seeds = load_seeds(seeds_path);
            if (seeds.empty()) {
                std::cerr << "no seeds\n";
                return 2;
            }
            write_evaluation_json(out_path, seeds);
            return 0;
        }
    } catch (const std::exception& exc) {
        std::cerr << "qualify_empress: " << exc.what() << "\n";
        return 2;
    }
    std::cerr << "usage: qualify_empress (--unit-test|--smoke|--evaluate) "
                 "[--seeds FILE] [--out FILE]\n";
    return 2;
}
