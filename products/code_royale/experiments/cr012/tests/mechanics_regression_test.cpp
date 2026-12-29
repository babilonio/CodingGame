// CR-012 synthetic mechanics regression fixtures.
//
// Target: audited cr011::physics::Game (Gold profile), wrapping cr008/sim.hpp.
// Every expectation below is computed independently from the documented
// Gold rules (turn order, tower range growth, strict <. nearest tie, mine
// demolition before structure actions, spawn offsets, birth sweeps and
// contested-build parity). These are deterministic fixtures for the CR-012
// planner/simulator regression suite, not live-referee measurements.
#include "../../cr011/w0/physics/sim_adapter.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

using cr011::physics::Game;
using cr011::physics::Order;
using cr011::physics::Profile;
using cr011::physics::ProfileSpec;
using cr011::physics::Site;
using cr011::physics::Unit;

#define CHECK(cond)                                                              \
    do {                                                                         \
        if (!(cond)) {                                                           \
            std::cerr << "FAIL " << __FILE__ << ":" << __LINE__ << ": " #cond   \
                      << "\n";                                                   \
            std::exit(1);                                                        \
        }                                                                        \
    } while (0)

namespace {

constexpr double kPi = 3.141592653589793;

Site makeSite(int id, double x, double y, int r, int cap, int gold) {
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

Unit makeUnit(double x, double y, int r, int m, int side, int type, int hp) {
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

ProfileSpec goldSpec() { return cr011::physics::profileSpec(Profile::Gold); }

// Fresh Gold fixture with the random map replaced by one deterministic site.
Game fixtureWithOneSite(Site site) {
    Game g(101, goldSpec());
    g.sites = {site};
    g.q[0].x = 200;
    g.q[0].y = 200;
    g.q[1].x = 1500;
    g.q[1].y = 800;
    g.q[0].hp = 80;
    g.q[1].hp = 80;
    g.gold[0] = 100;
    g.gold[1] = 100;
    return g;
}

int towerRange(int pool, int radius) {
    return static_cast<int>(
        std::sqrt((1000.0 * pool + kPi * radius * radius) / kPi));
}

int towerDamage(int range, int radius, double targetDistance, int targetType) {
    return (targetType == -1 ? 1 : 3) +
           static_cast<int>((range - (targetDistance - radius)) / 200.0);
}

// 1. A newly built tower has zero range on the build turn and shoots only
//    after the first 4-HP decay / range growth step.
void testNewTowerFirstShot() {
    Game g = fixtureWithOneSite(makeSite(0, 500, 500, 70, 1, 200));
    // Own Queen touches site 0 (distance 100 < 70+30+5), enemy Queen is at
    // distance 120 from the site, inside the range it will acquire next turn.
    g.q[0].x = 400;
    g.q[0].y = 500;
    g.q[1].x = 620;
    g.q[1].y = 500;

    g.step({Order{"BUILD 0 TOWER", "TRAIN"}, Order{"WAIT", "TRAIN"}});
    CHECK(g.sites[0].side == 0 && g.sites[0].kind == 1);
    CHECK(g.sites[0].a == 196);  // 200 built, then -4 tower upkeep this turn
    CHECK(g.sites[0].b == 259);  // independently: int(sqrt((1000*196+pi*70^2)/pi))
    CHECK(g.sites[0].b == towerRange(196, 70));
    // First action happened with b == 0: no shot reached the enemy Queen.
    CHECK(g.q[1].hp == 80);
    CHECK(g.q[0].hp == 80);

    g.step({Order{"WAIT", "TRAIN"}, Order{"WAIT", "TRAIN"}});
    // Range 259 reaches distance 120. Damage = 1 + int((259-(120-70))/200)=2.
    const int expectedDamage = towerDamage(259, 70, 120.0, -1);
    CHECK(expectedDamage == 2);
    CHECK(g.q[1].hp == 80 - expectedDamage);
    CHECK(g.q[0].hp == 80);
    CHECK(g.sites[0].a == 192);
    CHECK(g.sites[0].b == 256);
    CHECK(g.sites[0].b == towerRange(192, 70));
}

// 2. Equidistant enemy Knights are a strict-nearest tie: the first unit in
//    creeps[enemy] takes the hit; reversing insertion order switches victim.
void testTiedKnightsNearestTarget() {
    Site tower = makeSite(0, 500, 500, 70, 1, 200);
    tower.kind = 1;
    tower.side = 0;
    tower.a = 500;
    tower.b = 450;

    for (int reverse = 0; reverse < 2; ++reverse) {
        Game g = fixtureWithOneSite(tower);
        Unit left = makeUnit(400, 500, 20, 4, 1, 0, 25);
        Unit right = makeUnit(600, 500, 20, 4, 1, 0, 25);
        if (reverse)
            g.creeps[1] = {left, right};
        else
            g.creeps[1] = {right, left};

        // Both Knights are exactly 100 from the tower, inside range 450.
        const int expectedDamage = towerDamage(450, 70, 100.0, 0);
        CHECK(expectedDamage == 5);
        g.act(g.sites[0]);
        // Only the first tied Knight is damaged; the second is untouched.
        CHECK(g.creeps[1][0].hp == 25 - expectedDamage);
        CHECK(g.creeps[1][1].hp == 25);
        CHECK(g.sites[0].a == 496);
        CHECK(g.sites[0].b == 403);
        CHECK(g.sites[0].b == towerRange(496, 70));
    }
}

// 3. Mine demolition: an enemy Knight (and an enemy Queen) destroys a mine
//    before structure income runs. denied = min(rate, reserve), mine cleared,
//    owner receives no payout.
void testMineDemolition() {
    {
        Game g = fixtureWithOneSite(makeSite(0, 500, 500, 70, 2, 5));
        g.sites[0].side = 1;
        g.sites[0].kind = 0;
        g.sites[0].a = 2;  // income rate
        g.sites[0].gold = 5;
        g.q[0].x = 100;
        g.q[0].y = 100;
        g.q[1].x = 360;
        g.q[1].y = 500;
        // Knight at 410 is 90 from the mine center (strict touch < 95) and
        // exactly 50 from the enemy Queen (no collision push; handily in
        // Knight attack contact < 55 and at stop distance 50 so it stays put).
        g.creeps[0].push_back(makeUnit(410, 500, 20, 4, 0, 0, 25));

        g.step({Order{"WAIT", "TRAIN"}, Order{"WAIT", "TRAIN"}});
        CHECK(g.events[1].demolished == 1);
        CHECK(g.events[0].denied == 2);
        CHECK(g.events[1].paid == 0 && g.events[1].exhausted == 0);
        CHECK(g.gold[1] == 100);
        CHECK(g.sites[0].side == -1 && g.sites[0].kind == -1);
        CHECK(g.sites[0].a == -1 && g.sites[0].b == -1);
        CHECK(g.sites[0].gold == 5);  // reserve remains on the cleared site
        CHECK(g.creeps[0][0].hp == 24);  // one aging HP after action phase
        CHECK(g.events[0].hits == 1 && g.q[1].hp == 79);
    }
    {
        // Queen demolition also happens before structure actions.
        Game g = fixtureWithOneSite(makeSite(0, 500, 500, 70, 2, 5));
        g.sites[0].side = 1;
        g.sites[0].kind = 0;
        g.sites[0].a = 2;
        g.sites[0].gold = 5;
        g.q[0].x = 400;
        g.q[0].y = 500;  // distance 100 < 70+30+5, no collision overlap
        g.q[1].x = 1500;
        g.q[1].y = 800;

        g.step({Order{"WAIT", "TRAIN"}, Order{"WAIT", "TRAIN"}});
        CHECK(g.events[1].demolished == 1);
        CHECK(g.events[0].denied == 2);
        CHECK(g.events[1].paid == 0);
        CHECK(g.gold[1] == 100);
        CHECK(g.sites[0].side == -1 && g.sites[0].kind == -1);
    }
}

// 4. Spawn offsets/direction and collision separation profiles.
void testSpawnAndCollision() {
    // 4a. With zero birth sweeps (test-only explicit spec), raw spawn
    //     positions are (site + (i,i)).towards(enemyQueen, 30), snapped.
    {
        ProfileSpec rawSpec{250, 25, 0, 0, 0};
        Game g(101, rawSpec);
        g.sites = {makeSite(0, 500, 500, 70, 2, 200)};
        g.sites[0].kind = 2;
        g.sites[0].side = 0;
        g.sites[0].b = 0;  // Knight barracks
        g.sites[0].a = 1;  // spawns during structure phase
        g.q[0].x = 100;
        g.q[0].y = 100;
        g.q[1].x = 1000;
        g.q[1].y = 500;
        g.q[0].hp = 80;
        g.q[1].hp = 80;

        g.step({Order{"WAIT", "TRAIN"}, Order{"WAIT", "TRAIN"}});
        CHECK(g.creeps[0].size() == 4);
        const double expected[4][2] = {{530, 500}, {531, 501}, {532, 502},
                                       {533, 503}};
        for (int i = 0; i < 4; ++i) {
            const auto& u = g.creeps[0][static_cast<size_t>(i)];
            CHECK(u.x == expected[i][0] && u.y == expected[i][1]);
            CHECK(u.side == 0 && u.type == 0 && u.hp == 25);
            CHECK(u.r == 20 && u.m == 4 && u.batch_id == 1);
        }
        CHECK(g.events[0].spawned == 1);
        CHECK(g.telemetry.back().spawned_batches.size() == 1);
        CHECK(g.telemetry.back().spawned_batches[0].batch_id == 1);
        CHECK(g.telemetry.back().spawned_batches[0].count == 4);

        // Side 1 uses offset -i and aims at q[0]; the snapped formation is the
        // 180-degree rotation about (960,500) of the side-0 formation.
        Game m(101, rawSpec);
        m.sites = {makeSite(0, 1420, 500, 70, 2, 200)};
        m.sites[0].kind = 2;
        m.sites[0].side = 1;
        m.sites[0].b = 0;
        m.sites[0].a = 1;
        m.q[0].x = 920;
        m.q[0].y = 500;
        m.q[1].x = 1800;
        m.q[1].y = 900;
        m.q[0].hp = 80;
        m.q[1].hp = 80;
        m.step({Order{"WAIT", "TRAIN"}, Order{"WAIT", "TRAIN"}});
        CHECK(m.creeps[1].size() == 4);
        for (int i = 0; i < 4; ++i) {
            const auto& u = m.creeps[1][static_cast<size_t>(i)];
            CHECK(u.x == 1920.0 - expected[i][0]);
            CHECK(u.y == 1000.0 - expected[i][1]);
            CHECK(u.side == 1 && u.type == 0 && u.hp == 25);
            CHECK(u.r == 20 && u.m == 4 && u.batch_id == 1);
        }
    }

    // 4b. Gold applies one birth sweep; Converged applies 999. Both push the
    //     spawned batch clear of the immovable barracks (>= r_site + r_knight),
    //     but only Converged guarantees all pair distances >= 40 after birth.
    {
        auto run = [](Profile profile) {
            Game g(101, cr011::physics::profileSpec(profile));
            g.sites = {makeSite(0, 500, 500, 70, 2, 200)};
            g.sites[0].kind = 2;
            g.sites[0].side = 0;
            g.sites[0].b = 0;
            g.sites[0].a = 1;
            g.q[0].x = 100;
            g.q[0].y = 100;
            g.q[1].x = 1000;
            g.q[1].y = 500;
            g.q[0].hp = 80;
            g.q[1].hp = 80;
            g.step({Order{"WAIT", "TRAIN"}, Order{"WAIT", "TRAIN"}});
            return g;
        };
        Game gold = run(Profile::Gold);
        Game converged = run(Profile::Converged);
        CHECK(gold.creeps[0].size() == 4);
        CHECK(converged.creeps[0].size() == 4);
        // Frozen exact Gold one-pass output (deterministic sequential sweep).
        const double goldXY[4][2] = {{520, 411}, {582, 540},
                                     {562, 433}, {587, 527}};
        for (int i = 0; i < 4; ++i) {
            const auto& u = gold.creeps[0][static_cast<size_t>(i)];
            CHECK(u.x == goldXY[i][0] && u.y == goldXY[i][1]);
            CHECK(u.hp == 25 && u.r == 20 && u.m == 4);
            CHECK(cr011::physics::d2(u, gold.sites[0]) >= 90.0 * 90.0);
        }
        double goldMinPair = 1e30;
        double convMinPair = 1e30;
        for (int i = 0; i < 4; ++i) {
            const auto& uc = converged.creeps[0][static_cast<size_t>(i)];
            CHECK(uc.hp == 25 && uc.r == 20 && uc.m == 4);
            CHECK(cr011::physics::d2(uc, converged.sites[0]) >= 90.0 * 90.0);
            for (int j = i + 1; j < 4; ++j) {
                const auto& ug = gold.creeps[0][static_cast<size_t>(i)];
                const auto& ug2 = gold.creeps[0][static_cast<size_t>(j)];
                const auto& uc2 = converged.creeps[0][static_cast<size_t>(j)];
                goldMinPair = std::min(
                    goldMinPair, std::sqrt(cr011::physics::d2(ug, ug2)));
                convMinPair = std::min(
                    convMinPair, std::sqrt(cr011::physics::d2(uc, uc2)));
            }
        }
        CHECK(goldMinPair < 40.0);       // one pass leaves overlap
        CHECK(convMinPair >= 40.0);      // converged separates the batch
        CHECK(convMinPair > goldMinPair);
    }
}

// 5. Contested build parity: ids[0] == ids[1] invalidates ids[turn % 2], so
//    player 1 - (turn % 2) owns the new tower on both parities.
void testContestedSiteParity() {
    for (int parity = 0; parity < 2; ++parity) {
        Game g = fixtureWithOneSite(makeSite(0, 500, 500, 70, 1, 200));
        g.turn = parity;
        g.q[0].x = 400;
        g.q[0].y = 500;  // both Queens touch site 0 (< 105)
        g.q[1].x = 600;
        g.q[1].y = 500;
        const int winner = 1 - parity;
        const int loser = parity;

        g.step({Order{"BUILD 0 TOWER", "TRAIN"},
                Order{"BUILD 0 TOWER", "TRAIN"}});
        CHECK(g.sites[0].side == winner);
        CHECK(g.sites[0].kind == 1);
        CHECK(g.sites[0].a == 196);
        CHECK(g.sites[0].b == 259);
        CHECK(g.q[0].hp == 80 && g.q[1].hp == 80);  // b==0 on first action
        CHECK(g.telemetry.back().completed_builds.size() == 1);
        const auto& built = g.telemetry.back().completed_builds[0];
        CHECK(built.side == winner && built.site_id == 0 &&
              built.kind == 1 && built.sub == 0);
        CHECK(g.events[winner].build == 1 && g.events[loser].build == -1);

        g.step({Order{"WAIT", "TRAIN"}, Order{"WAIT", "TRAIN"}});
        const int expectedDamage = towerDamage(259, 70, 100.0, -1);
        CHECK(expectedDamage == 2);
        CHECK(g.q[loser].hp == 80 - expectedDamage);
        CHECK(g.q[winner].hp == 80);
        CHECK(g.sites[0].a == 192 && g.sites[0].b == 256);
    }
}

// 6. Close-raid legal build: a Queen touching a neutral site can complete a
//    build while an enemy Knight is already in attack contact; action/build
//    precede movement and combat, and the new tower still has its b==0 first
//    action. Illegal builds (enemy-owned, training barracks) are rejected
//    with warnings and no construction.
void testCloseRaidAndLegalBuild() {
    {
        Game g = fixtureWithOneSite(makeSite(0, 500, 500, 70, 1, 200));
        g.q[0].x = 400;
        g.q[0].y = 500;
        g.q[0].hp = 40;
        g.q[1].x = 1500;
        g.q[1].y = 500;
        // Knight is exactly 50 from the Queen: within attack touch < 55 and
        // at Knight stop distance 50, clear of site collision (> 90).
        g.creeps[1].push_back(makeUnit(350, 500, 20, 4, 1, 0, 25));

        g.step({Order{"BUILD 0 TOWER", "TRAIN"}, Order{"WAIT", "TRAIN"}});
        CHECK(g.sites[0].side == 0 && g.sites[0].kind == 1);
        CHECK(g.sites[0].a == 196 && g.sites[0].b == 259);
        CHECK(g.telemetry.back().completed_builds.size() == 1);
        CHECK(g.telemetry.back().completed_builds[0].site_id == 0);
        // Attack resolves after build: Knight hits Queen once (40 -> 39).
        CHECK(g.q[0].hp == 39 && g.events[1].hits == 1);
        CHECK(g.telemetry.back().batch_engagements.size() == 1);
        CHECK(g.telemetry.back().batch_engagements[0].target_is_queen &&
              g.telemetry.back().batch_engagements[0].actual_damage == 1);
        // New tower had b==0 during its first action; Knight only aged.
        CHECK(g.creeps[1][0].hp == 24);
        CHECK(g.q[1].hp == 80);

        g.step({Order{"WAIT", "TRAIN"}, Order{"WAIT", "TRAIN"}});
        // Knight hits Queen again (39 -> 38), ages 24 -> 23, then tower fires:
        // Knight is 150 from site center; 3 + int((259-(150-70))/200) = 3.
        CHECK(g.q[0].hp == 38);
        CHECK(g.creeps[1][0].hp == 20);
        CHECK(g.sites[0].a == 192 && g.sites[0].b == 256);
    }
    {
        // Enemy-owned site: rejected with warning before enemy tower acts.
        Site enemyTower = makeSite(0, 500, 500, 70, 1, 200);
        enemyTower.side = 1;
        enemyTower.kind = 1;
        enemyTower.a = 1000;
        enemyTower.b = 300;
        Game g = fixtureWithOneSite(enemyTower);
        g.q[0].x = 400;
        g.q[0].y = 500;
        g.q[1].x = 1500;
        g.q[1].y = 500;
        g.step({Order{"BUILD 0 TOWER", "TRAIN"}, Order{"WAIT", "TRAIN"}});
        CHECK(g.events[0].warnings.size() == 1);
        CHECK(g.events[0].warnings[0].find("owned by enemy player") !=
              std::string::npos);
        CHECK(g.events[0].build == -1);
        CHECK(g.sites[0].side == 1 && g.sites[0].kind == 1);
        CHECK(g.sites[0].a == 996);
        CHECK(g.q[0].hp == 78);  // enemy tower damage 1+int((300-30)/200)=2
    }
    {
        // Training barracks cannot be converted; timer still ticks down.
        Site barracks = makeSite(0, 500, 500, 70, 1, 200);
        barracks.side = 0;
        barracks.kind = 2;
        barracks.b = 0;
        barracks.a = 3;
        Game g = fixtureWithOneSite(barracks);
        g.q[0].x = 400;
        g.q[0].y = 500;
        g.q[1].x = 1500;
        g.q[1].y = 500;
        g.step({Order{"BUILD 0 TOWER", "TRAIN"}, Order{"WAIT", "TRAIN"}});
        CHECK(g.events[0].warnings.size() == 1);
        CHECK(g.events[0].warnings[0].find("training is in progress") !=
              std::string::npos);
        CHECK(g.events[0].build == -1);
        CHECK(g.sites[0].kind == 2 && g.sites[0].side == 0);
        CHECK(g.sites[0].a == 2);
        CHECK(g.telemetry.back().completed_builds.empty());
    }
}

}  // namespace

int main() {
    testNewTowerFirstShot();
    testTiedKnightsNearestTarget();
    testMineDemolition();
    testSpawnAndCollision();
    testContestedSiteParity();
    testCloseRaidAndLegalBuild();
    std::cout << "cr012 mechanics regression fixtures: PASS (6 groups)\n";
    return 0;
}
