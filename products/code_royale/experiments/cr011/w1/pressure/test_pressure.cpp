// CR-011 Wave 1 DS-1C pressure opponent tests.
//
// Build (links controls.cpp exactly once; add test_pressure_tu.cpp as TU B):
//   g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror
//     -Iproducts/code_royale/experiments/cr011/w0
//     -Iproducts/code_royale/experiments/cr011/w1/pressure
//     products/code_royale/experiments/cr011/w1/pressure/test_pressure.cpp
//     products/code_royale/experiments/cr011/w1/pressure/test_pressure_tu.cpp
//     products/code_royale/experiments/cr011/w0/contracts/controls.cpp
//     -o build/cr011/w1/pressure/test_pressure
#include "pressure_opponents.hpp"

#include "contracts/controls.hpp"
#include "contracts/public_view.hpp"
#include "metrics/event_metrics.hpp"
#include "physics/sim_adapter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <fstream>
#include <iostream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

// Second translation unit linkage probe.
cr011::Decision pressure_tu_probe(const cr011::PublicView& view, int engine);
std::size_t pressure_tu_type_bytes();

namespace {

void require(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error("FAIL: " + message);
}

int passed = 0;
void check(bool condition, const std::string& message) {
    require(condition, message);
    ++passed;
}

constexpr int kGiantBuildDeadline = 140;
constexpr int kGiantTrainDeadline = 158;
constexpr int kGiantCooldown = 40;
constexpr int kMaxGiantDeployments = 2;

class PassiveOpponent final : public cr011::IOpponent {
public:
    cr011::Decision play(const cr011::PublicView&) override {
        return cr011::Decision{};
    }
};

std::vector<int64_t> load_calibration_seeds() {
    std::ifstream in(
        "products/code_royale/experiments/cr011/w0/contracts/calibration.seeds");
    if (!in) {
        in.open("../../w0/contracts/calibration.seeds");
    }
    require(static_cast<bool>(in), "open calibration.seeds from test cwd");
    std::vector<int64_t> seeds;
    int64_t v = 0;
    while (in >> v) seeds.push_back(v);
    require(seeds.size() == 96U, "calibration.seeds has 96 layouts");
    return seeds;
}

const cr011::PublicSite* find_site(const cr011::PublicView& view, int id) {
    for (const auto& s : view.sites) {
        if (s.id == id) return &s;
    }
    return nullptr;
}

int count_own(const cr011::PublicView& view, int kind, int sub = -99) {
    int n = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == kind && (sub == -99 || s.sub == sub)) {
            ++n;
        }
    }
    return n;
}

int own_income(const cr011::PublicView& view) {
    int inc = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 0 && s.value > 0) inc += s.value;
    }
    return inc;
}

bool decision_is_legal(const cr011::PublicView& view,
                       const cr011::Decision& decision) {
    if (decision.queen.kind == cr011::QueenAction::Kind::Build) {
        const cr011::PublicSite* s = find_site(view, decision.queen.site);
        if (!s) return false;
        if (view.touched != decision.queen.site) return false;
        if (s->side == 1) return false;
        if (s->kind == 2 && s->value > 0) return false;
    }
    if (decision.train.sites.size() > 3U) return false;
    unsigned mask = 0U;
    int cost = 0;
    for (int id : decision.train.sites) {
        const cr011::PublicSite* s = find_site(view, id);
        if (!s) return false;
        if (s->side != 0 || s->kind != 2 || s->sub < 0 || s->sub > 2) {
            return false;
        }
        if (s->value != 0) return false;
        if (id < 0 || id >= 31) return false;
        const unsigned bit = 1U << static_cast<unsigned>(id);
        if ((mask & bit) != 0U) return false;
        mask |= bit;
        cost += s->sub == 0 ? 80 : (s->sub == 1 ? 100 : 140);
    }
    if (cost > view.gold) return false;
    cr011::QueenAction qa;
    cr011::TrainAction ta;
    const std::string text = cr011::format_decision(decision);
    const std::size_t nl = text.find('\n');
    if (nl == std::string::npos) return false;
    if (!cr011::parse_queen_action(text.substr(0, nl), qa)) return false;
    if (!cr011::parse_train_action(
            text.substr(nl + 1, text.size() - nl - 2), ta)) {
        return false;
    }
    if (qa != decision.queen || ta != decision.train) return false;
    return true;
}

std::unique_ptr<cr011::IOpponent> make_engine(const std::string& name) {
    if (name == "delayed") {
        return std::unique_ptr<cr011::IOpponent>(
            new cr011::opponents::pressure::DelayedForwardPressure());
    }
    if (name == "aggressive") {
        return std::unique_ptr<cr011::IOpponent>(
            new cr011::opponents::pressure::AggressiveAdaptive());
    }
    throw std::runtime_error("unknown engine " + name);
}

// Scripted tower-wall fixture: passively builds and maintains three towers
// near its own home. No units are trained and no attacks are launched. This
// creates a durable multi-tower wall so the AggressiveAdaptive Giant branch
// can be exercised with public observations only.
class TowerWallOpponent final : public cr011::IOpponent {
public:
    cr011::Decision play(const cr011::PublicView& view) override {
        cr011::Decision d;
        if (!init_) {
            const auto* q = cr011::opponents::pressure::detail::findOwnQueen(
                view);
            if (!q) return d;
            homeX_ = q->x;
            homeY_ = q->y;
            std::vector<std::pair<double, int>> cand;
            for (const auto& s : view.sites) {
                const double dx = s.x - homeX_;
                const double dy = s.y - homeY_;
                cand.emplace_back(dx * dx + dy * dy, s.id);
            }
            std::sort(cand.begin(), cand.end());
            for (std::size_t i = 0; i < cand.size() && i < 3U; ++i) {
                towerIds_[i] = cand[i].second;
            }
            init_ = true;
        }
        int target = -1;
        int ownTowers = 0;
        for (const auto& s : view.sites) {
            if (s.side == 0 && s.kind == 1) ++ownTowers;
        }
        if (ownTowers < 3) {
            for (int k = 0; k < 3; ++k) {
                const cr011::PublicSite* sp = find_site(view, towerIds_[k]);
                if (!sp) continue;
                if (sp->side == 1) continue;
                if (sp->side == 0 && sp->kind == 1) continue;
                if (sp->kind == 2 && sp->value > 0) continue;
                target = sp->id;
                break;
            }
            if (target < 0) {
                for (const auto& s : view.sites) {
                    if (s.kind == -1 && s.side == -1) {
                        target = s.id;
                        break;
                    }
                }
            }
        } else {
            int lowest = 1000000;
            for (const auto& s : view.sites) {
                if (s.side == 0 && s.kind == 1 && s.value < lowest) {
                    lowest = s.value;
                    target = s.id;
                }
            }
        }
        if (target < 0) {
            d.queen = cr011::QueenAction::wait();
            return d;
        }
        const cr011::PublicSite* sp = find_site(view, target);
        if (!sp) return d;
        if (view.touched == target && sp->side != 1 &&
            !(sp->kind == 2 && sp->value > 0)) {
            if (sp->kind != 1 || sp->value < 760) {
                d.queen = cr011::QueenAction::build_at(
                    target, cr011::BuildKind::Tower);
                return d;
            }
        }
        const auto* q = cr011::opponents::pressure::detail::findOwnQueen(view);
        if (!q) return d;
        d.queen = cr011::opponents::pressure::detail::navigateMove(
            view, q->x, q->y, sp->x, sp->y, sp->id, true);
        return d;
    }

private:
    bool init_ = false;
    double homeX_ = 0.0;
    double homeY_ = 0.0;
    std::array<int, 3> towerIds_{-1, -1, -1};
};

void test_multi_tu_linkage() {
    const auto seeds = load_calibration_seeds();
    cr011::physics::Game game(seeds[0], cr011::physics::Profile::Gold);
    const cr011::PublicView view = cr011::observe_public_view(game, 0);
    // Exercise the frozen-control facade too (controls.cpp linked once).
    auto control = cr011::make_control(cr011::ControlId::CR005);
    require(control != nullptr, "control constructed");
    const cr011::Decision dc = control->play(view);
    cr011::QueenAction parsed_queen;
    cr011::TrainAction parsed_train;
    const std::string control_text = cr011::format_decision(dc);
    const std::size_t control_nl = control_text.find('\n');
    check(control_nl != std::string::npos &&
              cr011::parse_queen_action(control_text.substr(0, control_nl),
                                        parsed_queen) &&
              cr011::parse_train_action(
                  control_text.substr(control_nl + 1,
                                      control_text.size() - control_nl - 2),
                  parsed_train),
          "linked control produces parseable decision");
    check(pressure_tu_type_bytes() > 0, "second TU instantiates both classes");
    for (int engine = 0; engine < 2; ++engine) {
        auto local = make_engine(engine == 0 ? "delayed" : "aggressive");
        const cr011::Decision a = local->play(view);
        const cr011::Decision b = pressure_tu_probe(view, engine);
        check(a == b, "two-TU decision equivalence for engine " +
                          std::to_string(engine));
        check(cr011::format_decision(a) == cr011::format_decision(b),
              "two-TU formatted decision equivalence");
    }
}

void test_hidden_state_mutation() {
    const std::array<int64_t, 2> seeds = {314159265LL, 271828182LL};
    for (const std::string engine : {"delayed", "aggressive"}) {
        for (int64_t seed : seeds) {
            for (int seat : {0, 1}) {
                cr011::physics::Game base(seed, cr011::physics::Profile::Gold);
                cr011::physics::Game mutated = base;
                mutated.gold[1 - seat] += 90210;
                mutated.nextBatchId[1 - seat] += 9;
                mutated.spawnEvents[1 - seat] += 7;
                for (std::size_t i = 0; i < mutated.siteBatch.size(); ++i) {
                    mutated.siteBatch[i] = static_cast<int>(i % 5);
                }
                // Mutate hidden resource fields of the farthest site from the
                // observing Queen so it stays under the 300-unit fog veil
                // through the whole test trajectory.
                int farIdx = -1;
                double farMax = -1.0;
                for (std::size_t i = 0; i < mutated.sites.size(); ++i) {
                    const auto& s = mutated.sites[i];
                    if (s.side == seat) continue;
                    const double dx = s.x - mutated.q[seat].x;
                    const double dy = s.y - mutated.q[seat].y;
                    const double d2h = dx * dx + dy * dy;
                    if (d2h > farMax) {
                        farMax = d2h;
                        farIdx = static_cast<int>(i);
                    }
                }
                require(farIdx >= 0 && farMax >= 90000.0,
                        "far hidden site available for mutation");
                {
                    auto& s = mutated.sites[static_cast<std::size_t>(farIdx)];
                    s.gold += 4321;
                    s.cap += 5;
                    if (s.kind == 0) s.a = (s.a > 0 ? s.a : 1) + 2;
                }
                require(cr011::observe_public_view(base, seat) ==
                            cr011::observe_public_view(mutated, seat),
                        "hidden mutation leaves public view identical");
                std::unique_ptr<cr011::IOpponent> p_base =
                    make_engine(engine);
                std::unique_ptr<cr011::IOpponent> p_mut =
                    make_engine(engine);
                PassiveOpponent passive_base;
                PassiveOpponent passive_mut;
                int turns = 0;
                while (!base.done() && turns < 40) {
                    const auto vb = cr011::observe_public_view(base, seat);
                    const auto vm = cr011::observe_public_view(mutated, seat);
                    require(vb == vm, "mutated public view diverged over time");
                    const cr011::Decision db = p_base->play(vb);
                    const cr011::Decision dm = p_mut->play(vm);
                    require(db == dm,
                            "hidden-state mutation changed opponent decision (" +
                                engine + ")");
                    require(cr011::format_decision(db) ==
                                cr011::format_decision(dm),
                            "hidden mutation changed formatted decision");
                    const cr011::Decision dpass_b = passive_base.play(vb);
                    const cr011::Decision dpass_m = passive_mut.play(vm);
                    require(dpass_b == dpass_m, "passive fixture deterministic");
                    std::array<cr011::physics::Order, 2> ob;
                    std::array<cr011::physics::Order, 2> om;
                    ob[seat].action = cr011::format_queen_action(db.queen);
                    ob[seat].train = cr011::format_train_action(db.train);
                    ob[1 - seat].action =
                        cr011::format_queen_action(dpass_b.queen);
                    ob[1 - seat].train =
                        cr011::format_train_action(dpass_b.train);
                    om = ob;
                    base.step(ob);
                    mutated.step(om);
                    ++turns;
                }
                check(turns >= 20, "hidden-state mutation exercised history");
            }
        }
    }
}

void test_deterministic_repeat() {
    const auto seeds = load_calibration_seeds();
    for (const std::string engine : {"delayed", "aggressive"}) {
        for (int64_t seed : {seeds[0], seeds[1]}) {
            for (int seat : {0, 1}) {
                for (cr011::physics::Profile profile :
                     {cr011::physics::Profile::Gold,
                      cr011::physics::Profile::Converged}) {
                    auto run_once = [&]() {
                        cr011::physics::Game game(seed, profile);
                        auto p = make_engine(engine);
                        auto control =
                            cr011::make_control(cr011::ControlId::CR005);
                        std::vector<std::string> transcript;
                        while (!game.done()) {
                            const auto vp =
                                cr011::observe_public_view(game, seat);
                            const auto vc =
                                cr011::observe_public_view(game, 1 - seat);
                            const auto dp = p->play(vp);
                            const auto dc = control->play(vc);
                            transcript.push_back(
                                cr011::format_decision(dp) +
                                cr011::format_decision(dc));
                            std::array<cr011::physics::Order, 2> o;
                            o[seat].action =
                                cr011::format_queen_action(dp.queen);
                            o[seat].train =
                                cr011::format_train_action(dp.train);
                            o[1 - seat].action =
                                cr011::format_queen_action(dc.queen);
                            o[1 - seat].train =
                                cr011::format_train_action(dc.train);
                            game.step(o);
                        }
                        transcript.push_back(
                            std::to_string(game.q[0].hp) + "," +
                            std::to_string(game.q[1].hp) + "," +
                            std::to_string(game.turn));
                        return transcript;
                    };
                    const auto a = run_once();
                    const auto b = run_once();
                    check(a == b, "deterministic repeat-run transcript (" +
                                      engine + ")");
                }
            }
        }
    }
}

void test_zero_illegal_warning_fault() {
    const auto seeds = load_calibration_seeds();
    int games = 0;
    int decisions = 0;
    for (const std::string engine : {"delayed", "aggressive"}) {
        for (cr011::ControlId cid :
             {cr011::ControlId::CR005, cr011::ControlId::CR007,
              cr011::ControlId::CR008, cr011::ControlId::CR010}) {
            for (int idx : {0, 1}) {
                for (int seat : {0, 1}) {
                    cr011::physics::Game game(seeds[static_cast<std::size_t>(idx)],
                                              cr011::physics::Profile::Gold);
                    auto p = make_engine(engine);
                    auto control = cr011::make_control(cid);
                    while (!game.done()) {
                        const auto vp =
                            cr011::observe_public_view(game, seat);
                        const auto vc =
                            cr011::observe_public_view(game, 1 - seat);
                        const auto dp = p->play(vp);
                        const auto dc = control->play(vc);
                        check(decision_is_legal(vp, dp),
                              "legal decision " + engine);
                        {
                            cr011::QueenAction qa;
                            cr011::TrainAction ta;
                            const std::string ct =
                                cr011::format_decision(dc);
                            const std::size_t nl = ct.find('\n');
                            require(nl != std::string::npos &&
                                        cr011::parse_queen_action(
                                            ct.substr(0, nl), qa) &&
                                        cr011::parse_train_action(
                                            ct.substr(nl + 1,
                                                      ct.size() - nl - 2),
                                            ta),
                                    "frozen control protocol parses");
                        }
                        ++decisions;
                        std::array<cr011::physics::Order, 2> o;
                        o[seat].action =
                            cr011::format_queen_action(dp.queen);
                        o[seat].train =
                            cr011::format_train_action(dp.train);
                        o[1 - seat].action =
                            cr011::format_queen_action(dc.queen);
                        o[1 - seat].train =
                            cr011::format_train_action(dc.train);
                        game.step(o);
                        require(game.events[seat].warnings.empty(),
                                "no referee warning for pressure opponent");
                        require(!game.fault[seat],
                                "no referee fault for pressure opponent");
                    }
                    ++games;
                }
            }
        }
    }
    check(games == 32, "zero-illegal/warning/fault audit coverage");
    check(decisions > 100, "audited decisions over real games");
}

struct PassiveStats {
    int games = 0;
    int k1_complete = 0;
    int k1_in_window = 0;
    int k1_min = 1000;
    int k1_max = -1;
    int first_train = 0;
    int bank_in_window = 0;
    int double_punch = 0;
    int first_train_mines_min = 1000;
    int first_train_mines_max = -1;
    int first_train_income_min = 1000;
    int first_train_income_max = -1;
    int tower_first_before_k1 = 0;
    int tower_two_by_t40 = 0;
    int deaths = 0;
    int fast_games = 0;
    int two_mine_games = 0;
    int fast_signature_ok = 0;
    int two_mine_signature_ok = 0;
    int first_train_next_turn = 0;
    int repurpose_events = 0;
    int tower_repurpose = 0;
    int knight_repurpose = 0;
    int repurpose_guard_violations = 0;
};

void test_delayed_behavior() {
    const auto seeds = load_calibration_seeds();
    PassiveStats s;
    for (std::size_t idx = 0; idx < seeds.size(); idx += 4U) {
        for (int seat : {0, 1}) {
            cr011::physics::Game game(seeds[idx], cr011::physics::Profile::Gold);
            cr011::opponents::pressure::DelayedForwardPressure p;
            PassiveOpponent passive;
            std::array<int, 32> prev_kind{};
            std::array<int, 32> prev_side{};
            std::array<int, 32> prev_sub{};
            for (int i = 0; i < 32; ++i) {
                prev_kind[static_cast<std::size_t>(i)] = -99;
                prev_side[static_cast<std::size_t>(i)] = -99;
                prev_sub[static_cast<std::size_t>(i)] = -99;
            }
            int k1 = 0;
            int mine_builds = 0;
            int first_tower = 0;
            int first_train = 0;
            int second_train = 0;
            int first_site = -1;
            int second_site = -1;
            int first_gold = -1;
            int first_mines = 0;
            int first_income = 0;
            int trains = 0;
            int max_towers_t40 = 0;
            while (!game.done()) {
                const auto vp = cr011::observe_public_view(game, seat);
                const auto vc = cr011::observe_public_view(game, 1 - seat);
                const auto dp = p.play(vp);
                const auto dc = passive.play(vc);
                check(decision_is_legal(vp, dp),
                      "delayed passive decision legal");
                for (const auto& st : vp.sites) {
                    prev_kind[static_cast<std::size_t>(st.id)] = st.kind;
                    prev_side[static_cast<std::size_t>(st.id)] = st.side;
                    prev_sub[static_cast<std::size_t>(st.id)] = st.sub;
                }
                const int gold_before = vp.gold;
                const int mines_before = count_own(vp, 0);
                const int income_before = own_income(vp);
                if (vp.turn <= 41) {
                    max_towers_t40 =
                        std::max(max_towers_t40, count_own(vp, 1));
                }
                std::array<cr011::physics::Order, 2> o;
                o[seat].action = cr011::format_queen_action(dp.queen);
                o[seat].train = cr011::format_train_action(dp.train);
                o[1 - seat].action = cr011::format_queen_action(dc.queen);
                o[1 - seat].train = cr011::format_train_action(dc.train);
                game.step(o);
                require(game.events[seat].warnings.empty(),
                        "delayed passive warnings zero");
                require(!game.fault[seat], "delayed passive faults zero");
                const auto& tr = game.telemetry.back();
                for (const auto& b : tr.completed_builds) {
                    if (b.side != seat) continue;
                    const std::size_t id = static_cast<std::size_t>(b.site_id);
                    const bool was_own_mine =
                        prev_side[id] == 0 && prev_kind[id] == 0;
                    if (b.kind == 0 && !was_own_mine) ++mine_builds;
                    if (b.kind == 1 && first_tower == 0) first_tower = tr.turn;
                    if (b.kind == 2 && b.sub == 0 && k1 == 0) k1 = tr.turn;
                    if (prev_side[id] == 0) {
                        const bool changed =
                            prev_kind[id] != b.kind ||
                            (b.kind == 2 && prev_sub[id] != b.sub);
                        if (changed) ++s.repurpose_events;
                    }
                }
                for (const auto& pur : tr.accepted_purchases) {
                    if (pur.side != seat || pur.unit_type != 0) continue;
                    ++trains;
                    if (trains == 1) {
                        first_train = tr.turn;
                        first_site = pur.site_id;
                        first_gold = gold_before;
                        first_mines = mines_before;
                        first_income = income_before;
                    } else if (trains == 2) {
                        second_train = tr.turn;
                        second_site = pur.site_id;
                    }
                }
            }
            ++s.games;
            if (game.q[seat].hp <= 0) ++s.deaths;
            require(k1 > 0, "delayed completes K1 vs passive on every layout");
            ++s.k1_complete;
            s.k1_min = std::min(s.k1_min, k1);
            s.k1_max = std::max(s.k1_max, k1);
            require(k1 >= 22 && k1 <= 40,
                    "delayed K1 completion in T22-40");
            ++s.k1_in_window;
            require(first_tower > 0 && first_tower < k1,
                    "tower-first defense before forward K1");
            ++s.tower_first_before_k1;
            require(first_train > 0 && first_gold >= 150 &&
                        first_gold <= 220,
                    "delayed first-train bank in 150-220");
            ++s.first_train;
            ++s.bank_in_window;
            s.first_train_mines_min =
                std::min(s.first_train_mines_min, first_mines);
            s.first_train_mines_max =
                std::max(s.first_train_mines_max, first_mines);
            s.first_train_income_min =
                std::min(s.first_train_income_min, first_income);
            s.first_train_income_max =
                std::max(s.first_train_income_max, first_income);
            require(first_mines >= 1 && first_mines <= 2,
                    "delayed has 1-2 mines at first train");
            require(first_income >= 1 && first_income <= 4,
                    "delayed income at first train");
            require(trains >= 2 && second_site == first_site &&
                        second_train - first_train == 5,
                    "delayed back-to-back five-turn double-punch");
            ++s.double_punch;
            require(max_towers_t40 >= 2,
                    "delayed establishes two anchored towers by T40");
            ++s.tower_two_by_t40;
            (void)mine_builds;
        }
    }
    check(s.games == 48, "delayed passive behavioral sample");
    check(s.k1_complete == s.games && s.k1_in_window == s.games,
          "delayed K1 timing distribution is exactly T22-40");
    check(s.tower_first_before_k1 == s.games,
          "delayed tower-first defense before K1");
    check(s.bank_in_window == s.first_train && s.first_train == s.games,
          "delayed bank 150-220 on every first train");
    check(s.double_punch == s.games,
          "delayed double-punch always five turns on same barracks");
    check(s.first_train_mines_min == 1 && s.first_train_mines_max <= 2,
          "delayed protected mine count at first train");
    check(s.tower_two_by_t40 == s.games,
          "delayed two-tower anchor by T40");
    check(s.deaths == 0, "delayed passive fixture survives horizon");
    std::cout << "  delayed passive: games=" << s.games
              << " k1=[" << s.k1_min << "," << s.k1_max << "]"
              << " bank=" << s.bank_in_window << "/" << s.first_train
              << " double_punch=" << s.double_punch
              << " mines=" << s.first_train_mines_min << "-"
              << s.first_train_mines_max
              << " income=" << s.first_train_income_min << "-"
              << s.first_train_income_max << "\n";
}

void test_aggressive_variable_openings_and_repurposing() {
    const auto seeds = load_calibration_seeds();
    PassiveStats s;
    for (std::size_t idx = 0; idx < seeds.size(); idx += 4U) {
        for (int seat : {0, 1}) {
            cr011::physics::Game game(seeds[idx], cr011::physics::Profile::Gold);
            cr011::opponents::pressure::AggressiveAdaptive p;
            PassiveOpponent passive;
            std::array<int, 32> prev_kind{};
            std::array<int, 32> prev_side{};
            std::array<int, 32> prev_sub{};
            for (int i = 0; i < 32; ++i) {
                prev_kind[static_cast<std::size_t>(i)] = -99;
                prev_side[static_cast<std::size_t>(i)] = -99;
                prev_sub[static_cast<std::size_t>(i)] = -99;
            }
            int k1 = 0;
            int mine_new = 0;
            int second_mine = 0;
            int first_train = 0;
            int first_mines = 0;
            int first_income = 0;
            int trains = 0;
            int rep_events = 0;
            int rep_viol = 0;
            int mine_ever = 0;
            int knight_ever = 0;
            int zero_income_after_established = 0;
            int zero_knight_after_established = 0;
            while (!game.done()) {
                const auto vp = cr011::observe_public_view(game, seat);
                const auto vc = cr011::observe_public_view(game, 1 - seat);
                const auto dp = p.play(vp);
                const auto dc = passive.play(vc);
                check(decision_is_legal(vp, dp),
                      "aggressive passive decision legal");
                for (const auto& st : vp.sites) {
                    prev_kind[static_cast<std::size_t>(st.id)] = st.kind;
                    prev_side[static_cast<std::size_t>(st.id)] = st.side;
                    prev_sub[static_cast<std::size_t>(st.id)] = st.sub;
                }
                const int gold_before = vp.gold;
                const int mines_before = count_own(vp, 0);
                const int knights_before = count_own(vp, 2, 0);
                const int income_before = own_income(vp);
                if (mines_before > 0) mine_ever = 1;
                if (knights_before > 0) knight_ever = 1;
                if (mine_ever && mines_before == 0) {
                    ++zero_income_after_established;
                }
                if (knight_ever && knights_before == 0) {
                    ++zero_knight_after_established;
                }
                std::array<cr011::physics::Order, 2> o;
                o[seat].action = cr011::format_queen_action(dp.queen);
                o[seat].train = cr011::format_train_action(dp.train);
                o[1 - seat].action = cr011::format_queen_action(dc.queen);
                o[1 - seat].train = cr011::format_train_action(dc.train);
                game.step(o);
                require(game.events[seat].warnings.empty(),
                        "aggressive passive warnings zero");
                require(!game.fault[seat], "aggressive passive faults zero");
                const auto& tr = game.telemetry.back();
                for (const auto& b : tr.completed_builds) {
                    if (b.side != seat) continue;
                    const std::size_t id = static_cast<std::size_t>(b.site_id);
                    const bool was_own_mine =
                        prev_side[id] == 0 && prev_kind[id] == 0;
                    const bool was_own_knight =
                        prev_side[id] == 0 && prev_kind[id] == 2 &&
                        prev_sub[id] == 0;
                    if (b.kind == 0 && !was_own_mine) {
                        ++mine_new;
                        if (mine_new == 2 && second_mine == 0) {
                            second_mine = tr.turn;
                        }
                    }
                    if (b.kind == 2 && b.sub == 0 && k1 == 0) k1 = tr.turn;
                    if (prev_side[id] == 0) {
                        const bool changed =
                            prev_kind[id] != b.kind ||
                            (b.kind == 2 && prev_sub[id] != b.sub);
                        if (changed) {
                            ++rep_events;
                            if (prev_kind[id] == 0) {
                                if (mines_before < 2) ++rep_viol;
                                if (b.kind == 1) {
                                    ++s.tower_repurpose;
                                } else if (b.kind == 2 && b.sub == 0) {
                                    ++s.knight_repurpose;
                                }
                            }
                            if (was_own_knight) {
                                if (knights_before < 2) ++rep_viol;
                            }
                        }
                    }
                }
                for (const auto& pur : tr.accepted_purchases) {
                    if (pur.side != seat || pur.unit_type != 0) continue;
                    ++trains;
                    if (trains == 1) {
                        first_train = tr.turn;
                        first_mines = mines_before;
                        first_income = income_before;
                        (void)gold_before;
                    }
                }
            }
            ++s.games;
            if (game.q[seat].hp <= 0) ++s.deaths;
            require(k1 > 0 && k1 <= 20,
                    "aggressive fast K1 completion ceiling");
            require(first_train > 0, "aggressive trains immediately");
            require(first_income >= 1,
                    "aggressive has positive income at first train");
            require(second_mine > 0, "aggressive completes second mine");
            require(first_train == k1 + 1,
                    "aggressive immediate train after K1 completion");
            ++s.first_train_next_turn;
            const bool fast = k1 < second_mine;
            if (fast) {
                ++s.fast_games;
                require(first_mines == 1,
                        "fast opening reaches first train with one mine");
                ++s.fast_signature_ok;
            } else {
                ++s.two_mine_games;
                require(first_mines == 2,
                        "two-mine opening reaches first train with two mines");
                ++s.two_mine_signature_ok;
            }
            require(rep_viol == 0, "aggressive repurpose guard holds");
            require(zero_income_after_established == 0,
                    "aggressive never strands zero income");
            require(zero_knight_after_established == 0,
                    "aggressive never strands zero Knight barracks");
            s.repurpose_events += rep_events;
            s.repurpose_guard_violations += rep_viol;
            require(rep_events >= 1, "aggressive performs rapid repurposing");
        }
    }
    check(s.games == 48, "aggressive passive behavioral sample");
    check(s.first_train_next_turn == s.games,
          "aggressive first train on the turn after K1 completion");
    check(s.fast_games >= 8 && s.two_mine_games >= 8,
          "map-aware variable openings produce both modes");
    check(s.fast_games + s.two_mine_games == s.games,
          "every aggressive game classified");
    check(s.fast_signature_ok == s.fast_games &&
              s.two_mine_signature_ok == s.two_mine_games,
          "opening signatures match observed mode");
    check(s.repurpose_events > 0 && s.repurpose_guard_violations == 0,
          "legal rapid site repurposing observed");
    check(s.tower_repurpose > 0 && s.knight_repurpose > 0,
          "both tower and second-barracks repurposing observed");
    check(s.deaths == 0, "aggressive passive fixture survives horizon");
    std::cout << "  aggressive passive: games=" << s.games
              << " fast=" << s.fast_games
              << " two_mine=" << s.two_mine_games
              << " repurpose_events=" << s.repurpose_events
              << " mine_to_tower=" << s.tower_repurpose
              << " mine_to_knight=" << s.knight_repurpose << "\n";
}

void test_aggressive_bounded_giant() {
    const auto seeds = load_calibration_seeds();
    // Layout indices 13,16,39 have 100 starting HP in calibration.seeds.
    const std::array<int, 3> idxs = {13, 16, 39};
    int games = 0;
    int games_with_giant_build = 0;
    int games_with_giant_train = 0;
    int total_giant_builds = 0;
    int total_giant_trains = 0;
    for (int idx : idxs) {
        for (int seat : {0, 1}) {
            cr011::physics::Game game(seeds[static_cast<std::size_t>(idx)],
                                      cr011::physics::Profile::Gold);
            cr011::opponents::pressure::AggressiveAdaptive p;
            TowerWallOpponent wall;
            std::array<int, 32> prev_kind{};
            std::array<int, 32> prev_side{};
            std::array<int, 32> prev_sub{};
            for (int i = 0; i < 32; ++i) {
                prev_kind[static_cast<std::size_t>(i)] = -99;
                prev_side[static_cast<std::size_t>(i)] = -99;
                prev_sub[static_cast<std::size_t>(i)] = -99;
            }
            std::vector<int> build_turns;
            std::vector<int> train_turns;
            int rep_giant_guards = 0;
            int rep_all_guards = 0;
            int mine_ever = 0;
            int knight_ever = 0;
            int zero_knight_streak = 0;
            int max_zero_knight_streak = 0;
            while (!game.done()) {
                const auto vp = cr011::observe_public_view(game, seat);
                const auto vw = cr011::observe_public_view(game, 1 - seat);
                const auto dp = p.play(vp);
                const auto dw = wall.play(vw);
                check(decision_is_legal(vp, dp),
                      "aggressive giant test decision legal");
                for (const auto& st : vp.sites) {
                    prev_kind[static_cast<std::size_t>(st.id)] = st.kind;
                    prev_side[static_cast<std::size_t>(st.id)] = st.side;
                    prev_sub[static_cast<std::size_t>(st.id)] = st.sub;
                }
                const int mines_before = count_own(vp, 0);
                const int knights_before = count_own(vp, 2, 0);
                if (mines_before > 0) mine_ever = 1;
                if (knights_before > 0) {
                    knight_ever = 1;
                    zero_knight_streak = 0;
                } else if (knight_ever) {
                    ++zero_knight_streak;
                    max_zero_knight_streak =
                        std::max(max_zero_knight_streak, zero_knight_streak);
                }
                if (dp.queen.kind == cr011::QueenAction::Kind::Build) {
                    const cr011::PublicSite* sp =
                        find_site(vp, dp.queen.site);
                    require(sp != nullptr, "build target exists");
                    const std::size_t sid =
                        static_cast<std::size_t>(sp->id);
                    const bool was_mine = prev_side[sid] == 0 &&
                                          prev_kind[sid] == 0;
                    const bool was_knight =
                        prev_side[sid] == 0 && prev_kind[sid] == 2 &&
                        prev_sub[sid] == 0;
                    if (was_mine &&
                        dp.queen.building != cr011::BuildKind::Mine &&
                        mines_before < 2) {
                        ++rep_all_guards;
                    }
                    if (was_knight &&
                        dp.queen.building !=
                            cr011::BuildKind::BarracksKnight &&
                        knights_before < 2) {
                        ++rep_all_guards;
                    }
                }
                if (dp.queen.kind == cr011::QueenAction::Kind::Build &&
                    dp.queen.building == cr011::BuildKind::BarracksGiant) {
                    build_turns.push_back(vp.turn);
                    const cr011::PublicSite* sp =
                        find_site(vp, dp.queen.site);
                    require(sp != nullptr, "giant build target exists");
                    if (prev_side[static_cast<std::size_t>(sp->id)] == 0 &&
                        prev_kind[static_cast<std::size_t>(sp->id)] == 0) {
                        if (mines_before < 2) ++rep_giant_guards;
                    }
                    if (prev_side[static_cast<std::size_t>(sp->id)] == 0 &&
                        prev_kind[static_cast<std::size_t>(sp->id)] == 2 &&
                        prev_sub[static_cast<std::size_t>(sp->id)] == 0) {
                        if (knights_before < 2) ++rep_giant_guards;
                    }
                }
                for (int id : dp.train.sites) {
                    const cr011::PublicSite* sp = find_site(vp, id);
                    if (sp && sp->side == 0 && sp->kind == 2 &&
                        sp->sub == 2) {
                        train_turns.push_back(vp.turn);
                    }
                }
                std::array<cr011::physics::Order, 2> o;
                o[seat].action = cr011::format_queen_action(dp.queen);
                o[seat].train = cr011::format_train_action(dp.train);
                o[1 - seat].action = cr011::format_queen_action(dw.queen);
                o[1 - seat].train = cr011::format_train_action(dw.train);
                game.step(o);
                require(game.events[seat].warnings.empty(),
                        "giant fixture warning-free");
                require(!game.fault[seat], "giant fixture fault-free");
                (void)rep_giant_guards;
            }
            ++games;
            check(rep_giant_guards == 0,
                  "giant repurposing keeps >=1 mine and >=1 Knight barracks");
            check(rep_all_guards == 0,
                  "all repurposing keeps >=1 mine and >=1 Knight barracks");
            check(max_zero_knight_streak == 0,
                  "aggressive never strands zero Knight barracks");
            (void)mine_ever;
            check(build_turns.size() <=
                      static_cast<std::size_t>(kMaxGiantDeployments),
                  "giant build requests bounded per game");
            check(train_turns.size() <=
                      static_cast<std::size_t>(kMaxGiantDeployments),
                  "giant train requests bounded per game");
            for (int t : build_turns) {
                check(t <= kGiantBuildDeadline, "giant build before deadline");
            }
            for (std::size_t i = 0; i < train_turns.size(); ++i) {
                check(train_turns[i] <= kGiantTrainDeadline,
                      "giant train before deadline");
                if (i > 0) {
                    check(train_turns[i] - train_turns[i - 1] >= kGiantCooldown,
                          "giant train cooldown respected");
                }
            }
            for (int bt : build_turns) {
                for (int tt : train_turns) {
                    if (tt < bt) {
                        check(bt - tt >= kGiantCooldown,
                              "new giant build waits out cooldown");
                    }
                }
            }
            if (!build_turns.empty()) ++games_with_giant_build;
            if (!train_turns.empty()) ++games_with_giant_train;
            total_giant_builds += static_cast<int>(build_turns.size());
            total_giant_trains += static_cast<int>(train_turns.size());
        }
    }
    check(games == 6, "giant wall fixture sample");
    check(games_with_giant_build >= 1 && games_with_giant_train >= 1,
          "durable multi-tower wall triggers bounded Giant deployment");
    std::cout << "  giant wall fixture: games=" << games
              << " build_games=" << games_with_giant_build
              << " train_games=" << games_with_giant_train
              << " build_requests=" << total_giant_builds
              << " train_requests=" << total_giant_trains << "\n";
}

void test_control_protocol_smoke() {
    const auto seeds = load_calibration_seeds();
    cr011::physics::Game game(seeds[0], cr011::physics::Profile::Gold);
    const cr011::PublicView view = cr011::observe_public_view(game, 0);
    for (cr011::ControlId cid :
         {cr011::ControlId::CR005, cr011::ControlId::CR007,
          cr011::ControlId::CR008, cr011::ControlId::CR009,
          cr011::ControlId::CR010}) {
        auto control = cr011::make_control(cid);
        require(control != nullptr, "control constructed");
        const cr011::Decision d = control->play(view);
        const std::string text = cr011::format_decision(d);
        check(text.find('\n') != std::string::npos &&
                  text.find('\n', text.find('\n') + 1) == text.size() - 1,
              "control two-line protocol output");
    }
}

}  // namespace

int main() {
    try {
        test_multi_tu_linkage();
        test_hidden_state_mutation();
        test_deterministic_repeat();
        test_zero_illegal_warning_fault();
        test_delayed_behavior();
        test_aggressive_variable_openings_and_repurposing();
        test_aggressive_bounded_giant();
        test_control_protocol_smoke();
        std::cout << "test_pressure OK (" << passed << " checks)\n";
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 1;
    }
}
