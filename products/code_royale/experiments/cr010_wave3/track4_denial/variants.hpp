// CR-010 Wave 3 Track 4. Parameterized variants on top of frozen CR-009.
// Compile as one C++17 translation unit, or include from generated wrappers.
//
// Configuration macros:
//   CR010_T4_DENY       0 = off, 1 = mines <=3 turns, 2 = mines+Knight barracks <=4,
//                       3 = barracks/high-rate-mine priority <=5 (strict return)
//   CR010_T4_RESILIENCE 0/1 = enemy-Giant siege resilience / safe fallback tower
//   CR010_T4_ARCHER     0/1 = isolated defensive Archer counter (requires observed
//                       enemy Giant or Giant barracks; preserves 80g Knight reserve)
#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <string>
#include <utility>
#include <vector>

#ifndef CR010_T4_DENY
#define CR010_T4_DENY 0
#endif
#ifndef CR010_T4_RESILIENCE
#define CR010_T4_RESILIENCE 0
#endif
#ifndef CR010_T4_ARCHER
#define CR010_T4_ARCHER 0
#endif

namespace strategy {
using namespace std;
constexpr int kDenyMode = CR010_T4_DENY;
constexpr bool kResilience = CR010_T4_RESILIENCE != 0;
constexpr bool kArcher = CR010_T4_ARCHER != 0;

struct Point {double x=0,y=0;};
struct Site: Point {int id,r,gold,cap,kind,side,value,sub;};
struct Unit: Point {int side,type,hp;};
double sq(double x) {return x*x;}
double d2(Point a,Point b) {return sq(a.x-b.x)+sq(a.y-b.y);}
double dist(Point a,Point b) {return sqrt(d2(a,b));}
Point step(Point a,Point b,double speed) {
    double f=speed/max(speed,dist(a,b));
    return {a.x+f*(b.x-a.x),a.y+f*(b.y-a.y)};
}
string moveTo(Point a) {
    return "MOVE "+to_string(clamp(int(round(a.x)),30,1890))+" "+
        to_string(clamp(int(round(a.y)),30,970));
}
string build(const Site &s,int k) {
    static const char *names[]={"MINE","TOWER","BARRACKS-KNIGHT","BARRACKS-ARCHER","BARRACKS-GIANT"};
    return "BUILD "+to_string(s.id)+" "+names[k];
}
struct Plan {
    int substeps=1, commit=1, unblock=1, deficit=5;
    int depth=3, opening=2, first=4, economy=10, armor=600, towers=3;
    int giant=3, sync=1, forward=1, protect=0, archer=0, flee=420;
    int emergency=3, expand=5, cover=23, rush=0, recover=0, wall=0, reinforce=0, start=0, safe=0, push=100, save=0, fallback=0;
};
using Sites=vector<const Site*>;
struct Player {
    bool comeback=false;
    int turn=0, target=-1, stalled=0;
    Point home{},previous{};
    map<int,int> cap,empty,avoid;
    vector<int> lastMines;

    // Track-4 bounded denial + telemetry state (inert unless enabled).
    int denyTarget=-1, denyTurns=0, denyCooldown=0;
    int telExcursions=0, telExcursionTurns=0, telMineDemolitions=0, telBarDemolitions=0;
    int telExcursionHpLost=0, telAborts=0;
    int telArcherReadyTurns=0, telArcherCash100=0, telArcherCash180=0;
    bool hpInit=false, denyIssued=false;
    int lastHp=0, prevDenyKind=0, prevDenyR=0;
    Point prevDenyPos{};

    static Point project(Point p,int r,const vector<Site> &sites) {
        for (auto &s:sites) {
            double length=d2(s,p);
            if (length>=sq(s.r+r)) continue;
            if (length<1e-6) p.x+=s.r+r;
            else {
                double factor=(s.r+r+1)/sqrt(length);
                p={s.x+(p.x-s.x)*factor,s.y+(p.y-s.y)*factor};
            }
        }
        return {clamp(p.x,double(r),1920.-r),clamp(p.y,double(r),1000.-r)};
    }

    // A Knight travels in fifths of a turn. In a crowd, resolving
    // contact once at the destination overestimates how many can hit.
    static void chase(Point& q, vector<Unit>& k, const vector<const Site*>& obstacles) {
        int n=int(k.size());
        for (int tick=0;tick<5;++tick) {
            for (auto& u:k) if (u.hp>0 && d2(u,q)>2500) static_cast<Point&>(u)=step(u,q,20);
            for (int i=0;i<=n;++i) {
                if (i<n && k[i].hp<=0) continue;
                Point& a=i==n?q:static_cast<Point&>(k[i]);
                int r=i==n?30:20;
                a.x=clamp(a.x,double(r),1920.-r);
                a.y=clamp(a.y,double(r),1000.-r);
                for (int j=0;j<=n;++j) {
                    if (i==j || (j<n && k[j].hp<=0)) continue;
                    Point& b=j==n?q:static_cast<Point&>(k[j]);
                    int sum=r+(j==n?30:20);
                    double d=d2(a,b);
                    if (d>=sum*sum) continue;
                    double length=sqrt(d), gap=sum-length;
                    double x=length<1e-6?1:(b.x-a.x)/length;
                    double y=length<1e-6?0:(b.y-a.y)/length;
                    double share=i==n?1./26:j==n?25./26:0.5;
                    double da=1+share*gap, db=1+(1-share)*gap;
                    a={a.x-x*da,a.y-y*da};
                    b={b.x+x*db,b.y+y*db};
                }
                for (auto s:obstacles) if (d2(a,*s)<sq(s->r+r)) {
                    double d=dist(a,*s);
                    if (d<1e-6) a.x+=s->r+r+1;
                    else {
                        double f=(s->r+r+1)/d;
                        a={s->x+(a.x-s->x)*f,s->y+(a.y-s->y)*f};
                    }
                }
            }
        }
    }

    // Score fixed headings over a short horizon. Only the nearest eight
    // Knights are simulated. No recursion, random samples or clock cutoff.
    string evade(Point q,const vector<Site> &sites,const Sites &towers,
                 const Sites &enemy,vector<Unit> k,int depth,const Site *repair,const Plan &c) {
        if (k.empty()) return "WAIT";
        sort(k.begin(),k.end(),[&](Unit a,Unit b){return d2(a,q)<d2(b,q);});
        if (k.size()>8) k.resize(8);
        Sites obstacles;
        for (auto& s:sites) if (dist(q,s)<650) obstacles.push_back(&s);
        double best=-1e30;
        string order="WAIT";
        for (int i=0;i<17;i++) {
            double a=6.283185307179586*i/16;
            Point delta{i==16?0:60*cos(a),i==16?0:60*sin(a)};
            Point p=q;
            auto creeps=k;
            double score=(i==16 && repair)?100:0;
            for (int t=0;t<max(depth,1);t++) {
                if (c.substeps) {
                    p=step(p,{clamp(p.x+round(delta.x),30.,1890.),clamp(p.y+round(delta.y),30.,970.)},60);
                    chase(p,creeps,obstacles);
                } else p=project({p.x+delta.x,p.y+delta.y},30,sites);
                for (auto s:enemy) if (dist(*s,p)<s->sub+35) score-=2000;
                for (auto s:towers) score+=0.01*c.cover*clamp(s->sub-dist(*s,p),-200.,140.);
                score-=c.wall*max(0.,120-min({p.x,1920-p.x,p.y,1000-p.y}));
                if (!depth) {
                    for (auto &u:k) score-=2.2*max(0.,260-dist(u,p));
                    break;
                }
                for (auto &u:creeps) if (u.hp>0) {
                    if (!c.substeps) {
                        double before=dist(u,p);
                        Point z=step(u,p,100);
                        if (before<=150 && before>0)
                            z={p.x+(u.x-p.x)*50/before,p.y+(u.y-p.y)*50/before};
                        static_cast<Point&>(u)=project(z,20,sites);
                    }
                    double d=dist(u,p);
                    if (d<55) score-=800./(t+1);
                    score-=max(0.,175-d)*0.45;
                }
                for (auto s:towers) {
                    Unit *victim=nullptr;
                    double near=sq(s->sub);
                    for (auto &u:creeps) if (u.hp>0 && d2(*s,u)<near) {
                        near=d2(*s,u);
                        victim=&u;
                    }
                    if (victim) {
                        victim->hp-=3+int((s->sub-sqrt(near))/200);
                        score+=35;
                    }
                }
                for (auto &u:creeps) --u.hp;
                if (c.substeps) {
                    p={round(p.x),round(p.y)};
                    for (auto& u:creeps) {u.x=round(u.x); u.y=round(u.y);}
                }
            }
            if (score>best) {
                best=score;
                order=i==16?(repair?build(*repair,1):"WAIT"):moveTo({q.x+delta.x,q.y+delta.y});
            }
        }
        return order;
    }

#if CR010_T4_DENY
    static double denyBuffer() { return kDenyMode==3?60.0:kDenyMode==2?45.0:40.0; }
    static double denyKnightPathMargin() { return kDenyMode==3?220.0:kDenyMode==2?180.0:170.0; }
    static double denyKnightTargetMargin() { return kDenyMode==3?260.0:kDenyMode==2?220.0:210.0; }
    static int denyMaxTurns() { return kDenyMode==1?3:kDenyMode==2?4:5; }
    static int denyMaxReturnTurns() { return kDenyMode==3?4:6; }

    static bool pointSafe(Point p,const Sites &enemyTowers,double buffer) {
        for (auto h:enemyTowers) {
            double rad=max(0.0,double(h->sub))+buffer;
            if (d2(p,*h)<rad*rad) return false;
        }
        return true;
    }
    static bool segmentSafe(Point a,Point b,const Sites &enemyTowers,double buffer) {
        double d=dist(a,b);
        int n=max(1,int(ceil(d/40.0)));
        for (int i=0;i<=n;++i) {
            double t=double(i)/n;
            Point p{a.x+(b.x-a.x)*t,a.y+(b.y-a.y)*t};
            if (!pointSafe(p,enemyTowers,buffer)) return false;
        }
        return true;
    }
    static bool knightSafe(Point p,const vector<Unit> &enemyKnights,double margin) {
        for (auto &u:enemyKnights) if (d2(p,u)<margin*margin) return false;
        return true;
    }
    static bool segmentKnightSafe(Point a,Point b,const vector<Unit> &enemyKnights,double margin) {
        double d=dist(a,b);
        int n=max(1,int(ceil(d/80.0)));
        for (int i=0;i<=n;++i) {
            double t=double(i)/n;
            Point p{a.x+(b.x-a.x)*t,a.y+(b.y-a.y)*t};
            if (!knightSafe(p,enemyKnights,margin)) return false;
        }
        return true;
    }
    bool denialSiteSafe(const Site &s,Point q,const Sites &enemyTowers,
                        const Sites &friendlyTowers,const vector<Unit> &enemyKnights,
                        int &outTurns,double &outBuffer) const {
        if (s.side!=1) return false;
        bool isMine=s.kind==0;
        bool isBar=kDenyMode>=2 && s.kind==2 && s.sub==0;
        if (!isMine && !isBar) return false;
        double buffer=denyBuffer();
        double kpath=denyKnightPathMargin();
        double ktarget=denyKnightTargetMargin();
        double d=dist(q,s);
        double touchDist=double(s.r)+30.0+5.0;
        double travel=max(0.0,d-touchDist);
        int turns=max(1,int(ceil((travel-1e-9)/60.0)));
        if (turns>denyMaxTurns()) return false;
        Point center{s.x,s.y};
        Point touchPoint=q;
        if (d>touchDist) {
            double f=(d-(double(s.r)+30.0))/d;
            touchPoint={q.x+(s.x-q.x)*f,q.y+(s.y-q.y)*f};
        }
        if (!pointSafe(center,enemyTowers,buffer)) return false;
        if (!pointSafe(touchPoint,enemyTowers,buffer)) return false;
        if (!segmentSafe(q,touchPoint,enemyTowers,buffer)) return false;
        if (!knightSafe(center,enemyKnights,ktarget)) return false;
        if (!segmentKnightSafe(q,touchPoint,enemyKnights,kpath)) return false;
        bool returnOk=false;
        for (auto ft:friendlyTowers) {
            double fd=dist(s,*ft);
            double cover=max(0.0,double(ft->sub));
            double coverDist=max(0.0,fd-cover);
            double approach=max(0.0,coverDist-(double(s.r)+30.0));
            int rturns=max(1,int(ceil((approach-1e-9)/60.0)));
            if (rturns>denyMaxReturnTurns()) continue;
            Point coverPoint{ft->x,ft->y};
            if (fd>cover && fd>1e-6) {
                double f=(fd-cover)/fd;
                coverPoint={ft->x+(s.x-ft->x)*f,ft->y+(s.y-ft->y)*f};
            }
            if (!segmentSafe(center,coverPoint,enemyTowers,buffer)) continue;
            if (!segmentKnightSafe(center,coverPoint,enemyKnights,kpath)) continue;
            returnOk=true;
            break;
        }
        if (!returnOk) return false;
        outTurns=turns;
        outBuffer=buffer;
        return true;
    }
    const Site* selectDenyTarget(const vector<Site> &sites,Point q,const Sites &enemyTowers,
                                 const Sites &friendlyTowers,const vector<Unit> &enemyKnights,
                                 int prevTarget) const {
        const Site *best=nullptr;
        double bestScore=1e18;
        for (auto &s:sites) {
            if (s.side!=1) continue;
            if (!(s.kind==0 || (kDenyMode>=2 && s.kind==2 && s.sub==0))) continue;
            int turns=0;
            double buffer=0.0;
            if (!denialSiteSafe(s,q,enemyTowers,friendlyTowers,enemyKnights,turns,buffer)) continue;
            bool isMine=s.kind==0;
            double score=turns*100.0+0.05*dist(q,s);
            if (kDenyMode==3) {
                if (!isMine) {
                    score-=170.0;
                    if (s.value>0 && s.value<=2) score-=170.0;
                    else if (s.value==0) score-=60.0;
                    else score-=25.0;
                } else {
                    if (s.value>=3) score-=130.0;
                    else if (s.value>=2) score-=75.0;
                    else if (s.value>=1) score-=25.0;
                    if (s.gold>=0 && s.gold<=1) score+=80.0;
                }
            } else {
                if (!isMine && s.value>0 && s.value<=2) score-=20.0;
                if (isMine && s.value>=2) score-=15.0;
            }
            if (s.id==prevTarget) score-=40.0;
            if (score<bestScore) {bestScore=score; best=&s;}
        }
        return best;
    }
#endif

    void computeDoomedTowers(const vector<Unit> &enemyGiants,const Sites &towers,
                             vector<int> &doomed) const {
        vector<int> targetId(enemyGiants.size(),-1);
        for (size_t i=0;i<enemyGiants.size();++i) {
            double bestD=1e30;
            int bestId=-1;
            for (auto t:towers) {
                double d=d2(enemyGiants[i],*t);
                if (d<bestD) {bestD=d; bestId=t->id;}
            }
            targetId[i]=bestId;
        }
        for (auto t:towers) {
            bool hitsAny=false;
            double hp=t->value;
            bool dead=false;
            for (int step=0;step<4 && !dead;++step) {
                int hits=0;
                for (size_t i=0;i<enemyGiants.size();++i) {
                    if (targetId[i]!=t->id) continue;
                    double touchDist=double(t->r)+40.0+5.0;
                    double contact=dist(enemyGiants[i],*t)-touchDist;
                    double remaining=contact-10.0*double(step+1);
                    if (remaining<=0) ++hits;
                }
                if (hits>0) hitsAny=true;
                hp-=80.0*double(hits);
                hp-=4.0;
                if (hp<=0) dead=true;
            }
            if (hitsAny && dead) doomed.push_back(t->id);
        }
    }

    pair<string,string> play(const vector<Site>&sites,const vector<Unit>&units,
                             int gold,int touched,const Plan &c=Plan{}) {
        Unit q{},enemy{};
        vector<Unit> threats;
        [[maybe_unused]] vector<Unit> enemyGiants;
        bool giantOut=false;
        [[maybe_unused]] bool foeGiantBar=false;
        for (auto u:units) {
            if (u.type==-1) (u.side?enemy:q)=u;
            if (u.side && u.type==0) threats.push_back(u);
            if (u.side && u.type==2) enemyGiants.push_back(u);
            if (!u.side && u.type==2) giantOut=true;
        }
#if CR010_T4_DENY
        {
            bool issuedLastTurn=denyIssued;
            if (issuedLastTurn && hpInit && lastHp>q.hp)
                telExcursionHpLost+=lastHp-q.hp;
            if (issuedLastTurn && denyTarget>=0) {
                const Site *found=nullptr;
                for (auto &s:sites) if (s.id==denyTarget) {found=&s;break;}
                bool gone=!found || found->side!=1 ||
                    (found->kind!=0 && !(found->kind==2 && prevDenyKind==2));
                if (gone) {
                    double dd=sqrt(d2(q,prevDenyPos));
                    if (dd<=double(prevDenyR)+30.0+5.0+18.0) {
                        if (prevDenyKind==1) ++telMineDemolitions;
                        else if (prevDenyKind==2) ++telBarDemolitions;
                    }
                    denyTarget=-1;
                    denyTurns=0;
                }
            }
            hpInit=true;
            lastHp=q.hp;
            denyIssued=false;
        }
#endif
        if (turn==0) home=q;
        ++turn;
        // A meaningful deficit switches tactics for the rest of the game.
        // Keep the opening and all purchases on the release policy.
        comeback=(comeback && c.commit) || q.hp+c.deficit<=enemy.hp;
        stalled=dist(previous,q)<5?stalled+1:0;
        previous=q;
        Sites towers,hostile,ready;
        int income=0,bars=0,giants=0,archers=0;
        const Site *here=nullptr;
        vector<int> mines;
        for (auto &s:sites) {
            if (s.id==touched) here=&s;
            if (s.cap>0) cap[s.id]=s.cap;
            if (!s.gold) empty[s.id]=1;
            if (s.kind==-1 && find(lastMines.begin(),lastMines.end(),s.id)!=lastMines.end())
                avoid[s.id]=turn+15;
            if (s.side==1 && s.kind==1) hostile.push_back(&s);
            if (s.side==1 && s.kind==2 && s.sub==2) foeGiantBar=true;
            if (s.side!=0) continue;
            if (s.kind==0) {income+=s.value; mines.push_back(s.id);}
            if (s.kind==1) towers.push_back(&s);
            if (s.kind==2) {
                bars+=s.sub==0;
                archers+=s.sub==1;
                giants+=s.sub==2;
                if (s.sub==2 && s.value) giantOut=true;
                if (!s.value) ready.push_back(&s);
            }
        }
        lastMines=move(mines);
        double nearest=1e6;
        for (auto &u:threats) nearest=min(nearest,dist(u,q));
        bool useArcher=false,giantNear=false;
        if constexpr (kArcher) {
            useArcher=foeGiantBar || !enemyGiants.empty();
            if (!enemyGiants.empty()) {
                for (auto &g:enemyGiants) {
                    if (d2(g,q)<490000.0) giantNear=true;
                    for (auto t:towers) if (d2(g,*t)<490000.0) giantNear=true;
                }
            }
        }
        [[maybe_unused]] vector<int> doomedTowers;
        bool giantSiege=false,fallbackWanted=false;
        if constexpr (kResilience) {
            computeDoomedTowers(enemyGiants,towers,doomedTowers);
            giantSiege=!doomedTowers.empty();
            fallbackWanted=giantSiege && int(towers.size())<=c.towers;
        }
        [[maybe_unused]] auto isDoomedId=[&](int id) {
            return find(doomedTowers.begin(),doomedTowers.end(),id)!=doomedTowers.end();
        };
        bool siege=int(hostile.size())>=c.giant && income>=6 && turn<214;
        sort(ready.begin(),ready.end(),[&](auto a,auto b){
            return a->sub!=b->sub?a->sub>b->sub:d2(*a,enemy)<d2(*b,enemy);
        });
        string train="TRAIN";
        int cash=gold;
        for (auto s:ready) {
            if (s->sub==2 && (!siege || giantOut)) continue;
            if constexpr (kArcher) {
                if (s->sub==1 && useArcher) {
                    ++telArcherReadyTurns;
                    if (cash>=100) ++telArcherCash100;
                    if (cash>=180) ++telArcherCash180;
                }
            }
            if (s->sub==1 && (!(c.archer || useArcher) || (nearest>700 && !giantNear))) continue;
            if constexpr (kArcher) {
                if (s->sub==1 && useArcher && cash<180) continue;
            }
            int price=s->sub==0?80:s->sub==1?100:140;
            if (s->sub==2 && cash<price) {
                if (!c.save || (140-cash)<=income*c.save) break;
                continue;
            }
            if (!s->sub && c.sync && bars>1 && hostile.size()>=2 &&
                cash<160 && cash==gold && income>=6 && turn<220) break;
            if (cash>=price) {
                train+=" "+to_string(s->id);
                cash-=price;
            }
        }
        auto finish=[&](string action){return make_pair(action,train);};
        bool danger=nearest<(towers.empty()?420:c.flee);
#if CR010_T4_DENY
        if (denyCooldown>0) --denyCooldown;
        if (danger && denyTarget>=0) {
            denyTarget=-1;
            denyTurns=0;
            denyCooldown=4;
            ++telAborts;
        }
#endif
        if (danger && here && !here->side && here->kind==0 &&
            int(towers.size())<c.emergency) return finish(build(*here,1));
        if (c.recover && danger && here && here->kind==-1 && towers.size()>=2 &&
            nearest>200 && income<3 && here->gold>0) return finish(build(*here,0));
        if (danger && here && here->kind==-1 && (towers.empty() || nearest>155))
            return finish(build(*here,1));
        if (danger && !towers.empty()) {
            if (c.fallback || sites.size()>48 || threats.size()>32) {
                const Site *closest=nullptr;
                if constexpr (kResilience) {
                    double bestD=1e30;
                    for (auto t:towers) if (!isDoomedId(t->id)) {
                        double d=d2(q,*t);
                        if (d<bestD) {bestD=d; closest=t;}
                    }
                }
                if (!closest) closest=*min_element(towers.begin(),towers.end(),[&](auto a,auto b){
                    return d2(q,*a)<d2(q,*b);
                });
                return finish(build(*closest,1));
            }
            const Site *repair=here && !here->side && here->kind==1 && here->value<700?here:nullptr;
            if constexpr (kResilience) {
                if (repair && isDoomedId(repair->id)) repair=nullptr;
            }
            if (repair && nearest>200 && repair->value<c.armor) return finish(build(*repair,1));
            Plan micro=c;
            if (!comeback) micro.substeps=0;
            [[maybe_unused]] Sites cover;
            const Sites *coverPtr=&towers;
            if constexpr (kResilience) {
                if (giantSiege) {
                    for (auto t:towers) if (!isDoomedId(t->id)) cover.push_back(t);
                    coverPtr=&cover;
                }
            }
            return finish(evade(q,sites,*coverPtr,hostile,threats,micro.substeps?c.depth:3,repair,micro));
        }
        if (!danger && here && !here->side) {
            if (!here->kind && here->value<here->cap && here->gold>0)
                return finish(build(*here,0));
            if (here->kind==1 && here->value<c.armor && (bars || gold<80)) {
                bool skipRepair=false;
                if constexpr (kResilience) {
                    if (isDoomedId(here->id)) skipRepair=true;
                }
                if (!skipRepair) return finish(build(*here,1));
            }
        }
#if CR010_T4_DENY
        if (!danger && !towers.empty() && denyCooldown<=0) {
            if (denyTarget>=0) {
                const Site *prev=nullptr;
                for (auto &s:sites) if (s.id==denyTarget) {prev=&s;break;}
                int turns=0;
                double buffer=0.0;
                bool ok=prev && denialSiteSafe(*prev,q,hostile,towers,threats,turns,buffer);
                if (!ok) {
                    if (prev && prev->side==1) {
                        denyCooldown=4;
                        ++telAborts;
                    }
                    denyTarget=-1;
                    denyTurns=0;
                }
            }
            if (denyTarget<0 && denyCooldown<=0) {
                const Site *pick=selectDenyTarget(sites,q,hostile,towers,threats,-1);
                if (pick) {
                    denyTarget=pick->id;
                    denyTurns=0;
                    ++telExcursions;
                }
            }
            if (denyTarget>=0) {
                const Site *tgt=nullptr;
                for (auto &s:sites) if (s.id==denyTarget) {tgt=&s;break;}
                if (tgt) {
                    Point aim{tgt->x,tgt->y};
                    double buffer=denyBuffer();
                    if (stalled>=2) {
                        Point alt=aim;
                        double bestD=1e30;
                        bool found=false;
                        for (int i=0;i<16;i++) {
                            double a=6.283185307179586*i/16;
                            Point z=project({q.x+60*cos(a),q.y+60*sin(a)},30,sites);
                            if (dist(q,z)<42) continue;
                            if (!pointSafe(z,hostile,buffer)) continue;
                            if (!knightSafe(z,threats,denyKnightPathMargin())) continue;
                            double d=dist(z,*tgt);
                            if (d<bestD) {bestD=d; alt=z; found=true;}
                        }
                        if (found) aim=alt;
                    }
                    prevDenyKind=(tgt->kind==0)?1:2;
                    prevDenyPos={tgt->x,tgt->y};
                    prevDenyR=tgt->r;
                    denyIssued=true;
                    ++denyTurns;
                    ++telExcursionTurns;
                    return finish(moveTo(aim));
                }
                denyTarget=-1;
                denyTurns=0;
            }
        } else if (!danger && towers.empty() && denyTarget>=0) {
            denyTarget=-1;
            denyTurns=0;
        }
#endif
        int count=int(towers.size());
        int opening=c.opening;
        bool scouted=any_of(sites.begin(),sites.end(),[](auto &s){return s.cap>0;});
        if (!towers.empty() || none_of(sites.begin(),sites.end(),[](auto &s){
                return s.kind==-1 && s.gold>0;
            })) opening=0;
        if (c.start && (!here || here->kind!=-1 || turn!=1 || here->cap<c.start)) opening=0;
        // Build a mine before committing to a forward barracks. Stagger
        // tower investment so training can continue through the first raid.
        int want=0;
        if (danger) want=1;
        else if (fallbackWanted) want=1;
        else if (!bars && (income>=opening || turn>16) && (income || gold>=80)) want=2;
        else if (!count && income>=c.first) want=1;
        else if (count==1 && income>=max(5,c.first)) want=1;
        else if (count>=2 && count<c.towers && income>=c.expand) want=1;
        else if (siege && !giants) want=4;
        else if ((c.archer || useArcher) && !archers && income>=7) want=3;
        else if (bars<2 && income>=9) want=2;
        else if (income>=c.economy) want=1;
        double best=1e9;
        const Site *goal=nullptr;
        int kind=want;
        for (auto &s:sites) {
            double travel=dist(q,s)-s.r-30;
            int k=want;
            double score=travel+0.14*dist(s,home);
            if (s.kind==1 && !s.side) {
                if constexpr (kResilience) {
                    if (isDoomedId(s.id)) continue;
                }
                if (s.value>=650 || (!bars && gold>=80 && !danger)) continue;
                // Safe expansion: let a requested barracks outrank routine
                // maintenance. Critical repairs are still eligible.
                if (comeback && c.unblock && want>=2 && s.value>=300) continue;
                k=1;
                score+=s.value*0.65+((want!=1 || count<c.towers)?420:0);
                if (s.value<125 && count<=3 && income>=3) score-=440;
                if (s.value<250 && count<=3 && income>=3) score-=c.reinforce;
            } else if (s.kind!=-1) continue;
            else if (!k) {
                if (empty[s.id]) continue;
                score-=40*cap[s.id];
                if (c.protect && avoid[s.id]>turn) score+=700;
            } else if (k==1) {
                if (count>=c.towers) score+=500;
                score+=0.25*dist(s,enemy);
                if (c.protect) score+=25*cap[s.id];
                score+=0.01*c.rush*dist(s,enemy);
                if constexpr (kResilience) {
                    if (fallbackWanted) {
                        for (auto &g:enemyGiants)
                            score+=max(0.0,320.0-dist(s,g))*4.0;
                    }
                }
            } else {
                if constexpr (kArcher) {
                    if (k==3 && useArcher) {
                        score+=0.22*dist(s,enemy);
                        for (auto h:towers) if (dist(s,*h)<h->sub) score-=140;
                        for (auto &g:enemyGiants)
                            score+=max(0.0,220.0-dist(s,g))*1.5;
                    } else {
                        score+=(c.forward && scouted?0.01*c.push:0.22)*dist(s,enemy);
                    }
                } else {
                    score+=(c.forward && scouted?0.01*c.push:0.22)*dist(s,enemy);
                }
            }
            if (c.safe) for (auto h:towers)
                if (dist(s,*h)<h->sub) score-=c.safe;
            if (s.id==target && stalled<=2) score-=65;
            if (avoid[s.id]>turn && s.id==target && stalled>2) score+=500;
            for (auto h:hostile) if (dist(s,*h)<h->sub+80) score+=2000;
            if (score<best) {best=score; goal=&s; kind=k;}
        }
        if (!goal || best>=2000) return finish("WAIT");
        target=goal->id;
        if (goal!=here && stalled>=2) {
            // Select a free step around a blocking site.
            Point aim=*goal;
            double bestD=1e9;
            for (int i=0;i<16;i++) {
                double a=6.283185307179586*i/16;
                Point z=project({q.x+60*cos(a),q.y+60*sin(a)},30,sites);
                if (dist(q,z)<42) continue;
                double d=dist(z,*goal);
                if (d<bestD) {bestD=d; aim=z;}
            }
            if (stalled>=4) avoid[target]=turn+10;
            return finish(moveTo(aim));
        }
        return finish(build(*goal,kind));
    }
};
}
#ifndef LOCAL_ARENA
int main() {
    using namespace strategy;
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n,gold,touched;
    if (!(cin>>n)) return 0;
    map<int,Site> mapSites;
    for (int i=0;i<n;i++) {
        Site s{};
        if (!(cin>>s.id>>s.x>>s.y>>s.r)) return 1;
        mapSites[s.id]=s;
    }
    Player bot;
    while (cin>>gold>>touched) {
        vector<Site> sites(n);
        for (auto &s:sites) {
            int id;
            if (!(cin>>id) || !mapSites.count(id)) return 1;
            s=mapSites.at(id);
            if (!(cin>>s.gold>>s.cap>>s.kind>>s.side>>s.value>>s.sub)) return 1;
        }
        int m;
        if (!(cin>>m)) return 1;
        vector<Unit> units(m);
        for (auto &u:units) if (!(cin>>u.x>>u.y>>u.side>>u.type>>u.hp)) return 1;
        auto orders=bot.play(sites,units,gold,touched);
        cout<<orders.first<<'\n'<<orders.second<<endl;
    }
}
#endif
