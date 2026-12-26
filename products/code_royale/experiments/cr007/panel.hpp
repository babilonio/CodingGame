#pragma once
#include "sim.hpp"

// Independent opponents. Only the simulator's public observations are retained.
namespace panel {
using namespace royale;
inline bool known(const string& s){
    return s=="denial" || s=="siege" || s=="fortress" || s=="tempo" ||
           s=="waves" || s=="economy" || s=="adaptive";
}
inline double distanceTo(Point a,Point b){return sqrt(d2(a,b));}
struct Opponent {
    int turn=0,last=-1,cap[24]{},empty[24]{};
    Point home{};
    Order play(const Game& g,int seat,const string& style){
        vector<Site> land;
        vector<Unit> threats;
        Unit q{},enemy{};
        bool giant=false;
        int archers=0;
        g.observe(seat,[&](Site s){land.push_back(s);},[&](Unit u){
            if(u.type<0) (u.side?enemy:q)=u;
            else if(u.side && !u.type) threats.push_back(u);
            else if(!u.side){giant|=u.type==2;archers+=u.type==1;}
        });
        if(!turn++)home=q;
        int cash=g.gold[seat],touch=g.touched(seat),income=0,foeBars=0;
        vector<Site*> forts,hostile,ready;
        Site* here=nullptr;
        int bars[3]{};
        for(auto& s:land){
            if(s.id==touch)here=&s;
            if(s.cap>0)cap[s.id]=s.cap;
            if(!s.gold)empty[s.id]=1;
            if(s.side==1){
                if(s.kind==1)hostile.push_back(&s);
                if(s.kind==2 && !s.b)++foeBars;
            }else if(!s.side){
                if(!s.kind)income+=s.a;
                if(s.kind==1)forts.push_back(&s);
                if(s.kind==2){
                    bars[s.b]++;
                    if(!s.a)ready.push_back(&s);
                    else if(s.b==2)giant=true;
                }
            }
        }
        double near=3000;
        for(auto& u:threats)near=min(near,distanceTo(q,u));
        int n=forts.size(),m=hostile.size();
        bool adapt=style=="adaptive";
        bool raid=style=="denial", boom=style=="economy",burst=style=="waves";
        bool fast=style=="tempo",siege=style=="siege" || (adapt && m>=3 && income>=5);
        bool bunker=style=="fortress" || (adapt && (foeBars>=2 || threats.size()>=5 || (q.hp<35 && foeBars)));
        bool push=siege && m && !giant && turn<210 && income>=4;
        bool shoot=bunker && !archers && (foeBars || near<900) && turn<210;
        Order out;
        sort(ready.begin(),ready.end(),[&](auto a,auto b){
            return a->b!=b->b?a->b>b->b:d2(enemy,*a)<d2(enemy,*b);
        });
        bool save=burst && bars[0]>=2 && income>=4 && turn<220;
        if(save && (cash<160 || count_if(ready.begin(),ready.end(),[](auto s){return !s->b;})<2))
            ready.clear();
        for(auto s:ready){
            if((s->b==2 && !push) || (s->b==1 && !shoot))continue;
            if(cash<cost[s->b])break;
            out.train+=" "+to_string(s->id);
            cash-=cost[s->b];
        }
        auto build=[&](Site& s,int k){
            static const char* names[]={"MINE","TOWER","BARRACKS-KNIGHT","BARRACKS-ARCHER","BARRACKS-GIANT"};
            out.action="BUILD "+to_string(s.id)+" "+names[k];
            return out;
        };
        bool alarm=near<(n?490:550);
        bool preparing=!n && (near<950 || (foeBars && turn>=14));
        int armor=bunker?740:fast?580:660;
        if(here){
            if((alarm || preparing) && (here->kind==-1 || (!here->side && !here->kind && !n && near<440)))return build(*here,1);
            if(!here->side && here->kind==1 && here->a<armor && near>225)return build(*here,1);
            if(!alarm && !preparing && !here->side && here->kind==0 && here->a<here->cap)return build(*here,0);
        }
        // Separate build orders, with adaptive switches on visible commitments.
        int want=0;
        if(preparing || (bunker && bars[0] && !n && income>=2))want=1;
        else if(!bars[0] && (raid || fast || income>=(boom?3:bunker?2:2) || turn>17))want=2;
        else if(n==0 && income>=(boom?5:bunker?2:4))want=1;
        else if(fast && bars[0]<2 && income>=4)want=2;
        else if(burst && bars[0]<2 && income>=5)want=2;
        else if(push && !bars[2])want=4;
        else if(bunker && !bars[1] && income>=3)want=3;
        else if(n<(bunker?5:3) && income>=(boom?7:4))want=1;
        else if(bars[0]<(fast?3:2) && income>=8)want=2;
        else if(income>=(boom?14:10))want=1;
        Site *goal=nullptr;
        double best=1e9;
        int kind=want;
        for(auto& s:land){
            double d=distanceTo(q,s)-s.r-30,forward=distanceTo(enemy,s);
            double merit=d+.12*distanceTo(home,s)-(s.id==last?75:0);
            int k=want;
            if(s.side==1 && (s.kind==0 || s.kind==2) && (raid || (adapt && d<280)) &&
               !alarm && bars[0] && income>=2 && q.hp>12){
                k=-1;
                merit-=s.kind==0?1300:900;
            }else if(!s.side && s.kind==1 && s.a<armor-110){
                k=1;
                merit+=s.a*.8+(want==1 && n>=3?-220:340);
                if(s.a<160 && income>=4)merit-=380;
            }else if(s.kind!=-1)continue;
            else if(!want){
                if(empty[s.id])continue;
                merit-=(boom?85:55)*cap[s.id];
                if(boom)merit+=.12*distanceTo(s,{960,500});
                for(auto h:forts)if(distanceTo(s,*h)<h->b)merit-=90;
            }else if(want==1)merit+=forward*.4+cap[s.id]*25;
            else merit+=forward*(fast || raid?.95:.9);
            for(auto t:hostile)if(distanceTo(s,*t)<t->b+65)merit+=2200;
            if(merit<best){best=merit;goal=&s;kind=k;}
        }
        if(goal && here==goal && kind>=0 && (!alarm || !n || near>320))return build(*goal,kind);
        if(goal && !alarm)last=goal->id;
        // Steer on the circle of possible endpoints. Project through obstacles
        // and reward separating a pursuer from its target with a friendly site.
        Point aim=goal?Point(*goal):home;
        double value=-1e30;
        Point order=q;
        for(int i=-1;i<20;i++){
            double a=M_PI*i/10;
            Point z=i<0?q.towards(aim,60):q+Point{60*cos(a),60*sin(a)};
            z={clamp(z.x,30.,1890.),clamp(z.y,30.,970.)};
            Point pos=z.snap();
            for(auto& s:land)if(d2(s,pos)<(s.r+30)*(s.r+30))pos=s+(pos-s).resize(s.r+31);
            double score=-distanceTo(aim,pos);
            for(auto h:hostile)score-=20*max(0.,h->b+30-distanceTo(*h,pos));
            if(alarm && n){
                score*=.04;
                Point future=pos;
                for(int t=0;t<3;t++){
                    if(t){
                        future=future+(z-q);
                        future={clamp(future.x,30.,1890.),clamp(future.y,30.,970.)};
                        for(auto& site:land)if(d2(site,future)<(site.r+30)*(site.r+30))
                            future=site+(future-site).resize(site.r+31);
                    }
                    for(auto h:forts)score+=clamp(h->b-distanceTo(future,*h),-200.,240.);
                    for(auto h:hostile)if(distanceTo(future,*h)<h->b+20)score-=1500;
                    for(auto& u:threats){
                        double d=distanceTo(future,u);
                        if(d>500 || u.hp<=t)continue;
                        double reach=100*(t+1);
                        Point end=u.towards(future,min(reach,max(.01,d-51)));
                        for(auto& site:land)if(d2(site,end)<(site.r+20)*(site.r+20))
                            end=site+(end-site).resize(site.r+21);
                        score-=max(0.,260-distanceTo(end,future))*.45;
                        if(distanceTo(end,future)<55)score-=850./(t+1);
                        for(auto h:forts)if(distanceTo(end,*h)<h->b)score+=35;
                    }
                }
            }
            if(score>value){value=score;order=z;}
        }
        out.action="MOVE "+to_string(int(round(order.x)))+" "+to_string(int(round(order.y)));
        return out;
    }
};
}
