#define DIAGNOSTIC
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
int main(int argc,char **argv) {
    long long seed;
    int side;
    cin>>side>>seed;
    cin.ignore();
    vector<array<string,2>> frames;
    array<string,2> cmd;
    while(getline(cin,cmd[0]) && getline(cin,cmd[1])) frames.push_back(cmd);
    for(int i=1;i<argc;++i) {
        Game g(seed),raw(seed);
        Candidate bot(argv[i]),shadow(argv[i]);
        Monitor m;
        bool end=false;
        while(!end) {
            cmd[side]=bot.play(g,side);
            cmd[1-side]="WAIT";
            if(g.turn<int(frames.size())) {
                auto &recorded=frames[g.turn];
                auto response=shadow.play(raw,side);
                if(raw.turn==137 && recorded[side].find("TRAIN 1 2 3 0")!=string::npos)
                    assert(response.find("TRAIN")==string::npos);
                cmd[1-side]=remap(recorded[1-side],raw,g,1-side);
                raw.tick(recorded);
            }
            end=g.tick(cmd);
            m.observe(g,side);
        }
        auto &st=g.stats[side];
        cout<<argv[i]<<','<<g.score(side)<<','<<st.first<<','<<st.drops<<','<<st.blocked
            <<','<<st.failed<<','<<st.idle<<','<<m.age<<','<<m.cycle<<','<<st.fruit[2]<<','
            <<st.mined<<','<<g.bank[side][4]<<','<<m.first<<','<<m.hires<<'\n';
    }
}
