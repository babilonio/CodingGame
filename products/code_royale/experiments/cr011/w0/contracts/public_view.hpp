// CR-011 Wave 0 public observation contract and frozen-control adapters.
//
// This header deliberately exposes only the fields a submitted bot can see
// through the CodinGame protocol: turn clock, own gold, touched site, public
// site/unit snapshots with fog-of-war masking, and the decision types.  It
// never carries the RNG seed, enemy gold, hidden mine reserves, simulator
// state, future turns, or candidate identity.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

// The frozen controls are included read-only. LOCAL_ARENA suppresses their
// standalone main() functions. Each copy is namespaced uniquely so multiple
// controls can coexist in one translation unit without touching frozen files.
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

// Public site snapshot in the observing player's perspective:
//   side: 0 = own, 1 = enemy, -1 = neutral
//   kind: -1 = empty, 0 = mine, 1 = tower, 2 = barracks
//   value: mine rate, tower HP, or barracks training timer
//   sub: barracks subtype (0 knight, 1 archer, 2 giant), otherwise -1
//   gold/cap: -1 when hidden by the 300-unit visibility rule
struct PublicSite {
    int id = -1;
    double x = 0.0;
    double y = 0.0;
    int r = 0;
    int gold = -1;
    int cap = -1;
    int kind = -1;
    int side = -1;
    int value = -1;
    int sub = -1;

    bool operator==(const PublicSite& o) const {
        return id == o.id && x == o.x && y == o.y && r == o.r &&
               gold == o.gold && cap == o.cap && kind == o.kind &&
               side == o.side && value == o.value && sub == o.sub;
    }
    bool operator!=(const PublicSite& o) const { return !(*this == o); }
};

// Public unit snapshot in the observing player's perspective.
//   side: 0 = own, 1 = enemy
//   type: -1 = queen, 0 = knight, 1 = archer, 2 = giant
struct PublicUnit {
    double x = 0.0;
    double y = 0.0;
    int side = 0;
    int type = -2;
    int hp = 0;

    bool operator==(const PublicUnit& o) const {
        return x == o.x && y == o.y && side == o.side && type == o.type &&
               hp == o.hp;
    }
    bool operator!=(const PublicUnit& o) const { return !(*this == o); }
};

struct PublicView {
    int turn = 0;       // 1-based turn about to be played (1..total turns)
    int remaining = 0;  // turns left including this one
    int gold = 0;       // own gold only
    int touched = -1;   // site currently touched by own queen, or -1
    std::vector<PublicSite> sites;
    std::vector<PublicUnit> units;

    bool operator==(const PublicView& o) const {
        return turn == o.turn && remaining == o.remaining && gold == o.gold &&
               touched == o.touched && sites == o.sites && units == o.units;
    }
    bool operator!=(const PublicView& o) const { return !(*this == o); }
};

enum class BuildKind : int {
    Mine = 0,
    Tower = 1,
    BarracksKnight = 2,
    BarracksArcher = 3,
    BarracksGiant = 4,
};

struct QueenAction {
    enum class Kind { Wait, Move, Build };
    Kind kind = Kind::Wait;
    int x = 0;
    int y = 0;
    int site = -1;
    BuildKind building = BuildKind::Mine;

    static QueenAction wait() { return QueenAction{}; }
    static QueenAction move(int mx, int my) {
        QueenAction a;
        a.kind = Kind::Move;
        a.x = mx;
        a.y = my;
        return a;
    }
    static QueenAction build_at(int id, BuildKind b) {
        QueenAction a;
        a.kind = Kind::Build;
        a.site = id;
        a.building = b;
        return a;
    }

    bool operator==(const QueenAction& o) const {
        if (kind != o.kind) return false;
        if (kind == Kind::Move) return x == o.x && y == o.y;
        if (kind == Kind::Build)
            return site == o.site && building == o.building;
        return true;
    }
    bool operator!=(const QueenAction& o) const { return !(*this == o); }
};

struct TrainAction {
    // Barracks site ids ordered exactly as they will appear after TRAIN.
    std::vector<int> sites;

    bool operator==(const TrainAction& o) const { return sites == o.sites; }
    bool operator!=(const TrainAction& o) const { return !(*this == o); }
};

struct Decision {
    QueenAction queen;
    TrainAction train;

    bool operator==(const Decision& o) const {
        return queen == o.queen && train == o.train;
    }
    bool operator!=(const Decision& o) const { return !(*this == o); }
};

// Narrow policy/opponent interface. Implementations receive only PublicView
// and must be deterministic with respect to it (plus their own remembered
// public observations).
class IPolicy {
public:
    virtual ~IPolicy() = default;
    virtual Decision play(const PublicView& view) = 0;
};

using IOpponent = IPolicy;

// Apply the protocol's 300-unit visibility rule to an already
// perspective-rotated public view. This is defense in depth: sites not owned
// by the observer and at distance >= 300 have gold/cap masked to -1 and a
// mine's rate masked to -1. Tower HP and barracks timers remain public.
inline void enforce_public_visibility(PublicView& view) {
    bool have_own_queen = false;
    double qx = 0.0;
    double qy = 0.0;
    for (const auto& u : view.units) {
        if (u.side == 0 && u.type == -1) {
            qx = u.x;
            qy = u.y;
            have_own_queen = true;
            break;
        }
    }
    if (!have_own_queen) return;
    for (auto& s : view.sites) {
        if (s.side == 0) continue;
        const double dx = s.x - qx;
        const double dy = s.y - qy;
        if (dx * dx + dy * dy >= 90000.0) {
            s.gold = -1;
            s.cap = -1;
            if (s.kind == 0) s.value = -1;
        }
    }
}

// Build a PublicView from protocol/public observations and enforce fog of war.
inline PublicView make_public_view(int turn, int remaining, int gold, int touched,
                                   std::vector<PublicSite> sites,
                                   std::vector<PublicUnit> units) {
    PublicView view;
    view.turn = turn;
    view.remaining = remaining;
    view.gold = gold;
    view.touched = touched;
    view.sites = std::move(sites);
    view.units = std::move(units);
    enforce_public_visibility(view);
    return view;
}

// Extract only public observations from a simulator-like object exposing
// Game::observe(seat, site_callback, unit_callback), Game::turn, Game::gold,
// Game::touched(seat), and Game::profile.turns. The template keeps the
// simulator header itself out of the public contract.
template <class GameT>
inline PublicView observe_public_view(const GameT& game, int seat,
                                      int total_turns) {
    PublicView view;
    view.turn = game.turn + 1;
    view.remaining = total_turns - game.turn;
    if (view.remaining < 0) view.remaining = 0;
    view.gold = game.gold[seat];
    view.touched = game.touched(seat);
    game.observe(
        seat,
        [&](const auto& s) {
            PublicSite ps;
            ps.id = s.id;
            ps.x = s.x;
            ps.y = s.y;
            ps.r = s.r;
            ps.gold = s.gold;
            ps.cap = s.cap;
            ps.kind = s.kind;
            ps.side = s.side;
            ps.value = s.a;
            ps.sub = s.b;
            view.sites.push_back(ps);
        },
        [&](const auto& u) {
            PublicUnit pu;
            pu.x = u.x;
            pu.y = u.y;
            pu.side = u.side;
            pu.type = u.type;
            pu.hp = u.hp;
            view.units.push_back(pu);
        });
    enforce_public_visibility(view);
    return view;
}

template <class GameT>
inline PublicView observe_public_view(const GameT& game, int seat) {
    return observe_public_view(game, seat, game.profile.turns);
}

// ---------------------------------------------------------------------------
// Frozen control adapters
// ---------------------------------------------------------------------------

template <class PlayerT>
struct ControlAdapterTraits;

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

inline const char* build_kind_name(BuildKind kind) {
    switch (kind) {
        case BuildKind::Mine:
            return "MINE";
        case BuildKind::Tower:
            return "TOWER";
        case BuildKind::BarracksKnight:
            return "BARRACKS-KNIGHT";
        case BuildKind::BarracksArcher:
            return "BARRACKS-ARCHER";
        case BuildKind::BarracksGiant:
            return "BARRACKS-GIANT";
    }
    throw std::invalid_argument("invalid BuildKind");
}

inline bool parse_build_kind(const std::string& token, BuildKind& out) {
    if (token == "MINE") {
        out = BuildKind::Mine;
    } else if (token == "TOWER") {
        out = BuildKind::Tower;
    } else if (token == "BARRACKS-KNIGHT") {
        out = BuildKind::BarracksKnight;
    } else if (token == "BARRACKS-ARCHER") {
        out = BuildKind::BarracksArcher;
    } else if (token == "BARRACKS-GIANT") {
        out = BuildKind::BarracksGiant;
    } else {
        return false;
    }
    return true;
}

inline bool parse_queen_action(const std::string& line, QueenAction& out) {
    std::istringstream in(line);
    std::string cmd;
    if (!(in >> cmd)) return false;
    if (cmd == "WAIT") {
        std::string extra;
        if (in >> extra) return false;
        out = QueenAction::wait();
        return true;
    }
    if (cmd == "MOVE") {
        int x = 0;
        int y = 0;
        std::string extra;
        if (!(in >> x >> y) || (in >> extra)) return false;
        out = QueenAction::move(x, y);
        return true;
    }
    if (cmd == "BUILD") {
        int site = -1;
        std::string type;
        std::string extra;
        if (!(in >> site >> type) || (in >> extra) || site < 0) return false;
        BuildKind kind = BuildKind::Mine;
        if (!parse_build_kind(type, kind)) return false;
        out = QueenAction::build_at(site, kind);
        return true;
    }
    return false;
}

inline bool parse_train_action(const std::string& line, TrainAction& out) {
    std::istringstream in(line);
    std::string cmd;
    if (!(in >> cmd) || cmd != "TRAIN") return false;
    out = TrainAction{};
    int id = 0;
    while (in >> id) {
        if (id < 0) return false;
        out.sites.push_back(id);
    }
    return in.eof();
}

// Exact two-line CodinGame protocol output (each line newline-terminated).
inline std::string format_queen_action(const QueenAction& action) {
    switch (action.kind) {
        case QueenAction::Kind::Wait:
            return "WAIT";
        case QueenAction::Kind::Move:
            return "MOVE " + std::to_string(action.x) + " " +
                   std::to_string(action.y);
        case QueenAction::Kind::Build:
            if (action.site < 0) throw std::invalid_argument("negative build site");
            return "BUILD " + std::to_string(action.site) + " " +
                   build_kind_name(action.building);
    }
    throw std::invalid_argument("invalid QueenAction::Kind");
}

inline std::string format_train_action(const TrainAction& action) {
    std::string line = "TRAIN";
    for (int id : action.sites) {
        if (id < 0) throw std::invalid_argument("negative train site");
        line += " " + std::to_string(id);
    }
    return line;
}

inline std::string format_decision(const Decision& decision) {
    return format_queen_action(decision.queen) + "\n" +
           format_train_action(decision.train) + "\n";
}

template <class PlayerT>
class ControlAdapter : public IPolicy {
public:
    using Traits = ControlAdapterTraits<PlayerT>;
    using Site = typename Traits::Site;
    using Unit = typename Traits::Unit;

    ControlAdapter() = default;
    explicit ControlAdapter(PlayerT player) : player_(std::move(player)) {}

    Decision play(const PublicView& view) override {
        std::vector<Site> sites;
        sites.reserve(view.sites.size());
        for (const auto& s : view.sites) {
            Site out{};
            out.id = s.id;
            out.x = s.x;
            out.y = s.y;
            out.r = s.r;
            out.gold = s.gold;
            out.cap = s.cap;
            out.kind = s.kind;
            out.side = s.side;
            out.value = s.value;
            out.sub = s.sub;
            sites.push_back(out);
        }
        std::vector<Unit> units;
        units.reserve(view.units.size());
        for (const auto& u : view.units) {
            Unit out{};
            out.x = u.x;
            out.y = u.y;
            out.side = u.side;
            out.type = u.type;
            out.hp = u.hp;
            units.push_back(out);
        }
        auto orders = player_.play(sites, units, view.gold, view.touched);
        Decision decision;
        if (!parse_queen_action(orders.first, decision.queen))
            throw std::runtime_error("frozen control returned malformed queen action");
        if (!parse_train_action(orders.second, decision.train))
            throw std::runtime_error("frozen control returned malformed train action");
        return decision;
    }

    PlayerT& player() { return player_; }
    const PlayerT& player() const { return player_; }

private:
    PlayerT player_;
};

using Cr005Adapter = ControlAdapter<cr011_cr005::Player>;
using Cr007Adapter = ControlAdapter<cr011_cr007::Player>;
using Cr008Adapter = ControlAdapter<cr011_cr008::Player>;
using Cr009Adapter = ControlAdapter<cr011_cr009::Player>;
using Cr010Adapter = ControlAdapter<cr011_cr010::Player>;

}  // namespace cr011
