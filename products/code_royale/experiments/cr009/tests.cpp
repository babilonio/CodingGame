#include "common.hpp"
#include "candidate.cpp"
DRIVER(strategy);
int main(){
    // Same visible board, different histories. With one Knight site and
    // nine income, barracks expansion competes with a 300 HP tower.
    vector<strategy::Site> sites={
        {{300,200},0,70,100,3,1,0,300,300},
        {{500,300},1,70,100,3,1,0,700,400},
        {{220,410},2,70,100,3,1,0,700,400},
        {{500,510},3,70,100,3,2,0,0,0},
        {{310,700},4,70,100,3,0,0,3,-1},
        {{600,700},5,70,100,3,0,0,3,-1},
        {{900,700},6,70,100,3,0,0,3,-1},
        {{720,400},7,70,100,3,-1,-1,-1,-1}
    };
    vector<strategy::Unit> units={{{200,200},0,-1,46},{{1720,800},1,-1,50}};
    strategyDriver bot;
    auto play=[&](){
        auto [order,train]=bot.play(sites,units,80,-1);
        assert(train=="TRAIN 3");
        return order;
    };
    assert(play()=="BUILD 0 TOWER" && !bot.comeback);
    units[0].hp=45;
    assert(play()=="BUILD 7 BARRACKS-KNIGHT" && bot.comeback);
    units[1].hp=40;
    units[0].y+=25; // avoid triggering the independent stall detector
    assert(play()=="BUILD 7 BARRACKS-KNIGHT" && bot.comeback);
    sites[0].value=299;
    assert(play()=="BUILD 0 TOWER");
    // Contact degeneracy and a dead unit must not poison future headings.
    strategy::Point q{200,200};
    vector<strategy::Unit> pack={{{200,200},1,0,10},{{200,200},1,0,10},{{910,800},1,0,0}};
    bot.chase(q,pack,{});
    assert(isfinite(q.x) && isfinite(q.y) && dist(pack[0],pack[1])>=39);
    assert(pack.back().x==910 && pack.back().y==800);

    // Check release equivalence up to the trigger on public observations.
    int matched=0;
    for(int p:{0,1}) for(int seed:{77,101,202}){
        Game g(seed);
        rankedDriver us,opp;
        strategyDriver candidate;
        while(!g.done() && g.q[p].hp+5>g.q[1-p].hp){
            array<Order,2> cmd;
            cmd[p]=drive(g,p,us);
            cmd[1-p]=drive(g,1-p,opp);
            auto actual=drive(g,p,candidate);
            assert(cmd[p].action==actual.action && cmd[p].train==actual.train);
            g.step(cmd);
            ++matched;
        }
    }
    assert(matched>100);
    cout<<"Pre-trigger decisions matched: "<<matched<<"\n";
}
