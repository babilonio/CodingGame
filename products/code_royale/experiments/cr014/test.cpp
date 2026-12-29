#define CR011_OFFLINE
#define CR014_TRACE
#include "candidate.cpp"
#include <cassert>
#include <random>

using namespace crown;

static void checkCollisions() {
    mt19937 gen(1427);
    RaidPlanner planner;
    RaidPlanner::State s;
    for(int count=1;count<=32;++count) {
        s.ns=count;
        for(int i=0;i<count;++i) {
            s.sites[i].p={double(gen()%1920),double(gen()%1000)};
            s.sites[i].r=40+gen()%71;
        }
        planner.indexSites(s);
        for(int n=0;n<2000;++n) {
            Vec p={double(gen()%2020)-50,double(gen()%1100)-50};
            Vec expected=p;
            int body=n%2?20:30;
            for(int i=0;i<count;++i) {
                auto& site=s.sites[i];
                Vec d=expected-site.p;
                int r=body+site.r;
                if(d.sq()<r*r) expected=site.p+d.unit()*(r+0.05);
            }
            planner.collide(p,s,body);
            assert(p.x==expected.x && p.y==expected.y);
        }
    }
    // Hit site zero, cross a bin edge and then hit the last site.
    s.ns=32;
    for(auto& site:s.sites) site={{1000,700},0,50,0,0,-1,-1,0,0};
    s.sites[0].p={100,100};
    s.sites[31].p={245,100};
    planner.indexSites(s);
    Vec p{101,100};
    planner.collide(p,s,30);
    assert(p.x==245-80.05 && p.y==100);
}

static void checkDeadline() {
    World w;
    Vec q{300,300};
    w.sites={{{380,300},0,50,100,3,-1,-1,0,-1}};
    w.touch=0;
    w.units={{q,0,-1,100},{{1600,800},1,-1,100}};
    vector<Memory> mem(1);
    for(Vec dir:dirs) {
        vector<Unit> threats{{q+dir*135,1,0,25}};
        auto pick=[&](int turn, Clock::time_point deadline) {
            return RaidPlanner{}.choose(q,w,threats,mem,turn,deadline);
        };
        auto early=pick(26,Clock::time_point::min());
        assert(completedDepth==1 && early.valid);
        // Turn 250 naturally has a one-turn horizon and no passive tail.
        auto last=pick(250,Clock::time_point::max());
        assert(early.action==last.action && early.site==last.site && early.job==last.job);
        assert(early.to.x==last.to.x && early.to.y==last.to.y);
        auto full=pick(26,Clock::time_point::max());
        assert(completedDepth==8 && full.valid);
    }
}

int main() {
    checkCollisions();
    checkDeadline();
    cout<<"collision and cutoff tests passed\n";
}
