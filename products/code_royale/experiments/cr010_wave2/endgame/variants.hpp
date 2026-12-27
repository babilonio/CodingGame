// CR-010 Wave 2 endgame H5/H6 variants on top of release 42109365 (CR-005).
//
// The release is compiled into its own namespace so that the baseline variant
// (all mechanism flags off) follows the exact same code path as 42109365.cpp.
// Only the two forked regions are touched:
//   H5: conditional tower repair/growth cap and optional 4th-tower stop.
//   H6: HP-deficit / late-clock mine construction and upgrade cutoff.
#pragma once

#include <algorithm>
#include <cmath>
#include <map>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#ifndef LOCAL_ARENA
#define LOCAL_ARENA
#endif
#define strategy base005
#include "../../../releases/42109365.cpp"
#undef strategy

namespace endgame {
using namespace base005;

struct Mech {
    // H5 (0 disables): armor cap for standing/remote tower repair when gated.
    int h5_armor = 0;
    bool h5_prod_gate = false;   // !danger && towers>=3 && (bars<2 || (siege && !giants))
    bool h5_trail_gate = false;  // !danger && towers>=3 && turn>=150 && own_hp < enemy_hp
    bool h5_stop4 = false;       // stop 4th+ tower construction and redirect when trailing T150+

    // H6 (0 disables): mine cutoff from h6_turn while own_hp <= enemy_hp.
    int h6_turn = 0;
    bool h6_hple = true;
    bool h6_clock205 = false;    // unconditional cutoff from T205 (new mine <80 gold payback)
    bool h6_suppress_new = false;
    bool h6_suppress_upgrade = false;
};

struct Spec {
    const char *name;
    Mech mech;
};

struct Player : base005::Player {
    using S = base005::Site;
    using U = base005::Unit;

    Mech m;
    explicit Player(Mech mech = Mech{}) : m(mech) {}

    pair<string,string> play(const vector<Site>& sites, const vector<Unit>& units,
                             int gold, int touched, const Plan &c = Plan{}) {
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

        // CR-010 Wave 2 mechanisms (inactive for baseline).
        bool trailing = turn >= 150 && q.hp < enemy.hp;
        bool h5Gate = false;
        if (m.h5_armor > 0 && !danger && int(towers.size()) >= 3) {
            if (m.h5_prod_gate && (bars < 2 || (siege && !giants))) h5Gate = true;
            if (m.h5_trail_gate && trailing) h5Gate = true;
        }
        int armorCap = h5Gate ? min(c.armor, m.h5_armor) : c.armor;
        int remoteTowerCap = h5Gate ? m.h5_armor : 650;
        bool stopTowerGrowth = m.h5_stop4 && trailing && int(towers.size()) >= 3;
        bool h6Trail = m.h6_turn > 0 && turn >= m.h6_turn && (!m.h6_hple || q.hp <= enemy.hp);
        bool h6Cut = h6Trail || (m.h6_clock205 && turn >= 205);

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
            if (!here->kind && here->value < here->cap && here->gold > 0) {
                if (!(h6Cut && m.h6_suppress_upgrade)) return finish(build(*here, 0));
            }
            if (here->kind == 1 && here->value < armorCap && (bars || gold < 80))
                return finish(build(*here, 1));
        }
        int count = int(towers.size());
        int opening = c.opening;
        bool scouted = any_of(sites.begin(), sites.end(), [](auto &s) { return s.cap > 0; });
        if (!towers.empty() || none_of(sites.begin(), sites.end(), [](auto &s) {
                return s.kind == -1 && s.gold > 0;
            })) opening = 0;
        if (c.start && (!here || here->kind != -1 || turn != 1 || here->cap < c.start)) opening = 0;
        // Build a mine before committing to a forward barracks. Stagger
        // tower investment so training can continue through the first raid.
        int want = 0;
        if (danger) want = 1;
        else if (!bars && (income >= opening || turn > 16) && (income || gold >= 80)) want = 2;
        else if (!count && income >= c.first) want = 1;
        else if (count == 1 && income >= max(5, c.first)) want = 1;
        else if (count >= 2 && count < c.towers && income >= c.expand) want = 1;
        else if (siege && !giants) want = 4;
        else if (c.archer && !archers && income >= 7) want = 3;
        else if (bars < 2 && income >= 9) want = 2;
        else if (income >= c.economy) {
            if (!stopTowerGrowth) want = 1;
            else if (bars < 2) want = 2;
            else if (siege && !giants) want = 4;
            else want = 2; // forward barracks/offense instead of a 4th+ tower
        }
        if (want == 0 && h6Cut && m.h6_suppress_new) {
            if (bars < 2) want = 2;
            else if (siege && !giants) want = 4;
            else want = 1; // forward defensive tower / maintenance instead of a new mine
        }
        double best = 1e9;
        const Site *goal = nullptr;
        int kind = want;
        for (auto &s : sites) {
            double travel = dist(q, s) - s.r - 30;
            int k = want;
            double score = travel + 0.14 * dist(s, home);
            if (s.kind == 1 && !s.side) {
                if (s.value >= remoteTowerCap || (!bars && gold >= 80 && !danger)) continue;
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

inline vector<Spec> all_specs() {
    vector<Spec> v;
    v.push_back({"baseline", Mech{}});

    // H5 single-mechanism variants.
    {
        Mech m;
        m.h5_armor = 400;
        m.h5_prod_gate = true;
        v.push_back({"h5_prod400", m});
    }
    {
        Mech m;
        m.h5_armor = 480;
        m.h5_prod_gate = true;
        v.push_back({"h5_prod480", m});
    }
    {
        Mech m;
        m.h5_armor = 400;
        m.h5_trail_gate = true;
        m.h5_stop4 = true;
        v.push_back({"h5_trail400stop", m});
    }
    {
        Mech m;
        m.h5_armor = 400;
        m.h5_prod_gate = true;
        m.h5_trail_gate = true;
        m.h5_stop4 = true;
        v.push_back({"h5_cond400stop", m});
    }

    // H6 single-mechanism variants.
    {
        Mech m;
        m.h6_turn = 180;
        m.h6_suppress_new = true;
        v.push_back({"h6_180_newonly", m});
    }
    {
        Mech m;
        m.h6_turn = 180;
        m.h6_suppress_new = true;
        m.h6_suppress_upgrade = true;
        v.push_back({"h6_180_both", m});
    }
    {
        Mech m;
        m.h6_turn = 165;
        m.h6_suppress_new = true;
        m.h6_suppress_upgrade = true;
        v.push_back({"h6_165_both", m});
    }
    {
        Mech m;
        m.h6_turn = 195;
        m.h6_clock205 = true;
        m.h6_suppress_new = true;
        m.h6_suppress_upgrade = true;
        v.push_back({"h6_195_clock205", m});
    }

    // Combined variants: strongest non-regressing H5 (h5_trail400stop) paired
    // with the H6 mechanisms that did least damage to panel outcomes.
    {
        Mech m;
        m.h5_armor = 400;
        m.h5_trail_gate = true;
        m.h5_stop4 = true;
        m.h6_turn = 195;
        m.h6_clock205 = true;
        m.h6_suppress_new = true;
        m.h6_suppress_upgrade = true;
        v.push_back({"combo_trail400_h6_195clock", m});
    }
    {
        Mech m;
        m.h5_armor = 400;
        m.h5_trail_gate = true;
        m.h5_stop4 = true;
        m.h6_turn = 180;
        m.h6_suppress_new = true;
        m.h6_suppress_upgrade = true;
        v.push_back({"combo_trail400_h6_180both", m});
    }
    {
        Mech m;
        m.h5_armor = 400;
        m.h5_trail_gate = true;
        m.h5_stop4 = true;
        m.h6_turn = 180;
        m.h6_suppress_new = true;
        v.push_back({"combo_trail400_h6_180new", m});
    }

    return v;
}

inline Mech spec_for(const string &name) {
    for (const auto &s : all_specs())
        if (name == s.name) return s.mech;
    throw invalid_argument("unknown variant: " + name);
}

} // namespace endgame
