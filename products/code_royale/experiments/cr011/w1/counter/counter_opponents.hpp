// CR-011 Wave 1 DS-1D independent opponent engines.
//
// Two public-observation-only Knight fortress policies live in this header:
//   * HeavyDefenseCounter  - heavy early tower reinforcement (700-800 HP),
//                            compact protected kiting pocket, economical
//                            mines and intermittent Knight counterattacks.
//   * IndependentStressBoss - a separately implemented Boss-style fortress
//                            using potential-field / tangent routing around
//                            site obstacles, back-corner protective mine
//                            reserves and opportunistic safe-exit upgrades.
//
// Both policies derive all state from cr011::PublicView observations and keep
// only their own public observation history.  They are header-only/inline so
// the header is safe to include from multiple translation units, and they do
// not include or call any frozen control, candidate or sibling opponent code.
#pragma once

#include "../../w0/contracts/public_view.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <utility>
#include <vector>

namespace cr011::opponents::counter {

// ===========================================================================
// HeavyDefenseCounter
// ===========================================================================
namespace heavy_detail {

constexpr double kPi = 3.14159265358979323846;

struct Vec2 {
    double x = 0.0;
    double y = 0.0;
};

inline Vec2 operator-(Vec2 a, Vec2 b) { return {a.x - b.x, a.y - b.y}; }
inline Vec2 operator+(Vec2 a, Vec2 b) { return {a.x + b.x, a.y + b.y}; }
inline Vec2 operator*(Vec2 a, double s) { return {a.x * s, a.y * s}; }
inline double length(Vec2 a) { return std::sqrt(a.x * a.x + a.y * a.y); }
inline double dist(Vec2 a, Vec2 b) { return length(a - b); }
inline Vec2 normalize(Vec2 a) {
    const double n = length(a);
    if (n < 1e-9) return {1.0, 0.0};
    return {a.x / n, a.y / n};
}

inline Vec2 sitePos(const PublicSite& s) { return {s.x, s.y}; }
inline Vec2 unitPos(const PublicUnit& u) { return {u.x, u.y}; }

inline bool onBoard(Vec2 p) {
    return p.x >= 33.0 && p.x <= 1887.0 && p.y >= 33.0 && p.y <= 967.0;
}

inline double towerRange(const PublicSite& s) {
    const double hp = s.value > 0 ? static_cast<double>(s.value) : 0.0;
    const double r = static_cast<double>(s.r);
    return std::sqrt(r * r + 1000.0 * hp / kPi);
}

inline bool touchesSite(Vec2 q, const PublicSite& s) {
    return dist(q, sitePos(s)) < static_cast<double>(s.r) + 34.5;
}

inline bool validQueenPoint(Vec2 p, const std::vector<PublicSite>& sites) {
    if (!onBoard(p)) return false;
    for (const auto& s : sites) {
        if (dist(p, sitePos(s)) < static_cast<double>(s.r) + 31.2) return false;
    }
    return true;
}

inline bool validQueenStep(Vec2 from, Vec2 to,
                           const std::vector<PublicSite>& sites) {
    if (!validQueenPoint(to, sites)) return false;
    const Vec2 mid{(from.x + to.x) * 0.5, (from.y + to.y) * 0.5};
    for (const auto& s : sites) {
        if (dist(mid, sitePos(s)) < static_cast<double>(s.r) + 30.4) return false;
    }
    return true;
}

inline std::vector<Vec2> heavyGridPath(Vec2 start, Vec2 goal,
                                        const std::vector<PublicSite>& sites) {
    constexpr int kCols = 64;
    constexpr int kRows = 34;
    constexpr double kCell = 30.0;
    auto cellFree = [&](int c, int r) {
        if (c < 0 || r < 0 || c >= kCols || r >= kRows) return false;
        const Vec2 p{c * kCell + 10.0, r * kCell + 10.0};
        if (!onBoard(p)) return false;
        for (const auto& s : sites) {
            if (dist(p, sitePos(s)) < static_cast<double>(s.r) + 31.2) {
                return false;
            }
        }
        return true;
    };
    auto nearestFree = [&](Vec2 p) {
        const int baseC = static_cast<int>((p.x - 10.0) / kCell);
        const int baseR = static_cast<int>((p.y - 10.0) / kCell);
        int bestC = -1, bestR = -1;
        double bestD = 1e18;
        for (int dc = -8; dc <= 8; ++dc) {
            for (int dr = -8; dr <= 8; ++dr) {
                const int c = baseC + dc;
                const int r = baseR + dr;
                if (!cellFree(c, r)) continue;
                const Vec2 cp{c * kCell + 10.0, r * kCell + 10.0};
                const double d = dist(cp, p);
                if (d < bestD) {
                    bestD = d;
                    bestC = c;
                    bestR = r;
                }
            }
        }
        return std::pair<int, int>{bestC, bestR};
    };
    const auto sc = nearestFree(start);
    const auto gc = nearestFree(goal);
    if (sc.first < 0 || gc.first < 0) return {};
    const int startIdx = sc.second * kCols + sc.first;
    const int goalIdx = gc.second * kCols + gc.first;
    std::vector<int> parent(static_cast<std::size_t>(kCols * kRows), -1);
    std::vector<int> queue;
    queue.reserve(512);
    parent[static_cast<std::size_t>(startIdx)] = startIdx;
    queue.push_back(startIdx);
    const int dc[4] = {1, -1, 0, 0};
    const int dr[4] = {0, 0, 1, -1};
    bool reached = false;
    for (std::size_t head = 0; head < queue.size() && !reached; ++head) {
        const int cur = queue[head];
        if (cur == goalIdx) {
            reached = true;
            break;
        }
        const int cc = cur % kCols;
        const int cr = cur / kCols;
        for (int k = 0; k < 4; ++k) {
            const int nc = cc + dc[k];
            const int nr = cr + dr[k];
            if (!cellFree(nc, nr)) continue;
            const int ni = nr * kCols + nc;
            if (parent[static_cast<std::size_t>(ni)] != -1) continue;
            parent[static_cast<std::size_t>(ni)] = cur;
            queue.push_back(ni);
        }
    }
    if (!reached) return {};
    std::vector<Vec2> rev;
    int cur = goalIdx;
    while (cur != startIdx) {
        const int cc = cur % kCols;
        const int cr = cur / kCols;
        rev.push_back({cc * kCell + 10.0, cr * kCell + 10.0});
        cur = parent[static_cast<std::size_t>(cur)];
        if (cur < 0) return {};
    }
    std::reverse(rev.begin(), rev.end());
    rev.push_back(goal);
    return rev;
}

inline const PublicUnit* findQueen(const PublicView& view, int side) {
    for (const auto& u : view.units) {
        if (u.side == side && u.type == -1) return &u;
    }
    return nullptr;
}

inline const PublicSite* findSite(const PublicView& view, int id) {
    for (const auto& s : view.sites) {
        if (s.id == id) return &s;
    }
    return nullptr;
}

inline double nearestKnightDistance(const PublicView& view, Vec2 pos) {
    double best = 1e9;
    for (const auto& u : view.units) {
        if (u.side == 1 && u.type == 0) {
            best = std::min(best, dist(pos, unitPos(u)));
        }
    }
    return best;
}

inline double nearestEnemyUnitDistance(const PublicView& view, Vec2 pos) {
    double best = 1e9;
    for (const auto& u : view.units) {
        if (u.side == 1) best = std::min(best, dist(pos, unitPos(u)));
    }
    return best;
}

inline double nearestEnemyDistance(const PublicView& view, Vec2 pos) {
    double best = 1e9;
    for (const auto& u : view.units) {
        if (u.side == 1) best = std::min(best, dist(pos, unitPos(u)));
    }
    return best;
}

enum class GoalRole {
    None,
    NewMine,
    UpgradeMine,
    KnightBarracks,
    NewTower,
    RepairTower
};

struct Goal {
    GoalRole role = GoalRole::None;
    int site = -1;
    BuildKind kind = BuildKind::Mine;
    int minTurn = 1;
};

inline bool roleUsesEmptySite(GoalRole role) {
    return role == GoalRole::NewMine || role == GoalRole::KnightBarracks ||
           role == GoalRole::NewTower;
}

// Radial-pocket policy for HeavyDefenseCounter: candidate retreat points are
// sampled around friendly towers and the home corner; the highest-safety point
// inside overlapping tower coverage is selected.
inline bool heavySegmentBlocked(Vec2 from, Vec2 to,
                                 const std::vector<PublicSite>& sites) {
    const Vec2 d = to - from;
    const double len2 = d.x * d.x + d.y * d.y;
    if (len2 < 1e-6) return false;
    for (const auto& s : sites) {
        const Vec2 c = sitePos(s);
        double t = ((c.x - from.x) * d.x + (c.y - from.y) * d.y) / len2;
        t = std::max(0.0, std::min(1.0, t));
        const Vec2 proj{from.x + d.x * t, from.y + d.y * t};
        if (dist(c, proj) < static_cast<double>(s.r) + 19.0) return true;
    }
    return false;
}

inline Vec2 heavyPocketTarget(const PublicView& view, Vec2 q, Vec2 home) {
    std::vector<const PublicSite*> towers;
    std::vector<Vec2> points;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1 && s.value > 0) {
            towers.push_back(&s);
            const Vec2 c = sitePos(s);
            const std::array<double, 5> rings = {
                35.0, 80.0, 125.0, 170.0,
                static_cast<double>(s.r) + 33.5};
            for (double radius : rings) {
                const int spokes = 16;
                for (int k = 0; k < spokes; ++k) {
                    const double a = 2.0 * kPi * static_cast<double>(k) /
                                     static_cast<double>(spokes);
                    const Vec2 p{c.x + std::cos(a) * radius,
                                 c.y + std::sin(a) * radius};
                    if (onBoard(p)) points.push_back(p);
                }
            }
        }
    }
    for (const auto& s : view.sites) {
        if (dist(sitePos(s), home) > 700.0) continue;
        const Vec2 c = sitePos(s);
        const double radius = static_cast<double>(s.r) + 33.5;
        for (int k = 0; k < 12; ++k) {
            const double a = 2.0 * kPi * static_cast<double>(k) / 12.0;
            const Vec2 p{c.x + std::cos(a) * radius,
                         c.y + std::sin(a) * radius};
            if (onBoard(p)) points.push_back(p);
        }
    }
    for (int ring = 0; ring < 2; ++ring) {
        const double radius = 40.0 + static_cast<double>(ring) * 70.0;
        for (int k = 0; k < 12; ++k) {
            const double a = 2.0 * kPi * static_cast<double>(k) / 12.0;
            const Vec2 p{home.x + std::cos(a) * radius,
                         home.y + std::sin(a) * radius};
            if (onBoard(p)) points.push_back(p);
        }
    }
    if (points.empty()) points.push_back(q);

    Vec2 best = q;
    double bestScore = -1e18;
    for (std::size_t i = 0; i < points.size(); ++i) {
        const Vec2 p = points[i];
        if (!validQueenPoint(p, view.sites)) continue;
        int cover = 0;
        double avoidPenalty = 0.0;
        for (const auto* t : towers) {
            if (dist(p, sitePos(*t)) <= towerRange(*t) * 0.96) ++cover;
        }
        for (const auto& s : view.sites) {
            if (s.side == 1 && s.kind == 1 && s.value > 0 &&
                dist(p, sitePos(s)) < towerRange(s) * 1.04) {
                avoidPenalty += 260.0;
            }
        }
        double knightDist = 700.0;
        double blockedBonus = 0.0;
        for (const auto& u : view.units) {
            if (u.side != 1 || u.type != 0) continue;
            const Vec2 up = unitPos(u);
            if (heavySegmentBlocked(up, p, view.sites)) {
                blockedBonus += 900.0;
            } else {
                knightDist = std::min(knightDist, dist(up, p));
            }
        }
        const double enemyQueenDist = nearestEnemyDistance(view, p);
        const double coverBonus = 120.0 * static_cast<double>(cover);
        const double score = coverBonus + blockedBonus +
                             std::min(knightDist, 500.0) * 1.20 +
                             std::min(enemyQueenDist, 400.0) * 0.15 -
                             avoidPenalty - dist(p, home) * 0.25;
        if (score > bestScore) {
            bestScore = score;
            best = p;
        }
    }
    return best;
}

inline int heavyCoverCount(const PublicView& view, Vec2 p) {
    int cover = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1 && s.value > 0 &&
            dist(p, sitePos(s)) <= towerRange(s) * 0.96) {
            ++cover;
        }
    }
    return cover;
}

inline Vec2 heavyStepToward(const PublicView& view, Vec2 from, Vec2 target,
                            bool threatened, const Vec2* recent,
                            int recentCount) {
    if (dist(from, target) <= 60.0 && validQueenStep(from, target, view.sites)) {
        return target;
    }
    const int dirs = 16;
    Vec2 best = from;
    double bestScore = 1e18;
    bool found = false;
    const double step = 60.0;
    for (int k = 0; k < dirs; ++k) {
        const double a = 2.0 * kPi * static_cast<double>(k) /
                         static_cast<double>(dirs);
        const Vec2 cand{from.x + std::cos(a) * step,
                        from.y + std::sin(a) * step};
        if (!validQueenStep(from, cand, view.sites)) continue;
        double score = dist(cand, target);
        for (int h = 0; h < recentCount; ++h) {
            if (dist(cand, recent[h]) < 12.0) score += 650.0;
        }
        if (threatened) {
            // Target-only tangential steering around site obstacles.
            for (const auto& s : view.sites) {
                const double clearance =
                    dist(cand, sitePos(s)) - static_cast<double>(s.r) - 30.0;
                if (clearance < 22.0) score += (22.0 - clearance) * 0.3;
            }
        } else {
            for (const auto& s : view.sites) {
                if (s.side == 1 && s.kind == 1 && s.value > 0 &&
                    dist(cand, sitePos(s)) < towerRange(s) * 1.04) {
                    score += 85.0;
                }
            }
        }
        if (!found || score < bestScore) {
            bestScore = score;
            best = cand;
            found = true;
        }
    }
    return found ? best : from;
}

}  // namespace heavy_detail

class HeavyDefenseCounter final : public cr011::IOpponent {
public:
    cr011::Decision play(const cr011::PublicView& view) override {
        using namespace heavy_detail;

        Decision decision;
        const PublicUnit* ownQueen = findQueen(view, 0);
        const PublicUnit* enemyQueen = findQueen(view, 1);
        if (ownQueen == nullptr) {
            decision.queen = QueenAction::wait();
            return decision;
        }
        const Vec2 q = unitPos(*ownQueen);
        if (!initialized_) {
            initialized_ = true;
            home_ = q;
        }
        const Vec2 home = home_;
        const Vec2 enemyPos = enemyQueen ? unitPos(*enemyQueen) : Vec2{1720, 800};
        recent_[recentNext_] = q;
        recentNext_ = (recentNext_ + 1) % kRecentCap;
        if (recentCount_ < kRecentCap) ++recentCount_;

        decision.train = chooseTraining(view);

        // Track the first tower we build; it is our primary fortification.
        if (primaryTower_ < 0) {
            const PublicSite* lowest = nullptr;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 1) {
                    if (lowest == nullptr || s.id < lowest->id) lowest = &s;
                }
            }
            if (lowest) primaryTower_ = lowest->id;
        }

        const Goal goal = chooseGoal(view, home, q, enemyPos);
        const double dangerRadius =
            (ownQueen->hp <= 30 ? 150.0 : 42.0);
        const bool threatened = nearestKnightDistance(view, q) < dangerRadius;

        const PublicSite* site = goal.site >= 0 ? findSite(view, goal.site)
                                                : nullptr;
        if (threatened) {
            const double nearestKnight = nearestKnightDistance(view, q);
            travelGoal_ = -1;
            const bool buildableGoal =
                goal.role != GoalRole::None && goal.role != GoalRole::NewMine
                    ? true
                    : goal.role == GoalRole::NewMine;
            if (site != nullptr && buildableGoal &&
                touchesSite(q, *site) && view.turn >= goal.minTurn &&
                nearestKnight > (ownQueen->hp <= 20 ? 65.0 : 22.0)) {
                travelGoal_ = -1;
                decision.queen = QueenAction::build_at(goal.site, goal.kind);
                return decision;
            }
            const bool continueMacro =
                site != nullptr && nearestKnight > 150.0;
            if (!continueMacro) {
                const Vec2 pocket = heavyPocketTarget(view, q, home);
                if (dist(q, pocket) > 16.0) {
                    const Vec2 next = heavyStepToward(view, q, pocket, true, recent_.data(), recentCount_);
                    decision.queen = movePoint(next, q);
                } else {
                    const Vec2 next = heavyStepToward(view, q, pocket, true, recent_.data(), recentCount_);
                    if (dist(next, q) >= 1.0) {
                        decision.queen = movePoint(next, q);
                    } else {
                        decision.queen = QueenAction::wait();
                    }
                }
                return decision;
            }
        }

        if (goal.role == GoalRole::None || goal.site < 0) {
            decision.queen = QueenAction::wait();
            return decision;
        }
        if (site == nullptr) {
            decision.queen = QueenAction::wait();
            return decision;
        }

        if (view.turn == 1) {
            // Explicit T1 mine request; it either completes immediately when
            // the starting Queen touches the site or travels once into range.
            decision.queen = QueenAction::build_at(goal.site, BuildKind::Mine);
            return decision;
        }

        if (touchesSite(q, *site)) {
            if (view.turn < goal.minTurn) {
                decision.queen = QueenAction::wait();
            } else {
                travelGoal_ = -1;
                decision.queen = QueenAction::build_at(goal.site, goal.kind);
            }
            return decision;
        }

        const Vec2 c = sitePos(*site);
        Vec2 away = home - c;
        if (length(away) < static_cast<double>(site->r) + 35.0) away = q - c;
        if (length(away) < 1e-6) away = {1.0, 0.0};
        const Vec2 approach =
            c + normalize(away) * (static_cast<double>(site->r) + 33.0);
        Vec2 target = approach;
        if (dist(q, approach) <= 60.0 &&
            validQueenStep(q, approach, view.sites)) {
            target = approach;
        }
        if (dist(q, target) <= 60.0 &&
            validQueenStep(q, target, view.sites)) {
            decision.queen = movePoint(target, q);
            travelGoal_ = -1;
            return decision;
        }
        if (travelGoal_ != goal.site || travelPath_.empty()) {
            travelGoal_ = goal.site;
            travelPath_ = heavyGridPath(q, target, view.sites);
            travelIdx_ = 0;
        }
        Vec2 road = target;
        if (!travelPath_.empty()) {
            while (travelIdx_ < travelPath_.size() &&
                   dist(q, travelPath_[travelIdx_]) < 18.0) {
                ++travelIdx_;
            }
            if (travelIdx_ < travelPath_.size()) {
                std::size_t look = travelIdx_;
                for (int step = 0; step < 2 && look + 1 < travelPath_.size();
                     ++step) {
                    if (dist(q, travelPath_[look + 1]) <= 62.0 &&
                        validQueenStep(q, travelPath_[look + 1], view.sites)) {
                        ++look;
                    } else {
                        break;
                    }
                }
                travelIdx_ = look;
                road = travelPath_[look];
            }
        }
        if (dist(q, road) > 5.0 && dist(q, road) <= 60.0 &&
            validQueenStep(q, road, view.sites)) {
            decision.queen = movePoint(road, q);
            return decision;
        }
        if (dist(q, road) <= 5.0) road = target;
        Vec2 next = heavyStepToward(view, q, road, threatened,
                                    recent_.data(), recentCount_);
        if (dist(next, q) < 1.0) {
            next = heavyStepToward(view, q, target, threatened,
                                   recent_.data(), recentCount_);
        }
        if (dist(next, q) < 1.0) {
            if (validQueenStep(q, approach, view.sites)) {
                decision.queen = movePoint(approach, q);
            } else {
                decision.queen = QueenAction::wait();
            }
        } else {
            decision.queen = movePoint(next, q);
        }
        return decision;
    }

private:
    static cr011::QueenAction movePoint(heavy_detail::Vec2 p,
                                        heavy_detail::Vec2 fallback) {
        const double px = std::llround(p.x);
        const double py = std::llround(p.y);
        const double fx = std::llround(fallback.x);
        const double fy = std::llround(fallback.y);
        if (px == fx && py == fy) {
            const double dx = p.x - fallback.x;
            const double dy = p.y - fallback.y;
            if (std::fabs(dx) + std::fabs(dy) < 1e-6) return QueenAction::wait();
            return QueenAction::move(static_cast<int>(std::llround(fallback.x + dx)),
                                     static_cast<int>(std::llround(fallback.y + dy)));
        }
        return QueenAction::move(static_cast<int>(px), static_cast<int>(py));
    }

    static cr011::TrainAction chooseTraining(const cr011::PublicView& view) {
        cr011::TrainAction train;
        if (view.remaining <= 6) return train;
        std::vector<int> ready;
        int barracksCount = 0;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 2 && s.sub == 0) {
                ++barracksCount;
                if (s.value == 0) ready.push_back(s.id);
            }
        }
        std::sort(ready.begin(), ready.end());
        int gold = view.gold;
        (void)barracksCount;
        for (int id : ready) {
            if (gold < 80) break;
            train.sites.push_back(id);
            gold -= 80;
        }
        return train;
    }

    static int lowestIdEmpty(const cr011::PublicView& view) {
        int best = -1;
        for (const auto& s : view.sites) {
            if (s.kind == -1 && s.side != 1) {
                if (best < 0 || s.id < best) best = s.id;
            }
        }
        return best;
    }

    static int pickMineSite(const cr011::PublicView& view,
                            heavy_detail::Vec2 home,
                            heavy_detail::Vec2 enemyPos) {
        using namespace heavy_detail;
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.kind != -1 || s.side == 1 || s.gold == 0) continue;
            const Vec2 c = sitePos(s);
            const double dh = dist(c, home);
            const double de = dist(c, enemyPos);
            const double du = nearestEnemyUnitDistance(view, c);
            const double score =
                dh + (de < 420.0 ? (420.0 - de) * 0.8 : 0.0) +
                (du < 240.0 ? (240.0 - du) * 2.5 : 0.0);
            if (score < bestScore) {
                bestScore = score;
                best = s.id;
            }
        }
        return best < 0 ? lowestIdEmpty(view) : best;
    }

    static int pickK1Site(const cr011::PublicView& view,
                          heavy_detail::Vec2 home,
                          heavy_detail::Vec2 enemyPos) {
        using namespace heavy_detail;
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.kind != -1 || s.side == 1) continue;
            const Vec2 c = sitePos(s);
            const double dh = dist(c, home);
            const double de = dist(c, enemyPos);
            double score = std::fabs(dh - 230.0);
            if (dh > 400.0) score += (dh - 400.0) * 1.6;
            if (de < 430.0) score += (430.0 - de) * 1.4;
            if (score < bestScore) {
                bestScore = score;
                best = s.id;
            }
        }
        return best < 0 ? lowestIdEmpty(view) : best;
    }

    static int pickK2Site(const cr011::PublicView& view,
                          heavy_detail::Vec2 home,
                          heavy_detail::Vec2 enemyPos) {
        using namespace heavy_detail;
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.kind != -1 || s.side == 1) continue;
            const Vec2 c = sitePos(s);
            const double dh = dist(c, home);
            const double de = dist(c, enemyPos);
            double score = std::fabs(dh - 330.0) + 0.22 * de;
            if (dh > 480.0) score += (dh - 480.0) * 1.4;
            if (de < 500.0) score += (500.0 - de) * 2.0;
            if (score < bestScore) {
                bestScore = score;
                best = s.id;
            }
        }
        return best < 0 ? lowestIdEmpty(view) : best;
    }

    static int pickCompactTowerSite(const cr011::PublicView& view,
                                    heavy_detail::Vec2 home,
                                    heavy_detail::Vec2 /*enemyPos*/) {
        using namespace heavy_detail;
        std::vector<Vec2> towers;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1) towers.push_back(sitePos(s));
        }
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.kind != -1 || s.side == 1) continue;
            const Vec2 c = sitePos(s);
            double score = 0.0;
            if (towers.empty()) {
                score = std::fabs(dist(c, home) - 215.0) +
                        0.20 * std::max(0.0, dist(c, home) - 380.0);
            } else {
                double maxEdge = 0.0;
                double sumEdge = 0.0;
                for (const auto& t : towers) {
                    const double d = dist(c, t);
                    maxEdge = std::max(maxEdge, d);
                    sumEdge += d;
                }
                const double meanEdge = sumEdge / static_cast<double>(towers.size());
                score = maxEdge * 1.0 + std::fabs(meanEdge - 260.0) * 0.35 +
                        0.12 * dist(c, home);
                if (maxEdge > 390.0) score += (maxEdge - 390.0) * 1.2;
            }
            if (score < bestScore) {
                bestScore = score;
                best = s.id;
            }
        }
        return best < 0 ? lowestIdEmpty(view) : best;
    }

    static int pickUpgradeMineSite(const cr011::PublicView& view,
                                   heavy_detail::Vec2 home) {
        using namespace heavy_detail;
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 0) continue;
            if (s.cap > 0 && s.value >= s.cap) continue;
            const double score = dist(sitePos(s), home) + 0.05 * s.id;
            if (score < bestScore) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    static int lowestTowerBelow(const cr011::PublicView& view, int maxHp) {
        int best = -1;
        int bestValue = 1000000;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1 && s.value < maxHp) {
                if (s.value < bestValue ||
                    (s.value == bestValue && (best < 0 || s.id < best))) {
                    bestValue = s.value;
                    best = s.id;
                }
            }
        }
        return best;
    }

    heavy_detail::Goal chooseGoal(const cr011::PublicView& view,
                                  heavy_detail::Vec2 home,
                                  heavy_detail::Vec2 /*q*/,
                                  heavy_detail::Vec2 enemyPos) {
        using namespace heavy_detail;
        int ownMines = 0;
        int ownMineRate = 0;
        int ownBarracks = 0;
        int ownTowers = 0;
        const PublicSite* primary = nullptr;
        for (const auto& s : view.sites) {
            if (s.side != 0) continue;
            if (s.kind == 0) {
                ++ownMines;
                ownMineRate += std::max(0, s.value);
            } else if (s.kind == 2 && s.sub == 0) {
                ++ownBarracks;
            } else if (s.kind == 1) {
                ++ownTowers;
                if (s.id == primaryTower_) primary = &s;
            }
        }
        if (primary == nullptr) {
            int minId = 1000000;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 1 && s.id < minId) {
                    minId = s.id;
                    primary = &s;
                }
            }
            if (primary) primaryTower_ = primary->id;
        }

        Goal goal;
        // Opening: one upgraded mine, then K1 as early as possible.
        if (ownMines == 0) {
            goal.role = GoalRole::NewMine;
            goal.site = pickMineSite(view, home, enemyPos);
            goal.kind = BuildKind::Mine;
            return goal;
        }
        if (ownBarracks == 0) {
            if (ownMineRate < 3) {
                const int upgrade = pickUpgradeMineSite(view, home);
                if (upgrade >= 0) {
                    goal.role = GoalRole::UpgradeMine;
                    goal.site = upgrade;
                    goal.kind = BuildKind::Mine;
                    return goal;
                }
            }
            goal.role = GoalRole::KnightBarracks;
            goal.site = pickK1Site(view, home, enemyPos);
            goal.kind = BuildKind::BarracksKnight;
            return goal;
        }
        if (ownTowers == 0) {
            goal.role = GoalRole::NewTower;
            goal.site = pickCompactTowerSite(view, home, enemyPos);
            goal.kind = BuildKind::Tower;
            goal.minTurn = 12;
            return goal;
        }
        // Reinforce the primary tower all the way into the 700-800 band.
        if (primary != nullptr && primary->value < 700) {
            goal.role = GoalRole::RepairTower;
            goal.site = primary->id;
            goal.kind = BuildKind::Tower;
            return goal;
        }
        // Primary tower is already in the 700-800 band.  Add the second mine,
        // compact second tower and K2, then grow mines and the tower system.
        if (ownMines < 2) {
            goal.role = GoalRole::NewMine;
            goal.site = pickMineSite(view, home, enemyPos);
            goal.kind = BuildKind::Mine;
            return goal;
        }
        if (ownTowers < 2) {
            goal.role = GoalRole::NewTower;
            goal.site = pickCompactTowerSite(view, home, enemyPos);
            goal.kind = BuildKind::Tower;
            return goal;
        }
        if (ownTowers < 3) {
            goal.role = GoalRole::NewTower;
            goal.site = pickCompactTowerSite(view, home, enemyPos);
            goal.kind = BuildKind::Tower;
            return goal;
        }
        if (ownBarracks < 2 && view.turn < 195) {
            goal.role = GoalRole::KnightBarracks;
            goal.site = pickK2Site(view, home, enemyPos);
            goal.kind = BuildKind::BarracksKnight;
            return goal;
        }
        if (primary != nullptr && primary->value < 700) {
            goal.role = GoalRole::RepairTower;
            goal.site = primary->id;
            goal.kind = BuildKind::Tower;
            return goal;
        }
        if (ownMines < 3) {
            goal.role = GoalRole::NewMine;
            goal.site = pickMineSite(view, home, enemyPos);
            goal.kind = BuildKind::Mine;
            return goal;
        }
        if (ownMines < 4) {
            goal.role = GoalRole::NewMine;
            goal.site = pickMineSite(view, home, enemyPos);
            goal.kind = BuildKind::Mine;
            return goal;
        }
        if (ownMineRate < 6) {
            const int upgrade = pickUpgradeMineSite(view, home);
            if (upgrade >= 0) {
                goal.role = GoalRole::UpgradeMine;
                goal.site = upgrade;
                goal.kind = BuildKind::Mine;
                return goal;
            }
        }
        if (ownTowers < 4) {
            goal.role = GoalRole::NewTower;
            goal.site = pickCompactTowerSite(view, home, enemyPos);
            goal.kind = BuildKind::Tower;
            return goal;
        }
        const int weakTower = lowestTowerBelow(view, 150);
        if (weakTower >= 0) {
            goal.role = GoalRole::RepairTower;
            goal.site = weakTower;
            goal.kind = BuildKind::Tower;
            return goal;
        }
        if (ownMines < 5) {
            goal.role = GoalRole::NewMine;
            goal.site = pickMineSite(view, home, enemyPos);
            goal.kind = BuildKind::Mine;
            return goal;
        }
        if (ownTowers < 5) {
            goal.role = GoalRole::NewTower;
            goal.site = pickCompactTowerSite(view, home, enemyPos);
            goal.kind = BuildKind::Tower;
            return goal;
        }
        const int maintain = lowestTowerBelow(view, 300);
        if (maintain >= 0) {
            goal.role = GoalRole::RepairTower;
            goal.site = maintain;
            goal.kind = BuildKind::Tower;
            return goal;
        }
        const int upgrade = pickUpgradeMineSite(view, home);
        if (upgrade >= 0) {
            goal.role = GoalRole::UpgradeMine;
            goal.site = upgrade;
            goal.kind = BuildKind::Mine;
            return goal;
        }
        return goal;
    }

    static constexpr int kRecentCap = 8;
    bool initialized_ = false;
    heavy_detail::Vec2 home_{};
    int primaryTower_ = -1;
    std::array<heavy_detail::Vec2, kRecentCap> recent_{};
    int recentCount_ = 0;
    int recentNext_ = 0;
    int travelGoal_ = -1;
    std::vector<heavy_detail::Vec2> travelPath_;
    std::size_t travelIdx_ = 0;
};

// ===========================================================================
// IndependentStressBoss
// ===========================================================================
namespace stress_detail {

constexpr double kPi = 3.14159265358979323846;

struct Point {
    double x = 0.0;
    double y = 0.0;
};

inline Point operator+(Point a, Point b) { return {a.x + b.x, a.y + b.y}; }
inline Point operator-(Point a, Point b) { return {a.x - b.x, a.y - b.y}; }
inline Point operator*(Point a, double s) { return {a.x * s, a.y * s}; }
inline double norm(Point a) { return std::sqrt(a.x * a.x + a.y * a.y); }
inline double distance(Point a, Point b) { return norm(a - b); }
inline Point unit(Point a) {
    const double n = norm(a);
    if (n < 1e-9) return {1.0, 0.0};
    return {a.x / n, a.y / n};
}

inline Point centerOf(const PublicSite& s) { return {s.x, s.y}; }
inline Point positionOf(const PublicUnit& u) { return {u.x, u.y}; }

inline bool withinMap(Point p) {
    return p.x >= 33.0 && p.x <= 1887.0 && p.y >= 33.0 && p.y <= 967.0;
}

inline double coverageRadius(const PublicSite& s) {
    const double hp = s.value > 0 ? static_cast<double>(s.value) : 0.0;
    const double radius = static_cast<double>(s.r);
    return std::sqrt(radius * radius + 1000.0 * hp / kPi);
}

inline bool queenTouches(Point q, const PublicSite& s) {
    return distance(q, centerOf(s)) < static_cast<double>(s.r) + 34.5;
}

inline bool freePoint(Point p, const std::vector<PublicSite>& sites) {
    if (!withinMap(p)) return false;
    for (const auto& s : sites) {
        if (distance(p, centerOf(s)) < static_cast<double>(s.r) + 31.2) {
            return false;
        }
    }
    return true;
}

inline bool freeStep(Point from, Point to, const std::vector<PublicSite>& sites) {
    if (!freePoint(to, sites)) return false;
    const Point half{(from.x + to.x) * 0.5, (from.y + to.y) * 0.5};
    for (const auto& s : sites) {
        if (distance(half, centerOf(s)) < static_cast<double>(s.r) + 30.4) {
            return false;
        }
    }
    return true;
}

inline const PublicUnit* queenFor(const PublicView& view, int side) {
    for (const auto& u : view.units) {
        if (u.side == side && u.type == -1) return &u;
    }
    return nullptr;
}

inline const PublicSite* siteWithId(const PublicView& view, int id) {
    for (const auto& s : view.sites) {
        if (s.id == id) return &s;
    }
    return nullptr;
}

inline bool stressSegmentBlocked(Point from, Point to,
                                  const std::vector<PublicSite>& sites) {
    const Point d = to - from;
    const double len2 = d.x * d.x + d.y * d.y;
    if (len2 < 1e-6) return false;
    for (const auto& s : sites) {
        const Point c = centerOf(s);
        double t = ((c.x - from.x) * d.x + (c.y - from.y) * d.y) / len2;
        t = std::max(0.0, std::min(1.0, t));
        const Point proj{from.x + d.x * t, from.y + d.y * t};
        if (distance(c, proj) < static_cast<double>(s.r) + 19.0) return true;
    }
    return false;
}

inline double nearestHostileUnitDistance(const PublicView& view, Point p) {
    double best = 1e9;
    for (const auto& u : view.units) {
        if (u.side == 1) best = std::min(best, distance(p, positionOf(u)));
    }
    return best;
}

inline int friendlyCoverCount(const PublicView& view, Point p) {
    int cover = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1 && s.value > 0 &&
            distance(p, centerOf(s)) <= coverageRadius(s) * 0.96) {
            ++cover;
        }
    }
    return cover;
}

inline std::vector<Point> stressGridPath(Point start, Point goal,
                                        const std::vector<PublicSite>& sites) {
    constexpr int kCols = 64;
    constexpr int kRows = 34;
    constexpr double kCell = 30.0;
    auto cellFree = [&](int c, int r) {
        if (c < 0 || r < 0 || c >= kCols || r >= kRows) return false;
        const Point p{c * kCell + 10.0, r * kCell + 10.0};
        if (!withinMap(p)) return false;
        for (const auto& s : sites) {
            if (distance(p, centerOf(s)) < static_cast<double>(s.r) + 31.2) {
                return false;
            }
        }
        return true;
    };
    auto nearestFree = [&](Point p) {
        const int baseC = static_cast<int>((p.x - 10.0) / kCell);
        const int baseR = static_cast<int>((p.y - 10.0) / kCell);
        int bestC = -1, bestR = -1;
        double bestD = 1e18;
        for (int dc = -8; dc <= 8; ++dc) {
            for (int dr = -8; dr <= 8; ++dr) {
                const int c = baseC + dc;
                const int r = baseR + dr;
                if (!cellFree(c, r)) continue;
                const Point cp{c * kCell + 10.0, r * kCell + 10.0};
                const double d = distance(cp, p);
                if (d < bestD) {
                    bestD = d;
                    bestC = c;
                    bestR = r;
                }
            }
        }
        return std::pair<int, int>{bestC, bestR};
    };
    const auto sc = nearestFree(start);
    const auto gc = nearestFree(goal);
    if (sc.first < 0 || gc.first < 0) return {};
    const int startIdx = sc.second * kCols + sc.first;
    const int goalIdx = gc.second * kCols + gc.first;
    std::vector<int> parent(static_cast<std::size_t>(kCols * kRows), -1);
    std::vector<int> queue;
    queue.reserve(512);
    parent[static_cast<std::size_t>(startIdx)] = startIdx;
    queue.push_back(startIdx);
    const int dc[4] = {1, -1, 0, 0};
    const int dr[4] = {0, 0, 1, -1};
    bool reached = false;
    for (std::size_t head = 0; head < queue.size() && !reached; ++head) {
        const int cur = queue[head];
        if (cur == goalIdx) {
            reached = true;
            break;
        }
        const int cc = cur % kCols;
        const int cr = cur / kCols;
        for (int k = 0; k < 4; ++k) {
            const int nc = cc + dc[k];
            const int nr = cr + dr[k];
            if (!cellFree(nc, nr)) continue;
            const int ni = nr * kCols + nc;
            if (parent[static_cast<std::size_t>(ni)] != -1) continue;
            parent[static_cast<std::size_t>(ni)] = cur;
            queue.push_back(ni);
        }
    }
    if (!reached) return {};
    std::vector<Point> rev;
    int cur = goalIdx;
    while (cur != startIdx) {
        const int cc = cur % kCols;
        const int cr = cur / kCols;
        rev.push_back({cc * kCell + 10.0, cr * kCell + 10.0});
        cur = parent[static_cast<std::size_t>(cur)];
        if (cur < 0) return {};
    }
    std::reverse(rev.begin(), rev.end());
    rev.push_back(goal);
    return rev;
}

inline double knightProximity(const PublicView& view, Point p) {
    double best = 1e9;
    for (const auto& u : view.units) {
        if (u.side == 1 && u.type == 0) {
            best = std::min(best, distance(p, positionOf(u)));
        }
    }
    return best;
}

inline double hostileProximity(const PublicView& view, Point p) {
    double best = 1e9;
    for (const auto& u : view.units) {
        if (u.side == 1) best = std::min(best, distance(p, positionOf(u)));
    }
    return best;
}

enum class Task {
    None,
    ReserveMine,
    MineUpgrade,
    K1,
    TowerBuild,
    TowerRepair,
    MineExpand,
    K2
};

struct Plan {
    Task task = Task::None;
    int site = -1;
    BuildKind kind = BuildKind::Mine;
    int minTurn = 1;
};

// Potential-field safe-pocket selection: sample the tower-covered Voronoi-like
// region around friendly towers and the back corner, then pick the point with
// the best combination of overlapping coverage and separation from hostiles.
inline Point safePocket(const PublicView& view, Point home) {
    std::vector<const PublicSite*> friendlyTowers;
    std::vector<Point> samples;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1 && s.value > 0) {
            friendlyTowers.push_back(&s);
            const Point c = centerOf(s);
            const std::array<double, 5> rings = {
                30.0, 72.0, 114.0, 156.0,
                static_cast<double>(s.r) + 33.5};
            for (double r : rings) {
                for (int k = 0; k < 16; ++k) {
                    const double a = 2.0 * kPi * static_cast<double>(k) / 16.0;
                    const Point p{c.x + std::cos(a) * r,
                                  c.y + std::sin(a) * r};
                    if (withinMap(p)) samples.push_back(p);
                }
            }
        }
    }
    for (const auto& s : view.sites) {
        if (distance(centerOf(s), home) > 700.0) continue;
        const Point c = centerOf(s);
        const double r = static_cast<double>(s.r) + 33.5;
        for (int k = 0; k < 12; ++k) {
            const double a = 2.0 * kPi * static_cast<double>(k) / 12.0;
            const Point p{c.x + std::cos(a) * r,
                          c.y + std::sin(a) * r};
            if (withinMap(p)) samples.push_back(p);
        }
    }
    for (int ring = 0; ring < 2; ++ring) {
        const double r = 45.0 + static_cast<double>(ring) * 65.0;
        for (int k = 0; k < 16; ++k) {
            const double a = 2.0 * kPi * static_cast<double>(k) / 16.0;
            const Point p{home.x + std::cos(a) * r,
                          home.y + std::sin(a) * r};
            if (withinMap(p)) samples.push_back(p);
        }
    }
    if (samples.empty()) samples.push_back(home);

    Point best = home;
    double bestValue = -1e18;
    for (std::size_t i = 0; i < samples.size(); ++i) {
        const Point p = samples[i];
        if (!freePoint(p, view.sites)) continue;
        int cover = 0;
        for (const auto* t : friendlyTowers) {
            if (distance(p, centerOf(*t)) <= coverageRadius(*t) * 0.95) {
                ++cover;
            }
        }
        int enemyCover = 0;
        for (const auto& s : view.sites) {
            if (s.side == 1 && s.kind == 1 && s.value > 0 &&
                distance(p, centerOf(s)) <= coverageRadius(s) * 1.05) {
                ++enemyCover;
            }
        }
        const double coverValue = 100.0 * static_cast<double>(cover);
        double knightSpace = 600.0;
        double blockedBonus = 0.0;
        for (const auto& u : view.units) {
            if (u.side != 1 || u.type != 0) continue;
            const Point up = positionOf(u);
            if (stressSegmentBlocked(up, p, view.sites)) {
                blockedBonus += 900.0;
            } else {
                knightSpace = std::min(knightSpace, distance(up, p));
            }
        }
        const double enemySpace =
            std::min(hostileProximity(view, p), 350.0) * 0.15;
        const double value = coverValue + blockedBonus +
                             std::min(knightSpace, 460.0) * 1.20 +
                             enemySpace -
                             static_cast<double>(enemyCover) * 450.0 -
                             distance(p, home) * 0.25;
        if (value > bestValue) {
            bestValue = value;
            best = p;
        }
    }
    return best;
}

// Potential-field + tangent steering step.  Candidate headings that collide
// with site disks are rejected, so the chosen heading is a tangent around
// blocking sites toward the field target.
inline Point potentialStep(const PublicView& view, Point from, Point target,
                           bool evading, const Point* recent,
                           int recentCount) {
    if (distance(from, target) <= 60.0 &&
        freeStep(from, target, view.sites)) {
        return target;
    }
    const int headings = 16;
    const double step = 60.0;
    Point best = from;
    double bestCost = 1e18;
    bool haveBest = false;
    for (int k = 0; k < headings; ++k) {
        const double angle = 2.0 * kPi * static_cast<double>(k) /
                             static_cast<double>(headings);
        Point cand{from.x + std::cos(angle) * step,
                   from.y + std::sin(angle) * step};
        if (!freeStep(from, cand, view.sites)) continue;
        double cost = distance(cand, target);
        for (int h = 0; h < recentCount; ++h) {
            if (distance(cand, recent[h]) < 12.0) cost += 650.0;
        }
        // Site repulsion field, with the target's own approach region stronger.
        for (const auto& s : view.sites) {
            const double clearance =
                distance(cand, centerOf(s)) - static_cast<double>(s.r) - 30.0;
            if (clearance < 55.0) {
                cost += (55.0 - clearance) * (evading ? 0.35 : 0.55);
            }
        }
        // Enemy tower danger field.
        for (const auto& s : view.sites) {
            if (s.side == 1 && s.kind == 1 && s.value > 0 &&
                distance(cand, centerOf(s)) < coverageRadius(s) * 1.06) {
                cost += evading ? 320.0 : 170.0;
            }
        }
        if (evading) {
            // Target-only tangential steering; the safe pocket already encodes
            // obstacle blocking and threat separation.
            for (const auto& s : view.sites) {
                const double clearance =
                    distance(cand, centerOf(s)) - static_cast<double>(s.r) - 30.0;
                if (clearance < 22.0) cost += (22.0 - clearance) * 0.3;
            }
        } else {
            for (const auto& u : view.units) {
                if (u.side != 1 || u.type != 0) continue;
                const Point up = positionOf(u);
                const double d = distance(cand, up);
                if (d < 220.0) cost += (220.0 - d) * 1.0;
            }
        }
        // Boundary field.
        const double edge = std::min(
            std::min(cand.x - 33.0, 1887.0 - cand.x),
            std::min(cand.y - 33.0, 967.0 - cand.y));
        if (edge < 55.0) cost += (55.0 - edge) * 2.0;

        if (!haveBest || cost < bestCost) {
            bestCost = cost;
            best = cand;
            haveBest = true;
        }
    }
    return haveBest ? best : from;
}

}  // namespace stress_detail

class IndependentStressBoss final : public cr011::IOpponent {
public:
    cr011::Decision play(const cr011::PublicView& view) override {
        using namespace stress_detail;

        Decision decision;
        const PublicUnit* ownQueen = queenFor(view, 0);
        const PublicUnit* enemyQueen = queenFor(view, 1);
        if (ownQueen == nullptr) {
            decision.queen = QueenAction::wait();
            return decision;
        }
        const Point q = positionOf(*ownQueen);
        if (!ready_) {
            ready_ = true;
            home_ = q;
        }
        const Point home = home_;
        const Point enemyPos = enemyQueen ? positionOf(*enemyQueen)
                                          : Point{1720.0, 800.0};
        recent_[recentNext_] = q;
        recentNext_ = (recentNext_ + 1) % kRecentCap;
        if (recentCount_ < kRecentCap) ++recentCount_;

        decision.train = collectTraining(view);

        if (reserveMineId_ < 0) {
            const PublicSite* nearest = nullptr;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 0) {
                    if (nearest == nullptr ||
                        distance(centerOf(s), home) <
                            distance(centerOf(*nearest), home)) {
                        nearest = &s;
                    }
                }
            }
            if (nearest) reserveMineId_ = nearest->id;
        }

        const Plan plan = makePlan(view, home, enemyPos);
        const double proximity = knightProximity(view, q);
        const bool evading = proximity < (ownQueen->hp <= 30 ? 150.0 : 42.0);

        if (evading) {
            const PublicSite* goalSite = plan.site >= 0
                                             ? siteWithId(view, plan.site)
                                             : nullptr;
            const bool buildablePlan = plan.task != Task::None;
            if (goalSite != nullptr && buildablePlan &&
                queenTouches(q, *goalSite) && view.turn >= plan.minTurn &&
                proximity > (ownQueen->hp <= 20 ? 65.0 : 22.0)) {
                travelGoal_ = -1;
                decision.queen = QueenAction::build_at(plan.site, plan.kind);
                return decision;
            }
            const bool continueMacro =
                goalSite != nullptr && proximity > 150.0;
            if (!continueMacro) {
                travelGoal_ = -1;
                const Point pocket = safePocket(view, home);
                Point next = potentialStep(view, q, pocket, true, recent_.data(), recentCount_);
                if (distance(next, q) < 1.0) {
                    decision.queen = QueenAction::wait();
                } else {
                    decision.queen = moveTo(next, q);
                }
                return decision;
            }
        }

        if (view.turn == 1) {
            const int site = chooseReserveMine(view, home, enemyPos);
            if (site >= 0) {
                decision.queen = QueenAction::build_at(site, BuildKind::Mine);
                return decision;
            }
        }

        if (plan.task == Task::None || plan.site < 0) {
            decision.queen = QueenAction::wait();
            return decision;
        }
        const PublicSite* site = siteWithId(view, plan.site);
        if (site == nullptr) {
            decision.queen = QueenAction::wait();
            return decision;
        }
        if (queenTouches(q, *site)) {
            if (view.turn < plan.minTurn) {
                decision.queen = QueenAction::wait();
            } else {
                travelGoal_ = -1;
                decision.queen = QueenAction::build_at(plan.site, plan.kind);
            }
            return decision;
        }
        const Point c = centerOf(*site);
        Point radial = home - c;
        if (norm(radial) < static_cast<double>(site->r) + 35.0) radial = q - c;
        if (norm(radial) < 1e-6) radial = {1.0, 0.0};
        const Point approach =
            c + unit(radial) * (static_cast<double>(site->r) + 33.0);
        if (distance(q, approach) <= 60.0 &&
            freeStep(q, approach, view.sites)) {
            decision.queen = moveTo(approach, q);
            travelGoal_ = -1;
            return decision;
        }
        if (travelGoal_ != plan.site || travelPath_.empty()) {
            travelGoal_ = plan.site;
            travelPath_ = stressGridPath(q, approach, view.sites);
            travelIdx_ = 0;
        }
        Point road = approach;
        if (!travelPath_.empty()) {
            while (travelIdx_ < travelPath_.size() &&
                   distance(q, travelPath_[travelIdx_]) < 18.0) {
                ++travelIdx_;
            }
            if (travelIdx_ < travelPath_.size()) {
                std::size_t look = travelIdx_;
                for (int step = 0; step < 2 && look + 1 < travelPath_.size();
                     ++step) {
                    if (distance(q, travelPath_[look + 1]) <= 62.0 &&
                        freeStep(q, travelPath_[look + 1], view.sites)) {
                        ++look;
                    } else {
                        break;
                    }
                }
                travelIdx_ = look;
                road = travelPath_[look];
            }
        }
        if (distance(q, road) > 5.0 && distance(q, road) <= 60.0 &&
            freeStep(q, road, view.sites)) {
            decision.queen = moveTo(road, q);
            return decision;
        }
        if (distance(q, road) <= 5.0) road = approach;
        Point next = potentialStep(view, q, road, false, recent_.data(), recentCount_);
        if (distance(next, q) < 1.0) {
            next = potentialStep(view, q, approach, false, recent_.data(), recentCount_);
        }
        if (distance(next, q) < 1.0) {
            if (freePoint(approach, view.sites)) {
                decision.queen = moveTo(approach, q);
            } else {
                decision.queen = QueenAction::wait();
            }
        } else {
            decision.queen = moveTo(next, q);
        }
        return decision;
    }

private:
    static cr011::QueenAction moveTo(stress_detail::Point p,
                                     stress_detail::Point old) {
        const long long x = std::llround(p.x);
        const long long y = std::llround(p.y);
        const long long ox = std::llround(old.x);
        const long long oy = std::llround(old.y);
        if (x == ox && y == oy) return QueenAction::wait();
        return QueenAction::move(static_cast<int>(x), static_cast<int>(y));
    }

    static cr011::TrainAction collectTraining(const cr011::PublicView& view) {
        cr011::TrainAction action;
        if (view.remaining <= 6) return action;
        std::vector<int> sites;
        int barracksCount = 0;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 2 && s.sub == 0) {
                ++barracksCount;
                if (s.value == 0) sites.push_back(s.id);
            }
        }
        std::sort(sites.begin(), sites.end());
        (void)barracksCount;
        int available = view.gold;
        for (int id : sites) {
            if (available < 80) break;
            action.sites.push_back(id);
            available -= 80;
        }
        return action;
    }

    static int firstFreeSite(const cr011::PublicView& view) {
        for (const auto& s : view.sites) {
            if (s.kind == -1 && s.side != 1) return s.id;
        }
        return -1;
    }

    static int chooseReserveMine(const cr011::PublicView& view,
                                 stress_detail::Point home,
                                 stress_detail::Point enemyPos) {
        using namespace stress_detail;
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.kind != -1 || s.side == 1 || s.gold == 0) continue;
            const Point c = centerOf(s);
            const double dh = distance(c, home);
            const double de = distance(c, enemyPos);
            const double du = nearestHostileUnitDistance(view, c);
            double score = dh;
            if (de < 480.0) score += (480.0 - de) * 0.75;
            if (du < 240.0) score += (240.0 - du) * 2.5;
            if (score < bestScore) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best < 0) {
            for (const auto& s : view.sites) {
                if (s.kind == -1 && s.side != 1 && s.gold != 0) {
                    best = s.id;
                    break;
                }
            }
        }
        if (best < 0) best = firstFreeSite(view);
        return best;
    }

    static int chooseK1Site(const cr011::PublicView& view,
                            stress_detail::Point home,
                            stress_detail::Point enemyPos) {
        using namespace stress_detail;
        std::vector<const PublicSite*> empties;
        for (const auto& s : view.sites) {
            if (s.kind == -1 && s.side != 1) empties.push_back(&s);
        }
        std::sort(empties.begin(), empties.end(),
                  [&](const PublicSite* a, const PublicSite* b) {
                      const double da = distance(centerOf(*a), home);
                      const double db = distance(centerOf(*b), home);
                      if (da != db) return da < db;
                      return a->id < b->id;
                  });
        int best = -1;
        double bestScore = 1e18;
        for (const PublicSite* k : empties) {
            const Point kc = centerOf(*k);
            const double dh = distance(kc, home);
            const double de = distance(kc, enemyPos);
            double timing = std::fabs(dh - 330.0);
            if (dh > 520.0) timing += (dh - 520.0) * 1.6;
            if (de < 430.0) timing += (430.0 - de) * 1.8;
            std::vector<const PublicSite*> others;
            for (const PublicSite* s : empties) {
                if (s->id != k->id && others.size() < 8) others.push_back(s);
            }
            double triadCost = 1e9;
            double triadMax = 500.0;
            double triadNearK = 300.0;
            for (std::size_t i = 0; i < others.size(); ++i) {
                for (std::size_t j = i + 1; j < others.size(); ++j) {
                    for (std::size_t l = j + 1; l < others.size(); ++l) {
                        const Point a = centerOf(*others[i]);
                        const Point b = centerOf(*others[j]);
                        const Point c = centerOf(*others[l]);
                        const double e1 = distance(a, b);
                        const double e2 = distance(a, c);
                        const double e3 = distance(b, c);
                        const double maxEdge = std::max(e1, std::max(e2, e3));
                        const double maxHome =
                            std::max(distance(a, home),
                                     std::max(distance(b, home), distance(c, home)));
                        const double nearK =
                            std::min(distance(kc, a),
                                     std::min(distance(kc, b), distance(kc, c)));
                        double cost = maxEdge +
                                      (maxHome > 420.0
                                           ? (maxHome - 420.0) * 2.2
                                           : 0.0) +
                                      (maxEdge > 400.0
                                           ? (maxEdge - 400.0) * 1.5
                                           : 0.0);
                        if (cost < triadCost) {
                            triadCost = cost;
                            triadMax = maxEdge;
                            triadNearK = nearK;
                        }
                    }
                }
            }
            double score = timing + 0.42 * triadMax + 0.22 * triadNearK +
                           0.55 * (triadCost - triadMax);
            if (score < bestScore) {
                bestScore = score;
                best = k->id;
            }
        }
        if (best < 0) best = firstFreeSite(view);
        return best;
    }

    static int chooseCompactTower(const cr011::PublicView& view,
                                  stress_detail::Point home,
                                  int k1Site) {
        using namespace stress_detail;
        std::vector<Point> existing;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1) existing.push_back(centerOf(s));
        }
        const PublicSite* k1 = siteWithId(view, k1Site);
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.kind != -1 || s.side == 1) continue;
            const Point c = centerOf(s);
            double score = 0.0;
            if (existing.empty()) {
                score = 0.85 * std::fabs(distance(c, home) - 225.0);
                if (k1 != nullptr) {
                    score += 0.35 * std::fabs(distance(c, centerOf(*k1)) - 300.0);
                }
            } else {
                double maxEdge = 0.0;
                for (const auto& t : existing) {
                    maxEdge = std::max(maxEdge, distance(c, t));
                }
                double edgeDeviation = 0.0;
                for (const auto& t : existing) {
                    edgeDeviation += std::fabs(distance(c, t) - 285.0);
                }
                edgeDeviation /= static_cast<double>(existing.size());
                score = edgeDeviation + 0.45 * maxEdge +
                        0.16 * distance(c, home);
                if (maxEdge > 355.0) score += (maxEdge - 355.0) * 1.5;
            }
            if (score < bestScore) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best < 0) best = firstFreeSite(view);
        return best;
    }

    static int chooseMineExpansion(const cr011::PublicView& view,
                                   stress_detail::Point home,
                                   stress_detail::Point enemyPos) {
        using namespace stress_detail;
        int existingMines = 0;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 0) ++existingMines;
        }
        if (existingMines < 4) {
            return chooseReserveMine(view, home, enemyPos);
        }
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 0) continue;
            if (s.cap > 0 && s.value >= s.cap) continue;
            const double score = distance(centerOf(s), home) + 0.04 * s.id;
            if (score < bestScore) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    static int chooseK2Site(const cr011::PublicView& view,
                            stress_detail::Point home,
                            stress_detail::Point enemyPos) {
        using namespace stress_detail;
        std::vector<Point> towers;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1) towers.push_back(centerOf(s));
        }
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.kind != -1 || s.side == 1) continue;
            const Point c = centerOf(s);
            double nearestTower = 1e9;
            for (const auto& t : towers) {
                nearestTower = std::min(nearestTower, distance(c, t));
            }
            if (towers.empty()) nearestTower = distance(c, home);
            const double dh = distance(c, home);
            const double de = distance(c, enemyPos);
            double score = std::fabs(dh - 330.0) + 0.22 * de +
                           0.12 * nearestTower;
            if (dh > 480.0) score += (dh - 480.0) * 1.4;
            if (de < 500.0) score += (500.0 - de) * 2.0;
            if (score < bestScore) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best < 0) best = firstFreeSite(view);
        return best;
    }

    static int weakestTowerBelow(const cr011::PublicView& view, int limit) {
        int best = -1;
        int value = 1000000;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1 && s.value < limit) {
                if (s.value < value ||
                    (s.value == value && (best < 0 || s.id < best))) {
                    value = s.value;
                    best = s.id;
                }
            }
        }
        return best;
    }

    stress_detail::Plan makePlan(const cr011::PublicView& view,
                                 stress_detail::Point home,
                                 stress_detail::Point enemyPos) {
        using namespace stress_detail;
        int mineCount = 0;
        int mineRate = 0;
        int barracks = 0;
        int towerCount = 0;
        for (const auto& s : view.sites) {
            if (s.side != 0) continue;
            if (s.kind == 0) {
                ++mineCount;
                mineRate += std::max(0, s.value);
            } else if (s.kind == 2 && s.sub == 0) {
                ++barracks;
            } else if (s.kind == 1) {
                ++towerCount;
            }
        }

        Plan plan;
        // Protected back-corner mine reserve, then first upgrade of it.
        if (mineCount == 0) {
            plan.task = Task::ReserveMine;
            plan.site = chooseReserveMine(view, home, enemyPos);
            plan.kind = BuildKind::Mine;
            return plan;
        }
        if (mineRate < 3) {
            int target = -1;
            int bestRate = 1000;
            if (reserveMineId_ >= 0) {
                const PublicSite* r = siteWithId(view, reserveMineId_);
                if (r != nullptr && r->side == 0 && r->kind == 0 &&
                    (r->cap <= 0 || r->value < r->cap)) {
                    target = r->id;
                }
            }
            if (target < 0) {
                for (const auto& s : view.sites) {
                    if (s.side == 0 && s.kind == 0 &&
                        (s.cap <= 0 || s.value < s.cap)) {
                        if (s.value < bestRate) {
                            bestRate = s.value;
                            target = s.id;
                        }
                    }
                }
            }
            if (target >= 0) {
                plan.task = Task::MineUpgrade;
                plan.site = target;
                plan.kind = BuildKind::Mine;
                return plan;
            }
        }
        if (barracks == 0) {
            plan.task = Task::K1;
            if (k1Site_ < 0) k1Site_ = chooseK1Site(view, home, enemyPos);
            plan.site = k1Site_;
            plan.kind = BuildKind::BarracksKnight;
            plan.minTurn = 8;
            return plan;
        }
        if (towerCount == 0) {
            plan.task = Task::TowerBuild;
            plan.site = chooseCompactTower(view, home, k1Site_);
            plan.kind = BuildKind::Tower;
            plan.minTurn = 13;
            return plan;
        }
        // Build the compact three-tower triangle first, then hold it in a
        // 230-330 HP band (distinct from Heavy's 700-800 band).
        const int dying = weakestTowerBelow(view, 110);
        if (dying >= 0) {
            plan.task = Task::TowerRepair;
            plan.site = dying;
            plan.kind = BuildKind::Tower;
            return plan;
        }
        if (towerCount == 0) {
            plan.task = Task::TowerBuild;
            plan.site = chooseCompactTower(view, home, k1Site_);
            plan.kind = BuildKind::Tower;
            plan.minTurn = 13;
            return plan;
        }
        // Reinforce the first tower into the 400-500 band before spreading
        // the remaining compact triangle sites (distinct from Heavy 700-800).
        if (towerCount == 1) {
            const int primaryTower = weakestTowerBelow(view, 450);
            if (primaryTower >= 0) {
                plan.task = Task::TowerRepair;
                plan.site = primaryTower;
                plan.kind = BuildKind::Tower;
                return plan;
            }
        }
        if (mineCount < 2) {
            plan.task = Task::ReserveMine;
            plan.site = chooseReserveMine(view, home, enemyPos);
            plan.kind = BuildKind::Mine;
            return plan;
        }
        if (towerCount < 2) {
            plan.task = Task::TowerBuild;
            plan.site = chooseCompactTower(view, home, k1Site_);
            plan.kind = BuildKind::Tower;
            return plan;
        }
        if (towerCount < 3) {
            plan.task = Task::TowerBuild;
            plan.site = chooseCompactTower(view, home, k1Site_);
            plan.kind = BuildKind::Tower;
            return plan;
        }
        if (barracks < 2 && view.turn < 195) {
            plan.task = Task::K2;
            plan.site = chooseK2Site(view, home, enemyPos);
            plan.kind = BuildKind::BarracksKnight;
            return plan;
        }
        const int weakCore = weakestTowerBelow(view, 220);
        if (weakCore >= 0) {
            plan.task = Task::TowerRepair;
            plan.site = weakCore;
            plan.kind = BuildKind::Tower;
            return plan;
        }
        // Protected back-corner mine reserve, then opportunistic expansion.
        if (mineCount < 3) {
            plan.task = Task::ReserveMine;
            plan.site = chooseReserveMine(view, home, enemyPos);
            plan.kind = BuildKind::Mine;
            return plan;
        }
        if (mineCount < 4) {
            plan.task = Task::MineExpand;
            plan.site = chooseMineExpansion(view, home, enemyPos);
            plan.kind = BuildKind::Mine;
            return plan;
        }
        // Opportunistic upgrade-on-safe-exit while passing a protected mine.
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 0 &&
                (s.cap <= 0 || s.value < s.cap) && mineRate < 6 &&
                knightProximity(view, centerOf(s)) > 320.0 &&
                hostileProximity(view, centerOf(s)) > 290.0) {
                const PublicUnit* q = queenFor(view, 0);
                if (q != nullptr &&
                    distance(positionOf(*q), centerOf(s)) <
                        static_cast<double>(s.r) + 85.0) {
                    plan.task = Task::MineUpgrade;
                    plan.site = s.id;
                    plan.kind = BuildKind::Mine;
                    return plan;
                }
            }
        }
        if (mineRate < 6) {
            const int upgrade = chooseMineExpansion(view, home, enemyPos);
            if (upgrade >= 0) {
                const PublicSite* ms = siteWithId(view, upgrade);
                plan.task = (ms != nullptr && ms->side == 0 && ms->kind == 0)
                                ? Task::MineUpgrade
                                : Task::MineExpand;
                plan.site = upgrade;
                plan.kind = BuildKind::Mine;
                return plan;
            }
        }
        if (towerCount < 4) {
            plan.task = Task::TowerBuild;
            plan.site = chooseCompactTower(view, home, k1Site_);
            plan.kind = BuildKind::Tower;
            return plan;
        }
        if (towerCount < 5) {
            plan.task = Task::TowerBuild;
            plan.site = chooseCompactTower(view, home, k1Site_);
            plan.kind = BuildKind::Tower;
            return plan;
        }
        return plan;
    }

    static constexpr int kRecentCap = 8;
    bool ready_ = false;
    stress_detail::Point home_{};
    int reserveMineId_ = -1;
    int k1Site_ = -1;
    std::array<stress_detail::Point, kRecentCap> recent_{};
    int recentCount_ = 0;
    int recentNext_ = 0;
    int travelGoal_ = -1;
    std::vector<stress_detail::Point> travelPath_;
    std::size_t travelIdx_ = 0;
};

}  // namespace cr011::opponents::counter
