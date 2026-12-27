// CR-011 Wave 0 physics adapter.
//
// Wraps and models the audited Gold physics in
// products/code_royale/experiments/cr008/sim.hpp without modifying it.
// The `Gold` and `Converged` profiles are bit-for-bit equivalent to
// royale::Game with `liveGold` and `Profile{250, 25, 999}` respectively.
//
// The `DriftA` and `DriftB` profiles are deterministic uncertainty stress
// tests. They are NOT discovered live-referee mechanics. Their spawn
// perturbations are pure functions of:
//   (effective_48bit_seed, seat_normalized, turn, event_idx)
// where event_idx is the per-side spawn-unit index. Seat 1 receives the
// 180-degree rotation (-dx, -dy) of seat 0's canonical displacement, so a
// rotated game with swapped seats produces mirrored perturbations.
#pragma once

#include "../../../cr008/sim.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <sstream>
#include <string>
#include <vector>

namespace cr011::physics {

using royale::Body;
using royale::Events;
using royale::Order;
using royale::Point;
using royale::Random;
using royale::Site;
using royale::Unit;
using royale::d2;
using royale::sweep;

enum class Profile { Gold, Converged, DriftA, DriftB };

struct ProfileSpec {
    int turns;
    int knightHP;
    int birthPasses;
    int spawnJitterPx;
    uint64_t driftDomain;
};

inline ProfileSpec profileSpec(Profile profile) {
    switch (profile) {
    case Profile::Gold:
        return {250, 25, 1, 0, 0};
    case Profile::Converged:
        return {250, 25, 999, 0, 0};
    case Profile::DriftA:
        // Uncertainty stress test: +/-1 px independent x/y spawn jitter,
        // with the nominal one post-birth separation sweep.
        return {250, 25, 1, 1, 0xA5A5D00D5EED1234ULL};
    case Profile::DriftB:
        // Complementary adverse stress test: +/-2 px independent x/y spawn
        // jitter from an independent domain, with no post-birth separation
        // sweep (overlapping births stress threshold-sensitive contact).
        return {250, 25, 0, 2, 0x5A5AC0FFEE8899AAULL};
    }
    return {250, 25, 1, 0, 0};
}

// Pinned Kotlin-referee spec used only by the mechanics verification suite.
// It is deliberately not one of the four fixed arena profiles.
inline ProfileSpec pinnedSpec() { return {200, 30, 999, 0, 0}; }

inline const char* profileName(Profile profile) {
    switch (profile) {
    case Profile::Gold: return "gold";
    case Profile::Converged: return "converged";
    case Profile::DriftA: return "drift_a";
    case Profile::DriftB: return "drift_b";
    }
    return "gold";
}

inline bool parseProfile(const std::string& name, Profile& out) {
    if (name == "gold") out = Profile::Gold;
    else if (name == "converged") out = Profile::Converged;
    else if (name == "drift_a") out = Profile::DriftA;
    else if (name == "drift_b") out = Profile::DriftB;
    else return false;
    return true;
}

inline uint64_t effectiveSeed48(int64_t seed) {
    return static_cast<uint64_t>(seed) & ((1ULL << 48) - 1);
}

inline uint64_t mix64(uint64_t value) {
    value += 0x9E3779B97F4A7C15ULL;
    value = (value ^ (value >> 30)) * 0xBF58476D1CE4E5B9ULL;
    value = (value ^ (value >> 27)) * 0x94D049BB133111EBULL;
    return value ^ (value >> 31);
}

struct Displacement {
    double dx;
    double dy;
};

// Deterministic spawn perturbation. See the file header for the fairness
// contract: seat_normalized == 1 applies a 180-degree rotation to seat 0's
// canonical displacement.
inline Displacement spawnPerturbation(uint64_t effectiveSeed, int seatNormalized,
                                      int turn, int eventIdx, int amplitudePx,
                                      uint64_t domain) {
    if (amplitudePx <= 0) return {0.0, 0.0};
    uint64_t hash = mix64(effectiveSeed ^ domain);
    hash = mix64(hash ^ (static_cast<uint64_t>(turn) * 0xD6E8FEB86659FD93ULL));
    hash = mix64(hash ^ (static_cast<uint64_t>(eventIdx) * 0xA0761D6478BD642FULL));
    double sx = (hash & 1ULL) ? 1.0 : -1.0;
    double sy = (hash & 2ULL) ? 1.0 : -1.0;
    sx *= static_cast<double>(amplitudePx);
    sy *= static_cast<double>(amplitudePx);
    if (seatNormalized & 1) {
        sx = -sx;
        sy = -sy;
    }
    return {sx, sy};
}

struct Game {
    Profile profile = Profile::Gold;
    ProfileSpec spec = profileSpec(Profile::Gold);
    uint64_t effectiveSeed = 0;
    int spawnEvents[2]{0, 0};
    int turn = 0;
    int gold[2]{100, 100};
    bool fault[2]{false, false};
    bool stable = false;
    Events events[2];
    Unit q[2];
    std::vector<Unit> creeps[2];
    std::vector<Site> sites;

    explicit Game(int64_t seed, Profile selected = Profile::Gold)
        : profile(selected), spec(profileSpec(selected)) {
        init(seed);
    }

    // Explicit spec constructor for the pinned Kotlin-referee mechanics suite.
    Game(int64_t seed, ProfileSpec explicitSpec)
        : profile(Profile::Gold), spec(explicitSpec) {
        init(seed);
    }

    void init(int64_t seed) {
        effectiveSeed = effectiveSeed48(seed);
        Random rng(seed);
        int hp = (5 + rng.next(16)) * 5;
        q[0] = {{{200, 200}, 30, 100}, 0, -1, hp};
        q[1] = {{{1720, 800}, 30, 100}, 1, -1, hp};
        Point world{1920, 1000};
        for (int i = 0; i < 24; i += 2) {
            int cap = 1 + rng.next(3);
            int reserve = 200 + rng.next(51);
            int r = 60 + rng.next(31);
            Point p{static_cast<double>(rng.next(1920)),
                    static_cast<double>(rng.next(1000))};
            sites.push_back({{p, r, 0}, i, cap, reserve});
            sites.push_back({{world - p, r, 0}, i + 1, cap, reserve});
        }
        std::vector<Body*> objects;
        for (auto& s : sites) objects.push_back(&s);
        for (int pass = 0; pass < 100; ++pass) {
            for (int i = 0; i < 24; i += 2) {
                Point mid = sites[i] + (world - sites[i + 1]);
                sites[i].set({mid.x / 2, mid.y / 2});
                sites[i + 1].set(world - sites[i]);
            }
            if (!sweep(objects, 90)) break;
        }
        for (auto& s : sites) {
            s.set(s.snap());
            for (int r : {500, 200})
                if (d2(s, {960, 500}) < r * r) {
                    ++s.cap;
                    s.gold += 50;
                }
        }
        fix();
        stable = true;
        for (auto& s : sites) {
            int pad = s.r + 90;
            if (s.x < pad || s.y < pad || s.x > 1920 - pad || s.y > 1000 - pad)
                stable = false;
            for (auto& t : sites)
                if (&t != &s && d2(s, t) < (s.r + t.r) * (s.r + t.r)) stable = false;
        }
    }

    std::vector<Body*> bodies() {
        std::vector<Body*> all;
        all.reserve(sites.size() + 2 + creeps[0].size() + creeps[1].size());
        for (auto& team : creeps)
            for (auto& u : team) all.push_back(&u);
        for (auto& u : q) all.push_back(&u);
        for (auto& s : sites) all.push_back(&s);
        return all;
    }

    void fix(int passes = 999) {
        auto all = bodies();
        for (int i = 0;
             i < passes && sweep(all, 0, stable ? static_cast<int>(all.size() - sites.size()) : -1);
             ++i) {
        }
    }

    int touched(int p) const {
        int id = -1;
        for (auto& s : sites)
            if (q[p].touches(s)) {
                if (id != -1) return -1;
                id = s.id;
            }
        return id;
    }

    int score(int p) const { return fault[p] ? -1 : q[p].hp; }
    bool done() const { return turn >= spec.turns || score(0) <= 0 || score(1) <= 0; }

    template <class S, class U>
    void observe(int p, S site, U unit) const {
        for (auto s : sites) {
            s.set(s.snap());
            if (s.side != p && d2(s, q[p]) >= 90000) {
                s.cap = s.gold = -1;
                if (s.kind == 0) s.a = -1;
            }
            if (s.side != -1) s.side ^= p;
            site(s);
        }
        auto send = [&](Unit u) {
            u.side ^= p;
            u.set(u.snap());
            unit(u);
        };
        for (int i : {0, 1}) {
            for (auto u : creeps[i]) send(u);
            send(q[i]);
        }
    }

    static bool integer(const std::string& token, int& v) {
        size_t used = 0;
        try {
            v = std::stoi(token, &used);
        } catch (...) {
            return false;
        }
        return used == token.size();
    }

    bool valid(int id) const { return id >= 0 && id < static_cast<int>(sites.size()); }

    void train(int p, const std::string& line) {
        auto& e = events[p];
        std::istringstream in(line);
        std::string token;
        if (!std::getline(in, token, ' ') || token != "TRAIN") {
            fault[p] = true;
            return;
        }
        std::vector<int> ids;
        if (line.back() == ' ') {
            fault[p] = true;
            return;
        }
        while (std::getline(in, token, ' ')) {
            int id;
            if (!integer(token, id) || !valid(id)) {
                fault[p] = true;
                return;
            }
            ids.push_back(id);
        }
        e.attempted = static_cast<int>(ids.size());
        int sum = 0;
        unsigned mask = 0;
        for (int id : ids) {
            Site& s = sites[id];
            if (s.kind != 2 || s.side != p || s.a) {
                e.warnings.push_back(s.kind != 2 || s.side != p
                                         ? "Cannot spawn from " + std::to_string(id) +
                                               (s.kind != 2 ? ": not a barracks" : ": not owned")
                                         : "Barracks " + std::to_string(id) +
                                               " is training");
                return;
            }
            sum += royale::cost[s.b];
            mask |= 1u << id;
        }
        if (__builtin_popcount(mask) != static_cast<int>(ids.size())) {
            e.warnings.emplace_back("Training from some barracks more than once");
            return;
        }
        if (sum > gold[p]) {
            e.warnings.push_back("Training too many creeps (" + std::to_string(sum) +
                                 " total gold requested)");
            return;
        }
        e.bought = static_cast<int>(ids.size());
        e.spent = sum;
        gold[p] -= sum;
        for (int id : ids) {
            Site& s = sites[id];
            s.a = royale::duration[s.b];
            ++e.purchases[s.b];
        }
    }

    int action(int p, const std::string& line, std::string& name) {
        auto& e = events[p];
        auto first = line.find_first_not_of(" \t\r\n");
        if (first == std::string::npos) {
            fault[p] = true;
            return -1;
        }
        std::istringstream in(
            line.substr(first, line.find_last_not_of(" \t\r\n") - first + 1));
        std::string cmd, a, b;
        std::getline(in, cmd, ' ');
        int id = -1, x, y;
        if (cmd == "MOVE" || cmd == "BUILD") {
            if (!std::getline(in, a, ' ') || !std::getline(in, b, ' ') || !integer(a, x))
                fault[p] = true;
            else if (cmd == "MOVE") {
                if (!integer(b, y))
                    fault[p] = true;
                else
                    q[p].set(q[p].towards({static_cast<double>(x), static_cast<double>(y)}, 60));
            } else if (!valid(x))
                fault[p] = true;
            else {
                Site& s = sites[x];
                if (!q[p].touches(s)) {
                    q[p].set(q[p].towards(s, 60));
                    e.travel = 1;
                } else if (s.side == 1 - p || (s.kind == 2 && s.a)) {
                    e.warnings.emplace_back(s.side == 1 - p
                                                ? "Cannot build: owned by enemy player"
                                                : "Cannot rebuild: training is in progress");
                    return -1;
                } else {
                    id = x;
                    name = b;
                }
            }
        } else if (cmd != "WAIT")
            fault[p] = true;
        if (!in.eof()) fault[p] = true;
        return id;
    }

    void build(int p, Site& s, const std::string& name) {
        std::istringstream in(name);
        std::string type, sub;
        std::getline(in, type, '-');
        std::getline(in, sub, '-');
        auto& e = events[p];
        e.site = s.id;
        if (type == "MINE") {
            s.a = s.kind == 0 ? std::min(s.a + 1, s.cap) : 1;
            s.kind = 0;
            s.b = -1;
        } else if (type == "TOWER") {
            if (s.kind == 1) {
                s.a = std::min(800, s.a + 100);
                e.repair = 1;
            } else {
                s.a = 200;
                s.b = 0;
                s.kind = 1;
            }
        } else if (type == "BARRACKS" && (sub == "KNIGHT" || sub == "ARCHER" || sub == "GIANT")) {
            s.b = sub == "KNIGHT" ? 0 : sub == "ARCHER" ? 1 : 2;
            s.a = 0;
            s.kind = 2;
        } else {
            fault[p] = true;
            return;
        }
        s.side = p;
        e.build = s.kind == 2 ? 2 + s.b : s.kind;
    }

    Unit* nearest(Point pos, int enemy) {
        Unit* result = nullptr;
        double best = 1e30;
        for (auto& u : creeps[enemy])
            if (d2(pos, u) < best) {
                best = d2(pos, u);
                result = &u;
            }
        return result;
    }

    void move(Unit& u) {
        int p = u.side;
        if (u.type == 2) {
            Site* target = nullptr;
            for (auto& s : sites)
                if (s.side != p && s.kind == 1 && (!target || d2(u, s) < d2(u, *target)))
                    target = &s;
            if (target) u.set(u.towards(*target, 10));
        } else {
            Unit* t = u.type ? nearest(u, 1 - p) : &q[1 - p];
            if (!t) t = &q[p];
            int stop = u.r + t->r + 200 * u.type;
            if (d2(*t, u) > stop * stop)
                u.set(u.towards(*t + (u - *t).resize(3), u.type ? 15 : 20));
        }
    }

    void attack(Unit& u) {
        int other = 1 - u.side;
        if (u.type == 0) {
            if (u.touches(q[other])) {
                q[other].hit(1);
                ++events[u.side].hits;
            }
        } else if (u.type == 1) {
            auto t = nearest(u, other);
            if (t && d2(*t, u) < (230 + t->r) * (230 + t->r))
                t->hit(t->type == 2 ? 10 : 2);
        } else {
            for (auto& s : sites)
                if (s.kind == 1 && s.side == other && u.touches(s)) {
                    s.a -= 80;
                    break;
                }
        }
    }

    void demolish(Unit& u) {
        if (sites.empty()) return;
        auto& s = *std::min_element(sites.begin(), sites.end(),
                                    [&](auto& a, auto& b) { return d2(u, a) < d2(u, b); });
        if (s.side != 1 - u.side || !u.touches(s)) return;
        if (s.kind == 0) {
            ++events[s.side].demolished;
            events[u.side].denied += std::min(s.a, s.gold);
            s.clear();
        } else if (u.type == -1 && s.kind == 2)
            s.clear();
    }

    void spawn(Site& s) {
        int p = s.side, k = s.b;
        ++events[p].spawned;
        for (int i = 0; i < royale::batch[k]; ++i) {
            double offset = p ? -i : i;
            Point pos = (s + Point{offset, offset}).towards(q[1 - p], 30);
            if (spec.spawnJitterPx > 0) {
                int eventIdx = spawnEvents[p]++;
                Displacement jitter = spawnPerturbation(
                    effectiveSeed, p, turn, eventIdx, spec.spawnJitterPx, spec.driftDomain);
                pos.x += jitter.dx;
                pos.y += jitter.dy;
            }
            creeps[p].push_back(
                {{pos, royale::radius[k], royale::mass[k]}, p, k,
                 k == 0 ? spec.knightHP : k == 1 ? 45 : 200});
        }
        fix(spec.birthPasses);
    }

    void act(Site& s) {
        int p = s.side;
        if (s.kind == 0) {
            int cash = std::min(s.a, s.gold);
            gold[p] += cash;
            events[p].paid += cash;
            s.gold -= cash;
            if (!s.gold) {
                ++events[p].exhausted;
                s.clear();
            }
        } else if (s.kind == 1) {
            Unit* target = nearest(s, 1 - p);
            if (!target || d2(*target, s) >= s.b * s.b) target = &q[1 - p];
            if (d2(*target, s) < s.b * s.b)
                target->hit((target->type == -1 ? 1 : 3) +
                            static_cast<int>((s.b - (std::sqrt(d2(*target, s)) - s.r)) / 200));
            s.a -= 4;
            constexpr double pi = 3.141592653589793;
            if (s.a <= 0)
                s.clear();
            else
                s.b = static_cast<int>(std::sqrt((1000 * s.a + pi * s.r * s.r) / pi));
        } else if (s.kind == 2 && s.a && !--s.a)
            spawn(s);
    }

    void step(const std::array<Order, 2>& orders) {
        std::string names[2];
        int ids[2]{-1, -1};
        for (int p : {0, 1}) {
            events[p] = Events{};
            train(p, orders[p].train);
            if (!fault[p]) ids[p] = action(p, orders[p].action, names[p]);
        }
        if (ids[0] == ids[1]) ids[turn % 2] = -1;
        for (int p : {0, 1})
            if (ids[p] >= 0) build(p, sites[ids[p]], names[p]);
        auto all = bodies();
        std::vector<Unit*> active;
        for (int k : {0, 1, 2})
            for (int p : {0, 1})
                if (!fault[p])
                    for (auto& u : creeps[p])
                        if (u.type == k) active.push_back(&u);
        for (int stepIdx = 0; stepIdx < 5; ++stepIdx) {
            for (auto u : active) move(*u);
            sweep(all, 0, stable ? static_cast<int>(all.size() - sites.size()) : -1);
        }
        for (auto u : active) attack(*u);
        for (auto u : active) {
            demolish(*u);
            u->hit(1);
        }
        for (int p : {0, 1})
            if (!fault[p]) demolish(q[p]);
        for (auto& s : sites) act(s);
        for (int p : {0, 1})
            if (!fault[p]) {
                auto& v = creeps[p];
                v.erase(std::remove_if(v.begin(), v.end(),
                                       [](auto& u) { return !u.hp; }),
                        v.end());
            }
        for (auto b : bodies()) b->set(b->snap());
        ++turn;
    }
};

}  // namespace cr011::physics
