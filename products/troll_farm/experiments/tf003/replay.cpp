#include "game.hpp"
using namespace std;
int main(int argc,char**) {
    long long seed;
    cin>>seed;
    cin.ignore();
    sim::Game game(seed,argc>1);
    game.trace=true;
    array<string,2> lines;
    while (getline(cin,lines[0]) && getline(cin,lines[1])) {
        bool end=game.tick(lines);
        cout<<game.score(0)<<' '<<game.score(1)<<' '<<end<<' '<<game.plants.size()<<' '<<game.grace;
        for (auto &u:game.units) cout<<' '<<u.p%game.w<<','<<u.p/game.w<<','<<sim::total(u.bag);
        cout<<'\n';
        for (auto &e:game.events) cout<<e<<'\n';
        cout<<".\n";
        if (end) break;
    }
}
