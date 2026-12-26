#include "game.hpp"
using namespace sim;

Game fixture() {
    Game g("0...1..~....+..",5);
    for (auto &u:g.units) { u.p=1; u.s={1,4,3,2}; }
    return g;
}
int main() {
    {
        // Negative control for the two different Random implementations.
        Game g(-6454669417546537000LL), alt(-6454669417546537000LL,true);
        assert(g.w==20 && g.home[0]==g.xy(7,2) && g.home[1]==g.xy(12,7));
        assert((g.bank[0]==Bag{9,10,8,7,9,0}));
        assert(alt.home[0]==alt.xy(5,6));
    }
    {
        auto g=fixture();
        g.plant(1,0); g.tree[1]={0,4,12,1,6};
        g.tick({"HARVEST 0","HARVEST 1"});
        for (auto &u:g.units) assert(u.bag[0]==1);
        g.tree[1]={0,3,4,0,6};
        g.tick({"CHOP 0","CHOP 1"});
        for (auto &u:g.units) assert(u.bag[5]==2);
        g.tick({"DROP 0","WAIT"});
        assert(g.score(0)==9);
    }
    for (int same:{0,1}) {
        auto g=fixture();
        g.units[0].bag[0]=g.units[1].bag[!same]=1;
        g.tick({"PLANT 0 PLUM",same?"PLANT 1 PLUM":"PLANT 1 LEMON"});
        assert(g.tree[1].size==same && int(g.plants.size())==same);
        for (auto &u:g.units) assert(total(u.bag)==!same);
    }
    {
        auto g=fixture();
        g.units.push_back({0,2,{1,1,1,1}});
        g.tick({"MOVE 0 2 0;MOVE 2 3 0","MOVE 1 2 0"});
        assert(g.units[0].p==2 && g.units[2].p==3 && g.units[1].p==2);
        g.tick({"MOVE 0 3 0;MOVE 2 2 0","WAIT"});
        assert(g.units[0].p==3 && g.units[2].p==2);
        g.units[0].p=1; g.units[2].p=3;
        g.tick({"MOVE 0 2 0;MOVE 2 2 0","WAIT"});
        assert(g.units[0].p==1 && g.units[2].p==2 && g.stats[0].blocked==1);
        g.tick({"MOVE 0 2 0","WAIT"});
        assert(g.stats[0].longest==2);
    }
    {
        Game g(".0......1",3);
        assert(g.d[0][2]==4 && g.d[0][1]==-1 && g.d[1][2]==1);
        assert(g.nextCell(0,1,1)==0);
        Game tie("0.......1",3);
        tie.rng.plain=true;
        assert(tie.nextCell(0,4,1)==1 && tie.nextCell(0,4,1)==1);
        assert(tie.nextCell(0,4,1)==3);
    }
    {
        auto g=fixture();
        g.plant(2,2,1); g.plant(1,2,1);
        assert(g.tree[2].cd==2 && g.tree[1].cd==9);
        g.tree[2].hp=4;
        for (int i=0;i<2;++i) g.tick({"WAIT","WAIT"});
        assert(g.tree[2].hp==7 && g.tree[1].hp==11);
        g.units[0].p=11;
        g.units[0].bag[0]=3;
        g.tick({"MINE 0","WAIT"});
        assert(g.units[0].bag[4]==1);
        g.tree[1].fruit=3; g.units[1].bag[1]=3;
        g.tick({"WAIT","HARVEST 1"});
        assert(g.units[1].bag[2]==1);
    }
    {
        auto g=fixture();
        g.trace=true;
        g.units[0].p=0;
        g.bank[0]={2,2,2,0,1,0};
        g.tick({"TRAIN 1 1 1 0","WAIT"});
        assert(g.events.at(0)=="$0: [failed] can't train unit, cell blocked");
        g.tick({"MOVE 0 1 0;TRAIN 1 1 1 0","WAIT"});
        assert(g.units.size()==3 && total(g.bank[0])==0);
        g.bank[0]={3,3,3,0,2,0};
        g.tick({"PICK 0 APPLE;MOVE 2 0 1;TRAIN 1 1 1 0","WAIT"});
        assert(g.units.size()==3 && g.bank[0][2]==2);
    }
    {
        auto g=fixture();
        g.bank[0][0]=1; g.bank[1][1]=1;
        g.plant(1,3,1);
        assert(!g.stalled() && g.grace==9);
        g.plants.clear();
        for (int i=0;i<8;++i) assert(!g.stalled());
        assert(g.stalled());
        g.grace=20; g.bank[0][0]=0; g.units[0].bag[4]=1;
        assert(g.stalled());
        g.units[0].bag[5]=1;
        assert(!g.stalled());
    }
}
