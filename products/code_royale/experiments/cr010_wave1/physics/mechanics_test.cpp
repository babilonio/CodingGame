// Mechanics audit for sim_candidate.hpp against the pinned Kotlin referee
// formulas. Compile with -O2 and separately with ASan+UBSan.
#include "sim_candidate.hpp"

#include <cassert>
#include <cmath>
#include <iostream>
#include <vector>

using namespace royale;

static Game fixture() {
    Game g(101);
    g.sites = {
        {{{500, 500}, 70, 0}, 0, 3, 200},
        {{{900, 500}, 70, 0}, 1, 2, 100},
    };
    g.q[0].set({400, 500});
    g.q[1].set({600, 500});
    return g;
}

static void testRandomAndMap() {
    for (int seed : {77, 101, 202, 815234871}) {
        Game a(seed);
        Game b(seed);
        assert(a.sites.size() == 24);
        assert(a.q[0].hp == b.q[0].hp && a.q[1].hp == a.q[0].hp);
        assert(a.q[0].hp >= 25 && a.q[0].hp <= 100 && a.q[0].hp % 5 == 0);
        for (size_t i = 0; i < a.sites.size(); ++i) {
            const auto& x = a.sites[i];
            const auto& y = b.sites[i];
            assert(x.x == y.x && x.y == y.y && x.r == y.r);
            assert(x.cap == y.cap && x.gold == y.gold);
            assert(x.r >= 60 && x.r <= 90);
            assert(x.x >= x.r + 90 && x.x <= 1920 - x.r - 90);
            assert(x.y >= x.r + 90 && x.y <= 1000 - x.r - 90);
            assert(x.x == floor(x.x + 0.5) && x.y == floor(x.y + 0.5));
            for (size_t j = 0; j < a.sites.size(); ++j) {
                if (i == j) continue;
                const auto& z = a.sites[j];
                double rs = x.r + z.r;
                assert(d2(x, z) >= rs * rs);
            }
        }
        for (size_t i = 0; i < a.sites.size(); i += 2) {
            const auto& l = a.sites[i];
            const auto& r = a.sites[i + 1];
            assert(l.x + r.x == 1920 && l.y + r.y == 1000);
            assert(l.r == r.r && l.cap == r.cap && l.gold == r.gold);
        }
    }
}

static void testSnapAndContact() {
    Point p1{2.5, 2.49};
    Point p2{0.5, 1.5};
    assert(p1.snap().x == 3);
    assert(p1.snap().y == 2);
    assert(p2.snap().x == 1 && p2.snap().y == 2);
    Body q;
    q.x = 0;
    q.y = 0;
    q.r = 30;
    q.m = 100;
    Body s;
    s.x = 54.9;
    s.y = 0;
    s.r = 20;
    s.m = 0;
    assert(q.touches(s));
    s.x = 55.0;
    assert(!q.touches(s));
    s.x = 55.1;
    assert(!q.touches(s));
}

static void testCollisionSolver() {
    Body a{{100, 100}, 20, 4}, b{{100, 100}, 30, 100}, c{{40, 100}, 20, 4};
    vector<Body*> cluster{&a, &b, &c};
    assert(sweep(cluster));
    assert(std::abs(a.x - 59.452663) < 1e-5);
    assert(std::abs(b.x - 104.443787) < 1e-5);
    assert(std::abs(c.x - 17.452663) < 1e-5);
    b.set({0, 0});
    assert(b.x > 102);
    // Sites are immutable and use the two-body gap of 20 in map building.
    Body s1{{300, 300}, 60, 0}, s2{{320, 300}, 60, 0};
    vector<Body*> sites{&s1, &s2};
    assert(sweep(sites));
    assert(std::abs(s1.x - 230) < 1e-9 && std::abs(s2.x - 390) < 1e-9);
}

static void testContestedBuildsAndTouching() {
    for (int parity : {0, 1}) {
        auto g = fixture();
        g.turn = parity;
        g.step({Order{"BUILD 0 TOWER"}, Order{"BUILD 0 TOWER"}});
        assert(g.sites[0].side == 1 - parity);
        assert(g.sites[0].kind == 1 && g.sites[0].a == 196);
        assert(g.q[0].hp == 80 && g.q[1].hp == 80);
    }
}

static void testCommandsTrainingAndFaults() {
    {
        auto g = fixture();
        g.q[1].set({1300, 500});
        g.build(0, g.sites[0], "BARRACKS-KNIGHT");
        g.build(0, g.sites[1], "BARRACKS-ARCHER");
        for (const char* bad : {"TRAIN 0 0", "TRAIN 0 1"}) {
            g.step({Order{"MOVE 350 500", bad}, Order{}});
            assert(!g.fault[0] && g.events[0].warnings.size() == 1);
            assert(g.gold[0] == 100 && !g.sites[0].a && !g.sites[1].a);
        }
        g.q[0].set({400, 500});
        g.gold[0] = 300;
        g.step({Order{"BUILD 0 MINE", "TRAIN 0"}, Order{"WAIT", "TRAIN 0"}});
        assert(g.gold[0] == 220);
        assert(g.sites[0].kind == 2 && g.sites[0].a == 4);
        assert(g.events[0].warnings.size() == 1);
        assert(g.events[1].warnings.size() == 1);
        g.step({Order{"WAIT", "TRAIN 1 0"}, Order{}});
        assert(g.gold[0] == 220 && !g.sites[1].a);
        for (int i = 0; i < 3; ++i) g.step({});
        assert(g.creeps[0].size() == 4);
        for (const auto& u : g.creeps[0]) {
            assert(u.hp == 25);
            assert(d2(u, g.sites[0]) >= 89 * 89);
        }
        g.step({});
        for (const auto& u : g.creeps[0]) assert(u.hp == 24);
        g.step({Order{"WAIT", "TRAIN 999"}, Order{}});
        assert(g.done() && g.score(0) == -1 && g.q[0].hp > 0);
    }
}

static void testMineExhaustionAndDemolition() {
    {
        auto g = fixture();
        g.q[1].set({1000, 500});
        g.sites[0].gold = 4;
        for (int i = 0; i < 2; ++i) g.step({Order{"BUILD 0 MINE"}, Order{}});
        assert(g.gold[0] == 103 && g.sites[0].gold == 1);
        g.q[1].set({600, 500});
        g.step({Order{}, Order{}});
        assert(g.events[0].demolished);
        assert(g.sites[0].gold == 1 && g.sites[0].kind == -1);
        g.q[1].set({1000, 500});
        g.build(0, g.sites[0], "MINE");
        g.step({Order{"BUILD 0 MINE"}, Order{}});
        assert(g.gold[0] == 104 && g.events[0].exhausted);
        assert(g.sites[0].kind == -1);
    }
}

static void testTowerAndGiant() {
    {
        auto g = fixture();
        g.q[1].set({1000, 500});
        g.build(0, g.sites[0], "TOWER");
        g.creeps[1].push_back({{{560, 500}, 20, 4}, 1, 0, 25});
        g.step({Order{}, Order{}});
        // The new tower has attackRadius 0 on its first action; aging still hits.
        assert(g.creeps[1][0].hp == 24);
        assert(g.sites[0].a == 196);
        int expected = int(sqrt((1000 * 196 + 3.141592653589793 * 70 * 70) /
                                3.141592653589793));
        assert(g.sites[0].b == expected);
        // On its second action it fires from the previous range, then aging hits.
        g.step({Order{}, Order{}});
        // Creep is at 440 after movement; shotDistance = 60-70 < 0.
        int dmg = 3 + int((expected - (60.0 - 70.0)) / 200);
        assert(g.creeps[1][0].hp == 24 - dmg - 1);
        // Giant deals 80 to the first touching enemy tower in site order.
        g.build(1, g.sites[1], "TOWER");
        g.sites[1].a = 300;
        g.sites[1].b = 200;
        g.creeps[1].clear();
        g.creeps[0].push_back({{{900, 590}, 40, 20}, 0, 2, 200});
        g.q[1].set({1400, 500});
        g.step({Order{}, Order{}});
        // Giant busts the site-1 tower by 80, then tower decay removes 4.
        assert(g.sites[1].a == 216);
    }
    {
        auto g = fixture();
        g.q[1].set({1000, 500});
        g.build(0, g.sites[0], "TOWER");
        g.sites[0].a = 780;
        g.sites[0].b = 470;
        g.build(0, g.sites[0], "TOWER");
        assert(g.sites[0].a == 800);
        g.q[1].set({600, 500});
        g.step({Order{}, Order{}});
        // No enemy creep exists: the tower fires on the enemy queen.
        int qdmg = 1 + int((470 - (100.0 - 70.0)) / 200);
        assert(g.q[1].hp == 80 - qdmg);
        assert(g.sites[0].a == 796);
    }
}

static void testMovementAndAttacks() {
    {
        auto g = fixture();
        g.sites.clear();
        g.q[0].set({200, 200});
        g.q[1].set({500, 200});
        g.creeps[0].push_back({{{400, 200}, 20, 4}, 0, 0, 25});
        g.step({Order{}, Order{}});
        // Knight advances in 20-unit fifths, collides with the queen at <50,
        // attacks at <55, and ages by 1.
        assert(g.creeps[0][0].x >= 445 && g.creeps[0][0].x <= 460);
        assert(g.q[1].hp == 79);
        assert(g.creeps[0][0].hp == 24);
    }
    {
        auto g = fixture();
        g.sites.clear();
        g.q[0].set({1000, 500});
        g.q[1].set({1500, 500});
        // Archer with no enemy creeps follows its own queen (stop 255).
        g.q[0].set({1500, 500});
        g.q[1].set({1800, 900});
        g.creeps[0].push_back({{{1200, 500}, 25, 9}, 0, 1, 45});
        g.step({Order{}, Order{}});
        assert(g.creeps[0][0].x == 1245);
        assert(g.creeps[0][0].hp == 44);
    }
    {
        auto g = fixture();
        g.sites.clear();
        g.q[0].set({1000, 500});
        g.q[1].set({1500, 500});
        g.creeps[0].push_back({{{1100, 500}, 25, 9}, 0, 1, 45});
        g.creeps[1].push_back({{{1045, 500}, 20, 4}, 1, 0, 25});
        g.step({Order{}, Order{}});
        // Enemy knight within 50 of queen 0 is stationary; archer hits for 2.
        assert(g.creeps[1][0].hp == 22);
        assert(g.creeps[0][0].hp == 44);
        assert(g.q[0].hp == 79);
    }
    {
        auto g = fixture();
        g.sites.clear();
        g.q[0].set({100, 100});
        g.q[1].set({1800, 900});
        g.creeps[0].push_back({{{500, 500}, 40, 20}, 0, 2, 200});
        Site enemyTower;
        enemyTower.x = 940; enemyTower.y = 500; enemyTower.r = 60; enemyTower.m = 0;
        enemyTower.id = 0; enemyTower.cap = 1; enemyTower.gold = 200;
        g.sites.push_back(enemyTower);
        g.sites[0].side = 1;
        g.sites[0].kind = 1;
        g.sites[0].a = 500;
        g.sites[0].b = 300;
        g.step({Order{}, Order{}});
        // Giant moves 5*10 = 50 toward the enemy tower.
        assert(g.creeps[0][0].x == 550);
        assert(g.creeps[0][0].hp == 199);
    }
}

static void testObservationVisibilityAndTouched() {
    {
        auto g = fixture();
        g.sites = {
            {{{200, 200}, 60, 0}, 0, 2, 150, 0, 0, 1, -1},
            {{{550, 200}, 60, 0}, 1, 2, 150, -1, -1, -1, -1},
            {{{700, 200}, 60, 0}, 2, 2, 150, -1, -1, -1, -1},
            {{{250, 200}, 60, 0}, 3, 2, 150, 0, 0, 2, -1},
        };
        g.q[0].set({300, 200});
        vector<Site> seen;
        vector<Unit> units;
        g.observe(0, [&](auto s) { seen.push_back(s); },
                  [&](auto u) { units.push_back(u); });
        assert(seen.size() == 4);
        // Own mine keeps rate; visible empty site keeps reserve; far sites hide.
        assert(seen[0].a == 1 && seen[0].gold == 150);
        assert(seen[1].kind == -1 && seen[1].gold == 150);  // 250 away
        assert(seen[2].gold == -1 && seen[2].cap == -1);    // 400 away
        assert(seen[3].a == 2);
        g.q[0].set({395, 500});
        assert(g.touched(0) == -1);
        // Two touching sites produce -1 (singleOrNull).
        g.sites = {
            {{{500, 500}, 70, 0}, 0, 2, 100, 0, 0, 1, -1},
            {{{504, 500}, 70, 0}, 1, 2, 100, -1, -1, -1, -1},
        };
        g.q[0].set({400, 500});
        assert(g.touched(0) == -1);
    }
}

static void testProfileAndEndConditions() {
    assert(liveGold.turns == 250 && liveGold.knight == 25);
    assert(pinned.turns == 200 && pinned.knight == 30);
    auto g = fixture();
    g.turn = 249;
    g.step({Order{}, Order{}});
    assert(g.done());
    auto h = fixture();
    h.q[0].hp = h.q[1].hp = 0;
    assert(h.done());
    h.q[0].hp = 10;
    h.q[1].hp = 10;
    h.fault[0] = true;
    assert(h.score(0) == -1 && h.score(1) == 10);
}

int main() {
    testRandomAndMap();
    testSnapAndContact();
    testCollisionSolver();
    testContestedBuildsAndTouching();
    testCommandsTrainingAndFaults();
    testMineExhaustionAndDemolition();
    testTowerAndGiant();
    testMovementAndAttacks();
    testObservationVisibilityAndTouched();
    testProfileAndEndConditions();
    std::cout << "mechanics_test: OK\n";
    return 0;
}
