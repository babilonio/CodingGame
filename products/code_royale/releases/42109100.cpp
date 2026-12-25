// Single-file C++17 candidate (CR-004: stale Knight commitment fix, first-tower stall recovery, covered economy recovery, mine preservation, tempo/siege gating, ETA escort, capped double-wave sync, corner-aware kiting & forward barracks placement).
#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <string>
#include <utility>
#include <vector>

using namespace std;

enum Structure { Empty = -1, Mine, Tower, Barracks };
constexpr int Queen = -1, Knight = 0, Giant = 2, Me = 0, Enemy = 1;
constexpr int KnightCost = 80, GiantCost = 140;
constexpr double Pi = 3.14159265358979323846;

struct Point { int x, y; };
struct Site : Point {
    int radius, id, gold, capacity, kind, owner, value, subtype;
};
struct Unit : Point { int owner, kind, hp; };

struct Memory {
    int turn = 0;
    Point home{};
    int target = -1;
    string intent;
    int stalled = 0;
    int detourSide = 0;
    int detourTurns = 0;
    int prevTarget = -1;
    double prevTargetDist = 1e9;
    bool prevWasBuild = false;
    int siegeTarget = -1;
    int syncWaitTurns = 0;
    int escortWaitTurns = 0;
    int lastKnightTrainTurn = -1;
    map<int, int> avoidUntil;
    map<int, int> mineDestroyCount;
    map<int, int> knownMineGold;
    map<int, int> knownMineCap;
    map<int, int> prevKind;
    map<int, int> prevOwner;
    map<int, int> prevGold;
    map<int, int> prevValue;
    Point prevQueen{};
};

double separation(Point a, Point b) {
    return hypot(a.x - b.x, a.y - b.y);
}

using Sites = vector<const Site*>;

double siteTravel(const Site& s, Point queen) {
    return separation(s, queen) - s.radius - 30.0;
}

template<class Cost>
const Site* chooseBest(const Sites& choices, Cost cost) {
    if (choices.empty()) return nullptr;
    return *min_element(choices.begin(), choices.end(), [&](const Site* a, const Site* b) {
        return make_pair(cost(*a), a->id) < make_pair(cost(*b), b->id);
    });
}

template<class Cost>
string build(const Sites& choices, Cost cost, const string& structure) {
    const Site* best = chooseBest(choices, cost);
    if (!best) return "WAIT";
    return "BUILD " + to_string(best->id) + " " + structure;
}

double nearestTowerDist(Point p, const Sites& towers) {
    double best = 1e9;
    for (const Site* t : towers) best = min(best, separation(p, *t));
    return best;
}

bool inFriendlyCover(Point p, const Sites& towers) {
    return any_of(towers.begin(), towers.end(), [&](const Site* t) {
        return separation(p, *t) <= t->subtype;
    });
}

double rawGap(Point p, const Sites& towers) {
    if (towers.empty()) return 1e9;
    double best = 1e9;
    for (const Site* t : towers) best = min(best, separation(p, *t) - t->subtype);
    return best;
}

double siteKnightRisk(const Site& s, Point queen, const vector<const Unit*>& enemyKnights) {
    double dist = separation(queen, s);
    Point ap = queen;
    if (dist > s.radius + 30.0 && dist > 1e-6) {
        double moveDist = min(60.0, dist - (s.radius + 30.0));
        ap.x = clamp((int)lround(queen.x + (s.x - queen.x) * moveDist / dist), 35, 1885);
        ap.y = clamp((int)lround(queen.y + (s.y - queen.y) * moveDist / dist), 35, 965);
    }
    double risk = 0.0;
    for (const Unit* k : enemyKnights) {
        double dq = separation(queen, *k);
        double ds = separation(s, *k);
        double da = separation(ap, *k);
        if (dq < 450.0 || ds < 350.0 || da < 300.0) {
            double ref = min(420.0, dq);
            risk += max(0.0, ref - ds - 25.0) + 0.75 * max(0.0, ref - da - 25.0);
        }
    }
    return risk;
}

double segmentPointDist(Point a, Point b, Point p) {
    double dx = b.x - a.x, dy = b.y - a.y;
    double len2 = dx * dx + dy * dy;
    if (len2 < 1e-6) return separation(a, p);
    double u = clamp(((p.x - a.x) * dx + (p.y - a.y) * dy) / len2, 0.0, 1.0);
    double px = a.x + u * dx, py = a.y + u * dy;
    return hypot(p.x - px, p.y - py);
}

const Site* findBlockingSite(const vector<Site>& sites, Point queen, const Site& target) {
    const Site* best = nullptr;
    double bestAlong = 1e9;
    double dx = target.x - queen.x, dy = target.y - queen.y;
    double totalLen = hypot(dx, dy);
    if (totalLen < 1e-6) return nullptr;
    for (const Site& s : sites) {
        if (s.id == target.id) continue;
        double along = ((s.x - queen.x) * dx + (s.y - queen.y) * dy) / totalLen;
        if (along <= 0.0 || along >= totalLen) continue;
        if (segmentPointDist(queen, target, s) < s.radius + 32.0) {
            if (along < bestAlong) {
                bestAlong = along;
                best = &s;
            }
        }
    }
    return best;
}

string detourMove(const vector<Site>& sites, const Sites& hostile,
                  const vector<const Unit*>& enemyKnights,
                  Point queen, const Site& target, const Site* obstacle, Memory& mem) {
    bool currentlyInHostile = any_of(hostile.begin(), hostile.end(), [&](const Site* t) {
        return separation(*t, queen) <= t->subtype + 30.0;
    });
    double baseAng = atan2((double)(target.y - queen.y), (double)(target.x - queen.x));
    int preferredSide = 1;
    if (obstacle != nullptr) {
        double obsCross = (target.x - queen.x) * (obstacle->y - queen.y) -
                          (target.y - queen.y) * (obstacle->x - queen.x);
        preferredSide = (obsCross >= 0.0) ? -1 : 1;
    }
    bool continuing = (mem.detourTurns > 0 && mem.detourSide != 0);
    int primarySide = continuing ? mem.detourSide : preferredSide;

    auto legal = [&](Point p) {
        if (any_of(sites.begin(), sites.end(), [&](const Site& s) {
            return separation(p, s) < s.radius + 32.0;
        })) return false;
        if (!currentlyInHostile && any_of(hostile.begin(), hostile.end(), [&](const Site* t) {
            return separation(*t, p) <= t->subtype + 30.0;
        })) return false;
        return true;
    };

    auto trySide = [&](int side, bool& found, Point& outPoint, double& outScore) {
        found = false;
        outScore = 1e18;
        for (int k = 1; k <= 11; ++k) {
            double ang = baseAng + side * k * (Pi / 12.0);
            Point p{
                clamp((int)lround(queen.x + 60.0 * cos(ang)), 35, 1885),
                clamp((int)lround(queen.y + 60.0 * sin(ang)), 35, 965)
            };
            if (!legal(p)) continue;
            double threat = 0.0;
            for (const Unit* u : enemyKnights) {
                double dk = separation(p, *u);
                if (dk < 155.0) threat += 400.0 + 3.0 * (155.0 - dk);
                else if (dk < 300.0) threat += 1.2 * (300.0 - dk);
            }
            double sc = separation(p, target) + 0.15 * fabs(k - 4.0) + threat;
            if (sc < outScore) {
                outScore = sc;
                outPoint = p;
                found = true;
            }
        }
    };

    bool foundPref = false, foundAlt = false;
    Point pPref = queen, pAlt = queen;
    double scPref = 1e18, scAlt = 1e18;
    trySide(primarySide, foundPref, pPref, scPref);
    trySide(-primarySide, foundAlt, pAlt, scAlt);

    if (!foundPref && !foundAlt) return "";
    if (!foundPref) {
        mem.detourSide = -primarySide;
        return "MOVE " + to_string(pAlt.x) + " " + to_string(pAlt.y);
    }
    if (!foundAlt) {
        mem.detourSide = primarySide;
        return "MOVE " + to_string(pPref.x) + " " + to_string(pPref.y);
    }
    bool switchToAlt = continuing ? (scAlt + 120.0 < scPref) : (scAlt < scPref);
    if (switchToAlt) {
        mem.detourSide = -primarySide;
        return "MOVE " + to_string(pAlt.x) + " " + to_string(pAlt.y);
    }
    mem.detourSide = primarySide;
    return "MOVE " + to_string(pPref.x) + " " + to_string(pPref.y);
}

string evadeMove(const vector<Site>& sites, const Sites& towers, const Sites& hostile,
                 const vector<const Unit*>& enemyKnights, Point queen, Point enemy,
                 bool forceRetreat) {
    bool currentlyInHostile = any_of(hostile.begin(), hostile.end(), [&](const Site* t) {
        return separation(*t, queen) <= t->subtype + 30.0;
    });
    double minKnightDistToQueen = 1e9;
    for (const Unit* k : enemyKnights) {
        minKnightDistToQueen = min(minKnightDistToQueen, separation(queen, *k));
    }

    struct Candidate {
        Point p;
        double gap;
        int hits;
        double score;
        bool isStay;
    };

    auto buildCandidate = [&](Point p, bool isStay) -> Candidate {
        double gap = 1e9;
        double secondGap = 1e9;
        if (!towers.empty()) {
            for (const Site* t : towers) {
                double g = separation(p, *t) - t->subtype;
                if (g < gap) {
                    secondGap = gap;
                    gap = g;
                } else if (g < secondGap) {
                    secondGap = g;
                }
            }
        }
        double cover = 0.0;
        for (const Site* t : towers) {
            double dt = separation(p, *t);
            cover += clamp((t->subtype + 40.0 - dt) / 120.0, 0.0, 1.0);
        }
        int hits = 0;
        double score = 0.0;
        if (!towers.empty()) {
            if (forceRetreat) {
                score += 400.0 * min(3.0, cover) - 8.0 * max(0.0, gap);
            } else {
                score += 145.0 * min(3.0, cover) + 0.10 * min(120.0, max(0.0, -gap));
                if (towers.size() >= 2 && secondGap < 0.0) {
                    score += 0.20 * min(200.0, -secondGap);
                }
            }
        }
        for (const Unit* k : enemyKnights) {
            double d = separation(p, *k);
            if (d < 155.0) {
                ++hits;
                score -= 420.0 + 3.0 * (155.0 - d);
            } else if (d < 255.0) {
                score -= 110.0 * (255.0 - d) / 100.0;
            }
            if (d < 500.0) {
                score -= 3500.0 / max(45.0, d);
            }
        }
        if (isStay && minKnightDistToQueen < 240.0) {
            score -= 220.0;
        }
        double wx = min((double)p.x, 1920.0 - p.x);
        double wy = min((double)p.y, 1000.0 - p.y);
        score -= 2.0 * max(0.0, 105.0 - wx);
        score -= 2.0 * max(0.0, 120.0 - wy);
        score -= 0.025 * max(0.0, 105.0 - wx) * max(0.0, 105.0 - wy);
        score += 0.03 * min(1200.0, separation(p, enemy));
        for (const Site* t : hostile) {
            double dt = separation(p, *t);
            if (dt <= t->subtype + 30.0) {
                score -= 5000.0 + (t->subtype + 30.0 - dt) * 10.0;
            }
        }
        return {p, gap, hits, score, isStay};
    };

    auto isLegal = [&](Point p) {
        if (any_of(sites.begin(), sites.end(), [&](const Site& s) {
            return separation(p, s) < s.radius + 32.0;
        })) return false;
        if (!currentlyInHostile && any_of(hostile.begin(), hostile.end(), [&](const Site* t) {
            return separation(*t, p) <= t->subtype + 30.0;
        })) return false;
        return true;
    };

    vector<Candidate> all;
    all.reserve(52);
    for (int step = 0; step < 36; ++step) {
        double ang = step * (2.0 * Pi / 36.0);
        Point p{
            clamp((int)lround(queen.x + 60.0 * cos(ang)), 35, 1885),
            clamp((int)lround(queen.y + 60.0 * sin(ang)), 35, 965)
        };
        if (isLegal(p)) all.push_back(buildCandidate(p, false));
    }
    for (int step = 0; step < 12; ++step) {
        double ang = step * (2.0 * Pi / 12.0);
        Point p{
            clamp((int)lround(queen.x + 30.0 * cos(ang)), 35, 1885),
            clamp((int)lround(queen.y + 30.0 * sin(ang)), 35, 965)
        };
        if (isLegal(p)) all.push_back(buildCandidate(p, false));
    }
    const Site* nearestTower = nullptr;
    if (!towers.empty()) {
        nearestTower = *min_element(towers.begin(), towers.end(), [&](const Site* a, const Site* b) {
            return make_pair(separation(queen, *a) - a->subtype, a->id) <
                   make_pair(separation(queen, *b) - b->subtype, b->id);
        });
        double dt = separation(queen, *nearestTower);
        if (dt > 1e-6) {
            double stepDist = min(60.0, dt);
            Point p{
                clamp((int)lround(queen.x + (nearestTower->x - queen.x) * stepDist / dt), 35, 1885),
                clamp((int)lround(queen.y + (nearestTower->y - queen.y) * stepDist / dt), 35, 965)
            };
            if (isLegal(p)) all.push_back(buildCandidate(p, false));
        }
    }
    all.push_back(buildCandidate(queen, true));

    double queenGap = rawGap(queen, towers);
    const vector<Candidate>* chosen = &all;
    vector<Candidate> filtered;

    if (forceRetreat && !towers.empty() && queenGap > 0.0) {
        double minDrop = min(25.0, queenGap);
        for (const Candidate& c : all) {
            if (!c.isStay && (queenGap - c.gap) >= minDrop) filtered.push_back(c);
        }
        if (filtered.empty()) {
            for (const Candidate& c : all) {
                if (!c.isStay && c.gap < queenGap - 1.0) filtered.push_back(c);
            }
        }
        if (!filtered.empty()) {
            chosen = &filtered;
        } else if (nearestTower != nullptr) {
            const Candidate* bestDetour = nullptr;
            double bestCost = 1e18;
            for (const Candidate& c : all) {
                if (c.isStay) continue;
                double cost = separation(c.p, *nearestTower) + 25.0 * c.hits;
                if (cost < bestCost) {
                    bestCost = cost;
                    bestDetour = &c;
                }
            }
            if (bestDetour) {
                return "MOVE " + to_string(bestDetour->p.x) + " " + to_string(bestDetour->p.y);
            }
        }
    } else if (!forceRetreat && !towers.empty() && queenGap <= 0.0) {
        for (const Candidate& c : all) {
            if (c.gap <= 0.0) filtered.push_back(c);
        }
        if (!filtered.empty()) chosen = &filtered;
    }

    auto best = max_element(chosen->begin(), chosen->end(), [](const Candidate& a, const Candidate& b) {
        return a.score < b.score;
    });
    return "MOVE " + to_string(best->p.x) + " " + to_string(best->p.y);
}

string queenAction(const vector<Site>& sites, const vector<Unit>& units,
                   int gold, int touched, Point queen, int queenHP, Point enemy,
                   Memory& mem) {
    Sites towers, hostile, available, allDeposits, deposits, homeDeposits, safeHomeDeposits, farDeposits;
    int income = 0, knightBarracks = 0, giantBarracks = 0, enemyKnightBarracks = 0;
    const Site* touchedSite = nullptr;
    for (const Site& s : sites) {
        if (s.id == touched) touchedSite = &s;
        if (s.owner == Enemy) {
            if (s.kind == Tower) hostile.push_back(&s);
            else if (s.kind == Barracks && s.subtype == Knight) ++enemyKnightBarracks;
            continue;
        }
        if (s.owner != Me) continue;
        if (s.kind == Tower) towers.push_back(&s);
        if (s.kind == Mine) income += s.value;
        if (s.kind == Barracks) {
            if (s.subtype == Knight) ++knightBarracks;
            else if (s.subtype == Giant) ++giantBarracks;
        }
    }
    for (const Site& s : sites) {
        if (s.kind != Empty) continue;
        if (any_of(hostile.begin(), hostile.end(), [&](const Site* t) {
            return separation(*t, s) <= t->subtype + s.radius + 30.0;
        })) continue;
        available.push_back(&s);
    }

    vector<const Unit*> enemyKnights;
    double minKnightDist = 1e9;
    int closeKnights = 0;
    for (const Unit& u : units) {
        if (u.owner == Enemy && u.kind == Knight) {
            enemyKnights.push_back(&u);
            double d = separation(u, queen);
            if (d < minKnightDist) minKnightDist = d;
            if (d < 280.0) ++closeKnights;
        }
    }

    auto rebuildDeposits = [&]() {
        allDeposits.clear();
        homeDeposits.clear();
        safeHomeDeposits.clear();
        farDeposits.clear();
        deposits.clear();
        for (const Site* sp : available) {
            const Site& s = *sp;
            if (s.gold == 0 || separation(s, enemy) <= 550.0) continue;
            bool far = !towers.empty() && fabs(s.x - mem.home.x) > 900.0;
            if (!far) {
                allDeposits.push_back(sp);
                auto it = mem.avoidUntil.find(s.id);
                if (it == mem.avoidUntil.end() || it->second <= mem.turn) {
                    homeDeposits.push_back(sp);
                    if (fabs(s.x - mem.home.x) <= 900.0 &&
                        siteKnightRisk(s, queen, enemyKnights) <= 1e-6) {
                        safeHomeDeposits.push_back(sp);
                    }
                }
            } else if (income == 0 && queenHP > 35 && separation(s, enemy) > 650.0) {
                farDeposits.push_back(sp);
            }
        }
        if (!homeDeposits.empty()) {
            deposits = homeDeposits;
        } else if (income == 0 && !allDeposits.empty()) {
            deposits = allDeposits;
        } else if (income == 0 && !farDeposits.empty()) {
            for (const Site* sp : farDeposits) {
                auto it = mem.avoidUntil.find(sp->id);
                if (it == mem.avoidUntil.end() || it->second <= mem.turn) deposits.push_back(sp);
            }
            if (deposits.empty()) deposits = farDeposits;
        }
    };
    rebuildDeposits();

    auto travel = [&](const Site& s) { return siteTravel(s, queen); };
    auto isAvoided = [&](int id) {
        auto it = mem.avoidUntil.find(id);
        return it != mem.avoidUntil.end() && it->second > mem.turn;
    };
    auto findSite = [&](int id) -> const Site* {
        for (const Site& s : sites) if (s.id == id) return &s;
        return nullptr;
    };
    auto inAvailable = [&](int id) {
        return any_of(available.begin(), available.end(), [&](const Site* s) { return s->id == id; });
    };
    auto preservationPenalty = [&](const Site& s, double capLimit) -> double {
        bool homeSite = fabs(s.x - mem.home.x) <= 900.0;
        if (!homeSite || s.gold == 0) return 0.0;
        int effGold = (s.gold > 0) ? s.gold
            : (mem.knownMineGold.count(s.id) ? mem.knownMineGold[s.id] : -1);
        int effCap = (s.capacity > 0) ? s.capacity
            : (mem.knownMineCap.count(s.id) ? mem.knownMineCap[s.id] : 0);
        if (effGold == 0) return 0.0;
        double pen = 0.0;
        if (effGold > 0) {
            pen += 35.0 * clamp(effCap, 0, 5) + 0.35 * min(effGold, 200);
        }
        if (mem.mineDestroyCount.count(s.id)) {
            pen += 150.0;
        }
        if (income < 6) {
            pen *= 1.5;
        }
        if (capLimit > 0.0) {
            pen = min(pen, capLimit);
        }
        return pen;
    };

    auto firstKnightFunded = [&]() {
        return gold >= KnightCost || income > 0 || (towers.empty() && deposits.empty());
    };
    const bool wantSecondKnight = (knightBarracks == 1 && income >= 7 && towers.size() >= 3);
    const bool rushThreat = (enemyKnightBarracks >= 2 || (queenHP <= 35 && enemyKnightBarracks >= 1));
    const int secondTowerIncome = (queenHP <= 45) ? 4 : 5;
    const int touchedTowerCap = (towers.size() <= 2 || income >= 6 || rushThreat || queenHP <= 45) ? 420 : 320;
    auto giantFunded = [&]() {
        return (income >= 8) || (income >= 6 && gold >= GiantCost) ||
               (income >= 6 && safeHomeDeposits.empty());
    };

    auto isValidTarget = [&](int id, const string& intent) -> bool {
        const Site* s = findSite(id);
        if (!s) return false;
        if (intent == "REPAIR") {
            if (s->owner != Me || s->kind != Tower || isAvoided(id)) return false;
            int repairCap = (towers.size() > 2 && income < 6 && !rushThreat && queenHP > 45 && !deposits.empty()) ? 320 : 760;
            return s->value < 200 || s->value < repairCap;
        }
        if (s->kind != Empty || !inAvailable(id)) return false;
        if (intent == "MINE") {
            if (s->gold == 0 || separation(*s, enemy) <= 550.0 || income >= 10) return false;
            if (!any_of(deposits.begin(), deposits.end(), [&](const Site* d) { return d->id == id; })) {
                return false;
            }
            if (income >= 6 && !safeHomeDeposits.empty()) {
                return any_of(safeHomeDeposits.begin(), safeHomeDeposits.end(), [&](const Site* d) { return d->id == id; });
            }
            return true;
        }
        if (intent == "BARRACKS-GIANT") {
            return giantBarracks == 0 && hostile.size() >= 3 && towers.size() >= 3 &&
                   giantFunded() && !isAvoided(id);
        }
        if (intent == "BARRACKS-KNIGHT") {
            return !isAvoided(id) &&
                   ((knightBarracks == 0 && firstKnightFunded()) || wantSecondKnight);
        }
        if (intent == "TOWER") {
            if (isAvoided(id) || towers.size() >= 4) return false;
            if (towers.empty()) return income >= 3 || deposits.empty();
            if (towers.size() == 1) return income >= secondTowerIncome || deposits.empty();
            if (towers.size() == 2) return income >= 6 || deposits.empty();
            return income >= 8 && (income >= 10 || safeHomeDeposits.empty());
        }
        return !isAvoided(id);
    };

    auto clearNonSiege = [&]() {
        mem.target = -1;
        mem.intent.clear();
        mem.stalled = 0;
        mem.detourTurns = 0;
        mem.detourSide = 0;
        mem.prevWasBuild = false;
        mem.prevTarget = -1;
        mem.prevTargetDist = 1e9;
    };

    auto issueBuild = [&](const Site& target, const string& intent, bool& replannedOut) -> string {
        replannedOut = false;
        double curDist = travel(target);
        if (touched == target.id) {
            mem.stalled = 0;
            mem.detourTurns = 0;
        } else if (mem.prevTarget == target.id) {
            if (curDist > 60.0) {
                if ((mem.prevTargetDist - curDist) < 30.0) ++mem.stalled;
                else mem.stalled = 0;
            } else {
                if (mem.prevTargetDist <= 60.0 || (mem.prevTargetDist - curDist) < 20.0) {
                    ++mem.stalled;
                } else {
                    mem.stalled = 0;
                    mem.detourTurns = 0;
                }
            }
        } else {
            mem.stalled = 0;
            mem.detourTurns = 0;
            mem.detourSide = 0;
        }
        if (mem.stalled >= 6) {
            mem.avoidUntil[target.id] = max(mem.avoidUntil[target.id], mem.turn + 8);
            clearNonSiege();
            replannedOut = true;
            return "";
        }
        mem.target = target.id;
        mem.intent = intent;
        mem.prevTarget = target.id;
        mem.prevTargetDist = curDist;

        string structure = (intent == "REPAIR") ? "TOWER" : intent;
        if (touched != target.id && (mem.stalled >= 2 || mem.detourTurns > 0)) {
            const Site* obs = findBlockingSite(sites, queen, target);
            if (!obs && curDist <= 60.0) {
                double bestObsDist = 1e9;
                for (const Site& s : sites) {
                    if (s.id == target.id) continue;
                    double ds = separation(queen, s);
                    if (ds <= s.radius + 95.0 && ds < bestObsDist) {
                        bestObsDist = ds;
                        obs = &s;
                    }
                }
            }
            if (obs != nullptr || curDist <= 60.0) {
                if (mem.detourTurns <= 0) mem.detourTurns = 3;
                string move = detourMove(sites, hostile, enemyKnights, queen, target, obs, mem);
                if (!move.empty()) {
                    --mem.detourTurns;
                    mem.prevWasBuild = false;
                    return move;
                }
            } else {
                mem.detourTurns = 0;
            }
        }
        mem.prevWasBuild = true;
        return "BUILD " + to_string(target.id) + " " + structure;
    };

    // Danger mode (strict < 420 boundary, checked before missing-barracks rebuild).
    if (minKnightDist < 420.0) {
        if (towers.empty()) {
            if (touchedSite && touchedSite->kind == Empty && inAvailable(touchedSite->id)) {
                clearNonSiege();
                return "BUILD " + to_string(touchedSite->id) + " TOWER";
            }
            if (mem.intent != "TOWER") {
                clearNonSiege();
            }
            auto firstTowerCost = [&](const Site& s) {
                return travel(s) + 1.5 * siteKnightRisk(s, queen, enemyKnights);
            };
            for (int iter = 0; iter < 2; ++iter) {
                Sites nonAvoided;
                for (const Site* s : available) {
                    if (!isAvoided(s->id)) nonAvoided.push_back(s);
                }
                if (nonAvoided.empty()) break;
                const Site* bestSite = chooseBest(nonAvoided, firstTowerCost);
                if (!bestSite) break;
                const Site* targetSite = bestSite;
                if (mem.target != -1 && mem.intent == "TOWER" &&
                    inAvailable(mem.target) && !isAvoided(mem.target)) {
                    const Site* curSite = findSite(mem.target);
                    if (curSite) {
                        bool switchThreat = (bestSite->id != curSite->id) &&
                            (siteKnightRisk(*curSite, queen, enemyKnights) > 1e-6) &&
                            (firstTowerCost(*bestSite) + 40.0 < firstTowerCost(*curSite));
                        targetSite = switchThreat ? bestSite : curSite;
                    }
                }
                bool replanned = false;
                string cmd = issueBuild(*targetSite, "TOWER", replanned);
                if (!replanned) return cmd;
            }
            return evadeMove(sites, towers, hostile, enemyKnights, queen, enemy, false);
        }

        clearNonSiege();
        bool touchingAvailable = touchedSite && touchedSite->kind == Empty && inAvailable(touchedSite->id);
        int covered = 0;
        for (const Site* t : towers) {
            if (separation(*t, queen) <= t->subtype) ++covered;
        }
        double queenGap = rawGap(queen, towers);

        // Uncovered emergencies keep strict top priority.
        if (touchingAvailable && covered == 0) {
            return "BUILD " + to_string(touchedSite->id) + " TOWER";
        }
        if (covered == 0 && queenGap > 180.0 && towers.size() < 5) {
            Sites oneTurn;
            for (const Site* s : available) {
                double tr = travel(*s);
                if (tr <= 60.0 && tr + 60.0 < queenGap) oneTurn.push_back(s);
            }
            if (!oneTurn.empty()) {
                return build(oneTurn, [&](const Site& s) {
                    return travel(s) + 1.5 * siteKnightRisk(s, queen, enemyKnights);
                }, "TOWER");
            }
        }
        if (covered == 0) {
            return evadeMove(sites, towers, hostile, enemyKnights, queen, enemy, true);
        }

        // Survival-critical 2nd tower takes priority over kiting and recovery.
        if (touchingAvailable && towers.size() < 2 && minKnightDist > 145.0) {
            return "BUILD " + to_string(touchedSite->id) + " TOWER";
        }

        // Covered immediate defense & kiting checks.
        bool touchingLowTower = touchedSite && touchedSite->owner == Me &&
            touchedSite->kind == Tower && touchedSite->value < 320;
        if (touchingLowTower && minKnightDist > 155.0) {
            return "BUILD " + to_string(touchedSite->id) + " TOWER";
        }
        bool touchingHealthyTower = touchedSite && touchedSite->owner == Me &&
            touchedSite->kind == Tower && touchedSite->value >= 420;
        bool shouldKite =
            minKnightDist < 220.0 ||
            ((queenHP <= 35 || closeKnights >= 4) && minKnightDist < 280.0) ||
            (touchingHealthyTower && minKnightDist < 310.0);
        if (shouldKite) {
            return evadeMove(sites, towers, hostile, enemyKnights, queen, enemy, false);
        }

        // Covered economy recovery under stable umbrella.
        bool stableCover = (covered >= 2) || (covered == 1 && queenGap <= -75.0);
        bool safeEconomy = stableCover && income < 6 && minKnightDist >= 220.0 &&
            (queenHP > 35 || minKnightDist >= 280.0) &&
            (closeKnights < 4 || minKnightDist >= 280.0);
        if (safeEconomy) {
            if (touchedSite && touchedSite->owner == Me && touchedSite->kind == Mine &&
                touchedSite->value < touchedSite->capacity && touchedSite->gold > 0) {
                return "BUILD " + to_string(touchedSite->id) + " MINE";
            }
            bool touchingKnownHomeDeposit = touchingAvailable && towers.size() >= 2 && income < 4 &&
                minKnightDist >= 260.0 && touchedSite->gold > 0 &&
                separation(*touchedSite, enemy) > 550.0 &&
                fabs(touchedSite->x - mem.home.x) <= 900.0;
            if (touchingKnownHomeDeposit) {
                bool otherSafeDeposit = any_of(homeDeposits.begin(), homeDeposits.end(), [&](const Site* d) {
                    return d->id != touchedSite->id;
                });
                if (!isAvoided(touchedSite->id) || (income == 0 && !otherSafeDeposit)) {
                    return "BUILD " + to_string(touchedSite->id) + " MINE";
                }
            }
            if (towers.size() >= 2 && minKnightDist >= 320.0 && income < 3 && !deposits.empty()) {
                Sites oneStepMines;
                for (const Site* s : deposits) {
                    if (s->gold <= 0 || fabs(s->x - mem.home.x) > 900.0) continue;
                    if (travel(*s) > 60.0 || siteKnightRisk(*s, queen, enemyKnights) > 1e-6) continue;
                    if (findBlockingSite(sites, queen, *s) != nullptr) continue;
                    double dist = separation(queen, *s);
                    double moveDist = (dist > s->radius + 30.0) ? min(60.0, dist - (s->radius + 30.0)) : 0.0;
                    Point ep = queen;
                    if (dist > 1e-6 && moveDist > 0.0) {
                        ep.x = clamp((int)lround(queen.x + (s->x - queen.x) * moveDist / dist), 35, 1885);
                        ep.y = clamp((int)lround(queen.y + (s->y - queen.y) * moveDist / dist), 35, 965);
                    }
                    bool epHostile = any_of(hostile.begin(), hostile.end(), [&](const Site* t) {
                        return separation(*t, ep) <= t->subtype + 30.0;
                    });
                    if (inFriendlyCover(ep, towers) && !epHostile) {
                        oneStepMines.push_back(s);
                    }
                }
                if (!oneStepMines.empty()) {
                    return build(oneStepMines, [&](const Site& s) {
                        return travel(s) - 35.0 * clamp(s.capacity, 0, 5);
                    }, "MINE");
                }
            }
        }

        // Covered touched-empty extra tower (preserves unknown-deposit behavior at dist 250).
        if (touchingAvailable && towers.size() < 4 && minKnightDist > 145.0) {
            return "BUILD " + to_string(touchedSite->id) + " TOWER";
        }

        // Covered and knights are 220..420 away: build overlapping tower or repair safely.
        Sites safeNew;
        if (towers.size() < 4) {
            for (const Site* s : available) {
                if (travel(*s) <= 150.0 && siteKnightRisk(*s, queen, enemyKnights) <= 1e-6) {
                    safeNew.push_back(s);
                }
            }
        }
        if (!safeNew.empty()) {
            double capLim = (towers.size() < 2) ? 45.0 : 0.0;
            return build(safeNew, [&](const Site& s) {
                return travel(s) + 0.30 * fabs(nearestTowerDist(s, towers) - 260.0) +
                       preservationPenalty(s, capLim);
            }, "TOWER");
        }
        Sites repairable;
        for (const Site* t : towers) {
            if (t->value < 550 && (t->id == touched || siteKnightRisk(*t, queen, enemyKnights) <= 1e-6)) {
                repairable.push_back(t);
            }
        }
        if (!repairable.empty()) {
            return build(repairable, [&](const Site& s) {
                return travel(s) + 0.4 * s.value;
            }, "TOWER");
        }
        return evadeMove(sites, towers, hostile, enemyKnights, queen, enemy, false);
    }

    // 1. Funded first Knight barracks (no preservation penalty on initial opening).
    if (knightBarracks == 0 && !available.empty() && firstKnightFunded()) {
        clearNonSiege();
        return build(available, travel, "BARRACKS-KNIGHT");
    }

    // 2. Finish touched productive mine upgrades.
    if (touchedSite && touchedSite->owner == Me && touchedSite->kind == Mine &&
        touchedSite->value < touchedSite->capacity && touchedSite->gold > 0) {
        clearNonSiege();
        return "BUILD " + to_string(touchedSite->id) + " MINE";
    }

    // 3. Finish touched tower upgrades subject to economic HP cap.
    if (touchedSite && touchedSite->owner == Me && touchedSite->kind == Tower &&
        touchedSite->value < touchedTowerCap) {
        clearNonSiege();
        return "BUILD " + to_string(touchedSite->id) + " TOWER";
    }

    if (giantBarracks > 0 || hostile.size() < 3 || !giantFunded()) {
        mem.siegeTarget = -1;
    }

    // Replan loop (runs at most twice if a committed target hits stall blacklist at 6 turns).
    for (int iter = 0; iter < 2; ++iter) {
        Sites criticalTowers;
        if (income >= 3 || gold >= KnightCost || queenHP <= 45) {
            for (const Site* t : towers) {
                if (t->value < 200 && !isAvoided(t->id)) criticalTowers.push_back(t);
            }
        }
        bool anyTowerCritical = !criticalTowers.empty();

        Sites buildCandidates;
        for (const Site* s : available) {
            if (!isAvoided(s->id)) buildCandidates.push_back(s);
        }
        if (buildCandidates.empty()) buildCandidates = available;

        bool needFirstTower = towers.empty() && income >= 3 && !buildCandidates.empty();
        bool needSecondTower = !towers.empty() && towers.size() < 2 &&
            income >= secondTowerIncome && !buildCandidates.empty();
        bool needIncome6 = income < 6 && !deposits.empty();
        bool needThirdTower = towers.size() < 3 && (income >= 6 || deposits.empty()) && !buildCandidates.empty();
        bool needIncome8 = income < 8 && !safeHomeDeposits.empty();
        bool needSiegeBarracks = hostile.size() >= 4 && giantBarracks == 0 &&
            towers.size() >= 3 && giantFunded() && !buildCandidates.empty();

        // Keep committed target unless invalidated or preempted by a strictly higher-priority rule.
        if (mem.target != -1 && isValidTarget(mem.target, mem.intent)) {
            bool higherPreempt = false;
            if (needFirstTower || needSecondTower) {
                higherPreempt = (mem.intent != "TOWER");
            } else if (anyTowerCritical) {
                const Site* curCommitted = findSite(mem.target);
                higherPreempt = (mem.intent != "REPAIR") || !curCommitted || curCommitted->value >= 200;
            } else if (needIncome6) {
                higherPreempt = (mem.intent != "MINE");
            } else if (needThirdTower) {
                higherPreempt = (mem.intent != "TOWER");
            } else if (needIncome8) {
                higherPreempt = (mem.intent != "MINE");
            } else if (needSiegeBarracks) {
                higherPreempt = (mem.intent != "BARRACKS-GIANT");
            }
            if (!higherPreempt) {
                const Site* committed = findSite(mem.target);
                if (committed) {
                    bool replanned = false;
                    string cmd = issueBuild(*committed, mem.intent, replanned);
                    if (!replanned) return cmd;
                    rebuildDeposits();
                    continue;
                }
            }
        } else {
            mem.target = -1;
            mem.intent.clear();
            mem.stalled = 0;
            mem.detourTurns = 0;
        }

        auto mineScore = [&](const Site& s) {
            double capBonus = 35.0 * clamp(s.capacity, 0, 5);
            double coverPenalty = (!towers.empty() && !inFriendlyCover(s, towers))
                ? (260.0 + 0.35 * max(0.0, rawGap(s, towers)))
                : 0.0;
            double riskPenalty = min(200.0, siteKnightRisk(s, queen, enemyKnights));
            return travel(s) + 0.20 * separation(s, mem.home) - capBonus + coverPenalty + riskPenalty;
        };
        auto towerOverlapScore = [&](const Site& s, double capLimit) {
            return travel(s) + 0.35 * fabs(nearestTowerDist(s, towers) - 260.0) +
                   0.20 * separation(s, mem.home) + preservationPenalty(s, capLimit);
        };
        auto chooseForwardBarracks = [&](const Sites& candidates) -> const Site* {
            if (candidates.empty()) return nullptr;
            Sites preferred;
            for (const Site* s : candidates) {
                if (inFriendlyCover(*s, towers) && fabs(s->x - mem.home.x) <= 820.0) {
                    preferred.push_back(s);
                }
            }
            const Sites& pool = preferred.empty() ? candidates : preferred;
            return chooseBest(pool, [&](const Site& s) {
                double coverPen = (!towers.empty() && inFriendlyCover(s, towers)) ? 0.0 : 500.0;
                double crossPen = (fabs(s.x - mem.home.x) > 820.0) ? 650.0 : 0.0;
                double edgePen = towers.empty() ? 0.0 : 0.25 * fabs(rawGap(s, towers) + 60.0);
                return 0.65 * travel(s) + 0.45 * separation(s, enemy) +
                       0.05 * separation(s, mem.home) + edgePen +
                       preservationPenalty(s, 0.0) + coverPen + crossPen;
            });
        };

        const Site* chosenSite = nullptr;
        string chosenIntent;

        // Steps 4..12 safe-mode ladder.
        if (needFirstTower) {
            chosenSite = chooseBest(buildCandidates, [&](const Site& s) {
                return travel(s) + 0.25 * separation(s, mem.home) +
                       0.15 * separation(s, enemy);
            });
            chosenIntent = "TOWER";
        } else if (needSecondTower) {
            chosenSite = chooseBest(buildCandidates, [&](const Site& s) {
                return towerOverlapScore(s, 45.0);
            });
            chosenIntent = "TOWER";
        } else if (!criticalTowers.empty()) {
            chosenSite = chooseBest(criticalTowers, [&](const Site& s) {
                return travel(s) + 0.7 * s.value;
            });
            chosenIntent = "REPAIR";
        } else if (needIncome6) {
            Sites minePool;
            for (const Site* s : deposits) if (!isAvoided(s->id)) minePool.push_back(s);
            if (minePool.empty()) minePool = deposits;
            chosenSite = chooseBest(minePool, mineScore);
            chosenIntent = "MINE";
        } else if (needThirdTower) {
            if (towers.empty()) {
                chosenSite = chooseBest(buildCandidates, [&](const Site& s) {
                    return travel(s) + 0.25 * separation(s, mem.home) +
                           0.15 * separation(s, enemy);
                });
            } else {
                double capLim = (towers.size() < 2) ? 45.0 : 0.0;
                chosenSite = chooseBest(buildCandidates, [&](const Site& s) {
                    return towerOverlapScore(s, capLim);
                });
            }
            chosenIntent = "TOWER";
        } else if (needIncome8) {
            chosenSite = chooseBest(safeHomeDeposits, mineScore);
            chosenIntent = "MINE";
        } else if (needSiegeBarracks) {
            if (mem.siegeTarget != -1 && inAvailable(mem.siegeTarget) && !isAvoided(mem.siegeTarget)) {
                chosenSite = findSite(mem.siegeTarget);
            } else {
                chosenSite = chooseForwardBarracks(buildCandidates);
                if (chosenSite) mem.siegeTarget = chosenSite->id;
            }
            chosenIntent = "BARRACKS-GIANT";
        } else if (wantSecondKnight && !buildCandidates.empty()) {
            chosenSite = chooseForwardBarracks(buildCandidates);
            chosenIntent = "BARRACKS-KNIGHT";
        } else if (income < 10 && !safeHomeDeposits.empty()) {
            chosenSite = chooseBest(safeHomeDeposits, mineScore);
            chosenIntent = "MINE";
        } else if (towers.size() < 4 && income >= 8 && !buildCandidates.empty()) {
            chosenSite = chooseBest(buildCandidates, [&](const Site& s) {
                return towerOverlapScore(s, 0.0);
            });
            chosenIntent = "TOWER";
        }
        if (!chosenSite && !towers.empty()) {
            int fallbackCap = (towers.size() > 2 && income < 6 && !rushThreat && queenHP > 45 && !deposits.empty()) ? 320 : 760;
            Sites repairPool;
            for (const Site* t : towers) {
                if (t->value < fallbackCap && !isAvoided(t->id)) repairPool.push_back(t);
            }
            if (repairPool.empty() && fallbackCap == 760) {
                for (const Site* t : towers) {
                    if (!isAvoided(t->id)) repairPool.push_back(t);
                }
            }
            if (repairPool.empty() && fallbackCap == 760) repairPool = towers;
            if (!repairPool.empty()) {
                chosenSite = chooseBest(repairPool, [&](const Site& s) {
                    return travel(s) + 0.7 * s.value;
                });
                chosenIntent = "REPAIR";
            }
        }
        if (!chosenSite) {
            clearNonSiege();
            return "WAIT";
        }

        bool replanned = false;
        string cmd = issueBuild(*chosenSite, chosenIntent, replanned);
        if (!replanned) return cmd;
        rebuildDeposits();
    }
    clearNonSiege();
    return "WAIT";
}

string training(const vector<Site>& sites, const vector<Unit>& units,
                int gold, Point queen, Point enemy, Memory& mem) {
    Sites readyKnights, readyGiants, allKnightBarracks, trainingGiantBarracks, hostile;
    int enemyTowers = 0, income = 0, totalMineGold = 0, giantCooldown = 0;
    for (const Site& s : sites) {
        if (s.owner == Enemy && s.kind == Tower) {
            ++enemyTowers;
            hostile.push_back(&s);
        }
        if (s.owner != Me) continue;
        if (s.kind == Mine) {
            income += s.value;
            totalMineGold += (s.gold < 0) ? 200 : s.gold;
        } else if (s.kind == Barracks) {
            if (s.subtype == Knight) {
                allKnightBarracks.push_back(&s);
                if (s.value == 0) readyKnights.push_back(&s);
            } else if (s.subtype == Giant) {
                if (s.value == 0) readyGiants.push_back(&s);
                else {
                    giantCooldown = max(giantCooldown, s.value);
                    trainingGiantBarracks.push_back(&s);
                }
            }
        }
    }

    int myGiants = 0;
    vector<const Unit*> giantUnits;
    double minKnightDist = 1e9;
    for (const Unit& u : units) {
        if (u.owner == Me && u.kind == Giant) {
            ++myGiants;
            giantUnits.push_back(&u);
        } else if (u.owner == Enemy && u.kind == Knight) {
            minKnightDist = min(minKnightDist, separation(u, queen));
        }
    }

    auto byEnemy = [&](const Site* a, const Site* b) {
        return make_pair(separation(*a, enemy), a->id) < make_pair(separation(*b, enemy), b->id);
    };
    sort(readyKnights.begin(), readyKnights.end(), byEnemy);
    sort(readyGiants.begin(), readyGiants.end(), byEnemy);

    int turnsSinceKnight = (mem.lastKnightTrainTurn >= 0)
        ? (mem.turn - mem.lastKnightTrainTurn)
        : mem.turn;

    string command = "TRAIN";
    // 1. Anti-turtle Giant: conditional on sustaining Knight pressure.
    if (enemyTowers >= 3 && !readyGiants.empty() && myGiants == 0 && giantCooldown == 0) {
        bool emergencySiege = (enemyTowers >= 4 && income == 0 && totalMineGold == 0);
        if (gold >= GiantCost) {
            bool allowGiantPurchase = readyKnights.empty() ||
                (gold - GiantCost >= KnightCost) ||
                emergencySiege ||
                (income >= 6 && turnsSinceKnight < 18);
            if (allowGiantPurchase) {
                const Site* gb = readyGiants.front();
                command += " " + to_string(gb->id);
                gold -= GiantCost;
                giantCooldown = 10;
                trainingGiantBarracks.push_back(gb);
            }
        } else if (gold >= KnightCost) {
            int need = GiantCost - gold;
            int turnsToSave = (income > 0) ? (need + income - 1) / income : 999;
            if (income >= 6 && totalMineGold >= need && turnsToSave <= 8 &&
                mem.turn <= 210 && turnsSinceKnight < 18) {
                mem.escortWaitTurns = 0;
                mem.syncWaitTurns = 0;
                return command;
            }
        }
    }

    // 2. Unified ETA Giant escort (capped at 3 consecutive wait turns).
    bool escortActive = false;
    if (enemyTowers >= 3 && !readyKnights.empty() && !hostile.empty() &&
        (giantCooldown > 0 || myGiants > 0)) {
        escortActive = true;
        double bestGiantDist = 1e9;
        int originCooldown = 0;
        const Site* focusTower = nullptr;
        if (myGiants > 0) {
            for (const Unit* g : giantUnits) {
                for (const Site* t : hostile) {
                    double d = separation(*g, *t);
                    if (d < bestGiantDist) {
                        bestGiantDist = d;
                        focusTower = t;
                        originCooldown = 0;
                    }
                }
            }
        } else {
            for (const Site* gb : trainingGiantBarracks) {
                int cd = (gb->value > 0) ? gb->value : giantCooldown;
                for (const Site* t : hostile) {
                    double d = separation(*gb, *t);
                    if (d < bestGiantDist) {
                        bestGiantDist = d;
                        focusTower = t;
                        originCooldown = cd;
                    }
                }
            }
        }
        if (focusTower && gold >= KnightCost && gold < 2 * KnightCost &&
            income >= 6 && mem.escortWaitTurns < 3 && mem.turn < 225 && turnsSinceKnight < 16) {
            double dBar = separation(*readyKnights.front(), *focusTower);
            double giantEta = originCooldown + max(0.0, bestGiantDist - 300.0) / 50.0;
            double knightEta = 5.0 + max(0.0, dBar - 300.0) / 100.0;
            if (giantEta > knightEta + 1.5) {
                ++mem.escortWaitTurns;
                mem.syncWaitTurns = 0;
                return command;
            }
        }
    }

    // 3. Synchronized double-wave Knights (disabled during escort or immediate rush).
    if (!escortActive && allKnightBarracks.size() >= 2 && !readyKnights.empty() &&
        gold >= KnightCost && gold < 2 * KnightCost && minKnightDist >= 260.0) {
        int syncMinIncome = 999;
        int syncMaxWait = 0;
        if (enemyTowers == 2) {
            syncMinIncome = 8;
            syncMaxWait = 4;
        } else if (enemyTowers >= 3) {
            syncMinIncome = 7;
            syncMaxWait = 8;
        }
        if (syncMaxWait > 0) {
            int otherCd = 999;
            for (const Site* b : allKnightBarracks) {
                if (b->id == readyKnights.front()->id) continue;
                otherCd = min(otherCd, b->value);
            }
            int need = 2 * KnightCost - gold;
            int turnsTo160 = (income > 0) ? (need + income - 1) / income : 999;
            if (income >= syncMinIncome && totalMineGold >= need &&
                turnsTo160 <= syncMaxWait && otherCd <= syncMaxWait &&
                mem.syncWaitTurns < syncMaxWait && mem.turn <= 225 && turnsSinceKnight < 16) {
                ++mem.syncWaitTurns;
                mem.escortWaitTurns = 0;
                return command;
            }
        }
    }

    // 4. Train all affordable ready Knights and update counters.
    bool trainedKnight = false;
    for (const Site* s : readyKnights) {
        if (gold < KnightCost) break;
        command += " " + to_string(s->id);
        gold -= KnightCost;
        trainedKnight = true;
    }
    if (trainedKnight) {
        mem.lastKnightTrainTurn = mem.turn;
    }
    mem.syncWaitTurns = 0;
    mem.escortWaitTurns = 0;
    return command;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int count, gold, touched;
    if (!(cin >> count)) return 1;
    map<int, Site> geometry;
    for (int i = 0; i < count; ++i) {
        Site s{};
        if (!(cin >> s.id >> s.x >> s.y >> s.radius)) return 1;
        geometry[s.id] = s;
    }
    Memory mem;
    while (cin >> gold >> touched) {
        vector<Site> sites(count);
        for (auto& s : sites) {
            int id;
            if (!(cin >> id) || !geometry.count(id)) return 1;
            s = geometry.at(id);
            if (!(cin >> s.gold >> s.capacity >> s.kind >> s.owner >> s.value >> s.subtype)) return 1;
        }
        int n;
        if (!(cin >> n)) return 1;
        vector<Unit> units(n);
        Point queen{}, enemy{};
        int queenHP = 100;
        for (auto& u : units) {
            if (!(cin >> u.x >> u.y >> u.owner >> u.kind >> u.hp)) return 1;
            if (u.kind == Queen) {
                if (u.owner == Me) { queen = u; queenHP = u.hp; }
                else enemy = u;
            }
        }
        if (mem.turn == 0) {
            bool left = (queen.x != 960) ? (queen.x < 960) : (queen.x <= enemy.x);
            mem.home = {left ? 180 : 1740, 500};
        } else {
            for (const Site& s : sites) {
                if (mem.prevOwner[s.id] == Me && mem.prevKind[s.id] == Mine && s.kind == Empty) {
                    int priorGold = (mem.prevGold[s.id] >= 0)
                        ? mem.prevGold[s.id]
                        : (mem.knownMineGold.count(s.id) ? mem.knownMineGold[s.id] : -1);
                    bool naturallyDepleted = (s.gold == 0) ||
                        (priorGold >= 0 && priorGold <= mem.prevValue[s.id]);
                    if (!naturallyDepleted && priorGold > 0) {
                        int cnt = ++mem.mineDestroyCount[s.id];
                        int cooldown = (cnt >= 2) ? 24 : 12;
                        mem.avoidUntil[s.id] = max(mem.avoidUntil[s.id], mem.turn + cooldown);
                    }
                }
            }
        }

        cout << queenAction(sites, units, gold, touched, queen, queenHP, enemy, mem) << '\n'
             << training(sites, units, gold, queen, enemy, mem) << endl;

        for (const Site& s : sites) {
            mem.prevKind[s.id] = s.kind;
            mem.prevOwner[s.id] = s.owner;
            mem.prevGold[s.id] = s.gold;
            mem.prevValue[s.id] = s.value;
            if (s.gold >= 0) mem.knownMineGold[s.id] = s.gold;
            if (s.capacity >= 0) mem.knownMineCap[s.id] = s.capacity;
        }
        mem.prevQueen = queen;
        ++mem.turn;
    }
}
