// CR-011 Wave 1 DS-1D benchmark driver.
//
// Usage:
//   bench_counter <heavy|stress> <CR005|CR007|CR008|CR010>
//                 <gold|converged|drift_a|drift_b> [--limit N]
//
// Reads layouts (one raw seed per line) from stdin and writes one sanitized
// JSON object per seat/game to stdout.  Requested orders are recorded
// separately from accepted purchases, completed builds, spawned batches,
// engagements and applied damage via cr011::physics::TurnTelemetry and one
// cr011::metrics::TurnEventRecorder per side.  No files are read except stdin
// and no network calls are made.
#include "counter_opponents.hpp"

#include "../../w0/contracts/controls.hpp"
#include "../../w0/physics/sim_adapter.hpp"
#include "../../w0/metrics/event_metrics.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

namespace {

using cr011::BuildKind;
using cr011::Decision;
using cr011::IOpponent;
using cr011::PublicSite;
using cr011::PublicUnit;
using cr011::PublicView;
using cr011::QueenAction;
using cr011::TrainAction;
using cr011::metrics::DamageTarget;
using cr011::metrics::GameMeta;
using cr011::metrics::GameMetrics;
using cr011::metrics::OrderKind;
using cr011::metrics::Role;
using cr011::metrics::Side;
using cr011::metrics::TurnEventRecorder;
using cr011::metrics::UnitKind;
using cr011::physics::Order;
using cr011::physics::Profile;
using cr011::physics::ProfileSpec;
using cr011::physics::TurnTelemetry;

constexpr int kHorizonDefault = 250;

Role roleFromBuildKind(BuildKind kind) {
    switch (kind) {
        case BuildKind::Mine: return Role::Mine;
        case BuildKind::Tower: return Role::Tower;
        case BuildKind::BarracksKnight: return Role::KnightBarracks;
        case BuildKind::BarracksArcher: return Role::BarracksArcher;
        case BuildKind::BarracksGiant: return Role::GiantBarracks;
    }
    return Role::Mine;
}

UnitKind unitFromBuildKind(BuildKind kind) {
    if (kind == BuildKind::BarracksArcher) return UnitKind::Archer;
    if (kind == BuildKind::BarracksGiant) return UnitKind::Giant;
    return UnitKind::Knight;
}

Role roleFromBuildTelemetry(int kind, int sub) {
    if (kind == 0) return Role::Mine;
    if (kind == 1) return Role::Tower;
    if (kind == 2 && sub == 1) return Role::BarracksArcher;
    if (kind == 2 && sub == 2) return Role::GiantBarracks;
    return Role::KnightBarracks;
}

UnitKind unitFromType(int type) {
    if (type == 1) return UnitKind::Archer;
    if (type == 2) return UnitKind::Giant;
    return UnitKind::Knight;
}

DamageTarget targetFromEngagement(const cr011::physics::BatchEngagement& e) {
    if (e.target_is_queen) return DamageTarget::Queen;
    if (e.unit_type == 2) return DamageTarget::Tower;
    return DamageTarget::Other;
}

void recordOrders(TurnEventRecorder& recorder, const PublicView& view,
                  const Decision& decision) {
    const int turn = view.turn;
    const QueenAction& action = decision.queen;
    if (action.kind == QueenAction::Kind::Wait) {
        recorder.record_order_request(turn, OrderKind::Wait, Role::Mine,
                                      UnitKind::Knight, -1);
    } else if (action.kind == QueenAction::Kind::Move) {
        recorder.record_order_request(turn, OrderKind::Move, Role::Mine,
                                      UnitKind::Knight, -1);
    } else {
        recorder.record_order_request(
            turn, OrderKind::Build, roleFromBuildKind(action.building),
            unitFromBuildKind(action.building), action.site);
    }
    for (int id : decision.train.sites) {
        int sub = 0;
        for (const auto& s : view.sites) {
            if (s.id == id) {
                sub = s.sub;
                break;
            }
        }
        Role role = Role::KnightBarracks;
        UnitKind unit = UnitKind::Knight;
        if (sub == 1) {
            role = Role::BarracksArcher;
            unit = UnitKind::Archer;
        } else if (sub == 2) {
            role = Role::GiantBarracks;
            unit = UnitKind::Giant;
        }
        recorder.record_order_request(turn, OrderKind::Train, role, unit, id);
    }
}

void applyTelemetry(const TurnTelemetry& telemetry,
                    TurnEventRecorder& recorder, int side) {
    const int turn = telemetry.turn;
    for (const auto& purchase : telemetry.accepted_purchases) {
        if (purchase.side != side) continue;
        recorder.record_purchase_accepted(turn, purchase.batch_id,
                                          unitFromType(purchase.unit_type),
                                          purchase.site_id);
    }
    for (const auto& build : telemetry.completed_builds) {
        if (build.side != side) continue;
        recorder.record_build_completed(
            turn, build.site_id, roleFromBuildTelemetry(build.kind, build.sub));
    }
    for (const auto& spawn : telemetry.spawned_batches) {
        if (spawn.side != side) continue;
        recorder.record_batch_spawned(turn, spawn.batch_id, spawn.batch_id,
                                      unitFromType(spawn.unit_type),
                                      spawn.count);
    }
    for (const auto& engagement : telemetry.batch_engagements) {
        if (engagement.side != side) continue;
        const DamageTarget target = targetFromEngagement(engagement);
        recorder.record_batch_engagement(turn, engagement.batch_id, target);
        if (engagement.actual_damage > 0) {
            recorder.record_damage(turn, engagement.batch_id,
                                   unitFromType(engagement.unit_type),
                                   target, engagement.actual_damage);
        }
    }
    for (const auto& ended : telemetry.batch_ended) {
        if (ended.side != side) continue;
        recorder.record_batch_ended(turn, ended.batch_id);
    }
}

struct Behavior {
    int firstMineRequestTurn = -1;
    int firstKnightBarracksRequestTurn = -1;
    int firstKnightBarracksBuiltTurn = -1;
    int firstTrainRequestTurn = -1;
    int firstPurchaseAcceptedTurn = -1;
    int firstTowerRequestTurn = -1;
    int firstTowerBuiltTurn = -1;
    int movesFirst20 = 0;
    int observedTurnsFirst20 = 0;
    int trainTurnsRequested = 0;
    int trainSitesRequested = 0;
    int simultaneousTrainTurnsRequested = 0;
    int simultaneousTrainTurnsAccepted = 0;
    int nonKnightTrainRequests = 0;
    int nonKnightBuildRequests = 0;
    int nonKnightPurchasesAccepted = 0;
    int nonKnightBuildsCompleted = 0;
    int maxOwnTowerHp = 0;
    std::vector<int> towerTargetIds;
    std::vector<std::pair<double, double>> towerTargetPos;
    int firstThreeMaxEdge = -1;
    int firstThreeMinEdge = -1;
    int finalOwnMines = 0;
    int finalOwnMineRate = 0;
    int finalOwnTowers = 0;
    int finalOwnKnightBarracks = 0;
};

void updateBehaviorFromDecision(Behavior& b, const PublicView& view,
                                const Decision& decision) {
    const int turn = view.turn;
    if (turn <= 20) ++b.observedTurnsFirst20;
    const QueenAction& q = decision.queen;
    if (q.kind == QueenAction::Kind::Move && turn <= 20) ++b.movesFirst20;
    if (q.kind == QueenAction::Kind::Build) {
        if (q.building == BuildKind::Mine && b.firstMineRequestTurn < 0) {
            b.firstMineRequestTurn = turn;
        }
        if (q.building == BuildKind::BarracksKnight &&
            b.firstKnightBarracksRequestTurn < 0) {
            b.firstKnightBarracksRequestTurn = turn;
        }
        if (q.building == BuildKind::BarracksArcher ||
            q.building == BuildKind::BarracksGiant) {
            ++b.nonKnightBuildRequests;
        }
        if (q.building == BuildKind::Tower) {
            const PublicSite* site = nullptr;
            for (const auto& s : view.sites) {
                if (s.id == q.site) {
                    site = &s;
                    break;
                }
            }
            const bool isNewTower = site != nullptr && site->kind != 1;
            if (isNewTower) {
                if (b.firstTowerRequestTurn < 0) b.firstTowerRequestTurn = turn;
                bool seen = false;
                for (int id : b.towerTargetIds) {
                    if (id == q.site) {
                        seen = true;
                        break;
                    }
                }
                if (!seen) {
                    b.towerTargetIds.push_back(q.site);
                    b.towerTargetPos.emplace_back(site->x, site->y);
                    if (b.towerTargetPos.size() == 3) {
                        double maxEdge = 0.0;
                        double minEdge = 1e18;
                        for (int i = 0; i < 3; ++i) {
                            for (int j = i + 1; j < 3; ++j) {
                                const double dx =
                                    b.towerTargetPos[static_cast<std::size_t>(i)].first -
                                    b.towerTargetPos[static_cast<std::size_t>(j)].first;
                                const double dy =
                                    b.towerTargetPos[static_cast<std::size_t>(i)].second -
                                    b.towerTargetPos[static_cast<std::size_t>(j)].second;
                                const double d = std::sqrt(dx * dx + dy * dy);
                                maxEdge = std::max(maxEdge, d);
                                minEdge = std::min(minEdge, d);
                            }
                        }
                        b.firstThreeMaxEdge =
                            static_cast<int>(std::llround(maxEdge));
                        b.firstThreeMinEdge =
                            static_cast<int>(std::llround(minEdge));
                    }
                }
            }
        }
    }
    if (!decision.train.sites.empty()) {
        ++b.trainTurnsRequested;
        b.trainSitesRequested += static_cast<int>(decision.train.sites.size());
        if (decision.train.sites.size() >= 2) {
            ++b.simultaneousTrainTurnsRequested;
        }
        if (b.firstTrainRequestTurn < 0) b.firstTrainRequestTurn = turn;
        for (int id : decision.train.sites) {
            for (const auto& s : view.sites) {
                if (s.id == id && s.sub != 0) ++b.nonKnightTrainRequests;
            }
        }
    }
}

void updateBehaviorFromTelemetry(Behavior& b, const TurnTelemetry& telemetry,
                                 int side) {
    int acceptedThisTurn = 0;
    for (const auto& purchase : telemetry.accepted_purchases) {
        if (purchase.side != side) continue;
        ++acceptedThisTurn;
        if (b.firstPurchaseAcceptedTurn < 0) {
            b.firstPurchaseAcceptedTurn = telemetry.turn;
        }
        if (purchase.unit_type != 0) ++b.nonKnightPurchasesAccepted;
    }
    if (acceptedThisTurn >= 2) ++b.simultaneousTrainTurnsAccepted;
    for (const auto& build : telemetry.completed_builds) {
        if (build.side != side) continue;
        if (build.kind == 2 && build.sub == 0 &&
            b.firstKnightBarracksBuiltTurn < 0) {
            b.firstKnightBarracksBuiltTurn = telemetry.turn;
        }
        if (build.kind == 1 && b.firstTowerBuiltTurn < 0) {
            b.firstTowerBuiltTurn = telemetry.turn;
        }
        if ((build.kind == 2 && build.sub != 0) || build.kind == 3 ||
            build.kind == 4) {
            ++b.nonKnightBuildsCompleted;
        }
    }
}

std::unique_ptr<IOpponent> makeOpponent(const std::string& name) {
    if (name == "heavy") {
        return std::unique_ptr<IOpponent>(
            new cr011::opponents::counter::HeavyDefenseCounter());
    }
    if (name == "stress") {
        return std::unique_ptr<IOpponent>(
            new cr011::opponents::counter::IndependentStressBoss());
    }
    return nullptr;
}

bool parseControl(const std::string& text, cr011::ControlId& out) {
    if (text == "CR005") out = cr011::ControlId::CR005;
    else if (text == "CR007") out = cr011::ControlId::CR007;
    else if (text == "CR008") out = cr011::ControlId::CR008;
    else if (text == "CR009") out = cr011::ControlId::CR009;
    else if (text == "CR010") out = cr011::ControlId::CR010;
    else return false;
    return true;
}

void emitGame(const std::string& opponentName, const std::string& controlName,
              Profile profile, int64_t seed, int oppSeat) {
    cr011::ControlId controlId = cr011::ControlId::CR005;
    parseControl(controlName, controlId);
    cr011::physics::Game game(seed, profile);
    const ProfileSpec spec = cr011::physics::profileSpec(profile);
    const std::string profileText = cr011::physics::profileName(profile);

    std::array<std::unique_ptr<IOpponent>, 2> players;
    std::unique_ptr<IOpponent> opponent = makeOpponent(opponentName);
    std::unique_ptr<IOpponent> control = cr011::make_control(controlId);
    players[static_cast<std::size_t>(oppSeat)] = std::move(opponent);
    players[static_cast<std::size_t>(1 - oppSeat)] = std::move(control);

    std::array<TurnEventRecorder, 2> recorders = {
        TurnEventRecorder(), TurnEventRecorder()};
    for (int p = 0; p < 2; ++p) {
        GameMeta meta;
        meta.game_id = "bench";
        meta.pair_id = "bench";
        meta.family = opponentName;
        meta.profile = profileText;
        meta.side = p == oppSeat ? Side::Candidate : Side::Baseline;
        meta.outcome = cr011::metrics::Outcome::Loss;
        meta.seat = p;
        meta.configured_horizon = spec.turns;
        recorders[static_cast<std::size_t>(p)] = TurnEventRecorder(meta);
    }

    Behavior behavior;
    int warnings[2] = {0, 0};
    int faults[2] = {0, 0};
    int deathTurn[2] = {0, 0};
    int finalTurn = 0;
    int oppHp = 0;
    int ctrlHp = 0;

    while (!game.done()) {
        const PublicView view0 = cr011::observe_public_view(game, 0);
        const PublicView view1 = cr011::observe_public_view(game, 1);
        std::array<const PublicView*, 2> views = {&view0, &view1};
        std::array<Decision, 2> decisions;
        for (int p = 0; p < 2; ++p) {
            decisions[static_cast<std::size_t>(p)] =
                players[static_cast<std::size_t>(p)]->play(
                    *views[static_cast<std::size_t>(p)]);
            recordOrders(recorders[static_cast<std::size_t>(p)],
                         *views[static_cast<std::size_t>(p)],
                         decisions[static_cast<std::size_t>(p)]);
        }
        updateBehaviorFromDecision(behavior, oppSeat == 0 ? view0 : view1,
                                    decisions[static_cast<std::size_t>(oppSeat)]);
        std::array<Order, 2> orders;
        for (int p = 0; p < 2; ++p) {
            orders[static_cast<std::size_t>(p)] = Order{
                cr011::format_queen_action(
                    decisions[static_cast<std::size_t>(p)].queen),
                cr011::format_train_action(
                    decisions[static_cast<std::size_t>(p)].train)};
        }
        game.step(orders);
        const TurnTelemetry& telemetry = game.telemetry.back();
        for (int p = 0; p < 2; ++p) {
            applyTelemetry(telemetry,
                           recorders[static_cast<std::size_t>(p)], p);
            warnings[p] += static_cast<int>(
                game.events[p].warnings.size());
            faults[p] += game.fault[p] ? 1 : 0;
            if (telemetry.queen_hp_after[static_cast<std::size_t>(p)] <= 0 &&
                telemetry.queen_hp_before[static_cast<std::size_t>(p)] > 0 &&
                deathTurn[p] == 0) {
                deathTurn[p] = telemetry.turn;
                recorders[static_cast<std::size_t>(p)].record_death(
                    telemetry.turn);
            }
        }
        updateBehaviorFromTelemetry(behavior, telemetry, oppSeat);
        for (const auto& s : game.sites) {
            if (s.side == oppSeat && s.kind == 1) {
                behavior.maxOwnTowerHp =
                    std::max(behavior.maxOwnTowerHp, s.a);
            }
        }
        finalTurn = telemetry.turn;
    }

    oppHp = game.fault[oppSeat] ? 0 : game.q[oppSeat].hp;
    ctrlHp = game.fault[1 - oppSeat] ? 0 : game.q[1 - oppSeat].hp;
    if (game.fault[oppSeat]) oppHp = -1;
    if (game.fault[1 - oppSeat]) ctrlHp = -1;

    const auto outcomeFor = [&](int p) {
        if (game.fault[p]) return cr011::metrics::Outcome::Loss;
        const int own = game.q[p].hp;
        const int other = game.q[1 - p].hp;
        if (own > other) return cr011::metrics::Outcome::Win;
        if (own < other) return cr011::metrics::Outcome::Loss;
        return cr011::metrics::Outcome::Draw;
    };
    for (int p = 0; p < 2; ++p) {
        recorders[static_cast<std::size_t>(p)].set_outcome(outcomeFor(p));
        if (finalTurn > 0) {
            recorders[static_cast<std::size_t>(p)].record_terminal_turn(finalTurn);
        }
    }
    const GameMetrics oppMetrics =
        recorders[static_cast<std::size_t>(oppSeat)].compute();
    const GameMetrics ctrlMetrics =
        recorders[static_cast<std::size_t>(1 - oppSeat)].compute();

    for (const auto& s : game.sites) {
        if (s.side != oppSeat) continue;
        if (s.kind == 0) {
            ++behavior.finalOwnMines;
            behavior.finalOwnMineRate += s.a;
        } else if (s.kind == 1) {
            ++behavior.finalOwnTowers;
        } else if (s.kind == 2 && s.b == 0) {
            ++behavior.finalOwnKnightBarracks;
        }
    }

    const auto oppOutcome = outcomeFor(oppSeat);
    double score = 0.0;
    if (!game.fault[oppSeat]) {
        if (oppOutcome == cr011::metrics::Outcome::Win) score = 1.0;
        else if (oppOutcome == cr011::metrics::Outcome::Draw) score = 0.5;
    }

    std::ostringstream out;
    out << "{";
    out << "\"opponent\":\"" << opponentName << "\"";
    out << ",\"control\":\"" << controlName << "\"";
    out << ",\"profile\":\"" << profileText << "\"";
    out << ",\"seat\":" << oppSeat;
    out << ",\"outcome\":\"" << cr011::metrics::outcome_name(oppOutcome) << "\"";
    out << ",\"score\":" << score;
    out << ",\"opp_hp\":" << oppHp;
    out << ",\"ctrl_hp\":" << ctrlHp;
    out << ",\"terminal_turn\":" << finalTurn;
    out << ",\"opp_warnings\":" << warnings[oppSeat];
    out << ",\"ctrl_warnings\":" << warnings[1 - oppSeat];
    out << ",\"opp_faults\":" << faults[oppSeat];
    out << ",\"ctrl_faults\":" << faults[1 - oppSeat];
    out << ",\"first_mine_request_turn\":" << behavior.firstMineRequestTurn;
    out << ",\"first_knight_barracks_request_turn\":"
        << behavior.firstKnightBarracksRequestTurn;
    out << ",\"first_knight_barracks_built_turn\":"
        << behavior.firstKnightBarracksBuiltTurn;
    out << ",\"first_train_request_turn\":"
        << behavior.firstTrainRequestTurn;
    out << ",\"first_purchase_accepted_turn\":"
        << behavior.firstPurchaseAcceptedTurn;
    out << ",\"first_tower_request_turn\":"
        << behavior.firstTowerRequestTurn;
    out << ",\"first_tower_built_turn\":" << behavior.firstTowerBuiltTurn;
    out << ",\"moves_first20\":" << behavior.movesFirst20;
    out << ",\"observed_turns_first20\":" << behavior.observedTurnsFirst20;
    out << ",\"train_turns_requested\":" << behavior.trainTurnsRequested;
    out << ",\"train_sites_requested\":" << behavior.trainSitesRequested;
    out << ",\"simultaneous_train_turns_requested\":"
        << behavior.simultaneousTrainTurnsRequested;
    out << ",\"simultaneous_train_turns_accepted\":"
        << behavior.simultaneousTrainTurnsAccepted;
    out << ",\"non_knight_train_requests\":"
        << behavior.nonKnightTrainRequests;
    out << ",\"non_knight_build_requests\":"
        << behavior.nonKnightBuildRequests;
    out << ",\"non_knight_purchases_accepted\":"
        << behavior.nonKnightPurchasesAccepted;
    out << ",\"non_knight_builds_completed\":"
        << behavior.nonKnightBuildsCompleted;
    out << ",\"max_own_tower_hp\":" << behavior.maxOwnTowerHp;
    out << ",\"unique_tower_targets\":"
        << behavior.towerTargetIds.size();
    out << ",\"first_three_max_edge\":" << behavior.firstThreeMaxEdge;
    out << ",\"first_three_min_edge\":" << behavior.firstThreeMinEdge;
    out << ",\"final_own_mines\":" << behavior.finalOwnMines;
    out << ",\"final_own_mine_rate\":" << behavior.finalOwnMineRate;
    out << ",\"final_own_towers\":" << behavior.finalOwnTowers;
    out << ",\"final_own_knight_barracks\":"
        << behavior.finalOwnKnightBarracks;
    out << ",\"opp_metrics\":" << cr011::metrics::to_jsonl(oppMetrics);
    out << ",\"ctrl_metrics\":" << cr011::metrics::to_jsonl(ctrlMetrics);
    out << "}";
    std::cout << out.str() << "\n";
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 4) {
        std::cerr << "usage: bench_counter <heavy|stress> "
                     "<CR005|CR007|CR008|CR009|CR010> "
                     "<gold|converged|drift_a|drift_b> [--limit N]\n";
        return 2;
    }
    const std::string opponentName = argv[1];
    if (opponentName != "heavy" && opponentName != "stress") {
        std::cerr << "unknown opponent: " << opponentName << "\n";
        return 2;
    }
    const std::string controlName = argv[2];
    cr011::ControlId controlId = cr011::ControlId::CR005;
    if (!parseControl(controlName, controlId)) {
        std::cerr << "unknown control: " << controlName << "\n";
        return 2;
    }
    Profile profile = Profile::Gold;
    if (!cr011::physics::parseProfile(argv[3], profile)) {
        std::cerr << "unknown profile: " << argv[3] << "\n";
        return 2;
    }
    int limit = 0;
    for (int i = 4; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--limit" && i + 1 < argc) {
            limit = std::stoi(argv[++i]);
            if (limit < 0) limit = 0;
        } else {
            std::cerr << "unknown argument: " << arg << "\n";
            return 2;
        }
    }

    int layouts = 0;
    int64_t seed = 0;
    while (std::cin >> seed) {
        if (limit > 0 && layouts >= limit) break;
        ++layouts;
        for (int oppSeat = 0; oppSeat < 2; ++oppSeat) {
            emitGame(opponentName, controlName, profile, seed, oppSeat);
        }
    }
    return 0;
}
