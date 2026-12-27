// CR-010 Wave 3 W3-I3: low-HP tower_geom guards and H3 + denial integration
// on top of frozen CR-009 candidate.cpp.
//
// Exactly eight bounded configurations (select with -DCR010_TG_CONFIG=0..7 or
// Player(TowerGeomGuardConfig)): 0 cr009_ctrl, 1 tg_raw, 2 tg_cluster_only,
// 3 tg_hp_start40, 4 tg_hp_curr40, 5 tg_hp_curr45_split,
// 6 combo_h3_deny_tg_start40, 7 combo_h3_deny_tg_curr40.
// With CR010_TG_CONFIG=0 every score expression and tie-break matches frozen
// products/code_royale/experiments/cr009/candidate.cpp.
//
// Compile-time telemetry hooks are enabled only by defining
// CR010_TG_TELEMETRY before inclusion; production candidate builds contain no
// telemetry counters or side effects.
#pragma once

#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#ifndef CR010_TG_CONFIG
#define CR010_TG_CONFIG 0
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

enum class TowerGeomGuard { None, Start40, Curr40, Curr45Split };

struct TowerGeomGuardConfig {
    int id = 0;
    bool tower_geom = false;
    bool cluster_terms = false;
    bool edge_tight_terms = false;
    TowerGeomGuard guard = TowerGeomGuard::None;
    int h3_second_gate = 5;
    int deny_mode = 0;
};

inline const char *tower_geom_guard_config_name(int id) {
    static const char *names[] = {
        "cr009_ctrl", "tg_raw", "tg_cluster_only", "tg_hp_start40",
        "tg_hp_curr40", "tg_hp_curr45_split", "combo_h3_deny_tg_start40",
        "combo_h3_deny_tg_curr40"};
    if (id < 0 || id > 7) return "invalid";
    return names[id];
}

inline TowerGeomGuardConfig tower_geom_guard_config_for(int id) {
    TowerGeomGuardConfig c;
    c.id = id;
    switch (id) {
        case 0:
            break;
        case 1:
            c.tower_geom = true;
            c.cluster_terms = true;
            c.edge_tight_terms = true;
            break;
        case 2:
            c.tower_geom = true;
            c.cluster_terms = true;
            break;
        case 3:
            c.tower_geom = true;
            c.cluster_terms = true;
            c.edge_tight_terms = true;
            c.guard = TowerGeomGuard::Start40;
            break;
        case 4:
            c.tower_geom = true;
            c.cluster_terms = true;
            c.edge_tight_terms = true;
            c.guard = TowerGeomGuard::Curr40;
            break;
        case 5:
            c.tower_geom = true;
            c.cluster_terms = true;
            c.edge_tight_terms = true;
            c.guard = TowerGeomGuard::Curr45Split;
            break;
        case 6:
            c.tower_geom = true;
            c.cluster_terms = true;
            c.edge_tight_terms = true;
            c.guard = TowerGeomGuard::Start40;
            c.h3_second_gate = 3;
            c.deny_mode = 3;
            break;
        case 7:
            c.tower_geom = true;
            c.cluster_terms = true;
            c.edge_tight_terms = true;
            c.guard = TowerGeomGuard::Curr40;
            c.h3_second_gate = 3;
            c.deny_mode = 3;
            break;
        default:
            throw invalid_argument("unknown tower_geom_guard config:");
    }
    return c;
}

#ifdef CR010_TG_TELEMETRY
struct TowerGeomTelemetry {
    long long tower_geom_firings = 0;
    long long tower_geom_site_firings = 0;
    long long tower_geom_cluster_firings = 0;
    long long tower_geom_edge_firings = 0;
    long long h3_pressure_count1_turns = 0;
    long long h3_gate_window_turns = 0;
    long long h3_triggered_turns = 0;
    long long deny_excursions = 0;
    long long deny_excursion_turns = 0;
    long long deny_aborts = 0;
    long long deny_mine_demolitions = 0;
    long long deny_bar_demolitions = 0;
    long long deny_hp_lost = 0;
};
#endif

struct Player {
    bool comeback = false;
    int turn = 0, target = -1, stalled = 0;
    int startHp = 0;
    Point home{}, previous{};
    map<int, int> cap, empty, avoid;
    vector<int> lastMines;
    TowerGeomGuardConfig cfg;
    // Bounded Queen-denial state (mode 3 only; inert otherwise).
    int denyTarget = -1, denyCooldown = 0;
    bool denyIssued = false;
    int prevDenyKind = 0;
#ifdef CR010_TG_TELEMETRY
    TowerGeomTelemetry telemetry;
    int denyTurns = 0;
    bool hpInit = false;
    int lastHp = 0, prevDenyR = 0;
    Point prevDenyPos{};
#endif

    Player() : cfg(tower_geom_guard_config_for(CR010_TG_CONFIG)) {}
    explicit Player(const TowerGeomGuardConfig &c) : cfg(c) {}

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
        double best = -1e30;
        string order = "WAIT";
        for (int i = 0; i < 17; i++) {
            double a = 6.283185307179586 * i / 16;
            Point delta{i == 16 ? 0 : 60 * cos(a), i == 16 ? 0 : 60 * sin(a)};
            Point p = q;
            auto creeps = k;
            double score = (i == 16 && repair) ? 100 : 0;
            for (int t = 0; t < max(depth, 1); t++) {
                if (c.substeps) {
                    p = step(p, {clamp(p.x + round(delta.x), 30., 1890.),
                                 clamp(p.y + round(delta.y), 30., 970.)}, 60);
                    chase(p, creeps, obstacles);
                } else p = project({p.x + delta.x, p.y + delta.y}, 30, sites);
                for (auto s : enemy)
                    if (dist(*s, p) < s->sub + 35) score -= 2000;
                for (auto s : towers)
                    score += 0.01 * c.cover * clamp(s->sub - dist(*s, p), -200., 140.);
                score -= c.wall * max(0., 120 - min({p.x, 1920 - p.x, p.y, 1000 - p.y}));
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
                    if (d < 55) score -= 800. / (t + 1);
                    score -= max(0., 175 - d) * 0.45;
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
            if (score > best) {
                best = score;
                order = i == 16 ? (repair ? build(*repair, 1) : "WAIT")
                                : moveTo({q.x + delta.x, q.y + delta.y});
            }
        }
        return order;
    }

    // Denial mode 3 constants ("deny_bars_priority_r5").
    static double denyBuffer() { return 60.0; }
    static double denyKnightPathMargin() { return 220.0; }
    static double denyKnightTargetMargin() { return 260.0; }
    static int denyMaxTurns() { return 5; }
    static int denyMaxReturnTurns() { return 4; }

    static bool pointSafe(Point p, const Sites &enemyTowers, double buffer) {
        for (auto h : enemyTowers) {
            double rad = max(0.0, double(h->sub)) + buffer;
            if (d2(p, *h) < rad * rad) return false;
        }
        return true;
    }
    static bool segmentSafe(Point a, Point b, const Sites &enemyTowers, double buffer) {
        double d = dist(a, b);
        int n = max(1, int(ceil(d / 40.0)));
        for (int i = 0; i <= n; ++i) {
            double t = double(i) / n;
            Point p{a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t};
            if (!pointSafe(p, enemyTowers, buffer)) return false;
        }
        return true;
    }
    static bool knightSafe(Point p, const vector<Unit> &enemyKnights, double margin) {
        for (auto &u : enemyKnights)
            if (d2(p, u) < margin * margin) return false;
        return true;
    }
    static bool segmentKnightSafe(Point a, Point b,
                                  const vector<Unit> &enemyKnights, double margin) {
        double d = dist(a, b);
        int n = max(1, int(ceil(d / 80.0)));
        for (int i = 0; i <= n; ++i) {
            double t = double(i) / n;
            Point p{a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t};
            if (!knightSafe(p, enemyKnights, margin)) return false;
        }
        return true;
    }
    bool denialSiteSafe(const Site &s, Point q, const Sites &enemyTowers,
                        const Sites &friendlyTowers, const vector<Unit> &enemyKnights,
                        int &outTurns, double &outBuffer) const {
        if (s.side != 1) return false;
        bool isMine = s.kind == 0;
        bool isBar = s.kind == 2 && s.sub == 0;
        if (!isMine && !isBar) return false;
        double buffer = denyBuffer();
        double kpath = denyKnightPathMargin();
        double ktarget = denyKnightTargetMargin();
        double d = dist(q, s);
        double touchDist = double(s.r) + 30.0 + 5.0;
        double travel = max(0.0, d - touchDist);
        int turns = max(1, int(ceil((travel - 1e-9) / 60.0)));
        if (turns > denyMaxTurns()) return false;
        Point center{s.x, s.y};
        Point touchPoint = q;
        if (d > touchDist) {
            double f = (d - (double(s.r) + 30.0)) / d;
            touchPoint = {q.x + (s.x - q.x) * f, q.y + (s.y - q.y) * f};
        }
        if (!pointSafe(center, enemyTowers, buffer)) return false;
        if (!pointSafe(touchPoint, enemyTowers, buffer)) return false;
        if (!segmentSafe(q, touchPoint, enemyTowers, buffer)) return false;
        if (!knightSafe(center, enemyKnights, ktarget)) return false;
        if (!segmentKnightSafe(q, touchPoint, enemyKnights, kpath)) return false;
        bool returnOk = false;
        for (auto ft : friendlyTowers) {
            double fd = dist(s, *ft);
            double cover = max(0.0, double(ft->sub));
            double coverDist = max(0.0, fd - cover);
            double approach = max(0.0, coverDist - (double(s.r) + 30.0));
            int rturns = max(1, int(ceil((approach - 1e-9) / 60.0)));
            if (rturns > denyMaxReturnTurns()) continue;
            Point coverPoint{ft->x, ft->y};
            if (fd > cover && fd > 1e-6) {
                double f = (fd - cover) / fd;
                coverPoint = {ft->x + (s.x - ft->x) * f, ft->y + (s.y - ft->y) * f};
            }
            if (!segmentSafe(center, coverPoint, enemyTowers, buffer)) continue;
            if (!segmentKnightSafe(center, coverPoint, enemyKnights, kpath)) continue;
            returnOk = true;
            break;
        }
        if (!returnOk) return false;
        outTurns = turns;
        outBuffer = buffer;
        return true;
    }
    const Site* selectDenyTarget(const vector<Site> &sites, Point q,
                                 const Sites &enemyTowers,
                                 const Sites &friendlyTowers,
                                 const vector<Unit> &enemyKnights,
                                 int prevTarget) const {
        const Site *best = nullptr;
        double bestScore = 1e18;
        for (auto &s : sites) {
            if (s.side != 1) continue;
            if (!(s.kind == 0 || (s.kind == 2 && s.sub == 0))) continue;
            int turns = 0;
            double buffer = 0.0;
            if (!denialSiteSafe(s, q, enemyTowers, friendlyTowers, enemyKnights,
                                turns, buffer)) continue;
            bool isMine = s.kind == 0;
            double score = turns * 100.0 + 0.05 * dist(q, s);
            if (!isMine) {
                score -= 170.0;
                if (s.value > 0 && s.value <= 2) score -= 170.0;
                else if (s.value == 0) score -= 60.0;
                else score -= 25.0;
            } else {
                if (s.value >= 3) score -= 130.0;
                else if (s.value >= 2) score -= 75.0;
                else if (s.value >= 1) score -= 25.0;
                if (s.gold >= 0 && s.gold <= 1) score += 80.0;
            }
            if (s.id == prevTarget) score -= 40.0;
            if (score < bestScore) { bestScore = score; best = &s; }
        }
        return best;
    }

    pair<string, string> play(const vector<Site>& sites, const vector<Unit>& units,
                              int gold, int touched, const Plan &c = Plan{}) {
        Unit q{}, enemy{};
        vector<Unit> threats;
        bool giantOut = false;
        for (auto u : units) {
            if (u.type == -1) (u.side ? enemy : q) = u;
            if (u.side && u.type == 0) threats.push_back(u);
            if (!u.side && u.type == 2) giantOut = true;
        }
        // Bounded denial state update / bookkeeping (mode 3 only).
        if (cfg.deny_mode == 3) {
            if (denyIssued && denyTarget >= 0) {
                const Site *found = nullptr;
                for (auto &s : sites) if (s.id == denyTarget) { found = &s; break; }
                bool gone = !found || found->side != 1 ||
                    (found->kind != 0 && !(found->kind == 2 && prevDenyKind == 2));
                if (gone) {
#ifdef CR010_TG_TELEMETRY
                    double dd = sqrt(d2(q, prevDenyPos));
                    if (dd <= double(prevDenyR) + 30.0 + 5.0 + 18.0) {
                        if (prevDenyKind == 1) ++telemetry.deny_mine_demolitions;
                        else if (prevDenyKind == 2) ++telemetry.deny_bar_demolitions;
                    }
#endif
                    denyTarget = -1;
#ifdef CR010_TG_TELEMETRY
                    denyTurns = 0;
#endif
                }
            }
#ifdef CR010_TG_TELEMETRY
            if (denyIssued && hpInit && lastHp > q.hp)
                telemetry.deny_hp_lost += lastHp - q.hp;
            hpInit = true;
            lastHp = q.hp;
#endif
            denyIssued = false;
        }
        if (turn == 0) { home = q; startHp = q.hp; }
        ++turn;
        // A meaningful deficit switches tactics for the rest of the game.
        // Keep the opening and all purchases on the release policy.
        comeback = (comeback && c.commit) || q.hp + c.deficit <= enemy.hp;
        stalled = dist(previous, q) < 5 ? stalled + 1 : 0;
        previous = q;
        Sites towers, hostile, ready;
        int income = 0, bars = 0, giants = 0, archers = 0, foeKnightBars = 0;
        const Site *here = nullptr;
        vector<int> mines;
        for (auto &s : sites) {
            if (s.id == touched) here = &s;
            if (s.cap > 0) cap[s.id] = s.cap;
            if (!s.gold) empty[s.id] = 1;
            if (s.kind == -1 && find(lastMines.begin(), lastMines.end(), s.id) != lastMines.end())
                avoid[s.id] = turn + 15;
            if (s.side == 1 && s.kind == 1) hostile.push_back(&s);
            if (s.side == 1 && s.kind == 2 && s.sub == 0) ++foeKnightBars;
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
        bool pressure = foeKnightBars > 0 || (!threats.empty() && nearest < 650);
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
        if (cfg.deny_mode == 3) {
            if (denyCooldown > 0) --denyCooldown;
            if (danger && denyTarget >= 0) {
                denyTarget = -1;
#ifdef CR010_TG_TELEMETRY
                denyTurns = 0;
                ++telemetry.deny_aborts;
#endif
                denyCooldown = 4;
            }
        }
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
            if (repair && nearest > 200 && repair->value < c.armor) return finish(build(*repair, 1));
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
        if (cfg.deny_mode == 3) {
            if (!danger && !towers.empty() && denyCooldown <= 0) {
                if (denyTarget >= 0) {
                    const Site *prev = nullptr;
                    for (auto &s : sites) if (s.id == denyTarget) { prev = &s; break; }
                    int turns = 0;
                    double buffer = 0.0;
                    bool ok = prev && denialSiteSafe(*prev, q, hostile, towers, threats,
                                                     turns, buffer);
                    if (!ok) {
                        if (prev && prev->side == 1) {
                            denyCooldown = 4;
#ifdef CR010_TG_TELEMETRY
                            ++telemetry.deny_aborts;
#endif
                        }
                        denyTarget = -1;
#ifdef CR010_TG_TELEMETRY
                        denyTurns = 0;
#endif
                    }
                }
                if (denyTarget < 0 && denyCooldown <= 0) {
                    const Site *pick = selectDenyTarget(sites, q, hostile, towers, threats, -1);
                    if (pick) {
                        denyTarget = pick->id;
#ifdef CR010_TG_TELEMETRY
                        denyTurns = 0;
                        ++telemetry.deny_excursions;
#endif
                    }
                }
                if (denyTarget >= 0) {
                    const Site *tgt = nullptr;
                    for (auto &s : sites) if (s.id == denyTarget) { tgt = &s; break; }
                    if (tgt) {
                        Point aim{tgt->x, tgt->y};
                        double buffer = denyBuffer();
                        if (stalled >= 2) {
                            Point alt = aim;
                            double bestD = 1e30;
                            bool found = false;
                            for (int i = 0; i < 16; i++) {
                                double a = 6.283185307179586 * i / 16;
                                Point z = project({q.x + 60 * cos(a), q.y + 60 * sin(a)},
                                                  30, sites);
                                if (dist(q, z) < 42) continue;
                                if (!pointSafe(z, hostile, buffer)) continue;
                                if (!knightSafe(z, threats, denyKnightPathMargin())) continue;
                                double d = dist(z, *tgt);
                                if (d < bestD) { bestD = d; alt = z; found = true; }
                            }
                            if (found) aim = alt;
                        }
                        prevDenyKind = (tgt->kind == 0) ? 1 : 2;
#ifdef CR010_TG_TELEMETRY
                        prevDenyPos = {tgt->x, tgt->y};
                        prevDenyR = tgt->r;
                        denyTurns++;
#endif
                        denyIssued = true;
#ifdef CR010_TG_TELEMETRY
                        ++telemetry.deny_excursion_turns;
#endif
                        return finish(moveTo(aim));
                    }
                    denyTarget = -1;
#ifdef CR010_TG_TELEMETRY
                    denyTurns = 0;
#endif
                }
            } else if (!danger && towers.empty() && denyTarget >= 0) {
                denyTarget = -1;
#ifdef CR010_TG_TELEMETRY
                denyTurns = 0;
#endif
            }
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
        // H3: lower the second-tower income gate under enemy Knight or
        // Knight-barracks pressure (gate 3 in configs 6 and 7).
        int baseSecondGate = max(5, c.first);
        int secondGate = baseSecondGate;
        if (cfg.h3_second_gate > 0 && cfg.h3_second_gate < baseSecondGate && pressure)
            secondGate = min(secondGate, cfg.h3_second_gate);
#ifdef CR010_TG_TELEMETRY
        if (count == 1 && pressure) ++telemetry.h3_pressure_count1_turns;
        if (count == 1 && pressure && secondGate < baseSecondGate &&
            income >= secondGate && income < baseSecondGate)
            ++telemetry.h3_gate_window_turns;
#endif
        // Build a mine before committing to a forward barracks. Stagger
        // tower investment so training can continue through the first raid.
        int want = 0;
        if (danger) want = 1;
        else if (!bars && (income >= opening || turn > 16) && (income || gold >= 80))
            want = 2;
        else if (!count && income >= c.first) want = 1;
        else if (count == 1) {
            if (income >= secondGate) {
                want = 1;
#ifdef CR010_TG_TELEMETRY
                if (secondGate < baseSecondGate) ++telemetry.h3_triggered_turns;
#endif
            }
        }
        else if (count >= 2 && count < c.towers && income >= c.expand) want = 1;
        else if (siege && !giants) want = 4;
        else if (c.archer && !archers && income >= 7) want = 3;
        else if (bars < 2 && income >= 9) want = 2;
        else if (income >= c.economy) want = 1;
        double best = 1e9;
        const Site *goal = nullptr;
        int kind = want;
#ifdef CR010_TG_TELEMETRY
        bool tgFiredThisTurn = false;
#endif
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
            // Track 3 tower_geom on neutral empty sites, with optional
            // low-HP guards for the cluster and edge/tight term groups.
            if (cfg.tower_geom && k == 1 && s.kind == -1 && s.side == -1) {
                bool clusterActive = cfg.cluster_terms;
                bool edgeActive = cfg.edge_tight_terms;
                if (cfg.guard == TowerGeomGuard::Start40) {
                    bool allow = !(turn <= 100 && startHp <= 40);
                    clusterActive = clusterActive && allow;
                    edgeActive = edgeActive && allow;
                } else if (cfg.guard == TowerGeomGuard::Curr40) {
                    bool allow = !(turn <= 100 && q.hp <= 40);
                    clusterActive = clusterActive && allow;
                    edgeActive = edgeActive && allow;
                } else if (cfg.guard == TowerGeomGuard::Curr45Split) {
                    clusterActive = clusterActive && !(turn <= 100 && q.hp <= 35);
                    edgeActive = edgeActive && !(turn <= 100 && q.hp <= 45);
                }
#ifdef CR010_TG_TELEMETRY
                bool siteFired = false;
#endif
                if (clusterActive) {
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
#ifdef CR010_TG_TELEMETRY
                        ++telemetry.tower_geom_cluster_firings;
                        siteFired = true;
#endif
                    }
                }
                if (edgeActive) {
                    double edge = min({s.x, 1920.0 - s.x, s.y, 1000.0 - s.y});
                    score += 1.2 * max(0.0, 220.0 - edge);
                    int tight = 0;
                    for (auto &o : sites)
                        if (&o != &s && dist(s, o) < 160.0) ++tight;
                    if (tight >= 2) score += 80.0 * (tight - 1);
#ifdef CR010_TG_TELEMETRY
                    ++telemetry.tower_geom_edge_firings;
                    siteFired = true;
#endif
                }
#ifdef CR010_TG_TELEMETRY
                if (siteFired) {
                    ++telemetry.tower_geom_site_firings;
                    tgFiredThisTurn = true;
                }
#endif
            }
            if (c.safe) for (auto h : towers)
                if (dist(s, *h) < h->sub) score -= c.safe;
            if (s.id == target && stalled <= 2) score -= 65;
            if (avoid[s.id] > turn && s.id == target && stalled > 2) score += 500;
            for (auto h : hostile) if (dist(s, *h) < h->sub + 80) score += 2000;
            if (score < best) { best = score; goal = &s; kind = k; }
        }
#ifdef CR010_TG_TELEMETRY
        if (tgFiredThisTurn) ++telemetry.tower_geom_firings;
#endif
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

#ifndef LOCAL_ARENA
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
