#pragma once
#include "sim.hpp"

// Upgraded Gold + Empress-Boss-caliber independent opponent panel.
// Uses only public observations from sim.hpp; never calls ranked or control code.
namespace panel {
using namespace royale;
inline bool known(const string& s){
    return s=="empress" || s=="wall" || s=="denial" || s=="siege" ||
           s=="fortress" || s=="blitz" || s=="adaptive";
}
inline double distanceTo(Point a,Point b){return sqrt(d2(a,b));}

struct Opponent {
    int turn=0,last=-1,cap[24]{},empty[24]{},raided[24]{};
    vector<int> prevMines;
    Point home{};

    // Independent 5-substep local threat simulator for Gold-caliber kiting.
    string kite(Point q,const vector<Site>& land,const vector<Site*>& forts,
                const vector<Site*>& hostile,const vector<Unit>& threats,
                Site* repair,int armor,Point fallbackAim,int horizon){
        struct Sim {
            Point pos[9];
            int hp[8];
        } init{};
        int k=0;
        vector<Unit> nearThreats=threats;
        sort(nearThreats.begin(),nearThreats.end(),[&](const Unit& a,const Unit& b){
            return d2(a,q)<d2(b,q);
        });
        for(auto& u:nearThreats) if(k<8 && distanceTo(u,q)<640){
            init.pos[k]=u;
            init.hp[k++]=u.hp;
        }
        init.pos[k]=q;
        vector<const Site*> obstacles;
        for(auto& s:land) if(distanceTo(q,s)<580) obstacles.push_back(&s);

        double best=-1e30;
        string bestCmd="WAIT";
        constexpr double twoPi=6.283185307179586;
        for(int dir=-1;dir<=16;++dir){
            Point stepVec{};
            if(dir==-1) stepVec=q.towards(fallbackAim,60)-q;
            else if(dir<16){
                double ang=dir*(twoPi/16.0);
                stepVec={round(60*cos(ang)),round(60*sin(ang))};
            }
            Sim st=init;
            double total=(dir==16 && repair && repair->a<armor)?145.0:0.0;
            for(int t=0;t<horizon;++t){
                Point& qp=st.pos[k];
                Point dest=dir==16?qp:Point{clamp(qp.x+stepVec.x,30.,1890.),clamp(qp.y+stepVec.y,30.,970.)};
                qp=qp.towards(dest,60);
                for(int sub=0;sub<5;++sub){
                    for(int i=0;i<k;++i) if(st.hp[i]>0 && d2(st.pos[i],qp)>2500)
                        st.pos[i]=st.pos[i].towards(qp,20);
                    for(int i=0;i<=k;++i){
                        if(i<k && st.hp[i]<=0) continue;
                        int rad=(i==k)?30:20;
                        Point& a=st.pos[i];
                        a={clamp(a.x,double(rad),1920.-rad),clamp(a.y,double(rad),1000.-rad)};
                        for(int j=0;j<=k;++j){
                            if(i==j || (j<k && st.hp[j]<=0)) continue;
                            Point& b=st.pos[j];
                            double dd=d2(a,b),rsum=rad+(j==k?30:20);
                            if(dd>=rsum*rsum) continue;
                            double len=sqrt(dd);
                            double ux=len>1e-6?(b.x-a.x)/len:1.0, uy=len>1e-6?(b.y-a.y)/len:0.0;
                            double wa=(i==k)?(1.0/26.0):(j==k)?(25.0/26.0):0.5;
                            double pushA=(rsum-len)*wa+1.0, pushB=(rsum-len)*(1.0-wa)+1.0;
                            a={a.x-pushA*ux,a.y-pushA*uy};
                            b={b.x+pushB*ux,b.y+pushB*uy};
                        }
                        for(auto obs:obstacles) if(d2(a,*obs)<(obs->r+rad)*(obs->r+rad)){
                            double f=(obs->r+rad+1.0)/max(1e-6,distanceTo(a,*obs));
                            a={obs->x+(a.x-obs->x)*f,obs->y+(a.y-obs->y)*f};
                        }
                    }
                }
                double stepScore=-0.03*distanceTo(qp,fallbackAim);
                for(int i=0;i<k;++i) if(st.hp[i]>0){
                    double d=distanceTo(st.pos[i],qp);
                    if(d<55) stepScore-=920;
                    stepScore-=0.72*max(0.,225.-d);
                }
                for(auto h:hostile) if(distanceTo(qp,*h)<h->b+20) stepScore-=2200;
                for(auto f:forts){
                    stepScore+=0.68*clamp(f->b-distanceTo(*f,qp),-240.,185.);
                    int hitIdx=-1;
                    double near2=double(f->b)*f->b;
                    for(int i=0;i<k;++i) if(st.hp[i]>0 && d2(st.pos[i],*f)<near2){
                        near2=d2(st.pos[i],*f);
                        hitIdx=i;
                    }
                    if(hitIdx>=0){
                        st.hp[hitIdx]-=3+int((f->b+f->r-sqrt(near2))/200.0);
                        stepScore+=48;
                    }
                }
                for(int i=0;i<=k;++i){
                    st.pos[i]=st.pos[i].snap();
                    if(i<k) --st.hp[i];
                }
                total+=stepScore/(1.0+0.5*t);
            }
            if(total>best){
                best=total;
                if(dir==16){
                    bestCmd=(repair && repair->a<armor)?"BUILD "+to_string(repair->id)+" TOWER":
                        "MOVE "+to_string(clamp(int(round(fallbackAim.x)),30,1890))+" "+
                        to_string(clamp(int(round(fallbackAim.y)),30,970));
                }else{
                    Point target=dir==-1?fallbackAim:Point{q.x+stepVec.x,q.y+stepVec.y};
                    bestCmd="MOVE "+to_string(clamp(int(round(target.x)),30,1890))+" "+
                        to_string(clamp(int(round(target.y)),30,970));
                }
            }
        }
        return bestCmd;
    }

    Order play(const Game& g,int seat,const string& style){
        vector<Site> land;
        vector<Unit> threats;
        Unit q{},enemy{};
        bool giant=false;
        int archers=0;
        g.observe(seat,[&](Site s){land.push_back(s);},[&](Unit u){
            if(u.type<0) (u.side?enemy:q)=u;
            else if(u.side && !u.type) threats.push_back(u);
            else if(!u.side){
                giant|=u.type==2;
                archers+=u.type==1;
            }
        });
        if(!turn++) home=q;
        int cash=g.gold[seat],touch=g.touched(seat),income=0,foeBars=0,foeTowerHP=0;
        vector<Site*> forts,hostile,ready;
        vector<int> curMines;
        Site* here=nullptr;
        int bars[3]{};
        for(auto& s:land){
            if(s.id==touch) here=&s;
            if(s.cap>0) cap[s.id]=s.cap;
            if(!s.gold) empty[s.id]=1;
            if(s.kind==-1 && find(prevMines.begin(),prevMines.end(),s.id)!=prevMines.end())
                raided[s.id]=turn+16;
            if(s.side==1){
                if(s.kind==1){hostile.push_back(&s);foeTowerHP+=max(0,s.a);}
                if(s.kind==2 && !s.b) ++foeBars;
            }else if(!s.side){
                if(!s.kind){income+=s.a;curMines.push_back(s.id);}
                if(s.kind==1) forts.push_back(&s);
                if(s.kind==2){
                    bars[s.b]++;
                    if(!s.a) ready.push_back(&s);
                    else if(s.b==2) giant=true;
                }
            }
        }
        prevMines=move(curMines);

        double near=3000;
        for(auto& u:threats) near=min(near,distanceTo(q,u));
        int n=forts.size(),m=hostile.size();

        bool emp=style=="empress";
        bool wall=style=="wall";
        bool raid=style=="denial";
        bool blitz=style=="blitz";
        bool adapt=style=="adaptive";
        bool bunker=style=="fortress";
        bool siege=style=="siege" ||
                   (wall && m>=3 && income>=5) ||
                   (blitz && m>=3 && income>=6) ||
                   (adapt && (m>=3 || foeTowerHP>=1100) && income>=5);
        int maxForts=3;
        int armor=wall?790:emp?785:bunker?740:blitz?600:680;

        bool push=siege && m>0 && !giant && turn<220 && (income>=4 || cash>=140);
        bool shoot=bunker && archers<2 && (foeBars || near<950) && turn<220;

        Order out;
        sort(ready.begin(),ready.end(),[&](auto a,auto b){
            return a->b!=b->b?a->b>b->b:d2(enemy,*a)<d2(enemy,*b);
        });
        int readyK=count_if(ready.begin(),ready.end(),[](auto s){return !s->b;});
        bool syncHold=(blitz || (emp && bars[0]>=2)) && readyK>=2 && m>=2 &&
                      cash>=80 && cash<160 && (160-cash)<=2*max(1,income) && near>420 && turn<225;
        if(!syncHold){
            for(auto s:ready){
                if(s->b==2){
                    if(!push) continue;
                    if(cash<cost[2]) break;
                    out.train+=" "+to_string(s->id);
                    cash-=cost[2];
                    push=false;
                    continue;
                }
                if(s->b==1){
                    if(!shoot) continue;
                    if(cash<cost[1]) continue;
                    out.train+=" "+to_string(s->id);
                    cash-=cost[1];
                    continue;
                }
                if(turn>245 && q.hp>enemy.hp && distanceTo(*s,enemy)>520) continue;
                if(cash>=cost[0]){
                    out.train+=" "+to_string(s->id);
                    cash-=cost[0];
                }
            }
        }

        auto build=[&](Site& s,int k){
            static const char* names[]={"MINE","TOWER","BARRACKS-KNIGHT","BARRACKS-ARCHER","BARRACKS-GIANT"};
            out.action="BUILD "+to_string(s.id)+" "+names[k];
            return out;
        };

        bool danger=near<425;
        if(danger && near>265 && n>=2 && income<5 && here && here->gold>0 &&
           (here->kind==-1 || (!here->side && here->kind==0 && here->a<here->cap))){
            for(auto f:forts) if(distanceTo(q,*f)<f->b-45) return build(*here,0);
        }
        if(danger && here && !here->side && here->kind==0 && n<maxForts &&
           (!n || near<195 || income-here->a>=2))
            return build(*here,1);
        if(danger && here && here->kind==-1 && n<maxForts && (!n || near>155))
            return build(*here,1);

        if(danger && n>0){
            Site* repair=(here && !here->side && here->kind==1 && here->a<760)?here:nullptr;
            if(repair && near>205 && repair->a<armor) return build(*repair,1);
            Site* anchor=forts[0];
            double bestA=1e9;
            for(auto f:forts){
                double sc=distanceTo(q,*f)-(f->a<450?120:0);
                if(sc<bestA){bestA=sc;anchor=f;}
            }
            out.action=kite(q,land,forts,hostile,threats,repair,armor,*anchor,5);
            return out;
        }

        if(!danger && n>=2 && income<3 && here && !here->side && here->kind==1 &&
           here->a<300 && here->gold>=60 && here->cap>=2)
            return build(*here,0);

        if(!danger && here && !here->side){
            if(here->kind==0 && here->a<here->cap && here->gold>0)
                return build(*here,0);
            if(here->kind==1 && here->a<armor && (bars[0] || cash<80) && (income>=3 || here->a<250))
                return build(*here,1);
        }

        if((emp || wall || adapt) && turn>=236 && q.hp>enemy.hp && !danger && n>0){
            Site* bestFort=forts[0];
            double bestD=1e9;
            for(auto f:forts){
                double c=distanceTo(q,*f)-f->b;
                if(c<bestD){bestD=c;bestFort=f;}
            }
            return build(*bestFort,1);
        }

        int want=0;
        if(danger && n<maxForts) want=1;
        else if(!bars[0] && (income>=(raid || blitz?2:3) || turn>12)) want=2;
        else if(emp && bars[0] && ((n==0 && turn>=13) || (n==1 && turn>=19) || (n==2 && turn>=27))) want=1;
        else if(n==0 && income>=(wall || q.hp<=50 || foeBars?3:4)) want=1;
        else if(raid && bars[0]<2 && income>=4 && n>=1) want=2;
        else if(blitz && bars[0]<2 && income>=5 && n>=1) want=2;
        else if(wall && n<2 && turn>=20 && income>=3) want=1;
        else if(wall && n<3 && turn>=32 && income>=4) want=1;
        else if(n<maxForts && income>=5) want=1;
        else if(push && !bars[2]) want=4;
        else if(bunker && !bars[1] && income>=5) want=3;
        else if(bars[0]<(blitz?3:2) && income>=(blitz?8:emp?7:9)) want=2;

        Site *goal=nullptr;
        double best=1e9;
        int kind=want;
        for(auto& s:land){
            double d=distanceTo(q,s)-s.r-30,forward=distanceTo(enemy,s),back=distanceTo(home,s);
            double merit=d+0.14*back-(s.id==last?70:0);
            int k=want;
            if(s.side==1 && (s.kind==0 || s.kind==2) && ((raid && d<480) || (adapt && d<240)) &&
               !danger && bars[0] && income>=3 && q.hp>20){
                k=-1;
                merit-=s.kind==0?1250:850;
            }else if(!s.side && s.kind==1 && s.a<(emp || wall?armor-70:620) &&
                     (income>=3 || s.a<180) && (want<=1 || s.a<150)){
                k=1;
                merit+=s.a*(emp || wall?0.48:0.65)+(want==1?0:360);
                if(s.a<160 && income>=3) merit-=420;
            }else if(s.kind!=-1) continue;
            else if(!want){
                if(empty[s.id]) continue;
                merit-=48*cap[s.id];
                if(raided[s.id]>turn) merit+=550;
                if(emp || wall) merit+=0.25*back-0.18*forward;
                for(auto h:forts) if(distanceTo(s,*h)<h->b) merit-=(emp || wall?180:135);
            }else if(want==1){
                if(n>=maxForts) continue;
                merit+=forward*(emp || wall?0.35:0.28)+cap[s.id]*20;
                if(emp || wall){
                    for(auto h:forts) if(distanceTo(s,*h)<360) merit-=110;
                }
            }else if(want==2){
                merit+=forward*(blitz || raid?1.02:emp?0.65:0.92);
            }else{
                merit+=forward*0.8;
            }
            for(auto t:hostile) if(distanceTo(s,*t)<t->b+75) merit+=2200;
            if(merit<best){best=merit;goal=&s;kind=k;}
        }
        if(goal && here==goal && kind>=0) return build(*goal,kind);
        if(goal && !danger) last=goal->id;

        Point aim=goal?Point(*goal):home;
        double bestStep=-1e30;
        Point chosen=q.towards(aim,60);
        constexpr double twoPi=6.283185307179586;
        for(int i=-1;i<16;++i){
            double a=i*(twoPi/16.0);
            Point z=i<0?q.towards(aim,60):q+Point{60*cos(a),60*sin(a)};
            z={clamp(z.x,30.,1890.),clamp(z.y,30.,970.)};
            Point pos=z;
            for(auto& s:land) if(goal!=&s && d2(s,pos)<(s.r+30)*(s.r+30))
                pos=s+(pos-s).resize(s.r+31);
            if(i>=0 && distanceTo(q,pos)<38) continue;
            double sc=-distanceTo(aim,pos);
            for(auto h:hostile) sc-=25*max(0.,h->b+35-distanceTo(*h,pos));
            if(sc>bestStep){bestStep=sc;chosen=pos;}
        }
        out.action="MOVE "+to_string(clamp(int(round(chosen.x)),30,1890))+" "+
                   to_string(clamp(int(round(chosen.y)),30,970));
        return out;
    }
};
}
