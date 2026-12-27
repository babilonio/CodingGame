// CR-010 Wave 3 Track 2 (siege scheduler) variants on top of frozen CR-009.
//
// Eight discrete configurations (index 0 is the untouched CR-009 control):
//   0 cr009_ctrl            frozen CR-009 behavior (delegates to base)
//   1 reserve_only          funded Knight reserve; no coordinated saving/hold
//   2 orig_trigger_coord3   hostile>=3 income>=6, coordinated Giant+Knights, hold<=3
//   3 orig_trigger_coord5   hostile>=3 income>=6, coordinated Giant+Knights, hold<=5
//   4 two_tower_funded      hostile>=2 income>=6, funded reserve, no hold
//   5 two_tower_coord3      hostile>=2 income>=6, coordinated, hold<=3
//   6 fortress_inc5_coord3  hostile>=3, income>=5 when funded, coordinated, hold<=3
//   7 fortress_sync_giant   hostile>=3, coordinated contact-timed Knight burst,
//                           cancel-safe, hold<=5
//
// Only scheduling is changed; all movement/building/evasion branches are
// copied verbatim from CR-009.  Includes the frozen CR-009 source under an
// internal namespace so candidate wrappers expose namespace candidate_bot.
#pragma once

#include <algorithm>
#include <cmath>
#include <string>
#include <utility>
#include <vector>

#ifndef LOCAL_ARENA
#define T2_SIEGE_TEMP_LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#undef strategy
#define strategy t2base
#include "../../cr009/candidate.cpp"
#undef strategy
#ifdef T2_SIEGE_TEMP_LOCAL_ARENA
#undef LOCAL_ARENA
#undef T2_SIEGE_TEMP_LOCAL_ARENA
#endif

namespace track2 {
using namespace std;
using t2base::Point;
using t2base::Plan;
using t2base::Site;
using t2base::Sites;
using t2base::Unit;
using t2base::dist;
using t2base::d2;
using t2base::build;
using t2base::moveTo;
using t2base::step;

struct Config {
    bool control = false;
    int triggerHostile = 3;
    int incomeMin = 6;
    bool income5Funded = false;
    bool fundedReserve = false;
    int holdMax = 0;
    bool burstSync = false;
};

inline Config config_for(int index) {
    Config c{};
    switch (index) {
    case 0:
        c.control = true;
        break;
    case 1:
        // Ablation: remove unconditional break while cash<140; protect the
        // Knight reserve; no coordinated saving/hold.
        c.fundedReserve = true;
        break;
    case 2:
        c.fundedReserve = true;
        c.holdMax = 3;
        break;
    case 3:
        c.fundedReserve = true;
        c.holdMax = 5;
        break;
    case 4:
        c.triggerHostile = 2;
        c.fundedReserve = true;
        break;
    case 5:
        c.triggerHostile = 2;
        c.fundedReserve = true;
        c.holdMax = 3;
        break;
    case 6:
        c.incomeMin = 5;
        c.income5Funded = true;
        c.fundedReserve = true;
        c.holdMax = 3;
        break;
    case 7:
        c.fundedReserve = true;
        c.holdMax = 5;
        c.burstSync = true;
        break;
    default:
        c.control = true;
        break;
    }
    return c;
}

struct Player : t2base::Player {
    Config cfg{};
    // Arrival-hold state for one Giant target episode.
    int holdTurns = 0;
    int holdTargetId = -1;
    int holdStartIncome = 0;
    bool holdBlocked = false;

    Player() = default;
    explicit Player(const Config &config) : cfg(config) {}

    pair<string, string> play(const vector<Site> &sites,
                              const vector<Unit> &units, int gold,
                              int touched, const Plan &c = Plan{}) {
        if (cfg.control)
            return t2base::Player::play(sites, units, gold, touched, c);

        Unit q{}, enemy{};
        vector<Unit> threats;
        bool giantOut = false;
        bool hasGiant = false;
        Point giantPos{};
        for (auto u : units) {
            if (u.type == -1) (u.side ? enemy : q) = u;
            if (u.side && u.type == 0) threats.push_back(u);
            if (!u.side && u.type == 2) {
                giantOut = true;
                hasGiant = true;
                giantPos = {u.x, u.y};
            }
        }
        if (turn == 0) home = q;
        ++turn;
        comeback = (comeback && c.commit) || q.hp + c.deficit <= enemy.hp;
        stalled = dist(previous, q) < 5 ? stalled + 1 : 0;
        previous = q;
        Sites towers, hostile, ready;
        int income = 0, bars = 0, giants = 0, archers = 0;
        int readyKnights = 0, readyGiants = 0, readyArchers = 0;
        const Site *here = nullptr;
        const Site *giantBar = nullptr;
        vector<int> mines;
        for (auto &s : sites) {
            if (s.id == touched) here = &s;
            if (s.cap > 0) cap[s.id] = s.cap;
            if (!s.gold) empty[s.id] = 1;
            if (s.kind == -1 &&
                find(lastMines.begin(), lastMines.end(), s.id) != lastMines.end())
                avoid[s.id] = turn + 15;
            if (s.side == 1 && s.kind == 1) hostile.push_back(&s);
            if (s.side != 0) continue;
            if (s.kind == 0) {
                income += s.value;
                mines.push_back(s.id);
            }
            if (s.kind == 1) towers.push_back(&s);
            if (s.kind == 2) {
                bars += s.sub == 0;
                archers += s.sub == 1;
                giants += s.sub == 2;
                if (s.sub == 2) {
                    if (s.value) giantOut = true;
                    if (!giantBar || s.value > 0) giantBar = &s;
                }
                if (!s.value) {
                    ready.push_back(&s);
                    if (s.sub == 0) ++readyKnights;
                    else if (s.sub == 1) ++readyArchers;
                    else if (s.sub == 2) ++readyGiants;
                }
            }
        }
        lastMines = move(mines);
        double nearest = 1e6;
        for (auto &u : threats) nearest = min(nearest, dist(u, q));

        // Knight reserve: keep 80 for the next Knight wave, or 160 when two
        // genuinely idle Knight barracks can synchronize a two-batch wave.
        const int reserve =
            (readyKnights >= 2) ? 160 : (bars > 0 ? 80 : 0);

        const bool coordinated = (cfg.holdMax > 0 || cfg.burstSync);
        const bool canBoost = coordinated && bars > 0 && !hostile.empty() &&
                              turn < 214 && income >= cfg.incomeMin &&
                              int(hostile.size()) >= cfg.triggerHostile;

        bool fundedNow = gold >= 140 + reserve ||
                         (canBoost && gold >= 140);
        bool siege = false;
        if (turn < 214 && int(hostile.size()) >= cfg.triggerHostile) {
            if (income >= 6)
                siege = true;
            else if (cfg.income5Funded && income >= cfg.incomeMin)
                siege = fundedNow || canBoost;
        }

        // Arrival-time coordination for an already-training or marching Giant.
        bool holdThisTurn = false;
        const bool holdEligible = coordinated && cfg.holdMax > 0 && giantOut &&
                                  !hostile.empty() && readyKnights > 0 &&
                                  turn < 214 && income >= cfg.incomeMin;
        if (!holdEligible) {
            if (holdTurns > 0) {
                // Cancel immediately on income drop / vanished wave / cutoff.
                holdTurns = 0;
                holdBlocked = true;
            }
            if (!giantOut || hostile.empty() || turn >= 214) {
                holdTurns = 0;
                holdBlocked = false;
                holdTargetId = -1;
                holdStartIncome = 0;
            }
        } else {
            Point gpos = hasGiant ? giantPos
                                  : (giantBar ? Point{giantBar->x, giantBar->y}
                                              : Point{});
            const Site *targetTower = nullptr;
            double bestTower = 1e30;
            for (auto h : hostile) {
                double dd = d2(gpos, *h);
                if (dd < bestTower) {
                    bestTower = dd;
                    targetTower = h;
                }
            }
            if (targetTower) {
                bool targetChanged = false;
                if (holdTargetId != targetTower->id) {
                    if (holdTurns > 0) targetChanged = true;
                    holdTurns = 0;
                    holdBlocked = false;
                    holdTargetId = targetTower->id;
                }
                const double giantTrainRem = hasGiant ? 0.0 : 10.0;
                const double giantDist = sqrt(bestTower);
                const double giantArrival =
                    giantTrainRem + giantDist / 50.0;
                double knightArrivalMin = 1e30;
                for (auto s : ready)
                    if (s->sub == 0)
                        knightArrivalMin =
                            min(knightArrivalMin,
                                5.0 + dist(*s, *targetTower) / 100.0);
                const double gap = giantArrival - knightArrivalMin;

                // Cancel immediately if income drops or the target tower
                // disappears or the arrival window passes.
                bool cancel = targetChanged;
                if (holdTurns > 0 &&
                    (income < holdStartIncome || income < cfg.incomeMin ||
                     turn >= 214 || holdBlocked))
                    cancel = true;
                const bool inRange = hasGiant &&
                    dist(giantPos, *targetTower) <=
                        double(targetTower->r) + 40.0 + 5.0 + 10.0;
                const bool windowPassed =
                    gap <= 0.0 || (cfg.burstSync && inRange);
                if (cancel || windowPassed) {
                    if (holdTurns > 0 || windowPassed || targetChanged)
                        holdBlocked = true;
                    holdTurns = 0;
                } else if (!holdBlocked && gap > 0.0 &&
                           gap <= cfg.holdMax &&
                           holdTurns < cfg.holdMax && gold >= 80) {
                    if (holdTurns == 0)
                        holdStartIncome = income;
                    ++holdTurns;
                    holdThisTurn = true;
                    if (holdTurns >= cfg.holdMax)
                        holdBlocked = true;
                }
            } else {
                holdTurns = 0;
                holdBlocked = false;
                holdTargetId = -1;
                holdStartIncome = 0;
            }
        }

        sort(ready.begin(), ready.end(), [&](auto a, auto b) {
            return a->sub != b->sub ? a->sub > b->sub
                                    : d2(*a, enemy) < d2(*b, enemy);
        });
        string train = "TRAIN";
        int cash = gold;
        for (auto s : ready) {
            if (s->sub == 2 && (!siege || giantOut)) continue;
            if (s->sub == 1 && (!c.archer || nearest > 700)) continue;
            if (s->sub == 0 && holdThisTurn) continue;
            int price = s->sub == 0 ? 80 : s->sub == 1 ? 100 : 140;
            if (s->sub == 2 && cfg.fundedReserve) {
                const bool strictFunded = cash >= price + reserve;
                const bool coordFunded = canBoost && cash >= price;
                if (!strictFunded && !coordFunded) {
                    if (canBoost && cash < price) {
                        // Coordinated Giant funding is allowed only when a
                        // follow-up Knight wave can be aligned to its contact.
                        break;
                    }
                    // Funded reserve: never freeze Knights while saving.
                    continue;
                }
                if (cash >= price) {
                    train += " " + to_string(s->id);
                    cash -= price;
                }
                continue;
            }
            if (s->sub == 2 && cash < price) {
                if (!c.save || (140 - cash) <= income * c.save) break;
                continue;
            }
            if (s->sub == 0 && c.sync && readyKnights >= 2 &&
                hostile.size() >= 2 && cash < 160 && cash == gold &&
                income >= 6 && turn < 220)
                break;
            if (cash >= price) {
                train += " " + to_string(s->id);
                cash -= price;
            }
        }
        auto finish = [&](string action) { return make_pair(action, train); };
        bool danger = nearest < (towers.empty() ? 420 : c.flee);
        if (danger && here && !here->side && here->kind == 0 &&
            int(towers.size()) < c.emergency)
            return finish(build(*here, 1));
        if (c.recover && danger && here && here->kind == -1 &&
            towers.size() >= 2 && nearest > 200 && income < 3 &&
            here->gold > 0)
            return finish(build(*here, 0));
        if (danger && here && here->kind == -1 &&
            (towers.empty() || nearest > 155))
            return finish(build(*here, 1));
        if (danger && !towers.empty()) {
            if (c.fallback || sites.size() > 48 || threats.size() > 32) {
                auto closest = *min_element(
                    towers.begin(), towers.end(), [&](auto a, auto b) {
                        return d2(q, *a) < d2(q, *b);
                    });
                return finish(build(*closest, 1));
            }
            const Site *repair =
                here && !here->side && here->kind == 1 && here->value < 700
                    ? here
                    : nullptr;
            if (repair && nearest > 200 && repair->value < c.armor)
                return finish(build(*repair, 1));
            Plan micro = c;
            if (!comeback) micro.substeps = 0;
            return finish(evade(q, sites, towers, hostile, threats,
                                micro.substeps ? c.depth : 3, repair, micro));
        }
        if (!danger && here && !here->side) {
            if (!here->kind && here->value < here->cap && here->gold > 0)
                return finish(build(*here, 0));
            if (here->kind == 1 && here->value < c.armor &&
                (bars || gold < 80))
                return finish(build(*here, 1));
        }
        int count = int(towers.size());
        int opening = c.opening;
        bool scouted =
            any_of(sites.begin(), sites.end(), [](auto &s) { return s.cap > 0; });
        if (!towers.empty() ||
            none_of(sites.begin(), sites.end(),
                    [](auto &s) { return s.kind == -1 && s.gold > 0; }))
            opening = 0;
        if (c.start &&
            (!here || here->kind != -1 || turn != 1 || here->cap < c.start))
            opening = 0;
        int want = 0;
        if (danger)
            want = 1;
        else if (!bars && (income >= opening || turn > 16) &&
                 (income || gold >= 80))
            want = 2;
        else if (!count && income >= c.first)
            want = 1;
        else if (count == 1 && income >= max(5, c.first))
            want = 1;
        else if (count >= 2 && count < c.towers && income >= c.expand)
            want = 1;
        else if (siege && !giants)
            want = 4;
        else if (c.archer && !archers && income >= 7)
            want = 3;
        else if (bars < 2 && income >= 9)
            want = 2;
        else if (income >= c.economy)
            want = 1;
        double best = 1e9;
        const Site *goal = nullptr;
        int kind = want;
        for (auto &s : sites) {
            double travel = dist(q, s) - s.r - 30;
            int k = want;
            double score = travel + 0.14 * dist(s, home);
            if (s.kind == 1 && !s.side) {
                if (s.value >= 650 ||
                    (!bars && gold >= 80 && !danger))
                    continue;
                if (comeback && c.unblock && want >= 2 && s.value >= 300)
                    continue;
                k = 1;
                score += s.value * 0.65 + ((want != 1 || count < c.towers) ? 420 : 0);
                if (s.value < 125 && count <= 3 && income >= 3) score -= 440;
                if (s.value < 250 && count <= 3 && income >= 3)
                    score -= c.reinforce;
            } else if (s.kind != -1)
                continue;
            else if (!k) {
                if (empty[s.id]) continue;
                score -= 40 * cap[s.id];
                if (c.protect && avoid[s.id] > turn) score += 700;
            } else if (k == 1) {
                if (count >= c.towers) score += 500;
                score += 0.25 * dist(s, enemy);
                if (c.protect) score += 25 * cap[s.id];
                score += 0.01 * c.rush * dist(s, enemy);
            } else
                score += (c.forward && scouted ? 0.01 * c.push : 0.22) *
                         dist(s, enemy);
            if (c.safe)
                for (auto h : towers)
                    if (dist(s, *h) < h->sub) score -= c.safe;
            if (s.id == target && stalled <= 2) score -= 65;
            if (avoid[s.id] > turn && s.id == target && stalled > 2)
                score += 500;
            for (auto h : hostile)
                if (dist(s, *h) < h->sub + 80) score += 2000;
            if (score < best) {
                best = score;
                goal = &s;
                kind = k;
            }
        }
        if (!goal || best >= 2000) return finish("WAIT");
        target = goal->id;
        if (goal != here && stalled >= 2) {
            Point aim = *goal;
            double bestD = 1e9;
            for (int i = 0; i < 16; i++) {
                double a = 6.283185307179586 * i / 16;
                Point z = project({q.x + 60 * cos(a), q.y + 60 * sin(a)}, 30,
                                  sites);
                if (dist(q, z) < 42) continue;
                double d = dist(z, *goal);
                if (d < bestD) {
                    bestD = d;
                    aim = z;
                }
            }
            if (stalled >= 4) avoid[target] = turn + 10;
            return finish(moveTo(aim));
        }
        return finish(build(*goal, kind));
    }
};
}  // namespace track2

#ifdef T2_VARIANT
namespace candidate_bot {
using Site = track2::Site;
using Unit = track2::Unit;
struct Player : track2::Player {
    Player() : track2::Player(track2::config_for(T2_VARIANT)) {}
};
}  // namespace candidate_bot
#endif
