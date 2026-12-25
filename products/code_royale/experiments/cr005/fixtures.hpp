#pragma once
#include "sim.hpp"
namespace arena {
// Rotational packing fitted to the range and density of the cached geometries.
// These seeds are local identifiers, not referee seeds.
Game layout(int seed, int hp) {
    mt19937 rng(seed);
    Game g;
    for (int i=0;i<24;i+=2) {
        Site s;
        s.r=60+rng()%31;
        s.id=i;
        s.x=160+rng()%1600;
        s.y=160+rng()%680;
        g.sites.push_back(s);
        s.x=1920-s.x;
        s.y=1000-s.y;
        s.id++;
        g.sites.push_back(s);
    }
    for (int pass=0;pass<1500;pass++) {
        double largest=0;
        for (auto &a:g.sites) for (auto &b:g.sites) if (a.id<b.id) {
            double length=dist(a,b);
            double diff=(a.r+b.r+max(65,90-pass/50)-length);
            if (diff<=0) continue;
            largest=max(largest,diff);
            double dx=length?(a.x-b.x)/length:1, dy=length?(a.y-b.y)/length:0;
            a.x+=diff*dx/2; b.x-=diff*dx/2;
            a.y+=diff*dy/2; b.y-=diff*dy/2;
        }
        for (int i=0;i<24;i+=2) {
            auto &a=g.sites[i], &b=g.sites[i+1];
            double margin=a.r+90;
            a.x=clamp((a.x+1920-b.x)/2,margin,1920-margin);
            a.y=clamp((a.y+1000-b.y)/2,margin,1000-margin);
            b.x=1920-a.x; b.y=1000-a.y;
        }
        if (largest<0.05) break;
    }
    for (int i=0;i<24;i+=2) {
        auto &a=g.sites[i], &b=g.sites[i+1];
        a.x=round(a.x); a.y=round(a.y);
        b.x=1920-a.x; b.y=1000-a.y;
        double d=dist(a,{960,500});
        int bonus=(d<500)+(d<200);
        a.gold=b.gold=200+rng()%51+50*bonus;
        a.cap=b.cap=1+rng()%3+bonus;
    }
    for (auto &a:g.sites) for (auto &b:g.sites)
        if (a.id!=b.id && dist(a,b)<a.r+b.r+60) throw runtime_error("packing failed");
    g.units={{{200,200},0,-1,hp},{{1720,800},1,-1,hp}};
    g.collide();
    for (auto &u:g.units) { u.x=round(u.x); u.y=round(u.y); }
    return g;
}

// All three scripted opponents use only public information. Avoid any reads
// of remaining deposits or rates outside vision.
Order script(const Game &g, int p, string name) {
    const Unit &q=g.units[p], &e=g.units[1-p];
    int bars=0,giants=0,towers=0,enemyTowers=0,inc=g.income(p),cash=g.gold[p];
    bool raid=name=="raid", siege=name=="siege";
    Order a;
    vector<const Site*> ready;
    for (auto &s:g.sites) {
        if (s.side==p) {
            towers+=s.kind==1;
            if (s.kind==2) {
                bars+=s.sub==0;
                giants+=s.sub==2;
                if (!s.value) ready.push_back(&s);
            }
        } else enemyTowers+=s.kind==1;
    }
    sort(ready.begin(),ready.end(),[&](auto x,auto y){
        return x->sub!=y->sub?x->sub>y->sub:d2(e,*x)<d2(e,*y);
    });
    for (auto s:ready) {
        if (s->sub==2 && !enemyTowers) continue;
        if (s->sub==2 && cash<140 && inc>=6) break;
        if (cash>=cost[s->sub]) {
            cash-=cost[s->sub];
            a.train.push_back(s->id);
        }
    }
    double nearest=1e5;
    for (auto &u:g.units) if (u.side!=p && !u.type) nearest=min(nearest,dist(u,q));
    bool threat=nearest<370;
    int first=raid?0:siege?3:6;
    int needTowers=raid?1:siege?2:4;
    int goal=(!bars && inc>=first)?2:
        (threat || (inc>=4 && towers<needTowers))?1:
        (siege && !giants && enemyTowers && inc>=7)?4:
        (inc>=8 && bars<2)?2:inc<12?0:1;
    double best=1e9;
    for (auto &s:g.sites) {
        double d=dist(s,q)-s.r-30;
        if (s.side==1-p || s.kind==2) continue;
        int kind=goal;
        if (s.kind==0) {
            if (d>=5 || s.value>=s.cap || threat) continue;
            kind=0;
        } else if (s.kind==1) {
            if (s.value>=(threat?650:480) || (goal!=1 && (s.value>200 || d>=5))) continue;
            kind=1;
        } else if (kind==0 && dist(q,s)<=300 && !s.gold) continue;
        double score=d+(kind>=2?(raid?0.68:0.32)*dist(s,e):0.12*dist(s,g.units[p]));
        if (s.kind==0 || (s.kind==1 && s.value<380 && d<5)) score-=500;
        if (kind==1 && s.kind==1 && towers<needTowers && d>=5) score+=350;
        if (score<best) {
            best=score;
            a.id=s.id;
            a.kind=min(2,kind);
            a.sub=kind>=2?kind-2:-1;
        }
    }
    return a;
}
}
