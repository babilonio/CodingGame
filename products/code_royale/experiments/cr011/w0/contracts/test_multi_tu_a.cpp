// CR-011 Wave 0 multi-translation-unit linkage test, TU A.
//
// Combined with test_multi_tu_b.cpp and controls.cpp, every contract header
// must compile cleanly in multiple TUs with zero duplicate definitions.
#include "public_view.hpp"
#include "controls.hpp"
#include "../physics/sim_adapter.hpp"
#include "../metrics/event_metrics.hpp"

#include <cstddef>
#include <stdexcept>
#include <string>

namespace {

void require(bool condition, const std::string& message) {
    if (!condition) {
        throw std::runtime_error("multi-TU A: " + message);
    }
}

}  // namespace

void multi_tu_a_checks() {
    cr011::physics::Game game(314159265, cr011::physics::Profile::Gold);
    const cr011::PublicView view = cr011::observe_public_view(game, 0);
    require(view.turn == 1, "two-arg overload starts at turn 1");
    require(view.remaining == game.spec.turns, "two-arg overload uses spec.turns");
    require(view.remaining == 250, "gold profile horizon is 250");
    require(view.sites.size() == 24U, "physics game exposes 24 sites");
    require(view.units.size() >= 2U, "physics game exposes both queens");

    auto control = cr011::make_control(cr011::ControlId::CR005);
    require(control != nullptr, "make_control returns a policy");
    require(cr011::control_name(cr011::ControlId::CR005) == "CR005",
            "control name matches enum");
    const cr011::Decision decision = control->play(view);
    const std::string text = cr011::format_decision(decision);
    cr011::QueenAction queen;
    cr011::TrainAction train;
    const std::size_t newline = text.find('\n');
    require(newline != std::string::npos, "formatted decision has two lines");
    require(cr011::parse_queen_action(text.substr(0, newline), queen),
            "formatted queen action parses");
    require(cr011::parse_train_action(
                text.substr(newline + 1, text.size() - newline - 2), train),
            "formatted train action parses");
    require(queen == decision.queen && train == decision.train,
            "formatted decision round-trips");

    cr011::metrics::TurnEventRecorder recorder;
    recorder.record_order_request(1, cr011::metrics::OrderKind::Build,
                                  cr011::metrics::Role::Mine,
                                  cr011::metrics::UnitKind::Knight, 0);
    recorder.record_income(1, 4, 1);
    const cr011::metrics::GameMetrics metrics = recorder.compute();
    require(metrics.order_requests_total == 1, "metrics order count");
    require(metrics.total_income_total == 5, "metrics income total");
    require(!cr011::metrics::to_jsonl(metrics).empty(), "metrics serialize");
}
