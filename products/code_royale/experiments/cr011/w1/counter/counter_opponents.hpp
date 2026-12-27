// CR-011 Wave 1b competitive-strength independent opponent engines.
//
// Two public-observation-only Knight fortress policies live in this header:
//   * HeavyDefenseCounter  - radial-pocket 4-5 turn trajectory rollout,
//                            early 700-800 HP tower reinforcement, three-tower
//                            compact fortress, economy expansion and
//                            synchronized forward Knight bursts.
//   * IndependentStressBoss - separately implemented potential-field/Voronoi
//                            safe-pocket policy with tangent routing and a
//                            multi-step predictive potential-field rollout,
//                            Boss-style opening envelope, 450-640 HP tower
//                            band, and synchronized forward Knight bursts.
//
// Both policies derive all state from cr011::PublicView observations and keep
// only their own public observation history.  They are header-only/inline so
// the header is safe to include from multiple translation units, and they do
// not include or call any frozen control, candidate or sibling opponent code.
#pragma once

#include "../../w0/contracts/public_view.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <utility>
#include <vector>

// ===========================================================================
// HeavyDefenseCounter
// ===========================================================================
namespace heavy_detail {
using namespace cr011;
constexpr double PI = 3.14159265358979323846;
struct P { double x=0,y=0; };
inline P operator+(P a,P b){return {a.x+b.x,a.y+b.y};}
inline P operator-(P a,P b){return {a.x-b.x,a.y-b.y};}
inline P operator*(P a,double s){return {a.x*s,a.y*s};}
inline double len(P a){return std::sqrt(a.x*a.x+a.y*a.y);}
inline double dist(P a,P b){return len(a-b);}
inline P norm(P a){double n=len(a); if(n<1e-9)return{1,0}; return {a.x/n,a.y/n};}
inline P siteP(const PublicSite&s){return{s.x,s.y};}
inline P unitP(const PublicUnit&u){return{u.x,u.y};}
inline bool onMap(P p){return p.x>=33&&p.x<=1887&&p.y>=33&&p.y<=967;}
inline bool validPoint(P p,const std::vector<PublicSite>&sites){
    if(!onMap(p))return false;
    for(auto&s:sites) if(dist(p,siteP(s))<s.r+31.0) return false;
    return true;
}
inline bool validStep(P from,P to,const std::vector<PublicSite>&sites){
    if(!validPoint(to,sites))return false;
    P mid{(from.x+to.x)*.5,(from.y+to.y)*.5};
    for(auto&s:sites) if(dist(mid,siteP(s))<s.r+30.0) return false;
    return true;
}
inline bool touches(P q,const PublicSite&s){return dist(q,siteP(s))<s.r+34.5;}
inline double towerRange(const PublicSite&s){double hp=s.value>0?s.value:0; return std::sqrt(s.r*s.r+1000.0*hp/PI);}
inline const PublicUnit* findQueen(const PublicView&v,int side){for(auto&u:v.units)if(u.side==side&&u.type==-1)return &u; return nullptr;}
inline double nearestKnight(const PublicView&v,P p,int* count=nullptr){double b=1e9; int c=0; for(auto&u:v.units)if(u.side==1&&u.type==0){b=std::min(b,dist(p,unitP(u))); ++c;} if(count)*count=c; return b;}
inline double nearestEnemyAny(const PublicView&v,P p){double b=1e9; for(auto&u:v.units)if(u.side==1)b=std::min(b,dist(p,unitP(u))); return b;}

// greedy step toward target with obstacle avoidance and recent loop penalty
inline P stepToward(const PublicView&v,P from,P target,const P* recent,int rc,bool avoidEnemyTowers){
    if(dist(from,target)<=60.0 && validStep(from,target,v.sites)) return target;
    P best=from; double bestScore=1e18; bool found=false;
    for(int k=0;k<18;k++){
        double a=2*PI*k/18.0;
        P cand{from.x+std::cos(a)*60.0,from.y+std::sin(a)*60.0};
        if(!validStep(from,cand,v.sites)) continue;
        double score=dist(cand,target);
        for(int h=0;h<rc;h++) if(dist(cand,recent[h])<12.0) score+=800.0;
        for(auto&s:v.sites){
            double clear=dist(cand,siteP(s))-s.r-30.0;
            if(clear<18.0) score+=(18.0-clear)*0.8;
            if(avoidEnemyTowers&&s.side==1&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<towerRange(s)*1.03) score+=200.0;
        }
        if(!found||score<bestScore){bestScore=score;best=cand;found=true;}
    }
    return found?best:from;
}


// greedy threat-aware steering (rev3 prototype): goal attraction + moderate threat avoidance + cover bonus
inline P steer(const PublicView&v,P from,P target,bool threat,const P*recent,int rc){
    if(dist(from,target)<=60.0 && validStep(from,target,v.sites)) return target;
    P best=from; double bestScore=1e18; bool found=false;
    for(int k=0;k<20;k++){
        double a=2*PI*k/20.0;
        P cand{from.x+std::cos(a)*60.0,from.y+std::sin(a)*60.0};
        if(!validStep(from,cand,v.sites)) continue;
        double cost=dist(cand,target)*1.10;
        for(int h=0;h<rc;h++) if(dist(cand,recent[h])<13.0) cost+=600.0;
        for(auto&s:v.sites){
            double clear=dist(cand,siteP(s))-s.r-30.0;
            if(clear<14.0) cost+=(14.0-clear)*1.5;
            if(s.side==1&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<towerRange(s)*1.03) cost+=160.0;
        }
        if(threat){
            int cover=0;
            for(auto&s:v.sites) if(s.side==0&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<=towerRange(s)*0.96) ++cover;
            cost-=cover*55.0;
            for(auto&u:v.units) if(u.side==1&&u.type==0){
                double d=dist(cand,unitP(u));
                if(d<150.0) cost+=(150.0-d)*2.4;
                if(d<75.0) cost+=(75.0-d)*6.0;
            }
        }
        if(!found||cost<bestScore){bestScore=cost;best=cand;found=true;}
    }
    return found?best:from;
}
inline std::vector<P> gridPath(P start,P goal,const std::vector<PublicSite>&sites){
    constexpr int C=64,R=34; constexpr double cell=30.0;
    auto freeCell=[&](int c,int r){
        if(c<0||r<0||c>=C||r>=R)return false;
        P p{c*cell+10.0,r*cell+10.0};
        if(!onMap(p))return false;
        for(auto&s:sites) if(dist(p,siteP(s))<s.r+31.0)return false;
        return true;
    };
    auto nearFree=[&](P p){
        int bc=int((p.x-10.0)/cell),br=int((p.y-10.0)/cell);
        int outC=-1,outR=-1; double bd=1e18;
        for(int dc=-10;dc<=10;dc++)for(int dr=-10;dr<=10;dr++){
            int c=bc+dc,r=br+dr; if(!freeCell(c,r))continue;
            P cp{c*cell+10.0,r*cell+10.0}; double d=dist(cp,p);
            if(d<bd){bd=d;outC=c;outR=r;}
        }
        return std::pair<int,int>{outC,outR};
    };
    auto sc=nearFree(start), gc=nearFree(goal);
    if(sc.first<0||gc.first<0)return {};
    int si=sc.second*C+sc.first, gi=gc.second*C+gc.first;
    std::vector<int> par(C*R,-1); std::vector<int> q; q.reserve(512);
    par[si]=si; q.push_back(si);
    const int dc[4]={1,-1,0,0}, dr[4]={0,0,1,-1};
    bool reached=false;
    for(size_t h=0;h<q.size()&&!reached;h++){
        int cur=q[h]; if(cur==gi){reached=true;break;}
        int cc=cur%C,cr=cur/C;
        for(int k=0;k<4;k++){
            int nc=cc+dc[k],nr=cr+dr[k];
            if(!freeCell(nc,nr))continue;
            int ni=nr*C+nc; if(par[ni]!=-1)continue;
            par[ni]=cur; q.push_back(ni);
        }
    }
    if(!reached)return {};
    std::vector<P> rev;
    int cur=gi;
    while(cur!=si){
        int cc=cur%C,cr=cur/C;
        rev.push_back({cc*cell+10.0,cr*cell+10.0});
        cur=par[cur]; if(cur<0)return {};
    }
    std::reverse(rev.begin(),rev.end());
    rev.push_back(goal);
    return rev;
}
inline P evadeStep(const PublicView&v,P from,const P*recent,int rc){
    P best=from; double bs=-1e18; bool found=false;
    for(int k=0;k<20;k++){
        double a=2*PI*k/20.0;
        P cand{from.x+std::cos(a)*60.0,from.y+std::sin(a)*60.0};
        if(!validStep(from,cand,v.sites))continue;
        double sc=0;
        for(auto&u:v.units)if(u.side==1&&u.type==0){
            double d=dist(cand,unitP(u));
            sc += std::min(d,220.0)*1.0;
        }
        for(int h=0;h<rc;h++) if(dist(cand,recent[h])<12.0) sc-=400.0;
        int cover=0;
        for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<=towerRange(s)*0.96)++cover;
        sc+=cover*70.0;
        for(auto&s:v.sites)if(s.side==1&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<towerRange(s)*1.04)sc-=200.0;
        if(!found||sc>bs){bs=sc;best=cand;found=true;}
    }
    return found?best:from;
}

enum class Role { None, NewMine, UpgradeMine, K1, K2, Tower, Repair };
struct Goal { Role role=Role::None; int site=-1; BuildKind kind=BuildKind::Mine; int minTurn=1; };

struct RollKn { P p; int hp; int id; };
struct RollTower { P p; double r; int hp; int id; bool firesThisTurn; };

struct RollGoal {
    bool valid=false;
    bool mineSafe=true;
    int site=-1;
    P center{};
    double r=0;
    BuildKind kind=BuildKind::Mine;
    int roleEnum=0; // matches Policy Role values when used
    int minTurn=1;
    bool touchesNow=false;
};

inline void pushOutSites(P& p,double pad,const std::vector<PublicSite>&sites){
    for(auto&s:sites){
        double rr=s.r+pad; double dx=p.x-s.x,dy=p.y-s.y;
        double d2v=dx*dx+dy*dy;
        if(d2v<rr*rr){
            double d=std::sqrt(d2v);
            if(d<1e-6){dx=1;dy=0;d=1;}
            p.x=s.x+dx/d*rr; p.y=s.y+dy/d*rr;
        }
    }
    p.x=std::max(30.0,std::min(1890.0,p.x));
    p.y=std::max(30.0,std::min(970.0,p.y));
}

inline P potentialFieldStep(const PublicView&,P from,P target,const std::vector<RollKn>&ks,const std::vector<PublicSite>&sites){
    if(dist(from,target)<=60.0 && validStep(from,target,sites)) return target;
    P g=norm(target-from)*2.0;
    for(const auto&k:ks){
        if(k.hp<=0)continue;
        P dv=from-k.p; double d=len(dv);
        if(d<280.0&&d>1e-6){
            double w=(280.0-d)/280.0;
            P away=norm(dv);
            g=g+away*(w*w*0.15);
            P tang{-away.y,away.x};
            double dot=tang.x*(target.x-from.x)+tang.y*(target.y-from.y);
            double side=dot>=0?1.0:-1.0;
            g=g+tang*(w*0.05*side);
        }
    }
    for(auto&s:sites){
        P c=siteP(s); P dv=from-c; double d=len(dv);
        double clearance=d-(static_cast<double>(s.r)+30.0);
        if(clearance<42.0){
            double w=clearance<0?1.0:(42.0-clearance)/42.0;
            P away=norm(dv);
            P tang{-away.y,away.x};
            double dot=tang.x*(target.x-from.x)+tang.y*(target.y-from.y);
            double side=dot>=0?1.0:-1.0;
            g=g+tang*(w*0.3*side)+away*(w*w*0.1);
        }
    }
    for(auto&s:sites){
        if(s.side==1&&s.kind==1&&s.value>0){
            double rr=towerRange(s)*1.04;
            double d=dist(from,siteP(s));
            if(d<rr&&d>1e-6){
                P away=norm(from-siteP(s));
                g=g+away*0.9;
            }
        }
    }
    if(len(g)<1e-6)g=norm(target-from);
    return from+norm(g)*60.0;
}

// Evaluate one trajectory for a candidate target. Returns score via reference & sets firstMove/firstBuild.
inline double simulateTraj(const PublicView&v,P q0,int qhp0,const std::vector<RollKn>&kn0,
                           const std::vector<RollTower>&tw0,const RollGoal&goal,
                           P target,bool buildAction,bool potentialStyle,
                           const P* recent,int recentCount,P& firstMove,bool& firstBuild,int horizon=5){
    P q=q0; int qhp=qhp0;
    std::vector<RollKn> ks=kn0;
    std::vector<RollTower> tw=tw0;
    bool built=false;
    bool firstDone=false;
    firstMove=q; firstBuild=false;
    double dmgTotal=0;
    const std::vector<PublicSite>& sites=v.sites;
    int H=horizon;
    for(int t=0;t<H;t++){
        bool doingBuild=false;
        // Build action this turn?
        if(!built && goal.valid && goal.minTurn<=0){
            bool mineRole=(goal.roleEnum==1||goal.roleEnum==2);
            if(!(mineRole && !goal.mineSafe)){
                if(t==0 && buildAction) doingBuild=true;
                else if(t>0 && goal.site>=0 && dist(q,goal.center)<=goal.r+34.5) doingBuild=true;
            }
        }
        if(doingBuild){
            built=true;
            if(goal.kind==BuildKind::Tower){
                if(goal.roleEnum==6){ // repair
                    for(auto&tt:tw) if(tt.id==goal.site){ tt.hp=std::min(800,tt.hp+100); }
                } else { // new tower
                    RollTower nt; nt.p=goal.center; nt.r=goal.r; nt.hp=200; nt.id=goal.site; nt.firesThisTurn=false;
                    tw.push_back(nt);
                }
            }
            if(t==0){ firstBuild=true; firstMove=q; firstDone=true; }
        } else {
            // movement
            if(t==0 && !firstDone){ firstBuild=false; }
            P stepTarget=target;
            if(built && buildAction && t>0){
                const RollTower* bt=nullptr; double bd=1e18;
                for(auto&tt:tw){ if(tt.hp<=0)continue; double d=dist(tt.p,q); if(d<bd){bd=d;bt=&tt;} }
                if(bt){
                    P away{-1.0,0.0};
                    double nkd=1e9;
                    for(auto&k:ks){
                        double d=dist(k.p,q);
                        if(d<nkd){ nkd=d; P dv=bt->p-k.p; if(len(dv)>1e-6) away=norm(dv); }
                    }
                    stepTarget=bt->p+away*(bt->r+55.0);
                    if(!validPoint(stepTarget,v.sites)) stepTarget=bt->p+away*(bt->r+65.0);
                }
            }
            if(potentialStyle){
                P nq=potentialFieldStep(v,q,stepTarget,ks,sites);
                q=nq;
            } else {
                q=steer(v,q,stepTarget,false,nullptr,0);
            }
            pushOutSites(q,30.0,sites);
            if(t==0 && !firstDone){ firstMove=q; firstBuild=false; firstDone=true; }
        }
        // Knights move 5 substeps
        for(auto& k:ks){
            if(k.hp<=0) continue;
            for(int sub=0; sub<5; ++sub){
                double d=dist(k.p,q);
                if(d<=50.0) break;
                P dir=norm(q-k.p);
                double moveLen=std::min(20.0,d);
                k.p=k.p+dir*moveLen;
                // touch position stop
                if(dist(k.p,q)<50.0) k.p=q+(k.p-q)*0.0 + norm(k.p-q)*50.0;
            }
            pushOutSites(k.p,20.0,sites);
        }
        // knight attacks & aging
        for(auto& k:ks){
            if(k.hp<=0) continue;
            if(dist(k.p,q)<55.0){ qhp-=1; dmgTotal+=1; }
            k.hp-=1;
        }
        // towers fire
        for(auto& tt:tw){
            if(tt.hp<=0) continue;
            double range=std::sqrt(tt.r*tt.r + 1000.0*std::max(0,tt.hp)/PI);
            if(tt.firesThisTurn){
                int bestIdx=-1; double bestD=1e18;
                for(size_t i=0;i<ks.size();++i){
                    if(ks[i].hp<=0)continue;
                    double d=dist(ks[i].p,tt.p);
                    if(d<=range && d<bestD){bestD=d;bestIdx=(int)i;}
                }
                if(bestIdx>=0){
                    double d=dist(ks[bestIdx].p,tt.p);
                    int dmg=3+static_cast<int>((range-(d-tt.r))/200.0);
                    if(dmg<1)dmg=1;
                    ks[bestIdx].hp-=dmg;
                }
            }
            tt.hp-=4;
            tt.firesThisTurn=true;
        }
        // cleanup dead knights
        ks.erase(std::remove_if(ks.begin(),ks.end(),[](const RollKn&k){return k.hp<=0;}),ks.end());
        if(qhp<=0){ return -1e7; }
    }
    double score=qhp*40.0;
    // cover at final position
    int cover=0; double bestTowerDist=1e9;
    for(auto&tt:tw){
        if(tt.hp<=0)continue;
        double range=std::sqrt(tt.r*tt.r+1000.0*tt.hp/PI);
        double d=dist(q,tt.p);
        if(d<=range*0.95)++cover;
        bestTowerDist=std::min(bestTowerDist,d);
    }
    score += cover*45.0;
    // nearest knight distance and crowd penalty at end
    double nkd=500.0; double crowd=0.0;
    for(auto&k:ks){
        double d=dist(k.p,q); nkd=std::min(nkd,d);
        if(d<240.0) crowd += (240.0-d);
    }
    score += nkd*1.4 - crowd*0.35;
    // enemy tower exposure
    int enemyCover=0;
    for(auto&s:sites) if(s.side==1&&s.kind==1&&s.value>0&&dist(q,siteP(s))<towerRange(s)*1.03)++enemyCover;
    score -= enemyCover*120.0;
    // goal progress / completion
    if(goal.valid){
        if(built){
            int ot=0,om=0,ob=0;
            for(auto&ss:sites){
                if(ss.side!=0)continue;
                if(ss.kind==1)++ot; else if(ss.kind==0)++om; else if(ss.kind==2&&ss.sub==0)++ob;
            }
            double b=(goal.roleEnum==6||goal.roleEnum==5)?90.0:65.0;
            if(goal.roleEnum==5) b += ot<2?250.0:(ot<3?150.0:60.0);
            if(goal.roleEnum==1||goal.roleEnum==2) b += om<3?150.0:(om<4?70.0:30.0);
            if(goal.roleEnum==3||goal.roleEnum==4) b += 130.0;
            if(goal.roleEnum==6) b += 300.0;
            score += b;
        } else {
            double gw=1.5;
            if(goal.roleEnum==6) gw=6.0;
            else if(goal.roleEnum==5) gw=3.0;
            else if(goal.roleEnum==3||goal.roleEnum==4) gw=2.5;
            score -= dist(q,goal.center)*gw;
        }
    } else {
        score -= dist(q,q0)*0.05;
    }
    // loop/recent penalty
    for(int h=0;h<recentCount;h++){
        if(dist(q,recent[h])<20.0) score -= 55.0;
    }
    return score;
}

// Rollout decision: returns build flag and move target.
struct RollChoice { bool build=false; P target{}; };
inline RollChoice rolloutChoose(const PublicView&v,P q,int qhp,const Goal&g,
                                const PublicSite* goalSite,bool touchesGoal,
                                const P* recent,int recentCount,bool stressStyle,bool stepPF,P& lastTarget,P home){
    RollGoal rg; rg.valid=(goalSite!=nullptr && g.role!=Role::None);
    if(rg.valid){
        rg.site=goalSite->id; rg.center=siteP(*goalSite); rg.r=goalSite->r;
        rg.kind=g.kind; rg.roleEnum=static_cast<int>(g.role);
        rg.minTurn=0; // caller already checks turn>=minTurn
        rg.touchesNow=touchesGoal;
        if(g.role==Role::NewMine || g.role==Role::UpgradeMine){
            double margin=goalSite->r+105.0;
            rg.mineSafe=true;
            for(auto&u:v.units){
                if(u.side==1 && dist(unitP(u),siteP(*goalSite))<margin){ rg.mineSafe=false; break; }
            }
            if(!rg.mineSafe) rg.valid=false;
        }
    }
    // collect knights (within 650, max 14 nearest)
    std::vector<RollKn> ks;
    for(auto&u:v.units){
        if(u.side==1&&u.type==0&&u.hp>0){
            double d=dist(q,unitP(u));
            if(d<750.0) ks.push_back({unitP(u),u.hp,0});
        }
    }
    if(ks.size()>14){
        std::partial_sort(ks.begin(),ks.begin()+14,ks.end(),[&](const RollKn&a,const RollKn&b){return dist(a.p,q)<dist(b.p,q);});
        ks.resize(14);
    }
    std::vector<RollTower> tw;
    for(auto&s:v.sites){
        if(s.side==0&&s.kind==1&&s.value>0) tw.push_back({siteP(s),(double)s.r,s.value,s.id,true});
    }
    // generate candidate targets
    std::vector<P> cands;
    if(!stressStyle){
        // Heavy: radial pocket samples around towers + home rings
        std::vector<const PublicSite*> towers;
        for(auto&s:v.sites) if(s.side==0&&s.kind==1&&s.value>0) towers.push_back(&s);
        // quick score candidates and keep best ~9
        struct CP{P p; double sc;}; std::vector<CP> pool;
        for(auto* t:towers){
            P c=siteP(*t);
            for(double r: {55.0,110.0,170.0,240.0,310.0}){
                for(int k=0;k<10;k++){
                    double a=2*PI*k/10.0;
                    P p{c.x+std::cos(a)*r,c.y+std::sin(a)*r};
                    if(!validPoint(p,v.sites))continue;
                    int cover=0; for(auto* t2:towers) if(dist(p,siteP(*t2))<=towerRange(*t2)*0.95)++cover;
                    double kd=700; double crowd=0;
                    for(auto&k:ks){ double d=dist(p,k.p); kd=std::min(kd,d); if(d<240) crowd+= (240-d); }
                    double sc=cover*90.0+std::min(kd,400.0)*1.0-crowd*0.25-dist(p,q)*0.30;
                    for(auto&s:v.sites) if(s.side==1&&s.kind==1&&s.value>0&&dist(p,siteP(s))<towerRange(s)*1.04) sc-=280.0;
                    pool.push_back({p,sc});
                }
            }
        }
        if(towers.empty()){
            for(int ring=0;ring<3;ring++){
                double r=50.0+ring*60.0;
                for(int k=0;k<10;k++){double a=2*PI*k/10.0; P p{q.x+std::cos(a)*r,q.y+std::sin(a)*r}; if(validPoint(p,v.sites)) pool.push_back({p,-dist(p,q)});}
            }
        }
        // escape directions away from local enemy centroid
        {
            P cen{0,0}; int cnt=0;
            for(auto&k:ks) if(dist(k.p,q)<320.0){ cen=cen+k.p; ++cnt; }
            if(cnt>0){
                cen=cen*(1.0/cnt);
                P away=norm(q-cen);
                for(double r:{220.0,360.0}){
                    P p=q+away*r;
                    if(validPoint(p,v.sites)) pool.push_back({p, 1500.0});
                }
            }
        }
        std::sort(pool.begin(),pool.end(),[](const CP&a,const CP&b){return a.sc>b.sc;});
        int take=std::min<int>(10,(int)pool.size());
        for(int i=0;i<take;i++) cands.push_back(pool[i].p);
        cands.push_back(q);
    } else {
        // Stress: Voronoi-style safe-pocket sampling with clearance field and crowd terms
        std::vector<const PublicSite*> towers;
        for(auto&s:v.sites) if(s.side==0&&s.kind==1&&s.value>0) towers.push_back(&s);
        struct CP{P p; double sc;}; std::vector<CP> pool;
        for(auto* t:towers){
            P c=siteP(*t);
            for(double r:{30.0,72.0,114.0,156.0,static_cast<double>(t->r)+33.0,240.0,310.0}){
                for(int k=0;k<12;k++){
                    double a=2*PI*k/12.0; P p{c.x+std::cos(a)*r,c.y+std::sin(a)*r};
                    if(!validPoint(p,v.sites))continue;
                    int cover=0; double clearance=1e9;
                    for(auto* t2:towers){
                        double d=dist(p,siteP(*t2)); double rr=towerRange(*t2)*0.95;
                        if(d<=rr){++cover; clearance=std::min(clearance,rr-d);}
                    }
                    if(clearance>1e8) clearance=0;
                    double kd=700; double crowd=0;
                    for(auto&k:ks){ double d=dist(p,k.p); kd=std::min(kd,d); if(d<240.0) crowd+=(240.0-d); }
                    double sc=cover*90.0+std::min(kd,400.0)*1.0-crowd*0.25+std::min(clearance,180.0)*0.12-dist(p,q)*0.30;
                    for(auto&s:v.sites) if(s.side==1&&s.kind==1&&s.value>0&&dist(p,siteP(s))<towerRange(s)*1.04) sc-=280.0;
                    pool.push_back({p,sc});
                }
            }
        }
        if(towers.empty()){
            for(int ring=0;ring<2;ring++){
                double r=45.0+ring*65.0;
                for(int k=0;k<12;k++){double a=2*PI*k/12.0; P p{q.x+std::cos(a)*r,q.y+std::sin(a)*r}; if(validPoint(p,v.sites)) pool.push_back({p,-dist(p,q)});}
            }
        }
        {
            P cen{0,0}; int cnt=0;
            for(auto&k:ks) if(dist(k.p,q)<320.0){ cen=cen+k.p; ++cnt; }
            if(cnt>0){
                cen=cen*(1.0/cnt);
                P away=norm(q-cen);
                for(double r:{220.0,360.0}){
                    P p=q+away*r;
                    if(validPoint(p,v.sites)) pool.push_back({p, 1500.0});
                }
            }
        }
        std::sort(pool.begin(),pool.end(),[](const CP&a,const CP&b){return a.sc>b.sc;});
        int take=std::min<int>(12,(int)pool.size());
        for(int i=0;i<take;i++) cands.push_back(pool[i].p);
        cands.push_back(q);
    }
    // add goal approach candidate if valid
    P approach{};
    if(rg.valid){
        P c=rg.center; P away=home-c;
        if(len(away)<rg.r+40) away=q-c;
        if(len(away)<rg.r+40) away={-1,0};
        approach=c+norm(away)*(rg.r+32.5);
        if(validPoint(approach,v.sites)) cands.push_back(approach);
    }
    double bestScore=-1e18; P bestTarget=q; bool bestBuild=false;
    // build candidate if touching goal
    if(rg.valid && touchesGoal && rg.mineSafe){
        P firstM; bool firstB=false; P noTarget=q;
        double sc=simulateTraj(v,q,qhp,ks,tw,rg,noTarget,true,stepPF,recent,recentCount,firstM,firstB,5);
        if(firstB) sc+=10.0;
        bestScore=sc; bestTarget=q; bestBuild=firstB;
    }
    for(P cand:cands){
        P firstM; bool firstB=false;
        double sc=simulateTraj(v,q,qhp,ks,tw,rg,cand,false,stepPF,recent,recentCount,firstM,firstB,5);
        if(len(lastTarget)>1e-6 && dist(cand,lastTarget)<85.0) sc+=18.0;
        if(sc>bestScore){
            bestScore=sc; bestTarget=cand; bestBuild=false;
        }
    }
    // if best is moving target, return one-step movement via chosen candidate handling
    RollChoice out; out.build=bestBuild;
    if(bestBuild){ out.target=q; lastTarget=q; return out; }
    // Determine first move for chosen target (using direct or potential style)
    P next=q;
    if(stepPF){
        next=potentialFieldStep(v,q,bestTarget,ks,v.sites);
    } else {
        next=steer(v,q,bestTarget,false,nullptr,0);
    }
    pushOutSites(next,30.0,v.sites);
    // if goal touched and we did not choose build, allow direct build when no threat? handled outside
    out.target=next;
    lastTarget=bestTarget;
    return out;
}


struct Policy {
    static constexpr bool stress=false;
    bool init=false;
    P home{};
    int primaryTower=-1;
    int k1Site=-1;
    P enemyHome{1720,800};
    std::array<int,24> knownMineGold{};
    std::array<int,24> knownMineRate{};
    std::array<bool,24> depleted{};
    std::array<bool,24> hadMine{};
    std::array<P,8> recent{}; int rc=0, rn=0;
    int travelGoal=-1; std::vector<P> travelPath; size_t travelIdx=0;
    int activeRole=-1; int activeSite=-1;
    int dbgRole=-1, dbgSite=-1, dbgPrimary=-1, dbgVal=-1;
    std::vector<P> path; size_t pathIdx=0; int pathGoal=-1; P pathTarget{};
    P lastRollTarget{};
    int maxMinesSeen=0;
    std::array<bool,24> everMine{};
    int everMineCount=0;
    bool primaryReinforced=false;
    int activeRepairSite=-1; int activeRepairHigh=0;

    Decision play(const PublicView& v){
        Decision d;
        const PublicUnit* oq=findQueen(v,0); const PublicUnit* eq=findQueen(v,1);
        if(!oq){d.queen=QueenAction::wait(); return d;}
        P q=unitP(*oq);
        if(!init){init=true;home=q; enemyHome=eq?unitP(*eq):P{1720,800};}
        P enemyPos=eq?unitP(*eq):P{1720,800};
        // update public memory for mine depletion
        for(auto&s:v.sites){
            if(s.id<0||s.id>=24) continue;
            if(s.side==0&&s.kind==0){
                hadMine[s.id]=true;
                if(s.gold>=0){knownMineGold[s.id]=s.gold; knownMineRate[s.id]=s.value;}
                depleted[s.id]=false;
            } else if(s.side==-1&&s.kind==-1){
                if(s.gold==0) depleted[s.id]=true;
                else if(s.gold>0){ depleted[s.id]=false; hadMine[s.id]=false; }
                else if(hadMine[s.id] && knownMineGold[s.id]>=0 && knownMineRate[s.id]>0 && knownMineGold[s.id]<=knownMineRate[s.id]*2){
                    depleted[s.id]=true;
                }
            }
        }
        recent[rn]=q; rn=(rn+1)%8; if(rc<8)++rc;
        d.train=train(v);
        if(primaryTower<0){int best=1000000; for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.id<best){best=s.id;primaryTower=s.id;}}
        {int cm=0; for(auto&ss:v.sites)if(ss.side==0&&ss.kind==0){
            ++cm;
            if(ss.id>=0&&ss.id<24&&!everMine[ss.id]){everMine[ss.id]=true;++everMineCount;}
        } if(cm>maxMinesSeen)maxMinesSeen=cm;}
        Goal g=plan(v,home,q,enemyPos);
        if(g.role!=Role::Repair && activeRole==static_cast<int>(g.role) && activeSite>=0){
            const PublicSite* as=findSite(v,activeSite);
            bool ok=false;
            if(as){
                if(g.role==Role::NewMine) ok = (as->kind==-1 && as->side!=1 && as->gold!=0 && !(activeSite<24&&depleted[activeSite]));
                else if(g.role==Role::UpgradeMine) ok = (as->side==0 && as->kind==0 && (as->cap<=0 || as->value<as->cap) && !(activeSite<24&&depleted[activeSite]));
                else if(g.role==Role::K1||g.role==Role::K2||g.role==Role::Tower) ok = (as->kind==-1 && as->side!=1);
            }
            if(ok) g.site=activeSite;
        }
        if(activeRepairSite>=0){
            const PublicSite* rs=findSite(v,activeRepairSite);
            if(rs && rs->side==0 && rs->kind==1 && rs->value>0 && rs->value<activeRepairHigh){
                g.role=Role::Repair; g.site=activeRepairSite; g.kind=BuildKind::Tower;
            } else {
                activeRepairSite=-1; activeRepairHigh=0;
            }
        }
        if(g.role==Role::Repair && g.site>=0 && activeRepairSite<0){
            activeRepairSite=g.site;
            activeRepairHigh = stress?545:((g.site==primaryTower)?790:460);
        }
        if(g.role!=Role::None && g.site>=0){ activeRole=static_cast<int>(g.role); activeSite=g.site; }
        else { activeRole=-1; activeSite=-1; }
        dbgRole=static_cast<int>(g.role); dbgSite=g.site;
        double nk=nearestKnight(v,q);
        bool threat = nk<400.0;
        const PublicSite* gs=g.site>=0?findSite(v,g.site):nullptr;
        bool touchingGoal = gs && g.role!=Role::None && touches(q,*gs) && v.turn>=g.minTurn;
        if(touchingGoal && (g.role==Role::NewMine || g.role==Role::UpgradeMine)){
            for(auto&u:v.units) if(u.side==1 && dist(unitP(u),siteP(*gs))<gs->r+105.0){ touchingGoal=false; break; }
        }
        bool giantRepair=false;
        if(g.role==Role::Repair && gs){
            for(auto&u:v.units) if(u.side==1 && u.type==2 && dist(unitP(u),siteP(*gs))<650.0) giantRepair=true;
        }
        if(giantRepair && touchingGoal){
            travelGoal=-1; d.queen=QueenAction::build_at(g.site,g.kind); return d;
        }
        if(!threat){
            if(v.turn==1 && g.role==Role::NewMine && g.site>=0){
                d.queen=QueenAction::build_at(g.site,BuildKind::Mine); return d;
            }
            if(touchingGoal){
                travelGoal=-1; d.queen=QueenAction::build_at(g.site,g.kind); return d;
            }
        } else {
            RollChoice choice=rolloutChoose(v,q,oq->hp,g,gs,touchingGoal,recent.data(),rc,stress?true:false,stress?true:false,lastRollTarget,home);
            if(choice.build){
                travelGoal=-1; d.queen=QueenAction::build_at(g.site,g.kind); return d;
            }
            if(dist(choice.target,q)>=1.0){
                d.queen=moveTo(choice.target,q); return d;
            }
            d.queen=QueenAction::wait(); return d;
        }
        P target=home; bool followingGoal=false;
        if(gs && g.role!=Role::None && v.turn>=g.minTurn){
            P c=siteP(*gs);
            P away=home-c;
            if(len(away)<gs->r+35) away=q-c;
            if(len(away)<1e-6)away={1,0};
            P approach=c+norm(away)*(gs->r+32.5);
            if(!validPoint(approach,v.sites)){
                for(int k=0;k<16;k++){double a=2*PI*k/16; P cand=c+norm({std::cos(a),std::sin(a)})*(gs->r+33.0); if(validPoint(cand,v.sites)){approach=cand;break;}}
            }
            bool inCover=false;
            for(auto&s:v.sites) if(s.side==0&&s.kind==1&&s.value>0&&dist(c,siteP(s))<=towerRange(s)*0.96) inCover=true;
            if(inCover || !threat || nk>140.0){ target=approach; followingGoal=true; }
            else target=pocketTarget(v,q,home);
        } else {
            target=pocketTarget(v,q,home);
        }
        dbgRole=static_cast<int>(g.role); dbgSite=g.site;
        P next=q;
        if(followingGoal && dist(q,target)>35.0){
            int gid=g.site>=0?g.site:-2;
            if(pathGoal!=gid || len(pathTarget-target)>1.0 || path.empty()){
                path=gridPath(q,target,v.sites); pathIdx=0; pathGoal=gid; pathTarget=target;
            }
            if(!path.empty()){
                while(pathIdx+1<path.size() && dist(q,path[pathIdx])<22.0) ++pathIdx;
                if(pathIdx<path.size() && dist(q,path[pathIdx])>170.0){
                    path=gridPath(q,target,v.sites); pathIdx=0;
                }
                if(pathIdx<path.size()){
                    std::size_t chosen=pathIdx;
                    for(std::size_t j=pathIdx+1;j<path.size();++j){
                        if(dist(q,path[j])<=60.5 && validStep(q,path[j],v.sites)) chosen=j;
                        else if(dist(q,path[j])>60.5) break;
                    }
                    if(chosen!=pathIdx){
                        next=path[chosen]; pathIdx=chosen;
                    } else {
                        P wp=path[pathIdx];
                        if(dist(q,wp)<=60.0 && validStep(q,wp,v.sites)) next=wp;
                        else next=steer(v,q,wp,false,recent.data(),rc);
                    }
                }
            }
        }
        if(dist(next,q)<1.0){
            next=steer(v,q,target,false,recent.data(),rc);
        }
        d.queen=moveTo(next,q);
        return d;
    }
    static const PublicSite* findSite(const PublicView&v,int id){for(auto&s:v.sites)if(s.id==id)return &s;return nullptr;}
    static QueenAction moveTo(P p,P old){
        long long x=std::llround(p.x),y=std::llround(p.y),ox=std::llround(old.x),oy=std::llround(old.y);
        if(x==ox&&y==oy)return QueenAction::wait();
        return QueenAction::move((int)x,(int)y);
    }
    TrainAction train(const PublicView&v){
        TrainAction t; if(v.remaining<=6)return t;
        struct B{int id; double d; int ready;};
        std::vector<B> list;
        for(auto&s:v.sites)if(s.side==0&&s.kind==2&&s.sub==0)
            list.push_back({s.id,dist(siteP(s),home),s.value==0?1:0});
        if(list.empty()) return t;
        std::sort(list.begin(),list.end(),[](const B&a,const B&b){return a.d<b.d;});
        int gold=v.gold;
        if(list.size()==1){
            if(list[0].ready && gold>=80 && v.turn<=32){t.sites.push_back(list[0].id);}
            return t;
        }
        // all except the nearest barracks (K1 near home) are forward producers
        std::vector<int> readyFwd;
        int fwdCount=0;
        for(std::size_t i=1;i<list.size();++i){
            ++fwdCount;
            if(list[i].ready) readyFwd.push_back(list[i].id);
        }
        if(static_cast<int>(readyFwd.size())==fwdCount && gold>=80*fwdCount){
            for(int id:readyFwd)t.sites.push_back(id);
        }
        return t;
    }

    P pocketTarget(const PublicView&v,P q,P home){
        // candidate radial pocket ring points around friendly towers and home, score by cover & knight distance & block LOS
        std::vector<P> pts;
        std::vector<const PublicSite*> towers;
        for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.value>0){
            towers.push_back(&s); P c=siteP(s);
            for(double r:{40.0,90.0,140.0,190.0}){
                for(int k=0;k<12;k++){double a=2*PI*k/12.0;P p{c.x+std::cos(a)*r,c.y+std::sin(a)*r}; if(onMap(p))pts.push_back(p);}
            }
        }
        for(int ring=0;ring<3;ring++){
            double r=50.0+ring*60.0;
            for(int k=0;k<12;k++){double a=2*PI*k/12.0; P p{home.x+std::cos(a)*r,home.y+std::sin(a)*r}; if(onMap(p))pts.push_back(p);}
        }
        if(pts.empty())pts.push_back(home);
        P best=q; double bestScore=-1e18;
        for(P p:pts){
            if(!validPoint(p,v.sites))continue;
            int cover=0;
            for(auto*t:towers) if(dist(p,siteP(*t))<=towerRange(*t)*0.95) ++cover;
            double avoid=0;
            for(auto&s:v.sites)if(s.side==1&&s.kind==1&&s.value>0&&dist(p,siteP(s))<towerRange(s)*1.05) avoid+=300;
            double kd=700;
            for(auto&u:v.units)if(u.side==1&&u.type==0){
                P up=unitP(u);
                // segment blocked by sites?
                bool blocked=false;
                P dv=p-up; double l2=dv.x*dv.x+dv.y*dv.y;
                if(l2>1e-6)for(auto&s:v.sites){
                    double t=((siteP(s).x-up.x)*dv.x+(siteP(s).y-up.y)*dv.y)/l2; t=std::max(0.0,std::min(1.0,t));
                    P pr{up.x+dv.x*t,up.y+dv.y*t}; if(dist(siteP(s),pr)<s.r+19.0){blocked=true;break;}
                }
                if(blocked) kd=std::max(kd,560.0); else kd=std::min(kd,dist(up,p));
            }
            double score=cover*150.0 + std::min(kd,500.0)*1.3 - avoid - dist(p,q)*0.7 - dist(p,home)*0.15;
            if(score>bestScore){bestScore=score;best=p;}
        }
        return best;
    }
    Goal plan(const PublicView&v,P home,P q,P enemyPos){
        int mines=0, rate=0, towers=0, barracks=0;
        const PublicSite* primary=nullptr;
        for(auto&s:v.sites){
            if(s.side!=0)continue;
            if(s.kind==0){mines++; if(s.value>0)rate+=s.value;}
            else if(s.kind==1){towers++; if(s.id==primaryTower) primary=&s;}
            else if(s.kind==2&&s.sub==0)barracks++;
        }
        if(primary==nullptr){int best=1000000;for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.id<best){best=s.id;primary=&s;primaryTower=s.id;}}
        // pick nearest useful empty site to home for mines
        auto pickEmpty = [&](double targetHomeDist, double preferForward)->int
        { (void)preferForward; int best=-1; double bs=1e18;
          for(auto&s:v.sites){
            if(s.kind!=-1||s.side==1) continue;
            if(s.gold==0) continue;
            if(s.id>=0&&s.id<24&&depleted[s.id]) continue;
            P c=siteP(s); double dh=dist(c,home), de=dist(c,enemyPos), dq=dist(c,q);
            double score=0.45*dh + 0.65*dq + (dh>targetHomeDist? (dh-targetHomeDist)*2.2:0) + (de<480? (480-de)*1.2:0);
            for(auto&u:v.units)if(u.side==1){double du=dist(c,unitP(u)); if(du<220) score+=(220-du)*2.0;}
            double bestRatio=1e9;
            for(auto&t:v.sites)if(t.side==0&&t.kind==1&&t.value>0){
                double ratio=dist(c,siteP(t))/std::max(1.0,towerRange(t));
                bestRatio=std::min(bestRatio,ratio);
            }
            if(bestRatio<1e8){
                if(bestRatio>0.95) score+=(bestRatio-0.95)*1800.0;
                if(bestRatio>1.05) score+=1200.0;
            }
            for(auto&t:v.sites)if(t.side==1&&t.kind==1&&t.value>0){
                if(dist(c,siteP(t))<towerRange(t)*1.10) score+=260.0;
            }
            if(score<bs){bs=score;best=s.id;}
          }
          if(best<0)for(auto&s:v.sites)if(s.kind==-1&&s.side!=1&&!(s.id>=0&&s.id<24&&depleted[s.id])){best=s.id;break;}
          return best;
        };
        auto pickUpgrade = [&]()->int{
            int best=-1; double bs=1e18;
            for(auto&s:v.sites){
                if(s.side!=0||s.kind!=0)continue;
                if(s.cap>0&&s.value>=s.cap)continue;
                if(s.gold>=0&&s.gold<=20)continue;
                if(s.id>=0&&s.id<24&&depleted[s.id])continue;
                double sc=dist(siteP(s),q)*0.8+0.2*dist(siteP(s),home)+0.03*s.id;
                if(sc<bs){bs=sc;best=s.id;}
            }
            return best;
        };
        auto pickTowerSite=[&](double nearHome)->int{
            std::vector<P> tpos; for(auto&s:v.sites)if(s.side==0&&s.kind==1)tpos.push_back(siteP(s));
            int best=-1; double bs=1e18;
            for(auto&s:v.sites){
                if(s.kind!=-1||s.side==1)continue;
                P c=siteP(s); double sc;
                if(tpos.empty()) sc=std::fabs(dist(c,home)-nearHome)+0.15*dist(c,home);
                else{
                    double maxE=0,sum=0;
                    for(auto&t:tpos){double d=dist(c,t);maxE=std::max(maxE,d);sum+=d;}
                    sc=maxE*1.6+std::fabs(sum/tpos.size()-240.0)*0.45+0.35*dist(c,home);
                    if(maxE>320) sc+=(maxE-320)*4.0;
                    if(maxE>400) sc+=(maxE-400)*6.0;
                    sc+=0.5*dist(c,enemyPos)*0; // no
                    if(dist(c,home)>480) sc+=(dist(c,home)-480)*2.0;
                }
                if(sc<bs){bs=sc;best=s.id;}
            }
            if(best<0)for(auto&s:v.sites)if(s.kind==-1&&s.side!=1&&s.gold==0){best=s.id;break;}
            return best;
        };
        auto pickForwardBarracks=[&]()->int{
            int best=-1; double bs=1e18;
            for(auto&s:v.sites){
                if(s.kind!=-1||s.side==1) continue;
                if(s.id>=0&&s.id<24&&depleted[s.id]) continue;
                P c=siteP(s);
                double bestTower=1e9; bool inCover=false;
                for(auto&t:v.sites) if(t.side==0&&t.kind==1&&t.value>0){
                    double rr=towerRange(t)*1.18; double d=dist(c,siteP(t));
                    bestTower=std::min(bestTower,d);
                    if(d<=rr) inCover=true;
                }
                if(!inCover) continue;
                double closeToEnemy=dist(c,enemyHome);
                double dh=dist(c,home);
                double sc=closeToEnemy*1.0 + dh*0.20 + bestTower*0.15;
                bool inEnemyFire=false;
                for(auto&t:v.sites) if(t.side==1&&t.kind==1&&t.value>0&&dist(c,siteP(t))<towerRange(t)*1.15){inEnemyFire=true;}
                if(inEnemyFire) sc+=400.0;
                if(sc<bs){bs=sc;best=s.id;}
            }
            if(best<0){
                // fallback closest to enemy within 650 of home
                for(auto&s:v.sites){
                    if(s.kind!=-1||s.side==1) continue;
                    if(s.id>=0&&s.id<24&&depleted[s.id]) continue;
                    P c=siteP(s); double dh=dist(c,home);
                    double sc=dist(c,enemyHome)+0.4*dh+(dh>700?(dh-700)*2:0);
                    if(sc<bs){bs=sc;best=s.id;}
                }
            }
            return best;
        };
        dbgPrimary = primary?primary->id:-1;
        dbgVal = primary?primary->value:-1;
        Goal g;
        int maxMines = 6;
        double cluster = stress?380.0:400.0;
        // opening
        if(mines==0 && towers==0 && barracks==0 && v.turn<=8){g.role=Role::NewMine;g.site=pickEmpty(cluster,0);g.kind=BuildKind::Mine;return g;}
        if(mines==1 && rate<3 && towers==0 && barracks==0 && v.turn<=8){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
        }
        if(barracks==0 && (v.turn>=4 || stress)){
            g.role=Role::K1; g.site=pickEmpty(stress?330:260,0); g.kind=BuildKind::BarracksKnight;
            g.minTurn = stress?8:4;
            return g;
        }
        if(towers==0 && (v.turn>=(stress?12:8))){
            g.role=Role::Tower; g.site=pickTowerSite(stress?220:200); g.kind=BuildKind::Tower;
            g.minTurn = stress?12:8;
            return g;
        }
        // primary tower early reinforcement to its band
        if(primary && towers>=1 && !primaryReinforced){
            if((stress && primary->value>=440)||(!stress && primary->value>=680)) primaryReinforced=true;
            int target = stress?530:700;
            if(primary->value<target){
                g.role=Role::Repair; g.site=primary->id; g.kind=BuildKind::Tower; return g;
            }
        }
        // emergency repair against enemy Giants: sustain the tower they target
        {
            const PublicUnit* giant=nullptr; double gd=650.0;
            for(auto&u:v.units) if(u.side==1&&u.type==2){
                for(auto&t:v.sites) if(t.side==0&&t.kind==1&&t.value>0){
                    double d=dist(unitP(u),siteP(t));
                    if(d<gd){gd=d;giant=&u;}
                }
            }
            if(giant){
                int target=-1; double bd=1e18;
                double cap = stress?530.0:740.0;
                for(auto&t:v.sites)if(t.side==0&&t.kind==1&&t.value>0&&t.value<cap){
                    double d=dist(unitP(*giant),siteP(t));
                    if(d<bd){bd=d;target=t.id;}
                }
                if(target>=0){g.role=Role::Repair;g.site=target;g.kind=BuildKind::Tower;return g;}
            }
        }
        // primary tower maintenance
        if(primary && ((stress && primary->value<300) || (!stress && primary->value<400))){
            g.role=Role::Repair; g.site=primary->id; g.kind=BuildKind::Tower; return g;
        }
        // three-tower compact fortress
        if(towers<2){
            g.role=Role::Tower; g.site=pickTowerSite(240); g.kind=BuildKind::Tower; return g;
        }
        if(towers<3){
            g.role=Role::Tower; g.site=pickTowerSite(240); g.kind=BuildKind::Tower; return g;
        }
        // recharge secondary towers into band before they decay
        {
            int weak=-1, wv=1000000;
            for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.value>0&&s.value<190&&&s!=primary){
                if(s.value<wv){wv=s.value;weak=s.id;}
            }
            if(weak>=0){g.role=Role::Repair;g.site=weak;g.kind=BuildKind::Tower;return g;}
        }
        // ensure at least a second mine before offensive investment
        if(everMineCount<2){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster,0);g.kind=BuildKind::Mine;return g;
        }
        // forward second barracks
        if(barracks<2 && v.turn<205){
            int fwd=pickForwardBarracks();
            if(fwd>=0){g.role=Role::K2; g.site=fwd; g.kind=BuildKind::BarracksKnight; return g;}
        }
        // forward third barracks for synchronized forward bursts
        if(barracks<3 && v.turn<200){
            int fwd=pickForwardBarracks();
            if(fwd>=0){g.role=Role::K2; g.site=fwd; g.kind=BuildKind::BarracksKnight; return g;}
        }
        // critical secondary tower repair
        {
            int weak=-1, wv=1000000;
            for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.value>0&&s.value<65&&&s!=primary){
                if(s.value<wv){wv=s.value;weak=s.id;}
            }
            if(weak>=0){g.role=Role::Repair;g.site=weak;g.kind=BuildKind::Tower;return g;}
        }
        // expand to 5 mines, upgrading to cap
        if(mines<3){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster,0);g.kind=BuildKind::Mine;return g;
        }
        if(mines<4){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster+60,0);g.kind=BuildKind::Mine;return g;
        }
        if(mines<5){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster+120,0);g.kind=BuildKind::Mine;return g;
        }
        int targetIncome = stress?10:11;
        if(rate<targetIncome){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster+160,0);g.kind=BuildKind::Mine;return g;
        }
        int up=pickUpgrade();
        if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
        if(mines<maxMines){
            g.role=Role::NewMine;g.site=pickEmpty(cluster+200,0);g.kind=BuildKind::Mine;return g;
        }
        return g;
    }
};

}  // namespace heavy_detail

// ===========================================================================
// IndependentStressBoss
// ===========================================================================
namespace stress_detail {
using namespace cr011;
constexpr double PI = 3.14159265358979323846;
struct P { double x=0,y=0; };
inline P operator+(P a,P b){return {a.x+b.x,a.y+b.y};}
inline P operator-(P a,P b){return {a.x-b.x,a.y-b.y};}
inline P operator*(P a,double s){return {a.x*s,a.y*s};}
inline double len(P a){return std::sqrt(a.x*a.x+a.y*a.y);}
inline double dist(P a,P b){return len(a-b);}
inline P norm(P a){double n=len(a); if(n<1e-9)return{1,0}; return {a.x/n,a.y/n};}
inline P siteP(const PublicSite&s){return{s.x,s.y};}
inline P unitP(const PublicUnit&u){return{u.x,u.y};}
inline bool onMap(P p){return p.x>=33&&p.x<=1887&&p.y>=33&&p.y<=967;}
inline bool validPoint(P p,const std::vector<PublicSite>&sites){
    if(!onMap(p))return false;
    for(auto&s:sites) if(dist(p,siteP(s))<s.r+31.0) return false;
    return true;
}
inline bool validStep(P from,P to,const std::vector<PublicSite>&sites){
    if(!validPoint(to,sites))return false;
    P mid{(from.x+to.x)*.5,(from.y+to.y)*.5};
    for(auto&s:sites) if(dist(mid,siteP(s))<s.r+30.0) return false;
    return true;
}
inline bool touches(P q,const PublicSite&s){return dist(q,siteP(s))<s.r+34.5;}
inline double towerRange(const PublicSite&s){double hp=s.value>0?s.value:0; return std::sqrt(s.r*s.r+1000.0*hp/PI);}
inline const PublicUnit* findQueen(const PublicView&v,int side){for(auto&u:v.units)if(u.side==side&&u.type==-1)return &u; return nullptr;}
inline double nearestKnight(const PublicView&v,P p,int* count=nullptr){double b=1e9; int c=0; for(auto&u:v.units)if(u.side==1&&u.type==0){b=std::min(b,dist(p,unitP(u))); ++c;} if(count)*count=c; return b;}
inline double nearestEnemyAny(const PublicView&v,P p){double b=1e9; for(auto&u:v.units)if(u.side==1)b=std::min(b,dist(p,unitP(u))); return b;}

// greedy step toward target with obstacle avoidance and recent loop penalty
inline P stepToward(const PublicView&v,P from,P target,const P* recent,int rc,bool avoidEnemyTowers){
    if(dist(from,target)<=60.0 && validStep(from,target,v.sites)) return target;
    P best=from; double bestScore=1e18; bool found=false;
    for(int k=0;k<18;k++){
        double a=2*PI*k/18.0;
        P cand{from.x+std::cos(a)*60.0,from.y+std::sin(a)*60.0};
        if(!validStep(from,cand,v.sites)) continue;
        double score=dist(cand,target);
        for(int h=0;h<rc;h++) if(dist(cand,recent[h])<12.0) score+=800.0;
        for(auto&s:v.sites){
            double clear=dist(cand,siteP(s))-s.r-30.0;
            if(clear<18.0) score+=(18.0-clear)*0.8;
            if(avoidEnemyTowers&&s.side==1&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<towerRange(s)*1.03) score+=200.0;
        }
        if(!found||score<bestScore){bestScore=score;best=cand;found=true;}
    }
    return found?best:from;
}


// greedy threat-aware steering (rev3 prototype): goal attraction + moderate threat avoidance + cover bonus
inline P steer(const PublicView&v,P from,P target,bool threat,const P*recent,int rc){
    if(dist(from,target)<=60.0 && validStep(from,target,v.sites)) return target;
    P best=from; double bestScore=1e18; bool found=false;
    for(int k=0;k<20;k++){
        double a=2*PI*k/20.0;
        P cand{from.x+std::cos(a)*60.0,from.y+std::sin(a)*60.0};
        if(!validStep(from,cand,v.sites)) continue;
        double cost=dist(cand,target)*1.10;
        for(int h=0;h<rc;h++) if(dist(cand,recent[h])<13.0) cost+=600.0;
        for(auto&s:v.sites){
            double clear=dist(cand,siteP(s))-s.r-30.0;
            if(clear<14.0) cost+=(14.0-clear)*1.5;
            if(s.side==1&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<towerRange(s)*1.03) cost+=160.0;
        }
        if(threat){
            int cover=0;
            for(auto&s:v.sites) if(s.side==0&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<=towerRange(s)*0.96) ++cover;
            cost-=cover*55.0;
            for(auto&u:v.units) if(u.side==1&&u.type==0){
                double d=dist(cand,unitP(u));
                if(d<150.0) cost+=(150.0-d)*2.4;
                if(d<75.0) cost+=(75.0-d)*6.0;
            }
        }
        if(!found||cost<bestScore){bestScore=cost;best=cand;found=true;}
    }
    return found?best:from;
}
inline std::vector<P> gridPath(P start,P goal,const std::vector<PublicSite>&sites){
    constexpr int C=64,R=34; constexpr double cell=30.0;
    auto freeCell=[&](int c,int r){
        if(c<0||r<0||c>=C||r>=R)return false;
        P p{c*cell+10.0,r*cell+10.0};
        if(!onMap(p))return false;
        for(auto&s:sites) if(dist(p,siteP(s))<s.r+31.0)return false;
        return true;
    };
    auto nearFree=[&](P p){
        int bc=int((p.x-10.0)/cell),br=int((p.y-10.0)/cell);
        int outC=-1,outR=-1; double bd=1e18;
        for(int dc=-10;dc<=10;dc++)for(int dr=-10;dr<=10;dr++){
            int c=bc+dc,r=br+dr; if(!freeCell(c,r))continue;
            P cp{c*cell+10.0,r*cell+10.0}; double d=dist(cp,p);
            if(d<bd){bd=d;outC=c;outR=r;}
        }
        return std::pair<int,int>{outC,outR};
    };
    auto sc=nearFree(start), gc=nearFree(goal);
    if(sc.first<0||gc.first<0)return {};
    int si=sc.second*C+sc.first, gi=gc.second*C+gc.first;
    std::vector<int> par(C*R,-1); std::vector<int> q; q.reserve(512);
    par[si]=si; q.push_back(si);
    const int dc[4]={1,-1,0,0}, dr[4]={0,0,1,-1};
    bool reached=false;
    for(size_t h=0;h<q.size()&&!reached;h++){
        int cur=q[h]; if(cur==gi){reached=true;break;}
        int cc=cur%C,cr=cur/C;
        for(int k=0;k<4;k++){
            int nc=cc+dc[k],nr=cr+dr[k];
            if(!freeCell(nc,nr))continue;
            int ni=nr*C+nc; if(par[ni]!=-1)continue;
            par[ni]=cur; q.push_back(ni);
        }
    }
    if(!reached)return {};
    std::vector<P> rev;
    int cur=gi;
    while(cur!=si){
        int cc=cur%C,cr=cur/C;
        rev.push_back({cc*cell+10.0,cr*cell+10.0});
        cur=par[cur]; if(cur<0)return {};
    }
    std::reverse(rev.begin(),rev.end());
    rev.push_back(goal);
    return rev;
}
inline P evadeStep(const PublicView&v,P from,const P*recent,int rc){
    P best=from; double bs=-1e18; bool found=false;
    for(int k=0;k<20;k++){
        double a=2*PI*k/20.0;
        P cand{from.x+std::cos(a)*60.0,from.y+std::sin(a)*60.0};
        if(!validStep(from,cand,v.sites))continue;
        double sc=0;
        for(auto&u:v.units)if(u.side==1&&u.type==0){
            double d=dist(cand,unitP(u));
            sc += std::min(d,220.0)*1.0;
        }
        for(int h=0;h<rc;h++) if(dist(cand,recent[h])<12.0) sc-=400.0;
        int cover=0;
        for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<=towerRange(s)*0.96)++cover;
        sc+=cover*70.0;
        for(auto&s:v.sites)if(s.side==1&&s.kind==1&&s.value>0&&dist(cand,siteP(s))<towerRange(s)*1.04)sc-=200.0;
        if(!found||sc>bs){bs=sc;best=cand;found=true;}
    }
    return found?best:from;
}

enum class Role { None, NewMine, UpgradeMine, K1, K2, Tower, Repair };
struct Goal { Role role=Role::None; int site=-1; BuildKind kind=BuildKind::Mine; int minTurn=1; };

struct RollKn { P p; int hp; int id; };
struct RollTower { P p; double r; int hp; int id; bool firesThisTurn; };

struct RollGoal {
    bool valid=false;
    bool mineSafe=true;
    int site=-1;
    P center{};
    double r=0;
    BuildKind kind=BuildKind::Mine;
    int roleEnum=0; // matches Policy Role values when used
    int minTurn=1;
    bool touchesNow=false;
};

inline void pushOutSites(P& p,double pad,const std::vector<PublicSite>&sites){
    for(auto&s:sites){
        double rr=s.r+pad; double dx=p.x-s.x,dy=p.y-s.y;
        double d2v=dx*dx+dy*dy;
        if(d2v<rr*rr){
            double d=std::sqrt(d2v);
            if(d<1e-6){dx=1;dy=0;d=1;}
            p.x=s.x+dx/d*rr; p.y=s.y+dy/d*rr;
        }
    }
    p.x=std::max(30.0,std::min(1890.0,p.x));
    p.y=std::max(30.0,std::min(970.0,p.y));
}

inline P potentialFieldStep(const PublicView&,P from,P target,const std::vector<RollKn>&ks,const std::vector<PublicSite>&sites){
    if(dist(from,target)<=60.0 && validStep(from,target,sites)) return target;
    P g=norm(target-from)*2.0;
    for(const auto&k:ks){
        if(k.hp<=0)continue;
        P dv=from-k.p; double d=len(dv);
        if(d<280.0&&d>1e-6){
            double w=(280.0-d)/280.0;
            P away=norm(dv);
            g=g+away*(w*w*0.15);
            P tang{-away.y,away.x};
            double dot=tang.x*(target.x-from.x)+tang.y*(target.y-from.y);
            double side=dot>=0?1.0:-1.0;
            g=g+tang*(w*0.05*side);
        }
    }
    for(auto&s:sites){
        P c=siteP(s); P dv=from-c; double d=len(dv);
        double clearance=d-(static_cast<double>(s.r)+30.0);
        if(clearance<42.0){
            double w=clearance<0?1.0:(42.0-clearance)/42.0;
            P away=norm(dv);
            P tang{-away.y,away.x};
            double dot=tang.x*(target.x-from.x)+tang.y*(target.y-from.y);
            double side=dot>=0?1.0:-1.0;
            g=g+tang*(w*0.3*side)+away*(w*w*0.1);
        }
    }
    for(auto&s:sites){
        if(s.side==1&&s.kind==1&&s.value>0){
            double rr=towerRange(s)*1.04;
            double d=dist(from,siteP(s));
            if(d<rr&&d>1e-6){
                P away=norm(from-siteP(s));
                g=g+away*0.9;
            }
        }
    }
    if(len(g)<1e-6)g=norm(target-from);
    return from+norm(g)*60.0;
}

// Evaluate one trajectory for a candidate target. Returns score via reference & sets firstMove/firstBuild.
inline double simulateTraj(const PublicView&v,P q0,int qhp0,const std::vector<RollKn>&kn0,
                           const std::vector<RollTower>&tw0,const RollGoal&goal,
                           P target,bool buildAction,bool potentialStyle,
                           const P* recent,int recentCount,P& firstMove,bool& firstBuild,int horizon=5){
    P q=q0; int qhp=qhp0;
    std::vector<RollKn> ks=kn0;
    std::vector<RollTower> tw=tw0;
    bool built=false;
    bool firstDone=false;
    firstMove=q; firstBuild=false;
    double dmgTotal=0;
    const std::vector<PublicSite>& sites=v.sites;
    int H=horizon;
    for(int t=0;t<H;t++){
        bool doingBuild=false;
        // Build action this turn?
        if(!built && goal.valid && goal.minTurn<=0){
            bool mineRole=(goal.roleEnum==1||goal.roleEnum==2);
            if(!(mineRole && !goal.mineSafe)){
                if(t==0 && buildAction) doingBuild=true;
                else if(t>0 && goal.site>=0 && dist(q,goal.center)<=goal.r+34.5) doingBuild=true;
            }
        }
        if(doingBuild){
            built=true;
            if(goal.kind==BuildKind::Tower){
                if(goal.roleEnum==6){ // repair
                    for(auto&tt:tw) if(tt.id==goal.site){ tt.hp=std::min(800,tt.hp+100); }
                } else { // new tower
                    RollTower nt; nt.p=goal.center; nt.r=goal.r; nt.hp=200; nt.id=goal.site; nt.firesThisTurn=false;
                    tw.push_back(nt);
                }
            }
            if(t==0){ firstBuild=true; firstMove=q; firstDone=true; }
        } else {
            // movement
            if(t==0 && !firstDone){ firstBuild=false; }
            P stepTarget=target;
            if(built && buildAction && t>0){
                const RollTower* bt=nullptr; double bd=1e18;
                for(auto&tt:tw){ if(tt.hp<=0)continue; double d=dist(tt.p,q); if(d<bd){bd=d;bt=&tt;} }
                if(bt){
                    P away{-1.0,0.0};
                    double nkd=1e9;
                    for(auto&k:ks){
                        double d=dist(k.p,q);
                        if(d<nkd){ nkd=d; P dv=bt->p-k.p; if(len(dv)>1e-6) away=norm(dv); }
                    }
                    stepTarget=bt->p+away*(bt->r+55.0);
                    if(!validPoint(stepTarget,v.sites)) stepTarget=bt->p+away*(bt->r+65.0);
                }
            }
            if(potentialStyle){
                P nq=potentialFieldStep(v,q,stepTarget,ks,sites);
                q=nq;
            } else {
                q=steer(v,q,stepTarget,false,nullptr,0);
            }
            pushOutSites(q,30.0,sites);
            if(t==0 && !firstDone){ firstMove=q; firstBuild=false; firstDone=true; }
        }
        // Knights move 5 substeps
        for(auto& k:ks){
            if(k.hp<=0) continue;
            for(int sub=0; sub<5; ++sub){
                double d=dist(k.p,q);
                if(d<=50.0) break;
                P dir=norm(q-k.p);
                double moveLen=std::min(20.0,d);
                k.p=k.p+dir*moveLen;
                // touch position stop
                if(dist(k.p,q)<50.0) k.p=q+(k.p-q)*0.0 + norm(k.p-q)*50.0;
            }
            pushOutSites(k.p,20.0,sites);
        }
        // knight attacks & aging
        for(auto& k:ks){
            if(k.hp<=0) continue;
            if(dist(k.p,q)<55.0){ qhp-=1; dmgTotal+=1; }
            k.hp-=1;
        }
        // towers fire
        for(auto& tt:tw){
            if(tt.hp<=0) continue;
            double range=std::sqrt(tt.r*tt.r + 1000.0*std::max(0,tt.hp)/PI);
            if(tt.firesThisTurn){
                int bestIdx=-1; double bestD=1e18;
                for(size_t i=0;i<ks.size();++i){
                    if(ks[i].hp<=0)continue;
                    double d=dist(ks[i].p,tt.p);
                    if(d<=range && d<bestD){bestD=d;bestIdx=(int)i;}
                }
                if(bestIdx>=0){
                    double d=dist(ks[bestIdx].p,tt.p);
                    int dmg=3+static_cast<int>((range-(d-tt.r))/200.0);
                    if(dmg<1)dmg=1;
                    ks[bestIdx].hp-=dmg;
                }
            }
            tt.hp-=4;
            tt.firesThisTurn=true;
        }
        // cleanup dead knights
        ks.erase(std::remove_if(ks.begin(),ks.end(),[](const RollKn&k){return k.hp<=0;}),ks.end());
        if(qhp<=0){ return -1e7; }
    }
    double score=qhp*40.0;
    // cover at final position
    int cover=0; double bestTowerDist=1e9;
    for(auto&tt:tw){
        if(tt.hp<=0)continue;
        double range=std::sqrt(tt.r*tt.r+1000.0*tt.hp/PI);
        double d=dist(q,tt.p);
        if(d<=range*0.95)++cover;
        bestTowerDist=std::min(bestTowerDist,d);
    }
    score += cover*45.0;
    // nearest knight distance and crowd penalty at end
    double nkd=500.0; double crowd=0.0;
    for(auto&k:ks){
        double d=dist(k.p,q); nkd=std::min(nkd,d);
        if(d<240.0) crowd += (240.0-d);
    }
    score += nkd*1.4 - crowd*0.35;
    // enemy tower exposure
    int enemyCover=0;
    for(auto&s:sites) if(s.side==1&&s.kind==1&&s.value>0&&dist(q,siteP(s))<towerRange(s)*1.03)++enemyCover;
    score -= enemyCover*120.0;
    // goal progress / completion
    if(goal.valid){
        if(built){
            int ot=0,om=0,ob=0;
            for(auto&ss:sites){
                if(ss.side!=0)continue;
                if(ss.kind==1)++ot; else if(ss.kind==0)++om; else if(ss.kind==2&&ss.sub==0)++ob;
            }
            double b=(goal.roleEnum==6||goal.roleEnum==5)?90.0:65.0;
            if(goal.roleEnum==5) b += ot<2?250.0:(ot<3?150.0:60.0);
            if(goal.roleEnum==1||goal.roleEnum==2) b += om<3?150.0:(om<4?70.0:30.0);
            if(goal.roleEnum==3||goal.roleEnum==4) b += 130.0;
            if(goal.roleEnum==6) b += 300.0;
            score += b;
        } else {
            double gw=1.5;
            if(goal.roleEnum==6) gw=6.0;
            else if(goal.roleEnum==5) gw=3.0;
            else if(goal.roleEnum==3||goal.roleEnum==4) gw=2.5;
            score -= dist(q,goal.center)*gw;
        }
    } else {
        score -= dist(q,q0)*0.05;
    }
    // loop/recent penalty
    for(int h=0;h<recentCount;h++){
        if(dist(q,recent[h])<20.0) score -= 55.0;
    }
    return score;
}

// Rollout decision: returns build flag and move target.
struct RollChoice { bool build=false; P target{}; };
inline RollChoice rolloutChoose(const PublicView&v,P q,int qhp,const Goal&g,
                                const PublicSite* goalSite,bool touchesGoal,
                                const P* recent,int recentCount,bool stressStyle,bool stepPF,P& lastTarget,P home){
    RollGoal rg; rg.valid=(goalSite!=nullptr && g.role!=Role::None);
    if(rg.valid){
        rg.site=goalSite->id; rg.center=siteP(*goalSite); rg.r=goalSite->r;
        rg.kind=g.kind; rg.roleEnum=static_cast<int>(g.role);
        rg.minTurn=0; // caller already checks turn>=minTurn
        rg.touchesNow=touchesGoal;
        if(g.role==Role::NewMine || g.role==Role::UpgradeMine){
            double margin=goalSite->r+105.0;
            rg.mineSafe=true;
            for(auto&u:v.units){
                if(u.side==1 && dist(unitP(u),siteP(*goalSite))<margin){ rg.mineSafe=false; break; }
            }
            if(!rg.mineSafe) rg.valid=false;
        }
    }
    // collect knights (within 650, max 14 nearest)
    std::vector<RollKn> ks;
    for(auto&u:v.units){
        if(u.side==1&&u.type==0&&u.hp>0){
            double d=dist(q,unitP(u));
            if(d<750.0) ks.push_back({unitP(u),u.hp,0});
        }
    }
    if(ks.size()>14){
        std::partial_sort(ks.begin(),ks.begin()+14,ks.end(),[&](const RollKn&a,const RollKn&b){return dist(a.p,q)<dist(b.p,q);});
        ks.resize(14);
    }
    std::vector<RollTower> tw;
    for(auto&s:v.sites){
        if(s.side==0&&s.kind==1&&s.value>0) tw.push_back({siteP(s),(double)s.r,s.value,s.id,true});
    }
    // generate candidate targets
    std::vector<P> cands;
    if(!stressStyle){
        // Heavy: radial pocket samples around towers + home rings
        std::vector<const PublicSite*> towers;
        for(auto&s:v.sites) if(s.side==0&&s.kind==1&&s.value>0) towers.push_back(&s);
        // quick score candidates and keep best ~9
        struct CP{P p; double sc;}; std::vector<CP> pool;
        for(auto* t:towers){
            P c=siteP(*t);
            for(double r: {55.0,110.0,170.0,240.0,310.0}){
                for(int k=0;k<10;k++){
                    double a=2*PI*k/10.0;
                    P p{c.x+std::cos(a)*r,c.y+std::sin(a)*r};
                    if(!validPoint(p,v.sites))continue;
                    int cover=0; for(auto* t2:towers) if(dist(p,siteP(*t2))<=towerRange(*t2)*0.95)++cover;
                    double kd=700; double crowd=0;
                    for(auto&k:ks){ double d=dist(p,k.p); kd=std::min(kd,d); if(d<240) crowd+= (240-d); }
                    double sc=cover*90.0+std::min(kd,400.0)*1.0-crowd*0.25-dist(p,q)*0.30;
                    for(auto&s:v.sites) if(s.side==1&&s.kind==1&&s.value>0&&dist(p,siteP(s))<towerRange(s)*1.04) sc-=280.0;
                    pool.push_back({p,sc});
                }
            }
        }
        if(towers.empty()){
            for(int ring=0;ring<3;ring++){
                double r=50.0+ring*60.0;
                for(int k=0;k<10;k++){double a=2*PI*k/10.0; P p{q.x+std::cos(a)*r,q.y+std::sin(a)*r}; if(validPoint(p,v.sites)) pool.push_back({p,-dist(p,q)});}
            }
        }
        // escape directions away from local enemy centroid
        {
            P cen{0,0}; int cnt=0;
            for(auto&k:ks) if(dist(k.p,q)<320.0){ cen=cen+k.p; ++cnt; }
            if(cnt>0){
                cen=cen*(1.0/cnt);
                P away=norm(q-cen);
                for(double r:{220.0,360.0}){
                    P p=q+away*r;
                    if(validPoint(p,v.sites)) pool.push_back({p, 1500.0});
                }
            }
        }
        std::sort(pool.begin(),pool.end(),[](const CP&a,const CP&b){return a.sc>b.sc;});
        int take=std::min<int>(10,(int)pool.size());
        for(int i=0;i<take;i++) cands.push_back(pool[i].p);
        cands.push_back(q);
    } else {
        // Stress: Voronoi-style safe-pocket sampling with clearance field and crowd terms
        std::vector<const PublicSite*> towers;
        for(auto&s:v.sites) if(s.side==0&&s.kind==1&&s.value>0) towers.push_back(&s);
        struct CP{P p; double sc;}; std::vector<CP> pool;
        for(auto* t:towers){
            P c=siteP(*t);
            for(double r:{30.0,72.0,114.0,156.0,static_cast<double>(t->r)+33.0,240.0,310.0}){
                for(int k=0;k<12;k++){
                    double a=2*PI*k/12.0; P p{c.x+std::cos(a)*r,c.y+std::sin(a)*r};
                    if(!validPoint(p,v.sites))continue;
                    int cover=0; double clearance=1e9;
                    for(auto* t2:towers){
                        double d=dist(p,siteP(*t2)); double rr=towerRange(*t2)*0.95;
                        if(d<=rr){++cover; clearance=std::min(clearance,rr-d);}
                    }
                    if(clearance>1e8) clearance=0;
                    double kd=700; double crowd=0;
                    for(auto&k:ks){ double d=dist(p,k.p); kd=std::min(kd,d); if(d<240.0) crowd+=(240.0-d); }
                    double sc=cover*90.0+std::min(kd,400.0)*1.0-crowd*0.25+std::min(clearance,180.0)*0.12-dist(p,q)*0.30;
                    for(auto&s:v.sites) if(s.side==1&&s.kind==1&&s.value>0&&dist(p,siteP(s))<towerRange(s)*1.04) sc-=280.0;
                    pool.push_back({p,sc});
                }
            }
        }
        if(towers.empty()){
            for(int ring=0;ring<2;ring++){
                double r=45.0+ring*65.0;
                for(int k=0;k<12;k++){double a=2*PI*k/12.0; P p{q.x+std::cos(a)*r,q.y+std::sin(a)*r}; if(validPoint(p,v.sites)) pool.push_back({p,-dist(p,q)});}
            }
        }
        {
            P cen{0,0}; int cnt=0;
            for(auto&k:ks) if(dist(k.p,q)<320.0){ cen=cen+k.p; ++cnt; }
            if(cnt>0){
                cen=cen*(1.0/cnt);
                P away=norm(q-cen);
                for(double r:{220.0,360.0}){
                    P p=q+away*r;
                    if(validPoint(p,v.sites)) pool.push_back({p, 1500.0});
                }
            }
        }
        std::sort(pool.begin(),pool.end(),[](const CP&a,const CP&b){return a.sc>b.sc;});
        int take=std::min<int>(12,(int)pool.size());
        for(int i=0;i<take;i++) cands.push_back(pool[i].p);
        cands.push_back(q);
    }
    // add goal approach candidate if valid
    P approach{};
    if(rg.valid){
        P c=rg.center; P away=home-c;
        if(len(away)<rg.r+40) away=q-c;
        if(len(away)<rg.r+40) away={-1,0};
        approach=c+norm(away)*(rg.r+32.5);
        if(validPoint(approach,v.sites)) cands.push_back(approach);
    }
    double bestScore=-1e18; P bestTarget=q; bool bestBuild=false;
    // build candidate if touching goal
    if(rg.valid && touchesGoal && rg.mineSafe){
        P firstM; bool firstB=false; P noTarget=q;
        double sc=simulateTraj(v,q,qhp,ks,tw,rg,noTarget,true,stepPF,recent,recentCount,firstM,firstB,5);
        if(firstB) sc+=10.0;
        bestScore=sc; bestTarget=q; bestBuild=firstB;
    }
    for(P cand:cands){
        P firstM; bool firstB=false;
        double sc=simulateTraj(v,q,qhp,ks,tw,rg,cand,false,stepPF,recent,recentCount,firstM,firstB,5);
        if(len(lastTarget)>1e-6 && dist(cand,lastTarget)<85.0) sc+=18.0;
        if(sc>bestScore){
            bestScore=sc; bestTarget=cand; bestBuild=false;
        }
    }
    // if best is moving target, return one-step movement via chosen candidate handling
    RollChoice out; out.build=bestBuild;
    if(bestBuild){ out.target=q; lastTarget=q; return out; }
    // Determine first move for chosen target (using direct or potential style)
    P next=q;
    if(stepPF){
        next=potentialFieldStep(v,q,bestTarget,ks,v.sites);
    } else {
        next=steer(v,q,bestTarget,false,nullptr,0);
    }
    pushOutSites(next,30.0,v.sites);
    // if goal touched and we did not choose build, allow direct build when no threat? handled outside
    out.target=next;
    lastTarget=bestTarget;
    return out;
}


struct Policy {
    static constexpr bool stress=true;
    bool init=false;
    P home{};
    int primaryTower=-1;
    int k1Site=-1;
    P enemyHome{1720,800};
    std::array<int,24> knownMineGold{};
    std::array<int,24> knownMineRate{};
    std::array<bool,24> depleted{};
    std::array<bool,24> hadMine{};
    std::array<P,8> recent{}; int rc=0, rn=0;
    int travelGoal=-1; std::vector<P> travelPath; size_t travelIdx=0;
    int activeRole=-1; int activeSite=-1;
    int dbgRole=-1, dbgSite=-1, dbgPrimary=-1, dbgVal=-1;
    std::vector<P> path; size_t pathIdx=0; int pathGoal=-1; P pathTarget{};
    P lastRollTarget{};
    int maxMinesSeen=0;
    std::array<bool,24> everMine{};
    int everMineCount=0;
    bool primaryReinforced=false;
    int activeRepairSite=-1; int activeRepairHigh=0;

    Decision play(const PublicView& v){
        Decision d;
        const PublicUnit* oq=findQueen(v,0); const PublicUnit* eq=findQueen(v,1);
        if(!oq){d.queen=QueenAction::wait(); return d;}
        P q=unitP(*oq);
        if(!init){init=true;home=q; enemyHome=eq?unitP(*eq):P{1720,800};}
        P enemyPos=eq?unitP(*eq):P{1720,800};
        // update public memory for mine depletion
        for(auto&s:v.sites){
            if(s.id<0||s.id>=24) continue;
            if(s.side==0&&s.kind==0){
                hadMine[s.id]=true;
                if(s.gold>=0){knownMineGold[s.id]=s.gold; knownMineRate[s.id]=s.value;}
                depleted[s.id]=false;
            } else if(s.side==-1&&s.kind==-1){
                if(s.gold==0) depleted[s.id]=true;
                else if(s.gold>0){ depleted[s.id]=false; hadMine[s.id]=false; }
                else if(hadMine[s.id] && knownMineGold[s.id]>=0 && knownMineRate[s.id]>0 && knownMineGold[s.id]<=knownMineRate[s.id]*2){
                    depleted[s.id]=true;
                }
            }
        }
        recent[rn]=q; rn=(rn+1)%8; if(rc<8)++rc;
        d.train=train(v);
        if(primaryTower<0){int best=1000000; for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.id<best){best=s.id;primaryTower=s.id;}}
        {int cm=0; for(auto&ss:v.sites)if(ss.side==0&&ss.kind==0){
            ++cm;
            if(ss.id>=0&&ss.id<24&&!everMine[ss.id]){everMine[ss.id]=true;++everMineCount;}
        } if(cm>maxMinesSeen)maxMinesSeen=cm;}
        Goal g=plan(v,home,q,enemyPos);
        if(g.role!=Role::Repair && activeRole==static_cast<int>(g.role) && activeSite>=0){
            const PublicSite* as=findSite(v,activeSite);
            bool ok=false;
            if(as){
                if(g.role==Role::NewMine) ok = (as->kind==-1 && as->side!=1 && as->gold!=0 && !(activeSite<24&&depleted[activeSite]));
                else if(g.role==Role::UpgradeMine) ok = (as->side==0 && as->kind==0 && (as->cap<=0 || as->value<as->cap) && !(activeSite<24&&depleted[activeSite]));
                else if(g.role==Role::K1||g.role==Role::K2||g.role==Role::Tower) ok = (as->kind==-1 && as->side!=1);
            }
            if(ok) g.site=activeSite;
        }
        if(activeRepairSite>=0){
            const PublicSite* rs=findSite(v,activeRepairSite);
            if(rs && rs->side==0 && rs->kind==1 && rs->value>0 && rs->value<activeRepairHigh){
                g.role=Role::Repair; g.site=activeRepairSite; g.kind=BuildKind::Tower;
            } else {
                activeRepairSite=-1; activeRepairHigh=0;
            }
        }
        if(g.role==Role::Repair && g.site>=0 && activeRepairSite<0){
            activeRepairSite=g.site;
            activeRepairHigh = stress?545:((g.site==primaryTower)?790:460);
        }
        if(g.role!=Role::None && g.site>=0){ activeRole=static_cast<int>(g.role); activeSite=g.site; }
        else { activeRole=-1; activeSite=-1; }
        dbgRole=static_cast<int>(g.role); dbgSite=g.site;
        double nk=nearestKnight(v,q);
        bool threat = nk<400.0;
        const PublicSite* gs=g.site>=0?findSite(v,g.site):nullptr;
        bool touchingGoal = gs && g.role!=Role::None && touches(q,*gs) && v.turn>=g.minTurn;
        if(touchingGoal && (g.role==Role::NewMine || g.role==Role::UpgradeMine)){
            for(auto&u:v.units) if(u.side==1 && dist(unitP(u),siteP(*gs))<gs->r+105.0){ touchingGoal=false; break; }
        }
        bool giantRepair=false;
        if(g.role==Role::Repair && gs){
            for(auto&u:v.units) if(u.side==1 && u.type==2 && dist(unitP(u),siteP(*gs))<650.0) giantRepair=true;
        }
        if(giantRepair && touchingGoal){
            travelGoal=-1; d.queen=QueenAction::build_at(g.site,g.kind); return d;
        }
        if(!threat){
            if(v.turn==1 && g.role==Role::NewMine && g.site>=0){
                d.queen=QueenAction::build_at(g.site,BuildKind::Mine); return d;
            }
            if(touchingGoal){
                travelGoal=-1; d.queen=QueenAction::build_at(g.site,g.kind); return d;
            }
        } else {
            RollChoice choice=rolloutChoose(v,q,oq->hp,g,gs,touchingGoal,recent.data(),rc,stress?true:false,stress?true:false,lastRollTarget,home);
            if(choice.build){
                travelGoal=-1; d.queen=QueenAction::build_at(g.site,g.kind); return d;
            }
            if(dist(choice.target,q)>=1.0){
                d.queen=moveTo(choice.target,q); return d;
            }
            d.queen=QueenAction::wait(); return d;
        }
        P target=home; bool followingGoal=false;
        if(gs && g.role!=Role::None && v.turn>=g.minTurn){
            P c=siteP(*gs);
            P away=home-c;
            if(len(away)<gs->r+35) away=q-c;
            if(len(away)<1e-6)away={1,0};
            P approach=c+norm(away)*(gs->r+32.5);
            if(!validPoint(approach,v.sites)){
                for(int k=0;k<16;k++){double a=2*PI*k/16; P cand=c+norm({std::cos(a),std::sin(a)})*(gs->r+33.0); if(validPoint(cand,v.sites)){approach=cand;break;}}
            }
            bool inCover=false;
            for(auto&s:v.sites) if(s.side==0&&s.kind==1&&s.value>0&&dist(c,siteP(s))<=towerRange(s)*0.96) inCover=true;
            if(inCover || !threat || nk>140.0){ target=approach; followingGoal=true; }
            else target=pocketTarget(v,q,home);
        } else {
            target=pocketTarget(v,q,home);
        }
        dbgRole=static_cast<int>(g.role); dbgSite=g.site;
        P next=q;
        if(followingGoal && dist(q,target)>35.0){
            int gid=g.site>=0?g.site:-2;
            if(pathGoal!=gid || len(pathTarget-target)>1.0 || path.empty()){
                path=gridPath(q,target,v.sites); pathIdx=0; pathGoal=gid; pathTarget=target;
            }
            if(!path.empty()){
                while(pathIdx+1<path.size() && dist(q,path[pathIdx])<22.0) ++pathIdx;
                if(pathIdx<path.size() && dist(q,path[pathIdx])>170.0){
                    path=gridPath(q,target,v.sites); pathIdx=0;
                }
                if(pathIdx<path.size()){
                    std::size_t chosen=pathIdx;
                    for(std::size_t j=pathIdx+1;j<path.size();++j){
                        if(dist(q,path[j])<=60.5 && validStep(q,path[j],v.sites)) chosen=j;
                        else if(dist(q,path[j])>60.5) break;
                    }
                    if(chosen!=pathIdx){
                        next=path[chosen]; pathIdx=chosen;
                    } else {
                        P wp=path[pathIdx];
                        if(dist(q,wp)<=60.0 && validStep(q,wp,v.sites)) next=wp;
                        else next=steer(v,q,wp,false,recent.data(),rc);
                    }
                }
            }
        }
        if(dist(next,q)<1.0){
            next=steer(v,q,target,false,recent.data(),rc);
        }
        d.queen=moveTo(next,q);
        return d;
    }
    static const PublicSite* findSite(const PublicView&v,int id){for(auto&s:v.sites)if(s.id==id)return &s;return nullptr;}
    static QueenAction moveTo(P p,P old){
        long long x=std::llround(p.x),y=std::llround(p.y),ox=std::llround(old.x),oy=std::llround(old.y);
        if(x==ox&&y==oy)return QueenAction::wait();
        return QueenAction::move((int)x,(int)y);
    }
    TrainAction train(const PublicView&v){
        TrainAction t; if(v.remaining<=6)return t;
        struct B{int id; double d; int ready;};
        std::vector<B> list;
        for(auto&s:v.sites)if(s.side==0&&s.kind==2&&s.sub==0)
            list.push_back({s.id,dist(siteP(s),home),s.value==0?1:0});
        if(list.empty()) return t;
        std::sort(list.begin(),list.end(),[](const B&a,const B&b){return a.d<b.d;});
        int gold=v.gold;
        if(list.size()==1){
            if(list[0].ready && gold>=80 && v.turn<=32){t.sites.push_back(list[0].id);}
            return t;
        }
        // all except the nearest barracks (K1 near home) are forward producers
        std::vector<int> readyFwd;
        int fwdCount=0;
        for(std::size_t i=1;i<list.size();++i){
            ++fwdCount;
            if(list[i].ready) readyFwd.push_back(list[i].id);
        }
        if(static_cast<int>(readyFwd.size())==fwdCount && gold>=80*fwdCount){
            for(int id:readyFwd)t.sites.push_back(id);
        }
        return t;
    }

    P pocketTarget(const PublicView&v,P q,P home){
        // candidate radial pocket ring points around friendly towers and home, score by cover & knight distance & block LOS
        std::vector<P> pts;
        std::vector<const PublicSite*> towers;
        for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.value>0){
            towers.push_back(&s); P c=siteP(s);
            for(double r:{40.0,90.0,140.0,190.0}){
                for(int k=0;k<12;k++){double a=2*PI*k/12.0;P p{c.x+std::cos(a)*r,c.y+std::sin(a)*r}; if(onMap(p))pts.push_back(p);}
            }
        }
        for(int ring=0;ring<3;ring++){
            double r=50.0+ring*60.0;
            for(int k=0;k<12;k++){double a=2*PI*k/12.0; P p{home.x+std::cos(a)*r,home.y+std::sin(a)*r}; if(onMap(p))pts.push_back(p);}
        }
        if(pts.empty())pts.push_back(home);
        P best=q; double bestScore=-1e18;
        for(P p:pts){
            if(!validPoint(p,v.sites))continue;
            int cover=0;
            for(auto*t:towers) if(dist(p,siteP(*t))<=towerRange(*t)*0.95) ++cover;
            double avoid=0;
            for(auto&s:v.sites)if(s.side==1&&s.kind==1&&s.value>0&&dist(p,siteP(s))<towerRange(s)*1.05) avoid+=300;
            double kd=700;
            for(auto&u:v.units)if(u.side==1&&u.type==0){
                P up=unitP(u);
                // segment blocked by sites?
                bool blocked=false;
                P dv=p-up; double l2=dv.x*dv.x+dv.y*dv.y;
                if(l2>1e-6)for(auto&s:v.sites){
                    double t=((siteP(s).x-up.x)*dv.x+(siteP(s).y-up.y)*dv.y)/l2; t=std::max(0.0,std::min(1.0,t));
                    P pr{up.x+dv.x*t,up.y+dv.y*t}; if(dist(siteP(s),pr)<s.r+19.0){blocked=true;break;}
                }
                if(blocked) kd=std::max(kd,560.0); else kd=std::min(kd,dist(up,p));
            }
            double score=cover*150.0 + std::min(kd,500.0)*1.3 - avoid - dist(p,q)*0.7 - dist(p,home)*0.15;
            if(score>bestScore){bestScore=score;best=p;}
        }
        return best;
    }
    Goal plan(const PublicView&v,P home,P q,P enemyPos){
        int mines=0, rate=0, towers=0, barracks=0;
        const PublicSite* primary=nullptr;
        for(auto&s:v.sites){
            if(s.side!=0)continue;
            if(s.kind==0){mines++; if(s.value>0)rate+=s.value;}
            else if(s.kind==1){towers++; if(s.id==primaryTower) primary=&s;}
            else if(s.kind==2&&s.sub==0)barracks++;
        }
        if(primary==nullptr){int best=1000000;for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.id<best){best=s.id;primary=&s;primaryTower=s.id;}}
        // pick nearest useful empty site to home for mines
        auto pickEmpty = [&](double targetHomeDist, double preferForward)->int
        { (void)preferForward; int best=-1; double bs=1e18;
          for(auto&s:v.sites){
            if(s.kind!=-1||s.side==1) continue;
            if(s.gold==0) continue;
            if(s.id>=0&&s.id<24&&depleted[s.id]) continue;
            P c=siteP(s); double dh=dist(c,home), de=dist(c,enemyPos), dq=dist(c,q);
            double score=0.45*dh + 0.65*dq + (dh>targetHomeDist? (dh-targetHomeDist)*2.2:0) + (de<480? (480-de)*1.2:0);
            for(auto&u:v.units)if(u.side==1){double du=dist(c,unitP(u)); if(du<220) score+=(220-du)*2.0;}
            double bestRatio=1e9;
            for(auto&t:v.sites)if(t.side==0&&t.kind==1&&t.value>0){
                double ratio=dist(c,siteP(t))/std::max(1.0,towerRange(t));
                bestRatio=std::min(bestRatio,ratio);
            }
            if(bestRatio<1e8){
                if(bestRatio>0.95) score+=(bestRatio-0.95)*1800.0;
                if(bestRatio>1.05) score+=1200.0;
            }
            for(auto&t:v.sites)if(t.side==1&&t.kind==1&&t.value>0){
                if(dist(c,siteP(t))<towerRange(t)*1.10) score+=260.0;
            }
            if(score<bs){bs=score;best=s.id;}
          }
          if(best<0)for(auto&s:v.sites)if(s.kind==-1&&s.side!=1&&!(s.id>=0&&s.id<24&&depleted[s.id])){best=s.id;break;}
          return best;
        };
        auto pickUpgrade = [&]()->int{
            int best=-1; double bs=1e18;
            for(auto&s:v.sites){
                if(s.side!=0||s.kind!=0)continue;
                if(s.cap>0&&s.value>=s.cap)continue;
                if(s.gold>=0&&s.gold<=20)continue;
                if(s.id>=0&&s.id<24&&depleted[s.id])continue;
                double sc=dist(siteP(s),q)*0.8+0.2*dist(siteP(s),home)+0.03*s.id;
                if(sc<bs){bs=sc;best=s.id;}
            }
            return best;
        };
        auto pickTowerSite=[&](double nearHome)->int{
            std::vector<P> tpos; for(auto&s:v.sites)if(s.side==0&&s.kind==1)tpos.push_back(siteP(s));
            int best=-1; double bs=1e18;
            for(auto&s:v.sites){
                if(s.kind!=-1||s.side==1)continue;
                P c=siteP(s); double sc;
                if(tpos.empty()) sc=std::fabs(dist(c,home)-nearHome)+0.15*dist(c,home);
                else{
                    double maxE=0,sum=0;
                    for(auto&t:tpos){double d=dist(c,t);maxE=std::max(maxE,d);sum+=d;}
                    sc=maxE*1.6+std::fabs(sum/tpos.size()-240.0)*0.45+0.35*dist(c,home);
                    if(maxE>320) sc+=(maxE-320)*4.0;
                    if(maxE>400) sc+=(maxE-400)*6.0;
                    sc+=0.5*dist(c,enemyPos)*0; // no
                    if(dist(c,home)>480) sc+=(dist(c,home)-480)*2.0;
                }
                if(sc<bs){bs=sc;best=s.id;}
            }
            if(best<0)for(auto&s:v.sites)if(s.kind==-1&&s.side!=1&&s.gold==0){best=s.id;break;}
            return best;
        };
        auto pickForwardBarracks=[&]()->int{
            int best=-1; double bs=1e18;
            for(auto&s:v.sites){
                if(s.kind!=-1||s.side==1) continue;
                if(s.id>=0&&s.id<24&&depleted[s.id]) continue;
                P c=siteP(s);
                double bestTower=1e9; bool inCover=false;
                for(auto&t:v.sites) if(t.side==0&&t.kind==1&&t.value>0){
                    double rr=towerRange(t)*1.18; double d=dist(c,siteP(t));
                    bestTower=std::min(bestTower,d);
                    if(d<=rr) inCover=true;
                }
                if(!inCover) continue;
                double closeToEnemy=dist(c,enemyHome);
                double dh=dist(c,home);
                double sc=closeToEnemy*1.0 + dh*0.20 + bestTower*0.15;
                bool inEnemyFire=false;
                for(auto&t:v.sites) if(t.side==1&&t.kind==1&&t.value>0&&dist(c,siteP(t))<towerRange(t)*1.15){inEnemyFire=true;}
                if(inEnemyFire) sc+=400.0;
                if(sc<bs){bs=sc;best=s.id;}
            }
            if(best<0){
                // fallback closest to enemy within 650 of home
                for(auto&s:v.sites){
                    if(s.kind!=-1||s.side==1) continue;
                    if(s.id>=0&&s.id<24&&depleted[s.id]) continue;
                    P c=siteP(s); double dh=dist(c,home);
                    double sc=dist(c,enemyHome)+0.4*dh+(dh>700?(dh-700)*2:0);
                    if(sc<bs){bs=sc;best=s.id;}
                }
            }
            return best;
        };
        dbgPrimary = primary?primary->id:-1;
        dbgVal = primary?primary->value:-1;
        Goal g;
        int maxMines = 6;
        double cluster = stress?380.0:400.0;
        // opening
        if(mines==0 && towers==0 && barracks==0 && v.turn<=8){g.role=Role::NewMine;g.site=pickEmpty(cluster,0);g.kind=BuildKind::Mine;return g;}
        if(mines==1 && rate<3 && towers==0 && barracks==0 && v.turn<=8){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
        }
        if(barracks==0 && (v.turn>=4 || stress)){
            g.role=Role::K1; g.site=pickEmpty(stress?330:260,0); g.kind=BuildKind::BarracksKnight;
            g.minTurn = stress?8:4;
            return g;
        }
        if(towers==0 && (v.turn>=(stress?12:8))){
            g.role=Role::Tower; g.site=pickTowerSite(stress?220:200); g.kind=BuildKind::Tower;
            g.minTurn = stress?12:8;
            return g;
        }
        // primary tower early reinforcement to its band
        if(primary && towers>=1 && !primaryReinforced){
            if((stress && primary->value>=440)||(!stress && primary->value>=680)) primaryReinforced=true;
            int target = stress?530:700;
            if(primary->value<target){
                g.role=Role::Repair; g.site=primary->id; g.kind=BuildKind::Tower; return g;
            }
        }
        // emergency repair against enemy Giants: sustain the tower they target
        {
            const PublicUnit* giant=nullptr; double gd=650.0;
            for(auto&u:v.units) if(u.side==1&&u.type==2){
                for(auto&t:v.sites) if(t.side==0&&t.kind==1&&t.value>0){
                    double d=dist(unitP(u),siteP(t));
                    if(d<gd){gd=d;giant=&u;}
                }
            }
            if(giant){
                int target=-1; double bd=1e18;
                double cap = stress?530.0:740.0;
                for(auto&t:v.sites)if(t.side==0&&t.kind==1&&t.value>0&&t.value<cap){
                    double d=dist(unitP(*giant),siteP(t));
                    if(d<bd){bd=d;target=t.id;}
                }
                if(target>=0){g.role=Role::Repair;g.site=target;g.kind=BuildKind::Tower;return g;}
            }
        }
        // primary tower maintenance
        if(primary && ((stress && primary->value<300) || (!stress && primary->value<400))){
            g.role=Role::Repair; g.site=primary->id; g.kind=BuildKind::Tower; return g;
        }
        // three-tower compact fortress
        if(towers<2){
            g.role=Role::Tower; g.site=pickTowerSite(240); g.kind=BuildKind::Tower; return g;
        }
        if(towers<3){
            g.role=Role::Tower; g.site=pickTowerSite(240); g.kind=BuildKind::Tower; return g;
        }
        // recharge secondary towers into band before they decay
        {
            int weak=-1, wv=1000000;
            for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.value>0&&s.value<190&&&s!=primary){
                if(s.value<wv){wv=s.value;weak=s.id;}
            }
            if(weak>=0){g.role=Role::Repair;g.site=weak;g.kind=BuildKind::Tower;return g;}
        }
        // ensure at least a second mine before offensive investment
        if(everMineCount<2){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster,0);g.kind=BuildKind::Mine;return g;
        }
        // forward second barracks
        if(barracks<2 && v.turn<205){
            int fwd=pickForwardBarracks();
            if(fwd>=0){g.role=Role::K2; g.site=fwd; g.kind=BuildKind::BarracksKnight; return g;}
        }
        // forward third barracks for synchronized forward bursts
        if(barracks<3 && v.turn<200){
            int fwd=pickForwardBarracks();
            if(fwd>=0){g.role=Role::K2; g.site=fwd; g.kind=BuildKind::BarracksKnight; return g;}
        }
        // critical secondary tower repair
        {
            int weak=-1, wv=1000000;
            for(auto&s:v.sites)if(s.side==0&&s.kind==1&&s.value>0&&s.value<65&&&s!=primary){
                if(s.value<wv){wv=s.value;weak=s.id;}
            }
            if(weak>=0){g.role=Role::Repair;g.site=weak;g.kind=BuildKind::Tower;return g;}
        }
        // expand to 5 mines, upgrading to cap
        if(mines<3){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster,0);g.kind=BuildKind::Mine;return g;
        }
        if(mines<4){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster+60,0);g.kind=BuildKind::Mine;return g;
        }
        if(mines<5){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster+120,0);g.kind=BuildKind::Mine;return g;
        }
        int targetIncome = stress?10:11;
        if(rate<targetIncome){
            int up=pickUpgrade();
            if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
            g.role=Role::NewMine;g.site=pickEmpty(cluster+160,0);g.kind=BuildKind::Mine;return g;
        }
        int up=pickUpgrade();
        if(up>=0){g.role=Role::UpgradeMine;g.site=up;g.kind=BuildKind::Mine;return g;}
        if(mines<maxMines){
            g.role=Role::NewMine;g.site=pickEmpty(cluster+200,0);g.kind=BuildKind::Mine;return g;
        }
        return g;
    }
};

}  // namespace stress_detail

namespace cr011::opponents::counter {
class HeavyDefenseCounter final : public cr011::IOpponent {
public:
    cr011::Decision play(const cr011::PublicView& v) override {
        return impl_.play(v);
    }

private:
    heavy_detail::Policy impl_;
};

class IndependentStressBoss final : public cr011::IOpponent {
public:
    cr011::Decision play(const cr011::PublicView& v) override {
        return impl_.play(v);
    }

private:
    stress_detail::Policy impl_;
};
}  // namespace cr011::opponents::counter
