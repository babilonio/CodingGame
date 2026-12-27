// CR-011 Wave 1 · Multi-translation-unit linkage test, TU B (main).
#include "economic_opponents.hpp"

#include "../../w0/contracts/controls.hpp"
#include "../../w0/contracts/public_view.hpp"
#include "../../w0/physics/sim_adapter.hpp"

#include <iostream>
#include <string>

std::string multi_tu_economic_a_check();

int main() {
    try {
        cr011::physics::Game game(271828182, cr011::physics::Profile::Converged);
        const cr011::PublicView view =
            cr011::observe_public_view(game, 1, 250);
        auto engine = cr011::opponents::economic::makeEconomicOpponent(
            cr011::opponents::economic::EconomicOpponentId::Synchronized);
        const cr011::Decision decision = engine->play(view);
        if (cr011::format_decision(decision).empty()) {
            std::cerr << "multi-TU B: empty decision\n";
            return 1;
        }
        auto control = cr011::make_control(cr011::ControlId::CR010);
        if (cr011::format_decision(control->play(view)).empty()) {
            std::cerr << "multi-TU B: empty control decision\n";
            return 1;
        }
        std::cout << multi_tu_economic_a_check() << "\n";
        std::cout << "multi_tu_economic_b_check OK\n";
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 1;
    }
}
