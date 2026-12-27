// CR-011 Wave 1 · DS-1B — CompactFortressBoss unit, legality, hidden-state,
// multi-TU linkage and deterministic repeat-run tests.
//
// Single-TU strict/ASan build:
//   g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror
//     -Iproducts/code_royale/experiments/cr011/w0
//     products/code_royale/experiments/cr011/w1/fortress/test_fortress.cpp
//     products/code_royale/experiments/cr011/w0/contracts/controls.cpp
//     -o build/cr011/w1/fortress/test_fortress
//
// 2-TU linkage build (this file compiled twice, controls.cpp once):
//   g++ ... -DCR011_FORTRESS_WITH_TU2 -c test_fortress.cpp -o main.o
//   g++ ... -DCR011_FORTRESS_TU2 -c test_fortress.cpp -o tu2.o
//   g++ ... -c w0/contracts/controls.cpp -o controls.o
//   g++ main.o tu2.o controls.o -o test_fortress_2tu
#ifdef CR011_FORTRESS_TU2
#include "compact_fortress.hpp"
namespace cr011 {
Decision cr011_fortress_tu2_probe(const PublicView& view) {
    opponents::fortress::CompactFortressBoss bot;
    return bot.play(view);
}
} // namespace cr011
#else

#include "compact_fortress.hpp"

#include "../../w0/contracts/controls.hpp"
#include "../../w0/contracts/public_view.hpp"
#include "../../w0/physics/sim_adapter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#ifdef CR011_FORTRESS_WITH_TU2
namespace cr011 {
Decision cr011_fortress_tu2_probe(const PublicView& view);
}
#endif

namespace {

using namespace cr011;

int passed = 0;

void check(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error("FAIL: " + message);
    ++passed;
}

PublicSite makeSite(int id, double x, double y, int r, int side = -1,
                    int kind = -1, int gold = 200, int cap = 2,
                    int value = -1, int sub = -1) {
    PublicSite s;
    s.id = id;
    s.x = x;
    s.y = y;
    s.r = r;
    s.gold = gold;
    s.cap = cap;
    s.kind = kind;
    s.side = side;
    s.value = value;
    s.sub = sub;
    return s;
}

PublicUnit makeUnit(double x, double y, int side, int type, int hp) {
    PublicUnit u;
    u.x = x;
    u.y = y;
    u.side = side;
    u.type = type;
    u.hp = hp;
    return u;
}

PublicView makeBaselineView() {
    std::vector<PublicSite> sites;
    sites.push_back(makeSite(0, 420.0, 220.0, 70));
    sites.push_back(makeSite(1, 520.0, 420.0, 70));
    sites.push_back(makeSite(2, 300.0, 520.0, 70));
    sites.push_back(makeSite(3, 225.0, 230.0, 60));
    sites.push_back(makeSite(4, 900.0, 500.0, 75));
    std::vector<PublicUnit> units;
    units.push_back(makeUnit(200.0, 200.0, 0, -1, 60));
    units.push_back(makeUnit(1720.0, 800.0, 1, -1, 60));
    return make_public_view(1, 250, 100, 3, sites, units);
}

void testT1MineAndProtocol() {
    const PublicView view = makeBaselineView();
    opponents::fortress::CompactFortressBoss bot;
    const Decision d = bot.play(view);
    check(d.queen.kind == QueenAction::Kind::Build,
          "T1 touched legal site emits BUILD");
    check(d.queen.building == BuildKind::Mine && d.queen.site == 3,
          "T1 BUILD is MINE on touched site");
    check(view.touched == d.queen.site, "BUILD only on touched site");
    check(d.train.sites.empty(), "T1 has no purchase");
    const std::string qline = format_queen_action(d.queen);
    const std::string tline = format_train_action(d.train);
    QueenAction qp;
    TrainAction tp;
    check(parse_queen_action(qline, qp), "formatted queen action parses");
    check(qp == d.queen, "queen action round-trips exactly");
    check(parse_train_action(tline, tp), "formatted train action parses");
    check(tp == d.train, "train action round-trips exactly");
    check(!format_decision(d).empty(), "format_decision emits two-line protocol");
}

void testNoUntouchedBuild() {
    // touched == -1: policy must move, never emit BUILD.
    PublicView view = makeBaselineView();
    view.touched = -1;
    opponents::fortress::CompactFortressBoss bot;
    const Decision d = bot.play(view);
    check(d.queen.kind != QueenAction::Kind::Build,
          "no BUILD when touched == -1");
    // Touched site owned by enemy: BUILD must not target it.
    PublicView enemyTouched = makeBaselineView();
    enemyTouched.sites[3].side = 1;
    enemyTouched.sites[3].kind = -1;
    opponents::fortress::CompactFortressBoss bot2;
    const Decision d2 = bot2.play(enemyTouched);
    check(d2.queen.kind != QueenAction::Kind::Build,
          "no BUILD on touched enemy-owned site");
    // Touched exhausted site (gold == 0): no mine BUILD.
    PublicView depleted = makeBaselineView();
    depleted.sites[3].gold = 0;
    opponents::fortress::CompactFortressBoss bot3;
    const Decision d3 = bot3.play(depleted);
    check(d3.queen.kind != QueenAction::Kind::Build,
          "no BUILD on depleted touched site");
}

void testKnightOnlyTrain() {
    PublicView view = makeBaselineView();
    view.turn = 40;
    view.remaining = 211;
    view.touched = -1;
    view.gold = 300;
    view.sites.push_back(makeSite(10, 500.0, 300.0, 70, 0, 2, 0, 0, 0, 0));
    view.sites.push_back(makeSite(11, 520.0, 320.0, 70, 0, 2, 0, 0, 0, 1));
    view.sites.push_back(makeSite(12, 540.0, 340.0, 70, 0, 2, 0, 0, 0, 2));
    opponents::fortress::CompactFortressBoss bot;
    const Decision d = bot.play(view);
    check(d.train.sites.size() == 1 && d.train.sites[0] == 10,
          "TRAIN selects only ready Knight barracks");
    check(std::find(d.train.sites.begin(), d.train.sites.end(), 11) ==
              d.train.sites.end(),
          "never trains from Archer barracks");
    check(std::find(d.train.sites.begin(), d.train.sites.end(), 12) ==
              d.train.sites.end(),
          "never trains from Giant barracks");
}

void testThreatResponsiveness() {
    PublicView calm = makeBaselineView();
    calm.turn = 30;
    calm.remaining = 221;
    calm.touched = -1;
    calm.sites.push_back(makeSite(10, 340.0, 300.0, 70, 0, 1, 800, 0, 800, 500));
    opponents::fortress::CompactFortressBoss botCalm;
    const Decision dCalm = botCalm.play(calm);

    PublicView threat = calm;
    threat.units.push_back(makeUnit(260.0, 200.0, 1, 0, 25));
    opponents::fortress::CompactFortressBoss botThreat;
    const Decision dThreat = botThreat.play(threat);
    check(dCalm.queen != dThreat.queen,
          "nearby enemy Knight changes Queen action");
}

void testHiddenStateMutation() {
    std::ifstream in("products/code_royale/experiments/cr011/w0/contracts/calibration.seeds");
    check(static_cast<bool>(in), "calibration seed file opens");
    long long seed = 0;
    check(static_cast<bool>(in >> seed), "first calibration seed reads");
    for (int seat = 0; seat < 2; ++seat) {
        physics::Game clean(seed, physics::Profile::Gold);
        physics::Game mutated(seed, physics::Profile::Gold);
        // Mutate hidden state that PublicView must not expose: enemy gold and
        // a far neutral site's reserve/cap outside the 300-unit visibility ring.
        mutated.gold[1 - seat] += 777;
        int farSite = -1;
        double farD2 = -1.0;
        for (auto& s : mutated.sites) {
            const double d2 = physics::d2(s, mutated.q[seat]);
            if (d2 > farD2) {
                farD2 = d2;
                farSite = s.id;
            }
        }
        check(farSite >= 0 && farD2 >= 90000.0, "far hidden site exists");
        mutated.sites[static_cast<std::size_t>(farSite)].gold += 123;
        mutated.sites[static_cast<std::size_t>(farSite)].cap += 2;
        const PublicView vc0 = observe_public_view(clean, seat);
        const PublicView vm0 = observe_public_view(mutated, seat);
        check(vc0 == vm0, "hidden-state mutation preserves identical PublicView");

        opponents::fortress::CompactFortressBoss botClean;
        opponents::fortress::CompactFortressBoss botMut;
        for (int turn = 0; turn < 25 && !clean.done() && !mutated.done(); ++turn) {
            const PublicView vc = observe_public_view(clean, seat);
            const PublicView vm = observe_public_view(mutated, seat);
            check(vc == vm, "hidden-state public views remain identical");
            const Decision dc = botClean.play(vc);
            const Decision dm = botMut.play(vm);
            check(dc == dm, "hidden-state mutation yields identical decision");
            std::array<physics::Order, 2> orders;
            for (int p = 0; p < 2; ++p) {
                orders[p].action = "WAIT";
                orders[p].train = "TRAIN";
            }
            orders[seat].action = format_queen_action(dc.queen);
            orders[seat].train = format_train_action(dc.train);
            clean.step(orders);
            mutated.step(orders);
        }
        check(clean.q[seat].hp == mutated.q[seat].hp,
              "mutated hidden state does not alter played trajectory");
    }
}

uint64_t digestDecision(uint64_t h, const Decision& d) {
    const std::string text = format_decision(d);
    for (unsigned char c : text) {
        h ^= static_cast<uint64_t>(c);
        h *= 1099511628211ULL;
    }
    return h;
}

struct GameCheck {
    uint64_t digest = 1469598103934665603ULL;
    int purchases = 0;
    int warningsOwn = 0;
    int faultsOwn = 0;
    int buildViolations = 0;
    int knightViolations = 0;
    int finalTurn = 0;
    int ownHp = 0;
    int enemyHp = 0;
};

GameCheck runCheckedGame(long long seed, int seat, ControlId cid,
                         physics::Profile profile) {
    physics::Game game(seed, profile);
    opponents::fortress::CompactFortressBoss bot;
    auto control = make_control(cid);
    GameCheck out;
    while (!game.done()) {
        const int turn = game.turn + 1;
        PublicView vOpp = observe_public_view(game, seat);
        PublicView vCtrl = observe_public_view(game, 1 - seat);
        Decision dOpp = bot.play(vOpp);
        Decision dCtrl = control->play(vCtrl);

        // Protocol formatting exactness.
        QueenAction parsedQueen;
        TrainAction parsedTrain;
        const std::string qline = format_queen_action(dOpp.queen);
        const std::string tline = format_train_action(dOpp.train);
        check(parse_queen_action(qline, parsedQueen) && parsedQueen == dOpp.queen,
              "game decision queen action round-trips");
        check(parse_train_action(tline, parsedTrain) && parsedTrain == dOpp.train,
              "game decision train action round-trips");

        if (dOpp.queen.kind == QueenAction::Kind::Build) {
            if (vOpp.touched != dOpp.queen.site) ++out.buildViolations;
            if (dOpp.queen.building == BuildKind::BarracksArcher ||
                dOpp.queen.building == BuildKind::BarracksGiant)
                ++out.knightViolations;
        }
        for (int id : dOpp.train.sites) {
            const PublicSite* ts = nullptr;
            for (const auto& s : vOpp.sites)
                if (s.id == id) ts = &s;
            if (!ts || ts->side != 0 || ts->kind != 2 || ts->sub != 0 ||
                ts->value != 0)
                ++out.knightViolations;
        }
        if (turn == 1) {
            check(dOpp.queen.kind == QueenAction::Kind::Move ||
                      (dOpp.queen.kind == QueenAction::Kind::Build &&
                       dOpp.queen.building == BuildKind::Mine),
                  "T1 issues mine project action");
        }

        std::array<physics::Order, 2> orders;
        orders[seat].action = qline;
        orders[seat].train = tline;
        orders[1 - seat].action = format_queen_action(dCtrl.queen);
        orders[1 - seat].train = format_train_action(dCtrl.train);
        game.step(orders);
        out.digest = digestDecision(out.digest, dOpp);
        out.warningsOwn += static_cast<int>(game.events[seat].warnings.size());
        const physics::TurnTelemetry& tel = game.telemetry.back();
        for (const auto& p : tel.accepted_purchases) {
            if (p.side != seat) continue;
            ++out.purchases;
            if (p.unit_type != 0) ++out.knightViolations;
        }
    }
    out.faultsOwn = game.fault[seat] ? 1 : 0;
    out.finalTurn = game.turn;
    out.ownHp = game.q[seat].hp;
    out.enemyHp = game.q[1 - seat].hp;
    return out;
}

void testLegalityAcrossControls() {
    std::ifstream in("products/code_royale/experiments/cr011/w0/contracts/calibration.seeds");
    std::vector<long long> seeds;
    long long s = 0;
    while (in >> s && seeds.size() < 2) seeds.push_back(s);
    check(seeds.size() == 2, "two calibration seeds available");
    const std::array<ControlId, 4> controls = {
        ControlId::CR005, ControlId::CR007,
        ControlId::CR008, ControlId::CR010};
    const std::array<physics::Profile, 2> profiles = {
        physics::Profile::Gold, physics::Profile::Converged};
    int totalPurchases = 0;
    int totalWins = 0;
    for (long long seed : seeds) {
        for (ControlId cid : controls) {
            for (physics::Profile profile : profiles) {
                for (int seat = 0; seat < 2; ++seat) {
                    const GameCheck gc = runCheckedGame(seed, seat, cid, profile);
                    check(gc.buildViolations == 0,
                          "BUILD only on touched legal target across games");
                    check(gc.knightViolations == 0,
                          "Knight-only build/train/purchase across games");
                    check(gc.warningsOwn == 0,
                          "zero opponent referee warnings across games");
                    check(gc.faultsOwn == 0,
                          "zero opponent protocol faults across games");
                    totalPurchases += gc.purchases;
                    if (gc.ownHp > gc.enemyHp) ++totalWins;
                }
            }
        }
    }
    check(totalPurchases > 0, "sample matrix produces valid Knight purchases");
    (void)totalWins;
}

void testDeterministicRepeatRun() {
    std::ifstream in("products/code_royale/experiments/cr011/w0/contracts/calibration.seeds");
    long long seed = 0;
    check(static_cast<bool>(in >> seed), "seed reads for determinism test");
    const GameCheck a = runCheckedGame(seed, 0, ControlId::CR005,
                                       physics::Profile::Gold);
    const GameCheck b = runCheckedGame(seed, 0, ControlId::CR005,
                                       physics::Profile::Gold);
    check(a.digest == b.digest, "repeated run produces identical decision digest");
    check(a.finalTurn == b.finalTurn && a.ownHp == b.ownHp &&
              a.enemyHp == b.enemyHp,
          "repeated run produces identical final outcome");
    check(a.purchases == b.purchases, "repeated run produces identical purchases");
}

#ifdef CR011_FORTRESS_WITH_TU2
void testTwoTranslationUnitLinkage() {
    const PublicView view = makeBaselineView();
    opponents::fortress::CompactFortressBoss local;
    const Decision dLocal = local.play(view);
    const Decision dTu2 = cr011_fortress_tu2_probe(view);
    check(dLocal == dTu2, "two-TU probe decision matches local decision");
    auto control = make_control(ControlId::CR005);
    const Decision dCtrl = control->play(view);
    check(dCtrl.queen.kind != QueenAction::Kind::Build ||
              dCtrl.queen.site >= 0,
          "frozen control linked once through controls.cpp");
}
#endif

} // namespace

int main() {
    try {
        testT1MineAndProtocol();
        testNoUntouchedBuild();
        testKnightOnlyTrain();
        testThreatResponsiveness();
        testHiddenStateMutation();
        testLegalityAcrossControls();
        testDeterministicRepeatRun();
#ifdef CR011_FORTRESS_WITH_TU2
        testTwoTranslationUnitLinkage();
#endif
        std::cout << "PASS " << passed << " checks\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
#endif
