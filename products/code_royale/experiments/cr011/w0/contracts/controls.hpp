// CR-011 Wave 0 frozen-control facade.
//
// This header is lightweight and multi-translation-unit safe. All frozen
// control definitions live in controls.cpp, which must be compiled exactly
// once per binary and linked by every user (test_public_view, multi-TU tests,
// latency adapter drivers, arena builds).
#pragma once

#include "public_view.hpp"

#include <memory>
#include <string_view>

namespace cr011 {

enum class ControlId : int {
    CR005 = 0,
    CR007 = 1,
    CR008 = 2,
    CR009 = 3,
    CR010 = 4,
};

// Canonical protocol/control label: "CR005", "CR007", ..., "CR010".
std::string_view control_name(ControlId id);

// Construct a fresh adapter around the requested frozen control.
// Throws std::invalid_argument for an unknown ControlId.
std::unique_ptr<IPolicy> make_control(ControlId id);

}  // namespace cr011
