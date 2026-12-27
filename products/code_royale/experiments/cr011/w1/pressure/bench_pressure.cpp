// CR-011 Wave 1 DS-1C benchmark runner.
//
// Evaluates one pressure opponent engine against one frozen control on a
// selected profile and shard of a seed file. Emits compact per-game JSON
// records for run_bench.py to aggregate. No network access, no hidden state
// exposure to the opponent, and all requested orders are recorded separately
// from accepted purchases, completed builds, spawned batches, engagements and
// applied damage through cr011::metrics::TurnEventRecorder (one recorder per
// side).
//
// Build (links controls.cpp exactly once):
//   g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror
//     -Iproducts/code_royale/experiments/cr011/w0
//     products/code_royale/experiments/cr011/w1/pressure/bench_pressure.cpp
//     products/code_royale/experiments/cr011/w0/contracts/controls.cpp
//     -o build/cr011/w1/pressure/bench_pressure
#include "pressure_opponents.hpp"

#include "contracts/controls.hpp"
#include "contracts/public_view.hpp"
#include "metrics/event_metrics.hpp"
#include "physics/sim_adapter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {

using cr011::metrics::DamageTarget;
using cr011::metrics::OrderKind;
using cr011::metrics::Role;
using cr011::metrics::UnitKind;

struct Options {
    std::string engine;
    std::string control;
    std::string profile;
    std::string seeds_file;
    std::string out_file;
    int stride = 1;
    int offset = 0;
    int limit = -1;
};

std::string json_escape(const std::string& in) {
    std::string out;
    out.reserve(in.size() + 8);
    for (char c : in) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (static_cast<unsigned char>(c) < 0x20U) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x",
                                  static_cast<unsigned int>(
                                      static_cast<unsigned char>(c)));
                    out += buf;
                } else {
                    out.push_back(c);
                }
        }
    }
    return out;
}

std::string engine_class_name(const std::string& engine) {
    if (engine == "delayed") return "DelayedForwardPressure";
    if (engine == "aggressive") return "AggressiveAdaptive";
    throw std::invalid_argument("unknown engine: " + engine);
}

cr011::ControlId parse_control(const std::string& name) {
    if (name == "CR005") return cr011::ControlId::CR005;
    if (name == "CR007") return cr011::ControlId::CR007;
    if (name == "CR008") return cr011::ControlId::CR008;
    if (name == "CR009") return cr011::ControlId::CR009;
    if (name == "CR010") return cr011::ControlId::CR010;
    throw std::invalid_argument("unknown control: " + name);
}

cr011::physics::Profile parse_profile(const std::string& name) {
    cr011::physics::Profile profile = cr011::physics::Profile::Gold;
    if (!cr011::physics::parseProfile(name, profile)) {
        throw std::invalid_argument("unknown profile: " + name);
    }
    return profile;
}

std::unique_ptr<cr011::IOpponent> make_pressure(const std::string& engine) {
    if (engine == "delayed") {
        return std::unique_ptr<cr011::IOpponent>(
            new cr011::opponents::pressure::DelayedForwardPressure());
    }
    if (engine == "aggressive") {
        return std::unique_ptr<cr011::IOpponent>(
            new cr011::opponents::pressure::AggressiveAdaptive());
    }
    throw std::invalid_argument("unknown engine: " + engine);
}

Role role_from_build_kind(cr011::BuildKind kind) {
    switch (kind) {
        case cr011::BuildKind::Mine: return Role::Mine;
        case cr011::BuildKind::Tower: return Role::Tower;
        case cr011::BuildKind::BarracksKnight: return Role::KnightBarracks;
        case cr011::BuildKind::BarracksArcher: return Role::BarracksArcher;
        case cr011::BuildKind::BarracksGiant: return Role::GiantBarracks;
    }
    throw std::invalid_argument("invalid build kind");
}

UnitKind unit_from_type(int type) {
    if (type == 0) return UnitKind::Knight;
    if (type == 1) return UnitKind::Archer;
    if (type == 2) return UnitKind::Giant;
    throw std::invalid_argument("invalid unit type");
}

Role role_from_site(const cr011::PublicSite& s) {
    if (s.kind == 0) return Role::Mine;
    if (s.kind == 1) return Role::Tower;
    if (s.kind == 2) {
        if (s.sub == 1) return Role::BarracksArcher;
        if (s.sub == 2) return Role::GiantBarracks;
        return Role::KnightBarracks;
    }
    return Role::Mine;
}

UnitKind unit_from_sub(int sub) {
    if (sub == 1) return UnitKind::Archer;
    if (sub == 2) return UnitKind::Giant;
    return UnitKind::Knight;
}

const cr011::PublicSite* find_site(const cr011::PublicView& view, int id) {
    for (const auto& s : view.sites) {
        if (s.id == id) return &s;
    }
    return nullptr;
}

int count_own_mines(const cr011::PublicView& view) {
    int n = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 0) ++n;
    }
    return n;
}

int own_income(const cr011::PublicView& view) {
    int inc = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 0 && s.value > 0) inc += s.value;
    }
    return inc;
}

int count_own_towers(const cr011::PublicView& view) {
    int n = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1) ++n;
    }
    return n;
}

int count_own_knights(const cr011::PublicView& view) {
    int n = 0;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 2 && s.sub == 0) ++n;
    }
    return n;
}

// Strict protocol legality check against the current public view.
bool decision_legal(const cr011::PublicView& view,
                    const cr011::Decision& decision) {
    if (decision.queen.kind == cr011::QueenAction::Kind::Build) {
        const cr011::PublicSite* s = find_site(view, decision.queen.site);
        if (!s) return false;
        if (view.touched != decision.queen.site) return false;
        if (s->side == 1) return false;
        if (s->kind == 2 && s->value > 0) return false;
        (void)cr011::format_queen_action(decision.queen);
    }
    if (decision.train.sites.size() > 3U) return false;
    unsigned mask = 0U;
    int cost = 0;
    for (int id : decision.train.sites) {
        const cr011::PublicSite* s = find_site(view, id);
        if (!s) return false;
        if (s->side != 0 || s->kind != 2 || s->sub < 0 || s->sub > 2) {
            return false;
        }
        if (s->value != 0) return false;
        if (id < 0 || id >= 30) return false;
        const unsigned bit = 1U << static_cast<unsigned>(id);
        if ((mask & bit) != 0U) return false;
        mask |= bit;
        cost += s->sub == 0 ? 80 : (s->sub == 1 ? 100 : 140);
    }
    if (cost > view.gold) return false;
    return true;
}

void record_decision_requests(cr011::metrics::TurnEventRecorder& recorder,
                              const cr011::PublicView& view, int turn,
                              const cr011::Decision& decision) {
    switch (decision.queen.kind) {
        case cr011::QueenAction::Kind::Wait:
            recorder.record_order_request(turn, OrderKind::Wait, Role::Mine,
                                          UnitKind::Knight, -1);
            break;
        case cr011::QueenAction::Kind::Move:
            recorder.record_order_request(turn, OrderKind::Move, Role::Mine,
                                          UnitKind::Knight, -1);
            break;
        case cr011::QueenAction::Kind::Build: {
            const Role role = role_from_build_kind(decision.queen.building);
            const UnitKind unit =
                role == Role::GiantBarracks ? UnitKind::Giant : UnitKind::Knight;
            recorder.record_order_request(turn, OrderKind::Build, role, unit,
                                          decision.queen.site);
            break;
        }
    }
    for (int id : decision.train.sites) {
        const cr011::PublicSite* s = find_site(view, id);
        Role role = Role::KnightBarracks;
        UnitKind unit = UnitKind::Knight;
        if (s) {
            role = role_from_site(*s);
            unit = unit_from_sub(s->sub);
        }
        recorder.record_order_request(turn, OrderKind::Train, role, unit, id);
    }
    (void)view;
}

void record_view_snapshots(cr011::metrics::TurnEventRecorder& recorder,
                           const cr011::PublicView& view, int turn) {
    int protectedIncome = 0;
    int exposedIncome = 0;
    for (const auto& s : view.sites) {
        if (s.side != 0 || s.kind != 0 || s.value <= 0) continue;
        bool covered = false;
        for (const auto& t : view.sites) {
            if (t.side != 0 || t.kind != 1 || t.sub <= 0) continue;
            const double dx = s.x - t.x;
            const double dy = s.y - t.y;
            const double limit = static_cast<double>(t.sub) + 20.0;
            if (dx * dx + dy * dy <= limit * limit) {
                covered = true;
                break;
            }
        }
        if (covered) {
            protectedIncome += s.value;
        } else {
            exposedIncome += s.value;
        }
    }
    recorder.record_income(turn, protectedIncome, exposedIncome);
    std::vector<const cr011::PublicSite*> towers;
    for (const auto& s : view.sites) {
        if (s.side == 0 && s.kind == 1) towers.push_back(&s);
    }
    bool connected = false;
    for (std::size_t i = 0; i < towers.size() && !connected; ++i) {
        for (std::size_t j = i + 1; j < towers.size(); ++j) {
            const double dx = towers[i]->x - towers[j]->x;
            const double dy = towers[i]->y - towers[j]->y;
            const double reach =
                static_cast<double>(towers[i]->sub + towers[j]->sub);
            if (dx * dx + dy * dy <= reach * reach) {
                connected = true;
                break;
            }
        }
    }
    recorder.record_defense(turn, connected);
}

void feed_telemetry(cr011::metrics::TurnEventRecorder& recorder, int side,
                    int turn, const cr011::physics::TurnTelemetry& tr) {
    for (const auto& p : tr.accepted_purchases) {
        if (p.side != side) continue;
        recorder.record_purchase_accepted(turn, p.batch_id,
                                          unit_from_type(p.unit_type),
                                          p.site_id);
    }
    for (const auto& b : tr.completed_builds) {
        if (b.side != side) continue;
        Role role = Role::Mine;
        if (b.kind == 1) {
            role = Role::Tower;
        } else if (b.kind == 2) {
            if (b.sub == 1) role = Role::BarracksArcher;
            else if (b.sub == 2) role = Role::GiantBarracks;
            else role = Role::KnightBarracks;
        }
        recorder.record_build_completed(turn, b.site_id, role);
    }
    for (const auto& sp : tr.spawned_batches) {
        if (sp.side != side) continue;
        recorder.record_batch_spawned(turn, sp.batch_id, sp.batch_id,
                                      unit_from_type(sp.unit_type), sp.count);
    }
    for (const auto& e : tr.batch_engagements) {
        if (e.side != side) continue;
        DamageTarget target = DamageTarget::Other;
        if (e.target_is_queen) {
            target = DamageTarget::Queen;
        } else if (e.unit_type == 2) {
            target = DamageTarget::Tower;
        }
        recorder.record_batch_engagement(turn, e.batch_id, target);
        if (e.actual_damage > 0) {
            recorder.record_damage(turn, e.batch_id,
                                   unit_from_type(e.unit_type), target,
                                   e.actual_damage);
        }
    }
    for (const auto& e : tr.batch_ended) {
        if (e.side != side) continue;
        recorder.record_batch_ended(turn, e.batch_id);
    }
}

struct CompactMetrics {
    int order_requests_total = 0;
    int build_orders_requested = 0;
    int train_orders_requested = 0;
    int giant_build_orders_requested = 0;
    int purchases_accepted_total = 0;
    int knight_purchases_accepted = 0;
    int giant_purchases_accepted = 0;
    int builds_completed_total = 0;
    int giant_builds_completed = 0;
    int batches_spawned_total = 0;
    int knight_batches_spawned = 0;
    int giant_batches_spawned = 0;
    int engagements_total = 0;
    int actual_damage_total = 0;
    int knight_contact_damage_total = 0;
    int knight_batches_useful = 0;
    int pressure_gap_turns = 0;
    int pressure_active_turns = 0;
    int mine_loss_count = 0;
    int protected_income_total = 0;
    int exposed_income_total = 0;
    int connected_defense_turns = 0;
    int defense_turns_observed = 0;
    int late_purchases_accepted = 0;
    int late_unproductive_purchases = 0;
    int late_knight_batches_spawned = 0;
    int late_knight_batches_useful = 0;
    int late_knight_contact_damage = 0;
    int early_catastrophe = 0;
    int queen_death_turn = 0;
    int actual_terminal_turn = 250;
};

CompactMetrics compact_metrics(const cr011::metrics::GameMetrics& m) {
    CompactMetrics c;
    c.order_requests_total = m.order_requests_total;
    c.build_orders_requested = m.build_orders_requested;
    c.train_orders_requested = m.train_orders_requested;
    c.giant_build_orders_requested = m.giant_build_orders_requested;
    c.purchases_accepted_total = m.purchases_accepted_total;
    c.knight_purchases_accepted = m.knight_purchases_accepted;
    c.giant_purchases_accepted = m.giant_purchases_accepted;
    c.builds_completed_total = m.builds_completed_total;
    c.giant_builds_completed = m.giant_builds_completed;
    c.batches_spawned_total = m.batches_spawned_total;
    c.knight_batches_spawned = m.knight_batches_spawned;
    c.giant_batches_spawned = m.giant_batches_spawned;
    c.engagements_total = m.engagements_total;
    c.actual_damage_total = m.actual_damage_total;
    c.knight_contact_damage_total = m.knight_contact_damage_total;
    c.knight_batches_useful = m.knight_batches_useful;
    c.pressure_gap_turns = m.pressure_gap_turns;
    c.pressure_active_turns = m.pressure_active_turns;
    c.mine_loss_count = m.mine_loss_count;
    c.protected_income_total = m.protected_income_total;
    c.exposed_income_total = m.exposed_income_total;
    c.connected_defense_turns = m.connected_defense_turns;
    c.defense_turns_observed = m.defense_turns_observed;
    c.late_purchases_accepted = m.late_purchases_accepted;
    c.late_unproductive_purchases = m.late_unproductive_purchases;
    c.late_knight_batches_spawned = m.late_knight_batches_spawned;
    c.late_knight_batches_useful = m.late_knight_batches_useful;
    c.late_knight_contact_damage = m.late_knight_contact_damage;
    c.early_catastrophe = m.early_catastrophe;
    c.queen_death_turn = m.queen_death_turn.has_value() ? *m.queen_death_turn : 0;
    c.actual_terminal_turn = m.actual_terminal_turn;
    return c;
}

std::string metrics_json(const CompactMetrics& m) {
    std::ostringstream os;
    os << "{"
       << "\"order_requests_total\":" << m.order_requests_total << ","
       << "\"build_orders_requested\":" << m.build_orders_requested << ","
       << "\"train_orders_requested\":" << m.train_orders_requested << ","
       << "\"giant_build_orders_requested\":" << m.giant_build_orders_requested << ","
       << "\"purchases_accepted_total\":" << m.purchases_accepted_total << ","
       << "\"knight_purchases_accepted\":" << m.knight_purchases_accepted << ","
       << "\"giant_purchases_accepted\":" << m.giant_purchases_accepted << ","
       << "\"builds_completed_total\":" << m.builds_completed_total << ","
       << "\"giant_builds_completed\":" << m.giant_builds_completed << ","
       << "\"batches_spawned_total\":" << m.batches_spawned_total << ","
       << "\"knight_batches_spawned\":" << m.knight_batches_spawned << ","
       << "\"giant_batches_spawned\":" << m.giant_batches_spawned << ","
       << "\"engagements_total\":" << m.engagements_total << ","
       << "\"actual_damage_total\":" << m.actual_damage_total << ","
       << "\"knight_contact_damage_total\":" << m.knight_contact_damage_total << ","
       << "\"knight_batches_useful\":" << m.knight_batches_useful << ","
       << "\"pressure_gap_turns\":" << m.pressure_gap_turns << ","
       << "\"pressure_active_turns\":" << m.pressure_active_turns << ","
       << "\"mine_loss_count\":" << m.mine_loss_count << ","
       << "\"protected_income_total\":" << m.protected_income_total << ","
       << "\"exposed_income_total\":" << m.exposed_income_total << ","
       << "\"connected_defense_turns\":" << m.connected_defense_turns << ","
       << "\"defense_turns_observed\":" << m.defense_turns_observed << ","
       << "\"late_purchases_accepted\":" << m.late_purchases_accepted << ","
       << "\"late_unproductive_purchases\":" << m.late_unproductive_purchases << ","
       << "\"late_knight_batches_spawned\":" << m.late_knight_batches_spawned << ","
       << "\"late_knight_batches_useful\":" << m.late_knight_batches_useful << ","
       << "\"late_knight_contact_damage\":" << m.late_knight_contact_damage << ","
       << "\"early_catastrophe\":" << m.early_catastrophe << ","
       << "\"queen_death_turn\":" << m.queen_death_turn << ","
       << "\"actual_terminal_turn\":" << m.actual_terminal_turn
       << "}";
    return os.str();
}

struct GameResult {
    int layout_index = 0;
    int seat = 0;
    std::string outcome;
    int pressure_hp = 0;
    int control_hp = 0;
    int terminal_turn = 0;
    int pressure_death_turn = 0;
    int control_death_turn = 0;
    int warnings_pressure = 0;
    int warnings_control = 0;
    int faults_pressure = 0;
    int faults_control = 0;
    int legality_violations = 0;
    bool first_two_same_barracks = false;
    int first_train_turn = 0;
    int second_train_turn = 0;
    int gold_at_first_train = -1;
    int max_bank_before_first_train = -1;
    int first_train_mines = 0;
    int first_train_income = 0;
    int first_mine_complete_turn = 0;
    int second_mine_complete_turn = 0;
    int first_tower_request_turn = 0;
    int first_tower_complete_turn = 0;
    int first_k1_request_turn = 0;
    int first_k1_complete_turn = 0;
    int moves_through_t20 = 0;
    int total_moves = 0;
    int turns_played = 0;
    int tower_count_t40 = 0;
    int tower_count_max = 0;
    int unique_tower_targets = 0;
    int repurpose_count = 0;
    int repurpose_guard_violations = 0;
    int giant_build_requests = 0;
    int giant_train_requests = 0;
    std::vector<int> giant_build_request_turns;
    std::vector<int> giant_train_request_turns;
    CompactMetrics pressure_metrics;
    CompactMetrics control_metrics;
};

GameResult run_game(const std::string& engine, cr011::ControlId control_id,
                    cr011::physics::Profile profile, int64_t seed,
                    int layout_index, int seat) {
    cr011::physics::Game game(seed, profile);
    std::unique_ptr<cr011::IOpponent> pressure = make_pressure(engine);
    auto control = cr011::make_control(control_id);
    const int pressure_seat = seat;
    const int control_seat = 1 - seat;
    const std::string engine_name = engine_class_name(engine);
    const std::string profile_name = cr011::physics::profileName(profile);

    cr011::metrics::GameMeta meta_p;
    meta_p.game_id = "layout" + std::to_string(layout_index) + "-seat" +
                     std::to_string(seat);
    meta_p.family = engine_name;
    meta_p.profile = profile_name;
    meta_p.side = cr011::metrics::Side::Candidate;
    meta_p.seat = seat;
    meta_p.configured_horizon = game.spec.turns;
    cr011::metrics::TurnEventRecorder rec_p(meta_p);

    cr011::metrics::GameMeta meta_c = meta_p;
    meta_c.side = cr011::metrics::Side::Baseline;
    meta_c.seat = control_seat;
    cr011::metrics::TurnEventRecorder rec_c(meta_c);

    GameResult res;
    res.layout_index = layout_index;
    res.seat = seat;

    std::array<int, 32> prev_kind{};
    std::array<int, 32> prev_sub{};
    std::array<int, 32> prev_side{};
    for (int i = 0; i < 32; ++i) {
        prev_kind[static_cast<std::size_t>(i)] = -99;
        prev_sub[static_cast<std::size_t>(i)] = -99;
        prev_side[static_cast<std::size_t>(i)] = -99;
    }
    std::array<bool, 32> tower_targets{};
    int mine_new_count = 0;
    int tower_new_count = 0;
    int train_accept_count = 0;
    int first_train_site = -1;
    int train_accept_sites[2] = {-1, -1};
    int pressure_death_turn = 0;
    int control_death_turn = 0;

    while (!game.done()) {
        const cr011::PublicView view_p =
            cr011::observe_public_view(game, pressure_seat);
        const cr011::PublicView view_c =
            cr011::observe_public_view(game, control_seat);
        const int turn = view_p.turn;
        for (int i = 0; i < 32; ++i) {
            prev_kind[static_cast<std::size_t>(i)] = -99;
            prev_sub[static_cast<std::size_t>(i)] = -99;
            prev_side[static_cast<std::size_t>(i)] = -99;
        }
        for (const auto& s : view_p.sites) {
            if (s.id >= 0 && s.id < 32) {
                prev_kind[static_cast<std::size_t>(s.id)] = s.kind;
                prev_sub[static_cast<std::size_t>(s.id)] = s.sub;
                prev_side[static_cast<std::size_t>(s.id)] = s.side;
            }
        }
        const int own_mines_before = count_own_mines(view_p);
        const int own_knights_before = count_own_knights(view_p);
        const int income_before = own_income(view_p);
        const int gold_before = view_p.gold;
        if (train_accept_count == 0) {
            res.max_bank_before_first_train =
                std::max(res.max_bank_before_first_train, gold_before);
        }
        if (turn <= 41) {
            res.tower_count_t40 = count_own_towers(view_p);
        }
        res.tower_count_max = std::max(res.tower_count_max,
                                       count_own_towers(view_p));

        const cr011::Decision dp = pressure->play(view_p);
        const cr011::Decision dc = control->play(view_c);

        if (!decision_legal(view_p, dp)) {
            ++res.legality_violations;
        }
        record_decision_requests(rec_p, view_p, turn, dp);
        record_decision_requests(rec_c, view_c, turn, dc);
        record_view_snapshots(rec_p, view_p, turn);
        record_view_snapshots(rec_c, view_c, turn);

        if (dp.queen.kind == cr011::QueenAction::Kind::Move) {
            ++res.total_moves;
            if (turn <= 20) ++res.moves_through_t20;
        }
        if (dp.queen.kind == cr011::QueenAction::Kind::Build) {
            const cr011::BuildKind b = dp.queen.building;
            if (b == cr011::BuildKind::Mine &&
                res.first_mine_complete_turn == 0) {
                // request marker separately; completion recorded below
            }
            if (b == cr011::BuildKind::Tower) {
                if (res.first_tower_request_turn == 0) {
                    res.first_tower_request_turn = turn;
                }
                if (dp.queen.site >= 0 && dp.queen.site < 32) {
                    tower_targets[static_cast<std::size_t>(dp.queen.site)] =
                        true;
                }
            }
            if (b == cr011::BuildKind::BarracksKnight &&
                res.first_k1_request_turn == 0) {
                res.first_k1_request_turn = turn;
            }
            if (b == cr011::BuildKind::BarracksGiant) {
                ++res.giant_build_requests;
                res.giant_build_request_turns.push_back(turn);
            }
        }
        for (int id : dp.train.sites) {
            const cr011::PublicSite* s = find_site(view_p, id);
            if (s && s->side == 0 && s->kind == 2 && s->sub == 2) {
                ++res.giant_train_requests;
                res.giant_train_request_turns.push_back(turn);
            }
        }

        std::array<cr011::physics::Order, 2> orders;
        orders[pressure_seat] = {
            cr011::format_queen_action(dp.queen),
            cr011::format_train_action(dp.train)};
        orders[control_seat] = {
            cr011::format_queen_action(dc.queen),
            cr011::format_train_action(dc.train)};
        game.step(orders);
        const cr011::physics::TurnTelemetry& tr = game.telemetry.back();

        res.warnings_pressure +=
            static_cast<int>(game.events[pressure_seat].warnings.size());
        res.warnings_control +=
            static_cast<int>(game.events[control_seat].warnings.size());
        if (game.fault[pressure_seat]) ++res.faults_pressure;
        if (game.fault[control_seat]) ++res.faults_control;

        feed_telemetry(rec_p, pressure_seat, turn, tr);
        feed_telemetry(rec_c, control_seat, turn, tr);

        for (const auto& p : tr.accepted_purchases) {
            if (p.side != pressure_seat) continue;
            if (p.unit_type != 0) continue;
            ++train_accept_count;
            if (train_accept_count == 1) {
                res.first_train_turn = turn;
                res.gold_at_first_train = gold_before;
                res.first_train_mines = own_mines_before;
                res.first_train_income = income_before;
                first_train_site = p.site_id;
                train_accept_sites[0] = p.site_id;
            } else if (train_accept_count == 2) {
                res.second_train_turn = turn;
                train_accept_sites[1] = p.site_id;
            }
        }
        for (const auto& b : tr.completed_builds) {
            if (b.side != pressure_seat) continue;
            const int id = b.site_id;
            if (id < 0 || id >= 32) continue;
            const int pk = prev_kind[static_cast<std::size_t>(id)];
            const int ps = prev_side[static_cast<std::size_t>(id)];
            const int psub = prev_sub[static_cast<std::size_t>(id)];
            const bool wasOwn = ps == 0;
            if (b.kind == 0 && !(wasOwn && pk == 0)) {
                ++mine_new_count;
                if (mine_new_count == 1) res.first_mine_complete_turn = turn;
                if (mine_new_count == 2) res.second_mine_complete_turn = turn;
            }
            if (b.kind == 1 && !(wasOwn && pk == 1)) {
                ++tower_new_count;
                if (tower_new_count == 1) {
                    res.first_tower_complete_turn = turn;
                }
            }
            if (b.kind == 2 && b.sub == 0 && res.first_k1_complete_turn == 0) {
                res.first_k1_complete_turn = turn;
            }
            if (wasOwn) {
                const bool kindChanged = pk != b.kind;
                const bool barracksSubChanged =
                    b.kind == 2 && pk == 2 && psub != b.sub;
                if (kindChanged || barracksSubChanged) {
                    ++res.repurpose_count;
                    if (pk == 0 && own_mines_before < 2) {
                        ++res.repurpose_guard_violations;
                    }
                    if (pk == 2 && psub == 0 && own_knights_before < 2) {
                        ++res.repurpose_guard_violations;
                    }
                }
            }
        }
        if (tr.queen_hp_after[pressure_seat] <= 0 &&
            pressure_death_turn == 0) {
            pressure_death_turn = tr.turn;
        }
        if (tr.queen_hp_after[control_seat] <= 0 &&
            control_death_turn == 0) {
            control_death_turn = tr.turn;
        }
        if (game.done()) break;
    }

    const int final_turn = game.turn > 0 ? game.turn : 1;
    res.terminal_turn = final_turn;
    res.turns_played = final_turn;
    res.pressure_death_turn = pressure_death_turn;
    res.control_death_turn = control_death_turn;
    res.pressure_hp = game.score(pressure_seat);
    res.control_hp = game.score(control_seat);
    // outcome from the pressure opponent's perspective
    if (game.fault[pressure_seat]) {
        res.outcome = "loss";
    } else if (game.fault[control_seat]) {
        res.outcome = "win";
    } else if (res.pressure_hp > res.control_hp) {
        res.outcome = "win";
    } else if (res.pressure_hp < res.control_hp) {
        res.outcome = "loss";
    } else {
        res.outcome = "draw";
    }
    res.first_two_same_barracks =
        train_accept_count >= 2 &&
        res.second_train_turn - res.first_train_turn == 5 &&
        first_train_site >= 0 &&
        train_accept_sites[1] == train_accept_sites[0];
    for (int i = 0; i < 32; ++i) {
        if (tower_targets[static_cast<std::size_t>(i)]) {
            ++res.unique_tower_targets;
        }
    }

    if (pressure_death_turn > 0) rec_p.record_death(pressure_death_turn);
    if (control_death_turn > 0) rec_c.record_death(control_death_turn);
    rec_p.record_terminal_turn(final_turn);
    rec_c.record_terminal_turn(final_turn);
    cr011::metrics::Outcome pressure_out =
        cr011::metrics::Outcome::Draw;
    if (res.outcome == "win") pressure_out = cr011::metrics::Outcome::Win;
    else if (res.outcome == "loss") pressure_out = cr011::metrics::Outcome::Loss;
    rec_p.set_outcome(pressure_out);
    cr011::metrics::Outcome control_out = cr011::metrics::Outcome::Draw;
    if (res.outcome == "win") control_out = cr011::metrics::Outcome::Loss;
    else if (res.outcome == "loss") control_out = cr011::metrics::Outcome::Win;
    rec_c.set_outcome(control_out);
    res.pressure_metrics = compact_metrics(rec_p.compute());
    res.control_metrics = compact_metrics(rec_c.compute());
    return res;
}

std::string game_json(const GameResult& r) {
    std::ostringstream os;
    os << "{"
       << "\"layout_index\":" << r.layout_index << ","
       << "\"seat\":" << r.seat << ","
       << "\"outcome\":\"" << r.outcome << "\","
       << "\"pressure_hp\":" << r.pressure_hp << ","
       << "\"control_hp\":" << r.control_hp << ","
       << "\"terminal_turn\":" << r.terminal_turn << ","
       << "\"pressure_death_turn\":" << r.pressure_death_turn << ","
       << "\"control_death_turn\":" << r.control_death_turn << ","
       << "\"warnings_pressure\":" << r.warnings_pressure << ","
       << "\"warnings_control\":" << r.warnings_control << ","
       << "\"faults_pressure\":" << r.faults_pressure << ","
       << "\"faults_control\":" << r.faults_control << ","
       << "\"legality_violations\":" << r.legality_violations << ","
       << "\"first_two_same_barracks\":"
       << (r.first_two_same_barracks ? "true" : "false") << ","
       << "\"first_train_turn\":" << r.first_train_turn << ","
       << "\"second_train_turn\":" << r.second_train_turn << ","
       << "\"gold_at_first_train\":" << r.gold_at_first_train << ","
       << "\"max_bank_before_first_train\":"
       << r.max_bank_before_first_train << ","
       << "\"first_train_mines\":" << r.first_train_mines << ","
       << "\"first_train_income\":" << r.first_train_income << ","
       << "\"first_mine_complete_turn\":" << r.first_mine_complete_turn << ","
       << "\"second_mine_complete_turn\":"
       << r.second_mine_complete_turn << ","
       << "\"first_tower_request_turn\":" << r.first_tower_request_turn << ","
       << "\"first_tower_complete_turn\":" << r.first_tower_complete_turn << ","
       << "\"first_k1_request_turn\":" << r.first_k1_request_turn << ","
       << "\"first_k1_complete_turn\":" << r.first_k1_complete_turn << ","
       << "\"moves_through_t20\":" << r.moves_through_t20 << ","
       << "\"total_moves\":" << r.total_moves << ","
       << "\"turns_played\":" << r.turns_played << ","
       << "\"tower_count_t40\":" << r.tower_count_t40 << ","
       << "\"tower_count_max\":" << r.tower_count_max << ","
       << "\"unique_tower_targets\":" << r.unique_tower_targets << ","
       << "\"repurpose_count\":" << r.repurpose_count << ","
       << "\"repurpose_guard_violations\":"
       << r.repurpose_guard_violations << ","
       << "\"giant_build_requests\":" << r.giant_build_requests << ","
       << "\"giant_train_requests\":" << r.giant_train_requests << ","
       << "\"giant_build_request_turns\":[";
    for (std::size_t i = 0; i < r.giant_build_request_turns.size(); ++i) {
        if (i) os << ",";
        os << r.giant_build_request_turns[i];
    }
    os << "],\"giant_train_request_turns\":[";
    for (std::size_t i = 0; i < r.giant_train_request_turns.size(); ++i) {
        if (i) os << ",";
        os << r.giant_train_request_turns[i];
    }
    os << "],\"metrics_pressure\":" << metrics_json(r.pressure_metrics)
       << ",\"metrics_control\":" << metrics_json(r.control_metrics) << "}";
    return os.str();
}

Options parse_args(int argc, char** argv) {
    Options opt;
    for (int i = 1; i < argc; ++i) {
        const std::string key = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc) throw std::invalid_argument("missing value for " + key);
            return argv[++i];
        };
        if (key == "--engine") opt.engine = next();
        else if (key == "--control") opt.control = next();
        else if (key == "--profile") opt.profile = next();
        else if (key == "--seeds-file") opt.seeds_file = next();
        else if (key == "--out") opt.out_file = next();
        else if (key == "--stride") opt.stride = std::atoi(next().c_str());
        else if (key == "--offset") opt.offset = std::atoi(next().c_str());
        else if (key == "--limit") opt.limit = std::atoi(next().c_str());
        else throw std::invalid_argument("unknown argument: " + key);
    }
    if (opt.engine.empty() || opt.control.empty() || opt.profile.empty() ||
        opt.seeds_file.empty() || opt.out_file.empty()) {
        throw std::invalid_argument(
            "required: --engine --control --profile --seeds-file --out");
    }
    if (opt.stride <= 0 || opt.offset < 0) {
        throw std::invalid_argument("invalid stride/offset");
    }
    return opt;
}

std::vector<int64_t> load_seeds(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open seeds file");
    std::vector<int64_t> seeds;
    int64_t v = 0;
    while (in >> v) seeds.push_back(v);
    if (seeds.empty()) throw std::runtime_error("empty seeds file");
    return seeds;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Options opt = parse_args(argc, argv);
        const std::string engine_name = engine_class_name(opt.engine);
        const cr011::ControlId cid = parse_control(opt.control);
        const cr011::physics::Profile profile = parse_profile(opt.profile);
        const std::vector<int64_t> seeds = load_seeds(opt.seeds_file);

        std::vector<GameResult> results;
        int layout_count = 0;
        for (std::size_t idx = static_cast<std::size_t>(opt.offset);
             idx < seeds.size(); idx += static_cast<std::size_t>(opt.stride)) {
            if (opt.limit >= 0 && layout_count >= opt.limit) break;
            const int layout_index = static_cast<int>(idx);
            for (int seat = 0; seat < 2; ++seat) {
                results.push_back(run_game(
                    opt.engine, cid, profile, seeds[idx], layout_index, seat));
            }
            ++layout_count;
        }

        std::ostringstream out;
        out << "{\n"
            << "  \"schema\": \"cr011-w1-pressure-job-v1\",\n"
            << "  \"engine\": \"" << json_escape(engine_name) << "\",\n"
            << "  \"control\": \"" << json_escape(opt.control) << "\",\n"
            << "  \"profile\": \"" << json_escape(opt.profile) << "\",\n"
            << "  \"layout_count\": " << layout_count << ",\n"
            << "  \"games\": [\n";
        for (std::size_t i = 0; i < results.size(); ++i) {
            out << "    " << game_json(results[i]);
            if (i + 1 < results.size()) out << ",";
            out << "\n";
        }
        out << "  ]\n}\n";
        std::ofstream fout(opt.out_file);
        if (!fout) throw std::runtime_error("cannot open output file");
        fout << out.str();
        fout.close();
        if (!fout) throw std::runtime_error("failed writing output file");
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << "bench_pressure error: " << exc.what() << "\n";
        return 1;
    }
}
