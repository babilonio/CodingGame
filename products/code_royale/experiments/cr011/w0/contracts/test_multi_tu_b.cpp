// CR-011 Wave 0 multi-translation-unit linkage test, TU B (main).
#include "public_view.hpp"
#include "controls.hpp"
#include "../physics/sim_adapter.hpp"
#include "../metrics/event_metrics.hpp"

#include <iostream>
#include <stdexcept>
#include <string>

void multi_tu_a_checks();

namespace {

void require(bool condition, const std::string& message) {
    if (!condition) {
        throw std::runtime_error("multi-TU B: " + message);
    }
}

}  // namespace

int main() {
    try {
        multi_tu_a_checks();

        cr011::physics::Game game(271828182, cr011::physics::Profile::Converged);
        const cr011::PublicView view = cr011::observe_public_view(game, 1);
        require(view.turn == 1 && view.remaining == game.spec.turns,
                "two-arg overload uses physics spec horizon");
        require(view.remaining == 250, "converged profile horizon is 250");

        const char* expected_names[] = {"CR005", "CR007", "CR008", "CR009",
                                        "CR010"};
        const cr011::ControlId ids[] = {
            cr011::ControlId::CR005, cr011::ControlId::CR007,
            cr011::ControlId::CR008, cr011::ControlId::CR009,
            cr011::ControlId::CR010};
        for (std::size_t i = 0; i < 5U; ++i) {
            require(cr011::control_name(ids[i]) == expected_names[i],
                    "control name");
            auto policy = cr011::make_control(ids[i]);
            require(policy != nullptr, "policy constructed");
            const cr011::Decision decision = policy->play(view);
            cr011::QueenAction queen;
            cr011::TrainAction train;
            const std::string text = cr011::format_decision(decision);
            const std::size_t newline = text.find('\n');
            require(newline != std::string::npos,
                    "control decision has two lines");
            require(cr011::parse_queen_action(text.substr(0, newline), queen),
                    "control queen action parses");
            require(cr011::parse_train_action(
                        text.substr(newline + 1, text.size() - newline - 2),
                        train),
                    "control train action parses");
        }

        cr011::metrics::PairOutcomeInput pair;
        pair.baseline_outcome = cr011::metrics::Outcome::Loss;
        pair.candidate_outcome = cr011::metrics::Outcome::Win;
        const auto paired =
            cr011::metrics::compute_pair_outcomes({pair});
        require(paired.pairs_total == 1 && paired.converted == 1,
                "paired outcomes compute");

        std::cout << "test_multi_tu OK\n";
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 1;
    }
}
