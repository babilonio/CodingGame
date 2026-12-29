// CR-016: Queen and barracks contacts in the bounded raid search. R11 remains the control in mode 0.
// Retain more search depth on GCC judges that omit optimization flags.
// The deadline also applies when this hint is ignored or unavailable.
#if defined(__GNUC__) && !defined(__clang__) && !defined(__OPTIMIZE__) && !defined(CR014_NO_OPT)
#pragma GCC push_options
#pragma GCC optimize("O2")
#define CR014_POP_OPTIONS
#endif
#include <chrono>
#include <cstdint>
#ifndef CR014_BUDGET_US
#define CR014_BUDGET_US 18000
#endif
#ifndef CR012_MODE
#define CR012_MODE 2
#endif
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <string>
#include <vector>

namespace crown {
using Clock = std::chrono::steady_clock;
#ifdef CR014_TRACE
int completedDepth=-1;
#endif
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
        for(int depth=0;depth<8;++depth) {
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

// The raid planner compares all roots at the same completed depth.
// Oversized inputs use the R11 chase.
// A root is never pruned in favour of another root, so escape and diversion
// headings survive even when an early repair has a better immediate score.
struct RaidChoice {
    // 0 = move, 1 = wait, 2 = build.
    int action=1,site=-1,heading=16;
    Job job=Mine;
    Vec to;
    bool valid=false;
};
struct RaidPlanner {
    static constexpr int maxSites=32,maxMobs=12;
    struct Mob { Vec p; int hp=0; };
    struct State {
        Vec q,foe;
        array<Site,maxSites> sites{};
        array<Mob,maxMobs> pack{};
        int ns=0,n=0,hp=0,foeHp=0,direction=0;
        double cost=0;
        RaidChoice first;
    };

    const vector<Memory>* memory=nullptr;
    int turn=0,initialHp=0;

    // Geometry never changes in a rollout. Each 64px bin covers every site
    // whose expanded rectangle intersects it, including at the board edges.
    array<uint32_t,30> xs{};
    array<uint32_t,16> ys{};
    bool indexed=false;
    static int bin(double x,int last) {return clamp(int(x/64),0,last);}
    void indexSites(const State& s) {
        xs.fill(0); ys.fill(0);
        for(int i=0;i<s.ns;++i) {
            const auto& site=s.sites[i];
            int r=site.r+30;
            for(int j=bin(site.p.x-r,29);j<=bin(site.p.x+r,29);++j) xs[j]|=1u<<i;
            for(int j=bin(site.p.y-r,15);j<=bin(site.p.y+r,15);++j) ys[j]|=1u<<i;
        }
        indexed=true;
    }
    void collide(Vec& p,const State& s,int body) const {
        auto nearby=[&] {
            if(!indexed) return s.ns==32 ? ~0u : (1u<<s.ns)-1;
            return xs[bin(p.x,29)] & ys[bin(p.y,15)];
        };
        uint32_t mask=nearby();
        while(mask) {
            int j=__builtin_ctz(mask);
            mask&=mask-1;
            auto& site=s.sites[j];
            int radius=site.r+body;
            Vec d=p-site.p;
            if(d.sq()<(radius-1e-6)*(radius-1e-6)) {
                p=site.p+d.unit()*(radius+1.0);
                // A push can enter a new bin. Resume in original site order.
                mask=nearby() & ((~1u)<<j);
            }
        }
    }
    static void clear(Site& s) {
        s.kind=-1; s.owner=-1; s.hp=0; s.sub=-1;
    }
    int contact(const State& s) const {
        int id=-1;
        for(int i=0;i<s.ns;++i) {
            auto& site=s.sites[i];
            if(gap(s.q,site.p)>=site.r+35) continue;
            if(id>=0) return -1;
            id=site.id;
        }
        return id;
    }
    bool allowed(int id,Job job) const {
        return id>=0 && id<int(memory->size()) && (*memory)[id].blocked[job]<turn;
    }
    // Match revision 11's emergency conversion rule in the projected state.
    static bool canReplaceMine(const State& s,int id) {
        int forts=0,otherIncome=0;
        for(int i=0;i<s.ns;++i) {
            const auto& site=s.sites[i];
            if(site.owner!=0) continue;
            if(site.kind==1) ++forts;
            if(site.kind==0 && i!=id) otherIncome+=site.hp;
        }
        if(!forts) return true;
        if(forts>=3 || otherIncome<4) return false;
        for(int i=0;i<s.n;++i)
            if(s.pack[i].hp>0 && (s.pack[i].p-s.q).sq()<300*300) return true;
        return false;
    }
    int buildsAt(const State& s,RaidChoice* out) const {
#if CR012_MODE < 2
        (void)s; (void)out; return 0;
#else
        int count=0,id=contact(s);
        if(id<0) return 0;
        auto& site=s.sites[id];
        if(site.owner!=1 && allowed(id,Fort) &&
           (site.kind==-1 || (site.owner==0 && site.kind==0 && canReplaceMine(s,id)) ||
            (site.owner==0 && site.kind==1 && site.hp<800))) {
            out[count++]={2,id,16,Fort,s.q,true};
        }
        // Do not tear down a tower for a mine during a raid; apart from being
        // unsafe, that permits Mine/Tower oscillation without a project trip.
        if(site.owner!=1 && site.ore>0 && site.cap>0 && allowed(id,Mine) &&
           (site.kind==-1 || (site.owner==0 && site.kind==0 && site.hp<site.cap))) {
            out[count++]={2,id,16,Mine,s.q,true};
        }
        return count;
#endif
    }
    // A movement fifth advances the whole pack before any contacts.
    // In a sweep, bodies are visited first as movers and again as targets.
    static void push(Vec& a,Vec& b,int radius,int ma,int mb) {
        Vec delta=b-a;
        if(delta.sq()>=radius*radius) return;
        double overlap=radius-delta.len();
        if(overlap<=1e-6) return;
        Vec dir=delta.unit();
        a=a-dir*(double(mb)/(ma+mb)*overlap+1);
        b=b+dir*(double(ma)/(ma+mb)*overlap+1);
    }
    void sweep(State& s) const {
        // Use the opponent's last known position between pushes. Both Queens
        // participate in contacts, in seat order, even during a new spawn.
        Vec& first=enemyOffset<0 ? s.q : s.foe;
        Vec& second=enemyOffset<0 ? s.foe : s.q;
        for(int i=0;i<s.n;++i) {
            Vec& p=s.pack[i].p;
            p=bounds(p,20);
            for(int j=0;j<s.n;++j)
                if(i!=j) push(p,s.pack[j].p,40,4,4);
            push(p,first,50,4,100);
            push(p,second,50,4,100);
            collide(p,s,20);
        }
        auto queen=[&](Vec& p,Vec& other) {
            p=bounds(p,30);
            for(int i=0;i<s.n;++i) push(p,s.pack[i].p,50,100,4);
            push(p,other,60,100,100);
            collide(p,s,30);
        };
        queen(first,second);
        queen(second,first);
        for(int i=0;i<s.n;++i) collide(s.pack[i].p,s,20);
        collide(first,s,30);
        collide(second,s,30);
    }
    static void demolish(State& s) {
        int nearest=0;
        for(int i=1;i<s.ns;++i)
            if((s.q-s.sites[i].p).sq()<(s.q-s.sites[nearest].p).sq()) nearest=i;
        Site& b=s.sites[nearest];
        if(b.owner==1 && (b.kind==0 || b.kind==2) && gap(s.q,b.p)<b.r+35)
            clear(b);
    }
    static Vec snap(Vec p) {return {floor(p.x+.5),floor(p.y+.5)};}
    int enemyOffset=-1;
    void spawn(State& s,const Site& b) const {
        for(int i=0;i<4 && s.n<maxMobs;++i) {
            double offset=enemyOffset*i;
            Vec p=(b.p+Vec{offset,offset}).step(s.q,30);
            s.pack[s.n++]={p,25};
        }
        sweep(s);
    }
    void apply(State& s,const RaidChoice& a,int depth) const {
        if(s.hp<=0 || s.foeHp<=0) return;
        if(a.action==0) s.q=s.q.step(snap(a.to),60);
        else if(a.action==2 && a.site>=0 && a.site<s.ns) {
            auto& site=s.sites[a.site];
            if(a.job==Fort) {
                if(site.kind==1) site.hp=min(800,site.hp+100);
                else {site.kind=1; site.owner=0; site.hp=200; site.sub=0;}
            } else {
                site.hp=site.kind==0?min(site.cap,site.hp+1):1;
                site.kind=0; site.owner=0; site.sub=-1;
            }
            // A small productivity preference, far below the value of one hit.
            s.cost-=a.job==Mine?18:12;
        }
        int oldHp=s.hp,oldFoe=s.foeHp,oldMobHp=0;
        for(int i=0;i<s.n;++i) oldMobHp+=max(0,s.pack[i].hp);

        // Five movement/collision ticks, followed by Knight attacks and aging.
        for(int tick=0;tick<5;++tick) {
            for(int i=0;i<s.n;++i) {
                auto& k=s.pack[i];
                if(k.hp<=0) continue;
                Vec delta=s.q-k.p;
                if(delta.sq()>2500) k.p=k.p.step(s.q-delta.unit()*3,20);
            }
            sweep(s);
        }
        for(int i=0;i<s.n;++i) {
            auto& k=s.pack[i];
            if(k.hp>0 && gap(k.p,s.q)<55) --s.hp;
        }
        for(int i=0;i<s.n;++i) {
            auto& k=s.pack[i];
            if(k.hp<=0) continue;
            int nearest=-1;
            double best=1e100;
            for(int j=0;j<s.ns;++j) {
                double d=(k.p-s.sites[j].p).sq();
                if(d<best) {best=d;nearest=j;}
            }
            if(nearest>=0) {
                auto& site=s.sites[nearest];
                if(site.owner==0 && site.kind==0 && gap(k.p,site.p)<site.r+25)
                    clear(site);
            }
            --k.hp;
        }

        // A Queen can cancel even the last training tick on contact.
        if(s.ns) demolish(s);
        // Buildings act after demolition. A newly created tower has range zero
        // for this first act; repairs retain their range and can fire at once.
        for(int j=0;j<s.ns;++j) {
            auto& site=s.sites[j];
            if(site.owner==0 && site.kind==0) {
                site.ore=max(0,site.ore-min(site.hp,site.ore));
                if(!site.ore) clear(site);
            } else if(site.kind==1 && site.owner!=-1) {
                int victim=-1;
                double near=double(site.sub)*site.sub;
                if(site.owner==0) {
                    // Gold cleans up dead units only after all structures act.
                    for(int i=0;i<s.n;++i) {
                        double d=(s.pack[i].p-site.p).sq();
                        if(d<near) {near=d;victim=i;}
                    }
                }
                if(victim>=0) {
                    double d=sqrt(near);
                    s.pack[victim].hp-=3+int((site.sub-(d-site.r))/200);
                } else {
                    Vec target=site.owner==0?s.foe:s.q;
                    double d=gap(site.p,target);
                    if(d<site.sub) {
                        int damage=1+int((site.sub-(d-site.r))/200);
                        if(site.owner==0) s.foeHp-=damage;
                        else s.hp-=damage;
                    }
                }
                site.hp-=4;
                if(site.hp<=0) clear(site);
                else site.sub=int(sqrt((1000*site.hp+acos(-1.)*site.r*site.r)/acos(-1.)));
            } else if(site.owner==1 && site.kind==2 && site.sub==0 && site.hp>0) {
                if(!--site.hp) spawn(s,site);
            }
        }

        int alive=0;
        for(int i=0;i<s.n;++i)
            if(s.pack[i].hp>0) s.pack[alive++]=s.pack[i];
        s.n=alive;
        s.q=snap(s.q);
        s.foe=snap(s.foe);
        for(int i=0;i<s.n;++i) s.pack[i].p=snap(s.pack[i].p);
        int newMobHp=0;
        double cover=-400;
        for(int i=0;i<s.n;++i) if(s.pack[i].hp>0) {
            newMobHp+=s.pack[i].hp;
            double d=gap(s.pack[i].p,s.q);
            s.cost+=(d<55?65:0)+.30*max(0.,155-d);
        }
        double discount=1/(1+.10*depth);
        s.cost+=220*max(0,oldHp-s.hp)*discount;
        s.cost-=2.2*max(0,oldMobHp-newMobHp)*discount;
        s.cost-=2*max(0,oldFoe-s.foeHp)*discount;
        if(s.hp<=0) s.cost+=100000;
        int income=0,protectedIncome=0;
        for(int j=0;j<s.ns;++j) {
            auto& site=s.sites[j];
            if(site.kind==1 && site.owner==0) {
                double margin=site.sub-gap(site.p,s.q);
                cover=max(cover,margin);
                s.cost-=.30*clamp(margin+30.,0.,150.);
            } else if(site.kind==1 && site.owner==1) {
                double edge=gap(site.p,s.q)-site.sub;
                s.cost+=(edge<0?100:0)+.65*max(0.,70-edge);
            }
        }
        for(int j=0;j<s.ns;++j) {
            auto& mine=s.sites[j];
            if(mine.owner!=0 || mine.kind!=0) continue;
            income+=mine.hp;
            bool covered=false;
            for(int k=0;k<s.ns;++k) {
                auto& tower=s.sites[k];
                if(k!=j && tower.owner==0 && tower.kind==1 &&
                   gap(tower.p,mine.p)<tower.sub-15) covered=true;
            }
            if(covered) protectedIncome+=mine.hp;
            for(int i=0;i<s.n;++i) if(s.pack[i].hp>0)
                s.cost+=.18*max(0.,85-gap(s.pack[i].p,mine.p));
        }
        s.cost-=discount*(2.2*income+2.8*protectedIncome);
        s.cost-=1.7*cover*discount;
        s.cost+=1.6*max(0.,60-cover)*discount;
        s.cost+=.20*max(0.,90-min({s.q.x,s.q.y,1920-s.q.x,1000-s.q.y}));
    }
    double terminal(const State& s) const {
        if(s.hp<=0) return 1e7+s.cost;
        double score=s.cost+500*max(0,initialHp-s.hp);
        double nearest=3000,cover=-400;
        for(int i=0;i<s.n;++i) if(s.pack[i].hp>0)
            nearest=min(nearest,gap(s.pack[i].p,s.q));
        int income=0,protectedIncome=0;
        for(int j=0;j<s.ns;++j) {
            auto& site=s.sites[j];
            if(site.kind==1 && site.owner==0)
                cover=max(cover,double(site.sub)-gap(site.p,s.q));
            if(site.kind!=0 || site.owner!=0) continue;
            income+=site.hp;
            for(int k=0;k<s.ns;++k) {
                auto& tower=s.sites[k];
                if(k!=j && tower.kind==1 && tower.owner==0 &&
                   gap(tower.p,site.p)<tower.sub-15) {protectedIncome+=site.hp;break;}
            }
        }
        score+=.85*max(0.,175-nearest)+1.2*max(0.,55-cover)-.25*cover;
        score-=16*income+22*protectedIncome;
        return score;
    }

    RaidChoice choose(Vec q,const World& w,const vector<Unit>& enemies,
                      const vector<Memory>& mem,int now,Clock::time_point deadline,int offset=-1) {
        enemyOffset=offset;
        RaidChoice none;
        if(w.sites.size()>maxSites || w.sites.empty()) return none;
        memory=&mem; turn=now;
        State start;
        start.q=q; start.ns=w.sites.size();
        for(int i=0;i<start.ns;++i) {
            start.sites[i]=w.sites[i];
            auto& site=start.sites[i];
            if(site.ore<0 && site.id<int(mem.size())) site.ore=mem[site.id].ore;
            if(site.cap<0 && site.id<int(mem.size())) site.cap=mem[site.id].cap;
        }
        for(auto& u:w.units) if(u.type==-1) {
            if(u.owner==0) {start.hp=u.hp;start.q=u.p;}
            else {start.foe=u.p;start.foeHp=u.hp;}
        }
        initialHp=start.hp;
        if(start.hp<=0 || start.foeHp<=0) return none;
        // Preserve the public input order among the nearest eight Knights.
        double limit=enemies.size()<8 ? 690*690 : min(690.*690,(q-enemies[7].p).sq());
        for(auto& k:w.units) {
            if(start.n==8) break;
            if(k.owner==1 && k.type==0 && (q-k.p).sq()<=limit)
                start.pack[start.n++]={k.p,k.hp};
        }
        if(!start.n) return none;

        array<RaidChoice,19> roots{};
        int nr=0;
        for(int i=0;i<16;++i)
            roots[nr++]={0,-1,i,Mine,bounds(q+dirs[i]*60,30),true};
        roots[nr++]={1,-1,16,Mine,q,true};
        if(w.touch>=0 && contact(start)==w.touch) nr+=buildsAt(start,roots.data()+nr);

        indexSites(start);
        const int horizon=min(8,251-now);
        // Keep the two best continuations separately for every root. Only
        // publish complete layers, so a cutoff never favors earlier headings.
        array<array<State,2>,19> beams;
        for(int root=0;root<nr;++root) {
            State& initial=beams[root][0];
            initial=start;
            initial.first=roots[root];
            initial.direction=roots[root].heading;
            apply(initial,roots[root],0);
        }
        RaidChoice best;
        int width=1;
        for(int layer=1;layer<=horizon;++layer) {
            double bestScore=1e100;
            RaidChoice winner;
            for(int root=0;root<nr;++root) {
                if(layer>1 && Clock::now()>=deadline) return best;
                for(int i=0;i<width;++i) {
                    State s=beams[root][i];
                    if(layer==horizon) {
                        RaidChoice wait{1,-1,16,Mine,s.q,true};
                        for(int d=horizon;d<min(251-now,horizon+2);++d) apply(s,wait,d);
                    }
                    double score=terminal(s);
                    if(isfinite(score) && score<bestScore) {bestScore=score;winner=s.first;}
                }
            }
            if(winner.valid) best=winner;
#ifdef CR014_TRACE
            completedDepth=layer;
#endif
            if(layer==horizon) break;
            for(int root=0;root<nr;++root) {
                if(Clock::now()>=deadline) return best;
                auto& beam=beams[root];
                array<State,16> next{};
                int count=0;
                for(int i=0;i<width;++i) {
                    for(int j=0;j<5;++j) {
                        State s=beam[i];
                        // After waiting or building there is no preferred heading.
                        int heading=s.direction==16 ? (j*16+2)/5 : (s.direction+16+(j-2)*2)%16;
                        RaidChoice a{0,-1,heading,Mine,bounds(s.q+dirs[heading]*60,30),true};
                        s.direction=heading;
                        apply(s,a,layer);
                        next[count++]=s;
                    }
                    State wait=beam[i];
                    wait.direction=16;
                    RaidChoice a{1,-1,16,Mine,wait.q,true};
                    apply(wait,a,layer);
                    next[count++]=wait;
#if CR012_MODE >= 2
                    RaidChoice options[2];
                    int nb=buildsAt(beam[i],options);
                    for(int j=0;j<nb;++j) {
                        State build=beam[i];
                        apply(build,options[j],layer);
                        next[count++]=build;
                    }
#endif
                }
                partial_sort(next.begin(),next.begin()+2,next.begin()+count,
                    [](const State& a,const State& b){return a.cost<b.cost;});
                copy_n(next.begin(),2,beam.begin());
            }
            width=2;
        }
        if(!best.valid || (best.action==0 && !isfinite(best.to.x+best.to.y))) return none;
        return best;
    }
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

    Order play(const World& w,[[maybe_unused]] Clock::time_point start=Clock::now()) {
#ifdef CR014_TRACE
        completedDepth=-1;
#endif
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
        bool reserve=fund || (!firstBuy && turn<15 && cash+5*income<160 && near>550);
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
#if CR012_MODE > 0
            if(turn>25) {
                RaidChoice choice=RaidPlanner{}.choose(q,w,threats,memory,turn,
                    start+chrono::microseconds(CR014_BUDGET_US),home.x<960?-1:1);
                if(choice.valid && choice.action==2 && choice.site==w.touch &&
                   can(choice.site,choice.job)) return construct(choice.job);
                if(choice.valid && choice.action<2) {
                    abandon();
                    if(choice.action==0) o.go(choice.to);
                    else o.action="WAIT";
                    return o;
                }
                // Invalid planner inputs fall back to the original
                // local construction and Chase policy below.
            }
#endif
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
        auto start=Clock::now();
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
        Order o=bot.play(w,start);
#ifdef CR014_TRACE
        cerr<<completedDepth<<'\n';
#endif
        cout<<o.action<<'\n'<<o.train<<endl;
    }
}
#endif

#ifdef CR014_POP_OPTIONS
#pragma GCC pop_options
#undef CR014_POP_OPTIONS
#endif
