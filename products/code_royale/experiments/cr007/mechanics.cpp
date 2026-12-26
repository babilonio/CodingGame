#include "sim.hpp"
#include <cassert>
using namespace royale;
Game fixture(){
    Game g(101);
    g.sites={{{{500,500},70,0},0,3,200},{{{900,500},70,0},1,2,100}};
    g.q[0].set({400,500});g.q[1].set({600,500});
    return g;
}
int main(){
    for(int parity:{0,1}){
        auto g=fixture();g.turn=parity;
        g.step({Order{"BUILD 0 TOWER"},Order{"BUILD 0 TOWER"}});
        assert(g.sites[0].side==1-parity && g.sites[0].a==196 && g.sites[0].b==259);
        assert(g.q[parity].hp==80);
        g.sites[0].a=780;
        g.build(1-parity,g.sites[0],"TOWER");
        g.step({});
        assert(g.q[parity].hp==78 && g.sites[0].a==796);
    }
    {
        auto g=fixture();g.q[1].set({1300,500});
        g.build(0,g.sites[0],"BARRACKS-KNIGHT");g.build(0,g.sites[1],"BARRACKS-ARCHER");
        for(string bad:{"TRAIN 0 0","TRAIN 0 1"}){
            g.step({Order{"MOVE 350 500",bad},Order{}});
            assert(!g.fault[0] && g.events[0].warnings.size()==1 && g.gold[0]==100 && !g.sites[0].a);
        }
        g.q[0].set({400,500});g.gold[0]=300;
        g.step({Order{"BUILD 0 MINE","TRAIN 0"},Order{"WAIT","TRAIN 0"}});
        assert(g.gold[0]==220 && g.sites[0].a==4 && g.events[0].warnings.size()==1 && g.events[1].warnings.size()==1);
        g.step({Order{"WAIT","TRAIN 1 0"},Order{}});
        assert(g.gold[0]==220 && !g.sites[1].a);
        for(int i=0;i<3;i++) g.step({});
        assert(g.creeps[0].size()==4);
        for(auto& u:g.creeps[0]){
            assert(u.hp==25 && d2(u,g.sites[0])>=89*89);
            // A single pass can leave mobile overlap at the birth snapshot.
        }
        assert(d2(g.creeps[0][1],g.creeps[0][3])==194);
        auto converged=g; converged.fix();
        for(auto& u:converged.creeps[0]) for(auto& v:converged.creeps[0])
            if(&u!=&v) assert(d2(u,v)>=38*38);
        g.step({});assert(g.creeps[0][0].hp==24);
        g.step({Order{"WAIT","TRAIN 999"},Order{}});
        assert(g.done() && g.score(0)==-1 && g.q[0].hp>0);
    }
    {
        auto g=fixture();
        g.build(0,g.sites[0],"TOWER");
        g.sites[0].a=76;g.sites[0].b=170;
        g.creeps[1].push_back({{{500,610},40,20},1,2,200});
        g.step({});
        assert(g.sites[0].kind==-1 && g.creeps[1][0].hp==196);
        g.build(0,g.sites[0],"TOWER");g.sites[0].b=260;
        g.creeps[1][0].hp=1;
        g.step({});
        assert(g.creeps[1].empty() && g.q[1].hp==80);
    }
    {
        auto g=fixture();g.q[1].set({1000,500});
        g.sites[0].gold=4;
        for(int i=0;i<2;++i) g.step({Order{"BUILD 0 MINE"},Order{}});
        assert(g.gold[0]==103 && g.sites[0].gold==1);
        g.q[1].set({600,500});g.step({});
        assert(g.events[0].demolished && g.sites[0].gold==1 && g.sites[0].kind==-1);
        g.q[1].set({1000,500});g.build(0,g.sites[0],"MINE");
        g.step({Order{"BUILD 0 MINE"},Order{}});
        assert(g.gold[0]==104 && g.events[0].exhausted && g.sites[0].kind==-1);
    }
    {
        auto g=fixture();g.q[0].set({395,500});assert(g.touched(0)==-1);
        g.q[0].set({200,500});g.build(1,g.sites[0],"MINE");g.build(0,g.sites[1],"MINE");
        g.observe(0,[](Site s){assert(s.id?(s.gold==100 && s.a==1):(s.gold==-1 && s.a==-1));},[](Unit){});
        g.q[0].set({201,500});
        g.observe(0,[](Site s){assert(s.a==1);},[](Unit){});
        g.creeps[0].push_back({{{200,950},25,9},0,1,45});
        g.creeps[1].push_back({{{220,914},40,20},1,2,200});
        g.step({});assert(g.creeps[1][0].hp==189);
    }
    {
        Body a{{100,100},20,4},b{{100,100},30,100},c{{40,100},20,4};
        vector<Body*> cluster{&a,&b,&c};
        assert(sweep(cluster));
        assert(abs(a.x-59.452663)<1e-5 && abs(b.x-104.443787)<1e-5 && abs(c.x-17.452663)<1e-5);
        b.set({0,0});assert(b.x>102);
    }
}
