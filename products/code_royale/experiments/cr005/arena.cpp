#include "fixtures.hpp"
#include "controls.hpp"
#define LOCAL_ARENA
#include "candidate.cpp"
#include "variants.hpp"

namespace arena {
struct Agent {
    ranked::Player rank;
    v4::Player four;
    cr002::Player two;
    strategy::Player bot;
    Order play(const Game &g, int p, string name) {
        if (name=="ranked") return rank.play(g,p);
        if (name=="v4") return four.play(g,p);
        if (name=="cr002") return two.play(g,p);
        if (name=="raid" || name=="fort" || name=="siege") return script(g,p,name);
        vector<strategy::Site> sites;
        vector<strategy::Unit> units;
        for (auto &s:g.sites) {
            bool see=dist(g.units[p],s)<=300;
            sites.push_back({{s.x,s.y},s.id,s.r,see?s.gold:-1,see?s.cap:-1,s.kind,
                s.side<0?-1:s.side^p,s.kind==0 && s.side!=p?-1:s.value,s.sub});
        }
        for (auto &u:g.units) units.push_back({{u.x,u.y},u.side^p,u.type,u.hp});
        auto [action,training]=bot.play(sites,units,g.gold[p],g.touched(p),strategy::variant(name));
        return Order(action,training);
    }
};

void match(int seed,int hp,int seat,string opponent,string policy,bool stress) {
    Game g=layout(seed,hp);
    g.alternate=!stress;
    Agent ours,other;
    int peak=0,lost=-1,recovered=-1,totalIncome=0;
    while (g.t<250 && g.units[0].hp>0 && g.units[1].hp>0) {
        array<Order,2> a;
        a[seat]=ours.play(g,seat,policy);
        a[1-seat]=other.play(g,1-seat,opponent);
        g.step(a);
        int inc=g.income(seat);
        peak=max(peak,inc);
        totalIncome+=inc;
        if (lost<0 && peak>=3 && !inc) lost=g.t;
        if (lost>=0 && recovered<0 && inc>=3) recovered=g.t-lost;
    }
    int my=max(0,g.units[seat].hp), foe=max(0,g.units[1-seat].hp);
    cout<<seed<<','<<hp<<','<<seat<<','<<opponent<<','<<policy<<','<<g.t<<','
        <<my<<','<<foe<<','<<(my==foe?0.5:double(my>foe))<<','<<(g.t<=100 && !my)<<','
        <<lost<<','<<recovered<<','<<totalIncome<<','<<g.spent[seat]<<','<<g.hits[seat];
    for (int n:g.waves[seat]) cout<<','<<n;
    cout<<'\n';
}
}
#ifndef PROTOCOL_ONLY
int main(int argc,char**) {
    int seed,hp,p;
    std::string opp,policy;
    while (std::cin>>seed>>hp>>p>>opp>>policy) arena::match(seed,hp,p,opp,policy,argc>1);
}
#endif
