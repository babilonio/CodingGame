// CR-011 Wave 1 DS-1D second translation unit for multi-TU linkage testing.
#include "counter_opponents.hpp"
#include "../../w0/contracts/controls.hpp"

#include <string>

std::string counter_tu2_decision(const cr011::PublicView& view, bool stress) {
    if (stress) {
        cr011::opponents::counter::IndependentStressBoss policy;
        return cr011::format_decision(policy.play(view));
    }
    cr011::opponents::counter::HeavyDefenseCounter policy;
    return cr011::format_decision(policy.play(view));
}

std::string counter_tu2_control_name() {
    return std::string(cr011::control_name(cr011::ControlId::CR005));
}
