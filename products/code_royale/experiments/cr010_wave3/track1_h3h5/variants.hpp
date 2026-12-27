#pragma once
// CR-010 Wave 3 Track 1: 2x2x2 factorial of Wave 2 H3 and H5 mechanisms on
// top of frozen CR-009. This file is the parameterized template for
// run_track.py; with all three switches at their defaults (5 / 0 / 0) the
// Player reproduces CR-009 behavior exactly.
//
// Factor A (H3): under enemy Knight/barracks pressure (an enemy Knight
//   barracks exists, or the nearest enemy Knight is < 650), lower the
//   second-tower income gate from 5 to 3.
// Factor B (H5 repair cap): while trailing in HP after T150
//   (q.hp < enemy.hp, turn >= 150), !danger, and towers >= 3, cap standing
//   and remote routine tower repair at 400 armor instead of 600 / 650.
// Factor C (H5 4th-tower stop): under the same trailing guard, suppress 4th+
//   tower expansion and redirect the economy branch to a non-tower goal.

#ifndef TRACK1_H3_SECOND_GATE
#define TRACK1_H3_SECOND_GATE 5
#endif
#ifndef TRACK1_H5_REPAIR_CAP
#define TRACK1_H5_REPAIR_CAP 0
#endif
#ifndef TRACK1_H5_STOP4
#define TRACK1_H5_STOP4 0
#endif

#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <string>
#include <utility>
#include <vector>
namespace strategy {
using namespace std;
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
struct Config {
    int h3_second_gate=TRACK1_H3_SECOND_GATE;
    int h5_repair_cap=TRACK1_H5_REPAIR_CAP;
    int h5_stop4=TRACK1_H5_STOP4;
};
inline vector<pair<string,Config>> factorial_configs() {
    vector<pair<string,Config>> out;
    const int gates[2]={5,3};
    const int caps[2]={0,400};
    const int stops[2]={0,1};
    for (int gate:gates) for (int cap:caps) for (int stop:stops) {
        Config c;
        c.h3_second_gate=gate;
        c.h5_repair_cap=cap;
        c.h5_stop4=stop;
        string name="h3_"+to_string(gate)+"_h5_"+
            (cap?to_string(cap):"off")+"_stop_"+(stop?"on":"off");
        out.push_back({name,c});
    }
    return out;
}
#ifdef TRACK1_TELEMETRY
struct Telemetry {
    long long turns=0;
    long long h5_guard_turns=0;
    long long h3_pressure_count1_turns=0;
    long long h3_gate_window_turns=0;
    long long h3_triggered_turns=0;
    long long h5_standing_repair_candidates=0;
    long long h5_standing_repair_blocked=0;
    long long h5_remote_repair_candidates=0;
    long long h5_remote_repair_blocked=0;
    long long h5_fourth_tower_want_turns=0;
    long long h5_fourth_tower_suppressed=0;
};
#endif
using Sites=vector<const Site*>;
struct Player {
    Config cfg{};
    bool comeback=false;
    int turn=0, target=-1, stalled=0;
    Point home{},previous{};
    map<int,int> cap,empty,avoid;
    vector<int> lastMines;
#ifdef TRACK1_TELEMETRY
    Telemetry *telemetry=nullptr;
    unsigned last_branch_mask=0;
#endif

    Player()=default;
    explicit Player(const Config &config):cfg(config) {}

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
#ifdef TRACK1_TELEMETRY
        last_branch_mask=0;
#endif
        Sites towers,hostile,ready;
        int income=0,bars=0,giants=0,archers=0,foeKnightBars=0;
        const Site *here=nullptr;
        vector<int> mines;
        for (auto &s:sites) {
            if (s.id==touched) here=&s;
            if (s.cap>0) cap[s.id]=s.cap;
            if (!s.gold) empty[s.id]=1;
            if (s.kind==-1 && find(lastMines.begin(),lastMines.end(),s.id)!=lastMines.end())
                avoid[s.id]=turn+15;
            if (s.side==1 && s.kind==1) hostile.push_back(&s);
            if (s.side==1 && s.kind==2 && s.sub==0) ++foeKnightBars;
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
        bool pressure=foeKnightBars>0 || (!threats.empty() && nearest<650);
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
        // H5 factors B/C share this trailing guard. Both are inactive when
        // their switch is at its CR-009 default.
        bool trailing=turn>=150 && q.hp<enemy.hp;
        bool h5Guard=trailing && !danger && int(towers.size())>=3;
        int armorCap=(cfg.h5_repair_cap>0 && h5Guard)?min(c.armor,cfg.h5_repair_cap):c.armor;
        int remoteTowerCap=(cfg.h5_repair_cap>0 && h5Guard)?cfg.h5_repair_cap:650;
#ifdef TRACK1_TELEMETRY
        if (telemetry) {
            ++telemetry->turns;
            if (h5Guard) ++telemetry->h5_guard_turns;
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
#ifdef TRACK1_TELEMETRY
            if (telemetry && h5Guard && here->kind==1 && here->value<c.armor &&
                (bars || gold<80)) {
                ++telemetry->h5_standing_repair_candidates;
                if (here->value>=armorCap) {
                    ++telemetry->h5_standing_repair_blocked;
                    last_branch_mask|=2;
                }
            }
#endif
            if (here->kind==1 && here->value<armorCap && (bars || gold<80)) return finish(build(*here,1));
        }
        int count=int(towers.size());
        int opening=c.opening;
        bool scouted=any_of(sites.begin(),sites.end(),[](auto &s){return s.cap>0;});
        if (!towers.empty() || none_of(sites.begin(),sites.end(),[](auto &s){
                return s.kind==-1 && s.gold>0;
            })) opening=0;
        if (c.start && (!here || here->kind!=-1 || turn!=1 || here->cap<c.start)) opening=0;
        // H3: lower the second-tower income gate under enemy Knight or
        // Knight-barracks pressure.
        int baseSecondGate=max(5,c.first);
        int secondGate=baseSecondGate;
        if (cfg.h3_second_gate>0 && cfg.h3_second_gate<baseSecondGate && pressure)
            secondGate=min(secondGate,cfg.h3_second_gate);
#ifdef TRACK1_TELEMETRY
        if (telemetry) {
            if (count==1 && pressure) ++telemetry->h3_pressure_count1_turns;
            if (count==1 && pressure && secondGate<baseSecondGate &&
                income>=secondGate && income<baseSecondGate)
                ++telemetry->h3_gate_window_turns;
        }
#endif
        // Build a mine before committing to a forward barracks. Stagger
        // tower investment so training can continue through the first raid.
        int want=0;
        if (danger) want=1;
        else if (!bars && (income>=opening || turn>16) && (income || gold>=80)) want=2;
        else if (!count && income>=c.first) want=1;
        else if (count==1) {
            if (income>=secondGate) {
                want=1;
#ifdef TRACK1_TELEMETRY
                if (telemetry && secondGate<baseSecondGate) {
                    ++telemetry->h3_triggered_turns;
                    last_branch_mask|=1;
                }
#endif
            }
        }
        else if (count>=2 && count<c.towers && income>=c.expand) want=1;
        else if (siege && !giants) want=4;
        else if (c.archer && !archers && income>=7) want=3;
        else if (bars<2 && income>=9) want=2;
        else if (income>=c.economy) want=1;
#ifdef TRACK1_TELEMETRY
        if (telemetry && h5Guard && want==1) ++telemetry->h5_fourth_tower_want_turns;
#endif
        // H5 factor C: suppress 4th+ tower expansion after the branch chain so
        // it never overrides a higher-priority danger/siege/barracks branch.
        if (cfg.h5_stop4 && h5Guard && want==1) {
            want=bars<2?2:((siege && !giants)?4:2);
#ifdef TRACK1_TELEMETRY
            if (telemetry) {
                ++telemetry->h5_fourth_tower_suppressed;
                last_branch_mask|=4;
            }
#endif
        }
        double best=1e9;
        const Site *goal=nullptr;
        int kind=want;
        for (auto &s:sites) {
            double travel=dist(q,s)-s.r-30;
            int k=want;
            double score=travel+0.14*dist(s,home);
            if (s.kind==1 && !s.side) {
#ifdef TRACK1_TELEMETRY
                if (telemetry && h5Guard && s.value<650 && (bars || gold<80)) {
                    ++telemetry->h5_remote_repair_candidates;
                    if (remoteTowerCap<650 && s.value>=remoteTowerCap) {
                        ++telemetry->h5_remote_repair_blocked;
                        last_branch_mask|=2;
                    }
                }
#endif
                if (s.value>=remoteTowerCap || (!bars && gold>=80 && !danger)) continue;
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
