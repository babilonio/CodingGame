// CR-010 Wave 3 Siege Follow-Up (siege_v2) compact mechanism telemetry probe.
//
// Reads job lines on stdin:
//   <variant_index> <seed> <seat> <opponent> <profile>
// where variant_index is 0..7 (see variants.hpp), opponent is "empress"
// (panel ring Empress) or "empress_v3", and profile is "gold" or "converged".
// Writes one CSV row per game with:
//   * holds_triggered: exact turns the active-Giant ETA hold actually
//     suppressed an otherwise-legal Knight training order;
//   * burst_saves: exact turns the double-barracks burst save suppressed an
//     otherwise-legal Knight order;
//   * giant_purchases, knights (purchased batches), hits (contacts), batches;
//   * exact Giant tower strikes and Giant-Knight overlap/soak turns;
//   * actions_changed_vs_cr009 / trains_changed_vs_cr009: per-turn comparison
//     against the frozen CR-009 policy run on the identical observations;
//   * idle-with-cash turns, late-K purchases and hygiene flags.
//
// Strict C++17, fully offline. Uses only cr008/sim.hpp for the mechanics.
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "../../cr008/sim.hpp"

#define LOCAL_ARENA 1
#include "variants.hpp"
#undef LOCAL_ARENA

#include "../../cr009/panel.hpp"
#include "../empress_v3/empress_v3.hpp"

using namespace std;
using royale::Game;
using royale::Order;

struct PreStep {
    int gold[2]{};
    vector<int> kind, side, a, r;
};

PreStep snapshot_pre(const Game &g) {
    PreStep pre;
    pre.gold[0] = g.gold[0];
    pre.gold[1] = g.gold[1];
    for (const auto &s : g.sites) {
        pre.kind.push_back(s.kind);
        pre.side.push_back(s.side);
        pre.a.push_back(s.a);
        pre.r.push_back(s.r);
    }
    return pre;
}

// Exact strike accounting copied from the canonical Wave 3 arena (sim.hpp is
// frozen and exposes no direct Giant-strike event).
int count_giant_tower_hits(const PreStep &pre, const Game &g, int seat) {
    const int other = 1 - seat;
    const auto &foe = g.events[other];
    const int n = int(g.sites.size());
    vector<unsigned char> attack_tower(n, 0), surviving_enemy_tower(n, 0);
    vector<int> attack_start(n, 0);
    for (int i = 0; i < n; ++i) {
        if (i >= int(pre.kind.size())) break;
        const int id = g.sites[i].id;
        const bool pre_enemy = pre.kind[i] == 1 && pre.side[i] == other;
        const bool new_enemy =
            !pre_enemy && foe.build == 1 && !foe.repair && foe.site == id;
        if (pre_enemy || new_enemy) {
            attack_tower[i] = 1;
            int a0 = pre_enemy ? pre.a[i] : 200;
            if (pre_enemy && foe.repair && foe.site == id)
                a0 = min(800, a0 + 100);
            attack_start[i] = a0;
        }
        if (g.sites[i].kind == 1 && g.sites[i].side == other &&
            (pre_enemy || new_enemy))
            surviving_enemy_tower[i] = 1;
    }
    int total = 0;
    for (int i = 0; i < n; ++i) {
        if (!attack_tower[i] || !surviving_enemy_tower[i]) continue;
        const int before_decay = g.sites[i].a + 4;
        const int delta = attack_start[i] - before_decay;
        if (delta > 0 && delta % 80 == 0) total += delta / 80;
    }
    vector<int> survivor_targets(n, 0);
    for (const auto &u : g.creeps[seat]) {
        if (u.type != 2) continue;
        for (int i = 0; i < n; ++i) {
            if (!attack_tower[i]) continue;
            const auto &s = g.sites[i];
            const double rsum = double(u.r) + double(s.r) + 5.0;
            if (royale::d2(u, s) < rsum * rsum) {
                ++survivor_targets[i];
                break;
            }
        }
    }
    for (int i = 0; i < n; ++i) {
        if (!attack_tower[i] || surviving_enemy_tower[i]) continue;
        const int a0 = attack_start[i];
        const int kmin = a0 <= 4 ? 0 : (a0 - 4 + 79) / 80;
        total += max(kmin, survivor_targets[i]);
    }
    return total;
}

bool wants_soak(const Game &g, int seat) {
    const int other = 1 - seat;
    for (const auto &t : g.sites) {
        if (t.kind != 1 || t.side != other) continue;
        if (t.b <= 0) continue;
        const double range2 = double(t.b) * double(t.b);
        const royale::Unit *nearest = nullptr;
        double best = 1e30;
        for (const auto &u : g.creeps[seat]) {
            double dd = royale::d2(u, t);
            if (dd < best) {
                best = dd;
                nearest = &u;
            }
        }
        if (nearest && nearest->type == 2 && best < range2) return true;
    }
    return false;
}

bool wants_soak_overlap(const Game &g, int seat) {
    const int other = 1 - seat;
    for (const auto &t : g.sites) {
        if (t.kind != 1 || t.side != other) continue;
        if (t.b <= 0) continue;
        const double range2 = double(t.b) * double(t.b);
        const royale::Unit *nearest = nullptr;
        double best = 1e30;
        for (const auto &u : g.creeps[seat]) {
            double dd = royale::d2(u, t);
            if (dd < best) {
                best = dd;
                nearest = &u;
            }
        }
        if (!nearest || nearest->type != 2 || best >= range2) continue;
        for (const auto &u : g.creeps[seat])
            if (u.type == 0 && royale::d2(u, t) < range2) return true;
    }
    return false;
}

Order drive_ring_empress(const Game &g, int seat, ring::Opponent &opp) {
    return opp.play(g, seat, "empress");
}

struct EmpTraits {
    using View = cr010_v3::View;
    using Site = cr010_v3::Site;
    using Unit = cr010_v3::Unit;
};

Order drive_v3(const Game &g, int seat, cr010_v3::EmpressV3 &bot) {
    using Tr = EmpTraits;
    Tr::View v;
    v.turn = g.turn + 1;
    v.remaining = 250 - g.turn;
    v.gold = g.gold[seat];
    v.touched = g.touched(seat);
    v.seat = seat;
    g.observe(
        seat,
        [&](const royale::Site &s) {
            Tr::Site o;
            o.id = s.id;
            o.x = s.x;
            o.y = s.y;
            o.r = s.r;
            o.gold = s.gold;
            o.cap = s.cap;
            o.kind = s.kind;
            o.side = s.side;
            o.a = s.a;
            o.b = s.b;
            v.sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            Tr::Unit o;
            o.x = u.x;
            o.y = u.y;
            o.side = u.side;
            o.type = u.type;
            o.hp = u.hp;
            v.units.push_back(o);
        });
    auto dec = bot.play(v);
    return {dec.action, dec.train};
}

int count_train_requests(const string &train) {
    istringstream in(train);
    string token;
    if (!(in >> token) || token != "TRAIN") return 0;
    int count = 0;
    while (in >> token) ++count;
    return count;
}

royale::Profile select_profile(const string &profile) {
    if (profile == "gold") return royale::liveGold;
    if (profile == "converged") return royale::Profile{250, 25, 999};
    throw invalid_argument("unknown profile: " + profile);
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    cout << "variant,seed,seat,opponent,profile,turns,score,own_hp,enemy_hp,"
            "enemy_damage,knights,hits,giant_purchases,batches,gold,"
            "giant_tower_hits,overlap_turns,soak_turns,idle_cash_turns,late_k,"
            "holds_triggered,burst_saves,giant_active_turns,"
            "hold_eligible_turns,actions_changed_vs_cr009,"
            "trains_changed_vs_cr009,cand_warnings,cand_faults,opp_warnings,"
            "opp_faults\n";
    int variant, seat;
    long long seed;
    string opponent, profile;
    while (cin >> variant >> seed >> seat >> opponent >> profile) {
        if (variant < 0 || variant > 7) throw invalid_argument("bad variant");
        if (seat != 0 && seat != 1) throw invalid_argument("bad seat");
        if (opponent != "empress" && opponent != "empress_v3")
            throw invalid_argument("bad opponent: " + opponent);
        Game g(seed, select_profile(profile));
        siege_v2::Player bot(siege_v2::config_for(variant));
        s2base::Player mirror;
        ring::Opponent empress;
        cr010_v3::EmpressV3 v3;
        const int enemy_start_hp = g.q[1 - seat].hp;
        long long knights = 0, hits = 0, giants = 0, batches = 0, gold = 0;
        long long giant_hits = 0, overlap = 0, soak = 0, idle = 0, late_k = 0;
        long long late_requests = 0, cand_warn = 0, cand_fault = 0;
        long long opp_warn = 0, opp_fault = 0;
        long long actions_changed = 0, trains_changed = 0;
        while (!g.done()) {
            array<Order, 2> orders;
            vector<s2base::Site> sites;
            vector<s2base::Unit> units;
            g.observe(
                seat,
                [&](const royale::Site &s) {
                    sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap,
                                     s.kind, s.side, s.a, s.b});
                },
                [&](const royale::Unit &u) {
                    units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
                });
            auto cand = bot.play(sites, units, g.gold[seat], g.touched(seat));
            auto ref = mirror.play(sites, units, g.gold[seat], g.touched(seat));
            if (cand.first != ref.first || cand.second != ref.second)
                ++actions_changed;
            if (cand.second != ref.second) ++trains_changed;
            orders[seat] = {cand.first, cand.second};
            if (opponent == "empress")
                orders[1 - seat] =
                    drive_ring_empress(g, 1 - seat, empress);
            else
                orders[1 - seat] = drive_v3(g, 1 - seat, v3);
            const PreStep pre = snapshot_pre(g);
            const bool overlap_step = wants_soak_overlap(g, seat);
            const bool soak_step = wants_soak(g, seat);
            if (g.turn > 0 && g.turn - 1 >= 180)
                late_requests += count_train_requests(orders[seat].train);
            g.step(orders);
            const auto &own = g.events[seat];
            const auto &foe = g.events[1 - seat];
            knights += own.purchases[0];
            giants += own.purchases[2];
            hits += own.hits;
            batches += own.spawned;
            gold += own.paid;
            if (g.turn > 180) late_k += own.purchases[0];
            if (pre.gold[seat] >= royale::cost[0] && own.spent == 0) ++idle;
            cand_warn += int(own.warnings.size());
            opp_warn += int(foe.warnings.size());
            cand_fault |= g.fault[seat] ? 1 : 0;
            opp_fault |= g.fault[1 - seat] ? 1 : 0;
            giant_hits += count_giant_tower_hits(pre, g, seat);
            if (overlap_step) ++overlap;
            if (soak_step) ++soak;
            (void)late_requests;
        }
        const int own_hp = g.score(seat);
        const int enemy_hp = g.score(1 - seat);
        const double score =
            own_hp == enemy_hp ? 0.5 : (own_hp > enemy_hp ? 1.0 : 0.0);
        const int enemy_damage =
            enemy_hp < 0 ? 0 : max(0, enemy_start_hp - enemy_hp);
        cout << variant << ',' << seed << ',' << seat << ',' << opponent << ','
             << profile << ',' << g.turn << ',' << score << ',' << own_hp << ','
             << enemy_hp << ',' << enemy_damage << ',' << knights << ','
             << hits << ',' << giants << ',' << batches << ',' << gold << ','
             << giant_hits << ',' << overlap << ',' << soak << ',' << idle
             << ',' << late_k << ',' << bot.holdsTriggered << ','
             << bot.burstSaves << ',' << bot.giantActiveTurns << ','
             << bot.holdEligibleTurns << ',' << actions_changed << ','
             << trains_changed << ',' << cand_warn << ',' << cand_fault << ','
             << opp_warn << ',' << opp_fault << '\n';
    }
    return 0;
}
