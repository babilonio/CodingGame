#pragma once
#include "../tf003/game.hpp"

// Independent policies. All observations are public terrain, distances,
// stock, current trees and trolls. No referee RNG, commands or provenance.
namespace sim {
struct Rival {
    enum Family { ESTATE, SPECIALIST, MIXED, MILL };
    int family, turn=0;
    map<int,pair<int,int>> seeds;
    explicit Rival(int family):family(family) {}
    static int ceilDiv(int x,int y) { return (x+y-1)/y; }

    Skills target(int crew, Bag b, int supply) const {
        if(turn>205 || supply<2) return {};
        if(family==MIXED) {
            if(crew>=5 || turn>190) return {};
            if(crew==1) return {b[0]>=5?2:1,2,2,b[4]>=5?2:1};
            if(crew==2) return {2,4,1,2};
            return {2,2,2,1};
        }
        if(family==MILL) {
            if(crew>1) return {};
            return {b[0]>=5?2:1,3,1,b[4]>=9?3:2};
        }
        if(crew>=(family==ESTATE?3:2)) return {};
        if(family==ESTATE && crew==1)
            return {b[0]>=5?2:1,2,2,b[4]>=5?2:1};
        // Conservative payback at one four-log trip per 24 turns.
        if(16*((300-turn)/24)<3*crew+20) return {};
        return {2,4,family==SPECIALIST?0:2,2};
    }
    string play(const Game &g,int side) {
        ++turn;
        int home=g.home[side], enemy=g.home[1-side], left=301-turn;
        vector<int> mine,other,used(g.n),taken(g.n),sites;
        int count[4]{}, wet[4]{};
        auto &dist=g.d[home];
        for(int p:g.plants) if(dist[p]<=5) {
            int k=g.tree[p].k;
            ++count[k];
            wet[k]+=g.near(p,'~');
        }
        for(int p=0;p<g.n;++p) if(g.terrain[p]=='.' && dist[p]<=5) sites.push_back(p);
        for(int i=0;i<int(g.units.size());++i) {
            auto &u=g.units[i];
            (u.side==side?mine:other).push_back(i);
            if(u.side==side) used[u.p]=1;
        }
        auto stock=g.bank[side];
        int crew=mine.size();
        auto train=target(crew,stock,g.plants.size());
        Bag need{}, incoming{};
        for(int i:mine) for(int j=0;j<5;++j) incoming[j]+=g.units[i].bag[j];
        if(train[0]) for(int j=0;j<4;++j) {
            int k=j+(j==3);
            need[k]=max(0,crew+train[j]*train[j]-stock[k]-incoming[k]);
        }
        auto priority=[&](int i) {
            auto &u=g.units[i];
            return (total(u.bag)?20:0)+u.s[1];
        };
        stable_sort(mine.begin(),mine.end(),[&](int a,int b){return priority(a)>priority(b);});
        string line;
        for(int i:mine) {
            auto &u=g.units[i];
            auto [m,c,f,a]=u.s;
            int p=u.p;
            bool base=dist[p]<=1, builder=c==1 || (family==MIXED && c==2) || (family==ESTATE && c==2);
            string id=" "+to_string(i),cmd;
            auto &d=g.d[p];
            int goal=-1;
            used[p]=0;
            if(seeds.count(i)) {
                auto [q,k]=seeds[i];
                if(g.tree[q].hp || !u.bag[k] || taken[q]) seeds.erase(i);
                else if(p==q) {
                    cmd="PLANT"+id+" "+item[k];
                    seeds.erase(i);
                } else goal=q;
            }
            if(cmd.empty() && goal<0 && total(u.bag)) {
                if(base) cmd="DROP"+id;
                else {
                    int best=999;
                    for(int q:sites) if(dist[q]==1 && d[q]+used[q]*2<best) {
                        best=d[q]+used[q]*2;
                        goal=q;
                    }
                }
            }
            if(cmd.empty() && goal<0 && base && builder && turn<270) {
                int k=-1,site=-1;
                double best=0;
                for(int q:sites) if(!g.tree[q].hp && !taken[q]) {
                    bool water=g.near(q,'~');
                    for(int j=0;j<4;++j) if(stock[j]) {
                        double v=0;
                        if(j==3 && (family!=MIXED || crew>=3) &&
                           count[j]<(family==MILL?6:8) && (!train[0] || crew>=2 || family==MILL))
                            v=12+water*2-count[j]*.55;
                        if(j<3 && train[0] && need[j]>0 && count[j]<(need[j]>7?3:2))
                            v=14+water*5+min(4,need[j])-3*count[j];
                        if(family==MIXED && j<3 && count[j]<2)
                            v=max(v,11.+water*6-count[j]*2);
                        if(j==2 && water && dist[q]==1 && !wet[j]) v=max(v,15.);
                        if(j<2 && family==ESTATE && water && dist[q]<=3 && !wet[j] && turn<75) v+=13;
                        v-=dist[q]*1.6+d[q]*.8+used[q]*2;
                        if(v>best) { best=v; k=j; site=q; }
                    }
                }
                if(site>=0) {
                    --stock[k]; ++count[k]; taken[site]=1;
                    seeds[i]={site,k};
                    cmd="PICK"+id+" "+item[k];
                }
            }
            if(cmd.empty() && goal<0) {
                double best=0;
                auto bid=[&](int q,double v,string action) {
                    if(taken[q] || v<=best) return;
                    best=v; goal=q; cmd=action;
                };
                if(a && c<3 && need[4]) for(int q=0;q<g.n;++q) if(g.terrain[q]=='.' && g.near(q,'+'))
                    bid(q,6.*min({c,a,need[4]})/(2+ceilDiv(d[q],m)+ceilDiv(dist[q]-1,m)),"MINE");
                for(int q:g.plants) {
                    auto &t=g.tree[q];
                    int out=ceilDiv(d[q],m), back=ceilDiv(dist[q]-1,m);
                    int cd=t.period(g.near(q,'~')), ripe=t.cd+(4-t.size)*cd;
                    bool theirs=g.d[enemy][q]<dist[q], rival=false;
                    int power=a;
                    for(int j:other) if(g.units[j].p==q) {
                        rival=true; power+=g.units[j].s[3];
                    }
                    int wait=t.fruit?0:max(0,ripe-out);
                    if(f && out+wait+back+2<=left && wait<=6) {
                        int gain=min({f,c,max(1,t.fruit+max(0,out-ripe+cd)/cd)});
                        double v=double(gain)/(2+out+wait+back);
                        if(need[t.k] && c<3) v*=6;
                        if(t.k==3 && stock[3]<3 && family!=MIXED) v*=4;
                        if(t.k==2 && cd==2 && dist[q]<=2) v*=1.6;
                        if(rival && !out) v*=2;
                        bid(q,v,wait?"WAIT":"HARVEST");
                    }
                    if(!a) continue;
                    int hits=ceilDiv(t.hp,out?a:power);
                    int size=min(4,t.size+max(0,out+hits-1-t.cd+cd)/cd);
                    int trip=out+hits+back+1;
                    if(trip>left) continue;
                    double v=4.*min(c,size)/trip;
                    if(left>30 && !theirs && t.k!=3 && dist[q]<=4) v*=.15;
                    if(left>30 && size<min(c,3) && !theirs) v*=.09;
                    if(c==1 && left>28) v*=.16;
                    if(family==MIXED && c<3 && left>32) v*=.14;
                    if(theirs) v*=family==MILL?1.45:1.75;
                    if(!out && rival && t.hp<=power) v*=3;
                    if(rival && out>0) v*=.65;
                    if(t.k==3 && !stock[3] && count[3]<3 && !theirs && left>30) v*=.05;
                    bid(q,v,"CHOP");
                }
                if(goal==p && cmd!="WAIT") cmd+=id;
            }
            if(goal>=0) taken[goal]=1;
            if(goal>=0 && goal!=p) {
                int best=999,landing=p;
                for(int q=0;q<g.n;++q) if(!used[q] && d[q]>=0 && d[q]<=m && g.terrain[q]=='.') {
                    int cost=g.d[q][goal]*3+(q==p);
                    if(cost<best) { best=cost; landing=q; }
                }
                p=landing;
                cmd="MOVE"+id+" "+to_string(p%g.w)+" "+to_string(p/g.w);
            }
            used[p]=1;
            line+=(cmd.empty()?"WAIT":cmd)+";";
        }
        if(train[0] && !used[home]) {
            for(int j=0;j<4;++j) if(stock[j+(j==3)]<crew+train[j]*train[j]) return line;
            line+="TRAIN";
            for(int x:train) line+=" "+to_string(x);
        }
        return line;
    }
};
}
