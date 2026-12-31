// LOCM 1.0, single lane. State is reconstructed from each observation.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <string>
#include <vector>
using namespace std;
enum Ability { B=1, C=2, D=4, G=8, L=16, W=32 };
struct Card {
    int id, type, cost, a, d, k, own, foe, draw, number;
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
            int loc;
            string keys;
            if(!(cin>>c.number>>c.id>>loc>>c.type>>c.cost>>c.a>>c.d>>keys
                 >>c.own>>c.foe>>c.draw)) return false;
            for(int j=0;j<6;++j) if(keys[j]!='-') c.k |= 1<<j;
            if(loc==0) hand[count++]=c;
            else (loc==1?s.us:s.them).add(c,loc==1);
        }
        s.mask=(1<<count)-1;
        return true;
    }
};

// Greedy picks would overweight cards whose usefulness ends after the opener.
// These priors combine three draw windows from calibration-only self-play.
struct Draft {
    int cheap=0, mid=0, high=0, large=0, green=0, removal=0, items=0;
    int carriers=0, guards=0, hard=0, finish=0;
    int battle=0;
    bool second=false;
    int rate(Card x, int turn) const {
        static constexpr int value[161]={0,
              4,-12,  5, -5,  0,  0, 38,  9,  5,-14,
              4,  0, -1,-19,  4,-12,  8, 18, 12,-15,
              9, -2, 14,-20, -8,  0, -3, -3,  8,  0,
            -12,  6,  8,-11,-23,-16, 22,  4, -6, -5,
             -5,-16, -8, 28,-10, -1,  2, 30, 26, 12,
             33, 21, 20, 17,-36, -5,-17,  0, 12, -8,
             16, 12,-18, 12, 35, 24, 25, 45, 16,  4,
            -10,  1,  0, -4, 10, -7,  8,  1, 12, 21,
              7, 19,  1,  9,  1, -5,  0,  2,-15,  1,
             -6,-35, -2, -7, 11,  8, -3, -4, 13, -8,
             -7,-14, 14,  1,  3,  7,-22,-17, 12,-45,
             11, -1,-28, 10, 16, 28,-19, -3, -3,  1,
             -1,  1,-14,-21, -2, -7, -6,  3,  8, -7,
            -14, -5,  8, -7,  5,-10, -1,-39, 28,-28,
             21,  3,-37, 15,  5,  1,  7, 16,-18, 12,
             28,  1,-43,-38,  6,-39, -7, 10, -1,-47,
        };
        int v=value[x.number];
        if(x.type) {
            v-=max(0,items-5)*7 + (items*4>turn+4?6:0);
            if(x.type==1) {
                v-=green*5;
                v+=min(7,carriers);
                if(x.has(L|W)) v+=7;
            } else {
                if(x.d<0) v+=removal<5?10:4;
                if(x.number==151 || x.number==148 || x.number==141) v+=5;
                if(x.type==3 && !x.d) v-=10;
            }
        } else {
            if(x.cost<=2 && x.a) {
                int target=second?9:8;
                v+=(cheap<target?6:0)-max(0,cheap-target)*4;
                if(turn>=12 && cheap*30<turn*target) v+=8;
                if(x.has(W|L)) v+=6;
            }
            if(x.cost>=3 && x.cost<=4) v+=mid<7?3:0;
            if(x.cost>=5) v+=high<8?4:0;
            if(x.cost>=6) v-=max(0,high-8)*4;
            if(x.cost>=8) v-=max(0,large-2)*8;
            if(x.cost>=10) v-=large*3;
            if(x.has(G) && guards<6) v+=7;
            if(x.number==116 || x.number==53 || x.number==82) v+=8;
            if(x.cost>=5 && x.a>=5 && x.d>=5) v+=4;
            if(x.has(L|W)) v+=3;
            if(x.has(C) && x.has(L)) v+=6;
            if(x.has(D)) v+=3;
            if(x.a==0) v-=12;
        }
        return v+4*x.draw;
    }
    int pick(const Frame& f) {
        int turn=f.s.me.deck;
        if(!turn) *this=Draft{};
        second=f.s.enemy.deck>turn;
        int best=0;
        for(int i=0;i<3;i++) {
            Card c=f.hand[i];
            hard+=c.number==151 || c.number==53;
            finish+=c.has(C) && c.a>=4;
            if(rate(c,turn)>rate(f.hand[best],turn)) best=i;
        }
        Card c=f.hand[best];
        if(!c.type) {
            cheap+=c.cost<=2 && c.a;
            mid+=c.cost>=3 && c.cost<=4;
            high+=c.cost>=5;
            large+=c.cost>=8;
            carriers+=c.has(W|L|C|D);
            guards+=c.has(G);
        } else {
            items++;
            green+=c.type==1;
            removal+=c.type>=2 && c.d<0;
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

struct Material {
    int value=0, power=0, ready=0, guard=0, peak=0;
    explicit Material(const Board& b) {
        for(int i=0;i<b.n;++i) {
            const Unit& u=b.u[i];
            int a=u.a, d=u.d;
            int v=16*a+10*d+12+u.has(W)*(27+10*a)+u.has(G)*(9+2*d)
                  +u.has(D)*4*a+u.has(B)*3+(u.has(L)&&a?max(16,71-7*a):0);
            if(!a) v/=2;
            if(u.has(G)) guard+=d+4*u.has(W);
            peak=max(peak,v);
            power+=a;
            value+=v;
            if(u.ready) ready+=a;
        }
    }
};

// Java checks the empty deck before the hand cap on each draw. Reaching
// eight cards with cards still in deck cancels the rest of the batch.
int fatigue(Hero h,int held) {
    if(h.draw<=h.deck || h.deck>8-held) return h.hp;
    return max(0,h.rune-5*(h.draw-h.deck-1));
}

int safety(int hp) {
    return hp+3*min(hp,14)+12*min(hp,6);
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
    const Draft& draft;
    // Values indexed by remaining hand mask. Burn is a next-turn estimate,
    // optimistically assuming a path to face and a suitable buff target.
    struct Reserve { int burn=0,value=0; };
    Reserve hand[256]{};

    void prepare() {
        int now=f.s.me.mana, next=min(now+1,12);
        for(int mask=1;mask<=f.s.mask;mask++) {
            int i=__builtin_ctz(mask);
            const Card& c=f.hand[i];
            auto& r=hand[mask];
            r=hand[mask^(1<<i)];
            int count=__builtin_popcount(mask);
            // Preserve flexible answers until they remove a real threat.
            r.value+=(count>=7?12:count>=5?31:47)+
                     39*(c.type==2 || c.number==53)+20*(c.type==1);
            if(c.number==151) r.value+=57;
            if(c.cost>=6 && now>=5) r.value+=16;
            if(c.number==139 || c.number==116) r.value+=35;
            if(!c.type && c.cost<=1 && !c.has(L)) r.value-=15;
            int mana=0, damage=0;
            for(int j=0;j<f.count;j++) if(mask>>j&1) {
                const Card& x=f.hand[j];
                int hit=-x.foe;
                if(x.type==3) hit-=x.d;
                if(x.type==1 || (!x.type && x.has(C))) hit+=x.a;
                if(hit>0) mana+=x.cost,damage+=hit;
                r.burn=max(r.burn,hand[mask^(1<<j)].burn);
            }
            if(mana<=next) r.burn=max(r.burn,damage);
        }
    }

    int evaluate(const State& s,int& reach) const {
        Material us(s.us), them(s.them);
        int hp=fatigue(s.enemy,f.hidden);
        int threat=max(0,them.power-us.guard);
        int possible=max(0,us.power-them.guard);
        int extra=min(s.enemy.draw-f.s.enemy.draw,
                      max(0,min(s.enemy.deck,8-f.hidden)-f.s.enemy.draw));
        int left=__builtin_popcount(s.mask);
        int draw=min({s.me.draw,8-left,s.me.deck});
        int value=us.value-them.value-8*them.power+safety(s.me.hp)-safety(hp)
                 +hand[s.mask].value+102*draw-135*extra;
        // First player can match a two-drop. Keep the bonus for a three
        // when there isn't another two, if the smaller play is competitive.
        if(draft.second && draft.battle<=3 && s.me.mana && f.s.me.mana==draft.battle+1) {
            bool bridge=false,normal=false;
            for(int i=0;i<f.count;++i) if(s.mask>>i&1 && !f.hand[i].type) {
                bridge |= f.hand[i].cost==f.s.me.mana+1;
                normal |= f.hand[i].cost==f.s.me.mana;
            }
            value+=bridge&&!normal?35:10;
        }
        // Shared draft supplies plausible hard removal and burst, not
        // knowledge of the opponent's hand.
        if(draft.hard && f.hidden+s.enemy.draw>1 && s.enemy.mana>=3)
            value-=min(4,draft.hard)*max(0,us.peak-120)/18;
        // At low health, exposed Ward and Guard count more than raw defense.
        if(s.me.hp<=12) value+=min(9,us.guard)*5;
        if(!hp) value+=50000;
        if(threat>=s.me.hp) value-=400;
        else value-=19*max(0,threat+3+min(3,draft.finish)-s.me.hp);
        if(fatigue(s.me,left)==0) value-=3000;
        else if(fatigue(s.me,left)<s.me.hp) value-=55*(s.me.draw-s.me.deck);
        if(hp<s.enemy.hp) value+=20*(s.enemy.draw-s.enemy.deck);
        if(possible+hand[s.mask].burn>=hp) value+=42;
        reach=us.ready-hp-them.guard;
        for(int i=0;i<f.count;++i) if(s.mask>>i&1 && f.hand[i].cost<=s.me.mana) {
            const Card& x=f.hand[i];
            if(x.type==3) reach-=x.d;
            if(x.type==1 || (!x.type && x.has(C))) reach+=x.a;
            reach-=x.foe;
        }
        return value;
    }

    // Opponent maximizes over attack sequences, including stopping early to
    // deny our rune draws. Search only observable cards. Bound each reply tree
    // separately so a wide board cannot starve the other finalists.
    int after(const State& r,int left,int burn) const {
        if(r.enemy.hp<=0 || !fatigue(r.enemy,left)) return -30000;
        Material us(r.them), them(r.us);
        int own=fatigue(r.enemy,left);
        int bonus=min({r.enemy.draw,8-left,r.enemy.deck});
        int v=us.value-them.value+safety(own)-safety(r.me.hp)+80*bonus;
        int surplus=us.power+burn-them.guard-r.me.hp;
        if(surplus>=0) v+=58+8*min(10,surplus);
        if(own<=4 && f.hidden+r.me.draw) v-=55;
        return v;
    }
    int minimize(const State& r,int left,int burn,int& budget) const {
        int worst=after(r,left,burn);
        if(!r.them.guarded() && Material(r.us).ready>=r.enemy.hp) return -30000;
        if(worst<=-30000) return worst;
        attacks(r,[&](Move m) {
            if(budget<=0 || worst<=-30000 || !r.us.u[m.src].a) return;
            --budget;
            State t=r;
            fight(t,m.src,m.dst);
            worst=min(worst,minimize(t,left,burn,budget));
        });
        return worst;
    }
    int finalScore(const Node& n) const {
        State r=n.s;
        if(!fatigue(r.enemy,f.hidden)) return n.score;
        swap(r.me,r.enemy);
        swap(r.us,r.them);
        for(int i=0;i<r.us.n;++i) r.us.u[i].ready=true;
        r.me.hp=fatigue(r.me,f.hidden);
        int left=__builtin_popcount(r.mask), burn=hand[r.mask].burn, budget=240;
        int before=after(r,left,burn);
        int worst=minimize(r,left,burn,budget);
        return n.score+worst-before;
    }
    string run() {
        prepare();
        Node root{};
        root.s=f.s;
        root.s.me.draw=1; // The first header reports draws already taken.
        root.score=evaluate(root.s,root.reach);
        vector<Node> beam{root}, next, finals{root};
        next.reserve(4096);
        array<uint64_t,32768> table{};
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
                    if(++nodes>18000) {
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
            size_t keep=min<size_t>(74,next.size());
            partial_sort(next.begin(),next.begin()+keep,next.end(),rank);
            size_t width=min<size_t>(keep+16,next.size());
            partial_sort(next.begin()+keep,next.begin()+width,next.end(),[&](const Node& a,const Node& b){
                return a.reach!=b.reach?a.reach>b.reach:rank(a,b);
            });
            next.resize(width);
            beam.swap(next);
            for(size_t i=0;i<min<size_t>(16,keep);++i) finals.push_back(beam[i]);
        }
        size_t n=min<size_t>(56,finals.size());
        partial_sort(finals.begin(),finals.begin()+n,finals.end(),rank);
        int best=-1000000;
        Path answer{};
        for(size_t i=0;i<n;++i) {
            const Node& node=finals[i];
            int score=finalScore(node);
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
        else {
            ++draft.battle;
            // Each player's 51st battle turn forces empty-deck draws.
            if(draft.battle>=50) f.s.me.deck=0;
            if(draft.battle+draft.second>=51) f.s.enemy.deck=0;
            cout<<Search{f,draft}.run();
        }
        cout<<'\n'<<flush;
    }
}
#endif
