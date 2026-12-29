// CR-011 Wave 1 DS-1D unit, hidden-state, behavior and determinism tests.
//
// Linked with test_counter_tu2.cpp and w0/contracts/controls.cpp exactly once.
#include "counter_opponents.hpp"

#include "../../w0/contracts/controls.hpp"
#include "../../w0/physics/sim_adapter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iostream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

std::string counter_tu2_decision(const cr011::PublicView& view, bool stress);
std::string counter_tu2_control_name();

namespace {

using cr011::Decision;
using cr011::PublicSite;
using cr011::PublicUnit;
using cr011::PublicView;
using cr011::QueenAction;

int gChecks = 0;

void require(bool condition, const std::string& message) {
    ++gChecks;
    if (!condition) throw std::runtime_error("test_counter: " + message);
}

class WaitPolicy final : public cr011::IOpponent {
public:
    Decision play(const PublicView&) override { return Decision{}; }
};

std::unique_ptr<cr011::IOpponent> makeOpponent(bool stress) {
    if (stress) {
        return std::unique_ptr<cr011::IOpponent>(
            new cr011::opponents::counter::IndependentStressBoss());
    }
    return std::unique_ptr<cr011::IOpponent>(
        new cr011::opponents::counter::HeavyDefenseCounter());
}

std::string formatDecision(const Decision& d) {
    return cr011::format_queen_action(d.queen) + " | " +
           cr011::format_train_action(d.train);
}

bool containsNonKnightTrain(const PublicView& view, const Decision& d) {
    for (int id : d.train.sites) {
        for (const auto& s : view.sites) {
            if (s.id == id && s.sub != 0) return true;
        }
    }
    return false;
}

bool containsNonKnightBuild(const Decision& d) {
    return d.queen.kind == QueenAction::Kind::Build &&
           (d.queen.building == cr011::BuildKind::BarracksArcher ||
            d.queen.building == cr011::BuildKind::BarracksGiant);
}

std::vector<int64_t> calibration;

std::vector<int64_t> sampleSeeds() {
    return {calibration.begin(), calibration.begin() + 12};
}

double median(std::vector<double> values) {
    require(!values.empty(), "median of non-empty vector");
    std::sort(values.begin(), values.end());
    const std::size_t mid = values.size() / 2;
    if (values.size() % 2 == 1) return values[mid];
    return 0.5 * (values[mid - 1] + values[mid]);
}

// Drive a game for a bounded number of turns and return observable behavior.
struct DriveStats {
    int turn = 0;
    int warnings = 0;
    int faults = 0;
    int nonKnightViolations = 0;
    int firstMineTurn = -1;
    int firstBarracksTurn = -1;
    int firstTrainTurn = -1;
    int firstTowerTurn = -1;
    int movesFirst20 = 0;
    int maxOwnTowerHp = 0;
    bool replayRoundTripOk = true;
    bool moveTargetsValid = true;
    bool buildsOnlyTouched = true;
    std::vector<std::string> decisionLog;
    std::vector<int> k1Turns;
};

DriveStats driveGame(int64_t seed, bool stress, int maxTurns,
                     bool collectLog = false) {
    cr011::physics::Game game(seed, cr011::physics::Profile::Gold);
    auto opponent = makeOpponent(stress);
    WaitPolicy wait;
    DriveStats stats;
    while (!game.done() && game.turn < maxTurns) {
        const PublicView view0 = cr011::observe_public_view(game, 0);
        const PublicView view1 = cr011::observe_public_view(game, 1);
        const Decision d0 = opponent->play(view0);
        const Decision d1 = wait.play(view1);
        if (view0.turn == 1 && d0.queen.kind == QueenAction::Kind::Build &&
            d0.queen.building == cr011::BuildKind::Mine &&
            stats.firstMineTurn < 0) {
            stats.firstMineTurn = 1;
        }
        if (d0.queen.kind == QueenAction::Kind::Build &&
            d0.queen.building == cr011::BuildKind::Mine &&
            stats.firstMineTurn < 0) {
            stats.firstMineTurn = view0.turn;
        }
        if (d0.queen.kind == QueenAction::Kind::Build &&
            d0.queen.building == cr011::BuildKind::BarracksKnight &&
            stats.firstBarracksTurn < 0) {
            stats.firstBarracksTurn = view0.turn;
        }
        if (d0.queen.kind == QueenAction::Kind::Build &&
            d0.queen.building == cr011::BuildKind::Tower &&
            stats.firstTowerTurn < 0) {
            const PublicSite* site = nullptr;
            for (const auto& s : view0.sites) {
                if (s.id == d0.queen.site) site = &s;
            }
            if (site != nullptr && site->kind != 1) {
                stats.firstTowerTurn = view0.turn;
            }
        }
        if (!d0.train.sites.empty() && stats.firstTrainTurn < 0) {
            stats.firstTrainTurn = view0.turn;
        }
        if (view0.turn <= 20 &&
            d0.queen.kind == QueenAction::Kind::Move) {
            ++stats.movesFirst20;
        }
        if (containsNonKnightTrain(view0, d0) ||
            containsNonKnightBuild(d0)) {
            ++stats.nonKnightViolations;
        }
        if (d0.queen.kind == QueenAction::Kind::Move) {
            if (d0.queen.x < 0 || d0.queen.x > 1920 ||
                d0.queen.y < 0 || d0.queen.y > 1000) {
                stats.moveTargetsValid = false;
            }
            for (const auto& site : view0.sites) {
                const double dx = d0.queen.x - site.x;
                const double dy = d0.queen.y - site.y;
                if (dx * dx + dy * dy <
                    (static_cast<double>(site.r) + 15.0) *
                        (static_cast<double>(site.r) + 15.0)) {
                    stats.moveTargetsValid = false;
                }
            }
        }
        if (d0.queen.kind == QueenAction::Kind::Build &&
            view0.turn > 1 && view0.touched != d0.queen.site) {
            stats.buildsOnlyTouched = false;
        }
        // Every formatted decision must round-trip through the strict parser.
        const std::string text = cr011::format_decision(d0);
        QueenAction qa;
        cr011::TrainAction ta;
        const std::size_t nl = text.find('\n');
        if (nl == std::string::npos ||
            !cr011::parse_queen_action(text.substr(0, nl), qa) ||
            !cr011::parse_train_action(
                text.substr(nl + 1, text.size() - nl - 2), ta) ||
            qa != d0.queen || ta != d0.train) {
            stats.replayRoundTripOk = false;
        }
        if (collectLog) stats.decisionLog.push_back(formatDecision(d0));
        const cr011::physics::Order order0{
            cr011::format_queen_action(d0.queen),
            cr011::format_train_action(d0.train)};
        const cr011::physics::Order order1{
            cr011::format_queen_action(d1.queen),
            cr011::format_train_action(d1.train)};
        game.step({order0, order1});
        stats.warnings += static_cast<int>(game.events[0].warnings.size());
        stats.faults += game.fault[0] ? 1 : 0;
        for (const auto& s : game.sites) {
            if (s.side == 0 && s.kind == 1) {
                stats.maxOwnTowerHp = std::max(stats.maxOwnTowerHp, s.a);
            }
        }
        stats.turn = game.turn;
    }
    return stats;
}

void testHiddenStateMutation(bool stress) {
    const int64_t seed = calibration.at(0);
    cr011::physics::Game game(seed, cr011::physics::Profile::Gold);
    auto policy = makeOpponent(stress);
    WaitPolicy wait;
    std::vector<PublicView> history;
    for (int t = 0; t < 20; ++t) {
        const PublicView view0 = cr011::observe_public_view(game, 0);
        const PublicView view1 = cr011::observe_public_view(game, 1);
        history.push_back(view0);
        const Decision d0 = policy->play(view0);
        const Decision d1 = wait.play(view1);
        game.step({cr011::physics::Order{
                       cr011::format_queen_action(d0.queen),
                       cr011::format_train_action(d0.train)},
                   cr011::physics::Order{
                       cr011::format_queen_action(d1.queen),
                       cr011::format_train_action(d1.train)}});
    }
    const PublicView before = cr011::observe_public_view(game, 0);
    cr011::physics::Game mutated = game;
    mutated.gold[1] += 777;
    mutated.effectiveSeed ^= 0xABCDEFULL;
    for (auto& s : mutated.sites) {
        const double dx = s.x - mutated.q[0].x;
        const double dy = s.y - mutated.q[0].y;
        if (s.side != 0 && dx * dx + dy * dy >= 90000.0) {
            s.gold += 37;
            s.cap += 1;
            if (s.kind == 0) s.a += 1;
        }
    }
    const PublicView after = cr011::observe_public_view(mutated, 0);
    require(before == after,
            "hidden-state mutation preserves the public observation");
    auto policyA = makeOpponent(stress);
    auto policyB = makeOpponent(stress);
    for (const auto& v : history) {
        const Decision da = policyA->play(v);
        const Decision db = policyB->play(v);
        require(da == db, "replayed public history decisions agree");
    }
    const Decision da = policyA->play(before);
    const Decision db = policyB->play(after);
    require(da == db,
            "hidden-state mutation preserves opponent decision");
}

void testHeavyDefenseBehavior() {
    const DriveStats stats = driveGame(calibration.at(0), false, 110);
    require(stats.firstMineTurn == 1, "Heavy T1 mine request");
    require(stats.warnings == 0 && stats.faults == 0,
            "Heavy zero warnings/faults");
    require(stats.nonKnightViolations == 0, "Heavy Knight-only");
    require(stats.replayRoundTripOk, "Heavy format round-trip");
    require(stats.maxOwnTowerHp >= 650,
            "Heavy early tower reinforcement reaches >=650 HP");
    require(stats.maxOwnTowerHp <= 800, "Heavy tower HP capped at 800");
    require(stats.firstBarracksTurn >= 1, "Heavy builds Knight barracks");
    require(stats.firstTrainTurn >= stats.firstBarracksTurn,
            "Heavy trains after barracks");
    // Repeat-run determinism for the same public game.
    const DriveStats again = driveGame(calibration.at(0), false, 110, true);
    require(again.decisionLog == driveGame(calibration.at(0), false, 110, true).decisionLog,
            "Heavy deterministic repeat-run");
}

void testStressBossBehavior() {
    const std::vector<int64_t> seeds = sampleSeeds();
    std::vector<double> k1;
    std::vector<double> train;
    std::vector<double> tower;
    std::vector<double> moves;
    int t1Mines = 0;
    int totalFaults = 0;
    int nonKnight = 0;
    int maxTowerHp = 0;
    for (int64_t seed : seeds) {
        const DriveStats stats = driveGame(seed, true, 25);
        if (stats.firstMineTurn == 1) ++t1Mines;
        if (stats.firstBarracksTurn > 0) {
            k1.push_back(static_cast<double>(stats.firstBarracksTurn));
        }
        if (stats.firstTrainTurn > 0) {
            train.push_back(static_cast<double>(stats.firstTrainTurn));
        }
        if (stats.firstTowerTurn > 0) {
            tower.push_back(static_cast<double>(stats.firstTowerTurn));
        }
        moves.push_back(static_cast<double>(stats.movesFirst20));
        totalFaults += stats.warnings + stats.faults;
        nonKnight += stats.nonKnightViolations;
        maxTowerHp = std::max(maxTowerHp, stats.maxOwnTowerHp);
        require(stats.replayRoundTripOk, "Stress format round-trip");
    }
    require(t1Mines >= static_cast<int>(seeds.size()) - 1,
            "Stress T1 mine request >=90%");
    require(median(k1) >= 9.0 && median(k1) <= 13.0,
            "Stress first Knight barracks median in T9-13");
    require(median(train) >= 10.0 && median(train) <= 14.0,
            "Stress first TRAIN median in T10-14");
    require(median(tower) >= 13.0 && median(tower) <= 18.0,
            "Stress first tower median in T13-18");
    require(median(moves) >= 8.0 && median(moves) <= 14.0,
            "Stress explicit MOVEs first 20 median in 8-14");
    require(totalFaults == 0, "Stress zero warnings/faults");
    require(nonKnight == 0, "Stress Knight-only");
    require(maxTowerHp < 650,
            "Stress tower band remains distinct from Heavy 650+");

    // Longer run checks deterministic repeatability and no non-Knight use.
    const DriveStats runA = driveGame(calibration.at(0), true, 80);
    const DriveStats runB1 = driveGame(calibration.at(0), true, 80, true);
    const DriveStats runB2 = driveGame(calibration.at(0), true, 80, true);
    require(runB1.decisionLog == runB2.decisionLog,
            "Stress deterministic repeat-run");
    require(runA.nonKnightViolations == 0, "Stress long Knight-only");
}

PublicView syntheticThreatView() {
    PublicView view;
    view.turn = 30;
    view.remaining = 220;
    view.gold = 100;
    view.touched = -1;
    PublicUnit ownQ;
    ownQ.x = 500;
    ownQ.y = 500;
    ownQ.side = 0;
    ownQ.type = -1;
    ownQ.hp = 70;
    PublicUnit enemyQ;
    enemyQ.x = 1700;
    enemyQ.y = 800;
    enemyQ.side = 1;
    enemyQ.type = -1;
    enemyQ.hp = 70;
    PublicUnit knight;
    knight.x = 535;
    knight.y = 500;
    knight.side = 1;
    knight.type = 0;
    knight.hp = 25;
    view.units = {ownQ, enemyQ, knight};
    const auto addSite = [&](int id, double x, double y, int r, int kind,
                             int side, int value, int gold, int cap) {
        PublicSite s;
        s.id = id;
        s.x = x;
        s.y = y;
        s.r = r;
        s.kind = kind;
        s.side = side;
        s.value = value;
        s.gold = gold;
        s.cap = cap;
        s.sub = kind == 2 ? 0 : -1;
        view.sites.push_back(s);
    };
    addSite(0, 400, 500, 70, 1, 0, 300, -1, -1); // own tower
    addSite(1, 380, 380, 70, 0, 0, 2, 150, 3);   // own mine
    addSite(2, 700, 500, 80, -1, -1, -1, 220, 3);
    addSite(3, 620, 380, 75, -1, -1, -1, 220, 3);
    addSite(4, 700, 650, 75, -1, -1, -1, 220, 3);
    addSite(5, 250, 700, 70, -1, -1, -1, 220, 3);
    cr011::enforce_public_visibility(view);
    return view;
}

void testDistinctMovementAndKnightOnly() {
    const PublicView view = syntheticThreatView();
    auto heavy = makeOpponent(false);
    auto stress = makeOpponent(true);
    const Decision dh = heavy->play(view);
    const Decision ds = stress->play(view);
    require(dh.queen.kind != QueenAction::Kind::Build ||
                !containsNonKnightBuild(dh),
            "Heavy synthetic Knight-only build");
    require(ds.queen.kind != QueenAction::Kind::Build ||
                !containsNonKnightBuild(ds),
            "Stress synthetic Knight-only build");
    require(dh.queen.kind == QueenAction::Kind::Move &&
                ds.queen.kind == QueenAction::Kind::Move,
            "both opponents move under immediate threat");
    require(dh.queen.x >= 0 && dh.queen.x <= 1920 &&
                dh.queen.y >= 0 && dh.queen.y <= 1000,
            "Heavy move in board bounds");
    require(ds.queen.x >= 0 && ds.queen.x <= 1920 &&
                ds.queen.y >= 0 && ds.queen.y <= 1000,
            "Stress move in board bounds");
    // Stress-Boss movement invariants: tangent target avoidance of inflated
    // site disks and contact-only BUILD orders after the T1 mine request.
    for (int64_t seed : sampleSeeds()) {
        const DriveStats stats = driveGame(seed, true, 22);
        require(stats.moveTargetsValid,
                "Stress MOVE endpoints avoid inflated site disks");
        require(stats.buildsOnlyTouched,
                "Stress BUILD only at touched site after T1");
    }
}

void testMultiTranslationUnitLinkage() {
    const PublicView view = syntheticThreatView();
    const std::string tu2Heavy = counter_tu2_decision(view, false);
    const std::string tu2Stress = counter_tu2_decision(view, true);
    auto heavy = makeOpponent(false);
    auto stress = makeOpponent(true);
    require(tu2Heavy == cr011::format_decision(heavy->play(view)),
            "two-TU Heavy decision matches main TU");
    require(tu2Stress == cr011::format_decision(stress->play(view)),
            "two-TU Stress decision matches main TU");
    require(counter_tu2_control_name() == "CR005",
            "controls.cpp linked exactly once across TUs");
    auto control = cr011::make_control(cr011::ControlId::CR005);
    require(control != nullptr, "control adapter constructs");
    const Decision cd = control->play(view);
    const std::string text = cr011::format_decision(cd);
    require(!text.empty(), "control decision formats");
}

void testZeroIllegalAndFreshPolicyReset() {
    // Fresh instances must produce identical first decisions (no shared state).
    const PublicView view = cr011::observe_public_view(
        cr011::physics::Game(calibration.at(0), cr011::physics::Profile::Gold), 0);
    auto h1 = makeOpponent(false);
    auto h2 = makeOpponent(false);
    auto s1 = makeOpponent(true);
    auto s2 = makeOpponent(true);
    require(h1->play(view) == h2->play(view),
            "Heavy fresh instance determinism");
    require(s1->play(view) == s2->play(view),
            "Stress fresh instance determinism");
}

}  // namespace

int main(int argc, char** argv) {
    try {
        std::ifstream input(argc > 1 ? argv[1] :
            "products/code_royale/experiments/cr011/w0/contracts/calibration.seeds");
        int64_t value;
        while (input >> value) calibration.push_back(value);
        if (calibration.size() != 96) throw std::runtime_error("expected 96 calibration layouts");
        require(counter_tu2_control_name() == "CR005",
                "TU2 control linkage");
        testHiddenStateMutation(false);
        testHiddenStateMutation(true);
        testHeavyDefenseBehavior();
        testStressBossBehavior();
        testDistinctMovementAndKnightOnly();
        testMultiTranslationUnitLinkage();
        testZeroIllegalAndFreshPolicyReset();
        std::cout << "test_counter OK (" << gChecks << " checks)\n";
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 1;
    }
}
