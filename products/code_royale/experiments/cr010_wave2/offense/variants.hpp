// CR-010 Wave 2 offense variants: H1 (second Knight barracks floor) and
// H2 (Giant siege trigger against stacked tower walls) on top of CR-005
// (products/code_royale/releases/42109365.cpp).
//
// Only the two mechanism knobs are parameterized; every other branch and
// constant is copied verbatim from release 42109365 so each variant is a
// surgical single-mechanism edit. `baseline` is evaluated with the untouched
// release Player directly in eval.cpp.
#pragma once
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#ifndef CR010_W2_CR005_LOADED
#define CR010_W2_CR005_LOADED
#ifndef LOCAL_ARENA
#define CR010_W2_TEMP_LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#define strategy cr005
#include "../../../releases/42109365.cpp"
#undef strategy
#ifdef CR010_W2_TEMP_LOCAL_ARENA
#undef LOCAL_ARENA
#undef CR010_W2_TEMP_LOCAL_ARENA
#endif
#endif

namespace w2 {
using namespace std;
using cr005::Plan;
using cr005::Point;
using cr005::Site;
using cr005::Sites;
using cr005::Unit;
using cr005::build;
using cr005::moveTo;

struct Config {
    Plan plan{};
    // H1: second Knight barracks floor / income gate.
    int bar2Income = 9;          // release 42109365 hardcodes income>=9
    int bar2MinTurn = 0;
    bool bar2BeforeTower = false; // request 2nd barracks before 3rd tower once count>=2
    int syncMinCash = 0;          // 0 = release behavior; >0 = sync only when cash>=value
    // H2: Giant siege trigger against stacked tower walls.
    int giantIncome = 6;
    bool giantBeforeTower = false; // build Giant barracks before 3rd tower when hostile>=threshold
    int giantBeforeTowerHostile = 3;
};

// Identical to cr005::Player except for the H1/H2 knobs in Config.
// Cr005::Player members are inherited so all state and evasion code are shared.
struct Player : cr005::Player {
    Config cfg{};
    explicit Player(const Config &config = Config{}) : cfg(config) {}

    pair<string, string> play(const vector<Site> &sites, const vector<Unit> &units,
                              int gold, int touched) {
        const Plan &c = cfg.plan;
        Unit q{}, enemy{};
        vector<Unit> threats;
        bool giantOut = false;
        for (auto u : units) {
            if (u.type == -1) (u.side ? enemy : q) = u;
            if (u.side && u.type == 0) threats.push_back(u);
            if (!u.side && u.type == 2) giantOut = true;
        }
        if (turn == 0) home = q;
        ++turn;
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
        bool siege = int(hostile.size()) >= c.giant && income >= cfg.giantIncome && turn < 214;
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
                cash < 160 && cash == gold && income >= 6 && turn < 220 &&
                (!cfg.syncMinCash || cash >= cfg.syncMinCash)) break;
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
            const Site *repair = here && !here->side && here->kind == 1 && here->value < 700 ? here : nullptr;
            if (repair && nearest > 200 && repair->value < c.armor) return finish(build(*repair, 1));
            return finish(evade(q, sites, towers, hostile, threats, c.depth, repair, c));
        }
        if (!danger && here && !here->side) {
            if (!here->kind && here->value < here->cap && here->gold > 0)
                return finish(build(*here, 0));
            if (here->kind == 1 && here->value < c.armor && (bars || gold < 80))
                return finish(build(*here, 1));
        }
        int count = int(towers.size());
        int opening = c.opening;
        bool scouted = any_of(sites.begin(), sites.end(), [](auto &s) { return s.cap > 0; });
        if (!towers.empty() || none_of(sites.begin(), sites.end(), [](auto &s) {
                return s.kind == -1 && s.gold > 0;
            })) opening = 0;
        if (c.start && (!here || here->kind != -1 || turn != 1 || here->cap < c.start)) opening = 0;
        int want = 0;
        if (danger) want = 1;
        else if (!bars && (income >= opening || turn > 16) && (income || gold >= 80)) want = 2;
        else if (!count && income >= c.first) want = 1;
        else if (count == 1 && income >= max(5, c.first)) want = 1;
        else if (cfg.bar2BeforeTower && count >= 2 && bars < 2 &&
                 income >= cfg.bar2Income && turn >= cfg.bar2MinTurn) want = 2;
        else if (cfg.giantBeforeTower && siege && !giants &&
                 int(hostile.size()) >= cfg.giantBeforeTowerHostile) want = 4;
        else if (count >= 2 && count < c.towers && income >= c.expand) want = 1;
        else if (siege && !giants) want = 4;
        else if (c.archer && !archers && income >= 7) want = 3;
        else if (bars < 2 && income >= cfg.bar2Income && turn >= cfg.bar2MinTurn) want = 2;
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

inline Config config_for(const string &name) {
    Config cfg;
    if (name == "h1_gate6") {
        cfg.bar2Income = 6;
    } else if (name == "h1_gate6_pre3") {
        cfg.bar2Income = 6;
        cfg.bar2BeforeTower = true;
    } else if (name == "h1_gate6_nosync") {
        cfg.bar2Income = 6;
        cfg.plan.sync = 0;
    } else if (name == "h1_gate6_sync120") {
        cfg.bar2Income = 6;
        cfg.syncMinCash = 120;
    } else if (name == "h2_g2") {
        cfg.plan.giant = 2;
    } else if (name == "h2_g2_inc4") {
        cfg.plan.giant = 2;
        cfg.giantIncome = 4;
    } else if (name == "h2_g2_pre3") {
        cfg.plan.giant = 2;
        cfg.giantBeforeTower = true;
        cfg.giantBeforeTowerHostile = 3;
    } else if (name == "h2_g2_save2") {
        cfg.plan.giant = 2;
        cfg.plan.save = 2;
    } else if (name == "combo_gate6_g2") {
        cfg.bar2Income = 6;
        cfg.plan.giant = 2;
    } else if (name == "combo_gate6_g2inc4") {
        cfg.bar2Income = 6;
        cfg.plan.giant = 2;
        cfg.giantIncome = 4;
    } else if (name == "combo_nosync_g2pre3") {
        cfg.bar2Income = 6;
        cfg.plan.sync = 0;
        cfg.plan.giant = 2;
        cfg.giantBeforeTower = true;
        cfg.giantBeforeTowerHostile = 3;
    } else {
        throw invalid_argument("unknown variant: " + name);
    }
    return cfg;
}

inline const vector<string> &variant_names() {
    static const vector<string> names = {
        "baseline",
        "h1_gate6",
        "h1_gate6_pre3",
        "h1_gate6_nosync",
        "h1_gate6_sync120",
        "h2_g2",
        "h2_g2_inc4",
        "h2_g2_pre3",
        "h2_g2_save2",
        "combo_gate6_g2",
        "combo_gate6_g2inc4",
        "combo_nosync_g2pre3",
    };
    return names;
}
}  // namespace w2
