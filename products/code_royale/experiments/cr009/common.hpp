#pragma once
#include <bits/stdc++.h>
#include "../cr008/sim.hpp"
#define LOCAL_ARENA
#define strategy ranked
#include "../../releases/42109365.cpp"
#undef strategy
#define strategy seven
#include "../cr007/candidate.cpp"
#undef strategy
#define strategy eight
#include "../cr008/candidate.cpp"
#undef strategy
using namespace std;
using royale::Game;
using royale::Order;
#define DRIVER(ns) struct ns##Driver : ns::Player { using S=ns::Site; using U=ns::Unit; }
DRIVER(ranked);
DRIVER(seven);
DRIVER(eight);

template<class T,class... Args>
Order drive(const Game& g,int p,T& player,Args... args){
    vector<typename T::S> sites;
    vector<typename T::U> units;
    g.observe(p,[&](auto s){sites.push_back({{s.x,s.y},s.id,s.r,s.gold,s.cap,s.kind,s.side,s.a,s.b});},
                [&](auto u){units.push_back({{u.x,u.y},u.side,u.type,u.hp});});
    auto [action,train]=player.play(sites,units,g.gold[p],g.touched(p),args...);
    return {action,train};
}

struct Stats {
    int first=0,orders=0,batches=0,knights=0,giants=0,archers=0,hits=0,gold=0,warnings=0;
    int late=0,lateK=0,lateGold=0,lateHits=0,lateZero=0,lateRepairs=0,lateReady=0;
    int peakBars=0,peakTowers=0,heavy=0,firstTower=0,peakMines=0,lateNoBar=0;
    void record(const Game& g,int p){
        auto& e=g.events[p];
        int bars=0,towers=0,mines=0,ready=0;
        for(auto& s:g.sites) if(s.side==p){
            towers+=s.kind==1;
            heavy+=s.kind==1 && s.a>=600;
            mines+=s.kind==0;
            if(s.kind==2 && !s.b){ ++bars; ready+=!s.a; }
        }
        if(!first && e.bought) first=g.turn;
        if(!firstTower && towers) firstTower=g.turn;
        peakBars=max(peakBars,bars);peakTowers=max(peakTowers,towers);peakMines=max(peakMines,mines);
        orders+=e.bought;batches+=e.spawned;knights+=e.purchases[0];archers+=e.purchases[1];
        giants+=e.purchases[2];hits+=e.hits;gold+=e.paid;warnings+=e.warnings.size();
        if(g.turn>180){
            late+=e.bought;lateK+=e.purchases[0];lateGold+=e.paid;lateHits+=e.hits;
            lateZero+=!e.paid;lateRepairs+=e.repair;lateNoBar+=!bars;
            lateReady+=ready && g.gold[p]>=80 && !e.bought;
        }
    }
    void dump() const{
        for(int x:{first,orders,batches,knights,giants,archers,hits,gold,warnings,late,lateK,lateGold,
                   lateHits,lateZero,lateRepairs,lateReady,peakBars,peakTowers,heavy,firstTower,peakMines,lateNoBar})
            cout<<','<<x;
    }
};
