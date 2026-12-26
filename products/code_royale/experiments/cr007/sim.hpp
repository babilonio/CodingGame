#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <sstream>
#include <string>
#include <vector>

namespace royale {
using namespace std;
struct Profile { int turns, knight, birthPasses=999; };
constexpr Profile pinned{200,30}, liveGold{250,25,1};
constexpr int cost[]={80,100,140}, duration[]={5,8,10}, batch[]={4,2,1};
constexpr int radius[]={20,25,40}, mass[]={4,9,20};
struct Random {
    uint64_t state;
    explicit Random(int64_t seed):state(uint64_t(seed)^0x5deece66dULL){}
    int next(int n) {
        while (true) {
            state=(state*0x5deece66dULL+11)&((1ULL<<48)-1);
            uint64_t b=state>>17;
            if (!(n&(n-1))) return (b*n)>>31;
            if (b-b%n+n-1 < (1ULL<<31)) return b%n;
        }
    }
};
struct Point {
    double x,y;
    Point operator+(Point b) const {return {x+b.x,y+b.y};}
    Point operator-(Point b) const {return {x-b.x,y-b.y};}
    double norm() const {return x*x+y*y;}
    Point resize(double d) const {
        if (norm()<1e-12) return {d,0};
        double length=sqrt(norm());
        return {x/length*d,y/length*d};
    }
    Point towards(Point b,double d) const {
        return (b-*this).norm()<d*d ? b : *this+(b-*this).resize(d);
    }
    Point snap() const {return {floor(x+.5),floor(y+.5)};}
};
inline double d2(Point a,Point b){return (a-b).norm();}
struct Body:Point {
    int r,m;
    void set(Point p){if (!m || p.x || p.y) static_cast<Point&>(*this)=p;}
    bool touches(Body b) const {int rsum=r+b.r+5; return d2(*this,b)<rsum*rsum;}
};
struct Site:Body {
    int id,cap,gold;
    int side=-1,kind=-1,a=-1,b=-1;
    void clear(){side=kind=a=b=-1;}
};
struct Unit:Body {
    int side,type,hp;
    void hit(int amount){hp=max(0,hp-amount);}
};
// Once all sites are clamped and mutually disjoint, site-site pairs cannot
// change any position. Still visit each site against every movable body.
inline bool sweep(const vector<Body*>& bodies,int gap=0,int moving=-1){
    bool changed=false;
    for (Body* a:bodies){
        double pad=a->r+(a->m?0:90);
        a->set({clamp(a->x,pad,1920-pad),clamp(a->y,pad,1000-pad)});
        int n=(a->m || moving<0)?int(bodies.size()):moving;
        for(int i=0;i<n;++i){
            Body* b=bodies[i];
            if (a==b) continue;
            Point delta=*b-*a;
            int sum=a->r+b->r+gap;
            if (delta.norm()>=sum*sum) continue;
            double overlap=sum-sqrt(delta.norm());
            if (overlap<=1e-6) continue;
            changed=true;
            int total=a->m+b->m;
            double wa=total?double(b->m)/total:.5, wb=total?double(a->m)/total:.5;
            if (!b->m) wa=total?1:.5;
            if (!a->m) wb=total?1:.5;
            if (a->m || !total) a->set(*a-delta.resize(wa*overlap+(total?1:20)));
            if (b->m || !total) b->set(*b+delta.resize(wb*overlap+(total?1:20)));
        }
    }
    return changed;
}
struct Order {string action="WAIT", train="TRAIN";};
struct Events {
    vector<string> warnings;
    int attempted=0,bought=0,spent=0,spawned=0,hits=0,demolished=0,exhausted=0;
    int denied=0,travel=0,build=-1,site=-1,repair=0,paid=0;
    int purchases[3]{};
};
struct Game {
    Profile profile;
    int turn=0,gold[2]{100,100};
    bool fault[2]{},stable=false;
    Events events[2];
    Unit q[2];
    vector<Unit> creeps[2];
    vector<Site> sites;
    explicit Game(int64_t seed,Profile profile=liveGold):profile(profile){
        Random rng(seed);
        int hp=(5+rng.next(16))*5;
        q[0]={{{200,200},30,100},0,-1,hp};
        q[1]={{{1720,800},30,100},1,-1,hp};
        Point world{1920,1000};
        for(int i=0;i<24;i+=2){
            int cap=1+rng.next(3),reserve=200+rng.next(51),r=60+rng.next(31);
            Point p{double(rng.next(1920)),double(rng.next(1000))};
            sites.push_back({{p,r,0},i,cap,reserve});
            sites.push_back({{world-p,r,0},i+1,cap,reserve});
        }
        vector<Body*> objects;
        for(auto& s:sites) objects.push_back(&s);
        for(int pass=0;pass<100;++pass){
            for(int i=0;i<24;i+=2){
                Point mid=sites[i]+(world-sites[i+1]);
                sites[i].set({mid.x/2,mid.y/2});
                sites[i+1].set(world-sites[i]);
            }
            if (!sweep(objects,90)) break;
        }
        for(auto& s:sites){
            s.set(s.snap());
            for(int r:{500,200}) if(d2(s,{960,500})<r*r){++s.cap;s.gold+=50;}
        }
        fix();
        stable=true;
        for(auto& s:sites){
            int pad=s.r+90;
            if(s.x<pad || s.y<pad || s.x>1920-pad || s.y>1000-pad) stable=false;
            for(auto& t:sites) if(&t!=&s && d2(s,t)<(s.r+t.r)*(s.r+t.r)) stable=false;
        }
    }
    vector<Body*> bodies(){
        vector<Body*> all;
        all.reserve(sites.size()+2+creeps[0].size()+creeps[1].size());
        for(auto& team:creeps) for(auto& u:team) all.push_back(&u);
        for(auto& u:q) all.push_back(&u);
        for(auto& s:sites) all.push_back(&s);
        return all;
    }
    void fix(int passes=999){
        auto all=bodies();
        for(int i=0;i<passes && sweep(all,0,stable?int(all.size()-sites.size()):-1);++i){}
    }
    int touched(int p) const {
        int id=-1;
        for(auto& s:sites) if(q[p].touches(s)){
            if (id!=-1) return -1;
            id=s.id;
        }
        return id;
    }
    int score(int p) const {return fault[p]?-1:q[p].hp;}
    bool done() const {return turn>=profile.turns || score(0)<=0 || score(1)<=0;}
    template<class S,class U> void observe(int p, S site,U unit) const {
        for(auto s:sites){
            s.set(s.snap());
            if(s.side!=p && d2(s,q[p])>=90000){
                s.cap=s.gold=-1;
                if(s.kind==0) s.a=-1;
            }
            if(s.side!=-1) s.side^=p;
            site(s);
        }
        auto send=[&](Unit u){u.side^=p;u.set(u.snap());unit(u);};
        for(int i:{0,1}){
            for(auto u:creeps[i]) send(u);
            send(q[i]);
        }
    }
    static bool integer(const string& token,int& v){
        size_t used=0;
        try {v=stoi(token,&used);} catch (...) {return false;}
        return used==token.size();
    }
    bool valid(int id) const {return id>=0 && id<int(sites.size());}
    void train(int p,const string& line){
        auto& e=events[p];
        istringstream in(line);
        string token;
        if(!getline(in,token,' ') || token!="TRAIN"){fault[p]=true;return;}
        vector<int> ids;
        if(line.back()==' '){fault[p]=true;return;}
        while(getline(in,token,' ')){
            int id;
            if(!integer(token,id) || !valid(id)){fault[p]=true;return;}
            ids.push_back(id);
        }
        e.attempted=ids.size();
        int sum=0;
        unsigned mask=0;
        for(int id:ids){
            Site& s=sites[id];
            if(s.kind!=2 || s.side!=p || s.a){
                e.warnings.push_back(s.kind!=2 || s.side!=p ?
                    "Cannot spawn from "+to_string(id)+(s.kind!=2?": not a barracks":": not owned"):
                    "Barracks "+to_string(id)+" is training");
                return;
            }
            sum+=cost[s.b];
            mask|=1u<<id;
        }
        if(__builtin_popcount(mask)!=int(ids.size())){
            e.warnings.emplace_back("Training from some barracks more than once");return;
        }
        if(sum>gold[p]){
            e.warnings.push_back("Training too many creeps ("+to_string(sum)+" total gold requested)");return;
        }
        e.bought=ids.size();e.spent=sum;gold[p]-=sum;
        for(int id:ids){
            Site& s=sites[id]; s.a=duration[s.b]; ++e.purchases[s.b];
        }
    }
    int action(int p,const string& line,string& name){
        auto& e=events[p];
        auto first=line.find_first_not_of(" \t\r\n");
        if(first==string::npos){fault[p]=true;return -1;}
        istringstream in(line.substr(first,line.find_last_not_of(" \t\r\n")-first+1));
        string cmd,a,b;
        getline(in,cmd,' ');
        int id=-1,x,y;
        if(cmd=="MOVE" || cmd=="BUILD"){
            if(!getline(in,a,' ') || !getline(in,b,' ') || !integer(a,x)) fault[p]=true;
            else if(cmd=="MOVE"){
                if(!integer(b,y)) fault[p]=true;
                else q[p].set(q[p].towards({double(x),double(y)},60));
            } else if(!valid(x)) fault[p]=true;
            else {
                Site& s=sites[x];
                if(!q[p].touches(s)){q[p].set(q[p].towards(s,60));e.travel=1;}
                else if(s.side==1-p || (s.kind==2 && s.a)){
                    e.warnings.emplace_back(s.side==1-p?"Cannot build: owned by enemy player":
                        "Cannot rebuild: training is in progress");
                    return -1;
                } else {id=x;name=b;}
            }
        } else if(cmd!="WAIT") fault[p]=true;
        if(!in.eof()) fault[p]=true;
        return id;
    }
    void build(int p,Site& s,const string& name){
        istringstream in(name);
        string type,sub;
        getline(in,type,'-');getline(in,sub,'-');
        auto& e=events[p]; e.site=s.id;
        if(type=="MINE"){
            s.a=s.kind==0?min(s.a+1,s.cap):1; s.kind=0;s.b=-1;
        } else if(type=="TOWER"){
            if(s.kind==1){s.a=min(800,s.a+100);e.repair=1;}
            else {s.a=200;s.b=0;s.kind=1;}
        } else if(type=="BARRACKS" && (sub=="KNIGHT" || sub=="ARCHER" || sub=="GIANT")){
            s.b=sub=="KNIGHT"?0:sub=="ARCHER"?1:2;s.a=0;s.kind=2;
        } else {fault[p]=true;return;}
        s.side=p;e.build=s.kind==2?2+s.b:s.kind;
    }
    Unit* nearest(Point pos,int enemy){
        Unit* result=nullptr;
        double best=1e30;
        for(auto& u:creeps[enemy]) if(d2(pos,u)<best){best=d2(pos,u);result=&u;}
        return result;
    }
    void move(Unit& u){
        int p=u.side;
        if(u.type==2){
            Site* target=nullptr;
            for(auto& s:sites) if(s.side!=p && s.kind==1 && (!target || d2(u,s)<d2(u,*target))) target=&s;
            if(target) u.set(u.towards(*target,10));
        } else {
            Unit* t=u.type?nearest(u,1-p):&q[1-p];
            if(!t) t=&q[p];
            int stop=u.r+t->r+200*u.type;
            if(d2(*t,u)>stop*stop) u.set(u.towards(*t+(u-*t).resize(3),u.type?15:20));
        }
    }
    void attack(Unit& u){
        int other=1-u.side;
        if(u.type==0){
            if(u.touches(q[other])){q[other].hit(1);++events[u.side].hits;}
        } else if(u.type==1){
            auto t=nearest(u,other);
            if(t && d2(*t,u)<(230+t->r)*(230+t->r)) t->hit(t->type==2?10:2);
        } else {
            for(auto& s:sites) if(s.kind==1 && s.side==other && u.touches(s)){s.a-=80;break;}
        }
    }
    void demolish(Unit& u){
        if(sites.empty()) return;
        auto& s=*min_element(sites.begin(),sites.end(),[&](auto& a,auto& b){return d2(u,a)<d2(u,b);});
        if(s.side!=1-u.side || !u.touches(s)) return;
        if(s.kind==0){
            ++events[s.side].demolished;
            events[u.side].denied+=min(s.a,s.gold);
            s.clear();
        } else if(u.type==-1 && s.kind==2) s.clear();
    }
    void spawn(Site& s){
        int p=s.side,k=s.b;
        ++events[p].spawned;
        for(int i=0;i<batch[k];++i){
            double offset=p?-i:i;
            Point pos=(s+Point{offset,offset}).towards(q[1-p],30);
            creeps[p].push_back({{pos,radius[k],mass[k]},p,k,k==0?profile.knight:k==1?45:200});
        }
        // Gold hypothesis: one ordered sweep per birth, as for a movement fifth.
        fix(profile.birthPasses);
    }
    void act(Site& s){
        int p=s.side;
        if(s.kind==0){
            int cash=min(s.a,s.gold);
            gold[p]+=cash;events[p].paid+=cash;s.gold-=cash;
            if(!s.gold){++events[p].exhausted;s.clear();}
        } else if(s.kind==1){
            Unit* target=nearest(s,1-p);
            if(!target || d2(*target,s)>=s.b*s.b) target=&q[1-p];
            if(d2(*target,s)<s.b*s.b)
                target->hit((target->type==-1?1:3)+int((s.b-(sqrt(d2(*target,s))-s.r))/200));
            s.a-=4;
            constexpr double pi=3.141592653589793;
            if(s.a<=0) s.clear();
            else s.b=int(sqrt((1000*s.a+pi*s.r*s.r)/pi));
        } else if(s.kind==2 && s.a && !--s.a) spawn(s);
    }
    void step(const array<Order,2>& orders){
        string names[2];
        int ids[2]{-1,-1};
        for(int p:{0,1}){
            events[p]=Events{};
            train(p,orders[p].train);
            if(!fault[p]) ids[p]=action(p,orders[p].action,names[p]);
        }
        if(ids[0]==ids[1]) ids[turn%2]=-1;
        for(int p:{0,1}) if(ids[p]>=0) build(p,sites[ids[p]],names[p]);
        auto all=bodies();
        vector<Unit*> active;
        for(int k:{0,1,2}) for(int p:{0,1}) if(!fault[p])
            for(auto& u:creeps[p]) if(u.type==k) active.push_back(&u);
        for(int step=0;step<5;++step){
            for(auto u:active) move(*u);
            sweep(all,0,stable?int(all.size()-sites.size()):-1);
        }
        for(auto u:active) attack(*u);
        for(auto u:active){demolish(*u);u->hit(1);}
        for(int p:{0,1}) if(!fault[p]) demolish(q[p]);
        for(auto& s:sites) act(s);
        for(int p:{0,1}) if(!fault[p]){
            auto& v=creeps[p];
            v.erase(remove_if(v.begin(),v.end(),[](auto& u){return !u.hp;}),v.end());
        }
        for(auto b:bodies()) b->set(b->snap());
        ++turn;
    }
};
}
