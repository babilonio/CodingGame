// CR-010 Wave 2 defense single-mechanism variants (H3 / H4) on CR-005.
// This file is a source-level copy of the CR-005 Player.play/evade logic with
// bounded, gated mechanism switches. With every switch at zero it reproduces
// 42109365.cpp exactly; eval.cpp drives the frozen release directly for the
// baseline rows.
#pragma once
#include <algorithm>
#include <cmath>
#include <map>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace defense {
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
    int depth=3, opening=2, first=4, economy=10, armor=600, towers=3;
    int giant=3, sync=1, forward=1, protect=0, archer=0, flee=420;
    int emergency=3, expand=5, cover=23, rush=0, recover=0, wall=0, reinforce=0, start=0, safe=0, push=100, save=0, fallback=0;
};
using Sites=vector<const Site*>;

// Mechanism switches. Zero values are exact CR-005 behavior.
struct Mods {
    // H3: under enemy Knight/barracks pressure, lower the income gate for
    // the 2nd/3rd tower (tower floor 2 or 3).
    int pressure_tower_floor=0;
    int pressure_income=0;
    // H3: under pressure and danger, with towers below the floor and the
    // nearest Knight farther than danger_min_distance, skip passive evade and
    // pursue the conditional tower step instead.
    int danger_floor=0;
    int danger_min_distance=220;
    // H4: when covered by >= min towers, ignore weak (hp <= weak_hp) Knights
    // when computing danger / threat distance.
    int ignore_weak_min_towers=0;
    int weak_hp=4;
    // H4: when covered by >= 2 towers, shrink the danger radius.
    int compact_flee_radius=0;
    // H4: cap consecutive pure-dodge (evade MOVE/WAIT) turns when the nearest
    // Knight is farther than dodge_cap_min_distance, breaking the streak with
    // a productive build/repair step.
    int dodge_cap=0;
    int dodge_cap_min_distance=180;
};

inline Mods variant(const string &name) {
    Mods m;
    if (name=="baseline") {
        // empty Mods = exact CR-005 behavior (identity-checked against release)
    } else if (name=="h3_floor2_inc2") {
        m.pressure_tower_floor=2; m.pressure_income=2;
    } else if (name=="h3_floor2_inc3") {
        m.pressure_tower_floor=2; m.pressure_income=3;
    } else if (name=="h3_floor3_inc3") {
        m.pressure_tower_floor=3; m.pressure_income=3;
    } else if (name=="h3_danger2_220") {
        m.danger_floor=2; m.danger_min_distance=220;
    } else if (name=="h4_ignore_weak2") {
        m.ignore_weak_min_towers=2; m.weak_hp=4;
    } else if (name=="h4_compact350") {
        m.compact_flee_radius=350;
    } else if (name=="h4_cap4_180") {
        m.dodge_cap=4; m.dodge_cap_min_distance=180;
    } else if (name=="h4_cap6_180") {
        m.dodge_cap=6; m.dodge_cap_min_distance=180;
    } else if (name=="h3h4_floor2_cap6") {
        m.pressure_tower_floor=2; m.pressure_income=3;
        m.dodge_cap=6; m.dodge_cap_min_distance=180;
    } else if (name=="h3h4_floor2_cap4") {
        m.pressure_tower_floor=2; m.pressure_income=3;
        m.dodge_cap=4; m.dodge_cap_min_distance=180;
    } else if (name=="h3h4_floor2_ignoreweak2") {
        m.pressure_tower_floor=2; m.pressure_income=3;
        m.ignore_weak_min_towers=2; m.weak_hp=4;
    } else {
        throw invalid_argument("unknown variant: "+name);
    }
    return m;
}

struct Player {
    int turn=0, target=-1, stalled=0, dodgeStreak=0;
    Point home{},previous{};
    map<int,int> cap,empty,avoid;
    vector<int> lastMines;
    Mods mods;

    Player()=default;
    explicit Player(const Mods &m):mods(m) {}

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

    // Score fixed headings over a short horizon. Only the nearest eight
    // Knights are simulated. No recursion, random samples or clock cutoff.
    string evade(Point q,const vector<Site> &sites,const Sites &towers,
                 const Sites &enemy,vector<Unit> k,int depth,const Site *repair,const Plan &c) const {
        if (k.empty()) return "WAIT";
        sort(k.begin(),k.end(),[&](Unit a,Unit b){return d2(a,q)<d2(b,q);});
        if (k.size()>8) k.resize(8);
        double best=-1e30;
        string order="WAIT";
        for (int i=0;i<17;i++) {
            double a=6.283185307179586*i/16;
            Point delta{i==16?0:60*cos(a),i==16?0:60*sin(a)};
            Point p=q;
            auto creeps=k;
            double score=(i==16 && repair)?100:0;
            for (int t=0;t<max(depth,1);t++) {
                p=project({p.x+delta.x,p.y+delta.y},30,sites);
                for (auto s:enemy) if (dist(*s,p)<s->sub+35) score-=2000;
                for (auto s:towers) score+=0.01*c.cover*clamp(s->sub-dist(*s,p),-200.,140.);
                score-=c.wall*max(0.,120-min({p.x,1920-p.x,p.y,1000-p.y}));
                if (!depth) {
                    for (auto &u:k) score-=2.2*max(0.,260-dist(u,p));
                    break;
                }
                for (auto &u:creeps) if (u.hp>0) {
                    double before=dist(u,p);
                    Point z=step(u,p,100);
                    if (before<=150 && before>0)
                        z={p.x+(u.x-p.x)*50/before,p.y+(u.y-p.y)*50/before};
                    static_cast<Point&>(u)=project(z,20,sites);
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
        stalled=dist(previous,q)<5?stalled+1:0;
        previous=q;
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
        double rawNearest=1e6;
        for (auto &u:threats) rawNearest=min(rawNearest,dist(u,q));
        double nearest=rawNearest;
        if (mods.ignore_weak_min_towers>0 &&
            int(towers.size())>=mods.ignore_weak_min_towers) {
            double filtered=1e6;
            for (auto &u:threats)
                if (u.hp>mods.weak_hp) filtered=min(filtered,dist(u,q));
            nearest=filtered;
        }
        bool pressure=foeKnightBars>0 || (!threats.empty() && rawNearest<650);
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
        bool viaEvade=false;
        auto finish=[&](string action){
            bool pureDodge=action.rfind("MOVE ",0)==0 || action=="WAIT";
            dodgeStreak=(viaEvade && pureDodge)?dodgeStreak+1:0;
            return make_pair(action,train);
        };
        double flee=c.flee;
        if (mods.compact_flee_radius>0 && towers.size()>=2)
            flee=mods.compact_flee_radius;
        bool danger=nearest<(towers.empty()?420:flee);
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
            bool towerBypass=mods.danger_floor>0 &&
                int(towers.size())<mods.danger_floor && pressure &&
                nearest>mods.danger_min_distance;
            bool breakDodge=mods.dodge_cap>0 && dodgeStreak>=mods.dodge_cap &&
                nearest>mods.dodge_cap_min_distance;
            if (!towerBypass && !breakDodge) {
                viaEvade=true;
                return finish(evade(q,sites,towers,hostile,threats,c.depth,repair,c));
            }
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
        else if (count==1) {
            int gate=max(5,c.first);
            if (mods.pressure_tower_floor>=2 && pressure && mods.pressure_income>0)
                gate=min(gate,mods.pressure_income);
            if (income>=gate) want=1;
        } else if (count>=2 && count<c.towers) {
            int gate=c.expand;
            if (mods.pressure_tower_floor>=3 && pressure && mods.pressure_income>0)
                gate=min(gate,mods.pressure_income);
            if (income>=gate) want=1;
        }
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
