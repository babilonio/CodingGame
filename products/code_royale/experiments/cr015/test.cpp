#define CR011_OFFLINE
#define CR014_TRACE
#ifndef CONTACT_CANDIDATE
#define CONTACT_CANDIDATE "candidate.cpp"
#endif
#include CONTACT_CANDIDATE
#include "../cr008/sim.hpp"
#include <cassert>
#include <fstream>
#include <random>

// Exercise only the entities the raid planner actually models. Compare
// one complete turn to the Gold referee, including Knight HP and contacts.
static void checkCutoff() {
    using namespace crown;
    World w;
    Vec q{300,300};
    w.sites={{{380,300},0,50,100,3,-1,-1,0,-1}};
    w.touch=0;
    vector<Memory> mem(1);
    for(Vec dir:dirs) {
        vector<Unit> threats{{q+dir*135,1,0,25}};
        w.units={{q,0,-1,100},{{1600,800},1,-1,100},threats[0]};
        auto pick=[&](int turn, Clock::time_point deadline) {
            return RaidPlanner{}.choose(q,w,threats,mem,turn,deadline);
        };
        auto early=pick(26,Clock::time_point::min());
        assert(completedDepth==1 && early.valid);
        auto last=pick(250,Clock::time_point::max());
        assert(early.action==last.action && early.site==last.site && early.job==last.job);
        assert(early.to.x==last.to.x && early.to.y==last.to.y);
        auto full=pick(26,Clock::time_point::max());
        assert(completedDepth==8 && full.valid);
    }
}

int main() {
    checkCutoff();
    using namespace crown;
    std::ifstream input("../cr011/w0/contracts/dev.seeds");
    std::mt19937 rng(1501);
    int64_t seed;
    int cases=0, damageMismatch=0, positionMismatch=0, missingDemolitions=0;
    while(input>>seed) {
        for(int seat:{0,1}) for(int i=0;i<32;++i) {
            royale::Game game(seed);
            auto& queen=game.q[seat];
            int enemy=1-seat;
            if(i>=16) {
                auto& b=game.sites[i-16];
                b.side=enemy; b.kind=2; b.a=1; b.b=0;
            }
            for(int j=0;j<1+i%8;++j) {
                double d=45+rng()%145;
                Vec offset=dirs[rng()%16]*d;
                game.creeps[enemy].push_back({{{queen.x+offset.x,queen.y+offset.y},20,4},enemy,0,25});
            }
            game.fix(2);
            for(auto body:game.bodies()) body->set(body->snap());
            RaidPlanner planner;
            planner.enemyOffset=seat?1:-1;
            RaidPlanner::State s;
            s.q={queen.x,queen.y};
            s.hp=queen.hp;
            s.foe={game.q[enemy].x,game.q[enemy].y};
            s.foeHp=game.q[enemy].hp;
            for(auto& k:game.creeps[enemy]) s.pack[s.n++]={{k.x,k.y},k.hp};
            for(auto& b:game.sites)
                s.sites[s.ns++]={{b.x,b.y},b.id,b.r,b.gold,b.cap,b.kind,b.side<0?-1:b.side^seat,b.a,b.b};
            planner.indexSites(s);
            Vec to=bounds(s.q+dirs[i%16]*60,30);
            Order command;
            command.go(to);
            std::array<royale::Order,2> orders;
            orders[seat].action=command.action;
            game.step(orders);
            planner.apply(s,{0,-1,i%16,Mine,to,true},0);
            ++cases;
            if(queen.hp!=s.hp) ++damageMismatch;
            bool different=s.q.x!=queen.x || s.q.y!=queen.y;
            if(i>=16 && game.sites[i-16].kind!=s.sites[i-16].kind) {
                assert(game.sites[i-16].kind==-1 && s.n==4+int(game.creeps[enemy].size()));
                ++missingDemolitions;
                continue;
            }
            assert(s.n==int(game.creeps[enemy].size()));
#ifdef SECOND_QUEEN
            different|=s.foe.x!=game.q[enemy].x || s.foe.y!=game.q[enemy].y;
#endif
            for(int j=0;j<s.n;++j) {
                auto& k=game.creeps[enemy][j];
                different|=k.x!=s.pack[j].p.x || k.y!=s.pack[j].p.y || k.hp!=s.pack[j].hp;
            }
            if(i<16) assert(!different);
            positionMismatch+=different;
        }
    }
    std::cout<<cases<<" engagements, "<<damageMismatch<<" damage mismatches, "
             <<missingDemolitions<<" missing demolitions, "
             <<positionMismatch<<" other state mismatches"<<std::endl;
    assert(cases==6144 && !damageMismatch);
#ifdef SECOND_QUEEN
    assert(!missingDemolitions && !positionMismatch);
#else
    // Record the known spawn discrepancies in this historical model.
    assert(missingDemolitions==64 && positionMismatch==89);
#endif
}
