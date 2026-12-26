#include "opponents.hpp"
#define TF_BENCH
#include "candidate.cpp"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wreturn-type"
#define main controlEntry
namespace base {
#include "../../bot.cpp"
}
namespace ranked {
#include "../../releases/42045743.cpp"
}
#undef main
#pragma GCC diagnostic pop
using sim::Game;

string geometry(const Game &g,int side) {
    string s=to_string(g.w)+" "+to_string(g.h)+"\n";
    for (int p=0;p<g.n;++p) {
        char c=g.terrain[p];
        s+=side && (c=='0' || c=='1')?char(c^1):c;
        if ((p+1)%g.w==0) s+='\n';
    }
    return s;
}
template<class T> void update(T &bot,const Game &g,int side) {
    bot.trees.clear(); bot.units.clear();
    for (int p:g.plants) {
        auto &t=g.tree[p];
        bot.trees.push_back({p,t.k,t.size,t.hp,t.fruit,t.cd});
    }
    int id=0;
    for (auto &u:g.units) bot.units.push_back({id++,u.side^side,u.p,u.s[0],u.s[1],u.s[2],u.s[3],u.bag});
}
template<class T> string control(T &bot,const Game &g,int side) {
    if (!bot.turn) {
        istringstream in(geometry(g,side));
        auto orig=cin.rdbuf(in.rdbuf());
        cin>>bot.width>>bot.height;
        bot.read();
        cin.rdbuf(orig);
    }
    update(bot,g,side);
    bot.inventory=g.bank[side];
    bot.workers=0;
    bot.treeCells.clear(); bot.targeted.clear(); bot.occupied.clear();
    for (auto &t:bot.trees) bot.treeCells.insert(t.pos);
    for (auto &u:bot.units) {
        bot.occupied.insert(u.pos);
        bot.workers+=!u.owner;
    }
    ++bot.turn;
    return bot.orders();
}
Policy selectPolicy(string name) {
    Policy p;
    istringstream options(name);
    string k;
    while (getline(options,k,'+')) {
        if (k=="main") continue;
        else if (k=="high") p.focus=4;
        else if (k=="medium") p.focus=2;
        else if (k=="low") p.focus=1;
        else if (k=="stuck") p.detour=false;
        else if (k=="once") p.renew=false;
        else if (k=="small") p.grove=false;
        else if (k=="greedy") p.sustain=false;
        else if (k=="plain") p.paired=false;
        else if (k=="match") p.route=3;
        else if (k=="wet") p.wet=true;
        else if (k=="react") p.route=0;
        else if (k=="space") p.route=2;
        else if (k=="reserve") p.route=1;
        else if (k=="static") p.economy=0;
        else if (k=="roi") p.economy=1;
        else if (k=="roll") p.economy=2;
        else if (k=="none") p.iron=0;
        else if (k=="early") p.iron=1;
        else if (k=="late") p.iron=2;
        else if (k=="unguarded") p.seedGuard=false;
        else if (k=="dry") p.wet=false;
        else if (k=="dense") p.spacing=false;
        else if (k=="plum") p.species=1;
        else if (k=="lemon") p.species=2;
        else if (k=="apple") p.species=3;
        else if (k=="banana") p.species=4;
        else if (k=="mixed") p.species=0;
        else if (k=="preserve") p.lumber=false;
        else if (k=="avoid") p.contest=false;
        else if (k=="deny") p.denial=true;
        else if (k=="keep") p.liquidate=false;
        else if (k=="wild") p.orchard=false;
        else throw runtime_error(k);
    }
    return p;
}
struct Player {
    string name;
    base::Bot b;
    ranked::Bot r;
    Bot bot;
    sim::Specialist script;
    Player(string name):name(name),script(name) {}
    string play(const Game &g,int s) {
        if (name=="base") return control(b,g,s);
        if (name=="ranked") return control(r,g,s);
        if (name=="fruit" || name=="mine" || name=="clear" || name=="lumber") return script.play(g,s);
        if (!bot.turn) {
            istringstream in(geometry(g,s));
            if (!bot.read(in)) throw runtime_error("map");
            bot.policy=selectPolicy(name);
        }
        update(bot,g,s);
        bot.bank=g.bank[s];
        return bot.orders();
    }
};
void match(Game g,long long seed,int seat,string name,string opponent) {
    Player a(name),b(opponent);
    array<string,2> orders;
    do {
        auto start=chrono::steady_clock::now();
        orders[seat]=a.play(g,seat);
        auto elapsed=chrono::steady_clock::now()-start;
        if (elapsed>chrono::milliseconds(g.turn?50:1000))
            throw runtime_error("policy exceeded turn budget");
        orders[1-seat]=b.play(g,1-seat);
    } while (!g.tick(orders));
    if (g.dead[0] || g.dead[1]) throw runtime_error("elimination");
    auto &m=g.stats[seat];
    cout<<seed<<','<<seat<<','<<name<<','<<opponent<<','<<g.score(seat)<<','<<g.score(1-seat)
        <<','<<g.turn<<','<<g.bank[seat][5]*4<<','<<m.first<<','<<m.last<<','<<m.drops
        <<','<<m.blocked<<','<<m.longest<<','<<m.idle<<','<<m.failed<<','<<m.planted
        <<','<<m.mined<<','<<m.denied<<','<<m.shared<<','<<m.fruit[2]<<'\n';
}
#ifndef TF_DIAG
int main(int argc,char **argv) {
    long long seed;
    while (cin>>seed) {
        Game g(seed);
        for (int i=1;i<argc;++i) for (int seat:{0,1})
            for (string opponent:{"base","ranked","fruit","lumber","clear","mine"})
                match(g,seed,seat,argv[i],opponent);
    }
    return 0;
}
#endif
