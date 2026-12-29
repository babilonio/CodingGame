// Small discriminating examples for the planner, independent of the match score.
#include "adapter.hpp"
#include <cassert>
#include <iostream>

using namespace crown;

int main() {
    RaidPlanner planner;
    vector<Memory> memory(2);
    planner.memory = &memory;
    planner.turn = 70;
    RaidPlanner::State start{};
    start.hp = start.foeHp = 50;
    start.q = {200,300};
    start.foe = {1600,800};
    start.ns = 1;
    start.sites[0] = {{282,300},0,50,100,2,-1,-1,-1,-1};
    const RaidChoice wait{1,-1,16,Mine,start.q,true};
    RaidChoice options[2];
    // Contact includes the five-pixel tolerance, strict at the outer edge.
    assert(planner.contact(start)==0);
    auto edge=start;
    edge.sites[0].p.x=285;
    assert(planner.contact(edge)==-1);
    auto overlap=start;
    overlap.ns=2;
    overlap.sites[1]={{118,300},1,50,90,3,-1,-1,-1,-1};
    assert(planner.contact(overlap)==-1);
#if CR012_MODE == 2
    assert(planner.buildsAt(start,options)==2);
    memory[0].blocked[Fort]=75;
    assert(planner.buildsAt(start,options)==1 && options[0].job==Mine);
    memory[0].blocked[Fort]=0;
    // Building next turn should still be possible after being pushed back
    // from a site's center by collision resolution.
    auto after = start;
    planner.apply(after, {0,-1,0,Mine,{260,300},true},0);
    assert(planner.buildsAt(after,options)==2);
#else
    assert(planner.buildsAt(start,options)==0);
#endif
    // An attacker touching the Queen but just beyond physical overlap.
    auto knight=start;
    knight.n=1;
    knight.pack[0]={{47,300},20};
    planner.apply(knight,wait,0);
    assert(knight.hp==49);
    // A mine can be razed in the five-pixel contact margin.
    auto mined = start;
    mined.sites[0]={{282,300},0,50,100,2,0,0,2,-1};
    mined.n=1;
    mined.pack[0]={{455,300},25};
    // Approach the Queen from the right so the Knight finishes 73px from the mine.
    mined.q={100,300};
    planner.apply(mined,wait,0);
    assert(mined.sites[0].kind==-1);
    // Firing at a Queen uses base damage one, even for friendly towers.
    auto shot=start;
    shot.foe={540,300};
    shot.sites[0]={{282,300},0,50,100,2,1,0,320,320};
    planner.apply(shot,wait,0);
    assert(shot.foeHp==49);
    // Tower targets stay eligible after aging until end-of-turn cleanup.
    auto target=start;
    target.sites[0]=shot.sites[0];
    target.n=2;
    target.pack[0]={{400,300},1};
    target.pack[1]={{620,300},22};
    planner.apply(target,wait,0);
    bool survivor=false;
    for(int i=0;i<target.n;++i) if(target.pack[i].hp==21) survivor=true;
    assert(survivor);
    std::cout << "planner contact, construction and damage checks passed\n";
}
