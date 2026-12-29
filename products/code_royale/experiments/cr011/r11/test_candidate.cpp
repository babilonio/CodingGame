#include "adapter.hpp"
#include <cassert>

using namespace crown;

static World economy() {
    World w;
    w.units={{{100,100},0,-1,50},{{1720,840},1,-1,50}};
    w.sites={
        {{180,100},0,50,180,3,0,0,3,-1},
        {{180,350},1,50,180,3,0,0,3,-1},
        {{420,240},2,50,100,2,2,0,0,0},
        {{640,240},3,50,100,2,2,0,0,0},
        {{750,350},4,50,100,2,-1,-1,-1,-1},
    };
    return w;
}

static void testRecovery() {
    World w=economy();
    w.touch=0;
    w.sites[0]={{180,100},0,50,100,3,1,0,320,320};
    w.sites[1]={{180,350},1,50,100,3,1,0,550,420};
    w.sites[4]={{550,450},4,50,100,2,1,0,610,440};
    assert(Player{}.play(w).action=="BUILD 0 MINE");
    // Don't dismantle one of the last two towers.
    w.sites.pop_back();
    assert(Player{}.play(w).action=="BUILD 0 TOWER");
    // With a wave closing in, keep a covered mine but fortify an exposed site.
    w.sites[0].kind=-1;
    w.sites[0].owner=-1;
    w.sites.push_back({{550,450},4,50,100,2,1,0,610,440});
    w.units.push_back({{455,100},1,0,20});
    assert(Player{}.play(w).action=="BUILD 0 MINE");
    w.sites[1].sub=200;
    assert(Player{}.play(w).action=="BUILD 0 TOWER");
}

static void testSpawnRisk() {
    World w=economy();
    w.sites[0]={{180,100},0,50,100,3,1,0,650,450};
    w.sites[1]={{180,350},1,50,100,3,1,0,550,420};
    w.sites.push_back({{950,350},5,50,-1,-1,2,1,0,0});
    assert(Player{}.play(w).site!=4);
    w.sites[5].p={1700,800};
    assert(Player{}.play(w).site==4);
}

static void testReclaim() {
    World w=economy();
    w.sites[0]={{180,100},0,50,100,3,1,0,660,450};
    w.sites[1]={{180,350},1,50,100,3,1,0,650,440};
    w.sites[4]={{300,100},4,50,100,2,2,0,0,2};
    Player p;
    p.memory.resize(w.sites.size());
    p.turn=150;
    assert(p.play(w).site==4);
    auto interrupted=p;
    w.touch=4;
    assert(p.play(w).action=="BUILD 4 MINE");
    w.sites[4].hp=3;
    assert(interrupted.play(w).action!="BUILD 4 MINE");
    w.sites[4].hp=0;
    w.sites[4].p={1500,650};
    assert(p.play(w).action!="BUILD 4 MINE");
}

static void testLateBudget() {
    World w=economy();
    w.sites.push_back({{430,570},5,50,100,2,2,0,0,2});
    w.sites.push_back({{1400,540},6,50,-1,-1,1,1,750,450});
    w.sites.push_back({{1600,740},7,50,-1,-1,1,1,750,450});
    Player p;
    p.memory.resize(w.sites.size());
    p.turn=210;
    w.cash=160;
    assert(p.play(w).train=="TRAIN 3 2");
    w.cash=80;
    p.turn=215;
    assert(p.play(w).train=="TRAIN 3");
    p.turn=120;
    w.sites[0].hp=1;
    w.cash=164;
    assert(p.play(w).train=="TRAIN 5");
}

static void testCooldown() {
    Player p;
    p.memory.resize(5);
    p.turn=40;
    p.work={4,Mine,100,0,65};
    p.abandon();
    assert(p.memory[4].blocked[Mine]>=58 && p.work.id<0);
    p.turn=41;
    p.work={4,Mine,100,0,65};
    p.abandon();
    assert(p.memory[4].blocked[Mine]>=67);
}

int main() {
    testCooldown();
    testReclaim();
    testLateBudget();
    testRecovery();
    testSpawnRisk();
    for(int cash:{79,80,129,130,159,160}) {
        World w=economy();
        w.cash=cash;
        Player p;
        auto d=p.play(w);
        assert(d.train==(cash<130?"TRAIN":cash<160?"TRAIN 3":"TRAIN 3 2"));
        assert(d.site>=0 && d.action.find("MOVE ")==0);
        w.touch=d.site;
        w.sites[3].hp=4;
        auto build=p.play(w);
        assert(build.action=="BUILD 4 TOWER");
        assert(build.train.find(" 3")==std::string::npos);
    }
    World w=economy();
    w.cash=220;
    w.sites.push_back({{430,570},5,50,100,2,2,0,0,2});
    w.sites.push_back({{1400,540},6,50,-1,-1,1,1,650,450});
    w.sites.push_back({{1600,740},7,50,-1,-1,1,1,650,450});
    Player bot;
    assert(bot.play(w).train=="TRAIN 5");  // Save for the paired follow-up.
    w.cash=300;
    assert(bot.play(w).train=="TRAIN 5 3 2");
    w.sites[5].hp=6;
    assert(bot.play(w).train=="TRAIN 3 2");
    w.sites[5].hp=0;
    w.units.push_back({{890,450},0,2,180});
    assert(bot.play(w).train=="TRAIN 3 2");
    bot.turn=247;
    assert(bot.play(w).train=="TRAIN");

    Player interrupted;
    interrupted.memory.resize(8);
    interrupted.turn=60;
    interrupted.work={4,Siege,100,0,65};
    interrupted.abandon();
    assert(interrupted.memory[4].blocked[Siege]>=72 && interrupted.siegeRetry>=85);
    interrupted.work={4,Mine,100,0,65};
    interrupted.turn=75;
    interrupted.abandon();
    assert(interrupted.memory[4].blocked[Mine]>=100);

    w=economy();
    w.units.push_back({{170,110},1,0,17});
    w.sites[1].kind=1;
    w.sites[1].sub=380;
    w.sites[1].hp=500;
    assert(Player{}.play(w).action.find("MOVE ")==0);
}
