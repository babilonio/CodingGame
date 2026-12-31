// Offline calibration only. This fast rollout omits protocol I/O and is
// never used to score development games. Read 1024 shared layouts on stdin.
#define LOCM_SPARRING
#include "../locm002/candidate.cpp"
#include <random>
#include <fstream>
#include <cstdio>

struct Layout { int offers[30][3], order[2][30]; };
Layout layouts[1024];
Card cards[161];
double weight[3][161]{};
bool lookahead;

int evaluate(const State& s,int aggression) {
    if(s.enemy.hp<=0) return 100000;
    if(s.me.hp<=0) return -100000;
    Material a(s.us),b(s.them);
    int hand=__builtin_popcount(s.mask);
    int resources=lookahead ? 70*s.me.draw-75*s.enemy.draw+39*hand
                            : 36*s.me.draw-29*s.enemy.draw+24*hand;
    return a.value-b.value-4*b.power+(aggression+4)*(s.me.hp-s.enemy.hp)
           -8*min(s.enemy.hp,10)+4*min(s.me.hp,10)+resources
           +40*(a.power-b.guard>=s.enemy.hp)-(b.power-a.guard>=s.me.hp?700:0);
}

struct Player {
    Hero h{30,0,30,25,1};
    Board board{};
    Card deck[30]{},hand[8]{};
    int n=0, coin=0, aggression=0;
    void draw(int num) {
        while(num-->0) {
            if(!h.deck) { h.hp=h.rune; h.rune=max(h.rune-5,0); }
            else if(n<8) hand[n++]=deck[30-h.deck--];
        }
    }
    void act(Player& other,int turn) {
        draw(h.draw);
        h.draw=1;
        h.mana=min(turn,12)+coin;
        for(int i=0;i<board.n;++i) {
            board.u[i].ready=true;
            board.u[i].spent=false;
        }
        Frame f;
        copy_n(hand,n,f.hand);
        f.count=n;
        State s{h,other.h,board,other.board,(1<<n)-1};
        while(s.me.hp>0 && s.enemy.hp>0) {
            int best=evaluate(s,aggression);
            Move choice{};
            bool found=false;
            moves(s,f,[&](Move m){
                State t=s;
                play(t,f,m);
                int v=evaluate(t,aggression);
                if(lookahead && t.me.hp>0 && t.enemy.hp>0) {
                    int u=v;
                    moves(t,f,[&](Move q){
                        State r=t;
                        play(r,f,q);
                        u=max(u,evaluate(r,aggression));
                    });
                    v+=(u-v)*3/4;
                }
                if(v>best) { best=v; choice=m; found=true; }
            });
            if(!found) break;
            play(s,f,choice);
        }
        h=s.me;
        board=s.us;
        other.h=s.enemy;
        other.board=s.them;
        if(!h.mana) coin=0;
        n=0;
        for(int i=0;i<f.count;++i) if(s.mask>>i&1) hand[n++]=f.hand[i];
    }
};

// Fixed draw windows avoid making a feature depend on game duration.
struct Sample { int x[2][16],y; };
Sample simulate(int index,int epoch) {
    mt19937 rng(index+epoch*1000000);
    const auto& layout=layouts[index%1024];
    Sample z{};
    Player p[2];
    for(int i=0;i<2;++i) {
        auto& r=p[i];
        Draft d;
        int picks[30];
        r.aggression=rng()%(lookahead?5:9);
        for(int t=0;t<30;t++) {
            int pick=0;
            double best=-1e9;
            for(int a:layout.offers[t]) {
                Card c=cards[a];
                double score=d.rate(c,t);
                if(epoch>0) {
                    double mean=(weight[0][a]+weight[1][a]+weight[2][a])/3;
                    score=score*0.25+mean*23-((c.type&&t-d.types[0]>=6)?4:0);
                }
                score+=double(rng()%1000)*0.001*(epoch?(lookahead?14:16):21);
                if(score>best) { best=score; pick=a; }
            }
            Card c=cards[pick];
            ++d.types[c.type];
            d.draws+=c.draw;
            if(!c.type) {
                ++d.curve[min(5,c.cost)];
                d.low+=c.cost<=2;
                d.guards+=c.has(G);
                d.carriers+=c.has(W|D|C);
            }
            picks[t]=pick;
        }
        for(int j=0;j<30;++j) {
            int a=picks[layout.order[i][j]];
            r.deck[j]=cards[a];
            r.deck[j].id=2*j+i+1;
            if(j<16) z.x[i][j]=a;
        }
        r.coin=i;
        r.draw(4+i);
    }
    for(int t=0;t<100 && p[0].h.hp>0 && p[1].h.hp>0;t++)
        p[t%2].act(p[1-t%2],1+t/2);
    z.y=p[1].h.hp<=0;
    return z;
}

// Regularized logistic regression on seat-zero minus seat-one card counts.
void fit(const vector<Sample>& samples) {
    double bias=0;
    for(int step=0;step<40;step++) {
        double grad[3][161]{},g=0;
        for(auto& z:samples) {
            double y=bias;
            for(int j=0;j<16;++j) {
                auto w=weight[j<6?0:j<11?1:2];
                y+=w[z.x[0][j]]-w[z.x[1][j]];
            }
            double err=z.y-1/(1+exp(-y));
            g+=err;
            for(int j=0;j<16;++j) {
                auto w=grad[j<6?0:j<11?1:2];
                w[z.x[0][j]]+=err;
                w[z.x[1][j]]-=err;
            }
        }
        for(int i=0;i<3;i++) for(int a=1;a<=160;a++)
            weight[i][a]+=(grad[i][a]-80*weight[i][a])*12/samples.size();
        bias+=g*3/samples.size();
    }
}

int main(int argc,char** argv) {
    if(argc!=3) return 1;
    lookahead=string(argv[2])=="candidate";
    ifstream catalog(argv[1]);
    int n;
    string keys;
    while(catalog>>n) {
        Card& c=cards[n];
        catalog>>c.type>>c.cost>>c.a>>c.d>>keys>>c.own>>c.foe>>c.draw;
        for(int i=0;i<6;i++) if(keys[i]!='-') c.k|=1<<i;
    }
    if(!cards[160].type) return 1;
    for(auto& layout:layouts) {
        for(auto& row:layout.offers) for(int& i:row) cin>>i;
        for(auto& row:layout.order) for(int& i:row) cin>>i;
    }
    if(!cin) return 1;
    vector<Sample> samples;
    for(int epoch=0;epoch<(lookahead?4:3);epoch++) {
        int start=samples.size(),num=lookahead?262144:196608;
        samples.resize(start+num);
        #pragma omp parallel for schedule(static)
        for(int i=0;i<num;i++) samples[start+i]=simulate(i,epoch);
        fit(samples);
        for(int a=1;a<=160;a++)
            printf("%d %.3f %.3f %.3f %.3f\n",a,weight[0][a],weight[1][a],weight[2][a],
                   (weight[0][a]+weight[1][a]+weight[2][a])/3);
    }
}
