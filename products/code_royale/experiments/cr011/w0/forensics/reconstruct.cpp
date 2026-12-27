// Deterministic command-stream reconstruction helper for CR-011 Wave 0 DS-0A.
//
// Wraps the frozen audited Gold simulator in ../../../cr008/sim.hpp without
// modifying it. Reads the same two-line / four-line command stream protocol as
// the earlier replay helpers and writes one compact JSON object per game to
// stdout. The helper is a build-time forensic tool only; no replay data is
// embedded in this source or in any tracked output.
//
// Usage:
//   reconstruct [gold|converged|pinned] < commands.txt > reconstructed.jsonl
//
// Input record format:
//   <seed> <observer_seat> <turn_count> <policy_version>
//   <action0>\n<train0>\n<action1>\n<train1>\n  (repeated turn_count times)
//
// policy_version selects the frozen recorded-policy comparator for the
// matching-policy prefix metric: 5 = CR-005 release 42109365, 7 = CR-007,
// 8 = CR-008, 10 = CR-010, 0 = skip policy comparison.
//
// Output per game (all arrays indexed by zero-based simulated turn, with
// turn number = index + 1):
//   seed, observer, profile, policy_version, sim_turns, sim_scores [seat0,
//   seat1], fault counts, policy_prefix, policy_first_divergence,
//   policy_mismatches, sites [[id,x,y,r],...], warnings counts, and per-player
//   arrays for pre-step state (gold, income, mines, towers, barracks, touched,
//   qx, qy, hp, enemy_knights, nearest_enemy_knight, max_tower_hp) and
//   post-step events (travel, build, site, repair, attempted, bought, spawned,
//   paid, demolished, exhausted, denied, hits, purchases [3], warnings).
#include <array>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <string>
#include <vector>

#include "../../../cr008/sim.hpp"

#define LOCAL_ARENA
#define strategy cr005
#include "../../../../releases/42109365.cpp"
#undef strategy
#define strategy cr007
#include "../../../cr007/candidate.cpp"
#undef strategy
#define strategy cr008
#include "../../../cr008/candidate.cpp"
#undef strategy
#define strategy cr010
#include "../../../cr010/candidate.cpp"
#undef strategy

using namespace royale;

namespace {

std::string escape_json(const std::string& text) {
    std::string out;
    out.reserve(text.size() + 8);
    for (char c : text) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (static_cast<unsigned char>(c) < 0x20) {
                    out += ' ';
                } else {
                    out.push_back(c);
                }
        }
    }
    return out;
}

void print_number(double value) {
    if (!std::isfinite(value)) {
        std::cout << "null";
    } else if (std::fabs(value - std::round(value)) < 1e-9) {
        std::cout << static_cast<long long>(std::llround(value));
    } else {
        std::cout << std::fixed << std::setprecision(4) << value;
    }
}

struct PlayerTurn {
    int gold = 0;
    int income = 0;
    int mines = 0;
    int towers = 0;
    int barracks = 0;
    int touched = -1;
    double qx = 0.0;
    double qy = 0.0;
    int hp = 0;
    int enemy_knights = 0;
    int nearest_enemy_knight = -1;
    int max_tower_hp = 0;
    int travel = 0;
    int build = -1;
    int site = -1;
    int repair = 0;
    int attempted = 0;
    int bought = 0;
    int spawned = 0;
    int paid = 0;
    int demolished = 0;
    int exhausted = 0;
    int denied = 0;
    int hits = 0;
    int purchases[3] = {0, 0, 0};
    int warnings = 0;
};

struct GameResult {
    int seed = 0;
    int observer = 0;
    int policy_version = 0;
    std::string profile;
    int sim_turns = 0;
    int policy_prefix = 0;
    int policy_first_divergence = 0;
    int policy_mismatches = 0;
    int sim_scores[2] = {0, 0};
    int faults[2] = {0, 0};
    int total_warnings[2] = {0, 0};
    std::vector<std::array<int, 4>> sites;
    std::vector<std::array<PlayerTurn, 2>> turns;
};

void emit(const GameResult& result) {
    std::cout << "{\"seed\":" << result.seed
              << ",\"observer\":" << result.observer
              << ",\"profile\":\"" << escape_json(result.profile) << "\""
              << ",\"policy_version\":" << result.policy_version
              << ",\"sim_turns\":" << result.sim_turns
              << ",\"policy_prefix\":" << result.policy_prefix
              << ",\"policy_first_divergence\":" << result.policy_first_divergence
              << ",\"policy_mismatches\":" << result.policy_mismatches
              << ",\"sim_scores\":[" << result.sim_scores[0] << ","
              << result.sim_scores[1] << "]"
              << ",\"faults\":[" << result.faults[0] << ","
              << result.faults[1] << "]"
              << ",\"total_warnings\":[" << result.total_warnings[0] << ","
              << result.total_warnings[1] << "]"
              << ",\"sites\":[";
    for (size_t i = 0; i < result.sites.size(); ++i) {
        if (i) std::cout << ",";
        const auto& s = result.sites[i];
        std::cout << "[" << s[0] << "," << s[1] << "," << s[2] << "," << s[3]
                  << "]";
    }
    std::cout << "],\"players\":[";
    static const char* const names[] = {
        "gold", "income", "mines", "towers", "barracks", "touched",
        "qx", "qy", "hp", "enemy_knights", "nearest_enemy_knight",
        "max_tower_hp", "travel", "build", "site", "repair", "attempted",
        "bought", "spawned", "paid", "demolished", "exhausted", "denied",
        "hits", "purchase_knight", "purchase_archer", "purchase_giant",
        "warnings"};
    for (int p = 0; p < 2; ++p) {
        if (p) std::cout << ",";
        std::cout << "{";
        bool first_key = true;
        auto begin_array = [&](const char* key) {
            if (!first_key) std::cout << ",";
            first_key = false;
            std::cout << "\"" << key << "\":[";
        };
        auto end_array = [&]() { std::cout << "]"; };
        auto emit_int = [&](const char* key, auto getter) {
            begin_array(key);
            for (size_t i = 0; i < result.turns.size(); ++i) {
                if (i) std::cout << ",";
                std::cout << getter(result.turns[i][p]);
            }
            end_array();
        };
        emit_int(names[0], [](const PlayerTurn& t) { return t.gold; });
        emit_int(names[1], [](const PlayerTurn& t) { return t.income; });
        emit_int(names[2], [](const PlayerTurn& t) { return t.mines; });
        emit_int(names[3], [](const PlayerTurn& t) { return t.towers; });
        emit_int(names[4], [](const PlayerTurn& t) { return t.barracks; });
        emit_int(names[5], [](const PlayerTurn& t) { return t.touched; });
        begin_array(names[6]);
        for (size_t i = 0; i < result.turns.size(); ++i) {
            if (i) std::cout << ",";
            print_number(result.turns[i][p].qx);
        }
        end_array();
        begin_array(names[7]);
        for (size_t i = 0; i < result.turns.size(); ++i) {
            if (i) std::cout << ",";
            print_number(result.turns[i][p].qy);
        }
        end_array();
        emit_int(names[8], [](const PlayerTurn& t) { return t.hp; });
        emit_int(names[9], [](const PlayerTurn& t) { return t.enemy_knights; });
        emit_int(names[10], [](const PlayerTurn& t) { return t.nearest_enemy_knight; });
        emit_int(names[11], [](const PlayerTurn& t) { return t.max_tower_hp; });
        emit_int(names[12], [](const PlayerTurn& t) { return t.travel; });
        emit_int(names[13], [](const PlayerTurn& t) { return t.build; });
        emit_int(names[14], [](const PlayerTurn& t) { return t.site; });
        emit_int(names[15], [](const PlayerTurn& t) { return t.repair; });
        emit_int(names[16], [](const PlayerTurn& t) { return t.attempted; });
        emit_int(names[17], [](const PlayerTurn& t) { return t.bought; });
        emit_int(names[18], [](const PlayerTurn& t) { return t.spawned; });
        emit_int(names[19], [](const PlayerTurn& t) { return t.paid; });
        emit_int(names[20], [](const PlayerTurn& t) { return t.demolished; });
        emit_int(names[21], [](const PlayerTurn& t) { return t.exhausted; });
        emit_int(names[22], [](const PlayerTurn& t) { return t.denied; });
        emit_int(names[23], [](const PlayerTurn& t) { return t.hits; });
        emit_int(names[24], [](const PlayerTurn& t) { return t.purchases[0]; });
        emit_int(names[25], [](const PlayerTurn& t) { return t.purchases[1]; });
        emit_int(names[26], [](const PlayerTurn& t) { return t.purchases[2]; });
        emit_int(names[27], [](const PlayerTurn& t) { return t.warnings; });
        std::cout << "}";
    }
    std::cout << "]}\n";
}

PlayerTurn pre_state(const Game& game, int p) {
    PlayerTurn out;
    out.gold = game.gold[p];
    for (const auto& s : game.sites) {
        if (s.side != p) continue;
        if (s.kind == 0) {
            ++out.mines;
            out.income += s.a;
        } else if (s.kind == 1) {
            ++out.towers;
        } else if (s.kind == 2) {
            ++out.barracks;
        }
        if (s.kind == 1 && s.side == p && s.a > out.max_tower_hp) {
            out.max_tower_hp = s.a;
        }
    }
    out.touched = game.touched(p);
    out.qx = game.q[p].x;
    out.qy = game.q[p].y;
    out.hp = game.q[p].hp;
    double nearest = 1e30;
    for (const auto& u : game.creeps[1 - p]) {
        if (u.type != 0) continue;
        ++out.enemy_knights;
        nearest = std::min(nearest, sqrt(d2(u, game.q[p])));
    }
    if (out.enemy_knights) {
        out.nearest_enemy_knight = static_cast<int>(std::floor(nearest + 0.5));
    }
    return out;
}

void post_events(PlayerTurn& out, const Events& e) {
    out.travel = e.travel;
    out.build = e.build;
    out.site = e.site;
    out.repair = e.repair;
    out.attempted = e.attempted;
    out.bought = e.bought;
    out.spawned = e.spawned;
    out.paid = e.paid;
    out.demolished = e.demolished;
    out.exhausted = e.exhausted;
    out.denied = e.denied;
    out.hits = e.hits;
    out.purchases[0] = e.purchases[0];
    out.purchases[1] = e.purchases[1];
    out.purchases[2] = e.purchases[2];
    out.warnings = static_cast<int>(e.warnings.size());
}

struct cr005Driver : cr005::Player {
    using S = cr005::Site;
    using U = cr005::Unit;
};
struct cr007Driver : cr007::Player {
    using S = cr007::Site;
    using U = cr007::Unit;
};
struct cr008Driver : cr008::Player {
    using S = cr008::Site;
    using U = cr008::Unit;
};
struct cr010Driver : cr010::Player {
    using S = cr010::Site;
    using U = cr010::Unit;
};

template <class T>
Order drive_policy(const Game& game, int observer, T& player) {
    std::vector<typename T::S> sites;
    std::vector<typename T::U> units;
    game.observe(observer, [&](auto s) {
        sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap, s.kind, s.side,
                         s.a, s.b});
    }, [&](auto u) {
        units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
    });
    auto [action, train] = player.play(sites, units, game.gold[observer],
                                       game.touched(observer));
    return {action, train};
}

bool read_game(std::istream& in, int& seed, int& observer, int& policy_version,
               std::vector<std::array<Order, 2>>& orders) {
    int count = 0;
    if (!(in >> seed >> observer >> count >> policy_version)) return false;
    if (seed <= 0 || (observer != 0 && observer != 1) || count < 0 ||
        (policy_version != 0 && policy_version != 5 && policy_version != 7 &&
         policy_version != 8 && policy_version != 10)) {
        in.setstate(std::ios::failbit);
        return false;
    }
    in.ignore(std::numeric_limits<std::streamsize>::max(), '\n');
    orders.clear();
    orders.resize(static_cast<size_t>(count));
    for (int i = 0; i < count; ++i) {
        for (int p = 0; p < 2; ++p) {
            if (!std::getline(in, orders[static_cast<size_t>(i)][p].action) ||
                !std::getline(in, orders[static_cast<size_t>(i)][p].train)) {
                in.setstate(std::ios::failbit);
                return false;
            }
            while (!orders[static_cast<size_t>(i)][p].action.empty() &&
                   (orders[static_cast<size_t>(i)][p].action.back() == '\r' ||
                    orders[static_cast<size_t>(i)][p].action.back() == ' ')) {
                orders[static_cast<size_t>(i)][p].action.pop_back();
            }
            while (!orders[static_cast<size_t>(i)][p].train.empty() &&
                   orders[static_cast<size_t>(i)][p].train.back() == '\r') {
                orders[static_cast<size_t>(i)][p].train.pop_back();
            }
        }
    }
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    std::string profile_name = "gold";
    if (argc > 1) {
        profile_name = argv[1];
    }
    Profile profile = liveGold;
    if (profile_name == "converged") {
        profile = Profile{250, 25, 999};
    } else if (profile_name == "pinned") {
        profile = pinned;
    } else if (profile_name != "gold") {
        std::cerr << "Unknown profile: " << profile_name << "\n";
        return 2;
    }

    while (true) {
        int seed = 0;
        int observer = 0;
        int policy_version = 0;
        std::vector<std::array<Order, 2>> orders;
        if (!read_game(std::cin, seed, observer, policy_version, orders)) {
            if (std::cin.eof()) break;
            std::cerr << "Malformed input stream\n";
            return 2;
        }
        Game game(seed, profile);
        GameResult result;
        result.seed = seed;
        result.observer = observer;
        result.profile = profile_name;
        result.policy_version = policy_version;
        cr005Driver driver5;
        cr007Driver driver7;
        cr008Driver driver8;
        cr010Driver driver10;
        for (const auto& s : game.sites) {
            result.sites.push_back(
                {s.id, static_cast<int>(std::floor(s.x + 0.5)),
                 static_cast<int>(std::floor(s.y + 0.5)),
                 static_cast<int>(s.r)});
        }
        for (size_t i = 0; i < orders.size() && !game.done(); ++i) {
            if (policy_version != 0) {
                Order predicted;
                if (policy_version == 5) {
                    predicted = drive_policy(game, observer, driver5);
                } else if (policy_version == 7) {
                    predicted = drive_policy(game, observer, driver7);
                } else if (policy_version == 8) {
                    predicted = drive_policy(game, observer, driver8);
                } else {
                    predicted = drive_policy(game, observer, driver10);
                }
                const Order& recorded = orders[i][static_cast<size_t>(observer)];
                if (predicted.action != recorded.action ||
                    predicted.train != recorded.train) {
                    if (!result.policy_first_divergence) {
                        result.policy_first_divergence =
                            static_cast<int>(i) + 1;
                    }
                    ++result.policy_mismatches;
                }
            }
            std::array<PlayerTurn, 2> row;
            for (int p = 0; p < 2; ++p) row[p] = pre_state(game, p);
            game.step(orders[i]);
            for (int p = 0; p < 2; ++p) {
                post_events(row[p], game.events[p]);
                result.total_warnings[p] += row[p].warnings;
            }
            result.turns.push_back(row);
        }
        result.sim_turns = game.turn;
        result.policy_prefix = result.policy_first_divergence
                                   ? result.policy_first_divergence - 1
                                   : result.sim_turns;
        result.sim_scores[0] = game.score(0);
        result.sim_scores[1] = game.score(1);
        result.faults[0] = game.fault[0] ? 1 : 0;
        result.faults[1] = game.fault[1] ? 1 : 0;
        emit(result);
    }
    return 0;
}
