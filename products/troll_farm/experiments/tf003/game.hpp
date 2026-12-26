#pragma once
#include "board.hpp"

namespace sim {
enum Op { MOVE, HARVEST, PLANT, CHOP, PICK, TRAIN, DROP, MINE };
struct Order {
    int side, id=-1, arg=-1;
    Skills skills{};
};
struct Stats {
    int blocked=0, idle=0, failed=0, drops=0, first=0, last=0, planted=0, mined=0;
    int fruit[4]{}, denied=0, shared=0, longest=0;
    map<int,int> streak;
};
struct Game : Board {
    using Board::Board;
    int turn=0, grace=0;
    Stats stats[2];
    bool trace=false, dead[2]{};
    vector<string> events;
    vector<vector<Order>> tasks{8};
    map<pair<int,int>,vector<string>> errors;

    int score(int side) const { return dead[side]?-2:points(bank[side]); }
    string coord(int p) const { return "("+to_string(p%w)+", "+to_string(p/w)+")"; }
    void report(int side,string text) { events.push_back("$"+to_string(side)+": "+text); }
    void fail(int side,int code,string text) {
        ++stats[side].failed;
        if (trace) errors[{side,code}].push_back(text);
    }
    Bag costs(int side,Skills s) const {
        int base=count_if(units.begin(),units.end(),[&](auto &u){return u.side==side;});
        Bag b{};
        for (int i=0;i<4;++i) b[i+(i==3)]=base+s[i]*s[i];
        return b;
    }
    bool afford(int side,Skills s) {
        auto b=costs(side,s);
        for (int i=0;i<6;++i) if (b[i]>bank[side][i]) {
            string msg="can't afford unit training, costs: ";
            for (int k:{0,1,2,4}) msg+=(k?", ":"")+to_string(b[k])+" "+item[k];
            fail(side,15,msg);
            return false;
        }
        return true;
    }
    void parse(int side,const string &line) {
        static const string ops[]={"MOVE","HARVEST","PLANT","CHOP","PICK","TRAIN","DROP","MINE"};
        vector<bool> seen(units.size());
        istringstream input(line);
        string part;
        while (getline(input,part,';')) {
            for (char &c:part) c=toupper((unsigned char)c);
            istringstream in(part);
            string op,name,extra;
            if (!(in>>op) || part.rfind("MSG ",0)==0) continue;
            if (op=="WAIT" && !(in>>extra)) continue;
            int k=find(begin(ops),end(ops),op)-ops;
            Order a{side};
            auto unknown=[&](){ dead[side]=true; fail(side,1,"Unknown command: "+part); };
            if (k==TRAIN) {
                auto &[m,c,hp,ch]=a.skills;
                if (!(in>>m>>c>>hp>>ch) || min({m,c,hp,ch})<0 || in>>extra) unknown();
                else if (m<1 || m>n) fail(side,14,"invalid movement speed: "+to_string(m));
                else if (c>1000) fail(side,14,"invalid carry capacity: "+to_string(c));
                else if (hp>3) fail(side,14,"invalid harvest power: "+to_string(hp));
                else if (ch>20) fail(side,14,"invalid chop power: "+to_string(ch));
                else if (afford(side,a.skills)) tasks[k].push_back(a);
                continue;
            }
            int x=0,y=0;
            if (k==8 || !(in>>a.id) || a.id<0 || (k==MOVE && !(in>>x>>y)) ||
                ((k==PICK || k==PLANT) && !(in>>name)) || in>>extra) {
                unknown(); continue;
            }
            int id=a.id;
            string num=to_string(id), t="troll "+num;
            if (id>=int(units.size())) { fail(side,2,"Troll "+num+" does not exist"); continue; }
            auto &u=units[id];
            int p=u.p;
            bool dup=seen[id], ok=true;
            seen[id]=true;
            auto error=[&](int code,string msg){ if (ok) fail(side,code,msg); ok=false; };
            if (u.side!=side) error(3,"You don't own "+t);
            if (k==MOVE) {
                if (x<0 || x>=w || y<0 || y>=h)
                    error(5,"("+to_string(x)+", "+to_string(y)+") is outside of the board");
                else a.arg=nextCell(p,xy(x,y),u.s[0]); // even discarded duplicates draw
            }
            if ((k==HARVEST || k==CHOP) && !tree[p].hp) error(7,t+" is not at a plant");
            if (k==HARVEST && !tree[p].fruit) error(8,t+" has no fruits to harvest");
            if (k==MINE && !near(p,'+')) error(16,t+" is not next to iron");
            if ((k==PICK || k==HARVEST || k==MINE) && !u.room()) error(12,t+" has no capacity");
            if (k==HARVEST && !u.s[2]) error(20,t+" has no harvest power");
            if ((k==MINE || k==CHOP) && !u.s[3]) error(19,t+" has no chopping power");
            if (k==PICK || k==PLANT) {
                int i=find(begin(item),end(item),name)-item;
                if (i==6) {
                    auto r=from_chars(name.data(),name.data()+name.size(),i);
                    if (r.ec!=errc() || r.ptr!=name.data()+name.size() || i<0) { unknown(); continue; }
                }
                a.arg=i;
                if (i>=4) error(6,(k==PICK?name:to_string(i))+" is not a plant");
                else if (k==PICK && !bank[side][i]) error(13,item[i]+" is out of stock");
                else if (k==PLANT) {
                    if (terrain[p]!='.') error(17,t+" is not on grass. How did you even get there?");
                    if (tree[p].hp) error(9,t+" can't plant on top of existing plant");
                    if (!u.bag[i]) error(10,t+" has no "+item[i]+" seed to plant");
                }
            }
            if (k==DROP && !total(u.bag)) error(10,t+" has nothing to drop");
            if ((k==PICK || k==DROP) && taxi(p,home[side])>1) error(11,t+" isn't next to shack");
            if (dup) error(18,"Troll "+num+" already used");
            if (ok) tasks[k].push_back(a);
        }
    }

    void move(int side) {
        vector<int> dest(units.size()), pending, occ(n,-1);
        for (int id=0;id<int(units.size());++id) {
            auto &u=units[id];
            dest[id]=u.p;
            if (u.side==side) occ[u.p]=id;
        }
        for (auto a:tasks[MOVE]) if (a.side==side) dest[a.id]=a.arg;
        for (int i=0;i<int(units.size());++i) if (dest[i]!=units[i].p) pending.push_back(i);
        bool resolve=false;
        while (!pending.empty()) {
            int freq[242]{};
            for (int i:pending) ++freq[dest[i]];
            bool moved=false;
            for (int j=int(pending.size())-1;j>=0;--j) {
                int i=pending[j], p=dest[i];
                if (occ[p]>=0 || (!resolve && freq[p]>1)) continue;
                occ[units[i].p]=-1;
                occ[p]=i;
                units[i].p=p;
                pending.erase(pending.begin()+j);
                resolve=false; moved=true;
            }
            if (moved) continue;
            for (int start:pending) {
                vector<int> path;
                int i=start;
                do {
                    path.push_back(i);
                    i=occ[dest[i]];
                } while (i>=0 && i!=start && path.size()<=pending.size());
                if (i!=start) continue;
                for (int j:path) {
                    units[j].p=dest[j];
                    occ[dest[j]]=j;
                    pending.erase(find(pending.begin(),pending.end(),j));
                }
                moved=true;
                break;
            }
            if (!moved && resolve) break;
            if (!moved) resolve=true;
        }
        auto &st=stats[side];
        map<int,int> streak;
        for (auto a:tasks[MOVE]) if (a.side==side) {
            if (units[a.id].p!=a.arg) {
                ++st.blocked;
                st.longest=max(st.longest,streak[a.id]=1+st.streak[a.id]);
                fail(side,21,"troll "+to_string(a.id)+" can't move to "+coord(a.arg)+", target blocked");
            } else if (trace) report(side,"troll "+to_string(a.id)+" moved to "+coord(a.arg));
        }
        st.streak=std::move(streak);
    }
    void gather(int op) {
        map<int,vector<Order>> groups;
        for (auto a:tasks[op]) groups[units[a.id].p].push_back(a);
        bool conflict=false;
        for (auto &[p,group]:groups) {
            auto &t=tree[p];
            auto first=group.front();
            if (op==PLANT) {
                if (first.arg!=group.back().arg) {
                    // PlantTask reports only the first error on the owning task.
                    auto a=tasks[op][0];
                    if (!conflict) fail(a.side,22,"troll "+to_string(first.id)+" can't plant "+
                                        item[a.arg]+", contradicting opponent planting");
                    conflict=true;
                    continue;
                }
                plant(p,first.arg);
                for (auto a:group) {
                    --units[a.id].bag[a.arg];
                    ++stats[a.side].planted;
                    if (trace) report(a.side,"troll "+to_string(a.id)+" planted a "+item[a.arg]);
                }
                continue;
            }
            bool chop=op==CHOP;
            if (chop) for (auto a:group) t.hp=max(0,t.hp-units[a.id].s[3]);
            int left=chop?(t.hp?0:t.size):t.fruit, kind=chop?5:t.k;
            int gain[2]{};
            for (int i=1;i<=(chop?t.size:3) && left>0;++i) for (auto a:group) {
                auto &u=units[a.id];
                if (u.room() && (chop || i<=u.s[2])) {
                    ++u.bag[kind]; ++gain[a.side]; --left;
                }
            }
            if (!chop) t.fruit=max(0,left);
            for (auto a:group) {
                int amount=gain[a.side];
                auto &st=stats[a.side];
                if (group.size()>1) st.shared+=amount;
                if (!chop) st.fruit[kind]+=amount;
                if (chop && !t.hp && d[home[1-a.side]][p]<d[home[a.side]][p])
                    st.denied+=t.fruit;
                if (trace) {
                    string msg="troll "+to_string(a.id);
                    if (chop) msg+=amount?" collected "+to_string(amount)+" WOOD":" damaged a tree";
                    else msg+=" harvested "+to_string(amount)+" "+item[kind]+(amount>1?"s":"");
                    report(a.side,msg);
                }
            }
        }
    }
    void apply(Order a,int op) {
        int s=a.side;
        auto &b=bank[s];
        if (op==TRAIN) {
            if (!afford(s,a.skills)) return;
            for (auto &u:units) if (u.p==home[s]) {
                fail(s,21,"can't train unit, cell blocked"); return;
            }
            auto cost=costs(s,a.skills);
            for (int i=0;i<6;++i) b[i]-=cost[i];
            units.push_back({s,home[s],a.skills});
            if (trace) report(s,"trained a troll");
            return;
        }
        auto &u=units[a.id];
        auto &st=stats[s];
        string t="troll "+to_string(a.id);
        if (op==PICK) {
            if (!b[a.arg]) { fail(s,15,t+" can't pick "+item[a.arg]+", out of stock"); return; }
            --b[a.arg]; ++u.bag[a.arg];
            if (trace) report(s,t+" picked 1 "+item[a.arg]);
        } else if (op==DROP) {
            int count=total(u.bag);
            for (int i=0;i<6;++i) b[i]+=exchange(u.bag[i],0);
            ++st.drops; st.last=turn;
            if (!st.first) st.first=turn;
            if (trace) report(s,t+" dropped "+to_string(count)+(count>1?" items":" item")+" to the shack");
        } else {
            int count=min(u.room(),u.s[3]);
            u.bag[4]+=count; st.mined+=count;
            if (trace) report(s,t+" collected "+to_string(count)+" IRON");
        }
    }
    bool stalled() {
        if (!plants.empty()) {
            grace=0;
            for (auto &u:units) if (tree[u.p].hp)
                grace=max(grace,d[home[u.side]][u.p]/u.s[0]+6);
            return false;
        }
        if (--grace<=0) return true;
        bool stuck[]={true,true};
        for (auto &u:units) if (total(u.bag)>u.bag[4]) stuck[u.side]=false;
        for (int s:{0,1}) for (int i=0;i<4;++i) if (bank[s][i]) stuck[s]=false;
        return (stuck[0] && stuck[1]) || (stuck[0] && score(0)<score(1)) ||
               (stuck[1] && score(1)<score(0));
    }
    bool tick(const array<string,2> &commands) {
        ++turn;
        events.clear(); errors.clear();
        for (auto &v:tasks) v.clear();
        for (auto &u:units) ++stats[u.side].idle;
        for (int s:{0,1}) parse(s,commands[s]);
        for (int k=0;k<8;++k) if (k!=TRAIN) for (auto a:tasks[k])
            if (k!=MOVE || units[a.id].p!=a.arg) --stats[a.side].idle;
        for (int s:{0,1}) move(s);
        for (int k:{HARVEST,PLANT,CHOP}) gather(k);
        for (int k:{PICK,TRAIN,DROP,MINE}) for (auto a:tasks[k]) apply(a,k);
        plants.erase(remove_if(plants.begin(),plants.end(),[&](int p){return !tree[p].hp;}),plants.end());
        for (int p:plants) tree[p].grow(near(p,'~'));
        updateBird();
        for (auto &[key,v]:errors) {
            if (v.size()>3) v={v[0],v[1],to_string(v.size()-2)+" more errors of that type"};
            for (auto &msg:v) report(key.first,"[failed] "+msg);
        }
        return stalled() || turn==300 || dead[0] || dead[1];
    }
};
}
