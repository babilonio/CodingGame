// CR-011 Wave 1 · Offline evaluation harness for the two economic opponent
// engines against the frozen controls.
//
// Usage:
//   bench_economic <double_punch|synchronized> <CR005|CR007|CR008|CR009|CR010>
//                  <gold|converged|drift_a|drift_b> <seeds-file>
//                  [--limit N] [--offset N] [--seat 0|1]
//
// Emits one JSON object per game (one line) containing separate recorder
// metrics for both sides and behavioral signature fields for the engine.
// Only public observations are passed to either policy. Frozen controls are
// constructed only through cr011::make_control().
#include "economic_opponents.hpp"

#include "../../w0/contracts/controls.hpp"
#include "../../w0/contracts/public_view.hpp"
#include "../../w0/metrics/event_metrics.hpp"
#include "../../w0/physics/sim_adapter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <locale>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {

using cr011::metrics::DamageTarget;
using cr011::metrics::GameMeta;
using cr011::metrics::GameMetrics;
using cr011::metrics::OrderKind;
using cr011::metrics::Outcome;
using cr011::metrics::Role;
using cr011::metrics::Side;
using cr011::metrics::TurnEventRecorder;
using cr011::metrics::UnitKind;

Role roleForBuild(int kind, int sub) {
    if (kind == 0) return Role::Mine;
    if (kind == 1) return Role::Tower;
    if (kind == 2) {
        if (sub == 0) return Role::KnightBarracks;
        if (sub == 1) return Role::BarracksArcher;
        return Role::GiantBarracks;
    }
    return Role::Mine;
}

UnitKind unitForType(int type) {
    if (type == 1) return UnitKind::Archer;
    if (type == 2) return UnitKind::Giant;
    return UnitKind::Knight;
}

DamageTarget targetForEngagement(const cr011::physics::BatchEngagement& e) {
    if (e.target_is_queen) return DamageTarget::Queen;
    if (e.unit_type == 2) return DamageTarget::Tower;
    if (e.unit_type == 1) return DamageTarget::Other;
    return DamageTarget::Structure;
}

Role roleForBuildKind(cr011::BuildKind kind) {
    switch (kind) {
        case cr011::BuildKind::Mine:
            return Role::Mine;
        case cr011::BuildKind::Tower:
            return Role::Tower;
        case cr011::BuildKind::BarracksKnight:
            return Role::KnightBarracks;
        case cr011::BuildKind::BarracksArcher:
            return Role::BarracksArcher;
        case cr011::BuildKind::BarracksGiant:
            return Role::GiantBarracks;
    }
    return Role::Mine;
}

std::string formatDouble(double value) {
    if (!std::isfinite(value)) return "0.0";
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << std::fixed << std::setprecision(6) << value;
    return out.str();
}

const cr011::PublicUnit* findQueen(const cr011::PublicView& view, int side) {
    for (const auto& unit : view.units) {
        if (unit.side == side && unit.type == -1) return &unit;
    }
    return nullptr;
}

int towerRangeOf(const cr011::PublicSite& site) {
    if (site.kind != 1 || site.value <= 0) return 0;
    if (site.sub > 0) return site.sub;
    constexpr double pi = 3.14159265358979323846;
    const double r = static_cast<double>(site.r);
    return static_cast<int>(
        std::floor(std::sqrt((1000.0 * site.value + pi * r * r) / pi)));
}

void recordOrderRequests(TurnEventRecorder& recorder, int turn,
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
        case cr011::QueenAction::Kind::Build:
            recorder.record_order_request(
                turn, OrderKind::Build,
                roleForBuildKind(decision.queen.building),
                UnitKind::Knight, decision.queen.site);
            break;
    }
    for (int site : decision.train.sites) {
        recorder.record_order_request(turn, OrderKind::Train,
                                      Role::KnightBarracks, UnitKind::Knight,
                                      site);
    }
}

void recordTelemetry(TurnEventRecorder& recorder,
                     const cr011::physics::TurnTelemetry& telemetry,
                     int recorderSide) {
    for (const auto& purchase : telemetry.accepted_purchases) {
        if (purchase.side != recorderSide) continue;
        recorder.record_purchase_accepted(
            telemetry.turn, purchase.batch_id,
            unitForType(purchase.unit_type), purchase.site_id);
    }
    for (const auto& build : telemetry.completed_builds) {
        if (build.side != recorderSide) continue;
        recorder.record_build_completed(
            telemetry.turn, build.site_id, roleForBuild(build.kind, build.sub));
    }
    for (const auto& spawn : telemetry.spawned_batches) {
        if (spawn.side != recorderSide) continue;
        recorder.record_batch_spawned(telemetry.turn, spawn.batch_id,
                                      spawn.batch_id,
                                      unitForType(spawn.unit_type),
                                      spawn.count);
    }
    for (const auto& engagement : telemetry.batch_engagements) {
        if (engagement.side != recorderSide) continue;
        const DamageTarget target = targetForEngagement(engagement);
        recorder.record_batch_engagement(telemetry.turn,
                                         engagement.batch_id, target);
        if (engagement.actual_damage > 0) {
            recorder.record_damage(telemetry.turn, engagement.batch_id,
                                   unitForType(engagement.unit_type), target,
                                   engagement.actual_damage);
        }
    }
    for (const auto& ended : telemetry.batch_ended) {
        if (ended.side != recorderSide) continue;
        recorder.record_batch_ended(telemetry.turn, ended.batch_id);
    }
}

struct BehaviorStats {
    int first_mine_request_turn = -1;
    int first_new_mine_request_turn = -1;
    int first_tower_request_turn = -1;
    int first_new_tower_request_turn = -1;
    int first_k1_request_turn = -1;
    int first_k1_complete_turn = -1;
    int first_train_turn = -1;
    int second_train_turn = -1;
    int first_train_site = -1;
    int second_train_site = -1;
    int first_train_unit = -1;
    int second_train_unit = -1;
    int first_train_mines = -1;
    int first_train_income = -1;
    int five_turn_double_punch = 0;
    int same_site_first_two = 0;
    int simultaneous_two_barracks_turns = 0;
    int max_train_sites = 0;
    int moves_t20 = 0;
    int observed_turns_t20 = 0;
    int tower_requests_total = 0;
    int tower_repair_requests = 0;
    int distinct_new_tower_targets = 0;
    int mine_loss_events = 0;
    int raid_mine_loss_events = 0;
    int exhausted_mine_events = 0;
    int mine_recoveries_completed = 0;
    int mine_recoveries_pending = 0;
    int first_k1_site = -1;
    double first_k1_forward_fraction = -1.0;
    double first_k1_mine_mean_fraction = -1.0;
    int k1_forward_of_mines = 0;
    int first_k1_present = 0;
};

int countOwnMines(const cr011::PublicView& view) {
    int count = 0;
    for (const auto& site : view.sites) {
        if (site.side == 0 && site.kind == 0) ++count;
    }
    return count;
}

int ownIncome(const cr011::PublicView& view) {
    int income = 0;
    for (const auto& site : view.sites) {
        if (site.side == 0 && site.kind == 0 && site.value > 0) {
            income += site.value;
        }
    }
    return income;
}

bool connectedTowerOverlap(const cr011::PublicView& view) {
    std::vector<const cr011::PublicSite*> towers;
    for (const auto& site : view.sites) {
        if (site.side == 0 && site.kind == 1) towers.push_back(&site);
    }
    for (std::size_t i = 0; i < towers.size(); ++i) {
        for (std::size_t j = i + 1; j < towers.size(); ++j) {
            const double dx = towers[i]->x - towers[j]->x;
            const double dy = towers[i]->y - towers[j]->y;
            const double d = std::sqrt(dx * dx + dy * dy);
            const int r1 = towerRangeOf(*towers[i]);
            const int r2 = towerRangeOf(*towers[j]);
            if (r1 > 0 && r2 > 0 &&
                d < static_cast<double>(r1 + r2)) {
                return true;
            }
        }
    }
    return false;
}

double forwardFractionOf(const cr011::PublicSite& site, double ox, double oy,
                         double ax, double ay, double span) {
    if (span <= 1.0) return 0.5;
    return ((site.x - ox) * ax + (site.y - oy) * ay) / span;
}

struct PendingRecovery {
    int targetIncome = 0;
    int lossTurn = 0;
};

}  // namespace

int main(int argc, char** argv) {
    if (argc < 5) {
        std::cerr << "usage: bench_economic <double_punch|synchronized> "
                     "<CR005|CR007|CR008|CR009|CR010> "
                     "<gold|converged|drift_a|drift_b> <seeds-file> "
                     "[--limit N] [--offset N] [--seat 0|1]\n";
        return 2;
    }
    cr011::opponents::economic::EconomicOpponentId engineId;
    if (!cr011::opponents::economic::parseEconomicOpponent(argv[1], engineId)) {
        std::cerr << "unknown engine: " << argv[1] << "\n";
        return 2;
    }
    cr011::ControlId controlId = cr011::ControlId::CR005;
    bool controlOk = false;
    for (cr011::ControlId id :
         {cr011::ControlId::CR005, cr011::ControlId::CR007,
          cr011::ControlId::CR008, cr011::ControlId::CR009,
          cr011::ControlId::CR010}) {
        if (std::string(cr011::control_name(id)) == argv[2]) {
            controlId = id;
            controlOk = true;
            break;
        }
    }
    if (!controlOk) {
        std::cerr << "unknown control: " << argv[2] << "\n";
        return 2;
    }
    cr011::physics::Profile profile = cr011::physics::Profile::Gold;
    if (!cr011::physics::parseProfile(argv[3], profile)) {
        std::cerr << "unknown profile: " << argv[3] << "\n";
        return 2;
    }
    std::ifstream seedFile(argv[4]);
    if (!seedFile) {
        std::cerr << "cannot open seeds file: " << argv[4] << "\n";
        return 2;
    }
    std::vector<int64_t> seeds;
    int64_t seedValue = 0;
    while (seedFile >> seedValue) seeds.push_back(seedValue);
    std::size_t limit = seeds.size();
    std::size_t offset = 0;
    int forcedSeat = -1;
    for (int i = 5; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--limit" && i + 1 < argc) {
            limit = static_cast<std::size_t>(std::stoul(argv[++i]));
        } else if (arg == "--offset" && i + 1 < argc) {
            offset = static_cast<std::size_t>(std::stoul(argv[++i]));
        } else if (arg == "--seat" && i + 1 < argc) {
            forcedSeat = std::stoi(argv[++i]);
        } else {
            std::cerr << "unknown argument: " << arg << "\n";
            return 2;
        }
    }
    if (offset > seeds.size()) offset = seeds.size();
    if (limit > seeds.size() - offset) limit = seeds.size() - offset;

    const std::string engineName =
        cr011::opponents::economic::economicOpponentName(engineId);
    const std::string controlName = std::string(cr011::control_name(controlId));
    const std::string profileName =
        cr011::physics::profileName(profile);
    const int horizon = cr011::physics::profileSpec(profile).turns;

    for (std::size_t si = offset; si < offset + limit; ++si) {
        const int64_t seed = seeds[si];
        for (int engineSeat = 0; engineSeat < 2; ++engineSeat) {
            if (forcedSeat >= 0 && engineSeat != forcedSeat) continue;
            cr011::physics::Game game(seed, profile);
            std::unique_ptr<cr011::IOpponent> engine =
                cr011::opponents::economic::makeEconomicOpponent(engineId);
            std::unique_ptr<cr011::IOpponent> control =
                cr011::make_control(controlId);

            std::array<TurnEventRecorder, 2> recorders = {
                TurnEventRecorder(GameMeta{}),
                TurnEventRecorder(GameMeta{})};
            for (int seat = 0; seat < 2; ++seat) {
                GameMeta meta;
                meta.game_id = engineName + "|" + controlName + "|" +
                               profileName + "|" + std::to_string(seed) + "|" +
                               std::to_string(seat);
                meta.pair_id = std::to_string(seed);
                meta.family = engineName;
                meta.profile = profileName;
                meta.side = seat == engineSeat ? Side::Candidate : Side::Baseline;
                meta.seat = seat;
                meta.configured_horizon = horizon;
                recorders[static_cast<std::size_t>(seat)] = TurnEventRecorder(meta);
            }

            BehaviorStats behavior;
            std::set<int> newTowerTargets;
            std::map<int, int> lastMineReserve;
            std::vector<PendingRecovery> pendingRecoveries;
            int previousIncome = 0;
            int warningsEngine = 0;
            int warningsControl = 0;
            bool engineFirstMineSeen = false;
            bool engineFirstNewMineSeen = false;
            bool engineFirstTowerSeen = false;
            bool engineFirstNewTowerSeen = false;
            bool engineFirstK1RequestSeen = false;
            bool engineFirstTrainSeen = false;
            bool engineSecondTrainSeen = false;
            bool engineFirstK1CompleteSeen = false;
            double startOwnX = 0.0;
            double startOwnY = 0.0;
            double startAxisX = 0.0;
            double startAxisY = 0.0;
            double startSpan = 0.0;
            bool startGeometry = false;
            int engineTerminalTurn = 0;

            while (!game.done()) {
                const int turn = game.turn + 1;
                const cr011::PublicView view0 =
                    cr011::observe_public_view(game, 0, horizon);
                const cr011::PublicView view1 =
                    cr011::observe_public_view(game, 1, horizon);
                const cr011::PublicView& engineView =
                    engineSeat == 0 ? view0 : view1;

                if (!startGeometry) {
                    const cr011::PublicUnit* own =
                        findQueen(engineView, 0);
                    const cr011::PublicUnit* enemy =
                        findQueen(engineView, 1);
                    if (own != nullptr && enemy != nullptr) {
                        startOwnX = own->x;
                        startOwnY = own->y;
                        const double dx = enemy->x - own->x;
                        const double dy = enemy->y - own->y;
                        startSpan = std::sqrt(dx * dx + dy * dy);
                        if (startSpan < 1.0) {
                            startAxisX = 1.0;
                            startAxisY = 0.0;
                            startSpan = 1.0;
                        } else {
                            startAxisX = dx / startSpan;
                            startAxisY = dy / startSpan;
                        }
                        startGeometry = true;
                    }
                }

                // Detect mine losses and recoveries from consecutive public
                // views before the next decision.
                const int incomeNow = ownIncome(engineView);
                std::map<int, int> currentMines;
                for (const auto& site : engineView.sites) {
                    if (site.side == 0 && site.kind == 0) {
                        currentMines[site.id] = site.gold;
                    }
                }
                for (const auto& entry : lastMineReserve) {
                    if (currentMines.find(entry.first) != currentMines.end()) {
                        continue;
                    }
                    ++behavior.mine_loss_events;
                    if (entry.second > 16) {
                        ++behavior.raid_mine_loss_events;
                        recorders[static_cast<std::size_t>(engineSeat)]
                            .record_mine_loss(turn, entry.first);
                        PendingRecovery recovery;
                        recovery.targetIncome = previousIncome;
                        recovery.lossTurn = turn - 1;
                        pendingRecoveries.push_back(recovery);
                    } else {
                        ++behavior.exhausted_mine_events;
                    }
                }
                lastMineReserve = currentMines;
                for (std::size_t i = 0; i < pendingRecoveries.size();) {
                    if (incomeNow >= pendingRecoveries[i].targetIncome &&
                        pendingRecoveries[i].targetIncome > 0) {
                        ++behavior.mine_recoveries_completed;
                        pendingRecoveries.erase(
                            pendingRecoveries.begin() +
                            static_cast<std::ptrdiff_t>(i));
                    } else {
                        ++i;
                    }
                }
                behavior.mine_recoveries_pending =
                    static_cast<int>(pendingRecoveries.size());
                previousIncome = incomeNow;

                if (turn <= 20) {
                    ++behavior.observed_turns_t20;
                }

                cr011::Decision decisions[2];
                if (engineSeat == 0) {
                    decisions[0] = engine->play(view0);
                    decisions[1] = control->play(view1);
                } else {
                    decisions[1] = engine->play(view1);
                    decisions[0] = control->play(view0);
                }
                const cr011::Decision& engineDecision =
                    decisions[engineSeat];

                recordOrderRequests(recorders[0], turn, decisions[0]);
                recordOrderRequests(recorders[1], turn, decisions[1]);
                recorders[static_cast<std::size_t>(engineSeat)].record_income(
                    turn, incomeNow, 0);
                recorders[static_cast<std::size_t>(engineSeat)].record_defense(
                    turn, connectedTowerOverlap(engineView));

                // Behavioral observations from the engine's public view and
                // current decision.
                if (engineDecision.queen.kind ==
                    cr011::QueenAction::Kind::Move) {
                    if (turn <= 20) ++behavior.moves_t20;
                }
                if (engineDecision.queen.kind ==
                    cr011::QueenAction::Kind::Build) {
                    const cr011::BuildKind kind =
                        engineDecision.queen.building;
                    const int siteId = engineDecision.queen.site;
                    const cr011::PublicSite* target = nullptr;
                    if (siteId >= 0) {
                        for (const auto& site : engineView.sites) {
                            if (site.id == siteId) {
                                target = &site;
                                break;
                            }
                        }
                    }
                    if (kind == cr011::BuildKind::Mine) {
                        if (!engineFirstMineSeen) {
                            engineFirstMineSeen = true;
                            behavior.first_mine_request_turn = turn;
                        }
                        if (!engineFirstNewMineSeen && target != nullptr &&
                            target->kind != 0) {
                            engineFirstNewMineSeen = true;
                            behavior.first_new_mine_request_turn = turn;
                        }
                    } else if (kind == cr011::BuildKind::Tower) {
                        if (!engineFirstTowerSeen) {
                            engineFirstTowerSeen = true;
                            behavior.first_tower_request_turn = turn;
                        }
                        ++behavior.tower_requests_total;
                        if (target != nullptr && target->kind == 1 &&
                            target->side == 0) {
                            ++behavior.tower_repair_requests;
                        } else {
                            if (!engineFirstNewTowerSeen) {
                                engineFirstNewTowerSeen = true;
                                behavior.first_new_tower_request_turn = turn;
                            }
                            newTowerTargets.insert(siteId);
                        }
                    } else if (kind == cr011::BuildKind::BarracksKnight) {
                        if (!engineFirstK1RequestSeen) {
                            engineFirstK1RequestSeen = true;
                            behavior.first_k1_request_turn = turn;
                        }
                    }
                }
                behavior.max_train_sites = std::max(
                    behavior.max_train_sites,
                    static_cast<int>(engineDecision.train.sites.size()));

                std::array<cr011::physics::Order, 2> orders;
                for (int p = 0; p < 2; ++p) {
                    orders[static_cast<std::size_t>(p)].action =
                        cr011::format_queen_action(decisions[p].queen);
                    orders[static_cast<std::size_t>(p)].train =
                        cr011::format_train_action(decisions[p].train);
                }
                game.step(orders);
                const cr011::physics::TurnTelemetry& telemetry =
                    game.telemetry.back();

                const int warn0 = static_cast<int>(game.events[0].warnings.size());
                const int warn1 = static_cast<int>(game.events[1].warnings.size());
                if (engineSeat == 0) {
                    warningsEngine += warn0;
                    warningsControl += warn1;
                } else {
                    warningsEngine += warn1;
                    warningsControl += warn0;
                }
                const int engineWarningsThisTurn =
                    engineSeat == 0 ? warn0 : warn1;

                recordTelemetry(recorders[0], telemetry, 0);
                recordTelemetry(recorders[1], telemetry, 1);
                for (int p = 0; p < 2; ++p) {
                    if (telemetry.queen_hp_before[p] > 0 &&
                        telemetry.queen_hp_after[p] <= 0) {
                        recorders[static_cast<std::size_t>(p)].record_death(
                            telemetry.turn);
                    }
                }

                int engineAcceptedThisTurn = 0;
                std::set<int> engineAcceptedSites;
                for (const auto& purchase : telemetry.accepted_purchases) {
                    if (purchase.side != engineSeat) continue;
                    ++engineAcceptedThisTurn;
                    engineAcceptedSites.insert(purchase.site_id);
                    if (!engineFirstTrainSeen) {
                        engineFirstTrainSeen = true;
                        behavior.first_train_turn = telemetry.turn;
                        behavior.first_train_site = purchase.site_id;
                        behavior.first_train_unit = purchase.unit_type;
                        behavior.first_train_mines = countOwnMines(engineView);
                        behavior.first_train_income = incomeNow;
                    } else if (!engineSecondTrainSeen) {
                        engineSecondTrainSeen = true;
                        behavior.second_train_turn = telemetry.turn;
                        behavior.second_train_site = purchase.site_id;
                        behavior.second_train_unit = purchase.unit_type;
                    }
                }
                if (engineDecision.train.sites.size() >= 2U &&
                    engineWarningsThisTurn == 0 &&
                    engineAcceptedThisTurn ==
                        static_cast<int>(engineDecision.train.sites.size()) &&
                    engineAcceptedSites.size() >= 2U) {
                    ++behavior.simultaneous_two_barracks_turns;
                }
                for (const auto& build : telemetry.completed_builds) {
                    if (build.side != engineSeat) continue;
                    if (!engineFirstK1CompleteSeen && build.kind == 2 &&
                        build.sub == 0) {
                        engineFirstK1CompleteSeen = true;
                        behavior.first_k1_complete_turn = telemetry.turn;
                        behavior.first_k1_site = build.site_id;
                        if (startGeometry) {
                            const cr011::PublicSite* site = nullptr;
                            for (const auto& candidate : engineView.sites) {
                                if (candidate.id == build.site_id) {
                                    site = &candidate;
                                    break;
                                }
                            }
                            if (site != nullptr) {
                                behavior.first_k1_present = 1;
                                behavior.first_k1_forward_fraction =
                                    forwardFractionOf(
                                        *site, startOwnX, startOwnY, startAxisX,
                                        startAxisY, startSpan);
                                double sum = 0.0;
                                int count = 0;
                                for (const auto& candidate : engineView.sites) {
                                    if (candidate.side == 0 &&
                                        candidate.kind == 0) {
                                        sum += forwardFractionOf(
                                            candidate, startOwnX, startOwnY,
                                            startAxisX, startAxisY, startSpan);
                                        ++count;
                                    }
                                }
                                if (count > 0) {
                                    behavior.first_k1_mine_mean_fraction =
                                        sum / static_cast<double>(count);
                                    behavior.k1_forward_of_mines =
                                        behavior.first_k1_forward_fraction >
                                                behavior.first_k1_mine_mean_fraction +
                                                    0.04
                                            ? 1
                                            : 0;
                                }
                            }
                        }
                    }
                }

                if (game.done()) {
                    engineTerminalTurn = horizon;
                    if (game.q[engineSeat].hp <= 0 ||
                        game.q[1 - engineSeat].hp <= 0) {
                        engineTerminalTurn = game.turn;
                    }
                }
            }

            if (engineTerminalTurn == 0) engineTerminalTurn = game.turn;
            behavior.distinct_new_tower_targets =
                static_cast<int>(newTowerTargets.size());
            if (behavior.first_train_turn >= 0 &&
                behavior.second_train_turn >= 0) {
                const int interval =
                    behavior.second_train_turn - behavior.first_train_turn;
                behavior.same_site_first_two =
                    behavior.first_train_site == behavior.second_train_site &&
                            behavior.first_train_unit == 0 &&
                            behavior.second_train_unit == 0
                        ? 1
                        : 0;
                behavior.five_turn_double_punch =
                    behavior.same_site_first_two && interval == 5 ? 1 : 0;
            }

            for (int p = 0; p < 2; ++p) {
                recorders[static_cast<std::size_t>(p)].set_terminal_turn(
                    game.turn > 0 ? game.turn : horizon);
                const int ownHp = game.q[p].hp;
                const int enemyHp = game.q[1 - p].hp;
                Outcome outcome = Outcome::Draw;
                if (game.fault[p]) {
                    outcome = Outcome::Loss;
                } else if (ownHp > enemyHp) {
                    outcome = Outcome::Win;
                } else if (ownHp < enemyHp) {
                    outcome = Outcome::Loss;
                }
                recorders[static_cast<std::size_t>(p)].set_outcome(outcome);
            }

            const GameMetrics engineMetrics =
                recorders[static_cast<std::size_t>(engineSeat)].compute();
            const GameMetrics controlMetrics =
                recorders[static_cast<std::size_t>(1 - engineSeat)].compute();
            const int ownHp = game.q[engineSeat].hp;
            const int enemyHp = game.q[1 - engineSeat].hp;
            std::string outcome = "draw";
            if (game.fault[engineSeat] || ownHp < enemyHp) {
                outcome = "loss";
            } else if (ownHp > enemyHp) {
                outcome = "win";
            }
            const int engineFault =
                game.fault[engineSeat] ? 1 : 0;
            const int controlFault =
                game.fault[1 - engineSeat] ? 1 : 0;

            std::cout
                << "{\"engine\":\"" << engineName << "\""
                << ",\"control\":\"" << controlName << "\""
                << ",\"profile\":\"" << profileName << "\""
                << ",\"seed\":" << seed
                << ",\"seat\":" << engineSeat
                << ",\"outcome\":\"" << outcome << "\""
                << ",\"own_hp\":" << ownHp
                << ",\"enemy_hp\":" << enemyHp
                << ",\"turns\":" << game.turn
                << ",\"terminal_turn\":" << engineTerminalTurn
                << ",\"warnings_engine\":" << warningsEngine
                << ",\"warnings_control\":" << warningsControl
                << ",\"fault_engine\":" << (engineFault ? "true" : "false")
                << ",\"fault_control\":" << (controlFault ? "true" : "false")
                << ",\"behavior\":{"
                << "\"first_mine_request_turn\":"
                << behavior.first_mine_request_turn
                << ",\"first_new_mine_request_turn\":"
                << behavior.first_new_mine_request_turn
                << ",\"first_tower_request_turn\":"
                << behavior.first_tower_request_turn
                << ",\"first_new_tower_request_turn\":"
                << behavior.first_new_tower_request_turn
                << ",\"first_k1_request_turn\":"
                << behavior.first_k1_request_turn
                << ",\"first_k1_complete_turn\":"
                << behavior.first_k1_complete_turn
                << ",\"first_train_turn\":" << behavior.first_train_turn
                << ",\"second_train_turn\":" << behavior.second_train_turn
                << ",\"first_train_site\":" << behavior.first_train_site
                << ",\"second_train_site\":" << behavior.second_train_site
                << ",\"first_train_unit\":" << behavior.first_train_unit
                << ",\"second_train_unit\":" << behavior.second_train_unit
                << ",\"first_train_mines\":" << behavior.first_train_mines
                << ",\"first_train_income\":" << behavior.first_train_income
                << ",\"five_turn_double_punch\":"
                << behavior.five_turn_double_punch
                << ",\"same_site_first_two\":"
                << behavior.same_site_first_two
                << ",\"simultaneous_two_barracks_turns\":"
                << behavior.simultaneous_two_barracks_turns
                << ",\"max_train_sites\":" << behavior.max_train_sites
                << ",\"moves_t20\":" << behavior.moves_t20
                << ",\"observed_turns_t20\":" << behavior.observed_turns_t20
                << ",\"tower_requests_total\":"
                << behavior.tower_requests_total
                << ",\"tower_repair_requests\":"
                << behavior.tower_repair_requests
                << ",\"distinct_new_tower_targets\":"
                << behavior.distinct_new_tower_targets
                << ",\"mine_loss_events\":" << behavior.mine_loss_events
                << ",\"raid_mine_loss_events\":"
                << behavior.raid_mine_loss_events
                << ",\"exhausted_mine_events\":"
                << behavior.exhausted_mine_events
                << ",\"mine_recoveries_completed\":"
                << behavior.mine_recoveries_completed
                << ",\"mine_recoveries_pending\":"
                << behavior.mine_recoveries_pending
                << ",\"first_k1_site\":" << behavior.first_k1_site
                << ",\"first_k1_forward_fraction\":"
                << formatDouble(behavior.first_k1_forward_fraction)
                << ",\"first_k1_mine_mean_fraction\":"
                << formatDouble(behavior.first_k1_mine_mean_fraction)
                << ",\"k1_forward_of_mines\":"
                << behavior.k1_forward_of_mines
                << ",\"first_k1_present\":" << behavior.first_k1_present
                << "}"
                << ",\"engine_metrics\":" << cr011::metrics::to_jsonl(engineMetrics)
                << ",\"control_metrics\":" << cr011::metrics::to_jsonl(controlMetrics)
                << "}\n";
        }
    }
    return 0;
}
