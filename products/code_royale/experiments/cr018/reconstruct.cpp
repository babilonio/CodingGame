// Recorded commands drive all four models. The frozen policy only observes
// public state for a separate, full-depth rotation and prefix diagnostic.
#include "../cr011/w0/physics/sim_adapter.hpp"
#include "../cr011/w0/contracts/public_view.hpp"
#define CR011_OFFLINE
#define CR014_BUDGET_US 100000000
// analyze.py inserts the frozen release with a diagnostic switch at lines 72 and 596.
static int fanShift = 0;
static bool reverseDirections = false;
#include "../../releases/42147867.cpp"

using namespace std;
using namespace cr011::physics;

static crown::World world(const Game& g, int seat) {
    auto v = cr011::observe_public_view(g, seat);
    crown::World w;
    w.cash = v.gold;
    w.touch = v.touched;
    w.sites.resize(v.sites.size());
    for (auto& s : v.sites)
        w.sites.at(s.id) = {{s.x,s.y},s.id,s.r,s.gold,s.cap,s.kind,s.side,s.value,s.sub};
    for (auto& u : v.units) w.units.push_back({{u.x,u.y},u.side,u.type,u.hp});
    return w;
}

static crown::Vec rotatePoint(crown::Vec v) { return {1920-v.x,1000-v.y}; }

// Swap paired ids as well as coordinates, preserving unit input order.
// Start each comparison from a transformed copy of the same memory.
static crown::Order rotated(crown::World w, crown::Player bot) {
    bot.home = rotatePoint(bot.home);
    if (bot.work.id >= 0) bot.work.id ^= 1;
    if (w.touch >= 0) w.touch ^= 1;
    for (size_t i=0; i<w.sites.size(); i+=2) {
        swap(w.sites[i], w.sites.at(i+1));
        if (!bot.memory.empty()) swap(bot.memory[i], bot.memory.at(i+1));
    }
    for (auto& s : w.sites) {
        s.id ^= 1;
        s.p = rotatePoint(s.p);
    }
    for (auto& u : w.units) u.p = rotatePoint(u.p);
    auto result = bot.play(w);
    istringstream a(result.action), b(result.train);
    string cmd, kind;
    int x, y;
    a >> cmd;
    if (cmd == "MOVE" && a >> x >> y)
        result.action = "MOVE "+to_string(1920-x)+" "+to_string(1000-y);
    if (cmd == "BUILD" && a >> x >> kind)
        result.action = "BUILD "+to_string(x^1)+" "+kind;
    b >> result.train;
    while (b >> x) result.train += " "+to_string(x^1);
    return result;
}

int main() {
    int64_t seed;
    int seat, turns;
    if (!(cin >> seed >> seat >> turns) || turns<1 || turns>250) return 1;
    cin.ignore(1000,'\n');
    vector<array<Order,2>> orders(turns);
    for (auto& turn : orders) for (auto& o : turn)
        if (!getline(cin,o.action) || !getline(cin,o.train)) return 2;
    for (Profile p : {Profile::Gold,Profile::Converged,Profile::DriftA,Profile::DriftB}) {
        Game g(seed,p);
        crown::Player player;
        cout << profileName(p) << ' ' << g.q[seat].hp << '\n';
        if (p==Profile::Gold)
            for (auto& s : g.sites) cout << s.x << ' ' << s.y << '\n';
        while (!g.done() && g.turn<turns) {
            const auto& cmds = orders[g.turn];
            int match=0, diff=0, train=0, tieBug=0, fanDiff=0, projectDiff=0, dirDiff=0;
            if (p==Profile::Gold) {
                auto w = world(g,seat);
                auto b = rotated(w,player);
                fanShift = 8;
                auto control = rotated(w,player);
                fanShift = 0;
                reverseDirections = true;
                auto oriented = rotated(w,player);
                reverseDirections = false;
                auto a = player.play(w);
                dirDiff = a.action!=oriented.action;
                fanDiff = a.action!=control.action;
                projectDiff = (a.site<0 ? -1 : (a.site^1)) != b.site;
                match = a.action==cmds[seat].action && a.train==cmds[seat].train;
                diff = a.action!=b.action;
                train = a.train!=b.train;
                // Did the eight-slot public-order cutoff omit a strictly nearer Knight?
                vector<double> distances;
                for (auto& u : w.units) if (u.type==0 && u.owner==1)
                    distances.push_back((u.p-crown::Vec{g.q[seat].x,g.q[seat].y}).sq());
                auto sorted=distances;
                sort(sorted.begin(),sorted.end());
                if (sorted.size()>8 && sorted[7]<=690*690) {
                    int taken=0;
                    for (auto d : distances) if (d<=sorted[7] && ++taken>8 && d<sorted[7])
                        tieBug=1;
                }
            }
            auto before=g.sites;
            g.step(cmds);
            if (g.fault[0] || g.fault[1]) return 3;
            cout << match << ' ' << diff << ' ' << train << ' ' << tieBug << ' ' << fanDiff << ' ' << projectDiff << ' ' << dirDiff;
            for (int side : {seat,1-seat}) {
                int mines=0, income=0, towers=0, wall=0, bars=0, covered=0;
                for (auto& s : g.sites) if (s.side==side) {
                    if (s.kind==0) { ++mines; income+=s.a; }
                    if (s.kind==1) {
                        ++towers;
                        wall+=s.a;
                        covered+=d2(s,g.q[side]) < s.b*s.b;
                    }
                    if (s.kind==2) ++bars;
                }
                const auto& e=g.events[side];
                int convert=0;
                for (auto& b : g.telemetry.back().completed_builds)
                    if (b.side==side && b.kind!=0 && before.at(b.site_id).kind==0)
                        ++convert;
                cout << ' ' << g.score(side) << ' ' << income << ' ' << e.paid << ' ' << mines
                     << ' ' << e.demolished << ' ' << e.exhausted << ' ' << convert
                     << ' ' << towers << ' ' << wall << ' ' << e.repair << ' ' << covered
                     << ' ' << bars << ' ' << e.bought << ' ' << e.warnings.size() << ' ' << e.hits;
            }
            cout << '\n';
        }
        cout << "end\n";
    }
}
