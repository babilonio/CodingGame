#include "../tf003/game.hpp"
using namespace sim;
template<class A> void values(const A &a) { for (auto v:a) cout<<' '<<v; }
int main() {
    long long seed;
    cin>>seed;
    cin.ignore();
    Game g(seed);
    cout<<"T 0";
    for(int s:{0,1}) values(g.bank[s]);
    cout<<'\n';
    array<string,2> cmd;
    while(getline(cin,cmd[0]) && getline(cin,cmd[1])) {
        auto units=g.units;
        auto trees=g.tree;
        bool end=g.tick(cmd);
        cout<<"T "<<g.turn;
        for(int s:{0,1}) values(g.bank[s]);
        cout<<'\n';
        vector<int> op(units.size(),-1);
        for(int k=0;k<8;++k) for(auto a:g.tasks[k]) if(a.id>=0) op[a.id]=k;
        for(int i=0;i<int(g.units.size());++i) {
            auto &u=g.units[i];
            if(i>=int(units.size()) || g.turn==1) {
                cout<<"U "<<i<<" "<<u.side;
                values(u.s);
                cout<<'\n';
            }
            if(i>=int(units.size())) continue;
            int p=units[i].p;
            auto &t=trees[p];
            cout<<"A "<<i<<' '<<op[i]<<' '<<p<<' '<<u.p<<' '<<g.near(p,'~')
                <<' '<<t.k<<' '<<t.size<<' '<<t.hp<<' '<<t.fruit<<' '<<t.cd<<' '<<g.tree[p].hp;
            values(u.bag);
            cout<<'\n';
        }
        if(end) break;
    }
}
