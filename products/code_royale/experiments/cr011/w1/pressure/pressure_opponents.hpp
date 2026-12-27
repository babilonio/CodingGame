// CR-011 Wave 1 DS-1C: pressure opponent families (Wave 1b hardened).
//
// Two independent, public-observation-only opponent engines:
//   * DelayedForwardPressure -- tower-first defense with two reinforced
//     towers and one protected mine, a 150-220 bank, a forward Knight
//     barracks completing in T22-40 with an exact five-turn double-punch,
//     then in-place mine scaling to income 8-12 and sustained forward waves.
//   * AggressiveAdaptive -- map-aware variable openings (FastPressure /
//     TwoMine), legal rapid site repurposing (mine->tower, mine->K2), a
//     durable 2-3 tower defense, income 8-11 scaling, aggressive Knight
//     pressure and a bounded, cooldown-limited surgical Giant response.
//
// Header-only and multi-translation-unit safe. Both classes depend only on
// cr011::PublicView and per-game remembered public observations. No RNG,
// clock, file, network, simulator internal state, hidden reserve or opponent
// identity is used.
//
// Wave 1b tactical architecture: a deterministic 24 px 8-neighbour grid-BFS
// navigator plus an early-triggered (nearest enemy <= 380-420 px) dynamic
// danger-field / five-substep combat simulator. The simulator models Queen
// movement and site collisions, 5-substep Knight/Archer/Giant movement,
// Knight contact, Giant tower damage, unit aging, friendly tower fire with the
// published range/damage formula and tower decay, enemy tower fire, corridor
// tower-cover rewards and emergency on-touch build/repair candidates.
#pragma once

#include "../../w0/contracts/public_view.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <limits>
#include <utility>
#include <vector>

namespace cr011::opponents::pressure {

namespace detail {

inline constexpr int kMaxSites = 32;
inline constexpr double kQueenRadius = 30.0;
inline constexpr double kQueenSpeed = 60.0;
inline constexpr double kTouchMargin = 5.0;
inline constexpr double kPi = 3.14159265358979323846;

struct Pt {
    double x = 0.0;
    double y = 0.0;
};

inline double dist(const Pt& a, const Pt& b) {
    const double dx = a.x - b.x;
    const double dy = a.y - b.y;
    return std::sqrt(dx * dx + dy * dy);
}

inline double dist2(const Pt& a, const Pt& b) {
    const double dx = a.x - b.x;
    const double dy = a.y - b.y;
    return dx * dx + dy * dy;
}

inline Pt sitePoint(const cr011::PublicSite& s) { return Pt{s.x, s.y}; }
inline Pt unitPoint(const cr011::PublicUnit& u) { return Pt{u.x, u.y}; }

inline double clampD(double v, double lo, double hi) {
    return std::max(lo, std::min(hi, v));
}

inline int clampI(int v, int lo, int hi) {
    return std::max(lo, std::min(hi, v));
}

inline double towerRangeFor(int hp, int siteR) {
    if (hp <= 0) return 0.0;
    const double v = (1000.0 * static_cast<double>(hp) +
                      kPi * static_cast<double>(siteR) *
                          static_cast<double>(siteR)) /
                     kPi;
    return static_cast<double>(static_cast<int>(std::sqrt(v)));
}

inline const cr011::PublicUnit* findOwnQueen(const cr011::PublicView& view) {
    for (const auto& u : view.units) {
        if (u.side == 0 && u.type == -1) return &u;
    }
    return nullptr;
}

inline const cr011::PublicUnit* findEnemyQueen(const cr011::PublicView& view) {
    for (const auto& u : view.units) {
        if (u.side == 1 && u.type == -1) return &u;
    }
    return nullptr;
}

inline const cr011::PublicSite* findSite(const cr011::PublicView& view, int id) {
    for (const auto& s : view.sites) {
        if (s.id == id) return &s;
    }
    return nullptr;
}

inline int countOwnMines(const cr011::PublicView& view) {
    int n = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 0) ++n;
    }
    return n;
}

inline int countOwnTowers(const cr011::PublicView& view) {
    int n = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1) ++n;
    }
    return n;
}

inline int countOwnBarracks(const cr011::PublicView& view, int sub) {
    int n = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 2 && s.sub == sub) ++n;
    }
    return n;
}

inline int ownIncome(const cr011::PublicView& view) {
    int income = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 0 && s.value > 0) income += s.value;
    }
    return income;
}

inline int countEnemyTowers(const cr011::PublicView& view) {
    int n = 0;
    for (const auto& s : view.sites) {
        if (s.side == 1 && s.kind == 1) ++n;
    }
    return n;
}

inline int enemyTowerHp(const cr011::PublicView& view) {
    int hp = 0;
    for (const auto& s : view.sites) {
        if (s.side == 1 && s.kind == 1 && s.value > 0) hp += s.value;
    }
    return hp;
}

inline bool hasOwnGiant(const cr011::PublicView& view) {
    for (const auto& u : view.units) {
        if (u.side == 0 && u.type == 2 && u.hp > 0) return true;
    }
    return false;
}

inline bool ownGiantTraining(const cr011::PublicView& view) {
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 2 && s.sub == 2 && s.value > 0) return true;
    }
    return false;
}

inline double alongAxis(const cr011::PublicSite& s, const Pt& home,
                        const Pt& enemyHome) {
    const double dx = enemyHome.x - home.x;
    const double dy = enemyHome.y - home.y;
    const double len = std::sqrt(dx * dx + dy * dy);
    if (len < 1e-9) return 0.0;
    return ((s.x - home.x) * dx + (s.y - home.y) * dy) / len;
}

inline double distToEnemyHome(const cr011::PublicSite& s, const Pt& enemyHome) {
    return dist(sitePoint(s), enemyHome);
}


inline bool siteBuildableSide(const cr011::PublicSite& s) {
    if (s.side == 1) return false;
    if (s.kind == 2 && s.value > 0) return false;
    return true;
}

inline bool siteIsNeutralEmpty(const cr011::PublicSite& s) {
    return s.kind == -1 && s.side == -1;
}

inline Pt towerCentroid(const cr011::PublicView& view, const Pt& fallback) {
    double sx = 0.0;
    double sy = 0.0;
    int n = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1) {
            sx += s.x;
            sy += s.y;
            ++n;
        }
    }
    if (n == 0) return fallback;
    return Pt{sx / static_cast<double>(n), sy / static_cast<double>(n)};
}

// Local heading steering: evaluates exact-desired plus 24 rotated headings
// around a 60-unit step and penalizes residual overlap with site bodies and
// (when requested) enemy tower coverage. Deterministic tie-break favors the
// smallest turn from the desired heading.
inline cr011::QueenAction steerMove(const cr011::PublicView& view, double qx,
                                    double qy, double gx, double gy,
                                    int ignoreSite, bool avoidEnemyTowers) {
    const double dx = gx - qx;
    const double dy = gy - qy;
    const double len = std::hypot(dx, dy);
    if (len < 1e-6) return cr011::QueenAction::wait();
    const double ux = dx / len;
    const double uy = dy / len;
    bool haveBest = false;
    double bestScore = 1e300;
    double bestX = qx;
    double bestY = qy;
    for (int k = 0; k <= 24; ++k) {
        double offsetDeg = 0.0;
        if (k > 0) {
            const int step = (k + 1) / 2;
            const double sign = (k % 2 == 1) ? 1.0 : -1.0;
            offsetDeg = sign * static_cast<double>(step) * 15.0;
        }
        const double ang = offsetDeg * kPi / 180.0;
        const double cs = std::cos(ang);
        const double sn = std::sin(ang);
        const double vx = ux * cs - uy * sn;
        const double vy = ux * sn + uy * cs;
        const double px = clampD(qx + 60.0 * vx, 30.0, 1890.0);
        const double py = clampD(qy + 60.0 * vy, 30.0, 970.0);
        const Pt stepPoint{px, py};
        double score = dist(stepPoint, Pt{gx, gy});
        for (const auto& s : view.sites) {
            if (s.id == ignoreSite) continue;
            const double rr = static_cast<double>(s.r) + kQueenRadius + 6.0;
            const double d = dist(stepPoint, sitePoint(s));
            if (d < rr) {
                score += 160.0 + 30.0 * (rr - d);
            }
            if (avoidEnemyTowers && s.side == 1 && s.kind == 1 && s.sub > 0) {
                const double towerR = static_cast<double>(s.sub) + 25.0;
                if (dist(Pt{gx, gy}, sitePoint(s)) > towerR && d < towerR) {
                    score += 900.0 + 20.0 * (towerR - d);
                }
            }
        }
        score += 0.03 * std::abs(offsetDeg);
        if (!haveBest || score < bestScore - 1e-9) {
            haveBest = true;
            bestScore = score;
            bestX = px;
            bestY = py;
        }
    }
    const int ix = clampI(static_cast<int>(std::lround(bestX)), 30, 1890);
    const int iy = clampI(static_cast<int>(std::lround(bestY)), 30, 970);
    const int qix = clampI(static_cast<int>(std::lround(qx)), 30, 1890);
    const int qiy = clampI(static_cast<int>(std::lround(qy)), 30, 970);
    if (ix == qix && iy == qiy) return cr011::QueenAction::wait();
    return cr011::QueenAction::move(ix, iy);
}

// Deterministic grid-BFS navigation around circular site blockers. The grid
// is fixed-size and tiny (78 x 40 cells, 24 px spacing). Returns true and a
// waypoint at least ~60 px along the shortest free-cell path, or false when no
// route exists.
struct GridNavResult {
    bool ok = false;
    double x = 0.0;
    double y = 0.0;
};

inline GridNavResult gridNextWaypoint(const cr011::PublicView& view, double qx,
                                      double qy, double gx, double gy,
                                      int ignoreSite, bool avoidEnemyTowers) {
    constexpr int GW = 78;
    constexpr int GH = 40;
    constexpr int GN = GW * GH;
    constexpr double cell = 24.0;
    constexpr double x0 = 30.0;
    constexpr double y0 = 30.0;
    std::vector<Pt> blockerCenter;
    std::vector<double> blockerRadius;
    blockerCenter.reserve(view.sites.size() + 4);
    blockerRadius.reserve(view.sites.size() + 4);
    const Pt goalPoint{gx, gy};
    for (const auto& s : view.sites) {
        if (s.id == ignoreSite) continue;
        blockerCenter.push_back(sitePoint(s));
        blockerRadius.push_back(static_cast<double>(s.r) + kQueenRadius + 2.0);
        if (avoidEnemyTowers && s.side == 1 && s.kind == 1 && s.sub > 0) {
            const double towerR = static_cast<double>(s.sub) + 24.0;
            if (dist(goalPoint, sitePoint(s)) > towerR) {
                blockerCenter.push_back(sitePoint(s));
                blockerRadius.push_back(towerR);
            }
        }
    }
    std::array<unsigned char, GN> blocked{};
    auto cellPoint = [&](int idx) -> Pt {
        const int cx = idx % GW;
        const int cy = idx / GW;
        return Pt{x0 + cell * static_cast<double>(cx),
                  y0 + cell * static_cast<double>(cy)};
    };
    for (int i = 0; i < GN; ++i) {
        const Pt p = cellPoint(i);
        bool bad = p.x > 1890.0 || p.y > 970.0;
        if (bad) {
            blocked[static_cast<std::size_t>(i)] = 1U;
            continue;
        }
        bad = false;
        for (std::size_t k = 0; k < blockerCenter.size(); ++k) {
            if (dist2(p, blockerCenter[k]) <
                blockerRadius[k] * blockerRadius[k]) {
                bad = true;
                break;
            }
        }
        blocked[static_cast<std::size_t>(i)] = bad ? 1U : 0U;
    }
    int start = -1;
    double bestStart = 1e18;
    int goalCell = -1;
    double bestGoal = 1e18;
    const int targetSite = ignoreSite;
    const cr011::PublicSite* ts =
        targetSite >= 0 ? findSite(view, targetSite) : nullptr;
    for (int i = 0; i < GN; ++i) {
        if (blocked[static_cast<std::size_t>(i)] != 0U) continue;
        const Pt p = cellPoint(i);
        const double dq = dist2(p, Pt{qx, qy});
        if (dq < bestStart) {
            bestStart = dq;
            start = i;
        }
        if (ts) {
            const double dt =
                dist(p, sitePoint(*ts)) -
                (static_cast<double>(ts->r) + kQueenRadius + 3.0);
            if (dt <= 0.0) {
                const double score = dq;
                if (score < bestGoal) {
                    bestGoal = score;
                    goalCell = i;
                }
            }
        } else {
            const double dg = dist2(p, goalPoint);
            if (dg < bestGoal) {
                bestGoal = dg;
                goalCell = i;
            }
        }
    }
    if (start < 0 || goalCell < 0) return GridNavResult{};
    std::array<int, GN> parent;
    parent.fill(-2);
    std::array<int, GN> queue{};
    int head = 0;
    int tail = 0;
    parent[static_cast<std::size_t>(start)] = -1;
    queue[static_cast<std::size_t>(tail++)] = start;
    static const int dx8[8] = {1, -1, 0, 0, 1, 1, -1, -1};
    static const int dy8[8] = {0, 0, 1, -1, 1, -1, 1, -1};
    while (head < tail) {
        const int cur = queue[static_cast<std::size_t>(head++)];
        if (cur == goalCell) break;
        const int cx = cur % GW;
        const int cy = cur / GW;
        for (int d = 0; d < 8; ++d) {
            const int nx = cx + dx8[d];
            const int ny = cy + dy8[d];
            if (nx < 0 || nx >= GW || ny < 0 || ny >= GH) continue;
            const int ni = ny * GW + nx;
            if (parent[static_cast<std::size_t>(ni)] != -2) continue;
            if (blocked[static_cast<std::size_t>(ni)] != 0U) continue;
            if (d >= 4) {
                const int a = cy * GW + nx;
                const int b = ny * GW + cx;
                if (blocked[static_cast<std::size_t>(a)] != 0U &&
                    blocked[static_cast<std::size_t>(b)] != 0U) {
                    continue;
                }
            }
            parent[static_cast<std::size_t>(ni)] = cur;
            queue[static_cast<std::size_t>(tail++)] = ni;
        }
    }
    if (parent[static_cast<std::size_t>(goalCell)] == -2) {
        return GridNavResult{};
    }
    std::vector<Pt> path;
    for (int cur = goalCell; cur != -1;
         cur = parent[static_cast<std::size_t>(cur)]) {
        path.push_back(cellPoint(cur));
    }
    std::reverse(path.begin(), path.end());
    Pt chosen = path.back();
    const Pt qp{qx, qy};
    for (const auto& p : path) {
        if (dist(p, qp) >= 58.0) {
            chosen = p;
            break;
        }
    }
    if (ts && path.size() >= 2U) {
        if (dist(chosen, qp) < 20.0) chosen = path.back();
    }
    GridNavResult out;
    out.ok = true;
    out.x = chosen.x;
    out.y = chosen.y;
    return out;
}

inline cr011::QueenAction navigateMove(const cr011::PublicView& view,
                                       double qx, double qy, double gx,
                                       double gy, int ignoreSite,
                                       bool avoidEnemyTowers) {
    const GridNavResult nav =
        gridNextWaypoint(view, qx, qy, gx, gy, ignoreSite, avoidEnemyTowers);
    if (nav.ok) {
        const int ix = clampI(static_cast<int>(std::lround(nav.x)), 30, 1890);
        const int iy = clampI(static_cast<int>(std::lround(nav.y)), 30, 970);
        const int qix = clampI(static_cast<int>(std::lround(qx)), 30, 1890);
        const int qiy = clampI(static_cast<int>(std::lround(qy)), 30, 970);
        if (ix == qix && iy == qiy) return cr011::QueenAction::wait();
        return cr011::QueenAction::move(ix, iy);
    }
    return steerMove(view, qx, qy, gx, gy, ignoreSite, avoidEnemyTowers);
}

inline double nearestEnemyKnightDistance(const cr011::PublicView& view,
                                         double qx, double qy) {
    double best = 1e9;
    const Pt q{qx, qy};
    for (const auto& u : view.units) {
        if (u.side == 1 && u.type == 0 && u.hp > 0) {
            best = std::min(best, dist(q, unitPoint(u)));
        }
    }
    return best;
}

inline double nearestEnemyGiantDistance(const cr011::PublicView& view,
                                        double qx, double qy) {
    double best = 1e9;
    const Pt q{qx, qy};
    for (const auto& u : view.units) {
        if (u.side == 1 && u.type == 2 && u.hp > 0) {
            best = std::min(best, dist(q, unitPoint(u)));
        }
    }
    return best;
}

// ---------------------------------------------------------------------------
// Multi-turn dynamic danger-field + five-substep combat simulator
// ---------------------------------------------------------------------------
struct TacticalParams {
    int triggerRadius = 420;
    int horizon = 5;
    double hitPenalty = 1150.0;
    double enemyTowerHitPenalty = 800.0;
    double coverReward = 44.0;
    double overlapBonus = 14.0;
    double anchorWeight = 0.10;
    double enemyTowerAuraPenalty = 160.0;
    double knightKillBonus = 210.0;
    double archerKillBonus = 30.0;
    double giantKillBonus = 650.0;
    double damageReward = 1.4;
    double distanceReward = 0.16;
    double headingBonus = 14.0;
    double edgePenalty = 0.7;
    double taskWeight = 0.8;
    double buildBonus = 35.0;
    double taskReachBonus = 1500.0;
    double outsideCoverPenalty = 1000.0;
    double towerDamagePenalty = 2.0;
    double towerDestroyPenalty = 500.0;
    double taskTouchRadius = 100.0;
    int taskSiteId = -1;
    bool hasTaskGoal = false;
    Pt taskGoal{};
};

struct SimUnit {
    double x = 0.0;
    double y = 0.0;
    int hp = 0;
    int type = 0;
};

struct SimTower {
    int id = -1;
    double x = 0.0;
    double y = 0.0;
    int r = 0;
    double hp = 0.0;
    double range = 0.0;
    bool alive = true;
};

struct SimEnemyTower {
    double x = 0.0;
    double y = 0.0;
    int r = 0;
    double range = 0.0;
};

inline cr011::QueenAction tacticalMove(
    const cr011::PublicView& view, double qx, double qy, const Pt& anchor,
    double prevDx, double prevDy, bool hasPrev, int extraSite,
    cr011::BuildKind extraKind, const TacticalParams& params) {
    constexpr int kMaxSimUnits = 32;
    constexpr int kMaxSimTowers = 8;
    std::array<SimUnit, kMaxSimUnits> baseUnits{};
    int unitCount = 0;
    for (const auto& u : view.units) {
        if (u.side != 1) continue;
        if (u.type < 0 || u.type > 2) continue;
        if (u.hp <= 0) continue;
        if (unitCount >= kMaxSimUnits) break;
        baseUnits[static_cast<std::size_t>(unitCount++)] =
            SimUnit{u.x, u.y, u.hp, u.type};
    }
    auto unitLess = [&](const SimUnit& a, const SimUnit& b) {
        const double da = (a.x - qx) * (a.x - qx) + (a.y - qy) * (a.y - qy);
        const double db = (b.x - qx) * (b.x - qx) + (b.y - qy) * (b.y - qy);
        if (std::abs(da - db) > 1e-9) return da < db;
        if (a.type != b.type) return a.type < b.type;
        return a.hp > b.hp;
    };
    for (int i = 1; i < unitCount; ++i) {
        const SimUnit key = baseUnits[static_cast<std::size_t>(i)];
        int j = i - 1;
        while (j >= 0 &&
               unitLess(key, baseUnits[static_cast<std::size_t>(j)])) {
            baseUnits[static_cast<std::size_t>(j + 1)] =
                baseUnits[static_cast<std::size_t>(j)];
            --j;
        }
        baseUnits[static_cast<std::size_t>(j + 1)] = key;
    }
    std::array<SimTower, kMaxSimTowers> baseTowers{};
    int towerCount = 0;
    std::vector<const cr011::PublicSite*> ownTowerSites;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1) {
            ownTowerSites.push_back(&s);
            if (towerCount < kMaxSimTowers) {
                SimTower t;
                t.id = s.id;
                t.x = s.x;
                t.y = s.y;
                t.r = s.r;
                t.hp = static_cast<double>(s.value);
                t.range = s.sub > 0 ? static_cast<double>(s.sub)
                                    : towerRangeFor(s.value, s.r);
                t.alive = s.value > 0;
                baseTowers[static_cast<std::size_t>(towerCount++)] = t;
            }
        }
    }
    for (int i = 1; i < towerCount; ++i) {
        const SimTower key = baseTowers[static_cast<std::size_t>(i)];
        int j = i - 1;
        while (j >= 0 &&
               key.id < baseTowers[static_cast<std::size_t>(j)].id) {
            baseTowers[static_cast<std::size_t>(j + 1)] =
                baseTowers[static_cast<std::size_t>(j)];
            --j;
        }
        baseTowers[static_cast<std::size_t>(j + 1)] = key;
    }
    std::vector<SimEnemyTower> enemyTowers;
    for (const auto& s : view.sites) {
        if (s.side == 1 && s.kind == 1 && s.value > 0) {
            SimEnemyTower et;
            et.x = s.x;
            et.y = s.y;
            et.r = s.r;
            et.range = s.sub > 0 ? static_cast<double>(s.sub)
                                 : towerRangeFor(s.value, s.r);
            enemyTowers.push_back(et);
        }
    }
    constexpr std::size_t kMaxBlockers = 40;
    std::array<Pt, kMaxBlockers> blockCenter{};
    std::array<double, kMaxBlockers> blockRadius{};
    std::size_t blockCount = 0;
    for (const auto& s : view.sites) {
        if (blockCount >= kMaxBlockers) break;
        blockCenter[blockCount] = Pt{s.x, s.y};
        blockRadius[blockCount] = static_cast<double>(s.r);
        ++blockCount;
    }
    auto projectOut = [&](Pt p, double radius) -> Pt {
        for (int pass = 0; pass < 2; ++pass) {
            for (std::size_t k = 0; k < blockCount; ++k) {
                const double rr = blockRadius[k] + radius;
                const double dx = p.x - blockCenter[k].x;
                const double dy = p.y - blockCenter[k].y;
                const double d = std::sqrt(dx * dx + dy * dy);
                if (d < rr) {
                    if (d < 1e-6) {
                        p.x += rr + 0.5;
                    } else {
                        const double f = (rr + 0.5) / d;
                        p.x = blockCenter[k].x + dx * f;
                        p.y = blockCenter[k].y + dy * f;
                    }
                }
            }
        }
        p.x = clampD(p.x, 30.0, 1890.0);
        p.y = clampD(p.y, 30.0, 970.0);
        return p;
    };
    auto projectUnitOut = [&](Pt p, double unitRadius) -> Pt {
        for (std::size_t k = 0; k < blockCount; ++k) {
            const double rr = blockRadius[k] + unitRadius;
            const double dx = p.x - blockCenter[k].x;
            const double dy = p.y - blockCenter[k].y;
            const double d = std::sqrt(dx * dx + dy * dy);
            if (d < rr) {
                if (d < 1e-6) {
                    p.x += rr + 0.5;
                } else {
                    const double f = rr / d;
                    p.x = blockCenter[k].x + dx * f;
                    p.y = blockCenter[k].y + dy * f;
                }
            }
        }
        p.x = clampD(p.x, 30.0, 1890.0);
        p.y = clampD(p.y, 30.0, 970.0);
        return p;
    };

    const int startHp = [&]() {
        const auto* q = findOwnQueen(view);
        return q ? q->hp : 1;
    }();

    auto evaluate = [&](int mode, double ux, double uy, bool useExtra,
                        int extraTowerIdx) -> double {
        std::array<SimUnit, kMaxSimUnits> units = baseUnits;
        int nUnits = unitCount;
        std::array<SimTower, kMaxSimTowers> towers = baseTowers;
        int nTowers = towerCount;
        if (useExtra && extraKind == cr011::BuildKind::Tower &&
            extraTowerIdx >= 0 && extraTowerIdx < nTowers) {
            SimTower& t = towers[static_cast<std::size_t>(extraTowerIdx)];
            t.hp = std::min(800.0, t.hp + 100.0);
        }
        if (useExtra && extraKind == cr011::BuildKind::Tower &&
            extraTowerIdx == -2) {
            const cr011::PublicSite* es = findSite(view, extraSite);
            if (es && nTowers < kMaxSimTowers) {
                SimTower t;
                t.id = es->id;
                t.x = es->x;
                t.y = es->y;
                t.r = es->r;
                t.hp = 200.0;
                t.range = towerRangeFor(200, es->r);
                t.alive = true;
                towers[static_cast<std::size_t>(nTowers++)] = t;
            }
        }
        double qxh = qx;
        double qyh = qy;
        double qhp = static_cast<double>(startHp);
        double score = 0.0;
        bool dead = false;
        bool reachedGoal = false;
        const double firstDot = hasPrev ? ux * prevDx + uy * prevDy : 0.0;
        if (mode == 0 && hasPrev) score += params.headingBonus * firstDot;
        for (int turnIdx = 0; turnIdx < params.horizon; ++turnIdx) {
            if (mode == 2 && params.hasTaskGoal) {
                const double gdx = params.taskGoal.x - qxh;
                const double gdy = params.taskGoal.y - qyh;
                const double gd = std::hypot(gdx, gdy);
                const double stopR = params.taskTouchRadius * 0.92;
                if (gd > stopR) {
                    const double step = std::min(60.0, gd - stopR);
                    const Pt stepPt{qxh + gdx / gd * step,
                                    qyh + gdy / gd * step};
                    const Pt p = projectOut(stepPt, kQueenRadius);
                    qxh = p.x;
                    qyh = p.y;
                }
            } else if (mode == 1) {
                const Pt p = projectOut(Pt{qxh, qyh}, kQueenRadius);
                qxh = p.x;
                qyh = p.y;
            } else {
                const int tx = clampI(
                    static_cast<int>(
                        std::lround(clampD(qxh + 60.0 * ux, 30.0, 1890.0))),
                    30, 1890);
                const int ty = clampI(
                    static_cast<int>(
                        std::lround(clampD(qyh + 60.0 * uy, 30.0, 970.0))),
                    30, 970);
                const double dx = static_cast<double>(tx) - qxh;
                const double dy = static_cast<double>(ty) - qyh;
                const double d = std::sqrt(dx * dx + dy * dy);
                if (d > 60.0) {
                    qxh += dx / d * 60.0;
                    qyh += dy / d * 60.0;
                } else {
                    qxh = static_cast<double>(tx);
                    qyh = static_cast<double>(ty);
                }
                const Pt p = projectOut(Pt{qxh, qyh}, kQueenRadius);
                qxh = p.x;
                qyh = p.y;
            }
            // Five movement substeps per turn.
            for (int sub = 0; sub < 5; ++sub) {
                for (int i = 0; i < nUnits; ++i) {
                    SimUnit& u = units[static_cast<std::size_t>(i)];
                    if (u.hp <= 0) continue;
                    if (u.type == 0) {
                        const double dx = qxh - u.x;
                        const double dy = qyh - u.y;
                        const double d = std::sqrt(dx * dx + dy * dy);
                        if (d > 50.0) {
                            const double nd = std::max(50.0, d - 20.0);
                            if (d > 1e-9) {
                                const double f = nd / d;
                                u.x = qxh - dx * f;
                                u.y = qyh - dy * f;
                            }
                        }
                        Pt p = projectUnitOut(Pt{u.x, u.y}, 20.0);
                        const double dq =
                            std::hypot(p.x - qxh, p.y - qyh);
                        if (dq < 50.0) {
                            if (dq < 1e-6) {
                                p.x += 50.0;
                            } else {
                                p.x = qxh + (p.x - qxh) / dq * 50.0;
                                p.y = qyh + (p.y - qyh) / dq * 50.0;
                            }
                        }
                        u.x = p.x;
                        u.y = p.y;
                    } else if (u.type == 1) {
                        const double dx = qxh - u.x;
                        const double dy = qyh - u.y;
                        const double d = std::sqrt(dx * dx + dy * dy);
                        if (d > 255.0) {
                            const double nd = std::max(255.0, d - 15.0);
                            if (d > 1e-9) {
                                const double f = nd / d;
                                u.x = qxh - dx * f;
                                u.y = qyh - dy * f;
                            }
                        }
                        const Pt p = projectUnitOut(Pt{u.x, u.y}, 25.0);
                        u.x = p.x;
                        u.y = p.y;
                    } else if (u.type == 2) {
                        int target = -1;
                        double bestD2 = 1e30;
                        for (int ti = 0; ti < nTowers; ++ti) {
                            const SimTower& t =
                                towers[static_cast<std::size_t>(ti)];
                            if (!t.alive || t.hp <= 0.0) continue;
                            const double ddx = t.x - u.x;
                            const double ddy = t.y - u.y;
                            const double dd = ddx * ddx + ddy * ddy;
                            if (dd < bestD2) {
                                bestD2 = dd;
                                target = ti;
                            }
                        }
                        if (target >= 0) {
                            const SimTower& t =
                                towers[static_cast<std::size_t>(target)];
                            const double dx = t.x - u.x;
                            const double dy = t.y - u.y;
                            const double d = std::sqrt(dx * dx + dy * dy);
                            const double stop =
                                static_cast<double>(t.r) + 40.0;
                            if (d > stop + 1e-9) {
                                const double nd = std::max(stop, d - 10.0);
                                const double f = nd / d;
                                u.x = t.x - dx * f;
                                u.y = t.y - dy * f;
                            }
                        }
                        const Pt p = projectUnitOut(Pt{u.x, u.y}, 40.0);
                        u.x = p.x;
                        u.y = p.y;
                    }
                }
            }
            double knightHits = 0.0;
            double towerHpLost = 0.0;
            int towersDestroyed = 0;
            // Attacks (before aging and site actions).
            for (int i = 0; i < nUnits; ++i) {
                SimUnit& u = units[static_cast<std::size_t>(i)];
                if (u.hp <= 0) continue;
                if (u.type == 0) {
                    const double d = std::hypot(u.x - qxh, u.y - qyh);
                    if (d < 55.0) {
                        qhp -= 1.0;
                        knightHits += 1.0;
                    }
                } else if (u.type == 2) {
                    for (int ti = 0; ti < nTowers; ++ti) {
                        SimTower& t = towers[static_cast<std::size_t>(ti)];
                        if (!t.alive || t.hp <= 0.0) continue;
                        const double d = std::hypot(u.x - t.x, u.y - t.y);
                        if (d < static_cast<double>(t.r) + 45.0) {
                            const double before = t.hp;
                            t.hp -= 80.0;
                            if (before > 0.0) {
                                towerHpLost += std::min(80.0, before);
                                if (t.hp <= 0.0) ++towersDestroyed;
                            }
                            break;
                        }
                    }
                }
            }
            // Aging.
            for (int i = 0; i < nUnits; ++i) {
                --units[static_cast<std::size_t>(i)].hp;
            }
            // Friendly tower fire (with tower decay) and enemy tower fire.
            double effectiveDamage = 0.0;
            double killBonus = 0.0;
            for (int ti = 0; ti < nTowers; ++ti) {
                SimTower& t = towers[static_cast<std::size_t>(ti)];
                if (!t.alive) continue;
                int target = -1;
                double bestD2 = 1e30;
                for (int i = 0; i < nUnits; ++i) {
                    const SimUnit& u = units[static_cast<std::size_t>(i)];
                    const double dx = u.x - t.x;
                    const double dy = u.y - t.y;
                    const double dd = dx * dx + dy * dy;
                    if (dd < bestD2) {
                        bestD2 = dd;
                        target = i;
                    }
                }
                if (target >= 0) {
                    const double d = std::sqrt(bestD2);
                    if (d < t.range) {
                        const SimUnit& u =
                            units[static_cast<std::size_t>(target)];
                        int dmg = 3 + static_cast<int>(
                                          (t.range - (d - static_cast<double>(t.r))) /
                                          200.0);
                        if (dmg < 3) dmg = 3;
                        const int hpBefore = u.hp;
                        units[static_cast<std::size_t>(target)].hp -= dmg;
                        const int hpAfter =
                            units[static_cast<std::size_t>(target)].hp;
                        if (hpBefore > 0) {
                            effectiveDamage +=
                                static_cast<double>(std::min(dmg, hpBefore));
                            if (hpAfter <= 0) {
                                if (u.type == 0) {
                                    killBonus += params.knightKillBonus;
                                } else if (u.type == 1) {
                                    killBonus += params.archerKillBonus;
                                } else {
                                    killBonus += params.giantKillBonus;
                                }
                            }
                        }
                    }
                }
                t.hp -= 4.0;
                if (t.hp <= 0.0) {
                    t.alive = false;
                } else {
                    t.range = towerRangeFor(static_cast<int>(t.hp), t.r);
                }
            }
            // Enemy tower fire against our Queen (conservatively assumes no
            // friendly creep absorbs the volley).
            double towerHits = 0.0;
            for (const auto& et : enemyTowers) {
                const double d = std::hypot(qxh - et.x, qyh - et.y);
                if (d < et.range) {
                    int dmg = 1 + static_cast<int>(
                                      (et.range -
                                       (d - static_cast<double>(et.r))) /
                                      200.0);
                    if (dmg < 1) dmg = 1;
                    qhp -= static_cast<double>(dmg);
                    towerHits += static_cast<double>(dmg);
                }
            }
            // Remove dead units and dead towers after the volley.
            int writeIdx = 0;
            for (int i = 0; i < nUnits; ++i) {
                if (units[static_cast<std::size_t>(i)].hp > 0) {
                    if (writeIdx != i) {
                        units[static_cast<std::size_t>(writeIdx)] =
                            units[static_cast<std::size_t>(i)];
                    }
                    ++writeIdx;
                }
            }
            nUnits = writeIdx;
            if (qhp <= 0.0) {
                score -= 10000000.0;
                dead = true;
                break;
            }
            score -= params.hitPenalty * knightHits;
            score -= params.enemyTowerHitPenalty * towerHits;
            score -= params.towerDamagePenalty * towerHpLost;
            score -= params.towerDestroyPenalty *
                     static_cast<double>(towersDestroyed);
            score += params.damageReward * effectiveDamage + killBonus;
            // Corridor / overlapping tower cover at the end of the turn.
            int coverCount = 0;
            for (int ti = 0; ti < nTowers; ++ti) {
                const SimTower& t = towers[static_cast<std::size_t>(ti)];
                if (!t.alive || t.hp <= 0.0) continue;
                const double d = std::hypot(qxh - t.x, qyh - t.y);
                if (d < t.range - 12.0) {
                    ++coverCount;
                } else if (d < t.range + 30.0) {
                    score += params.coverReward * 0.22;
                }
            }
            score += params.coverReward * static_cast<double>(coverCount);
            if (coverCount >= 2) score += params.overlapBonus;
            if (nTowers > 0 && coverCount == 0) {
                score -= params.outsideCoverPenalty;
            }
            const double anchorD = std::hypot(qxh - anchor.x, qyh - anchor.y);
            score -= params.anchorWeight * anchorD;
            const double edge = std::min(
                std::min(qxh, 1920.0 - qxh), std::min(qyh, 1000.0 - qyh));
            if (edge < 60.0) score -= params.edgePenalty * (60.0 - edge);
            for (const auto& et : enemyTowers) {
                const double d = std::hypot(qxh - et.x, qyh - et.y);
                if (d < et.range + 40.0) {
                    score -= params.enemyTowerAuraPenalty;
                }
            }
            double minK = 1e9;
            for (int i = 0; i < nUnits; ++i) {
                const SimUnit& u = units[static_cast<std::size_t>(i)];
                if (u.type == 0 && u.hp > 0) {
                    minK = std::min(minK, std::hypot(qxh - u.x, qyh - u.y));
                }
            }
            if (minK < 1e8) {
                score += params.distanceReward * std::min(minK, 300.0);
            }
            if (params.hasTaskGoal) {
                const double gd =
                    std::hypot(qxh - params.taskGoal.x, qyh - params.taskGoal.y);
                score -= params.taskWeight * gd;
                if (!reachedGoal && gd <= params.taskTouchRadius) {
                    reachedGoal = true;
                    score += params.taskReachBonus;
                }
            }
        }
        if (useExtra) score += params.buildBonus;
        (void)dead;
        return score;
    };

    // Determine whether the optional extra build is a tower repair, a new
    // tower, or a non-tower build (simulated as staying put).
    int extraTowerIdx = -1;
    if (extraSite >= 0 && extraKind == cr011::BuildKind::Tower) {
        const cr011::PublicSite* es = findSite(view, extraSite);
        if (es) {
            if (es->side == 0 && es->kind == 1) {
                for (int ti = 0; ti < towerCount; ++ti) {
                    if (baseTowers[static_cast<std::size_t>(ti)].id == extraSite) {
                        extraTowerIdx = ti;
                        break;
                    }
                }
            } else if (siteIsNeutralEmpty(*es) ||
                       (es->side == 0 && es->kind == 0)) {
                extraTowerIdx = -2;
            }
        }
    }

    bool haveBest = false;
    double bestScore = -1e300;
    int bestKind = 0;  // 0 heading, 1 stay, 2 extra
    double bestUx = 0.0;
    double bestUy = 0.0;
    for (int k = 0; k < 24; ++k) {
        const double ang = static_cast<double>(k) * 15.0 * kPi / 180.0;
        const double ux = std::cos(ang);
        const double uy = std::sin(ang);
        const double sc = evaluate(0, ux, uy, false, -1);
        if (!haveBest || sc > bestScore + 1e-9) {
            haveBest = true;
            bestScore = sc;
            bestKind = 0;
            bestUx = ux;
            bestUy = uy;
        }
    }
    if (params.hasTaskGoal) {
        const double sc = evaluate(2, 0.0, 0.0, false, -1);
        if (!haveBest || sc > bestScore + 1e-9) {
            haveBest = true;
            bestScore = sc;
            bestKind = 2;
        }
    }
    {
        const double sc = evaluate(1, 0.0, 0.0, false, -1);
        if (!haveBest || sc > bestScore + 1e-9) {
            haveBest = true;
            bestScore = sc;
            bestKind = 1;
        }
    }
    if (extraSite >= 0) {
        const double sc = evaluate(1, 0.0, 0.0, true, extraTowerIdx);
        if (!haveBest || sc > bestScore + 1e-9) {
            haveBest = true;
            bestScore = sc;
            bestKind = 3;
        }
    }
    if (bestKind == 1) return cr011::QueenAction::wait();
    if (bestKind == 3) {
        return cr011::QueenAction::build_at(extraSite, extraKind);
    }
    if (bestKind == 2 && params.hasTaskGoal) {
        return navigateMove(view, qx, qy, params.taskGoal.x, params.taskGoal.y,
                            params.taskSiteId, true);
    }
    const int tx = clampI(
        static_cast<int>(
            std::lround(clampD(qx + 60.0 * bestUx, 30.0, 1890.0))),
        30, 1890);
    const int ty = clampI(
        static_cast<int>(
            std::lround(clampD(qy + 60.0 * bestUy, 30.0, 970.0))),
        30, 970);
    const int qix = clampI(static_cast<int>(std::lround(qx)), 30, 1890);
    const int qiy = clampI(static_cast<int>(std::lround(qy)), 30, 970);
    if (tx == qix && ty == qiy) return cr011::QueenAction::wait();
    return cr011::QueenAction::move(tx, ty);
}

// ---------------------------------------------------------------------------
// Task / construction plumbing
// ---------------------------------------------------------------------------
enum class TaskKind : int {
    None = 0,
    Mine = 1,
    MineUpgrade = 2,
    Tower = 3,
    KnightBarrack = 4,
    GiantBarrack = 5,
};

struct TaskState {
    TaskKind kind = TaskKind::None;
    int site = -1;
    int targetRate = 0;
    int targetHp = 0;
    int startedTurn = 0;
    int bestDist = 1000000;
    int staleTurns = 0;
    int purpose = 0;  // 0 normal, 1 repurpose, 2 giant

    bool active() const { return kind != TaskKind::None; }
};

inline void resetTask(TaskState& t) {
    t = TaskState{};
    t.startedTurn = 0;
    t.bestDist = 1000000;
}

enum class TaskCheck { Done, NeedBuild, Invalid };

inline TaskCheck checkTask(const cr011::PublicView& view,
                           const TaskState& task) {
    const cr011::PublicSite* sp = findSite(view, task.site);
    if (!sp) return TaskCheck::Invalid;
    const cr011::PublicSite& s = *sp;
    switch (task.kind) {
        case TaskKind::None:
            return TaskCheck::Done;
        case TaskKind::Mine:
            if (s.side == 0 && s.kind == 0) return TaskCheck::Done;
            if (siteIsNeutralEmpty(s)) {
                if (s.gold == 0) return TaskCheck::Invalid;
                return TaskCheck::NeedBuild;
            }
            return TaskCheck::Invalid;
        case TaskKind::MineUpgrade:
            if (s.side != 0 || s.kind != 0) return TaskCheck::Invalid;
            if (s.value >= task.targetRate) return TaskCheck::Done;
            if (s.cap >= 0 && s.value >= s.cap) return TaskCheck::Done;
            return TaskCheck::NeedBuild;
        case TaskKind::Tower:
            if (s.side == 0 && s.kind == 1) {
                if (s.value >= 800) return TaskCheck::Done;
                if (task.targetHp <= 0 || s.value >= task.targetHp) {
                    return TaskCheck::Done;
                }
                return TaskCheck::NeedBuild;
            }
            if (siteIsNeutralEmpty(s)) return TaskCheck::NeedBuild;
            if (s.side == 0 && s.kind == 0 && countOwnMines(view) >= 2) {
                return TaskCheck::NeedBuild;
            }
            return TaskCheck::Invalid;
        case TaskKind::KnightBarrack:
            if (s.side == 0 && s.kind == 2 && s.sub == 0) return TaskCheck::Done;
            if (s.side == 1) return TaskCheck::Invalid;
            if (s.kind == 2 && s.value > 0) return TaskCheck::Invalid;
            if (siteIsNeutralEmpty(s)) return TaskCheck::NeedBuild;
            if (s.side == 0 && s.kind == 0) {
                if (countOwnMines(view) >= 2) return TaskCheck::NeedBuild;
                return TaskCheck::Invalid;
            }
            if (s.side == 0 && s.kind == 2 && s.sub == 2) {
                if (countOwnBarracks(view, 0) >= 1) return TaskCheck::NeedBuild;
                return TaskCheck::Invalid;
            }
            return TaskCheck::Invalid;
        case TaskKind::GiantBarrack:
            if (s.side == 0 && s.kind == 2 && s.sub == 2) return TaskCheck::Done;
            if (s.side == 1) return TaskCheck::Invalid;
            if (s.kind == 2 && s.value > 0) return TaskCheck::Invalid;
            if (siteIsNeutralEmpty(s)) return TaskCheck::NeedBuild;
            if (s.side == 0 && s.kind == 0) {
                if (countOwnMines(view) >= 2 && countOwnBarracks(view, 0) >= 1) {
                    return TaskCheck::NeedBuild;
                }
                return TaskCheck::Invalid;
            }
            if (s.side == 0 && s.kind == 2 && s.sub == 0) {
                if (countOwnBarracks(view, 0) >= 2) return TaskCheck::NeedBuild;
                return TaskCheck::Invalid;
            }
            return TaskCheck::Invalid;
    }
    return TaskCheck::Invalid;
}

inline cr011::BuildKind taskBuildKind(TaskKind kind) {
    switch (kind) {
        case TaskKind::Mine:
        case TaskKind::MineUpgrade:
            return cr011::BuildKind::Mine;
        case TaskKind::Tower:
            return cr011::BuildKind::Tower;
        case TaskKind::KnightBarrack:
            return cr011::BuildKind::BarracksKnight;
        case TaskKind::GiantBarrack:
            return cr011::BuildKind::BarracksGiant;
        case TaskKind::None:
            break;
    }
    return cr011::BuildKind::Mine;
}

inline void updateKnownCaps(const cr011::PublicView& view,
                            std::array<int, kMaxSites>& caps) {
    for (const auto& s : view.sites) {
        if (s.id >= 0 && s.id < kMaxSites && s.cap >= 0) {
            caps[static_cast<std::size_t>(s.id)] = s.cap;
        }
    }
}

inline void updateKnownGold(const cr011::PublicView& view,
                            std::array<int, kMaxSites>& golds) {
    for (const auto& s : view.sites) {
        if (s.id >= 0 && s.id < kMaxSites && s.gold >= 0) {
            golds[static_cast<std::size_t>(s.id)] = s.gold;
        }
    }
}

inline int knownCap(const std::array<int, kMaxSites>& caps, int id) {
    if (id < 0 || id >= kMaxSites) return 2;
    const int v = caps[static_cast<std::size_t>(id)];
    return v < 0 ? 2 : v;
}

inline int knownGold(const std::array<int, kMaxSites>& golds, int id) {
    if (id < 0 || id >= kMaxSites) return 220;
    const int v = golds[static_cast<std::size_t>(id)];
    return v < 0 ? 220 : v;
}

inline bool siteDepleted(const cr011::PublicSite& s,
                         const std::array<int, kMaxSites>& golds) {
    if (s.gold == 0) return true;
    return knownGold(golds, s.id) <= 0;
}

inline bool siteCoveredByOwnTower(const cr011::PublicView& view,
                                  const cr011::PublicSite& s,
                                  double extra) {
    const Pt p = sitePoint(s);
    for (const auto& t : view.sites) {
        if (t.side != 0 || t.kind != 1 || t.value <= 0) continue;
        const double r = (t.sub > 0 ? static_cast<double>(t.sub)
                                    : towerRangeFor(t.value, t.r)) +
                         extra;
        if (dist(p, sitePoint(t)) <= r) return true;
    }
    return false;
}

inline bool siteInEnemyTowerRange(const cr011::PublicView& view,
                                  const cr011::PublicSite& s,
                                  double extra) {
    const Pt p = sitePoint(s);
    for (const auto& t : view.sites) {
        if (t.side != 1 || t.kind != 1 || t.value <= 0) continue;
        const double r = (t.sub > 0 ? static_cast<double>(t.sub)
                                    : towerRangeFor(t.value, t.r)) +
                         extra;
        if (dist(p, sitePoint(t)) <= r) return true;
    }
    return false;
}

// Tower site scoring shared by new-tower placement and legal mine->tower
// repurposing. Candidates must already be filtered by the caller.
inline int chooseNextTowerSite(const cr011::PublicView& view, const Pt& home,
                               const Pt& enemyHome, bool onlyOwnMine,
                               double maxHomeDist) {
    int best = -1;
    double bestScore = 1e18;
    std::vector<const cr011::PublicSite*> towers;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1) towers.push_back(&s);
    }
    for (const auto& s : view.sites) {
        if (onlyOwnMine) {
            if (!(s.side == 0 && s.kind == 0)) continue;
            if (countOwnMines(view) < 2) continue;
        } else {
            if (s.side == 1) continue;
            if (s.kind == 1 || s.kind == 2) continue;
            if (s.side == 0 && s.kind == 0) continue;
            if (!siteIsNeutralEmpty(s)) continue;
            if (siteInEnemyTowerRange(view, s, 55.0)) continue;
        }
        const double dHome = dist(sitePoint(s), home);
        if (dHome > maxHomeDist) continue;
        if (!towers.empty() && dHome > 520.0) continue;
        double minTD = 700.0;
        double coverOwn = 0.0;
        for (const auto* t : towers) {
            const double d = dist(sitePoint(s), sitePoint(*t));
            minTD = std::min(minTD, d);
            if (d <= 390.0) coverOwn += 1.0;
        }
        const double dEnemy = dist(sitePoint(s), enemyHome);
        if (towers.empty()) {
            double covSites = 0.0;
            for (const auto& o : view.sites) {
                if (o.side == 0 && (o.kind == 0 ||
                                    (o.kind == 2 && o.sub == 0))) {
                    if (dist(sitePoint(s), sitePoint(o)) <= 360.0) {
                        covSites += 1.0;
                    }
                }
            }
            const double along = alongAxis(s, home, enemyHome);
            const double score = 1.00 * dHome - 0.12 * along -
                                 0.22 * static_cast<double>(s.r) -
                                 26.0 * covSites;
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
            continue;
        }
        int coveringTowers = 0;
        for (const auto* t : towers) {
            const double r = (t->sub > 0 ? static_cast<double>(t->sub)
                                         : towerRangeFor(t->value, t->r));
            if (dist(sitePoint(s), sitePoint(*t)) <= r - 20.0) {
                ++coveringTowers;
            }
        }
        if (!towers.empty() && coveringTowers == 0) continue;
        if (towers.size() >= 2U && coveringTowers < 2) continue;
        if (minTD > 460.0) continue;
        const double along = alongAxis(s, home, enemyHome);
        double covSites = 0.0;
        for (const auto& o : view.sites) {
            if (o.side != 0) continue;
            if (o.kind == 0 || (o.kind == 2 && o.sub == 0)) {
                if (dist(sitePoint(s), sitePoint(o)) <= 360.0) {
                    covSites += 1.0;
                }
            }
        }
        double score = 0.85 * dHome + 0.60 * std::abs(minTD - 270.0) -
                       0.16 * along - 0.18 * static_cast<double>(s.r) -
                       34.0 * covSites - 30.0 * coverOwn;
        if (minTD < 105.0) score += 220.0;
        if (dHome > 480.0) score += 180.0;
        if (dEnemy < 420.0) score += 120.0;
        if (score < bestScore - 1e-9) {
            bestScore = score;
            best = s.id;
        }
    }
    return best;
}

}  // namespace detail

// ---------------------------------------------------------------------------
// DelayedForwardPressure
// ---------------------------------------------------------------------------
class DelayedForwardPressure final : public cr011::IOpponent {
public:
    DelayedForwardPressure() {
        for (auto& v : knownCap_) v = -1;
        for (auto& v : knownGold_) v = -1;
        for (auto& v : cooldownUntil_) v = 0;
    }

    cr011::Decision play(const cr011::PublicView& view) override {
        cr011::Decision decision;
        if (!init_ && view.turn >= 1) {
            init_ = true;
            const auto* q = detail::findOwnQueen(view);
            const auto* eq = detail::findEnemyQueen(view);
            if (q) {
                home_ = detail::unitPoint(*q);
                startHp_ = std::max(1, q->hp);
            }
            if (eq) {
                enemyHome_ = detail::unitPoint(*eq);
            } else if (q) {
                enemyHome_ = detail::Pt{1920.0 - home_.x, 1000.0 - home_.y};
            }
        }
        detail::updateKnownCaps(view, knownCap_);
        detail::updateKnownGold(view, knownGold_);
        const auto* q = detail::findOwnQueen(view);
        if (!q) {
            decision.queen = cr011::QueenAction::wait();
            return decision;
        }
        const detail::Pt qp = detail::unitPoint(*q);
        const int ownMines = detail::countOwnMines(view);
        const int ownTowers = detail::countOwnTowers(view);
        const int ownKnight = detail::countOwnBarracks(view, 0);
        if (ownKnight > 0) k1Completed_ = true;
        const int income = detail::ownIncome(view);

        decision.train = chooseTrain(view, ownKnight, income);
        decision.queen = chooseQueen(view, qp, ownMines, ownTowers, ownKnight,
                                     income);
        return decision;
    }

private:
    bool init_ = false;
    detail::Pt home_{200.0, 200.0};
    detail::Pt enemyHome_{1720.0, 800.0};
    int startHp_ = 100;
    std::array<int, detail::kMaxSites> knownCap_{};
    std::array<int, detail::kMaxSites> knownGold_{};
    std::array<int, detail::kMaxSites> cooldownUntil_{};
    detail::TaskState task_;
    int firstTrainTurn_ = -1;
    int secondTrainTurn_ = -1;
    int lastTrainTurn_ = -1;
    int trainsIssued_ = 0;
    int burstBarracks_ = -1;
    int burstNextTurn_ = -1;
    bool openingBurstDone_ = false;
    int forwardSite_ = -1;
    bool k1Completed_ = false;
    double prevDirX_ = 0.0;
    double prevDirY_ = 0.0;
    bool hasPrevDir_ = false;

    static constexpr int kOpenTowerTargetHp = 560;
    static constexpr int kTowerTargetHp = 600;
    static constexpr int kTowerRepairThreshold = 520;
    static constexpr int kDelayedTrigger = 420;

    void setSiteCooldown(int site, int untilTurn) {
        if (site >= 0 && site < detail::kMaxSites) {
            cooldownUntil_[static_cast<std::size_t>(site)] = untilTurn;
        }
    }

    bool siteOnCooldown(int id, int turn) const {
        if (id < 0 || id >= detail::kMaxSites) return false;
        return cooldownUntil_[static_cast<std::size_t>(id)] > turn;
    }

    // --- site selection ----------------------------------------------------
    int chooseHomeTower1Site(const cr011::PublicView& view) const {
        int best = detail::chooseNextTowerSite(view, home_, enemyHome_, false,
                                               760.0);
        if (best >= 0) return best;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.side == 1) continue;
            if (s.kind == 1 || s.kind == 2) continue;
            if (s.side == 0 && s.kind == 0) continue;
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            double score = detail::dist(detail::sitePoint(s), home_) -
                           0.15 * static_cast<double>(s.r);
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    int chooseHomeTower2Site(const cr011::PublicView& view) const {
        int best =
            detail::chooseNextTowerSite(view, home_, enemyHome_, false, 660.0);
        if (best >= 0) return best;
        return detail::chooseNextTowerSite(view, home_, enemyHome_, false,
                                           950.0);
    }

    int chooseHomeMineSite(const cr011::PublicView& view,
                           double maxRadius) const {
        const int ownTowers = detail::countOwnTowers(view);
        int best = -1;
        double bestScore = 1e18;
        for (int pass = 0; pass < 2 && best < 0; ++pass) {
            for (const auto& s : view.sites) {
                if (!detail::siteIsNeutralEmpty(s)) continue;
                if (siteOnCooldown(s.id, view.turn)) continue;
                if (detail::siteDepleted(s, knownGold_)) continue;
                const double dHome = detail::dist(detail::sitePoint(s), home_);
                if (dHome > maxRadius) continue;
                const bool covered =
                    detail::siteCoveredByOwnTower(view, s, 25.0);
                if (ownTowers > 0 && pass == 0 && !covered) continue;
                const int cap = detail::knownCap(knownCap_, s.id);
                const int reserve = detail::knownGold(knownGold_, s.id);
                const double ax = enemyHome_.x - home_.x;
                const double ay = enemyHome_.y - home_.y;
                const double alen = std::sqrt(ax * ax + ay * ay);
                const double ux = alen > 1e-9 ? ax / alen : 1.0;
                const double uy = alen > 1e-9 ? ay / alen : 0.0;
                const double along =
                    detail::alongAxis(s, home_, enemyHome_);
                const double lat =
                    std::abs((s.x - home_.x) * uy - (s.y - home_.y) * ux);
                double score = dHome - 30.0 * static_cast<double>(cap) -
                               0.14 * static_cast<double>(reserve) -
                               0.12 * static_cast<double>(s.r) +
                               (k1Completed_ ? 0.55 : 0.08) * along -
                               (k1Completed_ ? 0.45 : 0.06) *
                                   std::min(lat, 450.0);
                if (covered) score -= 190.0;
                if (detail::siteInEnemyTowerRange(view, s, 60.0)) {
                    score += 520.0;
                }

                if (score < bestScore - 1e-9) {
                    bestScore = score;
                    best = s.id;
                }
            }
        }
        return best;
    }

    int chooseMineUpgradeSite(const cr011::PublicView& view, int income,
                              int targetIncome) const {
        if (income >= targetIncome) return -1;
        int best = -1;
        double bestScore = 1e18;
        int bestTarget = 0;
        const auto* q = detail::findOwnQueen(view);
        const detail::Pt qp = q ? detail::unitPoint(*q) : home_;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 0) continue;
            if (s.value <= 0) continue;
            const int cap = s.cap >= 0 ? s.cap : detail::knownCap(knownCap_, s.id);
            if (s.value >= cap) continue;
            if (s.value >= 4) continue;
            if (s.gold == 0) continue;
            if (s.gold >= 0 && s.gold < 18) continue;
            const int need = std::max(1, targetIncome - income);
            int targetRate = std::min(cap, std::min(4, s.value + need));
            if (targetRate <= s.value) continue;
            const double d = detail::dist(qp, detail::sitePoint(s));
            const double score =
                static_cast<double>(s.value) * 120.0 + 0.35 * d -
                0.05 * static_cast<double>(std::max(0, s.gold));
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
                bestTarget = targetRate;
            }
        }
        if (best >= 0) {
            upgradeTargetCache_ = bestTarget;
        }
        return best;
    }

    int chooseTowerRepairSite(const cr011::PublicView& view,
                              int threshold) const {
        int best = -1;
        int bestHp = 1000000;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 1) continue;
            if (s.value >= threshold) continue;
            if (s.value >= 800) continue;
            if (s.value < bestHp) {
                bestHp = s.value;
                best = s.id;
            }
        }
        return best;
    }

    static int estimatedBuildTurn(const detail::Pt& qp,
                                  const cr011::PublicSite& s, int turn) {
        const double d = detail::dist(qp, detail::sitePoint(s));
        const double gap = std::max(
            0.0, d - (static_cast<double>(s.r) + detail::kQueenRadius +
                      detail::kTouchMargin));
        const int travel = gap <= 1e-6
                               ? 0
                               : static_cast<int>(std::ceil(gap / 52.0));
        return turn + travel;
    }

    int chooseSafeForwardSite(const cr011::PublicView& view,
                              const detail::Pt& qp) const {
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            if (s.gold == 0) continue;
            const double along = detail::alongAxis(s, home_, enemyHome_);
            const double dEnemy = detail::distToEnemyHome(s, enemyHome_);
            if (along < 60.0 || dEnemy < 420.0) continue;
            double minTowerDist = 600.0;
            for (const auto& t : view.sites) {
                if (t.side == 0 && t.kind == 1) {
                    minTowerDist = std::min(
                        minTowerDist,
                        detail::dist(detail::sitePoint(s), detail::sitePoint(t)));
                }
            }
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            const double dQ = detail::dist(qp, detail::sitePoint(s));
            const double ax = enemyHome_.x - home_.x;
            const double ay = enemyHome_.y - home_.y;
            const double alen = std::sqrt(ax * ax + ay * ay);
            const double ux = alen > 1e-9 ? ax / alen : 1.0;
            const double uy = alen > 1e-9 ? ay / alen : 0.0;
            const double lat =
                std::abs((s.x - home_.x) * uy - (s.y - home_.y) * ux);
            double score = 0.85 * dQ + 0.35 * dHome + 0.60 * minTowerDist -
                           0.35 * along + 0.50 * lat -
                           0.10 * static_cast<double>(s.r);
            if (minTowerDist < 400.0) score -= 180.0;
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    int chooseForwardSite(const cr011::PublicView& view,
                          const detail::Pt& qp) const {
        int best = -1;
        double bestScore = 1e18;
        const double ax = enemyHome_.x - home_.x;
        const double ay = enemyHome_.y - home_.y;
        const double alen = std::sqrt(ax * ax + ay * ay);
        const double ux = alen > 1e-9 ? ax / alen : 1.0;
        const double uy = alen > 1e-9 ? ay / alen : 0.0;
        if (view.turn >= 30) {
            const int safe = chooseSafeForwardSite(view, qp);
            if (safe >= 0) return safe;
        }
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            if (s.gold == 0) continue;
            const double along = detail::alongAxis(s, home_, enemyHome_);
            const double dEnemy = detail::distToEnemyHome(s, enemyHome_);
            if (along < 120.0 || along > 1000.0 || dEnemy < 500.0) continue;
            const double lat =
                std::abs((s.x - home_.x) * uy - (s.y - home_.y) * ux);
            if (lat > 520.0) continue;
            const int buildTurn = estimatedBuildTurn(qp, s, view.turn);
            if (buildTurn > 39) continue;
            if (detail::siteInEnemyTowerRange(view, s, 45.0)) continue;
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            if (dHome > 900.0) continue;
            double minTowerDist = 700.0;
            for (const auto& t : view.sites) {
                if (t.side == 0 && t.kind == 1) {
                    minTowerDist = std::min(
                        minTowerDist,
                        detail::dist(detail::sitePoint(s), detail::sitePoint(t)));
                }
            }
            const double dQ = detail::dist(qp, detail::sitePoint(s));
            double score = 0.90 * dQ + 0.35 * dHome -
                           0.45 * along + 0.75 * lat +
                           0.55 * std::abs(minTowerDist - 340.0) -
                           0.12 * static_cast<double>(s.r);
            if (detail::countOwnTowers(view) > 0 &&
                !detail::siteCoveredByOwnTower(view, s, -12.0)) {
                score += 4200.0;
            }
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best >= 0) return best;
        return chooseSafeForwardSite(view, qp);
    }

    // --- task lifecycle ----------------------------------------------------
    void clearTask(int viewTurn, int cooldownTurns) {
        if (task_.site >= 0) setSiteCooldown(task_.site, viewTurn + cooldownTurns);
        detail::resetTask(task_);
    }

    void assignTask(detail::TaskKind kind, int site, int turn, int targetRate,
                    int targetHp, int purpose) {
        task_ = detail::TaskState{};
        task_.kind = kind;
        task_.site = site;
        task_.targetRate = targetRate;
        task_.targetHp = targetHp;
        task_.startedTurn = turn;
        task_.bestDist = 1000000;
        task_.staleTurns = 0;
        task_.purpose = purpose;
    }

    void applyBuildSideEffects(const cr011::PublicSite& preSite) {
        if (task_.kind == detail::TaskKind::KnightBarrack) {
            k1Completed_ = true;
            if (forwardSite_ < 0) forwardSite_ = preSite.id;
        } else if (task_.kind == detail::TaskKind::Tower) {
            if (task_.purpose == 1 && preSite.side == 0 && preSite.kind == 0) {
                ++repurposeCount_;
                towerRepurposeDone_ = true;
            }
        }
    }

    bool keepTaskAfterBuild(const cr011::PublicSite& preSite) const {
        if (task_.kind == detail::TaskKind::MineUpgrade) {
            const int cap =
                preSite.cap >= 0 ? preSite.cap
                                 : detail::knownCap(knownCap_, preSite.id);
            const int newVal = preSite.value + 1;
            return newVal < task_.targetRate && newVal < cap;
        }
        if (task_.kind == detail::TaskKind::Tower) {
            const int newHp = preSite.kind == 1
                                  ? std::min(800, preSite.value + 100)
                                  : 200;
            return task_.targetHp > 0 && newHp < task_.targetHp;
        }
        return false;
    }

    cr011::QueenAction doTaskBuild(const cr011::PublicSite& preSite) {
        const cr011::QueenAction act =
            cr011::QueenAction::build_at(task_.site,
                                         detail::taskBuildKind(task_.kind));
        applyBuildSideEffects(preSite);
        if (!keepTaskAfterBuild(preSite)) {
            detail::resetTask(task_);
        } else {
            task_.startedTurn = lastViewTurn_;
        }
        return act;
    }

    cr011::QueenAction advanceTask(const cr011::PublicView& view,
                                   const detail::Pt& qp) {
        const detail::TaskCheck chk = detail::checkTask(view, task_);
        if (chk == detail::TaskCheck::Done) {
            if (task_.kind == detail::TaskKind::KnightBarrack) {
                k1Completed_ = true;
            }
            detail::resetTask(task_);
            return cr011::QueenAction::wait();
        }
        if (chk == detail::TaskCheck::Invalid) {
            clearTask(view.turn, 8);
            return cr011::QueenAction::wait();
        }
        const cr011::PublicSite* sp = detail::findSite(view, task_.site);
        if (!sp) {
            clearTask(view.turn, 8);
            return cr011::QueenAction::wait();
        }
        if (view.touched == task_.site) {
            return doTaskBuild(*sp);
        }
        const int d = static_cast<int>(detail::dist(qp, detail::sitePoint(*sp)));
        if (d < task_.bestDist - 4) {
            task_.bestDist = d;
            task_.staleTurns = 0;
        } else {
            task_.staleTurns += 1;
        }
        if (task_.staleTurns > 26) {
            clearTask(view.turn, 10);
            return cr011::QueenAction::wait();
        }
        return detail::navigateMove(view, qp.x, qp.y, sp->x, sp->y, sp->id,
                                    true);
    }

    // --- training ----------------------------------------------------------
    cr011::TrainAction chooseTrain(const cr011::PublicView& view,
                                   int ownKnight, int income) {
        cr011::TrainAction train;
        if (view.turn > 225) return train;
        if (ownKnight <= 0) return train;
        auto findReadyKnight = [&](int preferSite) -> int {
            int fallback = -1;
            for (const auto& s : view.sites) {
                if (s.side != 0 || s.kind != 2 || s.sub != 0) continue;
                if (s.value != 0) continue;
                if (s.id == preferSite) return s.id;
                if (fallback < 0 || s.id < fallback) fallback = s.id;
            }
            return fallback;
        };
        if (!openingBurstDone_) {
            if (burstBarracks_ >= 0 && burstNextTurn_ > 0) {
                if (view.turn >= burstNextTurn_) {
                    const cr011::PublicSite* s =
                        detail::findSite(view, burstBarracks_);
                    if (!s || s->side != 0 || s->kind != 2 || s->sub != 0) {
                        burstBarracks_ = -1;
                        burstNextTurn_ = -1;
                        openingBurstDone_ = true;
                    } else if (s->value == 0 && view.gold >= 80) {
                        train.sites.push_back(s->id);
                        lastTrainTurn_ = view.turn;
                        if (firstTrainTurn_ < 0) {
                            firstTrainTurn_ = view.turn;
                        } else if (secondTrainTurn_ < 0) {
                            secondTrainTurn_ = view.turn;
                        }
                        trainsIssued_ += 1;
                        burstBarracks_ = -1;
                        burstNextTurn_ = -1;
                        openingBurstDone_ = true;
                    }
                }
                return train;
            }
            const int ready = findReadyKnight(forwardSite_);
            if (ready < 0) return train;
            const int threshold =
                detail::clampI(160 - 5 * income, 150, 220);
            if (view.gold < threshold) return train;
            train.sites.push_back(ready);
            lastTrainTurn_ = view.turn;
            if (firstTrainTurn_ < 0) firstTrainTurn_ = view.turn;
            trainsIssued_ += 1;
            burstBarracks_ = ready;
            burstNextTurn_ = view.turn + 5;
            return train;
        }
        // Post-opening sustained pressure: spend whenever a batch is ready.
        std::vector<int> readySites;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 2 && s.sub == 0 && s.value == 0) {
                readySites.push_back(s.id);
            }
        }
        std::sort(readySites.begin(), readySites.end(),
                  [&](int a, int b) {
                      const auto* sa = detail::findSite(view, a);
                      const auto* sb = detail::findSite(view, b);
                      const double da =
                          sa ? detail::dist(detail::sitePoint(*sa), enemyHome_)
                             : 1e18;
                      const double db =
                          sb ? detail::dist(detail::sitePoint(*sb), enemyHome_)
                             : 1e18;
                      if (std::abs(da - db) > 1e-9) return da < db;
                      return a < b;
                  });
        int budget = view.gold;
        for (int id : readySites) {
            if (budget < 80) break;
            if (train.sites.size() >= 2U) break;
            train.sites.push_back(id);
            budget -= 80;
            lastTrainTurn_ = view.turn;
            if (secondTrainTurn_ < 0) secondTrainTurn_ = view.turn;
            trainsIssued_ += 1;
        }
        return train;
    }

    // --- tactical / queen decision ----------------------------------------
    void selectDelayedTask(const cr011::PublicView& view,
                           const detail::Pt& qp) {
        const int ownMines = detail::countOwnMines(view);
        const int ownTowers = detail::countOwnTowers(view);
        const int ownKnight = detail::countOwnBarracks(view, 0);
        const int income = detail::ownIncome(view);
        auto assign = [&](detail::TaskKind kind, int site, int targetRate,
                          int targetHp, int purpose) -> bool {
            if (site < 0) return false;
            assignTask(kind, site, view.turn, targetRate, targetHp, purpose);
            return true;
        };
        // Prioritize repairing the tower targeted by an approaching enemy Giant.
        {
            const cr011::PublicUnit* giant = nullptr;
            double bestGiantDist = 650.0;
            for (const auto& u : view.units) {
                if (u.side != 1 || u.type != 2 || u.hp <= 0) continue;
                for (const auto& t : view.sites) {
                    if (t.side != 0 || t.kind != 1 || t.value <= 0) continue;
                    const double d = detail::dist(detail::unitPoint(u),
                                                  detail::sitePoint(t));
                    if (d < bestGiantDist) {
                        bestGiantDist = d;
                        giant = &u;
                    }
                }
            }
            if (giant) {
                int targetTower = -1;
                double bestD = 1e18;
                for (const auto& t : view.sites) {
                    if (t.side != 0 || t.kind != 1 || t.value <= 0) continue;
                    if (t.value >= 790) continue;
                    const double d = detail::dist(detail::unitPoint(*giant),
                                                  detail::sitePoint(t));
                    if (d < bestD) {
                        bestD = d;
                        targetTower = t.id;
                    }
                }
                if (targetTower >= 0 &&
                    assign(detail::TaskKind::Tower, targetTower, 0, 790, 0)) {
                    return;
                }
            }
        }
        if (!k1Completed_ && ownKnight == 0) {
            if (ownTowers == 0) {
                if (assign(detail::TaskKind::Tower,
                           chooseHomeTower1Site(view), 0,
                           kOpenTowerTargetHp, 0)) {
                    return;
                }
            }
            if (ownMines == 0) {
                if (assign(detail::TaskKind::Mine,
                           chooseHomeMineSite(view, 620.0), 0, 0, 0)) {
                    return;
                }
            }
            if (trainsIssued_ == 0 && income < 2) {
                const int up = chooseMineUpgradeSite(view, income, 2);
                if (up >= 0) {
                    if (assign(detail::TaskKind::MineUpgrade, up,
                               upgradeTargetCache_, 0, 0)) {
                        return;
                    }
                }
            }
            const int k1Site = chooseForwardSite(view, qp);
            const auto* k1Sp =
                k1Site >= 0 ? detail::findSite(view, k1Site) : nullptr;
            const int arrival =
                k1Sp ? estimatedBuildTurn(qp, *k1Sp, view.turn) : 999;
            const bool needTower2 = ownTowers < 2;
            if (needTower2 && (view.turn <= 18 ||
                               (k1Sp && arrival + 4 <= 39))) {
                if (assign(detail::TaskKind::Tower,
                           chooseHomeTower2Site(view), 0, 0, 0)) {
                    return;
                }
            }
            bool towerPrepNeeded = false;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 1 &&
                    s.value < kOpenTowerTargetHp) {
                    towerPrepNeeded = true;
                    break;
                }
            }
            if (k1Site >= 0 && arrival >= 23) {
                if (assign(detail::TaskKind::KnightBarrack, k1Site, 0, 0,
                           0)) {
                    return;
                }
            }
            if (k1Site >= 0 && arrival < 23 && towerPrepNeeded) {
                const int repair =
                    chooseTowerRepairSite(view, kOpenTowerTargetHp);
                if (assign(detail::TaskKind::Tower, repair, 0,
                           kOpenTowerTargetHp, 0)) {
                    return;
                }
            }
            return;
        }
        // Post-K1 sustainment: maintenance first, then rapid in-place
        // economy scaling to income 8-12, then optional connected third tower.
        if (ownMines == 0) {
            if (assign(detail::TaskKind::Mine,
                       chooseHomeMineSite(view, 780.0), 0, 0, 0)) {
                return;
            }
        }
        {
            const int repair =
                chooseTowerRepairSite(view, kTowerRepairThreshold);
            if (assign(detail::TaskKind::Tower, repair, 0, kTowerTargetHp,
                       0)) {
                return;
            }
        }
        if (ownTowers < 3) {
            const int site = detail::chooseNextTowerSite(
                view, home_, enemyHome_, false, 560.0);
            if (assign(detail::TaskKind::Tower, site, 0, kTowerTargetHp,
                       0)) {
                return;
            }
        }
        bool aboutToDeplete = false;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 0) continue;
            if (s.gold >= 0 && s.gold <= std::max(1, s.value) * 6) {
                aboutToDeplete = true;
                break;
            }
        }
        const int targetIncome = trainsIssued_ >= 1 ? 12 : 4;
        if (income < targetIncome) {
            const int up =
                chooseMineUpgradeSite(view, income, targetIncome);
            if (up >= 0) {
                if (assign(detail::TaskKind::MineUpgrade, up,
                           upgradeTargetCache_, 0, 0)) {
                    return;
                }
            }
        }
        {
            const bool needMine =
                (ownMines < 4 && income < 12) ||
                (aboutToDeplete && ownMines < 5) ||
                (income < 8 && ownMines < 5) || ownMines < 2;
            if (needMine) {
                int site = chooseHomeMineSite(view, 780.0);
                if (site < 0) site = chooseHomeMineSite(view, 1150.0);
                if (assign(detail::TaskKind::Mine, site, 0, 0, 0)) {
                    return;
                }
            }
        }
    }

    cr011::QueenAction chooseQueen(const cr011::PublicView& view,
                                   const detail::Pt& qp, int ownMines,
                                   int ownTowers, int ownKnight, int income) {
        (void)ownMines;
        (void)ownTowers;
        (void)ownKnight;
        (void)income;
        lastViewTurn_ = view.turn;
        if (task_.active()) {
            const detail::TaskCheck chk = detail::checkTask(view, task_);
            if (chk == detail::TaskCheck::Done) {
                if (task_.kind == detail::TaskKind::KnightBarrack) {
                    k1Completed_ = true;
                }
                detail::resetTask(task_);
            } else if (chk == detail::TaskCheck::Invalid) {
                clearTask(view.turn, 8);
            }
        }
        if (task_.active() && task_.kind != detail::TaskKind::Tower &&
            detail::countOwnMines(view) > 0) {
            const int preemptHp =
                k1Completed_ ? (kTowerRepairThreshold - 20) : 360;
            for (const auto& st : view.sites) {
                if (st.side == 0 && st.kind == 1 &&
                    st.value < preemptHp) {
                    clearTask(view.turn, 2);
                    break;
                }
            }
        }
        if (!task_.active()) {
            selectDelayedTask(view, qp);
        }
        const detail::Pt anchor = detail::towerCentroid(view, home_);
        const double nearKnight =
            detail::nearestEnemyKnightDistance(view, qp.x, qp.y);
        bool underCover = false;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1 && s.value > 0) {
                const double r = s.sub > 0 ? static_cast<double>(s.sub)
                                           : detail::towerRangeFor(s.value, s.r);
                if (detail::dist(qp, detail::sitePoint(s)) < r - 8.0) {
                    underCover = true;
                    break;
                }
            }
        }
        const int hpNow = currentHp(view);
        const bool lowHp =
            hpNow <= 0.42 * static_cast<double>(startHp_);
        (void)underCover;
        const bool threat =
            nearKnight < static_cast<double>(kDelayedTrigger) ||
            (lowHp && nearKnight < 580.0);

        const cr011::PublicSite* tSite =
            task_.active() ? detail::findSite(view, task_.site) : nullptr;
        bool taskBuildNow = false;
        if (task_.active() && tSite && view.touched == task_.site &&
            detail::checkTask(view, task_) == detail::TaskCheck::NeedBuild) {
            taskBuildNow = true;
        }
        if (!threat) {
            if (taskBuildNow && tSite) {
                const cr011::QueenAction act = doTaskBuild(*tSite);
                recordHeading(act, qp);
                return act;
            }
            if (task_.active() && tSite) {
                const int d = static_cast<int>(
                    detail::dist(qp, detail::sitePoint(*tSite)));
                if (d < task_.bestDist - 4) {
                    task_.bestDist = d;
                    task_.staleTurns = 0;
                } else {
                    task_.staleTurns += 1;
                }
                if (task_.staleTurns > 26) {
                    clearTask(view.turn, 10);
                } else {
                    const cr011::QueenAction act = detail::navigateMove(
                        view, qp.x, qp.y, tSite->x, tSite->y, tSite->id,
                        true);
                    recordHeading(act, qp);
                    return act;
                }
            }
            if (detail::dist(qp, anchor) > 110.0) {
                const cr011::QueenAction act = detail::navigateMove(
                    view, qp.x, qp.y, anchor.x, anchor.y, -1, true);
                recordHeading(act, qp);
                return act;
            }
            recordHeading(cr011::QueenAction::wait(), qp);
            return cr011::QueenAction::wait();
        }
        // Threat: dynamic danger-field tactical simulator, with task progress
        // and emergency on-touch build/repair candidates.
        if (task_.active()) {
            task_.bestDist = 1000000;
            task_.staleTurns = 0;
        }
        int extraSite = -1;
        cr011::BuildKind extraKind = cr011::BuildKind::Mine;
        if (taskBuildNow && tSite) {
            extraSite = tSite->id;
            extraKind = detail::taskBuildKind(task_.kind);
        }
        if (extraSite < 0 && view.touched >= 0) {
            const auto* ts = detail::findSite(view, view.touched);
            if (ts && ts->side == 0 && ts->kind == 1 && ts->value < 620) {
                extraSite = ts->id;
                extraKind = cr011::BuildKind::Tower;
            } else if (ts && ownTowers == 0 &&
                       detail::siteIsNeutralEmpty(*ts)) {
                extraSite = ts->id;
                extraKind = cr011::BuildKind::Tower;
            }
        }
        const bool economyTask =
            task_.active() &&
            (task_.kind == detail::TaskKind::Mine ||
             task_.kind == detail::TaskKind::MineUpgrade);
        detail::TacticalParams params;
        params.triggerRadius = kDelayedTrigger;
        params.horizon = 5;
        params.hitPenalty = economyTask ? 1400.0 : 900.0;
        params.coverReward = 100.0;
        params.overlapBonus = 32.0;
        params.anchorWeight = 0.45;
        params.outsideCoverPenalty = 1100.0;
        params.knightKillBonus = 240.0;
        params.taskWeight = economyTask ? 0.25 : 1.60;
        params.buildBonus = 35.0;
        params.taskReachBonus = economyTask ? 160.0 : 1800.0;
        if (task_.active() && tSite) {
            params.hasTaskGoal = true;
            params.taskGoal = detail::sitePoint(*tSite);
            params.taskTouchRadius =
                static_cast<double>(tSite->r) + detail::kQueenRadius + 3.0;
            params.taskSiteId = tSite->id;
        }
        const cr011::QueenAction act = detail::tacticalMove(
            view, qp.x, qp.y, anchor, prevDirX_, prevDirY_, hasPrevDir_,
            extraSite, extraKind, params);
        if (act.kind == cr011::QueenAction::Kind::Build && tSite &&
            task_.active() && act.site == task_.site) {
            doTaskBuild(*tSite);
        }
        recordHeading(act, qp);
        return act;
    }

    void recordHeading(const cr011::QueenAction& act, const detail::Pt& qp) {
        if (act.kind == cr011::QueenAction::Kind::Move) {
            const double dx = static_cast<double>(act.x) - qp.x;
            const double dy = static_cast<double>(act.y) - qp.y;
            const double d = std::sqrt(dx * dx + dy * dy);
            if (d > 1e-6) {
                prevDirX_ = dx / d;
                prevDirY_ = dy / d;
                hasPrevDir_ = true;
                return;
            }
        }
        hasPrevDir_ = false;
    }

    static int currentHp(const cr011::PublicView& view) {
        const auto* q = detail::findOwnQueen(view);
        return q ? q->hp : 0;
    }

    // Mutable scratch / bookkeeping (declared last for clarity).
    int lastViewTurn_ = 0;
    int repurposeCount_ = 0;
    bool towerRepurposeDone_ = false;
    mutable int upgradeTargetCache_ = 0;
};

// ---------------------------------------------------------------------------
// AggressiveAdaptive
// ---------------------------------------------------------------------------
inline constexpr int kAggressiveGiantBuildDeadline = 140;
inline constexpr int kAggressiveGiantTrainDeadline = 158;
inline constexpr int kAggressiveGiantCooldownTurns = 40;
inline constexpr int kAggressiveMaxGiantAttempts = 2;
inline constexpr int kAggressiveMaxGiantTrains = 2;

class AggressiveAdaptive final : public cr011::IOpponent {
public:
    enum class OpeningMode : int { FastPressure = 0, TwoMine = 1 };

    AggressiveAdaptive() {
        for (auto& v : knownCap_) v = -1;
        for (auto& v : knownGold_) v = -1;
        for (auto& v : cooldownUntil_) v = 0;
    }

    cr011::Decision play(const cr011::PublicView& view) override {
        cr011::Decision decision;
        if (!init_ && view.turn >= 1) {
            init_ = true;
            const auto* q = detail::findOwnQueen(view);
            const auto* eq = detail::findEnemyQueen(view);
            if (q) {
                home_ = detail::unitPoint(*q);
                startHp_ = std::max(1, q->hp);
            }
            if (eq) {
                enemyHome_ = detail::unitPoint(*eq);
            } else if (q) {
                enemyHome_ = detail::Pt{1920.0 - home_.x, 1000.0 - home_.y};
            }
            mode_ = selectOpeningMode(view);
            modeChosen_ = true;
        }
        detail::updateKnownCaps(view, knownCap_);
        detail::updateKnownGold(view, knownGold_);
        const auto* q = detail::findOwnQueen(view);
        if (!q) {
            decision.queen = cr011::QueenAction::wait();
            return decision;
        }
        const detail::Pt qp = detail::unitPoint(*q);
        const bool durableWall = wallDurable(view);
        if (durableWall) {
            if (giantWallTurns_ < 1000) ++giantWallTurns_;
        } else {
            giantWallTurns_ = 0;
        }
        const int ownMines = detail::countOwnMines(view);
        const int ownTowers = detail::countOwnTowers(view);
        const int ownKnight = detail::countOwnBarracks(view, 0);
        if (ownKnight > 0) k1Completed_ = true;
        const int income = detail::ownIncome(view);

        decision.train = chooseTrain(view, ownKnight, ownMines, income);
        decision.queen =
            chooseQueen(view, qp, ownMines, ownTowers, ownKnight, income);
        return decision;
    }

private:
    bool init_ = false;
    bool modeChosen_ = false;
    OpeningMode mode_ = OpeningMode::FastPressure;
    detail::Pt home_{200.0, 200.0};
    detail::Pt enemyHome_{1720.0, 800.0};
    int startHp_ = 100;
    std::array<int, detail::kMaxSites> knownCap_{};
    std::array<int, detail::kMaxSites> knownGold_{};
    std::array<int, detail::kMaxSites> cooldownUntil_{};
    detail::TaskState task_;
    bool k1Completed_ = false;
    int repurposeCount_ = 0;
    bool towerRepurposeDone_ = false;
    bool k2RepurposeDone_ = false;
    int giantAttempts_ = 0;
    int giantBuildOrders_ = 0;
    int giantTrains_ = 0;
    int giantWallTurns_ = 0;
    int nextGiantAllowedTurn_ = 0;
    int lastGiantTrainTurn_ = -1000;
    bool giantSaveActive_ = false;
    int giantSaveStartTurn_ = 0;
    double prevDirX_ = 0.0;
    double prevDirY_ = 0.0;
    bool hasPrevDir_ = false;
    int lastViewTurn_ = 0;
    mutable int upgradeTargetCache_ = 0;

    static constexpr int kAggTowerTargetHp = 600;
    static constexpr int kAggTowerRepairThreshold = 520;
    static constexpr int kAggTrigger = 400;

    static int giantNeededGold(int income) {
        return std::max(140, 220 - 10 * income);
    }

    static bool wallDurable(const cr011::PublicView& view) {
        return detail::countEnemyTowers(view) >= 3 &&
               detail::enemyTowerHp(view) >= 600;
    }

    static bool hasOwnGiantBarracks(const cr011::PublicView& view) {
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 2 && s.sub == 2) return true;
        }
        return false;
    }

    OpeningMode selectOpeningMode(const cr011::PublicView& view) const {
        const cr011::PublicSite* nearest = nullptr;
        const cr011::PublicSite* second = nullptr;
        double d1 = 1e18;
        double d2 = 1e18;
        int id1 = -1;
        int id2 = -1;
        double bestFwd = 1e18;
        int bestFwdId = -1;
        double bestFwdR = 0.0;
        double bestFwdDist = 0.0;
        for (const auto& s : view.sites) {
            const double d = detail::dist(detail::sitePoint(s), home_);
            if (d < d1 - 1e-9 || (std::abs(d - d1) <= 1e-9 && s.id < id1)) {
                d2 = d1;
                second = nearest;
                id2 = id1;
                d1 = d;
                nearest = &s;
                id1 = s.id;
            } else if (d < d2 - 1e-9 ||
                       (std::abs(d - d2) <= 1e-9 && s.id < id2)) {
                d2 = d;
                second = &s;
                id2 = s.id;
            }
            const double along = detail::alongAxis(s, home_, enemyHome_);
            const double dEnemy = detail::distToEnemyHome(s, enemyHome_);
            if (along >= 120.0 && dEnemy >= 450.0) {
                if (d < bestFwd - 1e-9 ||
                    (std::abs(d - bestFwd) <= 1e-9 && s.id < bestFwdId)) {
                    bestFwd = d;
                    bestFwdId = s.id;
                    bestFwdR = static_cast<double>(s.r);
                    bestFwdDist = d;
                }
            }
        }
        if (bestFwdId < 0) {
            bestFwdDist = d1;
            bestFwdR = nearest ? static_cast<double>(nearest->r) : 75.0;
        }
        const double secondDist =
            second ? detail::dist(detail::sitePoint(*second), home_) : d2;
        const double nearR = nearest ? static_cast<double>(nearest->r) : 75.0;
        const double score =
            bestFwdDist + 0.6 * secondDist - 1.2 * bestFwdR - 0.5 * nearR;
        return score <= 190.0 ? OpeningMode::FastPressure
                              : OpeningMode::TwoMine;
    }

    bool siteOnCooldown(int id, int turn) const {
        if (id < 0 || id >= detail::kMaxSites) return false;
        return cooldownUntil_[static_cast<std::size_t>(id)] > turn;
    }

    void setSiteCooldown(int site, int untilTurn) {
        if (site >= 0 && site < detail::kMaxSites) {
            cooldownUntil_[static_cast<std::size_t>(site)] = untilTurn;
        }
    }

    // --- site selection ----------------------------------------------------
    int chooseHomeMineSite(const cr011::PublicView& view,
                           double maxRadius) const {
        const int ownTowers = detail::countOwnTowers(view);
        int best = -1;
        double bestScore = 1e18;
        for (int pass = 0; pass < 2 && best < 0; ++pass) {
            for (const auto& s : view.sites) {
                if (!detail::siteIsNeutralEmpty(s)) continue;
                if (siteOnCooldown(s.id, view.turn)) continue;
                if (detail::siteDepleted(s, knownGold_)) continue;
                const double dHome = detail::dist(detail::sitePoint(s), home_);
                if (dHome > maxRadius) continue;
                const bool covered =
                    detail::siteCoveredByOwnTower(view, s, 25.0);
                if (ownTowers > 0 && pass == 0 && !covered) continue;
                const int cap = detail::knownCap(knownCap_, s.id);
                const int reserve = detail::knownGold(knownGold_, s.id);
                const double ax = enemyHome_.x - home_.x;
                const double ay = enemyHome_.y - home_.y;
                const double alen = std::sqrt(ax * ax + ay * ay);
                const double ux = alen > 1e-9 ? ax / alen : 1.0;
                const double uy = alen > 1e-9 ? ay / alen : 0.0;
                const double along =
                    detail::alongAxis(s, home_, enemyHome_);
                const double lat =
                    std::abs((s.x - home_.x) * uy - (s.y - home_.y) * ux);
                double score = dHome - 30.0 * static_cast<double>(cap) -
                               0.14 * static_cast<double>(reserve) -
                               0.12 * static_cast<double>(s.r) +
                               (k1Completed_ ? 0.55 : 0.08) * along -
                               (k1Completed_ ? 0.45 : 0.06) *
                                   std::min(lat, 450.0);
                if (covered) score -= 185.0;
                if (detail::siteInEnemyTowerRange(view, s, 60.0)) {
                    score += 520.0;
                }

                if (score < bestScore - 1e-9) {
                    bestScore = score;
                    best = s.id;
                }
            }
        }
        return best;
    }

    int chooseK1Site(const cr011::PublicView& view,
                     const detail::Pt& qp) const {
        int best = -1;
        double bestScore = 1e18;
        const bool fast = (mode_ == OpeningMode::FastPressure);
        const double ax = enemyHome_.x - home_.x;
        const double ay = enemyHome_.y - home_.y;
        const double alen = std::sqrt(ax * ax + ay * ay);
        const double ux = alen > 1e-9 ? ax / alen : 1.0;
        const double uy = alen > 1e-9 ? ay / alen : 0.0;
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            if (s.gold == 0) continue;
            const double along = detail::alongAxis(s, home_, enemyHome_);
            const double dEnemy = detail::distToEnemyHome(s, enemyHome_);
            const double lat =
                std::abs((s.x - home_.x) * uy - (s.y - home_.y) * ux);
            if (lat > 420.0) continue;
            if (fast) {
                if (along < 100.0 || dEnemy < 450.0) continue;
            } else {
                if (along < 220.0 || along > 900.0 || dEnemy < 500.0) continue;
            }
            const int projected = estimatedBuildTurn(qp, s, view.turn);
            if (projected > (fast ? 22 : 25)) continue;
            const double dQ = detail::dist(qp, detail::sitePoint(s));
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            double score = 0.0;
            if (fast) {
                score = dQ - 0.25 * along + 0.55 * lat -
                        0.15 * static_cast<double>(s.r);
            } else {
                score = 0.70 * dQ + 0.30 * dHome - 0.35 * along +
                        0.55 * lat - 0.10 * static_cast<double>(s.r);
            }
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best >= 0) return best;
        bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            if (s.gold == 0) continue;
            const double along = detail::alongAxis(s, home_, enemyHome_);
            if (along < 80.0) continue;
            const double dQ = detail::dist(qp, detail::sitePoint(s));
            const double score = dQ - 0.20 * along;
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    static int estimatedBuildTurn(const detail::Pt& qp,
                                  const cr011::PublicSite& s, int turn) {
        const double d = detail::dist(qp, detail::sitePoint(s));
        const double gap = std::max(
            0.0, d - (static_cast<double>(s.r) + detail::kQueenRadius +
                      detail::kTouchMargin));
        const int travel = gap <= 1e-6
                               ? 0
                               : static_cast<int>(std::ceil(gap / 56.0));
        return turn + travel;
    }

    int chooseMineUpgradeSite(const cr011::PublicView& view, int income,
                              int targetIncome) const {
        if (income >= targetIncome) return -1;
        int best = -1;
        double bestScore = 1e18;
        int bestTarget = 0;
        const auto* q = detail::findOwnQueen(view);
        const detail::Pt qp = q ? detail::unitPoint(*q) : home_;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 0) continue;
            if (s.value <= 0) continue;
            const int cap = s.cap >= 0 ? s.cap : detail::knownCap(knownCap_, s.id);
            if (s.value >= cap) continue;
            if (s.value >= 4) continue;
            if (s.gold == 0) continue;
            if (s.gold >= 0 && s.gold < 18) continue;
            const int need = std::max(1, targetIncome - income);
            int targetRate = std::min(cap, std::min(4, s.value + need));
            if (targetRate <= s.value) continue;
            const double d = detail::dist(qp, detail::sitePoint(s));
            const double score =
                static_cast<double>(s.value) * 120.0 + 0.35 * d -
                0.05 * static_cast<double>(std::max(0, s.gold));
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
                bestTarget = targetRate;
            }
        }
        if (best >= 0) upgradeTargetCache_ = bestTarget;
        return best;
    }

    int chooseTowerRepairSite(const cr011::PublicView& view,
                              int threshold) const {
        int best = -1;
        int bestHp = 1000000;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 1) continue;
            if (s.value >= threshold || s.value >= 800) continue;
            if (s.value < bestHp) {
                bestHp = s.value;
                best = s.id;
            }
        }
        return best;
    }

    int chooseGiantSite(const cr011::PublicView& view,
                        const detail::Pt& qp) const {
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            if (s.gold == 0) continue;
            const int projected = estimatedBuildTurn(qp, s, view.turn);
            if (projected > kAggressiveGiantBuildDeadline) continue;
            bool underEnemyTower = false;
            for (const auto& t : view.sites) {
                if (t.side == 1 && t.kind == 1) {
                    const double range =
                        (t.sub > 0 ? static_cast<double>(t.sub)
                                   : detail::towerRangeFor(t.value, t.r)) +
                        70.0;
                    if (detail::dist(detail::sitePoint(s),
                                     detail::sitePoint(t)) < range) {
                        underEnemyTower = true;
                        break;
                    }
                }
            }
            if (underEnemyTower) continue;
            const double along = detail::alongAxis(s, home_, enemyHome_);
            const double score = detail::dist(qp, detail::sitePoint(s)) -
                                 0.20 * along -
                                 0.10 * static_cast<double>(s.r);
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best >= 0) return best;
        if (detail::countOwnMines(view) >= 2 &&
            detail::countOwnBarracks(view, 0) >= 1) {
            int mineBest = -1;
            bestScore = 1e18;
            for (const auto& s : view.sites) {
                if (s.side != 0 || s.kind != 0) continue;
                const int cap = s.cap >= 0 ? s.cap : 2;
                const int reserve = s.gold >= 0 ? s.gold : 200;
                const double along = detail::alongAxis(s, home_, enemyHome_);
                const double score = 50.0 * static_cast<double>(cap) +
                                     0.08 * static_cast<double>(reserve) -
                                     0.35 * along;
                if (score < bestScore - 1e-9) {
                    bestScore = score;
                    mineBest = s.id;
                }
            }
            if (mineBest >= 0) return mineBest;
        }
        return -1;
    }

    // --- task lifecycle ----------------------------------------------------
    void clearTask(int viewTurn, int cooldownTurns) {
        if (task_.site >= 0 && task_.site < detail::kMaxSites) {
            cooldownUntil_[static_cast<std::size_t>(task_.site)] =
                viewTurn + cooldownTurns;
        }
        if (task_.kind == detail::TaskKind::GiantBarrack) {
            const int until = viewTurn + 35;
            if (until > nextGiantAllowedTurn_) nextGiantAllowedTurn_ = until;
            giantSaveActive_ = false;
        }
        detail::resetTask(task_);
    }

    void assignTask(detail::TaskKind kind, int site, int turn, int targetRate,
                    int targetHp, int purpose) {
        task_ = detail::TaskState{};
        task_.kind = kind;
        task_.site = site;
        task_.targetRate = targetRate;
        task_.targetHp = targetHp;
        task_.startedTurn = turn;
        task_.bestDist = 1000000;
        task_.staleTurns = 0;
        task_.purpose = purpose;
    }

    void applyBuildSideEffects(const cr011::PublicSite& preSite) {
        if (task_.kind == detail::TaskKind::KnightBarrack) {
            k1Completed_ = true;
            if (task_.purpose == 1 && preSite.side == 0 && preSite.kind == 0) {
                ++repurposeCount_;
                k2RepurposeDone_ = true;
            }
        } else if (task_.kind == detail::TaskKind::Tower) {
            if (task_.purpose == 1 && preSite.side == 0 && preSite.kind == 0) {
                ++repurposeCount_;
                towerRepurposeDone_ = true;
            }
        } else if (task_.kind == detail::TaskKind::GiantBarrack) {
            ++giantBuildOrders_;
        }
    }

    bool keepTaskAfterBuild(const cr011::PublicSite& preSite) const {
        if (task_.kind == detail::TaskKind::MineUpgrade) {
            const int cap =
                preSite.cap >= 0 ? preSite.cap
                                 : detail::knownCap(knownCap_, preSite.id);
            const int newVal = preSite.value + 1;
            return newVal < task_.targetRate && newVal < cap;
        }
        if (task_.kind == detail::TaskKind::Tower) {
            const int newHp = preSite.kind == 1
                                  ? std::min(800, preSite.value + 100)
                                  : 200;
            return task_.targetHp > 0 && newHp < task_.targetHp;
        }
        return false;
    }

    cr011::QueenAction doTaskBuild(const cr011::PublicSite& preSite) {
        const cr011::QueenAction act =
            cr011::QueenAction::build_at(task_.site,
                                         detail::taskBuildKind(task_.kind));
        applyBuildSideEffects(preSite);
        if (!keepTaskAfterBuild(preSite)) {
            detail::resetTask(task_);
        } else {
            task_.startedTurn = lastViewTurn_;
        }
        return act;
    }

    cr011::QueenAction advanceTask(const cr011::PublicView& view,
                                   const detail::Pt& qp) {
        if (task_.kind == detail::TaskKind::GiantBarrack &&
            view.turn > kAggressiveGiantBuildDeadline) {
            clearTask(view.turn, 12);
            return cr011::QueenAction::wait();
        }
        const detail::TaskCheck chk = detail::checkTask(view, task_);
        if (chk == detail::TaskCheck::Done) {
            if (task_.kind == detail::TaskKind::KnightBarrack) {
                k1Completed_ = true;
            }
            detail::resetTask(task_);
            return cr011::QueenAction::wait();
        }
        if (chk == detail::TaskCheck::Invalid) {
            clearTask(view.turn, 8);
            return cr011::QueenAction::wait();
        }
        const cr011::PublicSite* sp = detail::findSite(view, task_.site);
        if (!sp) {
            clearTask(view.turn, 8);
            return cr011::QueenAction::wait();
        }
        if (view.touched == task_.site) {
            return doTaskBuild(*sp);
        }
        const int d = static_cast<int>(detail::dist(qp, detail::sitePoint(*sp)));
        if (d < task_.bestDist - 4) {
            task_.bestDist = d;
            task_.staleTurns = 0;
        } else {
            task_.staleTurns += 1;
        }
        if (task_.staleTurns > 22) {
            clearTask(view.turn, 10);
            return cr011::QueenAction::wait();
        }
        return detail::navigateMove(view, qp.x, qp.y, sp->x, sp->y, sp->id,
                                    true);
    }

    // --- training ----------------------------------------------------------
    cr011::TrainAction chooseTrain(const cr011::PublicView& view,
                                   int ownKnight, int ownMines, int income) {
        cr011::TrainAction train;
        if (view.turn > 225) return train;
        if (ownKnight <= 0) return train;
        const detail::Pt enemyRef = enemyHome_;
        std::vector<const cr011::PublicSite*> readyKnights;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 2 && s.sub == 0 && s.value == 0) {
                readyKnights.push_back(&s);
            }
        }
        std::sort(readyKnights.begin(), readyKnights.end(),
                  [&](const cr011::PublicSite* a,
                      const cr011::PublicSite* b) {
                      const double da = detail::dist(detail::sitePoint(*a),
                                                     enemyRef);
                      const double db = detail::dist(detail::sitePoint(*b),
                                                     enemyRef);
                      if (std::abs(da - db) > 1e-9) return da < db;
                      return a->id < b->id;
                  });
        const cr011::PublicSite* readyGiant = nullptr;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 2 && s.sub == 2 && s.value == 0) {
                readyGiant = &s;
                break;
            }
        }
        int spentOnGiant = 0;
        const bool durable = wallDurable(view);
        const bool canDeployGiant =
            durable && giantWallTurns_ >= 2 &&
            view.turn <= kAggressiveGiantTrainDeadline &&
            giantTrains_ < kAggressiveMaxGiantTrains &&
            giantAttempts_ < kAggressiveMaxGiantAttempts &&
            view.turn >= nextGiantAllowedTurn_ &&
            !detail::hasOwnGiant(view) && !detail::ownGiantTraining(view) &&
            ownMines >= 1 && ownKnight >= 1;
        const int giantNeed = giantNeededGold(income);
        if (readyGiant && canDeployGiant && view.gold >= giantNeed) {
            train.sites.push_back(readyGiant->id);
            spentOnGiant = 140;
            ++giantTrains_;
            lastGiantTrainTurn_ = view.turn;
            nextGiantAllowedTurn_ =
                view.turn + kAggressiveGiantCooldownTurns;
            giantSaveActive_ = false;
        }
        const bool haveGiantBarracks = hasOwnGiantBarracks(view);
        if (giantSaveActive_) {
            const bool stillPlannable =
                canDeployGiant &&
                (haveGiantBarracks ||
                 view.turn <= kAggressiveGiantBuildDeadline);
            if (!stillPlannable) {
                giantSaveActive_ = false;
            } else if (view.turn - giantSaveStartTurn_ > 24 &&
                       view.gold < giantNeed) {
                giantSaveActive_ = false;
                const int retry = view.turn + 20;
                if (retry > nextGiantAllowedTurn_) nextGiantAllowedTurn_ = retry;
            }
        }
        if (!giantSaveActive_ && train.sites.empty() && canDeployGiant &&
            income >= 4 && view.gold + 24 * income >= giantNeed &&
            (haveGiantBarracks ||
             view.turn <= kAggressiveGiantBuildDeadline)) {
            giantSaveActive_ = true;
            giantSaveStartTurn_ = view.turn;
        }
        const bool saving = giantSaveActive_;
        const int available = view.gold - spentOnGiant;
        if (available >= 80 && !readyKnights.empty()) {
            if (!saving || available >= giantNeed + 80) {
                train.sites.push_back(readyKnights[0]->id);
                if (available >= (saving ? giantNeed + 160 : 160) &&
                    readyKnights.size() >= 2U) {
                    train.sites.push_back(readyKnights[1]->id);
                }
            }
        }
        (void)lastGiantTrainTurn_;
        std::sort(train.sites.begin(), train.sites.end());
        return train;
    }

    // --- queen action ------------------------------------------------------
    void selectAggressiveTask(const cr011::PublicView& view,
                              const detail::Pt& qp) {
        const int ownMines = detail::countOwnMines(view);
        const int ownTowers = detail::countOwnTowers(view);
        const int ownKnight = detail::countOwnBarracks(view, 0);
        const int income = detail::ownIncome(view);
        auto assign = [&](detail::TaskKind kind, int site, int targetRate,
                          int targetHp, int purpose) -> bool {
            if (site < 0) return false;
            assignTask(kind, site, view.turn, targetRate, targetHp, purpose);
            return true;
        };
        // Prioritize repairing the tower targeted by an approaching enemy Giant.
        {
            const cr011::PublicUnit* giant = nullptr;
            double bestGiantDist = 650.0;
            for (const auto& u : view.units) {
                if (u.side != 1 || u.type != 2 || u.hp <= 0) continue;
                for (const auto& t : view.sites) {
                    if (t.side != 0 || t.kind != 1 || t.value <= 0) continue;
                    const double d = detail::dist(detail::unitPoint(u),
                                                  detail::sitePoint(t));
                    if (d < bestGiantDist) {
                        bestGiantDist = d;
                        giant = &u;
                    }
                }
            }
            if (giant) {
                int targetTower = -1;
                double bestD = 1e18;
                for (const auto& t : view.sites) {
                    if (t.side != 0 || t.kind != 1 || t.value <= 0) continue;
                    if (t.value >= 790) continue;
                    const double d = detail::dist(detail::unitPoint(*giant),
                                                  detail::sitePoint(t));
                    if (d < bestD) {
                        bestD = d;
                        targetTower = t.id;
                    }
                }
                if (targetTower >= 0 &&
                    assign(detail::TaskKind::Tower, targetTower, 0, 790, 0)) {
                    return;
                }
            }
        }
        // Opening: FastPressure rushes K1; TwoMine places two mines first.
        if (!k1Completed_ && ownKnight == 0) {
            if (ownMines == 0) {
                if (assign(detail::TaskKind::Mine,
                           chooseHomeMineSite(view, 620.0), 0, 0, 0)) {
                    return;
                }
            }
            if (mode_ == OpeningMode::TwoMine && ownMines < 2) {
                if (assign(detail::TaskKind::Mine,
                           chooseHomeMineSite(view, 760.0), 0, 0, 0)) {
                    return;
                }
            }
            if (assign(detail::TaskKind::KnightBarrack,
                       chooseK1Site(view, qp), 0, 0, 0)) {
                return;
            }
            return;
        }
        if (ownMines == 0) {
            if (assign(detail::TaskKind::Mine,
                       chooseHomeMineSite(view, 780.0), 0, 0, 0)) {
                return;
            }
        }
        if (k1Completed_ && ownKnight == 0) {
            if (assign(detail::TaskKind::KnightBarrack,
                       chooseK1Site(view, qp), 0, 0, 0)) {
                return;
            }
        }
        const bool durable = wallDurable(view);
        // First tower: legal mine->tower repurpose (requires >=2 mines).
        if (ownTowers == 0) {
            if (!towerRepurposeDone_ && ownMines >= 2 && ownKnight >= 1 &&
                view.turn <= 90 && !durable) {
                int site = detail::chooseNextTowerSite(view, home_, enemyHome_,
                                                       true, 660.0);
                if (site < 0) {
                    site = detail::chooseNextTowerSite(view, home_, enemyHome_,
                                                       true, 1100.0);
                }
                if (site < 0) site = pickAnyOwnMine(view, true);
                if (assign(detail::TaskKind::Tower, site, 0,
                           kAggTowerTargetHp, 1)) {
                    return;
                }
            }
            if (ownMines < 2) {
                if (assign(detail::TaskKind::Mine,
                           chooseHomeMineSite(view, 780.0), 0, 0, 0)) {
                    return;
                }
            }
            {
                int site = detail::chooseNextTowerSite(view, home_, enemyHome_,
                                                       false, 660.0);
                if (site < 0) {
                    site = detail::chooseNextTowerSite(view, home_, enemyHome_,
                                                       false, 950.0);
                }
                if (assign(detail::TaskKind::Tower, site, 0,
                           kAggTowerTargetHp, 0)) {
                    return;
                }
            }
        }
        // Connected second and third towers (neutral preferred, legal mine
        // repurposing as the guarded fallback).
        if (ownTowers == 1 || ownTowers == 2) {
            int site = detail::chooseNextTowerSite(view, home_, enemyHome_,
                                                   false, 660.0);
            int purpose = 0;
            if (site < 0 && ownMines >= 2) {
                site = detail::chooseNextTowerSite(view, home_, enemyHome_,
                                                   true, 1000.0);
                purpose = site >= 0 ? 1 : 0;
            }
            if (assign(detail::TaskKind::Tower, site, 0,
                       kAggTowerTargetHp, purpose)) {
                return;
            }
        }
        // Keep existing towers in the durable 500-650 band.
        {
            const int repair =
                chooseTowerRepairSite(view, kAggTowerRepairThreshold);
            if (assign(detail::TaskKind::Tower, repair, 0,
                       kAggTowerTargetHp, 0)) {
                return;
            }
        }
        if (ownMines < 2) {
            if (assign(detail::TaskKind::Mine,
                       chooseHomeMineSite(view, 780.0), 0, 0, 0)) {
                return;
            }
        }
        if (!k2RepurposeDone_ && towerRepurposeDone_ && ownTowers >= 2 &&
            ownMines >= 2 && ownKnight >= 1 && view.turn >= 10 &&
            view.turn <= 90 && !durable) {
            int site = detail::chooseNextTowerSite(view, home_, enemyHome_,
                                                   true, 1100.0);
            if (site < 0) site = pickAnyOwnMine(view, true);
            if (assign(detail::TaskKind::KnightBarrack, site, 0, 0, 1)) {
                return;
            }
        }
        if (ownMines < 2) {
            if (assign(detail::TaskKind::Mine,
                       chooseHomeMineSite(view, 780.0), 0, 0, 0)) {
                return;
            }
        }
        if (durable && giantWallTurns_ >= 2 &&
            view.turn <= kAggressiveGiantBuildDeadline &&
            view.turn >= nextGiantAllowedTurn_ &&
            giantAttempts_ < kAggressiveMaxGiantAttempts &&
            giantTrains_ < kAggressiveMaxGiantTrains &&
            !detail::hasOwnGiant(view) && !detail::ownGiantTraining(view) &&
            !hasOwnGiantBarracks(view) && ownMines >= 1 && ownKnight >= 1 &&
            view.gold >= giantNeededGold(income)) {
            const int site = chooseGiantSite(view, qp);
            if (site >= 0) {
                ++giantAttempts_;
                if (assign(detail::TaskKind::GiantBarrack, site, 0, 0, 2)) {
                    return;
                }
                --giantAttempts_;
            }
        }
        {
            bool aboutToDeplete = false;
            for (const auto& s : view.sites) {
                if (s.side != 0 || s.kind != 0) continue;
                if (s.gold >= 0 && s.gold <= std::max(1, s.value) * 6) {
                    aboutToDeplete = true;
                    break;
                }
            }
            const int targetIncome = 11;
            if (income < targetIncome) {
                const int up =
                    chooseMineUpgradeSite(view, income, targetIncome);
                if (up >= 0) {
                    if (assign(detail::TaskKind::MineUpgrade, up,
                               upgradeTargetCache_, 0, 0)) {
                        return;
                    }
                }
            }
            const bool needMine =
                (ownMines < 3 && income < 11) ||
                (aboutToDeplete && ownMines < 5) ||
                (income < 8 && ownMines < 5);
            if (needMine) {
                int site = chooseHomeMineSite(view, 780.0);
                if (site < 0) site = chooseHomeMineSite(view, 1150.0);
                if (assign(detail::TaskKind::Mine, site, 0, 0, 0)) {
                    return;
                }
            }
        }
    }

    cr011::QueenAction chooseQueen(const cr011::PublicView& view,
                                   const detail::Pt& qp, int ownMines,
                                   int ownTowers, int ownKnight, int income) {
        (void)ownMines;
        (void)ownTowers;
        (void)ownKnight;
        (void)income;
        lastViewTurn_ = view.turn;
        if (task_.active()) {
            if (task_.kind == detail::TaskKind::GiantBarrack &&
                view.turn > kAggressiveGiantBuildDeadline) {
                clearTask(view.turn, 12);
            } else {
                const detail::TaskCheck chk = detail::checkTask(view, task_);
                if (chk == detail::TaskCheck::Done) {
                    if (task_.kind == detail::TaskKind::KnightBarrack) {
                        k1Completed_ = true;
                    }
                    detail::resetTask(task_);
                } else if (chk == detail::TaskCheck::Invalid) {
                    clearTask(view.turn, 8);
                }
            }
        }
        if (task_.active() && task_.kind != detail::TaskKind::Tower &&
            detail::countOwnMines(view) > 0) {
            const int preemptHp =
                k1Completed_ ? (kAggTowerRepairThreshold - 20) : 360;
            for (const auto& st : view.sites) {
                if (st.side == 0 && st.kind == 1 &&
                    st.value < preemptHp) {
                    clearTask(view.turn, 2);
                    break;
                }
            }
        }
        if (!task_.active()) {
            selectAggressiveTask(view, qp);
        }
        const detail::Pt anchor = detail::towerCentroid(view, home_);
        const double nearKnight =
            detail::nearestEnemyKnightDistance(view, qp.x, qp.y);
        bool underCover = false;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1 && s.value > 0) {
                const double r = s.sub > 0 ? static_cast<double>(s.sub)
                                           : detail::towerRangeFor(s.value, s.r);
                if (detail::dist(qp, detail::sitePoint(s)) < r - 8.0) {
                    underCover = true;
                    break;
                }
            }
        }
        const int hpNow = currentHp(view);
        const bool lowHp =
            hpNow <= 0.42 * static_cast<double>(startHp_);
        (void)underCover;
        const bool threat =
            nearKnight < static_cast<double>(kAggTrigger) ||
            (lowHp && nearKnight < 560.0);

        const cr011::PublicSite* tSite =
            task_.active() ? detail::findSite(view, task_.site) : nullptr;
        bool taskBuildNow = false;
        if (task_.active() && tSite && view.touched == task_.site &&
            detail::checkTask(view, task_) == detail::TaskCheck::NeedBuild) {
            taskBuildNow = true;
        }
        if (!threat) {
            if (taskBuildNow && tSite) {
                const cr011::QueenAction act = doTaskBuild(*tSite);
                recordHeading(act, qp);
                return act;
            }
            if (task_.active() && tSite) {
                const int d = static_cast<int>(
                    detail::dist(qp, detail::sitePoint(*tSite)));
                if (d < task_.bestDist - 4) {
                    task_.bestDist = d;
                    task_.staleTurns = 0;
                } else {
                    task_.staleTurns += 1;
                }
                if (task_.staleTurns > 22) {
                    clearTask(view.turn, 10);
                } else {
                    const cr011::QueenAction act = detail::navigateMove(
                        view, qp.x, qp.y, tSite->x, tSite->y, tSite->id,
                        true);
                    recordHeading(act, qp);
                    return act;
                }
            }
            if (detail::dist(qp, anchor) > 110.0) {
                const cr011::QueenAction act = detail::navigateMove(
                    view, qp.x, qp.y, anchor.x, anchor.y, -1, true);
                recordHeading(act, qp);
                return act;
            }
            recordHeading(cr011::QueenAction::wait(), qp);
            return cr011::QueenAction::wait();
        }
        if (task_.active()) {
            task_.bestDist = 1000000;
            task_.staleTurns = 0;
        }
        int extraSite = -1;
        cr011::BuildKind extraKind = cr011::BuildKind::Mine;
        if (taskBuildNow && tSite) {
            extraSite = tSite->id;
            extraKind = detail::taskBuildKind(task_.kind);
        }
        if (extraSite < 0 && view.touched >= 0) {
            const auto* ts = detail::findSite(view, view.touched);
            if (ts && ts->side == 0 && ts->kind == 1 && ts->value < 620) {
                extraSite = ts->id;
                extraKind = cr011::BuildKind::Tower;
            } else if (ts && ownTowers == 0 &&
                       detail::siteIsNeutralEmpty(*ts)) {
                extraSite = ts->id;
                extraKind = cr011::BuildKind::Tower;
            }
        }
        const bool economyTask =
            task_.active() &&
            (task_.kind == detail::TaskKind::Mine ||
             task_.kind == detail::TaskKind::MineUpgrade);
        detail::TacticalParams params;
        params.triggerRadius = kAggTrigger;
        params.horizon = 5;
        params.hitPenalty = economyTask ? 1400.0 : 900.0;
        params.coverReward = 94.0;
        params.overlapBonus = 30.0;
        params.anchorWeight = 0.45;
        params.outsideCoverPenalty = 1100.0;
        params.knightKillBonus = 225.0;
        params.taskWeight = economyTask ? 0.25 : 1.60;
        params.buildBonus = 35.0;
        params.taskReachBonus = economyTask ? 160.0 : 1800.0;
        if (task_.active() && tSite) {
            params.hasTaskGoal = true;
            params.taskGoal = detail::sitePoint(*tSite);
            params.taskTouchRadius =
                static_cast<double>(tSite->r) + detail::kQueenRadius + 3.0;
            params.taskSiteId = tSite->id;
        }
        const cr011::QueenAction act = detail::tacticalMove(
            view, qp.x, qp.y, anchor, prevDirX_, prevDirY_, hasPrevDir_,
            extraSite, extraKind, params);
        if (act.kind == cr011::QueenAction::Kind::Build && tSite &&
            task_.active() && act.site == task_.site) {
            doTaskBuild(*tSite);
        }
        recordHeading(act, qp);
        return act;
    }

    int pickAnyOwnMine(const cr011::PublicView& view,
                       bool onlyIfAtLeastTwo) const {
        if (onlyIfAtLeastTwo && detail::countOwnMines(view) < 2) return -1;
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 0) continue;
            const int cap = s.cap >= 0 ? s.cap : 2;
            const int reserve = s.gold >= 0 ? s.gold : 200;
            const double along = detail::alongAxis(s, home_, enemyHome_);
            const double score = 50.0 * static_cast<double>(cap) +
                                 0.08 * static_cast<double>(reserve) -
                                 0.35 * along;
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    void recordHeading(const cr011::QueenAction& act, const detail::Pt& qp) {
        if (act.kind == cr011::QueenAction::Kind::Move) {
            const double dx = static_cast<double>(act.x) - qp.x;
            const double dy = static_cast<double>(act.y) - qp.y;
            const double d = std::sqrt(dx * dx + dy * dy);
            if (d > 1e-6) {
                prevDirX_ = dx / d;
                prevDirY_ = dy / d;
                hasPrevDir_ = true;
                return;
            }
        }
        hasPrevDir_ = false;
    }

    static int currentHp(const cr011::PublicView& view) {
        const auto* q = detail::findOwnQueen(view);
        return q ? q->hp : 0;
    }
};

}  // namespace cr011::opponents::pressure
