// Shared rules and parser, separate drafting and decision algorithms.
#define LOCM_SPARRING
#include "candidate.cpp"

int draftValue(Card c,int style) {
    if(c.type) {
        if(style==0) return 7*c.a-6*c.foe-5*c.cost-(c.type==3?6*c.d:0);
        return (c.type==1?4*c.a+3*c.d:-3*c.a-5*max(-7,c.d))
               +9*c.has(W)+9*c.has(L)+10*c.draw-5*c.cost;
    }
    if(style==0) return 8*c.a+2*c.d+9*c.has(C)-5*c.foe-7*c.cost+8;
    if(style==1) return 4*c.a+5*c.d+14*c.has(G)+13*c.has(W)+15*c.has(L)
                        +8*c.draw-6*c.cost+5;
    return (14*c.a+10*c.d+25*c.has(W)+25*c.has(L)+16*c.has(G)
            +8*c.has(C)+9*c.has(D)+22*c.draw+18)*4/(c.cost+2)-c.cost;
}

int score(const State& s,int style) {
    if(s.enemy.hp<=0) return 100000;
    if(s.me.hp<=0) return -100000;
    Material a(s.us), b(s.them);
    if(style==0) return 50*(s.me.hp/10-s.enemy.hp)+18*a.power+a.value/2-b.value/3;
    int v=a.value-b.value+25*s.me.draw-12*s.enemy.draw;
    if(style==1) return v+4*s.me.hp-5*s.enemy.hp+6*a.guard;
    return v+8*(s.me.hp-s.enemy.hp)-8*b.power
           -(b.power-a.guard>=s.me.hp?1000:0)+10*__builtin_popcount(s.mask);
}

// Race face with the largest immediate swing, or greedily remove threats.
// The third policy searches all two-action continuations, replanning after each.
string decide(Frame& f,int style) {
    State s=f.s;
    Path path{};
    while(path.n<22 && s.me.hp>0 && s.enemy.hp>0) {
        int best=score(s,style);
        bool found=false;
        Move next{};
        moves(s,f,[&](Move m){
            State t=s;
            play(t,f,m);
            int v=score(t,style);
            if(style==2 && t.enemy.hp>0 && t.me.hp>0) {
                int follow=v;
                moves(t,f,[&](Move q){
                    State r=t;
                    play(r,f,q);
                    follow=max(follow,score(r,style));
                });
                v+=(follow-v)*3/4;
            }
            if(v>best) { best=v; next=m; found=true; }
        });
        if(!found) break;
        path.orders[path.n++]=play(s,f,next);
    }
    return path.str();
}

int main(int argc,char** argv) {
    if(argc!=2) return 1;
    int style=stoi(argv[1]);
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    for(;;) {
        Frame f;
        if(!f.read()) break;
        if(f.s.me.mana) cout<<decide(f,style);
        else {
            int best=0;
            for(int i=1;i<3;++i)
                if(draftValue(f.hand[i],style)>draftValue(f.hand[best],style)) best=i;
            cout<<"PICK "<<best;
        }
        cout<<'\n'<<flush;
    }
}
