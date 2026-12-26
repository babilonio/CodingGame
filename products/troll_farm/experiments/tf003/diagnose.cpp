#define TF_DIAG
#include "bench.cpp"

// Keep the recorded opponent's script, remapping worker IDs by training ordinal.
// This is an open-loop diagnostic, not a result against the live opponent.
string remap(string line,const Game &raw,const Game &test,int side) {
    vector<int> ids;
    for (int i=0;i<int(test.units.size());++i) if (test.units[i].side==side) ids.push_back(i);
    istringstream input(line);
    string part,out;
    while (getline(input,part,';')) {
        istringstream in(part);
        string op,suffix;
        int id;
        if (!(in>>op) || op=="MSG") continue;
        if (op=="TRAIN" || op=="WAIT") out+=part+";";
        else if (in>>id && id>=0 && id<int(raw.units.size())) {
            int rank=count_if(raw.units.begin(),raw.units.begin()+id,[&](auto &u){return u.side==side;});
            getline(in,suffix);
            if (rank<int(ids.size())) out+=op+" "+to_string(ids[rank])+suffix+";";
        }
    }
    return out;
}
void dump(const Game &g,int s,string line) {
    cerr<<g.turn+1<<" ";
    for (int x:g.bank[s]) cerr<<x<<' ';
    for (auto &u:g.units) if (u.side==s) cerr<<g.coord(u.p)<<"["<<sim::total(u.bag)<<"] ";
    cerr<<line<<"\n";
}
int main(int argc,char **argv) {
    if (argc<2) return 1;
    long long seed;
    int side;
    cin>>side>>seed;
    cin.ignore();
    Player candidate(argv[1]),shadow(argv[1]);
    Game raw(seed), test(seed);
    array<string,2> lines,edited;
    bool ended=false;
    if (argc>2) cerr<<geometry(test,side);
    while (getline(cin,lines[0]) && getline(cin,lines[1])) {
        auto check=shadow.play(raw,side);
        if (raw.turn==137 && lines[side].find("TRAIN 1 2 3 0")!=string::npos) {
            assert(check.find("TRAIN")==string::npos);
            cout<<"T138 skipped ";
        }
        if (!ended) {
            edited[side]=candidate.play(test,side);
            edited[1-side]=remap(lines[1-side],raw,test,1-side);
            if (argc>2) dump(test,side,edited[side]);
            ended=test.tick(edited);
        }
        raw.tick(lines);
    }
    while (!ended) {
        edited[side]=candidate.play(test,side);
        edited[1-side]="WAIT";
        ended=test.tick(edited);
    }
    for (auto g:{&raw,&test}) {
        auto &m=g->stats[side];
        cout<<g->score(side)<<" "<<m.first<<" "<<m.longest<<" "<<m.idle<<" "<<m.planted<<" "<<m.fruit[2]<<" "<<g->bank[side][5]*4<<" "<<m.failed<<" | ";
    }
    cout<<"\n";
    return 0;
}
