#include "common.hpp"
int main(){
    int seed,p,version,hp,passes;
    while(cin>>seed>>p>>version>>hp>>passes){
        Game g(seed,{250,hp,passes});
        int n,div=0,miss=0;
        cin>>n;
        cin.ignore();
        rankedDriver r;
        sevenDriver s;
        eightDriver t;
        Stats a,b;
        for(int i=1;i<=n;++i){
            array<Order,2> cmd;
            for(auto& o:cmd){getline(cin,o.action);getline(cin,o.train);}
            if(g.done()) continue;
            Order predicted=version==5?drive(g,p,r):version==7?drive(g,p,s):drive(g,p,t);
            if(predicted.action!=cmd[p].action || predicted.train!=cmd[p].train){
                if(!div) div=i;
                ++miss;
            }
            g.step(cmd);
            a.record(g,p);b.record(g,1-p);
        }
        cout<<g.turn<<','<<g.score(p)<<','<<g.score(1-p)<<','<<div<<','<<miss;
        a.dump();b.dump();cout<<'\n';
    }
}
