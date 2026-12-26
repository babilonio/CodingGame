// CR-008. Compile as one C++17 translation unit.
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
// Standalone Gold defaults. Variants override fields on dev.seeds only.
struct Plan {
    int micro=5, reserve=2, reclaim=300, harvest=4, low=50, urgent=6;
    int late=16, giant=3, siegeHP=1250, giantInc=6, heavyFortHP=1450;
    int armor=700, cover=65, safe=140, first=4, second=8;
    int hijackCap=400, sync=3, hpFinale=1, simPull=1, demolish=140;
};
using Sites=vector<const Site*>;
struct Player {
    int turn=0, target=-1, stalled=0, initial=0, enemyStart=0;
    Point home{},previous{};
    map<int,int> cap,empty,avoid;
    vector<int> lastMines;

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

    // Five-substep local threat simulator with simulated tower-repair pull.
    string dodge(Point q,const vector<Site>& sites,const Sites& towers,const Sites& hostile,
                 const vector<Unit>& threats,const Site* repair,const Point* pull,const Plan& c) {
        struct State {
            Point pos[9];
            int hp[8];
        } start{};
        int n=0;
        for(auto& u:threats) if(n<8 && dist(u,q)<650){
            start.pos[n]=u;
            start.hp[n++]=u.hp;
        }
        start.pos[n]=q;
        Sites local;
        for(auto& s:sites) if(dist(q,s)<590) local.push_back(&s);
        auto advance=[&](State& state,Point dest){
            Point *p=state.pos;
            p[n]=step(p[n],dest,60);
            for(int sub=0;sub<5;++sub){
                for(int i=0;i<n;++i) if(state.hp[i]>0 && d2(p[i],p[n])>2500)
                    p[i]=step(p[i],p[n],20);
                for(int i=0;i<=n;++i){
                    if(i<n && state.hp[i]<=0) continue;
                    int r=i==n?30:20;
                    auto& a=p[i];
                    a={clamp(a.x,double(r),1920.-r),clamp(a.y,double(r),1000.-r)};
                    for(int j=0;j<=n;++j){
                        if(i==j || (j<n && state.hp[j]<=0)) continue;
                        auto& b=p[j];
                        double d=d2(a,b),sum=r+(j==n?30:20);
                        if(d>=sum*sum) continue;
                        d=sqrt(d);
                        double dx=d?(b.x-a.x)/d:1,dy=d?(b.y-a.y)/d:0;
                        double fraction=i==n?1./26:j==n?25./26:.5;
                        double ca=(sum-d)*fraction+1,cb=(sum-d)*(1-fraction)+1;
                        a={a.x-ca*dx,a.y-ca*dy};b={b.x+cb*dx,b.y+cb*dy};
                    }
                    for(auto h:local) if(d2(a,*h)<sq(h->r+r)){
                        double f=(h->r+r+1)/max(1e-6,dist(a,*h));
                        a={h->x+(a.x-h->x)*f,h->y+(a.y-h->y)*f};
                    }
                }
            }
            double score=(c.simPull && pull)?-0.015*dist(p[n],*pull):0;
            for(int i=0;i<n;i++) if(state.hp[i]>0){
                double d=dist(p[i],p[n]);
                if(d<55) score-=900;
                score-=.75*max(0.,220-d);
            }
            for(auto h:hostile) if(dist(p[n],*h)<h->sub+18) score-=2200;
            for(auto h:towers){
                score+=.01*c.cover*clamp(h->sub-dist(*h,p[n]),-240.,180.);
                int hit=-1;
                double best=sq(h->sub);
                for(int i=0;i<n;i++) if(state.hp[i]>0 && d2(p[i],*h)<best){
                    best=d2(p[i],*h);hit=i;
                }
                if(hit>=0){
                    state.hp[hit]-=3+int((h->sub+h->r-sqrt(best))/200);
                    score+=50;
                }
            }
            for(int i=0;i<=n;i++){
                p[i]={round(p[i].x),round(p[i].y)};
                if(i<n) --state.hp[i];
            }
            return score;
        };
        double best=-1e30;
        string order="WAIT";
        int maxDir=(c.simPull && pull)?17:16;
        for(int i=0;i<=maxDir;i++){
            Point delta{};
            if(i<16){
                double angle=i*6.283185307179586/16;
                delta={round(60*cos(angle)),round(60*sin(angle))};
            }else if(i==17){
                Point pStep=step(q,*pull,60);
                delta={round(pStep.x-q.x),round(pStep.y-q.y)};
            }
            State state=start;
            double score=i==16?(repair?150:(c.simPull?-4:0)):0;
            for(int t=0;t<c.micro;t++){
                auto a=state.pos[n];
                Point dest{clamp(a.x+delta.x,30.,1890.),clamp(a.y+delta.y,30.,970.)};
                score+=advance(state,dest)/(1+t*.5);
            }
            if(score>best){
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
        Sites theirBars;
        for (auto u:units) {
            if (u.type==-1) (u.side?enemy:q)=u;
            if (u.side && u.type==0) threats.push_back(u);
            if (!u.side && u.type==2) giantOut=true;
        }
        if (turn==0) {home=q;initial=q.hp;}
        ++turn;
        stalled=dist(previous,q)<5?stalled+1:0;
        previous=q;
        Sites towers,hostile,ready;
        int income=0,bars=0,giants=0,hostileHP=0;
        const Site *here=nullptr;
        vector<int> mines;
        for (auto &s:sites) {
            if (s.id==touched) here=&s;
            if (s.cap>0) cap[s.id]=s.cap;
            if (!s.gold) empty[s.id]=1;
            if (s.kind==-1 && find(lastMines.begin(),lastMines.end(),s.id)!=lastMines.end())
                avoid[s.id]=turn+15;
            if (s.side==1 && s.kind==2 && !s.sub) theirBars.push_back(&s);
            if (s.side==1 && s.kind==1) {hostile.push_back(&s); hostileHP+=max(0,s.value);}
            if (s.side!=0) continue;
            if (s.kind==0) {income+=s.value; mines.push_back(s.id);}
            if (s.kind==1) towers.push_back(&s);
            if (s.kind==2) {
                bars+=s.sub==0;
                giants+=s.sub==2;
                if (s.sub==2 && s.value) giantOut=true;
                if (!s.value) ready.push_back(&s);
            }
        }
        lastMines=move(mines);
        if(!enemyStart && !theirBars.empty()) enemyStart=turn;
        int first=c.first;
        if(initial<=c.low || (enemyStart && enemyStart<=c.urgent)) first=3;
        double nearest=1e6;
        for (auto &u:threats) nearest=min(nearest,dist(u,q));
        bool danger=nearest<420;
        int remaining=251-turn;
        bool ahead=!c.hpFinale || q.hp>enemy.hp;
        bool shelterOk=!c.hpFinale || q.hp>=enemy.hp;
        bool finale=c.late && remaining>=1 && remaining<=c.late;

        int reqInc=(c.heavyFortHP>0 && hostileHP>=c.heavyFortHP && theirBars.size()<=1)?min(5,c.giantInc):c.giantInc;
        bool denseWall=int(hostile.size())>=c.giant || (c.siegeHP>0 && int(hostile.size())>=2 && hostileHP>=c.siegeHP);
        bool siegeBuild=denseWall && income>=reqInc && turn<214;
        bool siegeTrain=!hostile.empty() && (denseWall || (giants>0 && int(hostile.size())>=2 && hostileHP>=900)) &&
                        (income>=min(5,reqInc) || gold>=140) && turn<216;

        sort(ready.begin(),ready.end(),[&](auto a,auto b){
            return a->sub!=b->sub?a->sub>b->sub:d2(*a,enemy)<d2(*b,enemy);
        });
        string train="TRAIN";
        int cash=gold;
        for (auto s:ready) {
            if (c.hpFinale && remaining<=5) continue;
            if (finale && ahead && remaining<5+int((dist(*s,enemy)-s->r-55)/100)) continue;
            if (s->sub==2 && (!siegeTrain || giantOut)) continue;
            if (s->sub==1) continue;
            int price=s->sub==0?80:140;
            if (s->sub==2 && cash<price) break;
            if (!s->sub && c.sync==2 && bars>1 && hostile.size()>=2 &&
                cash<160 && cash==gold && income>=6 && turn<220) break;
            if (!s->sub && c.sync==3 && bars>1 && hostile.size()>=2 && nearest>220 &&
                cash<160 && cash==gold && income>=6 && (ahead || turn<210) && turn<220) break;
            if (cash>=price) {
                train+=" "+to_string(s->id);
                cash-=price;
                if(s->sub==2) giantOut=true;
            }
        }
        auto finish=[&](string action){return make_pair(action,train);};
        int count=int(towers.size());

        // A protected mine can keep paying through a distant wave.
        if(c.harvest && danger && here && here->gold>0 && count>=2 && income<c.harvest &&
           nearest>265 && (here->kind==-1 || (!here->side && here->kind==0 && here->value<here->cap))){
            for(auto t:towers) if(dist(q,*t)<t->sub-50) return finish(build(*here,0));
        }
        if (danger && here && !here->side && here->kind==0 &&
            count<3 && (!count || income-here->value>=c.reserve || nearest<200)) return finish(build(*here,1));
        if (danger && here && here->kind==-1 && (towers.empty() || nearest>155))
            return finish(build(*here,1));
        if (danger && !towers.empty()) {
            if (sites.size()>48 || threats.size()>32) {
                auto closest=*min_element(towers.begin(),towers.end(),[&](auto a,auto b){
                    return d2(q,*a)<d2(q,*b);
                });
                return finish(build(*closest,1));
            }
            const Site *repair=here && !here->side && here->kind==1 && here->value<700?here:nullptr;
            if (repair && nearest>200 && repair->value<c.armor) return finish(build(*repair,1));
            const Point *pull=nullptr;
            if (c.simPull) {
                double bestPull=1e9;
                for (auto t:towers) {
                    double sc=dist(q,*t)-(t->value<c.armor?80:0);
                    if (sc<bestPull) {bestPull=sc; pull=t;}
                }
            }
            return finish(dodge(q,sites,towers,hostile,threats,repair,pull,c));
        }

        if(finale && shelterOk && !danger && count){
            const Site* shelter=nullptr;
            double best=1e9;
            for(auto h:towers){
                double cost=dist(q,*h)-h->sub;
                for(auto t:towers) cost-=.4*max(0.,t->sub-dist(*h,*t));
                if(cost<best){best=cost;shelter=h;}
            }
            if(shelter) return finish(build(*shelter,1));
        }
        if(finale && remaining<=5 && !count && !danger){
            if(here && (here->kind==-1 || (!here->side && here->kind==0))) return finish(build(*here,1));
            return finish("WAIT");
        }

        // Repurpose weak towers or spare idle production after losing income.
        if(c.reclaim && !danger && count>=2 && income<3 && here && !here->side &&
           here->gold>=60 && here->cap>=2 && ((here->kind==1 && here->value<c.reclaim) ||
           (here->kind==2 && !here->value && (here->sub==2 || bars>1) && train=="TRAIN")))
            return finish(build(*here,0));
        if (!danger && here && !here->side) {
            if (!here->kind && here->value<here->cap && here->gold>0)
                return finish(build(*here,0));
            if (here->kind==1 && here->value<c.armor && (bars || gold<80)) return finish(build(*here,1));
        }

        if (c.demolish>0 && !danger && bars>0 && income>=3) {
            const Site *raid=nullptr;
            double bestRaid=c.demolish;
            for (auto &s:sites) if (s.side==1 && (s.kind==0 || s.kind==2)) {
                double travel=dist(q,s)-s.r-30;
                if (travel>=bestRaid) continue;
                bool covered=false;
                for (auto h:hostile) if (dist(s,*h)<h->sub+80) {covered=true; break;}
                if (!covered) {bestRaid=travel; raid=&s;}
            }
            if (raid) return finish(moveTo(*raid));
        }

        int opening=2;
        bool scouted=any_of(sites.begin(),sites.end(),[](auto &s){return s.cap>0;});
        if (!towers.empty() || none_of(sites.begin(),sites.end(),[](auto &s){
                return s.kind==-1 && s.gold>0;
            })) opening=0;

        int want=0;
        if (danger) want=1;
        else if (!bars && (income>=opening || turn>16) && (income || gold>=80)) want=2;
        else if (!count && income>=first) want=1;
        else if (count>0 && count<3 && income>=5) want=1;
        else if (siegeBuild && !giants) want=4;
        else if (bars<2 && (income>=9 || (income>=c.second && turn>45) || (cash>=160 && remaining>=12))) want=2;
        else if (income>=10) want=1;

        double best=1e9;
        const Site *goal=nullptr;
        int kind=want;
        for (auto &s:sites) {
            double travel=dist(q,s)-s.r-30;
            int k=want;
            double score=travel+0.14*dist(s,home);
            if (s.kind==1 && !s.side) {
                if (s.value>=650 || (!bars && gold>=80 && !danger)) continue;
                if ((want==2 || want==4) && !danger && s.value>=c.hijackCap) continue;
                k=1;
                score+=s.value*0.65+((want!=1 || count<3)?420:0);
                if (s.value<125 && count<=3 && income>=3) score-=440;
            } else if (s.kind!=-1) continue;
            else if (!k) {
                if (empty[s.id]) continue;
                score-=40*cap[s.id];
            } else if (k==1) {
                if (count>=3) score+=500;
                score+=0.25*dist(s,enemy);
            } else score+=(scouted?1.:0.22)*dist(s,enemy);
            if (!k) for (auto h:towers)
                if (dist(s,*h)<h->sub) score-=c.safe;
            if (s.id==target && stalled<=2) score-=65;
            if (avoid[s.id]>turn && s.id==target && stalled>2) score+=500;
            for (auto h:hostile) if (dist(s,*h)<h->sub+80) score+=2000;
            if (score<best) {best=score; goal=&s; kind=k;}
        }
        if (!goal || best>=2000) return finish("WAIT");
        target=goal->id;
        if (goal!=here && stalled>=2) {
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
    if (n<0) return 1;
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
        if (!(cin>>m) || m<0) return 1;
        vector<Unit> units(m);
        for (auto &u:units) if (!(cin>>u.x>>u.y>>u.side>>u.type>>u.hp)) return 1;
        auto orders=bot.play(sites,units,gold,touched);
        cout<<orders.first<<'\n'<<orders.second<<endl;
    }
}
#endif
