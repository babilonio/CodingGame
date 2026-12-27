// CR-010 Wave 2 defense evaluation harness.
//
// Input:  seed seat variant opponent profile
//   panel opponents: empress rampart grow wall blitz (profiles gold|converged)
//   direct references: cr005 cr007 cr008 cr009 (profile gold)
//   independent opponent: empress_fortress (profile gold)
// Output: one CSV row per game on stdout.
#include <bits/stdc++.h>
#include "../../cr008/sim.hpp"

#define LOCAL_ARENA 1
#define strategy base005
#include "../../../releases/42109365.cpp"
#undef strategy
#define strategy base007
#include "../../cr007/candidate.cpp"
#undef strategy
#define strategy base008
#include "../../cr008/candidate.cpp"
#undef strategy
#define strategy base009
#include "../../cr009/candidate.cpp"
#undef strategy

#include "../../cr009/panel.hpp"
#include "../../cr010_wave1/opponents/independent_opponents.hpp"
#include "variants.hpp"

using namespace std;
using royale::Game;
using royale::Order;

struct D005 : base005::Player { using S=base005::Site; using U=base005::Unit; };
struct D007 : base007::Player { using S=base007::Site; using U=base007::Unit; };
struct D008 : base008::Player { using S=base008::Site; using U=base008::Unit; };
struct D009 : base009::Player { using S=base009::Site; using U=base009::Unit; };

template<class P>
Order drive_ref(const Game& g,int p,P& player) {
    vector<typename P::S> sites;
    vector<typename P::U> units;
    g.observe(p,
        [&](const auto& s) {
            sites.push_back({{s.x,s.y},s.id,s.r,s.gold,s.cap,s.kind,s.side,s.a,s.b});
        },
        [&](const auto& u) {
            units.push_back({{u.x,u.y},u.side,u.type,u.hp});
        });
    auto [action,train]=player.play(sites,units,g.gold[p],g.touched(p));
    return {action,train};
}

Order drive_def(const Game& g,int p,defense::Player& player) {
    vector<defense::Site> sites;
    vector<defense::Unit> units;
    g.observe(p,
        [&](const auto& s) {
            sites.push_back({{s.x,s.y},s.id,s.r,s.gold,s.cap,s.kind,s.side,s.a,s.b});
        },
        [&](const auto& u) {
            units.push_back({{u.x,u.y},u.side,u.type,u.hp});
        });
    auto [action,train]=player.play(sites,units,g.gold[p],g.touched(p));
    return {action,train};
}

cr010_opp::Decision drive_empress(const Game& g,int p,cr010_opp::EmpressFortress& opp) {
    cr010_opp::View v;
    v.turn=g.turn+1;
    v.remaining=250-g.turn;
    v.gold=g.gold[p];
    v.touched=g.touched(p);
    v.seat=p;
    g.observe(p,
        [&](const royale::Site& s) {
            cr010_opp::Site o;
            o.id=s.id; o.x=s.x; o.y=s.y; o.r=s.r;
            o.gold=s.gold; o.cap=s.cap; o.kind=s.kind; o.side=s.side;
            o.a=s.a; o.b=s.b;
            v.sites.push_back(o);
        },
        [&](const royale::Unit& u) {
            cr010_opp::Unit o;
            o.x=u.x; o.y=u.y; o.side=u.side; o.type=u.type; o.hp=u.hp;
            v.units.push_back(o);
        });
    return opp.play(v);
}

int count_train_requests(const string& train) {
    istringstream in(train);
    string token;
    if (!(in>>token) || token!="TRAIN") return 0;
    int count=0;
    while (in>>token) ++count;
    return count;
}

struct Result {
    string variant,mode,profile,opponent;
    long long seed=0;
    int seat=0,turns=0,own_hp=0,enemy_hp=0,initial_hp=0;
    double score=0.0;
    int early=0,late=0,warnings=0,faults=0;
    int orders=0,batches=0,knights=0,giants=0,archers=0,hits=0,gold=0;
    int late_k=0,late_requests=0;
    int max_move_streak=0,move_turns=0;
    int first_tower=0,peak_towers=0,peak_bars=0;
};

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    cout<<"variant,mode,profile,seed,seat,opponent,turns,own_hp,enemy_hp,score,"
          "early,late,initial_hp,warnings,faults,orders,batches,knights,giants,archers,"
          "hits,gold,late_k,late_requests,max_move_streak,move_turns,"
          "first_tower,peak_towers,peak_bars\n";
    long long seed;
    int seat;
    string variant_name,opponent_name,profile_name;
    while (cin>>seed>>seat>>variant_name>>opponent_name>>profile_name) {
        if (seat!=0 && seat!=1) return 2;
        if (profile_name!="gold" && profile_name!="converged") return 2;
        bool panel_opp=opponent_name=="empress" || opponent_name=="rampart" ||
            opponent_name=="grow" || opponent_name=="wall" || opponent_name=="blitz";
        bool ref_opp=opponent_name=="cr005" || opponent_name=="cr007" ||
            opponent_name=="cr008" || opponent_name=="cr009";
        bool empress_opp=opponent_name=="empress_fortress";
        if (!panel_opp && !ref_opp && !empress_opp) return 2;
        royale::Profile profile=profile_name=="converged"
            ? royale::Profile{250,25,999} : royale::liveGold;
        Game g(seed,profile);
        Result r;
        r.variant=variant_name;
        r.mode=panel_opp?"panel":(ref_opp?"h2h":"indep");
        r.profile=profile_name;
        r.opponent=opponent_name;
        r.seed=seed;
        r.seat=seat;
        r.initial_hp=g.q[seat].hp;
        panel::Opponent old_panel;
        ring::Opponent ring_panel;
        cr010_opp::EmpressFortress empress;
        D005 cand005, ref005;
        D007 ref007;
        D008 ref008;
        D009 ref009;
        defense::Player candidate(defense::variant(variant_name));
        bool baseline=variant_name=="baseline";
        int move_streak=0;
        while (!g.done()) {
            array<Order,2> cmd;
            int other=1-seat;
            if (baseline) cmd[seat]=drive_ref(g,seat,cand005);
            else cmd[seat]=drive_def(g,seat,candidate);
            if (panel_opp) {
                if (opponent_name=="wall" || opponent_name=="blitz")
                    cmd[other]=old_panel.play(g,other,opponent_name);
                else
                    cmd[other]=ring_panel.play(g,other,opponent_name);
            } else if (ref_opp) {
                if (opponent_name=="cr005") cmd[other]=drive_ref(g,other,ref005);
                else if (opponent_name=="cr007") cmd[other]=drive_ref(g,other,ref007);
                else if (opponent_name=="cr008") cmd[other]=drive_ref(g,other,ref008);
                else cmd[other]=drive_ref(g,other,ref009);
            } else {
                auto dec=drive_empress(g,other,empress);
                cmd[other]={dec.action,dec.train};
            }
            const string& action=cmd[seat].action;
            if (action.rfind("MOVE ",0)==0) {
                ++move_streak;
                ++r.move_turns;
                r.max_move_streak=max(r.max_move_streak,move_streak);
            } else {
                move_streak=0;
            }
            int turn_before=g.turn;
            if (turn_before>=180)
                r.late_requests+=count_train_requests(cmd[seat].train);
            g.step(cmd);
            const auto& own=g.events[seat];
            const auto& foe=g.events[other];
            r.orders+=own.bought;
            r.batches+=own.spawned;
            r.knights+=own.purchases[0];
            r.archers+=own.purchases[1];
            r.giants+=own.purchases[2];
            r.hits+=own.hits;
            r.gold+=own.paid;
            r.warnings+=int(own.warnings.size()+foe.warnings.size());
            if (g.turn>180) r.late_k+=own.purchases[0];
            int towers=0,bars=0;
            for (const auto& s:g.sites) {
                if (s.side!=seat) continue;
                if (s.kind==1) ++towers;
                else if (s.kind==2 && s.b==0) ++bars;
            }
            if (!r.first_tower && towers>0) r.first_tower=g.turn;
            r.peak_towers=max(r.peak_towers,towers);
            r.peak_bars=max(r.peak_bars,bars);
        }
        r.turns=g.turn;
        r.own_hp=g.score(seat);
        r.enemy_hp=g.score(1-seat);
        r.score=r.own_hp==r.enemy_hp?0.5:(r.own_hp>r.enemy_hp?1.0:0.0);
        r.early=(r.own_hp==0 && r.turns<=100)?1:0;
        r.late=(r.own_hp==0 && r.turns>100)?1:0;
        r.faults=(g.fault[0]||g.fault[1])?1:0;
        cout<<r.variant<<','<<r.mode<<','<<r.profile<<','<<r.seed<<','<<r.seat<<','
            <<r.opponent<<','<<r.turns<<','<<r.own_hp<<','<<r.enemy_hp<<','<<r.score<<','
            <<r.early<<','<<r.late<<','<<r.initial_hp<<','<<r.warnings<<','<<r.faults<<','
            <<r.orders<<','<<r.batches<<','<<r.knights<<','<<r.giants<<','<<r.archers<<','
            <<r.hits<<','<<r.gold<<','<<r.late_k<<','<<r.late_requests<<','
            <<r.max_move_streak<<','<<r.move_turns<<','<<r.first_tower<<','
            <<r.peak_towers<<','<<r.peak_bars<<'\n';
    }
    return 0;
}
