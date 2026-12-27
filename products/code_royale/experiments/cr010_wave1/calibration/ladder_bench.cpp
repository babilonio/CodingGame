// CR-010 Wave 1 modular ladder benchmark.
//
// Compile-time configuration:
//   -DCR010_SIM_HEADER='"path/to/sim.hpp"'
//   -DCR010_PANEL_ADAPTER='"path/to/generated_adapter.hpp"'
//
// The default build uses the current CR-009 stack:
//   ../cr008/sim.hpp + ../cr009/panel.hpp.
// The generated adapter must define namespace cr010_panel with
//   struct Adapter { royale::Order play(const royale::Game&, int seat,
//                                        const std::string& opponent); };
//
// Jobs are read from stdin, one per line:
//   <seed> <seat> <opponent> <policy> [profile]
// Policies: cr005, cr006, cr007, cr008, cr009, or stdio:<executable>.
// Profiles: gold (default, live-Gold 250/25/1) or pinned (200/30/converged).

#include <algorithm>
#include <array>
#include <cmath>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <sstream>
#include <string>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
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
#define strategy cr006_bot
#include "../../cr006/candidate.cpp"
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

#ifndef CR010_PANEL_ADAPTER
#define CR010_PANEL_HEADER "../../cr009/panel.hpp"
#include CR010_PANEL_HEADER
namespace cr010_panel {
struct Adapter {
    panel::Opponent old_panel;
    ring::Opponent ring_panel;
    royale::Order play(const royale::Game& g, int seat, const std::string& opponent) {
        if (opponent == "wall" || opponent == "blitz")
            return old_panel.play(g, seat, opponent);
        return ring_panel.play(g, seat, opponent);
    }
};
}  // namespace cr010_panel
#else
#include CR010_PANEL_ADAPTER
#endif

namespace {

using royale::Game;
using royale::Order;

struct Cr005Driver : cr005_bot::Player {
    using S = cr005_bot::Site;
    using U = cr005_bot::Unit;
};
struct Cr006Driver : cr006_bot::Player {
    using S = cr006_bot::Site;
    using U = cr006_bot::Unit;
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
Order drive(const Game& g, int seat, T& player) {
    std::vector<typename T::S> sites;
    std::vector<typename T::U> units;
    g.observe(
        seat,
        [&](const auto& s) {
            sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap, s.kind, s.side, s.a, s.b});
        },
        [&](const auto& u) {
            units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
        });
    auto [action, train] = player.play(sites, units, g.gold[seat], g.touched(seat));
    return {action, train};
}

struct Result {
    int seed = 0;
    int seat = 0;
    std::string opponent;
    std::string policy;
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
    int warnings = 0;
    int faults = 0;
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
Result run_inprocess(int seed, int seat, const std::string& opponent,
                     const std::string& policy, const std::string& profile) {
    Game g(seed, profile == "pinned" ? royale::pinned : royale::liveGold);
    Driver bot;
    cr010_panel::Adapter enemy;
    Result result;
    result.seed = seed;
    result.seat = seat;
    result.opponent = opponent;
    result.policy = policy;
    result.profile = profile;
    bool faulted = false;
    while (!g.done()) {
        std::array<Order, 2> orders;
        orders[static_cast<size_t>(seat)] = drive(g, seat, bot);
        orders[static_cast<size_t>(1 - seat)] = enemy.play(g, 1 - seat, opponent);
        const int turn_before = g.turn;
        if (turn_before >= 180)
            result.late_requests += count_train_requests(orders[static_cast<size_t>(seat)].train);
        g.step(orders);
        const auto& own = g.events[seat];
        const auto& foe = g.events[1 - seat];
        result.orders += own.bought;
        result.batches += own.spawned;
        result.knights += own.purchases[0];
        result.archers += own.purchases[1];
        result.giants += own.purchases[2];
        result.gold += own.paid;
        result.hits += own.hits;
        result.warnings += static_cast<int>(own.warnings.size() + foe.warnings.size());
        if (g.fault[0] || g.fault[1]) faulted = true;
        if (g.turn > 180) result.late_k += own.purchases[0];
    }
    result.turns = g.turn;
    result.own_hp = g.score(seat);
    result.enemy_hp = g.score(1 - seat);
    result.score = result.own_hp == result.enemy_hp ? 0.5 : (result.own_hp > result.enemy_hp ? 1.0 : 0.0);
    result.early = result.own_hp == 0 && result.turns <= 100;
    result.late = result.own_hp == 0 && result.turns > 100;
    result.faults = faulted ? 1 : 0;
    return result;
}

class StdioBot {
public:
    StdioBot() = default;
    StdioBot(const StdioBot&) = delete;
    StdioBot& operator=(const StdioBot&) = delete;

    bool start(const std::string& path) {
        int p2c[2] = {-1, -1};
        int c2p[2] = {-1, -1};
        if (pipe(p2c) != 0 || pipe(c2p) != 0) return false;
        pid_t child = fork();
        if (child < 0) return false;
        if (child == 0) {
            dup2(p2c[0], STDIN_FILENO);
            dup2(c2p[1], STDOUT_FILENO);
            close(p2c[0]);
            close(p2c[1]);
            close(c2p[0]);
            close(c2p[1]);
            execl(path.c_str(), path.c_str(), static_cast<char*>(nullptr));
            _exit(127);
        }
        close(p2c[0]);
        close(c2p[1]);
        out_ = fdopen(p2c[1], "w");
        in_ = fdopen(c2p[0], "r");
        pid_ = child;
        if (!out_ || !in_) return false;
        return true;
    }

    bool send_geometry(const Game& g) {
        if (!out_) return false;
        std::fprintf(out_, "%d\n", static_cast<int>(g.sites.size()));
        for (const auto& s : g.sites) {
            const auto p = s.snap();
            std::fprintf(out_, "%d %d %d %d\n", s.id,
                         static_cast<int>(std::llround(p.x)),
                         static_cast<int>(std::llround(p.y)), s.r);
        }
        std::fflush(out_);
        return std::ferror(out_) == 0;
    }

    Order play(const Game& g, int seat) {
        if (!ok_) return {"WAIT", "TRAIN"};
        std::vector<royale::Site> sites;
        std::vector<royale::Unit> units;
        g.observe(
            seat,
            [&](const auto& s) { sites.push_back(s); },
            [&](const auto& u) { units.push_back(u); });
        std::fprintf(out_, "%d %d\n", g.gold[seat], g.touched(seat));
        for (const auto& s : sites) {
            // Public relative observation. Old wrappers hid enemy mine rates.
            int value = s.a;
            if (s.kind == 0 && s.side == 1) value = -1;
            std::fprintf(out_, "%d %d %d %d %d %d %d\n", s.id, s.gold, s.cap, s.kind, s.side,
                         value, s.b);
        }
        std::fprintf(out_, "%d\n", static_cast<int>(units.size()));
        for (const auto& u : units) {
            std::fprintf(out_, "%d %d %d %d %d\n", static_cast<int>(std::llround(u.x)),
                         static_cast<int>(std::llround(u.y)), u.side, u.type, u.hp);
        }
        std::fflush(out_);
        if (std::ferror(out_)) {
            ok_ = false;
            return {"WAIT", "TRAIN"};
        }
        std::string action = read_line();
        std::string train = read_line();
        if (!ok_) return {"WAIT", "TRAIN"};
        return {action, train};
    }

    bool ok() const { return ok_; }

    ~StdioBot() {
        if (out_) {
            std::fclose(out_);
            out_ = nullptr;
        }
        if (in_) {
            std::fclose(in_);
            in_ = nullptr;
        }
        if (pid_ > 0) {
            int status = 0;
            while (waitpid(pid_, &status, 0) < 0) {}
            pid_ = -1;
        }
    }

private:
    std::string read_line() {
        char buffer[4096];
        if (!std::fgets(buffer, sizeof(buffer), in_)) {
            ok_ = false;
            return "";
        }
        std::string line(buffer);
        while (!line.empty() && (line.back() == '\n' || line.back() == '\r')) line.pop_back();
        while (!line.empty() && (line.front() == ' ' || line.front() == '\t')) line.erase(line.begin());
        return line;
    }

    FILE* out_ = nullptr;
    FILE* in_ = nullptr;
    pid_t pid_ = -1;
    bool ok_ = true;
};

Result run_stdio(int seed, int seat, const std::string& opponent, const std::string& policy,
                 const std::string& profile, const std::string& path) {
    Game g(seed, profile == "pinned" ? royale::pinned : royale::liveGold);
    StdioBot bot;
    cr010_panel::Adapter enemy;
    Result result;
    result.seed = seed;
    result.seat = seat;
    result.opponent = opponent;
    result.policy = policy;
    result.profile = profile;
    bool started = bot.start(path) && bot.send_geometry(g);
    bool faulted = !started;
    bool ok = started;
    while (!g.done()) {
        std::array<Order, 2> orders;
        orders[static_cast<size_t>(seat)] = ok ? bot.play(g, seat) : Order{"WAIT", "TRAIN"};
        if (!bot.ok()) {
            ok = false;
            faulted = true;
        }
        orders[static_cast<size_t>(1 - seat)] = enemy.play(g, 1 - seat, opponent);
        const int turn_before = g.turn;
        if (turn_before >= 180)
            result.late_requests += count_train_requests(orders[static_cast<size_t>(seat)].train);
        g.step(orders);
        const auto& own = g.events[seat];
        const auto& foe = g.events[1 - seat];
        result.orders += own.bought;
        result.batches += own.spawned;
        result.knights += own.purchases[0];
        result.archers += own.purchases[1];
        result.giants += own.purchases[2];
        result.gold += own.paid;
        result.hits += own.hits;
        result.warnings += static_cast<int>(own.warnings.size() + foe.warnings.size());
        if (g.fault[0] || g.fault[1]) faulted = true;
        if (g.turn > 180) result.late_k += own.purchases[0];
    }
    result.turns = g.turn;
    result.own_hp = g.score(seat);
    result.enemy_hp = g.score(1 - seat);
    result.score = result.own_hp == result.enemy_hp ? 0.5 : (result.own_hp > result.enemy_hp ? 1.0 : 0.0);
    result.early = result.own_hp == 0 && result.turns <= 100;
    result.late = result.own_hp == 0 && result.turns > 100;
    result.faults = faulted ? 1 : 0;
    return result;
}

Result run_game(int seed, int seat, const std::string& opponent, const std::string& policy,
                const std::string& profile) {
    if (policy == "cr005") return run_inprocess<Cr005Driver>(seed, seat, opponent, policy, profile);
    if (policy == "cr006") return run_inprocess<Cr006Driver>(seed, seat, opponent, policy, profile);
    if (policy == "cr007") return run_inprocess<Cr007Driver>(seed, seat, opponent, policy, profile);
    if (policy == "cr008") return run_inprocess<Cr008Driver>(seed, seat, opponent, policy, profile);
    if (policy == "cr009") return run_inprocess<Cr009Driver>(seed, seat, opponent, policy, profile);
    const std::string prefix = "stdio:";
    if (policy.rfind(prefix, 0) == 0)
        return run_stdio(seed, seat, opponent, policy, profile, policy.substr(prefix.size()));
    throw std::invalid_argument("unknown policy: " + policy);
}

void print_row(const Result& r) {
    std::cout << r.seed << ',' << r.seat << ',' << r.opponent << ',' << r.policy << ','
              << r.profile << ',' << r.turns << ',' << r.own_hp << ',' << r.enemy_hp << ','
              << r.score << ',' << r.early << ',' << r.late << ',' << r.late_k << ','
              << r.late_requests << ',' << r.knights << ',' << r.giants << ',' << r.archers << ','
              << r.orders << ',' << r.batches << ',' << r.gold << ',' << r.hits << ','
              << r.warnings << ',' << r.faults << '\n';
}

}  // namespace

int main() {
    std::signal(SIGPIPE, SIG_IGN);
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int seed = 0, seat = 0;
    std::string opponent, policy, profile;
    try {
        while (std::cin >> seed >> seat >> opponent >> policy) {
            if (!(std::cin >> profile)) {
                profile = "gold";
            }
            print_row(run_game(seed, seat, opponent, policy, profile));
        }
    } catch (const std::exception& exc) {
        std::cerr << "ladder_bench: " << exc.what() << '\n';
        return 2;
    }
    return 0;
}
