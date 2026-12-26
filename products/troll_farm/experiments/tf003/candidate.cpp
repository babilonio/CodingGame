// TF-003. Silver rules, zero-based board cells and one-based turns.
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
    int route=3, economy=1, iron=1, species=0, focus=3;
    bool seedGuard=true, wet=true, spacing=true, lumber=true, contest=true;
    bool detour=true, renew=true, grove=true, sustain=true, paired=true, denial=false, liquidate=true, orchard=true;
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
    Stock bank{};
    vector<Troll> units;
    vector<Tree> trees;
    map<int,Plan> plans;
    map<int,int> previous,stalls;
    vector<int> claimed,exists,rival;
    int nearby[4]{}, cutters=0, productive=0;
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
        return true;
    }
    bool readTurn(istream &in) {
        int count,ignored,x,y;
        for (int &v:bank) if (!(in>>v) || v<0 || v>1000000) return false;
        for (int i=0;i<6;++i) if (!(in>>ignored)) return false;
        if (!(in>>count) || count<0 || count>n) return false;
        trees.resize(count);
        for (auto &t:trees) {
            string k;
            if (!(in>>k>>x>>y>>t.size>>t.health>>t.fruits>>t.cooldown) || !inside(x,y)) return false;
            t.pos=cell(x,y); t.kind=find(names.begin(),names.end(),k)-names.begin();
            if (t.kind==4 || t.size<1 || t.size>4 || t.health<1 || t.health>20 ||
                t.fruits<0 || t.fruits>3 || t.cooldown<0 || t.cooldown>9) return false;
        }
        if (!(in>>count) || count<0 || count>2*n) return false;
        units.resize(count);
        set<int> ids;
        set<pair<int,int>> positions;
        for (auto &u:units) {
            if (!(in>>u.id>>u.owner>>x>>y>>u.speed>>u.capacity>>u.harvest>>u.chop) ||
                !inside(x,y) || u.id<0 || u.speed<=0 || u.speed>n || u.capacity<0 ||
                u.capacity>1000 || u.harvest<0 || u.harvest>3 || u.chop<0 || u.chop>20) return false;
            for (int &v:u.cargo) if (!(in>>v) || v<0 || v>u.capacity) return false;
            if (u.load()>u.capacity) return false;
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
        workers=cutters=productive=0;
        fill(begin(nearby),end(nearby),0);
        claimed.assign(n,0); exists.assign(n,0); rival.assign(n,-1);
        for (auto &a:trees) {
            exists[a.pos]=1;
            if (a.kind==2 && wet[a.pos] && d[home][a.pos]<=2) ++productive;
            if (d[home][a.pos]<=5) ++nearby[a.kind];
        }
        for (int i=0;i<int(units.size());++i) {
            auto &u=units[i];
            if (u.owner) { rival[u.pos]=i; continue; }
            ++workers; cutters+=u.chop>0;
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
    }
    // Project individual cut/return cycles and fruit replenishment over a bounded horizon.
    double rollout(Skills s,int horizon) const {
        auto [m,c,f,a]=s;
        int time=0,score=0;
        vector<int> ready(trees.size());
        for (int i=0;i<int(trees.size());++i) {
            auto &t=trees[i];
            ready[i]=t.fruits?0:t.cooldown+(4-t.size)*rate(t.pos,t.kind);
        }
        for (int cycle=0;cycle<10 && time<horizon;++cycle) {
            double best=0;
            int idx=-1,dt=0,gain=0,delay=0;
            for (int i=0;i<int(trees.size());++i) {
                auto &t=trees[i];
                int trip=steps(max(0,d[home][t.pos]-1),m);
                if (trip>12 || ready[i]==INF) continue;
                auto offer=[&](int cost,int points,int next) {
                    double value=double(points)/cost;
                    if (time+cost<=horizon && value>best) {
                        best=value; idx=i; gain=points; dt=cost; delay=next;
                    }
                };
                if (a && policy.lumber) offer(2*trip+2+steps(t.health,a),4*min(c,t.size),INF);
                if (f) offer(2*trip+2+max(0,ready[i]-time-trip),min({c,f,max(1,t.fruits)}),
                             rate(t.pos,t.kind)*f);
            }
            if (idx<0) break;
            time+=dt; score+=gain;
            ready[idx]=delay==INF?INF:time+delay;
        }
        return score;
    }
    // Fruit spent on training comes directly out of the score. Suppress
    // expansion on depleted boards even when nominal turns remain.
    Skills train(const Stock &stock) const {
        if (turn>182 || workers>=6 || !workers) return {};
        int horizon=min(88,300-turn);
        if (policy.economy && turn>30 && int(trees.size())<=workers) return {};
        double best=0;
        Skills result{};
        for (int m=1;m<=2;++m) for (int c=1;c<=4;++c)
        for (int f=0;f<=2;++f) for (int a=0;a<=3;++a) {
            if (!policy.economy && (a || c>2)) continue;
            if ((!a && !f) || f>c || (!f && (!policy.lumber || c<2))) continue;
            if (stock[0]<workers+m*m || stock[1]<workers+c*c ||
                stock[2]<workers+f*f || stock[4]<workers+a*a) continue;
            int cost=workers*3+m*m+c*c+f*f;
            double power=m*.13+min(f,c)*.23+c*.16+a*.09;
            if (a && policy.lumber) power+=.21*min(a,c);
            double value=policy.economy?power:(.4*m+.55*c+f+.05*a-.1*cost);
            if (policy.economy) {
                double jobs=min(1.,(trees.size()+1.)/(workers*1.6));
                value=power*jobs*horizon/(1.6+.57*workers)-cost*.85;
                if (policy.economy==2)
                    value=value*.18+.82*(rollout({m,c,f,a},horizon)*jobs-cost);
            }
            if (value>best) { best=value; result={m,c,f,a}; }
        }
        return result;
    }
    // A close wet apple can support a two-turn harvest/drop loop. Give
    // larger cutters time to use maturing bananas before adding more.
    bool assign(const Troll &u) {
        if (!policy.orchard || u.load() || !u.room() || turn>271 || d[home][u.pos]>1) return false;
        int k=-1;
        if (policy.grove && (turn<90 || (policy.renew && productive && turn<270)) && bank[2]>(workers==1?3:0) && nearby[2]<3) {
            int site=-1;
            for (int q:grass) if (wet[q] && d[home][q]<=2 && !exists[q] && !claimed[q] &&
                    (d[home][q]>1 || exits.size()>=2) && d[u.pos][q]<INF) {
                if (site<0 || d[u.pos][q]<d[u.pos][site] ||
                    (d[u.pos][q]==d[u.pos][site] && q%width<site%width)) site=q;
            }
            if (site>=0) {
                plans[u.id]={site,2,turn+10};
                ++nearby[2]; ++claimed[site];
                return true;
            }
        }
        if (policy.paired && productive>=2 && u.harvest>=2 && turn>4) return false;
        if (turn<65 && bank[2]>workers+2 && !nearby[2]) k=2;
        if (policy.lumber && bank[3] && nearby[3]<min(8,2+cutters*2)) k=3;
        if (policy.sustain && k==3 && nearby[3]>=3 && u.capacity>1) return false;
        if (k<0 && turn<85) for (int i:{2,1,0}) {
            if (bank[i]>workers+2 && nearby[i]<2) { k=i; break; }
        }
        if (policy.species && k>=0) {
            int alt=policy.species-1;
            if (bank[alt]>workers+2 && nearby[alt]<4) k=alt;
        }
        if (k<0) return false;
        int goal=-1;
        double best=INF;
        for (int p:grass) {
            if (d[home][p]>5 || exists[p] || claimed[p] || d[u.pos][p]>=INF) continue;
            if (k!=3 && d[home][p]<=1) continue;
            double v=d[home][p]+.65*d[u.pos][p];
            if (policy.wet && wet[p]) v-=k==3?1.5:6;
            if (policy.spacing) {
                for (int q:edges[p]) if (exists[q] || claimed[q]) v+=.45;
                if (d[home][p]==1 && exits.size()<3) v+=3;
            }
            if (goal<0 || v<best || (v==best && p%width<goal%width)) { best=v; goal=p; }
        }
        if (goal<0) return false;
        plans[u.id]={goal,k,turn+10};
        ++nearby[k]; ++claimed[goal];
        return true;
    }
    Job decide(const Troll &u) {
        int p=u.pos,back=exitFor(p),remaining=301-turn;
        string id=" "+to_string(u.id);
        auto action=[&](string a){return Job{-1,a+id};};
        bool base=d[home][p]<=1;
        if (plans.count(u.id)) {
            auto [q,k,end]=plans.at(u.id);
            if (u.cargo[k]) {
                if (p!=q) return {q,""};
                plans.erase(u.id);
                return {-1,"PLANT"+id+" "+names[k]};
            }
            if (!base) return {back,"",true};
            if (bank[k]) { --bank[k]; return {-1,"PICK"+id+" "+names[k]}; }
            plans.erase(u.id);
        }
        for (auto &t:trees) if (t.pos==p && t.fruits && u.room() && u.harvest &&
             (!u.load() || (u.harvest>=2 && remaining>steps(d[p][back],u.speed)+1))) {
            if (u.load() || (base && t.kind!=3) || !policy.lumber || !u.chop || u.capacity<2 ||
                (t.kind==3 && bank[3]<2) || (policy.contest && rival[p]>=0 && t.fruits==1))
                { ++claimed[p]; return action("HARVEST"); }
        }
        if (u.load()) {
            if (base && p!=home) { ++claimed[p]; return action("DROP"); }
            return {back,"",true};
        }
        if (assign(u)) {
            int k=plans.at(u.id).seed;
            if (p==home && workers==1 && turn==1) return {exitFor(plans.at(u.id).cell),""};
            --bank[k]; return {-1,"PICK"+id+" "+names[k]};
        }
        int goal=-1;
        string op;
        double best=0;
        auto offer=[&](int q,string what,double value) {
            if (claimed[q]) return;
            if (value>best) { best=value; goal=q; op=what; }
        };
        if (u.room() && u.chop && policy.iron && workers<4 && turn<(policy.iron==1?100:155)
            && (policy.iron==1 || turn>55) && bank[4]<workers+4 && bank[1]>=workers+3) {
            for (int q:grass) if (ore[q] && d[p][q]<INF)
                offer(q,"MINE",7.*min(u.room(),u.chop)/(2+steps(d[p][q],u.speed)+steps(d[home][q]-1,u.speed)));
        }
        for (auto &t:trees) {
            int q=t.pos;
            if (!u.room() || d[p][q]>=INF || d[home][q]>=INF) continue;
            if (policy.detour && q!=p && stalls[u.id]>=2 &&
                any_of(units.begin(),units.end(),[&](const Troll &v){return !v.owner && v.pos==q;}))
                continue;
            int out=steps(d[p][q],u.speed), in=steps(d[home][q]-1,u.speed);
            int trip=out+in+1;
            int cd=rate(q,t.kind);
            int ripe=max(1,t.cooldown)+(4-t.size)*cd;
            bool shared=rival[q]>=0;
            int wait=t.fruits?0:max(0,ripe-out);
            if (u.harvest && trip+1+wait<=remaining && wait<=4) {
                int amount=min({u.room(),u.harvest,max(1,t.fruits+max(0,out-ripe+cd)/cd)});
                double value=double(amount)/(trip+wait+1);
                if (t.kind==3 && bank[3]<2 && policy.lumber) value*=2.6;
                if (policy.sustain && wet[q] && t.kind==2 && d[home][q]<=3) value*=1.8;
                if (policy.grove && wet[q] && t.kind==2 && d[home][q]<=2 && u.harvest>=2)
                    value*=(policy.paired && productive>=2?5:policy.focus);
                if (turn<100 && t.kind<3 && bank[t.kind]<workers+4) value*=1.6;
                if (policy.contest && shared) value*=out==0?2.:.45;
                if (policy.denial && d[enemy][q]+2<d[home][q]) value*=1.3;
                offer(q,wait?"WAIT":"HARVEST",value);
            }
            bool liquidation=policy.liquidate && remaining<42;
            if (u.chop && (policy.lumber || liquidation)) {
                int power=u.chop;
                if (shared && policy.contest && !out) power+=units[rival[q]].chop;
                int hits=steps(t.health,power);
                if (trip+hits>remaining) continue;
                int size=min(4,t.size+max(0,out+hits-1-t.cooldown+cd)/cd);
                double value=4.*min(u.room(),size)/(trip+hits);
                if (policy.sustain && !liquidation && t.kind==3) {
                    if (size<min(u.room(),3)) value*=.18;
                    if (u.capacity==1 && cutters>1 && size>1) value*=.32;
                    if (nearby[3]<=2 && bank[3]<2 && d[home][q]<=4) value*=.08;
                }
                if (!liquidation && wet[q] && t.kind!=3 && d[home][q]<=4) value*=.22;
                if (!liquidation && t.kind==3 && nearby[3]<=1 && !bank[3]) value*=.12;
                if (policy.contest && shared && !out && t.health<=power && size%2) value*=1.7;
                if (policy.denial && d[enemy][q]<d[home][q]) value*=1.4;
                if (liquidation) value*=1.7;
                if (policy.paired && productive>=2 && t.kind==2 && wet[q] && d[home][q]<=2) continue;
                offer(q,"CHOP",value);
            }
        }
        if (goal<0) return {cell(width/2,height/2),""};
        ++claimed[goal];
        if (goal!=p) return {goal,""};
        if (op=="WAIT") return {-1,"WAIT"};
        return action(op);
    }
    // Minimum-cost one-turn assignment permits cycles, swaps and following a
    // departing worker. A worker can always keep its own cell, including home.
    void matchLandings(vector<Job> &jobs,const vector<int> &order,vector<int> used) {
        int count=order.size();
        for (int i:order) used[units[i].pos]=0;
        vector<vector<int>> cost(count+1,vector<int>(n+1,1000000));
        for (int j=1;j<=count;++j) {
            int i=order[j-1];
            auto &u=units[i];
            auto &job=jobs[i];
            int p=u.pos,g=job.goal;
            // A stationary harvester can monopolize a choke point indefinitely.
            // Recompute a walker's route around stationary teammates after two waits.
            vector<int> alternate;
            if (policy.detour && u.speed==1 && stalls[u.id]>=2) {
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
            auto remaining=[&](int q) {
                if (!alternate.empty()) return alternate[q];
                if (job.returning) return max(0,d[home][q]-1);
                return d[q][g];
            };
            for (int q=0;q<n;++q) if (!used[q] && d[p][q]<=u.speed) {
                int delta=remaining(q)-remaining(p);
                int weight=10+min(15,stalls[u.id]*3)+8*job.returning;
                cost[j][q+1]=delta*weight+(q==p?4:0)-(remaining(q)==0?6:0);
            }
        }
        vector<int> row(count+1),col(n+1),who(n+1),parent(n+1);
        for (int j=1;j<=count;++j) {
            vector<int> slack(n+1,2000000),seen(n+1);
            who[0]=j;
            int k=0;
            do {
                seen[k]=1;
                int a=who[k],best=2000000,next=0;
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
    // Prioritize loaded trips, reserve the actual landing (not the distant goal).
    // Mode 2 also reserves the next layer of the time-expanded graph.
    void route(vector<Job> &jobs) {
        vector<int> order,used(n),next(n);
        for (int i=0;i<int(units.size());++i) if (!units[i].owner) {
            used[units[i].pos]=1;
            if (jobs[i].goal>=0) order.push_back(i);
            else next[units[i].pos]=1;
        }
        if (workers>1 && policy.route==3) {
            matchLandings(jobs,order,used);
            return;
        }
        auto priority=[&](int i) {
            auto &u=units[i];
            return 3*int(jobs[i].returning)+min(6,stalls[u.id])+(u.pos==home);
        };
        stable_sort(order.begin(),order.end(),[&](int i,int j){return priority(i)>priority(j);});
        for (int i:order) {
            auto &u=units[i];
            int p=u.pos,g=jobs[i].goal,landing=g;
            previous[u.id]=p;
            used[p]=0;
            if (workers>1 && (policy.route || stalls[u.id])) {
                auto cost=[&](int q) {
                    if (jobs[i].returning) return max(0,d[home][q]-1);
                    return d[q][g];
                };
                int best=INF*20,second=p;
                landing=p;
                for (int q:grass) {
                    if (used[q] || d[p][q]>u.speed) continue;
                    int rank=cost(q)*4+(q==p && p!=g?3:0);
                    int future=q;
                    if (policy.route==2) {
                        int extra=INF+1;
                        for (int r:grass) if (!next[r] && d[q][r]<=u.speed && cost(r)<extra) {
                            extra=cost(r); future=r;
                        }
                        rank+=extra*3;
                    }
                    if (rank<best) { best=rank; landing=q; second=future; }
                }
                next[second]=1;
            }
            used[landing]=1;
            jobs[i].action=landing==p?"WAIT":"MOVE "+to_string(u.id)+" "+
                to_string(landing%width)+" "+to_string(landing/width);
        }
    }
    string orders() {
        prepare();
        if (exits.empty() || !workers || workers>32 || turn>300) return "WAIT";
        vector<Job> jobs(units.size());
        for (int i=0;i<int(units.size());++i) if (!units[i].owner) jobs[i]=decide(units[i]);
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
