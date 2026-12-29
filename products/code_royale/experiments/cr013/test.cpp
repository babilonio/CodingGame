#define CR011_OFFLINE
#include "candidate.cpp"
#include "events.hpp"
#include "../cr011/w0/physics/sim_adapter.hpp"
#include <cassert>
#include <map>

int main() {
    using namespace crown;
    RaidPlanner planner;
    vector<Memory> memory(6);
    planner.memory=&memory;
    planner.turn=60;
    RaidPlanner::State s{};
    s.q={300,300};
    s.ns=1;
    s.sites[0]={{380,300},0,50,100,3,0,0,2,-1};
    auto offers=[&](Job job) {
        RaidChoice options[2];
        int n=planner.buildsAt(s,options);
        for(int i=0;i<n;++i) if(options[i].job==job) return true;
        return false;
    };
    assert(offers(Fort) && offers(Mine)); // first defense
    s.sites[1]={{900,300},1,50,100,3,1,0,200,210};
    s.ns=2;
    assert(!offers(Fort) && offers(Mine));
    s.n=1;
    s.pack[0]={{300,599},10};
    s.sites[2]={{900,600},2,50,100,3,0,0,3,-1};
    s.ns=3;
    assert(!offers(Fort)); // cannot count the mine being replaced
    s.sites[3]={{900,800},3,50,100,3,0,1,1,-1};
    s.ns=4;
    assert(!offers(Fort)); // enemy income
    s.sites[3].owner=0;
    assert(offers(Fort)); // exactly four remaining
    s.pack[0].p.y=600;
    assert(!offers(Fort));
    s.pack[0].p.y=599;
    s.pack[0].hp=0;
    assert(!offers(Fort));
    s.pack[0].hp=10;
    s.sites[4]=s.sites[5]=s.sites[1];
    s.ns=5;
    assert(offers(Fort));
    s.ns=6;
    assert(!offers(Fort));
    s.sites[0].kind=-1;
    s.sites[0].owner=-1;
    assert(offers(Fort)); // empty site
    s.sites[0].kind=1;
    s.sites[0].owner=0;
    assert(offers(Fort)); // repair
    memory[0].blocked[Fort]=65;
    assert(!offers(Fort));

    using cr011::physics::TurnTelemetry;
    Events013 counts;
    map<int,int> mines{{3,1}};
    TurnTelemetry tel{};
    tel.completed_builds={{0,3,1,-1},{1,3,1,-1},{0,1,1,-1}};
    tel.accepted_purchases={{0,2,0,7,80}};
    counts.after(29,0,0,mines,tel,2);
    assert(counts.towers==1 && counts.other==0 && counts.demolitions==2);
    tel.completed_builds={{0,3,2,0}};
    tel.accepted_purchases={{0,2,0,8,80}};
    counts.after(30,30,0,mines,tel,0);
    assert(counts.other==1);
    tel={};
    tel.batch_engagements={{0,7,0,true,1},{1,8,0,true,1},{0,8,0,true,0}};
    counts.after(50,30,0,mines,tel,0);
    assert(!counts.delay);
    tel.batch_engagements={{0,8,0,true,1}};
    counts.after(69,30,0,mines,tel,0);
    counts.after(70,30,0,mines,tel,0);
    assert(counts.delay==40);
    cout<<"mine protection and event checks passed\n";
}
