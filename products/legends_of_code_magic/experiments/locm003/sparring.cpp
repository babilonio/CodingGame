// Deliberately independent of LOCM-003. Reuse 002's parser, rules and attack
// rollout. Each policy drafts its own deck and scores its own action tree.
#define LOCM_SPARRING
#include "../locm002/candidate.cpp"

enum Style { Tempo, Fortress, Artifacts };
struct Player {
    Style style;
    int cheap=0, items=0, expensive=0;
    int draftScore(Card c,int n) const {
        // Marginal card strengths from greedy calibration self-play.
        static constexpr int prior[] = {0,
              5, -7,  9, -4,  4,  1, 33, 11,  6,-16,
              6, -1, -1,-16,  4,-12,  6, 20, 13,-14,
              8, -5, 12,-13,  3,  4, -1,  8, 12,  3,
             -9, 11, 12, -3,-13, -6, 21,  5,  0, -5,
            -10,-19,-10, 28, -7, -7,  0, 39, 27, 12,
             34, 20, 10, 17,-33, -8,-24, -5,  8,-14,
              6,  7,-19,  9, 30, 18, 23, 40, 21,  6,
            -12,  0, -1, -4, 10,-10,  3,-21,  4, 28,
             -6, 17,  7,  4, -3,-15, -4, -4,-19, -9,
              1,-25,  4, -4, 11, 12,  1, -4, 13,-11,
             -7,-15, 11,  0,  6, 10,-25,-20,  9,-45,
             15, -1,-33, 14, 19, 20,-13, -8,  2,  1,
              3,  3,-10,-22,-10,-11,-14, -2, -5,-17,
            -15,-11,  2,  2, -1, -5, -4,-11,  7,-32,
             15,  6,-25, 18,  1, -6, 19, 15, -3, 10,
             26,  2,-36,-14,  2,-33,  7,  8, -9,-39,
        };
        int v=prior[n];
        if(!c.type) {
            v+=c.cost<=2 && c.a && cheap<8 ? 8:0;
            v-=c.cost>=6 ? max(0,expensive-4)*5:0;
        } else v-=max(0,items-4)*6;
        if(style==Tempo)
            return v+4*c.a-4*c.cost-6*c.foe+14*c.has(C)+6*c.has(B)
                   +7*c.has(W)+5*c.draw-4*(c.type!=0);
        if(style==Fortress)
            return v+(!c.type ? 2*c.d+11*c.has(G)+6*c.has(L)+5*c.has(W)+6*c.has(D)
                            : 12*(c.type==2))+6*c.draw;
        return v+6*c.draw+6*c.has(W)+4*c.has(C)
               +(c.type && items<8 ? 14+6*(c.type==2)+2*abs(c.a):0);
    }
    int pick(const Frame& f,const int* numbers) {
        int i=0;
        for(int j=1;j<3;j++)
            if(draftScore(f.hand[j],numbers[j])>draftScore(f.hand[i],numbers[i])) i=j;
        Card c=f.hand[i];
        cheap+=!c.type && c.cost<=2;
        expensive+=c.cost>=6;
        items+=c.type!=0;
        return i;
    }
    int score(const State& s) const {
        Material a(s.us), b(s.them);
        int h=fatigue(s.enemy), own=s.me.hp;
        if(!h) return 100000;
        int cards=__builtin_popcount(s.mask);
        int v=a.value-b.value-5*b.power-(b.power-a.guard>=own?1000:0);
        if(style==Tempo)
            return v+7*a.power+4*own-12*h+18*cards+36*s.me.draw-18*s.enemy.draw
                   +90*(a.power-b.guard>=h);
        if(style==Fortress)
            return v+4*a.guard+4*own-2*h+31*cards+74*s.me.draw-86*s.enemy.draw
                   -12*max(0,12-own);
        return v+6*(own-h)+30*cards+64*s.me.draw-56*s.enemy.draw
               +50*(a.power-b.guard>=h)-9*max(0,12-own);
    }
    string battle(const Frame& f) const {
        Node root{};
        root.s=f.s;
        root.s.me.draw=1;
        vector<Node> beam{root}, next;
        array<uint64_t,4096> seen{};
        Path answer{};
        int best=-1000000, budget=8500;
        for(int depth=0;depth<=22 && !beam.empty();++depth) {
            next.clear();
            int i=0;
            for(const Node& parent:beam) {
                const State& s=parent.s;
                if(++i<=6) {
                    int value=score(s);
                    if(style==Fortress) value-=counter(s,false);
                    if(style==Artifacts) value-=max(counter(s,false),counter(s,true))*2/3;
                    if(value>best) best=value,answer=parent.path;
                }
                moves(s,f,[&](Move m){
                    if(--budget<0) return;
                    State t=s;
                    auto order=play(t,f,m);
                    if(t.enemy.hp<=0) {
                        answer=parent.path;
                        answer.orders[answer.n++]=order;
                        best=1000000;
                        budget=0;
                        return;
                    }
                    if(t.me.hp<=0) return;
                    auto k=key(t);
                    auto& slot=seen[k%seen.size()];
                    if(slot==k) return;
                    slot=k;
                    auto& child=next.emplace_back(parent);
                    child.s=t;
                    child.path.orders[child.path.n++]=order;
                    child.score=score(t);
                    child.hash=k;
                });
                if(best==1000000) return answer.str();
            }
            size_t keep=min<size_t>(style==Tempo?24:40,next.size());
            partial_sort(next.begin(),next.begin()+keep,next.end(),[](const Node& a,const Node& b){
                return a.score!=b.score?a.score>b.score:a.hash>b.hash;
            });
            next.resize(keep);
            beam.swap(next);
        }
        return answer.str();
    }
};

int main(int argc,char** argv) {
    if(argc!=2) return 1;
    Player player{Style(stoi(argv[1]))};
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    for(int t=0;t<30;t++) {
        Frame f;
        int numbers[3]{}, unused;
        for(int j=0;j<13;j++) if(!(cin>>unused)) return 0;
        for(int j=0;j<3;j++) {
            Card& c=f.hand[j];
            string keys;
            cin>>numbers[j]>>c.id>>unused>>c.type>>c.cost>>c.a>>c.d>>keys>>c.own>>c.foe>>c.draw;
            for(int k=0;k<6;k++) if(keys[k]!='-') c.k |= 1<<k;
        }
        cout<<"PICK "<<player.pick(f,numbers)<<'\n'<<flush;
    }
    for(;;) {
        Frame f;
        if(!f.read()) break;
        cout<<(f.s.me.hp<=0?"PASS":player.battle(f))<<'\n'<<flush;
    }
}
