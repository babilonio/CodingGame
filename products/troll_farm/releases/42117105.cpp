// TF-004. Silver rules, zero-based board cells and one-based turns.
#include <algorithm>
#include <array>
#include <iostream>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <string>
#include <vector>
using namespace std;

using Stock=array<int,6>;
using Skills=array<int,4>;
const array<string,4> names{"PLUM","LEMON","APPLE","BANANA"};
constexpr int INF=10000;
struct Tree { int pos,kind,size,health,fruits,cooldown; };
struct Troll {
    int id,owner,pos,speed,capacity,harvest,chop;
    Stock cargo;
    int load() const { return accumulate(cargo.begin(),cargo.end(),0); }
    int room() const { return capacity-load(); }
};
struct Policy {
    int open=1,limit=3,until=200,speed=2,cap=4,harvest=0,axe=2,stop=6;
    int delay=200;
    int iron=2, grove=8, mature=4;
    double bias=8,raid=1.65;
    bool seedGuard=true,off=false,joint=false,orchard=true,reserve=true;
    bool cultivate=true,apple=false,banana=true,defense=false,predict=true;
    bool split=true,schedule=true,terminal=false,maturity=true;
    bool omit=false,protect=false,greedy=true,auction=true,fast=false,steal=false;
    bool detour=true,displace=true,prioritize=true,escalate=true;
};
struct Job {
    int goal=-1;
    string action;
    bool returning=false;
};
struct Plan { int cell,seed,deadline; };
struct Bot {
    Policy policy;
    int width=0,height=0,n=0,home=-1,enemy=-1,turn=0,workers=0;
    vector<string> grid;
    vector<vector<int>> edges,d;
    vector<int> wet,ore,grass,exits;
    Stock bank{},foe{};
    vector<int> sites;
    map<int,int> age;
    map<int,Stock> carry;
    map<int,set<int>> path;
    set<int> repeated;
    map<int,int> pinned;
#ifdef TF_BENCH
    void configure(string options) {
        auto &p=policy;
        istringstream input(options);
        string k;
        while(getline(input,k,'+')) {
            if(k=="main") continue;
            else if(k=="apple") p.apple=true;
            else if(k=="dynamic") p.terminal=true;
            else if(k=="d120") p.delay=120;
            else if(k=="omit") p.omit=true;
            else if(k=="plant") p.greedy=false;
            else if(k=="priority") p.auction=false;
            else if(k=="d80") p.delay=80;
            else if(k=="d160") p.delay=160;
            else if(k=="d200") p.delay=200;
            else if(k=="d300") p.delay=300;
            else if(k=="slow") p.open=0;
            else if(k=="two") p.limit=2;
            else if(k=="hybrid") p.harvest=1;
            else if(k=="defense") p.defense=true;
            else if(k=="protect") p.protect=true;
            else if(k=="wait") p.open=2;
            else if(k=="light") p.open=3;
            else if(k=="greedy") p.greedy=true;
            else if(k=="auction") p.auction=true;
            else if(k=="fast") p.fast=true;
            else if(k=="steal") p.steal=true;
            else if(k=="few") p.grove=5;
            else if(k=="dense") p.grove=12;
            else if(k=="bias") p.bias=16;
            else if(k=="rush") p.open=1;
            else if(k=="expand") p.limit=3;
            else if(k=="many") p.limit=5;
            else if(k=="cap3") p.cap=3;
            else if(k=="cap2") p.cap=2;
            else if(k=="walk") p.speed=1;
            else if(k=="axe3") p.axe=3;
            else if(k=="axe1") p.axe=1;
            else if(k=="pure") p.harvest=0;
            else if(k=="general") p.harvest=2;
            else if(k=="off") p.off=true;
            else if(k=="stop2") p.stop=2;
            else if(k=="joint") p.joint=true;
            else if(k=="late") p.until=240;
            else if(k=="noreserve") p.reserve=false;
            else if(k=="noschedule") p.schedule=false;
            else if(k=="noapple") p.apple=false;
            else if(k=="nobanana") p.banana=false;
            else if(k=="nocrop") p.cultivate=false;
            else if(k=="nodefense") p.defense=false;
            else if(k=="nopredict") p.predict=false;
            else if(k=="nosplit") p.split=false;
            else if(k=="fixed") p.terminal=false;
            else if(k=="nomaturity") p.maturity=false;
            else if(k=="noroute") p.detour=false;
            else if(k=="nodisplace") p.displace=false;
            else if(k=="noage") p.escalate=false;
            else if(k=="serial") p.prioritize=false;
            else if(k=="reactive") p.iron=1;
            else if(k=="nomine") p.iron=0;
            else if(k=="noraid") p.raid=1;
            else if(k=="invade") p.raid=2.8;
            else if(k=="size3") p.mature=3;
            else if(k=="early") p.mature=2;
            else throw runtime_error(k);
        }
    }
#endif
    vector<Troll> units;
    vector<Tree> trees;
    map<int,Plan> plans;
    map<int,int> previous,stalls;
    vector<int> claimed,exists,rival;
    int nearby[4]{};
    static int steps(int delta,int speed) { return (delta+speed-1)/speed; }
    int cell(int x,int y) const { return x+width*y; }
    bool inside(int x,int y) const { return x>=0 && x<width && y>=0 && y<height; }
    bool read(istream &in) {
        if (!(in>>width>>height) || height<1 || height>11 || width<1 || width>22) return false;
        grid.resize(height);
        for (auto &row:grid) if (!(in>>row) || int(row.size())!=width) return false;
        n=width*height;
        edges.resize(n); wet.resize(n); ore.resize(n);
        for (int p=0;p<n;++p) {
            int x=p%width,y=p/width;
            if (string(".~#+01").find(grid[y][x])==string::npos) return false;
            if ((grid[y][x]=='0' && home>=0) || (grid[y][x]=='1' && enemy>=0)) return false;
            if (grid[y][x]=='0') home=p;
            if (grid[y][x]=='1') enemy=p;
            if (grid[y][x]=='.') grass.push_back(p);
            for (auto [dx,dy]:{pair{0,1},{1,0},{0,-1},{-1,0}}) if (inside(x+dx,y+dy)) {
                char c=grid[y+dy][x+dx];
                if (c=='.') edges[p].push_back(cell(x+dx,y+dy));
                if (c=='~') wet[p]=1;
                if (c=='+') ore[p]=1;
            }
        }
        if (home<0 || enemy<0) return false;
        exits=edges[home];
        d.assign(n,vector<int>(n,INF));
        for (int p=0;p<n;++p) {
            queue<int> q;
            q.push(p); d[p][p]=0;
            while (!q.empty()) {
                int a=q.front(); q.pop();
                for (int b:edges[a]) if (d[p][b]==INF) {
                    d[p][b]=d[p][a]+1;
                    q.push(b);
                }
            }
        }
        for(int p:grass) if(d[home][p]<=5) sites.push_back(p);
        return true;
    }
    bool readTurn(istream &in) {
        int count,x,y;
        for (int &v:bank) if (!(in>>v) || v<0 || v>1000000) return false;
        for (int &v:foe) if (!(in>>v) || v<0 || v>1000000) return false;
        if (!(in>>count) || count<0 || count>n) return false;
        set<int> treeCells;
        trees.resize(count);
        for (auto &t:trees) {
            string k;
            if (!(in>>k>>x>>y>>t.size>>t.health>>t.fruits>>t.cooldown) || !inside(x,y)) return false;
            t.pos=cell(x,y); t.kind=find(names.begin(),names.end(),k)-names.begin();
            if (grid[y][x]!='.' || !treeCells.insert(t.pos).second || t.kind==4 || t.size<1 || t.size>4 || t.health<1 || t.health>20 ||
                t.fruits<0 || t.fruits>3 || t.cooldown<0 || t.cooldown>9) return false;
        }
        if (!(in>>count) || count<0 || count>2*n) return false;
        units.resize(count);
        set<int> ids;
        set<pair<int,int>> positions;
        for (auto &u:units) {
            if (!(in>>u.id>>u.owner>>x>>y>>u.speed>>u.capacity>>u.harvest>>u.chop) ||
                !inside(x,y) || u.owner<0 || u.owner>1 || u.id<0 || u.speed<=0 || u.speed>n || u.capacity<0 ||
                u.capacity>1000 || u.harvest<0 || u.harvest>3 || u.chop<0 || u.chop>20) return false;
            for (int &v:u.cargo) if (!(in>>v) || v<0 || v>u.capacity) return false;
            if (u.load()>u.capacity || (grid[y][x]!='.' && grid[y][x]!='0'+u.owner)) return false;
            u.pos=cell(x,y);
            if (!ids.insert(u.id).second || !positions.insert({u.owner,u.pos}).second) return false;
        }
        return true;
    }
    int exitFor(int p) const {
        int best=home;
        for (int q:exits) if (best==home || d[p][q]<d[p][best]) best=q;
        return best;
    }
    int rate(int p,int k) const {
        return wet[p]?array{3,3,2,4}[k]:array{8,8,9,6}[k];
    }
    void prepare() {
        ++turn;
        workers=0;
        fill(begin(nearby),end(nearby),0);
        claimed.assign(n,0); exists.assign(n,0); rival.assign(n,-1);
        for (auto &a:trees) {
            exists[a.pos]=1;
            if (d[home][a.pos]<=5) ++nearby[a.kind];
        }
        for (int i=0;i<int(units.size());++i) {
            auto &u=units[i];
            if (u.owner) { rival[u.pos]=i; continue; }
            ++workers;
            if (previous.count(u.id) && previous[u.id]==u.pos) ++stalls[u.id];
            else stalls[u.id]=0;
            if (!plans.count(u.id)) continue;
            auto [p,k,deadline]=plans.at(u.id);
            if (exists[p] || !u.capacity || (u.load() && !u.cargo[k]) || turn>deadline ||
                (policy.seedGuard && ((!u.load() && !bank[k]) || stalls[u.id]>3 || turn>280)))
                plans.erase(u.id);
            else { ++claimed[p]; ++nearby[k]; }
        }
        previous.clear();
        repeated.clear();
        for(auto &u:units) if(!u.owner) {
            if(!u.load() || carry[u.id]!=u.cargo) {
                pinned.erase(u.id); age[u.id]=0; path[u.id].clear(); carry[u.id]=u.cargo;
            }
            if(u.load()) {
                ++age[u.id];
                if(!path[u.id].insert(u.pos).second) repeated.insert(u.id);
            }
        }
        budget();
    }
    // One prospective hire at a time. Compare shared production with
    // and without the recruit, reserving each tree until its next crop.
    int production(Skills extra) const {
        vector<Skills> team;
        for(auto &u:units) if(!u.owner) team.push_back({u.speed,u.capacity,u.harvest,u.chop});
        if(extra[0]) team.push_back(extra);
        vector<int> clock(team.size()),ready;
        for(auto &t:trees) ready.push_back(t.fruits?0:t.cooldown+(4-t.size)*rate(t.pos,t.kind));
        int score=0, horizon=min(88,300-turn);
        for(int iter=0;iter<48;++iter) {
            int i=min_element(clock.begin(),clock.end())-clock.begin();
            auto [m,c,f,a]=team[i];
            int now=clock[i],at=-1,gain=0,duration=0,next=0;
            if(now>=horizon) break;
            for(int j=0;j<int(trees.size());++j) {
                auto &t=trees[j];
                if(ready[j]>=INF || d[home][t.pos]>=INF) continue;
                int out=steps(d[home][t.pos]-1,m);
                auto bid=[&](int dt,int points,int when) {
                    if(now+dt<=horizon && (at<0 || points*duration>gain*dt)) {
                        at=j; duration=dt; gain=points; next=when;
                    }
                };
                if(a && ready[j]<=now+out)
                    bid(out*2+1+steps(t.health,a),4*min(c,t.size),INF);
                if(f) {
                    int harvest=max(now+out,ready[j]);
                    bid(harvest-now+2+out,min(c,f),harvest+rate(t.pos,t.kind)*min(c,f));
                }
            }
            if(at<0) clock[i]=horizon;
            else { clock[i]+=duration; score+=gain; ready[at]=next; }
        }
        return score;
    }
    Skills target{};
    Stock shortage{};
    int large=0;
    bool raidRisk=false;
    void budget() {
        large=0; raidRisk=false;
        Stock supply=bank;
        for(auto &u:units) {
            if(u.owner) { raidRisk|=u.chop>=2 && u.capacity>=3; continue; }
            large+=u.capacity>=3 && u.chop>=2;
            if(!plans.count(u.id)) for(int k=0;k<5;++k) supply[k]+=u.cargo[k];
        }
        target={}; shortage={};
        if(policy.off || workers>=policy.stop || workers>=policy.limit || turn>policy.until || (turn>30 && int(trees.size())<=workers)) return;
        if(workers==1 && trees.empty()) target={1,1,1,0};
        else if(workers==1 && policy.open==2) target={2,2,2,bank[4]>=5?2:1};
        else if(workers==1 && policy.open==3) target={2,2,2,1};
        else if(workers==1 && policy.open==1 && policy.protect)
            target={bank[0]>=6?2:1,bank[1]>=6?2:1,bank[2]>=6 && bank[1]>=6?2:1,bank[4]>=5?2:1};
        else if(workers==1 && policy.open==1)
            target={bank[0]>=5?2:1,bank[1]>=5?2:1,bank[2]>=5 && bank[1]>=5?2:1,bank[4]>=5?2:1};
        else if(!large && workers<=2)
            target={policy.speed,policy.cap,policy.harvest,policy.axe};
        else if(workers<policy.limit) target={2,2,2,1};
        if(policy.fast && workers==2 && !large && bank[4]>=11) target[3]=3;
        if(!target[0]) return;
        int cost=0,missing=0;
        for(int j=0;j<4;++j) {
            int k=j+(j==3),amount=workers+target[j]*target[j];
            if(j<3) cost+=amount;
            missing+=shortage[k]=max(0,amount-supply[k]);
        }
        // Estimate marginal payback after allowing for collection.
        int horizon=300-turn-2*missing;
        if(horizon*min(target[1],3)<cost*(large?6:2)) { target={}; shortage={}; }
    }
    Skills train(const Stock &stock) const {
        if(!target[0] || policy.off || workers>=policy.stop) return {};
        int cost=0;
        for(int j=0;j<4;++j) {
            int amount=workers+target[j]*target[j];
            if(stock[j+(j==3)]<amount) return {};
            if(j<3) cost+=amount;
        }
        if(policy.joint && workers<6 && production(target)-production({})<cost) return {};
        return target;
    }
    bool assign(const Troll &u) {
        if(!policy.orchard || u.load() || !u.room() || d[home][u.pos]>1 || turn>273 ||
           (u.capacity>=3 && nearby[3]>=2) || (u.capacity>=3 && workers>1 && turn<250)) return false;
        int best=-1,k=-1;
        double value=0;
        for(int j=0;j<4;++j) {
            if(!bank[j] || (workers==1 && j==2 && bank[j]<=3)) continue;
            bool need=shortage[j]>0;
            if(j<3 && target[0] && policy.reserve && !need && bank[j]<=workers+target[j]*target[j]) continue;
            for(int q:sites) {
                if(exists[q] || claimed[q] || d[u.pos][q]>=INF) continue;
                int dist=d[home][q];
                double v=0;
                if(j<3 && policy.cultivate && need && nearby[j]<(shortage[j]>=6?3:2) && turn<166)
                    v=19+wet[q]*6+min(4,shortage[j])-nearby[j]*2;
                if(j==2 && (policy.apple || trees.empty()) && wet[q] && dist<=2 && nearby[j]<2 && turn<253)
                    v=max(v,16.+(dist==1?3:0));
                if(j==3 && (!policy.greedy || !target[0] || turn>=policy.delay) && policy.banana && nearby[j]<policy.grove && (large || workers>1 || !target[0]))
                    v=14+wet[q]*2-nearby[j]*.55;
                if(policy.defense && raidRisk) {
                    int danger=dist-d[enemy][q]+3;
                    if(danger>0) v-=danger*2;
                }
                v-=dist*1.35+d[u.pos][q]*.8;
                if(v>value || (best>=0 && j==2 && k==2 && v==value && q%width<best%width)) { best=q; k=j; value=v; }
            }
        }
        if(best<0) return false;
        plans[u.id]={best,k,turn+10};
        ++nearby[k]; ++claimed[best];
        return true;
    }
    static int split(int left,int own,int other) {
        int got=0;
        while(left>0 && own-->0) { ++got; left-=1+(other-->0); }
        return got;
    }
    struct Bid { int cell; double value; Job job; };
    vector<Bid> bids;
    Job decide(const Troll &u) {
        bids.clear();
        int p=u.pos,back=exitFor(p),remaining=301-turn;
        string id=" "+to_string(u.id);
        auto action=[&](string a){return Job{-1,a+id};};
        bool base=d[home][p]<=1;
        if(plans.count(u.id)) {
            auto [q,k,end]=plans.at(u.id);
            if(u.cargo[k]) {
                if(p!=q) return {q,""};
                plans.erase(u.id);
                if(rival[p]<0 || !units[rival[p]].load()) return {-1,"PLANT"+id+" "+names[k]};
            } else if(!base) return {back,"",true};
            else if(bank[k]) { --bank[k]; return {-1,"PICK"+id+" "+names[k]}; }
            else plans.erase(u.id);
        }
        for(auto &t:trees) if(t.pos==p && t.fruits && u.room() && u.harvest &&
             (u.load() || (base && t.kind!=3 && u.capacity<3)) &&
             remaining>1+steps(d[p][back],u.speed) && age[u.id]<4 && !u.cargo[5] && !u.cargo[4])
            return action("HARVEST");
        if(u.load()) {
            if(base && p!=home) return action("DROP");
            return {back,"",true};
        }
        if(assign(u)) {
            int k=plans.at(u.id).seed;
            if(p==home && workers==1 && turn==1) return {exitFor(plans.at(u.id).cell),""};
            --bank[k]; return {-1,"PICK"+id+" "+names[k]};
        }
        int goal=-1;
        string op;
        double best=0;
        auto offer=[&](int q,string what,double value) {
            if(claimed[q]) return;
            if(policy.auction) bids.push_back({q,value,q!=p?Job{q,""}:
                what=="WAIT"?Job{-1,"WAIT"}:action(what)});
            if(value>best) { best=value; goal=q; op=what; }
        };
        bool mine=policy.iron==1 ? (workers<4 && turn<100 && bank[4]<workers+4 && bank[1]>=workers+3)
                                 : (policy.iron==2 && shortage[4]>0);
        if(u.room() && u.chop && mine && u.capacity<3) {
            for(int q:grass) if(ore[q] && d[p][q]<INF && d[home][q]<INF)
                offer(q,"MINE",7.*min(u.room(),u.chop)/(2+steps(d[p][q],u.speed)+steps(d[home][q]-1,u.speed)));
        }
        int danger=0;
        if(remaining<=45 && policy.terminal) {
            int margin=0;
            for(int k:{0,1,2,3,5}) margin+=(bank[k]-foe[k])*(k==5?4:1);
            for(auto &v:units) if(v.owner && steps(max(0,d[enemy][v.pos]-1),v.speed)<remaining)
                margin-=v.load()-v.cargo[4]+3*v.cargo[5];
            danger=margin<0;
        }
        for(auto &t:trees) {
            int q=t.pos;
            if(!u.room() || d[p][q]>=INF || d[home][q]>=INF || claimed[q]) continue;
            int out=steps(d[p][q],u.speed), in=steps(d[home][q]-1,u.speed);
            int trip=out+in+1,cd=rate(q,t.kind);
            int ripe=max(1,t.cooldown)+(4-t.size)*cd;
            int wait=t.fruits?0:max(0,ripe-out);
            int arrive=INF, power=0, pick=0,space=0;
            if(policy.predict) for(auto &v:units) if(v.owner && v.room()) {
                int eta=steps(d[v.pos][q],v.speed);
                if(eta<arrive) {
                    arrive=eta; power=v.chop; pick=min(v.harvest,v.room()); space=v.room();
                }
            }
            bool threat=arrive<=out+1 && power>=2;
            bool raid=d[enemy][q]<d[home][q];
            if(u.harvest && trip+1+wait<=remaining && wait<=6) {
                int available=min(3,max(1,t.fruits+max(0,out-ripe+cd)/cd));
                int amount=min({u.room(),u.harvest,available});
                if(policy.split && arrive==out+wait) amount=split(available,amount,pick);
                double value=double(amount)/(trip+wait+1);
                if(policy.schedule && shortage[t.kind] && u.capacity<3) value*=policy.bias;
                if(t.kind==3 && bank[3]<3 && u.capacity<3 && turn<272) value*=5;
                if(wet[q] && t.kind==2 && d[home][q]<=2 && u.capacity<3) value*=1.8;
                if(policy.predict && arrive<out && pick && raid) value*=.6;
                if(threat && policy.defense && !out) value*=1.4;
                offer(q,wait?"WAIT":"HARVEST",value);
            }
            if(!u.chop) continue;
            int hits=steps(t.health,u.chop);
            if(!out && !arrive) hits=steps(t.health,u.chop+power);
            int size=t.size;
            if(policy.maturity) {
                while(size<4 && out+hits-1>=t.cooldown+(size-t.size)*cd) {
                    ++size;
                    hits=steps(t.health+(size-t.size)*array{2,2,3,1}[t.kind],u.chop);
                }
            }
            if(trip+hits>remaining) continue;
            int logs=min(u.room(),size);
            if(policy.split && !out && !arrive && power && t.health<=power+u.chop)
                logs=split(size,logs,space);
            double value=4.*logs/(trip+hits);
            bool liquid=policy.terminal?remaining<=trip+hits+9+danger*8:remaining<42;
            if(!liquid) {
                if(!raid && wet[q] && t.kind!=3 && d[home][q]<=4) value*=.17;
                if(t.kind<3 && shortage[t.kind] && !raid) value*=.08;
                if(t.kind==3 && bank[3]<2 && nearby[3]<=2 && !raid) value*=.09;
                if(u.capacity==1 && (large || target[0])) value*=.14;
                if(size<min(u.capacity,policy.mature) && !(threat && policy.defense)) value*=.12;
            }
            if(raid) value*=policy.raid*(policy.steal && t.kind==3?1.8:1.);
            if(policy.predict && arrive<out && power && (out-arrive)*power>=t.health) continue;
            if(threat && policy.defense && !raid) value*=1.65;
            if(!out && !arrive && power && t.health<=power+u.chop) value*=2.5;
            if(liquid) value*=1.5;
            offer(q,"CHOP",value);
        }
        if(goal<0) return {cell(width/2,height/2),""};
        ++claimed[goal];
        if(goal!=p) return {goal,""};
        if(op=="WAIT") return {-1,"WAIT"};
        return action(op);
    }
    // Minimum-cost one-turn assignment permits cycles, swaps and following a
    // departing worker. A worker can always keep its own cell, including home.
    void matchLandings(vector<Job> &jobs,const vector<int> &order,vector<int> used) {
        int count=order.size();
        for (int i:order) used[units[i].pos]=0;
        vector<vector<int>> cost(count+1,vector<int>(n+1,100000000));
        for (int j=1;j<=count;++j) {
            int i=order[j-1];
            auto &u=units[i];
            auto &job=jobs[i];
            int p=u.pos,g=job.goal;
            // A stationary harvester can monopolize a choke point indefinitely.
            // Recompute a walker's route around stationary teammates after two waits.
            vector<int> alternate;
            if (policy.detour && age[u.id]<6 && u.speed==1 && (job.returning || stalls[u.id]>=2)) {
                vector<int> frontier;
                alternate.assign(n,INF);
                auto visit=[&](int q,int depth) {
                    if (!used[q] && alternate[q]==INF) {
                        alternate[q]=depth;
                        frontier.push_back(q);
                    }
                };
                if (job.returning) for (int q:exits) visit(q,0);
                if (!job.returning && grid[g/width][g%width]=='.') visit(g,0);
                for (size_t z=0;z<frontier.size();++z) {
                    int q=frontier[z];
                    for (int r:edges[q]) visit(r,alternate[q]+1);
                }
                if (alternate[p]==INF) alternate.clear();
            }
            if(job.returning && policy.detour && !alternate.empty() && age[u.id]>=2 &&
               !pinned.count(u.id) && alternate[p]>d[home][p]-1) {
                int q=p;
                while(alternate[q]>0) {
                    auto it=find_if(edges[q].begin(),edges[q].end(),[&](int v){return alternate[v]<alternate[q];});
                    if(it==edges[q].end()) break;
                    q=*it;
                }
                if(!alternate[q] && d[p][q]<=d[home][p]+1) pinned[u.id]=q;
            }
            auto remaining=[&](int q) {
                if(job.returning && pinned.count(u.id) && age[u.id]<6) return d[q][pinned[u.id]];
                if (!alternate.empty()) return alternate[q];
                if (job.returning) return max(0,d[home][q]-1);
                return d[q][g];
            };
            for (int q=0;q<n;++q) if (!used[q] && d[p][q]<=u.speed) {
                int delta=remaining(q)-remaining(p);
                int weight=10+min(15,stalls[u.id]*3)+8*job.returning;
                if(job.returning && policy.escalate) weight+=min(20,age[u.id])*12+(age[u.id]>=8?1000:0);
                cost[j][q+1]=clamp(delta,-300,300)*weight+(q==p?4:0)-(remaining(q)==0?6:0);
            }
        }
        vector<int> row(count+1),col(n+1),who(n+1),parent(n+1);
        for (int j=1;j<=count;++j) {
            vector<int> slack(n+1,500000000),seen(n+1);
            who[0]=j;
            int k=0;
            do {
                seen[k]=1;
                int a=who[k],best=500000000,next=0;
                for (int b=1;b<=n;++b) if (!seen[b]) {
                    int v=cost[a][b]-row[a]-col[b];
                    if (v<slack[b]) { slack[b]=v; parent[b]=k; }
                    if (slack[b]<best) { best=slack[b]; next=b; }
                }
                for (int b=0;b<=n;++b) {
                    if (seen[b]) { row[who[b]]+=best; col[b]-=best; }
                    else slack[b]-=best;
                }
                k=next;
            } while (who[k]);
            while (k) { who[k]=who[parent[k]]; k=parent[k]; }
        }
        for (int k=1;k<=n;++k) if (who[k]) {
            int i=order[who[k]-1],q=k-1;
            auto &u=units[i];
            previous[u.id]=u.pos;
            jobs[i].action=q==u.pos?"WAIT":"MOVE "+to_string(u.id)+" "+
                to_string(q%width)+" "+to_string(q/width);
        }
    }
    void route(vector<Job> &jobs) {
        vector<int> order,used(n),at(n,-1);
        for(int i=0;i<int(units.size());++i) if(!units[i].owner) at[units[i].pos]=i;
        // A persistent carrier may request a swap with an otherwise
        // stationary worker. Let a worker already banking finish first.
        if(policy.displace) for(int i=0;i<int(units.size());++i) {
            auto &u=units[i];
            if(u.owner || !jobs[i].returning || age[u.id]<5 || (age[u.id]<8 && !repeated.count(u.id))) continue;
            for(int q:edges[u.pos]) if(d[home][q]<d[home][u.pos]) {
                int j=at[q];
                if(j>=0 && jobs[j].goal<0 && jobs[j].action.find("DROP")!=0) jobs[j]={u.pos,""};
                break;
            }
        }
        for(int i=0;i<int(units.size());++i) if(!units[i].owner) {
            auto &u=units[i];
            used[u.pos]=1;
            if(jobs[i].goal<0) continue;
            if(workers==1) {
                int q=jobs[i].goal;
                jobs[i].action=q==u.pos?"WAIT":"MOVE "+to_string(u.id)+" "+
                    to_string(q%width)+" "+to_string(q/width);
            } else order.push_back(i);
        }
        if(!order.empty()) matchLandings(jobs,order,used);
    }
    string orders() {
        prepare();
        if (exits.empty() || !workers || workers>32 || turn>300) return "WAIT";
        vector<Job> jobs(units.size());
        vector<int> order;
        for(int i=0;i<int(units.size());++i) if(!units[i].owner) order.push_back(i);
        if(policy.prioritize) stable_sort(order.begin(),order.end(),[&](int i,int j){
            return units[i].capacity>units[j].capacity;
        });
        // For each free worker price the loss of its best alternative.
        // Lock the highest regret first and reprice after each reservation.
        map<int,vector<Bid>> offers;
        for(int i:order) {
            jobs[i]=decide(units[i]);
            if(!bids.empty()) {
                int goal=jobs[i].goal;
                --claimed[goal>=0?goal:units[i].pos];
                offers[i]=bids;
            }
        }
        while(!offers.empty()) {
            double best=-1;
            int winner=-1;
            Bid chosen{};
            for(auto &[i,list]:offers) {
                Bid first{};
                double second=0;
                for(auto &b:list) if(!claimed[b.cell]) {
                    if(b.value>first.value) {
                        if(b.cell!=first.cell) second=first.value;
                        first=b;
                    } else if(b.cell!=first.cell) second=max(second,b.value);
                }
                if(first.value-second>best) {
                    winner=i; chosen=first; best=first.value-second;
                }
            }
            if(chosen.value>0) {
                jobs[winner]=chosen.job;
                ++claimed[chosen.cell];
            } else jobs[winner]={-1,"WAIT"};
            offers.erase(winner);
        }
        route(jobs);
        // PICK has already debited bank. Also protect a seed promised
        // to a worker moving off the shack before it can pick.
        Stock stock=bank;
        string out;
        bool spawn=true;
        for (int i=0;i<int(units.size());++i) if (!units[i].owner) {
            auto &u=units[i];
            if (u.pos==home && jobs[i].action.rfind("MOVE",0)!=0) spawn=false;
            if (policy.seedGuard && plans.count(u.id) && !u.load() && jobs[i].goal>=0) {
                int k=plans.at(u.id).seed;
                if (stock[k]) --stock[k];
                else plans.erase(u.id);
            }
            if (!out.empty()) out+=';';
            out+=jobs[i].action;
        }
        auto s=spawn?train(stock):Skills{};
        // The omit ablation follows the identical trajectory through the
        // first affordable specialist, then forgoes it and releases reserves.
        if(policy.omit && workers==2 && s[0]) { policy.stop=2; s={}; }
        if (s[0]) {
            out+=";TRAIN";
            for (int a:s) out+=" "+to_string(a);
        }
        return out.empty()?"WAIT":out;
    }
};
#ifndef TF_BENCH
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    Bot bot;
    if (!bot.read(cin)) { cout<<"WAIT"<<endl; return 0; }
    while (cin>>ws && !cin.eof()) {
        if (!bot.readTurn(cin)) { cout<<"WAIT"<<endl; break; }
        cout<<bot.orders()<<endl;
    }
}
#endif
