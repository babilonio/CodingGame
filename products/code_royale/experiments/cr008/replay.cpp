#include "sim.hpp"
#include <iostream>
using namespace royale;
int main(int argc,char** argv){
    int64_t seed;
    int observer;
    if(!(cin>>seed>>observer)) return 1;
    Profile profile=argc<2?liveGold:pinned;
    if(argc>1 && string(argv[1])=="before") profile={250,25};
    if(argc>1 && string(argv[1])=="long30") profile={250,30};
    Game g(seed,profile);
    for(auto& s:g.sites) cout<<s.id<<":"<<s.snap().x<<","<<s.snap().y<<","<<s.r<<" ";
    cout<<"\n";
    cin.ignore();
    array<Order,2> orders;
    while(!g.done() && getline(cin,orders[0].action)){
        if(!getline(cin,orders[0].train)|| !getline(cin,orders[1].action)|| !getline(cin,orders[1].train)) return 2;
        for(int p:{observer,1-observer}){
            int mines=0,income=0,towers=0,lo=1000,hi=0,bars=0,n[3]{},near=9999,reserve=0;
            for(auto& s:g.sites) if(s.side==p){
                if(s.kind==0){++mines;income+=s.a;reserve+=s.gold;}
                if(s.kind==1){++towers;lo=min(lo,s.a);hi=max(hi,s.a);}
                bars+=s.kind==2;
            }
            for(auto& u:g.creeps[p]){
                ++n[u.type];
                if(!u.type) near=min(near,int(sqrt(d2(u,g.q[1-p]))));
            }
            auto q=g.q[p].snap();
            cout<<g.gold[p]<<" "<<income<<" "<<g.touched(p)<<" "<<q.x<<" "<<q.y<<" "<<g.q[p].hp
                <<" "<<mines<<" "<<towers<<" "<<(hi?lo:0)<<" "<<hi<<" "<<bars<<" "<<n[0]<<" "<<n[1]
                <<" "<<n[2]<<" "<<(n[0]?near:-1)<<" "<<reserve<<" ";
        }
        g.step(orders);
        for(int p:{observer,1-observer}){
            auto& e=g.events[p];
            for(int x:{e.travel,e.build,e.site,e.repair,e.attempted,e.bought,e.spawned,e.paid,e.demolished,e.exhausted,
                       e.denied,e.hits,e.purchases[0],e.purchases[1],e.purchases[2],e.site<0?0:g.sites[e.site].cap})
                cout<<x<<" ";
        }
        for(int p:{0,1}) for(auto& w:g.events[p].warnings) cout<<"|$"<<p<<": [WARNING] "<<w;
        cout<<"\n";
    }
    cout<<g.turn<<" "<<g.score(0)<<" "<<g.score(1)<<"\n";
}
