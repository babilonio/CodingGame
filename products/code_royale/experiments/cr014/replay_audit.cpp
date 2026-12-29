// Feed recorded orders to the referee. The bot sees public observations only.
#include "../cr011/w0/physics/sim_adapter.hpp"
#include "../cr011/w0/contracts/public_view.hpp"
#define CR014_BUDGET_US 100000000
#define CR011_OFFLINE
#include "candidate.cpp"

int main() {
    using namespace std;
    using namespace cr011::physics;
    int64_t seed;
    int seat, turns;
    if(!(cin>>seed>>seat>>turns)) return 1;
    cin.ignore(1000,'\n');
    vector<array<Order,2>> recorded(turns);
    for(auto& orders:recorded) for(auto& o:orders)
        if(!getline(cin,o.action) || !getline(cin,o.train)) return 2;
    for(Profile profile:{Profile::Gold,Profile::Converged,Profile::DriftA,Profile::DriftB}) {
        Game game(seed,profile);
        crown::Player player;
        int matched=0, first=0, warnings=0;
        while(!game.done() && game.turn<turns) {
            auto v=cr011::observe_public_view(game,seat);
            crown::World w;
            w.cash=v.gold;
            w.touch=v.touched;
            w.sites.resize(v.sites.size());
            for(auto& s:v.sites)
                w.sites.at(s.id)={{s.x,s.y},s.id,s.r,s.gold,s.cap,s.kind,s.side,s.value,s.sub};
            for(auto& u:v.units) w.units.push_back({{u.x,u.y},u.side,u.type,u.hp});
            auto o=player.play(w);
            const auto& orders=recorded.at(game.turn);
            if(o.action==orders[seat].action && o.train==orders[seat].train) ++matched;
            else if(!first) first=game.turn+1;
            game.step(orders);
            for(auto& e:game.events) warnings+=int(e.warnings.size());
        }
        cout<<game.turn<<' '<<matched<<' '<<first<<' '<<warnings<<' '<<game.score(seat)
            <<' '<<game.score(1-seat)<<' '<<game.done()<<'\n';
    }
}
