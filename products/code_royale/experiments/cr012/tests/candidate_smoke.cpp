// CR-012 candidate smoke / invariant test.
//
// Includes a candidate exposing the revision-11 crown::Player interface
// (World/Order/Player::play) with CR011_OFFLINE defined. Compile with
// -DCR012_MODE=0, 1 or 2. Mode 0/1/2 is passed through to the candidate;
// these properties are expected to hold in every mode:
//   - legal protocol commands and no train/build conflict,
//   - failed project cool-down after an interruption,
//   - training invariance from identical public state (across modes too:
//     the --signature stream must compare byte-for-byte across 0/1/2).
//
// The new CR-012 candidate may not exist yet; the default include falls back
// to cr011/r11/candidate.cpp. Override with -DCR012_CANDIDATE_FILE='"path"'.
#ifndef CR012_MODE
#define CR012_MODE 0
#endif
#if CR012_MODE < 0 || CR012_MODE > 2
#error "CR012_MODE must be 0, 1 or 2"
#endif

#ifndef CR012_CANDIDATE_FILE
#define CR012_CANDIDATE_FILE "../../cr011/r11/candidate.cpp"
#endif

#define CR011_OFFLINE
#include CR012_CANDIDATE_FILE
#undef CR011_OFFLINE

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <set>
#include <string>
#include <vector>

using namespace crown;

namespace {

constexpr double kPi = 3.141592653589793;

void fail(const char* what, int line) {
    std::cerr << "FAIL " << __FILE__ << ":" << line << ": " << what << "\n";
    std::exit(1);
}

#define CHECK(cond)                                                              \
    do {                                                                         \
        if (!(cond)) fail(#cond, __LINE__);                                      \
    } while (0)

World economyWorld() {
    World w;
    w.units = {{{100, 100}, 0, -1, 50}, {{1720, 840}, 1, -1, 50}};
    w.sites = {
        {{180, 100}, 0, 50, 180, 3, 0, 0, 3, -1},
        {{180, 350}, 1, 50, 180, 3, 0, 0, 3, -1},
        {{420, 240}, 2, 50, 100, 2, 2, 0, 0, 0},
        {{640, 240}, 3, 50, 100, 2, 2, 0, 0, 0},
        {{750, 350}, 4, 50, 100, 2, -1, -1, -1, -1},
    };
    return w;
}

const Unit* ownQueen(const World& w) {
    const Unit* q = nullptr;
    int count = 0;
    for (const auto& u : w.units) {
        if (u.owner == 0 && u.type == -1) {
            q = &u;
            ++count;
        }
    }
    return count == 1 ? q : nullptr;
}

Unit* ownQueen(World& w) {
    return const_cast<Unit*>(ownQueen(static_cast<const World&>(w)));
}

double dist(Vec a, Vec b) {
    const double dx = a.x - b.x;
    const double dy = a.y - b.y;
    return std::sqrt(dx * dx + dy * dy);
}

void stepToward(Vec& p, Vec target, double speed) {
    const double dx = target.x - p.x;
    const double dy = target.y - p.y;
    const double len = std::sqrt(dx * dx + dy * dy);
    if (len <= speed || len < 1e-12) {
        p.x = target.x;
        p.y = target.y;
        return;
    }
    p.x += dx / len * speed;
    p.y += dy / len * speed;
}

const Site* findSite(const World& w, int id) {
    for (const auto& s : w.sites)
        if (s.id == id) return &s;
    return nullptr;
}

Site* findSite(World& w, int id) {
    return const_cast<Site*>(findSite(static_cast<const World&>(w), id));
}

int computeTouched(const World& w) {
    const Unit* q = ownQueen(w);
    if (!q) return -1;
    int id = -1;
    int count = 0;
    for (const auto& s : w.sites) {
        const double rr = static_cast<double>(s.r) + 30.0 + 5.0;
        if (dist(q->p, s.p) < rr) {
            id = s.id;
            ++count;
        }
    }
    return count == 1 ? id : -1;
}

void refreshTouch(World& w) { w.touch = computeTouched(w); }

std::vector<std::string> splitExact(const std::string& s) {
    std::vector<std::string> out;
    if (s.empty()) return out;
    if (s.front() == ' ' || s.back() == ' ') return {"<bad>"};
    size_t start = 0;
    for (size_t i = 0; i <= s.size(); ++i) {
        if (i == s.size() || s[i] == ' ') {
            if (i == start) return {"<bad>"};
            out.push_back(s.substr(start, i - start));
            start = i + 1;
        }
    }
    return out;
}

bool parseInteger(const std::string& token, int& out) {
    if (token.empty()) return false;
    size_t i = 0;
    bool neg = false;
    if (token[0] == '-') {
        neg = true;
        i = 1;
    }
    if (i == token.size()) return false;
    long long value = 0;
    for (; i < token.size(); ++i) {
        if (token[i] < '0' || token[i] > '9') return false;
        value = value * 10 + (token[i] - '0');
        if (value > 1000000) return false;
    }
    out = static_cast<int>(neg ? -value : value);
    return true;
}

enum class ActKind { Wait, Move, Build, Invalid };

struct ParsedAction {
    ActKind kind = ActKind::Invalid;
    int x = 0;
    int y = 0;
    int site = -1;
    std::string type;
};

ParsedAction parseAction(const std::string& text) {
    ParsedAction a;
    const auto t = splitExact(text);
    if (t.size() == 1 && t[0] == "WAIT") {
        a.kind = ActKind::Wait;
        return a;
    }
    if (t.size() == 3 && t[0] == "MOVE") {
        int x = 0, y = 0;
        if (parseInteger(t[1], x) && parseInteger(t[2], y)) {
            a.kind = ActKind::Move;
            a.x = x;
            a.y = y;
        }
        return a;
    }
    if (t.size() == 3 && t[0] == "BUILD") {
        int id = 0;
        if (!parseInteger(t[1], id)) return a;
        const std::string& type = t[2];
        const bool ok = type == "MINE" || type == "TOWER" ||
                        type == "BARRACKS-KNIGHT" ||
                        type == "BARRACKS-ARCHER" ||
                        type == "BARRACKS-GIANT";
        if (ok) {
            a.kind = ActKind::Build;
            a.site = id;
            a.type = type;
        }
        return a;
    }
    return a;
}

struct ParsedTrain {
    bool ok = false;
    std::vector<int> ids;
};

ParsedTrain parseTrain(const std::string& text) {
    ParsedTrain t;
    const auto tokens = splitExact(text);
    if (tokens.empty() || tokens[0] != "TRAIN" || tokens[0] == "<bad>")
        return t;
    for (size_t i = 1; i < tokens.size(); ++i) {
        int id = 0;
        if (!parseInteger(tokens[i], id)) return t;
        t.ids.push_back(id);
    }
    t.ok = true;
    return t;
}

int trainCost(const Site& s) { return s.sub == 0 ? 80 : s.sub == 1 ? 100 : 140; }
int trainDuration(const Site& s) { return s.sub == 0 ? 5 : s.sub == 1 ? 8 : 10; }

void requireLegal(const World& w, const Order& o, const char* where) {
    const ParsedAction a = parseAction(o.action);
    const ParsedTrain tr = parseTrain(o.train);
    if (a.kind == ActKind::Invalid) {
        std::cerr << "illegal action (" << where << "): '" << o.action << "'\n";
        fail("parse action", __LINE__);
    }
    if (!tr.ok) {
        std::cerr << "illegal train (" << where << "): '" << o.train << "'\n";
        fail("parse train", __LINE__);
    }
    if (a.kind == ActKind::Move) {
        if (a.x < 0 || a.x > 1920 || a.y < 0 || a.y > 1000) {
            std::cerr << "out-of-board MOVE (" << where << "): '" << o.action
                      << "'\n";
            fail("move bounds", __LINE__);
        }
    }
    if (a.kind == ActKind::Build) {
        const Site* s = findSite(w, a.site);
        if (!s) fail("unknown build site", __LINE__);
        const int touched = computeTouched(w);
        if (touched != a.site || w.touch != a.site) {
            std::cerr << "BUILD on non-touched site (" << where
                      << "): action='" << o.action << "' touch=" << w.touch
                      << " computed=" << touched << "\n";
            fail("build touch", __LINE__);
        }
        if (s->owner == 1) fail("build on enemy-owned site", __LINE__);
        if (s->kind == 2 && s->hp > 0)
            fail("build on training barracks", __LINE__);
    }
    std::set<int> seen;
    int cost = 0;
    for (int id : tr.ids) {
        if (!seen.insert(id).second) fail("duplicate train id", __LINE__);
        const Site* s = findSite(w, id);
        if (!s) fail("unknown train site", __LINE__);
        if (s->kind != 2 || s->owner != 0 || s->hp != 0)
            fail("train site not ready own barracks", __LINE__);
        if (s->sub < 0 || s->sub > 2) fail("bad barracks subtype", __LINE__);
        cost += trainCost(*s);
        if (a.kind == ActKind::Build && a.site == id)
            fail("train/build conflict on same barracks", __LINE__);
    }
    if (cost > w.cash) fail("train exceeds gold", __LINE__);
}

// Advance the deterministic smoke world by one resolved turn (action/train
// first, then simple structure upkeep). Enemy units are managed by callers.
void applyPublic(World& w, const Order& o) {
    const ParsedAction a = parseAction(o.action);
    const ParsedTrain tr = parseTrain(o.train);
    Unit* q = ownQueen(w);
    CHECK(q != nullptr);
    if (a.kind == ActKind::Move) {
        stepToward(q->p, {static_cast<double>(a.x),
                          static_cast<double>(a.y)},
                   60.0);
    } else if (a.kind == ActKind::Build) {
        Site* s = findSite(w, a.site);
        CHECK(s != nullptr);
        const double rr = static_cast<double>(s->r) + 30.0 + 5.0;
        if (dist(q->p, s->p) < rr) {
            if (a.type == "MINE") {
                if (s->kind == 0)
                    s->hp = std::min(s->hp + 1, s->cap);
                else
                    s->hp = 1;
                s->kind = 0;
                s->owner = 0;
                s->sub = -1;
            } else if (a.type == "TOWER") {
                if (s->kind == 1) {
                    s->hp = std::min(800, s->hp + 100);
                } else {
                    s->hp = 200;
                    s->sub = 0;
                    s->kind = 1;
                }
                s->owner = 0;
            } else {
                s->kind = 2;
                s->owner = 0;
                s->hp = 0;
                s->sub = a.type == "BARRACKS-KNIGHT"
                             ? 0
                             : (a.type == "BARRACKS-ARCHER" ? 1 : 2);
            }
        } else {
            stepToward(q->p, s->p, 60.0);
        }
    }
    for (int id : tr.ids) {
        Site* s = findSite(w, id);
        CHECK(s != nullptr);
        w.cash -= trainCost(*s);
        s->hp = trainDuration(*s);
    }
    // Structure phase for the synthetic smoke world.
    for (auto& s : w.sites) {
        if (s.owner < 0) continue;
        if (s.kind == 0) {
            int pay = std::min(s.hp, s.ore);
            if (pay > 0) {
                if (s.owner == 0) w.cash += pay;
                s.ore -= pay;
            }
            if (s.ore <= 0) {
                s.owner = -1;
                s.kind = -1;
                s.hp = -1;
                s.sub = -1;
            }
        } else if (s.kind == 1) {
            s.hp -= 4;
            if (s.hp <= 0) {
                s.owner = -1;
                s.kind = -1;
                s.hp = -1;
                s.sub = -1;
            } else {
                s.sub = static_cast<int>(std::sqrt(
                    (1000.0 * s.hp + kPi * s.r * s.r) / kPi));
            }
        } else if (s.kind == 2 && s.hp > 0) {
            --s.hp;
        }
    }
    refreshTouch(w);
}

void testLegality() {
    for (int cash : {0, 79, 80, 129, 130, 159, 160, 300}) {
        World w = economyWorld();
        w.cash = cash;
        refreshTouch(w);
        Player p;
        Order o = p.play(w);
        requireLegal(w, o, "economy opening");
    }
    {
        // Raid scene: two own towers, an adjacent neutral site and a Knight.
        World w = economyWorld();
        w.cash = 300;
        w.sites[0] = {{180, 100}, 0, 50, 100, 3, 1, 0, 450, 300};
        w.sites[1] = {{180, 350}, 1, 50, 100, 3, 1, 0, 550, 320};
        w.sites[4] = {{300, 260}, 4, 50, 100, 2, -1, -1, -1, -1};
        w.units.push_back({{280, 250}, 1, 0, 20});
        refreshTouch(w);
        Player p;
        for (int i = 0; i < 6; ++i) {
            Order o = p.play(w);
            requireLegal(w, o, "raid scene");
            applyPublic(w, o);
        }
    }
    {
        // Enemy-owned site touched by our Queen and a training own barracks:
        // candidate must not issue an illegal train or convert either site.
        World w = economyWorld();
        w.cash = 500;
        w.sites[2].hp = 3;  // own barracks still training
        w.sites[4] = {{750, 350}, 4, 50, 100, 2, 2, 1, 0, 0};  // enemy barracks
        w.units[0].p = {750, 350};
        refreshTouch(w);
        Player p;
        Order o = p.play(w);
        requireLegal(w, o, "enemy-owned/training scene");
    }
    {
        // Longer deterministic mixed opening/raid sequence.
        World w = economyWorld();
        w.cash = 420;
        refreshTouch(w);
        Player p;
        for (int turn = 0; turn < 24; ++turn) {
            w.units.erase(
                std::remove_if(w.units.begin(), w.units.end(),
                               [](const Unit& u) {
                                   return u.owner == 1 && u.type == 0;
                               }),
                w.units.end());
            if (turn >= 6 && turn <= 13) {
                const Unit* q = ownQueen(w);
                CHECK(q != nullptr);
                w.units.push_back({{q->p.x + 160, q->p.y}, 1, 0, 20});
            }
            Order o = p.play(w);
            requireLegal(w, o, "24-turn sequence");
            applyPublic(w, o);
        }
    }
}

void testCooldownOnInterruption() {
    World w = economyWorld();
    w.cash = 0;
    refreshTouch(w);
    Player p;
    Order first = p.play(w);
    requireLegal(w, first, "cooldown setup turn 1");
    // The only empty workable site is 4, so the opening pursues it.
    CHECK(first.action.compare(0, 5, "MOVE ") == 0);
    applyPublic(w, first);

    // Turn 2: a Knight inside 200 units interrupts the project and forces
    // abandon()/retreat. This starts the 18-turn failed-project cooldown.
    const Unit* q = ownQueen(w);
    CHECK(q != nullptr);
    w.units.push_back({{q->p.x + 180, q->p.y}, 1, 0, 25});
    refreshTouch(w);
    Order interrupted = p.play(w);
    requireLegal(w, interrupted, "cooldown interruption turn 2");
    CHECK(interrupted.action.compare(0, 6, "BUILD ") != 0);

    // Remove the threat and present the Queen touching the same site 4.
    w.units.erase(
        std::remove_if(w.units.begin(), w.units.end(),
                       [](const Unit& u) { return u.owner == 1 && u.type == 0; }),
        w.units.end());
    w.units[0].p = {750, 350};
    w.sites[4].kind = -1;
    w.sites[4].owner = -1;
    w.sites[4].hp = -1;
    w.sites[4].sub = -1;
    refreshTouch(w);
    CHECK(w.touch == 4);

    for (int i = 0; i < 18; ++i) {
        Order o = p.play(w);
        requireLegal(w, o, "cooldown wait");
        CHECK(o.action.find("BUILD 4 ") == std::string::npos);
    }
    // Cooldown expiry: blocked = interruption_turn + 18, so the next turn may
    // commit and, already touching site 4, constructs immediately.
    Order resumed = p.play(w);
    requireLegal(w, resumed, "cooldown expiry");
    CHECK(resumed.action == "BUILD 4 TOWER");
}

void testTrainingInvariance() {
    // Two independent players fed the same public states agree exactly.
    World a = economyWorld();
    World b = economyWorld();
    a.cash = 300;
    b.cash = 300;
    refreshTouch(a);
    refreshTouch(b);
    Player pa, pb;
    for (int turn = 0; turn < 12; ++turn) {
        a.units[0].p = b.units[0].p;
        refreshTouch(a);
        refreshTouch(b);
        Order oa = pa.play(a);
        Order ob = pb.play(b);
        requireLegal(a, oa, "identical public stream a");
        requireLegal(b, ob, "identical public stream b");
        CHECK(oa.action == ob.action && oa.train == ob.train);
        applyPublic(a, oa);
        applyPublic(b, ob);
    }

    // Different hidden histories (only earlier Queen positions differed, no
    // affordable barracks training occurred), then an identical public state
    // on the same turn must give the same training decision.
    Player pc, pd;
    for (int turn = 0; turn < 4; ++turn) {
        World wc = economyWorld();
        wc.cash = 0;
        wc.sites[2].hp = 5;
        wc.sites[3].hp = 5;
        wc.units[0].p = turn % 2 ? Vec{120, 140} : Vec{100, 100};
        refreshTouch(wc);
        World wd = wc;
        wd.units[0].p = Vec{200.0 + 10.0 * turn, 180};
        refreshTouch(wd);
        Order oc = pc.play(wc);
        Order od = pd.play(wd);
        requireLegal(wc, oc, "history divergence c");
        requireLegal(wd, od, "history divergence d");
        CHECK(oc.train == "TRAIN" && od.train == "TRAIN");
    }
    World same = economyWorld();
    same.cash = 300;
    refreshTouch(same);
    Order oc = pc.play(same);
    Order od = pd.play(same);
    requireLegal(same, oc, "history convergence c");
    requireLegal(same, od, "history convergence d");
    CHECK(oc.train == od.train);

    // A fresh player at the same turn count also matches from the same view.
    Player pe;
    for (int turn = 0; turn < 4; ++turn) {
        World pre = economyWorld();
        pre.cash = 0;
        pre.sites[2].hp = 5;
        pre.sites[3].hp = 5;
        refreshTouch(pre);
        Order o = pe.play(pre);
        requireLegal(pre, o, "fresh pre-roll");
    }
    Order oe = pe.play(same);
    requireLegal(same, oe, "fresh convergence");
    CHECK(oe.train == oc.train);
}

void printSignature() {
    // Deterministic recruitment transcript. The runner compares this stream
    // across CR012_MODE=0/1/2; identical public states must produce identical
    // training commands even if movement/planner actions differ.
    World w = economyWorld();
    w.cash = 300;
    refreshTouch(w);
    Player p;
    for (int turn = 0; turn < 20; ++turn) {
        w.units.erase(
            std::remove_if(w.units.begin(), w.units.end(),
                           [](const Unit& u) {
                               return u.owner == 1 && u.type == 0;
                           }),
            w.units.end());
        if (turn >= 5 && turn <= 10) {
            const Unit* q = ownQueen(w);
            CHECK(q != nullptr);
            w.units.push_back({{q->p.x + 180, q->p.y}, 1, 0, 20});
        }
        Order o = p.play(w);
        requireLegal(w, o, "signature sequence");
        std::cout << "turn " << turn + 1 << " train=" << o.train << "\n";
        applyPublic(w, o);
    }
    for (int cash : {79, 80, 129, 130, 159, 160, 300}) {
        World s = economyWorld();
        s.cash = cash;
        refreshTouch(s);
        Player fp;
        Order o = fp.play(s);
        requireLegal(s, o, "signature threshold");
        std::cout << "cash " << cash << " train=" << o.train << "\n";
    }
}

}  // namespace

int main(int argc, char** argv) {
    if (argc > 1 && std::string(argv[1]) == "--signature") {
        printSignature();
        return 0;
    }
    testLegality();
    testCooldownOnInterruption();
    testTrainingInvariance();
    std::cout << "cr012 candidate smoke: PASS mode=" << CR012_MODE << "\n";
    return 0;
}
