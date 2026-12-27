// CR-011 Wave 1 DS-1C multi-translation-unit linkage test, TU B.
// Combined with test_pressure.cpp and controls.cpp to verify that
// pressure_opponents.hpp is fully inline/multi-TU safe.
#include "pressure_opponents.hpp"

#include "contracts/public_view.hpp"

#include <cstddef>

cr011::Decision pressure_tu_probe(const cr011::PublicView& view, int engine) {
    if (engine == 0) {
        cr011::opponents::pressure::DelayedForwardPressure p;
        return p.play(view);
    }
    if (engine == 1) {
        cr011::opponents::pressure::AggressiveAdaptive p;
        return p.play(view);
    }
    return cr011::Decision{};
}

std::size_t pressure_tu_type_bytes() {
    return sizeof(cr011::opponents::pressure::DelayedForwardPressure) +
           sizeof(cr011::opponents::pressure::AggressiveAdaptive);
}
