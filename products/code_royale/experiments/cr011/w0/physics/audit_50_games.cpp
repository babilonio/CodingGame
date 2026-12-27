// CR-011 Wave 0 audit runner for recorded Gold command streams.
//
// Usage: audit_50_games <profile>
// Reads games on stdin in the replay text format used by the CR-009/CR-010
// physics audits and writes one RESULT line per game. The binary reads no
// files and performs no network operations.
#include "sim_adapter.hpp"

#include <array>
#include <cstdint>
#include <iostream>
#include <string>
#include <utility>
#include <vector>

#define LOCAL_ARENA
#define strategy cr005_strategy
#include "../../../../releases/42109365.cpp"
#undef strategy
#define strategy cr007_strategy
#include "../../../cr007/candidate.cpp"
#undef strategy
#define strategy cr008_strategy
#include "../../../cr008/candidate.cpp"
#undef strategy
#define strategy cr010_strategy
#include "../../../cr010/candidate.cpp"
#undef strategy
#undef LOCAL_ARENA

using cr011::physics::Game;
using cr011::physics::Order;
using cr011::physics::Profile;

struct Driver5 : cr005_strategy::Player {
    using S = cr005_strategy::Site;
    using U = cr005_strategy::Unit;
};
struct Driver7 : cr007_strategy::Player {
    using S = cr007_strategy::Site;
    using U = cr007_strategy::Unit;
};
struct Driver8 : cr008_strategy::Player {
    using S = cr008_strategy::Site;
    using U = cr008_strategy::Unit;
};
struct Driver10 : cr010_strategy::Player {
    using S = cr010_strategy::Site;
    using U = cr010_strategy::Unit;
};

template <class PlayerType>
static Order drive(const Game& g, int p, PlayerType& player) {
    using SiteType = typename PlayerType::S;
    using UnitType = typename PlayerType::U;
    std::vector<SiteType> sites;
    std::vector<UnitType> units;
    g.observe(
        p,
        [&](auto s) {
            sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap, s.kind, s.side,
                             s.a, s.b});
        },
        [&](auto u) { units.push_back({{u.x, u.y}, u.side, u.type, u.hp}); });
    auto orders = player.play(sites, units, g.gold[p], g.touched(p));
    return Order{orders.first, orders.second};
}

static Order predict(const Game& g, int p, int version, Driver5& p5,
                     Driver7& p7, Driver8& p8, Driver10& p10) {
    if (version == 5) return drive(g, p, p5);
    if (version == 7) return drive(g, p, p7);
    if (version == 8) return drive(g, p, p8);
    if (version == 10) return drive(g, p, p10);
    return {};
}

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: audit_50_games <gold|converged|drift_a|drift_b>\n";
        return 2;
    }
    Profile profile = Profile::Gold;
    if (!cr011::physics::parseProfile(argv[1], profile)) {
        std::cerr << "unknown profile: " << argv[1] << "\n";
        return 2;
    }
    int64_t seed;
    int seat, version, n;
    while (std::cin >> seed >> seat >> version >> n) {
        std::cin.ignore(1, '\n');
        Game g(seed, profile);
        int div = 0, miss = 0, warnings = 0;
        Driver5 p5;
        Driver7 p7;
        Driver8 p8;
        Driver10 p10;
        for (int i = 1; i <= n; ++i) {
            std::array<Order, 2> cmd;
            for (auto& o : cmd) {
                if (!std::getline(std::cin, o.action) ||
                    !std::getline(std::cin, o.train)) {
                    std::cerr << "truncated command stream\n";
                    return 1;
                }
            }
            if (g.done()) continue;
            Order pred = predict(g, seat, version, p5, p7, p8, p10);
            if (pred.action != cmd[seat].action ||
                pred.train != cmd[seat].train) {
                if (!div) div = i;
                ++miss;
            }
            g.step(cmd);
            for (int p : {0, 1})
                warnings += static_cast<int>(g.events[p].warnings.size());
        }
        int faults = static_cast<int>(g.fault[0]) + static_cast<int>(g.fault[1]);
        std::cout << "RESULT seed=" << seed << " seat=" << seat
                  << " version=" << version << " recorded=" << n
                  << " turns=" << g.turn << " own=" << g.score(seat)
                  << " enemy=" << g.score(1 - seat) << " div=" << div
                  << " miss=" << miss << " warnings=" << warnings
                  << " faults=" << faults << "\n";
    }
    return 0;
}
