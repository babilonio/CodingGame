#define CR011_OFFLINE
#include "candidate.cpp"
#include <cassert>
#include <random>

using namespace crown;

// Use an independent oracle: stable sort public indices, take eight,
// then restore their original order before checking actual simulated mobs.
static void check(const World& world,Vec q) {
    auto distance=[&](const Unit& u) {return (q-u.p).sq();};
    vector<Unit> threats;
    vector<int> expected;
    for(int i=0;i<int(world.units.size());++i) {
        const auto& u=world.units[i];
        if(u.owner==1 && u.type==0) {
            threats.push_back(u);
            if(distance(u)<=690*690) expected.push_back(i);
        }
    }
    sort(threats.begin(),threats.end(),[&](const Unit& a,const Unit& b) {
        return distance(a)<distance(b);
    });
    stable_sort(expected.begin(),expected.end(),[&](int a,int b) {
        return distance(world.units[a])<distance(world.units[b]);
    });
    if(expected.size()>8) expected.resize(8);
    sort(expected.begin(),expected.end());
    RaidPlanner::State s;
    s.q=q;
    RaidPlanner::selectKnights(s,world,threats);
    assert(s.n==int(expected.size()));
    for(int i=0;i<s.n;++i) {
        const auto& u=world.units[expected[i]];
        assert(s.pack[i].hp==u.hp && s.pack[i].p.x==u.p.x && s.pack[i].p.y==u.p.y);
    }
}

int main() {
    Vec q{960,500};
    World w;
    for(Vec offset:array<Vec,4>{{{300,0},{-300,0},{0,300},{0,-300}}})
        w.units.push_back({q+offset,1,0,10});
    for(int i=-3;i<=3;++i) w.units.push_back({q+Vec{52,double(i)},1,0,25});
    check(w,q);
    mt19937 gen(1701);
    constexpr int radii[]={0,50,51,100,300,689,690,691,800};
    for(int trial=0;trial<10000;++trial) {
        w.units.clear();
        int n=gen()%50;
        for(int i=0;i<n;++i) {
            int dx=radii[gen()%9];
            w.units.push_back({q+Vec{gen()%2?double(dx):-double(dx),0},
                               int(gen()%4!=0),gen()%4==0?1:0,1+i%25});
        }
        check(w,q);
    }
    cout<<"Nearest-eight regression and 10000 mixed cases passed\n";
}
