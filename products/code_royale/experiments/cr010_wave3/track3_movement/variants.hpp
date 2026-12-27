// CR-010 Wave 3 Track 3: movement destination quality and tower-site
// geometry variants on top of frozen CR-009 candidate.cpp.
//
// Eight bounded configurations (select with -DCR010_T3_CONFIG=0..7 or
// Player(Track3Config)): 0 cr009_ctrl, 1 prod_headings, 2 cover_corner,
// 3 safe_repair, 4 tower_geom, 5 evade_combo, 6 full_combo, 7 full_combo_tight.
// With CR010_T3_CONFIG=0 every score expression and tie-break matches
// products/code_royale/experiments/cr009/candidate.cpp.
#pragma once

#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#ifndef CR010_T3_CONFIG
#define CR010_T3_CONFIG 0
#endif

namespace strategy {
using namespace std;

struct Point { double x = 0, y = 0; };
struct Site : Point { int id, r, gold, cap, kind, side, value, sub; };
struct Unit : Point { int side, type, hp; };

inline double sq(double x) { return x * x; }
inline double d2(Point a, Point b) { return sq(a.x - b.x) + sq(a.y - b.y); }
inline double dist(Point a, Point b) { return sqrt(d2(a, b)); }
inline Point step(Point a, Point b, double speed) {
    double f = speed / max(speed, dist(a, b));
    return {a.x + f * (b.x - a.x), a.y + f * (b.y - a.y)};
}
inline string moveTo(Point a) {
    return "MOVE " + to_string(clamp(int(round(a.x)), 30, 1890)) + " " +
           to_string(clamp(int(round(a.y)), 30, 970));
}
inline string build(const Site &s, int k) {
    static const char *names[] = {
        "MINE", "TOWER", "BARRACKS-KNIGHT", "BARRACKS-ARCHER", "BARRACKS-GIANT"};
    return "BUILD " + to_string(s.id) + " " + names[k];
}

struct Plan {
    int substeps = 1, commit = 1, unblock = 1, deficit = 5;
    int depth = 3, opening = 2, first = 4, economy = 10, armor = 600, towers = 3;
    int giant = 3, sync = 1, forward = 1, protect = 0, archer = 0, flee = 420;
    int emergency = 3, expand = 5, cover = 23, rush = 0, recover = 0, wall = 0,
        reinforce = 0, start = 0, safe = 0, push = 100, save = 0, fallback = 0;
};
using Sites = vector<const Site*>;

struct Track3Config {
    int id = 0;
    bool safety_first = false;
    bool prod_headings = false;
    bool cover_corner = false;
    bool safe_repair = false;
    bool tower_geom = false;
    double damage_tie_band = 0.5;
};

inline const char *track3_config_name(int id) {
    static const char *names[] = {
        "cr009_ctrl", "prod_headings", "cover_corner", "safe_repair",
        "tower_geom", "evade_combo", "full_combo", "full_combo_tight"};
    if (id < 0 || id > 7) return "invalid";
    return names[id];
}

inline Track3Config track3_config_for(int id) {
    Track3Config c;
    c.id = id;
    switch (id) {
        case 0:
            break;
        case 1:
            c.safety_first = true;
            c.prod_headings = true;
            break;
        case 2:
            c.safety_first = true;
            c.cover_corner = true;
            break;
        case 3:
            c.safety_first = true;
            c.safe_repair = true;
            break;
        case 4:
            c.tower_geom = true;
            break;
        case 5:
            c.safety_first = true;
            c.prod_headings = true;
            c.cover_corner = true;
            c.safe_repair = true;
            break;
        case 6:
            c.safety_first = true;
            c.prod_headings = true;
            c.cover_corner = true;
            c.safe_repair = true;
            c.tower_geom = true;
            break;
        case 7:
            c.safety_first = true;
            c.prod_headings = true;
            c.cover_corner = true;
            c.safe_repair = true;
            c.tower_geom = true;
            c.damage_tie_band = 0.0;
            break;
        default:
            throw invalid_argument("unknown track3 config:");
    }
    return c;
}

#ifdef CR010_T3_TELEMETRY
struct Track3Telemetry {
    long long evade_calls = 0;
    long long productive_headings_added = 0;
    long long productive_heading_selections = 0;
    long long stationary_repairs = 0;
    long long safe_repairs = 0;
    long long corner_entries = 0;
    double tower_cover_sum = 0.0;
    long long tower_cover_samples = 0;
    long long cover_zero_positions = 0;
    long long cover_overlap_positions = 0;
};
#endif

struct Player {
    bool comeback = false;
    int turn = 0, target = -1, stalled = 0;
    int queenHp = 0;
    Point home{}, previous{};
    map<int, int> cap, empty, avoid;
    vector<int> lastMines;
    Track3Config cfg;
#ifdef CR010_T3_TELEMETRY
    Track3Telemetry telemetry;
#endif

    Player() : cfg(track3_config_for(CR010_T3_CONFIG)) {}
    explicit Player(const Track3Config &c) : cfg(c) {}

    static Point project(Point p, int r, const vector<Site> &sites) {
        for (auto &s : sites) {
            double length = d2(s, p);
            if (length >= sq(s.r + r)) continue;
            if (length < 1e-6) p.x += s.r + r;
            else {
                double factor = (s.r + r + 1) / sqrt(length);
                p = {s.x + (p.x - s.x) * factor, s.y + (p.y - s.y) * factor};
            }
        }
        return {clamp(p.x, double(r), 1920. - r), clamp(p.y, double(r), 1000. - r)};
    }

    // A Knight travels in fifths of a turn. In a crowd, resolving
    // contact once at the destination overestimates how many can hit.
    static void chase(Point &q, vector<Unit> &k, const vector<const Site*> &obstacles) {
        int n = int(k.size());
        for (int tick = 0; tick < 5; ++tick) {
            for (auto &u : k)
                if (u.hp > 0 && d2(u, q) > 2500)
                    static_cast<Point&>(u) = step(u, q, 20);
            for (int i = 0; i <= n; ++i) {
                if (i < n && k[i].hp <= 0) continue;
                Point &a = i == n ? q : static_cast<Point&>(k[i]);
                int r = i == n ? 30 : 20;
                a.x = clamp(a.x, double(r), 1920. - r);
                a.y = clamp(a.y, double(r), 1000. - r);
                for (int j = 0; j <= n; ++j) {
                    if (i == j || (j < n && k[j].hp <= 0)) continue;
                    Point &b = j == n ? q : static_cast<Point&>(k[j]);
                    int sum = r + (j == n ? 30 : 20);
                    double d = d2(a, b);
                    if (d >= sum * sum) continue;
                    double length = sqrt(d), gap = sum - length;
                    double x = length < 1e-6 ? 1 : (b.x - a.x) / length;
                    double y = length < 1e-6 ? 0 : (b.y - a.y) / length;
                    double share = i == n ? 1. / 26 : j == n ? 25. / 26 : 0.5;
                    double da = 1 + share * gap, db = 1 + (1 - share) * gap;
                    a = {a.x - x * da, a.y - y * da};
                    b = {b.x + x * db, b.y + y * db};
                }
                for (auto s : obstacles)
                    if (d2(a, *s) < sq(s->r + r)) {
                        double d = dist(a, *s);
                        if (d < 1e-6) a.x += s->r + r + 1;
                        else {
                            double f = (s->r + r + 1) / d;
                            a = {s->x + (a.x - s->x) * f, s->y + (a.y - s->y) * f};
                        }
                    }
            }
        }
    }

    // Score fixed headings over a short horizon. Only the nearest eight
    // Knights are simulated. No recursion, random samples or clock cutoff.
    string evade(Point q, const vector<Site> &sites, const Sites &towers,
                 const Sites &enemy, vector<Unit> k, int depth,
                 const Site *repair, const Plan &c) {
        if (k.empty()) return "WAIT";
        sort(k.begin(), k.end(), [&](Unit a, Unit b) { return d2(a, q) < d2(b, q); });
        if (k.size() > 8) k.resize(8);
        Sites obstacles;
        for (auto &s : sites)
            if (dist(q, s) < 650) obstacles.push_back(&s);

        struct Heading {
            int index = 0;
            Point delta{};
            bool targeted = false;
            int target_kind = 0;
            Point target{};
        };
        vector<Heading> headings;
        headings.reserve(24);
        for (int i = 0; i < 17; i++) {
            double a = 6.283185307179586 * i / 16;
            Heading h;
            h.index = i;
            h.delta = {i == 16 ? 0 : 60 * cos(a), i == 16 ? 0 : 60 * sin(a)};
            headings.push_back(h);
        }

        if (cfg.prod_headings) {
            auto addTarget = [&](Point tp, int kind) {
                double d = dist(q, tp);
                if (d < 1e-6) return;
                Point delta{(tp.x - q.x) / d * 60.0, (tp.y - q.y) / d * 60.0};
                for (auto &h : headings)
                    if (dist(Point{h.delta.x, h.delta.y}, delta) < 10.0) return;
                Heading h;
                h.index = int(headings.size());
                h.delta = delta;
                h.targeted = true;
                h.target_kind = kind;
                h.target = tp;
                headings.push_back(h);
#ifdef CR010_T3_TELEMETRY
                ++telemetry.productive_headings_added;
#endif
            };
            auto safeFromTowers = [&](Point p, double margin) {
                for (auto h : enemy)
                    if (dist(p, *h) < h->sub + margin) return false;
                return true;
            };
            auto crowdedByThreats = [&](Point p) {
                for (auto &u : k)
                    if (dist(u, p) < 110.0) return true;
                return false;
            };

            struct Candidate {
                double d = 0;
                Point p{};
                int kind = 0;
                int id = -1;
            };
            vector<Candidate> towersC, minesC, neutralsC;
            for (auto h : towers) {
                if (h->value >= 700) continue;
                double d = dist(q, *h);
                if (d <= h->r + 38 || d > 520) continue;
                if (!safeFromTowers(*h, 30)) continue;
                towersC.push_back({d, *h, 1, h->id});
            }
            for (auto &s : sites) {
                if (s.side != 0 || s.kind != 0) continue;
                if (s.value >= s.cap || s.gold <= 0) continue;
                double d = dist(q, s);
                if (d <= s.r + 38 || d > 560) continue;
                if (!safeFromTowers(s, 60) || crowdedByThreats(s)) continue;
                minesC.push_back({d, s, 2, s.id});
            }
            for (auto &s : sites) {
                if (s.kind != -1 || s.side != -1) continue;
                double d = dist(q, s);
                if (d <= s.r + 38 || d > 560) continue;
                if (!safeFromTowers(s, 60)) continue;
                neutralsC.push_back({d, s, 3, s.id});
            }
            auto byDist = [](const Candidate &a, const Candidate &b) {
                return a.d != b.d ? a.d < b.d : a.id < b.id;
            };
            sort(towersC.begin(), towersC.end(), byDist);
            sort(minesC.begin(), minesC.end(), byDist);
            sort(neutralsC.begin(), neutralsC.end(), byDist);
            // Include the active macro target first when it is a safe neutral
            // site, otherwise the nearest eligible neutral sites.
            if (target >= 0) {
                auto it = find_if(neutralsC.begin(), neutralsC.end(),
                                  [&](const Candidate &c0) { return c0.id == target; });
                if (it != neutralsC.end()) {
                    Candidate t = *it;
                    neutralsC.erase(it);
                    neutralsC.insert(neutralsC.begin(), t);
                }
            }
            int added = 0;
            for (int i = 0; i < int(towersC.size()) && i < 2 && added < 6; ++i, ++added)
                addTarget(towersC[i].p, towersC[i].kind);
            for (int i = 0; i < int(minesC.size()) && i < 2 && added < 6; ++i, ++added)
                addTarget(minesC[i].p, minesC[i].kind);
            for (int i = 0; i < int(neutralsC.size()) && i < 3 && added < 6; ++i, ++added)
                addTarget(neutralsC[i].p, neutralsC[i].kind);
        }

        struct Eval {
            double score = 0;
            double damage = 0;
            int contacts = 0;
            int enemy_zone = 0;
            bool dead = false;
            bool targeted = false;
            bool repair_heading = false;
            bool repair_eligible = true;
            bool safe_repair_candidate = false;
            int heading = 0;
            Point delta{};
            Point firstPos{};
            bool hasFirst = false;
            double coverEvents = 0;
            int coverSamples = 0;
            int coverZero = 0;
            int coverOverlap = 0;
        };

#ifdef CR010_T3_TELEMETRY
        const bool needDamage = true;
        const bool collect = true;
#else
        const bool needDamage = cfg.safety_first;
        const bool collect = cfg.safety_first || cfg.safe_repair ||
                             cfg.cover_corner || cfg.prod_headings;
#endif
        const bool needCover = cfg.cover_corner;
#ifdef CR010_T3_TELEMETRY
        const bool telCover = true;
#else
        const bool telCover = false;
#endif
        (void)needCover;
        (void)telCover;

        vector<Eval> results;
        if (collect) results.reserve(headings.size());
        double best = -1e30;
        Eval bestStream;

        for (auto &h : headings) {
            int i = h.index;
            Point delta = h.delta;
            Point p = q;
            auto creeps = k;
            Eval cur;
            cur.heading = i;
            cur.delta = delta;
            cur.targeted = h.targeted;
            cur.repair_heading = (i == 16 && repair != nullptr);
            double score = (i == 16 && repair) ? 100 : 0;
            for (int t = 0; t < max(depth, 1); t++) {
                if (c.substeps) {
                    p = step(p, {clamp(p.x + round(delta.x), 30., 1890.),
                                 clamp(p.y + round(delta.y), 30., 970.)}, 60);
                    chase(p, creeps, obstacles);
                } else
                    p = project({p.x + delta.x, p.y + delta.y}, 30, sites);
                if (!cur.hasFirst) {
                    cur.firstPos = p;
                    cur.hasFirst = true;
                }
                if (cfg.safety_first) {
                    for (auto s : enemy) {
                        double ds = dist(*s, p);
                        if (ds < s->sub + 35) {
                            score -= 2000;
                            if (needDamage) {
                                cur.damage += 1.0 + max(0.0, (s->sub - ds) / 200.0);
                                ++cur.enemy_zone;
                            }
                        }
                    }
                } else {
                    for (auto s : enemy)
                        if (dist(*s, p) < s->sub + 35) score -= 2000;
                }
                if (cfg.cover_corner) {
                    int ncover = 0;
                    for (auto s : towers) {
                        double dsv = dist(*s, p);
                        score += 0.01 * c.cover * clamp(s->sub - dsv, -200., 140.);
                        if (dsv < s->sub) ++ncover;
                    }
                    score += 12.0 * min(ncover, 3);
                    if (ncover >= 2) score += 10.0 * min(ncover - 1, 2);
                    if (ncover == 0 && !towers.empty()) score -= 90.0;
                    if (t < 3) {
                        cur.coverEvents += ncover;
                        ++cur.coverSamples;
                        if (ncover == 0) ++cur.coverZero;
                        if (ncover >= 2) ++cur.coverOverlap;
                    }
                } else {
                    for (auto s : towers)
                        score += 0.01 * c.cover * clamp(s->sub - dist(*s, p), -200., 140.);
#ifdef CR010_T3_TELEMETRY
                    if (t < 3) {
                        int ncoverTel = 0;
                        for (auto s : towers)
                            if (dist(*s, p) < s->sub) ++ncoverTel;
                        cur.coverEvents += ncoverTel;
                        ++cur.coverSamples;
                        if (ncoverTel == 0) ++cur.coverZero;
                        if (ncoverTel >= 2) ++cur.coverOverlap;
                    }
#endif
                }
                score -= c.wall * max(0., 120 - min({p.x, 1920 - p.x, p.y, 1000 - p.y}));
                if (cfg.cover_corner) {
                    double edge = min({p.x, 1920.0 - p.x, p.y, 1000.0 - p.y});
                    if (edge < 220.0) score -= 1.5 * (220.0 - edge);
                    double hx = min(p.x, 1920.0 - p.x);
                    double hy = min(p.y, 1000.0 - p.y);
                    if (hx < 260.0 && hy < 260.0) score -= 110.0;
                }
                if (!depth) {
                    for (auto &u : k) score -= 2.2 * max(0., 260 - dist(u, p));
                    break;
                }
                for (auto &u : creeps) if (u.hp > 0) {
                    if (!c.substeps) {
                        double before = dist(u, p);
                        Point z = step(u, p, 100);
                        if (before <= 150 && before > 0)
                            z = {p.x + (u.x - p.x) * 50 / before,
                                 p.y + (u.y - p.y) * 50 / before};
                        static_cast<Point&>(u) = project(z, 20, sites);
                    }
                    double d = dist(u, p);
                    if (d < 55) {
                        score -= 800. / (t + 1);
                        if (needDamage) {
                            cur.damage += 1.0;
                            ++cur.contacts;
                        }
                    }
                    score -= max(0., 175 - d) * 0.45;
                    if (cfg.cover_corner && d < 300.0) {
                        int cc = 0;
                        Point mid{(u.x + p.x) * 0.5, (u.y + p.y) * 0.5};
                        for (auto s : towers)
                            if (dist(*s, u) < s->sub || dist(*s, mid) < s->sub) ++cc;
                        if (cc > 0) score += 5.0 * min(cc, 2);
                        if (d < 180.0 && cc == 0) score -= 12.0;
                    }
                }
                for (auto s : towers) {
                    Unit *victim = nullptr;
                    double near = sq(s->sub);
                    for (auto &u : creeps)
                        if (u.hp > 0 && d2(*s, u) < near) {
                            near = d2(*s, u);
                            victim = &u;
                        }
                    if (victim) {
                        victim->hp -= 3 + int((s->sub - sqrt(near)) / 200);
                        score += 35;
                    }
                }
                for (auto &u : creeps) --u.hp;
                if (c.substeps) {
                    p = {round(p.x), round(p.y)};
                    for (auto &u : creeps) { u.x = round(u.x); u.y = round(u.y); }
                }
            }
            if (h.targeted) {
                double progress = dist(q, h.target) - dist(p, h.target);
                if (progress > 0) score += 0.4 * progress;
                if (progress > 1.0) score += 8.0;
            }
            cur.score = score;
            if (needDamage && queenHp > 0 && cur.damage >= double(queenHp))
                cur.dead = true;
            if (!cfg.safety_first && score > best) {
                best = score;
                bestStream = cur;
            }
            if (collect) results.push_back(cur);
        }

        Eval chosen;
        if (!cfg.safety_first) {
            chosen = bestStream;
            if (collect && (cfg.safe_repair
#ifdef CR010_T3_TELEMETRY
                            || true
#endif
                            )) {
                bool bestMovingAlive = false;
                double bestMovingLoss = 1e30;
                for (auto &r : results) {
                    if (r.heading == 16) continue;
                    if (!r.dead) {
                        if (!bestMovingAlive || r.damage < bestMovingLoss) {
                            bestMovingAlive = true;
                            bestMovingLoss = r.damage;
                        }
                    } else if (!bestMovingAlive) {
                        bestMovingLoss = min(bestMovingLoss, r.damage);
                    }
                }
                for (auto &r : results) {
                    if (r.heading != 16 || !r.repair_heading) continue;
                    bool eligible = true;
                    if (bestMovingAlive && r.dead) eligible = false;
                    if (r.damage > bestMovingLoss + 1e-9) eligible = false;
                    r.repair_eligible = eligible;
                    r.safe_repair_candidate =
                        eligible && !r.dead && r.damage <= bestMovingLoss + 1e-9;
                    if (chosen.heading == 16 && chosen.repair_heading) {
                        chosen.repair_eligible = r.repair_eligible;
                        chosen.safe_repair_candidate = r.safe_repair_candidate;
                    }
                }
            }
        } else {
            bool bestMovingAlive = false;
            double bestMovingLoss = 1e30;
            for (auto &r : results) {
                if (r.heading == 16) continue;
                if (!r.dead) {
                    if (!bestMovingAlive || r.damage < bestMovingLoss) {
                        bestMovingAlive = true;
                        bestMovingLoss = r.damage;
                    }
                } else if (!bestMovingAlive) {
                    bestMovingLoss = min(bestMovingLoss, r.damage);
                }
            }
            if (cfg.safe_repair || cfg.cover_corner || cfg.prod_headings
#ifdef CR010_T3_TELEMETRY
                || true
#endif
                ) {
                for (auto &r : results) {
                    if (r.heading != 16 || !r.repair_heading) continue;
                    bool eligible = true;
                    if (bestMovingAlive && r.dead) eligible = false;
                    if (r.damage > bestMovingLoss + 1e-9) eligible = false;
                    r.repair_eligible = eligible;
                    r.safe_repair_candidate =
                        eligible && !r.dead && r.damage <= bestMovingLoss + 1e-9;
                }
            }
            bool anyAlive = false;
            double minAlive = 1e30, minAny = 1e30;
            for (auto &r : results) {
                if (!r.dead) {
                    anyAlive = true;
                    minAlive = min(minAlive, r.damage);
                }
                minAny = min(minAny, r.damage);
            }
            double base = anyAlive ? minAlive : minAny;
            double band = cfg.damage_tie_band;
            bool found = false;
            double bestScore = -1e30;
            for (auto &r : results) {
                if (cfg.safe_repair && r.repair_heading && !r.repair_eligible)
                    continue;
                if (anyAlive && r.dead) continue;
                if (r.damage > base + band + 1e-9) continue;
                if (!found || r.score > bestScore) {
                    found = true;
                    bestScore = r.score;
                    chosen = r;
                }
            }
            if (!found) {
                bestScore = -1e30;
                for (auto &r : results) {
                    if (cfg.safe_repair && r.repair_heading && !r.repair_eligible)
                        continue;
                    if (r.score > bestScore) {
                        bestScore = r.score;
                        chosen = r;
                    }
                }
            }
        }

#ifdef CR010_T3_TELEMETRY
        ++telemetry.evade_calls;
        if (chosen.targeted) ++telemetry.productive_heading_selections;
        if (chosen.repair_heading) {
            ++telemetry.stationary_repairs;
            if (chosen.safe_repair_candidate) ++telemetry.safe_repairs;
        }
        telemetry.tower_cover_sum += chosen.coverEvents;
        telemetry.tower_cover_samples += chosen.coverSamples;
        telemetry.cover_zero_positions += chosen.coverZero;
        telemetry.cover_overlap_positions += chosen.coverOverlap;
        auto inCorner = [](Point pt) {
            return min({pt.x, 1920.0 - pt.x, pt.y, 1000.0 - pt.y}) < 120.0;
        };
        if (chosen.hasFirst && !chosen.repair_heading && inCorner(chosen.firstPos) &&
            !inCorner(q))
            ++telemetry.corner_entries;
#endif

        if (chosen.heading == 16)
            return repair ? build(*repair, 1) : string("WAIT");
        return moveTo({q.x + chosen.delta.x, q.y + chosen.delta.y});
    }

    pair<string, string> play(const vector<Site>&sites, const vector<Unit>&units,
                              int gold, int touched, const Plan &c=Plan{}) {
        Unit q{}, enemy{};
        vector<Unit> threats;
        bool giantOut = false;
        for (auto u : units) {
            if (u.type == -1) (u.side ? enemy : q) = u;
            if (u.side && u.type == 0) threats.push_back(u);
            if (!u.side && u.type == 2) giantOut = true;
        }
        queenHp = q.hp;
        if (turn == 0) home = q;
        ++turn;
        // A meaningful deficit switches tactics for the rest of the game.
        // Keep the opening and all purchases on the release policy.
        comeback = (comeback && c.commit) || q.hp + c.deficit <= enemy.hp;
        stalled = dist(previous, q) < 5 ? stalled + 1 : 0;
        previous = q;
        Sites towers, hostile, ready;
        int income = 0, bars = 0, giants = 0, archers = 0;
        const Site *here = nullptr;
        vector<int> mines;
        for (auto &s : sites) {
            if (s.id == touched) here = &s;
            if (s.cap > 0) cap[s.id] = s.cap;
            if (!s.gold) empty[s.id] = 1;
            if (s.kind == -1 && find(lastMines.begin(), lastMines.end(), s.id) != lastMines.end())
                avoid[s.id] = turn + 15;
            if (s.side == 1 && s.kind == 1) hostile.push_back(&s);
            if (s.side != 0) continue;
            if (s.kind == 0) { income += s.value; mines.push_back(s.id); }
            if (s.kind == 1) towers.push_back(&s);
            if (s.kind == 2) {
                bars += s.sub == 0;
                archers += s.sub == 1;
                giants += s.sub == 2;
                if (s.sub == 2 && s.value) giantOut = true;
                if (!s.value) ready.push_back(&s);
            }
        }
        lastMines = move(mines);
        double nearest = 1e6;
        for (auto &u : threats) nearest = min(nearest, dist(u, q));
        bool siege = int(hostile.size()) >= c.giant && income >= 6 && turn < 214;
        sort(ready.begin(), ready.end(), [&](auto a, auto b) {
            return a->sub != b->sub ? a->sub > b->sub : d2(*a, enemy) < d2(*b, enemy);
        });
        string train = "TRAIN";
        int cash = gold;
        for (auto s : ready) {
            if (s->sub == 2 && (!siege || giantOut)) continue;
            if (s->sub == 1 && (!c.archer || nearest > 700)) continue;
            int price = s->sub == 0 ? 80 : s->sub == 1 ? 100 : 140;
            if (s->sub == 2 && cash < price) {
                if (!c.save || (140 - cash) <= income * c.save) break;
                continue;
            }
            if (!s->sub && c.sync && bars > 1 && hostile.size() >= 2 &&
                cash < 160 && cash == gold && income >= 6 && turn < 220) break;
            if (cash >= price) {
                train += " " + to_string(s->id);
                cash -= price;
            }
        }
        auto finish = [&](string action) { return make_pair(action, train); };
        bool danger = nearest < (towers.empty() ? 420 : c.flee);
        if (danger && here && !here->side && here->kind == 0 &&
            int(towers.size()) < c.emergency) return finish(build(*here, 1));
        if (c.recover && danger && here && here->kind == -1 && towers.size() >= 2 &&
            nearest > 200 && income < 3 && here->gold > 0) return finish(build(*here, 0));
        if (danger && here && here->kind == -1 && (towers.empty() || nearest > 155))
            return finish(build(*here, 1));
        if (danger && !towers.empty()) {
            if (c.fallback || sites.size() > 48 || threats.size() > 32) {
                auto closest = *min_element(towers.begin(), towers.end(), [&](auto a, auto b) {
                    return d2(q, *a) < d2(q, *b);
                });
                return finish(build(*closest, 1));
            }
            const Site *repair =
                here && !here->side && here->kind == 1 && here->value < 700 ? here : nullptr;
            if (!cfg.safe_repair && repair && nearest > 200 && repair->value < c.armor)
                return finish(build(*repair, 1));
            Plan micro = c;
            if (!comeback) micro.substeps = 0;
            return finish(evade(q, sites, towers, hostile, threats,
                                micro.substeps ? c.depth : 3, repair, micro));
        }
        if (!danger && here && !here->side) {
            if (!here->kind && here->value < here->cap && here->gold > 0)
                return finish(build(*here, 0));
            if (here->kind == 1 && here->value < c.armor && (bars || gold < 80))
                return finish(build(*here, 1));
        }
        int count = int(towers.size());
        int opening = c.opening;
        bool scouted = any_of(sites.begin(), sites.end(),
                              [](auto &s) { return s.cap > 0; });
        if (!towers.empty() || none_of(sites.begin(), sites.end(), [](auto &s) {
                return s.kind == -1 && s.gold > 0;
            })) opening = 0;
        if (c.start && (!here || here->kind != -1 || turn != 1 || here->cap < c.start))
            opening = 0;
        // Build a mine before committing to a forward barracks. Stagger
        // tower investment so training can continue through the first raid.
        int want = 0;
        if (danger) want = 1;
        else if (!bars && (income >= opening || turn > 16) && (income || gold >= 80))
            want = 2;
        else if (!count && income >= c.first) want = 1;
        else if (count == 1 && income >= max(5, c.first)) want = 1;
        else if (count >= 2 && count < c.towers && income >= c.expand) want = 1;
        else if (siege && !giants) want = 4;
        else if (c.archer && !archers && income >= 7) want = 3;
        else if (bars < 2 && income >= 9) want = 2;
        else if (income >= c.economy) want = 1;
        double best = 1e9;
        const Site *goal = nullptr;
        int kind = want;
        for (auto &s : sites) {
            double travel = dist(q, s) - s.r - 30;
            int k = want;
            double score = travel + 0.14 * dist(s, home);
            if (s.kind == 1 && !s.side) {
                if (s.value >= 650 || (!bars && gold >= 80 && !danger)) continue;
                // Safe expansion: let a requested barracks outrank routine
                // maintenance. Critical repairs are still eligible.
                if (comeback && c.unblock && want >= 2 && s.value >= 300) continue;
                k = 1;
                score += s.value * 0.65 + ((want != 1 || count < c.towers) ? 420 : 0);
                if (s.value < 125 && count <= 3 && income >= 3) score -= 440;
                if (s.value < 250 && count <= 3 && income >= 3) score -= c.reinforce;
            } else if (s.kind != -1) continue;
            else if (!k) {
                if (empty[s.id]) continue;
                score -= 40 * cap[s.id];
                if (c.protect && avoid[s.id] > turn) score += 700;
            } else if (k == 1) {
                if (count >= c.towers) score += 500;
                score += 0.25 * dist(s, enemy);
                if (c.protect) score += 25 * cap[s.id];
                score += 0.01 * c.rush * dist(s, enemy);
            } else score += (c.forward && scouted ? 0.01 * c.push : 0.22) * dist(s, enemy);
            if (cfg.tower_geom && k == 1 && s.kind == -1 && s.side == -1) {
                double near = 1e9;
                int nearCount = 0;
                double overlap = 0;
                for (auto h : towers) {
                    double d = dist(s, *h);
                    near = min(near, d);
                    if (d <= 650.0) ++nearCount;
                    if (d <= h->sub + 260.0) overlap += 1.0;
                }
                if (!towers.empty()) {
                    score += 0.22 * near;
                    score -= 55.0 * min(nearCount, 3);
                    score -= 45.0 * min(overlap, 2.0);
                    if (near > 700.0) score += 180.0;
                }
                double edge = min({s.x, 1920.0 - s.x, s.y, 1000.0 - s.y});
                score += 1.2 * max(0.0, 220.0 - edge);
                int tight = 0;
                for (auto &o : sites)
                    if (&o != &s && dist(s, o) < 160.0) ++tight;
                if (tight >= 2) score += 80.0 * (tight - 1);
            }
            if (c.safe) for (auto h : towers)
                if (dist(s, *h) < h->sub) score -= c.safe;
            if (s.id == target && stalled <= 2) score -= 65;
            if (avoid[s.id] > turn && s.id == target && stalled > 2) score += 500;
            for (auto h : hostile) if (dist(s, *h) < h->sub + 80) score += 2000;
            if (score < best) { best = score; goal = &s; kind = k; }
        }
        if (!goal || best >= 2000) return finish("WAIT");
        target = goal->id;
        if (goal != here && stalled >= 2) {
            // Select a free step around a blocking site.
            Point aim = *goal;
            double bestD = 1e9;
            for (int i = 0; i < 16; i++) {
                double a = 6.283185307179586 * i / 16;
                Point z = project({q.x + 60 * cos(a), q.y + 60 * sin(a)}, 30, sites);
                if (dist(q, z) < 42) continue;
                double d = dist(z, *goal);
                if (d < bestD) { bestD = d; aim = z; }
            }
            if (stalled >= 4) avoid[target] = turn + 10;
            return finish(moveTo(aim));
        }
        return finish(build(*goal, kind));
    }
};

}  // namespace strategy

#if defined(CR010_T3_STANDALONE_MAIN) && !defined(LOCAL_ARENA)
int main() {
    using namespace strategy;
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n, gold, touched;
    if (!(cin >> n)) return 0;
    map<int, Site> mapSites;
    for (int i = 0; i < n; i++) {
        Site s{};
        if (!(cin >> s.id >> s.x >> s.y >> s.r)) return 1;
        mapSites[s.id] = s;
    }
    Player bot;
    while (cin >> gold >> touched) {
        vector<Site> sites(n);
        for (auto &s : sites) {
            int id;
            if (!(cin >> id) || !mapSites.count(id)) return 1;
            s = mapSites.at(id);
            if (!(cin >> s.gold >> s.cap >> s.kind >> s.side >> s.value >> s.sub))
                return 1;
        }
        int m;
        if (!(cin >> m)) return 1;
        vector<Unit> units(m);
        for (auto &u : units)
            if (!(cin >> u.x >> u.y >> u.side >> u.type >> u.hp)) return 1;
        auto orders = bot.play(sites, units, gold, touched);
        cout << orders.first << '\n' << orders.second << endl;
    }
}
#endif
