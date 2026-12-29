// CR-011 revision 10. Standalone Gold bot. Only the protocol driver changes for offline play.
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <string>
#include <vector>

namespace crown {
using namespace std;
struct Vec {
    double x=0, y=0;
    Vec operator+(Vec v) const { return {x+v.x,y+v.y}; }
    Vec operator-(Vec v) const { return {x-v.x,y-v.y}; }
    Vec operator*(double k) const { return {x*k,y*k}; }
    double sq() const { return x*x+y*y; }
    double len() const { return sqrt(sq()); }
    Vec unit() const { double d=len(); return d>1e-6 ? *this*(1/d) : Vec{1,0}; }
    Vec step(Vec to,double speed) const {
        Vec v=to-*this;
        return v.sq()<=speed*speed ? to : *this+v.unit()*speed;
    }
};
double gap(Vec a, Vec b) { return (a-b).len(); }
Vec bounds(Vec p,int r) {
    return {clamp(p.x,double(r),1920.-r),clamp(p.y,double(r),1000.-r)};
}
struct Site {
    Vec p;
    int id,r,ore,cap,kind,owner,hp,sub;
};
struct Unit { Vec p; int owner,type,hp; };
struct World {
    vector<Site> sites;
    vector<Unit> units;
    int cash=0,touch=-1;
};
enum Job { Mine, Fort, Stable, Siege };
struct Order {
    string action="WAIT", train="TRAIN";
    int site=-1;
    Job job=Mine;
    void go(Vec p) {
        p=bounds(p,30);
        action="MOVE "+to_string(lround(p.x))+" "+to_string(lround(p.y));
    }
    void build(int id,Job role) {
        action="BUILD "+to_string(id)+" "+(role==Mine?"MINE":role==Fort?"TOWER":
            role==Stable?"BARRACKS-KNIGHT":"BARRACKS-GIANT");
    }
};

const array<Vec,16> dirs=[]{
    array<Vec,16> a{};
    for(int i=0;i<16;++i) a[i]={cos(i*acos(-1.)/8),sin(i*acos(-1.)/8)};
    return a;
}();

// A short forward model of the local chase. Keep only the nearest eight
// attackers. Each depth may change heading after seeing the predicted chase.
struct Chase {
    struct Mob { Vec p; int hp=0; };
    struct State {
        Vec q,first;
        array<Mob,8> pack{};
        double cost=0;
        int direction=0;
    };
    vector<const Site*> rocks, guns, hostile;
    int n=0;

    static void separate(Vec& p, Vec center, int radius) {
        Vec d=p-center;
        if(d.sq()<radius*radius) p=center+d.unit()*(radius+1);
    }
    void advance(State& s,Vec to,int depth) const {
        s.q=bounds(to,30);
        for(int tick=0;tick<5;++tick) {
            for(int i=0;i<n;++i) {
                auto& k=s.pack[i];
                if(k.hp<=0) continue;
                if((k.p-s.q).sq()>2500) k.p=k.p.step(s.q,20);
                for(int j=0;j<i;++j) {
                    auto& z=s.pack[j];
                    if(z.hp<=0 || (k.p-z.p).sq()>=1600) continue;
                    Vec off=(k.p-z.p).unit()*(21-gap(k.p,z.p)*.5);
                    k.p=k.p+off;
                    z.p=z.p-off;
                }
                Vec delta=k.p-s.q;
                if(delta.sq()<2500) {
                    Vec force=delta.unit()*(50-delta.len());
                    k.p=k.p+force*.96;
                    s.q=s.q-force*.04;
                }
                for(auto rock:rocks) separate(k.p,rock->p,rock->r+20);
                k.p=bounds(k.p,20);
            }
            for(auto rock:rocks) separate(s.q,rock->p,rock->r+30);
            s.q=bounds(s.q,30);
        }
        double risk=0;
        for(int i=0;i<n;++i) {
            auto& m=s.pack[i];
            if(m.hp<=0) continue;
            double d=gap(m.p,s.q);
            risk+=(d<55?1100:0)+max(0.,172-d)*1.1;
            --m.hp;
        }
        double cover=-400;
        for(auto g:guns) {
            double range=g->sub-2*depth;
            double margin=range-gap(g->p,s.q);
            cover=max(cover,margin);
            // Reward overlapping fire and steer the pack through the ring.
            risk-=.46*clamp(margin+40.,0.,190.);
            int victim=-1;
            double near=range;
            for(int i=0;i<n;++i) {
                auto& m=s.pack[i];
                if(m.hp<=0) continue;
                double d=gap(g->p,m.p);
                if(d<near) {near=d;victim=i;}
            }
            if(victim>=0) {
                auto& m=s.pack[victim];
                m.hp-=3+int((range-near+g->r)/200);
                risk-=m.hp<=0?85:32;
            }
        }
        for(auto h:hostile) {
            double edge=gap(s.q,h->p)-h->sub;
            risk+=(edge<0?1600:0)+max(0.,80-edge);
        }
        // Knights outrun the Queen. Fleeing beyond tower range can save
        // a hit within this search horizon at the cost of the whole chase.
        risk-=.42*cover;
        risk+=5.0*max(0.,60-cover);
        risk+=.33*max(0.,130-min({s.q.x,s.q.y,1920-s.q.x,1000-s.q.y}));
        s.cost+=risk/(1+.24*depth);
    }
    Vec choose(Vec q,const World& w,const vector<Unit>& enemies,bool canRepair) {
        State start;
        start.q=q;
        for(auto& k:enemies) {
            if(n==8 || gap(q,k.p)>690) break;
            start.pack[n++]={k.p,k.hp};
        }
        for(auto& s:w.sites) {
            if(gap(q,s.p)<800) rocks.push_back(&s);
            if(s.kind==1) (s.owner==0?guns:hostile).push_back(&s);
        }
        array<State,4> beam{};
        beam[0]=start;
        int width=1;
        for(int depth=0;depth<4;++depth) {
            array<State,24> next{};
            int count=0;
            for(int i=0;i<width;++i) {
                for(int j=0;j<(depth?5:17);++j) {
                    State s=beam[i];
                    int heading=depth?(s.direction+16+(j-2)*2)%16:j;
                    Vec to=heading==16?q:bounds(s.q+dirs[heading]*60,30);
                    if(!depth) {
                        s.first=to;
                        if(heading==16 && canRepair) s.cost-=110;
                    }
                    s.direction=heading;
                    advance(s,to,depth);
                    next[count++]=s;
                }
            }
            width=4;
            partial_sort(next.begin(),next.begin()+width,next.begin()+count,
                         [](const State& a,const State& b){return a.cost<b.cost;});
            copy_n(next.begin(),width,beam.begin());
        }
        return beam[0].first;
    }
};

struct Memory {
    int cap=2,ore=-1;
    bool mining=false;
    array<int,4> blocked{};
    int failed=-100;
};
struct Project {
    int id=-1;
    Job job=Mine;
    double best=1e9;
    int stalls=0, deadline=0;
};
struct Player {
    int turn=0,firstBuy=0, siegeRetry=0;
    Vec home;
    vector<Memory> memory;
    Project work;

    void abandon() {
        if(work.id<0) return;
        if(work.job==Siege) siegeRetry=turn+25;
        auto& m=memory[work.id];
        m.blocked[work.job]=turn+(turn-m.failed<=30?26:18);
        m.failed=turn;
        work={};
    }
    // Search reachable next positions, preferring clear approaches over
    // pushing into the near face of an intervening site.
    Vec route(const World& w, Vec q, const Site& target) const {
        Vec best=q;
        double cost=1e9;
        for(int i=0;i<=16;++i) {
            Vec p=i==16?q.step(target.p,60):bounds(q+dirs[i]*60,30);
            if(gap(p,target.p)>=gap(q,target.p)-1) continue;
            double penalty=0;
            Vec line=target.p-p;
            for(auto& s:w.sites) {
                if(s.id==target.id) continue;
                double d=gap(p,s.p);
                penalty+=5*max(0.,s.r+30.-d);
                if(s.owner==1 && s.kind==1)
                    penalty+=10*max(0.,s.sub+60.-d);
                Vec v=s.p-p;
                double t=clamp((v.x*line.x+v.y*line.y)/max(1.,line.sq()),0.,1.);
                penalty+=max(0.,s.r+32.-gap(s.p,p+line*t))*(1-t)*1.6;
            }
            double score=line.len()+penalty;
            if(score<cost) {cost=score;best=p;}
        }
        return best;
    }

    Order play(const World& w) {
        ++turn;
        Unit me{},foe{};
        vector<Unit> threats;
        bool giantOut=false;
        for(auto& u:w.units) {
            if(u.type==2 && !u.owner) giantOut=true;
            if(u.type==-1) (u.owner?foe:me)=u;
            if(u.owner==1 && u.type==0) threats.push_back(u);
        }
        Vec q=me.p;
        if(turn==1) {home=q;memory.resize(w.sites.size());}
        sort(threats.begin(),threats.end(),[&](auto& a,auto& b){
            return (a.p-q).sq()<(b.p-q).sq();
        });
        double near=threats.empty()?3000:gap(q,threats[0].p);
        vector<const Site*> towers,ready;
        const Site* siege=nullptr;
        int wall=0;
        int income=0,bars=0,enemyTowers=0,enemyBars=0;
        int remaining=251-turn;
        const Site* here=nullptr;
        for(auto& s:w.sites) {
            auto& m=memory[s.id];
            if(s.id==w.touch) here=&s;
            if(s.ore>=0) m.ore=s.ore;
            if(s.cap>0) m.cap=s.cap;
            if(m.mining && s.kind==-1) m.blocked[Mine]=max(m.blocked[Mine],turn+13);
            m.mining=s.owner==0 && s.kind==0;
            if(m.mining) income+=s.hp;
            if(s.kind==1) {
                if(s.owner==0) towers.push_back(&s);
                else {++enemyTowers; wall+=s.hp;}
            }
            if(s.owner==0 && s.kind==2 && s.sub==2) {
                siege=&s;
                if(s.hp) giantOut=true;
            }
            if(s.kind==2 && s.sub==0) {
                if(s.owner==1) ++enemyBars;
                else {
                    ++bars;
                    if(!s.hp && remaining>=6 && gap(s.p,foe.p)-s.r-55<=(remaining-5)*100)
                        ready.push_back(&s);
                }
            }
        }
        Order o;
        sort(ready.begin(),ready.end(),[&](auto a,auto b){
            return gap(a->p,foe.p)<gap(b->p,foe.p);
        });
        int cash=w.cash;
        // A second wave can be purchased immediately on cooldown expiry if
        // cash plus five income ticks covers both. Cap the opening delay.
        // A heavy wall makes isolated Knight attacks ineffective. Reserve
        // one siege purchase only when a following wave can be financed.
        bool barrier=enemyTowers>=2 && wall>=880;
        int siegeIncome=wall>=1400 && enemyBars<=1 ? 4 : 5;
        // Avoid new siege commitments late when the remaining income
        // can only support one or two more Knight attacks.
        bool followUp=remaining>42 && (cash+(remaining-20)*income>=300 || remaining>80);
        bool fund=followUp && barrier && siege && !giantOut && income>=siegeIncome && bars;
        if(fund && cash>=140 && cash+14*income>=220) {
            o.train+=" "+to_string(siege->id);
            cash-=140;
            fund=false;
        }
        bool reserve=fund || (!firstBuy && turn<15 && income<=4 && cash+5*income<160 && near>550);
        bool synchronize=ready.size()>1 && enemyTowers>=2 && income>=5 && cash<160 &&
                         remaining>30 && cash+income*(remaining-24)>=160 && near>250;
        for(auto s:ready) {
            if(cash<80 || reserve || synchronize) break;
            cash-=80;
            o.train+=" "+to_string(s->id);
            if(!firstBuy) firstBuy=turn;
        }
        int forts=int(towers.size());
        auto can=[&](int id,Job role){return memory[id].blocked[role]<turn;};
        auto construct=[&](Job role) {
            if(work.id!=w.touch || work.job!=role) abandon();
            work={};
            o.build(w.touch,role);
            return o;
        };
        // Recheck the covering tower on arrival. A training barracks is
        // never convertible. A new Giant order requires at least 4 income.
        auto reclaim=[&](const Site& s) {
            if(turn<=110 || remaining<=30 || income>2 || !bars || forts<2 ||
               s.owner!=0 || memory[s.id].ore<45 || memory[s.id].cap<2) return false;
            if(!((s.kind==1 && forts>=3) || (&s==siege && !s.hp))) return false;
            for(auto t:towers)
                if(t!=&s && gap(t->p,s.p)<t->sub-20) return true;
            return false;
        };
        // Keep working a sheltered mine while the wave is still distant.
        if(here && forts>=2 && income<5 && remaining>25 && near>310 &&
           can(w.touch,Mine) && here->ore>=30 && here->cap>=2) {
            bool covered=false;
            for(auto t:towers)
                if(t!=here && gap(t->p,here->p)<t->sub-20) covered=true;
            bool spare=here->kind==1 && here->owner==0 && forts>=3 &&
                       here->hp<400 && income<=2;
            bool upgrade=here->owner==0 && here->kind==0 && here->hp<here->cap;
            if(covered && (here->kind==-1 || spare || upgrade)) return construct(Mine);
        }
        bool repair=here && here->owner==0 && here->kind==1 && here->hp<700 && can(w.touch,Fort);
        // Finish a short covered trip before retreating. Interrupt longer
        // trips early enough to evade a fast wave.
        bool close=work.id>=0 && gap(w.sites[work.id].p,q)<w.sites[work.id].r+95;
        if(near<430 && !(close && near>300 && forts>=2)) {
            if(here && can(w.touch,Fort) && (here->kind==-1 ||
               (here->owner==0 && here->kind==0 && (forts==0 ||
                (forts<3 && income-here->hp>=4 && near<300)))))
                return construct(Fort);
            if(repair && near>215 && here->hp<610) return construct(Fort);
            if(forts || near<200) {
                abandon();
                Vec dodge=Chase{}.choose(q,w,threats,repair);
                if(gap(q,dodge)<1 && repair) return construct(Fort);
                o.go(dodge);
                return o;
            }
        }
        if(here && here->owner==0 && here->kind==0 && here->hp<here->cap &&
           here->ore>4 && can(w.touch,Mine)) return construct(Mine);
        if(repair && !(work.id==w.touch && work.job==Mine) && here->hp<670 && (bars || w.cash<80)) return construct(Fort);
        if(remaining<=8 && me.hp>=foe.hp) {abandon();return o;}

        if(work.id>=0) {
            auto& s=w.sites[work.id];
            double d=gap(q,s.p);
            if(d+8<work.best) {work.best=d;work.stalls=0;}
            else ++work.stalls;
            bool reclaimLost=work.job==Mine && s.owner==0 && s.kind!=0 && !reclaim(s);
            if(reclaimLost || (work.job==Siege && (!barrier || income<siegeIncome || !followUp)) ||
               s.owner==1 || (work.job==Mine && !memory[s.id].ore) ||
               work.stalls>=3 || turn>work.deadline) abandon();
        }
        if(work.id<0) {
            Job need=Mine;
            if(near<430) need=Fort;
            else if(!bars && (income>=4 || turn>=11 || (enemyBars && income>=2))) need=Stable;
            else if(!forts && (bars || income>=5)) need=Fort;
            else if(!siege && turn>siegeRetry && bars && followUp && barrier && income>=siegeIncome &&
                    forts>=2 && remaining>44 && near>490) need=Siege;
            else if(forts<3 && income>=5) need=Fort;
            else if(bars<2 && (income>=9 || (turn>65 && income>=7) || cash>=160)) need=Stable;
            else if(income>=11 || remaining<22) need=Fort;

            double best=1e9;
            for(auto& s:w.sites) {
                auto& m=memory[s.id];
                Job job=need;
                double travel=max(0.,gap(q,s.p)-s.r-32);
                double cost=travel+.13*gap(s.p,home);
                if(s.owner==1) continue;
                if(need==Mine && reclaim(s)) {
                    cost-=58*m.cap+140;
                } else if(s.kind==1) {
                    if(s.hp>=540 || !bars || !income) continue;
                    job=Fort;
                    cost+=.66*s.hp+(need==Fort && forts>=3?0:450);
                    if(s.hp<145 && forts<=3 && income>=4) cost-=470;
                } else if(s.kind!=-1) continue;
                else if(job==Mine) {
                    if(m.ore==0) continue;
                    cost-=58*m.cap;
                    for(auto t:towers) if(gap(t->p,s.p)<t->sub) cost-=85;
                } else if(job==Stable || job==Siege) {
                    if(job==Siege && travel>390) continue;
                    cost+=(job==Siege?.45:.78)*gap(s.p,foe.p);
                    if(m.cap>=3) cost+=70;
                } else {
                    cost+=.29*gap(s.p,foe.p);
                    if(forts>=3) cost+=490;
                    if(!towers.empty()) {
                        double link=3000;
                        for(auto t:towers) link=min(link,gap(t->p,s.p));
                        cost+=.66*max(0.,link-300);
                    }
                }
                if(!can(s.id,job) || (job==Stable && remaining<8+travel/60)) continue;
                // Don't set off on trips that a visible wave is likely to
                // interrupt. Compare its time to the destination with ours.
                if(forts>=2 && income>=3 && bars && travel>60) {
                    double window=ceil(travel/60);
                    bool contested=false;
                    for(auto& k:threats) {
                        if(k.hp>window && gap(k.p,s.p)<100*window+425) contested=true;
                    }
                    for(auto& barracks:w.sites) {
                        if(barracks.owner!=1 || barracks.kind!=2 || barracks.sub || !barracks.hp) continue;
                        if(barracks.hp+(gap(barracks.p,s.p)-520)/100<window) contested=true;
                    }
                    if(contested || window+6>remaining) continue;
                }
                // A fresh Knight batch can appear right next to a forward
                // project even when the map is clear at departure.
                if(bars && forts && job!=Fort) {
                    bool exposed=true;
                    for(auto t:towers) if(gap(s.p,t->p)<t->sub) exposed=false;
                    if(exposed) {
                        bool spawnRisk=false;
                        for(auto& b:w.sites)
                            if(b.owner==1 && b.kind==2 && !b.sub &&
                               gap(b.p,s.p)<b.r+480) spawnRisk=true;
                        if(spawnRisk) continue;
                    }
                }
                bool unsafe=false;
                for(auto& h:w.sites) if(h.kind==1 && h.owner==1 && gap(h.p,s.p)<h.sub+65)
                    unsafe=true;
                if(!unsafe && cost<best) {
                    best=cost;
                    work={s.id,job,1e9,0,turn+int(ceil(travel/60))+3};
                }
            }
        }
        if(work.id<0) return o;
        if(work.id==w.touch) return construct(work.job);
        auto& goal=w.sites[work.id];
        Vec dest=route(w,q,goal);
        if(gap(dest,q)<1) {abandon();return o;}
        o.go(dest);
        o.site=work.id;
        o.job=work.job;
        return o;
    }
};
} // namespace crown

#ifndef CR011_OFFLINE
int main() {
    using namespace crown;
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    Player bot;
    World w;
    int n;
    if(!(cin>>n)) return 0;
    w.sites.resize(n);
    for(int i=0;i<n;++i) {
        int id;
        cin>>id;
        auto& s=w.sites.at(id);
        s.id=id;
        cin>>s.p.x>>s.p.y>>s.r;
    }
    while(cin>>w.cash>>w.touch) {
        for(int i=0;i<n;++i) {
            int id;
            cin>>id;
            auto& s=w.sites.at(id);
            cin>>s.ore>>s.cap>>s.kind>>s.owner>>s.hp>>s.sub;
        }
        int count;
        cin>>count;
        w.units.resize(count);
        for(auto& u:w.units) cin>>u.p.x>>u.p.y>>u.owner>>u.type>>u.hp;
        if(!cin) break;
        Order o=bot.play(w);
        cout<<o.action<<'\n'<<o.train<<endl;
    }
}
#endif
