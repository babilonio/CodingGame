#include "fixtures.hpp"
using namespace arena;

Game start() {
    Game g;
    g.sites={{{200,200},70,0,240,3},{{1720,800},70,1,240,3}};
    g.units={{{100,200},0,-1,50},{{1820,800},1,-1,50}};
    return g;
}

int main() {
    Order mine("BUILD 0 MINE","TRAIN"),tower("BUILD 0 TOWER","TRAIN");
    Order barracks("BUILD 0 BARRACKS-KNIGHT","TRAIN");
    {
        auto g=start();
        g.step({mine,{}});
        assert(g.gold[0]==101 && g.income(0)==1);
        g.step({mine,{}});
        assert(g.gold[0]==103 && g.sites[0].gold==237);
        g.step({mine,{}});
        g.sites[0].gold=1;
        g.step({mine,{}});
        assert(g.gold[0]==107 && g.sites[0].kind==-1);
    }
    {
        auto g=start();
        g.step({barracks,{}});
        g.step({Order("BUILD 0 TOWER","TRAIN 0"),{}});
        assert(g.gold[0]==20 && g.sites[0].value==4 && g.sites[0].kind==2);
        for (int i=0;i<4;i++) g.step({});
        assert(g.units.size()==6 && g.sites[0].value==0 && g.units.back().hp==24);
        g.units[0].x=100; // reset contact after a spawn can push the queen
        g.step({tower,{}});
        assert(g.sites[0].value==196 && g.sites[0].sub==259);
        g.step({tower,{}});
        assert(g.sites[0].value==292);
    }
    {
        auto g=start();
        g.units[1].x=300;
        g.units[1].y=200;
        g.step({tower,{}});
        assert(g.units[1].hp==49);
        g.units.push_back({{200,325},1,0,20});
        g.combat();
        assert(g.units[1].hp==49 && g.units.back().hp==17);
        g.units.back()={{154,200},1,0,20};
        g.combat();
        assert(g.units[0].hp==49);
        g.units.back().x=155;
        g.combat();
        assert(g.units[0].hp==49);
    }
    {
        auto g=start();
        g.units[0].x=95;
        assert(g.touched(0)==-1);
        g.step({mine,{}});
        assert(g.touched(0)==0 && g.sites[0].kind==-1);
        g.step({mine,{}});
        g.units.push_back({{200,290},1,0,20});
        g.combat();
        assert(g.sites[0].kind==-1);
    }
    {
        auto g=start();
        g.step({tower,{}});
        g.units.push_back({{200,310},1,2,200});
        g.units.push_back({{200,380},0,1,45});
        g.combat();
        assert(g.sites[0].value==112 && g.units[2].hp<=190);
        g.units[0].x=500;
        g.units[2].x=500;
        g.units[2].y=200;
        g.collide();
        assert(dist(g.units[0],g.units[2])>=69);
    }
    {
        auto g=start();
        g.units[0].x=500;
        g.units[1]={{540,200},1,-1,50};
        g.collide();
        assert(dist(g.units[0],g.units[1])>=60);
        bool failed=false;
        try {g.purchase(0,0,false);} catch (runtime_error &) {failed=true;}
        assert(failed);
    }
}
