#pragma once
#include "game.hpp"
namespace sim {
// Fixed development and evaluation opponents. No access to challenger decisions.
struct Specialist {
    string style;
    map<int,pair<int,int>> seeds;
    explicit Specialist(string style):style(style) {}
    string play(const Game &g,int side) {
        bool fruit=style=="fruit", clear=style=="clear", mine=style=="mine";
        int h=g.home[side], t=g.turn, count=0;
        Bag stock=g.bank[side];
        set<int> taken;
        for (auto &u:g.units) if (u.side==side) ++count;
        string out;
        bool spawn=true;
        for (int id=0;id<int(g.units.size());++id) {
            auto &u=g.units[id];
            if (u.side!=side) continue;
            int p=u.p;
            auto [speed,cap,harvest,chop]=u.s;
            auto act=[&](string op,string suffix=""){out+=op+" "+to_string(id)+suffix+";";};
            auto go=[&](int q){
                taken.insert(q);
                act("MOVE"," "+to_string(q%g.w)+" "+to_string(q/g.w));
            };
            bool base=g.taxi(p,h)<=1;
            auto &tree=g.tree[p];
            if (seeds.count(id)) {
                auto [q,k]=seeds[id];
                if (!g.tree[q].hp && u.bag[k]) {
                    if (q!=p) go(q);
                    else { act("PLANT"," "+item[k]); seeds.erase(id); }
                    continue;
                }
                seeds.erase(id);
            }
            if (total(u.bag)) {
                if (base) act("DROP");
                else {
                    int best=-1, cost=10000;
                    for (int q:g.adj[h]) if (q>=0 && g.terrain[q]=='.') {
                        int c=g.d[p][q]+2*taken.count(q);
                        if (c<cost) { best=q; cost=c; }
                    }
                    go(best);
                }
                continue;
            }
            if (base && !clear && (fruit?t<42:t<271) && (!mine || t<45 || t>105)) {
                int k=fruit?2:3;
                int limit=fruit?3:6, nearby=seeds.size();
                for (int q:g.plants) if (g.d[h][q]<=4 && g.tree[q].k==k) ++nearby;
                int goal=-1, cost=10000;
                if (nearby<limit && stock[k]>(fruit?2:0) && cap) {
                    for (int q=0;q<g.n;++q) {
                        if (g.terrain[q]!='.' || g.tree[q].hp || g.d[h][q]>5 || taken.count(q)) continue;
                        if (any_of(seeds.begin(),seeds.end(),[&](auto &e){return e.second.first==q;})) continue;
                        int c=g.d[p][q]+g.d[h][q]-(g.near(q,'~')?(fruit?10:2):0);
                        if (c<cost) { goal=q; cost=c; }
                    }
                }
                if (goal>=0) {
                    --stock[k]; seeds[id]={goal,k}; act("PICK"," "+item[k]);
                    if (p==h) spawn=false;
                    continue;
                }
            }
            bool mining=mine && chop && t<110 && stock[4]<count+4 && count<5;
            if (mining && g.near(p,'+')) { act("MINE"); continue; }
            bool wood=clear || (!fruit && (!mine || t>=90)) || t>=260;
            if (chop && wood && tree.hp && (clear || tree.size>=3 || t>=275)) {
                taken.insert(p); act("CHOP"); continue;
            }
            if (harvest && tree.fruit) { taken.insert(p); act("HARVEST"); continue; }
            int target=-1;
            double best=-1;
            auto offer=[&](int q,double value) {
                if (taken.count(q)) value*=.2;
                if (value>best) { target=q; best=value; }
            };
            if (mining) for (int q=0;q<g.n;++q) {
                if (g.terrain[q]=='.' && g.near(q,'+')) offer(q,100.-g.d[p][q]);
            }
            for (int q:g.plants) {
                auto &a=g.tree[q];
                double trip=1.+(g.d[p][q]+g.d[h][q])*1./speed;
                if (chop && wood && (clear || a.size>=3 || t>=275))
                    offer(q,4.*min(cap,a.size)/(trip+(a.hp+chop-1)/chop));
                if (harvest) offer(q,(a.fruit?min({a.fruit,cap,harvest}):.3)/(trip+1));
            }
            if (target<0) target=g.terrain.find('.');
            go(target);
            if (p==h && g.d[p][target]>speed) spawn=false;
        }
        if (spawn && count<(clear?9:5) && t<(clear?100:148)) {
            vector<Skills> options;
            if (clear) options={{1,1,0,1},{1,1,1,0}};
            else if (fruit) options={{2,2,2,0},{1,2,2,0},{1,1,1,0}};
            else options={{2,3,1,3},{2,2,1,2},{1,2,1,1},{1,1,1,1}};
            for (auto s:options) {
                auto cost=g.costs(side,s);
                bool ok=true;
                for (int j=0;j<6;++j) if (cost[j]>stock[j]) ok=false;
                if (!ok) continue;
                out+="TRAIN";
                for (int a:s) out+=" "+to_string(a);
                break;
            }
        }
        return out.empty()?"WAIT":out;
    }
};
}
