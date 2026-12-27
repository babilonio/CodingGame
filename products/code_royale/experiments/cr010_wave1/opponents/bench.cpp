// Offline benchmark harness for CR-010 Wave 1 independent opponents.
//
// Input lines:  seed seat our_opponent reference_opponent profile
// Output: one CSV row per game.  The new opponent always occupies `seat`;
// the reference bot occupies 1-seat.  Only royale::liveGold (250 turns,
// 25 Knight HP, one birth sweep) is used for the reported Gold panel.
#include <bits/stdc++.h>
#include "../../cr008/sim.hpp"

#define LOCAL_ARENA 1
#define strategy ref005
#include "../../../releases/42109365.cpp"
#undef strategy
#define strategy ref006
#include "../../cr006/candidate.cpp"
#undef strategy
#define strategy ref007
#include "../../cr007/candidate.cpp"
#undef strategy
#define strategy ref008
#include "../../cr008/candidate.cpp"
#undef strategy
#define strategy ref009
#include "../../cr009/candidate.cpp"
#undef strategy
#undef LOCAL_ARENA

#include "independent_opponents.hpp"

using namespace std;
using royale::Game;
using royale::Order;

struct D005 : ref005::Player { using S = ref005::Site; using U = ref005::Unit; };
struct D006 : ref006::Player { using S = ref006::Site; using U = ref006::Unit; };
struct D007 : ref007::Player { using S = ref007::Site; using U = ref007::Unit; };
struct D008 : ref008::Player { using S = ref008::Site; using U = ref008::Unit; };
struct D009 : ref009::Player { using S = ref009::Site; using U = ref009::Unit; };

template <class P>
Order drive_ref(const Game& g, int p, P& player) {
    vector<typename P::S> sites;
    vector<typename P::U> units;
    g.observe(p,
        [&](auto s) {
            sites.push_back({{s.x, s.y}, s.id, s.r, s.gold, s.cap, s.kind,
                              s.side, s.a, s.b});
        },
        [&](auto u) {
            units.push_back({{u.x, u.y}, u.side, u.type, u.hp});
        });
    auto [action, train] = player.play(sites, units, g.gold[p], g.touched(p));
    return {action, train};
}

template <class Opp>
cr010_opp::Decision drive_new(const Game& g, int p, Opp& opp) {
    cr010_opp::View v;
    v.turn = g.turn + 1;
    v.remaining = 250 - g.turn;
    v.gold = g.gold[p];
    v.touched = g.touched(p);
    v.seat = p;
    g.observe(p,
        [&](const royale::Site& s) {
            cr010_opp::Site o;
            o.id = s.id; o.x = s.x; o.y = s.y; o.r = s.r;
            o.gold = s.gold; o.cap = s.cap; o.kind = s.kind; o.side = s.side;
            o.a = s.a; o.b = s.b;
            v.sites.push_back(o);
        },
        [&](const royale::Unit& u) {
            cr010_opp::Unit o;
            o.x = u.x; o.y = u.y; o.side = u.side; o.type = u.type; o.hp = u.hp;
            v.units.push_back(o);
        });
    return opp.play(v);
}

struct SideStats {
    int first = 0, first_tower = 0;
    int orders = 0, batches = 0;
    int knights = 0, archers = 0, giants = 0;
    int hits = 0, gold = 0, warnings = 0, faults = 0;
    int late = 0, late_k = 0, late_a = 0, late_g = 0;
    int late_gold = 0, late_hits = 0, late_zero = 0;
    int late_repairs = 0, late_ready = 0, late_no_bar = 0;
    int peak_bars = 0, peak_towers = 0, peak_mines = 0, heavy = 0;
    int travel = 0, repairs = 0, denied = 0, demolished = 0, exhausted = 0;

    void record(const Game& g, int p) {
        const auto& e = g.events[p];
        int bars = 0, towers = 0, mines = 0, ready = 0;
        for (const auto& s : g.sites) {
            if (s.side != p) continue;
            if (s.kind == 1) {
                ++towers;
                if (s.a >= 600) ++heavy;
            } else if (s.kind == 0) {
                ++mines;
            } else if (s.kind == 2 && !s.b) {
                ++bars;
                if (!s.a) ++ready;
            }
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
        travel += e.travel;
        repairs += e.repair;
        denied += e.denied;
        demolished += e.demolished;
        exhausted += e.exhausted;
        if (g.turn > 180) {
            late += e.bought;
            late_k += e.purchases[0];
            late_a += e.purchases[1];
            late_g += e.purchases[2];
            late_gold += e.paid;
            late_hits += e.hits;
            late_zero += !e.paid;
            late_repairs += e.repair;
            late_no_bar += !bars;
            late_ready += ready && g.gold[p] >= 80 && !e.bought;
        }
    }
};

static void dump_stats(const SideStats& s, const string& prefix) {
    const char* keys[] = {
        "first", "first_tower", "orders", "batches", "knights", "archers",
        "giants", "hits", "gold", "warnings", "faults", "late", "late_k",
        "late_a", "late_g", "late_gold", "late_hits", "late_zero", "late_repairs",
        "late_ready", "late_no_bar", "peak_bars", "peak_towers", "peak_mines",
        "heavy", "travel", "repairs", "denied", "demolished", "exhausted"
    };
    std::vector<int> vals = {
        s.first, s.first_tower, s.orders, s.batches, s.knights, s.archers,
        s.giants, s.hits, s.gold, s.warnings, s.faults, s.late, s.late_k,
        s.late_a, s.late_g, s.late_gold, s.late_hits, s.late_zero, s.late_repairs,
        s.late_ready, s.late_no_bar, s.peak_bars, s.peak_towers, s.peak_mines,
        s.heavy, s.travel, s.repairs, s.denied, s.demolished, s.exhausted
    };
    (void)prefix; (void)keys;
    for (size_t i = 0; i < vals.size(); ++i) cout << ',' << vals[i];
}

static void print_header() {
    cout << "seed,seat,our,ref,profile,turns,our_hp,ref_hp,score,our_dead_early,"
            "our_dead_late,ref_dead_early,ref_dead_late";
    SideStats z;
    // Header names only, using the same key order as dump_stats.
    const char* keys[] = {
        "first", "first_tower", "orders", "batches", "knights", "archers",
        "giants", "hits", "gold", "warnings", "faults", "late", "late_k",
        "late_a", "late_g", "late_gold", "late_hits", "late_zero", "late_repairs",
        "late_ready", "late_no_bar", "peak_bars", "peak_towers", "peak_mines",
        "heavy", "travel", "repairs", "denied", "demolished", "exhausted"
    };
    for (const char* prefix : {"o", "r"}) {
        for (const char* key : keys) {
            cout << ',' << prefix << '_' << key;
        }
    }
    (void)z;
    cout << '\n';
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    print_header();
    long long seed;
    int seat;
    string our_name, ref_name, profile;
    while (cin >> seed >> seat >> our_name >> ref_name >> profile) {
        Game g(seed, royale::liveGold);
        cr010_opp::EmpressFortress empress;
        cr010_opp::GoldTempo tempo;
        cr010_opp::GoldDenialMixed denial;
        cr010_opp::GoldAdaptiveMacro adaptive;
        D005 d005;
        D006 d006;
        D007 d007;
        D008 d008;
        D009 d009;
        SideStats our_stats, ref_stats;
        while (!g.done()) {
            array<Order, 2> cmd;
            cr010_opp::Decision dec;
            if (our_name == "empress_fortress") dec = drive_new(g, seat, empress);
            else if (our_name == "gold_tempo") dec = drive_new(g, seat, tempo);
            else if (our_name == "gold_denial_mixed") dec = drive_new(g, seat, denial);
            else if (our_name == "gold_adaptive_macro") dec = drive_new(g, seat, adaptive);
            else return 2;
            cmd[seat] = {dec.action, dec.train};

            int rp = 1 - seat;
            if (ref_name == "42109365") cmd[rp] = drive_ref(g, rp, d005);
            else if (ref_name == "cr006") cmd[rp] = drive_ref(g, rp, d006);
            else if (ref_name == "cr007") cmd[rp] = drive_ref(g, rp, d007);
            else if (ref_name == "cr008") cmd[rp] = drive_ref(g, rp, d008);
            else if (ref_name == "cr009") cmd[rp] = drive_ref(g, rp, d009);
            else return 2;
            g.step(cmd);
            our_stats.record(g, seat);
            ref_stats.record(g, rp);
        }
        our_stats.faults = g.fault[seat] ? 1 : 0;
        ref_stats.faults = g.fault[1 - seat] ? 1 : 0;
        int our_hp = g.q[seat].hp;
        int ref_hp = g.q[1 - seat].hp;
        double score = our_hp == ref_hp ? 0.5 : (our_hp > ref_hp ? 1.0 : 0.0);
        cout << seed << ',' << seat << ',' << our_name << ',' << ref_name << ','
             << profile << ',' << g.turn << ',' << our_hp << ',' << ref_hp << ','
             << score << ',' << (our_hp == 0 && g.turn <= 100)
             << ',' << (our_hp == 0 && g.turn > 100)
             << ',' << (ref_hp == 0 && g.turn <= 100)
             << ',' << (ref_hp == 0 && g.turn > 100);
        dump_stats(our_stats, "o");
        dump_stats(ref_stats, "r");
        cout << '\n';
    }
    return 0;
}
