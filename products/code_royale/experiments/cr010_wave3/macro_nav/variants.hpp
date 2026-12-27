#pragma once
// CR-010 Wave 3 Track I4: macro navigation, partial-mine revisit, and Giant
// tower-distance barracks targeting on top of frozen CR-009 candidate.cpp.
//
// Select one of eight bounded configurations with -DCR010_MN_CONFIG=0..7 or
// construct Player(MacroNavConfig):
//   0 cr009_ctrl         unchanged frozen CR-009 control
//   1 safe_transit       hostile-fire/stall/low-progress circle steering
//   2 mine_revisit_all   revisit friendly interrupted mines (value<cap)
//   3 mine_revisit_gap2  revisit only cap-value>=2 and gold>=40
//   4 giant_site_tower   score Giant barracks sites to nearest hostile tower
//   5 nav_plus_mine      safe_transit + mine_revisit_all
//   6 nav_plus_giant     safe_transit + giant_site_tower
//   7 all_three          safe_transit + mine_revisit_all + giant_site_tower
//
// With CR010_MN_CONFIG=0 every decision path and tie-break reproduces
// products/code_royale/experiments/cr009/candidate.cpp exactly.

#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#ifndef CR010_MN_CONFIG
#define CR010_MN_CONFIG 0
#endif

namespace strategy {
using namespace std;

struct Point {double x=0,y=0;};
struct Site: Point {int id,r,gold,cap,kind,side,value,sub;};
struct Unit: Point {int side,type,hp;};
inline double sq(double x) {return x*x;}
inline double d2(Point a,Point b) {return sq(a.x-b.x)+sq(a.y-b.y);}
inline double dist(Point a,Point b) {return sqrt(d2(a,b));}
inline Point step(Point a,Point b,double speed) {
    double f=speed/max(speed,dist(a,b));
    return {a.x+f*(b.x-a.x),a.y+f*(b.y-a.y)};
}
inline string moveTo(Point a) {
    return "MOVE "+to_string(clamp(int(round(a.x)),30,1890))+" "+
        to_string(clamp(int(round(a.y)),30,970));
}
inline string build(const Site &s,int k) {
    static const char *names[]={"MINE","TOWER","BARRACKS-KNIGHT","BARRACKS-ARCHER","BARRACKS-GIANT"};
    return "BUILD "+to_string(s.id)+" "+names[k];
}
struct Plan {
    int substeps=1, commit=1, unblock=1, deficit=5;
    int depth=3, opening=2, first=4, economy=10, armor=600, towers=3;
    int giant=3, sync=1, forward=1, protect=0, archer=0, flee=420;
    int emergency=3, expand=5, cover=23, rush=0, recover=0, wall=0, reinforce=0, start=0, safe=0, push=100, save=0, fallback=0;
};

struct MacroNavConfig {
    int id=0;
    bool safe_transit=false;
    int mine_revisit=0;       // 0 off, 1 all, 2 gap>=2 and gold>=40
    bool giant_site_tower=false;
};

inline const char *macro_nav_config_name(int id) {
    static const char *names[]={
        "cr009_ctrl","safe_transit","mine_revisit_all","mine_revisit_gap2",
        "giant_site_tower","nav_plus_mine","nav_plus_giant","all_three"};
    if (id<0 || id>7) return "invalid";
    return names[id];
}

inline MacroNavConfig macro_nav_config_for(int id) {
    MacroNavConfig c;
    c.id=id;
    switch (id) {
        case 0:
            break;
        case 1:
            c.safe_transit=true;
            break;
        case 2:
            c.mine_revisit=1;
            break;
        case 3:
            c.mine_revisit=2;
            break;
        case 4:
            c.giant_site_tower=true;
            break;
        case 5:
            c.safe_transit=true;
            c.mine_revisit=1;
            break;
        case 6:
            c.safe_transit=true;
            c.giant_site_tower=true;
            break;
        case 7:
            c.safe_transit=true;
            c.mine_revisit=1;
            c.giant_site_tower=true;
            break;
        default:
            throw invalid_argument("unknown macro_nav config:");
    }
    return c;
}

#ifdef CR010_MN_TELEMETRY
struct MacroNavTelemetry {
    long long safe_transit_steers=0;
    long long safe_transit_hostile=0;
    long long safe_transit_stall=0;
    long long safe_transit_low_progress=0;
    long long mine_revisit_build_orders=0;
    long long giant_site_picks=0;
    double giant_site_nearest_tower_sum=0.0;
};
#endif

using Sites=vector<const Site*>;
struct Player {
    bool comeback=false;
    int turn=0, target=-1, stalled=0;
    Point home{},previous{};
    map<int,int> cap,empty,avoid;
    vector<int> lastMines;
    MacroNavConfig cfg{};
#ifdef CR010_MN_TELEMETRY
    MacroNavTelemetry telemetry;
#endif

    Player() : cfg(macro_nav_config_for(CR010_MN_CONFIG)) {}
    explicit Player(const MacroNavConfig &config) : cfg(config) {}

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

    pair<string,string> play(const vector<Site>&sites,const vector<Unit>&units,
                             int gold,int touched,const Plan &c=Plan{}) {
        Unit q{},enemy{};
        vector<Unit> threats;
        bool giantOut=false;
        for (auto u:units) {
            if (u.type==-1) (u.side?enemy:q)=u;
            if (u.side && u.type==0) threats.push_back(u);
            if (!u.side && u.type==2) giantOut=true;
        }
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
        bool siege=int(hostile.size())>=c.giant && income>=6 && turn<214;
        sort(ready.begin(),ready.end(),[&](auto a,auto b){
            return a->sub!=b->sub?a->sub>b->sub:d2(*a,enemy)<d2(*b,enemy);
        });
        string train="TRAIN";
        int cash=gold;
        for (auto s:ready) {
            if (s->sub==2 && (!siege || giantOut)) continue;
            if (s->sub==1 && (!c.archer || nearest>700)) continue;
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
        if (danger && here && !here->side && here->kind==0 &&
            int(towers.size())<c.emergency) return finish(build(*here,1));
        if (c.recover && danger && here && here->kind==-1 && towers.size()>=2 &&
            nearest>200 && income<3 && here->gold>0) return finish(build(*here,0));
        if (danger && here && here->kind==-1 && (towers.empty() || nearest>155))
            return finish(build(*here,1));
        if (danger && !towers.empty()) {
            if (c.fallback || sites.size()>48 || threats.size()>32) {
                auto closest=*min_element(towers.begin(),towers.end(),[&](auto a,auto b){
                    return d2(q,*a)<d2(q,*b);
                });
                return finish(build(*closest,1));
            }
            const Site *repair=here && !here->side && here->kind==1 && here->value<700?here:nullptr;
            if (repair && nearest>200 && repair->value<c.armor) return finish(build(*repair,1));
            Plan micro=c;
            if (!comeback) micro.substeps=0;
            return finish(evade(q,sites,towers,hostile,threats,micro.substeps?c.depth:3,repair,micro));
        }
        if (!danger && here && !here->side) {
            if (!here->kind && here->value<here->cap && here->gold>0)
                return finish(build(*here,0));
            if (here->kind==1 && here->value<c.armor && (bars || gold<80)) return finish(build(*here,1));
        }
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
        else if (!bars && (income>=opening || turn>16) && (income || gold>=80)) want=2;
        else if (!count && income>=c.first) want=1;
        else if (count==1 && income>=max(5,c.first)) want=1;
        else if (count>=2 && count<c.towers && income>=c.expand) want=1;
        else if (siege && !giants) want=4;
        else if (c.archer && !archers && income>=7) want=3;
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
                if (s.value>=650 || (!bars && gold>=80 && !danger)) continue;
                // Safe expansion: let a requested barracks outrank routine
                // maintenance. Critical repairs are still eligible.
                if (comeback && c.unblock && want>=2 && s.value>=300) continue;
                k=1;
                score+=s.value*0.65+((want!=1 || count<c.towers)?420:0);
                if (s.value<125 && count<=3 && income>=3) score-=440;
                if (s.value<250 && count<=3 && income>=3) score-=c.reinforce;
            } else if (cfg.mine_revisit && !want && !danger &&
                       s.side==0 && s.kind==0 && s.value<s.cap && s.gold>0 &&
                       (cfg.mine_revisit==1 ||
                        (s.cap-s.value>=2 && s.gold>=40))) {
                k=0;
                score-=40*(s.cap-s.value);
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
            } else if (k==4 && cfg.giant_site_tower && !hostile.empty()) {
                double nearestTower=1e9;
                for (auto h:hostile) nearestTower=min(nearestTower,dist(s,*h));
                score+=(c.forward && scouted?0.01*c.push:0.22)*nearestTower;
            } else score+=(c.forward && scouted?0.01*c.push:0.22)*dist(s,enemy);
            if (c.safe) for (auto h:towers)
                if (dist(s,*h)<h->sub) score-=c.safe;
            if (s.id==target && stalled<=2) score-=65;
            if (avoid[s.id]>turn && s.id==target && stalled>2) score+=500;
            for (auto h:hostile) if (dist(s,*h)<h->sub+80) score+=2000;
            if (score<best) {best=score; goal=&s; kind=k;}
        }
        if (!goal || best>=2000) return finish("WAIT");
        target=goal->id;
        if (goal!=here) {
            if (cfg.safe_transit) {
                Point next=project(step(q,*goal,60),30,sites);
                bool hostileEntry=false;
                for (auto h:hostile)
                    if (dist(next,*h)<h->sub+35) {hostileEntry=true; break;}
                bool lowProgress=dist(q,*goal)-dist(next,*goal)<25;
                if (hostileEntry || stalled>=1 || lowProgress) {
#ifdef CR010_MN_TELEMETRY
                    ++telemetry.safe_transit_steers;
                    if (hostileEntry) ++telemetry.safe_transit_hostile;
                    if (stalled>=1) ++telemetry.safe_transit_stall;
                    if (lowProgress) ++telemetry.safe_transit_low_progress;
#endif
                    Point aim=*goal, safeAim=*goal, penAim=*goal;
                    bool foundSafe=false, foundPen=false;
                    double bestSafeD=1e9, bestPen=1e9, bestPenD=1e9;
                    for (int i=0;i<16;i++) {
                        double a=6.283185307179586*i/16;
                        Point z=project({q.x+60*cos(a),q.y+60*sin(a)},30,sites);
                        if (dist(q,z)<42) continue;
                        double reach=dist(z,*goal);
                        bool safe=true;
                        double maxPen=0;
                        for (auto h:hostile) {
                            double pen=h->sub+35-dist(z,*h);
                            if (pen>0) safe=false;
                            if (pen>maxPen) maxPen=pen;
                        }
                        if (safe) {
                            if (!foundSafe || reach<bestSafeD) {
                                foundSafe=true;
                                bestSafeD=reach;
                                safeAim=z;
                            }
                        } else if (!foundPen || maxPen<bestPen-1e-9 ||
                                   (fabs(maxPen-bestPen)<=1e-9 && reach<bestPenD)) {
                            foundPen=true;
                            bestPen=maxPen;
                            bestPenD=reach;
                            penAim=z;
                        }
                    }
                    if (foundSafe) aim=safeAim;
                    else if (foundPen) aim=penAim;
                    if (stalled>=4) avoid[target]=turn+10;
                    return finish(moveTo(aim));
                }
            } else if (stalled>=2) {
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
        }
#ifdef CR010_MN_TELEMETRY
        if (cfg.mine_revisit && kind==0 && goal->side==0 && goal->kind==0 &&
            goal->value<goal->cap)
            ++telemetry.mine_revisit_build_orders;
        if (cfg.giant_site_tower && kind==4 && !hostile.empty()) {
            double nearestTower=1e9;
            for (auto h:hostile) nearestTower=min(nearestTower,dist(*goal,*h));
            ++telemetry.giant_site_picks;
            telemetry.giant_site_nearest_tower_sum+=nearestTower;
        }
#endif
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
