// CR-011 Wave 1 DS-1C: pressure opponent families.
//
// Two independent, public-observation-only opponent engines:
//   * DelayedForwardPressure -- tower-first defense, one protected initial
//     mine, bank of 150-220 gold, forward Knight barracks around T22-40,
//     back-to-back five-turn double-punch bursts and anchored home defense.
//   * AggressiveAdaptive -- map-aware variable openings selected from public
//     site distances/radii, legal rapid site repurposing, active forward
//     pressure and a bounded, cooldown-limited surgical Giant response to
//     durable multi-tower walls.
//
// Header-only and multi-translation-unit safe. Both classes depend only on
// cr011::PublicView and per-game remembered public observations. No RNG,
// clock, file, network, simulator internal state, hidden reserve or opponent
// identity is used.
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
    constexpr double pi = 3.14159265358979323846;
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
        const double ang = offsetDeg * pi / 180.0;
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
// is fixed-size and tiny (47 x 24 cells, 40 px spacing). Returns true and a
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
        // Aim at an interior point of the target when the BFS endpoint is on
        // the touch annulus so the Queen closes into contact this turn.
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

// Short-horizon heading search with a small deterministic combat model:
// evaluates 24 headings plus staying over three turns while enemy Knights
// chase, own towers fire (using the audited range/damage formula), and Knights
// age. Rewards avoiding contact, eliminating attackers with tower fire, own
// tower cover and staying away from enemy tower radars. coverWeight expresses
// how strongly an archetype anchors to its own defense.
inline cr011::QueenAction evadeMove(const cr011::PublicView& view, double qx,
                                    double qy, const Pt& anchor,
                                    double coverWeight) {
    struct KnightSim {
        double x = 0.0;
        double y = 0.0;
        int hp = 0;
    };
    struct TowerSim {
        double x = 0.0;
        double y = 0.0;
        int r = 0;
        int sub = 0;
    };
    std::vector<KnightSim> knightBase;
    for (const auto& u : view.units) {
        if (u.side == 1 && u.type == 0 && u.hp > 0) {
            knightBase.push_back(KnightSim{u.x, u.y, u.hp});
        }
    }
    if (knightBase.empty()) return cr011::QueenAction::wait();
    const Pt qp{qx, qy};
    std::sort(knightBase.begin(), knightBase.end(),
              [&](const KnightSim& a, const KnightSim& b) {
                  return dist2(Pt{a.x, a.y}, qp) < dist2(Pt{b.x, b.y}, qp);
              });
    if (knightBase.size() > 8U) knightBase.resize(8U);
    std::vector<TowerSim> ownTowers;
    std::vector<TowerSim> enemyTowers;
    for (const auto& s : view.sites) {
        if (s.kind != 1 || s.sub <= 0) continue;
        const TowerSim t{s.x, s.y, s.r, s.sub};
        if (s.side == 0) ownTowers.push_back(t);
        else if (s.side == 1) enemyTowers.push_back(t);
    }
    auto projectOut = [&](Pt p) -> Pt {
        for (int pass = 0; pass < 2; ++pass) {
            for (const auto& s : view.sites) {
                const double rr = static_cast<double>(s.r) + kQueenRadius;
                const double dx = p.x - s.x;
                const double dy = p.y - s.y;
                const double d = std::sqrt(dx * dx + dy * dy);
                if (d < rr) {
                    if (d < 1e-6) {
                        p.x += rr + 1.0;
                    } else {
                        const double f = (rr + 0.5) / d;
                        p.x = s.x + dx * f;
                        p.y = s.y + dy * f;
                    }
                }
            }
        }
        p.x = clampD(p.x, 30.0, 1890.0);
        p.y = clampD(p.y, 30.0, 970.0);
        return p;
    };
    constexpr double pi = 3.14159265358979323846;
    constexpr double kHitWeight = 420.0;
    bool haveBest = false;
    double bestScore = -1e300;
    double bestX = qx;
    double bestY = qy;
    bool bestStay = false;
    for (int k = 0; k <= 24; ++k) {
        double ux = 0.0;
        double uy = 0.0;
        if (k < 24) {
            const double ang = static_cast<double>(k) * 15.0 * pi / 180.0;
            ux = std::cos(ang);
            uy = std::sin(ang);
        }
        Pt p = qp;
        std::vector<KnightSim> knights = knightBase;
        double score = 0.0;
        for (int t = 0; t < 3; ++t) {
            p = projectOut(Pt{p.x + 60.0 * ux, p.y + 60.0 * uy});
            const double hitTiming = 1.0 - 0.25 * static_cast<double>(t);
            for (const auto& et : enemyTowers) {
                const double towerR = static_cast<double>(et.sub) + 28.0;
                const double d = dist(p, Pt{et.x, et.y});
                if (d < towerR) {
                    score -= 170.0 * hitTiming + 0.4 * (towerR - d);
                }
            }
            int coverHits = 0;
            for (const auto& ot : ownTowers) {
                if (dist(p, Pt{ot.x, ot.y}) < static_cast<double>(ot.sub)) {
                    ++coverHits;
                }
            }
            score += coverWeight * 0.05 * static_cast<double>(coverHits);
            for (auto& kn : knights) {
                if (kn.hp <= 0) continue;
                const double d = dist(p, Pt{kn.x, kn.y});
                if (d > 50.0) {
                    const double mv = std::min(100.0, d - 50.0);
                    kn.x += (p.x - kn.x) / d * mv;
                    kn.y += (p.y - kn.y) / d * mv;
                }
            }
            for (const auto& kn : knights) {
                if (kn.hp <= 0) continue;
                if (dist(p, Pt{kn.x, kn.y}) < 55.0) {
                    score -= kHitWeight * hitTiming;
                }
            }
            for (const auto& ot : ownTowers) {
                int target = -1;
                double bestD2 = static_cast<double>(ot.sub) * ot.sub;
                for (std::size_t i = 0; i < knights.size(); ++i) {
                    if (knights[i].hp <= 0) continue;
                    const double dx = knights[i].x - ot.x;
                    const double dy = knights[i].y - ot.y;
                    const double d2 = dx * dx + dy * dy;
                    if (d2 < bestD2) {
                        bestD2 = d2;
                        target = static_cast<int>(i);
                    }
                }
                if (target >= 0) {
                    const double d = std::sqrt(bestD2);
                    int dmg = 3 + static_cast<int>(
                                      (static_cast<double>(ot.sub) -
                                       (d - static_cast<double>(ot.r))) /
                                      200.0);
                    if (dmg < 3) dmg = 3;
                    KnightSim& v = knights[static_cast<std::size_t>(target)];
                    v.hp -= dmg;
                    score += 0.6 * static_cast<double>(std::min(dmg, v.hp + dmg));
                }
            }
            for (auto& kn : knights) {
                if (kn.hp > 0) --kn.hp;
            }
            bool anyAlive = false;
            double closest = 1e9;
            for (const auto& kn : knights) {
                if (kn.hp > 0) {
                    anyAlive = true;
                    closest = std::min(closest, dist(p, Pt{kn.x, kn.y}));
                }
            }
            if (!anyAlive) {
                score += 60.0 * static_cast<double>(2 - t);
                break;
            }
            score += 0.16 * std::min(closest, 300.0) * hitTiming;
        }
        const double edge = std::min(std::min(p.x, 1920.0 - p.x),
                                     std::min(p.y, 1000.0 - p.y));
        if (edge < 60.0) score -= 0.4 * (60.0 - edge);
        score -= 0.03 * dist(p, anchor);
        if (!haveBest || score > bestScore + 1e-9) {
            haveBest = true;
            bestScore = score;
            bestX = p.x;
            bestY = p.y;
            bestStay = (k == 24);
        }
    }
    if (bestStay) return cr011::QueenAction::wait();
    const int ix = clampI(static_cast<int>(std::lround(bestX)), 30, 1890);
    const int iy = clampI(static_cast<int>(std::lround(bestY)), 30, 970);
    const int qix = clampI(static_cast<int>(std::lround(qx)), 30, 1890);
    const int qiy = clampI(static_cast<int>(std::lround(qy)), 30, 970);
    if (ix == qix && iy == qiy) return cr011::QueenAction::wait();
    return cr011::QueenAction::move(ix, iy);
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
            if (siteIsNeutralEmpty(s)) return TaskCheck::NeedBuild;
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

// Shared extra-tower placement: overlaps an existing home tower, stays near
// home and maximizes coverage of home plus economic/production sites.
inline int chooseExtraTowerSite(const cr011::PublicView& view, const Pt& home,
                                const Pt& enemyHome) {
    int best = -1;
    double bestScore = 1e18;
    bool anyTower = false;
    for (const auto& t : view.sites) {
        if (t.side == 0 && t.kind == 1) anyTower = true;
    }
    if (!anyTower) return -1;
    for (const auto& s : view.sites) {
        if (!siteIsNeutralEmpty(s)) continue;
        const double dHome = dist(sitePoint(s), home);
        if (dHome > 760.0) continue;
        double minTowerDist = 1e18;
        bool nearOwnTower = false;
        for (const auto& t : view.sites) {
            if (t.side != 0 || t.kind != 1) continue;
            const double d = dist(sitePoint(s), sitePoint(t));
            if (d < minTowerDist) minTowerDist = d;
            if (d <= 470.0) nearOwnTower = true;
        }
        if (!nearOwnTower) continue;
        bool nearEnemyTower = false;
        for (const auto& t : view.sites) {
            if (t.side != 1 || t.kind != 1 || t.sub <= 0) continue;
            if (dist(sitePoint(s), sitePoint(t)) <
                static_cast<double>(t.sub) + 55.0) {
                nearEnemyTower = true;
                break;
            }
        }
        if (nearEnemyTower) continue;
        double cover = dHome <= 310.0 ? 1.0 : 0.0;
        for (const auto& o : view.sites) {
            if (o.side != 0) continue;
            if (o.kind == 0 || (o.kind == 2 && o.sub == 0)) {
                if (dist(sitePoint(s), sitePoint(o)) <= 300.0) cover += 1.0;
            }
        }
        const double along = alongAxis(s, home, enemyHome);
        const double score = 0.30 * dHome +
                             0.55 * std::abs(minTowerDist - 300.0) -
                             45.0 * cover - 0.10 * along -
                             0.10 * static_cast<double>(s.r);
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

        decision.train = chooseTrain(view, ownKnight, ownMines, income);
        decision.queen = chooseQueen(view, qp, ownMines, ownTowers, ownKnight);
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
    int forwardSite_ = -1;
    bool k1Completed_ = false;

    void setSiteCooldown(int site, int untilTurn) {
        if (site >= 0 && site < detail::kMaxSites) {
            cooldownUntil_[static_cast<std::size_t>(site)] = untilTurn;
        }
    }

    // --- opening site selection -------------------------------------------
    int chooseHomeTower1Site(const cr011::PublicView& view) const {
        int best = -1;
        double bestScore = 1e18;
        const auto* q = detail::findOwnQueen(view);
        const detail::Pt qp = q ? detail::unitPoint(*q) : home_;
        for (const auto& s : view.sites) {
            if (s.side == 1) continue;
            if (s.kind == 1 || s.kind == 2) continue;  // not a new-tower slot
            if (s.side == 0 && s.kind == 0) continue;
            double score = detail::dist(detail::sitePoint(s), home_);
            score -= 0.15 * static_cast<double>(s.r);
            if (s.side == 0) score += 5.0;  // avoid overwriting own stuff
            if (cooldownUntil_[static_cast<std::size_t>(s.id)] > view.turn) {
                score += 500.0;
            }
            (void)qp;
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    int chooseHomeTower2Site(const cr011::PublicView& view, int t1site) const {
        const cr011::PublicSite* t1 = detail::findSite(view, t1site);
        if (!t1) return -1;
        int best = -1;
        double bestScore = 1e18;
        const detail::Pt t1p = detail::sitePoint(*t1);
        for (const auto& s : view.sites) {
            if (s.id == t1site) continue;
            if (s.side == 1) continue;
            if (s.kind == 1 || s.kind == 2) continue;
            if (s.side == 0 && s.kind == 0) continue;
            if (cooldownUntil_[static_cast<std::size_t>(s.id)] > view.turn) {
                continue;
            }
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            const double dT1 = detail::dist(detail::sitePoint(s), t1p);
            if (dHome > 650.0) continue;
            if (dT1 > 460.0) continue;
            const double along = detail::alongAxis(s, home_, enemyHome_);
            double score = 0.45 * dHome + 0.45 * std::abs(dT1 - 300.0) -
                           0.55 * along - 0.10 * static_cast<double>(s.r);
            if (dT1 < 110.0) score += 180.0;  // too tight to be useful
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best >= 0) return best;
        // Fallback: nearest allowed home-side site.
        bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.id == t1site) continue;
            if (s.side == 1 || s.kind == 1 || s.kind == 2) continue;
            if (s.side == 0 && s.kind == 0) continue;
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            if (dHome < bestScore - 1e-9) {
                bestScore = dHome;
                best = s.id;
            }
        }
        return best;
    }

    int chooseHomeMineSite(const cr011::PublicView& view,
                           bool secondMine) const {
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.side == 1) continue;
            if (s.kind == 1 || s.kind == 2) continue;
            if (s.side == 0 && s.kind == 0) continue;
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (detail::siteDepleted(s, knownGold_)) continue;
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            if (dHome > (secondMine ? 760.0 : 560.0)) continue;
            const int cap = detail::knownCap(knownCap_, s.id);
            const int reserve = detail::knownGold(knownGold_, s.id);
            double score = dHome - 30.0 * static_cast<double>(cap) -
                           0.16 * static_cast<double>(reserve) -
                           0.12 * static_cast<double>(s.r);
            if (secondMine) {
                const double along = detail::alongAxis(s, home_, enemyHome_);
                score -= 0.10 * along;  // modestly forward second mine
            }
            if (cooldownUntil_[static_cast<std::size_t>(s.id)] > view.turn) {
                score += 600.0;
            }
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best >= 0) return best;
        // Broader fallback.
        bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (detail::siteDepleted(s, knownGold_)) continue;
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            const int cap = detail::knownCap(knownCap_, s.id);
            const int reserve = detail::knownGold(knownGold_, s.id);
            const double score = dHome - 24.0 * static_cast<double>(cap) -
                                 0.16 * static_cast<double>(reserve);
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    int chooseSafeForwardSite(const cr011::PublicView& view,
                              const detail::Pt& qp) const {
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (cooldownUntil_[static_cast<std::size_t>(s.id)] > view.turn) {
                continue;
            }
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
            const double lat = std::abs(
                (s.x - home_.x) * (enemyHome_.y - home_.y) / 1634.0 -
                (s.y - home_.y) * (enemyHome_.x - home_.x) / 1634.0);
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
            const double along = detail::alongAxis(s, home_, enemyHome_);
            const double dEnemy = detail::distToEnemyHome(s, enemyHome_);
            if (along < 300.0 || along > 1000.0 || dEnemy < 600.0) continue;
            const double lat = std::abs((s.x - home_.x) * uy -
                                        (s.y - home_.y) * ux);
            if (lat > 420.0) continue;
            const int buildTurn = estimatedBuildTurn(view, qp, s, view.turn);
            if (buildTurn > 39) continue;
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            double minTowerDist = 600.0;
            for (const auto& t : view.sites) {
                if (t.side == 0 && t.kind == 1) {
                    minTowerDist = std::min(
                        minTowerDist,
                        detail::dist(detail::sitePoint(s), detail::sitePoint(t)));
                }
            }
            const double score = 0.55 * dHome - 0.35 * along + 0.85 * lat +
                                 0.45 * minTowerDist -
                                 0.10 * static_cast<double>(s.r);
            if (cooldownUntil_[static_cast<std::size_t>(s.id)] > view.turn) {
                continue;
            }
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best >= 0) return best;
        // Relaxed protected fallback with no timing-window cap so recovered
        // production is rebuilt even after a long interrupted opening.
        return chooseSafeForwardSite(view, qp);
    }

    static int estimatedBuildTurn(const cr011::PublicView& view,
                                  const detail::Pt& qp,
                                  const cr011::PublicSite& s, int turn) {
        (void)view;
        const double d = detail::dist(qp, detail::sitePoint(s));
        const double gap = std::max(
            0.0, d - (static_cast<double>(s.r) + detail::kQueenRadius +
                      detail::kTouchMargin));
        const int travel = gap <= 1e-6
                               ? 0
                               : static_cast<int>(std::ceil(gap / 52.0));
        return turn + (travel > 0 ? travel : 0);
    }

    int chooseMineUpgradeSite(const cr011::PublicView& view, int targetRate) const {
        int best = -1;
        double bestScore = 1e18;
        const auto* q = detail::findOwnQueen(view);
        const detail::Pt qp = q ? detail::unitPoint(*q) : home_;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 0) continue;
            if (s.value >= targetRate) continue;
            if (s.cap >= 0 && s.value >= s.cap) continue;
            if (s.gold >= 0 && s.gold < 35) continue;
            double score = static_cast<double>(s.value) * 1000.0 +
                           detail::dist(qp, detail::sitePoint(s));
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    int chooseTowerRepairSite(const cr011::PublicView& view, int threshold) const {
        int best = -1;
        int bestHp = 100000;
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

    // --- project lifecycle -------------------------------------------------
    void clearTask(int viewTurn, int cooldownTurns) {
        if (task_.site >= 0) {
            setSiteCooldown(task_.site, viewTurn + cooldownTurns);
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

    // --- training ----------------------------------------------------------
    cr011::TrainAction chooseTrain(const cr011::PublicView& view, int ownKnight,
                                   int ownMines, int income) {
        (void)ownMines;
        cr011::TrainAction train;
        if (view.turn > 225) return train;
        if (ownKnight <= 0) return train;
        const int threshold = detail::clampI(160 - 5 * income, 150, 220);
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
        // Active follow-up of a double-punch burst.
        if (burstBarracks_ >= 0 && burstNextTurn_ > 0) {
            if (view.turn >= burstNextTurn_) {
                const cr011::PublicSite* s =
                    detail::findSite(view, burstBarracks_);
                if (!s || s->side != 0 || s->kind != 2 || s->sub != 0) {
                    burstBarracks_ = -1;
                    burstNextTurn_ = -1;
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
                }
            }
            return train;
        }
        const int ready = findReadyKnight(forwardSite_);
        if (ready < 0) return train;
        if (view.gold < threshold) return train;
        train.sites.push_back(ready);
        lastTrainTurn_ = view.turn;
        if (firstTrainTurn_ < 0) {
            firstTrainTurn_ = view.turn;
        } else if (secondTrainTurn_ < 0) {
            secondTrainTurn_ = view.turn;
        }
        trainsIssued_ += 1;
        // Follow-up on the same barracks five turns later. Starting cash is
        // guaranteed to be >= 80 because threshold = 160 - 5*income.
        burstBarracks_ = ready;
        burstNextTurn_ = view.turn + 5;
        return train;
    }

    // --- queen action ------------------------------------------------------
    cr011::QueenAction chooseQueen(const cr011::PublicView& view,
                                   const detail::Pt& qp, int ownMines,
                                   int ownTowers, int ownKnight) {
        // Safety first: evade hostile Knights when they are close or when our
        // Queen is already significantly damaged. Own-tower cover is strongly
        // rewarded so the policy stays anchored to its defense.
        const double nearKnight = detail::nearestEnemyKnightDistance(
            view, qp.x, qp.y);
        detail::Pt anchor = home_;
        double anchorBest = 1e18;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1) {
                const double d = detail::dist(qp, detail::sitePoint(s));
                if (d < anchorBest) {
                    anchorBest = d;
                    anchor = detail::sitePoint(s);
                }
            }
        }
        const int hpNow = currentHp(view);
        const bool lowHp = static_cast<double>(hpNow) <=
                           0.45 * static_cast<double>(startHp_);
        bool underCover = false;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1 && s.sub > 0) {
                if (detail::dist(qp, detail::sitePoint(s)) <
                    static_cast<double>(s.sub) - 8.0) {
                    underCover = true;
                    break;
                }
            }
        }
        // Completing a legal build already in contact takes one instant
        // action; take it unless Knights are actively touching the Queen.
        if (task_.active() && view.touched == task_.site &&
            nearKnight > 55.0) {
            const detail::TaskCheck earlyChk = detail::checkTask(view, task_);
            if (earlyChk == detail::TaskCheck::NeedBuild) {
                const cr011::QueenAction act = cr011::QueenAction::build_at(
                    task_.site, detail::taskBuildKind(task_.kind));
                if (task_.kind == detail::TaskKind::KnightBarrack) {
                    k1Completed_ = true;
                    if (forwardSite_ < 0) forwardSite_ = task_.site;
                }
                detail::resetTask(task_);
                return act;
            }
        }
        // Never let a pending forward project strand zero income: drop it so
        // the protected mine replacement can take priority.
        if (ownMines == 0 && task_.active() &&
            task_.kind != detail::TaskKind::Mine) {
            clearTask(view.turn, 2);
        }
        const double dangerRadius = underCover ? 160.0 : 245.0;
        const double lowDangerRadius = underCover ? 330.0 : 620.0;
        const bool threatened = nearKnight < dangerRadius ||
                                (lowHp && nearKnight < lowDangerRadius);
        if (threatened) {
            int repairSite = -1;
            int repairHp = 1000000;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 1 && s.value < 360 &&
                    s.value < repairHp) {
                    repairHp = s.value;
                    repairSite = s.id;
                }
            }
            if (repairSite >= 0 && view.touched == repairSite &&
                nearKnight > 45.0) {
                return cr011::QueenAction::build_at(
                    repairSite, cr011::BuildKind::Tower);
            }
            const bool preserveK1 =
                task_.active() &&
                task_.kind == detail::TaskKind::KnightBarrack;
            if (repairSite >= 0 && nearKnight > 150.0 && !preserveK1 &&
                hpNow > 0.30 * static_cast<double>(startHp_)) {
                if (!(task_.active() &&
                      task_.kind == detail::TaskKind::Tower &&
                      task_.site == repairSite)) {
                    if (task_.active()) clearTask(view.turn, 4);
                    assignTask(detail::TaskKind::Tower, repairSite, view.turn,
                               0, 400, 0);
                }
                if (view.touched == repairSite) {
                    detail::resetTask(task_);
                    return cr011::QueenAction::build_at(
                        repairSite, cr011::BuildKind::Tower);
                }
                const cr011::PublicSite* rs =
                    detail::findSite(view, repairSite);
                if (rs) {
                    return detail::navigateMove(view, qp.x, qp.y, rs->x,
                                                rs->y, rs->id, true);
                }
            }
            const int anchorId = repairSite >= 0 ? repairSite : -1;
            detail::Pt evadeAnchor = anchor;
            if (anchorId >= 0) {
                const cr011::PublicSite* as =
                    detail::findSite(view, anchorId);
                if (as) evadeAnchor = detail::sitePoint(*as);
            }
            return detail::evadeMove(view, qp.x, qp.y, evadeAnchor, 460.0);
        }

        // Validate / progress the current project.
        if (task_.active()) {
            if (task_.kind == detail::TaskKind::KnightBarrack &&
                !k1Completed_ && ownKnight == 0 &&
                view.turn - task_.startedTurn > 14) {
                clearTask(view.turn, 4);
            } else {
            const detail::TaskCheck chk = detail::checkTask(view, task_);
            if (chk == detail::TaskCheck::Done) {
                if (task_.kind == detail::TaskKind::KnightBarrack) {
                    k1Completed_ = true;
                }
                detail::resetTask(task_);
            } else if (chk == detail::TaskCheck::Invalid) {
                clearTask(view.turn, 8);
            } else {
                const cr011::PublicSite* sp = detail::findSite(view, task_.site);
                if (sp && view.touched == task_.site) {
                    const cr011::QueenAction act = cr011::QueenAction::build_at(
                        task_.site, detail::taskBuildKind(task_.kind));
                    if (task_.kind == detail::TaskKind::KnightBarrack) {
                        k1Completed_ = true;
                        if (forwardSite_ < 0) forwardSite_ = task_.site;
                    }
                    detail::resetTask(task_);
                    return act;
                }
                if (sp) {
                    const int d = static_cast<int>(
                        detail::dist(qp, detail::sitePoint(*sp)));
                    if (d < task_.bestDist - 4) {
                        task_.bestDist = d;
                        task_.staleTurns = 0;
                    } else {
                        task_.staleTurns += 1;
                    }
                    if (task_.staleTurns > 20) {
                        clearTask(view.turn, 10);
                    } else {
                        return detail::navigateMove(view, qp.x, qp.y, sp->x, sp->y,
                                                 sp->id, true);
                    }
                } else {
                    clearTask(view.turn, 8);
                }
            }
            }
        }

        // Choose the highest-priority next project.
        if (ownTowers == 0) {
            const int site = chooseHomeTower1Site(view);
            if (site >= 0) {
                assignTask(detail::TaskKind::Tower, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        if (ownMines == 0) {
            const int site = chooseHomeMineSite(view, false);
            if (site >= 0) {
                assignTask(detail::TaskKind::Mine, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        // Initial protected mine is upgraded to rate 2 while the opening
        // bank is being accumulated (keeps first-train income at 2-3).
        if (trainsIssued_ == 0) {
            const int up = chooseMineUpgradeSite(view, 2);
            if (up >= 0) {
                assignTask(detail::TaskKind::MineUpgrade, up, view.turn, 2, 0, 0);
                return moveToTask(view, qp);
            }
        }
        if (ownTowers < 2 && view.turn < 19) {
            int t1 = -1;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 1) {
                    t1 = s.id;
                    break;
                }
            }
            int site = -1;
            if (t1 >= 0) {
                site = chooseHomeTower2Site(view, t1);
            } else {
                site = chooseHomeTower1Site(view);
            }
            if (site >= 0) {
                assignTask(detail::TaskKind::Tower, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        if (!k1Completed_ && ownKnight == 0) {
            const int site = chooseForwardSite(view, qp);
            if (site >= 0) {
                const cr011::PublicSite* sp = detail::findSite(view, site);
                const int buildTurn =
                    sp ? estimatedBuildTurn(view, qp, *sp, view.turn) : view.turn;
                // Hold departure so the forward barracks completes in the
                // delayed window (T22-40) while the bank accumulates.
                if (buildTurn >= 23) {
                    assignTask(detail::TaskKind::KnightBarrack, site, view.turn,
                               0, 0, 0);
                    return moveToTask(view, qp);
                }
            }
            // Use early slack for tower-first reinforcement while still
            // guaranteeing the T22-40 forward-barracks window.
            if (view.turn <= 14 && ownTowers > 0) {
                const int repair = chooseTowerRepairSite(view, 300);
                if (repair >= 0) {
                    assignTask(detail::TaskKind::Tower, repair, view.turn, 0,
                               400, 0);
                    return moveToTask(view, qp);
                }
            }
            // Deliberate opening timing gate: stay under anchored cover and
            // bank while waiting for the forward-barracks departure window.
            const double dAnchor = detail::dist(qp, anchor);
            if (dAnchor > 120.0) {
                return detail::navigateMove(view, qp.x, qp.y, anchor.x, anchor.y,
                                         -1, true);
            }
            return cr011::QueenAction::wait();
        }

        // Post-K1 sustainment: rebuild lost towers, maintain the anchored
        // defense, expand to a second protected mine, upgrade income.
        if (ownTowers < 2) {
            int t1 = -1;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 1) {
                    t1 = s.id;
                    break;
                }
            }
            const int site = (t1 >= 0) ? chooseHomeTower2Site(view, t1)
                                       : chooseHomeTower1Site(view);
            if (site >= 0) {
                assignTask(detail::TaskKind::Tower, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        if (ownKnight == 0 && k1Completed_) {
            const int site = chooseForwardSite(view, qp);
            if (site >= 0) {
                assignTask(detail::TaskKind::KnightBarrack, site, view.turn, 0,
                           0, 0);
                return moveToTask(view, qp);
            }
        }
        if (ownKnight > 0 && ownMines == 0) {
            const int site = chooseHomeMineSite(view, false);
            if (site >= 0) {
                assignTask(detail::TaskKind::Mine, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        if (ownKnight > 0 && ownTowers > 0) {
            const int repair = chooseTowerRepairSite(view, 260);
            if (repair >= 0) {
                assignTask(detail::TaskKind::Tower, repair, view.turn, 0, 360, 0);
                return moveToTask(view, qp);
            }
        }
        if (ownKnight > 0 && ownTowers >= 2 && ownTowers < 3 &&
            view.turn >= 45 && view.turn <= 150) {
            const int site =
                detail::chooseExtraTowerSite(view, home_, enemyHome_);
            if (site >= 0) {
                assignTask(detail::TaskKind::Tower, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        if (ownKnight > 0 && (trainsIssued_ >= 2 || ownMines == 0) &&
            ownMines < 2) {
            const int site = chooseHomeMineSite(view, true);
            if (site >= 0) {
                assignTask(detail::TaskKind::Mine, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        if (trainsIssued_ >= 2 && view.turn < 215) {
            const int targetRate = view.turn < 70 ? 3 : 4;
            const int up = chooseMineUpgradeSite(view, targetRate);
            if (up >= 0) {
                assignTask(detail::TaskKind::MineUpgrade, up, view.turn,
                           targetRate, 0, 0);
                return moveToTask(view, qp);
            }
        }
        // Idle: stay anchored under tower cover or at home.
        const double dAnchor = detail::dist(qp, anchor);
        if (dAnchor > 120.0) {
            return detail::navigateMove(view, qp.x, qp.y, anchor.x, anchor.y, -1,
                                     true);
        }
        return cr011::QueenAction::wait();
    }

    cr011::QueenAction moveToTask(const cr011::PublicView& view,
                                  const detail::Pt& qp) {
        const cr011::PublicSite* sp = detail::findSite(view, task_.site);
        if (!sp) {
            detail::resetTask(task_);
            return cr011::QueenAction::wait();
        }
        const detail::TaskCheck chk = detail::checkTask(view, task_);
        if (chk == detail::TaskCheck::Done) {
            detail::resetTask(task_);
            return cr011::QueenAction::wait();
        }
        if (chk == detail::TaskCheck::Invalid) {
            clearTask(view.turn, 8);
            return cr011::QueenAction::wait();
        }
        if (view.touched == task_.site) {
            const cr011::QueenAction act = cr011::QueenAction::build_at(
                task_.site, detail::taskBuildKind(task_.kind));
            if (task_.kind == detail::TaskKind::KnightBarrack) {
                k1Completed_ = true;
                if (forwardSite_ < 0) forwardSite_ = task_.site;
            }
            detail::resetTask(task_);
            return act;
        }
        const int d = static_cast<int>(detail::dist(qp, detail::sitePoint(*sp)));
        task_.bestDist = d;
        task_.staleTurns = 0;
        return detail::navigateMove(view, qp.x, qp.y, sp->x, sp->y, sp->id, true);
    }

    static int currentHp(const cr011::PublicView& view) {
        const auto* q = detail::findOwnQueen(view);
        return q ? q->hp : 0;
    }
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

    static int giantNeededGold(int income) {
        return std::max(140, 220 - 10 * income);
    }

    // --- public geometry helpers ------------------------------------------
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
        // Public map feature: quickest forward candidate + two nearest home
        // sites, weighted with public site radii. Low score -> FastPressure.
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
        const double nearR =
            nearest ? static_cast<double>(nearest->r) : 75.0;
        const double score = bestFwdDist + 0.6 * secondDist -
                             1.2 * bestFwdR - 0.5 * nearR;
        return score <= 190.0 ? OpeningMode::FastPressure
                              : OpeningMode::TwoMine;
    }

    bool siteOnCooldown(int id, int turn) const {
        if (id < 0 || id >= detail::kMaxSites) return false;
        return cooldownUntil_[static_cast<std::size_t>(id)] > turn;
    }

    int chooseHomeMineSite(const cr011::PublicView& view,
                           bool secondMine) const {
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            if (detail::siteDepleted(s, knownGold_)) continue;
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            if (dHome > (secondMine ? 780.0 : 580.0)) continue;
            const int cap = detail::knownCap(knownCap_, s.id);
            const int reserve = detail::knownGold(knownGold_, s.id);
            double score = dHome - 30.0 * static_cast<double>(cap) -
                           0.16 * static_cast<double>(reserve) -
                           0.12 * static_cast<double>(s.r);
            if (secondMine) {
                score -= 0.12 * detail::alongAxis(s, home_, enemyHome_);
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
            if (detail::siteDepleted(s, knownGold_)) continue;
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            const int cap = detail::knownCap(knownCap_, s.id);
            const int reserve = detail::knownGold(knownGold_, s.id);
            const double score = dHome - 24.0 * static_cast<double>(cap) -
                                 0.16 * static_cast<double>(reserve);
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    double iCoverage(const cr011::PublicView& view,
                     const cr011::PublicSite& candidate) const {
        double cover = 0.0;
        const detail::Pt cp = detail::sitePoint(candidate);
        if (detail::dist(cp, home_) <= 300.0) cover += 1.0;
        for (const auto& s : view.sites) {
            if (s.side != 0) continue;
            if (s.kind == 0 || (s.kind == 2 && s.sub == 0)) {
                if (detail::dist(cp, detail::sitePoint(s)) <= 290.0) {
                    cover += 1.0;
                }
            }
        }
        return cover;
    }

    int chooseHomeTower1Site(const cr011::PublicView& view) const {
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.side == 1) continue;
            if (s.kind == 1 || s.kind == 2) continue;
            if (s.side == 0 && s.kind == 0) continue;
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            double score = detail::dist(detail::sitePoint(s), home_) -
                           0.15 * static_cast<double>(s.r) -
                           55.0 * iCoverage(view, s);
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    int chooseHomeTower2Site(const cr011::PublicView& view, int t1site) const {
        const cr011::PublicSite* t1 = detail::findSite(view, t1site);
        if (!t1) return -1;
        int best = -1;
        double bestScore = 1e18;
        const detail::Pt t1p = detail::sitePoint(*t1);
        for (const auto& s : view.sites) {
            if (s.id == t1site) continue;
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            const double dHome = detail::dist(detail::sitePoint(s), home_);
            const double dT1 = detail::dist(detail::sitePoint(s), t1p);
            if (dHome > 650.0 || dT1 > 460.0) continue;
            const double along = detail::alongAxis(s, home_, enemyHome_);
            double score = 0.42 * dHome + 0.45 * std::abs(dT1 - 300.0) -
                           0.38 * along - 0.10 * static_cast<double>(s.r) -
                           45.0 * iCoverage(view, s);
            if (dT1 < 110.0) score += 180.0;
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        return best;
    }

    static int fastBuildTurn(const detail::Pt& qp,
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

    int chooseK1Site(const cr011::PublicView& view, const detail::Pt& qp) const {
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
            const double along = detail::alongAxis(s, home_, enemyHome_);
            const double dEnemy = detail::distToEnemyHome(s, enemyHome_);
            const double lat = std::abs((s.x - home_.x) * uy -
                                        (s.y - home_.y) * ux);
            if (lat > 420.0) continue;
            if (fast) {
                if (along < 100.0 || dEnemy < 450.0) continue;
            } else {
                if (along < 220.0 || along > 900.0 || dEnemy < 500.0) continue;
            }
            const int projected = fastBuildTurn(qp, s, view.turn);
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
        // Relaxed fallback.
        bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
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

    int chooseMineUpgradeSite(const cr011::PublicView& view,
                              int targetRate) const {
        int best = -1;
        double bestScore = 1e18;
        const auto* q = detail::findOwnQueen(view);
        const detail::Pt qp = q ? detail::unitPoint(*q) : home_;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 0) continue;
            if (s.value >= targetRate) continue;
            if (s.cap >= 0 && s.value >= s.cap) continue;
            if (s.gold >= 0 && s.gold < 40) continue;
            const double score = static_cast<double>(s.value) * 1000.0 +
                                 detail::dist(qp, detail::sitePoint(s));
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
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

    int chooseRepurposeMineSite(const cr011::PublicView& view) const {
        if (detail::countOwnMines(view) < 2) return -1;
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (s.side != 0 || s.kind != 0) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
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

    int chooseGiantSite(const cr011::PublicView& view,
                        const detail::Pt& qp) const {
        int best = -1;
        double bestScore = 1e18;
        for (const auto& s : view.sites) {
            if (!detail::siteIsNeutralEmpty(s)) continue;
            if (siteOnCooldown(s.id, view.turn)) continue;
            const int projected = fastBuildTurn(qp, s, view.turn);
            if (projected > kAggressiveGiantBuildDeadline) continue;
            bool underEnemyTower = false;
            for (const auto& t : view.sites) {
                if (t.side == 1 && t.kind == 1) {
                    const double range = static_cast<double>(t.sub) + 70.0;
                    if (detail::dist(detail::sitePoint(s), detail::sitePoint(t)) <
                        range) {
                        underEnemyTower = true;
                        break;
                    }
                }
            }
            if (underEnemyTower) continue;
            const double along = detail::alongAxis(s, home_, enemyHome_);
            const double score = detail::dist(qp, detail::sitePoint(s)) -
                                 0.20 * along - 0.10 * static_cast<double>(s.r);
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = s.id;
            }
        }
        if (best >= 0) return best;
        // Safe repurposing fallback: convert an extra mine to a Giant
        // barracks while keeping at least one mine and one Knight barracks.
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

    // --- project lifecycle -------------------------------------------------
    void clearTask(int viewTurn, int cooldownTurns) {
        if (task_.site >= 0) {
            if (task_.site < detail::kMaxSites) {
                cooldownUntil_[static_cast<std::size_t>(task_.site)] =
                    viewTurn + cooldownTurns;
            }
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
    cr011::QueenAction chooseQueen(const cr011::PublicView& view,
                                   const detail::Pt& qp, int ownMines,
                                   int ownTowers, int ownKnight, int income) {
        const double nearKnight = detail::nearestEnemyKnightDistance(
            view, qp.x, qp.y);
        detail::Pt anchor = home_;
        double anchorBest = 1e18;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1) {
                const double d = detail::dist(qp, detail::sitePoint(s));
                if (d < anchorBest) {
                    anchorBest = d;
                    anchor = detail::sitePoint(s);
                }
            }
        }
        const int hp = currentHp(view);
        const bool lowHp =
            static_cast<double>(hp) <= 0.42 * static_cast<double>(startHp_);
        bool underCover = false;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1 && s.sub > 0) {
                if (detail::dist(qp, detail::sitePoint(s)) <
                    static_cast<double>(s.sub) - 8.0) {
                    underCover = true;
                    break;
                }
            }
        }
        // Complete a legal build already in contact unless actively hit.
        if (task_.active() && view.touched == task_.site &&
            nearKnight > 55.0 &&
            !(task_.kind == detail::TaskKind::GiantBarrack &&
              view.turn > kAggressiveGiantBuildDeadline)) {
            const detail::TaskCheck earlyChk = detail::checkTask(view, task_);
            if (earlyChk == detail::TaskCheck::NeedBuild) {
                const cr011::QueenAction act = cr011::QueenAction::build_at(
                    task_.site, detail::taskBuildKind(task_.kind));
                if (task_.kind == detail::TaskKind::KnightBarrack) {
                    k1Completed_ = true;
                    if (task_.purpose == 1) {
                        ++repurposeCount_;
                        k2RepurposeDone_ = true;
                    }
                } else if (task_.kind == detail::TaskKind::Tower) {
                    if (task_.purpose == 1) {
                        ++repurposeCount_;
                        towerRepurposeDone_ = true;
                    }
                } else if (task_.kind == detail::TaskKind::GiantBarrack) {
                    ++giantBuildOrders_;
                }
                detail::resetTask(task_);
                return act;
            }
        }
        if (ownMines == 0 && task_.active() &&
            task_.kind != detail::TaskKind::Mine) {
            clearTask(view.turn, 2);
        }
        const double dangerRadius = underCover ? 150.0 : 225.0;
        const double lowDangerRadius = underCover ? 320.0 : 580.0;
        const bool threatened = nearKnight < dangerRadius ||
                                (lowHp && nearKnight < lowDangerRadius);
        if (threatened) {
            int repairSite = -1;
            int repairHp = 1000000;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 1 && s.value < 360 &&
                    s.value < repairHp) {
                    repairHp = s.value;
                    repairSite = s.id;
                }
            }
            if (repairSite >= 0 && view.touched == repairSite &&
                nearKnight > 45.0) {
                return cr011::QueenAction::build_at(
                    repairSite, cr011::BuildKind::Tower);
            }
            const bool preserveK1 =
                task_.active() &&
                task_.kind == detail::TaskKind::KnightBarrack;
            if (repairSite >= 0 && nearKnight > 150.0 && !preserveK1 &&
                hp > 0.30 * static_cast<double>(startHp_)) {
                if (!(task_.active() &&
                      task_.kind == detail::TaskKind::Tower &&
                      task_.site == repairSite)) {
                    if (task_.active()) clearTask(view.turn, 4);
                    assignTask(detail::TaskKind::Tower, repairSite, view.turn,
                               0, 400, 0);
                }
                if (view.touched == repairSite) {
                    detail::resetTask(task_);
                    return cr011::QueenAction::build_at(
                        repairSite, cr011::BuildKind::Tower);
                }
                const cr011::PublicSite* rs =
                    detail::findSite(view, repairSite);
                if (rs) {
                    return detail::navigateMove(view, qp.x, qp.y, rs->x,
                                                rs->y, rs->id, true);
                }
            }
            detail::Pt evadeAnchor = anchor;
            if (repairSite >= 0) {
                const cr011::PublicSite* as =
                    detail::findSite(view, repairSite);
                if (as) evadeAnchor = detail::sitePoint(*as);
            }
            return detail::evadeMove(view, qp.x, qp.y, evadeAnchor, 430.0);
        }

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
                } else {
                    const cr011::PublicSite* sp =
                        detail::findSite(view, task_.site);
                    if (sp && view.touched == task_.site) {
                        const cr011::QueenAction act =
                            cr011::QueenAction::build_at(
                                task_.site,
                                detail::taskBuildKind(task_.kind));
                        if (task_.kind == detail::TaskKind::KnightBarrack) {
                            k1Completed_ = true;
                            if (task_.purpose == 1) {
                                ++repurposeCount_;
                                k2RepurposeDone_ = true;
                            }
                        } else if (task_.kind == detail::TaskKind::Tower) {
                            if (task_.purpose == 1) {
                                ++repurposeCount_;
                                towerRepurposeDone_ = true;
                            }
                        } else if (task_.kind ==
                                   detail::TaskKind::GiantBarrack) {
                            ++giantBuildOrders_;
                        }
                        detail::resetTask(task_);
                        return act;
                    }
                    if (sp) {
                        const int d = static_cast<int>(
                            detail::dist(qp, detail::sitePoint(*sp)));
                        if (d < task_.bestDist - 4) {
                            task_.bestDist = d;
                            task_.staleTurns = 0;
                        } else {
                            task_.staleTurns += 1;
                        }
                        if (task_.staleTurns > 14) {
                            clearTask(view.turn, 10);
                        } else {
                            return detail::navigateMove(view, qp.x, qp.y, sp->x,
                                                     sp->y, sp->id, true);
                        }
                    } else {
                        clearTask(view.turn, 8);
                    }
                }
            }
        }

        const bool durable = wallDurable(view);
        // 1) Never strand zero income.
        if (ownMines == 0) {
            const int site = chooseHomeMineSite(view, false);
            if (site >= 0) {
                assignTask(detail::TaskKind::Mine, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        // 2) Opening: FastPressure rushes K1; TwoMine places two mines first.
        if (!k1Completed_ && ownKnight == 0) {
            if (mode_ == OpeningMode::TwoMine && ownMines < 2) {
                const int site = chooseHomeMineSite(view, true);
                if (site >= 0) {
                    assignTask(detail::TaskKind::Mine, site, view.turn, 0, 0,
                               0);
                    return moveToTask(view, qp);
                }
            }
            const int site = chooseK1Site(view, qp);
            if (site >= 0) {
                assignTask(detail::TaskKind::KnightBarrack, site, view.turn, 0,
                           0, 0);
                return moveToTask(view, qp);
            }
        }
        // 3) Restore second mine after repurposing / mine loss.
        if (k1Completed_ && ownMines < 2) {
            const int site = chooseHomeMineSite(view, true);
            if (site >= 0) {
                assignTask(detail::TaskKind::Mine, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        // 4) Never strand zero Knight barracks once one exists.
        if (k1Completed_ && ownKnight == 0) {
            const int site = chooseK1Site(view, qp);
            if (site >= 0) {
                assignTask(detail::TaskKind::KnightBarrack, site, view.turn, 0,
                           0, 0);
                return moveToTask(view, qp);
            }
        }
        // 5) Legal rapid repurposing: first convert a weak/forward home mine
        //    into an anchored tower while >=1 mine remains.
        if (!towerRepurposeDone_ && ownTowers == 0 && ownMines >= 2 &&
            ownKnight >= 1 && view.turn <= 90 && !durable) {
            const int site = chooseRepurposeMineSite(view);
            if (site >= 0) {
                assignTask(detail::TaskKind::Tower, site, view.turn, 0, 0, 1);
                return moveToTask(view, qp);
            }
        }
        // 6) Anchored home tower(s) after the opening producer exists.
        if (ownTowers == 0) {
            const int site = chooseHomeTower1Site(view);
            if (site >= 0) {
                assignTask(detail::TaskKind::Tower, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        // 7) Reinforce existing tower(s) to a durable range before further
        //    expansion; this is the aggressive family's defensive anchor.
        if (ownTowers >= 1) {
            const int repair = chooseTowerRepairSite(view, 260);
            if (repair >= 0) {
                assignTask(detail::TaskKind::Tower, repair, view.turn, 0, 360,
                           0);
                return moveToTask(view, qp);
            }
        }
        // 8) Connected second/third tower before optional second producer.
        if (ownTowers == 1 && view.turn >= 8) {
            int t1 = -1;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 1) {
                    t1 = s.id;
                    break;
                }
            }
            const int site =
                t1 >= 0 ? chooseHomeTower2Site(view, t1)
                        : chooseHomeTower1Site(view);
            if (site >= 0) {
                assignTask(detail::TaskKind::Tower, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        if (ownTowers == 2 && view.turn >= 45 && view.turn <= 150) {
            const int site =
                detail::chooseExtraTowerSite(view, home_, enemyHome_);
            if (site >= 0) {
                assignTask(detail::TaskKind::Tower, site, view.turn, 0, 0, 0);
                return moveToTask(view, qp);
            }
        }
        // 9) Second legal rapid repurpose: convert a home mine into a forward
        //    second Knight barracks once two towers anchor the defense.
        if (!k2RepurposeDone_ && towerRepurposeDone_ && ownTowers >= 2 &&
            ownMines >= 2 && ownKnight >= 1 && view.turn >= 10 &&
            view.turn <= 90 && !durable) {
            const int site = chooseRepurposeMineSite(view);
            if (site >= 0) {
                assignTask(detail::TaskKind::KnightBarrack, site, view.turn, 0,
                           0, 1);
                return moveToTask(view, qp);
            }
        }
        // 10) Bounded, selective Giant deployment against durable walls.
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
                assignTask(detail::TaskKind::GiantBarrack, site, view.turn, 0,
                           0, 2);
                return moveToTask(view, qp);
            }
        }
        // 11) Economy upgrades.
        if (ownMines >= 1) {
            const int targetRate = view.turn < 25 ? 2 : view.turn < 55 ? 3 : 4;
            const int up = chooseMineUpgradeSite(view, targetRate);
            if (up >= 0) {
                assignTask(detail::TaskKind::MineUpgrade, up, view.turn,
                           targetRate, 0, 0);
                return moveToTask(view, qp);
            }
        }
        (void)modeChosen_;
        // Idle: stay anchored under tower cover or at home.
        const double dAnchor = detail::dist(qp, anchor);
        if (dAnchor > 120.0) {
            return detail::navigateMove(view, qp.x, qp.y, anchor.x, anchor.y, -1,
                                     true);
        }
        return cr011::QueenAction::wait();
    }

    cr011::QueenAction moveToTask(const cr011::PublicView& view,
                                  const detail::Pt& qp) {
        const cr011::PublicSite* sp = detail::findSite(view, task_.site);
        if (!sp) {
            detail::resetTask(task_);
            return cr011::QueenAction::wait();
        }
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
        if (view.touched == task_.site) {
            const cr011::QueenAction act = cr011::QueenAction::build_at(
                task_.site, detail::taskBuildKind(task_.kind));
            if (task_.kind == detail::TaskKind::KnightBarrack) {
                k1Completed_ = true;
                if (task_.purpose == 1) {
                    ++repurposeCount_;
                    k2RepurposeDone_ = true;
                }
            } else if (task_.kind == detail::TaskKind::Tower) {
                if (task_.purpose == 1) {
                    ++repurposeCount_;
                    towerRepurposeDone_ = true;
                }
            } else if (task_.kind == detail::TaskKind::GiantBarrack) {
                ++giantBuildOrders_;
            }
            detail::resetTask(task_);
            return act;
        }
        const int d = static_cast<int>(detail::dist(qp, detail::sitePoint(*sp)));
        task_.bestDist = d;
        task_.staleTurns = 0;
        (void)giantBuildOrders_;
        return detail::navigateMove(view, qp.x, qp.y, sp->x, sp->y, sp->id, true);
    }

    static int currentHp(const cr011::PublicView& view) {
        const auto* q = detail::findOwnQueen(view);
        return q ? q->hp : 0;
    }
};

}  // namespace cr011::opponents::pressure
