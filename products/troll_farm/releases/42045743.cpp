// Troll Farm, Silver. Keep this single translation unit ready for CodinGame.
#include <algorithm>
#include <array>
#include <iostream>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <string>
#include <vector>
using namespace std;

using Stock = array<int, 6>;
using Skills = array<int, 4>;
const array<string, 4> names{"PLUM", "LEMON", "APPLE", "BANANA"};
constexpr int INF = 9999;

struct Tree {
    int pos, kind, size, health, fruits, cooldown;
};

struct Troll {
    int id, owner, pos, speed, capacity, harvest, chop;
    Stock cargo;
    int load() const { return accumulate(cargo.begin(), cargo.end(), 0); }
    int room() const { return capacity - load(); }
};

struct Orchard {
    int width, height, home = -1, enemy = -1;
    vector<string> grid;
    vector<vector<int>> edges, distances;
    vector<bool> water, iron;
    vector<int> spots;
    bool simple = true;

    int cell(int x, int y) const { return x + width * y; }
    int manhattan(int a, int b) const {
        return abs(a % width - b % width) + abs(a / width - b / width);
    }
    int dist(int from, int to) const { return distances[from][to]; }
    int nearestExit(int p) const {
        int best = home, cost = INF;
        for (int q : edges[home])
            if (dist(p, q) < cost) {
                best = q;
                cost = dist(p, q);
            }
        return best;
    }
    void read() {
        grid.resize(height);
        for (auto &row : grid) cin >> row;
        int n = width * height;
        edges.resize(n);
        water.resize(n);
        iron.resize(n);
        distances.assign(n, vector<int>(n, INF));
        for (int x = 0; x < width; ++x) for (int y = 0; y < height; ++y) {
            int p = cell(x, y);
            if (grid[y][x] == '0') home = p;
            if (grid[y][x] == '1') enemy = p;
            if (grid[y][x] == '+') simple = false;
            // Exit order breaks distance ties exactly as in the Python bot.
            for (auto [dx, dy] : {pair{0,1}, {1,0}, {0,-1}, {-1,0}}) {
                int a = x + dx, b = y + dy;
                if (a < 0 || b < 0 || a >= width || b >= height) continue;
                if (grid[b][a] == '.') edges[p].push_back(cell(a,b));
                if (grid[b][a] == '~') water[p] = true;
                if (grid[b][a] == '+') iron[p] = true;
            }
        }
        // Terrain is fixed. Shacks are legal starts but never transit cells.
        for (int start = 0; start < n; ++start) {
            auto &d = distances[start];
            queue<int> q;
            d[start] = 0;
            q.push(start);
            while (!q.empty()) {
                int p = q.front();
                q.pop();
                for (int next : edges[p]) if (d[next] == INF) {
                    d[next] = d[p] + 1;
                    q.push(next);
                }
            }
        }
        for (int x = 0; x < width; ++x) for (int y = 0; y < height; ++y) {
            int p = cell(x,y);
            if (grid[y][x] == '.' && dist(home,p) <= (simple ? 4 : 5)
                    && (simple || water[p])) spots.push_back(p);
        }
    }
};

struct Bot : Orchard {
    Stock inventory;
    int turn = 0, workers = 0;
    vector<Troll> units;
    vector<Tree> trees;
    set<int> planted, occupied, treeCells;
    map<int, pair<int,int>> plans; // troll -> planting cell, seed
    map<int, int> targeted;

    bool readTurn() {
        for (int &value : inventory) if (!(cin >> value)) return false;
        int ignored, count;
        for (int i = 0; i < 6; ++i) cin >> ignored;
        if (!(cin >> count)) return false;
        trees.resize(count);
        treeCells.clear();
        for (Tree &t : trees) {
            int x, y;
            string name;
            cin >> name >> x >> y >> t.size >> t.health >> t.fruits >> t.cooldown;
            t.pos = cell(x,y);
            t.kind = find(names.begin(), names.end(), name) - names.begin();
            treeCells.insert(t.pos);
        }
        cin >> count;
        units.resize(count);
        workers = 0;
        occupied.clear();
        targeted.clear();
        for (Troll &t : units) {
            int x, y;
            cin >> t.id >> t.owner >> x >> y >> t.speed >> t.capacity >> t.harvest >> t.chop;
            for (int &value : t.cargo) cin >> value;
            t.pos = cell(x,y);
            occupied.insert(t.pos);
            if (!t.owner) ++workers;
        }
        ++turn;
        return bool(cin);
    }

    vector<Skills> options() const {
        if (turn > (simple ? 78 : 182)) return {};
        vector<Skills> result = {{1,1,1,0}, {1,2,1,0}, {1,1,2,0}, {1,2,2,0},
                                 {2,1,1,0}, {2,2,1,0}, {2,1,2,0}, {2,2,2,0}};
        if (simple ? (turn >= 35 || workers >= 5) : (turn >= 28 || workers >= 4))
            result.insert(result.end(), {{1,3,2,0}, {1,2,3,0}, {2,3,2,0}, {2,2,3,0}});
        if (!simple && turn >= 58)
            result.insert(result.end(), {{3,2,2,0}, {2,3,3,0}, {3,3,2,0}});
        if (!simple && turn >= 78 && turn <= 170 && workers >= 7)
            result.insert(result.end(), {{1,2,2,1}, {2,2,2,1}, {1,3,2,1}, {2,3,2,1},
                                         {2,2,3,1}, {3,2,2,1}});
        if (!simple && turn >= 120 && turn <= 160 && workers >= 9)
            result.insert(result.end(), {{2,2,2,2}, {2,3,2,2}, {2,2,3,2}});
        return result;
    }

    int cost(int attribute) const { return workers + attribute * attribute; }
    int reserve(Skills s) const {
        return min({inventory[0]-cost(s[0]), inventory[1]-cost(s[1]), inventory[2]-cost(s[2])});
    }
    bool needIron() const {
        if (!simple && turn <= 165)
            for (auto s : options()) {
                int missing = cost(s[3]) - inventory[4];
                if (s[3] && reserve(s) >= 0 && missing > 0 && missing <= 3) return true;
            }
        return false;
    }
    double value(Skills s) const {
        auto [m,c,h,a] = s;
        if (reserve(s) < 0 || (!simple && inventory[4] < cost(a))) return -INF;
        double penalty = 0;
        for (int i = 0; i < 3; ++i) {
            int left = inventory[i] - cost(s[i]), floor = turn < 70 ? 1 : 2;
            if (left < floor) penalty += (floor-left)*(turn < 70 ? .8 : 1.3);
            else if (left < workers/2) penalty += turn < 70 ? .25 : .4;
            if (turn < 40 && left < 2) penalty += (2-left)*.45;
        }
        int target = turn >= 115 ? 9 : simple ? 8 : 11;
        double bonus = max(0, target-workers)*(turn < 65 ? .66 : turn < 115 ? .24 : .10);
        double utility;
        if (simple) utility = m + c*1.35 + h*1.65 + bonus;
        else if (turn < 55) utility = m*.68 + c*1.62 + h*1.78 + a*.15 + bonus;
        else if (turn < 118) utility = m*.92 + c*1.48 + h*1.66 + a*.85 + bonus;
        else utility = m*.72 + c + h*1.22 + a*1.75 + bonus;
        if (c >= h) utility += .22;
        if (h >= 2 && c >= 2) utility += .25;
        if (!simple && turn < 22 && m > 1 && inventory[2] <= workers+2) utility -= 1.25;
        double payback = simple ? (100-turn)/100. : (300-turn)/300.;
        double weight = turn < 65 ? .28 : turn < 125 ? .36 : .58;
        return utility*payback - weight*(cost(m)+cost(c)+cost(h))/(workers+4)
               - (simple ? 0 : cost(a)*.6)/(workers+6) - penalty;
    }
    string train() const {
        if (workers >= (simple ? 8 : 11)) return "";
        double best = turn < 70 ? -.58 : turn < 125 ? -.30 : -.15;
        Skills chosen{};
        for (auto s : options()) {
            double score = value(s);
            if (score > best) { best = score; chosen = s; }
        }
        if (!chosen[0] || (!simple && workers >= 10 && (turn > 115 || reserve(chosen) < 3)))
            return "";
        string result = "TRAIN";
        for (int attr : chosen) result += " " + to_string(attr);
        return result;
    }

    string moveTo(const Troll &t, int p) {
        ++targeted[p];
        return "MOVE " + to_string(t.id) + " " + to_string(p%width) + " " + to_string(p/width);
    }
    void assign(const Troll &t) {
        if (turn > (simple ? 32 : 66) || int(planted.size()) >= (simple ? 4 : 2)) return;
        int seed = -1;
        for (int k : {simple ? 3 : 2, 0, 1, simple ? 2 : 3}) {
            if (inventory[k] > (k == 3 ? (simple ? 0 : 2) : workers+2)) {
                seed = k;
                break;
            }
        }
        if (seed < 0) return;
        double best = INF;
        int target = -1;
        for (int p : spots) {
            if (treeCells.count(p) || planted.count(p) || occupied.count(p)) continue;
            if (!simple && manhattan(p, home) <= 1) continue;
            if (dist(t.pos,p) == INF) continue;
            if (any_of(plans.begin(), plans.end(), [p](auto entry){return entry.second.first == p;}))
                continue;
            double score = dist(t.pos,p)*1.1 + dist(home,p)*.9 - (water[p] ? .4 : 0);
            if (score < best) { best = score; target = p; }
        }
        if (target >= 0) plans[t.id] = {target, seed};
    }
    string plant(const Troll &t) {
        if (turn > (simple ? 45 : 88)) { plans.erase(t.id); return ""; }
        if (plans.count(t.id)) {
            auto [p,seed] = plans[t.id];
            if (treeCells.count(p) || planted.count(p) || (t.load() && !t.cargo[seed]))
                plans.erase(t.id);
        }
        if (!plans.count(t.id) && !t.load() && t.room()) assign(t);
        if (!plans.count(t.id)) return "";
        auto [p,seed] = plans[t.id];
        if (!t.load()) {
            if (manhattan(t.pos, home) == 1 && inventory[seed]) {
                --inventory[seed]; // PICK happens before TRAIN
                return "PICK " + to_string(t.id) + " " + names[seed];
            }
            return moveTo(t, nearestExit(t.pos == home ? p : t.pos));
        }
        if (p != t.pos) return moveTo(t,p);
        planted.insert(p);
        plans.erase(t.id);
        return "PLANT " + to_string(t.id) + " " + names[seed];
    }

    double cycleWeight(int kind) const {
        int lowest = min({inventory[0], inventory[1], inventory[2]});
        bool scarce = kind < 3 && inventory[kind] <= lowest + 1;
        if (simple) return turn < 70 && scarce ? 1.12 : 1.;
        if (turn < 120) {
            if (kind < 3) return scarce ? 1.16 : 1.05;
            if (lowest < 8) return .94;
        } else if (turn < 205 && kind < 3) return 1.04;
        return 1.;
    }

    double raid(const Troll &t, const Tree &tree, int away, int back, double travel,
                int finish, int others, int take) const {
        if (take == 0 || others >= 2 || back > (turn < 230 ? 13 : 16) || finish > 298)
            return 0;
        int p = tree.pos, enemyDistance = dist(enemy,p);
        if (enemyDistance == INF) enemyDistance = manhattan(enemy,p);
        bool theirs = enemyDistance + 2 <= back;
        bool orchard = water[p] && enemyDistance <= 5 && theirs;
        double eta = INF;
        int nearest = INF;
        for (const auto &u : units) if (u.owner && u.room() && u.harvest) {
            int steps = manhattan(u.pos,p);
            nearest = min(nearest, steps);
            eta = min(eta, double(steps + (u.pos == enemy))/max(1,u.speed));
        }
        bool contest = eta <= 5 && travel - eta <= 1.25;
        bool close = away <= max(3,t.speed*2) && nearest <= 3;
        double bonus = 0, bump = take >= 2 ? .05 : 0;
        if (contest && theirs) {
            bonus = .30 + bump;
            if (enemyDistance+4 <= back || orchard) bonus += .05;
        } else if (contest || close || (orchard && away <= max(6,t.speed*3)))
            bonus = .18 + bump;
        else if (theirs && take >= 2 && travel <= 4) bonus = .10;
        if (others) bonus *= bonus < .30 || take < 2 ? .25 : .55;
        return bonus;
    }

    int target(const Troll &t) {
        double best = -INF;
        int chosen = cell(width/2,height/2);
        int speed = max(1,t.speed);
        for (const auto &tree : trees) {
            int p = tree.pos, away = dist(t.pos,p) + (t.pos == home), back = dist(home,p);
            if (away >= INF || back >= INF) continue;
            int take = min({tree.fruits, t.room(), t.harvest});
            double expected = take;
            if (!take && t.room() && t.harvest && tree.size >= 2) {
                if (tree.cooldown > 0 && tree.cooldown <= max(1,away/speed)+2)
                    expected = tree.size >= 4 ? 1. : .3;
                else if (tree.cooldown <= 0 && !tree.fruits) expected = .2;
            }
            if (!expected && !tree.fruits) continue;
            double out = max(1., double(away)/speed), in = max(1., double(back)/speed);
            int finish = turn + int(out + in) + 4;
            double score = expected / (out + in + 2) * cycleWeight(tree.kind);
            if (away <= t.speed) score += 2.;
            if (!simple && turn < 120) {
                if (back <= 5) score += .18;
                else if (back <= 8) score += .08;
                if (water[p] && back <= 7) score += .10;
            }
            int others = targeted[p], nearest = INF;
            bool shared = false;
            for (const auto &u : units) {
                if (u.owner) nearest = min(nearest, manhattan(p,u.pos));
                else if (u.id != t.id && u.pos == p && !u.load()) shared = true;
            }
            if (simple && (others || shared)) continue;
            if (others >= 2 && (others >= 3 || tree.fruits < 2 || back > 9 || finish > 296
                    || (nearest > 3 && !water[p]))) continue;
            if (others) score *= others == 1 ? .70 : .38;
            if (shared) score *= back <= 8 && tree.fruits >= 2 ? .62 : .5;
            int rival = manhattan(p,enemy);
            if (away < rival) score += .2;
            if (!simple) {
                double pressure = raid(t,tree,away,back,out,finish,others,take);
                if (tree.fruits && nearest <= 2 && back <= 12) pressure = max(pressure,.12);
                else if (tree.fruits && nearest <= 4 && back <= 10) pressure = max(pressure,.05);
                if (back <= 12 && rival+1 < back) pressure = max(pressure,.06);
                else if (back <= 10 && rival < back) pressure = max(pressure,.03);
                score += pressure;
            }
            if (water[p]) score += .1;
            if (score > best) { best = score; chosen = p; }
        }
        return chosen;
    }

    struct Return {
        int turn, from, exit, stalled;
    };
    map<int, Return> returns;

    // A worker still at its starting point after a return order made no progress.
    // Count only consecutive trips to the same exit. Seed deliveries bypass this.
    void returning(const Troll &t, int back) {
        auto &r = returns[t.id];
        int stalled = r.turn == turn-1 && r.from == t.pos && r.exit == back
                      && r.turn > 0 ? r.stalled + 1 : 0;
        r = {turn, t.pos, back, stalled};
    }

    void relieve(map<int,string> &actions) {
        for (const auto &t : units) {
            if (t.owner || !returns.count(t.id)) continue;
            auto &r = returns.at(t.id);
            if (r.turn != turn || r.stalled < 2 || dist(t.pos,r.exit) > t.speed) continue;
            // Keep the affected carrier's original exit if a teammate can yield it.
            // Only redirect a return, never a harvest, planting trip or DROP.
            auto redirect = [&](const Troll &u) {
                if (u.owner || !returns.count(u.id)) return false;
                auto &other = returns.at(u.id);
                if (other.turn != turn || other.exit != r.exit) return false;
                for (int p : edges[home]) {
                    if (p == r.exit || dist(u.pos,p) > u.speed || (targeted.count(p) && targeted.at(p) > 0)) continue;
                    bool busy = any_of(units.begin(), units.end(),
                        [p](const Troll &v){ return !v.owner && v.pos == p; });
                    if (busy) continue;
                    --targeted.at(other.exit);
                    actions[u.id] = moveTo(u,p);
                    other.exit = p;
                    other.stalled = 0;
                    return true;
                }
                return false;
            };
            bool occupiedExit = any_of(units.begin(), units.end(),
                [&](const Troll &u){ return !u.owner && u.pos == r.exit; });
            if (!occupiedExit && targeted.at(r.exit) < 2) continue;
            if (redirect(t)) continue;
            for (const auto &u : units)
                if (u.id != t.id && redirect(u)) break;
        }
    }

    string decide(const Troll &t) {
        string action = plant(t);
        if (!action.empty()) return action;
        string id = to_string(t.id);
        int back = nearestExit(t.pos);
        int speed = max(1,t.speed);
        bool canReturn = back != home &&
            turn + 1 + (dist(t.pos,back)+speed-1)/speed <= (simple ? 97 : 297);
        bool topOff = (t.harvest >= 2 || (turn > 55 && t.capacity >= 3)) &&
            t.load() < min(t.capacity, max(2,t.harvest+1)) && canReturn;
        for (const auto &tree : trees)
            if (tree.pos == t.pos && tree.fruits && t.room() && t.harvest && (!t.load() || topOff))
                return "HARVEST " + id;
        if (t.load()) {
            if (manhattan(t.pos,home) <= 1) return "DROP " + id;
            returning(t,back);
            return moveTo(t,back);
        }
        if (t.chop && t.room() && turn > 180)
            for (const auto &tree : trees)
                if (tree.pos == t.pos && tree.health && (!tree.fruits || turn > 220))
                    return "CHOP " + id;
        if (t.chop && t.room() && iron[t.pos] && needIron()) return "MINE " + id;
        return moveTo(t,target(t));
    }

    string orders() {
        map<int,string> actions;
        for (const auto &t : units) if (!t.owner) actions[t.id] = decide(t);
        relieve(actions);
        string line;
        for (const auto &t : units) if (!t.owner) {
            if (!line.empty()) line += ";";
            line += actions.at(t.id);
        }
        string training = train();
        if (!training.empty()) {
            if (!line.empty()) line += ";";
            line += training;
        }
        return line.empty() ? "WAIT" : line;
    }
};

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    Bot bot;
    if (!(cin >> bot.width >> bot.height)) return 0;
    bot.read();
    while (bot.readTurn()) cout << bot.orders() << endl;
}
