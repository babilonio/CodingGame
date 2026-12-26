#include "common.hpp"
#include "panel.hpp"
#ifndef QUALIFY
#include "candidate.cpp"
DRIVER(strategy);
#include "variants.hpp"
#endif
int main(int argc,char**){
    string name,opp,profile;
    int seed,p;
    while(cin>>seed>>p>>opp>>name>>profile){
        Game g(seed,{250,25,profile=="gold"?1:999});
        int hp=g.q[0].hp;
        panel::Opponent old;
        ring::Opponent ring;
        rankedDriver r;
        sevenDriver s;
        eightDriver t;
#ifndef QUALIFY
        strategyDriver bot;
#endif
        Stats us,them;
        if(argc>1){
            cout<<g.sites.size()<<'\n';
            for(auto& x:g.sites) cout<<x.id<<' '<<x.snap().x<<' '<<x.snap().y<<' '<<x.r<<'\n';
        }
        while(!g.done()){
            array<Order,2> cmd;
            cmd[1-p]=(opp=="wall" || opp=="blitz")?old.play(g,1-p,opp):ring.play(g,1-p,opp);
            if(name=="42109365") cmd[p]=drive(g,p,r);
            else if(name=="cr007") cmd[p]=drive(g,p,s);
            else if(name=="cr008") cmd[p]=drive(g,p,t);
#ifndef QUALIFY
            else cmd[p]=drive(g,p,bot,::variant(name));
#else
            else return 1;
#endif
            if(argc>1){
                cout<<g.gold[p]<<' '<<g.touched(p)<<'\n';
                g.observe(p,[&](auto x){
                    cout<<x.id<<' '<<x.gold<<' '<<x.cap<<' '<<x.kind<<' '<<x.side<<' '<<x.a<<' '<<x.b<<'\n';
                    if(x.id==23) cout<<g.creeps[0].size()+g.creeps[1].size()+2<<'\n';
                },[&](auto u){cout<<u.x<<' '<<u.y<<' '<<u.side<<' '<<u.type<<' '<<u.hp<<'\n';});
                cout<<cmd[p].action<<'\n'<<cmd[p].train<<'\n';
            }
            g.step(cmd);
            us.record(g,p);them.record(g,1-p);
        }
        if(argc>1) continue;
        int a=g.score(p),b=g.score(1-p);
        cout<<profile<<','<<seed<<','<<hp<<','<<p<<','<<opp<<','<<name<<','<<g.turn<<','<<a<<','<<b
            <<','<<(a==b?.5:double(a>b))<<','<<(a==0 && g.turn<=100)<<','<<(a==0 && g.turn>100);
        us.dump();them.dump();cout<<'\n';
    }
}
