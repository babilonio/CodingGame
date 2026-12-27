// CR-010 Wave 2 endgame evaluator (H5/H6 variants on CR-005 42109365).
//
// Input lines: mode seed seat opponent variant profile
//   mode: panel | h2h | opp
//   panel opponent: empress | rampart | grow | wall | blitz
//   h2h opponent: 42109365 | cr007 | cr008 | cr009
//   opp opponent: empress_fortress
// Output: one CSV row per game with both sides' relevant telemetry.
#include <bits/stdc++.h>

#include "variants.hpp"
#include "../../cr009/common.hpp"
#include "../../cr009/panel.hpp"
#define strategy nine
#include "../../cr009/candidate.cpp"
#undef strategy
#include "../../cr010_wave1/opponents/independent_opponents.hpp"

using namespace std;
using royale::Game;
using royale::Order;

struct NineDriver : nine::Player {
    using S = nine::Site;
    using U = nine::Unit;
};

static cr010_opp::Decision drive_independent(const Game &g, int p,
                                             cr010_opp::EmpressFortress &opp) {
    cr010_opp::View v;
    v.turn = g.turn + 1;
    v.remaining = 250 - g.turn;
    v.gold = g.gold[p];
    v.touched = g.touched(p);
    v.seat = p;
    g.observe(p,
        [&](const royale::Site &s) {
            cr010_opp::Site o;
            o.id = s.id; o.x = s.x; o.y = s.y; o.r = s.r;
            o.gold = s.gold; o.cap = s.cap; o.kind = s.kind; o.side = s.side;
            o.a = s.a; o.b = s.b;
            v.sites.push_back(o);
        },
        [&](const royale::Unit &u) {
            cr010_opp::Unit o;
            o.x = u.x; o.y = u.y; o.side = u.side; o.type = u.type; o.hp = u.hp;
            v.units.push_back(o);
        });
    return opp.play(v);
}

struct SideStats {
    int first = 0, first_tower = 0;
    int orders = 0, batches = 0, knights = 0, archers = 0, giants = 0;
    int hits = 0, gold = 0, warnings = 0, faults = 0;
    int late_orders = 0, late_k = 0, late_a = 0, late_g = 0;
    int late_gold = 0, late_hits = 0, late_turns = 0;
    int late_train_cmds = 0, late_mine = 0, late_tower = 0, late_bar = 0;
    int late_repairs = 0, peak_bars = 0, peak_towers = 0, peak_mines = 0;

    void record(const Game &g, int p, const Order &ord) {
        const auto &e = g.events[p];
        int bars = 0, towers = 0, mines = 0;
        for (const auto &s : g.sites) {
            if (s.side != p) continue;
            if (s.kind == 1) { ++towers; }
            else if (s.kind == 0) { ++mines; }
            else if (s.kind == 2 && !s.b) { ++bars; }
        }
        if (!first && e.bought) first = g.turn;
        if (!first_tower && towers) first_tower = g.turn;
        peak_bars = max(peak_bars, bars);
        peak_towers = max(peak_towers, towers);
        peak_mines = max(peak_mines, mines);
        orders += e.bought;
        batches += e.spawned;
        knights += e.purchases[0];
        archers += e.purchases[1];
        giants += e.purchases[2];
        hits += e.hits;
        gold += e.paid;
        warnings += int(e.warnings.size());
        if (g.turn > 180) {
            late_orders += e.bought;
            late_k += e.purchases[0];
            late_a += e.purchases[1];
            late_g += e.purchases[2];
            late_gold += e.paid;
            late_hits += e.hits;
            late_repairs += e.repair;
            ++late_turns;
            if (ord.train.find(' ') != string::npos) ++late_train_cmds;
            if (ord.action.rfind("BUILD ", 0) == 0) {
                if (ord.action.find(" MINE") != string::npos) ++late_mine;
                else if (ord.action.find(" TOWER") != string::npos) ++late_tower;
                else if (ord.action.find("BARRACKS-") != string::npos) ++late_bar;
            }
        }
    }
};

struct FinalCounts {
    int mines = 0, towers = 0, knight_bars = 0, giant_bars = 0;
};

static FinalCounts final_counts(const Game &g, int p) {
    FinalCounts f;
    for (const auto &s : g.sites) {
        if (s.side != p) continue;
        if (s.kind == 0) ++f.mines;
        else if (s.kind == 1) ++f.towers;
        else if (s.kind == 2) {
            if (s.b == 0) ++f.knight_bars;
            else if (s.b == 2) ++f.giant_bars;
        }
    }
    return f;
}

static void print_header() {
    cout << "mode,profile,seed,seat,opponent,variant,turns,our_hp,enemy_hp,score,"
            "early,late,hp_limit,hp_limit_win,"
            "first,first_tower,orders,batches,knights,archers,giants,hits,gold,warnings,faults,"
            "late_orders,late_k,late_a,late_g,late_gold,late_hits,late_turns,late_train_cmds,"
            "late_mine_builds,late_tower_builds,late_bar_builds,late_repairs,"
            "final_mines,final_towers,final_knight_bars,final_giant_bars,"
            "opp_warnings,opp_faults\n";
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    print_header();
    string mode, opp, variant, profile;
    long long seed;
    int seat;
    while (cin >> mode >> seed >> seat >> opp >> variant >> profile) {
        royale::Profile prof = profile == "gold" ? royale::liveGold : royale::Profile{250, 25, 999};
        Game g(seed, prof);
        endgame::Player bot(endgame::spec_for(variant));
        rankedDriver d005;
        sevenDriver d007;
        eightDriver d008;
        NineDriver d009;
        panel::Opponent old_panel;
        ring::Opponent ring_panel;
        cr010_opp::EmpressFortress empress;
        SideStats ours, theirs;
        while (!g.done()) {
            array<Order, 2> cmd;
            int p = seat;
            int q = 1 - seat;
            if (mode == "panel") {
                if (opp == "wall" || opp == "blitz") cmd[q] = old_panel.play(g, q, opp);
                else cmd[q] = ring_panel.play(g, q, opp);
                cmd[p] = drive(g, p, bot);
            } else if (mode == "h2h") {
                if (opp == "42109365") cmd[q] = drive(g, q, d005);
                else if (opp == "cr007") cmd[q] = drive(g, q, d007);
                else if (opp == "cr008") cmd[q] = drive(g, q, d008);
                else if (opp == "cr009") cmd[q] = drive(g, q, d009);
                else return 2;
                cmd[p] = drive(g, p, bot);
            } else if (mode == "opp") {
                if (opp != "empress_fortress") return 2;
                auto dec = drive_independent(g, q, empress);
                cmd[q] = {dec.action, dec.train};
                cmd[p] = drive(g, p, bot);
            } else {
                return 2;
            }
            g.step(cmd);
            ours.record(g, p, cmd[p]);
            theirs.record(g, q, cmd[q]);
        }
        ours.faults = g.fault[seat] ? 1 : 0;
        theirs.faults = g.fault[1 - seat] ? 1 : 0;
        FinalCounts fc = final_counts(g, seat);
        int our_hp = g.q[seat].hp;
        int enemy_hp = g.q[1 - seat].hp;
        double score = our_hp == enemy_hp ? 0.5 : (our_hp > enemy_hp ? 1.0 : 0.0);
        int early = our_hp == 0 && g.turn <= 100;
        int late = our_hp == 0 && g.turn > 100;
        int hp_limit = g.turn == 250 && our_hp > 0 && enemy_hp > 0;
        double hp_limit_win = hp_limit ? score : -1.0;
        cout << mode << ',' << profile << ',' << seed << ',' << seat << ',' << opp << ','
             << variant << ',' << g.turn << ',' << our_hp << ',' << enemy_hp << ',' << score
             << ',' << early << ',' << late << ',' << hp_limit << ',' << hp_limit_win;
        auto dump = [&](const SideStats &s) {
            cout << ',' << s.first << ',' << s.first_tower << ',' << s.orders << ','
                 << s.batches << ',' << s.knights << ',' << s.archers << ',' << s.giants << ','
                 << s.hits << ',' << s.gold << ',' << s.warnings << ',' << s.faults << ','
                 << s.late_orders << ',' << s.late_k << ',' << s.late_a << ',' << s.late_g
                 << ',' << s.late_gold << ',' << s.late_hits << ',' << s.late_turns << ','
                 << s.late_train_cmds << ',' << s.late_mine << ',' << s.late_tower << ','
                 << s.late_bar << ',' << s.late_repairs;
        };
        dump(ours);
        cout << ',' << fc.mines << ',' << fc.towers << ',' << fc.knight_bars << ','
             << fc.giant_bars << ',' << theirs.warnings << ',' << theirs.faults;
        cout << '\n';
    }
    return 0;
}
