#include <bits/stdc++.h>
#include "sim.hpp"
#define LOCAL_ARENA
#define strategy ranked
#include "../../releases/42109365.cpp"
#undef strategy
#define strategy cr007_bot
#include "../cr007/candidate.cpp"
#undef strategy
#include "panel.hpp"
#include "controls.hpp"
#ifndef QUALIFY
#include "candidate.cpp"
#include "variants.hpp"
#endif

using namespace std;
using royale::Game;
using royale::Order;
struct Agent {
    control42051591::Player a;
    control42109100::Player b;
    struct Control: ranked::Player { using SiteType=ranked::Site; using UnitType=ranked::Unit; } c;
    struct Held: cr007_bot::Player { using SiteType=cr007_bot::Site; using UnitType=cr007_bot::Unit; } h;
    panel::Opponent style;
#ifndef QUALIFY
    struct Candidate: strategy::Player { using SiteType=strategy::Site; using UnitType=strategy::Unit; } bot;
#endif
    Order play(const Game& g,int p,const string& name){
        if(name=="42051591") return a.play(g,p);
        if(name=="42109100") return b.play(g,p);
        if(name=="42109365") return drive(g,p,c,ranked::Plan{});
        if(name=="cr007") return drive(g,p,h,cr007_bot::Plan{});
        if(panel::known(name)) return style.play(g,p,name);
#ifdef QUALIFY
        throw invalid_argument(name);
#else
        return drive(g,p,bot,::planVariant(name));
#endif
    }
    template<class P,class C> Order drive(const Game& g,int p,P& player,C plan){
        vector<typename P::SiteType> sites;
        vector<typename P::UnitType> units;
        g.observe(p,[&](auto s){sites.push_back({{s.x,s.y},s.id,s.r,s.gold,s.cap,s.kind,s.side,s.a,s.b});},
                    [&](auto u){units.push_back({{u.x,u.y},u.side,u.type,u.hp});});
        auto [action,train]=player.play(sites,units,g.gold[p],g.touched(p),plan);
        return {action,train};
    }
};
void match(int seed,int p,string opponent,string name,string model,bool dump){
    Game g(seed,model=="pinned"?royale::pinned:royale::liveGold);
    int hp=g.q[0].hp,peak=0,lost=-1,recovered=-1,drought=0,gap=0;
    int attempted=0,bought=0,spawned=0,hits=0,paid=0,denied=0,warnings=0,waits=0;
    int oppK=0,oppA=0,oppG=0,oppMulti=0,oppRaid=0,oppIncome=0,oppWarn=0,oppKB=0,oppFirst=0;
    int purchases[3]{};
    Agent us;
    Agent them;
    if(dump){
        cout<<g.sites.size()<<'\n';
        for(auto& s:g.sites) cout<<s.id<<' '<<s.snap().x<<' '<<s.snap().y<<' '<<s.r<<'\n';
    }
    while(!g.done()){
        array<Order,2> orders;
        orders[p]=us.play(g,p,name);
        orders[1-p]=them.play(g,1-p,opponent);
        if(dump){
            cout<<g.gold[p]<<' '<<g.touched(p)<<'\n';
            g.observe(p,[&](auto s){
                cout<<s.id<<' '<<s.gold<<' '<<s.cap<<' '<<s.kind<<' '<<s.side<<' '<<s.a<<' '<<s.b<<'\n';
                if(s.id==23) cout<<g.creeps[0].size()+g.creeps[1].size()+2<<'\n';
            },[&](auto u){cout<<u.x<<' '<<u.y<<' '<<u.side<<' '<<u.type<<' '<<u.hp<<'\n';});
            cout<<orders[p].action<<'\n'<<orders[p].train<<'\n';
        }
        g.step(orders);
        auto& e=g.events[p];
        auto& f=g.events[1-p];
        oppK+=f.purchases[0];oppA+=f.purchases[1];oppG+=f.purchases[2];
        oppMulti+=f.purchases[0]>=2;oppRaid+=f.denied;oppIncome+=f.paid;oppWarn+=f.warnings.size();
        if(!oppFirst && f.bought)oppFirst=g.turn;
        oppKB=max(oppKB,int(count_if(g.sites.begin(),g.sites.end(),[&](auto s){return s.side!=p && s.kind==2 && !s.b;})));
        for(int i:{0,1,2}) purchases[i]+=e.purchases[i];
        attempted+=e.attempted;bought+=e.bought;spawned+=e.spawned;
        hits+=e.hits;paid+=e.paid;denied+=e.denied;warnings+=e.warnings.size();
        waits+=orders[p].action=="WAIT";
        gap=e.bought?0:gap+1;drought=max(drought,gap);
        int rate=0;
        for(auto& s:g.sites) if(s.side==p && s.kind==0) rate+=s.a;
        peak=max(rate,peak);
        if(peak>=3 && !rate && lost<0) lost=g.turn;
        if(lost>=0 && rate>=3 && recovered<0) recovered=g.turn-lost;
    }
    if(dump) return;
    int a=g.score(p),b=g.score(1-p);
    cout<<model<<','<<seed<<','<<hp<<','<<p<<','<<opponent<<','<<name<<','<<g.turn<<','<<a<<','<<b
        <<','<<(a==b?.5:double(a>b))<<','<<(a==0 && g.turn<=100)<<','<<(a==0 && g.turn>100)
        <<','<<drought<<','<<attempted<<','<<bought<<','<<spawned<<','<<hits<<','<<paid<<','<<denied
        <<','<<lost<<','<<recovered<<','<<warnings<<','<<waits;
    for(int x:purchases) cout<<','<<x;
    for(int x:{oppK,oppA,oppG,oppMulti,oppRaid,oppIncome,oppWarn,oppKB,oppFirst})cout<<","<<x;
    cout<<'\n';
}
int main(int argc,char**){
    int seed,p;
    string opp,name,profile;
    while(cin>>seed>>p>>opp>>name>>profile) match(seed,p,opp,name,profile,argc>1);
}
