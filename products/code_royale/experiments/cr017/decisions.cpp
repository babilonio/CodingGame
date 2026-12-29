// Direct public-state comparison. Each call starts a fresh planner so a
// changed decision cannot affect later fixtures.
#define CR011_OFFLINE
#define CR014_TRACE
#define crown before
#include "../cr015/candidate.cpp"
#undef crown
#include "candidate.cpp"
#include <cassert>

template<class Planner, class World, class Vec, class Unit, class Memory, class Order>
std::string pick(int n,int heading,bool tied) {
    Vec q{960,500};
    World w;
    // Rotate a nearby tower around the Queen. Put four early Knights
    // near the boundary and n late Knights in the immediate attack ring.
    const auto& d=crown::dirs[heading];
    w.sites.push_back({{q.x+170*d.x,q.y+170*d.y},0,65,100,2,1,0,500,404});
    w.units={{q,0,-1,50},{{1600,800},1,-1,50}};
    std::vector<Unit> enemies;
    for(int i=0;i<4;++i) {
        const auto& u=crown::dirs[4*i];
        double dist=tied?300:300+i;
        enemies.push_back({{q.x+round(u.x*dist),q.y+round(u.y*dist)},1,0,10});
    }
    for(int i=0;i<n;++i) {
        const auto& u=crown::dirs[(16*i)/n];
        enemies.push_back({{q.x+round(u.x*52),q.y+round(u.y*52)},1,0,25});
    }
    w.units.insert(w.units.end(),enemies.begin(),enemies.end());
    std::sort(enemies.begin(),enemies.end(),[&](auto& a,auto& b){
        return (a.p-q).sq()<(b.p-q).sq();
    });
    std::vector<Memory> mem(1);
    auto move=Planner{}.choose(q,w,enemies,mem,50,std::chrono::steady_clock::time_point::max());
    assert(move.valid && move.action<2);
    Order out;
    if(move.action==0) out.go(move.to);
    return out.action;
}

int main() {
    for(bool tied:{false,true}) {
        int changed=0, cases=0;
        for(int n=5;n<=7;++n) for(int h=0;h<16;++h) {
            using namespace before;
            auto a=pick<RaidPlanner,World,Vec,Unit,Memory,Order>(n,h,tied);
            auto b=pick<crown::RaidPlanner,crown::World,crown::Vec,crown::Unit,
                        crown::Memory,crown::Order>(n,h,tied);
            assert(before::completedDepth==8 && crown::completedDepth==8);
            ++cases;
            changed+=a!=b;
        }
        std::cout<<(tied?"Tied":"Distinct")<<" boundary: "<<changed<<"/"<<cases
                 <<" first commands changed\n";
        if(!tied) assert(!changed);
    }
}
