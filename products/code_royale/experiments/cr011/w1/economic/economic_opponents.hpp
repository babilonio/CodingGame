// CR-011 Wave 1 · Independent economic-double-punch and synchronized-producer
// opponent engines.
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

inline int towerRange(const cr011::PublicSite& site) {
    if (site.kind != 1 || site.value <= 0) return 0;
    if (site.sub > 0) return site.sub;
    const double radius = static_cast<double>(site.r);
    const double range =
        std::sqrt((1000.0 * static_cast<double>(site.value) +
                   kPi * radius * radius) / kPi);
    return static_cast<int>(std::floor(range));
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

// Waypoint routing toward a point using only public site geometry. The target
// site itself is exempt so the Queen can touch it. A blocker on the segment is
// bypassed through a visible tangent waypoint sampled around the blocker.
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
        const double half = std::sqrt(std::max(0.0, clear * clear -
                                                       lateral * lateral));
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
        const double sideSign =
            (blocker->id & 1) != 0 ? 1.0 : -1.0;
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

}  // namespace detail

// ---------------------------------------------------------------------------
// EconomicDoublePunch
//
// Archetype: 2-3 safe back-side mines upgraded to income 4-6 first, a delayed
// first Knight purchase (T10+) financed only when the projected five-turn
// income covers a second purchase, a single sustained Knight barracks, a
// connected tower system with periodic repair, and mine recovery after raids.
// ---------------------------------------------------------------------------
class EconomicDoublePunch final : public cr011::IOpponent {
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
    };

    void ensureSiteMemory(int maxId) {
        const std::size_t needed = static_cast<std::size_t>(std::max(0, maxId) + 1);
        if (capMemory_.size() < needed) {
            capMemory_.resize(needed, -1);
            goldMemory_.resize(needed, -1);
            lastReserve_.resize(needed, -1);
            wasOwnMine_.resize(needed, 0);
            depleted_.resize(needed, 0);
        }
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

        std::vector<unsigned char> currentOwnMine(
            static_cast<std::size_t>(std::max(0, maxId) + 1), 0);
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
                k1Built_ = true;
                if (lastK1Site_ < 0) lastK1Site_ = site.id;
            }
        }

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
                towers.push_back(tower);
            }
        }
        std::sort(towers.begin(), towers.end(),
                  [](const OwnTower& a, const OwnTower& b) { return a.id < b.id; });
    }

    int countOwnKnightBarracks(const cr011::PublicView& view) const {
        int count = 0;
        for (const auto& site : view.sites) {
            if (site.side == 0 && detail::isKnightBarracks(site)) ++count;
        }
        return count;
    }

    int firstReadyKnightBarracks(const cr011::PublicView& view) const {
        int best = -1;
        for (const auto& site : view.sites) {
            if (site.side == 0 && detail::isKnightBarracks(site) &&
                site.value == 0) {
                if (best < 0 || site.id < best) best = site.id;
            }
        }
        return best;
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
        if (minesOut < 2) return false;
        if (minesOut < 3 && sumCaps < 4) return false;
        const int goal = std::min(4, sumCaps);
        return income >= goal;
    }

    int chooseNewMineSite(const cr011::PublicView& view) const {
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        const double qx = own != nullptr ? own->x : ownHomeX_;
        const double qy = own != nullptr ? own->y : ownHomeY_;
        int bestId = -1;
        double bestScore = -1e30;
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            if (site.id < 0) continue;
            const std::size_t id = static_cast<std::size_t>(site.id);
            if (id < depleted_.size() && depleted_[id] != 0U) continue;
            int knownReserve = 220;
            if (id < goldMemory_.size() && goldMemory_[id] >= 0) {
                knownReserve = goldMemory_[id];
                if (knownReserve == 0) continue;
            }
            int knownCap = 2;
            if (id < capMemory_.size() && capMemory_[id] >= 0) {
                knownCap = capMemory_[id];
            }
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            double score = -0.65 * detail::distance(site.x, site.y, ownHomeX_,
                                                    ownHomeY_) -
                           0.55 * detail::distance(site.x, site.y, enemyHomeX_,
                                                   enemyHomeY_) -
                           2600.0 * std::max(0.0, frac - 0.18) -
                           5000.0 * std::max(0.0, frac - 0.35) +
                           0.35 * static_cast<double>(std::min(knownReserve, 250)) +
                           55.0 * static_cast<double>(knownCap);
            score -= detail::enemyTowerDanger(view, site.x, site.y);
            if (k1Built_ == false && lastK1Site_ >= 0 && site.id == lastK1Site_) {
                score -= 250.0;
            }
            if (own != nullptr) {
                score -= 0.10 * detail::distance(site.x, site.y, qx, qy);
            }
            if (score > bestScore || (score == bestScore &&
                                      (bestId < 0 || site.id < bestId))) {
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
            const double score = -detail::distance(mine.x, mine.y, qx, qy) -
                                 0.02 * static_cast<double>(mine.id);
            if (score > bestScore || (score == bestScore &&
                                      (bestId < 0 || mine.id < bestId))) {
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
        if (opening) {
            if (count < 2) {
                const int id = chooseNewMineSite(view);
                if (id >= 0) {
                    kind = ProjectKind::BuildMine;
                    site = id;
                    return true;
                }
                return false;
            }
            if (count < 3 && sumCaps < 4) {
                const int id = chooseNewMineSite(view);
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
        const int targetIncome =
            view.turn >= 120 ? 10 : (view.turn >= 60 ? 8 : 6);
        if (income >= targetIncome && count >= 2) return false;
        if (count < 2) {
            const int id = chooseNewMineSite(view);
            if (id >= 0) {
                kind = ProjectKind::BuildMine;
                site = id;
                return true;
            }
        }
        const int upgradeId = chooseUpgradeMineSite(view, targetIncome);
        if (upgradeId >= 0) {
            kind = ProjectKind::UpgradeMine;
            site = upgradeId;
            return true;
        }
        if (count < 4) {
            const int id = chooseNewMineSite(view);
            if (id >= 0) {
                kind = ProjectKind::BuildMine;
                site = id;
                return true;
            }
        }
        return false;
    }

    int chooseKnightBarracksSite(const cr011::PublicView& view) const {
        if (lastK1Site_ >= 0) {
            const cr011::PublicSite* old = detail::siteById(view, lastK1Site_);
            if (old != nullptr && detail::isNeutralEmpty(*old) &&
                detail::enemyTowerDanger(view, old->x, old->y) <= 0.0) {
                return old->id;
            }
        }
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        const double qx = own != nullptr ? own->x : ownHomeX_;
        const double qy = own != nullptr ? own->y : ownHomeY_;
        int bestId = -1;
        double bestScore = -1e30;
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            double score =
                -700.0 * std::abs(frac - 0.34) -
                0.25 * detail::distance(site.x, site.y, ownHomeX_, ownHomeY_) -
                0.25 * detail::distance(site.x, site.y, qx, qy) -
                detail::enemyTowerDanger(view, site.x, site.y);
            if (score > bestScore || (score == bestScore &&
                                      (bestId < 0 || site.id < bestId))) {
                bestScore = score;
                bestId = site.id;
            }
        }
        return bestId;
    }

    int chooseTowerSite(const cr011::PublicView& view,
                        const std::vector<OwnTower>& towers,
                        const std::vector<OwnMine>& mines) const {
        int bestId = -1;
        double bestScore = -1e30;
        double desiredX = ownHomeX_ + axisX_ * span_ * 0.18;
        double desiredY = ownHomeY_ + axisY_ * span_ * 0.18;
        if (!towers.empty()) {
            double cx = 0.0;
            double cy = 0.0;
            for (const auto& tower : towers) {
                cx += tower.x;
                cy += tower.y;
            }
            cx /= static_cast<double>(towers.size());
            cy /= static_cast<double>(towers.size());
            desiredX = cx + axisX_ * 190.0;
            desiredY = cy + axisY_ * 190.0;
        }
        desiredX = detail::clampValue(desiredX, 80.0, 1840.0);
        desiredY = detail::clampValue(desiredY, 80.0, 920.0);
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            if (towers.empty() && lastK1Site_ >= 0 && !k1Built_ &&
                site.id == lastK1Site_) {
                continue;
            }
            double nearestTower = 1e9;
            for (const auto& tower : towers) {
                nearestTower = std::min(
                    nearestTower,
                    detail::distance(site.x, site.y, tower.x, tower.y));
            }
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            double score = 0.0;
            if (towers.empty()) {
                double minMine = 1e9;
                for (const auto& mine : mines) {
                    minMine = std::min(
                        minMine,
                        detail::distance(site.x, site.y, mine.x, mine.y));
                }
                if (minMine > 1e8) minMine = 0.0;
                score = -detail::distance(site.x, site.y, desiredX, desiredY) -
                        0.35 * minMine -
                        0.20 * detail::distance(site.x, site.y, ownHomeX_,
                                                ownHomeY_) -
                        500.0 * std::max(0.0, frac - 0.38);
            } else {
                score = -1.4 * std::abs(nearestTower - 300.0) -
                        0.45 * detail::distance(site.x, site.y, desiredX,
                                                desiredY) -
                        0.20 * detail::distance(site.x, site.y, ownHomeX_,
                                                ownHomeY_);
                if (nearestTower > 480.0) {
                    score -= (nearestTower - 480.0) * 2.5;
                }
                if (nearestTower < 160.0) {
                    score -= (160.0 - nearestTower) * 2.0;
                }
            }
            score -= detail::enemyTowerDanger(view, site.x, site.y);
            if (score > bestScore || (score == bestScore &&
                                      (bestId < 0 || site.id < bestId))) {
                bestScore = score;
                bestId = site.id;
            }
        }
        return bestId;
    }

    int chooseRepairTower(const cr011::PublicView& view,
                          const std::vector<OwnTower>& towers) const {
        if (towers.empty()) return -1;
        const cr011::PublicUnit* enemy = detail::findQueen(view, 1);
        int bestId = -1;
        int lowestHp = 1000000;
        for (const auto& tower : towers) {
            if (tower.hp >= 800) continue;
            bool need = tower.hp <= 220 || tower.hp <= 0;
            if (!need && tower.hp <= 380) {
                need = true;
            }
            if (!need) {
                bool enemyNear = false;
                if (enemy != nullptr &&
                    detail::distance(enemy->x, enemy->y, tower.x, tower.y) <
                        340.0) {
                    enemyNear = true;
                }
                if (!enemyNear) {
                    for (const auto& unit : view.units) {
                        if (unit.side != 1) continue;
                        if (detail::distance(unit.x, unit.y, tower.x, tower.y) <
                            static_cast<double>(tower.range > 0 ? tower.range : 260) +
                                150.0) {
                            enemyNear = true;
                            break;
                        }
                    }
                }
                if (enemyNear && tower.hp <= 470) need = true;
            }
            if (need && tower.hp < lowestHp) {
                lowestHp = tower.hp;
                bestId = tower.id;
            }
        }
        return bestId;
    }

    void chooseNewProject(const cr011::PublicView& view) {
        projectKind_ = ProjectKind::None;
        projectSite_ = -1;
        std::vector<OwnMine> mines;
        std::vector<OwnTower> towers;
        collectOwnMines(view, mines);
        collectOwnTowers(view, towers);
        const int kbarCount = countOwnKnightBarracks(view);
        int mineCount = 0;
        int income = 0;
        const bool openingDone = openingMinesComplete(view, mineCount, income);
        (void)mineCount;

        if (!k1Built_ || kbarCount == 0) {
            if (!openingDone) {
                ProjectKind kind = ProjectKind::None;
                int site = -1;
                if (chooseMineProject(view, true, kind, site)) {
                    projectKind_ = kind;
                    projectSite_ = site;
                }
                return;
            }
            const int site = chooseKnightBarracksSite(view);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildKnightBarracks;
                projectSite_ = site;
            }
            return;
        }

        const int repairSite = chooseRepairTower(view, towers);
        if (repairSite >= 0) {
            projectKind_ = ProjectKind::RepairTower;
            projectSite_ = repairSite;
            return;
        }

        if (!openingDone) {
            ProjectKind kind = ProjectKind::None;
            int site = -1;
            if (chooseMineProject(view, true, kind, site)) {
                projectKind_ = kind;
                projectSite_ = site;
            }
            return;
        }

        if (towers.empty()) {
            const int site = chooseTowerSite(view, towers, mines);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildTower;
                projectSite_ = site;
            }
            return;
        }

        if (!firstTrainDone_) {
            int sumCaps = 0;
            for (const auto& mine : mines) sumCaps += mine.cap;
            const int goal = std::min(6, sumCaps);
            if (income < goal) {
                const int upgradeId = chooseUpgradeMineSite(view, goal);
                if (upgradeId >= 0) {
                    projectKind_ = ProjectKind::UpgradeMine;
                    projectSite_ = upgradeId;
                }
            }
            return;
        }

        if (towers.size() < 3U) {
            const int site = chooseTowerSite(view, towers, mines);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildTower;
                projectSite_ = site;
            }
            return;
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

    bool projectStillValid(const cr011::PublicView& view) const {
        if (projectKind_ == ProjectKind::None || projectSite_ < 0) return false;
        const cr011::PublicSite* site = detail::siteById(view, projectSite_);
        if (site == nullptr) return false;
        switch (projectKind_) {
            case ProjectKind::BuildMine:
            case ProjectKind::BuildKnightBarracks:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::UpgradeMine:
                return site->side == 0 && site->kind == 0 &&
                       site->value >= 0 && site->cap >= 0 &&
                       site->value < site->cap;
            case ProjectKind::BuildTower:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::RepairTower:
                return site->side == 0 && site->kind == 1 &&
                       site->value < 800;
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
                return detail::isNeutralEmpty(*site);
            case ProjectKind::UpgradeMine:
                return site->side == 0 && site->kind == 0 &&
                       site->cap >= 0 && site->value >= 0 &&
                       site->value < site->cap;
            case ProjectKind::BuildKnightBarracks:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::BuildTower:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::RepairTower:
                return site->side == 0 && site->kind == 1 &&
                       site->value < 800;
            case ProjectKind::None:
                return false;
        }
        return false;
    }

    cr011::QueenAction buildActionFor(ProjectKind kind, int siteId) const {
        switch (kind) {
            case ProjectKind::BuildMine:
            case ProjectKind::UpgradeMine:
                return cr011::QueenAction::build_at(siteId,
                                                    cr011::BuildKind::Mine);
            case ProjectKind::BuildKnightBarracks:
                return cr011::QueenAction::build_at(
                    siteId, cr011::BuildKind::BarracksKnight);
            case ProjectKind::BuildTower:
            case ProjectKind::RepairTower:
                return cr011::QueenAction::build_at(siteId,
                                                    cr011::BuildKind::Tower);
            case ProjectKind::None:
                break;
        }
        return cr011::QueenAction::wait();
    }

    bool underEnemyTowerFire(const cr011::PublicView& view, double qx,
                             double qy) const {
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

    double nearestEnemyKnight(const cr011::PublicView& view, double qx,
                              double qy) const {
        double nearest = 1e9;
        for (const auto& unit : view.units) {
            if (unit.side != 1 || unit.type != 0) continue;
            nearest = std::min(nearest,
                               detail::distance(qx, qy, unit.x, unit.y));
        }
        return nearest;
    }

    double scoreDefensePoint(const cr011::PublicView& view, double cx,
                             double cy, double anchorX, double anchorY,
                             bool hasAnchor) const {
        double nearest = 0.0;
        const double threat = detail::enemyKnightThreat(view, cx, cy, nearest);
        double score = -2.0 * threat + 1.1 * std::min(nearest, 430.0);
        score -= 1.05 * detail::enemyTowerDanger(view, cx, cy);
        for (const auto& site : view.sites) {
            if (site.side != 0 || site.kind != 1) continue;
            const int range = detail::towerRange(site);
            if (range <= 0) continue;
            const double d = detail::distance(cx, cy, site.x, site.y);
            if (d < static_cast<double>(range) * 0.92) {
                score += 3500.0;
            } else if (d < static_cast<double>(range)) {
                score += 1700.0;
            }
        }
        for (const auto& site : view.sites) {
            if (site.side != 0 || site.kind != 0) continue;
            const double d = detail::distance(cx, cy, site.x, site.y);
            if (d < 240.0) score -= (240.0 - d) * 4.0;
        }
        const double margin =
            std::min(std::min(cx, 1920.0 - cx), std::min(cy, 1000.0 - cy));
        if (margin < 120.0) score -= (120.0 - margin) * 5.0;
        if (hasAnchor) {
            score -= 0.15 * detail::distance(cx, cy, anchorX, anchorY);
        }
        return score;
    }

    cr011::QueenAction kiteAction(const cr011::PublicView& view, double qx,
                                  double qy) const {
        double anchorX = qx;
        double anchorY = qy;
        double anchorRange = 0.0;
        double anchorRadius = 70.0;
        bool hasAnchor = false;
        double bestAnchorScore = -1e30;
        for (const auto& site : view.sites) {
            if (site.side != 0 || site.kind != 1) continue;
            const int range = detail::towerRange(site);
            if (range <= 0) continue;
            const double d = detail::distance(qx, qy, site.x, site.y);
            const double score = static_cast<double>(range) - 0.45 * d;
            if (score > bestAnchorScore) {
                bestAnchorScore = score;
                anchorX = site.x;
                anchorY = site.y;
                anchorRange = static_cast<double>(range);
                anchorRadius = static_cast<double>(site.r);
                hasAnchor = true;
            }
        }
        double bestScore = -1e30;
        double bestX = qx;
        double bestY = qy;
        auto consider = [&](double cx, double cy) {
            const double x = detail::clampValue(cx, 45.0, 1875.0);
            const double y = detail::clampValue(cy, 45.0, 955.0);
            const double score =
                scoreDefensePoint(view, x, y, anchorX, anchorY, hasAnchor);
            if (score > bestScore) {
                bestScore = score;
                bestX = x;
                bestY = y;
            }
        };
        if (hasAnchor) {
            const double minRadius = anchorRadius + 30.5;
            double radius = detail::clampValue(anchorRange * 0.42, minRadius,
                                               170.0);
            if (radius < minRadius) radius = minRadius;
            constexpr int kOrbitPoints = 12;
            for (int i = 0; i < kOrbitPoints; ++i) {
                const double angle =
                    2.0 * detail::kPi * static_cast<double>(i) /
                    static_cast<double>(kOrbitPoints);
                const double ox = anchorX + radius * std::cos(angle);
                const double oy = anchorY + radius * std::sin(angle);
                const double dx = ox - qx;
                const double dy = oy - qy;
                const double d = std::sqrt(dx * dx + dy * dy);
                if (d > 1.0) {
                    const double step = std::min(d, 62.0);
                    consider(qx + dx / d * step, qy + dy / d * step);
                } else {
                    consider(ox, oy);
                }
            }
        }
        constexpr int kDirections = 20;
        for (int i = 0; i < kDirections; ++i) {
            const double angle =
                2.0 * detail::kPi * static_cast<double>(i) /
                static_cast<double>(kDirections);
            consider(qx + 62.0 * std::cos(angle),
                     qy + 62.0 * std::sin(angle));
        }
        return cr011::QueenAction::move(detail::clampInt(bestX, 45, 1875),
                                        detail::clampInt(bestY, 45, 955));
    }

    cr011::QueenAction planQueenAction(const cr011::PublicView& view) {
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        if (own == nullptr) return cr011::QueenAction::wait();
        const double qx = own->x;
        const double qy = own->y;

        const double nearestKnight = nearestEnemyKnight(view, qx, qy);
        const bool danger =
            nearestKnight < 155.0 || underEnemyTowerFire(view, qx, qy);
        if (danger) {
            if (view.touched >= 0) {
                const cr011::PublicSite* touched =
                    detail::siteById(view, view.touched);
                if (touched != nullptr && touched->side == 0 &&
                    touched->kind == 1 && touched->value < 760) {
                    return cr011::QueenAction::build_at(
                        touched->id, cr011::BuildKind::Tower);
                }
            }
            return kiteAction(view, qx, qy);
        }

        if (!projectStillValid(view)) {
            chooseNewProject(view);
        }
        if (projectKind_ != ProjectKind::None) {
            const cr011::PublicSite* site =
                detail::siteById(view, projectSite_);
            if (site != nullptr) {
                if (view.touched == projectSite_ &&
                    buildLegal(view, projectKind_, projectSite_)) {
                    const cr011::QueenAction action =
                        buildActionFor(projectKind_, projectSite_);
                    if (projectKind_ == ProjectKind::BuildKnightBarracks) {
                        lastK1Site_ = projectSite_;
                    }
                    projectKind_ = ProjectKind::None;
                    projectSite_ = -1;
                    return action;
                }
                double tx = site->x;
                double ty = site->y;
                if (projectKind_ == ProjectKind::UpgradeMine ||
                    projectKind_ == ProjectKind::RepairTower) {
                    tx = site->x;
                    ty = site->y;
                }
                return detail::steerToward(view, qx, qy, tx, ty, site->id);
            }
            projectKind_ = ProjectKind::None;
            projectSite_ = -1;
        }

        std::vector<OwnTower> towers;
        collectOwnTowers(view, towers);
        double anchorX = ownHomeX_;
        double anchorY = ownHomeY_;
        if (!towers.empty()) {
            double cx = 0.0;
            double cy = 0.0;
            for (const auto& tower : towers) {
                cx += tower.x;
                cy += tower.y;
            }
            anchorX = cx / static_cast<double>(towers.size());
            anchorY = cy / static_cast<double>(towers.size());
        }
        if (detail::distance(qx, qy, anchorX, anchorY) > 190.0) {
            return detail::steerToward(view, qx, qy, anchorX, anchorY, -1);
        }
        return cr011::QueenAction::wait();
    }

    cr011::TrainAction planTraining(const cr011::PublicView& view) const {
        cr011::TrainAction action;
        const int readySite = firstReadyKnightBarracks(view);
        if (readySite < 0) return action;
        if (view.remaining < 6) return action;
        if (view.gold < 80) return action;

        if (!firstTrainDone_) {
            int mines = 0;
            int income = 0;
            const bool openingDone = openingMinesComplete(view, mines, income);
            if (!openingDone) return action;
            if (mines < 2 || income < 3) return action;
            if (view.turn < 10) return action;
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

    bool initialized_ = false;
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

    ProjectKind projectKind_ = ProjectKind::None;
    int projectSite_ = -1;
    bool k1Built_ = false;
    int lastK1Site_ = -1;
    bool firstTrainDone_ = false;
    bool secondTrainDone_ = false;
    int firstTrainTurn_ = -1;
};

// ---------------------------------------------------------------------------
// SynchronizedProducer
//
// Archetype: protected opening mines near the home economy, an early tower
// covering them, a forward-leaning first Knight barracks, an economically
// gated second Knight barracks, and synchronized legal two-barracks TRAIN
// orders (eight-Knight bursts).  Barracks losses are rebuilt and timers are
// allowed to re-align before simultaneous production resumes.
// ---------------------------------------------------------------------------
class SynchronizedProducer final : public cr011::IOpponent {
public:
    cr011::Decision play(const cr011::PublicView& view) override {
        updateMemory(view);
        cr011::Decision decision;
        decision.train = planTraining(view);
        decision.queen = planQueenAction(view);
        if (!decision.train.sites.empty() && !firstPurchaseDone_) {
            firstPurchaseDone_ = true;
            firstPurchaseTurn_ = view.turn;
        }
        return decision;
    }

private:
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
    };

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

    void rankForwardSites(const cr011::PublicView& view) {
        struct Candidate {
            int id = -1;
            double score = 0.0;
            double x = 0.0;
            double y = 0.0;
        };
        std::vector<Candidate> candidates;
        const double targetX = ownHomeX_ + axisX_ * span_ * 0.30;
        const double targetY = ownHomeY_ + axisY_ * span_ * 0.30;
        for (const auto& site : view.sites) {
            const double frac = detail::forwardFraction(
                site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
            double score =
                -detail::distance(site.x, site.y, targetX, targetY) -
                0.40 * detail::distance(site.x, site.y, ownHomeX_, ownHomeY_);
            const double dEnemy =
                detail::distance(site.x, site.y, enemyHomeX_, enemyHomeY_);
            if (dEnemy < 560.0) score -= (560.0 - dEnemy) * 4.0;
            if (frac < 0.14) score -= (0.14 - frac) * 2600.0;
            if (frac > 0.40) score -= (frac - 0.40) * 3200.0;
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
            forwardRank_.push_back(candidates[static_cast<std::size_t>(
                secondIndex)].id);
        }
        for (const auto& candidate : candidates) {
            if (std::find(forwardRank_.begin(), forwardRank_.end(),
                          candidate.id) == forwardRank_.end()) {
                forwardRank_.push_back(candidate.id);
            }
        }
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
        if (initialized_ && !forwardRanked_ && !view.sites.empty()) {
            rankForwardSites(view);
            forwardRanked_ = true;
        }

        std::vector<unsigned char> currentOwnMine(
            static_cast<std::size_t>(std::max(0, maxId) + 1), 0);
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
        }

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

        int knightBarracks = 0;
        for (const auto& site : view.sites) {
            if (site.side == 0 && detail::isKnightBarracks(site)) {
                ++knightBarracks;
            }
        }
        if (knightBarracks >= 1) hadK1_ = true;
        if (knightBarracks >= 2) hadK2_ = true;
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
                towers.push_back(tower);
            }
        }
        std::sort(towers.begin(), towers.end(),
                  [](const OwnTower& a, const OwnTower& b) { return a.id < b.id; });
    }

    bool isForwardReserved(int siteId) const {
        if (siteId < 0) return false;
        const std::size_t limit = std::min<std::size_t>(2U, forwardRank_.size());
        for (std::size_t i = 0; i < limit; ++i) {
            if (forwardRank_[i] == siteId) return true;
        }
        return false;
    }

    int countOwnKnightBarracks(const cr011::PublicView& view) const {
        int count = 0;
        for (const auto& site : view.sites) {
            if (site.side == 0 && detail::isKnightBarracks(site)) ++count;
        }
        return count;
    }

    bool siteOwnedKnightBarracks(const cr011::PublicView& view, int id) const {
        const cr011::PublicSite* site = detail::siteById(view, id);
        return site != nullptr && site->side == 0 &&
               detail::isKnightBarracks(*site);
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
        if (minesOut < 2) return false;
        const int goal = std::min(3, sumCaps);
        return income >= goal;
    }

    int chooseForwardBarracksSite(const cr011::PublicView& view,
                                  bool wantSecond) const {
        std::vector<int> order;
        auto pushUnique = [&](int id) {
            if (id < 0) return;
            if (std::find(order.begin(), order.end(), id) == order.end()) {
                order.push_back(id);
            }
        };
        if (wantSecond) {
            if (!siteOwnedKnightBarracks(view, lastK2Site_)) {
                pushUnique(lastK2Site_);
            }
            if (!siteOwnedKnightBarracks(view, lastK1Site_)) {
                pushUnique(lastK1Site_);
            }
            if (forwardRank_.size() >= 2U) pushUnique(forwardRank_[1]);
            if (forwardRank_.size() >= 1U) pushUnique(forwardRank_[0]);
        } else {
            pushUnique(lastK1Site_);
            if (forwardRank_.size() >= 1U) pushUnique(forwardRank_[0]);
            if (forwardRank_.size() >= 2U) pushUnique(forwardRank_[1]);
        }
        for (int id : forwardRank_) pushUnique(id);
        for (const auto& site : view.sites) {
            if (detail::isNeutralEmpty(site)) pushUnique(site.id);
        }
        int fallback = -1;
        for (int id : order) {
            const cr011::PublicSite* site = detail::siteById(view, id);
            if (site == nullptr || !detail::isNeutralEmpty(*site)) continue;
            if (siteOwnedKnightBarracks(view, id)) continue;
            if (detail::enemyTowerDanger(view, site->x, site->y) <= 0.0) {
                return id;
            }
            if (fallback < 0) fallback = id;
        }
        return fallback;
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
            const std::size_t id = static_cast<std::size_t>(std::max(0, site.id));
            if (id < depleted_.size() && depleted_[id] != 0U) continue;
            int knownReserve = 220;
            if (id < goldMemory_.size() && goldMemory_[id] >= 0) {
                knownReserve = goldMemory_[id];
                if (knownReserve == 0) continue;
            }
            int knownCap = 2;
            if (id < capMemory_.size() && capMemory_[id] >= 0) {
                knownCap = capMemory_[id];
            }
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
            double score = -0.70 * detail::distance(site.x, site.y, qx, qy) -
                           0.50 * detail::distance(site.x, site.y, ownHomeX_,
                                                   ownHomeY_) -
                           0.35 * detail::distance(site.x, site.y, enemyHomeX_,
                                                   enemyHomeY_) -
                           0.25 * minMine -
                           2600.0 * std::max(0.0, frac - 0.18) -
                           5000.0 * std::max(0.0, frac - 0.35) +
                           0.30 * static_cast<double>(std::min(knownReserve, 250)) +
                           45.0 * static_cast<double>(knownCap);
            score -= detail::enemyTowerDanger(view, site.x, site.y);
            if (score > bestScore || (score == bestScore &&
                                      (bestId < 0 || site.id < bestId))) {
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
            const double score = -detail::distance(mine.x, mine.y, qx, qy) -
                                 0.02 * static_cast<double>(mine.id);
            if (score > bestScore || (score == bestScore &&
                                      (bestId < 0 || mine.id < bestId))) {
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
        if (opening) {
            if (count < 2) {
                const int id = chooseNewMineSite(view, mines);
                if (id >= 0) {
                    kind = ProjectKind::BuildMine;
                    site = id;
                    return true;
                }
                return false;
            }
            const int goal = std::min(3, sumCaps);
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
        int targetIncome = 5;
        if (hadK2_) {
            targetIncome = view.turn >= 120 ? 10 : (view.turn >= 60 ? 8 : 6);
        }
        if (income >= targetIncome && count >= 2) return false;
        if (count < 2) {
            const int id = chooseNewMineSite(view, mines);
            if (id >= 0) {
                kind = ProjectKind::BuildMine;
                site = id;
                return true;
            }
        }
        const int upgradeId = chooseUpgradeMineSite(view, targetIncome);
        if (upgradeId >= 0) {
            kind = ProjectKind::UpgradeMine;
            site = upgradeId;
            return true;
        }
        if (count < 4) {
            const int id = chooseNewMineSite(view, mines);
            if (id >= 0) {
                kind = ProjectKind::BuildMine;
                site = id;
                return true;
            }
        }
        return false;
    }

    int chooseTowerSite(const cr011::PublicView& view,
                        const std::vector<OwnTower>& towers,
                        const std::vector<OwnMine>& mines) const {
        int bestId = -1;
        double bestScore = -1e30;
        double desiredX = ownHomeX_;
        double desiredY = ownHomeY_;
        if (towers.empty()) {
            if (!mines.empty()) {
                double mx = 0.0;
                double my = 0.0;
                for (const auto& mine : mines) {
                    mx += mine.x;
                    my += mine.y;
                }
                mx /= static_cast<double>(mines.size());
                my /= static_cast<double>(mines.size());
                desiredX = 0.55 * mx + 0.45 * ownHomeX_;
                desiredY = 0.55 * my + 0.45 * ownHomeY_;
            }
        } else {
            double cx = 0.0;
            double cy = 0.0;
            for (const auto& tower : towers) {
                cx += tower.x;
                cy += tower.y;
            }
            cx /= static_cast<double>(towers.size());
            cy /= static_cast<double>(towers.size());
            double kx = cx;
            double ky = cy;
            int kcount = 0;
            for (const auto& site : view.sites) {
                if (site.side == 0 && detail::isKnightBarracks(site)) {
                    kx += site.x;
                    ky += site.y;
                    ++kcount;
                }
            }
            if (kcount > 0) {
                kx /= static_cast<double>(kcount + 1);
                ky /= static_cast<double>(kcount + 1);
                desiredX = 0.5 * (cx + kx) + axisX_ * 70.0;
                desiredY = 0.5 * (cy + ky) + axisY_ * 70.0;
            } else {
                desiredX = cx + axisX_ * 190.0;
                desiredY = cy + axisY_ * 190.0;
            }
        }
        desiredX = detail::clampValue(desiredX, 80.0, 1840.0);
        desiredY = detail::clampValue(desiredY, 80.0, 920.0);
        for (const auto& site : view.sites) {
            if (!detail::isNeutralEmpty(site)) continue;
            if (isForwardReserved(site.id)) continue;
            double nearestTower = 1e9;
            for (const auto& tower : towers) {
                nearestTower = std::min(
                    nearestTower,
                    detail::distance(site.x, site.y, tower.x, tower.y));
            }
            double score = 0.0;
            if (towers.empty()) {
                double maxMine = 0.0;
                for (const auto& mine : mines) {
                    maxMine = std::max(
                        maxMine,
                        detail::distance(site.x, site.y, mine.x, mine.y));
                }
                const double frac = detail::forwardFraction(
                    site.x, site.y, ownHomeX_, ownHomeY_, axisX_, axisY_, span_);
                score = -detail::distance(site.x, site.y, desiredX, desiredY) -
                        0.20 * maxMine -
                        400.0 * std::max(0.0, frac - 0.30);
            } else {
                score = -1.4 * std::abs(nearestTower - 300.0) -
                        0.5 * detail::distance(site.x, site.y, desiredX,
                                               desiredY) -
                        0.15 * detail::distance(site.x, site.y, ownHomeX_,
                                                ownHomeY_);
                if (nearestTower > 480.0) {
                    score -= (nearestTower - 480.0) * 2.5;
                }
                if (nearestTower < 150.0) {
                    score -= (150.0 - nearestTower) * 2.5;
                }
            }
            score -= detail::enemyTowerDanger(view, site.x, site.y);
            if (score > bestScore || (score == bestScore &&
                                      (bestId < 0 || site.id < bestId))) {
                bestScore = score;
                bestId = site.id;
            }
        }
        return bestId;
    }

    int chooseRepairTower(const cr011::PublicView& view,
                          const std::vector<OwnTower>& towers) const {
        if (towers.empty()) return -1;
        const cr011::PublicUnit* enemy = detail::findQueen(view, 1);
        int bestId = -1;
        int lowestHp = 1000000;
        for (const auto& tower : towers) {
            if (tower.hp >= 800) continue;
            bool need = tower.hp <= 210 || tower.hp <= 0;
            if (!need && tower.hp <= 380) {
                need = true;
            }
            if (!need) {
                bool enemyNear = false;
                if (enemy != nullptr &&
                    detail::distance(enemy->x, enemy->y, tower.x, tower.y) <
                        320.0) {
                    enemyNear = true;
                }
                if (!enemyNear) {
                    for (const auto& unit : view.units) {
                        if (unit.side != 1) continue;
                        if (detail::distance(unit.x, unit.y, tower.x, tower.y) <
                            static_cast<double>(tower.range > 0 ? tower.range : 260) +
                                140.0) {
                            enemyNear = true;
                            break;
                        }
                    }
                }
                if (enemyNear && tower.hp <= 450) need = true;
            }
            if (need && tower.hp < lowestHp) {
                lowestHp = tower.hp;
                bestId = tower.id;
            }
        }
        return bestId;
    }

    void chooseNewProject(const cr011::PublicView& view) {
        projectKind_ = ProjectKind::None;
        projectSite_ = -1;
        std::vector<OwnMine> mines;
        std::vector<OwnTower> towers;
        collectOwnMines(view, mines);
        collectOwnTowers(view, towers);
        int mineCount = 0;
        int income = 0;
        const bool openingDone = openingMinesComplete(view, mineCount, income);
        const int kbarCount = countOwnKnightBarracks(view);

        if (!hadK1_ && kbarCount == 0) {
            if (!openingDone) {
                ProjectKind kind = ProjectKind::None;
                int site = -1;
                if (chooseMineProject(view, true, kind, site)) {
                    projectKind_ = kind;
                    projectSite_ = site;
                }
                return;
            }
            if (towers.empty()) {
                const int site = chooseTowerSite(view, towers, mines);
                if (site >= 0) {
                    projectKind_ = ProjectKind::BuildTower;
                    projectSite_ = site;
                }
                return;
            }
            const int site = chooseForwardBarracksSite(view, false);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildKnightBarracks;
                projectSite_ = site;
                projectIsSecond_ = false;
            }
            return;
        }

        if (kbarCount == 0) {
            const int site = chooseForwardBarracksSite(view, false);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildKnightBarracks;
                projectSite_ = site;
                projectIsSecond_ = false;
            }
            return;
        }

        if (hadK2_ && kbarCount < 2) {
            const int site = chooseForwardBarracksSite(view, true);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildKnightBarracks;
                projectSite_ = site;
                projectIsSecond_ = true;
            }
            return;
        }

        const int repairSite = chooseRepairTower(view, towers);
        if (repairSite >= 0) {
            projectKind_ = ProjectKind::RepairTower;
            projectSite_ = repairSite;
            return;
        }

        if (!openingDone || mineCount < 2 || income < 3) {
            ProjectKind kind = ProjectKind::None;
            int site = -1;
            if (chooseMineProject(view, true, kind, site)) {
                projectKind_ = kind;
                projectSite_ = site;
                return;
            }
        }

        if (towers.empty()) {
            const int site = chooseTowerSite(view, towers, mines);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildTower;
                projectSite_ = site;
            }
            return;
        }

        if (income < 4) {
            ProjectKind kind = ProjectKind::None;
            int site = -1;
            if (chooseMineProject(view, false, kind, site)) {
                projectKind_ = kind;
                projectSite_ = site;
            }
            return;
        }

        if (!hadK2_) {
            const bool sustainable =
                firstPurchaseDone_ && income >= 4 && mineCount >= 2;
            if (sustainable) {
                const int site = chooseForwardBarracksSite(view, true);
                if (site >= 0) {
                    projectKind_ = ProjectKind::BuildKnightBarracks;
                    projectSite_ = site;
                    projectIsSecond_ = true;
                    return;
                }
            }
            ProjectKind kind = ProjectKind::None;
            int site = -1;
            if (chooseMineProject(view, false, kind, site)) {
                projectKind_ = kind;
                projectSite_ = site;
                return;
            }
            if (income >= 4) {
                const int k2 = chooseForwardBarracksSite(view, true);
                if (k2 >= 0) {
                    projectKind_ = ProjectKind::BuildKnightBarracks;
                    projectSite_ = k2;
                    projectIsSecond_ = true;
                }
            }
            return;
        }

        {
            ProjectKind kind = ProjectKind::None;
            int site = -1;
            if (chooseMineProject(view, false, kind, site)) {
                projectKind_ = kind;
                projectSite_ = site;
                return;
            }
        }

        if (towers.size() < 3U) {
            const int site = chooseTowerSite(view, towers, mines);
            if (site >= 0) {
                projectKind_ = ProjectKind::BuildTower;
                projectSite_ = site;
            }
            return;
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

    bool projectStillValid(const cr011::PublicView& view) const {
        if (projectKind_ == ProjectKind::None || projectSite_ < 0) return false;
        const cr011::PublicSite* site = detail::siteById(view, projectSite_);
        if (site == nullptr) return false;
        switch (projectKind_) {
            case ProjectKind::BuildMine:
            case ProjectKind::BuildKnightBarracks:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::UpgradeMine:
                return site->side == 0 && site->kind == 0 &&
                       site->value >= 0 && site->cap >= 0 &&
                       site->value < site->cap;
            case ProjectKind::BuildTower:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::RepairTower:
                return site->side == 0 && site->kind == 1 &&
                       site->value < 800;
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
                return detail::isNeutralEmpty(*site);
            case ProjectKind::UpgradeMine:
                return site->side == 0 && site->kind == 0 &&
                       site->cap >= 0 && site->value >= 0 &&
                       site->value < site->cap;
            case ProjectKind::BuildKnightBarracks:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::BuildTower:
                return detail::isNeutralEmpty(*site);
            case ProjectKind::RepairTower:
                return site->side == 0 && site->kind == 1 &&
                       site->value < 800;
            case ProjectKind::None:
                return false;
        }
        return false;
    }

    cr011::QueenAction buildActionFor(ProjectKind kind, int siteId) const {
        switch (kind) {
            case ProjectKind::BuildMine:
            case ProjectKind::UpgradeMine:
                return cr011::QueenAction::build_at(siteId,
                                                    cr011::BuildKind::Mine);
            case ProjectKind::BuildKnightBarracks:
                return cr011::QueenAction::build_at(
                    siteId, cr011::BuildKind::BarracksKnight);
            case ProjectKind::BuildTower:
            case ProjectKind::RepairTower:
                return cr011::QueenAction::build_at(siteId,
                                                    cr011::BuildKind::Tower);
            case ProjectKind::None:
                break;
        }
        return cr011::QueenAction::wait();
    }

    bool underEnemyTowerFire(const cr011::PublicView& view, double qx,
                             double qy) const {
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

    double nearestEnemyKnight(const cr011::PublicView& view, double qx,
                              double qy) const {
        double nearest = 1e9;
        for (const auto& unit : view.units) {
            if (unit.side != 1 || unit.type != 0) continue;
            nearest = std::min(nearest,
                               detail::distance(qx, qy, unit.x, unit.y));
        }
        return nearest;
    }

    cr011::QueenAction advanceToward(const cr011::PublicView& view, double qx,
                                     double qy, double tx, double ty,
                                     int targetSiteId) const {
        return detail::steerToward(view, qx, qy, tx, ty, targetSiteId);
    }

    double evaluateDefensePoint(const cr011::PublicView& view, double cx,
                                double cy, double anchorX, double anchorY,
                                bool hasAnchor) const {
        double nearest = 0.0;
        const double threat = detail::enemyKnightThreat(view, cx, cy, nearest);
        double score = -2.1 * threat + 1.15 * std::min(nearest, 420.0);
        score -= 1.1 * detail::enemyTowerDanger(view, cx, cy);
        for (const auto& site : view.sites) {
            if (site.side != 0 || site.kind != 1) continue;
            const int range = detail::towerRange(site);
            if (range <= 0) continue;
            const double d = detail::distance(cx, cy, site.x, site.y);
            if (d < static_cast<double>(range) * 0.92) {
                score += 3500.0;
            } else if (d < static_cast<double>(range)) {
                score += 1700.0;
            }
        }
        for (const auto& site : view.sites) {
            if (site.side != 0 || site.kind != 0) continue;
            const double d = detail::distance(cx, cy, site.x, site.y);
            if (d < 230.0) score -= (230.0 - d) * 4.0;
        }
        const double margin =
            std::min(std::min(cx, 1920.0 - cx), std::min(cy, 1000.0 - cy));
        if (margin < 120.0) score -= (120.0 - margin) * 5.0;
        if (hasAnchor) {
            score -= 0.15 * detail::distance(cx, cy, anchorX, anchorY);
        }
        return score;
    }

    cr011::QueenAction orbitalDefenseAction(const cr011::PublicView& view,
                                            double qx, double qy) const {
        double anchorX = qx;
        double anchorY = qy;
        double anchorRange = 0.0;
        double anchorRadius = 70.0;
        bool hasAnchor = false;
        double bestAnchor = -1e30;
        for (const auto& site : view.sites) {
            if (site.side != 0 || site.kind != 1) continue;
            const int range = detail::towerRange(site);
            if (range <= 0) continue;
            const double d = detail::distance(qx, qy, site.x, site.y);
            const double score = -0.5 * d + 0.25 * static_cast<double>(range);
            if (score > bestAnchor) {
                bestAnchor = score;
                anchorX = site.x;
                anchorY = site.y;
                anchorRange = static_cast<double>(range);
                anchorRadius = static_cast<double>(site.r);
                hasAnchor = true;
            }
        }
        double bestScore = -1e30;
        double bestX = qx;
        double bestY = qy;
        auto consider = [&](double cx, double cy) {
            const double x = detail::clampValue(cx, 45.0, 1875.0);
            const double y = detail::clampValue(cy, 45.0, 955.0);
            const double score = evaluateDefensePoint(view, x, y, anchorX,
                                                      anchorY, hasAnchor);
            if (score > bestScore) {
                bestScore = score;
                bestX = x;
                bestY = y;
            }
        };
        if (hasAnchor) {
            const double minRadius = anchorRadius + 30.5;
            double radius = detail::clampValue(anchorRange * 0.42, minRadius,
                                               170.0);
            if (radius < minRadius) radius = minRadius;
            constexpr int kOrbitPoints = 12;
            for (int i = 0; i < kOrbitPoints; ++i) {
                const double angle =
                    2.0 * detail::kPi * static_cast<double>(i) /
                    static_cast<double>(kOrbitPoints);
                const double ox = anchorX + radius * std::cos(angle);
                const double oy = anchorY + radius * std::sin(angle);
                const double dx = ox - qx;
                const double dy = oy - qy;
                const double d = std::sqrt(dx * dx + dy * dy);
                if (d > 1.0) {
                    const double step = std::min(d, 62.0);
                    consider(qx + dx / d * step, qy + dy / d * step);
                } else {
                    consider(ox, oy);
                }
            }
        }
        constexpr int kRadialPoints = 18;
        for (int i = 0; i < kRadialPoints; ++i) {
            const double angle =
                2.0 * detail::kPi * static_cast<double>(i) /
                static_cast<double>(kRadialPoints);
            consider(qx + 62.0 * std::cos(angle), qy + 62.0 * std::sin(angle));
        }
        return cr011::QueenAction::move(detail::clampInt(bestX, 45, 1875),
                                        detail::clampInt(bestY, 45, 955));
    }

    cr011::QueenAction planQueenAction(const cr011::PublicView& view) {
        const cr011::PublicUnit* own = detail::findQueen(view, 0);
        if (own == nullptr) return cr011::QueenAction::wait();
        const double qx = own->x;
        const double qy = own->y;
        const double nearKnight = nearestEnemyKnight(view, qx, qy);
        if (nearKnight < 150.0 || underEnemyTowerFire(view, qx, qy)) {
            if (view.touched >= 0) {
                const cr011::PublicSite* touched =
                    detail::siteById(view, view.touched);
                if (touched != nullptr && touched->side == 0 &&
                    touched->kind == 1 && touched->value < 760) {
                    return cr011::QueenAction::build_at(
                        touched->id, cr011::BuildKind::Tower);
                }
            }
            return orbitalDefenseAction(view, qx, qy);
        }

        if (!projectStillValid(view)) {
            chooseNewProject(view);
        }
        if (projectKind_ != ProjectKind::None) {
            const cr011::PublicSite* site =
                detail::siteById(view, projectSite_);
            if (site != nullptr) {
                if (view.touched == projectSite_ &&
                    buildLegal(view, projectKind_, projectSite_)) {
                    const cr011::QueenAction action =
                        buildActionFor(projectKind_, projectSite_);
                    if (projectKind_ ==
                        ProjectKind::BuildKnightBarracks) {
                        if (projectIsSecond_) {
                            lastK2Site_ = projectSite_;
                            hadK2_ = true;
                        } else {
                            lastK1Site_ = projectSite_;
                            hadK1_ = true;
                        }
                    }
                    projectKind_ = ProjectKind::None;
                    projectSite_ = -1;
                    projectIsSecond_ = false;
                    return action;
                }
                return advanceToward(view, qx, qy, site->x, site->y, site->id);
            }
            projectKind_ = ProjectKind::None;
            projectSite_ = -1;
            projectIsSecond_ = false;
        }

        std::vector<OwnTower> towers;
        collectOwnTowers(view, towers);
        double anchorX = ownHomeX_;
        double anchorY = ownHomeY_;
        if (!towers.empty()) {
            double cx = 0.0;
            double cy = 0.0;
            for (const auto& tower : towers) {
                cx += tower.x;
                cy += tower.y;
            }
            anchorX = cx / static_cast<double>(towers.size());
            anchorY = cy / static_cast<double>(towers.size());
        }
        if (detail::distance(qx, qy, anchorX, anchorY) > 180.0) {
            return advanceToward(view, qx, qy, anchorX, anchorY, -1);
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
            }
            return action;
        }
        if (ready.size() >= 1U && view.gold >= 80) {
            if (!firstPurchaseDone_) {
                action.sites.push_back(ready[0]);
            } else if (hadK2_) {
                action.sites.push_back(ready[0]);
            } else if (firstPurchaseTurn_ >= 0 &&
                       view.turn >= firstPurchaseTurn_ + 28) {
                action.sites.push_back(ready[0]);
            }
        }
        return action;
    }

    bool initialized_ = false;
    bool forwardRanked_ = false;
    int firstPurchaseTurn_ = -1;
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
    std::vector<int> forwardRank_;

    ProjectKind projectKind_ = ProjectKind::None;
    int projectSite_ = -1;
    bool projectIsSecond_ = false;
    bool hadK1_ = false;
    bool hadK2_ = false;
    bool firstPurchaseDone_ = false;
    int lastK1Site_ = -1;
    int lastK2Site_ = -1;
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
