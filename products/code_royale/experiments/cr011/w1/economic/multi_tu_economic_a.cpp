// CR-011 Wave 1 · Multi-translation-unit linkage test, TU A.
//
// Compiled separately from multi_tu_economic_b.cpp and controls.cpp to prove
// economic_opponents.hpp is multi-TU-safe (no duplicate non-inline symbols).
#include "economic_opponents.hpp"

#include "../../w0/contracts/controls.hpp"
#include "../../w0/contracts/public_view.hpp"
#include "../../w0/physics/sim_adapter.hpp"

#include <memory>
#include <string>

std::string multi_tu_economic_a_check() {
    using cr011::opponents::economic::EconomicOpponentId;
    using cr011::opponents::economic::makeEconomicOpponent;

    cr011::physics::Game game(314159265, cr011::physics::Profile::Gold);
    const cr011::PublicView view =
        cr011::observe_public_view(game, 0, 250);
    if (view.turn != 1 || view.remaining != 250) {
        throw std::runtime_error("multi-TU A: public view clock");
    }

    for (EconomicOpponentId id : {EconomicOpponentId::DoublePunch,
                                  EconomicOpponentId::Synchronized}) {
        std::unique_ptr<cr011::IOpponent> engine = makeEconomicOpponent(id);
        const cr011::Decision decision = engine->play(view);
        const std::string text = cr011::format_decision(decision);
        const std::size_t nl = text.find('\n');
        if (nl == std::string::npos ||
            text.find('\n', nl + 1) != text.size() - 1) {
            throw std::runtime_error("multi-TU A: two-line decision");
        }
        cr011::QueenAction queen;
        cr011::TrainAction train;
        if (!cr011::parse_queen_action(text.substr(0, nl), queen) ||
            !cr011::parse_train_action(
                text.substr(nl + 1, text.size() - nl - 2), train) ||
            queen != decision.queen || train != decision.train) {
            throw std::runtime_error("multi-TU A: decision round-trip");
        }
    }

    std::unique_ptr<cr011::IOpponent> control =
        cr011::make_control(cr011::ControlId::CR005);
    const cr011::Decision controlDecision = control->play(view);
    if (cr011::format_decision(controlDecision).empty()) {
        throw std::runtime_error("multi-TU A: control decision");
    }
    return "multi_tu_economic_a_check OK";
}
