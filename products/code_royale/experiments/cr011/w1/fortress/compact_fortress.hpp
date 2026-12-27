// CR-011 Wave 1 · DS-1B — Compact explicit-MOVE Boss-style fortress opponent.
//
// Original public-observation-only policy. It imports only the frozen
// PublicView contract from Wave 0 and uses standard-library algorithms.
// It never sees simulator internals, seeds, hidden reserves or enemy gold.
//
// Design summary:
//   * Static site geometry and observed site caps/gold are remembered from
//     PublicView messages only.
//   * Every construction project is reached with explicit MOVE commands routed
//     around site disks and enemy tower ranges. BUILD is only emitted when the
//     View's touched site is the project target and the build is legal.
//   * Opening: T1 mine, second early mine with safe upgrades, compact three-
//     tower triangle, home-side Knight barracks, Knight-only production.
//   * Mid/late game: depleted/lost-mine detection, in-place upgrades toward
//     site caps, projected-income mine replacement, batched tower repair, an
//     orbital/continued-heading tactical kiting evaluator with emergency
//     repair/tower options that prefers overlapping friendly coverage, a
//     forward second Knight barracks, and sustained Knight-only pressure.
#pragma once

#include "../../w0/contracts/public_view.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <map>
#include <utility>
#include <vector>

namespace cr011::opponents::fortress {

class CompactFortressBoss : public cr011::IPolicy {
public:
    cr011::Decision play(const cr011::PublicView& view) override {
        cr011::Decision decision;
        if (view.sites.empty()) return decision;

        ingest(view);
        if (!planned_ && view.turn >= 1) planOpening(view);
        verifyPending(view);

        const double qx = ownQueenX(view);
        const double qy = ownQueenY(view);
        if (qx < -1e8) {
            fillTrain(view, decision.train);
            return decision;
        }

        fillTrain(view, decision.train);

        bool openingComplete = true;
        for (int i = 0; i < 3; ++i)
            if (towerSite_[static_cast<std::size_t>(i)] >= 0 &&
                !towerBuilt_[static_cast<std::size_t>(i)])
                openingComplete = false;

        const double ownHp = ownQueenHp(view);
        // Critical defensive construction: if the queen is already touching a
        // legal tower/K1 target, finish it rather than abandoning the build
        // under pressure.
        if (project_.active() && ownHp > 8.0 &&
            (project_.kind == Goal::TowerNew ||
             project_.kind == Goal::KnightBarracks) &&
            view.touched == project_.site) {
            const PublicSite* target = findSite(view, project_.site);
            if (target && isLegalFor(project_.kind, *target, view)) {
                issueBuild(decision, *target);
                return decision;
            }
        }

        const double nearest = nearestEnemyKnight(view, qx, qy);
        bool inFriendlyCover = false;
        int friendlyTowerCount = 0;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1 && s.value > 0) {
                ++friendlyTowerCount;
                const double range =
                    s.sub > 0 ? static_cast<double>(s.sub)
                              : rangeFromHp(s.value, s.r);
                if (dist(qx, qy, s.x, s.y) <= range) inFriendlyCover = true;
            }
        }
        // Finish an in-place mine upgrade whenever the Queen is already
        // touching the mine and no Knight is on top of her; this keeps
        // upgrades flowing during brief lulls instead of abandoning them at
        // the first distant threat.
        if (view.touched >= 0 && view.remaining >= 12 && ownHp > 20.0 &&
            nearest > 180.0) {
            const PublicSite* ts = findSite(view, view.touched);
            if (ts && ts->side == 0 && ts->kind == 0 &&
                legalMineUpgrade(*ts) &&
                !onCooldown(ts->id, Goal::MineUpgrade, view.turn)) {
                Project p = makeProject(view, qx, qy, Goal::MineUpgrade, ts->id);
                if (p.active()) {
                    project_ = p;
                    issueBuild(decision, *ts);
                    return decision;
                }
            }
        }

        double defenseRange;
        if (!openingComplete) {
            defenseRange = ownHp <= 15.0 ? 160.0 : 95.0;
        } else if (ownHp <= 22.0) {
            defenseRange = 430.0;
        } else if (friendlyTowerCount == 0) {
            defenseRange = 300.0;
        } else if (!inFriendlyCover) {
            defenseRange = 430.0;
        } else {
            defenseRange = 400.0;
        }
        if (nearest <= defenseRange) {
            decision.queen = chooseDefense(view, qx, qy);
            return decision;
        }

        const Ctx preCtx = analyze(view);
        if (openingComplete && preCtx.nearestTowerSite >= 0 &&
            preCtx.nearestTowerHp <= 300 && view.remaining >= 8 &&
            project_.active() && project_.kind != Goal::TowerRepair &&
            project_.kind != Goal::TowerNew) {
            project_ = Project{};
        }

        const int siegeSite = siegeTowerSite(view);
        if (siegeSite >= 0) {
            const PublicSite* ss = findSite(view, siegeSite);
            if (ss && legalTowerRepair(*ss)) {
                if (project_.active() && project_.kind == Goal::TowerRepair &&
                    project_.site == siegeSite) {
                    project_.targetHp = std::max(project_.targetHp, 800);
                } else {
                    Project p;
                    p.kind = Goal::TowerRepair;
                    p.site = siegeSite;
                    p.startedTurn = view.turn;
                    p.lastProgressTurn = view.turn;
                    p.targetHp = 800;
                    chooseApproach(view, qx, qy, p, false);
                    project_ = p;
                }
            }
        }

        // Continue or select a construction project. At most a few retries if a
        // project is abandoned immediately because its site became invalid.
        for (int attempt = 0; attempt < 4; ++attempt) {
            if (!project_.active()) {
                project_ = selectProject(view, qx, qy);
                if (!project_.active()) break;
            }

            const PublicSite* target = findSite(view, project_.site);
            if (!target) {
                abandonProject(view.turn, project_.site, project_.kind);
                project_ = Project{};
                continue;
            }
            if (project_.kind == Goal::TowerRepair && target->side == 0 &&
                target->kind == 1 &&
                (target->value + 4 >= project_.targetHp || target->value >= 790)) {
                project_ = Project{};
                continue;
            }
            const bool legal = isLegalFor(project_.kind, *target, view);
            if (!legal) {
                if (view.touched == project_.site) {
                    abandonProject(view.turn, project_.site, project_.kind);
                    project_ = Project{};
                    continue;
                }
                // While travelling the target may temporarily look invalid
                // (e.g. an enemy-built site); abandon only when definitively
                // unusable.
                if (isPermanentlyBlocked(project_.kind, *target)) {
                    abandonProject(view.turn, project_.site, project_.kind);
                    project_ = Project{};
                    continue;
                }
            }

            if (view.touched == project_.site && legal) {
                issueBuild(decision, *target);
                return decision;
            }

            // If the route is being slowed repeatedly, re-pick the approach
            // angle once and then abandon with a cooldown.
            if (project_.stalledTurns >= 3 && !project_.rerouted) {
                chooseApproach(view, qx, qy, project_, true);
                project_.rerouted = true;
                project_.stalledTurns = 0;
                project_.bestDist = 1e30;
            } else if (project_.stalledTurns >= 6) {
                abandonProject(view.turn, project_.site, project_.kind);
                project_ = Project{};
                continue;
            }

            decision.queen = moveToward(view, qx, qy, project_.ax, project_.ay);
            updateProjectProgress(view, qx, qy);
            return decision;
        }

        decision.queen = idleAction(view, qx, qy);
        return decision;
    }

private:
    enum class Goal : int {
        None = 0,
        MineNew = 1,
        MineUpgrade = 2,
        TowerNew = 3,
        TowerRepair = 4,
        KnightBarracks = 5,
    };

    struct Geom {
        int id = -1;
        double x = 0.0;
        double y = 0.0;
        int r = 0;
    };

    struct SiteMem {
        int cap = -1;
        int gold = -1;
        int kind = -1;
        int side = -1;
        int losses = 0;
        int lastLossTurn = -1000;
        bool seen = false;
    };

    struct Project {
        Goal kind = Goal::None;
        int site = -1;
        double ax = 0.0;
        double ay = 0.0;
        int startedTurn = 0;
        int lastProgressTurn = 0;
        double bestDist = 1e30;
        int stalledTurns = 0;
        int moveTurns = 0;
        int targetHp = 0;
        int failedBuilds = 0;
        bool rerouted = false;
        bool active() const { return kind != Goal::None; }
    };

    struct Pending {
        Goal kind = Goal::None;
        int site = -1;
        int prevValue = 0;
    };

    struct NavNode {
        double x = 0.0;
        double y = 0.0;
    };

    struct NavEdge {
        int to = -1;
        double len = 0.0;
    };

    struct Route {
        bool valid = false;
        double goalX = 0.0;
        double goalY = 0.0;
        int idx = 0;
        std::vector<NavNode> pts;
    };

    struct Ctx {
        int income = 0;
        int mineCount = 0;
        int towerCount = 0;
        long long future30 = 0;
        bool ownK1 = false;
        int knightBarracks = 0;
        int nearestTowerHp = 10000;
        int nearestTowerSite = -1;
    };

    static constexpr double kPi = 3.14159265358979323846;
    static constexpr double kQueenSpeed = 60.0;
    static constexpr double kKnightSpeed = 100.0;

    // Persistent public-observation memory.
    bool planned_ = false;
    std::vector<Geom> geom_;
    std::vector<SiteMem> mem_;
    std::map<int, std::pair<int, int>> prevOwnMines_; // site -> (gold, rate)
    std::map<int, int> prevOwnTowerHp_;
    std::map<int, int> cooldown_;                     // site*8+goal -> until turn
    std::map<int, int> lostMineCount_;
    int ownTrainCount_ = 0;
    int towerDamagedSite_ = -1;

    int homeX_ = 0;
    int homeY_ = 0;
    int guardX_ = 0;
    int guardY_ = 0;
    double guardDx_ = 0.0;
    double guardDy_ = 0.0;

    int m1_ = -1;
    int m2_ = -1;
    int k1_ = -1;
    int k2_ = -1;
    std::array<int, 3> towerSite_{-1, -1, -1};
    std::array<bool, 3> towerBuilt_{-false, false, false};
    std::vector<int> extraTowerSite_;
    std::vector<bool> extraTowerBuilt_;
    bool k1Built_ = false;
    bool m1Built_ = false;
    bool m2Built_ = false;

    Project project_;
    Pending pending_;
    int lastPlannedTurn_ = -1000;
    int recoveryUntil_ = -1000;
    int recoverySite_ = -1;

    // Cached static visibility graph over site obstacle rings.
    std::vector<NavNode> navNodes_;
    std::vector<std::vector<NavEdge>> navAdj_;
    Route route_;

    // ---------------------------------------------------------------------
    // Geometry helpers
    // ---------------------------------------------------------------------
    static double dist(double ax, double ay, double bx, double by) {
        const double dx = ax - bx;
        const double dy = ay - by;
        return std::sqrt(dx * dx + dy * dy);
    }
    static double clampd(double v, double lo, double hi) {
        return v < lo ? lo : (v > hi ? hi : v);
    }
    static int iround(double v) { return static_cast<int>(std::floor(v + 0.5)); }
    static int clampInt(int v, int lo, int hi) {
        return v < lo ? lo : (v > hi ? hi : v);
    }
    static double rangeFromHp(int hp, int r) {
        if (hp <= 0) return 0.0;
        const double v = (1000.0 * static_cast<double>(hp) +
                          kPi * static_cast<double>(r) * r) /
                         kPi;
        return std::floor(std::sqrt(v));
    }
    static int centerBonusCap(double x, double y) {
        const double dx = x - 960.0;
        const double dy = y - 500.0;
        const double d2 = dx * dx + dy * dy;
        int bonus = 0;
        if (d2 < 500.0 * 500.0) ++bonus;
        if (d2 < 200.0 * 200.0) ++bonus;
        return bonus;
    }
    static int centerBonusGold(double x, double y) {
        return 50 * centerBonusCap(x, y);
    }

    static const PublicSite* findSite(const PublicView& v, int id) {
        if (id < 0) return nullptr;
        for (const auto& s : v.sites)
            if (s.id == id) return &s;
        return nullptr;
    }

    static bool findOwnQueen(const PublicView& v, double& x, double& y, int& hp) {
        for (const auto& u : v.units) {
            if (u.side == 0 && u.type == -1) {
                x = u.x;
                y = u.y;
                hp = u.hp;
                return true;
            }
        }
        return false;
    }
    static double ownQueenX(const PublicView& v) {
        double x = 0, y = 0;
        int hp = 0;
        return findOwnQueen(v, x, y, hp) ? x : -1e9;
    }
    static double ownQueenY(const PublicView& v) {
        double x = 0, y = 0;
        int hp = 0;
        return findOwnQueen(v, x, y, hp) ? y : -1e9;
    }
    static double ownQueenHp(const PublicView& v) {
        double x = 0, y = 0;
        int hp = 0;
        return findOwnQueen(v, x, y, hp) ? static_cast<double>(hp) : 0.0;
    }
    static bool findEnemyQueen(const PublicView& v, double& x, double& y) {
        for (const auto& u : v.units) {
            if (u.side == 1 && u.type == -1) {
                x = u.x;
                y = u.y;
                return true;
            }
        }
        x = 960.0;
        y = 500.0;
        return false;
    }

    double nearestEnemyKnight(const PublicView& v, double qx, double qy) const {
        double best = 1e9;
        for (const auto& u : v.units) {
            if (u.side == 1 && u.type == 0) {
                best = std::min(best, dist(u.x, u.y, qx, qy));
            }
        }
        return best;
    }

    bool isDepletedMemory(int siteId) const {
        if (siteId < 0 || static_cast<std::size_t>(siteId) >= mem_.size())
            return false;
        const SiteMem& m = mem_[static_cast<std::size_t>(siteId)];
        return m.gold == 0 && m.seen;
    }

    // ---------------------------------------------------------------------
    // Observation ingestion and planning
    // ---------------------------------------------------------------------
    void ingest(const PublicView& view) {
        int maxId = -1;
        for (const auto& s : view.sites) maxId = std::max(maxId, s.id);
        if (static_cast<int>(geom_.size()) <= maxId) geom_.resize(maxId + 1);
        if (static_cast<int>(mem_.size()) <= maxId) mem_.resize(maxId + 1);

        for (const auto& s : view.sites) {
            geom_[static_cast<std::size_t>(s.id)] =
                Geom{s.id, s.x, s.y, s.r};
            SiteMem& m = mem_[static_cast<std::size_t>(s.id)];
            if (s.cap >= 0) m.cap = s.cap;
            if (s.gold >= 0) m.gold = s.gold;
            m.kind = s.kind;
            m.side = s.side;
            m.seen = true;
        }

        // Detect destroyed (not naturally exhausted) own mines.
        std::map<int, std::pair<int, int>> currentOwnMines;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 0) {
                currentOwnMines[s.id] = {std::max(0, s.gold), std::max(0, s.value)};
            }
        }
        for (const auto& entry : prevOwnMines_) {
            const int id = entry.first;
            if (currentOwnMines.find(id) == currentOwnMines.end()) {
                const int prevGold = entry.second.first;
                const int prevRate = entry.second.second;
                // A mine with more than one turn of reserve left that vanished
                // was demolished by an enemy unit; exhausted mines are not raid
                // losses.
                if (prevGold > prevRate || prevRate <= 0) {
                    SiteMem& m = mem_[static_cast<std::size_t>(id)];
                    m.losses += 1;
                    m.lastLossTurn = view.turn;
                    lostMineCount_[id] += 1;
                    recoverySite_ = id;
                    recoveryUntil_ = view.turn + 30;
                } else {
                    // The mine produced its final gold and cleared naturally:
                    // remember the site as depleted so later rebuild scoring
                    // does not travel to an empty site whose reserve is
                    // hidden until arrival.
                    SiteMem& m = mem_[static_cast<std::size_t>(id)];
                    m.gold = 0;
                    m.kind = -1;
                    m.side = -1;
                }
            }
        }
        prevOwnMines_ = std::move(currentOwnMines);

        towerDamagedSite_ = -1;
        std::map<int, int> currentTowers;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1) {
                currentTowers[s.id] = s.value;
                auto it = prevOwnTowerHp_.find(s.id);
                if (it != prevOwnTowerHp_.end() &&
                    it->second - s.value > 12 && s.value > 0) {
                    towerDamagedSite_ = s.id;
                }
            }
        }
        prevOwnTowerHp_ = std::move(currentTowers);
    }

    bool legalMineNew(const PublicSite& s) const {
        if (s.side == 1) return false;
        if (s.kind != -1) return false;
        if (s.gold == 0) return false;
        if (isDepletedMemory(s.id)) return false;
        return true;
    }
    bool legalMineUpgrade(const PublicSite& s) const {
        if (s.side != 0 || s.kind != 0) return false;
        if (s.gold <= 0) return false;
        if (s.cap <= 0 || s.value < 0) return false;
        return s.value < s.cap;
    }
    bool legalTowerNew(const PublicSite& s) const {
        return s.side != 1 && s.kind == -1;
    }
    bool legalTowerRepair(const PublicSite& s) const {
        return s.side == 0 && s.kind == 1 && s.value < 790;
    }
    bool legalKnightBarracks(const PublicSite& s) const {
        return s.side != 1 && s.kind == -1;
    }

    bool isLegalFor(Goal g, const PublicSite& s, const PublicView& view) const {
        (void)view;
        switch (g) {
            case Goal::MineNew: return legalMineNew(s);
            case Goal::MineUpgrade: return legalMineUpgrade(s);
            case Goal::TowerNew: return legalTowerNew(s);
            case Goal::TowerRepair: return legalTowerRepair(s);
            case Goal::KnightBarracks: return legalKnightBarracks(s);
            case Goal::None: return false;
        }
        return false;
    }

    bool isPermanentlyBlocked(Goal g, const PublicSite& s) const {
        switch (g) {
            case Goal::MineNew:
            case Goal::TowerNew:
            case Goal::KnightBarracks:
                return s.side == 1;
            case Goal::MineUpgrade:
                return s.side == 1 || s.kind == 1 || s.kind == 2;
            case Goal::TowerRepair:
                return s.side == 1 || s.kind == 0 || s.kind == 2;
            case Goal::None:
                return true;
        }
        return true;
    }

    int cooldownKey(int site, Goal g) const {
        return site * 8 + static_cast<int>(g);
    }
    bool onCooldown(int site, Goal g, int turn) const {
        auto it = cooldown_.find(cooldownKey(site, g));
        return it != cooldown_.end() && it->second > turn;
    }

    double expectedCap(const PublicSite& s) const {
        if (s.cap >= 0) return static_cast<double>(s.cap);
        if (s.id >= 0 && static_cast<std::size_t>(s.id) < mem_.size() &&
            mem_[static_cast<std::size_t>(s.id)].cap >= 0) {
            return static_cast<double>(mem_[static_cast<std::size_t>(s.id)].cap);
        }
        return 2.0 + centerBonusCap(s.x, s.y);
    }
    double expectedReserve(const PublicSite& s) const {
        if (s.gold >= 0) return static_cast<double>(s.gold);
        if (s.id >= 0 && static_cast<std::size_t>(s.id) < mem_.size() &&
            mem_[static_cast<std::size_t>(s.id)].gold >= 0) {
            return static_cast<double>(mem_[static_cast<std::size_t>(s.id)].gold);
        }
        return 225.0 + centerBonusGold(s.x, s.y);
    }

    void planOpening(const PublicView& view) {
        planned_ = true;
        double qx = 200.0, qy = 200.0, ex = 1720.0, ey = 800.0;
        int hp = 0;
        if (findOwnQueen(view, qx, qy, hp)) {
            homeX_ = iround(qx);
            homeY_ = iround(qy);
        }
        findEnemyQueen(view, ex, ey);

        std::vector<const PublicSite*> sites;
        sites.reserve(view.sites.size());
        for (const auto& s : view.sites) sites.push_back(&s);
        std::sort(sites.begin(), sites.end(),
                  [](const PublicSite* a, const PublicSite* b) {
                      return a->id < b->id;
                  });

        std::vector<bool> used(geom_.size(), false);

        // T1: prefer the site already touched so the first mine is a legal
        // immediate BUILD. Otherwise pick the best nearby mine site.
        const int touchedId = view.touched;
        if (touchedId >= 0) {
            const PublicSite* ts = findSite(view, touchedId);
            if (ts && legalMineNew(*ts)) {
                m1_ = touchedId;
                if (m1_ >= static_cast<int>(used.size())) used.resize(m1_ + 1, false);
                used[static_cast<std::size_t>(m1_)] = true;
            }
        }
        const double hx = static_cast<double>(homeX_);
        const double hy = static_cast<double>(homeY_);

        if (m1_ < 0) {
            double bestM = 1e30;
            int best = -1;
            for (const auto* s : sites) {
                if (!legalMineNew(*s)) continue;
                const double travel =
                    std::max(0.0, dist(s->x, s->y, qx, qy) - s->r - 30.0) / 60.0;
                const double sc = travel * 4.0 + 0.25 * dist(s->x, s->y, hx, hy) -
                                  1.0 * expectedCap(*s);
                if (sc < bestM - 1e-9 || (std::abs(sc - bestM) <= 1e-9 && s->id < best)) {
                    bestM = sc;
                    best = s->id;
                }
            }
            m1_ = best;
            if (m1_ >= 0) {
                if (m1_ >= static_cast<int>(used.size())) used.resize(m1_ + 1, false);
                used[static_cast<std::size_t>(m1_)] = true;
            }
        }

        // Jointly choose the compact three-tower triangle, K1 and the second
        // early mine among the home-side neighbourhood. This keeps the early
        // economy, barracks and defensive triangle mutually close.
        std::vector<const PublicSite*> core;
        for (const auto* s : sites) {
            if (used[static_cast<std::size_t>(s->id)]) continue;
            if (s->id >= static_cast<int>(used.size())) continue;
            core.push_back(s);
        }
        std::sort(core.begin(), core.end(), [&](const PublicSite* a, const PublicSite* b) {
            const double da = dist(a->x, a->y, hx, hy);
            const double db = dist(b->x, b->y, hx, hy);
            if (std::abs(da - db) > 1e-9) return da < db;
            return a->id < b->id;
        });
        if (core.size() > 14) core.resize(14);

        const PublicSite* m1s = findSite(view, m1_);

        auto edgePenalty = [](double e) {
            if (e < 180.0) return (180.0 - e) * 4.0;
            if (e < 230.0) return (230.0 - e) * 1.0;
            if (e <= 350.0) return std::abs(e - 290.0) * 0.22;
            if (e <= 450.0) return (e - 350.0) * 1.0;
            return (e - 450.0) * 4.0 + 360.0;
        };
        auto ringTravel = [](const PublicSite* a, const PublicSite* b) {
            if (!a || !b) return 99.0;
            const double gap = dist(a->x, a->y, b->x, b->y) -
                               static_cast<double>(a->r + b->r) - 63.0;
            return std::max(0.0, gap) / 60.0;
        };

        double bestCombo = 1e30;
        int bestT0 = -1, bestT1 = -1, bestT2 = -1, bestK = -1, bestM2 = -1;
        for (std::size_t i = 0; i < core.size(); ++i) {
            for (std::size_t j = i + 1; j < core.size(); ++j) {
                for (std::size_t k = j + 1; k < core.size(); ++k) {
                    const PublicSite* a = core[i];
                    const PublicSite* b = core[j];
                    const PublicSite* c = core[k];
                    if (!legalTowerNew(*a) || !legalTowerNew(*b) || !legalTowerNew(*c))
                        continue;
                    const double dab = dist(a->x, a->y, b->x, b->y);
                    const double dac = dist(a->x, a->y, c->x, c->y);
                    const double dbc = dist(b->x, b->y, c->x, c->y);
                    double triScore =
                        edgePenalty(dab) + edgePenalty(dac) + edgePenalty(dbc);
                    const double cx = (a->x + b->x + c->x) / 3.0;
                    const double cy = (a->y + b->y + c->y) / 3.0;
                    const double homeDist = dist(cx, cy, hx, hy);
                    if (homeDist > 430.0) triScore += (homeDist - 430.0) * 2.0;
                    const double enemyDist = dist(cx, cy, ex, ey);
                    if (enemyDist < homeDist) triScore += (homeDist - enemyDist) * 0.8;
                    triScore -= 0.05 * static_cast<double>(a->r + b->r + c->r);

                    std::array<const PublicSite*, 3> tr = {a, b, c};
                    for (std::size_t ki = 0; ki < core.size(); ++ki) {
                        if (ki == i || ki == j || ki == k) continue;
                        const PublicSite* ks = core[ki];
                        if (!legalKnightBarracks(*ks)) continue;
                        if (isDepletedMemory(ks->id) && ks->gold == 0) continue;
                        const double kHome = dist(ks->x, ks->y, hx, hy);
                        double kScore = 0.0;
                        std::array<double, 3> kd = {
                            dist(ks->x, ks->y, a->x, a->y),
                            dist(ks->x, ks->y, b->x, b->y),
                            dist(ks->x, ks->y, c->x, c->y)};
                        std::sort(kd.begin(), kd.end());
                        const double maxT = kd[2];
                        if (maxT > 430.0) kScore += (maxT - 430.0) * 1.2;
                        if (kd[1] > 330.0) kScore += (kd[1] - 330.0) * 0.9;
                        if (kHome > 420.0) kScore += (kHome - 420.0) * 1.5;

                        // Optimal tour from K1 through the three tower sites.
                        double bestTour = 1e30;
                        std::array<int, 3> bestPerm{0, 1, 2};
                        std::array<int, 3> perm{0, 1, 2};
                        do {
                            const PublicSite* p0 = tr[static_cast<std::size_t>(perm[0])];
                            const PublicSite* p1 = tr[static_cast<std::size_t>(perm[1])];
                            const PublicSite* p2 = tr[static_cast<std::size_t>(perm[2])];
                            const double tour = ringTravel(ks, p0) +
                                                ringTravel(p0, p1) +
                                                ringTravel(p1, p2);
                            if (tour < bestTour - 1e-9) {
                                bestTour = tour;
                                bestPerm = perm;
                            }
                        } while (std::next_permutation(perm.begin(), perm.end()));
                        (void)bestPerm;

                        // M2 among all other buildable sites.
                        double m2Score = 1e30;
                        int m2Id = -1;
                        for (const auto* ms : sites) {
                            if (ms == a || ms == b || ms == c || ms == ks ||
                                ms->id == m1_)
                                continue;
                            if (!legalMineNew(*ms)) continue;
                            const double travel = ringTravel(m1s, ms);
                            double sc = travel * 6.0 +
                                        0.06 * dist(ms->x, ms->y, hx, hy) +
                                        0.03 * dist(ms->x, ms->y, cx, cy) -
                                        2.0 * (expectedCap(*ms) - 2.0) -
                                        0.004 * (expectedReserve(*ms) - 250.0);
                            if (sc < m2Score - 1e-9 ||
                                (std::abs(sc - m2Score) <= 1e-9 && ms->id < m2Id)) {
                                m2Score = sc;
                                m2Id = ms->id;
                            }
                        }
                        if (m2Id < 0) continue;
                        const double travelTotal =
                            ringTravel(m1s, findSite(view, m2Id)) +
                            ringTravel(findSite(view, m2Id), ks) + bestTour;
                        const double total = travelTotal * 18.0 + triScore +
                                             kScore + m2Score * 3.0;
                        if (total < bestCombo - 1e-9) {
                            bestCombo = total;
                            bestT0 = a->id;
                            bestT1 = b->id;
                            bestT2 = c->id;
                            bestK = ks->id;
                            bestM2 = m2Id;
                        }
                    }
                }
            }
        }

        if (bestT0 < 0) {
            // Degenerate small map fallback.
            int cnt = 0;
            for (const auto* s : core) {
                if (!legalTowerNew(*s)) continue;
                if (cnt == 0) bestT0 = s->id;
                else if (cnt == 1) bestT1 = s->id;
                else if (cnt == 2) bestT2 = s->id;
                else if (bestK < 0) bestK = s->id;
                else if (bestM2 < 0) bestM2 = s->id;
                ++cnt;
            }
        }
        towerSite_ = {bestT0, bestT1, bestT2};
        k1_ = bestK;
        m2_ = bestM2;
        for (int id : towerSite_)
            if (id >= 0) {
                if (id >= static_cast<int>(used.size())) used.resize(id + 1, false);
                used[static_cast<std::size_t>(id)] = true;
            }
        if (k1_ >= 0) {
            if (k1_ >= static_cast<int>(used.size())) used.resize(k1_ + 1, false);
            used[static_cast<std::size_t>(k1_)] = true;
        }
        if (m2_ >= 0) {
            if (m2_ >= static_cast<int>(used.size())) used.resize(m2_ + 1, false);
            used[static_cast<std::size_t>(m2_)] = true;
        }

        double bestGxHint = hx, bestGyHint = hy;
        if (const PublicSite* fa = findSite(view, bestT0)) {
            if (const PublicSite* fb = findSite(view, bestT1)) {
                if (const PublicSite* fc = findSite(view, bestT2)) {
                    bestGxHint = (fa->x + fb->x + fc->x) / 3.0;
                    bestGyHint = (fa->y + fb->y + fc->y) / 3.0;
                }
            }
        }
        // Choose a forward second Knight barracks site for mid/late pressure.
        {
            double bestForward = 1e30;
            int bestF = -1;
            for (const auto* s : sites) {
                if (s->id >= 0 &&
                    static_cast<std::size_t>(s->id) < used.size() &&
                    used[static_cast<std::size_t>(s->id)])
                    continue;
                if (!legalKnightBarracks(*s)) continue;
                if (isDepletedMemory(s->id) && s->gold == 0) continue;
                const double dEnemy = dist(s->x, s->y, ex, ey);
                if (dEnemy < 420.0) continue;
                const double dHome = dist(s->x, s->y, hx, hy);
                const double dGuard = dist(s->x, s->y, bestGxHint, bestGyHint);
                const double sc = 0.55 * dEnemy + 0.35 * dHome + 0.25 * dGuard;
                if (sc < bestForward - 1e-9 ||
                    (std::abs(sc - bestForward) <= 1e-9 && s->id < bestF)) {
                    bestForward = sc;
                    bestF = s->id;
                }
            }
            k2_ = bestF;
        }
        if (k2_ >= 0) {
            if (k2_ >= static_cast<int>(used.size())) used.resize(k2_ + 1, false);
            used[static_cast<std::size_t>(k2_)] = true;
        }
        const PublicSite* ta = findSite(view, bestT0);
        const PublicSite* tb = findSite(view, bestT1);
        const PublicSite* tc = findSite(view, bestT2);
        double triCx = hx, triCy = hy;
        if (ta && tb && tc) {
            triCx = (ta->x + tb->x + tc->x) / 3.0;
            triCy = (ta->y + tb->y + tc->y) / 3.0;
        }

        // Tower build order: shortest tour starting from K1.
        {
            const PublicSite* ks = findSite(view, k1_);
            std::array<int, 3> perm = {towerSite_[0], towerSite_[1], towerSite_[2]};
            std::sort(perm.begin(), perm.end());
            std::array<int, 3> bestOrder = perm;
            double bestTour = 1e30;
            do {
                const PublicSite* p0 = findSite(view, perm[0]);
                const PublicSite* p1 = findSite(view, perm[1]);
                const PublicSite* p2 = findSite(view, perm[2]);
                if (!ks || !p0 || !p1 || !p2) continue;
                const double tour = ringTravel(ks, p0) +
                                    ringTravel(p0, p1) + ringTravel(p1, p2);
                if (tour < bestTour - 1e-9) {
                    bestTour = tour;
                    bestOrder = perm;
                }
            } while (std::next_permutation(perm.begin(), perm.end()));
            towerSite_ = bestOrder;
        }

        // Guard point: a collision-free spot near the fortress centroid.
        double bestGuardScore = -1e30;
        double bestGx = triCx, bestGy = triCy;
        for (int i = 0; i < 17; ++i) {
            double px = triCx;
            double py = triCy;
            if (i > 0) {
                const double ang = 2.0 * kPi * static_cast<double>(i - 1) / 16.0;
                px += 70.0 * std::cos(ang);
                py += 70.0 * std::sin(ang);
            }
            px = clampd(px, 45.0, 1875.0);
            py = clampd(py, 45.0, 955.0);
            double clearance = 1e9;
            for (const auto* s : sites)
                clearance = std::min(clearance, dist(px, py, s->x, s->y) -
                                                     static_cast<double>(s->r) - 30.0);
            if (clearance < 4.0) continue;
            int cover = 0;
            for (int id : towerSite_) {
                const PublicSite* ts = findSite(view, id);
                if (ts && dist(px, py, ts->x, ts->y) <= 255.0) ++cover;
            }
            const double gs = cover * 120.0 + std::min(clearance, 80.0) -
                              dist(px, py, hx, hy) * 0.05;
            if (gs > bestGuardScore) {
                bestGuardScore = gs;
                bestGx = px;
                bestGy = py;
            }
        }
        guardX_ = iround(bestGx);
        guardY_ = iround(bestGy);
        const double gdx = bestGx - triCx;
        const double gdy = bestGy - triCy;
        const double gl = std::sqrt(gdx * gdx + gdy * gdy);
        guardDx_ = gl > 1e-6 ? gdx / gl : 1.0;
        guardDy_ = gl > 1e-6 ? gdy / gl : 0.0;

        buildNavGraph();
    }

    // ---------------------------------------------------------------------
    // Project selection and lifecycle
    // ---------------------------------------------------------------------
    Ctx analyze(const PublicView& view) const {
        Ctx c;
        for (const auto& s : view.sites) {
            if (s.side != 0) continue;
            if (s.kind == 0) {
                ++c.mineCount;
                const int rate = std::max(0, s.value);
                const int gold = std::max(0, s.gold);
                c.income += rate;
                if (rate > 0) {
                    c.future30 += std::min<long long>(gold, 30LL * rate);
                }
            } else if (s.kind == 1) {
                ++c.towerCount;
                if (s.value < c.nearestTowerHp) {
                    c.nearestTowerHp = s.value;
                    c.nearestTowerSite = s.id;
                }
            } else if (s.kind == 2 && s.sub == 0) {
                c.ownK1 = true;
                ++c.knightBarracks;
            }
        }
        return c;
    }

    double approachClearance(const PublicView& view, const PublicSite& target,
                             double px, double py) const {
        double clearance = 1e9;
        for (const auto& s : view.sites) {
            if (s.id == target.id) continue;
            clearance = std::min(clearance, dist(px, py, s.x, s.y) -
                                                 static_cast<double>(s.r) - 30.5);
        }
        return clearance;
    }

    bool pointInEnemyTower(const PublicView& view, double px, double py,
                           double margin) const {
        for (const auto& s : view.sites) {
            if (s.side == 1 && s.kind == 1) {
                const double range =
                    s.sub > 0 ? static_cast<double>(s.sub)
                              : rangeFromHp(s.value, s.r);
                if (range > 0.0 && dist(px, py, s.x, s.y) < range + margin)
                    return true;
            }
        }
        return false;
    }

    bool chooseApproach(const PublicView& view, double qx, double qy,
                        Project& p, bool reroute) const {
        const PublicSite* target = findSite(view, p.site);
        if (!target) return false;
        const double radius = static_cast<double>(target->r) + 33.0;
        double bestScore = 1e30;
        double bx = qx, by = qy;
        bool found = false;
        for (int pass = 0; pass < 2 && !found; ++pass) {
            for (int i = 0; i < 16; ++i) {
                const double ang = 2.0 * kPi * static_cast<double>(i) / 16.0;
                const double px = target->x + std::cos(ang) * radius;
                const double py = target->y + std::sin(ang) * radius;
                if (px < 33.0 || px > 1887.0 || py < 33.0 || py > 967.0) continue;
                const double clr = approachClearance(view, *target, px, py);
                if (clr < 2.0) continue;
                if (pass == 0 && pointInEnemyTower(view, px, py, 14.0)) continue;
                double sc = dist(qx, qy, px, py) +
                            0.20 * dist(px, py, static_cast<double>(homeX_),
                                        static_cast<double>(homeY_)) -
                            1.6 * std::min(clr, 80.0);
                if (pointInEnemyTower(view, px, py, 4.0)) sc += 400.0;
                if (reroute) {
                    // Slight deterministic change of preferred angle.
                    sc += 5.0 * std::sin(ang * 2.0 + static_cast<double>(view.turn));
                }
                if (sc < bestScore - 1e-9) {
                    bestScore = sc;
                    bx = px;
                    by = py;
                    found = true;
                }
            }
        }
        if (!found) {
            // Relax clearance and use direct home-side ring point.
            const double ddx = static_cast<double>(homeX_) - target->x;
            const double ddy = static_cast<double>(homeY_) - target->y;
            const double dl = std::sqrt(ddx * ddx + ddy * ddy);
            bx = target->x + (dl > 1e-6 ? ddx / dl : 1.0) * radius;
            by = target->y + (dl > 1e-6 ? ddy / dl : 0.0) * radius;
            bx = clampd(bx, 33.0, 1887.0);
            by = clampd(by, 33.0, 967.0);
        }
        p.ax = bx;
        p.ay = by;
        return true;
    }

    Project makeProject(const PublicView& view, double qx, double qy, Goal g,
                        int site, int targetHp = 0) const {
        Project p;
        if (site < 0) return p;
        const PublicSite* s = findSite(view, site);
        if (!s) return p;
        if (onCooldown(site, g, view.turn)) return p;
        if (!isLegalFor(g, *s, view)) return p;
        p.kind = g;
        p.site = site;
        p.startedTurn = view.turn;
        p.lastProgressTurn = view.turn;
        p.targetHp = targetHp;
        chooseApproach(view, qx, qy, p, false);
        return p;
    }

    int findNewMineSite(const PublicView& view, double qx, double qy) const {
        double ex = 960, ey = 500;
        findEnemyQueen(view, ex, ey);
        double best = 1e30;
        int bestId = -1;
        for (const auto& s : view.sites) {
            if (!legalMineNew(s)) continue;
            if (onCooldown(s.id, Goal::MineNew, view.turn)) continue;
            bool reserved = (s.id == k1_ || s.id == k2_);
            for (int t : towerSite_)
                if (s.id == t) reserved = true;
            for (int t : extraTowerSite_)
                if (s.id == t) reserved = true;
            if (reserved) continue;
            const double travel =
                std::max(0.0, dist(qx, qy, s.x, s.y) - s.r - 30.0) / 60.0;
            const double dHome = dist(s.x, s.y, static_cast<double>(homeX_),
                                      static_cast<double>(homeY_));
            const double dGuard = dist(s.x, s.y, static_cast<double>(guardX_),
                                       static_cast<double>(guardY_));
            const double dEnemy = dist(s.x, s.y, ex, ey);
            double sc = travel * 2.5 + 0.12 * dHome + 0.16 * dGuard -
                        0.10 * dEnemy - 18.0 * expectedCap(s) -
                        0.012 * expectedReserve(s);
            if (dGuard > 560.0) sc += (dGuard - 560.0) * 0.10;
            if (s.id == recoverySite_ && view.turn <= recoveryUntil_)
                sc -= 18.0;
            if (lostMineCount_.count(s.id) && lostMineCount_.at(s.id) >= 2)
                sc += 25.0;
            if (dist(s.x, s.y, ex, ey) < s.r + 230.0) sc += 2500.0;
            if (pointInEnemyTower(view, s.x, s.y, static_cast<double>(s.r))) sc += 500.0;
            // Keep mines out of the exact fortress core reserved for towers/K1.
            if (sc < best - 1e-9 || (std::abs(sc - best) <= 1e-9 && s.id < bestId)) {
                best = sc;
                bestId = s.id;
            }
        }
        return bestId;
    }

    int findTowerRebuildSite(const PublicView& view, double qx, double qy) const {
        double best = 1e30;
        int bestId = -1;
        for (const auto& s : view.sites) {
            if (!legalTowerNew(s)) continue;
            if (onCooldown(s.id, Goal::TowerNew, view.turn)) continue;
            if (s.id == k1_ || s.id == k2_ || s.id == m1_ || s.id == m2_) continue;
            const double travel =
                std::max(0.0, dist(qx, qy, s.x, s.y) - s.r - 30.0) / 60.0;
            double sc = travel * 2.0 +
                        0.8 * dist(s.x, s.y, static_cast<double>(guardX_),
                                   static_cast<double>(guardY_)) +
                        0.25 * dist(s.x, s.y, static_cast<double>(homeX_),
                                    static_cast<double>(homeY_)) -
                        0.05 * static_cast<double>(s.r);
            if (pointInEnemyTower(view, s.x, s.y, 10.0)) sc += 200.0;
            if (sc < best - 1e-9 || (std::abs(sc - best) <= 1e-9 && s.id < bestId)) {
                best = sc;
                bestId = s.id;
            }
        }
        return bestId;
    }

    int findBarracksRebuildSite(const PublicView& view, double qx, double qy) const {
        double best = 1e30;
        int bestId = -1;
        for (const auto& s : view.sites) {
            if (!legalKnightBarracks(s)) continue;
            if (onCooldown(s.id, Goal::KnightBarracks, view.turn)) continue;
            if (s.id == m1_ || s.id == m2_ || s.id == k2_ ||
                s.id == towerSite_[0] || s.id == towerSite_[1] ||
                s.id == towerSite_[2])
                continue;
            double sc = 0.8 * dist(s.x, s.y, static_cast<double>(guardX_),
                                   static_cast<double>(guardY_)) +
                        0.25 * dist(s.x, s.y, qx, qy);
            if (pointInEnemyTower(view, s.x, s.y, 8.0)) sc += 200.0;
            if (sc < best - 1e-9 || (std::abs(sc - best) <= 1e-9 && s.id < bestId)) {
                best = sc;
                bestId = s.id;
            }
        }
        return bestId;
    }

    int siegeTowerSite(const PublicView& view) const {
        // Enemy Giants target the nearest own tower. Reinforce the actual
        // targeted tower (or a freshly damaged tower) before demolition.
        int bestSite = -1;
        double bestScore = 1e30;
        bool anyThreat = false;
        for (const auto& u : view.units) {
            if (u.side != 1 || u.type != 2) continue;
            const PublicSite* nearest = nullptr;
            double nearestD = 1e30;
            for (const auto& s : view.sites) {
                if (s.side != 0 || s.kind != 1) continue;
                const double d = dist(u.x, u.y, s.x, s.y);
                if (d < nearestD) {
                    nearestD = d;
                    nearest = &s;
                }
            }
            if (!nearest) continue;
            anyThreat = true;
            if (nearest->value >= 760) continue;
            const double sc = nearestD + 2.0 * static_cast<double>(nearest->value);
            if (sc < bestScore - 1e-9) {
                bestScore = sc;
                bestSite = nearest->id;
            }
        }
        if (!anyThreat && towerDamagedSite_ >= 0) {
            const PublicSite* s = findSite(view, towerDamagedSite_);
            if (s && s->side == 0 && s->kind == 1 && s->value < 720)
                bestSite = s->id;
        }
        return bestSite;
    }

    Project selectProject(const PublicView& view, double qx, double qy) const {
        const int turn = view.turn;
        const Ctx c = analyze(view);

        auto siteOwnMine = [&](int id) {
            const PublicSite* s = findSite(view, id);
            return s && s->side == 0 && s->kind == 0;
        };
        auto siteOwnTower = [&](int id) {
            const PublicSite* s = findSite(view, id);
            return s && s->side == 0 && s->kind == 1;
        };

        // --- Opening cadence ------------------------------------------------
        // Only the first two new mines are opening projects; once built they
        // are never treated as missing again if they later deplete or are
        // demolished (midgame replacement is handled by the economy pool).
        if (!m1Built_ && !siteOwnMine(m1_)) {
            int site = m1_;
            const PublicSite* s = findSite(view, site);
            if (!s || !legalMineNew(*s) || onCooldown(site, Goal::MineNew, turn)) {
                site = findNewMineSite(view, qx, qy);
            }
            return makeProject(view, qx, qy, Goal::MineNew, site);
        }
        if (siteOwnMine(m1_)) {
            const PublicSite* s = findSite(view, m1_);
            if (s && legalMineUpgrade(*s) && s->value < 2 &&
                !onCooldown(m1_, Goal::MineUpgrade, turn)) {
                return makeProject(view, qx, qy, Goal::MineUpgrade, m1_);
            }
        }
        if (!m2Built_ && !siteOwnMine(m2_)) {
            int site = m2_;
            const PublicSite* s = findSite(view, site);
            if (!s || !legalMineNew(*s) || onCooldown(site, Goal::MineNew, turn)) {
                site = findNewMineSite(view, qx, qy);
            }
            return makeProject(view, qx, qy, Goal::MineNew, site);
        }
        {
            const PublicSite* s = findSite(view, m2_);
            if (s && legalMineUpgrade(*s) && s->value < 2 &&
                !onCooldown(m2_, Goal::MineUpgrade, turn)) {
                return makeProject(view, qx, qy, Goal::MineUpgrade, m2_);
            }
        }
        // A safe extra early upgrade nudges the opening cadence into the
        // Boss-style T9-13 barracks window without ever delaying the first
        // mine or second mine.
        if (!c.ownK1 && turn <= 6 && c.income < 5) {
            for (int id : {m1_, m2_}) {
                const PublicSite* s = findSite(view, id);
                if (s && legalMineUpgrade(*s) && s->value < 3 &&
                    s->value < s->cap && !onCooldown(id, Goal::MineUpgrade, turn)) {
                    return makeProject(view, qx, qy, Goal::MineUpgrade, id);
                }
            }
        }

        if (!c.ownK1) {
            int site = k1_;
            const PublicSite* s = findSite(view, site);
            if (!s || !legalKnightBarracks(*s) ||
                onCooldown(site, Goal::KnightBarracks, turn)) {
                site = findBarracksRebuildSite(view, qx, qy);
            }
            if (site >= 0)
                return makeProject(view, qx, qy, Goal::KnightBarracks, site);
        }

        for (int i = 0; i < 3; ++i) {
            const int id = towerSite_[static_cast<std::size_t>(i)];
            if (id < 0) continue;
            if (!towerBuilt_[static_cast<std::size_t>(i)]) {
                const PublicSite* s = findSite(view, id);
                if (s && legalTowerNew(*s) &&
                    !onCooldown(id, Goal::TowerNew, turn)) {
                    return makeProject(view, qx, qy, Goal::TowerNew, id);
                }
                if (s && (s->side == 1 || s->kind != -1)) {
                    // Site repurposed by the opponent; build the replacement
                    // adjacent to the fortress.
                    const int alt = findTowerRebuildSite(view, qx, qy);
                    if (alt >= 0)
                        return makeProject(view, qx, qy, Goal::TowerNew, alt);
                }
            } else if (!siteOwnTower(id)) {
                const PublicSite* s = findSite(view, id);
                if (s && legalTowerNew(*s) &&
                    !onCooldown(id, Goal::TowerNew, turn)) {
                    return makeProject(view, qx, qy, Goal::TowerNew, id);
                }
                const int alt = findTowerRebuildSite(view, qx, qy);
                if (alt >= 0 && c.towerCount < 3)
                    return makeProject(view, qx, qy, Goal::TowerNew, alt);
            }
        }

        const int remaining = std::max(1, view.remaining);

        // Supplementary compact towers (after the qualifying first three).
        for (std::size_t i = 0; i < extraTowerSite_.size(); ++i) {
            if (i < extraTowerBuilt_.size() && extraTowerBuilt_[i]) continue;
            const int id = extraTowerSite_[i];
            const PublicSite* s = findSite(view, id);
            if (s && legalTowerNew(*s) && !onCooldown(id, Goal::TowerNew, turn)) {
                return makeProject(view, qx, qy, Goal::TowerNew, id);
            }
            if (s && s->side == 1 && i < extraTowerBuilt_.size()) {
                // Site stolen; find another compact replacement once.
                const int alt = findTowerRebuildSite(view, qx, qy);
                if (alt >= 0)
                    return makeProject(view, qx, qy, Goal::TowerNew, alt);
            }
        }

        // In-place mine upgrades: when the Queen is already touching an own
        // mine and the immediate area is safe (defense is handled above),
        // raise its rate toward the site cap before leaving for another task.
        if (remaining >= 12 && view.touched >= 0) {
            const PublicSite* ts = findSite(view, view.touched);
            if (ts && legalMineUpgrade(*ts) &&
                !onCooldown(ts->id, Goal::MineUpgrade, turn)) {
                return makeProject(view, qx, qy, Goal::MineUpgrade, ts->id);
            }
        }

        // Forward second Knight barracks once the core towers are holding a
        // solid HP band and the economy is running; it moves every future
        // batch closer to the enemy without costing gold.
        if (c.ownK1 && c.knightBarracks < 2 && remaining >= 55 &&
            c.income >= 4 && c.nearestTowerHp > 300) {
            int site = k2_;
            const PublicSite* s = findSite(view, site);
            if (!s || !legalKnightBarracks(*s) ||
                onCooldown(site, Goal::KnightBarracks, turn)) {
                site = findBarracksRebuildSite(view, qx, qy);
            }
            if (site >= 0) {
                Project p = makeProject(view, qx, qy, Goal::KnightBarracks, site);
                if (p.active()) return p;
            }
        }

        // --- Tower maintenance: batched repair to a durable HP band --------
        // Keep the core triangle in the 450-650 HP band; Giant siege repairs
        // (handled as an out-of-band emergency) still climb toward 800 HP.
        if (c.nearestTowerSite >= 0 && c.nearestTowerHp <= 300 && remaining >= 8) {
            const PublicSite* s = findSite(view, c.nearestTowerSite);
            if (s && legalTowerRepair(*s) &&
                !onCooldown(s->id, Goal::TowerRepair, turn)) {
                return makeProject(view, qx, qy, Goal::TowerRepair, s->id, 800);
            }
        }

        // --- Midgame economy: maintain secure income and replace losses -----
        bool needMine = false;
        if (c.mineCount < 2) {
            needMine = true;
        } else if (turn <= 205 && remaining >= 16 && c.mineCount < 6) {
            // Front-load the reserve build-out while the home defence is
            // strong; these mines fund mid/late pressure for the whole game.
            needMine = true;
        } else if (remaining >= 16) {
            const double desired30 =
                8.0 * static_cast<double>(std::min(30, remaining));
            if (static_cast<double>(c.future30) < desired30) needMine = true;
            if (c.income < 6) needMine = true;
            if (c.mineCount < 3) needMine = true;
        }
        if (needMine) {
            const int site = findNewMineSite(view, qx, qy);
            if (site >= 0) {
                Project p = makeProject(view, qx, qy, Goal::MineNew, site);
                if (p.active()) return p;
            }
        }

        // Upgrade active mines in place/toward their site cap while income is
        // below the midgame target band (8-12+ gold/turn).
        if (c.income < 14 && remaining >= 12) {
            int bestSite = -1;
            double bestScore = 1e30;
            for (const auto& s : view.sites) {
                if (!legalMineUpgrade(s)) continue;
                if (onCooldown(s.id, Goal::MineUpgrade, turn)) continue;
                if (s.gold <= 0) continue;
                double sc = std::max(0.0, dist(qx, qy, s.x, s.y) - s.r - 30.0) +
                            0.30 * dist(s.x, s.y, static_cast<double>(homeX_),
                                        static_cast<double>(homeY_)) -
                            0.012 * static_cast<double>(std::min(s.gold, 300));
                if (s.value < 2) sc -= 4.0;
                if (sc < bestScore - 1e-9) {
                    bestScore = sc;
                    bestSite = s.id;
                }
            }
            if (bestSite >= 0)
                return makeProject(view, qx, qy, Goal::MineUpgrade, bestSite);
        }

        return Project{};
    }

    void abandonProject(int turn, int site, Goal g) {
        if (site >= 0 && g != Goal::None)
            cooldown_[cooldownKey(site, g)] = turn + 12;
        pending_ = Pending{};
    }

    void updateProjectProgress(const PublicView& view, double qx, double qy) {
        if (!project_.active()) return;
        const double d = dist(qx, qy, project_.ax, project_.ay);
        ++project_.moveTurns;
        if (d < project_.bestDist - 3.0) {
            project_.bestDist = d;
            project_.lastProgressTurn = view.turn;
            project_.stalledTurns = 0;
        } else if (view.turn > project_.lastProgressTurn) {
            ++project_.stalledTurns;
        }
    }

    void verifyPending(const PublicView& view) {
        if (pending_.kind == Goal::None) return;
        const Pending p = pending_;
        pending_ = Pending{};
        const PublicSite* s = findSite(view, p.site);
        bool completed = false;
        if (s) {
            switch (p.kind) {
                case Goal::MineNew:
                    completed = s->side == 0 && s->kind == 0;
                    break;
                case Goal::MineUpgrade:
                    completed = s->side == 0 && s->kind == 0 &&
                                s->value > p.prevValue;
                    break;
                case Goal::TowerNew:
                    completed = s->side == 0 && s->kind == 1;
                    break;
                case Goal::TowerRepair:
                    completed = s->side == 0 && s->kind == 1 &&
                                (s->value > p.prevValue || s->value >= 790);
                    break;
                case Goal::KnightBarracks:
                    completed = s->side == 0 && s->kind == 2 && s->sub == 0;
                    break;
                case Goal::None:
                    break;
            }
        }
        if (completed) {
            if (p.kind == Goal::MineNew) {
                if (!m1Built_) m1Built_ = true;
                else if (!m2Built_) m2Built_ = true;
            }
            if (p.kind == Goal::TowerNew) {
                for (int i = 0; i < 3; ++i)
                    if (towerSite_[static_cast<std::size_t>(i)] == p.site)
                        towerBuilt_[static_cast<std::size_t>(i)] = true;
                for (std::size_t i = 0; i < extraTowerSite_.size(); ++i)
                    if (extraTowerSite_[i] == p.site &&
                        i < extraTowerBuilt_.size())
                        extraTowerBuilt_[i] = true;
            }
            if (p.kind == Goal::KnightBarracks && p.site == k1_)
                k1Built_ = true;
            if (project_.active() && project_.site == p.site &&
                project_.kind == p.kind) {
                if (p.kind == Goal::TowerRepair && s &&
                    s->value + 4 < project_.targetHp && s->value < 790) {
                    // Continue repairing the same tower next turn if touched.
                } else {
                    project_ = Project{};
                }
            }
        } else {
            if (project_.active() && project_.site == p.site &&
                project_.kind == p.kind) {
                if (p.kind == Goal::TowerRepair && s && s->side == 0 &&
                    s->kind == 1 &&
                    (s->value + 4 >= project_.targetHp || s->value >= 790)) {
                    project_ = Project{};
                } else if (!s || isPermanentlyBlocked(p.kind, *s) ||
                           onCooldown(p.site, p.kind, view.turn)) {
                    abandonProject(view.turn, p.site, p.kind);
                    project_ = Project{};
                } else if (p.kind == Goal::TowerRepair) {
                    // A tower repair can net zero/negative HP under multiple
                    // Giants; keep repairing while legal.
                    if (++project_.failedBuilds >= 6) {
                        abandonProject(view.turn, p.site, p.kind);
                        project_ = Project{};
                    }
                } else if (++project_.failedBuilds >= 2) {
                    abandonProject(view.turn, p.site, p.kind);
                    project_ = Project{};
                } else if (project_.stalledTurns >= 2) {
                    abandonProject(view.turn, p.site, p.kind);
                    project_ = Project{};
                }
            }
        }
    }

    void issueBuild(cr011::Decision& d, const PublicSite& target) {
        cr011::BuildKind kind = cr011::BuildKind::Mine;
        switch (project_.kind) {
            case Goal::MineNew:
            case Goal::MineUpgrade:
                kind = cr011::BuildKind::Mine;
                break;
            case Goal::TowerNew:
            case Goal::TowerRepair:
                kind = cr011::BuildKind::Tower;
                break;
            case Goal::KnightBarracks:
                kind = cr011::BuildKind::BarracksKnight;
                break;
            case Goal::None:
                break;
        }
        d.queen = cr011::QueenAction::build_at(target.id, kind);
        pending_.kind = project_.kind;
        pending_.site = target.id;
        pending_.prevValue = target.value;
        project_.bestDist = 1e30;
        project_.stalledTurns = 0;
    }

    // ---------------------------------------------------------------------
    // Navigation: obstacle- and enemy-tower-aware explicit MOVE routing
    // ---------------------------------------------------------------------
    struct Circle {
        double x = 0.0;
        double y = 0.0;
        double r = 0.0;
    };

    void collectCircles(const PublicView& view, std::vector<Circle>& out) const {
        out.clear();
        out.reserve(view.sites.size() + 8);
        for (const auto& s : view.sites) {
            out.push_back(Circle{s.x, s.y, static_cast<double>(s.r) + 30.5});
        }
        for (const auto& s : view.sites) {
            if (s.side == 1 && s.kind == 1) {
                const double range =
                    s.sub > 0 ? static_cast<double>(s.sub)
                              : rangeFromHp(s.value, s.r);
                if (range > 0.0)
                    out.push_back(Circle{s.x, s.y, range + 18.0});
            }
        }
    }

    static bool segmentBlocked(double ax, double ay, double bx, double by,
                               const Circle& c, double& tEnter) {
        const double fx = bx - ax;
        const double fy = by - ay;
        const double len2 = fx * fx + fy * fy;
        if (len2 < 1e-9) {
            const double d = dist(ax, ay, c.x, c.y);
            if (d < c.r - 0.5) {
                tEnter = 0.0;
                return true;
            }
            return false;
        }
        const double gx = ax - c.x;
        const double gy = ay - c.y;
        const double b = 2.0 * (fx * gx + fy * gy);
        const double cc = gx * gx + gy * gy - c.r * c.r;
        const double disc = b * b - 4.0 * len2 * cc;
        if (disc < 0.0) return false;
        const double sq = std::sqrt(disc);
        const double t0 = (-b - sq) / (2.0 * len2);
        const double t1 = (-b + sq) / (2.0 * len2);
        if (t1 <= 0.02 || t0 >= 0.999) {
            // Inside-at-start case: only block if the segment moves deeper.
            if (t0 <= 0.0 && t1 > 0.02) {
                const double d0 = dist(ax, ay, c.x, c.y);
                const double midT = std::min(0.5, t1 * 0.5);
                const double mx = ax + fx * midT;
                const double my = ay + fy * midT;
                const double dm = dist(mx, my, c.x, c.y);
                if (d0 < c.r && dm < d0 - 0.25) {
                    tEnter = 0.0;
                    return true;
                }
            }
            return false;
        }
        const double te = std::max(t0, 0.0);
        if (te >= 0.999) return false;
        tEnter = te;
        return true;
    }

    bool segmentClear(double ax, double ay, double bx, double by,
                      const std::vector<Circle>& circles) const {
        double t = 0.0;
        for (const auto& c : circles)
            if (segmentBlocked(ax, ay, bx, by, c, t)) return false;
        return true;
    }

    bool moveDirect(double ax, double ay, double bx, double by,
                    const std::vector<Circle>& circles) const {
        if (dist(ax, ay, bx, by) < 1e-6) return true;
        return segmentClear(ax, ay, bx, by, circles);
    }

    int envPenalty(const std::vector<Circle>& circles, std::size_t siteCount,
                   double x, double y) const {
        int pen = 0;
        for (std::size_t i = siteCount; i < circles.size(); ++i) {
            const Circle& c = circles[i];
            if (dist(x, y, c.x, c.y) < c.r) pen += 4;
        }
        return pen;
    }

    double angleOf(double dx, double dy) const { return std::atan2(dy, dx); }

    void buildNavGraph() {
        navNodes_.clear();
        navAdj_.clear();
        constexpr int kRing = 12;
        std::vector<Circle> physical;
        physical.reserve(geom_.size());
        for (const auto& g : geom_) {
            if (g.id < 0) continue;
            physical.push_back(Circle{g.x, g.y, static_cast<double>(g.r) + 30.2});
            for (int k = 0; k < kRing; ++k) {
                const double ang = 2.0 * kPi * static_cast<double>(k) / kRing;
                const double rad = static_cast<double>(g.r) + 37.0;
                navNodes_.push_back(NavNode{g.x + std::cos(ang) * rad,
                                            g.y + std::sin(ang) * rad});
            }
        }
        const int n = static_cast<int>(navNodes_.size());
        navAdj_.assign(static_cast<std::size_t>(n), {});
        auto visibilityClear = [&](double ax, double ay, double bx, double by) {
            const double minx = std::min(ax, bx);
            const double maxx = std::max(ax, bx);
            const double miny = std::min(ay, by);
            const double maxy = std::max(ay, by);
            for (const auto& c : physical) {
                if (c.x + c.r < minx || c.x - c.r > maxx ||
                    c.y + c.r < miny || c.y - c.r > maxy)
                    continue;
                double t = 0.0;
                if (segmentBlocked(ax, ay, bx, by, c, t)) return false;
            }
            return true;
        };
        for (int i = 0; i < n; ++i) {
            for (int j = i + 1; j < n; ++j) {
                const NavNode& a = navNodes_[static_cast<std::size_t>(i)];
                const NavNode& b = navNodes_[static_cast<std::size_t>(j)];
                if (!visibilityClear(a.x, a.y, b.x, b.y)) continue;
                const double len = dist(a.x, a.y, b.x, b.y);
                navAdj_[static_cast<std::size_t>(i)].push_back(NavEdge{j, len});
                navAdj_[static_cast<std::size_t>(j)].push_back(NavEdge{i, len});
            }
        }
    }

    double edgeCost(double ax, double ay, double bx, double by, double len,
                    const std::vector<Circle>& enemyTowers) const {
        double cost = len / kQueenSpeed;
        for (const auto& c : enemyTowers) {
            double t = 0.0;
            if (segmentBlocked(ax, ay, bx, by, c, t)) cost += 320.0;
        }
        return cost;
    }

    bool findRoute(const PublicView& view, double qx, double qy, double gx,
                   double gy, Route& out) const {
        out = Route{};
        (void)view;
        std::vector<Circle> physical;
        physical.reserve(geom_.size());
        for (const auto& g : geom_) {
            if (g.id < 0) continue;
            physical.push_back(Circle{g.x, g.y, static_cast<double>(g.r) + 30.2});
        }
        std::vector<Circle> enemyTowers;
        for (const auto& s : view.sites) {
            if (s.side == 1 && s.kind == 1) {
                const double range =
                    s.sub > 0 ? static_cast<double>(s.sub)
                              : rangeFromHp(s.value, s.r);
                if (range > 0.0)
                    enemyTowers.push_back(Circle{s.x, s.y, range + 18.0});
            }
        }
        auto visible = [&](double ax, double ay, double bx, double by) {
            const double minx = std::min(ax, bx);
            const double maxx = std::max(ax, bx);
            const double miny = std::min(ay, by);
            const double maxy = std::max(ay, by);
            for (const auto& c : physical) {
                if (c.x + c.r < minx || c.x - c.r > maxx ||
                    c.y + c.r < miny || c.y - c.r > maxy)
                    continue;
                double t = 0.0;
                if (segmentBlocked(ax, ay, bx, by, c, t)) return false;
            }
            return true;
        };
        const int n = static_cast<int>(navNodes_.size());
        if (n == 0) return false;
        const int startIdx = n;
        const int goalIdx = n + 1;
        const double kInf = 1e30;
        std::vector<double> best(static_cast<std::size_t>(n) + 2, kInf);
        std::vector<int> parent(static_cast<std::size_t>(n) + 2, -1);
        std::vector<unsigned char> done(static_cast<std::size_t>(n) + 2, 0);
        best[static_cast<std::size_t>(startIdx)] = 0.0;
        for (int iter = 0; iter < n + 2; ++iter) {
            int u = -1;
            double bd = kInf;
            for (int i = 0; i < n + 2; ++i) {
                if (!done[static_cast<std::size_t>(i)] &&
                    best[static_cast<std::size_t>(i)] < bd) {
                    bd = best[static_cast<std::size_t>(i)];
                    u = i;
                }
            }
            if (u < 0) break;
            if (u == goalIdx) break;
            done[static_cast<std::size_t>(u)] = 1;
            if (u == startIdx) {
                if (visible(qx, qy, gx, gy)) {
                    const double len = dist(qx, qy, gx, gy);
                    const double w = edgeCost(qx, qy, gx, gy, len, enemyTowers);
                    if (w < best[static_cast<std::size_t>(goalIdx)]) {
                        best[static_cast<std::size_t>(goalIdx)] = bd + w;
                        parent[static_cast<std::size_t>(goalIdx)] = u;
                    }
                }
                for (int v = 0; v < n; ++v) {
                    const NavNode& p = navNodes_[static_cast<std::size_t>(v)];
                    if (!visible(qx, qy, p.x, p.y)) continue;
                    const double len = dist(qx, qy, p.x, p.y);
                    const double w = edgeCost(qx, qy, p.x, p.y, len, enemyTowers);
                    if (bd + w < best[static_cast<std::size_t>(v)] && !done[static_cast<std::size_t>(v)]) {
                        best[static_cast<std::size_t>(v)] = bd + w;
                        parent[static_cast<std::size_t>(v)] = u;
                    }
                }
            } else {
                const NavNode& pu = navNodes_[static_cast<std::size_t>(u)];
                if (visible(pu.x, pu.y, gx, gy)) {
                    const double len = dist(pu.x, pu.y, gx, gy);
                    const double w = edgeCost(pu.x, pu.y, gx, gy, len, enemyTowers);
                    if (bd + w < best[static_cast<std::size_t>(goalIdx)]) {
                        best[static_cast<std::size_t>(goalIdx)] = bd + w;
                        parent[static_cast<std::size_t>(goalIdx)] = u;
                    }
                }
                for (const auto& e : navAdj_[static_cast<std::size_t>(u)]) {
                    if (done[static_cast<std::size_t>(e.to)]) continue;
                    const NavNode& pv = navNodes_[static_cast<std::size_t>(e.to)];
                    const double w = edgeCost(pu.x, pu.y, pv.x, pv.y, e.len, enemyTowers);
                    if (bd + w < best[static_cast<std::size_t>(e.to)]) {
                        best[static_cast<std::size_t>(e.to)] = bd + w;
                        parent[static_cast<std::size_t>(e.to)] = u;
                    }
                }
            }
        }
        if (best[static_cast<std::size_t>(goalIdx)] >= kInf * 0.5) return false;
        std::vector<int> rev;
        int cur = goalIdx;
        int guard = 0;
        while (cur != startIdx && cur >= 0 && guard++ < n + 3) {
            rev.push_back(cur);
            cur = parent[static_cast<std::size_t>(cur)];
        }
        if (cur != startIdx) return false;
        out.pts.clear();
        for (auto it = rev.rbegin(); it != rev.rend(); ++it) {
            const int idx = *it;
            if (idx == goalIdx) {
                out.pts.push_back(NavNode{gx, gy});
            } else if (idx >= 0 && idx < n) {
                out.pts.push_back(navNodes_[static_cast<std::size_t>(idx)]);
            }
        }
        out.idx = 0;
        out.valid = !out.pts.empty();
        return out.valid;
    }

    cr011::QueenAction moveToward(const PublicView& view, double qx, double qy,
                                  double gx, double gy) const {
        // Note: route cache is mutable policy state despite const helper usage;
        // navigation is invoked from non-const play(). This method mutates
        // route_ via a local static-free workaround below.
        return const_cast<CompactFortressBoss*>(this)->moveTowardImpl(view, qx, qy, gx, gy);
    }

    cr011::QueenAction moveTowardImpl(const PublicView& view, double qx, double qy,
                                      double gx, double gy) {
        std::vector<Circle> all;
        collectCircles(view, all);
        const bool directClear = segmentClear(qx, qy, gx, gy, all);
        if (directClear) {
            route_.valid = false;
            return makeMoveAction(qx, qy, gx, gy);
        }
        bool needRoute = true;
        if (route_.valid && dist(route_.goalX, route_.goalY, gx, gy) <= 2.0) {
            while (route_.idx < static_cast<int>(route_.pts.size()) &&
                   dist(qx, qy,
                        route_.pts[static_cast<std::size_t>(route_.idx)].x,
                        route_.pts[static_cast<std::size_t>(route_.idx)].y) < 8.0) {
                ++route_.idx;
            }
            if (route_.idx < static_cast<int>(route_.pts.size())) {
                const NavNode& wp = route_.pts[static_cast<std::size_t>(route_.idx)];
                if (segmentClear(qx, qy, wp.x, wp.y, all)) needRoute = false;
            }
        }
        if (needRoute) {
            Route fresh;
            if (findRoute(view, qx, qy, gx, gy, fresh)) {
                fresh.goalX = gx;
                fresh.goalY = gy;
                route_ = std::move(fresh);
            } else {
                route_.valid = false;
            }
        }
        if (route_.valid && route_.idx < static_cast<int>(route_.pts.size())) {
            const NavNode& wp = route_.pts[static_cast<std::size_t>(route_.idx)];
            return makeMoveAction(qx, qy, wp.x, wp.y);
        }
        // Last-resort local detour fallback.
        double tx = gx;
        double ty = gy;
        double bestSc = 1e30;
        for (int i = 0; i < 16; ++i) {
            const double ang = 2.0 * kPi * static_cast<double>(i) / 16.0;
            const double px = clampd(qx + 60.0 * std::cos(ang), 30.0, 1890.0);
            const double py = clampd(qy + 60.0 * std::sin(ang), 30.0, 970.0);
            double pen = 0.0;
            for (const auto& c : all) {
                const double d = dist(px, py, c.x, c.y);
                if (d < c.r) pen += (c.r - d) * 6.0;
            }
            double sc = dist(px, py, gx, gy) + pen;
            if (sc < bestSc - 1e-9) {
                bestSc = sc;
                tx = px;
                ty = py;
            }
        }
        return makeMoveAction(qx, qy, tx, ty);
    }

    static cr011::QueenAction makeMoveAction(double qx, double qy, double tx,
                                           double ty) {
        int mx = clampInt(iround(tx), 30, 1890);
        int my = clampInt(iround(ty), 30, 970);
        if (mx == iround(qx) && my == iround(qy)) {
            // Always issue a real displacement if the rounded target equals the
            // current snapped queen position.
            const double dx = tx - qx;
            const double dy = ty - qy;
            if (std::abs(dx) >= std::abs(dy))
                mx += dx >= 0.0 ? 1 : -1;
            else
                my += dy >= 0.0 ? 1 : -1;
            mx = clampInt(mx, 30, 1890);
            my = clampInt(my, 30, 970);
        }
        return cr011::QueenAction::move(mx, my);
    }

    static void projectQueenPoint(double& x, double& y, const PublicView& view) {
        for (int pass = 0; pass < 2; ++pass) {
            for (const auto& s : view.sites) {
                const double dx = x - s.x;
                const double dy = y - s.y;
                const double rr = static_cast<double>(s.r) + 30.5;
                const double d2 = dx * dx + dy * dy;
                if (d2 >= rr * rr) continue;
                const double d = std::sqrt(d2);
                if (d < 1e-6) {
                    x = s.x + rr;
                } else {
                    x = s.x + dx * (rr / d);
                    y = s.y + dy * (rr / d);
                }
            }
            x = clampd(x, 30.0, 1890.0);
            y = clampd(y, 30.0, 970.0);
        }
    }

    // ---------------------------------------------------------------------
    // Tactical defense: pursuit-aware kiting and threat-safe repair
    // ---------------------------------------------------------------------
    struct SimKnight {
        double x = 0.0;
        double y = 0.0;
        int hp = 25;
    };
    struct SimTower {
        double x = 0.0;
        double y = 0.0;
        int r = 0;
        int hp = 0;
        double range = 0.0;
        double qx = 0.0;
        double qy = 0.0;
    };
    struct SimEnemyTower {
        double x = 0.0;
        double y = 0.0;
        int r = 0;
        double range = 0.0;
    };
    struct SimGiant {
        double x = 0.0;
        double y = 0.0;
        int hp = 200;
    };

    struct DefenseScenario {
        double qx = 0.0;
        double qy = 0.0;
        double targetX = 0.0;
        double targetY = 0.0;
        double dirX = 0.0;
        double dirY = 0.0;
        bool repair = false;
        bool wait = false;
        bool heading = false;
        bool approach = false;
        double goalX = 0.0;
        double goalY = 0.0;
        bool buildTower = false;
        double buildX = 0.0;
        double buildY = 0.0;
        int buildR = 0;
        int repairTower = -1;
        double orbitCx = 0.0;
        double orbitCy = 0.0;
        double orbitR = 0.0;
        double orbitDir = 0.0;
        bool orbit = false;
    };

    struct SimKnightMoveHelper {
        std::vector<Circle> siteDisks;
        static void step(SimKnight& k, double qx, double qy,
                         const std::vector<Circle>& sites) {
            for (int s = 0; s < 5; ++s) {
                const double dx = qx - k.x;
                const double dy = qy - k.y;
                const double d = std::sqrt(dx * dx + dy * dy);
                if (d > 50.0) {
                    if (d < 20.0) {
                        k.x = qx;
                        k.y = qy;
                    } else {
                        k.x += dx / d * 20.0;
                        k.y += dy / d * 20.0;
                    }
                }
                for (const auto& c : sites) {
                    const double sx = k.x - c.x;
                    const double sy = k.y - c.y;
                    const double rr = c.r;
                    const double n2 = sx * sx + sy * sy;
                    if (n2 >= rr * rr) continue;
                    const double nlen = std::sqrt(n2);
                    if (nlen < 1e-6) {
                        k.x = c.x + rr;
                    } else {
                        k.x = c.x + sx * (rr / nlen);
                        k.y = c.y + sy * (rr / nlen);
                    }
                }
                const double qdx = k.x - qx;
                const double qdy = k.y - qy;
                const double qd = std::sqrt(qdx * qdx + qdy * qdy);
                if (qd < 50.0) {
                    if (qd < 1e-6) {
                        k.x = qx + 50.0;
                    } else {
                        k.x = qx + qdx * (50.0 / qd);
                        k.y = qy + qdy * (50.0 / qd);
                    }
                }
                k.x = clampd(k.x, 20.0, 1900.0);
                k.y = clampd(k.y, 20.0, 980.0);
            }
        }
    };

    double simulateDefense(const PublicView& view, std::vector<SimKnight> knights,
                           std::vector<SimTower> towers,
                           const std::vector<SimEnemyTower>& enemyTowers,
                           const std::vector<SimGiant>& inputGiants,
                           const std::vector<Circle>& knightSites,
                           const DefenseScenario& sc, int queenHp) const {
        std::vector<SimGiant> giants = inputGiants;
        (void)view;
        double qx = sc.qx;
        double qy = sc.qy;
        int qhp = queenHp;
        double score = 0.0;
        const int horizon = 6;
        double orbitAng = sc.orbitR > 1e-6
                              ? std::atan2(sc.qy - sc.orbitCy,
                                           sc.qx - sc.orbitCx)
                              : 0.0;
        for (int step = 0; step < horizon; ++step) {
            if (step == 0) {
                if (sc.repair && sc.repairTower >= 0 &&
                    sc.repairTower < static_cast<int>(towers.size())) {
                    SimTower& t = towers[static_cast<std::size_t>(sc.repairTower)];
                    if (t.hp > 0) t.hp = std::min(800, t.hp + 100);
                } else if (sc.buildTower) {
                    SimTower t;
                    t.x = sc.buildX;
                    t.y = sc.buildY;
                    t.r = sc.buildR;
                    t.hp = 200;
                    t.range = rangeFromHp(t.hp, t.r);
                    towers.push_back(t);
                } else if (sc.orbit) {
                    orbitAng += (kQueenSpeed / std::max(1.0, sc.orbitR)) *
                                sc.orbitDir;
                    qx = sc.orbitCx + std::cos(orbitAng) * sc.orbitR;
                    qy = sc.orbitCy + std::sin(orbitAng) * sc.orbitR;
                    qx = clampd(qx, 30.0, 1890.0);
                    qy = clampd(qy, 30.0, 970.0);
                    projectQueenPoint(qx, qy, view);
                } else if (!sc.wait && !sc.repair) {
                    qx = sc.targetX;
                    qy = sc.targetY;
                    projectQueenPoint(qx, qy, view);
                }
            }
            // Receding-horizon model: keep executing the root move across the
            // whole horizon (continuing heading, approaching a goal point, or
            // orbiting a tower) instead of freezing once inside cover.  A
            // repair scenario keeps spending its action on the touched tower.
            if (step > 0) {
                if (sc.repair && sc.repairTower >= 0 &&
                    sc.repairTower < static_cast<int>(towers.size())) {
                    SimTower& t = towers[static_cast<std::size_t>(sc.repairTower)];
                    if (t.hp > 0) t.hp = std::min(800, t.hp + 100);
                } else if (!sc.wait && !sc.buildTower) {
                    if (sc.orbit) {
                        orbitAng += (kQueenSpeed / std::max(1.0, sc.orbitR)) *
                                    sc.orbitDir;
                        qx = sc.orbitCx + std::cos(orbitAng) * sc.orbitR;
                        qy = sc.orbitCy + std::sin(orbitAng) * sc.orbitR;
                    } else if (sc.heading) {
                        qx += sc.dirX * kQueenSpeed;
                        qy += sc.dirY * kQueenSpeed;
                    } else if (sc.approach) {
                        const double dx = sc.goalX - qx;
                        const double dy = sc.goalY - qy;
                        const double dd = std::sqrt(dx * dx + dy * dy);
                        if (dd > 1.0) {
                            const double mv = std::min(kQueenSpeed, dd);
                            qx += dx / dd * mv;
                            qy += dy / dd * mv;
                        }
                    }
                    qx = clampd(qx, 30.0, 1890.0);
                    qy = clampd(qy, 30.0, 970.0);
                    projectQueenPoint(qx, qy, view);
                }
            }

            // Enemy knights chase with five fifth-turn substeps, collide with
            // site disks and stop/attack within contact range.
            for (auto& k : knights) {
                if (k.hp <= 0) continue;
                SimKnightMoveHelper::step(k, qx, qy, knightSites);
                if (dist(k.x, k.y, qx, qy) < 55.0) {
                    --qhp;
                    score -= 50.0;
                }
            }
            for (auto& k : knights) {
                if (k.hp > 0) --k.hp;
            }

            // Enemy Giants advance to the nearest live tower and strike it.
            for (auto& g : giants) {
                if (g.hp <= 0) continue;
                int ti = -1;
                double td = 1e30;
                for (std::size_t i = 0; i < towers.size(); ++i) {
                    if (towers[i].hp <= 0) continue;
                    const double d = dist(g.x, g.y, towers[i].x, towers[i].y);
                    if (d < td) {
                        td = d;
                        ti = static_cast<int>(i);
                    }
                }
                if (ti >= 0) {
                    SimTower& tw = towers[static_cast<std::size_t>(ti)];
                    const double reach = static_cast<double>(tw.r) + 45.0;
                    if (td > reach) {
                        const double step = std::min(50.0, td - reach);
                        g.x += (tw.x - g.x) / td * step;
                        g.y += (tw.y - g.y) / td * step;
                    } else if (td <= reach) {
                        tw.hp -= 80;
                    }
                }
                --g.hp;
            }

            // Friendly towers attack the nearest enemy creep (Knight/Giant),
            // then decay.
            for (auto& t : towers) {
                if (t.hp <= 0) continue;
                int bestK = -1;
                int bestG = -1;
                double bestD = 1e30;
                for (std::size_t i = 0; i < knights.size(); ++i) {
                    if (knights[i].hp <= 0) continue;
                    const double d = dist(t.x, t.y, knights[i].x, knights[i].y);
                    if (d < bestD) {
                        bestD = d;
                        bestK = static_cast<int>(i);
                        bestG = -1;
                    }
                }
                for (std::size_t i = 0; i < giants.size(); ++i) {
                    if (giants[i].hp <= 0) continue;
                    const double d = dist(t.x, t.y, giants[i].x, giants[i].y);
                    if (d < bestD) {
                        bestD = d;
                        bestK = -1;
                        bestG = static_cast<int>(i);
                    }
                }
                if (bestD < t.range && (bestK >= 0 || bestG >= 0)) {
                    const int dmg =
                        3 + static_cast<int>((t.range - (bestD - t.r)) / 200.0);
                    if (bestK >= 0) {
                        SimKnight& kk = knights[static_cast<std::size_t>(bestK)];
                        kk.hp -= dmg;
                        score += 4.0;
                        if (kk.hp <= 0) score += 26.0;
                    } else {
                        SimGiant& gg = giants[static_cast<std::size_t>(bestG)];
                        gg.hp -= dmg;
                        score += 4.0;
                        if (gg.hp <= 0) score += 30.0;
                    }
                }
                t.hp -= 4;
                if (t.hp <= 0) score -= 55.0;
                t.range = rangeFromHp(t.hp, t.r);
            }

            // Enemy towers shoot the queen when in range.
            for (const auto& et : enemyTowers) {
                const double d = dist(qx, qy, et.x, et.y);
                if (d < et.range) {
                    const int dmg =
                        1 + static_cast<int>((et.range - (d - et.r)) / 200.0);
                    qhp -= std::max(1, dmg);
                    score -= 35.0 * std::max(1, dmg);
                }
            }

            int cover = 0;
            for (const auto& t : towers) {
                if (t.hp <= 0) continue;
                if (dist(qx, qy, t.x, t.y) <= t.range) ++cover;
            }
            const double guardDist = dist(qx, qy, static_cast<double>(guardX_),
                                          static_cast<double>(guardY_));
            int liveTowers = 0;
            for (const auto& t : towers)
                if (t.hp > 0) ++liveTowers;
            if (cover >= 2) {
                score += 46.0;
            } else if (cover == 1) {
                score += liveTowers >= 2 ? 12.0 : 26.0;
                if (liveTowers >= 2) score -= 16.0;
            } else {
                score -= 38.0;
                score -= std::min(140.0, guardDist) * 0.16;
            }
            if (guardDist > 180.0)
                score -= (guardDist - 180.0) * 0.06;
            const double edge = std::min(
                std::min(qx - 30.0, 1890.0 - qx),
                std::min(qy - 30.0, 970.0 - qy));
            if (edge < 90.0) score -= (90.0 - edge) * 0.22;
            if (qhp <= 0) {
                score -= 100000.0;
                break;
            }
        }
        if (qhp > 0) {
            int cover = 0;
            for (const auto& t : towers)
                if (t.hp > 0 && dist(qx, qy, t.x, t.y) <= t.range) ++cover;
            if (cover >= 2) score += 110.0;
            else if (cover == 1) score += 25.0;
            else score -= 85.0;
            const double guardDist = dist(qx, qy, static_cast<double>(guardX_),
                                          static_cast<double>(guardY_));
            score -= std::min(160.0, guardDist) * 0.10;
        }
        score += 2.0 * static_cast<double>(qhp);
        return score;
    }

    cr011::QueenAction chooseDefense(const PublicView& view, double qx,
                                     double qy) const {
        double qhpD = 0.0;
        {
            double qx2, qy2;
            int hp = 0;
            if (findOwnQueen(view, qx2, qy2, hp)) qhpD = static_cast<double>(hp);
        }
        const int queenHp = static_cast<int>(qhpD);

        std::vector<SimKnight> knights;
        for (const auto& u : view.units) {
            if (u.side == 1 && u.type == 0 && u.hp > 0)
                knights.push_back(SimKnight{u.x, u.y, u.hp});
        }
        if (knights.empty()) return cr011::QueenAction::wait();

        std::vector<SimTower> towers;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1 && s.value > 0) {
                SimTower t;
                t.x = s.x;
                t.y = s.y;
                t.r = s.r;
                t.hp = s.value;
                t.range = s.sub > 0 ? static_cast<double>(s.sub)
                                    : rangeFromHp(s.value, s.r);
                towers.push_back(t);
            }
        }
        std::vector<SimEnemyTower> enemyTowers;
        for (const auto& s : view.sites) {
            if (s.side == 1 && s.kind == 1) {
                const double range =
                    s.sub > 0 ? static_cast<double>(s.sub)
                              : rangeFromHp(s.value, s.r);
                if (range > 0.0)
                    enemyTowers.push_back(SimEnemyTower{s.x, s.y, s.r, range});
            }
        }
        std::vector<Circle> knightSites;
        knightSites.reserve(view.sites.size());
        for (const auto& s : view.sites)
            knightSites.push_back(Circle{s.x, s.y, static_cast<double>(s.r) + 20.0});
        std::vector<SimGiant> giants;
        for (const auto& u : view.units) {
            if (u.side == 1 && u.type == 2 && u.hp > 0)
                giants.push_back(SimGiant{u.x, u.y, u.hp});
        }

        int touchedTowerIdx = -1;
        if (view.touched >= 0) {
            const PublicSite* ts = findSite(view, view.touched);
            if (ts && ts->side == 0 && ts->kind == 1 && ts->value < 790) {
                int idx = 0;
                for (const auto& s : view.sites) {
                    if (s.side == 0 && s.kind == 1 && s.value > 0) {
                        if (s.id == ts->id) touchedTowerIdx = idx;
                        ++idx;
                    }
                }
            }
        }

        std::vector<Circle> circles;
        collectCircles(view, circles);

        DefenseScenario bestSc;
        bestSc.qx = qx;
        bestSc.qy = qy;
        bestSc.wait = true;
        double bestScore = simulateDefense(view, knights, towers, enemyTowers,
                                           giants, knightSites, bestSc, queenHp);

        int bestMoveX = 0;
        int bestMoveY = 0;
        bool bestIsMove = false;
        bool bestIsRepair = false;
        bool bestIsBuildTower = false;

        auto evaluateHeading = [&](double dx, double dy) {
            const double dl = std::sqrt(dx * dx + dy * dy);
            if (dl < 1e-6) return;
            dx /= dl;
            dy /= dl;
            double nx = qx + 60.0 * dx;
            double ny = qy + 60.0 * dy;
            double tx = clampd(nx, 30.0, 1890.0);
            double ty = clampd(ny, 30.0, 970.0);
            projectQueenPoint(tx, ty, view);
            if (!segmentClear(qx, qy, tx, ty, circles)) {
                if (dist(qx, qy, tx, ty) < 18.0) return;
            }
            const int mx = clampInt(iround(tx), 30, 1890);
            const int my = clampInt(iround(ty), 30, 970);
            if (mx == iround(qx) && my == iround(qy)) return;
            DefenseScenario sc;
            sc.qx = qx;
            sc.qy = qy;
            sc.dirX = dx;
            sc.dirY = dy;
            sc.heading = true;
            sc.targetX = static_cast<double>(mx);
            sc.targetY = static_cast<double>(my);
            const double s = simulateDefense(view, knights, towers, enemyTowers,
                                             giants, knightSites, sc, queenHp);
            if (s > bestScore + 1e-9) {
                bestScore = s;
                bestIsMove = true;
                bestIsRepair = false;
                bestIsBuildTower = false;
                bestMoveX = mx;
                bestMoveY = my;
            }
        };

        // Evaluate the 16 fixed headings persisted over the tactical horizon.
        for (int i = 0; i < 16; ++i) {
            const double ang = 2.0 * kPi * static_cast<double>(i) / 16.0;
            evaluateHeading(std::cos(ang), std::sin(ang));
        }
        // Explicit tangents around the nearest pursuing Knight give exact
        // orbital-kiting directions between the 22.5-degree heading grid.
        {
            double kx = 0.0, ky = 0.0, kd = 1e30;
            for (const auto& k : knights) {
                if (k.hp <= 0) continue;
                const double d = dist(k.x, k.y, qx, qy);
                if (d < kd) {
                    kd = d;
                    kx = k.x;
                    ky = k.y;
                }
            }
            if (kd < 1e29) {
                const double rx = qx - kx;
                const double ry = qy - ky;
                const double rl = std::max(1e-6, std::sqrt(rx * rx + ry * ry));
                const double ux = rx / rl;
                const double uy = ry / rl;
                evaluateHeading(ux, uy);
                evaluateHeading(-uy, ux);
                evaluateHeading(uy, -ux);
                evaluateHeading(-ux, -uy);
            }
        }

        // Orbital kiting around the nearest friendly towers.  The orbit is
        // simulated continuously over the horizon so a route that stays in
        // overlapping coverage while Knights chase is scored honestly.
        {
            std::vector<int> towerOrder;
            for (std::size_t i = 0; i < towers.size(); ++i) {
                if (towers[i].hp > 0) towerOrder.push_back(static_cast<int>(i));
            }
            std::sort(towerOrder.begin(), towerOrder.end(),
                      [&](int a, int b) {
                          const double da =
                              dist(qx, qy, towers[static_cast<std::size_t>(a)].x,
                                   towers[static_cast<std::size_t>(a)].y);
                          const double db =
                              dist(qx, qy, towers[static_cast<std::size_t>(b)].x,
                                   towers[static_cast<std::size_t>(b)].y);
                          return da < db;
                      });
            if (towerOrder.size() > 2) towerOrder.resize(2);
            for (int ti : towerOrder) {
                const SimTower& tw = towers[static_cast<std::size_t>(ti)];
                const double baseR = std::max(
                    static_cast<double>(tw.r) + 45.0,
                    dist(qx, qy, tw.x, tw.y));
                for (double sign : {1.0, -1.0}) {
                    DefenseScenario sc;
                    sc.qx = qx;
                    sc.qy = qy;
                    sc.orbit = true;
                    sc.orbitCx = tw.x;
                    sc.orbitCy = tw.y;
                    sc.orbitR = baseR;
                    sc.orbitDir = sign;
                    const double a0 = std::atan2(qy - tw.y, qx - tw.x) +
                                      (kQueenSpeed / baseR) * sign;
                    double tx = clampd(tw.x + std::cos(a0) * baseR, 30.0, 1890.0);
                    double ty = clampd(tw.y + std::sin(a0) * baseR, 30.0, 970.0);
                    projectQueenPoint(tx, ty, view);
                    const int mx = clampInt(iround(tx), 30, 1890);
                    const int my = clampInt(iround(ty), 30, 970);
                    if (mx == iround(qx) && my == iround(qy)) continue;
                    const double s = simulateDefense(
                        view, knights, towers, enemyTowers, giants, knightSites,
                        sc, queenHp);
                    if (s > bestScore + 1e-9) {
                        bestScore = s;
                        bestIsMove = true;
                        bestIsRepair = false;
                        bestIsBuildTower = false;
                        bestMoveX = mx;
                        bestMoveY = my;
                    }
                }
            }
        }

        // Extra explicit approach candidates: low-HP towers and the fortress
        // guard point (quantised headings alone can miss a narrow return lane).
        std::vector<std::pair<double, double>> extraTargets;
        {
            const double gx = static_cast<double>(guardX_);
            const double gy = static_cast<double>(guardY_);
            if (dist(qx, qy, gx, gy) > 8.0) extraTargets.push_back({gx, gy});
            if (project_.active() && project_.site >= 0)
                extraTargets.push_back({project_.ax, project_.ay});
            for (int i = 0; i < 3; ++i) {
                if (towerBuilt_[static_cast<std::size_t>(i)]) continue;
                const int id = towerSite_[static_cast<std::size_t>(i)];
                const PublicSite* ts = findSite(view, id);
                if (!ts || !legalTowerNew(*ts)) continue;
                double dx = qx - ts->x;
                double dy = qy - ts->y;
                double dl = std::sqrt(dx * dx + dy * dy);
                if (dl < 1e-6) { dx = 1.0; dy = 0.0; dl = 1.0; }
                const double rad = static_cast<double>(ts->r) + 33.0;
                extraTargets.push_back({ts->x + dx / dl * rad,
                                        ts->y + dy / dl * rad});
            }
            for (const auto& s : view.sites) {
                if (s.side != 0 || s.kind != 1) continue;
                if (s.value > 480) continue;
                if (s.id == view.touched) continue;
                const double dx = qx - s.x;
                const double dy = qy - s.y;
                const double dl = std::sqrt(dx * dx + dy * dy);
                if (dl < 1e-6) continue;
                const double rad = static_cast<double>(s.r) + 33.0;
                extraTargets.push_back({s.x + dx / dl * rad,
                                        s.y + dy / dl * rad});
            }
        }
        for (const auto& tgt : extraTargets) {
            const double ddx = tgt.first - qx;
            const double ddy = tgt.second - qy;
            const double dd = std::sqrt(ddx * ddx + ddy * ddy);
            if (dd < 4.0) continue;
            const double step = std::min(60.0, dd);
            double tx = clampd(qx + ddx / dd * step, 30.0, 1890.0);
            double ty = clampd(qy + ddy / dd * step, 30.0, 970.0);
            projectQueenPoint(tx, ty, view);
            const int mx = clampInt(iround(tx), 30, 1890);
            const int my = clampInt(iround(ty), 30, 970);
            if (mx == iround(qx) && my == iround(qy)) continue;
            DefenseScenario sc;
            sc.qx = qx;
            sc.qy = qy;
            sc.approach = true;
            sc.goalX = tgt.first;
            sc.goalY = tgt.second;
            sc.targetX = static_cast<double>(mx);
            sc.targetY = static_cast<double>(my);
            const double s = simulateDefense(view, knights, towers, enemyTowers,
                                             giants, knightSites, sc, queenHp);
            if (s > bestScore + 1e-9) {
                bestScore = s;
                bestIsMove = true;
                bestIsRepair = false;
                bestIsBuildTower = false;
                bestMoveX = mx;
                bestMoveY = my;
            }
        }

        // Emergency repair-on-touch: a damaged friendly tower under the
        // Queen can be reinforced while Knights surround her.
        if (touchedTowerIdx >= 0 && touchedTowerIdx < static_cast<int>(towers.size())) {
            DefenseScenario sc;
            sc.qx = qx;
            sc.qy = qy;
            sc.repair = true;
            sc.repairTower = touchedTowerIdx;
            const double s = simulateDefense(view, knights, towers, enemyTowers,
                                             giants, knightSites, sc, queenHp);
            if (s > bestScore + 1e-9) {
                bestScore = s;
                bestIsMove = false;
                bestIsRepair = true;
                bestIsBuildTower = false;
            }
        }
        // Emergency tower-on-touch: when opening defenses are complete and
        // the Queen is touching a legal empty site under direct threat, a
        // defensive tower can be raised immediately instead of fleeing.
        if (view.touched >= 0) {
            bool openingTowersDone = true;
            for (int i = 0; i < 3; ++i) {
                if (towerSite_[static_cast<std::size_t>(i)] >= 0 &&
                    !towerBuilt_[static_cast<std::size_t>(i)])
                    openingTowersDone = false;
            }
            const PublicSite* ts = findSite(view, view.touched);
            bool isCoreTowerSite = false;
            if (ts) {
                for (int id : towerSite_)
                    if (id == ts->id) isCoreTowerSite = true;
            }
            bool covered = false;
            for (const auto& t : towers)
                if (t.hp > 0 && dist(qx, qy, t.x, t.y) <= t.range) covered = true;
            if ((openingTowersDone || isCoreTowerSite) && ts &&
                legalTowerNew(*ts) &&
                (queenHp <= 35 || !covered ||
                 nearestEnemyKnight(view, qx, qy) <= 150.0)) {
                DefenseScenario sc;
                sc.qx = qx;
                sc.qy = qy;
                sc.buildTower = true;
                sc.buildX = ts->x;
                sc.buildY = ts->y;
                sc.buildR = ts->r;
                const double s = simulateDefense(view, knights, towers,
                                                 enemyTowers, giants, knightSites,
                                                 sc, queenHp);
                if (s > bestScore + 1e-9) {
                    bestScore = s;
                    bestIsMove = false;
                    bestIsRepair = false;
                    bestIsBuildTower = true;
                }
            }
        }
        {
            DefenseScenario sc;
            sc.qx = qx;
            sc.qy = qy;
            sc.wait = true;
            const double s = simulateDefense(view, knights, towers, enemyTowers,
                                             giants, knightSites, sc, queenHp);
            if (s > bestScore + 1e-9) {
                bestScore = s;
                bestIsMove = false;
                bestIsRepair = false;
                bestIsBuildTower = false;
            }
        }

        if (bestIsMove) return cr011::QueenAction::move(bestMoveX, bestMoveY);
        if (bestIsRepair) {
            const PublicSite* ts = findSite(view, view.touched);
            if (ts && ts->side == 0 && ts->kind == 1 && ts->value < 790)
                return cr011::QueenAction::build_at(ts->id, cr011::BuildKind::Tower);
        }
        if (bestIsBuildTower) {
            const PublicSite* ts = findSite(view, view.touched);
            if (ts && legalTowerNew(*ts))
                return cr011::QueenAction::build_at(ts->id, cr011::BuildKind::Tower);
        }
        return cr011::QueenAction::wait();
    }

    // ---------------------------------------------------------------------
    // Idle / defensive positioning and training
    // ---------------------------------------------------------------------
    cr011::QueenAction idleAction(const PublicView& view, double qx,
                                  double qy) const {
        // If a damaged tower is already touched in relative safety, maintain it.
        if (view.touched >= 0) {
            const PublicSite* ts = findSite(view, view.touched);
            if (ts && ts->side == 0 && ts->kind == 1 && ts->value < 400 &&
                ts->value < 790) {
                return cr011::QueenAction::build_at(ts->id, cr011::BuildKind::Tower);
            }
        }
        const double guardDist = dist(qx, qy, static_cast<double>(guardX_),
                                      static_cast<double>(guardY_));
        double tx = static_cast<double>(guardX_);
        double ty = static_cast<double>(guardY_);
        if (guardDist < 26.0) {
            // Small deterministic patrol orbit inside overlapping coverage.
            const double ang =
                2.0 * kPi * static_cast<double>((view.turn * 3) % 12) / 12.0;
            tx = static_cast<double>(guardX_) + 22.0 * std::cos(ang);
            ty = static_cast<double>(guardY_) + 22.0 * std::sin(ang);
            if (dist(tx, ty, qx, qy) < 10.0) {
                tx = static_cast<double>(guardX_) + 30.0 * guardDx_;
                ty = static_cast<double>(guardY_) + 30.0 * guardDy_;
            }
            tx = clampd(tx, 33.0, 1887.0);
            ty = clampd(ty, 33.0, 967.0);
        }
        return moveToward(view, qx, qy, tx, ty);
    }

    void fillTrain(const PublicView& view, cr011::TrainAction& train) const {
        // Knight-only production. Only ready owned Knight barracks are used;
        // late purchases too close to the horizon to move are suppressed.
        if (view.remaining < 7) return;
        int income = 0;
        for (const auto& s : view.sites)
            if (s.side == 0 && s.kind == 0) income += std::max(0, s.value);
        int gold = view.gold;
        double ex = 960.0, ey = 500.0;
        findEnemyQueen(view, ex, ey);
        std::vector<std::pair<double, int>> ready;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 2 && s.sub == 0 && s.value == 0) {
                const double dEnemy = dist(s.x, s.y, ex, ey);
                // Skip purchases that cannot plausibly reach an engagement
                // before the horizon.
                const int needTurns = 5 + static_cast<int>(dEnemy / 100.0) + 2;
                if (view.remaining < needTurns) continue;
                ready.push_back({dEnemy, s.id});
            }
        }
        std::sort(ready.begin(), ready.end());
        if (ready.empty()) return;
        // Stable opening double-punch: wait briefly so the first and second
        // batches can be purchased five turns apart (G >= 80, G+5I >= 160).
        if (ownTrainCount_ == 0 && view.turn <= 13 && gold >= 80 &&
            gold + 5 * income < 160) {
            return;
        }
        for (const auto& cand : ready) {
            if (gold < 80) break;
            const int id = cand.second;
            train.sites.push_back(id);
            gold -= 80;
        }
        if (!train.sites.empty()) {
            const_cast<CompactFortressBoss*>(this)->ownTrainCount_ +=
                static_cast<int>(train.sites.size());
        }
    }
};

using CompactFortress = CompactFortressBoss;

} // namespace cr011::opponents::fortress
