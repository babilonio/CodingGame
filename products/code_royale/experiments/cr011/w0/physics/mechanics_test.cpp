// CR-011 Wave 0 mechanics, parity, symmetry and determinism tests.
// Compile with strict C++17 flags and separately with ASan+UBSan.
#include "sim_adapter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

using cr011::physics::Body;
using cr011::physics::Displacement;
using cr011::physics::Events;
using cr011::physics::Game;
using cr011::physics::Order;
using cr011::physics::Point;
using cr011::physics::Profile;
using cr011::physics::Site;
using cr011::physics::Unit;

#define CHECK(cond)                                                              \
    do {                                                                         \
        if (!(cond)) {                                                           \
            std::cerr << "FAIL line " << __LINE__ << ": " #cond << "\n";         \
            std::exit(1);                                                        \
        }                                                                        \
    } while (0)

static Site makeSite(int id, double x, double y, int r, int cap, int gold) {
    Site s{};
    s.x = x;
    s.y = y;
    s.r = r;
    s.m = 0;
    s.id = id;
    s.cap = cap;
    s.gold = gold;
    s.side = -1;
    s.kind = -1;
    s.a = -1;
    s.b = -1;
    return s;
}

static Unit makeUnit(double x, double y, int r, int m, int side, int type, int hp) {
    Unit u{};
    u.x = x;
    u.y = y;
    u.r = r;
    u.m = m;
    u.side = side;
    u.type = type;
    u.hp = hp;
    return u;
}

static Game fixtureWithSpec(const cr011::physics::ProfileSpec& spec) {
    Game g(101, spec);
    g.sites = {
        makeSite(0, 500, 500, 70, 3, 200),
        makeSite(1, 900, 500, 70, 2, 100),
    };
    g.q[0].x = 400;
    g.q[0].y = 500;
    g.q[1].x = 600;
    g.q[1].y = 500;
    g.q[0].hp = 80;
    g.q[1].hp = 80;
    g.gold[0] = 100;
    g.gold[1] = 100;
    return g;
}

static Game pinnedFixture() { return fixtureWithSpec(cr011::physics::pinnedSpec()); }
static Game profileFixture(Profile p) { return fixtureWithSpec(cr011::physics::profileSpec(p)); }

template <class A, class B>
static bool sameUnit(const A& a, const B& b) {
    return a.x == b.x && a.y == b.y && a.r == b.r && a.m == b.m &&
           a.side == b.side && a.type == b.type && a.hp == b.hp;
}

template <class A, class B>
static bool sameSite(const A& a, const B& b) {
    return a.x == b.x && a.y == b.y && a.r == b.r && a.m == b.m &&
           a.id == b.id && a.cap == b.cap && a.gold == b.gold &&
           a.side == b.side && a.kind == b.kind && a.a == b.a && a.b == b.b;
}

template <class A, class B>
static bool sameEvents(const A& a, const B& b) {
    return a.warnings == b.warnings && a.attempted == b.attempted &&
           a.bought == b.bought && a.spent == b.spent &&
           a.spawned == b.spawned && a.hits == b.hits &&
           a.demolished == b.demolished && a.exhausted == b.exhausted &&
           a.denied == b.denied && a.travel == b.travel &&
           a.build == b.build && a.site == b.site && a.repair == b.repair &&
           a.paid == b.paid && a.purchases[0] == b.purchases[0] &&
           a.purchases[1] == b.purchases[1] &&
           a.purchases[2] == b.purchases[2];
}

template <class A, class B>
static bool sameState(const A& a, const B& b) {
    if (a.turn != b.turn || a.gold[0] != b.gold[0] || a.gold[1] != b.gold[1] ||
        a.fault[0] != b.fault[0] || a.fault[1] != b.fault[1] ||
        a.stable != b.stable || a.sites.size() != b.sites.size() ||
        !sameEvents(a.events[0], b.events[0]) ||
        !sameEvents(a.events[1], b.events[1]) ||
        !sameUnit(a.q[0], b.q[0]) || !sameUnit(a.q[1], b.q[1]))
        return false;
    for (int p = 0; p < 2; ++p) {
        if (a.creeps[p].size() != b.creeps[p].size()) return false;
        for (size_t i = 0; i < a.creeps[p].size(); ++i)
            if (!sameUnit(a.creeps[p][i], b.creeps[p][i])) return false;
    }
    for (size_t i = 0; i < a.sites.size(); ++i)
        if (!sameSite(a.sites[i], b.sites[i])) return false;
    return true;
}

static std::string stateKey(const Game& g) {
    std::ostringstream out;
    out << std::setprecision(17);
    out << g.turn << "|" << g.gold[0] << "," << g.gold[1] << "|"
        << g.fault[0] << g.fault[1] << "|";
    for (int p = 0; p < 2; ++p) {
        out << g.q[p].x << "," << g.q[p].y << "," << g.q[p].hp << ";";
        for (const auto& u : g.creeps[p])
            out << u.x << "," << u.y << "," << u.side << "," << u.type << ","
                << u.hp << ";";
        out << "/";
    }
    for (const auto& s : g.sites)
        out << s.x << "," << s.y << "," << s.side << "," << s.kind << "," << s.a
            << "," << s.b << "," << s.gold << ";";
    return out.str();
}

static void testKotlinPinnedMap() {
    const auto spec = cr011::physics::pinnedSpec();
    CHECK(spec.turns == 200 && spec.knightHP == 30 && spec.birthPasses == 999);
    CHECK(cr011::physics::profileSpec(Profile::Gold).turns == 250);
    CHECK(cr011::physics::profileSpec(Profile::Gold).knightHP == 25);
    CHECK(cr011::physics::profileSpec(Profile::Gold).birthPasses == 1);
    CHECK(cr011::physics::profileSpec(Profile::Converged).birthPasses == 999);
    CHECK(cr011::physics::effectiveSeed48(12345) == 12345);
    CHECK(cr011::physics::effectiveSeed48((1LL << 48) + 12345) == 12345);
    Profile parsed = Profile::Gold;
    CHECK(cr011::physics::parseProfile("drift_b", parsed) && parsed == Profile::DriftB);
    CHECK(!cr011::physics::parseProfile("unknown", parsed));

    for (int seed : {77, 101, 202, 815234871}) {
        Game a(seed, spec);
        Game b(seed, spec);
        CHECK(a.sites.size() == 24);
        CHECK(a.q[0].hp == b.q[0].hp && a.q[1].hp == a.q[0].hp);
        CHECK(a.q[0].hp >= 25 && a.q[0].hp <= 100 && a.q[0].hp % 5 == 0);
        for (size_t i = 0; i < a.sites.size(); ++i) {
            const auto& x = a.sites[i];
            const auto& y = b.sites[i];
            CHECK(x.x == y.x && x.y == y.y && x.r == y.r);
            CHECK(x.cap == y.cap && x.gold == y.gold);
            CHECK(x.r >= 60 && x.r <= 90);
            CHECK(x.x >= x.r + 90 && x.x <= 1920 - x.r - 90);
            CHECK(x.y >= x.r + 90 && x.y <= 1000 - x.r - 90);
            CHECK(x.x == std::floor(x.x + 0.5));
            CHECK(x.y == std::floor(x.y + 0.5));
            for (size_t j = 0; j < a.sites.size(); ++j) {
                if (i == j) continue;
                const auto& z = a.sites[j];
                double rs = x.r + z.r;
                CHECK(cr011::physics::d2(x, z) >= rs * rs);
            }
        }
        for (size_t i = 0; i < a.sites.size(); i += 2) {
            const auto& left = a.sites[i];
            const auto& right = a.sites[i + 1];
            CHECK(left.x + right.x == 1920 && left.y + right.y == 1000);
            CHECK(left.r == right.r && left.cap == right.cap && left.gold == right.gold);
        }
    }
}

static void testSnapAndStrictContact() {
    Point p1{2.5, 2.49};
    Point p2{0.5, 1.5};
    Point p3{3.5, 4.5};
    CHECK(p1.snap().x == 3 && p1.snap().y == 2);
    CHECK(p2.snap().x == 1 && p2.snap().y == 2);
    CHECK(p3.snap().x == 4 && p3.snap().y == 5);

    Body q{};
    q.x = 0;
    q.y = 0;
    q.r = 30;
    q.m = 100;
    Body s{};
    s.y = 0;
    s.r = 20;
    s.m = 0;
    s.x = 54.9;
    CHECK(q.touches(s));
    s.x = 54.999;
    CHECK(q.touches(s));
    s.x = 55.0;
    CHECK(!q.touches(s));
    s.x = 55.1;
    CHECK(!q.touches(s));

    // Build contact uses the same strict < r1+r2+5 threshold.
    auto g = pinnedFixture();
    g.q[0].y = 500;
    g.q[0].x = 395;  // distance 105 from site 0 radius 70 + queen 30 + 5
    CHECK(g.touched(0) == -1);
    g.q[0].x = 395.1;
    CHECK(g.touched(0) == 0);
    // Two touched sites produce singleOrNull -> -1.
    g.sites.push_back(makeSite(2, 392, 500, 70, 1, 100));
    g.q[0].x = 400;
    g.q[0].y = 500;  // distance 100 to both site 0 (500) and site 2 (392)
    CHECK(g.touched(0) == -1);
}

static void testCollisionPushShares() {
    Body a{{100, 100}, 20, 4};
    Body b{{100, 100}, 30, 100};
    Body c{{40, 100}, 20, 4};
    std::vector<Body*> cluster{&a, &b, &c};
    CHECK(cr011::physics::sweep(cluster));
    CHECK(std::abs(a.x - 59.452663) < 1e-5);
    CHECK(std::abs(b.x - 104.443787) < 1e-5);
    CHECK(std::abs(c.x - 17.452663) < 1e-5);
    b.set({0, 0});
    CHECK(b.x > 102);

    Body s1 = makeSite(0, 300, 300, 60, 1, 100);
    Body s2 = makeSite(1, 320, 300, 60, 1, 100);
    std::vector<Body*> immovable{&s1, &s2};
    CHECK(cr011::physics::sweep(immovable));
    CHECK(std::abs(s1.x - 230) < 1e-9 && std::abs(s2.x - 390) < 1e-9);

    // Knight/Queen separation weights are 4:100 plus 1 unit each.
    Body knight{{500, 500}, 20, 4};
    Body queen{{540, 500}, 30, 100};
    std::vector<Body*> pair{&knight, &queen};
    CHECK(cr011::physics::sweep(pair));
    double overlap = 50.0 - 40.0;
    double wa = 100.0 / 104.0;
    double wb = 4.0 / 104.0;
    CHECK(std::abs(knight.x - (500 - (wa * overlap + 1))) < 1e-9);
    CHECK(std::abs(queen.x - (540 + (wb * overlap + 1))) < 1e-9);
}

static void testContestedBuildsAndTower() {
    for (int parity : {0, 1}) {
        auto g = pinnedFixture();
        g.turn = parity;
        g.step({Order{"BUILD 0 TOWER"}, Order{"BUILD 0 TOWER"}});
        CHECK(g.sites[0].side == 1 - parity);
        CHECK(g.sites[0].kind == 1 && g.sites[0].a == 196);
        CHECK(g.sites[0].b == 259);  // sqrt((1000*196 + pi*70^2)/pi)
        CHECK(g.q[0].hp == 80 && g.q[1].hp == 80);
        g.sites[0].a = 780;
        g.build(1 - parity, g.sites[0], "TOWER");
        CHECK(g.sites[0].a == 800);
        g.step({});
        CHECK(g.q[parity].hp == 78 && g.sites[0].a == 796);
    }

    // Tower damage includes site radius; decay removes 4 HP per action.
    {
        auto g = pinnedFixture();
        g.sites[0].kind = 1;
        g.sites[0].side = 0;
        g.sites[0].a = 500;
        g.sites[0].b = 450;
        g.q[1].x = 800;  // 300 from site center (site radius 70, queen 30)
        g.q[1].y = 500;
        g.step({});
        CHECK(g.q[1].hp == 78);  // 1 + int((450 - (300 - 70)) / 200) = 2
        CHECK(g.sites[0].a == 496);
        g.sites[0].a = 4;
        g.sites[0].b = 450;
        g.step({});
        CHECK(g.q[1].hp == 76);
        CHECK(g.sites[0].kind == -1);
    }

    // Newly built tower has zero range on its first action; growth caps at 800.
    {
        auto g = pinnedFixture();
        g.q[1].x = 1000;
        g.build(0, g.sites[0], "TOWER");
        constexpr double pi = 3.141592653589793;
        g.creeps[1].push_back(makeUnit(560, 500, 20, 4, 1, 0, 25));
        g.step({});
        CHECK(g.creeps[1][0].hp == 24);  // aging only
        CHECK(g.sites[0].a == 196);
        int expected = static_cast<int>(
            std::sqrt((1000 * 196 + pi * 70 * 70) / pi));
        CHECK(g.sites[0].b == expected);
        g.step({});
        int dmg = 3 + static_cast<int>((expected - (std::sqrt(60.0 * 60.0) - 70.0)) / 200);
        CHECK(g.creeps[1][0].hp == 24 - dmg - 1);
        g.sites[0].a = 780;
        g.build(0, g.sites[0], "TOWER");
        CHECK(g.sites[0].a == 800);
    }
}

static void testTrainingSpawningAndProfiles() {
    auto g = pinnedFixture();
    g.q[1].x = 1300;
    g.build(0, g.sites[0], "BARRACKS-KNIGHT");
    g.build(0, g.sites[1], "BARRACKS-ARCHER");
    for (const char* bad : {"TRAIN 0 0", "TRAIN 0 1"}) {
        g.step({Order{"MOVE 350 500", bad}, Order{}});
        CHECK(!g.fault[0] && g.events[0].warnings.size() == 1);
        CHECK(g.gold[0] == 100 && !g.sites[0].a && !g.sites[1].a);
    }
    g.q[0].x = 400;
    g.q[0].y = 500;
    g.gold[0] = 300;
    g.step({Order{"BUILD 0 MINE", "TRAIN 0"}, Order{"WAIT", "TRAIN 0"}});
    CHECK(g.gold[0] == 220);
    CHECK(g.sites[0].kind == 2 && g.sites[0].a == 4);
    CHECK(g.events[0].warnings.size() == 1 && g.events[1].warnings.size() == 1);
    g.step({Order{"WAIT", "TRAIN 1 0"}, Order{}});
    CHECK(g.gold[0] == 220 && !g.sites[1].a);
    for (int i = 0; i < 3; ++i) g.step({});
    CHECK(g.creeps[0].size() == 4);
    for (const auto& u : g.creeps[0]) {
        CHECK(u.hp == 30);  // pinned Kotlin Knight HP
        CHECK(cr011::physics::d2(u, g.sites[0]) >= 89 * 89);
    }
    for (size_t i = 0; i < g.creeps[0].size(); ++i)
        for (size_t j = i + 1; j < g.creeps[0].size(); ++j)
            CHECK(cr011::physics::d2(g.creeps[0][i], g.creeps[0][j]) >= 38 * 38);
    g.step({});
    CHECK(g.creeps[0][0].hp == 29);
    g.step({Order{"WAIT", "TRAIN 999"}, Order{}});
    CHECK(g.done() && g.score(0) == -1 && g.q[0].hp > 0);

    // Gold profile uses 25 Knight HP and one post-birth sweep; Converged
    // uses 999 sweeps and fully separates the batch at birth.
    auto gold = profileFixture(Profile::Gold);
    gold.q[1].x = 1300;
    gold.build(0, gold.sites[0], "BARRACKS-KNIGHT");
    gold.gold[0] = 300;
    gold.step({Order{"WAIT", "TRAIN 0"}, Order{}});
    for (int i = 0; i < 4; ++i) gold.step({});
    CHECK(gold.creeps[0].size() == 4);
    for (const auto& u : gold.creeps[0]) CHECK(u.hp == 25);
    auto converged = profileFixture(Profile::Converged);
    converged.q[1].x = 1300;
    converged.build(0, converged.sites[0], "BARRACKS-KNIGHT");
    converged.gold[0] = 300;
    converged.step({Order{"WAIT", "TRAIN 0"}, Order{}});
    for (int i = 0; i < 4; ++i) converged.step({});
    CHECK(converged.creeps[0].size() == 4);
    for (size_t i = 0; i < converged.creeps[0].size(); ++i)
        for (size_t j = i + 1; j < converged.creeps[0].size(); ++j)
            CHECK(cr011::physics::d2(converged.creeps[0][i], converged.creeps[0][j]) >=
                  38 * 38);
}

static void testMineTowerDemolitionOrdering() {
    {
        auto g = pinnedFixture();
        g.q[1].x = 1000;
        g.sites[0].gold = 4;
        for (int i = 0; i < 2; ++i) g.step({Order{"BUILD 0 MINE"}, Order{}});
        CHECK(g.gold[0] == 103 && g.sites[0].gold == 1);
        g.q[1].x = 600;
        g.step({});
        CHECK(g.events[0].demolished && g.sites[0].gold == 1 &&
              g.sites[0].kind == -1);
        g.q[1].x = 1000;
        g.build(0, g.sites[0], "MINE");
        g.step({Order{"BUILD 0 MINE"}, Order{}});
        CHECK(g.gold[0] == 104 && g.events[0].exhausted &&
              g.sites[0].kind == -1);
    }

    // Attack/demolition happens before structure actions; dead creeps remain
    // eligible tower targets until the post-structure cleanup.
    {
        auto g = pinnedFixture();
        g.build(0, g.sites[0], "TOWER");
        g.sites[0].a = 76;
        g.sites[0].b = 170;
        g.creeps[1].push_back(makeUnit(500, 610, 40, 20, 1, 2, 200));
        g.step({});
        CHECK(g.sites[0].kind == -1 && g.creeps[1][0].hp == 196);
        g.build(0, g.sites[0], "TOWER");
        g.sites[0].b = 260;
        g.creeps[1][0].hp = 1;
        g.step({});
        CHECK(g.creeps[1].empty() && g.q[1].hp == 80);
    }

    // Structures act in site order: lower site id spawns its batch first.
    {
        auto g = pinnedFixture();
        g.q[0].x = 100;
        g.q[0].y = 100;
        g.q[1].x = 1800;
        g.q[1].y = 900;
        g.sites[0].kind = 2;
        g.sites[0].side = 0;
        g.sites[0].b = 0;
        g.sites[0].a = 1;
        g.sites[1].kind = 2;
        g.sites[1].side = 0;
        g.sites[1].b = 0;
        g.sites[1].a = 1;
        g.step({});
        CHECK(g.creeps[0].size() == 8);
        for (int i = 0; i < 4; ++i)
            CHECK(cr011::physics::d2(g.creeps[0][i], g.sites[0]) <
                  cr011::physics::d2(g.creeps[0][i], g.sites[1]));
        for (int i = 4; i < 8; ++i)
            CHECK(cr011::physics::d2(g.creeps[0][i], g.sites[1]) <
                  cr011::physics::d2(g.creeps[0][i], g.sites[0]));
    }
}

static void testMovementAttacksAndVisibility() {
    {
        auto g = pinnedFixture();
        g.sites.clear();
        g.q[0].x = 200;
        g.q[0].y = 200;
        g.q[1].x = 500;
        g.q[1].y = 200;
        g.creeps[0].push_back(makeUnit(400, 200, 20, 4, 0, 0, 25));
        g.step({Order{}, Order{}});
        CHECK(g.creeps[0][0].x >= 445 && g.creeps[0][0].x <= 460);
        CHECK(g.q[1].hp == 79);
        CHECK(g.creeps[0][0].hp == 24);
    }
    {
        auto g = pinnedFixture();
        g.sites.clear();
        g.q[0].x = 1500;
        g.q[0].y = 500;
        g.q[1].x = 1800;
        g.q[1].y = 900;
        g.creeps[0].push_back(makeUnit(1200, 500, 25, 9, 0, 1, 45));
        g.step({Order{}, Order{}});
        CHECK(g.creeps[0][0].x == 1245);
        CHECK(g.creeps[0][0].hp == 44);
    }
    {
        auto g = pinnedFixture();
        g.sites.clear();
        g.q[0].x = 1000;
        g.q[0].y = 500;
        g.q[1].x = 1500;
        g.q[1].y = 500;
        g.creeps[0].push_back(makeUnit(1100, 500, 25, 9, 0, 1, 45));
        g.creeps[1].push_back(makeUnit(1045, 500, 20, 4, 1, 0, 25));
        g.step({Order{}, Order{}});
        CHECK(g.creeps[1][0].hp == 22);
        CHECK(g.creeps[0][0].hp == 44);
        CHECK(g.q[0].hp == 79);
    }
    {
        auto g = pinnedFixture();
        g.sites.clear();
        g.q[0].x = 100;
        g.q[0].y = 100;
        g.q[1].x = 1800;
        g.q[1].y = 900;
        g.creeps[0].push_back(makeUnit(500, 500, 40, 20, 0, 2, 200));
        Site enemyTower = makeSite(0, 940, 500, 60, 1, 200);
        g.sites.push_back(enemyTower);
        g.sites[0].side = 1;
        g.sites[0].kind = 1;
        g.sites[0].a = 500;
        g.sites[0].b = 300;
        g.step({Order{}, Order{}});
        CHECK(g.creeps[0][0].x == 550);
        CHECK(g.creeps[0][0].hp == 199);
    }
    {
        auto g = pinnedFixture();
        g.sites = {
            makeSite(0, 200, 200, 60, 2, 150),
            makeSite(1, 550, 200, 60, 2, 150),
            makeSite(2, 700, 200, 60, 2, 150),
            makeSite(3, 250, 200, 60, 2, 150),
        };
        g.sites[0].side = 0;
        g.sites[0].kind = 0;
        g.sites[0].a = 1;
        g.sites[3].side = 0;
        g.sites[3].kind = 0;
        g.sites[3].a = 2;
        g.q[0].x = 300;
        g.q[0].y = 200;
        std::vector<Site> seen;
        std::vector<Unit> units;
        g.observe(0, [&](auto s) { seen.push_back(s); },
                  [&](auto u) { units.push_back(u); });
        CHECK(seen.size() == 4);
        CHECK(seen[0].id == 0 && seen[1].id == 1 && seen[2].id == 2 &&
              seen[3].id == 3);
        CHECK(seen[0].a == 1 && seen[0].gold == 150);
        CHECK(seen[1].kind == -1 && seen[1].gold == 150);  // 250 away
        CHECK(seen[2].gold == -1 && seen[2].cap == -1);    // 400 away
        CHECK(seen[3].a == 2);

        // Strict visibility boundary: < 300 visible, == 300 hidden.
        auto h = pinnedFixture();
        h.sites = {makeSite(0, 400, 500, 20, 2, 100),
                   makeSite(1, 699, 500, 20, 2, 100),
                   makeSite(2, 700, 500, 20, 2, 100),
                   makeSite(3, 1500, 500, 20, 2, 100)};
        h.sites[0].side = 0;  // own site remains visible at any distance
        h.sites[0].kind = 0;
        h.sites[0].a = 2;
        h.q[0].x = 400;
        h.q[0].y = 500;
        std::vector<Site> observed;
        h.observe(0, [&](auto s) { observed.push_back(s); }, [&](Unit) {});
        CHECK(observed[0].gold == 100 && observed[0].a == 2);
        CHECK(observed[1].gold == 100);
        CHECK(observed[2].gold == -1 && observed[2].cap == -1);
        CHECK(observed[3].gold == -1 && observed[3].cap == -1);

        // Public observation ordering is creeps[0], q[0], creeps[1], q[1].
        h.q[0].x = 400;
        h.q[1].x = 420;
        h.creeps[0] = {makeUnit(410, 500, 20, 4, 0, 0, 11),
                       makeUnit(415, 500, 20, 4, 0, 0, 12)};
        h.creeps[1] = {makeUnit(425, 500, 20, 4, 1, 0, 13)};
        std::vector<Unit> ordered;
        h.observe(0, [&](Site) {}, [&](auto u) { ordered.push_back(u); });
        CHECK(ordered.size() == 5);
        CHECK(ordered[0].hp == 11 && ordered[1].hp == 12);
        CHECK(ordered[2].type == -1 && ordered[2].hp == h.q[0].hp);
        CHECK(ordered[3].hp == 13);
        CHECK(ordered[4].type == -1 && ordered[4].hp == h.q[1].hp);
    }
}

static void testEndConditionsAndSnap() {
    auto g = pinnedFixture();
    g.q[0].hp = 10;
    g.q[1].hp = 10;
    g.fault[0] = true;
    CHECK(g.score(0) == -1 && g.score(1) == 10);
    g.fault[0] = false;
    g.turn = 199;
    CHECK(!g.done());
    g.step({});
    CHECK(g.turn == 200);
    CHECK(g.done());
    auto gold = profileFixture(Profile::Gold);
    gold.turn = 249;
    gold.step({});
    CHECK(gold.done());
    // End-of-turn snap applies to every body.
    auto h = pinnedFixture();
    h.q[0].x = 400.4;
    h.q[0].y = 500.6;
    h.step({Order{"WAIT"}, Order{"WAIT"}});
    for (const auto& s : h.sites) {
        CHECK(s.x == std::floor(s.x + 0.5) && s.y == std::floor(s.y + 0.5));
    }
    for (int p = 0; p < 2; ++p)
        for (const auto& u : h.creeps[p])
            CHECK(u.x == std::floor(u.x + 0.5) && u.y == std::floor(u.y + 0.5));
    CHECK(h.q[0].x == std::floor(h.q[0].x + 0.5));
    CHECK(h.q[0].y == std::floor(h.q[0].y + 0.5));
}

// Deterministic command generator for parity streams.
struct CommandGenerator {
    uint64_t state;
    explicit CommandGenerator(int64_t seed)
        : state(static_cast<uint64_t>(seed) + 12345) {}
    uint64_t next() {
        state = state * 6364136223846793005ULL + 1442695040888963407ULL;
        return state >> 11;
    }
    template <class G>
    Order makeOrder(const G& g, int p) {
        Order order;
        order.action = "WAIT";
        order.train = "TRAIN";
        int touched = g.touched(p);
        uint64_t r = next();
        if (touched >= 0 && (r % 100) < 75) {
            static const char* types[] = {
                "MINE", "TOWER", "BARRACKS-KNIGHT", "BARRACKS-KNIGHT",
                "BARRACKS-ARCHER", "BARRACKS-GIANT"};
            const char* type = types[next() % 6];
            order.action = "BUILD " + std::to_string(touched) + " " + type;
        } else if ((r % 100) < 95) {
            const Site& s = g.sites[next() % g.sites.size()];
            int x = static_cast<int>(s.x) + static_cast<int>(next() % 81) - 40;
            int y = static_cast<int>(s.y) + static_cast<int>(next() % 81) - 40;
            x = std::clamp(x, 30, 1890);
            y = std::clamp(y, 30, 970);
            order.action = "MOVE " + std::to_string(x) + " " + std::to_string(y);
        }
        std::vector<int> ready;
        for (const auto& s : g.sites)
            if (s.side == p && s.kind == 2 && !s.a) ready.push_back(s.id);
        if (!ready.empty() && (next() % 100) < 80) {
            size_t choices = 1 + (next() % std::min<size_t>(2, ready.size()));
            for (size_t k = 0; k < choices; ++k) {
                size_t idx = (next() + k) % ready.size();
                order.train += " " + std::to_string(ready[idx]);
            }
        }
        return order;
    }
};

static void testExactParityWithCr008() {
    const std::array<int, 6> seeds = {101, 202, 173993932, 815234871, 952683306,
                                      202612271};
    struct Case {
        Profile profile;
        cr011::physics::ProfileSpec spec;
    };
    const std::array<Case, 2> cases = {{{Profile::Gold, cr011::physics::profileSpec(Profile::Gold)},
                                        {Profile::Converged,
                                         cr011::physics::profileSpec(Profile::Converged)}}};
    long long spawned = 0;
    long long warnings = 0;
    for (const auto& c : cases) {
        for (int seed : seeds) {
            royale::Game ref(seed, royale::Profile{c.spec.turns, c.spec.knightHP,
                                                   c.spec.birthPasses});
            Game adapter(seed, c.profile);
            CHECK(sameState(adapter, ref));
            CommandGenerator cmd(static_cast<int64_t>(seed) * 17 + 3);
            for (int turn = 0; turn < 180 && !ref.done(); ++turn) {
                std::array<Order, 2> orders{cmd.makeOrder(ref, 0),
                                            cmd.makeOrder(ref, 1)};
                adapter.step(orders);
                ref.step(orders);
                CHECK(adapter.turn == ref.turn);
                CHECK(sameState(adapter, ref));
                CHECK(adapter.score(0) == ref.score(0) &&
                      adapter.score(1) == ref.score(1));
                CHECK(adapter.done() == ref.done());
                for (int p = 0; p < 2; ++p) {
                    spawned += adapter.events[p].spawned;
                    warnings += static_cast<long long>(adapter.events[p].warnings.size());
                }
            }
            CHECK(sameState(adapter, ref));
        }
    }
    // Ensure the command streams exercised births and referee warnings.
    CHECK(spawned > 0);
    CHECK(warnings > 0);
}

static Game symmetricFixture(int seed, Profile profile) {
    Game g(seed, profile);
    g.sites = {
        makeSite(0, 500, 500, 70, 3, 200),
        makeSite(1, 1420, 500, 70, 3, 200),
    };
    g.q[0].x = 400;
    g.q[0].y = 500;
    g.q[1].x = 1520;
    g.q[1].y = 500;
    g.q[0].hp = 80;
    g.q[1].hp = 80;
    g.gold[0] = 200;
    g.gold[1] = 200;
    return g;
}

static void checkMirroredPair(const Game& a, const Game& b) {
    CHECK(a.sites.size() == 2 && b.sites.size() == 2);
    CHECK(a.q[0].hp == b.q[1].hp && a.q[1].hp == b.q[0].hp);
    CHECK(a.q[0].x + b.q[1].x == 1920 && a.q[0].y + b.q[1].y == 1000);
    CHECK(a.q[1].x + b.q[0].x == 1920 && a.q[1].y + b.q[0].y == 1000);
    for (int i = 0; i < 2; ++i) {
        int j = 1 - i;
        CHECK(a.sites[i].x + b.sites[j].x == 1920);
        CHECK(a.sites[i].y + b.sites[j].y == 1000);
        CHECK(a.sites[i].r == b.sites[j].r);
        CHECK(a.sites[i].kind == b.sites[j].kind);
        CHECK(a.sites[i].a == b.sites[j].a);
        CHECK(a.sites[i].side == -1 ? b.sites[j].side == -1
                                    : b.sites[j].side == 1 - a.sites[i].side);
    }
    CHECK(a.creeps[0].size() == b.creeps[1].size());
    CHECK(a.creeps[1].size() == b.creeps[0].size());
    for (int p = 0; p < 2; ++p) {
        for (size_t i = 0; i < a.creeps[p].size(); ++i) {
            const auto& u = a.creeps[p][i];
            const auto& v = b.creeps[1 - p][i];
            CHECK(u.hp == v.hp && u.type == v.type);
            CHECK(u.x + v.x == 1920 && u.y + v.y == 1000);
        }
    }
}

// Exact 180-degree self-mirror check for a single two-sided symmetric game.
static bool selfMirrored(const Game& g) {
    if (g.sites.size() != 2) return false;
    const Site& sa = g.sites[0];
    const Site& sb = g.sites[1];
    if (sa.x + sb.x != 1920 || sa.y + sb.y != 1000 || sa.r != sb.r ||
        sa.kind != sb.kind || sa.a != sb.a || sa.b != sb.b)
        return false;
    if (sa.side == -1) {
        if (sb.side != -1) return false;
    } else if (sb.side != 1 - sa.side) {
        return false;
    }
    if (g.q[0].hp != g.q[1].hp) return false;
    if (g.q[0].x + g.q[1].x != 1920 || g.q[0].y + g.q[1].y != 1000)
        return false;
    if (g.creeps[0].size() != g.creeps[1].size()) return false;
    for (size_t i = 0; i < g.creeps[0].size(); ++i) {
        const auto& u = g.creeps[0][i];
        const auto& v = g.creeps[1][i];
        if (u.hp != v.hp || u.type != v.type || u.batch_id != v.batch_id)
            return false;
        if (u.x + v.x != 1920 || u.y + v.y != 1000) return false;
    }
    return true;
}

static void checkSelfMirrored(const Game& g) {
    CHECK(selfMirrored(g));
}

// Rotational fairness: play one profile's active spawn sequence from seat 0
// on site 0 and its 180-degree rotated seat-1 mirror on site 1. The complete
// game states must be exact rotated mirrors after every turn.
static void runMirrorPair(int seed, Profile profile) {
    Game a = symmetricFixture(seed, profile);
    Game b = symmetricFixture(seed, profile);
    checkMirroredPair(a, b);
    for (int turn = 0; turn < 8; ++turn) {
        if (turn == 0) {
            a.step({Order{"BUILD 0 BARRACKS-KNIGHT"}, Order{}});
            b.step({Order{}, Order{"BUILD 1 BARRACKS-KNIGHT"}});
        } else if (turn == 1) {
            a.step({Order{"WAIT", "TRAIN 0"}, Order{}});
            b.step({Order{}, Order{"WAIT", "TRAIN 1"}});
        } else {
            a.step({Order{}, Order{}});
            b.step({Order{}, Order{}});
        }
        checkMirroredPair(a, b);
    }
}

static std::string runSpawnOnly(int seed, Profile profile) {
    Game g = symmetricFixture(seed, profile);
    for (int turn = 0; turn < 10; ++turn) {
        if (turn == 0) {
            g.step({Order{"BUILD 0 BARRACKS-KNIGHT"},
                    Order{"BUILD 1 BARRACKS-KNIGHT"}});
        } else if (turn == 1) {
            g.step({Order{"WAIT", "TRAIN 0"}, Order{"WAIT", "TRAIN 1"}});
        } else {
            g.step({Order{}, Order{}});
        }
    }
    return stateKey(g);
}

static std::string runDeterministicStream(int seed, Profile profile) {
    Game g(seed, profile);
    CommandGenerator cmd(static_cast<int64_t>(seed) * 13 + 7);
    for (int turn = 0; turn < 80 && !g.done(); ++turn) {
        std::array<Order, 2> orders{cmd.makeOrder(g, 0), cmd.makeOrder(g, 1)};
        g.step(orders);
    }
    return stateKey(g);
}

static void testDriftDeterminismSymmetryAndDifference() {
    const std::array<Profile, 4> profiles = {Profile::Gold, Profile::Converged,
                                             Profile::DriftA, Profile::DriftB};
    for (Profile profile : profiles) {
        for (int seed : {101, 952683306}) {
            runMirrorPair(seed, profile);
            CHECK(runSpawnOnly(seed, profile) == runSpawnOnly(seed, profile));
        }
        CHECK(runDeterministicStream(101, profile) ==
              runDeterministicStream(101, profile));
        // Perturbation contract: deterministic zero for gold/converged;
        // mirrored 180-degree displacement for the drift profiles.
        for (int turn : {0, 5, 19}) {
            for (int event = 0; event < 8; ++event) {
                auto spec = cr011::physics::profileSpec(profile);
                uint64_t seed48 = cr011::physics::effectiveSeed48(952683306);
                Displacement a = cr011::physics::spawnPerturbation(
                    seed48, 0, turn, event, spec.spawnJitterPx, spec.driftDomain);
                Displacement b = cr011::physics::spawnPerturbation(
                    seed48, 1, turn, event, spec.spawnJitterPx, spec.driftDomain);
                if (spec.spawnJitterPx == 0) {
                    CHECK(a.dx == 0 && a.dy == 0 && b.dx == 0 && b.dy == 0);
                } else {
                    CHECK(a.dx != 0 && a.dy != 0);
                    CHECK(b.dx == -a.dx && b.dy == -a.dy);
                    CHECK(std::abs(a.dx) == spec.spawnJitterPx);
                    CHECK(std::abs(a.dy) == spec.spawnJitterPx);
                }
            }
        }
    }
    // Every key component affects the drift displacement.
    auto specA = cr011::physics::profileSpec(Profile::DriftA);
    auto disp = [&](uint64_t seed, int seat, int turn, int event) {
        return cr011::physics::spawnPerturbation(
            seed, seat, turn, event, specA.spawnJitterPx, specA.driftDomain);
    };
    uint64_t s0 = cr011::physics::effectiveSeed48(101);
    uint64_t s1 = cr011::physics::effectiveSeed48(202);
    bool seedDiff = false, turnDiff = false, eventDiff = false;
    for (int turn = 0; turn < 16; ++turn) {
        for (int event = 0; event < 16; ++event) {
            Displacement a = disp(s0, 0, turn, event);
            Displacement s = disp(s1, 0, turn, event);
            Displacement t = disp(s0, 0, turn + 1, event);
            Displacement e = disp(s0, 0, turn, event + 1);
            if (a.dx != s.dx || a.dy != s.dy) seedDiff = true;
            if (a.dx != t.dx || a.dy != t.dy) turnDiff = true;
            if (a.dx != e.dx || a.dy != e.dy) eventDiff = true;
        }
    }
    CHECK(seedDiff && turnDiff && eventDiff);

    // The drift profiles must be non-degenerate: each differs from gold and
    // from the other on real spawn streams.
    std::string goldKey = runSpawnOnly(101, Profile::Gold);
    std::string convKey = runSpawnOnly(101, Profile::Converged);
    std::string aKey = runSpawnOnly(101, Profile::DriftA);
    std::string bKey = runSpawnOnly(101, Profile::DriftB);
    CHECK(aKey != goldKey);
    CHECK(bKey != goldKey);
    CHECK(aKey != bKey);
    CHECK(convKey != goldKey);
}

static void testDriftAstraMirrorReproducer() {
    for (Profile profile : {Profile::DriftA, Profile::DriftB}) {
        // Exact Astra reproducer: mirrored Knight barracks on T1, TRAIN on T2,
        // WAIT through T40 in a two-game seat-swapped pair.
        Game a = symmetricFixture(1, profile);
        Game b = symmetricFixture(1, profile);
        checkMirroredPair(a, b);
        for (int turn = 0; turn < 40; ++turn) {
            if (turn == 0) {
                a.step({Order{"BUILD 0 BARRACKS-KNIGHT"}, Order{}});
                b.step({Order{}, Order{"BUILD 1 BARRACKS-KNIGHT"}});
            } else if (turn == 1) {
                a.step({Order{"WAIT", "TRAIN 0"}, Order{}});
                b.step({Order{}, Order{"WAIT", "TRAIN 1"}});
            } else {
                a.step({Order{}, Order{}});
                b.step({Order{}, Order{}});
            }
            checkMirroredPair(a, b);
        }

        // Same reproducer with both seats active in one game: simultaneous
        // spawns and opposing Queen contact must stay exact 180-degree mirrors.
        Game g = symmetricFixture(1, profile);
        for (int turn = 0; turn < 40; ++turn) {
            if (turn == 0) {
                g.step({Order{"BUILD 0 BARRACKS-KNIGHT"},
                        Order{"BUILD 1 BARRACKS-KNIGHT"}});
            } else if (turn == 1) {
                g.step({Order{"WAIT", "TRAIN 0"}, Order{"WAIT", "TRAIN 1"}});
            } else {
                g.step({Order{}, Order{}});
            }
            checkSelfMirrored(g);
        }
    }
}

static void testDriftMirroredStress1000() {
    for (Profile profile : {Profile::DriftA, Profile::DriftB}) {
        int asymmetric = 0;
        int contacted = 0;
        for (int seed = 1; seed <= 1000; ++seed) {
            Game g = symmetricFixture(seed, profile);
            g.gold[0] = 2000;
            g.gold[1] = 2000;
            bool ok = true;
            bool hit = false;
            for (int turn = 1; turn <= 45 && !g.done(); ++turn) {
                std::array<Order, 2> orders{};
                if (turn == 1) {
                    orders[0].action = "BUILD 0 BARRACKS-KNIGHT";
                    orders[1].action = "BUILD 1 BARRACKS-KNIGHT";
                } else {
                    bool ready =
                        g.sites.size() == 2 && g.sites[0].kind == 2 &&
                        g.sites[1].kind == 2 && g.sites[0].a == 0 &&
                        g.sites[1].a == 0 && g.gold[0] >= 80 &&
                        g.gold[1] >= 80;
                    if (ready) {
                        orders[0].train = "TRAIN 0";
                        orders[1].train = "TRAIN 1";
                    }
                }
                g.step(orders);
                if (g.q[0].hp < 80 || g.q[1].hp < 80) hit = true;
                if (!selfMirrored(g)) {
                    ok = false;
                    break;
                }
            }
            if (!ok) ++asymmetric;
            if (hit) ++contacted;
        }
        CHECK(asymmetric == 0);
        CHECK(contacted > 0);
    }
}

static void testDriftSeed71CoincidentKnights() {
    for (Profile profile : {Profile::DriftA, Profile::DriftB}) {
        Game a = symmetricFixture(71, profile);
        Game b = symmetricFixture(71, profile);
        Game g = symmetricFixture(71, profile);
        for (int turn = 0; turn < 20; ++turn) {
            if (turn == 0) {
                a.step({Order{"BUILD 0 BARRACKS-KNIGHT"}, Order{}});
                b.step({Order{}, Order{"BUILD 1 BARRACKS-KNIGHT"}});
                g.step({Order{"BUILD 0 BARRACKS-KNIGHT"},
                        Order{"BUILD 1 BARRACKS-KNIGHT"}});
            } else if (turn == 1) {
                a.step({Order{"WAIT", "TRAIN 0"}, Order{}});
                b.step({Order{}, Order{"WAIT", "TRAIN 1"}});
                g.step({Order{"WAIT", "TRAIN 0"}, Order{"WAIT", "TRAIN 1"}});
            } else {
                a.step({Order{}, Order{}});
                b.step({Order{}, Order{}});
                g.step({Order{}, Order{}});
            }
            checkMirroredPair(a, b);
            checkSelfMirrored(g);
            if (turn + 1 >= 6) {
                CHECK(a.creeps[0].size() == 4 && b.creeps[1].size() == 4);
                CHECK(g.creeps[0].size() == 4 && g.creeps[1].size() == 4);
            }
        }
    }
}

static void testTelemetryBatchIdentityAndOverkill() {
    // Batch identity: monotonic per-side IDs on accepted purchases, stamped
    // onto every spawned unit, completed builds recorded, batch end on death.
    {
        auto g = fixtureWithSpec(cr011::physics::profileSpec(Profile::Gold));
        g.q[0].x = 400;
        g.q[0].y = 500;
        g.q[1].x = 800;
        g.q[1].y = 500;
        g.gold[0] = 1000;
        g.gold[1] = 1000;
        g.step({Order{"BUILD 0 BARRACKS-KNIGHT"},
                Order{"BUILD 1 BARRACKS-KNIGHT"}});
        CHECK(g.telemetry.size() == 1);
        CHECK(g.telemetry[0].turn == 1);
        CHECK(g.telemetry[0].completed_builds.size() == 2);
        CHECK(g.telemetry[0].completed_builds[0].side == 0 &&
              g.telemetry[0].completed_builds[0].site_id == 0 &&
              g.telemetry[0].completed_builds[0].kind == 2 &&
              g.telemetry[0].completed_builds[0].sub == 0);
        CHECK(g.telemetry[0].completed_builds[1].side == 1 &&
              g.telemetry[0].completed_builds[1].site_id == 1 &&
              g.telemetry[0].completed_builds[1].kind == 2 &&
              g.telemetry[0].completed_builds[1].sub == 0);
        g.step({Order{"WAIT", "TRAIN 0"}, Order{"WAIT", "TRAIN 1"}});
        CHECK(g.telemetry.size() == 2);
        CHECK(g.telemetry[1].accepted_purchases.size() == 2);
        const auto& p0 = g.telemetry[1].accepted_purchases[0];
        const auto& p1 = g.telemetry[1].accepted_purchases[1];
        CHECK(p0.side == 0 && p0.site_id == 0 && p0.unit_type == 0 &&
              p0.batch_id == 1 && p0.cost == 80);
        CHECK(p1.side == 1 && p1.site_id == 1 && p1.unit_type == 0 &&
              p1.batch_id == 1 && p1.cost == 80);
        for (int i = 0; i < 4; ++i) g.step({Order{}, Order{}});
        CHECK(g.telemetry.size() == 6);
        CHECK(g.telemetry[5].spawned_batches.size() == 2);
        CHECK(g.telemetry[5].spawned_batches[0].side == 0 &&
              g.telemetry[5].spawned_batches[0].batch_id == 1 &&
              g.telemetry[5].spawned_batches[0].unit_type == 0 &&
              g.telemetry[5].spawned_batches[0].count == 4);
        CHECK(g.telemetry[5].spawned_batches[1].side == 1 &&
              g.telemetry[5].spawned_batches[1].batch_id == 1 &&
              g.telemetry[5].spawned_batches[1].unit_type == 0 &&
              g.telemetry[5].spawned_batches[1].count == 4);
        CHECK(g.creeps[0].size() == 4 && g.creeps[1].size() == 4);
        for (const auto& u : g.creeps[0])
            CHECK(u.batch_id == 1 && u.hp == 25);
        for (const auto& u : g.creeps[1])
            CHECK(u.batch_id == 1 && u.hp == 25);
        // Monotonic next batch per side.
        g.gold[0] = 1000;
        g.gold[1] = 1000;
        g.step({Order{"WAIT", "TRAIN 0"}, Order{"WAIT", "TRAIN 1"}});
        CHECK(g.telemetry.back().accepted_purchases.size() == 2);
        CHECK(g.telemetry.back().accepted_purchases[0].batch_id == 2);
        CHECK(g.telemetry.back().accepted_purchases[1].batch_id == 2);
        // Kill one unit: batch remains active.
        g.creeps[0][0].hp = 0;
        g.step({Order{}, Order{}});
        CHECK(g.telemetry.back().batch_ended.empty());
        // Kill the remaining units: batch 1 ends cleanly, batch 2 still alive.
        for (auto& u : g.creeps[0]) u.hp = 0;
        g.step({Order{}, Order{}});
        CHECK(g.telemetry.back().batch_ended.size() == 1);
        CHECK(g.telemetry.back().batch_ended[0].side == 0 &&
              g.telemetry.back().batch_ended[0].batch_id == 1 &&
              g.telemetry.back().batch_ended[0].unit_type == 0);
    }

    // Overkill on an already-depleted Queen records strictly max(0, pre-post).
    {
        auto g = fixtureWithSpec(cr011::physics::profileSpec(Profile::Gold));
        g.sites.clear();
        g.q[0].x = 100;
        g.q[0].y = 100;
        g.q[1].x = 500;
        g.q[1].y = 500;
        g.q[1].hp = 1;
        Unit k1 = makeUnit(554, 500, 20, 4, 0, 0, 25);
        Unit k2 = makeUnit(446, 500, 20, 4, 0, 0, 25);
        k1.batch_id = 7;
        k2.batch_id = 7;
        g.creeps[0] = {k1, k2};
        g.step({Order{}, Order{}});
        CHECK(g.q[1].hp == 0);
        int totalDamage = 0;
        int zeroHits = 0;
        bool sawQueen = false;
        for (const auto& e : g.telemetry.back().batch_engagements) {
            if (!e.target_is_queen) continue;
            sawQueen = true;
            CHECK(e.side == 0 && e.batch_id == 7 && e.unit_type == 0);
            CHECK(e.actual_damage >= 0);
            totalDamage += e.actual_damage;
            if (e.actual_damage == 0) ++zeroHits;
        }
        CHECK(sawQueen);
        CHECK(totalDamage == 1);
        CHECK(zeroHits >= 1);
        CHECK(g.telemetry.back().queen_hp_before[1] == 1);
        CHECK(g.telemetry.back().queen_hp_after[1] == 0);
        CHECK(g.telemetry.back().actual_terminal_turn == 1);
    }

    // P1.7: Giant tower overkill records clamped actual damage = max(0, pre) - max(0, post).
    {
        auto g = fixtureWithSpec(cr011::physics::profileSpec(Profile::Gold));
        g.sites.clear();
        Site tower{};
        tower.x = 500;
        tower.y = 500;
        tower.r = 70;
        tower.m = 0;
        tower.id = 0;
        tower.cap = 1;
        tower.gold = 200;
        tower.kind = 1;
        tower.side = 1;
        tower.a = 12;
        tower.b = 250;
        g.sites.push_back(tower);
        g.q[0].x = 100;
        g.q[0].y = 100;
        g.q[1].x = 1800;
        g.q[1].y = 850;
        Unit g1 = makeUnit(386, 500, 40, 20, 0, 2, 200);
        Unit g2 = makeUnit(614, 500, 40, 20, 0, 2, 200);
        g1.batch_id = 3;
        g2.batch_id = 4;
        g.creeps[0] = {g1, g2};
        g.step({Order{}, Order{}});
        std::vector<int> dmg;
        for (const auto& e : g.telemetry.back().batch_engagements) {
            if (!e.target_is_queen && e.unit_type == 2) dmg.push_back(e.actual_damage);
        }
        CHECK(dmg.size() == 2);
        CHECK(dmg[0] == 12);
        CHECK(dmg[1] == 0);
    }
    {
        auto g = fixtureWithSpec(cr011::physics::profileSpec(Profile::Gold));
        g.sites.clear();
        Site tower{};
        tower.x = 500;
        tower.y = 500;
        tower.r = 70;
        tower.m = 0;
        tower.id = 0;
        tower.cap = 1;
        tower.gold = 200;
        tower.kind = 1;
        tower.side = 1;
        tower.a = 30;
        tower.b = 250;
        g.sites.push_back(tower);
        g.q[0].x = 100;
        g.q[0].y = 100;
        g.q[1].x = 1800;
        g.q[1].y = 850;
        Unit g1 = makeUnit(386, 500, 40, 20, 0, 2, 200);
        g1.batch_id = 5;
        g.creeps[0] = {g1};
        g.step({Order{}, Order{}});
        std::vector<int> dmg;
        for (const auto& e : g.telemetry.back().batch_engagements) {
            if (!e.target_is_queen && e.unit_type == 2) dmg.push_back(e.actual_damage);
        }
        CHECK(dmg.size() == 1);
        CHECK(dmg[0] == 30);
    }
}

static void testDriftMatchesGoldInitialMap() {
    auto checkOpeningsMatch = [](int seed) {
        Game gold(seed, Profile::Gold);
        for (Profile profile : {Profile::DriftA, Profile::DriftB}) {
            Game d(seed, profile);
            CHECK(d.sites.size() == gold.sites.size());
            CHECK(d.q[0].hp == gold.q[0].hp && d.q[1].hp == gold.q[1].hp);
            CHECK(d.q[0].x == gold.q[0].x && d.q[0].y == gold.q[0].y);
            CHECK(d.q[1].x == gold.q[1].x && d.q[1].y == gold.q[1].y);
            for (size_t i = 0; i < gold.sites.size(); ++i) {
                CHECK(d.sites[i].x == gold.sites[i].x);
                CHECK(d.sites[i].y == gold.sites[i].y);
                CHECK(d.sites[i].r == gold.sites[i].r);
                CHECK(d.sites[i].cap == gold.sites[i].cap);
                CHECK(d.sites[i].gold == gold.sites[i].gold);
            }
            for (int seat = 0; seat < 2; ++seat) {
                std::vector<std::string> gSites, dSites;
                gold.observe(seat,
                             [&](const royale::Site& s) {
                                 gSites.push_back(std::to_string(s.id) + "," +
                                                  std::to_string(s.gold) + "," +
                                                  std::to_string(s.cap) + "," +
                                                  std::to_string(s.kind) + "," +
                                                  std::to_string(s.side) + "," +
                                                  std::to_string(s.a) + "," +
                                                  std::to_string(s.b));
                             },
                             [](const Unit&) {});
                d.observe(seat,
                          [&](const royale::Site& s) {
                              dSites.push_back(std::to_string(s.id) + "," +
                                               std::to_string(s.gold) + "," +
                                               std::to_string(s.cap) + "," +
                                               std::to_string(s.kind) + "," +
                                               std::to_string(s.side) + "," +
                                               std::to_string(s.a) + "," +
                                               std::to_string(s.b));
                          },
                          [](const Unit&) {});
                CHECK(dSites == gSites);
            }
        }
    };
    for (int seed = 1; seed <= 1000; ++seed) checkOpeningsMatch(seed);
    for (int seed : {13, 662, 952683306, 202612271}) checkOpeningsMatch(seed);
}

int main() {
    testKotlinPinnedMap();
    testSnapAndStrictContact();
    testCollisionPushShares();
    testContestedBuildsAndTower();
    testTrainingSpawningAndProfiles();
    testMineTowerDemolitionOrdering();
    testMovementAttacksAndVisibility();
    testEndConditionsAndSnap();
    testExactParityWithCr008();
    testDriftDeterminismSymmetryAndDifference();
    testDriftAstraMirrorReproducer();
    testDriftMirroredStress1000();
    testDriftSeed71CoincidentKnights();
    testDriftMatchesGoldInitialMap();
    testTelemetryBatchIdentityAndOverkill();
    std::cout << "mechanics_test: OK (all Kotlin-pinned, parity, symmetry, "
                 "determinism, telemetry and drift checks passed)\n";
    return 0;
}
