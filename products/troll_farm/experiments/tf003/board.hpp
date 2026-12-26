#pragma once
#include <bits/stdc++.h>
#include <openssl/sha.h>

namespace sim {
using namespace std;
struct LCG {
    uint64_t state;
    explicit LCG(uint64_t seed) : state(seed ^ 0x5deece66dULL) {}
    virtual uint32_t bits(int n) {
        state = (state*0x5deece66dULL + 11) & ((1ULL<<48)-1);
        return state >> (48-n);
    }
    int next(int n) {
        assert(n>0);
        if (!(n&(n-1))) return (uint64_t(n)*bits(31))>>31;
        for (;;) {
            unsigned b=bits(31);
            if (b-b%n+n-1 < (1u<<31)) return b%n;
        }
    }
    double real() {
        auto a=bits(26);
        return (a*134217728.0+bits(27))/9007199254740992.0;
    }
};
// Match the Java SHA1PRNG provider used through the Random interface.
struct Random : LCG {
    unsigned char state[20]{}, block[20]{};
    bool plain=false;
    int cursor=20;
    explicit Random(uint64_t seed):LCG(seed) {
        unsigned char bytes[8];
        for (int i=0;i<8;++i) bytes[i]=seed>>(8*i);
        SHA1(bytes,8,state);
    }
    uint32_t bits(int n) override {
        if (plain) return LCG::bits(n);
        uint32_t value=0;
        int bytes=(n+7)/8;
        for (int i=0;i<bytes;++i) {
            if (cursor==20) {
                SHA1(state,20,block);
                int carry=1;
                for (int j=0;j<20;++j) {
                    int x=int8_t(state[j])+int8_t(block[j])+carry;
                    state[j]=x;
                    carry=x>>8;
                }
                cursor=0;
            }
            value=value*256+block[cursor++];
        }
        return value>>(bytes*8-n);
    }
};
using Bag = array<int,6>;
using Skills = array<int,4>;
const string item[]={"PLUM","LEMON","APPLE","BANANA","IRON","WOOD"};
inline int total(const Bag &b) { return accumulate(b.begin(),b.end(),0); }
inline int points(const Bag &b) { return total(b)-b[4]+3*b[5]; }
struct Unit {
    int side, p;
    Skills s;
    Bag bag{};
    int room() const { return s[1]-total(bag); }
};
struct Tree {
    int k=0, size=0, hp=0, fruit=0, cd=0;
    int period(bool wet) const {
        constexpr int rates[2][4]={{8,8,9,6},{3,3,2,4}};
        return rates[wet][k];
    }
    void grow(bool wet) {
        if (cd) --cd;
        if (!cd && hp && (size<4 || fruit<3)) {
            if (size<4) {
                ++size;
                hp+=array{2,2,3,1}[k];
            } else ++fruit;
            cd=period(wet);
        }
    }
};
struct Board {
    Random rng;
    int w=0,h=0,n=0, home[2]{}, bird=-1, perch=-1;
    string terrain;
    Bag bank[2]{};
    vector<Unit> units;
    vector<int> plants;
    vector<Tree> tree;
    vector<array<int,4>> adj;
    vector<vector<int>> d;
    int xy(int x,int y) const { return x+w*y; }
    int taxi(int a,int b) const { return abs(a%w-b%w)+abs(a/w-b/w); }
    bool near(int p,char c) const {
        for (int q:adj[p]) if (q>=0 && terrain[q]==c) return true;
        return false;
    }
    vector<int> flood(vector<int> queue) const {
        vector<int> out(n,-1);
        for (int p:queue) out[p]=0;
        for (size_t i=0;i<queue.size();++i) {
            int p=queue[i];
            for (int q:adj[p]) if (q>=0 && terrain[q]=='.' && out[q]<0) {
                out[q]=1+out[p];
                queue.push_back(q);
            }
        }
        return out;
    }
    void layout(string map,int width) {
        terrain=map;
        n=terrain.size(); w=width; h=n/w;
        adj.resize(n);
        tree.assign(n,{});
        plants.clear();
        units.clear();
        for (int p=0;p<n;++p)
            adj[p]={p+w<n?p+w:-1,p%w<w-1?p+1:-1,p>=w?p-w:-1,p%w?p-1:-1};
    }
    void start() {
        d.clear();
        for (int p=0;p<n;++p) d.push_back(flood({p}));
        for (int s:{0,1}) {
            home[s]=terrain.find('0'+s);
            units.push_back({s,home[s],{1,1,1,1}});
        }
    }
    bool valid() const {
        int p=home[0];
        if (near(p,'+') || !near(p,'.')) return false;
        bool iron=false, close=false;
        auto grass=flood({int(terrain.find('.'))});
        for (int q=0;q<n;++q) {
            if (terrain[q]=='+' && near(q,'.')) iron=true;
            if (terrain[q]=='.' && grass[q]<0) return false;
        }
        auto dist=flood({p});
        for (int q:adj[home[1]]) if (q>=0 && terrain[q]=='.' && dist[q]<16) close=true;
        return iron && close;
    }
    void plant(int p,int k,int age=0) {
        plants.push_back(p);
        tree[p]={k,0,array{4,4,8,2}[k]};
        while (age-->0) tree[p].grow(near(p,'~'));
    }
    explicit Board(uint64_t seed,bool plain=false):rng(seed) {
        rng.plain=plain;
        do {
            int height=8+rng.next(4);
            layout(string(2*height*height,'.'),2*height);
            auto cell=[&](int width) {
                for (;;) {
                    int x=rng.next(width);
                    int p=xy(x,rng.next(h));
                    if (terrain[p]=='.' && !tree[p].hp) return p;
                }
            };
            auto paint=[&](int p,char c){ terrain[p]=terrain[n-1-p]=c; };
            int left=n-2*(10+4*4+2+1)*4/5;
            for (int i=2+rng.next(2);i;--i) {
                int p=cell(w);
                for (int j=0;j<10 && count(adj[p].begin(),adj[p].end(),-1);++j) p=cell(w);
                while (p>=0 && left>0) {
                    paint(p,'~');
                    p=adj[p][rng.next(4)];
                    left-=2;
                }
            }
            for (int i=0;i<5;++i) bank[0][i]=bank[1][i]=2+rng.next(9);
            home[0]=cell(w/2); home[1]=n-1-home[0];
            for (int s:{0,1}) terrain[home[s]]='0'+s;
            for (int i=1+rng.next(2);i;--i) paint(cell(w),'+');
            for (int i=1+rng.next(10);i;--i) paint(cell(w),'#');
            for (int k=0;k<4;++k) for (int i=1+rng.next(3);i;--i) {
                int p=cell(w);
                int ticks=1+rng.next(Tree{k}.period(near(p,'~'))*7-1);
                plant(p,k,ticks);
                plant(n-1-p,k,ticks);
            }
        } while (!valid());
        start();
        viewer();
    }
    Board(string map,int width):rng(0) { layout(map,width); start(); }

    // BoardView and BirdView consume the same RNG as subsequent MOVE ties.
    void viewer() {
        rng.next(1840); rng.next(880);
        bool placed[5]{};
        for (int x=0;x<w;++x) for (int y=0;y<h;++y) {
            int p=xy(x,y);
            if (terrain[p]!='~') rng.next(8);
            if (terrain[p]=='#') { rng.next(5); rng.next(6); rng.next(6); }
            if (terrain[p]=='.') {
                if (!placed[1] && !placed[2] && tree[p].size==4 && rng.real()<.001) {
                    placed[2]=true;
                    bird=perch=p;
                    rng.next(4); rng.next(3); updateBird();
                } else if (rng.real()<.3) { rng.next(16); rng.next(56); rng.next(56); }
            }
            if (terrain[p]!='~') continue;
            int mask=0;
            for (int i=0;i<4;++i)
                if (adj[p][i]>=0 && terrain[adj[p][i]]!='~') mask|=1<<i;
            if (!mask) {
                rng.next(5);
                if (rng.real()<.3) {
                    if (rng.real()<.01) {
                        int c=rng.next(2);
                        if ((c && placed[2]) || placed[c]) c=1-c;
                        if (!placed[c] && (!c || !placed[2])) {
                            placed[c]=true; rng.next(4+c);
                        }
                    } else rng.next(4);
                }
            }
            if (mask==4 && !placed[4] && rng.real()<.001) { placed[4]=true; rng.next(1); }
        }
    }
    int nextCell(int p,int goal,int speed) {
        const auto &src=d[p];
        if (src[goal]>=0 && src[goal]<=speed) return goal;
        vector<int> alt;
        if (src[goal]<0) {
            int best=n;
            for (int q=0;q<n;++q) if (src[q]>=0) {
                int delta=taxi(q,goal);
                if (delta<best) { best=delta; alt.clear(); }
                if (delta==best) alt.push_back(q);
            }
            alt=flood(alt);
        }
        const auto &dst=alt.empty()?d[goal]:alt;
        int best=n, cnt=0, tied[242];
        for (int x=0;x<w;++x) for (int y=0;y<h;++y) {
            int q=xy(x,y);
            if (src[q]<0 || src[q]>speed || dst[q]<0) continue;
            if (dst[q]<best) { best=dst[q]; cnt=0; }
            if (dst[q]==best) tied[cnt++]=q;
        }
        return tied[rng.next(cnt)];
    }
    void updateBird() {
        if (bird<0) return;
        if (!tree[perch].hp) {
            int best=n;
            for (int p:plants) if (tree[p].size==4 && d[bird][p]<best) {
                best=d[bird][p]; perch=p;
            }
        }
        if (bird==perch) { rng.next(4); rng.next(2); }
        else bird=nextCell(bird,perch,1);
        if (!tree[perch].hp) bird=-1;
    }
};
}
