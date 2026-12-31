// Replay accepted actions through the submission's own move generator.
// Serialize state after every action, independent of board storage order.
#define LOCM_SPARRING
#include "candidate.cpp"

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    for(;;) {
        Frame f;
        if(!f.read()) return 0;
        State s=f.s;
        s.me.draw=1;
        int n;
        cin>>n;
        while(n--) {
            int op, uid, dst;
            cin>>op>>uid>>dst;
            int found=0;
            State result{};
            moves(s,f,[&](Move m){
                State t=s;
                Order o=play(t,f,m);
                if(o.op==op && o.a==uid && o.b==dst) {
                    result=t;
                    ++found;
                }
            });
            if(found!=1) return 1;
            s=result;
            cout<<s.me.mana<<' '<<s.mask;
            for(const Hero* h:{&s.me,&s.enemy})
                cout<<' '<<h->hp<<' '<<h->rune<<' '<<h->draw;
            for(Board b:{s.us,s.them}) {
                cout<<' '<<b.n;
                vector<Unit> units(b.u,b.u+b.n);
                sort(units.begin(),units.end(),[](Unit a,Unit b){return a.id<b.id;});
                for(auto u:units)
                    cout<<' '<<u.id<<' '<<u.a<<' '<<u.d<<' '<<u.k<<' '<<u.ready<<' '<<u.spent;
            }
            cout<<'\n';
        }
    }
}
