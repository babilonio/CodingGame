// CR-011 Wave 0 public observation contract and frozen-control adapters.
//
// This header deliberately exposes only the fields a submitted bot can see
// through the CodinGame protocol: turn clock, own gold, touched site, public
// site/unit snapshots with fog-of-war masking, and the decision types.  It
// never carries the RNG seed, enemy gold, hidden mine reserves, simulator
// state, future turns, or candidate identity.
//
// The header is fully self-contained and inline-only so it is safe to include
// from any number of translation units. Frozen control implementations live
// behind controls.hpp / controls.cpp instead of being included here.
#pragma once

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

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
// by the observer and at distance >= 300 from the own queen have gold/cap
// masked to -1 and a mine's rate masked to -1. Tower HP and barracks timers
// remain public.
//
// The mask fails closed: if the own Queen is missing or ambiguous (zero or
// more than one own unit with type == -1), every non-owned site's hidden
// fields (gold, cap and mine rate) are masked. Own sites stay visible.
inline void enforce_public_visibility(PublicView& view) {
    const PublicUnit* own_queen = nullptr;
    int own_queens = 0;
    for (const auto& u : view.units) {
        if (u.side == 0 && u.type == -1) {
            own_queen = &u;
            ++own_queens;
        }
    }
    const bool unique_own_queen = own_queens == 1;
    for (auto& s : view.sites) {
        if (s.side == 0) continue;
        bool hidden = !unique_own_queen;
        if (!hidden) {
            const double dx = s.x - own_queen->x;
            const double dy = s.y - own_queen->y;
            hidden = dx * dx + dy * dy >= 90000.0;
        }
        if (hidden) {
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
// Game::touched(seat), and Game::spec.turns (matching cr011::physics::Game).
// The template keeps the simulator header itself out of the public contract.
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
    return observe_public_view(game, seat, game.spec.turns);
}

// ---------------------------------------------------------------------------
// Frozen control adapter plumbing (generic; frozen specializations live in
// controls.hpp / controls.cpp so this header remains multi-TU safe)
// ---------------------------------------------------------------------------

template <class PlayerT>
struct ControlAdapterTraits;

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

namespace detail {

inline bool split_space_tokens(const std::string& line,
                               std::vector<std::string>& out) {
    out.clear();
    if (line.empty()) return false;
    std::size_t start = 0;
    while (true) {
        const std::size_t pos = line.find(' ', start);
        if (pos == std::string::npos) {
            if (start == line.size()) return false;
            out.push_back(line.substr(start));
            return true;
        }
        if (pos == start) return false;
        out.push_back(line.substr(start, pos - start));
        start = pos + 1;
    }
}

inline bool parse_int_token(const std::string& token, int& out) {
    if (token.empty()) return false;
    std::size_t i = 0;
    bool negative = false;
    if (token[0] == '-') {
        negative = true;
        ++i;
        if (i == token.size()) return false;
    }
    long long value = 0;
    const long long limit = negative ? 2147483648LL : 2147483647LL;
    for (; i < token.size(); ++i) {
        const char ch = token[i];
        if (ch < '0' || ch > '9') return false;
        value = value * 10 + static_cast<long long>(ch - '0');
        if (value > limit) return false;
    }
    out = negative ? static_cast<int>(-value) : static_cast<int>(value);
    return true;
}

}  // namespace detail

inline bool parse_queen_action(const std::string& line, QueenAction& out) {
    std::vector<std::string> tokens;
    if (!detail::split_space_tokens(line, tokens)) return false;
    if (tokens[0] == "WAIT") {
        if (tokens.size() != 1) return false;
        out = QueenAction::wait();
        return true;
    }
    if (tokens[0] == "MOVE") {
        int x = 0;
        int y = 0;
        if (tokens.size() != 3 || !detail::parse_int_token(tokens[1], x) ||
            !detail::parse_int_token(tokens[2], y)) {
            return false;
        }
        out = QueenAction::move(x, y);
        return true;
    }
    if (tokens[0] == "BUILD") {
        int site = -1;
        if (tokens.size() != 3 || !detail::parse_int_token(tokens[1], site) ||
            site < 0) {
            return false;
        }
        BuildKind kind = BuildKind::Mine;
        if (!parse_build_kind(tokens[2], kind)) return false;
        out = QueenAction::build_at(site, kind);
        return true;
    }
    return false;
}

inline bool parse_train_action(const std::string& line, TrainAction& out) {
    std::vector<std::string> tokens;
    if (!detail::split_space_tokens(line, tokens)) return false;
    if (tokens[0] != "TRAIN") return false;
    TrainAction result;
    for (std::size_t i = 1; i < tokens.size(); ++i) {
        int id = 0;
        if (!detail::parse_int_token(tokens[i], id) || id < 0) return false;
        result.sites.push_back(id);
    }
    out = std::move(result);
    return true;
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

}  // namespace cr011
