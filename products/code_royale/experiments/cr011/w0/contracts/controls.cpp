// CR-011 Wave 0 frozen-control definitions (compiled once per binary).
//
// Each frozen control is included read-only under an isolated namespace with
// LOCAL_ARENA suppressing its standalone main(). The five sources are only
// ever compiled in this translation unit, so public_view.hpp and controls.hpp
// stay free of frozen definitions and safe for arbitrary multi-TU linkage.
#include "controls.hpp"

#ifndef LOCAL_ARENA
#define LOCAL_ARENA 1
#endif

#define strategy cr011_cr005
#include "../../../../releases/42109365.cpp"
#undef strategy

#define strategy cr011_cr007
#include "../../../cr007/candidate.cpp"
#undef strategy

#define strategy cr011_cr008
#include "../../../cr008/candidate.cpp"
#undef strategy

#define strategy cr011_cr009
#include "../../../cr009/candidate.cpp"
#undef strategy

#define strategy cr011_cr010
#include "../../../cr010/candidate.cpp"
#undef strategy

namespace cr011 {

template <>
struct ControlAdapterTraits<cr011_cr005::Player> {
    using Site = cr011_cr005::Site;
    using Unit = cr011_cr005::Unit;
};

template <>
struct ControlAdapterTraits<cr011_cr007::Player> {
    using Site = cr011_cr007::Site;
    using Unit = cr011_cr007::Unit;
};

template <>
struct ControlAdapterTraits<cr011_cr008::Player> {
    using Site = cr011_cr008::Site;
    using Unit = cr011_cr008::Unit;
};

template <>
struct ControlAdapterTraits<cr011_cr009::Player> {
    using Site = cr011_cr009::Site;
    using Unit = cr011_cr009::Unit;
};

template <>
struct ControlAdapterTraits<cr011_cr010::Player> {
    using Site = cr011_cr010::Site;
    using Unit = cr011_cr010::Unit;
};

using Cr005Adapter = ControlAdapter<cr011_cr005::Player>;
using Cr007Adapter = ControlAdapter<cr011_cr007::Player>;
using Cr008Adapter = ControlAdapter<cr011_cr008::Player>;
using Cr009Adapter = ControlAdapter<cr011_cr009::Player>;
using Cr010Adapter = ControlAdapter<cr011_cr010::Player>;

std::string_view control_name(ControlId id) {
    switch (id) {
        case ControlId::CR005:
            return "CR005";
        case ControlId::CR007:
            return "CR007";
        case ControlId::CR008:
            return "CR008";
        case ControlId::CR009:
            return "CR009";
        case ControlId::CR010:
            return "CR010";
    }
    throw std::invalid_argument("invalid ControlId");
}

std::unique_ptr<IPolicy> make_control(ControlId id) {
    switch (id) {
        case ControlId::CR005:
            return std::unique_ptr<IPolicy>(new Cr005Adapter());
        case ControlId::CR007:
            return std::unique_ptr<IPolicy>(new Cr007Adapter());
        case ControlId::CR008:
            return std::unique_ptr<IPolicy>(new Cr008Adapter());
        case ControlId::CR009:
            return std::unique_ptr<IPolicy>(new Cr009Adapter());
        case ControlId::CR010:
            return std::unique_ptr<IPolicy>(new Cr010Adapter());
    }
    throw std::invalid_argument("invalid ControlId");
}

}  // namespace cr011
