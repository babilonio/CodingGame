// CR-010 Wave 3 Siege Follow-Up (siege_v2) variants on top of frozen CR-009.
//
// Eight discrete configurations (index 0 is the untouched CR-009 control):
//   0 cr009_ctrl              frozen CR-009 behavior (delegates to base)
//   1 hold_k2                 active-Giant ETA hold of Knights up to 2 turns
//   2 hold_k4                 active-Giant ETA hold of Knights up to 4 turns
//   3 hold_k6                 active-Giant ETA hold of Knights up to 6 turns
//   4 hold_k4_burst           hold_k4 + bounded double-barracks burst near
//                             giant_eta ~= knight_eta
//   5 fortress4_g             hostile>=4 && income>=5 builds/funds Giants
//                             earlier with bounded save 140-cash <= 4*income
//   6 fortress4_g_hold4       fortress4_g + hold_k4
//   7 fortress3_bounded_save  original hostile>=3 && income>=6 trigger with
//                             bounded save 140-cash <= 5*income + hold_k4
//
// Only the siege/training scheduler changes; movement, building and evasion
// branches are copied verbatim from frozen CR-009. The frozen CR-009 source
// is included under namespace s2base so candidate wrappers expose
// namespace candidate_bot. See README.md for the hold-ETA definitions.
#ifndef SIEGE_V2_VARIANTS_HPP
#define SIEGE_V2_VARIANTS_HPP

#include <algorithm>
#include <cmath>
#include <string>
#include <utility>
#include <vector>

#ifndef LOCAL_ARENA
#define S2_SIEGE_TEMP_LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#undef strategy
#define strategy s2base
#include "../../cr009/candidate.cpp"
#undef strategy
#ifdef S2_SIEGE_TEMP_LOCAL_ARENA
#undef LOCAL_ARENA
#undef S2_SIEGE_TEMP_LOCAL_ARENA
#endif

namespace siege_v2 {
using namespace std;
using s2base::Point;
using s2base::Plan;
using s2base::Site;
using s2base::Sites;
using s2base::Unit;
using s2base::build;
using s2base::d2;
using s2base::dist;
using s2base::moveTo;
using s2base::step;

struct Config {
    bool control = false;
    int holdMax = 0;
    bool burstSync = false;
    bool fortress4 = false;
    int saveBound = 0;  // 0 => frozen CR-009 unconditional c.save=0 break
};

inline Config config_for(int index) {
    Config c{};
    switch (index) {
    case 0:
        c.control = true;
        break;
    case 1:
        c.holdMax = 2;
        break;
    case 2:
        c.holdMax = 4;
        break;
    case 3:
        c.holdMax = 6;
        break;
    case 4:
        c.holdMax = 4;
        c.burstSync = true;
        break;
    case 5:
        c.fortress4 = true;
        c.saveBound = 4;
        break;
    case 6:
        c.fortress4 = true;
        c.saveBound = 4;
        c.holdMax = 4;
        break;
    case 7:
        c.saveBound = 5;
        c.holdMax = 4;
        break;
    default:
        c.control = true;
        break;
    }
    return c;
}

struct Player : s2base::Player {
    Config cfg{};
    // Arrival-coordination episode state.
    int holdTurnsUsed = 0;
    int holdTargetId = -1;
    int burstTurnsUsed = 0;
    // Per-game mechanism telemetry counters.
    long long holdsTriggered = 0;
    long long burstSaves = 0;
    long long giantActiveTurns = 0;
    long long holdEligibleTurns = 0;

    Player() = default;
    explicit Player(const Config &config) : cfg(config) {}

    pair<string, string> play(const vector<Site> &sites,
                              const vector<Unit> &units, int gold,
                              int touched, const Plan &c = Plan{}) {
        if (cfg.control)
            return s2base::Player::play(sites, units, gold, touched, c);

        Unit q{}, enemy{};
        vector<Unit> threats;
        vector<Unit> friendlyGiants;
        bool giantOut = false;
        for (auto u : units) {
            if (u.type == -1) (u.side ? enemy : q) = u;
            if (u.side && u.type == 0) threats.push_back(u);
            if (!u.side && u.type == 2) {
                giantOut = true;
                friendlyGiants.push_back(u);
            }
        }
        if (turn == 0) home = q;
        ++turn;
        comeback = (comeback && c.commit) || q.hp + c.deficit <= enemy.hp;
        stalled = dist(previous, q) < 5 ? stalled + 1 : 0;
        previous = q;
        Sites towers, hostile, ready;
        int income = 0, bars = 0, giants = 0, archers = 0;
        int readyKnights = 0, readyArchers = 0, readyGiants = 0;
        const Site *here = nullptr;
        bool giantTraining = false;
        int giantTrainRem = 0;
        Point giantTrainPos{};
        vector<int> mines;
        for (auto &s : sites) {
            if (s.id == touched) here = &s;
            if (s.cap > 0) cap[s.id] = s.cap;
            if (!s.gold) empty[s.id] = 1;
            if (s.kind == -1 &&
                find(lastMines.begin(), lastMines.end(), s.id) !=
                    lastMines.end())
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
                if (s.sub == 2 && s.value) {
                    giantOut = true;
                    if (!giantTraining || s.value < giantTrainRem) {
                        giantTraining = true;
                        giantTrainRem = s.value;
                        giantTrainPos = {s.x, s.y};
                    }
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

        // Active-Giant arrival coordination. giant_eta is exact remaining
        // training turns (site value == countdown) plus tower-contact travel
        // distance / 50 units per turn; knight_eta is 5 training turns plus
        // bar-to-tower-corridor contact distance / 100 units per turn.
        const bool giantActive = giantTraining || !friendlyGiants.empty();
        double giantEta = 1e30;
        int giantHp = 200;
        Point giantPos{};
        const Site *holdTower = nullptr;
        int holdTargetIdNow = -1;
        if (giantActive && hostile.size() >= 2) {
            auto considerGiant = [&](Point p, int trainRem, int hp) {
                const Site *near = nullptr;
                double bestD = 1e30;
                for (auto h : hostile) {
                    double dd = dist(p, *h);
                    if (dd < bestD) {
                        bestD = dd;
                        near = h;
                    }
                }
                if (!near) return;
                const double contact = double(near->r) + 40.0 + 5.0;
                const double travel =
                    max(0.0, bestD - contact) / 50.0;
                const double eta = double(trainRem) + travel;
                if (eta < giantEta) {
                    giantEta = eta;
                    giantPos = p;
                    giantHp = hp;
                    holdTower = near;
                    holdTargetIdNow = near->id;
                }
            };
            if (giantTraining)
                considerGiant(giantTrainPos, giantTrainRem, 200);
            for (auto &u : friendlyGiants)
                considerGiant({u.x, u.y}, 0, u.hp);
            (void)giantPos;
        }
        if (giantActive && hostile.size() >= 2) ++giantActiveTurns;

        bool holdThisTurn = false;
        bool burstSave = false;
        if (!giantActive || hostile.size() < 2 || !holdTower) {
            holdTurnsUsed = 0;
            burstTurnsUsed = 0;
            holdTargetId = -1;
        } else {
            if (holdTargetId != holdTargetIdNow) {
                holdTargetId = holdTargetIdNow;
                holdTurnsUsed = 0;
                burstTurnsUsed = 0;
            }
            double knightEtaMin = 1e30;
            for (auto s : ready)
                if (s->sub == 0) {
                    const double contact = double(holdTower->r) + 20.0 + 5.0;
                    const double travel =
                        max(0.0, dist(*s, *holdTower) - contact) / 100.0;
                    knightEtaMin = min(knightEtaMin, 5.0 + travel);
                }
            const double gap = giantEta - knightEtaMin;
            const bool doubleWave = readyKnights >= 2 && gold >= 160;
            const bool hpOk = giantHp >= 40;
            if (cfg.holdMax > 0 && readyKnights > 0 && turn < 225 &&
                hpOk && doubleWave == false && gold >= 80 &&
                gap > 0.5 && gap <= double(cfg.holdMax) + 1e-9 &&
                holdTurnsUsed < cfg.holdMax) {
                holdThisTurn = true;
                ++holdEligibleTurns;
            }
            // Bounded double-barracks burst when the Giant is at/near the
            // target tower (gap <= 0.5 turns, up to 4 turns late). If two
            // Knight barracks are ready but 160g is not yet held, save for a
            // simultaneous two-batch burst for at most 4 turns.
            if (cfg.burstSync && readyKnights >= 2 && turn < 225 && hpOk &&
                gap <= 0.5 && gap >= -4.0 && gold >= 80 && gold < 160 &&
                burstTurnsUsed < 4 && !holdThisTurn) {
                burstSave = true;
                ++holdEligibleTurns;
            }
        }

        // Keep frozen CR-009 trigger; fortress4 adds the 4+-Tower income>=5
        // siege window while retaining the original hostile>=3/income>=6 one.
        const bool baseSiege =
            int(hostile.size()) >= c.giant && income >= 6 && turn < 214;
        const bool siege =
            baseSiege ||
            (cfg.fortress4 && int(hostile.size()) >= 4 && income >= 5 &&
             turn < 214);

        sort(ready.begin(), ready.end(), [&](auto a, auto b) {
            return a->sub != b->sub ? a->sub > b->sub
                                    : d2(*a, enemy) < d2(*b, enemy);
        });
        string train = "TRAIN";
        int cash = gold;
        bool holdEffect = false, burstEffect = false;
        for (auto s : ready) {
            if (s->sub == 2 && (!siege || giantOut)) continue;
            if (s->sub == 1 && (!c.archer || nearest > 700)) continue;
            int price = s->sub == 0 ? 80 : s->sub == 1 ? 100 : 140;
            if (s->sub == 0 && (holdThisTurn || burstSave)) {
                const bool syncBreak =
                    c.sync && bars > 1 && hostile.size() >= 2 &&
                    cash < 160 && cash == gold && income >= 6 &&
                    turn < 220;
                const bool wouldTrain = !syncBreak && cash >= price;
                if (wouldTrain) {
                    if (holdThisTurn) holdEffect = true;
                    else burstEffect = true;
                }
                continue;
            }
            if (s->sub == 2 && cash < price) {
                const int saveFactor =
                    cfg.saveBound > 0 ? cfg.saveBound : c.save;
                if (!saveFactor ||
                    (140 - cash) <= income * saveFactor)
                    break;
                continue;
            }
            if (!s->sub && c.sync && bars > 1 && hostile.size() >= 2 &&
                cash < 160 && cash == gold && income >= 6 && turn < 220)
                break;
            if (cash >= price) {
                train += " " + to_string(s->id);
                cash -= price;
            }
        }
        if (holdEffect) {
            ++holdTurnsUsed;
            ++holdsTriggered;
        }
        if (burstEffect) {
            ++burstTurnsUsed;
            ++burstSaves;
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
        else if (cfg.fortress4 && siege && !giants && count >= 2 &&
                 hostile.size() >= 4 && income >= 5)
            want = 4;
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
}  // namespace siege_v2

#ifdef S2_VARIANT
namespace candidate_bot {
using Site = siege_v2::Site;
using Unit = siege_v2::Unit;
struct Player : siege_v2::Player {
    Player() : siege_v2::Player(siege_v2::config_for(S2_VARIANT)) {}
};
}  // namespace candidate_bot
#endif

#endif  // SIEGE_V2_VARIANTS_HPP
