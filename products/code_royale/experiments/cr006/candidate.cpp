// CR-006. Compile as one C++17 translation unit.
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
    int opening=2, first=2, economy=10, armor=600, towers=3;
    int giant=3, sync=1, flee=420, emergency=3, expand=5, cover=50;
    int raid=1, finale=1, replace=1, stalls=1;
    // Development switches default to the selected standalone policy.
    int micro=0, pressure=0, shots=35, siegeRate=6, priority=0;
    int risk=0, route=0, archer=0, wall=0, reinforce=0, push=100, save=0;
#ifdef LOCAL_ARENA
    int search=0;
#endif
};
using Sites=vector<const Site*>;
struct Player {
    int turn=0, target=-1, stalled=0;
    Point home{},previous{};
    map<int,int> cap,empty,avoid,reserve;
    int peak=0,raidUntil=0,raidSite=-1;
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

    // Score fixed headings over a short horizon. Only the nearest eight
    // Knights are simulated. No recursion, random samples or clock cutoff.
    string evade(Point q,const vector<Site> &sites,const Sites &towers,
                 const Sites &enemy,vector<Unit> k,const Site *repair,const Plan &c) {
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
            for (int t=0;t<3;t++) {
                p=project({p.x+delta.x,p.y+delta.y},30,sites);
                for (auto s:enemy) if (dist(*s,p)<s->sub+35) score-=2000;
                for (auto s:towers) score+=0.01*c.cover*clamp(s->sub-dist(*s,p),-200.,140.);
                score-=c.wall*max(0.,120-min({p.x,1920-p.x,p.y,1000-p.y}));
                for (auto &u:creeps) if (u.hp>0) {
                    double before=dist(u,p);
                    Point z=step(u,p,100);
                    if (before<=150 && before>0)
                        z={p.x+(u.x-p.x)*50/before,p.y+(u.y-p.y)*50/before};
                    static_cast<Point&>(u)=project(z,20,sites);
                    double d=dist(u,p);
                    if (d<55) score-=(c.micro==2?1400.:800.)/(t+1);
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
                        victim->hp-=3+int((s->sub-sqrt(near)+(c.micro?s->r:0))/200);
                        score+=c.shots;
                    }
                }
                for (auto &u:creeps) --u.hp;
            }
            if (c.micro==3 && dist(p,q)<20 && !repair) score-=600;
            if (score>best) {
                best=score;
                order=i==16?(repair?build(*repair,1):"WAIT"):moveTo({q.x+delta.x,q.y+delta.y});
            }
        }
        return order;
    }

#ifdef LOCAL_ARENA
    // Six-ply beam. In sampled mode compare a static opponent with one
    // advancing to a build and starting a fresh wave. Last two Knight slots
    // approximate the front of a predicted wave, not its full collision cloud.
    string search(Unit q,Unit enemy,const vector<Site>& sites,const Sites& towers,
                  const Sites& hostile,vector<Unit> k,const Site* here,bool samples){
        struct State {
            Point pos;
            Unit knights[10];
            int n=0,extra=-1,health=0;
            double value=0;
        };
        struct Node {State worlds[2];int action=-1;double rank=0;};
        sort(k.begin(),k.end(),[&](Unit a,Unit b){return d2(a,q)<d2(b,q);});
        Node root;
        auto& init=root.worlds[0];
        init.pos=q;
        for(auto u:k) if(init.n<8) init.knights[init.n++]=u;
        root.worlds[1]=init;
        const Site *wave=nullptr,*fort=nullptr;
        for(auto& s:sites){
            if(s.side==1 && s.kind==2 && !s.sub && (!wave ||
                (s.value?s.value:5)+dist(s,q)/100<(wave->value?wave->value:5)+dist(*wave,q)/100)) wave=&s;
            if((s.kind==-1 || (s.side==1 && s.kind==1)) && dist(s,enemy)<s.r+200 &&
               (!fort || d2(s,q)<d2(*fort,q))) fort=&s;
        }
        auto advance=[&](State& a,int ply,Point dest,const Site* construct,int response){
            Point old=a.pos;
            a.pos=project(dest,30,sites);
            double value=0;
            if(construct){
                a.extra=construct->id;
                a.health=min(800,a.health?a.health+100:construct->kind==1?construct->value+100:200);
                value+=construct->kind==1?40:135;
            }
            double edge=min({a.pos.x,1920-a.pos.x,a.pos.y,1000-a.pos.y});
            value-=1.5*max(0.,100-edge);
            if(!construct && dist(old,a.pos)<15) value-=180;
            for(auto s:hostile) if(dist(a.pos,*s)<s->sub+18) value-=1250;
            if(response && fort && ply>max(0.,(dist(enemy,*fort)-fort->r-30)/60)
                && dist(a.pos,*fort)<(fort->kind==1?fort->sub+60:260)) value-=800;
            for(int i=0;i<a.n;i++){
                auto& u=a.knights[i];
                if(u.hp<=0) continue;
                double before=dist(u,a.pos);
                Point z=step(u,a.pos,min(100.,max(.01,before-50)));
                static_cast<Point&>(u)=project(z,20,sites);
                double d=dist(u,a.pos);
                if(d<55) value-=820;
                value-=max(0.,170-d)*.75;
            }
            auto fire=[&](const Site& s,double range){
                value+=.42*clamp(range-dist(a.pos,s),-180.,160.);
                Unit* victim=nullptr;
                double near=sq(range);
                for(int i=0;i<a.n;i++){
                    auto& u=a.knights[i];
                    if(u.hp>0 && d2(s,u)<near){victim=&u;near=d2(s,u);}
                }
                if(victim){
                    victim->hp-=3+int((range-sqrt(near)+s.r)/200);
                    value+=85;
                }
            };
            for(auto s:towers) if(s->id!=a.extra && s->value>4*ply) fire(*s,s->sub);
            if(a.extra>=0){
                for(auto& s:sites) if(s.id==a.extra && (!construct || s.kind==1 || a.health>200))
                    fire(s,sqrt(a.health*318.31+s.r*s.r));
                a.health-=4;
            }
            for(int i=0;i<a.n;i++) --a.knights[i].hp;
            if(wave && (wave->value || response) && ply+1==(wave->value?wave->value:5)){
                for(int i:{-1,1}){
                    Point z=step(*wave,a.pos,wave->r+25);
                    z.y+=i*20;
                    a.knights[a.n++]={z,1,0,25};
                }
            }
            a.value+=value/(1+ply*.36);
        };
        vector<Node> beam{root},next;
        for(int ply=0;ply<6;ply++){
            next.clear();
            for(auto& parent:beam){
                Point pos=parent.worlds[0].pos;
                const Site* site=ply?nullptr:here;
                if(ply) for(auto& s:sites) if(dist(pos,s)<s.r+35) site=&s;
                if(site && site->kind!=-1 && (site->side || site->kind!=1 || site->value>=720)) site=nullptr;
                int count=ply?(samples?5:7):(samples?10:14);
                double away=atan2(pos.y-k[0].y,pos.x-k[0].x);
                for(int j=0;j<count;j++){
                    bool construct=site && j==count-1;
                    double angle=away+6.283185307179586*j/(count-int(site!=nullptr));
                    if(ply && j<2) angle=away+(j?1:-1)*1.57;
                    Point dest=construct?pos:Point{pos.x+60*cos(angle),pos.y+60*sin(angle)};
                    Node child=parent;
                    if(!ply) child.action=construct?-2:j;
                    for(int i=0;i<=int(samples);i++) advance(child.worlds[i],ply,dest,construct?site:nullptr,i);
                    child.rank=child.worlds[0].value+(samples?child.worlds[1].value:0);
                    next.push_back(child);
                }
            }
            size_t width=samples?2:3;
            partial_sort(next.begin(),next.begin()+width,next.end(),[](auto& a,auto& b){return a.rank>b.rank;});
            next.resize(width);beam.swap(next);
        }
        int j=beam.front().action;
        if(j==-2) return build(*here,1);
        bool can=here && (here->kind==-1 || (!here->side && here->kind==1 && here->value<720));
        double angle=atan2(q.y-k[0].y,q.x-k[0].x)+6.283185307179586*j/((samples?10:14)-int(can));
        return moveTo({q.x+60*cos(angle),q.y+60*sin(angle)});
    }

#endif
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
        int income=0,bars=0,giants=0,archers=0;
        const Site *here=nullptr;
        vector<int> mines;
        for (auto &s:sites) {
            if (s.id==touched) here=&s;
            if (s.cap>0) cap[s.id]=s.cap;
            if (s.gold>=0) reserve[s.id]=s.gold;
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
        peak=max(peak,income);
        int left=251-turn, margin=q.hp-enemy.hp;
        bool endgame=c.finale && left>=1 && left<=30;
        bool collapsing=c.risk && peak>=3 && income<3 && gold<80;
        auto arrival=[&](const Site& barracks){
            return 5+max(1,int(ceil((dist(barracks,enemy)-barracks.r-75)/100)));
        };
        bool heavy=count_if(threats.begin(),threats.end(),[&](Unit u){return dist(u,q)<680;})>=4;
        bool siege=int(hostile.size())>=c.giant && income>=c.siegeRate && turn<214;
        sort(ready.begin(),ready.end(),[&](auto a,auto b){
            return a->sub!=b->sub?a->sub>b->sub:d2(*a,enemy)<d2(*b,enemy);
        });
        string train="TRAIN";
        int cash=gold;
        for (auto s:ready) {
            if (s->sub==2 && (!siege || giantOut)) continue;
            if (s->sub==1 && (!c.archer || !heavy || nearest>650)) continue;
            if(endgame && left<(s->sub?10:arrival(*s))) continue;
            int price=s->sub==0?80:s->sub==1?100:140;
            if (s->sub==2 && cash<price) {
                if (!c.save || (140-cash)<=income*c.save) break;
                continue;
            }
            if(!s->sub && c.sync==2 && bars>1 && cash==gold && cash<160 &&
                income>=5 && turn<218 && enemy.hp>12 && cash+8*income>=160) break;
            if (!s->sub && c.sync==1 && bars>1 && hostile.size()>=2 &&
                cash<160 && cash==gold && income>=6 && turn<220) break;
            if (cash>=price) {
                train+=" "+to_string(s->id);
                cash-=price;
                if (s->sub==2) giantOut=true;
            }
        }
        auto finish=[&](string action){return make_pair(action,train);};
        auto retreat=[&](){
            auto closest=*min_element(towers.begin(),towers.end(),[&](auto a,auto b){
                return d2(q,*a)<d2(q,*b);
            });
            return finish(build(*closest,1));
        };
        bool danger=nearest<(towers.empty()?420:c.flee);
#ifdef LOCAL_ARENA
        if(c.search && danger && !towers.empty() && sites.size()<=48 && threats.size()<=32)
            return finish(search(q,enemy,sites,towers,hostile,threats,here,c.search==2));
#endif
        if (danger && here && !here->side && here->kind==0 &&
            int(towers.size())<c.emergency) return finish(build(*here,1));
        if (collapsing && !endgame && danger && here && here->kind==-1 && towers.size()>=2 &&
            nearest>200 && income<3 && here->gold>0) return finish(build(*here,0));
        if (danger && here && here->kind==-1 && (towers.empty() || nearest>155))
            return finish(build(*here,1));
        if (danger && !towers.empty()) {
            if (sites.size()>48 || threats.size()>32) {
                return retreat();
            }
            const Site *repair=here && !here->side && here->kind==1 && here->value<700?here:nullptr;
            if (repair && nearest>200 && repair->value<c.armor) return finish(build(*repair,1));
            auto order=evade(q,sites,towers,hostile,threats,repair,c);
            if(order=="WAIT" && c.stalls && stalled>=1){
                return retreat();
            }
            return finish(order);
        }
        // Stop investing when a payout cannot fund a wave with time to hit.
        int eta=30;
        for(auto& s:sites) if(s.side==0 && s.kind==2 && s.sub==0)
            eta=min(eta,s.value+arrival(s));
        bool close=endgame && (left<=eta+3 || (margin>0 && left<20));
        if(c.raid && !danger && bars && income>=3 && q.hp>18 && turn<221){
            const Site* raid=nullptr;
            double best=0;
            for(auto& s:sites) if(s.side==1 && (s.kind==0 || s.kind==2)){
                double steps=max(0.,(dist(q,s)-s.r-30)/60);
                if(steps>5 || nearest<steps*95+220) continue;
                double loss=0;
                for(auto h:hostile) if(dist(*h,s)<h->sub+120) loss+=6;
                double gain=s.kind==2?(s.value?90:35):min(100,max(2,s.value)*24);
                double net=gain-steps*(5+income)-loss*12;
                if(net>best){best=net;raid=&s;}
            }
            if(raid && (turn>raidUntil+7 || (raidSite==raid->id && turn<=raidUntil))){
                if(turn>raidUntil){raidUntil=turn+5;raidSite=raid->id;}
                return finish(moveTo(*raid));
            }
        }
        if (!danger && here && !here->side) {
            if (!close && !here->kind && here->value<here->cap && here->gold>0)
                return finish(build(*here,0));
            if (!collapsing && here->kind==1 && here->value<c.armor && (bars || gold<80)) return finish(build(*here,1));
        }
        int count=int(towers.size());
        int opening=c.opening;
        bool scouted=any_of(sites.begin(),sites.end(),[](auto &s){return s.cap>0;});
        if (!towers.empty() || none_of(sites.begin(),sites.end(),[](auto &s){
                return s.kind==-1 && s.gold>0;
            })) opening=0;
        // Build a mine before committing to a forward barracks. Stagger
        // tower investment so training can continue through the first raid.
        int want=0;
        bool forward=false;
        if(c.replace && income>=5 && bars==1 && count>=2 && turn<205){
            for(auto& s:sites) if(!s.side && s.kind==2 && !s.sub && dist(s,enemy)>1100)
                for(auto& t:sites) if(t.kind==-1 && dist(t,q)<360 && dist(t,enemy)+420<dist(s,enemy)) forward=true;
        }
        if (danger || close) want=1;
        else if(collapsing && count) want=0;
        else if(forward) want=2;
        else if (!bars && (income>=opening || turn>16) && (income || gold>=80)) want=2;
        else if (!count && income>=c.first) want=1;
        else if(c.priority && siege && !giants && count>=c.priority) want=4;
        else if (count==1 && income>=max(5,c.first)) want=1;
        else if (count>=2 && count<c.towers && income>=c.expand) want=1;
        else if (siege && !giants) want=4;
        else if (c.archer && !archers && income>=6 && (heavy || threats.size()>=4)) want=3;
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
                if(close) score-=max(0,left*4-s.value)*4;
                if (s.value>=650 || (!bars && gold>=80 && !danger)) continue;
                k=1;
                score+=s.value*0.65+((want!=1 || count<c.towers)?420:0);
                if (s.value<125 && count<=3 && income>=3) score-=440;
                if (s.value<250 && count<=3 && income>=3) score-=c.reinforce;
            } else if (s.kind!=-1) continue;
            else if (!k) {
                if (empty[s.id]) continue;
                score-=40*cap[s.id];
                if(c.risk==1 || (c.risk==3 && turn>35)){
                    int rate=cap[s.id]?cap[s.id]:2+int(dist(s,{960,500})<500);
                    int stock=reserve.count(s.id)?reserve[s.id]:200;
                    double dangerCost=0;
                    for(auto u:threats) if(dist(s,u)<dist(u,q) && dist(s,u)+dist(s,q)<dist(u,q)+100)
                        dangerCost+=55;
                    if(dist(s,enemy)<360) dangerCost+=250;
                    for(auto h:towers) if(dist(*h,s)<h->sub) dangerCost-=55;
                    score+=min(420.,dangerCost)+max(0,rate*35-stock)*3-38*rate;
                    if(avoid[s.id]>turn) score+=400;
                    if(collapsing) score+=travel*.75;
                }
            } else if (k==1) {
                if (count>=c.towers) score+=500;
                score+=(.25+c.pressure*.01)*dist(s,enemy);
                if(endgame) score+=max(0.,dist(s,q)-250);
            } else {
                score+=(scouted?0.01*c.push:0.22)*dist(s,enemy);
                if(c.route && k==2 && scouted){
                    double len=max(1.,dist(s,enemy));
                    for(auto& h:sites) if(h.side==1){
                        double t=clamp(((h.x-s.x)*(enemy.x-s.x)+(h.y-s.y)*(enemy.y-s.y))/(len*len),0.,1.);
                        double gap=dist(h,step(s,enemy,t*len+1));
                        if(h.kind==0 && gap<h.r+40) score-=120;
                        if(h.kind==1 && gap<h.sub) score+=min(180.,(h.sub-gap)*.7);
                    }
                }
            }
            if (s.id==target && stalled<=2) score-=65;
            if (avoid[s.id]>turn && s.id==target && stalled>2) score+=500;
            for (auto h:hostile) if (dist(s,*h)<h->sub+80) score+=2000;
            if (score<best) {best=score; goal=&s; kind=k;}
        }
        if (!goal || best>=2000){
            if(c.stalls && stalled && !towers.empty()) return retreat();
            return finish("WAIT");
        }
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
