// LOCM 1.0, single lane. State is reconstructed from each observation.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <string>
#include <vector>
using namespace std;
using Clock = chrono::steady_clock;
enum Ability { B=1, C=2, D=4, G=8, L=16, W=32 };
struct Card {
    int id, type, cost, a, d, k, own, foe, draw;
    bool has(int bit) const { return k & bit; }
};
struct Hero {
    int hp, mana, deck, rune, draw;
    void change(int delta) {
        hp += delta;
        while (delta < 0 && rune && hp <= rune) {
            rune -= 5;
            ++draw;
        }
    }
};
struct Unit {
    int id, a, d, k;
    bool ready, spent;
    bool has(int bit) const { return k & bit; }
    int hit(int amount, bool lethal=false) {
        if (has(W) && amount>0) {
            k &= ~W;
            return 0;
        }
        d -= amount;
        if (lethal && amount>0) d=0;
        return amount;
    }
};
struct Board {
    Unit u[6];
    int n;
    void add(Card c, bool ready) { u[n++]={c.id,c.a,c.d,c.k,ready,false}; }
    void prune(int i) {
        if (u[i].d<=0) u[i]=u[--n];
    }
    bool guarded() const {
        for(int i=0;i<n;++i) if(u[i].has(G)) return true;
        return false;
    }
};
struct State {
    Hero me, enemy;
    Board us, them;
    int mask;
};
struct Frame {
    State s{};
    Card hand[8]{};
    int count=0, hidden=0;
    bool read() {
        for(Hero* p : {&s.me,&s.enemy})
            if(!(cin>>p->hp>>p->mana>>p->deck>>p->rune>>p->draw)) return false;
        int n;
        cin>>hidden>>n;
        string line;
        getline(cin,line);
        while(n-->0) getline(cin,line);
        cin>>n;
        while(n-->0) {
            Card c{};
            int number,loc;
            string keys;
            if(!(cin>>number>>c.id>>loc>>c.type>>c.cost>>c.a>>c.d>>keys
                 >>c.own>>c.foe>>c.draw)) return false;
            for(int j=0;j<6;++j) if(keys[j]!='-') c.k |= 1<<j;
            if(loc==0) hand[count++]=c;
            else (loc==1?s.us:s.them).add(c,loc==1);
        }
        s.mask=(1<<count)-1;
        return true;
    }
};

struct Draft {
    int curve[6]{}, types[4]{}, low=0, guards=0, carriers=0, draws=0;
    double rate(Card x, int turn) const {
        int c=x.cost, a=x.a, d=x.d, b=min(c,5);
        double effects=0.46*x.own-0.8*x.foe+(draws<5?3.3:2.4)*x.draw;
        if(x.type) {
            double v=0;
            if(x.type==1) {
                v=1.6*a+0.88*d+3.9*x.has(W)+3.6*x.has(L)+1.4*x.has(G)
                  +1.8*x.has(D)+0.4*x.has(B)+1.0*x.has(C);
                v+=min(1.6,0.28*carriers);
            } else {
                v=-0.95*a+1.67*min(6,-d)+1.8*x.has(W)+0.8*x.has(G);
                if(x.type==3) v+=1.2-0.25*d;
            }
            int items=turn-types[0];
            return (v+effects+1.1)/(c+2)*10-0.38*c
                   -max(0,items-3)*1.8-2*max(0,types[1]-2)*(x.type==1)
                   -(items*4>turn+2?4:0);
        }
        double value=1.55*a+0.97*d+1.55+effects+0.38*(d>=3)+0.4*(d>=4);
        value+=x.has(W)*(2.2+0.72*a)+x.has(L)*(4.5-0.35*a+0.33*d)
              +x.has(G)*((guards<6?1.55:1.0)+0.13*d)+x.has(B)*0.46
              +x.has(C)*(1.05+0.75*a+1.6*x.has(L))+x.has(D)*(0.85*a+0.25*d);
        if(!a) value-=2.2;
        if(x.has(W)||x.has(D)||x.has(C)) value+=min(1.5,types[1]*0.55);
        const int targets[]={2,4,7,6,5,6};
        double score=10*value/(c+2.25)-0.58*c;
        score+=c<=2 && low<10 ? 2.4 : 0;
        score+=c<=1 && curve[0]+curve[1]<4 ? 1.6 : 0;
        score+=c==3 && curve[3]<5 ? 1.4 : 0;
        score-=max(0,curve[b]+1-targets[b])*1.9;
        if(c>=7) score-=1.5;
        if(turn>=14 && c<=3 && curve[b]*30<targets[b]*turn) score+=2.2;
        return score;
    }
    int pick(const Frame& f) {
        int turn=f.s.me.deck;
        if(!turn) *this=Draft{};
        int best=0;
        for(int i=1;i<3;++i)
            if(rate(f.hand[i],turn)>rate(f.hand[best],turn)) best=i;
        Card c=f.hand[best];
        ++types[c.type];
        draws+=c.draw;
        if(!c.type) {
            ++curve[min(5,c.cost)];
            low+=c.cost<=2;
            guards+=c.has(G);
            carriers+=c.has(W|D|C);
        }
        return best;
    }
};

enum Op { Summon, Use, Attack };
struct Move { Op op; int src,dst; };
struct Order {
    Op op;
    int a,b;
    string str() const {
        if(op==Summon) return "SUMMON "+to_string(a);
        return (op==Use?"USE ":"ATTACK ")+to_string(a)+" "+to_string(b);
    }
};
struct Path {
    Order orders[22];
    int n;
    string str() const {
        string line;
        for(int i=0;i<n;++i) {
            if(i) line+=";";
            line+=orders[i].str();
        }
        return line.empty()?"PASS":line;
    }
};

template<class Emit>
void attacks(const State& s, Emit emit) {
    bool guard=s.them.guarded();
    for(int i=0;i<s.us.n;++i) if(s.us.u[i].ready) {
        if(!guard) emit(Move{Attack,i,-1});
        for(int j=0;j<s.them.n;++j)
            if(!guard || s.them.u[j].has(G)) emit(Move{Attack,i,j});
    }
}
template<class Emit>
void moves(const State& s,const Frame& f,Emit emit) {
    attacks(s,emit);
    for(int i=0;i<f.count;++i) if(s.mask & (1<<i)) {
        const Card& c=f.hand[i];
        if(c.cost>s.me.mana) continue;
        if(!c.type) {
            if(s.us.n<6) emit(Move{Summon,i,-1});
        } else {
            if(c.type==3) emit(Move{Use,i,-1});
            for(int j=0;j<(c.type==1?s.us.n:s.them.n);++j) emit(Move{Use,i,j});
        }
    }
}
Order fight(State& s, int i,int j) {
    Unit& x=s.us.u[i];
    int id=x.id, target=-1, damage=x.a;
    x.spent=true;
    x.ready=false;
    if(j==-1) s.enemy.change(-damage);
    else {
        Unit& y=s.them.u[j];
        target=y.id;
        int before=y.d;
        damage=y.hit(x.a,x.has(L));
        x.hit(y.a,y.has(L));
        if(x.has(B)) s.enemy.change(min(0,before-damage));
        s.them.prune(j);
    }
    if(x.has(D)) s.me.change(damage);
    s.us.prune(i);
    return {Attack,id,target};
}
Order play(State& s,const Frame& f,Move m) {
    if(m.op==Attack) return fight(s,m.src,m.dst);
    Card c=f.hand[m.src];
    s.mask ^= 1<<m.src;
    s.me.mana-=c.cost;
    s.me.change(c.own);
    s.me.draw+=c.draw;
    int target=-1;
    if(!c.type) s.us.add(c,c.has(C));
    else if(m.dst==-1) c.foe+=c.d;
    else {
        Board& board=c.type==1?s.us:s.them;
        Unit& t=board.u[m.dst];
        target=t.id;
        if(c.type==1) {
            t.k |= c.k;
            if(c.has(C) && !t.spent) t.ready=true;
        } else t.k &= ~c.k;
        t.a=max(0,t.a+c.a);
        t.hit(-c.d);
        board.prune(m.dst);
    }
    s.enemy.change(c.foe);
    return {m.op,c.id,target};
}

int worth(const Unit& u) {
    int a=u.a,d=u.d;
    return 17*a+8*d+13+u.has(W)*(24+9*a)+u.has(G)*(13+2*d)
           +u.has(D)*7*a+u.has(B)*4+(u.has(L)&&a?max(10,58-6*a):0);
}
struct Material {
    int power=0, value=0, guard=0, ready=0;
    explicit Material(const Board& b) {
        for(int i=0;i<b.n;++i) {
            Unit u=b.u[i];
            value+=worth(u);
            power+=u.a;
            if(u.has(G)) guard+=u.d+3*u.has(W);
            if(u.ready) ready+=u.a;
        }
    }
};
int life(int hp) { return 5*hp+6*min(hp,15)+6*min(hp,7); }
int fatigue(Hero h) {
    if(h.draw<=h.deck) return h.hp;
    return max(0,h.rune-5*(h.draw-h.deck-1));
}
// Board-only counterplay. Try both trading for material and clearing a
// route to face. Include Ward, retaliation and Drain in every response.
int counter(State s,bool race) {
    swap(s.me,s.enemy);
    swap(s.us,s.them);
    for(int i=0;i<s.us.n;++i) s.us.u[i].ready=true;
    int initial=Material(s.them).value-Material(s.us).value+life(s.enemy.hp)-life(s.me.hp);
    for(int depth=0;depth<6;++depth) {
        int best=0;
        Move next{};
        attacks(s,[&](Move m){
            Unit x=s.us.u[m.src];
            int score=0;
            if(m.dst<0) score=x.a*(race?100:10)+x.has(D)*x.a*5;
            else {
                Unit y=s.them.u[m.dst];
                int given=y.hit(x.a,x.has(L));
                x.hit(y.a,y.has(L));
                score=worth(s.them.u[m.dst])-worth(s.us.u[m.src])
                     +(x.d>0?worth(x):0)-(y.d>0?worth(y):0)+given*x.has(D)*6;
                if(race && y.has(G)) score+=300-15*x.a+50*(y.d<=0);
            }
            if(score>best) { best=score; next=m; }
        });
        if(!best) break;
        fight(s,next.src,next.dst);
        if(s.enemy.hp<=0) return 30000;
    }
    int after=Material(s.them).value-Material(s.us).value+life(s.enemy.hp)-life(s.me.hp);
    return max(0,initial-after);
}

uint64_t mix(uint64_t x) {
    x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL;
    return x^(x>>31);
}
uint64_t key(const State& s) {
    uint64_t k=s.mask;
    for(const Hero* h:{&s.me,&s.enemy})
        k=mix(k*65537+h->hp*1024+h->draw*32+h->rune);
    for(const Board* b:{&s.us,&s.them})
        for(int i=0;i<b->n;++i) {
            Unit u=b->u[i];
            k^=mix((((uint64_t(u.id)*256+u.a)*256+u.d)*64+u.k)*4+2*u.ready+u.spent);
        }
    return k;
}
struct Node {
    State s;
    Path path;
    int score, reach;
    uint64_t hash;
};
struct Search {
    const Frame& f;
    Clock::time_point deadline;
    int evaluate(const State& s, int& reach) const {
        Material us(s.us), them(s.them);
        int hp=fatigue(s.enemy);
        int threat=max(0,them.power-us.guard);
        int possible=max(0,us.power-them.guard);
        int extra=min(s.enemy.draw-f.s.enemy.draw,max(0,8-f.hidden-f.s.enemy.draw));
        int left=__builtin_popcount(s.mask);
        int draw=min(s.me.draw,8-left);
        int value=us.value-them.value-7*them.power+life(s.me.hp)-life(hp)
                 +17*left+34*draw-23*extra;
        if(!hp) value+=50000;
        if(threat>=s.me.hp) value-=600;
        else value-=12*max(0,threat+4-s.me.hp);
        if(possible>=hp) value+=45+4*min(12,possible-hp);
        if(possible-them.power>=hp) value+=65;
        if(fatigue(s.me)==0) value-=3000;
        reach=us.ready-hp-them.guard;
        return value;
    }
    string run() {
        Node root{};
        root.s=f.s;
        root.s.me.draw=1; // The first header reports draws already taken.
        root.score=evaluate(root.s,root.reach);
        vector<Node> beam{root}, next, finals{root};
        next.reserve(4096);
        array<uint64_t,8192> table{};
        auto rank=[](const Node& a,const Node& b) {
            return a.score!=b.score?a.score>b.score:a.hash>b.hash;
        };
        int nodes=0;
        bool stop=false;
        for(int depth=0;depth<22 && !beam.empty() && !stop;++depth) {
            next.clear();
            for(const Node& parent:beam) {
                moves(parent.s,f,[&](Move m) {
                    if(stop) return;
                    if(++nodes>12500 || (!(nodes%128) && Clock::now()>=deadline)) {
                        stop=true;
                        return;
                    }
                    State s=parent.s;
                    Order action=play(s,f,m);
                    if(s.enemy.hp<=0) {
                        Node win=parent;
                        win.path.orders[win.path.n++]=action;
                        win.score=1000000;
                        finals.push_back(win);
                        stop=true;
                        return;
                    }
                    if(s.me.hp<=0) return;
                    uint64_t h=key(s);
                    auto& slot=table[h%table.size()];
                    if(slot==h) return;
                    slot=h;
                    Node& n=next.emplace_back(parent);
                    n.s=s;
                    n.hash=h;
                    n.path.orders[n.path.n++]=action;
                    n.score=evaluate(s,n.reach);
                });
                if(stop) break;
            }
            if(finals.back().score==1000000) return finals.back().path.str();
            // Reserve part of the beam for damage lines, including sequences
            // that sacrifice material to clear the last Guard.
            size_t keep=min<size_t>(46,next.size());
            partial_sort(next.begin(),next.begin()+keep,next.end(),rank);
            size_t width=min<size_t>(keep+12,next.size());
            partial_sort(next.begin()+keep,next.begin()+width,next.end(),[&](const Node& a,const Node& b){
                return a.reach!=b.reach?a.reach>b.reach:rank(a,b);
            });
            next.resize(width);
            beam.swap(next);
            for(size_t i=0;i<min<size_t>(10,keep);++i) finals.push_back(beam[i]);
        }
        size_t n=min<size_t>(42,finals.size());
        partial_sort(finals.begin(),finals.begin()+n,finals.end(),rank);
        int best=-1000000;
        Path answer{};
        for(size_t i=0;i<n;++i) {
            const Node& node=finals[i];
            if(i && i%4==0 && Clock::now()>=deadline) break;
            int reply=fatigue(node.s.enemy)?max(counter(node.s,false),counter(node.s,true)):0;
            int score=node.score-3*reply/4;
            if(score>best) { best=score; answer=node.path; }
        }
        return answer.str();
    }
};

#ifndef LOCM_SPARRING
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    Draft draft;
    for(;;) {
        Frame f;
        if(!f.read()) break;
        if(!f.s.me.mana) cout<<"PICK "<<draft.pick(f);
        else if(f.s.me.hp<=0) cout<<"PASS";
        else cout<<Search{f,Clock::now()+chrono::milliseconds(32)}.run();
        cout<<'\n'<<flush;
    }
}
#endif
