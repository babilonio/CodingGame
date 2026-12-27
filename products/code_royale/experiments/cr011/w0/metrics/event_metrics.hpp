#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <iomanip>
#include <locale>
#include <map>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace cr011::metrics {

// Schema and structural thresholds from CR-011 PLAN.md §3.5.
constexpr int kSchemaVersion = 2;
constexpr int kLateStartTurn = 181;
constexpr int kEarlyCatastropheTurn = 100;
constexpr int kProjectCooldownTurns = 12;

// Role values match contracts/public_view.hpp BuildKind (Mine=0, Tower=1,
// BarracksKnight=2, BarracksArcher=3, BarracksGiant=4).
enum class Role : std::uint8_t {
    Mine = 0,
    Tower = 1,
    KnightBarracks = 2,
    BarracksArcher = 3,
    GiantBarracks = 4
};
static_assert(static_cast<int>(Role::Mine) == 0, "Role::Mine must match BuildKind");
static_assert(static_cast<int>(Role::Tower) == 1, "Role::Tower must match BuildKind");
static_assert(static_cast<int>(Role::KnightBarracks) == 2,
              "Role::KnightBarracks must match BuildKind");
static_assert(static_cast<int>(Role::BarracksArcher) == 3,
              "Role::BarracksArcher must match BuildKind");
static_assert(static_cast<int>(Role::GiantBarracks) == 4,
              "Role::GiantBarracks must match BuildKind");

enum class OrderKind : std::uint8_t {
    Build,
    Train,
    Move,
    Wait
};

// Unit values match the physics adapter / public_view type codes:
// 0 = knight, 1 = archer, 2 = giant (queen is -1).
enum class UnitKind : std::uint8_t {
    Knight = 0,
    Archer = 1,
    Giant = 2
};
static_assert(static_cast<int>(UnitKind::Knight) == 0, "UnitKind::Knight must be 0");
static_assert(static_cast<int>(UnitKind::Archer) == 1, "UnitKind::Archer must be 1");
static_assert(static_cast<int>(UnitKind::Giant) == 2, "UnitKind::Giant must be 2");

enum class DamageTarget : std::uint8_t {
    Queen,
    Tower,
    Structure,
    Other
};

enum class Outcome : std::uint8_t {
    Win,
    Loss,
    Draw
};

enum class Side : std::uint8_t {
    Baseline,
    Candidate
};

inline const char* role_name(Role role) {
    switch (role) {
        case Role::Mine: return "mine";
        case Role::Tower: return "tower";
        case Role::KnightBarracks: return "knight_barracks";
        case Role::BarracksArcher: return "barracks_archer";
        case Role::GiantBarracks: return "giant_barracks";
    }
    return "unknown";
}

inline const char* unit_name(UnitKind unit) {
    switch (unit) {
        case UnitKind::Knight: return "knight";
        case UnitKind::Giant: return "giant";
        case UnitKind::Archer: return "archer";
    }
    return "unknown";
}

inline const char* side_name(Side side) {
    return side == Side::Baseline ? "baseline" : "candidate";
}

inline const char* outcome_name(Outcome outcome) {
    switch (outcome) {
        case Outcome::Win: return "win";
        case Outcome::Loss: return "loss";
        case Outcome::Draw: return "draw";
    }
    return "unknown";
}

inline std::optional<double> safe_rate(int numerator, int denominator) {
    if (denominator <= 0) {
        return std::nullopt;
    }
    return static_cast<double>(numerator) / static_cast<double>(denominator);
}

struct GameMeta {
    std::string game_id;
    std::string pair_id;
    std::string family;
    std::string profile = "gold";
    Side side = Side::Candidate;
    Outcome outcome = Outcome::Loss;
    int seat = 0;
    int configured_horizon = 250;
    // 0 means derive: own queen death turn if any, otherwise configured_horizon.
    int actual_terminal_turn = 0;
    int queen_death_turn = 0; // 0 means survived the horizon.
};

// Requested orders are deliberately separate from accepted purchases, completed
// builds, spawned batches, engagements and actual damage.
struct OrderRequest {
    int turn = 0;
    OrderKind kind = OrderKind::Wait;
    Role role = Role::Mine;
    UnitKind unit = UnitKind::Knight;
    int site = -1;
};

struct PurchaseAccepted {
    int turn = 0;
    int purchase_id = 0;
    UnitKind unit = UnitKind::Knight;
    int barracks_site = -1;
};

struct BuildCompleted {
    int turn = 0;
    int site = -1;
    Role role = Role::Mine;
};

struct BatchSpawned {
    int turn = 0;
    int batch_id = 0;
    int purchase_id = 0;
    UnitKind unit = UnitKind::Knight;
    int count = 0;
};

struct BatchEngagement {
    int turn = 0;
    int batch_id = 0;
    DamageTarget target = DamageTarget::Queen;
};

struct BatchEnded {
    int turn = 0;
    int batch_id = 0;
};

struct DamageApplied {
    int turn = 0;
    int batch_id = 0;
    UnitKind unit = UnitKind::Knight;
    DamageTarget target = DamageTarget::Queen;
    int amount = 0;
};

enum class ProjectAction : std::uint8_t {
    Start,
    Travel,
    Complete,
    Abandon
};

struct ProjectEvent {
    int turn = 0;
    int project_id = 0;
    ProjectAction action = ProjectAction::Start;
    Role role = Role::Mine;
    int site = -1;
};

struct IncomeSnapshot {
    int turn = 0;
    int protected_income = 0;
    int exposed_income = 0;
};

struct MineLoss {
    int turn = 0;
    int site = -1;
};

struct DefenseSnapshot {
    int turn = 0;
    bool connected_overlap = false;
};

struct PursuitSnapshot {
    int turn = 0;
    bool retreating = false;
    bool useful_tower_cover = false;
};

struct DecisionRootEval {
    int turn = 0;
    int root_id = 0;
    int nominal_action = 0;
    int perturbed_action = 0;
};

struct GameMetrics {
    int schema_version = kSchemaVersion;
    std::string game_id;
    std::string pair_id;
    std::string family;
    std::string profile;
    std::string side;
    int seat = 0;
    std::string outcome;
    int configured_horizon = 250;
    std::optional<int> queen_death_turn;
    int actual_terminal_turn = 0;
    int early_catastrophe = 0;
    int survived_t100 = 0;

    // Requested orders vs accepted purchases vs completed actions.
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

    // 1. Project abandonment.
    int projects_started = 0;
    int projects_completed = 0;
    int projects_abandoned = 0;
    int projects_open = 0;
    std::optional<double> project_abandonment_rate;

    // 2. Wasted project travel.
    int project_travel_turns_total = 0;
    int wasted_project_travel_turns = 0;
    std::optional<double> wasted_project_travel_share;

    // 3. Repeated failed project.
    int repeated_failed_projects = 0;

    // 4. Useful Knight batch.
    int knight_batches_useful = 0;
    std::optional<double> useful_knight_batch_rate;

    // 5. Pressure gap.
    int pressure_gap_turns = 0;
    int pressure_active_turns = 0;

    // 6. Raid recovery.
    int mine_loss_count = 0;
    int raid_recoveries_completed = 0;
    int raid_recoveries_pending = 0;
    int raid_recovery_turns_total = 0;
    std::optional<int> raid_recovery_turns_max;
    std::optional<double> raid_recovery_turns_mean;

    // 7. Protected income.
    int income_turns_observed = 0;
    int protected_income_total = 0;
    int exposed_income_total = 0;
    int total_income_total = 0;
    std::optional<double> protected_income_share;

    // 8. Connected defense.
    int defense_turns_observed = 0;
    int connected_defense_turns = 0;
    std::optional<double> connected_defense_share;

    // 9. Unprotected retreat.
    int pursuit_turns = 0;
    int unprotected_retreat_turns = 0;
    std::optional<double> unprotected_retreat_share;

    // 10. Fragile decision hook.
    int decision_roots_evaluated = 0;
    int decision_perturbations_evaluated = 0;
    int fragile_decision_roots = 0;
    int decision_flips = 0;
    std::optional<double> fragile_decision_root_rate;
    std::optional<double> decision_flip_rate;

    // 12. Late T181+ production and engagement.
    int late_start_turn = kLateStartTurn;
    int late_exposed_turns = 0;
    int late_purchases_accepted = 0;
    std::optional<double> late_purchases_per_exposed_turn;
    int late_knight_batches_spawned = 0;
    int late_knight_batches_useful = 0;
    std::optional<double> late_useful_knight_batch_rate;
    int late_knight_contact_damage = 0;
    int late_unproductive_purchases = 0;
};

// 13. Conversion and retention, plus paired early-catastrophe statistics.
struct PairOutcomeInput {
    std::string pair_id;
    Outcome baseline_outcome = Outcome::Loss;
    Outcome candidate_outcome = Outcome::Loss;
    std::optional<int> baseline_queen_death_turn;
    std::optional<int> candidate_queen_death_turn;
    int configured_horizon = 250;
    int baseline_actual_terminal_turn = 0;  // 0 => queen_death_turn or configured_horizon
    int candidate_actual_terminal_turn = 0; // 0 => queen_death_turn or configured_horizon
};

inline PairOutcomeInput make_pair_outcome_input(const std::string& pair_id,
                                                const GameMetrics& baseline,
                                                const GameMetrics& candidate) {
    auto parse_outcome = [](const std::string& s) {
        if (s == "win") return Outcome::Win;
        if (s == "draw") return Outcome::Draw;
        if (s == "loss") return Outcome::Loss;
        throw std::invalid_argument("unknown outcome string: " + s);
    };
    if (baseline.configured_horizon != candidate.configured_horizon) {
        throw std::invalid_argument("paired configured_horizon mismatch");
    }
    PairOutcomeInput p;
    p.pair_id = pair_id;
    p.baseline_outcome = parse_outcome(baseline.outcome);
    p.candidate_outcome = parse_outcome(candidate.outcome);
    p.baseline_queen_death_turn = baseline.queen_death_turn;
    p.candidate_queen_death_turn = candidate.queen_death_turn;
    p.configured_horizon = baseline.configured_horizon;
    p.baseline_actual_terminal_turn = baseline.actual_terminal_turn;
    p.candidate_actual_terminal_turn = candidate.actual_terminal_turn;
    return p;
}

struct PairOutcomeMetrics {
    int pairs_total = 0;
    int baseline_exposed_pairs = 0;
    int common_surviving_pairs = 0;
    int baseline_losses = 0;
    int converted = 0; // Baseline loss -> candidate draw or win.
    std::optional<double> conversion_rate;
    int baseline_wins = 0;
    int retained_wins = 0;
    std::optional<double> retention_rate;
    int baseline_draws = 0;
    int baseline_early_catastrophes = 0;
    int candidate_early_catastrophes = 0;
    int paired_survival_regressions = 0;
};

inline PairOutcomeMetrics compute_pair_outcomes(const std::vector<PairOutcomeInput>& pairs) {
    PairOutcomeMetrics out;
    out.pairs_total = static_cast<int>(pairs.size());
    for (const auto& pair : pairs) {
        if (pair.configured_horizon < 1) {
            throw std::invalid_argument("paired configured_horizon must be positive");
        }
        auto resolve_terminal = [&](Outcome outcome,
                                    const std::optional<int>& death,
                                    int raw_terminal,
                                    const char* side_name) -> int {
            if (death.has_value()) {
                if (*death < 1 || *death > pair.configured_horizon) {
                    throw std::invalid_argument(std::string(side_name) +
                                                " queen_death_turn out of range");
                }
                if (outcome == Outcome::Win) {
                    throw std::invalid_argument(std::string(side_name) +
                                                " own queen death cannot have win outcome");
                }
            }
            const int resolved =
                raw_terminal > 0
                    ? raw_terminal
                    : (death.has_value() ? *death : pair.configured_horizon);
            if (resolved < 1 || resolved > pair.configured_horizon) {
                throw std::invalid_argument(std::string(side_name) +
                                            " actual_terminal_turn out of range");
            }
            if (death.has_value() && *death != resolved) {
                throw std::invalid_argument(std::string(side_name) +
                                            " queen_death_turn inconsistent with actual_terminal_turn");
            }
            return resolved;
        };
        const int base_end = resolve_terminal(pair.baseline_outcome,
                                              pair.baseline_queen_death_turn,
                                              pair.baseline_actual_terminal_turn,
                                              "baseline");
        const int cand_end = resolve_terminal(pair.candidate_outcome,
                                              pair.candidate_queen_death_turn,
                                              pair.candidate_actual_terminal_turn,
                                              "candidate");
        const bool baseline_early =
            pair.baseline_queen_death_turn.has_value() &&
            *pair.baseline_queen_death_turn <= kEarlyCatastropheTurn;
        const bool candidate_early =
            pair.candidate_queen_death_turn.has_value() &&
            *pair.candidate_queen_death_turn <= kEarlyCatastropheTurn;
        if (baseline_early) {
            ++out.baseline_early_catastrophes;
        }
        if (candidate_early) {
            ++out.candidate_early_catastrophes;
        }
        if (!baseline_early && candidate_early) {
            ++out.paired_survival_regressions;
        }
        const bool baseline_exposed = base_end >= kLateStartTurn;
        const bool candidate_exposed = cand_end >= kLateStartTurn;
        if (baseline_exposed) {
            ++out.baseline_exposed_pairs;
        }
        if (baseline_exposed && candidate_exposed) {
            ++out.common_surviving_pairs;
        }
        switch (pair.baseline_outcome) {
            case Outcome::Loss:
                ++out.baseline_losses;
                if (pair.candidate_outcome == Outcome::Draw ||
                    pair.candidate_outcome == Outcome::Win) {
                    ++out.converted;
                }
                break;
            case Outcome::Win:
                ++out.baseline_wins;
                if (pair.candidate_outcome == Outcome::Win) {
                    ++out.retained_wins;
                }
                break;
            case Outcome::Draw:
                ++out.baseline_draws;
                break;
        }
    }
    out.conversion_rate = safe_rate(out.converted, out.baseline_losses);
    out.retention_rate = safe_rate(out.retained_wins, out.baseline_wins);
    return out;
}

class TurnEventRecorder {
public:
    explicit TurnEventRecorder(GameMeta meta = GameMeta{},
                               int project_cooldown_turns = kProjectCooldownTurns)
        : meta_(std::move(meta)), project_cooldown_turns_(project_cooldown_turns) {}

    const GameMeta& meta() const { return meta_; }

    void record_order_request(int turn, OrderKind kind, Role role, UnitKind unit, int site) {
        require_valid_turn(turn, "order request");
        orders_.push_back(OrderRequest{turn, kind, role, unit, site});
    }

    void record_purchase_accepted(int turn, int purchase_id, UnitKind unit, int barracks_site) {
        require_valid_turn(turn, "purchase accepted");
        if (accepted_purchases_by_id_.find(purchase_id) != accepted_purchases_by_id_.end()) {
            throw std::invalid_argument("duplicate purchase_id: " +
                                        std::to_string(purchase_id));
        }
        PurchaseAccepted purchase{turn, purchase_id, unit, barracks_site};
        purchases_.push_back(purchase);
        accepted_purchases_by_id_.emplace(purchase_id, purchase);
    }

    void record_build_completed(int turn, int site, Role role) {
        require_valid_turn(turn, "build completed");
        builds_.push_back(BuildCompleted{turn, site, role});
    }

    void record_batch_spawned(int turn, int batch_id, int purchase_id, UnitKind unit, int count) {
        require_valid_turn(turn, "batch spawn");
        if (count < 0) {
            throw std::invalid_argument("batch spawn count must be non-negative");
        }
        if (spawns_by_batch_.find(batch_id) != spawns_by_batch_.end()) {
            throw std::invalid_argument("duplicate batch_id: " + std::to_string(batch_id));
        }
        const auto purchase_it = accepted_purchases_by_id_.find(purchase_id);
        if (purchase_it == accepted_purchases_by_id_.end()) {
            throw std::invalid_argument("orphan batch spawn references unknown purchase_id: " +
                                        std::to_string(purchase_id));
        }
        if (spawned_purchase_ids_.find(purchase_id) != spawned_purchase_ids_.end()) {
            throw std::invalid_argument("duplicate batch spawn for purchase_id: " +
                                        std::to_string(purchase_id));
        }
        if (turn < purchase_it->second.turn) {
            throw std::invalid_argument("batch spawn precedes accepted purchase");
        }
        if (purchase_it->second.unit != unit) {
            throw std::invalid_argument("batch spawn unit does not match accepted purchase");
        }
        BatchSpawned spawn{turn, batch_id, purchase_id, unit, count};
        spawns_.push_back(spawn);
        spawns_by_batch_.emplace(batch_id, spawn);
        spawned_purchase_ids_.insert(purchase_id);
    }

    void record_batch_engagement(int turn, int batch_id, DamageTarget target) {
        require_valid_turn(turn, "batch engagement");
        const auto batch_it = require_known_batch(batch_id, "engagement");
        if (turn < batch_it->second.turn) {
            throw std::invalid_argument("batch engagement precedes spawn");
        }
        const auto end_it = ended_turn_by_batch_.find(batch_id);
        if (end_it != ended_turn_by_batch_.end() && turn > end_it->second) {
            throw std::invalid_argument("batch engagement occurs after batch end");
        }
        engagements_.push_back(BatchEngagement{turn, batch_id, target});
    }

    void record_batch_ended(int turn, int batch_id) {
        require_valid_turn(turn, "batch end");
        const auto batch_it = require_known_batch(batch_id, "batch end");
        if (turn < batch_it->second.turn) {
            throw std::invalid_argument("batch end precedes spawn");
        }
        if (ended_turn_by_batch_.find(batch_id) != ended_turn_by_batch_.end()) {
            throw std::invalid_argument("duplicate batch end for batch_id: " +
                                        std::to_string(batch_id));
        }
        batch_ends_.push_back(BatchEnded{turn, batch_id});
        ended_turn_by_batch_.emplace(batch_id, turn);
    }

    void record_damage(int turn, int batch_id, UnitKind unit, DamageTarget target, int amount) {
        require_valid_turn(turn, "damage");
        if (amount < 0) {
            throw std::invalid_argument("damage amount must be non-negative");
        }
        const auto batch_it = require_known_batch(batch_id, "damage");
        if (turn < batch_it->second.turn) {
            throw std::invalid_argument("damage precedes batch spawn");
        }
        if (batch_it->second.unit != unit) {
            throw std::invalid_argument("damage unit does not match batch unit");
        }
        const auto end_it = ended_turn_by_batch_.find(batch_id);
        if (end_it != ended_turn_by_batch_.end() && turn > end_it->second) {
            throw std::invalid_argument("damage occurs after batch end");
        }
        damages_.push_back(DamageApplied{turn, batch_id, unit, target, amount});
    }

    void record_project_start(int turn, int project_id, Role role, int site) {
        require_valid_turn(turn, "project start");
        projects_.push_back(ProjectEvent{turn, project_id, ProjectAction::Start, role, site});
    }

    void record_project_travel(int turn, int project_id) {
        require_valid_turn(turn, "project travel");
        projects_.push_back(ProjectEvent{turn, project_id, ProjectAction::Travel, Role::Mine, -1});
    }

    void record_project_complete(int turn, int project_id) {
        require_valid_turn(turn, "project complete");
        projects_.push_back(
            ProjectEvent{turn, project_id, ProjectAction::Complete, Role::Mine, -1});
    }

    void record_project_abandon(int turn, int project_id) {
        require_valid_turn(turn, "project abandon");
        projects_.push_back(
            ProjectEvent{turn, project_id, ProjectAction::Abandon, Role::Mine, -1});
    }

    void record_income(int turn, int protected_income, int exposed_income) {
        require_valid_turn(turn, "income snapshot");
        if (protected_income < 0 || exposed_income < 0) {
            throw std::invalid_argument("income snapshots must be non-negative");
        }
        income_.push_back(IncomeSnapshot{turn, protected_income, exposed_income});
    }

    void record_mine_loss(int turn, int site) {
        require_valid_turn(turn, "mine loss");
        mine_losses_.push_back(MineLoss{turn, site});
    }

    void record_defense(int turn, bool connected_overlap) {
        require_valid_turn(turn, "defense snapshot");
        defense_.push_back(DefenseSnapshot{turn, connected_overlap});
    }

    void record_pursuit(int turn, bool retreating, bool useful_tower_cover) {
        require_valid_turn(turn, "pursuit snapshot");
        pursuit_.push_back(PursuitSnapshot{turn, retreating, useful_tower_cover});
    }

    void record_decision_root(int turn, int root_id, int nominal_action, int perturbed_action) {
        require_valid_turn(turn, "decision root");
        const std::pair<int, int> key{turn, root_id};
        const auto existing = decision_nominal_by_root_.find(key);
        if (existing == decision_nominal_by_root_.end()) {
            decision_nominal_by_root_.emplace(key, nominal_action);
        } else if (existing->second != nominal_action) {
            throw std::invalid_argument(
                "conflicting nominal_action for decision root");
        }
        decision_roots_.push_back(
            DecisionRootEval{turn, root_id, nominal_action, perturbed_action});
    }

    void record_death(int turn) {
        require_valid_turn(turn, "death");
        deaths_.push_back(turn);
    }

    void record_terminal_turn(int turn) {
        require_valid_turn(turn, "terminal");
        if (meta_.actual_terminal_turn != 0 && meta_.actual_terminal_turn != turn) {
            throw std::invalid_argument("conflicting actual_terminal_turn");
        }
        meta_.actual_terminal_turn = turn;
    }

    void set_terminal_turn(int turn) { record_terminal_turn(turn); }
    void set_actual_terminal_turn(int turn) { record_terminal_turn(turn); }
    void set_outcome(Outcome outcome) { meta_.outcome = outcome; }
    void set_queen_death_turn(int turn) { meta_.queen_death_turn = turn; }

    GameMetrics compute() const;

private:
    using BatchMap = std::map<int, BatchSpawned>;

    void require_valid_turn(int turn, const char* what) const {
        if (meta_.configured_horizon < 1) {
            throw std::invalid_argument("configured_horizon must be positive");
        }
        if (turn < 1 || turn > meta_.configured_horizon) {
            throw std::invalid_argument(std::string(what) + " turn out of range: " +
                                        std::to_string(turn));
        }
    }

    BatchMap::const_iterator require_known_batch(int batch_id, const char* what) const {
        const auto it = spawns_by_batch_.find(batch_id);
        if (it == spawns_by_batch_.end()) {
            throw std::invalid_argument(std::string(what) +
                                        " references unknown batch_id: " +
                                        std::to_string(batch_id));
        }
        return it;
    }

    GameMeta meta_;
    int project_cooldown_turns_ = kProjectCooldownTurns;
    std::vector<OrderRequest> orders_;
    std::vector<PurchaseAccepted> purchases_;
    std::map<int, PurchaseAccepted> accepted_purchases_by_id_;
    std::set<int> spawned_purchase_ids_;
    std::vector<BuildCompleted> builds_;
    std::vector<BatchSpawned> spawns_;
    std::map<int, BatchSpawned> spawns_by_batch_;
    std::vector<BatchEngagement> engagements_;
    std::vector<BatchEnded> batch_ends_;
    std::map<int, int> ended_turn_by_batch_;
    std::vector<DamageApplied> damages_;
    std::vector<ProjectEvent> projects_;
    std::vector<IncomeSnapshot> income_;
    std::vector<MineLoss> mine_losses_;
    std::vector<DefenseSnapshot> defense_;
    std::vector<PursuitSnapshot> pursuit_;
    std::vector<DecisionRootEval> decision_roots_;
    std::map<std::pair<int, int>, int> decision_nominal_by_root_;
    std::vector<int> deaths_;
};

inline GameMetrics TurnEventRecorder::compute() const {
    if (meta_.configured_horizon < 1) {
        throw std::invalid_argument("configured_horizon must be positive");
    }
    if (meta_.seat != 0 && meta_.seat != 1) {
        throw std::invalid_argument("seat must be 0 or 1");
    }
    if (meta_.queen_death_turn < 0 ||
        meta_.queen_death_turn > meta_.configured_horizon) {
        throw std::invalid_argument("queen_death_turn out of range");
    }
    if (meta_.actual_terminal_turn < 0 ||
        meta_.actual_terminal_turn > meta_.configured_horizon) {
        throw std::invalid_argument("actual_terminal_turn out of range");
    }

    GameMetrics m;
    m.schema_version = kSchemaVersion;
    m.game_id = meta_.game_id;
    m.pair_id = meta_.pair_id;
    m.family = meta_.family;
    m.profile = meta_.profile;
    m.side = side_name(meta_.side);
    m.seat = meta_.seat;
    m.outcome = outcome_name(meta_.outcome);
    m.configured_horizon = meta_.configured_horizon;

    int death_turn = meta_.queen_death_turn;
    for (const int turn : deaths_) {
        if (turn < 1 || turn > meta_.configured_horizon) {
            throw std::invalid_argument("recorded death turn out of range");
        }
        if (death_turn <= 0 || turn < death_turn) {
            death_turn = turn;
        }
    }
    if (death_turn > 0 && meta_.outcome == Outcome::Win) {
        throw std::invalid_argument("own queen death cannot have win outcome");
    }
    if (death_turn > 0) {
        m.queen_death_turn = death_turn;
    }
    if (meta_.actual_terminal_turn > 0 && death_turn > 0 &&
        death_turn > meta_.actual_terminal_turn) {
        throw std::invalid_argument("queen_death_turn exceeds actual_terminal_turn");
    }
    const int configured_terminal = meta_.actual_terminal_turn > 0
                                       ? meta_.actual_terminal_turn
                                       : meta_.configured_horizon;
    const int actual_terminal_turn =
        death_turn > 0 ? std::min(configured_terminal, death_turn) : configured_terminal;
    if (actual_terminal_turn < 1 ||
        actual_terminal_turn > meta_.configured_horizon) {
        throw std::invalid_argument("actual_terminal_turn out of range");
    }
    const int end_turn = actual_terminal_turn;
    m.actual_terminal_turn = actual_terminal_turn;
    const bool early_catastrophe = death_turn > 0 && death_turn <= kEarlyCatastropheTurn;
    m.early_catastrophe = early_catastrophe ? 1 : 0;
    m.survived_t100 = early_catastrophe ? 0 : 1;

    // Requested orders, accepted purchases, completed builds, spawns, engagements and damage.
    for (const auto& order : orders_) {
        if (order.turn < 0 || order.turn > end_turn) {
            continue;
        }
        ++m.order_requests_total;
        if (order.kind == OrderKind::Build) {
            ++m.build_orders_requested;
            if (order.role == Role::GiantBarracks || order.unit == UnitKind::Giant) {
                ++m.giant_build_orders_requested;
            }
        } else if (order.kind == OrderKind::Train) {
            ++m.train_orders_requested;
        }
    }

    std::vector<PurchaseAccepted> accepted_purchases;
    accepted_purchases.reserve(purchases_.size());
    for (const auto& purchase : purchases_) {
        if (purchase.turn < 0 || purchase.turn > end_turn) {
            continue;
        }
        accepted_purchases.push_back(purchase);
        ++m.purchases_accepted_total;
        if (purchase.unit == UnitKind::Knight) {
            ++m.knight_purchases_accepted;
        } else if (purchase.unit == UnitKind::Giant) {
            ++m.giant_purchases_accepted;
        }
    }

    for (const auto& build : builds_) {
        if (build.turn < 0 || build.turn > end_turn) {
            continue;
        }
        ++m.builds_completed_total;
        if (build.role == Role::GiantBarracks) {
            ++m.giant_builds_completed;
        }
    }

    struct SpawnInfo {
        int batch_id = 0;
        int purchase_id = 0;
        UnitKind unit = UnitKind::Knight;
        int turn = 0;
    };
    std::vector<SpawnInfo> spawns_info;
    std::map<int, std::size_t> spawn_by_batch;
    for (const auto& spawn : spawns_) {
        if (spawn.turn < 0 || spawn.turn > end_turn) {
            continue;
        }
        const std::size_t index = spawns_info.size();
        spawns_info.push_back(SpawnInfo{spawn.batch_id, spawn.purchase_id, spawn.unit, spawn.turn});
        if (spawn_by_batch.find(spawn.batch_id) == spawn_by_batch.end()) {
            spawn_by_batch[spawn.batch_id] = index;
        }
        ++m.batches_spawned_total;
        if (spawn.unit == UnitKind::Knight) {
            ++m.knight_batches_spawned;
        } else if (spawn.unit == UnitKind::Giant) {
            ++m.giant_batches_spawned;
        }
    }

    std::map<int, int> first_engagement_by_batch;
    std::map<int, int> batch_end_by_batch;
    for (const auto& ended : batch_ends_) {
        if (ended.turn < 0 || ended.turn > end_turn) {
            continue;
        }
        auto it = batch_end_by_batch.find(ended.batch_id);
        if (it == batch_end_by_batch.end() || ended.turn < it->second) {
            batch_end_by_batch[ended.batch_id] = ended.turn;
        }
    }

    for (const auto& engagement : engagements_) {
        if (engagement.turn < 0 || engagement.turn > end_turn) {
            continue;
        }
        const auto end_it = batch_end_by_batch.find(engagement.batch_id);
        if (end_it != batch_end_by_batch.end() && engagement.turn > end_it->second) {
            throw std::invalid_argument("batch engagement occurs after batch end");
        }
        ++m.engagements_total;
        auto it = first_engagement_by_batch.find(engagement.batch_id);
        if (it == first_engagement_by_batch.end() || engagement.turn < it->second) {
            first_engagement_by_batch[engagement.batch_id] = engagement.turn;
        }
    }

    for (const auto& damage : damages_) {
        if (damage.turn < 0 || damage.turn > end_turn) {
            continue;
        }
        if (damage.amount < 0) {
            throw std::invalid_argument("damage amount must be non-negative");
        }
        const auto end_it = batch_end_by_batch.find(damage.batch_id);
        if (end_it != batch_end_by_batch.end() && damage.turn > end_it->second) {
            throw std::invalid_argument("damage occurs after batch end");
        }
        m.actual_damage_total += damage.amount;
        if (damage.unit == UnitKind::Knight && damage.target == DamageTarget::Queen) {
            m.knight_contact_damage_total += damage.amount;
            if (damage.turn >= kLateStartTurn) {
                m.late_knight_contact_damage += damage.amount;
            }
        }
    }

    struct UsefulBatch {
        int batch_id = 0;
        int purchase_id = 0;
        UnitKind unit = UnitKind::Knight;
        int spawn_turn = 0;
    };
    std::vector<UsefulBatch> useful_batches;
    std::set<int> useful_purchase_ids;
    int knight_batches_useful = 0;
    int late_knight_batches_useful = 0;
    for (std::size_t i = 0; i < spawns_info.size(); ++i) {
        const SpawnInfo& spawn = spawns_info[i];
        const auto first_it = spawn_by_batch.find(spawn.batch_id);
        if (first_it == spawn_by_batch.end() || first_it->second != i) {
            continue;
        }
        const auto engagement_it = first_engagement_by_batch.find(spawn.batch_id);
        if (engagement_it == first_engagement_by_batch.end()) {
            continue;
        }
        const int engagement_turn = engagement_it->second;
        if (engagement_turn < spawn.turn || engagement_turn > end_turn) {
            continue;
        }
        const auto end_it = batch_end_by_batch.find(spawn.batch_id);
        if (end_it != batch_end_by_batch.end() && engagement_turn > end_it->second) {
            continue;
        }
        useful_batches.push_back(
            UsefulBatch{spawn.batch_id, spawn.purchase_id, spawn.unit, spawn.turn});
        useful_purchase_ids.insert(spawn.purchase_id);
        if (spawn.unit == UnitKind::Knight) {
            ++knight_batches_useful;
            if (spawn.turn >= kLateStartTurn) {
                ++late_knight_batches_useful;
            }
        }
    }
    m.knight_batches_useful = knight_batches_useful;
    m.useful_knight_batch_rate = safe_rate(knight_batches_useful, m.knight_batches_spawned);

    // 1-3. Project lifecycle metrics.
    std::vector<ProjectEvent> project_events;
    for (const auto& event : projects_) {
        if (event.turn >= 0 && event.turn <= end_turn) {
            project_events.push_back(event);
        }
    }
    std::stable_sort(project_events.begin(), project_events.end(),
                     [](const ProjectEvent& a, const ProjectEvent& b) {
                         return a.turn < b.turn;
                     });
    struct ProjectState {
        int id = 0;
        bool started = false;
        Role role = Role::Mine;
        int site = -1;
        int start_turn = 0;
        int travel_turns = 0;
        bool completed = false;
        bool abandoned = false;
        int abandon_turn = -1;
    };
    std::map<int, ProjectState> project_map;
    int projects_started = 0;
    int projects_completed = 0;
    int projects_abandoned = 0;
    for (const auto& event : project_events) {
        auto it = project_map.find(event.project_id);
        switch (event.action) {
            case ProjectAction::Start:
                if (it == project_map.end()) {
                    ProjectState state;
                    state.id = event.project_id;
                    state.started = true;
                    state.role = event.role;
                    state.site = event.site;
                    state.start_turn = event.turn;
                    project_map[event.project_id] = state;
                    ++projects_started;
                }
                break;
            case ProjectAction::Travel:
                if (it != project_map.end() && it->second.started &&
                    !it->second.completed && !it->second.abandoned) {
                    ++it->second.travel_turns;
                }
                break;
            case ProjectAction::Complete:
                if (it != project_map.end() && it->second.started &&
                    !it->second.completed && !it->second.abandoned) {
                    it->second.completed = true;
                    ++projects_completed;
                }
                break;
            case ProjectAction::Abandon:
                if (it != project_map.end() && it->second.started &&
                    !it->second.completed && !it->second.abandoned) {
                    it->second.abandoned = true;
                    it->second.abandon_turn = event.turn;
                    ++projects_abandoned;
                }
                break;
        }
    }
    int project_travel_total = 0;
    int wasted_project_travel = 0;
    std::vector<const ProjectState*> abandoned_list;
    std::vector<const ProjectState*> started_list;
    for (const auto& entry : project_map) {
        const ProjectState& state = entry.second;
        project_travel_total += state.travel_turns;
        if (state.abandoned) {
            wasted_project_travel += state.travel_turns;
            abandoned_list.push_back(&state);
        }
        if (state.started) {
            started_list.push_back(&state);
        }
    }
    std::sort(started_list.begin(), started_list.end(),
              [](const ProjectState* a, const ProjectState* b) {
                  if (a->start_turn != b->start_turn) {
                      return a->start_turn < b->start_turn;
                  }
                  return a->id < b->id;
              });
    int repeated_failed_projects = 0;
    for (const ProjectState* project : started_list) {
        for (const ProjectState* failed : abandoned_list) {
            if (failed->id == project->id) {
                continue;
            }
            if (failed->role == project->role && failed->site == project->site &&
                failed->abandon_turn <= project->start_turn &&
                project->start_turn - failed->abandon_turn <= project_cooldown_turns_) {
                ++repeated_failed_projects;
                break;
            }
        }
    }
    m.projects_started = projects_started;
    m.projects_completed = projects_completed;
    m.projects_abandoned = projects_abandoned;
    m.projects_open = projects_started - projects_completed - projects_abandoned;
    m.project_abandonment_rate = safe_rate(projects_abandoned, projects_started);
    m.project_travel_turns_total = project_travel_total;
    m.wasted_project_travel_turns = wasted_project_travel;
    m.wasted_project_travel_share = safe_rate(wasted_project_travel, project_travel_total);
    m.repeated_failed_projects = repeated_failed_projects;

    // 5. Pressure gap: longest run of turns without an approaching/engaged useful batch.
    std::vector<unsigned char> pressure_active;
    if (end_turn >= 0) {
        pressure_active.assign(static_cast<std::size_t>(end_turn) + 1U, 0U);
    }
    for (const auto& batch : useful_batches) {
        if (batch.unit != UnitKind::Knight) {
            continue;
        }
        int start = std::max(1, batch.spawn_turn);
        int finish = end_turn;
        const auto end_it = batch_end_by_batch.find(batch.batch_id);
        if (end_it != batch_end_by_batch.end()) {
            finish = std::min(finish, end_it->second);
        }
        if (finish < start) {
            continue;
        }
        for (int turn = start; turn <= finish && turn <= end_turn; ++turn) {
            if (turn >= 0) {
                pressure_active[static_cast<std::size_t>(turn)] = 1U;
            }
        }
    }
    int pressure_active_turns = 0;
    int pressure_gap = 0;
    int current_gap = 0;
    for (int turn = 1; turn <= end_turn; ++turn) {
        if (pressure_active[static_cast<std::size_t>(turn)] != 0U) {
            ++pressure_active_turns;
            current_gap = 0;
        } else {
            ++current_gap;
            pressure_gap = std::max(pressure_gap, current_gap);
        }
    }
    m.pressure_active_turns = pressure_active_turns;
    m.pressure_gap_turns = pressure_gap;

    // 6-7. Income snapshots, protected income and raid recovery.
    std::map<int, std::pair<int, int>> income_by_turn;
    for (const auto& snapshot : income_) {
        if (snapshot.turn < 0 || snapshot.turn > end_turn) {
            continue;
        }
        if (snapshot.protected_income < 0 || snapshot.exposed_income < 0) {
            throw std::invalid_argument("income snapshots must be non-negative");
        }
        income_by_turn[snapshot.turn] =
            std::make_pair(snapshot.protected_income, snapshot.exposed_income);
    }
    int protected_total = 0;
    int exposed_total = 0;
    for (const auto& entry : income_by_turn) {
        protected_total += entry.second.first;
        exposed_total += entry.second.second;
    }
    m.income_turns_observed = static_cast<int>(income_by_turn.size());
    m.protected_income_total = protected_total;
    m.exposed_income_total = exposed_total;
    m.total_income_total = protected_total + exposed_total;
    m.protected_income_share = safe_rate(protected_total, m.total_income_total);

    std::vector<MineLoss> losses;
    for (const auto& loss : mine_losses_) {
        if (loss.turn >= 0 && loss.turn <= end_turn) {
            losses.push_back(loss);
        }
    }
    std::stable_sort(losses.begin(), losses.end(),
                     [](const MineLoss& a, const MineLoss& b) {
                         if (a.turn != b.turn) {
                             return a.turn < b.turn;
                         }
                         return a.site < b.site;
                     });
    m.mine_loss_count = static_cast<int>(losses.size());
    int recovery_total = 0;
    int recovery_max = 0;
    int recoveries_completed = 0;
    int recoveries_pending = 0;
    for (const auto& loss : losses) {
        if (income_by_turn.empty()) {
            ++recoveries_pending;
            continue;
        }
        const auto before_it = income_by_turn.lower_bound(loss.turn);
        if (before_it == income_by_turn.begin()) {
            ++recoveries_pending;
            continue;
        }
        auto prior_it = before_it;
        --prior_it;
        const int pre_loss_protected = prior_it->second.first;
        int recovery_turn = -1;
        for (auto it = income_by_turn.lower_bound(loss.turn); it != income_by_turn.end(); ++it) {
            if (it->second.first >= pre_loss_protected) {
                recovery_turn = it->first;
                break;
            }
        }
        if (recovery_turn >= 0) {
            ++recoveries_completed;
            const int turns = recovery_turn - loss.turn;
            recovery_total += turns;
            recovery_max = std::max(recovery_max, turns);
        } else {
            ++recoveries_pending;
        }
    }
    m.raid_recoveries_completed = recoveries_completed;
    m.raid_recoveries_pending = recoveries_pending;
    m.raid_recovery_turns_total = recovery_total;
    if (recoveries_completed > 0) {
        m.raid_recovery_turns_max = recovery_max;
    }
    m.raid_recovery_turns_mean = safe_rate(recovery_total, recoveries_completed);

    // 8. Connected defense.
    std::map<int, bool> defense_by_turn;
    for (const auto& snapshot : defense_) {
        if (snapshot.turn >= 0 && snapshot.turn <= end_turn) {
            defense_by_turn[snapshot.turn] = snapshot.connected_overlap;
        }
    }
    int connected_defense_turns = 0;
    for (const auto& entry : defense_by_turn) {
        if (entry.second) {
            ++connected_defense_turns;
        }
    }
    m.defense_turns_observed = static_cast<int>(defense_by_turn.size());
    m.connected_defense_turns = connected_defense_turns;
    m.connected_defense_share = safe_rate(connected_defense_turns, m.defense_turns_observed);

    // 9. Unprotected retreat.
    std::map<int, PursuitSnapshot> pursuit_by_turn;
    for (const auto& snapshot : pursuit_) {
        if (snapshot.turn >= 0 && snapshot.turn <= end_turn) {
            pursuit_by_turn[snapshot.turn] = snapshot;
        }
    }
    int pursuit_turns = 0;
    int unprotected_retreat_turns = 0;
    for (const auto& entry : pursuit_by_turn) {
        if (!entry.second.retreating) {
            continue;
        }
        ++pursuit_turns;
        if (!entry.second.useful_tower_cover) {
            ++unprotected_retreat_turns;
        }
    }
    m.pursuit_turns = pursuit_turns;
    m.unprotected_retreat_turns = unprotected_retreat_turns;
    m.unprotected_retreat_share = safe_rate(unprotected_retreat_turns, pursuit_turns);

    // 10. Fragile decision hook.
    struct RootState {
        int nominal_action = 0;
        bool fragile = false;
    };
    std::map<std::pair<int, int>, RootState> root_map;
    int perturbations_evaluated = 0;
    int decision_flips = 0;
    for (const auto& eval : decision_roots_) {
        if (eval.turn < 0 || eval.turn > end_turn) {
            continue;
        }
        ++perturbations_evaluated;
        const std::pair<int, int> key{eval.turn, eval.root_id};
        auto it = root_map.find(key);
        if (it == root_map.end()) {
            RootState state;
            state.nominal_action = eval.nominal_action;
            it = root_map.emplace(key, state).first;
        }
        const bool flip = eval.perturbed_action != it->second.nominal_action ||
                          eval.nominal_action != it->second.nominal_action;
        if (flip) {
            ++decision_flips;
            it->second.fragile = true;
        }
    }
    int fragile_roots = 0;
    for (const auto& entry : root_map) {
        if (entry.second.fragile) {
            ++fragile_roots;
        }
    }
    m.decision_roots_evaluated = static_cast<int>(root_map.size());
    m.decision_perturbations_evaluated = perturbations_evaluated;
    m.fragile_decision_roots = fragile_roots;
    m.decision_flips = decision_flips;
    m.fragile_decision_root_rate = safe_rate(fragile_roots, m.decision_roots_evaluated);
    m.decision_flip_rate = safe_rate(decision_flips, perturbations_evaluated);

    // 12. Late T181+ production and engagement.
    m.late_start_turn = kLateStartTurn;
    const int own_death_or_terminal = death_turn > 0 ? death_turn : actual_terminal_turn;
    const int late_effective_end = std::min(actual_terminal_turn, own_death_or_terminal);
    m.late_exposed_turns =
        std::max(0, late_effective_end - (kLateStartTurn - 1));
    int late_purchases = 0;
    int late_unproductive = 0;
    for (const auto& purchase : accepted_purchases) {
        if (purchase.turn < kLateStartTurn) {
            continue;
        }
        ++late_purchases;
        if (useful_purchase_ids.find(purchase.purchase_id) == useful_purchase_ids.end()) {
            ++late_unproductive;
        }
    }
    int late_knight_spawned = 0;
    for (const auto& spawn : spawns_info) {
        if (spawn.unit == UnitKind::Knight && spawn.turn >= kLateStartTurn) {
            ++late_knight_spawned;
        }
    }
    m.late_purchases_accepted = late_purchases;
    m.late_purchases_per_exposed_turn = safe_rate(late_purchases, m.late_exposed_turns);
    m.late_knight_batches_spawned = late_knight_spawned;
    m.late_knight_batches_useful = late_knight_batches_useful;
    m.late_useful_knight_batch_rate =
        safe_rate(late_knight_batches_useful, late_knight_spawned);
    m.late_unproductive_purchases = late_unproductive;
    return m;
}

namespace detail {

inline std::string format_fixed(double value) {
    if (!std::isfinite(value)) {
        throw std::runtime_error("non-finite metric value cannot be serialized");
    }
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << std::fixed << std::setprecision(6) << value;
    return out.str();
}

inline void append_json_string(std::string& out, const std::string& value) {
    out.push_back('"');
    for (const char raw : value) {
        const unsigned char ch = static_cast<unsigned char>(raw);
        switch (ch) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (ch < 0x20U) {
                    char buffer[8] = {};
                    std::snprintf(buffer, sizeof(buffer), "\\u%04x", static_cast<unsigned int>(ch));
                    out += buffer;
                } else {
                    out.push_back(static_cast<char>(ch));
                }
                break;
        }
    }
    out.push_back('"');
}

inline void append_csv_string(std::string& out, const std::string& value) {
    const bool quote = value.find_first_of(",\"\n\r") != std::string::npos;
    if (!quote) {
        out += value;
        return;
    }
    out.push_back('"');
    for (const char ch : value) {
        if (ch == '"') {
            out += "\"\"";
        } else {
            out.push_back(ch);
        }
    }
    out.push_back('"');
}

} // namespace detail

template <typename Visitor>
inline void visit_metrics_fields(const GameMetrics& m, Visitor&& visitor) {
    visitor("schema_version", m.schema_version);
    visitor("game_id", m.game_id);
    visitor("pair_id", m.pair_id);
    visitor("family", m.family);
    visitor("profile", m.profile);
    visitor("side", m.side);
    visitor("seat", m.seat);
    visitor("outcome", m.outcome);
    visitor("configured_horizon", m.configured_horizon);
    visitor("queen_death_turn", m.queen_death_turn);
    visitor("actual_terminal_turn", m.actual_terminal_turn);
    visitor("early_catastrophe", m.early_catastrophe);
    visitor("survived_t100", m.survived_t100);

    visitor("order_requests_total", m.order_requests_total);
    visitor("build_orders_requested", m.build_orders_requested);
    visitor("train_orders_requested", m.train_orders_requested);
    visitor("giant_build_orders_requested", m.giant_build_orders_requested);
    visitor("purchases_accepted_total", m.purchases_accepted_total);
    visitor("knight_purchases_accepted", m.knight_purchases_accepted);
    visitor("giant_purchases_accepted", m.giant_purchases_accepted);
    visitor("builds_completed_total", m.builds_completed_total);
    visitor("giant_builds_completed", m.giant_builds_completed);
    visitor("batches_spawned_total", m.batches_spawned_total);
    visitor("knight_batches_spawned", m.knight_batches_spawned);
    visitor("giant_batches_spawned", m.giant_batches_spawned);
    visitor("engagements_total", m.engagements_total);
    visitor("actual_damage_total", m.actual_damage_total);
    visitor("knight_contact_damage_total", m.knight_contact_damage_total);

    visitor("projects_started", m.projects_started);
    visitor("projects_completed", m.projects_completed);
    visitor("projects_abandoned", m.projects_abandoned);
    visitor("projects_open", m.projects_open);
    visitor("project_abandonment_rate", m.project_abandonment_rate);

    visitor("project_travel_turns_total", m.project_travel_turns_total);
    visitor("wasted_project_travel_turns", m.wasted_project_travel_turns);
    visitor("wasted_project_travel_share", m.wasted_project_travel_share);

    visitor("repeated_failed_projects", m.repeated_failed_projects);

    visitor("knight_batches_useful", m.knight_batches_useful);
    visitor("useful_knight_batch_rate", m.useful_knight_batch_rate);

    visitor("pressure_gap_turns", m.pressure_gap_turns);
    visitor("pressure_active_turns", m.pressure_active_turns);

    visitor("mine_loss_count", m.mine_loss_count);
    visitor("raid_recoveries_completed", m.raid_recoveries_completed);
    visitor("raid_recoveries_pending", m.raid_recoveries_pending);
    visitor("raid_recovery_turns_total", m.raid_recovery_turns_total);
    visitor("raid_recovery_turns_max", m.raid_recovery_turns_max);
    visitor("raid_recovery_turns_mean", m.raid_recovery_turns_mean);

    visitor("income_turns_observed", m.income_turns_observed);
    visitor("protected_income_total", m.protected_income_total);
    visitor("exposed_income_total", m.exposed_income_total);
    visitor("total_income_total", m.total_income_total);
    visitor("protected_income_share", m.protected_income_share);

    visitor("defense_turns_observed", m.defense_turns_observed);
    visitor("connected_defense_turns", m.connected_defense_turns);
    visitor("connected_defense_share", m.connected_defense_share);

    visitor("pursuit_turns", m.pursuit_turns);
    visitor("unprotected_retreat_turns", m.unprotected_retreat_turns);
    visitor("unprotected_retreat_share", m.unprotected_retreat_share);

    visitor("decision_roots_evaluated", m.decision_roots_evaluated);
    visitor("decision_perturbations_evaluated", m.decision_perturbations_evaluated);
    visitor("fragile_decision_roots", m.fragile_decision_roots);
    visitor("decision_flips", m.decision_flips);
    visitor("fragile_decision_root_rate", m.fragile_decision_root_rate);
    visitor("decision_flip_rate", m.decision_flip_rate);

    visitor("late_start_turn", m.late_start_turn);
    visitor("late_exposed_turns", m.late_exposed_turns);
    visitor("late_purchases_accepted", m.late_purchases_accepted);
    visitor("late_purchases_per_exposed_turn", m.late_purchases_per_exposed_turn);
    visitor("late_knight_batches_spawned", m.late_knight_batches_spawned);
    visitor("late_knight_batches_useful", m.late_knight_batches_useful);
    visitor("late_useful_knight_batch_rate", m.late_useful_knight_batch_rate);
    visitor("late_knight_contact_damage", m.late_knight_contact_damage);
    visitor("late_unproductive_purchases", m.late_unproductive_purchases);
}

namespace detail {

class JsonEmitter {
public:
    explicit JsonEmitter(std::string& out) : out_(out) {}

    void operator()(const char* key, const std::string& value) {
        prefix(key);
        append_json_string(out_, value);
    }

    void operator()(const char* key, int value) {
        prefix(key);
        out_ += std::to_string(value);
    }

    void operator()(const char* key, const std::optional<int>& value) {
        prefix(key);
        if (value.has_value()) {
            out_ += std::to_string(*value);
        } else {
            out_ += "null";
        }
    }

    void operator()(const char* key, const std::optional<double>& value) {
        prefix(key);
        if (value.has_value()) {
            out_ += format_fixed(*value);
        } else {
            out_ += "null";
        }
    }

private:
    void prefix(const char* key) {
        if (!first_) {
            out_.push_back(',');
        }
        first_ = false;
        append_json_string(out_, key);
        out_.push_back(':');
    }

    std::string& out_;
    bool first_ = true;
};

class CsvEmitter {
public:
    explicit CsvEmitter(std::string& out) : out_(out) {}

    void operator()(const char* key, const std::string& value) {
        static_cast<void>(key);
        prefix();
        append_csv_string(out_, value);
    }

    void operator()(const char* key, int value) {
        static_cast<void>(key);
        prefix();
        out_ += std::to_string(value);
    }

    void operator()(const char* key, const std::optional<int>& value) {
        static_cast<void>(key);
        prefix();
        if (value.has_value()) {
            out_ += std::to_string(*value);
        }
    }

    void operator()(const char* key, const std::optional<double>& value) {
        static_cast<void>(key);
        prefix();
        if (value.has_value()) {
            out_ += format_fixed(*value);
        }
    }

private:
    void prefix() {
        if (!first_) {
            out_.push_back(',');
        }
        first_ = false;
    }

    std::string& out_;
    bool first_ = true;
};

class KeyCollector {
public:
    template <typename T>
    void operator()(const char* key, const T&) {
        keys.emplace_back(key);
    }

    std::vector<std::string> keys;
};

} // namespace detail

inline std::string to_jsonl(const GameMetrics& metrics) {
    std::string out;
    out.push_back('{');
    detail::JsonEmitter emitter(out);
    visit_metrics_fields(metrics, emitter);
    out.push_back('}');
    return out;
}

inline std::string csv_header() {
    GameMetrics empty;
    detail::KeyCollector collector;
    visit_metrics_fields(empty, collector);
    std::string out;
    for (std::size_t i = 0; i < collector.keys.size(); ++i) {
        if (i > 0) {
            out.push_back(',');
        }
        out += collector.keys[i];
    }
    return out;
}

inline std::string to_csv_row(const GameMetrics& metrics) {
    std::string out;
    detail::CsvEmitter emitter(out);
    visit_metrics_fields(metrics, emitter);
    return out;
}

inline std::string metrics_jsonl_bundle(const std::vector<GameMetrics>& rows) {
    std::string out;
    for (const auto& row : rows) {
        out += to_jsonl(row);
        out.push_back('\n');
    }
    return out;
}

} // namespace cr011::metrics
