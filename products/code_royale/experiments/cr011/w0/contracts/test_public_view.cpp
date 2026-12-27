// CR-011 Wave 0 public-view contract, hidden-state mutation, frozen-control
// adapter equivalence and protocol formatting tests.
//
// Build (strict; links controls.cpp once):
//   g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror
//     products/code_royale/experiments/cr011/w0/contracts/test_public_view.cpp
//     products/code_royale/experiments/cr011/w0/contracts/controls.cpp
//     -o build/cr011/w0/contracts/test_public_view
#include "public_view.hpp"
#include "controls.hpp"

#include <array>
#include <cstdint>
#include <exception>
#include <iostream>
#include <string>
#include <utility>
#include <vector>

// Separate read-only copies of the frozen controls for direct comparison.
// Macro-renaming is only an inclusion technique; the source files are
// untouched. LOCAL_ARENA suppresses their standalone main() functions.
#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif
#define strategy direct_cr005
#include "../../../../releases/42109365.cpp"
#undef strategy

#define strategy direct_cr010
#include "../../../cr010/candidate.cpp"
#undef strategy

#include "../../../cr008/sim.hpp"

namespace {

void require(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error("FAIL: " + message);
}

int passed = 0;
void check(bool condition, const std::string& message) {
    require(condition, message);
    ++passed;
}

cr011::PublicSite make_site(int id, double x, double y) {
    cr011::PublicSite s;
    s.id = id;
    s.x = x;
    s.y = y;
    s.r = 70;
    s.gold = 200;
    s.cap = 3;
    s.kind = -1;
    s.side = -1;
    s.value = -1;
    s.sub = -1;
    return s;
}

void test_visibility_masking() {
    std::vector<cr011::PublicUnit> units;
    cr011::PublicUnit q;
    q.x = 200.0;
    q.y = 200.0;
    q.side = 0;
    q.type = -1;
    q.hp = 50;
    units.push_back(q);
    cr011::PublicUnit eq;
    eq.x = 500.0;
    eq.y = 200.0;
    eq.side = 1;
    eq.type = -1;
    eq.hp = 50;
    units.push_back(eq);

    std::vector<cr011::PublicSite> sites;
    // Id 0: near enemy mine at distance 200 -> public fields preserved.
    auto near_mine = make_site(0, 400.0, 200.0);
    near_mine.side = 1;
    near_mine.kind = 0;
    near_mine.value = 2;
    sites.push_back(near_mine);
    // Id 1: exactly 300 away -> masked (protocol threshold is >= 300).
    auto boundary_mine = make_site(1, 500.0, 200.0);
    boundary_mine.side = 1;
    boundary_mine.kind = 0;
    boundary_mine.gold = 777;
    boundary_mine.cap = 3;
    boundary_mine.value = 2;
    sites.push_back(boundary_mine);
    // Id 2: far enemy tower -> gold/cap masked, tower HP stays public.
    auto far_tower = make_site(2, 900.0, 900.0);
    far_tower.side = 1;
    far_tower.kind = 1;
    far_tower.value = 340;
    sites.push_back(far_tower);
    // Id 3: far own mine -> always visible, even beyond 300.
    auto own_mine = make_site(3, 1500.0, 900.0);
    own_mine.side = 0;
    own_mine.kind = 0;
    own_mine.value = 3;
    sites.push_back(own_mine);
    // Id 4: neutral empty far site -> gold/cap masked.
    auto neutral = make_site(4, 1700.0, 900.0);
    sites.push_back(neutral);

    auto view = cr011::make_public_view(1, 250, 100, -1, sites, units);
    check(view.sites[0].gold == 200 && view.sites[0].cap == 3 &&
              view.sites[0].value == 2,
          "near enemy mine keeps public fields");
    check(view.sites[1].gold == -1 && view.sites[1].cap == -1 &&
              view.sites[1].value == -1,
          "300-unit boundary mine is masked");
    check(view.sites[2].gold == -1 && view.sites[2].cap == -1 &&
              view.sites[2].value == 340,
          "far tower keeps public HP, hides gold/cap");
    check(view.sites[3].gold == 200 && view.sites[3].cap == 3 &&
              view.sites[3].value == 3,
          "own mine remains visible beyond 300");
    check(view.sites[4].gold == -1 && view.sites[4].cap == -1,
          "neutral far site hides gold/cap");
}

void test_visibility_fails_closed_without_unique_own_queen() {
    // Astra reproducer: distant enemy mine with reserve=199, cap=4, rate=3
    // and an empty unit vector must have every hidden field masked.
    {
        std::vector<cr011::PublicSite> sites;
        auto enemy_mine = make_site(0, 900.0, 900.0);
        enemy_mine.side = 1;
        enemy_mine.kind = 0;
        enemy_mine.gold = 199;
        enemy_mine.cap = 4;
        enemy_mine.value = 3;
        sites.push_back(enemy_mine);
        auto neutral = make_site(1, 1200.0, 200.0);
        neutral.gold = 222;
        neutral.cap = 5;
        sites.push_back(neutral);
        auto own_mine = make_site(2, 1500.0, 900.0);
        own_mine.side = 0;
        own_mine.kind = 0;
        own_mine.gold = 180;
        own_mine.cap = 3;
        own_mine.value = 2;
        sites.push_back(own_mine);

        const auto view =
            cr011::make_public_view(1, 250, 100, -1, sites, {});
        check(view.sites[0].gold == -1 && view.sites[0].cap == -1 &&
                  view.sites[0].value == -1,
              "missing own queen masks enemy mine reserve/cap/rate");
        check(view.sites[1].gold == -1 && view.sites[1].cap == -1,
              "missing own queen masks neutral site resources");
        check(view.sites[2].gold == 180 && view.sites[2].cap == 3 &&
                  view.sites[2].value == 2,
              "missing own queen keeps own site public");
    }
    // Ambiguous (two own queens) must fail closed the same way.
    {
        std::vector<cr011::PublicUnit> units;
        cr011::PublicUnit qa;
        qa.x = 200.0;
        qa.y = 200.0;
        qa.side = 0;
        qa.type = -1;
        qa.hp = 50;
        units.push_back(qa);
        cr011::PublicUnit qb = qa;
        qb.x = 400.0;
        qb.y = 400.0;
        units.push_back(qb);

        std::vector<cr011::PublicSite> sites;
        auto near_enemy = make_site(0, 250.0, 200.0);
        near_enemy.side = 1;
        near_enemy.kind = 0;
        near_enemy.gold = 321;
        near_enemy.cap = 6;
        near_enemy.value = 2;
        sites.push_back(near_enemy);

        const auto view = cr011::make_public_view(1, 250, 100, -1, sites,
                                                  units);
        check(view.sites[0].gold == -1 && view.sites[0].cap == -1 &&
                  view.sites[0].value == -1,
              "ambiguous own queens mask enemy mine even when nearby");
    }
    // Existing pointing-API enforcement path also fails closed.
    {
        cr011::PublicView view;
        auto enemy_mine = make_site(0, 900.0, 900.0);
        enemy_mine.side = 1;
        enemy_mine.kind = 0;
        enemy_mine.gold = 199;
        enemy_mine.cap = 4;
        enemy_mine.value = 3;
        view.sites.push_back(enemy_mine);
        cr011::enforce_public_visibility(view);
        check(view.sites[0].gold == -1 && view.sites[0].cap == -1 &&
                  view.sites[0].value == -1,
              "direct enforce_public_visibility fails closed without own queen");
    }
}

template <class SiteT, class UnitT, class GameT>
void observe_for_direct(const GameT& game, int seat, std::vector<SiteT>& sites,
                        std::vector<UnitT>& units) {
    sites.clear();
    units.clear();
    game.observe(
        seat,
        [&](const auto& s) {
            SiteT out{};
            out.id = s.id;
            out.x = s.x;
            out.y = s.y;
            out.r = s.r;
            out.gold = s.gold;
            out.cap = s.cap;
            out.kind = s.kind;
            out.side = s.side;
            out.value = s.a;
            out.sub = s.b;
            sites.push_back(out);
        },
        [&](const auto& u) {
            UnitT out{};
            out.x = u.x;
            out.y = u.y;
            out.side = u.side;
            out.type = u.type;
            out.hp = u.hp;
            units.push_back(out);
        });
}

// Exact equivalence between make_control adapter and direct frozen
// Player::play on identical simulator observations, checked every turn.
template <class DirectPlayer, class DirectSite, class DirectUnit>
void check_direct_equivalence(int seed, int seat, const std::string& label,
                              cr011::ControlId control_id) {
    royale::Game game(seed, royale::liveGold);
    DirectPlayer direct_controller;
    DirectPlayer opponent_controller;
    auto adapter_controller = cr011::make_control(control_id);
    std::vector<DirectSite> sites;
    std::vector<DirectUnit> units;
    int turns = 0;
    while (!game.done()) {
        auto view = cr011::observe_public_view(game, seat, 250);
        auto decision = adapter_controller->play(view);

        observe_for_direct(game, seat, sites, units);
        auto direct_orders =
            direct_controller.play(sites, units, game.gold[seat],
                                   game.touched(seat));
        const std::string expected =
            direct_orders.first + "\n" + direct_orders.second + "\n";
        const std::string actual = cr011::format_decision(decision);
        if (expected != actual) {
            throw std::runtime_error("FAIL: " + label + " seed " +
                                     std::to_string(seed) + " seat " +
                                     std::to_string(seat) + " turn " +
                                     std::to_string(game.turn) +
                                     " direct=[" + expected + "] adapter=[" +
                                     actual + "]");
        }

        std::array<royale::Order, 2> orders;
        orders[seat] = {direct_orders.first, direct_orders.second};
        observe_for_direct(game, 1 - seat, sites, units);
        auto opp = opponent_controller.play(sites, units, game.gold[1 - seat],
                                            game.touched(1 - seat));
        orders[1 - seat] = {opp.first, opp.second};
        game.step(orders);
        ++turns;
    }
    check(turns > 20, label + " equivalence exercised gameplay");
    require(turns > 0, "no turns");
}

struct DecisionSequenceResult {
    std::vector<cr011::Decision> decisions;
    std::vector<std::string> formatted;
};

DecisionSequenceResult run_adapter_sequence(
    cr011::ControlId control_id,
    const std::vector<cr011::PublicView>& views) {
    auto adapter = cr011::make_control(control_id);
    DecisionSequenceResult result;
    for (const auto& view : views) {
        auto d = adapter->play(view);
        result.decisions.push_back(d);
        result.formatted.push_back(cr011::format_decision(d));
    }
    return result;
}

void require_same_view_and_decisions(const cr011::PublicView& base,
                                     const cr011::PublicView& mutated,
                                     const std::string& label) {
    if (!(base == mutated)) {
        throw std::runtime_error("FAIL: " + label + " PublicView mismatch");
    }
    const std::vector<cr011::PublicView> a{base};
    const std::vector<cr011::PublicView> b{mutated};
    const auto base5 = run_adapter_sequence(cr011::ControlId::CR005, a);
    const auto mut5 = run_adapter_sequence(cr011::ControlId::CR005, b);
    const auto base10 = run_adapter_sequence(cr011::ControlId::CR010, a);
    const auto mut10 = run_adapter_sequence(cr011::ControlId::CR010, b);
    if (base5.decisions[0] != mut5.decisions[0] ||
        base5.formatted[0] != mut5.formatted[0] ||
        base10.decisions[0] != mut10.decisions[0] ||
        base10.formatted[0] != mut10.formatted[0]) {
        throw std::runtime_error("FAIL: " + label + " decision mismatch");
    }
    ++passed;
}

void test_hidden_state_mutations() {
    const std::array<int, 3> seeds = {314159265, 271828182, 161803398};
    for (int seed : seeds) {
        for (int seat : {0, 1}) {
            royale::Game base(seed, royale::liveGold);

            // Put a far hidden enemy mine on the board so hidden reserve/cap/
            // rate mutations exercise the real public mine mask.
            int far_mine = -1;
            for (int i = 0; i < int(base.sites.size()); ++i) {
                const auto& s = base.sites[i];
                if (s.side != seat && royale::d2(s, base.q[seat]) >= 90000.0) {
                    far_mine = i;
                    break;
                }
            }
            require(far_mine >= 0, "fixture lacks a far site");
            base.sites[far_mine].side = 1 - seat;
            base.sites[far_mine].kind = 0;
            base.sites[far_mine].a = 1;
            base.sites[far_mine].gold = 120;
            base.sites[far_mine].cap = 2;

            const auto base_view = cr011::observe_public_view(base, seat, 250);
            check(base_view.sites[far_mine].gold == -1 &&
                      base_view.sites[far_mine].cap == -1 &&
                      base_view.sites[far_mine].value == -1,
                  "far enemy mine is masked in base view");
            check(base_view.gold == base.gold[seat] &&
                      base_view.turn == 1 && base_view.remaining == 250,
                  "base view carries only public clock/own gold");

            // (1) Enemy gold mutation.
            royale::Game enemy_gold = base;
            enemy_gold.gold[1 - seat] += 90210;
            require_same_view_and_decisions(
                base_view, cr011::observe_public_view(enemy_gold, seat, 250),
                "enemy-gold mutation seed=" + std::to_string(seed) +
                    " seat=" + std::to_string(seat));

            // (2) Unrevealed mine reserves/caps/rate mutation.
            royale::Game hidden_reserve = base;
            hidden_reserve.sites[far_mine].gold += 5555;
            hidden_reserve.sites[far_mine].cap += 7;
            hidden_reserve.sites[far_mine].a = 3;
            for (auto& s : hidden_reserve.sites) {
                if (s.side != seat &&
                    royale::d2(s, hidden_reserve.q[seat]) >= 90000.0) {
                    s.gold += 11;
                    s.cap += 1;
                    if (s.kind == 0) s.a += 1;
                }
            }
            require_same_view_and_decisions(
                base_view, cr011::observe_public_view(hidden_reserve, seat, 250),
                "hidden-reserve mutation seed=" + std::to_string(seed) +
                    " seat=" + std::to_string(seat));

            // (3) RNG seed mutation: build from a different seed, align every
            // publicly visible field, and leave different-seed enemy gold and
            // far-site hidden reserves. Public view and decisions must match.
            const int other_seed = seed + 13579;
            royale::Game seed_variant(other_seed, royale::liveGold);
            const auto hidden_sites = seed_variant.sites;
            seed_variant.turn = base.turn;
            seed_variant.gold[seat] = base.gold[seat];
            seed_variant.gold[1 - seat] = base.gold[1 - seat] + 4321;
            seed_variant.q[0] = base.q[0];
            seed_variant.q[1] = base.q[1];
            seed_variant.creeps[0] = base.creeps[0];
            seed_variant.creeps[1] = base.creeps[1];
            seed_variant.sites = base.sites;
            for (int i = 0; i < int(seed_variant.sites.size()); ++i) {
                auto& s = seed_variant.sites[i];
                if (s.side != seat &&
                    royale::d2(s, seed_variant.q[seat]) >= 90000.0) {
                    s.gold = hidden_sites[i].gold + 1234;
                    s.cap = hidden_sites[i].cap + 2;
                    if (s.kind == 0) s.a = hidden_sites[i].a + 1;
                }
            }
            require_same_view_and_decisions(
                base_view, cr011::observe_public_view(seed_variant, seat, 250),
                "rng-seed mutation seed=" + std::to_string(seed) +
                    " seat=" + std::to_string(seat));
        }
    }
}

void test_adapter_smoke_all_controls() {
    royale::Game game(314159265, royale::liveGold);
    auto view = cr011::observe_public_view(game, 0, 250);
    const std::array<cr011::ControlId, 5> ids = {
        cr011::ControlId::CR005, cr011::ControlId::CR007,
        cr011::ControlId::CR008, cr011::ControlId::CR009,
        cr011::ControlId::CR010};
    const std::array<const char*, 5> names = {"CR005", "CR007", "CR008",
                                              "CR009", "CR010"};
    for (std::size_t i = 0; i < ids.size(); ++i) {
        check(cr011::control_name(ids[i]) == names[i], "control name");
        auto adapter = cr011::make_control(ids[i]);
        require(adapter != nullptr, "control constructed");
        const std::string text = cr011::format_decision(adapter->play(view));
        check(text.size() >= 12 && text.back() == '\n', "adapter emitted two lines");
        const auto nl = text.find('\n');
        check(nl != std::string::npos && text.find('\n', nl + 1) == text.size() - 1,
              "adapter output has exactly two lines");
    }
}

void test_protocol_formatting() {
    using namespace cr011;
    {
        Decision d;
        check(format_decision(d) == "WAIT\nTRAIN\n", "WAIT/TRAIN format");
        QueenAction q;
        TrainAction t;
        check(parse_queen_action("WAIT", q) && q == QueenAction::wait(),
              "parse WAIT");
        check(parse_train_action("TRAIN", t) && t.sites.empty(),
              "parse empty TRAIN");
    }
    {
        Decision d;
        d.queen = QueenAction::move(123, 456);
        d.train.sites = {3, 17};
        check(format_decision(d) == "MOVE 123 456\nTRAIN 3 17\n",
              "MOVE/TRAIN format");
        QueenAction q;
        TrainAction t;
        check(parse_queen_action("MOVE 123 456", q), "parse MOVE");
        check(parse_train_action("TRAIN 3 17", t), "parse TRAIN ids");
        check(q == d.queen && t == d.train, "MOVE/TRAIN roundtrip");
    }
    const std::array<std::pair<BuildKind, const char*>, 5> builds = {{
        {BuildKind::Mine, "MINE"},
        {BuildKind::Tower, "TOWER"},
        {BuildKind::BarracksKnight, "BARRACKS-KNIGHT"},
        {BuildKind::BarracksArcher, "BARRACKS-ARCHER"},
        {BuildKind::BarracksGiant, "BARRACKS-GIANT"},
    }};
    for (const auto& entry : builds) {
        Decision d;
        d.queen = QueenAction::build_at(7, entry.first);
        d.train.sites = {7, 2};
        const std::string out = format_decision(d);
        const std::string expected =
            std::string("BUILD 7 ") + entry.second + "\nTRAIN 7 2\n";
        check(out == expected, "BUILD format " + std::string(entry.second));
        QueenAction q;
        TrainAction t;
        check(parse_queen_action(out.substr(0, out.find('\n')), q) &&
                  parse_train_action("TRAIN 7 2", t) &&
                  q == d.queen && t == d.train,
              "BUILD roundtrip " + std::string(entry.second));
    }
    QueenAction q;
    TrainAction t;
    check(!parse_queen_action("", q), "reject empty action");
    check(!parse_queen_action("MOVE 1", q), "reject short MOVE");
    check(!parse_queen_action("MOVE 1 2 3", q), "reject extra MOVE token");
    check(!parse_queen_action("BUILD 1 UNKNOWN", q), "reject unknown build type");
    check(!parse_queen_action("BUILD -1 MINE", q), "reject negative build site");
    check(!parse_queen_action("WAIT x", q), "reject extra WAIT token");
    check(!parse_queen_action("HELLO", q), "reject unknown action");
    check(!parse_train_action("WAIT", t), "reject non-TRAIN line");
    check(!parse_train_action("TRAIN -1", t), "reject negative train id");
    check(!parse_train_action("TRAIN x", t), "reject non-numeric train id");
    // Strict token boundaries and checked integer parsing.
    check(!parse_queen_action("BUILD 1MINE", q),
          "reject BUILD missing whitespace boundary");
    check(!parse_queen_action("BUILD 1 MINE2", q),
          "reject BUILD malformed type");
    check(!parse_queen_action("MOVE 1x 2", q),
          "reject MOVE malformed x token");
    check(!parse_queen_action("MOVE 1 2x", q),
          "reject MOVE malformed y token");
    check(!parse_queen_action("MOVE 1  2", q),
          "reject MOVE double space");
    check(!parse_queen_action("WAIT ", q), "reject trailing space");
    check(!parse_queen_action("MOVE 2147483648 1", q),
          "reject overflowing MOVE x");
    check(!parse_queen_action("MOVE -2147483649 1", q),
          "reject underflowing MOVE x");
    check(parse_queen_action("MOVE -123 456", q) &&
              q == QueenAction::move(-123, 456),
          "accept negative MOVE coordinates");
    check(!parse_train_action("TRAIN 999999999999999999999999", t),
          "reject overflowing TRAIN id at eof");
    check(!parse_train_action("TRAIN 3 999999999999999999999999", t),
          "reject overflowing trailing TRAIN id");
    check(!parse_train_action("TRAIN 1x", t),
          "reject TRAIN id with suffix");
    check(!parse_train_action("TRAIN 1 2 3x", t),
          "reject trailing malformed TRAIN id");
    check(!parse_train_action("TRAIN ", t),
          "reject TRAIN trailing space");
    check(!parse_train_action("TRAIN  1", t),
          "reject TRAIN double space");
}

}  // namespace

int main() {
    try {
        test_visibility_masking();
        test_visibility_fails_closed_without_unique_own_queen();
        test_protocol_formatting();
        test_adapter_smoke_all_controls();

        // Direct equivalence across CR-005 and CR-010 on identical public
        // observations (both seats, fresh games).
        for (int seed : {314159265, 271828182}) {
            for (int seat : {0, 1}) {
                check_direct_equivalence<direct_cr005::Player,
                                         direct_cr005::Site,
                                         direct_cr005::Unit>(
                    seed, seat, "CR-005", cr011::ControlId::CR005);
                check_direct_equivalence<direct_cr010::Player,
                                         direct_cr010::Site,
                                         direct_cr010::Unit>(
                    seed, seat, "CR-010", cr011::ControlId::CR010);
            }
        }

        test_hidden_state_mutations();
        std::cout << "test_public_view OK (" << passed << " checks)\n";
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 1;
    }
}
