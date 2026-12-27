// CR-011 Wave 1b · Independent economic-double-punch and synchronized-producer
// opponent engines with early orbital/waypoint tactical rollouts.
//
// Both engines implement cr011::IOpponent and receive only cr011::PublicView.
// They remember only their own public observation history. Neither engine
// imports a frozen control, the candidate strategy, a Wave 0 panel or a
// sibling Wave 1 opponent's decision code.
#pragma once

#include "../../w0/contracts/public_view.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace cr011::opponents::economic {

namespace detail {

constexpr double kPi = 3.14159265358979323846;

inline double distance(double ax, double ay, double bx, double by) {
    const double dx = ax - bx;
    const double dy = ay - by;
    return std::sqrt(dx * dx + dy * dy);
}

inline double clampValue(double value, double low, double high) {
    if (value < low) return low;
    if (value > high) return high;
    return value;
}

inline int clampInt(double value, int low, int high) {
    const double rounded = std::floor(value + 0.5);
    if (rounded < static_cast<double>(low)) return low;
    if (rounded > static_cast<double>(high)) return high;
    return static_cast<int>(rounded);
}

inline const cr011::PublicUnit* findQueen(const cr011::PublicView& view,
                                          int side) {
    const cr011::PublicUnit* found = nullptr;
    for (const auto& unit : view.units) {
        if (unit.side == side && unit.type == -1) {
            if (found != nullptr) return nullptr;
            found = &unit;
        }
    }
    return found;
}

inline const cr011::PublicSite* siteById(const cr011::PublicView& view, int id) {
    if (id < 0) return nullptr;
    for (const auto& site : view.sites) {
        if (site.id == id) return &site;
    }
    return nullptr;
}

inline bool isKnightBarracks(const cr011::PublicSite& site) {
    return site.kind == 2 && site.sub == 0;
}

inline bool isNeutralEmpty(const cr011::PublicSite& site) {
    return site.side == -1 && site.kind == -1;
}

inline double forwardFraction(double x, double y, double homeX, double homeY,
                              double axisX, double axisY, double span) {
    if (span <= 1.0) return 0.5;
    return ((x - homeX) * axisX + (y - homeY) * axisY) / span;
}

inline int towerRangeForHp(int hp, double radius) {
    if (hp <= 0) return 0;
    const double range = std::sqrt(
        (1000.0 * static_cast<double>(hp) + kPi * radius * radius) / kPi);
    return static_cast<int>(std::floor(range));
}

inline int towerRange(const cr011::PublicSite& site) {
    if (site.kind != 1 || site.value <= 0) return 0;
    if (site.sub > 0) return site.sub;
    return towerRangeForHp(site.value, static_cast<double>(site.r));
}

inline cr011::QueenAction moveTowardPoint(double qx, double qy, double tx,
                                          double ty) {
    double dx = tx - qx;
    double dy = ty - qy;
    const double dist = std::sqrt(dx * dx + dy * dy);
    if (dist < 1.0) return cr011::QueenAction::wait();
    const double reach = std::min(dist, 120.0);
    const double destX = clampValue(qx + dx / dist * reach, 45.0, 1875.0);
    const double destY = clampValue(qy + dy / dist * reach, 45.0, 955.0);
    return cr011::QueenAction::move(clampInt(destX, 45, 1875),
                                    clampInt(destY, 45, 955));
}

inline bool pointClearOfSites(const cr011::PublicView& view, double x, double y,
                              int exemptSite) {
    if (x < 45.0 || x > 1875.0 || y < 45.0 || y > 955.0) return false;
    for (const auto& site : view.sites) {
        if (site.id == exemptSite) continue;
        const double clear = static_cast<double>(site.r) + 30.0 + 6.0;
        if (distance(x, y, site.x, site.y) < clear) return false;
    }
    return true;
}

inline bool segmentClearOfSites(const cr011::PublicView& view, double ax,
                                double ay, double bx, double by,
                                int exemptA, int exemptB) {
    const double dx = bx - ax;
    const double dy = by - ay;
    const double len2 = dx * dx + dy * dy;
    if (len2 < 1e-9) return true;
    const double len = std::sqrt(len2);
    const double ux = dx / len;
    const double uy = dy / len;
    for (const auto& site : view.sites) {
        if (site.id == exemptA || site.id == exemptB) continue;
        const double toX = site.x - ax;
        const double toY = site.y - ay;
        double along = toX * ux + toY * uy;
        if (along < 0.0) along = 0.0;
        if (along > len) along = len;
        const double px = ax + ux * along;
        const double py = ay + uy * along;
        const double clear = static_cast<double>(site.r) + 30.0 + 7.0;
        if (distance(px, py, site.x, site.y) < clear) return false;
    }
    return true;
}

inline bool segmentClearForQueen(const cr011::PublicView& view, double ax,
                                 double ay, double bx, double by,
                                 int exemptA, int exemptB) {
    const double dx = bx - ax;
    const double dy = by - ay;
    const double len2 = dx * dx + dy * dy;
    if (len2 < 1e-9) return true;
    const double len = std::sqrt(len2);
    const double ux = dx / len;
    const double uy = dy / len;
    for (const auto& site : view.sites) {
        if (site.id == exemptA || site.id == exemptB) continue;
        const double toX = site.x - ax;
        const double toY = site.y - ay;
        double along = toX * ux + toY * uy;
        if (along < 0.0) continue;
        if (along > len) along = len;
        const double px = ax + ux * along;
        const double py = ay + uy * along;
        const double clear = static_cast<double>(site.r) + 29.5;
        if (distance(px, py, site.x, site.y) < clear) return false;
    }
    return true;
}

// Waypoint routing toward a point using only public site geometry.
inline cr011::QueenAction steerToward(const cr011::PublicView& view, double qx,
                                      double qy, double tx, double ty,
                                      int targetSiteId) {
    const double dx = tx - qx;
    const double dy = ty - qy;
    const double dist = std::sqrt(dx * dx + dy * dy);
    if (dist < 1.0) return cr011::QueenAction::wait();
    const double ux = dx / dist;
    const double uy = dy / dist;
    const double leftX = -uy;
    const double leftY = ux;
    double bestEntry = 1e30;
    const cr011::PublicSite* blocker = nullptr;
    for (const auto& site : view.sites) {
        if (site.id == targetSiteId) continue;
        const double toX = site.x - qx;
        const double toY = site.y - qy;
        const double along = toX * ux + toY * uy;
        if (along <= 0.0 || along >= dist) continue;
        const double lateral = toX * leftX + toY * leftY;
        const double clear = static_cast<double>(site.r) + 30.0 + 2.0;
        if (std::abs(lateral) >= clear) continue;
        const double half = std::sqrt(
            std::max(0.0, clear * clear - lateral * lateral));
        double entry = along - half;
        if (entry < 0.0) entry = 0.0;
        if (entry < bestEntry) {
            bestEntry = entry;
            blocker = &site;
        }
    }
    if (blocker == nullptr) {
        return moveTowardPoint(qx, qy, tx, ty);
    }
    double bestScore = 1e30;
    double bestX = tx;
    double bestY = ty;
    bool found = false;
    for (int ring = 0; ring < 2; ++ring) {
        const double offset = static_cast<double>(blocker->r) + 30.0 + 32.0 +
                              28.0 * static_cast<double>(ring);
        constexpr int kAngles = 24;
        for (int i = 0; i < kAngles; ++i) {
            const double angle =
                2.0 * kPi * static_cast<double>(i) /
                static_cast<double>(kAngles);
            const double wx = blocker->x + offset * std::cos(angle);
            const double wy = blocker->y + offset * std::sin(angle);
            if (!pointClearOfSites(view, wx, wy, targetSiteId)) continue;
            if (!segmentClearOfSites(view, qx, qy, wx, wy, targetSiteId,
                                     blocker->id)) {
                continue;
            }
            const double score = distance(qx, qy, wx, wy) +
                                 distance(wx, wy, tx, ty);
            if (!found || score < bestScore ||
                (score == bestScore &&
                 (wx < bestX || (wx == bestX && wy < bestY)))) {
                found = true;
                bestScore = score;
                bestX = wx;
                bestY = wy;
            }
        }
        if (found) break;
    }
    if (!found) {
        const double offset = static_cast<double>(blocker->r) + 30.0 + 46.0;
        const double sideSign = (blocker->id & 1) != 0 ? 1.0 : -1.0;
        bestX = blocker->x + leftX * sideSign * offset + ux * 20.0;
        bestY = blocker->y + leftY * sideSign * offset + uy * 20.0;
    }
    return moveTowardPoint(qx, qy, bestX, bestY);
}

inline double enemyTowerDanger(const cr011::PublicView& view, double x,
                               double y) {
    double danger = 0.0;
    for (const auto& site : view.sites) {
        if (site.side != 1 || site.kind != 1) continue;
        const int range = towerRange(site);
        if (range <= 0) continue;
        const double d = distance(x, y, site.x, site.y);
        if (d < static_cast<double>(range) + 8.0) {
            const double inside =
                static_cast<double>(range) - (d - static_cast<double>(site.r));
            int damage = 1 + static_cast<int>(std::floor(inside / 200.0));
            if (damage < 1) damage = 1;
            danger += 140.0 + 70.0 * static_cast<double>(damage);
        }
    }
    return danger;
}

inline double enemyKnightThreat(const cr011::PublicView& view, double x,
                                double y, double& nearestOut) {
    double threat = 0.0;
    double nearest = 1e9;
    for (const auto& unit : view.units) {
        if (unit.side != 1 || unit.type != 0) continue;
        const double d = distance(x, y, unit.x, unit.y);
        if (d < nearest) nearest = d;
        if (d < 220.0) threat += 220.0 - d;
    }
    nearestOut = nearest;
    return threat;
}

// ---------------------------------------------------------------------------
// Public-observation tactical rollout simulator (4-5 turn horizon)
//
// Mirrors only public mechanics: knight chase speed/stop radius, static site
// collision, queen movement limit, tower targeting/DPS and tower decay. No
// simulator, control source, hidden reserve, seed, or enemy gold is read.
// ---------------------------------------------------------------------------

struct SimSite {
    double x = 0.0;
    double y = 0.0;
    double r = 0.0;
};

struct SimTower {
    int id = -1;
    double x = 0.0;
    double y = 0.0;
    double r = 0.0;
    int hp = 0;
    int range = 0;
};

struct SimKnight {
    double x = 0.0;
    double y = 0.0;
    int hp = 0;
};

struct SimEnemyTower {
    double x = 0.0;
    double y = 0.0;
    double r = 0.0;
    int range = 0;
};

struct SimSpawn {
    double x = 0.0;
    double y = 0.0;
    int timer = 0;
};

struct DefenseInit {
    double qx = 0.0;
    double qy = 0.0;
    double homeX = 200.0;
    double homeY = 200.0;
    double enemyHomeX = 1720.0;
    double enemyHomeY = 800.0;
    double axisX = 1.0;
    double axisY = 0.0;
    double span = 1.0;
    std::vector<SimSite> sites;
    std::vector<SimTower> towers;
    std::vector<SimKnight> knights;
    std::vector<SimEnemyTower> enemyTowers;
    std::vector<SimSpawn> spawns;
};

struct DefenseState {
    double qx = 0.0;
    double qy = 0.0;
    std::vector<SimTower> towers;
    std::vector<SimKnight> knights;
    int damage = 0;
    int destroyed = 0;
    int step = 0;
};

enum class SimActionKind { Move, Wait, Repair, Emergency };

struct SimAction {
    SimActionKind kind = SimActionKind::Wait;
    double tx = 0.0;
    double ty = 0.0;
    int towerId = -1;
    int siteId = -1;
    double sx = 0.0;
    double sy = 0.0;
    double sr = 0.0;
    bool buildProject = false;
};

inline DefenseInit buildDefenseInit(const cr011::PublicView& view, double qx,
                                    double qy, double homeX, double homeY,
                                    double enemyHomeX, double enemyHomeY,
                                    double axisX, double axisY, double span) {
    DefenseInit init;
    init.qx = qx;
    init.qy = qy;
    init.homeX = homeX;
    init.homeY = homeY;
    init.enemyHomeX = enemyHomeX;
    init.enemyHomeY = enemyHomeY;
    init.axisX = axisX;
    init.axisY = axisY;
    init.span = span;
    for (const auto& site : view.sites) {
        const double d = distance(site.x, site.y, qx, qy);
        if (d < 780.0) {
            SimSite sim;
            sim.x = site.x;
            sim.y = site.y;
            sim.r = static_cast<double>(site.r);
            init.sites.push_back(sim);
        }
        if (site.side == 0 && site.kind == 1 && site.value > 0) {
            SimTower tower;
            tower.id = site.id;
            tower.x = site.x;
            tower.y = site.y;
            tower.r = static_cast<double>(site.r);
            tower.hp = site.value;
            tower.range = towerRange(site);
            init.towers.push_back(tower);
        } else if (site.side == 1 && site.kind == 1 && site.value > 0) {
            SimEnemyTower enemyTower;
            enemyTower.x = site.x;
            enemyTower.y = site.y;
            enemyTower.r = static_cast<double>(site.r);
            enemyTower.range = towerRange(site);
            init.enemyTowers.push_back(enemyTower);
        } else if (site.side == 1 && detail::isKnightBarracks(site) &&
                   site.value >= 1 && site.value <= 5) {
            const double d = distance(site.x, site.y, qx, qy);
            if (d < 760.0) {
                SimSpawn spawn;
                spawn.x = site.x;
                spawn.y = site.y;
                spawn.timer = site.value;
                init.spawns.push_back(spawn);
            }
        }
    }
    for (const auto& unit : view.units) {
        if (unit.side != 1 || unit.type != 0 || unit.hp <= 0) continue;
        const double d = distance(unit.x, unit.y, qx, qy);
        if (d > 760.0) continue;
        SimKnight knight;
        knight.x = unit.x;
        knight.y = unit.y;
        knight.hp = unit.hp;
        init.knights.push_back(knight);
    }
    return init;
}

inline DefenseState makeDefenseState(const DefenseInit& init) {
    DefenseState state;
    state.qx = init.qx;
    state.qy = init.qy;
    state.towers = init.towers;
    state.knights = init.knights;
    return state;
}

inline void resolveBodyAgainstSites(double& x, double& y, double bodyRadius,
                                    const std::vector<SimSite>& sites) {
    for (int pass = 0; pass < 2; ++pass) {
        for (const auto& site : sites) {
            double dx = x - site.x;
            double dy = y - site.y;
            double d = std::sqrt(dx * dx + dy * dy);
            const double minDist = bodyRadius + site.r;
            if (d < minDist) {
                if (d < 1e-9) {
                    dx = 1.0;
                    dy = 0.0;
                    d = 1.0;
                }
                const double push = minDist + 1.0 - d;
                x += dx / d * push;
                y += dy / d * push;
            }
        }
    }
    x = clampValue(x, bodyRadius, 1920.0 - bodyRadius);
    y = clampValue(y, bodyRadius, 1000.0 - bodyRadius);
}

inline double nearestKnightDistance(const DefenseState& state) {
    double nearest = 1e9;
    for (const auto& knight : state.knights) {
        if (knight.hp <= 0) continue;
        const double d = distance(state.qx, state.qy, knight.x, knight.y);
        if (d < nearest) nearest = d;
    }
    return nearest;
}

inline int towerShotToUnit(int range, double tx, double ty, double sx,
                           double sy, double sr) {
    const double d = distance(tx, ty, sx, sy);
    if (d >= static_cast<double>(range)) return 0;
    const double inside = static_cast<double>(range) - (d - sr);
    int dmg = 3 + static_cast<int>(inside / 200.0);
    if (dmg < 3) dmg = 3;
    return dmg;
}

inline int towerShotToQueen(int range, double qx, double qy, double sx,
                            double sy, double sr) {
    const double d = distance(qx, qy, sx, sy);
    if (d >= static_cast<double>(range)) return 0;
    const double inside = static_cast<double>(range) - (d - sr);
    int dmg = 1 + static_cast<int>(inside / 200.0);
    if (dmg < 1) dmg = 1;
    return dmg;
}

inline void simulateDefenseStep(DefenseState& state, const DefenseInit& init,
                                const SimAction& action, int& damageAdded,
                                int& destroyedAdded) {
    damageAdded = 0;
    destroyedAdded = 0;
    if (action.kind == SimActionKind::Move) {
        double dx = action.tx - state.qx;
        double dy = action.ty - state.qy;
        const double dist = std::sqrt(dx * dx + dy * dy);
        if (dist > 1e-9) {
            const double step = std::min(dist, 60.0);
            state.qx += dx / dist * step;
            state.qy += dy / dist * step;
        }
    } else if (action.kind == SimActionKind::Repair) {
        for (auto& tower : state.towers) {
            if (tower.id == action.towerId && tower.hp > 0) {
                tower.hp = std::min(800, tower.hp + 100);
                break;
            }
        }
    } else if (action.kind == SimActionKind::Emergency) {
        SimTower tower;
        tower.id = action.siteId;
        tower.x = action.sx;
        tower.y = action.sy;
        tower.r = action.sr;
        tower.hp = 200;
        tower.range = 0;
        state.towers.push_back(tower);
    }
    resolveBodyAgainstSites(state.qx, state.qy, 30.0, init.sites);

    // Knight movement: five 20px chase substeps with site/unit collision.
    const std::size_t knightCount = state.knights.size();
    for (int sub = 0; sub < 5; ++sub) {
        for (std::size_t i = 0; i < knightCount; ++i) {
            auto& knight = state.knights[i];
            if (knight.hp <= 0) continue;
            double dx = state.qx - knight.x;
            double dy = state.qy - knight.y;
            const double d = std::sqrt(dx * dx + dy * dy);
            if (d > 50.0) {
                const double ux = dx / d;
                const double uy = dy / d;
                const double tx = state.qx - ux * 3.0;
                const double ty = state.qy - uy * 3.0;
                double mx = tx - knight.x;
                double my = ty - knight.y;
                const double md = std::sqrt(mx * mx + my * my);
                if (md * md < 400.0) {
                    knight.x = tx;
                    knight.y = ty;
                } else if (md > 1e-9) {
                    knight.x += mx / md * 20.0;
                    knight.y += my / md * 20.0;
                }
            }
            resolveBodyAgainstSites(knight.x, knight.y, 20.0, init.sites);
            double qdx = knight.x - state.qx;
            double qdy = knight.y - state.qy;
            double qd = std::sqrt(qdx * qdx + qdy * qdy);
            if (qd < 50.0) {
                if (qd < 1e-9) {
                    qdx = 1.0;
                    qdy = 0.0;
                    qd = 1.0;
                }
                const double push = 51.0 - qd;
                knight.x += qdx / qd * push;
                knight.y += qdy / qd * push;
            }
        }
        for (std::size_t i = 0; i < knightCount; ++i) {
            auto& a = state.knights[i];
            if (a.hp <= 0) continue;
            for (std::size_t j = i + 1; j < knightCount; ++j) {
                auto& b = state.knights[j];
                if (b.hp <= 0) continue;
                double dx = b.x - a.x;
                double dy = b.y - a.y;
                double d = std::sqrt(dx * dx + dy * dy);
                if (d < 40.0) {
                    if (d < 1e-9) {
                        dx = 1.0;
                        dy = 0.0;
                        d = 1.0;
                    }
                    const double push = 0.5 * (40.0 - d) + 1.0;
                    a.x -= dx / d * push;
                    a.y -= dy / d * push;
                    b.x += dx / d * push;
                    b.y += dy / d * push;
                }
            }
        }
    }

    int contacts = 0;
    for (const auto& knight : state.knights) {
        if (knight.hp <= 0) continue;
        if (distance(state.qx, state.qy, knight.x, knight.y) < 55.0) {
            ++contacts;
        }
    }
    state.damage += contacts;
    damageAdded += contacts;

    // Enemy towers shoot the queen when in range.
    for (const auto& enemyTower : init.enemyTowers) {
        const int dmg = towerShotToQueen(enemyTower.range, state.qx, state.qy,
                                         enemyTower.x, enemyTower.y,
                                         enemyTower.r);
        if (dmg > 0) {
            state.damage += dmg;
            damageAdded += dmg;
        }
    }

    // Friendly towers shoot the nearest knight within range, then decay.
    for (auto& tower : state.towers) {
        if (tower.hp <= 0) continue;
        const int range = tower.range;
        if (range > 0 && !state.knights.empty()) {
            int best = -1;
            double bestDist = 1e30;
            for (std::size_t i = 0; i < state.knights.size(); ++i) {
                const double d = distance(state.knights[i].x,
                                          state.knights[i].y, tower.x, tower.y);
                if (d < bestDist) {
                    bestDist = d;
                    best = static_cast<int>(i);
                }
            }
            if (best >= 0 && bestDist < static_cast<double>(range)) {
                const int dmg = towerShotToUnit(
                    range, state.knights[static_cast<std::size_t>(best)].x,
                    state.knights[static_cast<std::size_t>(best)].y, tower.x,
                    tower.y, tower.r);
                state.knights[static_cast<std::size_t>(best)].hp -= dmg;
            }
        }
        tower.hp -= 4;
        if (tower.hp <= 0) {
            tower.hp = 0;
            tower.range = 0;
        } else {
            tower.range = towerRangeForHp(tower.hp, tower.r);
        }
    }

    // Public enemy barracks timers predict reinforcements within the horizon.
    for (const auto& spawn : init.spawns) {
        if (spawn.timer != state.step + 1) continue;
        for (int i = 0; i < 4; ++i) {
            const double bx = spawn.x - static_cast<double>(i);
            const double by = spawn.y - static_cast<double>(i);
            double dx = state.qx - bx;
            double dy = state.qy - by;
            const double d = std::sqrt(dx * dx + dy * dy);
            SimKnight knight;
            if (d > 1e-9) {
                const double stepLen = std::min(d, 30.0);
                knight.x = bx + dx / d * stepLen;
                knight.y = by + dy / d * stepLen;
            } else {
                knight.x = bx;
                knight.y = by;
            }
            knight.hp = 25;
            resolveBodyAgainstSites(knight.x, knight.y, 20.0, init.sites);
            state.knights.push_back(knight);
        }
    }
    state.step += 1;

    // Remove dead knights and destroyed towers after all tower shots.
    const std::size_t knightsBefore = state.knights.size();
    state.knights.erase(
        std::remove_if(state.knights.begin(), state.knights.end(),
                       [](const SimKnight& knight) { return knight.hp <= 0; }),
        state.knights.end());
    (void)knightsBefore;
    for (const auto& tower : state.towers) {
        if (tower.hp <= 0) ++destroyedAdded;
    }
    state.destroyed += destroyedAdded;
    state.towers.erase(
        std::remove_if(state.towers.begin(), state.towers.end(),
                       [](const SimTower& tower) { return tower.hp <= 0; }),
        state.towers.end());
}

inline double scoreDefenseTurn(const DefenseState& state,
                               const DefenseInit& init, int damageAdded,
                               int destroyedAdded) {
    double score = 0.0;
    score -= 10000.0 * static_cast<double>(damageAdded);
    score -= 700.0 * static_cast<double>(destroyedAdded);
    for (const auto& tower : state.towers) {
        if (tower.hp <= 0) continue;
        const int range = tower.range > 0
                              ? tower.range
                              : towerRangeForHp(tower.hp, tower.r);
        const double d = distance(state.qx, state.qy, tower.x, tower.y);
        if (d < 0.9 * static_cast<double>(range)) {
            score += 85.0;
        } else if (d < static_cast<double>(range)) {
            score += 30.0;
        }
        score += 2.0 * static_cast<double>(std::min(tower.hp, 600));
    }
    const double nearest = nearestKnightDistance(state);
    score += 0.75 * std::min(nearest, 400.0);
    for (const auto& knight : state.knights) {
        if (knight.hp <= 0) continue;
        const double d = distance(state.qx, state.qy, knight.x, knight.y);
        if (d < 260.0) score -= 0.35 * (260.0 - d);
    }
    for (const auto& enemyTower : init.enemyTowers) {
        const double gap = distance(state.qx, state.qy, enemyTower.x,
                                    enemyTower.y) -
                           static_cast<double>(enemyTower.range);
        if (gap < 80.0) score -= (80.0 - gap) * 4.0;
    }
    const double margin =
        std::min(std::min(state.qx, 1920.0 - state.qx),
                 std::min(state.qy, 1000.0 - state.qy));
    if (margin < 90.0) score -= (90.0 - margin) * 6.0;
    double nearestTower = 1e9;
    for (const auto& tower : state.towers) {
        nearestTower = std::min(
            nearestTower, distance(state.qx, state.qy, tower.x, tower.y));
    }
    if (nearestTower < 1e8 && nearestTower > 520.0) {
        score -= (nearestTower - 520.0) * 0.5;
    } else if (nearestTower >= 1e8) {
        score -= 0.15 * distance(state.qx, state.qy, init.homeX, init.homeY);
    }
    return score;
}

inline double scoreDefenseEnd(const DefenseState& state) {
    double score = 0.0;
    for (const auto& tower : state.towers) {
        score += 1.15 * static_cast<double>(std::min(tower.hp, 800));
    }
    score += 1.8 * std::min(nearestKnightDistance(state), 400.0);
    return score;
}

struct EvasionChoice {
    bool valid = false;
    double score = -1e30;
    SimAction action;
};

inline cr011::QueenAction legalFallbackMove(const cr011::PublicView& view,
                                            double qx, double qy) {
    double nearest = 1e9;
    double nx = 0.0;
    double ny = 0.0;
    bool found = false;
    for (const auto& unit : view.units) {
        if (unit.side != 1 || unit.type != 0) continue;
        const double d = distance(qx, qy, unit.x, unit.y);
        if (d < nearest) {
            nearest = d;
            nx = unit.x;
            ny = unit.y;
            found = true;
        }
    }
    if (!found) return cr011::QueenAction::wait();
    double vx = qx - nx;
    double vy = qy - ny;
    double len = std::sqrt(vx * vx + vy * vy);
    if (len < 1e-6) {
        vx = 1.0;
        vy = 0.0;
        len = 1.0;
    }
    return cr011::QueenAction::move(
        clampInt(qx + vx / len * 60.0, 45, 1875),
        clampInt(qy + vy / len * 60.0, 45, 955));
}

inline cr011::QueenAction simActionToQueenAction(const SimAction& action) {
    switch (action.kind) {
        case SimActionKind::Move:
            return cr011::QueenAction::move(
                clampInt(action.tx, 45, 1875), clampInt(action.ty, 45, 955));
        case SimActionKind::Repair:
            return cr011::QueenAction::build_at(action.towerId,
                                                cr011::BuildKind::Tower);
        case SimActionKind::Emergency:
            return cr011::QueenAction::build_at(action.siteId,
                                                cr011::BuildKind::Tower);
        case SimActionKind::Wait:
            break;
    }
    return cr011::QueenAction::wait();
}

}  // namespace detail

// ---------------------------------------------------------------------------
// Shared economic / structural planning base. Navigation and tactical rollout
// are implemented separately by the two opponent archetypes below.
// ---------------------------------------------------------------------------
class EconomicBase : public cr011::IOpponent {
protected:
    enum class ProjectKind {
        None,
        BuildMine,
        UpgradeMine,
        BuildKnightBarracks,
        BuildTower,
        RepairTower
    };

    struct OwnMine {
        int id = -1;
        int rate = 0;
        int cap = 0;
        double x = 0.0;
        double y = 0.0;
    };

    struct OwnTower {
        int id = -1;
        int hp = 0;
        int range = 0;
        double x = 0.0;
        double y = 0.0;
        double r = 0.0;
    };

    bool usesForwardReservation_ = false;

    void ensureSiteMemory(int maxId) {
        const std::size_t needed =
            static_cast<std::size_t>(std::max(0, maxId) + 1);
        if (capMemory_.size() < needed) {
            capMemory_.resize(needed, -1);
            goldMemory_.resize(needed, -1);
            lastReserve_.resize(needed, -1);
            wasOwnMine_.resize(needed, 0);
            depleted_.resize(needed, 0);
        }
    }

    int siteKnownCap(const cr011::PublicView& view, int id) const {
        const std::size_t index = static_cast<std::size_t>(std::max(0, id));
        if (index < capMemory_.size() && capMemory_[index] >= 0) {
            return capMemory_[index];
        }
        const cr011::PublicSite* site = detail::siteById(view, id);
        if (site != nullptr && site->cap >= 0) return site->cap;
        return 2;
    }

    int siteKnownReserve(const cr011::PublicView& view, int id) const {
        const std::size_t index = static_cast<std::size_t>(std::max(0, id));
        if (index < goldMemory_.size() && goldMemory_[index] >= 0) {
            return goldMemory_[index];
        }
        const cr011::PublicSite* site = detail::siteById(view, id);
        if (site != nullptr && site->gold >= 0) return site->gold;
        return 220;
    }

    void rankForwardSites(const cr011::PublicView& view) {
        struct Candidate {
            int id = -1;
            double score = 0.0;
            double x = 0.0;
            double y = 0.0;
        };
        std::vector<Candidate> candidates;
        const double targetX = ownHomeX_ + axisX_ * span_ * 0.27;
        const double targetY = ownHomeY_ + axisY_ * span_ * 0.27;
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            double score =
                -detail::distance(site.x, site.y, targetX, targetY) -
                0.40 * detail::distance(site.x, site.y, ownHomeX_, ownHomeY_);
            const double dEnemy =
                detail::distance(site.x, site.y, enemyHomeX_, enemyHomeY_);
            if (dEnemy < 560.0) score -= (560.0 - dEnemy) * 4.0;
            if (frac < 0.18) score -= (0.18 - frac) * 9000.0;
            if (frac > 0.42) score -= (frac - 0.42) * 3600.0;
            Candidate candidate;
            candidate.id = site.id;
            candidate.score = score;
            candidate.x = site.x;
            candidate.y = site.y;
            candidates.push_back(candidate);
        }
        std::sort(candidates.begin(), candidates.end(),
                  [](const Candidate& a, const Candidate& b) {
                      if (a.score != b.score) return a.score > b.score;
                      return a.id < b.id;
                  });
        forwardRank_.clear();
        if (candidates.empty()) return;
        forwardRank_.push_back(candidates[0].id);
        int secondIndex = -1;
        for (std::size_t i = 1; i < candidates.size(); ++i) {
            if (detail::distance(candidates[0].x, candidates[0].y,
                                 candidates[i].x, candidates[i].y) >= 170.0) {
                secondIndex = static_cast<int>(i);
                break;
            }
        }
        if (secondIndex < 0 && candidates.size() >= 2U) secondIndex = 1;
        if (secondIndex >= 0) {
            forwardRank_.push_back(
                candidates[static_cast<std::size_t>(secondIndex)].id);
        }
        for (const auto& candidate : candidates) {
            if (std::find(forwardRank_.begin(), forwardRank_.end(),
                          candidate.id) == forwardRank_.end()) {
                forwardRank_.push_back(candidate.id);
            }
        }
    }

    bool isForwardReserved(int siteId) const {
        (void)siteId;
        return false;
    }

    bool isDefenseReserved(int siteId) const {
        for (int id : defensePlan_) {
            if (id == siteId) return true;
        }
        return false;
    }

    bool isOpeningMinePlanned(int siteId) const {
        for (int id : openingMinePlan_) {
            if (id == siteId) return true;
        }
        return false;
    }

    void planOpeningMines(const cr011::PublicView& view) {
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        const double qx = own != nullptr ? own->x : ownHomeX_;
        const double qy = own != nullptr ? own->y : ownHomeY_;
        struct Candidate {
            int id = -1;
            double x = 0.0;
            double y = 0.0;
            double dq = 0.0;
            double dhome = 0.0;
            double frac = 0.0;
            int cap = 2;
            int reserve = 220;
            double danger = 0.0;
        };
        std::vector<Candidate> candidates;
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            if (isForwardReserved(site.id)) continue;
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            if (frac > 0.30) continue;
            Candidate c;
            c.id = site.id;
            c.x = site.x;
            c.y = site.y;
            c.dq = detail::distance(site.x, site.y, qx, qy);
            c.dhome = detail::distance(site.x, site.y, ownHomeX_, ownHomeY_);
            c.frac = frac;
            c.cap = siteKnownCap(view, site.id);
            c.reserve = siteKnownReserve(view, site.id);
            c.danger = detail::enemyTowerDanger(view, site.x, site.y);
            candidates.push_back(c);
        }
        std::sort(candidates.begin(), candidates.end(),
                  [](const Candidate& a, const Candidate& b) {
                      return a.id < b.id;
                  });
        double bestScore = 1e30;
        int bestA = -1;
        int bestB = -1;
        const int n = static_cast<int>(candidates.size());
        for (int i = 0; i < n; ++i) {
            for (int j = i + 1; j < n; ++j) {
                const auto& a = candidates[static_cast<std::size_t>(i)];
                const auto& b = candidates[static_cast<std::size_t>(j)];
                const int capSum = a.cap + b.cap;
                if (capSum < 4) continue;
                double score = 0.85 * (a.dq + b.dq) +
                               0.45 * (a.dhome + b.dhome) +
                               0.15 * detail::distance(a.x, a.y, b.x, b.y);
                score -= 145.0 * static_cast<double>(std::min(capSum, 5));
                score -= 0.12 *
                         static_cast<double>(std::min(a.reserve, 250) +
                                             std::min(b.reserve, 250));
                score += 2300.0 * std::max(0.0, a.frac - 0.16) +
                         2300.0 * std::max(0.0, b.frac - 0.16) +
                         4200.0 * std::max(0.0, a.frac - 0.28) +
                         4200.0 * std::max(0.0, b.frac - 0.28);
                score += 0.9 * (a.danger + b.danger);
                if (score < bestScore ||
                    (score == bestScore &&
                     (a.id < bestA || (a.id == bestA && b.id < bestB)))) {
                    bestScore = score;
                    bestA = a.id;
                    bestB = b.id;
                }
            }
        }
        openingMinePlan_.clear();
        if (bestA >= 0 && bestB >= 0) {
            const cr011::PublicSite* sa = detail::siteById(view, bestA);
            const cr011::PublicSite* sb = detail::siteById(view, bestB);
            if (sa != nullptr && sb != nullptr) {
                const double da = detail::distance(sa->x, sa->y, qx, qy);
                const double db = detail::distance(sb->x, sb->y, qx, qy);
                if (db < da || (db == da && bestB < bestA)) {
                    openingMinePlan_.push_back(bestB);
                    openingMinePlan_.push_back(bestA);
                } else {
                    openingMinePlan_.push_back(bestA);
                    openingMinePlan_.push_back(bestB);
                }
            }
        }
        openingMinePlanReady_ = true;
    }

    void planDefenseSites(const cr011::PublicView& view) {
        struct Candidate {
            int id = -1;
            double x = 0.0;
            double y = 0.0;
            double r = 0.0;
            double valueCost = 0.0;
            double frac = 0.0;
        };
        std::vector<Candidate> candidates;
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            if (isForwardReserved(site.id)) continue;
            if (isOpeningMinePlanned(site.id)) continue;
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            if (frac > 0.34) continue;
            const double dHome =
                detail::distance(site.x, site.y, ownHomeX_, ownHomeY_);
            if (dHome > 760.0) continue;
            Candidate candidate;
            candidate.id = site.id;
            candidate.x = site.x;
            candidate.y = site.y;
            candidate.r = static_cast<double>(site.r);
            candidate.frac = frac;
            const int cap = siteKnownCap(view, site.id);
            const int reserve = siteKnownReserve(view, site.id);
            candidate.valueCost =
                30.0 * static_cast<double>(cap) +
                0.03 * static_cast<double>(std::min(reserve, 250));
            candidates.push_back(candidate);
        }
        std::sort(candidates.begin(), candidates.end(),
                  [](const Candidate& a, const Candidate& b) {
                      return a.id < b.id;
                  });
        double bestScore = 1e30;
        std::array<int, 3> bestIds{{-1, -1, -1}};
        const int count = static_cast<int>(candidates.size());
        for (int i = 0; i < count; ++i) {
            for (int j = i + 1; j < count; ++j) {
                const double dij = detail::distance(
                    candidates[static_cast<std::size_t>(i)].x,
                    candidates[static_cast<std::size_t>(i)].y,
                    candidates[static_cast<std::size_t>(j)].x,
                    candidates[static_cast<std::size_t>(j)].y);
                if (dij > 560.0) continue;
                for (int k = j + 1; k < count; ++k) {
                    const double dik = detail::distance(
                        candidates[static_cast<std::size_t>(i)].x,
                        candidates[static_cast<std::size_t>(i)].y,
                        candidates[static_cast<std::size_t>(k)].x,
                        candidates[static_cast<std::size_t>(k)].y);
                    if (dik > 560.0) continue;
                    const double djk = detail::distance(
                        candidates[static_cast<std::size_t>(j)].x,
                        candidates[static_cast<std::size_t>(j)].y,
                        candidates[static_cast<std::size_t>(k)].x,
                        candidates[static_cast<std::size_t>(k)].y);
                    if (djk > 560.0) continue;
                    const double cx =
                        (candidates[static_cast<std::size_t>(i)].x +
                         candidates[static_cast<std::size_t>(j)].x +
                         candidates[static_cast<std::size_t>(k)].x) /
                        3.0;
                    const double cy =
                        (candidates[static_cast<std::size_t>(i)].y +
                         candidates[static_cast<std::size_t>(j)].y +
                         candidates[static_cast<std::size_t>(k)].y) /
                        3.0;
                    const double centroidDist =
                        detail::distance(cx, cy, ownHomeX_, ownHomeY_);
                    if (centroidDist > 560.0) continue;
                    const double maxPair = std::max({dij, dik, djk});
                    const int ids[3] = {
                        candidates[static_cast<std::size_t>(i)].id,
                        candidates[static_cast<std::size_t>(j)].id,
                        candidates[static_cast<std::size_t>(k)].id};
                    const double pts[3][2] = {
                        {candidates[static_cast<std::size_t>(i)].x,
                         candidates[static_cast<std::size_t>(i)].y},
                        {candidates[static_cast<std::size_t>(j)].x,
                         candidates[static_cast<std::size_t>(j)].y},
                        {candidates[static_cast<std::size_t>(k)].x,
                         candidates[static_cast<std::size_t>(k)].y}};
                    double tour = 1e30;
                    const std::array<std::array<int, 3>, 6> perms{{
                        {{0, 1, 2}},
                        {{0, 2, 1}},
                        {{1, 0, 2}},
                        {{1, 2, 0}},
                        {{2, 0, 1}},
                        {{2, 1, 0}},
                    }};
                    for (const auto& perm : perms) {
                        double length = 0.0;
                        double px = ownHomeX_;
                        double py = ownHomeY_;
                        for (int idx : perm) {
                            length += detail::distance(px, py, pts[idx][0],
                                                       pts[idx][1]);
                            px = pts[idx][0];
                            py = pts[idx][1];
                        }
                        if (length < tour) tour = length;
                    }
                    const double valueCost =
                        candidates[static_cast<std::size_t>(i)].valueCost +
                        candidates[static_cast<std::size_t>(j)].valueCost +
                        candidates[static_cast<std::size_t>(k)].valueCost;
                    const double centroidFrac = detail::forwardFraction(
                        cx, cy, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
                    double score = 0.90 * centroidDist + 0.65 * maxPair +
                                   0.55 * tour + valueCost +
                                   2600.0 * std::max(0.0, centroidFrac - 0.16);
                    score += 0.35 * (detail::enemyTowerDanger(view, cx, cy));
                    if (bestIds[0] < 0 || score < bestScore) {
                        bestScore = score;
                        bestIds = {{ids[0], ids[1], ids[2]}};
                    }
                }
            }
        }
        defensePlan_.clear();
        if (bestIds[0] >= 0) {
            std::array<int, 3> ordered = bestIds;
            auto homeDistance = [&](int id) {
                const cr011::PublicSite* site = detail::siteById(view, id);
                if (site == nullptr) return 1e18;
                return detail::distance(site->x, site->y, ownHomeX_,
                                        ownHomeY_);
            };
            std::sort(ordered.begin(), ordered.end(),
                      [&](int a, int b) {
                          const double ca = homeDistance(a);
                          const double cb = homeDistance(b);
                          if (ca != cb) return ca < cb;
                          return a < b;
                      });
            for (int id : ordered) defensePlan_.push_back(id);
        } else {
            // Deterministic fallback: closest three non-forward sites.
            std::vector<Candidate> fallback = candidates;
            std::sort(fallback.begin(), fallback.end(),
                      [&](const Candidate& a, const Candidate& b) {
                          const double da = detail::distance(
                              a.x, a.y, ownHomeX_, ownHomeY_);
                          const double db = detail::distance(
                              b.x, b.y, ownHomeX_, ownHomeY_);
                          if (da != db) return da < db;
                          return a.id < b.id;
                      });
            for (const auto& candidate : fallback) {
                if (candidate.frac <= 0.34) {
                    defensePlan_.push_back(candidate.id);
                    if (defensePlan_.size() >= 3U) break;
                }
            }
        }
        defensePlanReady_ = true;
    }

    void updateMemory(const cr011::PublicView& view) {
        int maxId = -1;
        for (const auto& site : view.sites) {
            if (site.id > maxId) maxId = site.id;
        }
        ensureSiteMemory(maxId);

        if (!initialized_) {
            const cr011::PublicUnit* own = detail::findQueen(view, 0);
            const cr011::PublicUnit* enemy = detail::findQueen(view, 1);
            if (own != nullptr && enemy != nullptr) {
                ownHomeX_ = own->x;
                ownHomeY_ = own->y;
                enemyHomeX_ = enemy->x;
                enemyHomeY_ = enemy->y;
                const double dx = enemyHomeX_ - ownHomeX_;
                const double dy = enemyHomeY_ - ownHomeY_;
                span_ = std::sqrt(dx * dx + dy * dy);
                if (span_ < 1.0) {
                    axisX_ = 1.0;
                    axisY_ = 0.0;
                    span_ = 1.0;
                } else {
                    axisX_ = dx / span_;
                    axisY_ = dy / span_;
                }
                initialized_ = true;
            }
        }
        if (initialized_ && !forwardRanked_ && !view.sites.empty() &&
            usesForwardReservation_) {
            rankForwardSites(view);
            forwardRanked_ = true;
        }
        if (initialized_ && !openingMinePlanReady_ && !view.sites.empty()) {
            planOpeningMines(view);
        }
        if (initialized_ && !defensePlanReady_ && !view.sites.empty()) {
            planDefenseSites(view);
        }
        if (initialized_ && !navReady_ && !view.sites.empty()) {
            buildNavGrid(view);
        }

        std::vector<unsigned char> currentOwnMine(
            static_cast<std::size_t>(std::max(0, maxId) + 1), 0);
        int knightBarracks = 0;
        for (const auto& site : view.sites) {
            if (site.id < 0) continue;
            const std::size_t index = static_cast<std::size_t>(site.id);
            if (index >= currentOwnMine.size()) continue;
            if (site.side == 0 && site.kind == 0) {
                currentOwnMine[index] = 1;
                if (site.gold >= 0) lastReserve_[index] = site.gold;
                if (site.cap >= 0) capMemory_[index] = site.cap;
                depleted_[index] = 0;
            } else if (site.side == -1 && site.kind == -1) {
                if (site.gold >= 0) {
                    goldMemory_[index] = site.gold;
                    depleted_[index] = site.gold == 0 ? 1 : 0;
                }
                if (site.cap >= 0) capMemory_[index] = site.cap;
            } else if (site.side != 0 && site.kind == 0 && site.gold >= 0) {
                goldMemory_[index] = site.gold;
                if (site.cap >= 0) capMemory_[index] = site.cap;
            }
            if (site.side == 0 && detail::isKnightBarracks(site)) {
                ++knightBarracks;
                hasK1_ = true;
                if (lastK1Site_ < 0) lastK1Site_ = site.id;
            }
            if (site.side == 0 && site.kind == 1) {
                hasAnyTower_ = true;
            }
        }
        if (knightBarracks >= 2) hasK2_ = true;

        for (std::size_t id = 0; id < wasOwnMine_.size(); ++id) {
            if (wasOwnMine_[id] != 0U && currentOwnMine[id] == 0U) {
                const int reserve = lastReserve_[id];
                depleted_[id] = reserve >= 0 && reserve > 16 ? 0 : 1;
            }
        }
        if (wasOwnMine_.size() < currentOwnMine.size()) {
            wasOwnMine_.resize(currentOwnMine.size(), 0);
        }
        wasOwnMine_ = currentOwnMine;
    }

    void collectOwnMines(const cr011::PublicView& view,
                         std::vector<OwnMine>& mines) const {
        mines.clear();
        for (const auto& site : view.sites) {
            if (site.side == 0 && site.kind == 0) {
                OwnMine mine;
                mine.id = site.id;
                mine.rate = site.value > 0 ? site.value : 0;
                mine.cap = site.cap >= 0 ? site.cap : mine.rate;
                mine.x = site.x;
                mine.y = site.y;
                mines.push_back(mine);
            }
        }
        std::sort(mines.begin(), mines.end(),
                  [](const OwnMine& a, const OwnMine& b) { return a.id < b.id; });
    }

    void collectOwnTowers(const cr011::PublicView& view,
                          std::vector<OwnTower>& towers) const {
        towers.clear();
        for (const auto& site : view.sites) {
            if (site.side == 0 && site.kind == 1) {
                OwnTower tower;
                tower.id = site.id;
                tower.hp = site.value;
                tower.range = detail::towerRange(site);
                tower.x = site.x;
                tower.y = site.y;
                tower.r = static_cast<double>(site.r);
                towers.push_back(tower);
            }
        }
        std::sort(towers.begin(), towers.end(),
                  [](const OwnTower& a, const OwnTower& b) {
                      return a.id < b.id;
                  });
    }

    int countOwnKnightBarracks(const cr011::PublicView& view) const {
        int count = 0;
        for (const auto& site : view.sites) {
            if (site.side == 0 && detail::isKnightBarracks(site)) ++count;
        }
        return count;
    }

    bool openingMinesComplete(const cr011::PublicView& view, int& minesOut,
                              int& incomeOut) const {
        std::vector<OwnMine> mines;
        collectOwnMines(view, mines);
        int income = 0;
        int sumCaps = 0;
        for (const auto& mine : mines) {
            income += mine.rate;
            sumCaps += mine.cap;
        }
        minesOut = static_cast<int>(mines.size());
        incomeOut = income;
        if (minesOut < 2 || minesOut > 3) return false;
        if (minesOut < 3 && sumCaps < 4) return false;
        const int goal = std::min(4, sumCaps);
        return income >= goal && income <= 6;
    }

    int chooseNewMineSite(const cr011::PublicView& view,
                          const std::vector<OwnMine>& mines) const {
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        const double qx = own != nullptr ? own->x : ownHomeX_;
        const double qy = own != nullptr ? own->y : ownHomeY_;
        int bestId = -1;
        double bestScore = -1e30;
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            if (isForwardReserved(site.id)) continue;
            const std::size_t id =
                static_cast<std::size_t>(std::max(0, site.id));
            if (id < depleted_.size() && depleted_[id] != 0U) continue;
            const int knownReserve = siteKnownReserve(view, site.id);
            if (knownReserve <= 0) continue;
            const int knownCap = siteKnownCap(view, site.id);
            double minMine = 0.0;
            if (!mines.empty()) {
                minMine = 1e9;
                for (const auto& mine : mines) {
                    minMine = std::min(
                        minMine,
                        detail::distance(site.x, site.y, mine.x, mine.y));
                }
            }
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            double score = -0.90 * detail::distance(site.x, site.y, qx, qy) -
                           0.35 * detail::distance(site.x, site.y, ownHomeX_,
                                                   ownHomeY_) -
                           0.10 * minMine -
                           2100.0 * std::max(0.0, frac - 0.18) -
                           4200.0 * std::max(0.0, frac - 0.32) +
                           0.30 * static_cast<double>(std::min(knownReserve, 250)) +
                           70.0 * static_cast<double>(knownCap);
            score -= detail::enemyTowerDanger(view, site.x, site.y);
            for (int planId : defensePlan_) {
                const cr011::PublicSite* planSite =
                    detail::siteById(view, planId);
                if (planSite == nullptr) continue;
                const double d =
                    detail::distance(site.x, site.y, planSite->x, planSite->y);
                if (d < 430.0) {
                    score += 160.0 * (1.0 - d / 430.0);
                }
            }
            if (isOpeningMinePlanned(site.id)) score += 2500.0;
            if (score > bestScore ||
                (score == bestScore && (bestId < 0 || site.id < bestId))) {
                bestScore = score;
                bestId = site.id;
            }
        }
        return bestId;
    }

    int chooseUpgradeMineSite(const cr011::PublicView& view,
                              int maxIncome) const {
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        const double qx = own != nullptr ? own->x : ownHomeX_;
        const double qy = own != nullptr ? own->y : ownHomeY_;
        std::vector<OwnMine> mines;
        collectOwnMines(view, mines);
        int income = 0;
        for (const auto& mine : mines) income += mine.rate;
        if (income >= maxIncome) return -1;
        int bestId = -1;
        double bestScore = -1e30;
        for (const auto& mine : mines) {
            if (mine.cap <= mine.rate) continue;
            const double score =
                -1.15 * detail::distance(mine.x, mine.y, qx, qy) +
                12.0 * static_cast<double>(mine.cap - mine.rate) -
                0.02 * static_cast<double>(mine.id);
            if (score > bestScore ||
                (score == bestScore && (bestId < 0 || mine.id < bestId))) {
                bestScore = score;
                bestId = mine.id;
            }
        }
        return bestId;
    }

    bool chooseMineProject(const cr011::PublicView& view, bool opening,
                           ProjectKind& kind, int& site) const {
        std::vector<OwnMine> mines;
        collectOwnMines(view, mines);
        const int count = static_cast<int>(mines.size());
        int income = 0;
        int sumCaps = 0;
        for (const auto& mine : mines) {
            income += mine.rate;
            sumCaps += mine.cap;
        }
        auto atUpgradableOwnMine = [&]() -> int {
            if (view.touched < 0) return -1;
            for (const auto& mine : mines) {
                if (mine.id == view.touched && mine.rate < mine.cap) {
                    return mine.id;
                }
            }
            return -1;
        };
        if (opening) {
            const int currentUpgrade = atUpgradableOwnMine();
            if (currentUpgrade >= 0 && (count < 2 || income < std::min(4, sumCaps))) {
                kind = ProjectKind::UpgradeMine;
                site = currentUpgrade;
                return true;
            }
            if (count < 2) {
                const int id = chooseNewMineSite(view, mines);
                if (id >= 0) {
                    kind = ProjectKind::BuildMine;
                    site = id;
                    return true;
                }
                return false;
            }
            if (count < 3 && sumCaps < 4) {
                const int id = chooseNewMineSite(view, mines);
                if (id >= 0) {
                    kind = ProjectKind::BuildMine;
                    site = id;
                    return true;
                }
                return false;
            }
            const int goal = std::min(4, sumCaps);
            if (income < goal) {
                const int id = chooseUpgradeMineSite(view, goal);
                if (id >= 0) {
                    kind = ProjectKind::UpgradeMine;
                    site = id;
                    return true;
                }
            }
            return false;
        }
        int targetIncome = 6;
        if (!firstTrainDone_) {
            targetIncome = (count < 3 && sumCaps < 6) ? 6 : 6;
            if (count >= 3) targetIncome = std::min(6, std::max(4, sumCaps));
        } else if (view.turn >= 85) {
            targetIncome = 12;
        } else if (view.turn >= 55) {
            targetIncome = 10;
        } else if (view.turn >= 28) {
            targetIncome = 8;
        }
        const int maxMines = firstTrainDone_ ? 6 : 3;
        if (income >= targetIncome && count >= 2) return false;
        const int currentUpgrade = atUpgradableOwnMine();
        if (currentUpgrade >= 0 && income < targetIncome) {
            kind = ProjectKind::UpgradeMine;
            site = currentUpgrade;
            return true;
        }
        if (count < 2) {
            const int id = chooseNewMineSite(view, mines);
            if (id >= 0) {
                kind = ProjectKind::BuildMine;
                site = id;
                return true;
            }
        }
        if (income < targetIncome) {
            const int upgradeId = chooseUpgradeMineSite(view, targetIncome);
            if (upgradeId >= 0) {
                kind = ProjectKind::UpgradeMine;
                site = upgradeId;
                return true;
            }
        }
        if (count < maxMines && income < targetIncome) {
            const int id = chooseNewMineSite(view, mines);
            if (id >= 0) {
                kind = ProjectKind::BuildMine;
                site = id;
                return true;
            }
        }
        return false;
    }

    int chooseTowerSite(const cr011::PublicView& view) const {
        for (int id : defensePlan_) {
            const cr011::PublicSite* site = detail::siteById(view, id);
            if (site != nullptr && detail::isNeutralEmpty(*site) &&
                detail::enemyTowerDanger(view, site->x, site->y) <= 0.0) {
                return id;
            }
        }
        for (int id : defensePlan_) {
            const cr011::PublicSite* site = detail::siteById(view, id);
            if (site != nullptr && detail::isNeutralEmpty(*site)) return id;
        }
        std::vector<OwnTower> towers;
        collectOwnTowers(view, towers);
        int bestId = -1;
        double bestScore = -1e30;
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            if (isForwardReserved(site.id)) continue;
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            double score =
                -detail::distance(site.x, site.y, ownHomeX_, ownHomeY_) -
                800.0 * std::max(0.0, frac - 0.26);
            if (!towers.empty()) {
                double nearest = 1e9;
                for (const auto& tower : towers) {
                    nearest = std::min(
                        nearest,
                        detail::distance(site.x, site.y, tower.x, tower.y));
                }
                score -= 1.4 * std::abs(nearest - 330.0);
                if (nearest > 560.0) score -= (nearest - 560.0) * 2.5;
            }
            score -= detail::enemyTowerDanger(view, site.x, site.y);
            if (score > bestScore ||
                (score == bestScore && (bestId < 0 || site.id < bestId))) {
                bestScore = score;
                bestId = site.id;
            }
        }
        return bestId;
    }

    int chooseRepairTower(const cr011::PublicView& view,
                          const std::vector<OwnTower>& towers,
                          int floorHp) const {
        (void)view;
        int bestId = -1;
        int lowestHp = 1000000;
        for (const auto& tower : towers) {
            if (tower.hp >= floorHp) continue;
            if (tower.hp < lowestHp ||
                (tower.hp == lowestHp && (bestId < 0 || tower.id < bestId))) {
                lowestHp = tower.hp;
                bestId = tower.id;
            }
        }
        return bestId;
    }

    int chooseKnightBarracksSite(const cr011::PublicView& view,
                                 bool wantSecond) const {
        std::vector<OwnMine> mines;
        collectOwnMines(view, mines);
        double mineMean = 0.0;
        if (!mines.empty()) {
            for (const auto& mine : mines) {
                mineMean += detail::forwardFraction(
                    mine.x, mine.y, ownHomeX_, ownHomeY_, axisX_, axisY_,
                    span_);
            }
            mineMean /= static_cast<double>(mines.size());
        }
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        const double qx = own != nullptr ? own->x : ownHomeX_;
        const double qy = own != nullptr ? own->y : ownHomeY_;

        if (wantSecond) {
            if (lastK2Site_ >= 0) {
                const cr011::PublicSite* old =
                    detail::siteById(view, lastK2Site_);
                if (old != nullptr && detail::isNeutralEmpty(*old) &&
                    detail::enemyTowerDanger(view, old->x, old->y) <= 0.0) {
                    return old->id;
                }
            }
            std::vector<OwnTower> towersHere;
            collectOwnTowers(view, towersHere);
            int bestId = -1;
            double bestScore = -1e30;
            for (const auto& site : view.sites) {
                if (!detail::isNeutralEmpty(site)) continue;
                if (site.id == lastK1Site_) continue;
                if (defensePlan_.size() >= 2U &&
                    (site.id == defensePlan_[0] ||
                     site.id == defensePlan_[1])) {
                    continue;
                }
                double nearestTower = 1e9;
                for (const auto& tower : towersHere) {
                    nearestTower = std::min(
                        nearestTower,
                        detail::distance(site.x, site.y, tower.x, tower.y));
                }
                for (int planId : defensePlan_) {
                    const cr011::PublicSite* ps =
                        detail::siteById(view, planId);
                    if (ps != nullptr && detail::isNeutralEmpty(*ps)) {
                        nearestTower = std::min(
                            nearestTower,
                            detail::distance(site.x, site.y, ps->x, ps->y));
                    }
                }
                if (nearestTower > 1e8) nearestTower = 0.0;
                double score =
                    -0.9 * detail::distance(site.x, site.y, qx, qy) -
                    1.0 * detail::distance(site.x, site.y, ownHomeX_,
                                           ownHomeY_) -
                    0.7 * nearestTower -
                    detail::enemyTowerDanger(view, site.x, site.y);
                const double frac = detail::forwardFraction(
                    site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_,
                    span_);
                if (frac > 0.34) score -= (frac - 0.34) * 3000.0;
                if (score > bestScore ||
                    (score == bestScore && (bestId < 0 || site.id < bestId))) {
                    bestScore = score;
                    bestId = site.id;
                }
            }
            if (bestId >= 0) return bestId;
        } else if (lastK1Site_ >= 0) {
            const cr011::PublicSite* old =
                detail::siteById(view, lastK1Site_);
            if (old != nullptr && detail::isNeutralEmpty(*old) &&
                detail::enemyTowerDanger(view, old->x, old->y) <= 0.0) {
                return old->id;
            }
        }

        const double minForward = mineMean + 0.06;
        const double targetX = ownHomeX_ + axisX_ * span_ * 0.24;
        const double targetY = ownHomeY_ + axisY_ * span_ * 0.24;
        int bestId = -1;
        double bestScore = -1e30;
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            if (wantSecond && site.id == lastK1Site_) continue;
            if (defensePlan_.size() >= 2U &&
                (site.id == defensePlan_[0] ||
                 site.id == defensePlan_[1])) {
                continue;
            }
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            double score =
                -0.90 * detail::distance(site.x, site.y, targetX, targetY) -
                0.70 * detail::distance(site.x, site.y, ownHomeX_, ownHomeY_) -
                0.45 * detail::distance(site.x, site.y, qx, qy) -
                detail::enemyTowerDanger(view, site.x, site.y);
            if (frac < minForward) score -= (minForward - frac) * 7500.0;
            if (frac > 0.32) score -= (frac - 0.32) * 3000.0;
            if (isDefenseReserved(site.id)) score -= 120.0;
            if (score > bestScore ||
                (score == bestScore && (bestId < 0 || site.id < bestId))) {
                bestScore = score;
                bestId = site.id;
            }
        }
        return bestId;
    }

    bool projectStillValid(const cr011::PublicView& view) const {
        if (projectKind_ == ProjectKind::None || projectSite_ < 0) return false;
        const cr011::PublicSite* site = detail::siteById(view, projectSite_);
        if (site == nullptr) return false;
        switch (projectKind_) {
            case ProjectKind::BuildMine:
            case ProjectKind::BuildKnightBarracks:
            case ProjectKind::BuildTower:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::UpgradeMine:
                return site->side == 0 && site->kind == 0 && site->value >= 0 &&
                       site->cap >= 0 && site->value < site->cap;
            case ProjectKind::RepairTower:
                return site->side == 0 && site->kind == 1 && site->value < 800;
            case ProjectKind::None:
                break;
        }
        return false;
    }

    bool buildLegal(const cr011::PublicView& view, ProjectKind kind,
                    int siteId) const {
        if (view.touched != siteId) return false;
        const cr011::PublicSite* site = detail::siteById(view, siteId);
        if (site == nullptr) return false;
        switch (kind) {
            case ProjectKind::BuildMine:
            case ProjectKind::BuildKnightBarracks:
            case ProjectKind::BuildTower:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::UpgradeMine:
                return site->side == 0 && site->kind == 0 && site->cap >= 0 &&
                       site->value >= 0 && site->value < site->cap;
            case ProjectKind::RepairTower:
                return site->side == 0 && site->kind == 1 && site->value < 800;
            case ProjectKind::None:
                return false;
        }
        return false;
    }

    cr011::QueenAction buildActionFor(ProjectKind kind, int siteId) const {
        switch (kind) {
            case ProjectKind::BuildMine:
            case ProjectKind::UpgradeMine:
                return cr011::QueenAction::build_at(
                    siteId, cr011::BuildKind::Mine);
            case ProjectKind::BuildKnightBarracks:
                return cr011::QueenAction::build_at(
                    siteId, cr011::BuildKind::BarracksKnight);
            case ProjectKind::BuildTower:
            case ProjectKind::RepairTower:
                return cr011::QueenAction::build_at(
                    siteId, cr011::BuildKind::Tower);
            case ProjectKind::None:
                break;
        }
        return cr011::QueenAction::wait();
    }

    static double nearestEnemyKnight(const cr011::PublicView& view, double qx,
                                     double qy) {
        double nearest = 1e9;
        for (const auto& unit : view.units) {
            if (unit.side != 1 || unit.type != 0) continue;
            nearest = std::min(
                nearest, detail::distance(qx, qy, unit.x, unit.y));
        }
        return nearest;
    }

    static bool underEnemyTowerFire(const cr011::PublicView& view, double qx,
                                    double qy) {
        for (const auto& site : view.sites) {
            if (site.side != 1 || site.kind != 1) continue;
            const int range = detail::towerRange(site);
            if (range <= 0) continue;
            if (detail::distance(qx, qy, site.x, site.y) <
                static_cast<double>(range)) {
                return true;
            }
        }
        return false;
    }

    bool emergencyTowerEligible(const cr011::PublicView& view, int siteId,
                                double qx, double qy) const {
        if (siteId < 0 || view.touched != siteId) return false;
        const cr011::PublicSite* site = detail::siteById(view, siteId);
        if (site == nullptr || !detail::isNeutralEmpty(*site)) return false;
        const double frac = detail::forwardFraction(
            site->x, site->y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
        if (frac > 0.32) return false;
        if (detail::distance(site->x, site->y, ownHomeX_, ownHomeY_) > 560.0) {
            return false;
        }
        if (detail::enemyTowerDanger(view, site->x, site->y) > 0.0) return false;
        int towerCount = 0;
        std::vector<OwnTower> towers;
        collectOwnTowers(view, towers);
        towerCount = static_cast<int>(towers.size());
        if (towerCount >= 3 && !isDefenseReserved(siteId)) return false;
        (void)qx;
        (void)qy;
        return true;
    }

    void chooseNewProject(const cr011::PublicView& view, bool wantSecondBarracks) {
        projectKind_ = ProjectKind::None;
        projectSite_ = -1;
        projectIsSecond_ = false;
        std::vector<OwnMine> mines;
        std::vector<OwnTower> towers;
        collectOwnMines(view, mines);
        collectOwnTowers(view, towers);
        int mineCount = 0;
        int income = 0;
        const bool openingDone = openingMinesComplete(view, mineCount, income);
        const int kbarCount = countOwnKnightBarracks(view);
        const int repairFloor = usesForwardReservation_ ? 550 : 600;

        if (towers.empty() && view.touched >= 0 &&
            isDefenseReserved(view.touched)) {
            const cr011::PublicSite* touched =
                detail::siteById(view, view.touched);
            if (touched != nullptr && detail::isNeutralEmpty(*touched) &&
                detail::enemyTowerDanger(view, touched->x, touched->y) <= 0.0) {
                projectKind_ = ProjectKind::BuildTower;
                projectSite_ = touched->id;
                return;
            }
        }

        if (usesForwardReservation_) {
            const int critical = chooseRepairTower(view, towers, 450);
            if (critical >= 0) {
                projectKind_ = ProjectKind::RepairTower;
                projectSite_ = critical;
                return;
            }
        }
        if (!openingDone) {
            if (firstTrainDone_) {
                const int critical = chooseRepairTower(view, towers, 450);
                if (critical >= 0) {
                    projectKind_ = ProjectKind::RepairTower;
                    projectSite_ = critical;
                    return;
                }
            }
            ProjectKind kind = ProjectKind::None;
            int site = -1;
            if (chooseMineProject(view, true, kind, site)) {
                projectKind_ = kind;
                projectSite_ = site;
            }
            return;
        }

        if (kbarCount == 0) {
            const int site = chooseKnightBarracksSite(view, false);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildKnightBarracks;
                projectSite_ = site;
                projectIsSecond_ = false;
            }
            return;
        }

        bool enemyMilitary = false;
        for (const auto& site : view.sites) {
            if (site.side == 1 && (site.kind == 1 || site.kind == 2)) {
                enemyMilitary = true;
                break;
            }
        }
        if (usesForwardReservation_ && wantSecondBarracks && kbarCount < 2 &&
            !enemyMilitary) {
            const int site = chooseKnightBarracksSite(view, true);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildKnightBarracks;
                projectSite_ = site;
                projectIsSecond_ = true;
                return;
            }
        }

        if (towers.empty()) {
            const int site = chooseTowerSite(view);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildTower;
                projectSite_ = site;
            }
            return;
        }

        if (towers.size() < 2U) {
            const int site = chooseTowerSite(view);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildTower;
                projectSite_ = site;
            }
            return;
        }


        {
            const int repairSite = chooseRepairTower(view, towers, repairFloor);
            if (repairSite >= 0) {
                projectKind_ = ProjectKind::RepairTower;
                projectSite_ = repairSite;
                return;
            }
        }

        if (towers.size() < 3U) {
            const int site = chooseTowerSite(view);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildTower;
                projectSite_ = site;
            }
            return;
        }

        if (usesForwardReservation_ && wantSecondBarracks && kbarCount < 2) {
            const int site = chooseKnightBarracksSite(view, true);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildKnightBarracks;
                projectSite_ = site;
                projectIsSecond_ = true;
                return;
            }
        }

        {
            const int repairSite = chooseRepairTower(view, towers, repairFloor);
            if (repairSite >= 0) {
                projectKind_ = ProjectKind::RepairTower;
                projectSite_ = repairSite;
                return;
            }
        }

        {
            ProjectKind kind = ProjectKind::None;
            int site = -1;
            if (chooseMineProject(view, false, kind, site)) {
                projectKind_ = kind;
                projectSite_ = site;
            }
        }
    }

    std::array<double, 2> towerCentroid(
        const std::vector<OwnTower>& towers) const {
        if (towers.empty()) return {{ownHomeX_, ownHomeY_}};
        double cx = 0.0;
        double cy = 0.0;
        for (const auto& tower : towers) {
            cx += tower.x;
            cy += tower.y;
        }
        const double n = static_cast<double>(towers.size());
        return {{cx / n, cy / n}};
    }

    static constexpr int kNavCols = 96;
    static constexpr int kNavRows = 50;
    static constexpr double kNavCell = 20.0;

    void buildNavGrid(const cr011::PublicView& view) {
        navBlocked_.assign(static_cast<std::size_t>(kNavCols * kNavRows), 0);
        for (int cy = 0; cy < kNavRows; ++cy) {
            for (int cx = 0; cx < kNavCols; ++cx) {
                const double px = kNavCell * (static_cast<double>(cx) + 0.5);
                const double py = kNavCell * (static_cast<double>(cy) + 0.5);
                bool blocked = (px < 31.0 || px > 1889.0 || py < 31.0 ||
                                py > 969.0);
                if (!blocked) {
                    for (const auto& site : view.sites) {
                        if (detail::distance(px, py, site.x, site.y) <
                            static_cast<double>(site.r) + 29.5) {
                            blocked = true;
                            break;
                        }
                    }
                }
                navBlocked_[static_cast<std::size_t>(cy * kNavCols + cx)] =
                    blocked ? 1U : 0U;
            }
        }
        navReady_ = true;
    }

    bool navFree(int cx, int cy) const {
        if (cx < 0 || cy < 0 || cx >= kNavCols || cy >= kNavRows) return false;
        return navBlocked_[static_cast<std::size_t>(cy * kNavCols + cx)] == 0U;
    }

    int nearestFreeCell(double x, double y, int& outCx, int& outCy) const {
        const int baseX = std::max(0, std::min(kNavCols - 1,
            static_cast<int>(std::floor(x / kNavCell))));
        const int baseY = std::max(0, std::min(kNavRows - 1,
            static_cast<int>(std::floor(y / kNavCell))));
        if (navFree(baseX, baseY)) {
            outCx = baseX;
            outCy = baseY;
            return 0;
        }
        for (int ring = 1; ring <= 10; ++ring) {
            int bestCx = -1;
            int bestCy = -1;
            double bestDist = 1e30;
            for (int dy = -ring; dy <= ring; ++dy) {
                for (int dx = -ring; dx <= ring; ++dx) {
                    if (std::max(std::abs(dx), std::abs(dy)) != ring) continue;
                    const int cx = baseX + dx;
                    const int cy = baseY + dy;
                    if (!navFree(cx, cy)) continue;
                    const double px = kNavCell * (static_cast<double>(cx) + 0.5);
                    const double py = kNavCell * (static_cast<double>(cy) + 0.5);
                    const double d = (px - x) * (px - x) + (py - y) * (py - y);
                    if (d < bestDist || (d == bestDist &&
                        (bestCx < 0 || cx < bestCx ||
                         (cx == bestCx && cy < bestCy)))) {
                        bestDist = d;
                        bestCx = cx;
                        bestCy = cy;
                    }
                }
            }
            if (bestCx >= 0) {
                outCx = bestCx;
                outCy = bestCy;
                return ring;
            }
        }
        outCx = -1;
        outCy = -1;
        return -1;
    }

    cr011::QueenAction navigateToward(const cr011::PublicView& view,
                                      double qx, double qy, double tx,
                                      double ty, int targetSiteId) const {
        if (detail::segmentClearForQueen(view, qx, qy, tx, ty, targetSiteId,
                                         targetSiteId)) {
            return detail::moveTowardPoint(qx, qy, tx, ty);
        }
        if (!navReady_) {
            return detail::steerToward(view, qx, qy, tx, ty, targetSiteId);
        }
        int sx = -1;
        int sy = -1;
        if (nearestFreeCell(qx, qy, sx, sy) < 0) {
            return detail::steerToward(view, qx, qy, tx, ty, targetSiteId);
        }
        double targetRadius = 0.0;
        if (targetSiteId >= 0) {
            const cr011::PublicSite* site =
                detail::siteById(view, targetSiteId);
            if (site != nullptr) targetRadius = static_cast<double>(site->r);
        }
        // Choose a free entry cell adjacent to the target and visible from it.
        int gx = -1;
        int gy = -1;
        double bestEntry = 1e30;
        const int gc0 = std::max(0, std::min(kNavCols - 1,
            static_cast<int>(std::floor(tx / kNavCell))));
        const int gr0 = std::max(0, std::min(kNavRows - 1,
            static_cast<int>(std::floor(ty / kNavCell))));
        const int searchRings = static_cast<int>((targetRadius + 120.0) /
                                                 kNavCell) + 2;
        for (int dy = -searchRings; dy <= searchRings; ++dy) {
            for (int dx = -searchRings; dx <= searchRings; ++dx) {
                const int cx = gc0 + dx;
                const int cy = gr0 + dy;
                if (!navFree(cx, cy)) continue;
                const double px = kNavCell * (static_cast<double>(cx) + 0.5);
                const double py = kNavCell * (static_cast<double>(cy) + 0.5);
                const double d = detail::distance(px, py, tx, ty);
                if (d > targetRadius + 30.0 + 78.0) continue;
                if (!detail::segmentClearForQueen(view, px, py, tx, ty,
                                                  targetSiteId,
                                                  targetSiteId)) {
                    continue;
                }
                if (d < bestEntry ||
                    (d == bestEntry && (gx < 0 || cy < gy ||
                                        (cy == gy && cx < gx)))) {
                    bestEntry = d;
                    gx = cx;
                    gy = cy;
                }
            }
        }
        if (gx < 0) {
            if (nearestFreeCell(tx, ty, gx, gy) < 0) {
                return detail::steerToward(view, qx, qy, tx, ty, targetSiteId);
            }
        }
        if (sx == gx && sy == gy) {
            return detail::moveTowardPoint(qx, qy, tx, ty);
        }
        const int total = kNavCols * kNavRows;
        const double inf = 1e30;
        std::vector<double> gScore(static_cast<std::size_t>(total), inf);
        std::vector<int> parent(static_cast<std::size_t>(total), -1);
        struct HeapNode {
            double f = 0.0;
            int idx = -1;
        };
        std::vector<HeapNode> heap;
        auto heapPush = [&](const HeapNode& node) {
            heap.push_back(node);
            std::size_t i = heap.size() - 1U;
            while (i > 0U) {
                const std::size_t p = (i - 1U) / 2U;
                if (heap[p].f < heap[i].f ||
                    (heap[p].f == heap[i].f && heap[p].idx <= heap[i].idx)) {
                    break;
                }
                std::swap(heap[p], heap[i]);
                i = p;
            }
        };
        auto heapPop = [&]() {
            HeapNode top = heap[0];
            heap[0] = heap.back();
            heap.pop_back();
            std::size_t i = 0U;
            while (true) {
                const std::size_t l = 2U * i + 1U;
                const std::size_t r = l + 1U;
                std::size_t best = i;
                auto lessNode = [&](std::size_t a, std::size_t b) {
                    return heap[a].f < heap[b].f ||
                           (heap[a].f == heap[b].f &&
                            heap[a].idx < heap[b].idx);
                };
                if (l < heap.size() && lessNode(l, best)) best = l;
                if (r < heap.size() && lessNode(r, best)) best = r;
                if (best == i) break;
                std::swap(heap[i], heap[best]);
                i = best;
            }
            return top;
        };
        auto cellCenter = [&](int idx, double& px, double& py) {
            const int cx = idx % kNavCols;
            const int cy = idx / kNavCols;
            px = kNavCell * (static_cast<double>(cx) + 0.5);
            py = kNavCell * (static_cast<double>(cy) + 0.5);
        };
        auto heuristic = [&](int idx) {
            double px = 0.0;
            double py = 0.0;
            cellCenter(idx, px, py);
            const double gpx = kNavCell * (static_cast<double>(gx) + 0.5);
            const double gpy = kNavCell * (static_cast<double>(gy) + 0.5);
            const double adx = std::abs(px - gpx);
            const double ady = std::abs(py - gpy);
            const double diag = std::min(adx, ady);
            return (adx + ady) + (1.41421356 - 2.0) * diag;
        };
        const int startIdx = sy * kNavCols + sx;
        const int goalIdx = gy * kNavCols + gx;
        gScore[static_cast<std::size_t>(startIdx)] = 0.0;
        heapPush({heuristic(startIdx), startIdx});
        const int dirs[8][2] = {{1, 0},  {-1, 0}, {0, 1},  {0, -1},
                                {1, 1},  {1, -1}, {-1, 1}, {-1, -1}};
        bool found = false;
        while (!heap.empty()) {
            const HeapNode top = heapPop();
            const int cur = top.idx;
            const int cx = cur % kNavCols;
            const int cy = cur / kNavCols;
            const double curG = gScore[static_cast<std::size_t>(cur)];
            double hpx = 0.0;
            double hpy = 0.0;
            cellCenter(cur, hpx, hpy);
            if (top.f > curG + heuristic(cur) + 1e-6) continue;
            if (cur == goalIdx) {
                found = true;
                break;
            }
            for (int d = 0; d < 8; ++d) {
                const int nx = cx + dirs[d][0];
                const int ny = cy + dirs[d][1];
                if (!navFree(nx, ny)) continue;
                if (dirs[d][0] != 0 && dirs[d][1] != 0) {
                    if (!navFree(cx + dirs[d][0], cy) ||
                        !navFree(cx, cy + dirs[d][1])) {
                        continue;
                    }
                }
                const int nidx = ny * kNavCols + nx;
                const double step = (dirs[d][0] != 0 && dirs[d][1] != 0)
                                        ? 1.41421356 * kNavCell
                                        : kNavCell;
                const double ng = curG + step;
                if (ng + 1e-9 < gScore[static_cast<std::size_t>(nidx)]) {
                    gScore[static_cast<std::size_t>(nidx)] = ng;
                    parent[static_cast<std::size_t>(nidx)] = cur;
                    heapPush({ng + heuristic(nidx), nidx});
                }
            }
        }
        if (!found) {
            return detail::steerToward(view, qx, qy, tx, ty, targetSiteId);
        }
        std::vector<int> path;
        for (int idx = goalIdx; idx >= 0; idx = parent[static_cast<std::size_t>(idx)]) {
            path.push_back(idx);
            if (idx == startIdx) break;
        }
        std::reverse(path.begin(), path.end());
        if (path.size() < 2U) {
            return detail::moveTowardPoint(qx, qy, tx, ty);
        }
        // String-pull along the grid path: aim for the farthest path cell
        // directly visible from the current queen position.
        std::size_t nextIndex = 1U;
        for (std::size_t idx = path.size() - 1U; idx >= 1U; --idx) {
            double cx = 0.0;
            double cy = 0.0;
            cellCenter(path[idx], cx, cy);
            if (detail::segmentClearForQueen(view, qx, qy, cx, cy,
                                             targetSiteId, targetSiteId)) {
                nextIndex = idx;
                break;
            }
            if (idx == 1U) break;
        }
        double wpx = 0.0;
        double wpy = 0.0;
        cellCenter(path[nextIndex], wpx, wpy);
        return detail::moveTowardPoint(qx, qy, wpx, wpy);
    }

    bool initialized_ = false;
    bool hasK1_ = false;
    bool hasK2_ = false;
    bool hasAnyTower_ = false;
    bool defensePlanReady_ = false;
    bool openingMinePlanReady_ = false;
    bool forwardRanked_ = false;
    int lastK1Site_ = -1;
    int lastK2Site_ = -1;
    bool firstTrainDone_ = false;
    bool secondTrainDone_ = false;
    int firstTrainTurn_ = -1;
    double ownHomeX_ = 200.0;
    double ownHomeY_ = 200.0;
    double enemyHomeX_ = 1720.0;
    double enemyHomeY_ = 800.0;
    double axisX_ = 0.926;
    double axisY_ = 0.378;
    double span_ = 1640.0;
    std::vector<int> capMemory_;
    std::vector<int> goldMemory_;
    std::vector<int> lastReserve_;
    std::vector<unsigned char> wasOwnMine_;
    std::vector<unsigned char> depleted_;
    std::vector<int> defensePlan_;
    std::vector<int> openingMinePlan_;
    std::vector<int> forwardRank_;
    std::vector<unsigned char> navBlocked_;
    bool navReady_ = false;
    ProjectKind projectKind_ = ProjectKind::None;
    int projectSite_ = -1;
    bool projectIsSecond_ = false;
};

// ---------------------------------------------------------------------------
// EconomicDoublePunch
//
// Archetype: 2-3 back-side mines upgraded in place to income 4-6, a 5-turn
// opening double-punch from a single forward-leaning Knight barracks, 2-3
// durable connected home towers, and an orbital tangent-chain 4-5 turn
// tactical rollout triggered at nearest enemy Knight < 410. Midgame income
// scales to 8-12 with rapid in-place raid recovery.
// ---------------------------------------------------------------------------
class EconomicDoublePunch final : public EconomicBase {
public:
    cr011::Decision play(const cr011::PublicView& view) override {
        updateMemory(view);
        cr011::Decision decision;
        decision.train = planTraining(view);
        decision.queen = planQueenAction(view);
        if (!decision.train.sites.empty()) {
            if (!firstTrainDone_) {
                firstTrainDone_ = true;
                firstTrainTurn_ = view.turn;
            } else if (!secondTrainDone_) {
                secondTrainDone_ = true;
            }
        }
        return decision;
    }

private:
    detail::EvasionChoice planOrbitalDefense(
        const cr011::PublicView& view, double qx, double qy,
        const detail::DefenseInit& init) const {
        constexpr int kHorizon = 5;
        detail::EvasionChoice best;

        auto evaluateChain =
            [&](auto&& chainFn) {
                detail::DefenseState state =
                    detail::makeDefenseState(init);
                double score = 0.0;
                detail::SimAction firstAction;
                bool projectBonusGiven = false;
                for (int step = 0; step < kHorizon; ++step) {
                    const detail::SimAction action = chainFn(state, step);
                    if (step == 0) firstAction = action;
                    int damageAdded = 0;
                    int destroyedAdded = 0;
                    const int damageBefore = state.damage;
                    const int destroyedBefore = state.destroyed;
                    detail::simulateDefenseStep(state, init, action,
                                                damageAdded, destroyedAdded);
                    if (action.buildProject && !projectBonusGiven) {
                        score += 2500.0;
                        projectBonusGiven = true;
                    }
                    score += detail::scoreDefenseTurn(
                        state, init, state.damage - damageBefore,
                        state.destroyed - destroyedBefore);
                    if (step == kHorizon - 1) {
                        score += detail::scoreDefenseEnd(state);
                    }
                }
                if (!best.valid || score > best.score) {
                    best.valid = true;
                    best.score = score;
                    best.action = firstAction;
                }
            };

        std::vector<OwnTower> towers;
        collectOwnTowers(view, towers);
        const auto centroid = towerCentroid(towers);

        // Orbital tangent chains around every tower and the cluster centroid.
        struct Anchor {
            double x = 0.0;
            double y = 0.0;
        };
        std::vector<Anchor> anchors;
        for (const auto& tower : towers) {
            anchors.push_back({tower.x, tower.y});
        }
        anchors.push_back({centroid[0], centroid[1]});
        anchors.push_back({ownHomeX_, ownHomeY_});
        for (const auto& anchor : anchors) {
            for (double sign : {1.0, -1.0}) {
                evaluateChain([&](const detail::DefenseState& state, int step) {
                    (void)step;
                    detail::SimAction action;
                    double rx = state.qx - anchor.x;
                    double ry = state.qy - anchor.y;
                    double radius = std::sqrt(rx * rx + ry * ry);
                    if (radius < 70.0) {
                        const double angle =
                            std::atan2(ry, rx) + sign * 0.9;
                        const double targetRadius = 150.0;
                        action.kind = detail::SimActionKind::Move;
                        action.tx = anchor.x + targetRadius * std::cos(angle);
                        action.ty = anchor.y + targetRadius * std::sin(angle);
                        return action;
                    }
                    const double baseAngle = std::atan2(ry, rx);
                    const double stepAngle =
                        sign * std::min(1.25, 60.0 / std::max(radius, 80.0));
                    const double targetAngle = baseAngle + stepAngle;
                    action.kind = detail::SimActionKind::Move;
                    action.tx = anchor.x + radius * std::cos(targetAngle);
                    action.ty = anchor.y + radius * std::sin(targetAngle);
                    return action;
                });
            }
        }

        // Direct escape chains away from the nearest Knight (and flanks).
        for (double flank : {0.0, 0.55, -0.55}) {
            evaluateChain([&](const detail::DefenseState& state, int step) {
                (void)step;
                detail::SimAction action;
                double nearestX = init.enemyHomeX;
                double nearestY = init.enemyHomeY;
                double nearest = 1e9;
                for (const auto& knight : state.knights) {
                    const double d =
                        detail::distance(state.qx, state.qy, knight.x,
                                         knight.y);
                    if (d < nearest) {
                        nearest = d;
                        nearestX = knight.x;
                        nearestY = knight.y;
                    }
                }
                double vx = state.qx - nearestX;
                double vy = state.qy - nearestY;
                double len = std::sqrt(vx * vx + vy * vy);
                if (len < 1e-6) {
                    vx = -init.axisX;
                    vy = -init.axisY;
                    len = 1.0;
                }
                vx /= len;
                vy /= len;
                const double c = std::cos(flank);
                const double s = std::sin(flank);
                const double ux = vx * c - vy * s;
                const double uy = vx * s + vy * c;
                action.kind = detail::SimActionKind::Move;
                action.tx = state.qx + ux * 60.0;
                action.ty = state.qy + uy * 60.0;
                return action;
            });
        }

        // Seek a tower / centroid, repairing in place on contact.
        for (std::size_t blob = 0; blob < towers.size() + 1U; ++blob) {
            const bool isCentroid = blob == towers.size();
            const double tx = isCentroid ? centroid[0] : towers[blob].x;
            const double ty = isCentroid ? centroid[1] : towers[blob].y;
            const int towerId = isCentroid ? -1 : towers[blob].id;
            evaluateChain([&](const detail::DefenseState& state, int step) {
                (void)step;
                detail::SimAction action;
                if (towerId >= 0) {
                    for (const auto& tower : state.towers) {
                        if (tower.id != towerId || tower.hp <= 0) continue;
                        if (detail::distance(state.qx, state.qy, tower.x,
                                             tower.y) <= tower.r + 35.0 &&
                            tower.hp < 700) {
                            action.kind = detail::SimActionKind::Repair;
                            action.towerId = tower.id;
                            return action;
                        }
                    }
                }
                if (detail::distance(state.qx, state.qy, tx, ty) < 25.0) {
                    action.kind = detail::SimActionKind::Wait;
                    return action;
                }
                action.kind = detail::SimActionKind::Move;
                action.tx = tx;
                action.ty = ty;
                return action;
            });
        }

        // Repair-on-touch then orbit/flee chains.
        if (view.touched >= 0) {
            const cr011::PublicSite* touched =
                detail::siteById(view, view.touched);
            if (touched != nullptr && touched->side == 0 && touched->kind == 1 &&
                touched->value < 700) {
                for (double sign : {1.0, -1.0}) {
                    const int towerId = touched->id;
                    const double ax = touched->x;
                    const double ay = touched->y;
                    evaluateChain([&](const detail::DefenseState& state,
                                      int step) {
                        detail::SimAction action;
                        bool touchingTower = false;
                        for (const auto& tower : state.towers) {
                            if (tower.id == towerId && tower.hp > 0 &&
                                detail::distance(state.qx, state.qy, tower.x,
                                                 tower.y) <= tower.r + 35.0) {
                                touchingTower = true;
                                break;
                            }
                        }
                        if (step == 0 && touchingTower) {
                            action.kind = detail::SimActionKind::Repair;
                            action.towerId = towerId;
                            return action;
                        }
                        if (touchingTower && step < 2) {
                            for (const auto& tower : state.towers) {
                                if (tower.id == towerId && tower.hp < 640) {
                                    action.kind = detail::SimActionKind::Repair;
                                    action.towerId = towerId;
                                    return action;
                                }
                            }
                        }
                        double rx = state.qx - ax;
                        double ry = state.qy - ay;
                        const double radius =
                            std::max(90.0, std::sqrt(rx * rx + ry * ry));
                        const double baseAngle = std::atan2(ry, rx);
                        const double angle =
                            baseAngle + sign * std::min(1.25, 60.0 / radius);
                        action.kind = detail::SimActionKind::Move;
                        action.tx = ax + radius * std::cos(angle);
                        action.ty = ay + radius * std::sin(angle);
                        return action;
                    });
                }
            }
        }

        // Emergency tower-on-touch fallback if a neutral site is touched.
        if (view.touched >= 0 &&
            emergencyTowerEligible(view, view.touched, qx, qy)) {
            const cr011::PublicSite* site =
                detail::siteById(view, view.touched);
            if (site != nullptr) {
                const detail::SimAction emergency = [&]() {
                    detail::SimAction a;
                    a.kind = detail::SimActionKind::Emergency;
                    a.siteId = site->id;
                    a.sx = site->x;
                    a.sy = site->y;
                    a.sr = static_cast<double>(site->r);
                    return a;
                }();
                for (double sign : {1.0, -1.0}) {
                    evaluateChain([&](const detail::DefenseState& state,
                                      int step) {
                        if (step == 0) return emergency;
                        detail::SimAction action;
                        double rx = state.qx - site->x;
                        double ry = state.qy - site->y;
                        const double radius =
                            std::max(100.0, std::sqrt(rx * rx + ry * ry));
                        const double baseAngle = std::atan2(ry, rx);
                        const double angle =
                            baseAngle + sign * std::min(1.25, 60.0 / radius);
                        action.kind = detail::SimActionKind::Move;
                        action.tx = site->x + radius * std::cos(angle);
                        action.ty = site->y + radius * std::sin(angle);
                        return action;
                    });
                }
            }
        }

        // Project-continuation chain: reach the current build site and finish
        // the in-place project when the rollout predicts it is safe.
        if (projectKind_ != ProjectKind::None && projectSite_ >= 0) {
            const cr011::PublicSite* psite =
                detail::siteById(view, projectSite_);
            if (psite != nullptr) {
                const ProjectKind pk = projectKind_;
                const int pid = projectSite_;
                const double px = psite->x;
                const double py = psite->y;
                const double pr = static_cast<double>(psite->r);
                bool projectBuilt = false;
                evaluateChain([&](const detail::DefenseState& state, int step) {
                    (void)step;
                    detail::SimAction action;
                    if (projectBuilt) {
                        action.kind = detail::SimActionKind::Wait;
                        return action;
                    }
                    if (detail::distance(state.qx, state.qy, px, py) <=
                        pr + 35.0) {
                        projectBuilt = true;
                        action.buildProject = true;
                        if (pk == ProjectKind::BuildTower) {
                            action.kind = detail::SimActionKind::Emergency;
                            action.siteId = pid;
                            action.sx = px;
                            action.sy = py;
                            action.sr = pr;
                        } else if (pk == ProjectKind::RepairTower) {
                            action.kind = detail::SimActionKind::Repair;
                            action.towerId = pid;
                        } else {
                            action.kind = detail::SimActionKind::Wait;
                        }
                        return action;
                    }
                    action.kind = detail::SimActionKind::Move;
                    action.tx = px;
                    action.ty = py;
                    return action;
                });
            }
        }

        // Short hold chain (stationary; ties go to safety/cover).
        evaluateChain([&](const detail::DefenseState& state, int step) {
            (void)state;
            (void)step;
            detail::SimAction action;
            action.kind = detail::SimActionKind::Wait;
            return action;
        });

        return best;
    }

    cr011::QueenAction emitProjectAction(const cr011::PublicView& view,
                                         ProjectKind kind, int siteId) {
        const cr011::QueenAction action = buildActionFor(kind, siteId);
        if (kind == ProjectKind::BuildKnightBarracks) {
            if (projectIsSecond_) {
                lastK2Site_ = siteId;
            } else {
                lastK1Site_ = siteId;
            }
        }
        projectKind_ = ProjectKind::None;
        projectSite_ = -1;
        projectIsSecond_ = false;
        (void)view;
        return action;
    }

    cr011::QueenAction planQueenAction(const cr011::PublicView& view) {
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        if (own == nullptr) return cr011::QueenAction::wait();
        const double qx = own->x;
        const double qy = own->y;

        const double nearestKnight = nearestEnemyKnight(view, qx, qy);
        if (!projectStillValid(view)) {
            chooseNewProject(view, false);
        }
        if (nearestKnight < 420.0 || underEnemyTowerFire(view, qx, qy)) {
            const detail::DefenseInit init = detail::buildDefenseInit(
                view, qx, qy, ownHomeX_, ownHomeY_, enemyHomeX_, enemyHomeY_,
                axisX_, axisY_, span_);
            if (projectStillValid(view) && view.touched == projectSite_ &&
                buildLegal(view, projectKind_, projectSite_) &&
                nearestKnight > 170.0) {
                return emitProjectAction(view, projectKind_, projectSite_);
            }
            const detail::EvasionChoice choice =
                planOrbitalDefense(view, qx, qy, init);
            if (choice.valid && choice.action.buildProject &&
                projectStillValid(view) &&
                view.touched == projectSite_ &&
                buildLegal(view, projectKind_, projectSite_)) {
                return emitProjectAction(view, projectKind_, projectSite_);
            }
            if (choice.valid) {
                if (projectKind_ == ProjectKind::RepairTower &&
                    choice.action.kind == detail::SimActionKind::Repair &&
                    choice.action.towerId == projectSite_) {
                    projectKind_ = ProjectKind::None;
                    projectSite_ = -1;
                    projectIsSecond_ = false;
                } else if (projectKind_ == ProjectKind::BuildTower &&
                           choice.action.kind ==
                               detail::SimActionKind::Emergency &&
                           choice.action.siteId == projectSite_) {
                    projectKind_ = ProjectKind::None;
                    projectSite_ = -1;
                    projectIsSecond_ = false;
                }
            }
            if (!choice.valid) return cr011::QueenAction::wait();
            detail::SimAction resolved = choice.action;
            if ((resolved.kind == detail::SimActionKind::Repair &&
                 view.touched != resolved.towerId) ||
                (resolved.kind == detail::SimActionKind::Emergency &&
                 view.touched != resolved.siteId)) {
                return detail::legalFallbackMove(view, qx, qy);
            }
            return detail::simActionToQueenAction(resolved);
        }

        if (projectKind_ != ProjectKind::None) {
            const cr011::PublicSite* site =
                detail::siteById(view, projectSite_);
            if (site != nullptr) {
                if (view.touched == projectSite_ &&
                    buildLegal(view, projectKind_, projectSite_)) {
                    return emitProjectAction(view, projectKind_, projectSite_);
                }
                return navigateToward(view, qx, qy, site->x, site->y,
                                      site->id);
            }
            projectKind_ = ProjectKind::None;
            projectSite_ = -1;
        }

        std::vector<OwnTower> towers;
        collectOwnTowers(view, towers);
        const auto centroid = towerCentroid(towers);
        if (detail::distance(qx, qy, centroid[0], centroid[1]) > 170.0) {
            return navigateToward(view, qx, qy, centroid[0], centroid[1], -1);
        }
        return cr011::QueenAction::wait();
    }

    cr011::TrainAction planTraining(const cr011::PublicView& view) const {
        cr011::TrainAction action;
        if (view.remaining < 6) return action;
        int readySite = -1;
        for (const auto& site : view.sites) {
            if (site.side == 0 && detail::isKnightBarracks(site) &&
                site.value == 0) {
                if (readySite < 0 || site.id < readySite) readySite = site.id;
            }
        }
        if (readySite < 0) return action;
        if (view.gold < 80) return action;

        if (!firstTrainDone_) {
            int mines = 0;
            int income = 0;
            const bool openingDone = openingMinesComplete(view, mines, income);
            if (!openingDone) return action;
            if (mines < 2 || income < 3) return action;
            if (view.turn < 8) return action;
            if (view.gold + 5 * income < 160) return action;
            action.sites.push_back(readySite);
            return action;
        }
        if (!secondTrainDone_) {
            if (view.turn < firstTrainTurn_ + 5) return action;
            if (view.gold < 80) return action;
            action.sites.push_back(readySite);
            return action;
        }
        action.sites.push_back(readySite);
        return action;
    }
};

// ---------------------------------------------------------------------------
// SynchronizedProducer
//
// Archetype: protected opening mines, a forward-leaning Knight barracks and a
// second forward-ranked barracks, 2-3 connected durable home towers, a
// receding waypoint-corridor 4-5 turn rollout through overlapping tower cover
// with emergency site-defense, income scaling to 8-12, and legal synchronized
// 160-gold two-barracks TRAIN bursts.
// ---------------------------------------------------------------------------
class SynchronizedProducer final : public EconomicBase {
public:
    SynchronizedProducer() { usesForwardReservation_ = true; }

    cr011::Decision play(const cr011::PublicView& view) override {
        updateMemory(view);
        cr011::Decision decision;
        decision.train = planTraining(view);
        decision.queen = planQueenAction(view);
        if (!decision.train.sites.empty()) {
            if (!firstTrainDone_) {
                firstTrainDone_ = true;
                firstTrainTurn_ = view.turn;
            } else if (!secondTrainDone_) {
                secondTrainDone_ = true;
            }
            if (decision.train.sites.size() >= 2U) {
                hasK2_ = true;
            }
        }
        return decision;
    }

private:
    struct Waypoint {
        double x = 0.0;
        double y = 0.0;
        int towerId = -1;
        double radius = 0.0;
    };

    void buildCorridorWaypoints(const cr011::PublicView& view,
                                const std::vector<OwnTower>& towers,
                                std::vector<Waypoint>& waypoints) const {
        waypoints.clear();
        const auto centroid = towerCentroid(towers);
        std::vector<OwnTower> ordered = towers;
        std::sort(ordered.begin(), ordered.end(),
                  [&](const OwnTower& a, const OwnTower& b) {
                      const double aa = std::atan2(a.y - centroid[1],
                                                   a.x - centroid[0]);
                      const double ab = std::atan2(b.y - centroid[1],
                                                   b.x - centroid[0]);
                      if (aa != ab) return aa < ab;
                      return a.id < b.id;
                  });
        for (const auto& tower : ordered) {
            Waypoint wp;
            wp.x = tower.x;
            wp.y = tower.y;
            wp.towerId = tower.id;
            wp.radius = tower.r;
            waypoints.push_back(wp);
        }
        Waypoint center;
        center.x = centroid[0];
        center.y = centroid[1];
        center.towerId = -1;
        center.radius = 0.0;
        waypoints.push_back(center);
        // Overlapping-cover ring points around each tower pair midpoint.
        for (std::size_t i = 0; i < ordered.size(); ++i) {
            for (std::size_t j = i + 1; j < ordered.size(); ++j) {
                Waypoint mid;
                mid.x = 0.5 * (ordered[i].x + ordered[j].x);
                mid.y = 0.5 * (ordered[i].y + ordered[j].y);
                mid.towerId = -1;
                mid.radius = 0.0;
                waypoints.push_back(mid);
            }
        }
        // Orbital corridor ring around the cluster centroid.
        for (int i = 0; i < 8; ++i) {
            const double angle =
                2.0 * detail::kPi * static_cast<double>(i) / 8.0;
            Waypoint ring;
            ring.x = centroid[0] + 170.0 * std::cos(angle);
            ring.y = centroid[1] + 170.0 * std::sin(angle);
            ring.towerId = -1;
            ring.radius = 0.0;
            waypoints.push_back(ring);
        }
        // Back-side fallback point opposite the enemy axis.
        Waypoint back;
        back.x = ownHomeX_ - axisX_ * 150.0;
        back.y = ownHomeY_ - axisY_ * 150.0;
        back.towerId = -1;
        back.radius = 0.0;
        waypoints.push_back(back);
        (void)view;
    }

    detail::EvasionChoice planCorridorDefense(
        const cr011::PublicView& view, double qx, double qy,
        const detail::DefenseInit& init) const {
        constexpr int kHorizon = 5;
        detail::EvasionChoice best;
        auto evaluateChain = [&](auto&& chainFn) {
            detail::DefenseState state = detail::makeDefenseState(init);
            double score = 0.0;
            detail::SimAction firstAction;
            bool projectBonusGiven = false;
            for (int step = 0; step < kHorizon; ++step) {
                const detail::SimAction action = chainFn(state, step);
                if (step == 0) firstAction = action;
                int damageAdded = 0;
                int destroyedAdded = 0;
                const int damageBefore = state.damage;
                const int destroyedBefore = state.destroyed;
                detail::simulateDefenseStep(state, init, action, damageAdded,
                                            destroyedAdded);
                if (action.buildProject && !projectBonusGiven) {
                    score += 2500.0;
                    projectBonusGiven = true;
                }
                score += detail::scoreDefenseTurn(
                    state, init, state.damage - damageBefore,
                    state.destroyed - destroyedBefore);
                if (step == kHorizon - 1) {
                    score += detail::scoreDefenseEnd(state);
                }
            }
            if (!best.valid || score > best.score) {
                best.valid = true;
                best.score = score;
                best.action = firstAction;
            }
        };

        std::vector<OwnTower> towers;
        collectOwnTowers(view, towers);
        std::vector<Waypoint> waypoints;
        buildCorridorWaypoints(view, towers, waypoints);

        auto touchingDamagedTower = [&](const detail::DefenseState& state,
                                        double repairThreshold,
                                        detail::SimAction& action) {
            for (const auto& tower : state.towers) {
                if (tower.hp <= 0 || tower.hp >= repairThreshold) continue;
                if (detail::distance(state.qx, state.qy, tower.x, tower.y) <=
                    tower.r + 35.0) {
                    action.kind = detail::SimActionKind::Repair;
                    action.towerId = tower.id;
                    return true;
                }
            }
            return false;
        };

        const std::size_t towerWaypointCount =
            std::min<std::size_t>(towers.size(), waypoints.size());
        // Cyclic waypoint-corridor chains, both directions.
        if (towerWaypointCount > 0) {
            for (std::size_t start = 0; start < towerWaypointCount; ++start) {
                for (int dir : {1, -1}) {
                    evaluateChain([&](const detail::DefenseState& state,
                                      int step) {
                        detail::SimAction action;
                        if (touchingDamagedTower(state, 640.0, action)) {
                            return action;
                        }
                        const int count =
                            static_cast<int>(towerWaypointCount);
                        const int idx = ((static_cast<int>(start) +
                                          dir * std::min(step, count)) %
                                         count + count) %
                                       count;
                        const auto& wp =
                            waypoints[static_cast<std::size_t>(idx)];
                        if (detail::distance(state.qx, state.qy, wp.x, wp.y) <=
                            wp.radius + 35.0) {
                            const int nextIdx =
                                (idx + dir + count) % count;
                            const auto& nextWp =
                                waypoints[static_cast<std::size_t>(nextIdx)];
                            action.kind = detail::SimActionKind::Move;
                            action.tx = nextWp.x;
                            action.ty = nextWp.y;
                            return action;
                        }
                        action.kind = detail::SimActionKind::Move;
                        action.tx = wp.x;
                        action.ty = wp.y;
                        return action;
                    });
                }
            }
        }

        // Receding waypoint target chains: each candidate cover waypoint.
        for (const auto& wp : waypoints) {
            evaluateChain([&](const detail::DefenseState& state, int step) {
                (void)step;
                detail::SimAction action;
                if (touchingDamagedTower(state, 620.0, action)) {
                    return action;
                }
                if (detail::distance(state.qx, state.qy, wp.x, wp.y) <=
                    wp.radius + 35.0) {
                    action.kind = detail::SimActionKind::Wait;
                    return action;
                }
                action.kind = detail::SimActionKind::Move;
                action.tx = wp.x;
                action.ty = wp.y;
                return action;
            });
        }

        // Receding safe-waypoint corridor: pick the safest cover waypoint each
        // rollout step and steer through it, repairing on touch when safe.
        for (double preference : {0.0, 1.0}) {
            evaluateChain([&](const detail::DefenseState& state, int step) {
                (void)step;
                detail::SimAction action;
                const double nearest = detail::nearestKnightDistance(state);
                if (nearest > 130.0 &&
                    touchingDamagedTower(state, 650.0, action)) {
                    return action;
                }
                int bestWp = -1;
                double bestScore = -1e30;
                for (std::size_t i = 0; i < waypoints.size(); ++i) {
                    const auto& wp = waypoints[i];
                    double sc = 0.0;
                    double nearestAtWp = 1e9;
                    for (const auto& knight : state.knights) {
                        if (knight.hp <= 0) continue;
                        const double d = detail::distance(wp.x, wp.y, knight.x,
                                                          knight.y);
                        if (d < nearestAtWp) nearestAtWp = d;
                    }
                    if (nearestAtWp < 1e8) {
                        sc += 0.9 * std::min(nearestAtWp, 380.0);
                        if (nearestAtWp < 220.0) {
                            sc -= (220.0 - nearestAtWp) * 2.5;
                        }
                    } else {
                        sc += 0.9 * 380.0;
                    }
                    double coverage = 0.0;
                    for (const auto& tower : state.towers) {
                        if (tower.hp <= 0) continue;
                        const int range = tower.range > 0
                                              ? tower.range
                                              : detail::towerRangeForHp(
                                                    tower.hp, tower.r);
                        if (detail::distance(wp.x, wp.y, tower.x, tower.y) <
                            0.85 * static_cast<double>(range)) {
                            coverage += 1.0;
                        }
                    }
                    sc += (55.0 + preference * 25.0) * coverage;
                    sc -= 0.16 *
                          detail::distance(state.qx, state.qy, wp.x, wp.y);
                    sc -= 0.8 * detail::enemyTowerDanger(view, wp.x, wp.y);
                    if (sc > bestScore) {
                        bestScore = sc;
                        bestWp = static_cast<int>(i);
                    }
                }
                if (bestWp < 0) {
                    action.kind = detail::SimActionKind::Wait;
                    return action;
                }
                const auto& wp = waypoints[static_cast<std::size_t>(bestWp)];
                if (detail::distance(state.qx, state.qy, wp.x, wp.y) <=
                    std::max(22.0, wp.radius + 32.0)) {
                    action.kind = detail::SimActionKind::Wait;
                    return action;
                }
                action.kind = detail::SimActionKind::Move;
                action.tx = wp.x;
                action.ty = wp.y;
                return action;
            });
        }

        // Emergency site-defense: build/repair on a touched site while under
        // threat, then continue along the corridor.
        if (view.touched >= 0) {
            const cr011::PublicSite* touched =
                detail::siteById(view, view.touched);
            if (touched != nullptr && touched->side == 0 && touched->kind == 1 &&
                touched->value < 700) {
                const int towerId = touched->id;
                evaluateChain([&](const detail::DefenseState& state,
                                  int step) {
                    detail::SimAction action;
                    if (step == 0) {
                        action.kind = detail::SimActionKind::Repair;
                        action.towerId = towerId;
                        return action;
                    }
                    if (touchingDamagedTower(state, 670.0, action)) {
                        return action;
                    }
                    const auto& wp = waypoints.empty() ? Waypoint{}
                                                       : waypoints.front();
                    action.kind = detail::SimActionKind::Move;
                    action.tx = wp.x;
                    action.ty = wp.y;
                    return action;
                });
            }
            if (emergencyTowerEligible(view, view.touched, qx, qy)) {
                const cr011::PublicSite* site =
                    detail::siteById(view, view.touched);
                if (site != nullptr) {
                    const detail::SimAction emergency = [&]() {
                        detail::SimAction a;
                        a.kind = detail::SimActionKind::Emergency;
                        a.siteId = site->id;
                        a.sx = site->x;
                        a.sy = site->y;
                        a.sr = static_cast<double>(site->r);
                        return a;
                    }();
                    evaluateChain([&](const detail::DefenseState& state,
                                      int step) {
                        if (step == 0) return emergency;
                        detail::SimAction action;
                        if (touchingDamagedTower(state, 650.0, action)) {
                            return action;
                        }
                        double bestDist = 1e9;
                        Waypoint target = emergency.siteId >= 0
                                              ? Waypoint{site->x, site->y, -1,
                                                         0.0}
                                              : Waypoint{};
                        for (const auto& wp : waypoints) {
                            const double d = detail::distance(
                                state.qx, state.qy, wp.x, wp.y);
                            if (d < bestDist) {
                                bestDist = d;
                                target = wp;
                            }
                        }
                        action.kind = detail::SimActionKind::Move;
                        action.tx = target.x;
                        action.ty = target.y;
                        return action;
                    });
                }
            }
        }

        // Tangent-corridor chains around every tower, cluster centroid and
        // home anchor (both orbit directions).
        {
            std::vector<Waypoint> anchors;
            for (const auto& tower : towers) {
                anchors.push_back(Waypoint{tower.x, tower.y, tower.id,
                                           tower.r});
            }
            const auto centroidAnchor = towerCentroid(towers);
            anchors.push_back(Waypoint{centroidAnchor[0], centroidAnchor[1],
                                       -1, 0.0});
            anchors.push_back(Waypoint{ownHomeX_, ownHomeY_, -1, 0.0});
            for (const auto& anchor : anchors) {
                for (double sign : {1.0, -1.0}) {
                    evaluateChain([&](const detail::DefenseState& state,
                                      int step) {
                        (void)step;
                        detail::SimAction action;
                        double rx = state.qx - anchor.x;
                        double ry = state.qy - anchor.y;
                        double radius = std::sqrt(rx * rx + ry * ry);
                        if (radius < 70.0) {
                            const double angle =
                                std::atan2(ry, rx) + sign * 0.9;
                            action.kind = detail::SimActionKind::Move;
                            action.tx =
                                anchor.x + 150.0 * std::cos(angle);
                            action.ty =
                                anchor.y + 150.0 * std::sin(angle);
                            return action;
                        }
                        double baseAngle = std::atan2(ry, rx);
                        const double stepAngle =
                            sign * std::min(1.25, 60.0 / std::max(radius, 80.0));
                        const double angle = baseAngle + stepAngle;
                        action.kind = detail::SimActionKind::Move;
                        action.tx = anchor.x + radius * std::cos(angle);
                        action.ty = anchor.y + radius * std::sin(angle);
                        return action;
                    });
                }
            }
        }

        // Orbital waypoint-corridor rings around each tower (both directions).
        for (const auto& tower : towers) {
            std::vector<Waypoint> ring;
            ring.reserve(8U);
            for (int i = 0; i < 8; ++i) {
                const double angle =
                    2.0 * detail::kPi * static_cast<double>(i) / 8.0;
                const double radius = tower.r + 38.0;
                Waypoint wp;
                wp.x = tower.x + radius * std::cos(angle);
                wp.y = tower.y + radius * std::sin(angle);
                wp.towerId = tower.id;
                wp.radius = 0.0;
                ring.push_back(wp);
            }
            int startIdx = 0;
            double bestStart = 1e30;
            for (int i = 0; i < 8; ++i) {
                const double d =
                    detail::distance(qx, qy, ring[static_cast<std::size_t>(i)].x,
                                     ring[static_cast<std::size_t>(i)].y);
                if (d < bestStart) {
                    bestStart = d;
                    startIdx = i;
                }
            }
            for (int dir : {1, -1}) {
                evaluateChain([&](const detail::DefenseState& state, int step) {
                    (void)step;
                    detail::SimAction action;
                    if (touchingDamagedTower(state, 640.0, action)) {
                        return action;
                    }
                    int idx = startIdx;
                    // Advance index deterministically based on step.
                    idx = ((startIdx + dir * (step % 8)) % 8 + 8) % 8;
                    const auto& wp = ring[static_cast<std::size_t>(idx)];
                    if (detail::distance(state.qx, state.qy, wp.x, wp.y) <=
                        35.0) {
                        idx += dir;
                        idx = ((idx % 8) + 8) % 8;
                    }
                    const auto& target = ring[static_cast<std::size_t>(idx)];
                    action.kind = detail::SimActionKind::Move;
                    action.tx = target.x;
                    action.ty = target.y;
                    return action;
                });
            }
        }
        // Centroid-ring receding cyclic corridor (both directions).
        if (!towers.empty()) {
            const auto centroid = towerCentroid(towers);
            std::vector<Waypoint> ring;
            ring.reserve(8U);
            for (int i = 0; i < 8; ++i) {
                const double angle =
                    2.0 * detail::kPi * static_cast<double>(i) / 8.0;
                Waypoint wp;
                wp.x = centroid[0] + 170.0 * std::cos(angle);
                wp.y = centroid[1] + 170.0 * std::sin(angle);
                wp.towerId = -1;
                wp.radius = 0.0;
                ring.push_back(wp);
            }
            int startIdx = 0;
            double bestStart = 1e30;
            for (int i = 0; i < 8; ++i) {
                const double d =
                    detail::distance(qx, qy, ring[static_cast<std::size_t>(i)].x,
                                     ring[static_cast<std::size_t>(i)].y);
                if (d < bestStart) {
                    bestStart = d;
                    startIdx = i;
                }
            }
            for (int dir : {1, -1}) {
                evaluateChain([&](const detail::DefenseState& state, int step) {
                    detail::SimAction action;
                    if (touchingDamagedTower(state, 630.0, action)) {
                        return action;
                    }
                    int idx = ((startIdx + dir * (step % 8)) % 8 + 8) % 8;
                    const auto& wp = ring[static_cast<std::size_t>(idx)];
                    if (detail::distance(state.qx, state.qy, wp.x, wp.y) <=
                        35.0) {
                        idx = ((idx + dir) % 8 + 8) % 8;
                    }
                    const auto& target = ring[static_cast<std::size_t>(idx)];
                    action.kind = detail::SimActionKind::Move;
                    action.tx = target.x;
                    action.ty = target.y;
                    return action;
                });
            }
        }

        // Emergency corridor escape: direct retreat away from the nearest
        // Knight and two flanking tangents.
        for (double flank : {0.0, 0.5, -0.5}) {
            evaluateChain([&](const detail::DefenseState& state, int step) {
                (void)step;
                detail::SimAction action;
                if (touchingDamagedTower(state, 640.0, action)) {
                    return action;
                }
                double nearestX = init.enemyHomeX;
                double nearestY = init.enemyHomeY;
                double nearest = 1e9;
                for (const auto& knight : state.knights) {
                    const double d = detail::distance(
                        state.qx, state.qy, knight.x, knight.y);
                    if (d < nearest) {
                        nearest = d;
                        nearestX = knight.x;
                        nearestY = knight.y;
                    }
                }
                double vx = state.qx - nearestX;
                double vy = state.qy - nearestY;
                double len = std::sqrt(vx * vx + vy * vy);
                if (len < 1e-6) {
                    vx = -init.axisX;
                    vy = -init.axisY;
                    len = 1.0;
                }
                vx /= len;
                vy /= len;
                const double c = std::cos(flank);
                const double sn = std::sin(flank);
                action.kind = detail::SimActionKind::Move;
                action.tx = state.qx + (vx * c - vy * sn) * 60.0;
                action.ty = state.qy + (vx * sn + vy * c) * 60.0;
                return action;
            });
        }

        // Project-continuation chain: walk the corridor to the current build
        // site and finish the in-place project when the rollout is safe.
        if (projectKind_ != ProjectKind::None && projectSite_ >= 0) {
            const cr011::PublicSite* psite =
                detail::siteById(view, projectSite_);
            if (psite != nullptr) {
                const ProjectKind pk = projectKind_;
                const int pid = projectSite_;
                const double px = psite->x;
                const double py = psite->y;
                const double pr = static_cast<double>(psite->r);
                bool projectBuilt = false;
                evaluateChain([&](const detail::DefenseState& state, int step) {
                    (void)step;
                    detail::SimAction action;
                    if (projectBuilt) {
                        double nearestX = init.enemyHomeX;
                        double nearestY = init.enemyHomeY;
                        double nearest = 1e9;
                        for (const auto& knight : state.knights) {
                            const double d = detail::distance(
                                state.qx, state.qy, knight.x, knight.y);
                            if (d < nearest) {
                                nearest = d;
                                nearestX = knight.x;
                                nearestY = knight.y;
                            }
                        }
                        double vx = state.qx - nearestX;
                        double vy = state.qy - nearestY;
                        double len = std::sqrt(vx * vx + vy * vy);
                        if (len < 1e-6) {
                            vx = -init.axisX;
                            vy = -init.axisY;
                            len = 1.0;
                        }
                        action.kind = detail::SimActionKind::Move;
                        action.tx = state.qx + vx / len * 60.0;
                        action.ty = state.qy + vy / len * 60.0;
                        return action;
                    }
                    if (detail::distance(state.qx, state.qy, px, py) <=
                        pr + 35.0) {
                        projectBuilt = true;
                        action.buildProject = true;
                        if (pk == ProjectKind::BuildTower) {
                            action.kind = detail::SimActionKind::Emergency;
                            action.siteId = pid;
                            action.sx = px;
                            action.sy = py;
                            action.sr = pr;
                        } else if (pk == ProjectKind::RepairTower) {
                            action.kind = detail::SimActionKind::Repair;
                            action.towerId = pid;
                        } else {
                            action.kind = detail::SimActionKind::Wait;
                        }
                        return action;
                    }
                    action.kind = detail::SimActionKind::Move;
                    action.tx = px;
                    action.ty = py;
                    return action;
                });
            }
        }

        // Emergency retreat through the safest corridor waypoint if no tower
        // waypoint exists yet.
        if (waypoints.empty()) {
            evaluateChain([&](const detail::DefenseState& state, int step) {
                (void)step;
                detail::SimAction action;
                double nearestX = init.enemyHomeX;
                double nearestY = init.enemyHomeY;
                double nearest = 1e9;
                for (const auto& knight : state.knights) {
                    const double d = detail::distance(
                        state.qx, state.qy, knight.x, knight.y);
                    if (d < nearest) {
                        nearest = d;
                        nearestX = knight.x;
                        nearestY = knight.y;
                    }
                }
                double vx = state.qx - nearestX;
                double vy = state.qy - nearestY;
                double len = std::sqrt(vx * vx + vy * vy);
                if (len < 1e-6) {
                    vx = -init.axisX;
                    vy = -init.axisY;
                    len = 1.0;
                }
                action.kind = detail::SimActionKind::Move;
                action.tx = state.qx + vx / len * 60.0;
                action.ty = state.qy + vy / len * 60.0;
                return action;
            });
        }

        return best;
    }

    cr011::QueenAction emitProjectAction(const cr011::PublicView& view,
                                         ProjectKind kind, int siteId) {
        const cr011::QueenAction action = buildActionFor(kind, siteId);
        if (kind == ProjectKind::BuildKnightBarracks) {
            if (projectIsSecond_) {
                lastK2Site_ = siteId;
            } else {
                lastK1Site_ = siteId;
            }
        }
        projectKind_ = ProjectKind::None;
        projectSite_ = -1;
        projectIsSecond_ = false;
        (void)view;
        return action;
    }

    cr011::QueenAction planQueenAction(const cr011::PublicView& view) {
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        if (own == nullptr) return cr011::QueenAction::wait();
        const double qx = own->x;
        const double qy = own->y;

        const double nearestKnight = nearestEnemyKnight(view, qx, qy);
        if (!projectStillValid(view)) {
            chooseNewProject(view, true);
        }
        if (nearestKnight < 420.0 || underEnemyTowerFire(view, qx, qy)) {
            const detail::DefenseInit init = detail::buildDefenseInit(
                view, qx, qy, ownHomeX_, ownHomeY_, enemyHomeX_, enemyHomeY_,
                axisX_, axisY_, span_);
            if (projectStillValid(view) && view.touched == projectSite_ &&
                buildLegal(view, projectKind_, projectSite_) &&
                nearestKnight > 170.0) {
                return emitProjectAction(view, projectKind_, projectSite_);
            }
            const detail::EvasionChoice choice =
                planCorridorDefense(view, qx, qy, init);
            if (choice.valid && choice.action.buildProject &&
                projectStillValid(view) &&
                view.touched == projectSite_ &&
                buildLegal(view, projectKind_, projectSite_)) {
                return emitProjectAction(view, projectKind_, projectSite_);
            }
            if (choice.valid) {
                if (projectKind_ == ProjectKind::RepairTower &&
                    choice.action.kind == detail::SimActionKind::Repair &&
                    choice.action.towerId == projectSite_) {
                    projectKind_ = ProjectKind::None;
                    projectSite_ = -1;
                    projectIsSecond_ = false;
                } else if (projectKind_ == ProjectKind::BuildTower &&
                           choice.action.kind ==
                               detail::SimActionKind::Emergency &&
                           choice.action.siteId == projectSite_) {
                    projectKind_ = ProjectKind::None;
                    projectSite_ = -1;
                    projectIsSecond_ = false;
                }
            }
            if (!choice.valid) return cr011::QueenAction::wait();
            detail::SimAction resolved = choice.action;
            if ((resolved.kind == detail::SimActionKind::Repair &&
                 view.touched != resolved.towerId) ||
                (resolved.kind == detail::SimActionKind::Emergency &&
                 view.touched != resolved.siteId)) {
                return detail::legalFallbackMove(view, qx, qy);
            }
            return detail::simActionToQueenAction(resolved);
        }

        if (projectKind_ != ProjectKind::None) {
            const cr011::PublicSite* site =
                detail::siteById(view, projectSite_);
            if (site != nullptr) {
                if (view.touched == projectSite_ &&
                    buildLegal(view, projectKind_, projectSite_)) {
                    return emitProjectAction(view, projectKind_, projectSite_);
                }
                return navigateToward(view, qx, qy, site->x, site->y,
                                      site->id);
            }
            projectKind_ = ProjectKind::None;
            projectSite_ = -1;
            projectIsSecond_ = false;
        }

        std::vector<OwnTower> towers;
        collectOwnTowers(view, towers);
        std::vector<Waypoint> waypoints;
        buildCorridorWaypoints(view, towers, waypoints);
        if (!waypoints.empty()) {
            double bestDist = 1e9;
            const Waypoint* target = nullptr;
            for (const auto& wp : waypoints) {
                if (wp.towerId < 0 && waypoints.size() > 1U &&
                    wp.towerId != -1) {
                    continue;
                }
                const double d =
                    detail::distance(qx, qy, wp.x, wp.y);
                if (d < bestDist) {
                    bestDist = d;
                    target = &wp;
                }
            }
            if (target != nullptr) {
                const double reach = target->radius + 32.0;
                if (bestDist > std::max(reach, 150.0)) {
                    return navigateToward(view, qx, qy, target->x, target->y,
                                          -1);
                }
            }
        } else if (detail::distance(qx, qy, ownHomeX_, ownHomeY_) > 170.0) {
            return navigateToward(view, qx, qy, ownHomeX_, ownHomeY_, -1);
        }
        return cr011::QueenAction::wait();
    }

    cr011::TrainAction planTraining(const cr011::PublicView& view) const {
        cr011::TrainAction action;
        if (view.remaining < 6) return action;
        std::vector<int> ownBarracks;
        std::vector<int> ready;
        for (const auto& site : view.sites) {
            if (site.side != 0 || !detail::isKnightBarracks(site)) continue;
            ownBarracks.push_back(site.id);
            if (site.value == 0) ready.push_back(site.id);
        }
        if (ownBarracks.empty()) return action;
        std::sort(ownBarracks.begin(), ownBarracks.end());
        std::sort(ready.begin(), ready.end());
        if (ownBarracks.size() >= 2U) {
            if (ready.size() >= 2U && view.gold >= 160) {
                action.sites.push_back(ready[0]);
                action.sites.push_back(ready[1]);
            } else if (ready.size() >= 1U && view.gold >= 240) {
                action.sites.push_back(ready[0]);
            }
            return action;
        }
        // Single-barracks pressure while K2 is not yet standing; once both
        // barracks exist, reserve gold for legal synchronized 160 bursts.
        if (ready.size() >= 1U && view.gold >= 80) {
            int mines = 0;
            int income = 0;
            if (!firstTrainDone_) {
                if (openingMinesComplete(view, mines, income) && mines >= 2 &&
                    income >= 3) {
                    action.sites.push_back(ready[0]);
                }
            } else {
                action.sites.push_back(ready[0]);
            }
        }
        return action;
    }
};

enum class EconomicOpponentId {
    DoublePunch,
    Synchronized
};

inline const char* economicOpponentName(EconomicOpponentId id) {
    switch (id) {
        case EconomicOpponentId::DoublePunch:
            return "double_punch";
        case EconomicOpponentId::Synchronized:
            return "synchronized";
    }
    return "double_punch";
}

inline bool parseEconomicOpponent(const std::string& name,
                                  EconomicOpponentId& out) {
    if (name == "double_punch") {
        out = EconomicOpponentId::DoublePunch;
        return true;
    }
    if (name == "synchronized") {
        out = EconomicOpponentId::Synchronized;
        return true;
    }
    return false;
}

inline std::unique_ptr<cr011::IOpponent> makeEconomicOpponent(
    EconomicOpponentId id) {
    switch (id) {
        case EconomicOpponentId::DoublePunch:
            return std::unique_ptr<cr011::IOpponent>(
                new EconomicDoublePunch());
        case EconomicOpponentId::Synchronized:
            return std::unique_ptr<cr011::IOpponent>(
                new SynchronizedProducer());
    }
    throw std::invalid_argument("invalid EconomicOpponentId");
}

}  // namespace cr011::opponents::economic
