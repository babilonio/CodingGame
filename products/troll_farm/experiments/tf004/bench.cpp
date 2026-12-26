#include "opponents.hpp"
#define TF_DIAG
#include "../tf003/bench.cpp"
#ifdef CHALLENGER
namespace challenger {
#include "candidate.cpp"
}
struct Candidate {
    challenger::Bot bot;
    string policy;
    explicit Candidate(string name):policy(name) {}
    string play(const Game &g,int s) {
        if(!bot.turn) {
            istringstream in(geometry(g,s));
            if(!bot.read(in)) throw runtime_error("map");
            bot.configure(policy);
        }
        update(bot,g,s);
        bot.bank=g.bank[s];
        bot.foe=g.bank[1-s];
        return bot.orders();
    }
};
#endif

struct Track {
    sim::Bag bag{};
    set<int> seen;
    int age=0,revisits=0;
};
struct Monitor {
    vector<Track> tracks;
    int age=0,cycle=0,hires=0,first=0;
    void observe(const Game &g,int seat) {
        tracks.resize(g.units.size());
        for(int i=0;i<int(g.units.size());++i) {
            auto &u=g.units[i];
            if(u.side!=seat) continue;
            auto &r=tracks[i];
            if(u.bag!=r.bag) { r=Track{}; r.bag=u.bag; }
            if(!sim::total(u.bag)) continue;
            if(!r.seen.insert(u.p).second) ++r.revisits;
            age=max(age,++r.age);
            if(r.age>=24 && r.revisits>=8) cycle=1;
        }
        int crew=count_if(g.units.begin(),g.units.end(),[&](auto &u){return u.side==seat;});
        hires=crew-1;
        if(hires && !first) first=g.turn;
    }
};
template<class T>
void run(Game g,long long seed,int seat,string name,int family,T &bot) {
    sim::Rival rival(family);
    Player controlBot(family==5?"base":family==6?"ranked":"main");
    array<string,2> cmd;
    Monitor m;
    do {
        auto begin=chrono::steady_clock::now();
        cmd[seat]=bot.play(g,seat);
        if(chrono::steady_clock::now()-begin>chrono::milliseconds(g.turn?50:1000))
            throw runtime_error("timeout");
        cmd[1-seat]=family<4?rival.play(g,1-seat):controlBot.play(g,1-seat);
        bool end=g.tick(cmd);
        m.observe(g,seat);
        if(end) break;
    } while(true);
    if(g.dead[0] || g.dead[1]) throw runtime_error("elimination");
    auto &st=g.stats[seat];
    cout<<seed<<','<<seat<<','<<name<<','<<family<<','<<g.score(seat)<<','<<g.score(1-seat)
        <<','<<g.turn<<','<<g.bank[seat][5]*4<<','<<st.blocked<<','<<st.failed<<','<<st.idle
        <<','<<st.mined<<','<<g.bank[seat][4]<<','<<st.planted<<','<<st.fruit[2]<<','<<m.age
        <<','<<m.cycle<<','<<m.hires<<','<<m.first<<','<<st.shared<<','<<g.stats[1-seat].failed<<'\n';
}
#ifndef DIAGNOSTIC
int main(int argc,char **argv) {
    long long seed;
    while(cin>>seed) {
        Game start(seed);
        for(int i=1;i<argc;++i) {
            string name=argv[i];
            bool direct=name=="direct", historical=name=="historical";
            for(int seat:{0,1}) for(int family=direct?4:historical?5:0;family<(direct?5:historical?7:4);++family) {
                if(name=="baseline") {
                    Player bot("main");
                    run(start,seed,seat,name,family,bot);
                } else {
#ifdef CHALLENGER
                    Candidate bot(direct || historical?"main":name);
                    run(start,seed,seat,name,family,bot);
#else
                    throw runtime_error("qualification only");
#endif
                }
            }
        }
    }
}
#endif
