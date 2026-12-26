#pragma once
#include "../cr008/panel.hpp"
namespace ring {
using namespace royale;
double dist(Point a,Point b){return sqrt(d2(a,b));}

// Route through nearby sites and lead pursuers into friendly fire. Project
// separation over four moves without using either contestant's search.
struct Opponent {
    int t=0,last=-1,cap[24]{},dry[24]{};
    Point home{};
    Order play(const Game& g,int seat,const string& name){
        bool boss=name=="empress", growth=name=="grow";
        vector<Site> land;
        vector<Unit> threats;
        Unit q{},enemy{};
        bool giant=false;
        g.observe(seat,[&](Site s){land.push_back(s);},[&](Unit u){
            if(u.type<0) (u.side?enemy:q)=u;
            else if(u.side && !u.type) threats.push_back(u);
            else if(!u.side && u.type==2) giant=true;
        });
        if(!t++) home=q;
        int touch=g.touched(seat),cash=g.gold[seat],income=0,bars=0,mines=0;
        vector<Site*> forts,hostile,ready;
        Site* here=nullptr;
        bool siege=false;
        for(auto& s:land){
            if(s.cap>0) cap[s.id]=s.cap;
            if(!s.gold) dry[s.id]=1;
            if(s.id==touch) here=&s;
            if(s.side==1 && s.kind==1) hostile.push_back(&s);
            if(s.side!=0) continue;
            if(s.kind==0){income+=s.a;++mines;}
            if(s.kind==1) forts.push_back(&s);
            if(s.kind==2){
                bars+=!s.b;
                siege|=s.b==2;
                if(!s.a) ready.push_back(&s);
                else giant|=s.b==2;
            }
        }
        Order o;
        bool push=growth && hostile.size()>=3 && !giant && income>=6 && t<206;
        sort(ready.begin(),ready.end(),[&](auto a,auto b){
            return a->b!=b->b?a->b>b->b:d2(enemy,*a)<d2(enemy,*b);
        });
        for(auto s:ready){
            if(s->b && !push) continue;
            if(cash<cost[s->b]) break;
            o.train+=" "+to_string(s->id);
            cash-=cost[s->b];
        }
        auto build=[&](Site* s,int k){
            const char* names[]={"MINE","TOWER","BARRACKS-KNIGHT","","BARRACKS-GIANT"};
            o.action="BUILD "+to_string(s->id)+" "+names[k];
            return o;
        };
        double near=3000;
        for(auto& u:threats) near=min(near,dist(u,q));
        int n=forts.size(),limit=boss?6:growth?4:5;
        bool raid=near<(growth?390:435);
        if(here && raid && n<limit && (here->kind==-1 ||
            (here->side==0 && !here->kind && (!n || income-here->a>=3))) && (!n || near>150))
            return build(here,1);
        if(here && !here->side){
            if(!here->kind && here->a<here->cap && near>260) return build(here,0);
            if(here->kind==1 && near>180 && here->a<(t<28?480:growth?650:boss?770:610) &&
               (income>=3 || here->a<300 || raid)) return build(here,1);
        }
        int want=0;
        if(!bars && (mines>=2 || t>=(growth?12:9))) want=2;
        else if((!n && (raid || (bars && (!growth || t>14)))) ||
                (n<limit && bars && income>=(n<2?3:growth?6:boss?6:7))) want=1;
        else if(push && !siege) want=4;
        else if(bars<2 && income>=(growth?6:8)) want=2;

        Site* goal=nullptr;
        int kind=want;
        double best=1e9;
        for(auto& s:land){
            double score=dist(q,s)-s.r+0.12*dist(home,s)-(s.id==last?65:0);
            int k=want;
            if(!s.side && s.kind==1 && s.a<560 && bars && !want && income>=4){
                k=1; score+=0.54*s.a-80;
            }else if(s.kind!=-1) continue;
            else if(want==0){
                if(dry[s.id]) continue;
                score-=60*cap[s.id];
                for(auto f:forts) if(dist(*f,s)<f->b) score-=70;
                if(!growth) score-=0.16*dist(s,enemy);
            }else if(want==1){
                score+=0.28*dist(s,enemy)+cap[s.id]*25;
                for(auto f:forts) if(dist(*f,s)<430) score-=60;
            }else score+=(growth?0.83:boss?0.66:0.92)*dist(s,enemy);
            for(auto f:hostile) if(dist(*f,s)<f->b+65) score+=1800;
            if(score<best){best=score;goal=&s;kind=k;}
        }
        if(goal && here==goal && (!raid || !n)) return build(goal,kind);
        if(goal) last=goal->id;
        Point aim=goal?Point(*goal):home;
        vector<Body> local;
        sort(threats.begin(),threats.end(),[&](auto a,auto b){return d2(a,q)<d2(b,q);});
        if(threats.size()>6) threats.resize(6);
        for(auto& u:threats) local.push_back(u);
        local.push_back(q);
        int mobile=local.size();
        for(auto& s:land) if(dist(q,s)<650) local.push_back(s);
        double high=-1e30;
        Point chosen=q;
        for(int i=-1;i<=16;++i){
            double a=acos(-1.)*i/8;
            Point z=i<0?q.towards(aim,60):i==16?Point(q):q+Point{60*cos(a),60*sin(a)};
            z={clamp(z.x,30.,1890.),clamp(z.y,30.,970.)};
            Point p=z;
            for(auto& s:land) if(dist(p,s)<s.r+30) p=s+(p-s).resize(s.r+31);
            double merit=-(raid && n?0.08:1.)*dist(p,aim);
            if(dist(q,p)<20) merit-=45;
            for(auto f:hostile) merit-=20*max(0.,f->b+18-dist(p,*f));
            if(raid && n){
                auto units=local;
                auto enemies=threats;
                vector<Body*> live;
                auto& queen=units[mobile-1];
                for(int h=0;h<4;++h){
                    live.clear();
                    for(int j=0;j<int(units.size());++j)
                        if(j>=mobile-1 || enemies[j].hp>0) live.push_back(&units[j]);
                    queen.set(queen+(z-q));
                    for(int sub=0;sub<5;++sub){
                        for(int j=0;j<mobile-1;++j)
                            if(enemies[j].hp>0 && d2(units[j],queen)>2500)
                                units[j].set(units[j].towards(queen,20));
                        sweep(live,0,int(live.size())-int(units.size())+mobile);
                    }
                    double value=0;
                    for(auto f:hostile) if(dist(*f,queen)<f->b+10) value-=3000;
                    for(int j=0;j<mobile-1;++j) if(enemies[j].hp>0){
                        if(queen.touches(units[j])) value-=1200;
                        value-=.6*max(0.,225-dist(units[j],queen));
                    }
                    for(auto f:forts){
                        value+=.62*clamp(f->b-dist(queen,*f),-130.,160.);
                        int victim=-1;
                        double reach=f->b;
                        for(int j=0;j<mobile-1;++j) if(enemies[j].hp>0 && dist(units[j],*f)<reach){
                            victim=j;reach=dist(units[j],*f);
                        }
                        if(victim>=0){
                            value+=60;
                            enemies[victim].hp-=3+int((f->b+f->r-reach)/200);
                        }
                    }
                    for(auto& u:enemies) --u.hp;
                    for(auto u:live) u->set(u->snap());
                    merit+=value/(1+.5*h);
                }
            }
            if(merit>high){high=merit;chosen=z;}
        }
        o.action="MOVE "+to_string(lround(chosen.x))+" "+to_string(lround(chosen.y));
        return o;
    }
};
}
