#pragma once
#include <bits/stdc++.h>

namespace arena {
using namespace std;
constexpr double pi = 3.141592653589793;
constexpr int cost[] = {80,100,140}, delay[] = {5,8,10}, countUnits[] = {4,2,1};
constexpr int health[] = {25,45,200}, speed[] = {100,75,50};
constexpr int radii[] = {30,20,25,40}, weights[] = {100,4,9,20};

struct Point { double x=0, y=0; };
double sq(double x) { return x*x; }
double d2(Point a, Point b) { return sq(a.x-b.x)+sq(a.y-b.y); }
double dist(Point a, Point b) { return sqrt(d2(a,b)); }
Point toward(Point a, Point b, int step) {
    double f = step/max(double(step),dist(a,b));
    return {a.x+(b.x-a.x)*f, a.y+(b.y-a.y)*f};
}
struct Site : Point {
    int r, id, gold, cap, kind=-1, side=-1, value=-1, sub=-1;
    void clear() { kind=side=value=sub=-1; }
    int range() const { return int(sqrt(value*1000/pi + r*r)); }
};
struct Unit : Point {
    int side, type, hp;
    int r() const { return radii[type+1]; }
    bool touches(const Site &s) const { return d2(*this,s)<sq(r()+s.r+5); }
};
struct Order {
    int id=-1, kind=-1, sub=-1;
    Point target{};
    vector<int> train;
    Order() = default;
    Order(string queen, string training) {
        string op, what;
        istringstream a(queen), b(training);
        a>>op;
        if (op=="BUILD") {
            a>>id>>what;
            kind=what=="MINE"?0:what=="TOWER"?1:2;
            if (kind==2) sub=what=="BARRACKS-KNIGHT"?0:what=="BARRACKS-ARCHER"?1:2;
        } else if (op=="MOVE") {
            a>>target.x>>target.y;
            kind=-2;
        } else if (op!="WAIT") throw runtime_error("unknown action");
        b>>op;
        if (op!="TRAIN") throw runtime_error("missing TRAIN");
        int i;
        while (b>>i) train.push_back(i);
    }
};
struct Game {
    vector<Site> sites;
    vector<Unit> units; // queens first, then creeps in creation order
    int gold[2]={100,100}, hits[2]={}, spent[2]={}, waves[2][3]={}, t=0;
    int passes=8;
    bool alternate=false;

    int touched(int p) const {
        for (auto &s:sites) if (units[p].touches(s)) return s.id;
        return -1;
    }
    int income(int p) const {
        int n=0;
        for (auto &s:sites) if (s.side==p && s.kind==0) n+=s.value;
        return n;
    }
    // Project penetrations along the line of centers. Keep one unit of slack
    // against sites to avoid ping-pong after integer rounding.
    void collide() {
        for (int pass=0;pass<passes;pass++) {
            bool moved=false;
            for (size_t i=0;i<units.size();i++) {
                Unit &u=units[i];
                auto push=[&](Point &b, double limit, double share) {
                    double l2=d2(u,b);
                    if (l2>=limit*limit) return;
                    double d=sqrt(l2), f=(limit+(alternate?0.01:1)-d);
                    double dx=d?(u.x-b.x)*f/d:f, dy=d?(u.y-b.y)*f/d:0;
                    u.x+=dx*share;
                    u.y+=dy*share;
                    if (share<1) {
                        b.x-=dx*(1-share);
                        b.y-=dy*(1-share);
                    }
                    moved=true;
                };
                for (auto &s:sites) push(s,u.r()+s.r,1);
                for (size_t j=0;j<i;j++) {
                    Unit &v=units[j];
                    double w=weights[v.type+1];
                    push(v,u.r()+v.r(),w/(w+weights[u.type+1]));
                }
                double r=u.r();
                Point before=u;
                u.x=clamp(u.x,r,1920-r);
                u.y=clamp(u.y,r,1000-r);
                moved|=d2(before,u)>0;
            }
            if (!moved) break;
        }
    }
    void purchase(int p, int id, bool replay) {
        Site &s=sites.at(id);
        if (s.side!=p || s.kind!=2 || s.value || (!replay && gold[p]<cost[s.sub])) {
            if (replay) return; // historical commands can repeat a busy id
            throw runtime_error("invalid purchase");
        }
        s.value=delay[s.sub];
        gold[p]-=cost[s.sub];
        spent[p]+=cost[s.sub];
        waves[p][s.sub]++;
    }
    void act(int p, const Order &a) {
        Unit &q=units[p];
        if (a.kind==-1) return;
        if (a.kind==-2) {
            static_cast<Point&>(q)=toward(q,a.target,60);
            return;
        }
        Site &s=sites.at(a.id);
        if (!q.touches(s)) {
            static_cast<Point&>(q)=toward(q,s,60);
            return;
        }
        if ((s.kind==2 && s.value && s.side==p) || (s.kind==1 && s.side!=p)) return;
        bool same=s.side==p && s.kind==a.kind;
        if (a.kind==0 && !s.gold) return;
        s.side=p;
        s.kind=a.kind;
        s.sub=a.sub;
        if (!s.kind) s.value=same?min(s.value+1,s.cap):1;
        if (s.kind==1) {
            s.value=same?min(s.value+100,800):200;
            s.sub=s.range();
        }
        if (s.kind==2) s.value=0;
    }
    Unit *nearest(const Unit &u) {
        Unit *best=nullptr;
        for (auto &v:units) if (v.type>=0 && v.side!=u.side &&
            (!best || d2(u,v)<d2(u,*best))) best=&v;
        return best;
    }
    Site *tower(const Unit &u) {
        Site *best=nullptr;
        for (auto &s:sites) if (s.kind==1 && s.side!=u.side &&
            (!best || d2(u,s)<d2(u,*best))) best=&s;
        return best;
    }
    void march() {
        vector<Point> next;
        for (auto &u:units) if (u.type>=0) {
            Point goal=units[1-u.side];
            if (u.type==1) {
                Unit *v=nearest(u);
                if (v) goal=dist(u,*v)<=200?Point(u):Point(*v);
            }
            if (u.type==2) {
                Site *s=tower(u);
                if (s) goal=*s;
            }
            next.push_back(toward(u,goal,min(speed[u.type],max(1,int(dist(u,goal))-1))));
        }
        for (size_t i=0;i<next.size();i++) static_cast<Point&>(units[i+2])=next[i];
        collide();
    }
    void combat() {
        for (auto &u:units) {
            Unit &q=units[1-u.side];
            if (u.type==0 && d2(u,q)<55*55) {
                q.hp--;
                hits[u.side]++;
            } else if (u.type==1) {
                Unit *v=nearest(u);
                if (v && dist(u,*v)<=200) v->hp-=v->type==2?10:2;
            } else if (u.type==2) {
                Site *s=tower(u);
                if (s && u.touches(*s)) s->value-=80;
            }
            for (auto &s:sites) if (s.side==1-u.side && u.touches(s) &&
                (s.kind==0 || (s.kind==2 && u.type==-1))) s.clear();
        }
        for (auto &s:sites) if (s.kind==1) {
            if (s.value>0) {
                Unit *v=nullptr;
                double best=sq(s.sub);
                for (auto &u:units) if (u.type>=0 && u.side!=s.side && u.hp>0 && d2(u,s)<best) {
                    v=&u;
                    best=d2(u,s);
                }
                Unit &q=units[1-s.side];
                if (!v && d2(s,q)<best) v=&q;
                if (v) v->hp-=(v->type<0?1:3)+int((s.sub-dist(s,*v))/200);
            }
            s.value-=4;
            if (s.value<=0) s.clear();
            else s.sub=s.range();
        }
    }
    void produce() {
        bool spawned=false;
        for (auto &s:sites) {
            if (s.kind==2 && s.value>0 && !--s.value) {
                int k=s.sub;
                for (int i=0;i<countUnits[k];i++) {
                    double a=2*pi*i/countUnits[k]+(alternate?pi/4:0);
                    double r=s.r+radii[k+1]+1;
                    units.push_back({{s.x+r*cos(a),s.y+r*sin(a)},s.side,k,health[k]});
                }
                spawned=true;
            } else if (s.kind==0) {
                int pay=min(s.value,s.gold);
                gold[s.side]+=pay;
                s.gold-=pay;
                if (!s.gold) s.clear();
            }
        }
        units.erase(remove_if(units.begin()+2,units.end(),[](Unit &u){return --u.hp<=0;}),units.end());
        if (spawned) collide();
        for (auto &u:units) {
            u.x=round(u.x);
            u.y=round(u.y);
        }
    }
    void step(const array<Order,2> &a, bool replay=false) {
        for (int p:{0,1}) for (int i:a[p].train) purchase(p,i,replay);
        // The second actor has priority when both builds are in contact.
        bool contest=a[0].id>=0 && a[0].id==a[1].id &&
            units[0].touches(sites.at(a[0].id)) && units[1].touches(sites.at(a[0].id));
        if (!contest) act(t%2,a[t%2]);
        act(1-t%2,a[1-t%2]);
        march();
        combat();
        produce();
        t++;
    }
};
} // namespace arena
