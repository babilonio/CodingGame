#pragma once
#include <map>
#include <utility>
#include "sim.hpp"
#define LOCAL_ARENA
#define strategy gold
#include "../../releases/42109365.cpp"
#undef strategy

namespace panel {
using namespace std;
using namespace gold;
struct Opponent {
    Player base;
    int wait=0;
    royale::Order play(const royale::Game& g,int p,string name){
        vector<Site> sites;
        vector<Unit> units;
        g.observe(p,[&](auto s){sites.push_back({{s.x,s.y},s.id,s.r,s.gold,s.cap,s.kind,s.side,s.a,s.b});},
                    [&](auto u){units.push_back({{u.x,u.y},u.side,u.type,u.hp});});
        int money=g.gold[p],touch=g.touched(p);
        if(name=="42109365"){
            auto [a,t]=base.play(sites,units,money,touch);
            return {a,t};
        }
        Unit q{},enemy{};
        for(auto u:units) if(u.type==-1) (u.side?enemy:q)=u;
        int bars=0,inc=0,walls=0,forts=0,guard=0,giants=0;
        double near=1e6;
        Sites ready;
        const Site *here=nullptr;
        for(auto& s:sites){
            if(s.id==touch) here=&s;
            if(s.side==1){forts+=s.kind==1;continue;}
            if(s.side!=0) continue;
            if(s.kind==0) inc+=s.value;
            walls+=s.kind==1;
            if(s.kind==2){
                bars+=s.sub==0;
                giants+=s.sub==2;
                guard+=s.sub==1;
                if(!s.value) ready.push_back(&s);
            }
        }
        int threat=0;
        for(auto u:units) if(u.side && !u.type){
            near=min(near,dist(u,q));
            threat+=dist(u,q)<680;
        }
        Plan c;
        bool rush=name=="rush", rich=name=="economy", turtle=name=="fortress";
        bool sync=name=="waves", siege=name=="siege", raid=name=="denial";
        if(rush){c.opening=0;c.sync=0;c.giant=99;c.first=3;c.push=86;c.armor=460;}
        if(rich){c.opening=3;c.first=6;c.economy=14;c.protect=1;c.recover=1;c.safe=130;}
        if(turtle){c.towers=5;c.first=2;c.armor=740;c.expand=4;c.reinforce=480;c.cover=50;}
        if(sync){c.opening=2;c.first=5;c.giant=99;c.push=72;}
        if(siege){c.giant=1;c.towers=2;c.armor=480;c.sync=0;c.save=6;}
        if(raid){c.opening=1;c.push=118;c.sync=0;c.flee=350;}
        if(name=="adaptive"){
            c.opening=q.hp<=40?0:2;c.giant=enemy.hp>30?2:5;
            c.armor=threat>=4?750:510;c.towers=q.hp>enemy.hp?4:2;
            c.expand=4;c.archer=threat>=5;c.sync=forts>=3;c.recover=1;
            c.protect=1;c.wall=2;c.push=forts?70:100;
        }
        auto [a,t]=base.play(sites,units,money,touch,c);
        // Independent macro decisions operate on the same public observations.
        if(near>400){
            auto locate=[&](int k,double push,int bonus){
                const Site *best=nullptr;
                double score=1e9;
                for(auto& s:sites) if(s.kind==-1 && (k || s.gold!=0)){
                    double value=dist(q,s)-s.r+push*dist(enemy,s)-bonus*max(0,s.cap);
                    for(auto& h:sites) if(h.kind==1 && h.side && dist(s,h)<h.sub+65) value+=2500;
                    if(value<score){score=value;best=&s;}
                }
                if(best && score<2400) a=build(*best,k);
            };
            if(rush && !bars && money>=80) locate(2,.76,0);
            if(rich && inc<11 && bars && walls>=2 && !(here && here->kind==0 && here->value<here->cap))
                locate(0,0,105);
            if(turtle && walls>=2 && !guard && inc>=6) locate(3,.1,0);
            if(sync && bars==1 && walls && inc>=6) locate(2,.63,0);
            if(siege && bars && walls && inc>=5 && forts && !giants) locate(4,.9,0);
            if(raid && bars && q.hp>18){
                double best=510;
                for(auto& s:sites) if(s.side && (s.kind==0 || s.kind==2)){
                    double d=dist(q,s)-(s.kind==0?80:0);
                    for(auto& h:sites) if(h.side==1 && h.kind==1 && dist(s,h)<h.sub+50) d+=450;
                    if(d<best){best=d;a=moveTo(s);}
                }
            }
        }
        if(sync || siege || turtle || rush){
            sort(ready.begin(),ready.end(),[&](auto x,auto y){
                return x->sub==y->sub?dist(*x,enemy)<dist(*y,enemy):x->sub>y->sub;
            });
            t="TRAIN";
            bool delay=sync && bars>=2 && inc>=4 && enemy.hp>10 && g.turn<222 &&
                       (money<160 || ready.size()<2) && wait<12;
            wait=delay?wait+1:0;
            for(auto s:ready){
                if(delay || (s->sub==1 && threat<3) || (s->sub==2 && !forts)) continue;
                if(money<royale::cost[s->sub]){
                    if(s->sub==2 && money+inc*6>=140) break;
                    continue;
                }
                t+=" "+to_string(s->id);
                money-=royale::cost[s->sub];
            }
        }
        return {a,t};
    }
};
}
