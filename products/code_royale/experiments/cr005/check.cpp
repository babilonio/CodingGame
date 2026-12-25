#include "sim.hpp"
using namespace arena;

int main(int argc, char **) {
    Game g;
    if (argc>1) g.alternate=true;
    int n;
    cin>>n;
    for (int i=0;i<n;i++) {
        Site s;
        cin>>s.id>>s.x>>s.y>>s.r;
        s.cap=3;
        s.gold=225;
        g.sites.push_back(s);
    }
    g.units.resize(2);
    int gold,inc,touch;
    while (cin>>gold>>inc>>touch) {
        for (int i=0;i<2;i++) {
            Unit &q=g.units[i];
            q.side=i;
            q.type=-1;
            cin>>q.x>>q.y>>q.hp;
        }
        array<Order,2> orders;
        for (auto &a:orders) {
            string cmd,train;
            getline(cin>>ws,cmd);
            getline(cin,train);
            a=Order(cmd,train);
        }
        g.gold[0]=gold;
        int original=g.touched(0);
        g.step(orders,true);
        int towers=0,lo=999,hi=0,k=0,minK=9999;
        for (auto &s:g.sites) if (!s.side && s.kind==1) {
            towers++;
            lo=min(lo,s.value);
            hi=max(hi,s.value);
        }
        for (auto &u:g.units) if (u.side && u.type==0) {
            k++;
            minK=min(minK,int(dist(u,g.units[0])));
        }
        cout<<original<<' '<<g.touched(0)<<' '<<g.gold[0]<<' '<<g.income(0)<<' '
            <<towers<<' '<<(towers?lo:0)<<' '<<hi<<' '<<k<<' '<<(k?minK:-1);
        for (int i:{0,1}) cout<<' '<<g.units[i].x<<' '<<g.units[i].y<<' '<<g.units[i].hp;
        cout<<'\n';
    }
}
