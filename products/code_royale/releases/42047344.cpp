// Single-file C++17 candidate (CR-002 v2: tower-anchored kiting, defensive crossfire, anti-turtle siege).
#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <string>
#include <vector>

using namespace std;

enum Structure { Empty = -1, Mine, Tower, Barracks };
constexpr int Queen = -1, Knight = 0, Giant = 2, Me = 0, Enemy = 1;
constexpr int KnightCost = 80, GiantCost = 140;
struct Point { int x, y; };
struct Site : Point {
    int radius, id, gold, capacity, kind, owner, value, subtype;
};
struct Unit : Point { int owner, kind, hp; };

double separation(Point a, Point b) {
    return hypot(a.x - b.x, a.y - b.y);
}

using Sites = vector<const Site*>;

template<class Cost>
string build(const Sites& choices, Cost cost, const string& structure) {
    auto best = *min_element(choices.begin(), choices.end(),
        [&](auto a, auto b) { return cost(*a) < cost(*b); });
    return "BUILD " + to_string(best->id) + " " + structure;
}

string evadeMove(const vector<Site>& sites, const Sites& towers, const Sites& hostile,
                 const vector<const Unit*>& enemyKnights, Point queen, Point enemy) {
    constexpr double Pi = 3.14159265358979323846;
    bool currentlyInHostile = any_of(hostile.begin(), hostile.end(), [&](auto t) {
        return separation(*t, queen) <= t->subtype + 30;
    });
    auto eval = [&](Point p) {
        double score = 0.0;
        // Strongly anchor movement inside friendly tower firing umbrellas so chasing knights get shredded.
        int covering = 0;
        double bestOutside = 1e9;
        for (const Site* t : towers) {
            double dt = separation(p, *t);
            double outside = dt - (t->subtype - 25.0);
            bestOutside = min(bestOutside, outside);
            if (outside <= 0.0) {
                ++covering;
                if (covering <= 3) score += 1400.0;
                // Prefer being deep enough in range without hugging the tower edge away from cover.
                score += 0.25 * (t->subtype - dt);
            } else {
                score -= 2.2 * outside;
            }
        }
        if (!towers.empty() && covering == 0 && bestOutside > 0.0) {
            score -= 6.0 * bestOutside;
        }
        // Avoid knights that can reach us this turn (100 speed + 55 touch = 155) or next turn.
        for (const Unit* k : enemyKnights) {
            double d = separation(p, *k);
            if (d < 155.0) score += -1800.0 + 6.0 * d;
            else if (d < 255.0) score += -320.0 + 1.2 * d;
            if (d < 550.0) score -= 9000.0 / max(45.0, d);
        }
        for (const Site* t : hostile) {
            double dt = separation(p, *t);
            if (dt <= t->subtype + 30.0) score -= 5000.0 + (t->subtype + 30.0 - dt) * 10.0;
        }
        double margin = min({(double)p.x, 1920.0 - p.x, (double)p.y, 1000.0 - p.y});
        if (margin < 95.0) score -= 5.0 * (95.0 - margin);
        score += 0.04 * min(1200.0, separation(p, enemy));
        return score;
    };

    Point best = queen;
    double bestScore = -1e18;
    for (int step = 0; step < 37; ++step) {
        Point p = queen;
        if (step < 36) {
            double ang = step * (2.0 * Pi / 36.0);
            p.x = clamp((int)lround(queen.x + 60.0 * cos(ang)), 35, 1885);
            p.y = clamp((int)lround(queen.y + 60.0 * sin(ang)), 35, 965);
        }
        bool blocked = any_of(sites.begin(), sites.end(), [&](const Site& s) {
            return separation(p, s) < s.radius + 32.0;
        });
        if (blocked && step < 36) continue;
        if (!currentlyInHostile && any_of(hostile.begin(), hostile.end(), [&](auto t) {
            return separation(*t, p) <= t->subtype + 30.0;
        }) && step < 36) continue;
        double sc = eval(p);
        if (sc > bestScore) {
            bestScore = sc;
            best = p;
        }
    }
    return "MOVE " + to_string(best.x) + " " + to_string(best.y);
}

string queenAction(const vector<Site>& sites, const vector<Unit>& units,
                   int touched, Point queen, int queenHP, Point enemy) {
    Sites towers, hostile, available, deposits;
    int income = 0, knightBarracks = 0, giantBarracks = 0;
    const Site* touchedSite = nullptr;
    for (const Site& s : sites) {
        if (s.id == touched) touchedSite = &s;
        if (s.owner == Enemy && s.kind == Tower) hostile.push_back(&s);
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
        if (any_of(hostile.begin(), hostile.end(), [&](auto t) {
            return separation(*t, s) <= t->subtype + s.radius + 30;
        })) continue;
        available.push_back(&s);
        if (s.gold != 0 && separation(s, enemy) > 550) deposits.push_back(&s);
    }
    auto travel = [&](const Site& s) { return separation(s, queen) - s.radius - 30; };
    if (knightBarracks == 0 && !available.empty()) return build(available, travel, "BARRACKS-KNIGHT");

    vector<const Unit*> enemyKnights;
    double minKnightDist = 1e9;
    const Unit* nearestKnight = nullptr;
    int closeKnights = 0;
    for (const Unit& u : units) {
        if (u.owner == Enemy && u.kind == Knight) {
            enemyKnights.push_back(&u);
            double d = separation(u, queen);
            if (d < minKnightDist) {
                minKnightDist = d;
                nearestKnight = &u;
            }
            if (d < 280.0) ++closeKnights;
        }
    }

    Point home{queen.x < enemy.x ? 180 : 1740, 500};
    bool danger = minKnightDist < 420.0;
    if (danger) {
        if (towers.empty()) {
            if (!available.empty()) {
                return build(available, [&](const Site& s) {
                    double dk = separation(s, *nearestKnight);
                    double exposure = max(0.0, minKnightDist - dk) * 1.5;
                    return travel(s) + exposure;
                }, "TOWER");
            }
            return evadeMove(sites, towers, hostile, enemyKnights, queen, enemy);
        }
        bool touchingAvailable = touchedSite && touchedSite->kind == Empty &&
            any_of(available.begin(), available.end(), [&](auto s) { return s->id == touchedSite->id; });
        // Drop an extra defensive tower in 1 turn if already touching an empty site and not taking immediate hits.
        if (touchingAvailable && towers.size() < 4 && minKnightDist > 145.0) {
            return "BUILD " + to_string(touchedSite->id) + " TOWER";
        }
        bool touchingLowTower = touchedSite && touchedSite->owner == Me &&
            touchedSite->kind == Tower && touchedSite->value < 320;
        if (touchingLowTower && minKnightDist > 155.0) {
            return "BUILD " + to_string(touchedSite->id) + " TOWER";
        }
        int covered = 0;
        for (const Site* t : towers) {
            if (separation(*t, queen) <= t->subtype) ++covered;
        }
        bool touchingHealthyTower = touchedSite && touchedSite->owner == Me &&
            touchedSite->kind == Tower && touchedSite->value >= 420;
        bool shouldKite =
            minKnightDist < 220.0 ||
            ((queenHP <= 35 || closeKnights >= 4) && minKnightDist < 280.0 && covered >= 1) ||
            (touchingHealthyTower && minKnightDist < 310.0);
        if (shouldKite) {
            return evadeMove(sites, towers, hostile, enemyKnights, queen, enemy);
        }
        // Knights are 220..420 away: build a nearby overlapping tower (up to 4) or top up weak tower.
        Sites safeNew;
        if (towers.size() < 4) {
            for (const Site* s : available) {
                if (travel(*s) <= 150.0 && separation(*s, *nearestKnight) >= minKnightDist - 25.0)
                    safeNew.push_back(s);
            }
        }
        if (!safeNew.empty()) {
            return build(safeNew, [&](const Site& s) {
                double cluster = separation(s, *towers.front());
                return travel(s) + 0.3 * fabs(cluster - 250.0);
            }, "TOWER");
        }
        Sites repairable;
        for (const Site* t : towers) {
            if (t->value < 550 && (t->id == touched || separation(*t, *nearestKnight) >= minKnightDist - 35.0))
                repairable.push_back(t);
        }
        if (!repairable.empty()) {
            return build(repairable, [&](const Site& s) {
                return travel(s) + 0.4 * s.value;
            }, "TOWER");
        }
        return evadeMove(sites, towers, hostile, enemyKnights, queen, enemy);
    }

    // Finish upgrading a touched mine (protects mine-upgrade contract).
    for (const Site& s : sites)
        if (s.owner == Me && s.id == touched && s.kind == Mine &&
            s.value < s.capacity && s.gold > 0) return "BUILD " + to_string(s.id) + " MINE";

    // Give a newly-built touched tower one quick upgrade so it has real radius and longevity before leaving.
    if (touchedSite && touchedSite->owner == Me && touchedSite->kind == Tower && touchedSite->value < 320) {
        return "BUILD " + to_string(touchedSite->id) + " TOWER";
    }

    auto expansion = [&](const Site& s) {
        double homeBias = 0.25 * separation(s, home);
        double knightBias = 0.0;
        if (nearestKnight && separation(s, *nearestKnight) < 600.0)
            knightBias = 2.0 * (600.0 - separation(s, *nearestKnight));
        return travel(s) + homeBias + knightBias + 0.01 * s.id;
    };
    if (towers.empty() && income >= 3 && !available.empty())
        return build(available, [&](const Site& s) {
            return travel(s) + 0.25 * separation(s, home) + 0.15 * separation(s, enemy);
        }, "TOWER");
    int secondTowerIncome = (queenHP <= 45) ? 4 : 5;
    if (towers.size() < 2 && income >= secondTowerIncome && !available.empty())
        return build(available, [&](const Site& s) {
            return travel(s) + 0.35 * fabs(separation(s, *towers.front()) - 260.0) + 0.2 * separation(s, home);
        }, "TOWER");
    if (income < 10 && !deposits.empty()) return build(deposits, expansion, "MINE");
    if (towers.size() < 3 && !available.empty())
        return build(available, [&](const Site& s) {
            double avgDist = 0.0;
            for (const Site* t : towers) avgDist += separation(s, *t);
            avgDist /= max<size_t>(1, towers.size());
            return travel(s) + 0.35 * fabs(avgDist - 260.0) + 0.2 * separation(s, home);
        }, "TOWER");
    // Anti-turtle siege: build a Giant barracks if enemy stacks 4+ towers.
    if (hostile.size() >= 4 && giantBarracks == 0 && income >= 6 && !available.empty()) {
        return build(available, [&](const Site& s) {
            return travel(s) + 0.25 * separation(s, enemy);
        }, "BARRACKS-GIANT");
    }
    // Add a 2nd Knight barracks once core economy and 3 towers are established.
    if (knightBarracks < 2 && income >= 8 && towers.size() >= 3 && !available.empty()) {
        return build(available, [&](const Site& s) {
            return travel(s) + 0.3 * separation(s, enemy);
        }, "BARRACKS-KNIGHT");
    }
    if (!towers.empty()) return build(towers, [&](const Site& s) {
        return travel(s) + 0.5 * s.value;
    }, "TOWER");
    return "WAIT";
}

string training(const vector<Site>& sites, const vector<Unit>& units, int gold, Point enemy) {
    Sites readyKnights, readyGiants;
    int enemyTowers = 0;
    for (const Site& s : sites) {
        if (s.owner == Enemy && s.kind == Tower) ++enemyTowers;
        if (s.owner == Me && s.kind == Barracks && s.value == 0) {
            if (s.subtype == Knight) readyKnights.push_back(&s);
            else if (s.subtype == Giant) readyGiants.push_back(&s);
        }
    }
    int myGiants = 0;
    for (const Unit& u : units) {
        if (u.owner == Me && u.kind == Giant) ++myGiants;
    }
    stable_sort(readyKnights.begin(), readyKnights.end(), [&](auto a, auto b) {
        return separation(*a, enemy) < separation(*b, enemy);
    });
    stable_sort(readyGiants.begin(), readyGiants.end(), [&](auto a, auto b) {
        return separation(*a, enemy) < separation(*b, enemy);
    });
    string command = "TRAIN";
    if (enemyTowers >= 4 && myGiants == 0 && !readyGiants.empty()) {
        if (gold >= GiantCost) {
            command += " " + to_string(readyGiants.front()->id);
            gold -= GiantCost;
        } else {
            return command; // Save briefly for a Giant to break a 4+ tower turtle.
        }
    }
    for (auto s : readyKnights) {
        if (gold < KnightCost) break;
        command += " " + to_string(s->id);
        gold -= KnightCost;
    }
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
        cout << queenAction(sites, units, touched, queen, queenHP, enemy) << '\n'
             << training(sites, units, gold, enemy) << endl;
    }
}
