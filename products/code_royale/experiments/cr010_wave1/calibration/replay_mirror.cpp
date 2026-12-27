// CR-010 Wave 1 retrospective replay mirror.
//
// Reads a compact extraction of recorded Gold screen games (produced by
// calibrate.py from a private runs directory) and evaluates four fixed bots:
//   CR-005 (42109365), CR-007, CR-008, CR-009.
//
// Two views are produced:
//   1. Open-loop physics/maintenance replay: both seats follow recorded
//      commands. This measures simulator fidelity and how long the recorded
//      policy's suggestions stay aligned with its own recorded commands.
//   2. Open-loop opponent mirror: the opponent seat replays recorded commands
//      while the evaluated policy chooses its own actions against the simulated
//      observations. This measures how well paired candidate-vs-baseline deltas
//      match the recorded live deltas.
//
// The output contains only aggregate numbers. No raw frames, command streams,
// paths, game IDs or seeds leave this program.

#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

#ifndef CR010_SIM_HEADER
#define CR010_SIM_HEADER "../../cr008/sim.hpp"
#endif
#include CR010_SIM_HEADER

#define LOCAL_ARENA
#define strategy cr005_bot
#include "../../../releases/42109365.cpp"
#undef strategy
#define strategy cr007_bot
#include "../../cr007/candidate.cpp"
#undef strategy
#define strategy cr008_bot
#include "../../cr008/candidate.cpp"
#undef strategy
#define strategy cr009_bot
#include "../../cr009/candidate.cpp"
#undef strategy

namespace {

using royale::Game;
using royale::Order;

struct Cr005Driver : cr005_bot::Player {
    using S = cr005_bot::Site;
    using U = cr005_bot::Unit;
};
struct Cr007Driver : cr007_bot::Player {
    using S = cr007_bot::Site;
    using U = cr007_bot::Unit;
};
struct Cr008Driver : cr008_bot::Player {
    using S = cr008_bot::Site;
    using U = cr008_bot::Unit;
};
struct Cr009Driver : cr009_bot::Player {
    using S = cr009_bot::Site;
    using U = cr009_bot::Unit;
};

template <class T>
Order drive(const Game& g, int p, T& player) {
    std::vector<typename T::S> sites;
    std::vector<typename T::U> units;
    g.observe(
        p,
        [&](const auto& s) {
            sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap, s.kind, s.side, s.a, s.b});
        },
        [&](const auto& u) {
            units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
        });
    auto [action, train] = player.play(sites, units, g.gold[p], g.touched(p));
    return {action, train};
}

struct Command {
    std::string action = "WAIT";
    std::string train = "TRAIN";
};

Order as_order(const Command& c) {
    return {c.action, c.train};
}

struct Record {
    int screen = 0;
    int pair = 0;
    int seed = 0;
    int seat = 0;
    int live_version = 5;
    int live_own = 0;
    int live_enemy = 0;
    int live_turns = 0;
    int live_late_train = 0;
    std::vector<std::array<Command, 2>> commands;
};

struct Outcome {
    int own = 0;
    int enemy = 0;
    int turns = 0;
    int late_train = 0;
    int warnings = 0;
    int faults = 0;
    double score = 0.0;
};

struct PairDelta {
    int live_own = 0;
    int live_enemy = 0;
    int live_late = 0;
    double live_score = 0.0;
    int sim_own = 0;
    int sim_enemy = 0;
    int sim_late = 0;
    double sim_score = 0.0;
};

std::string trim(std::string s) {
    auto not_space = [](unsigned char c) { return !std::isspace(c); };
    s.erase(s.begin(), std::find_if(s.begin(), s.end(), not_space));
    s.erase(std::find_if(s.rbegin(), s.rend(), not_space).base(), s.end());
    return s;
}

bool read_records(const std::string& path, std::vector<Record>& records, std::string& error) {
    std::ifstream file;
    std::istream* in = &std::cin;
    if (path != "-") {
        file.open(path);
        if (!file) {
            error = "cannot open input";
            return false;
        }
        in = &file;
    }
    std::string tag;
    while (*in >> tag) {
        if (tag != "GAME") {
            error = "expected GAME record";
            return false;
        }
        Record r;
        if (!(*in >> r.screen >> r.pair >> r.seed >> r.seat >> r.live_version >>
              r.live_own >> r.live_enemy >> r.live_turns >> r.live_late_train)) {
            error = "truncated GAME header";
            return false;
        }
        if (r.seat < 0 || r.seat > 1 || r.live_turns < 0 || r.live_turns > 250) {
            error = "invalid GAME header";
            return false;
        }
        in->ignore(std::numeric_limits<std::streamsize>::max(), '\n');
        r.commands.resize(static_cast<size_t>(r.live_turns));
        for (int t = 0; t < r.live_turns; ++t) {
            for (int s = 0; s < 2; ++s) {
                std::string action, train;
                if (!std::getline(*in, action) || !std::getline(*in, train)) {
                    error = "truncated command stream";
                    return false;
                }
                r.commands[static_cast<size_t>(t)][static_cast<size_t>(s)] = {trim(action), trim(train)};
            }
        }
        records.push_back(std::move(r));
    }
    if (records.empty()) {
        error = "no GAME records";
        return false;
    }
    return true;
}

int sign_of(double v) {
    return (v > 0.0) - (v < 0.0);
}

double game_score(int own, int enemy) {
    return own == enemy ? 0.5 : (own > enemy ? 1.0 : 0.0);
}

double median(std::vector<int> values) {
    if (values.empty()) return 0.0;
    std::sort(values.begin(), values.end());
    const size_t n = values.size();
    if (n % 2) return static_cast<double>(values[n / 2]);
    return 0.5 * (static_cast<double>(values[n / 2 - 1]) + static_cast<double>(values[n / 2]));
}

std::optional<double> pearson(const std::vector<double>& x, const std::vector<double>& y) {
    if (x.size() != y.size() || x.size() < 2) return std::nullopt;
    const double n = static_cast<double>(x.size());
    double mx = 0, my = 0;
    for (size_t i = 0; i < x.size(); ++i) {
        mx += x[i];
        my += y[i];
    }
    mx /= n;
    my /= n;
    double cov = 0, vx = 0, vy = 0;
    for (size_t i = 0; i < x.size(); ++i) {
        const double dx = x[i] - mx, dy = y[i] - my;
        cov += dx * dy;
        vx += dx * dx;
        vy += dy * dy;
    }
    if (vx <= 1e-12 || vy <= 1e-12) return std::nullopt;
    return std::clamp(cov / std::sqrt(vx * vy), -1.0, 1.0);
}

struct MetricAgreement {
    size_t n = 0;
    std::vector<double> sim;
    std::vector<double> live;
    void add(double s, double l) {
        ++n;
        sim.push_back(s);
        live.push_back(l);
    }
    double sim_mean() const {
        if (sim.empty()) return 0.0;
        double total = 0;
        for (double v : sim) total += v;
        return total / static_cast<double>(sim.size());
    }
    double live_mean() const {
        if (live.empty()) return 0.0;
        double total = 0;
        for (double v : live) total += v;
        return total / static_cast<double>(live.size());
    }
    size_t agree() const {
        size_t count = 0;
        for (size_t i = 0; i < sim.size(); ++i)
            if (sign_of(sim[i]) == sign_of(live[i])) ++count;
        return count;
    }
    std::optional<double> corr() const { return pearson(sim, live); }
};

struct Fidelity {
    int n = 0;
    int abs_own_error = 0;
    int abs_enemy_error = 0;
    int exact_hp = 0;
    int exact_duration = 0;
    int wdl_agreement = 0;
    int late_sim = 0;
    int late_live = 0;
    int late_abs_error = 0;
    MetricAgreement own_values;
    MetricAgreement enemy_values;
    MetricAgreement late_values;
    MetricAgreement turns_values;
};

void add_fidelity(Fidelity& f, const Record& r, const Outcome& o) {
    ++f.n;
    const int live_own = r.live_own;
    const int live_enemy = r.live_enemy;
    f.abs_own_error += std::abs(o.own - live_own);
    f.abs_enemy_error += std::abs(o.enemy - live_enemy);
    if (o.own == live_own && o.enemy == live_enemy) ++f.exact_hp;
    if (o.turns == r.live_turns && (o.turns == 250 || o.own <= 0 || o.enemy <= 0))
        ++f.exact_duration;
    if (sign_of(o.own - o.enemy) == sign_of(live_own - live_enemy)) ++f.wdl_agreement;
    f.late_sim += o.late_train;
    f.late_live += r.live_late_train;
    f.late_abs_error += std::abs(o.late_train - r.live_late_train);
    f.own_values.add(o.own, live_own);
    f.enemy_values.add(o.enemy, live_enemy);
    f.late_values.add(o.late_train, r.live_late_train);
    f.turns_values.add(o.turns, r.live_turns);
}

struct SimSummary {
    size_t n = 0;
    double score_sum = 0.0;
    double own_sum = 0.0;
    double enemy_sum = 0.0;
    double late_sum = 0.0;
    double turns_sum = 0.0;
    int warnings = 0;
    int faults = 0;
    void add(const Outcome& o) {
        ++n;
        score_sum += o.score;
        own_sum += o.own;
        enemy_sum += o.enemy;
        late_sum += o.late_train;
        turns_sum += o.turns;
        warnings += o.warnings;
        faults += o.faults;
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

template <class Driver>
Outcome run_policy(const Record& r, Driver& driver) {
    Game g(r.seed, royale::liveGold);
    Outcome out;
    for (int t = 0; t < r.live_turns && !g.done(); ++t) {
        std::array<Order, 2> cmd;
        cmd[static_cast<size_t>(r.seat)] = drive(g, r.seat, driver);
        cmd[static_cast<size_t>(1 - r.seat)] =
            as_order(r.commands[static_cast<size_t>(t)][static_cast<size_t>(1 - r.seat)]);
        if (t >= 180) out.late_train += count_train_requests(cmd[static_cast<size_t>(r.seat)].train);
        g.step(cmd);
        out.warnings += static_cast<int>(g.events[r.seat].warnings.size());
        out.warnings += static_cast<int>(g.events[1 - r.seat].warnings.size());
        if (g.fault[0]) ++out.faults;
        if (g.fault[1]) ++out.faults;
    }
    out.turns = g.turn;
    out.own = g.score(r.seat);
    out.enemy = g.score(1 - r.seat);
    out.score = game_score(out.own, out.enemy);
    return out;
}

Outcome mirror_one(const Record& r, int policy) {
    switch (policy) {
        case 0: {
            Cr005Driver bot;
            return run_policy(r, bot);
        }
        case 1: {
            Cr007Driver bot;
            return run_policy(r, bot);
        }
        case 2: {
            Cr008Driver bot;
            return run_policy(r, bot);
        }
        default: {
            Cr009Driver bot;
            return run_policy(r, bot);
        }
    }
}

struct PhysicsSummary {
    size_t games = 0;
    int summed_abs_hp_error = 0;
    int exact_hp_pairs = 0;
    int exact_duration = 0;
    int wdl_agreement = 0;
    int mismatches = 0;
    int decisions = 0;
    int warnings = 0;
    int faults = 0;
    std::vector<int> prefixes;
};

PhysicsSummary run_physics(const std::vector<Record>& records) {
    PhysicsSummary summary;
    for (const auto& r : records) {
        Game sim(r.seed, royale::liveGold);
        Cr005Driver cr005;
        Cr007Driver cr007;
        Cr008Driver cr008;
        Cr009Driver cr009;
        int first_mismatch = 0;
        int mismatches = 0;
        int decisions = 0;
        for (int t = 0; t < r.live_turns && !sim.done(); ++t) {
            Order predicted;
            switch (r.live_version) {
                case 5: predicted = drive(sim, r.seat, cr005); break;
                case 7: predicted = drive(sim, r.seat, cr007); break;
                case 8: predicted = drive(sim, r.seat, cr008); break;
                default: predicted = drive(sim, r.seat, cr009); break;
            }
            ++decisions;
            const Command& got = r.commands[static_cast<size_t>(t)][static_cast<size_t>(r.seat)];
            if (predicted.action != got.action || predicted.train != got.train) {
                if (!first_mismatch) first_mismatch = t + 1;
                ++mismatches;
            }
            std::array<Order, 2> cmd{as_order(r.commands[static_cast<size_t>(t)][0]),
                                     as_order(r.commands[static_cast<size_t>(t)][1])};
            sim.step(cmd);
            summary.warnings += static_cast<int>(sim.events[0].warnings.size());
            summary.warnings += static_cast<int>(sim.events[1].warnings.size());
            if (sim.fault[0]) ++summary.faults;
            if (sim.fault[1]) ++summary.faults;
        }
        const int own = sim.score(r.seat);
        const int enemy = sim.score(1 - r.seat);
        ++summary.games;
        summary.summed_abs_hp_error += std::abs(own - r.live_own) + std::abs(enemy - r.live_enemy);
        if (own == r.live_own && enemy == r.live_enemy) ++summary.exact_hp_pairs;
        if (sim.turn == r.live_turns && (sim.turn == 250 || own <= 0 || enemy <= 0))
            ++summary.exact_duration;
        if (sign_of(own - enemy) == sign_of(r.live_own - r.live_enemy)) ++summary.wdl_agreement;
        summary.mismatches += mismatches;
        summary.decisions += decisions;
        summary.prefixes.push_back(first_mismatch ? first_mismatch - 1 : sim.turn);
    }
    return summary;
}

std::string num(double value, int precision = 6) {
    if (!std::isfinite(value)) return "null";
    std::ostringstream out;
    out << std::setprecision(precision) << value;
    return out.str();
}

std::string num_opt(const std::optional<double>& value) {
    return value ? num(*value) : "null";
}

void write_metric(std::ostream& out, const MetricAgreement& m, const std::string& indent,
                  bool directional = true) {
    out << indent << "\"n\": " << m.n << ",\n";
    out << indent << "\"sim_mean\": " << num(m.sim_mean()) << ",\n";
    out << indent << "\"live_mean\": " << num(m.live_mean()) << ",\n";
    out << indent << "\"pearson\": " << num_opt(m.corr());
    if (directional) {
        out << ",\n";
        out << indent << "\"directional_agreement\": " << m.agree() << ",\n";
        out << indent << "\"directional_agreement_rate\": "
            << num(m.n ? static_cast<double>(m.agree()) / static_cast<double>(m.n) : 0.0);
    }
    out << "\n";
}

void write_fidelity(std::ostream& out, const Fidelity& f, const std::string& indent) {
    out << indent << "\"n_live_games\": " << f.n << ",\n";
    const int total_error = f.abs_own_error + f.abs_enemy_error;
    out << indent << "\"summed_abs_hp_error\": " << total_error << ",\n";
    out << indent << "\"abs_own_hp_error\": " << f.abs_own_error << ",\n";
    out << indent << "\"abs_enemy_hp_error\": " << f.abs_enemy_error << ",\n";
    out << indent << "\"exact_hp_pairs\": " << f.exact_hp << ",\n";
    out << indent << "\"exact_duration\": " << f.exact_duration << ",\n";
    out << indent << "\"wdl_agreement\": " << f.wdl_agreement << ",\n";
    out << indent << "\"late_train_sim_total\": " << f.late_sim << ",\n";
    out << indent << "\"late_train_live_total\": " << f.late_live << ",\n";
    out << indent << "\"late_train_abs_error\": " << f.late_abs_error << ",\n";
    out << indent << "\"own_hp\": {\n";
    write_metric(out, f.own_values, indent + "  ", false);
    out << indent << "},\n";
    out << indent << "\"enemy_hp\": {\n";
    write_metric(out, f.enemy_values, indent + "  ", false);
    out << indent << "},\n";
    out << indent << "\"late_train\": {\n";
    write_metric(out, f.late_values, indent + "  ", false);
    out << indent << "},\n";
    out << indent << "\"turns\": {\n";
    write_metric(out, f.turns_values, indent + "  ", false);
    out << indent << "}\n";
}

void write_sim_summary(std::ostream& out, const SimSummary& s, const std::string& indent) {
    out << indent << "\"n\": " << s.n << ",\n";
    out << indent << "\"mean_score\": "
        << num(s.n ? s.score_sum / static_cast<double>(s.n) : 0.0) << ",\n";
    out << indent << "\"mean_own_hp\": "
        << num(s.n ? s.own_sum / static_cast<double>(s.n) : 0.0) << ",\n";
    out << indent << "\"mean_enemy_hp\": "
        << num(s.n ? s.enemy_sum / static_cast<double>(s.n) : 0.0) << ",\n";
    out << indent << "\"mean_late_train\": "
        << num(s.n ? s.late_sum / static_cast<double>(s.n) : 0.0) << ",\n";
    out << indent << "\"mean_turns\": "
        << num(s.n ? s.turns_sum / static_cast<double>(s.n) : 0.0) << ",\n";
    out << indent << "\"warnings\": " << s.warnings << ",\n";
    out << indent << "\"faults\": " << s.faults << "\n";
}

struct DeltaGroup {
    MetricAgreement own_hp_delta;
    MetricAgreement enemy_hp_delta;
    MetricAgreement late_train_delta;
    MetricAgreement score_delta;
    int flip_exact = 0;
    int improved_live = 0;
    int worsened_live = 0;
    int unchanged_live = 0;
    void add(const PairDelta& d) {
        own_hp_delta.add(d.sim_own, d.live_own);
        enemy_hp_delta.add(d.sim_enemy, d.live_enemy);
        late_train_delta.add(d.sim_late, d.live_late);
        score_delta.add(d.sim_score, d.live_score);
        if (sign_of(d.sim_score) == sign_of(d.live_score)) ++flip_exact;
        const int live_flip = sign_of(d.live_score);
        if (live_flip > 0) ++improved_live;
        else if (live_flip < 0) ++worsened_live;
        else ++unchanged_live;
    }
};

void write_delta_group(std::ostream& out, const DeltaGroup& g, const std::string& indent) {
    out << indent << "\"n_pairs\": " << g.own_hp_delta.n << ",\n";
    out << indent << "\"win_loss_flip\": {\n";
    out << indent << "  \"n\": " << g.own_hp_delta.n << ",\n";
    out << indent << "  \"sim_mean\": " << num(g.score_delta.sim_mean()) << ",\n";
    out << indent << "  \"live_mean\": " << num(g.score_delta.live_mean()) << ",\n";
    out << indent << "  \"pearson\": " << num_opt(g.score_delta.corr()) << ",\n";
    out << indent << "  \"directional_agreement\": " << g.flip_exact << ",\n";
    out << indent << "  \"directional_agreement_rate\": "
        << num(g.own_hp_delta.n ? static_cast<double>(g.flip_exact) / static_cast<double>(g.own_hp_delta.n) : 0.0)
        << ",\n";
    out << indent << "  \"live_improved\": " << g.improved_live << ",\n";
    out << indent << "  \"live_unchanged\": " << g.unchanged_live << ",\n";
    out << indent << "  \"live_worsened\": " << g.worsened_live << "\n";
    out << indent << "},\n";
    out << indent << "\"own_hp_delta\": {\n";
    write_metric(out, g.own_hp_delta, indent + "  ");
    out << indent << "},\n";
    out << indent << "\"enemy_hp_delta\": {\n";
    write_metric(out, g.enemy_hp_delta, indent + "  ");
    out << indent << "},\n";
    out << indent << "\"late_train_delta\": {\n";
    write_metric(out, g.late_train_delta, indent + "  ");
    out << indent << "}\n";
}

}  // namespace

int main(int argc, char** argv) {
    std::string input = "-";
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--input" && i + 1 < argc) {
            input = argv[++i];
        } else if (arg == "--help") {
            std::cout << "usage: replay_mirror [--input <extracted-games>]\n";
            return 0;
        } else {
            std::cerr << "unknown or incomplete argument: " << arg << "\n";
            return 2;
        }
    }

    std::vector<Record> records;
    std::string error;
    if (!read_records(input, records, error)) {
        std::cerr << "replay_mirror: " << error << "\n";
        return 2;
    }

    const std::array<std::string, 4> names{"cr005", "cr007", "cr008", "cr009"};
    const std::array<int, 4> live_versions{5, 7, 8, -1};  // CR-009 was never live.

    // Mirror runs: 4 policies x every recorded live game.
    std::vector<std::array<Outcome, 4>> mirrored(records.size());
    std::array<Fidelity, 4> fidelity;
    std::array<SimSummary, 4> summaries;
    for (size_t i = 0; i < records.size(); ++i) {
        for (int p = 0; p < 4; ++p) {
            Outcome o = mirror_one(records[i], p);
            mirrored[i][static_cast<size_t>(p)] = o;
            summaries[static_cast<size_t>(p)].add(o);
            if (records[i].live_version == live_versions[static_cast<size_t>(p)])
                add_fidelity(fidelity[static_cast<size_t>(p)], records[i], o);
        }
    }

    PhysicsSummary physics = run_physics(records);

    // Pair records by (screen, pair). Baseline record is live_version 5 and
    // candidate record is live_version == screen.
    struct PairRefs {
        const Record* base = nullptr;
        const Record* cand = nullptr;
        int base_index = -1;
        int cand_index = -1;
    };
    std::vector<PairRefs> pairs;
    for (size_t i = 0; i < records.size(); ++i) {
        auto it = std::find_if(pairs.begin(), pairs.end(), [&](const PairRefs& p) {
            return p.base && p.base->screen == records[i].screen && p.base->pair == records[i].pair;
        });
        if (it == pairs.end()) {
            pairs.push_back({});
            it = pairs.end() - 1;
        }
        if (records[i].live_version == 5) {
            it->base = &records[i];
            it->base_index = static_cast<int>(i);
        } else {
            it->cand = &records[i];
            it->cand_index = static_cast<int>(i);
        }
    }
    std::vector<PairRefs> complete;
    for (const auto& p : pairs) {
        if (p.base && p.cand) complete.push_back(p);
    }

    std::array<DeltaGroup, 4> by_policy;
    DeltaGroup screen7_candidate;
    DeltaGroup screen8_candidate;
    DeltaGroup pooled_candidate;
    DeltaGroup cr009_screen_proxy;
    for (const auto& p : complete) {
        const Record& base_rec = *p.base;
        const Record& cand_rec = *p.cand;
        // Live paired delta uses the same mapping as the published paired report:
        // live side scores are ordered [seat 0, seat 1], while record live_own/live_enemy
        // were already mapped by the record's seat.
        const int live_own = cand_rec.live_own - base_rec.live_own;
        const int live_enemy = cand_rec.live_enemy - base_rec.live_enemy;
        const int live_late = cand_rec.live_late_train - base_rec.live_late_train;
        const double live_score = game_score(cand_rec.live_own, cand_rec.live_enemy) -
                                  game_score(base_rec.live_own, base_rec.live_enemy);

        const int cand_policy = cand_rec.live_version == 7 ? 1 : 2;
        const Outcome& base_sim = mirrored[static_cast<size_t>(p.base_index)][0];  // CR-005 baseline
        for (int pol = 0; pol < 4; ++pol) {
            const Outcome& cand_sim = mirrored[static_cast<size_t>(p.cand_index)][static_cast<size_t>(pol)];
            PairDelta d{live_own,
                        live_enemy,
                        live_late,
                        live_score,
                        cand_sim.own - base_sim.own,
                        cand_sim.enemy - base_sim.enemy,
                        cand_sim.late_train - base_sim.late_train,
                        cand_sim.score - base_sim.score};
            if (pol == cand_policy) {
                by_policy[static_cast<size_t>(pol)].add(d);
                pooled_candidate.add(d);
                if (cand_rec.screen == 7) screen7_candidate.add(d);
                else screen8_candidate.add(d);
            }
            if (pol == 3) cr009_screen_proxy.add(d);
        }
    }

    std::cout << "{\n";
    std::cout << "  \"games\": " << records.size() << ",\n";
    std::cout << "  \"pairs\": " << complete.size() << ",\n";

    std::cout << "  \"physics\": {\n";
    std::cout << "    \"games\": " << physics.games << ",\n";
    std::cout << "    \"summed_abs_hp_error\": " << physics.summed_abs_hp_error << ",\n";
    std::cout << "    \"mean_abs_hp_error_per_game\": "
              << num(physics.games ? static_cast<double>(physics.summed_abs_hp_error) /
                                         static_cast<double>(physics.games)
                                   : 0.0)
              << ",\n";
    std::cout << "    \"exact_hp_pairs\": " << physics.exact_hp_pairs << ",\n";
    std::cout << "    \"exact_hp_pair_rate\": "
              << num(physics.games ? static_cast<double>(physics.exact_hp_pairs) /
                                         static_cast<double>(physics.games)
                                   : 0.0)
              << ",\n";
    std::cout << "    \"exact_duration\": " << physics.exact_duration << ",\n";
    std::cout << "    \"exact_duration_rate\": "
              << num(physics.games ? static_cast<double>(physics.exact_duration) /
                                         static_cast<double>(physics.games)
                                   : 0.0)
              << ",\n";
    std::cout << "    \"wdl_agreement\": " << physics.wdl_agreement << ",\n";
    std::cout << "    \"wdl_agreement_rate\": "
              << num(physics.games ? static_cast<double>(physics.wdl_agreement) /
                                         static_cast<double>(physics.games)
                                   : 0.0)
              << ",\n";
    std::cout << "    \"median_prefix_div_minus_1\": " << num(median(physics.prefixes)) << ",\n";
    std::cout << "    \"mismatch_count\": " << physics.mismatches << ",\n";
    std::cout << "    \"decision_count\": " << physics.decisions << ",\n";
    std::cout << "    \"mismatch_rate\": "
              << num(physics.decisions ? static_cast<double>(physics.mismatches) /
                                             static_cast<double>(physics.decisions)
                                       : 0.0)
              << ",\n";
    std::cout << "    \"warnings\": " << physics.warnings << ",\n";
    std::cout << "    \"faults\": " << physics.faults << "\n";
    std::cout << "  },\n";

    std::cout << "  \"mirror\": {\n";
    std::cout << "    \"by_policy\": {\n";
    for (int p = 0; p < 4; ++p) {
        std::cout << "      \"" << names[static_cast<size_t>(p)] << "\": {\n";
        std::cout << "        \"fidelity_on_live_games\": {\n";
        write_fidelity(std::cout, fidelity[static_cast<size_t>(p)], "          ");
        std::cout << "        },\n";
        std::cout << "        \"all_live_playback_games\": {\n";
        write_sim_summary(std::cout, summaries[static_cast<size_t>(p)], "          ");
        std::cout << "        }\n";
        std::cout << "      }" << (p < 3 ? "," : "") << "\n";
    }
    std::cout << "    },\n";

    std::cout << "    \"delta_correlations\": {\n";
    auto write_group = [&](const std::string& name, const DeltaGroup& group, bool last) {
        std::cout << "      \"" << name << "\": {\n";
        write_delta_group(std::cout, group, "        ");
        std::cout << "      }" << (last ? "" : ",") << "\n";
    };
    write_group("cr007", by_policy[1], false);
    write_group("cr008", by_policy[2], false);
    write_group("screen7_candidate", screen7_candidate, false);
    write_group("screen8_candidate", screen8_candidate, false);
    write_group("pooled_live_candidates", pooled_candidate, false);
    write_group("cr009_vs_recorded_screen_deltas", cr009_screen_proxy, true);
    std::cout << "    }\n";
    std::cout << "  }\n";
    std::cout << "}\n";
    return 0;
}
