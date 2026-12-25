// Emit synthetic observations in the real protocol, interleaved with
// decisions from the in-process adapters for an independent pipe check.
#define PROTOCOL_ONLY
#include "arena.cpp"

int main(int argc,char **argv) {
    using namespace arena;
    if (argc!=5) return 1;
    auto g=layout(stoi(argv[1]),stoi(argv[2]));
    int p=stoi(argv[3]);
    string policy=argv[4];
    Agent agent,enemy;
    cout<<g.sites.size()<<'\n';
    for (auto &s:g.sites) cout<<s.id<<' '<<s.x<<' '<<s.y<<' '<<s.r<<'\n';
    while (g.t<250 && g.units[0].hp>0 && g.units[1].hp>0) {
        cout<<g.gold[p]<<' '<<g.touched(p)<<'\n';
        for (auto &s:g.sites) {
            bool visible=dist(s,g.units[p])<=300;
            cout<<s.id<<' '<<(visible?s.gold:-1)<<' '<<(visible?s.cap:-1)<<' '
                <<s.kind<<' '<<(s.side<0?-1:s.side^p)<<' '
                <<(s.kind==0 && s.side!=p?-1:s.value)<<' '<<s.sub<<'\n';
        }
        cout<<g.units.size()<<'\n';
        for (auto &u:g.units)
            cout<<u.x<<' '<<u.y<<' '<<(u.side^p)<<' '<<u.type<<' '<<u.hp<<'\n';
        array<Order,2> pair;
        auto &a=pair[p];
        a=agent.play(g,p,policy);
        pair[1-p]=enemy.play(g,1-p,"ranked");
        if (a.kind==-1) cout<<"WAIT";
        else if (a.kind==-2) cout<<"MOVE "<<a.target.x<<' '<<a.target.y;
        else {
            const char *names[]={"MINE","TOWER","BARRACKS-KNIGHT","BARRACKS-ARCHER","BARRACKS-GIANT"};
            cout<<"BUILD "<<a.id<<' '<<names[a.kind==2?2+a.sub:a.kind];
        }
        cout<<"\nTRAIN";
        for (int id:a.train) cout<<' '<<id;
        cout<<'\n';
        g.step(pair);
    }
}
