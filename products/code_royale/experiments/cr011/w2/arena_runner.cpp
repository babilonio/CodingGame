// CR-011 Wave 2 unified offline arena runner.
//
// Links w0/contracts/controls.cpp exactly once. Supports:
//   --candidate <CR005|CR007|CR008|CR009|CR010|neg_*|external>
//   --suite <panel|h2h>
//   --profiles <gold,converged,drift_a,drift_b>
//   --seeds <path>
//   --shard <idx>/<total>
//   --output <csv_path>   (omit for stdout)
//
// Raw seeds are never written to CSV outputs; layouts use opaque IDs L000..
// Project start/travel/complete/abandon events are tracked strictly from
// public commands and completed builds so frozen controls and standalone
// CR-011 candidates are measured identically.
#include "negative_controls.hpp"

#include "../w0/contracts/controls.hpp"
#include "../w0/contracts/public_view.hpp"
#include "../w0/metrics/event_metrics.hpp"
#include "../w0/physics/sim_adapter.hpp"
#include "../w1/counter/counter_opponents.hpp"
#include "../w1/economic/economic_opponents.hpp"
#include "../w1/fortress/compact_fortress.hpp"
#include "../w1/pressure/pressure_opponents.hpp"

#ifdef CR011_CANDIDATE_HEADER
#include CR011_CANDIDATE_HEADER
#endif

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {

using cr011::BuildKind;
using cr011::ControlId;
using cr011::Decision;
using cr011::IPolicy;
using cr011::PublicView;
using cr011::QueenAction;
using cr011::metrics::DamageTarget;
using cr011::metrics::GameMeta;
using cr011::metrics::GameMetrics;
using cr011::metrics::OrderKind;
using cr011::metrics::Outcome;
using cr011::metrics::Role;
using cr011::metrics::Side;
using cr011::metrics::TurnEventRecorder;
using cr011::metrics::UnitKind;
using cr011::physics::Game;
using cr011::physics::Order;
using cr011::physics::Profile;

struct OpponentSpec {
    const char* id;
    const char* family;
};

constexpr std::array<OpponentSpec, 7> kPanelSpecs = {{
    {"economic_double_punch", "economic_double_punch"},
    {"synchronized_producer", "synchronized_producer"},
    {"compact_fortress_boss", "boss_fortress"},
    {"independent_stress_boss", "boss_fortress"},
    {"delayed_forward", "delayed_forward"},
    {"aggressive_adaptive", "aggressive_adaptive"},
    {"heavy_defense", "heavy_defense"},
}};

constexpr std::array<OpponentSpec, 5> kH2HSpecs = {{
    {"ctrl_cr005", "ctrl_cr005"},
    {"ctrl_cr007", "ctrl_cr007"},
    {"ctrl_cr008", "ctrl_cr008"},
    {"ctrl_cr009", "ctrl_cr009"},
    {"ctrl_cr010", "ctrl_cr010"},
}};

std::unique_ptr<IPolicy> make_panel_opponent(const std::string& id) {
    if (id == "economic_double_punch")
        return std::make_unique<cr011::opponents::economic::EconomicDoublePunch>();
    if (id == "synchronized_producer")
        return std::make_unique<cr011::opponents::economic::SynchronizedProducer>();
    if (id == "compact_fortress_boss")
        return std::make_unique<cr011::opponents::fortress::CompactFortressBoss>();
    if (id == "independent_stress_boss")
        return std::make_unique<cr011::opponents::counter::IndependentStressBoss>();
    if (id == "delayed_forward")
        return std::make_unique<cr011::opponents::pressure::DelayedForwardPressure>();
    if (id == "aggressive_adaptive")
        return std::make_unique<cr011::opponents::pressure::AggressiveAdaptive>();
    if (id == "heavy_defense")
        return std::make_unique<cr011::opponents::counter::HeavyDefenseCounter>();
    throw std::invalid_argument("unknown panel opponent: " + id);
}

std::unique_ptr<IPolicy> make_control_by_name(const std::string& name) {
    if (name == "CR005" || name == "ctrl_cr005")
        return cr011::make_control(ControlId::CR005);
    if (name == "CR007" || name == "ctrl_cr007")
        return cr011::make_control(ControlId::CR007);
    if (name == "CR008" || name == "ctrl_cr008")
        return cr011::make_control(ControlId::CR008);
    if (name == "CR009" || name == "ctrl_cr009")
        return cr011::make_control(ControlId::CR009);
    if (name == "CR010" || name == "ctrl_cr010")
        return cr011::make_control(ControlId::CR010);
    return nullptr;
}

std::unique_ptr<IPolicy> make_candidate(const std::string& name) {
    if (auto ctrl = make_control_by_name(name)) return ctrl;
    if (auto neg = cr011::w2::make_negative_control(name)) return neg;
#ifdef CR011_CANDIDATE_HEADER
    if (name == "external") return cr011_make_external_candidate();
#endif
    throw std::invalid_argument("unknown candidate: " + name);
}

Role role_from_build(BuildKind kind) {
    switch (kind) {
        case BuildKind::Mine: return Role::Mine;
        case BuildKind::Tower: return Role::Tower;
        case BuildKind::BarracksKnight: return Role::KnightBarracks;
        case BuildKind::BarracksArcher: return Role::BarracksArcher;
        case BuildKind::BarracksGiant: return Role::GiantBarracks;
    }
    return Role::Mine;
}

Role role_from_site(int kind, int sub) {
    if (kind == 0) return Role::Mine;
    if (kind == 1) return Role::Tower;
    if (kind == 2) {
        if (sub == 1) return Role::BarracksArcher;
        if (sub == 2) return Role::GiantBarracks;
        return Role::KnightBarracks;
    }
    return Role::Mine;
}

UnitKind unit_from_type(int type) {
    if (type == 1) return UnitKind::Archer;
    if (type == 2) return UnitKind::Giant;
    return UnitKind::Knight;
}

double dist_sq(double ax, double ay, double bx, double by) {
    const double dx = ax - bx;
    const double dy = ay - by;
    return dx * dx + dy * dy;
}

std::string layout_id_for(std::size_t index, std::size_t total) {
    std::size_t width = 3;
    std::size_t n = total;
    while (n >= 1000) {
        ++width;
        n /= 10;
    }
    std::ostringstream oss;
    oss << 'L';
    const std::string digits = std::to_string(index);
    if (digits.size() < width) oss << std::string(width - digits.size(), '0');
    oss << digits;
    return oss.str();
}

std::vector<int64_t> read_seeds(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open seeds file: " + path);
    std::vector<int64_t> seeds;
    int64_t s = 0;
    while (in >> s) seeds.push_back(s);
    if (seeds.empty()) throw std::runtime_error("empty seeds file: " + path);
    return seeds;
}

std::vector<Profile> parse_profiles(const std::string& csv) {
    std::vector<Profile> profiles;
    std::istringstream in(csv);
    std::string tok;
    while (std::getline(in, tok, ',')) {
        if (tok.empty()) continue;
        Profile p{};
        if (!cr011::physics::parseProfile(tok, p))
            throw std::invalid_argument("unknown profile: " + tok);
        profiles.push_back(p);
    }
    if (profiles.empty()) throw std::invalid_argument("empty profile list");
    return profiles;
}

struct Row {
    std::string layout_id;
    int seat = 0;
    std::string opponent;
    std::string family;
    std::string profile;
    std::string score;
    int turns = 0;
    int own_score = 0;
    int opp_score = 0;
    int cand_warnings = 0;
    int cand_faults = 0;
    int opp_warnings = 0;
    int opp_faults = 0;
    int exposed_turns = 0;
    int survived_horizon = 0;
    int early_death = 0;
    int late_death = 0;
    int k_purchases = 0;
    int k_spawned = 0;
    int k_useful = 0;
    int k_damage = 0;
    int late_k_purchases = 0;
    int late_k_spawned = 0;
    int late_k_useful = 0;
    int late_k_damage = 0;
    int late_unproductive = 0;
    int giant_purchases = 0;
    int giant_tower_damage = 0;
    int pressure_active_turns = 0;
    int pressure_gap_turns = 0;
    int abandoned_projects = 0;
    int wasted_project_travel = 0;
    int repeated_failed_projects = 0;
    int raid_mine_losses = 0;
    int raid_recoveries = 0;
    int protected_income_turns = 0;
    int connected_defense_turns = 0;
    int unprotected_retreat_turns = 0;
};

constexpr const char* kCsvHeader =
    "layout_id,seat,opponent,family,profile,score,turns,own_score,opp_score,"
    "cand_warnings,cand_faults,opp_warnings,opp_faults,"
    "exposed_turns,survived_horizon,early_death,late_death,"
    "k_purchases,k_spawned,k_useful,k_damage,"
    "late_k_purchases,late_k_spawned,late_k_useful,late_k_damage,"
    "late_unproductive,giant_purchases,giant_tower_damage,"
    "pressure_active_turns,pressure_gap_turns,"
    "abandoned_projects,wasted_project_travel,repeated_failed_projects,"
    "raid_mine_losses,raid_recoveries,"
    "protected_income_turns,connected_defense_turns,unprotected_retreat_turns\n";

void write_row(std::ostream& out, const Row& r) {
    out << r.layout_id << ',' << r.seat << ',' << r.opponent << ','
        << r.family << ',' << r.profile << ',' << r.score << ','
        << r.turns << ',' << r.own_score << ',' << r.opp_score << ','
        << r.cand_warnings << ',' << r.cand_faults << ','
        << r.opp_warnings << ',' << r.opp_faults << ','
        << r.exposed_turns << ',' << r.survived_horizon << ','
        << r.early_death << ',' << r.late_death << ','
        << r.k_purchases << ',' << r.k_spawned << ','
        << r.k_useful << ',' << r.k_damage << ','
        << r.late_k_purchases << ',' << r.late_k_spawned << ','
        << r.late_k_useful << ',' << r.late_k_damage << ','
        << r.late_unproductive << ',' << r.giant_purchases << ','
        << r.giant_tower_damage << ','
        << r.pressure_active_turns << ',' << r.pressure_gap_turns << ','
        << r.abandoned_projects << ',' << r.wasted_project_travel << ','
        << r.repeated_failed_projects << ','
        << r.raid_mine_losses << ',' << r.raid_recoveries << ','
        << r.protected_income_turns << ',' << r.connected_defense_turns << ','
        << r.unprotected_retreat_turns << '\n';
}

struct ActiveProject {
    int id = 0;
    int site = -1;
    Role role = Role::Mine;
    int miss_turns = 0;
    bool inferred = false;
    bool active() const { return id > 0; }
};

Row run_game(const std::string& layout_id, int64_t seed, int seat,
             const std::string& cand_name, const OpponentSpec& opp_spec,
             bool h2h_suite, Profile profile) {
    Game game(seed, profile);
    auto cand = make_candidate(cand_name);
    auto opp = h2h_suite ? make_control_by_name(opp_spec.id)
                         : make_panel_opponent(opp_spec.id);
    if (!opp) throw std::runtime_error("failed to create opponent");

    GameMeta meta;
    meta.game_id = layout_id + "_s" + std::to_string(seat) + "_" + opp_spec.id +
                   "_" + cr011::physics::profileName(profile);
    meta.pair_id = layout_id + "_s" + std::to_string(seat);
    meta.family = opp_spec.family;
    meta.profile = cr011::physics::profileName(profile);
    meta.side = Side::Candidate;
    meta.seat = seat;
    meta.configured_horizon = game.spec.turns;
    TurnEventRecorder recorder(meta);

    int cand_warnings = 0;
    int opp_warnings = 0;
    int late_k_purchases = 0;
    int giant_tower_damage = 0;
    int protected_income_turns = 0;
    int connected_defense_turns = 0;
    int unprotected_retreat_turns = 0;

    int next_proj_id = 0;
    ActiveProject proj;

    struct MinePrev {
        int gold = 0;
        int rate = 0;
    };

    while (!game.done()) {
        const int t = game.turn + 1;
        std::array<PublicView, 2> views{
            cr011::observe_public_view(game, 0),
            cr011::observe_public_view(game, 1),
        };
        const Decision cand_dec = cand->play(views[seat]);
        const Decision opp_dec = opp->play(views[1 - seat]);

        std::array<Order, 2> orders;
        orders[seat] = Order{cr011::format_queen_action(cand_dec.queen),
                             cr011::format_train_action(cand_dec.train)};
        orders[1 - seat] = Order{cr011::format_queen_action(opp_dec.queen),
                                 cr011::format_train_action(opp_dec.train)};

        // Snapshot own mines prior to step to distinguish demolition from exhaustion.
        std::map<int, MinePrev> prev_mines;
        for (const auto& s : game.sites) {
            if (s.side == seat && s.kind == 0) {
                prev_mines[s.id] = MinePrev{s.gold, s.a};
            }
        }

        // Public-command order logging and project tracking for candidate.
        const auto& action = cand_dec.queen;
        const auto& view = views[seat];
        const bool build = action.kind == QueenAction::Kind::Build;
        const bool move = action.kind == QueenAction::Kind::Move;
        int site_id = action.site;
        Role r = role_from_build(action.building);
        // MOVE can carry evaluation-only site/role intent in the unused
        // fields of QueenAction. Also catch unannotated center-directed trips.
        if (move) {
            const auto* own = cr011::w2::find_queen(view, 0);
            const auto* target = cr011::w2::find_site(view, site_id);
            if (site_id >= 0 && (!target || !own ||
                dist_sq(action.x, action.y, target->x, target->y) >=
                dist_sq(own->x, own->y, target->x, target->y)))
                throw std::runtime_error("invalid project waypoint");
            for (const auto& site : view.sites) {
                if (dist_sq(action.x, action.y, site.x, site.y) > 1) continue;
                if (target && target->id != site.id)
                    throw std::runtime_error("contradictory project destination");
                site_id = site.id;
                if (!target && proj.site == site_id) r = proj.role;
                break;
            }
        }
        recorder.record_order_request(t, build ? OrderKind::Build :
            move ? OrderKind::Move : OrderKind::Wait, r, UnitKind::Knight, site_id);
        if (build || (move && site_id >= 0)) {
            const bool traveling = move || view.touched != site_id;
            if (build && proj.site == site_id && proj.role != r && proj.inferred) {
                // A center-directed MOVE cannot reveal the intended role.
                r = proj.role;
            }
            if (!proj.active()) {
                proj.id = ++next_proj_id;
                proj.site = site_id;
                proj.role = r;
                proj.inferred = move && action.site < 0;
                proj.miss_turns = 0;
                recorder.record_project_start(t, proj.id, r, site_id);
            } else if (proj.site != site_id || proj.role != r) {
                recorder.record_project_abandon(t, proj.id);
                proj.id = ++next_proj_id;
                proj.site = site_id;
                proj.role = r;
                proj.inferred = move && action.site < 0;
                proj.miss_turns = 0;
                recorder.record_project_start(t, proj.id, r, site_id);
            } else {
                proj.miss_turns = 0;
            }
            if (traveling) recorder.record_project_travel(t, proj.id);
        } else {
            if (proj.active()) {
                ++proj.miss_turns;
                if (proj.miss_turns >= 2) {
                    recorder.record_project_abandon(t, proj.id);
                    proj = ActiveProject{};
                }
            }
        }

        for (int sid : cand_dec.train.sites) {
            UnitKind uk = UnitKind::Knight;
            if (sid >= 0 && sid < static_cast<int>(game.sites.size()) &&
                game.sites[static_cast<std::size_t>(sid)].kind == 2) {
                uk = unit_from_type(game.sites[static_cast<std::size_t>(sid)].b);
            }
            recorder.record_order_request(t, OrderKind::Train,
                                          Role::KnightBarracks, uk, sid);
        }

        game.step(orders);

        cand_warnings += static_cast<int>(game.events[seat].warnings.size());
        opp_warnings += static_cast<int>(game.events[1 - seat].warnings.size());

        const auto& tel = game.telemetry.back();
        for (const auto& ap : tel.accepted_purchases) {
            if (ap.side != seat) continue;
            const UnitKind uk = unit_from_type(ap.unit_type);
            recorder.record_purchase_accepted(t, ap.batch_id, uk, ap.site_id);
            if (uk == UnitKind::Knight && t >= 181) ++late_k_purchases;
        }
        for (const auto& cb : tel.completed_builds) {
            if (cb.side != seat) continue;
            const Role r = role_from_site(cb.kind, cb.sub);
            recorder.record_build_completed(t, cb.site_id, r);
            if (proj.active() && proj.site == cb.site_id && (proj.role == r || proj.inferred)) {
                recorder.record_project_complete(t, proj.id);
                proj = ActiveProject{};
            }
        }
        for (const auto& sb : tel.spawned_batches) {
            if (sb.side != seat) continue;
            recorder.record_batch_spawned(t, sb.batch_id, sb.batch_id,
                                          unit_from_type(sb.unit_type), sb.count);
        }
        for (const auto& eng : tel.batch_engagements) {
            if (eng.side != seat) continue;
            const UnitKind uk = unit_from_type(eng.unit_type);
            const DamageTarget dt =
                eng.target_is_queen
                    ? DamageTarget::Queen
                    : (eng.unit_type == 2 ? DamageTarget::Tower
                                          : DamageTarget::Other);
            recorder.record_batch_engagement(t, eng.batch_id, dt);
            if (eng.actual_damage > 0) {
                recorder.record_damage(t, eng.batch_id, uk, dt,
                                       eng.actual_damage);
                if (eng.unit_type == 2 && !eng.target_is_queen) {
                    giant_tower_damage += eng.actual_damage;
                }
            }
        }
        for (const auto& be : tel.batch_ended) {
            if (be.side != seat) continue;
            recorder.record_batch_ended(t, be.batch_id);
        }

        // Mine losses (demolished, not naturally exhausted).
        for (const auto& entry : prev_mines) {
            const auto& s = game.sites[static_cast<std::size_t>(entry.first)];
            const bool still_own_mine = s.side == seat && s.kind == 0;
            if (!still_own_mine && entry.second.gold > entry.second.rate) {
                recorder.record_mine_loss(t, entry.first);
            }
        }

        // Protected vs exposed income snapshot.
        int prot_inc = 0;
        int exp_inc = 0;
        for (const auto& s : game.sites) {
            if (s.side != seat || s.kind != 0) continue;
            bool threatened = false;
            for (const auto& u : game.creeps[1 - seat]) {
                if (u.type == 0 && dist_sq(u.x, u.y, s.x, s.y) < 240.0 * 240.0) {
                    threatened = true;
                    break;
                }
            }
            if (!threatened &&
                dist_sq(game.q[1 - seat].x, game.q[1 - seat].y, s.x, s.y) <
                    220.0 * 220.0) {
                threatened = true;
            }
            if (threatened) exp_inc += s.a;
            else prot_inc += s.a;
        }
        recorder.record_income(t, prot_inc, exp_inc);
        if (prot_inc > 0 && exp_inc == 0) ++protected_income_turns;

        // Connected defense overlap and pursuit cover snapshots.
        int cover = 0;
        for (const auto& s : game.sites) {
            if (s.side != seat || s.kind != 1 || s.a <= 0) continue;
            if (dist_sq(game.q[seat].x, game.q[seat].y, s.x, s.y) <
                static_cast<double>(s.b) * static_cast<double>(s.b)) {
                ++cover;
            }
        }
        const bool connected = cover >= 2;
        recorder.record_defense(t, connected);
        if (connected) ++connected_defense_turns;

        bool under_pursuit = false;
        for (const auto& u : game.creeps[1 - seat]) {
            if (u.type == 0 &&
                dist_sq(u.x, u.y, game.q[seat].x, game.q[seat].y) <
                    260.0 * 260.0) {
                under_pursuit = true;
                break;
            }
        }
        const bool useful_cover = cover >= 1;
        recorder.record_pursuit(t, under_pursuit, useful_cover);
        if (under_pursuit && !useful_cover) ++unprotected_retreat_turns;
    }

    const int own_score = game.fault[seat] ? -1 : std::max(0, game.q[seat].hp);
    const int opp_score =
        game.fault[1 - seat] ? -1 : std::max(0, game.q[1 - seat].hp);
    const Outcome out = own_score > opp_score
                            ? Outcome::Win
                            : (own_score < opp_score ? Outcome::Loss
                                                     : Outcome::Draw);
    recorder.set_outcome(out);
    recorder.record_terminal_turn(game.turn);
    if (!game.fault[seat] && game.q[seat].hp <= 0) {
        recorder.set_queen_death_turn(game.turn);
    }

    const GameMetrics m = recorder.compute();

    Row r;
    r.layout_id = layout_id;
    r.seat = seat;
    r.opponent = opp_spec.id;
    r.family = opp_spec.family;
    r.profile = cr011::physics::profileName(profile);
    r.score = own_score > opp_score ? "1"
                                    : (own_score < opp_score ? "0" : "0.5");
    r.turns = game.turn;
    r.own_score = own_score;
    r.opp_score = opp_score;
    r.cand_warnings = cand_warnings;
    r.cand_faults = game.fault[seat] ? 1 : 0;
    r.opp_warnings = opp_warnings;
    r.opp_faults = game.fault[1 - seat] ? 1 : 0;
    r.exposed_turns = std::max(0, game.turn - 180);
    r.survived_horizon =
        (game.turn == game.spec.turns && !game.fault[seat] && game.q[seat].hp > 0)
            ? 1
            : 0;
    r.early_death = (!game.fault[seat] && game.q[seat].hp <= 0 && game.turn <= 100)
                        ? 1
                        : 0;
    r.late_death = (!game.fault[seat] && game.q[seat].hp <= 0 && game.turn > 100)
                       ? 1
                       : 0;
    r.k_purchases = m.knight_purchases_accepted;
    r.k_spawned = m.knight_batches_spawned;
    r.k_useful = m.knight_batches_useful;
    r.k_damage = m.knight_contact_damage_total;
    r.late_k_purchases = late_k_purchases;
    r.late_k_spawned = m.late_knight_batches_spawned;
    r.late_k_useful = m.late_knight_batches_useful;
    r.late_k_damage = m.late_knight_contact_damage;
    r.late_unproductive = m.late_unproductive_purchases;
    r.giant_purchases = m.giant_purchases_accepted;
    r.giant_tower_damage = giant_tower_damage;
    r.pressure_active_turns = m.pressure_active_turns;
    r.pressure_gap_turns = m.pressure_gap_turns;
    r.abandoned_projects = m.projects_abandoned;
    r.wasted_project_travel = m.wasted_project_travel_turns;
    r.repeated_failed_projects = m.repeated_failed_projects;
    r.raid_mine_losses = m.mine_loss_count;
    r.raid_recoveries = m.raid_recoveries_completed;
    r.protected_income_turns = protected_income_turns;
    r.connected_defense_turns = connected_defense_turns;
    r.unprotected_retreat_turns = unprotected_retreat_turns;
    return r;
}

}  // namespace

int main(int argc, char** argv) {
    std::string candidate;
    std::string suite = "panel";
    std::string profiles_csv = "gold,converged,drift_a,drift_b";
    std::string seeds_path;
    std::string output_path;
    int shard_idx = 0;
    int shard_total = 1;
    bool emit_header = true;

    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto need = [&](const char* flag) -> std::string {
            if (i + 1 >= argc)
                throw std::invalid_argument(std::string("missing value for ") + flag);
            return argv[++i];
        };
        if (arg == "--candidate") candidate = need("--candidate");
        else if (arg == "--suite") suite = need("--suite");
        else if (arg == "--profiles") profiles_csv = need("--profiles");
        else if (arg == "--seeds") seeds_path = need("--seeds");
        else if (arg == "--output") output_path = need("--output");
        else if (arg == "--no-header") emit_header = false;
        else if (arg == "--shard") {
            const std::string spec = need("--shard");
            const auto slash = spec.find('/');
            if (slash == std::string::npos)
                throw std::invalid_argument("invalid --shard format");
            shard_idx = std::stoi(spec.substr(0, slash));
            shard_total = std::stoi(spec.substr(slash + 1));
            if (shard_total < 1 || shard_idx < 0 || shard_idx >= shard_total)
                throw std::invalid_argument("invalid --shard range");
        } else {
            throw std::invalid_argument("unknown option: " + arg);
        }
    }
    if (candidate.empty() || seeds_path.empty()) {
        std::cerr << "usage: arena_runner --candidate <name> --seeds <path> "
                     "[--suite panel|h2h] [--profiles csv] [--shard i/n] "
                     "[--output path] [--no-header]\n";
        return 2;
    }
    if (suite != "panel" && suite != "h2h") {
        throw std::invalid_argument("unknown --suite: " + suite);
    }

    const auto seeds = read_seeds(seeds_path);
    const auto profiles = parse_profiles(profiles_csv);
    const bool h2h = suite == "h2h";

    std::ofstream file_out;
    std::ostream* out = &std::cout;
    if (!output_path.empty()) {
        file_out.open(output_path, std::ios::binary | std::ios::trunc);
        if (!file_out) throw std::runtime_error("cannot open output: " + output_path);
        out = &file_out;
    }
    if (emit_header) *out << kCsvHeader;

    for (std::size_t idx = 0; idx < seeds.size(); ++idx) {
        if (static_cast<int>(idx % static_cast<std::size_t>(shard_total)) != shard_idx)
            continue;
        const std::string lid = layout_id_for(idx, seeds.size());
        for (int seat : {0, 1}) {
            if (h2h) {
                for (const auto& sp : kH2HSpecs) {
                    for (Profile prof : profiles) {
                        write_row(*out, run_game(lid, seeds[idx], seat,
                                                 candidate, sp, true, prof));
                    }
                }
            } else {
                for (const auto& sp : kPanelSpecs) {
                    for (Profile prof : profiles) {
                        write_row(*out, run_game(lid, seeds[idx], seat,
                                                 candidate, sp, false, prof));
                    }
                }
            }
        }
    }
    out->flush();
    return 0;
}
