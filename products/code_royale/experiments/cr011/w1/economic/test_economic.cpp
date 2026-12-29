// CR-011 Wave 1 · Unit, contract, behavioral-signature and stress tests for
// the economic double-punch and synchronized-producer opponent engines.
//
// Build (links controls.cpp exactly once):
//   g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror
//     -Iproducts/code_royale/experiments/cr011/w0
//     products/code_royale/experiments/cr011/w1/economic/test_economic.cpp
//     products/code_royale/experiments/cr011/w0/contracts/controls.cpp
//     -o build/cr011/w1/economic/test_economic
// Usage: test_economic [calibration-seeds-file]
#include "economic_opponents.hpp"

#include "../../w0/contracts/controls.hpp"
#include "../../w0/contracts/public_view.hpp"
#include "../../w0/physics/sim_adapter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {

using cr011::opponents::economic::EconomicOpponentId;
using cr011::opponents::economic::makeEconomicOpponent;

int passed = 0;

void check(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error("FAIL: " + message);
    ++passed;
}

void require(bool condition, const std::string& message) {
    check(condition, message);
}

const cr011::PublicSite* findSite(const cr011::PublicView& view, int id) {
    for (const auto& site : view.sites) {
        if (site.id == id) return &site;
    }
    return nullptr;
}

const cr011::PublicUnit* findQueen(const cr011::PublicView& view, int side) {
    for (const auto& unit : view.units) {
        if (unit.side == side && unit.type == -1) return &unit;
    }
    return nullptr;
}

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

double percentile(std::vector<double> values, double fraction) {
    if (values.empty()) return 0.0;
    std::sort(values.begin(), values.end());
    const double index = fraction * static_cast<double>(values.size() - 1);
    const std::size_t low = static_cast<std::size_t>(std::floor(index));
    const std::size_t high = static_cast<std::size_t>(std::ceil(index));
    const double weight = index - static_cast<double>(low);
    return values[low] * (1.0 - weight) + values[high] * weight;
}

// Validate public-observation legality of an engine decision before it is
// handed to the simulator. This catches illegal requests independently of the
// simulator's warning channel.
void validateEngineDecision(const cr011::PublicView& view,
                            const cr011::Decision& decision,
                            const std::string& context) {
    if (decision.queen.kind == cr011::QueenAction::Kind::Move) {
        require(decision.queen.x >= 0 && decision.queen.x <= 1920 &&
                    decision.queen.y >= 0 && decision.queen.y <= 1000,
                context + ": move target inside board");
    } else if (decision.queen.kind == cr011::QueenAction::Kind::Build) {
        const cr011::PublicSite* site =
            findSite(view, decision.queen.site);
        require(site != nullptr, context + ": build site exists");
        require(view.touched == decision.queen.site,
                context + ": build site is touched");
        require(site->side != 1, context + ": build site not enemy-owned");
        require(!(site->kind == 2 && site->value > 0),
                context + ": build site not training barracks");
        switch (decision.queen.building) {
            case cr011::BuildKind::Mine:
                if (site->kind == 0) {
                    require(site->side == 0 && site->cap >= 0 &&
                                site->value >= 0 && site->value < site->cap,
                            context + ": mine upgrade is legal");
                } else {
                    require(site->side == -1 && site->kind == -1,
                            context + ": new mine site is neutral empty");
                }
                break;
            case cr011::BuildKind::Tower:
                if (site->kind == 1) {
                    require(site->side == 0 && site->value < 800,
                            context + ": tower repair is legal");
                } else {
                    require(site->side == -1 && site->kind == -1,
                            context + ": new tower site is neutral empty");
                }
                break;
            case cr011::BuildKind::BarracksKnight:
                require(site->side == -1 && site->kind == -1,
                        context + ": new knight barracks site is neutral empty");
                break;
            case cr011::BuildKind::BarracksArcher:
            case cr011::BuildKind::BarracksGiant:
                throw std::runtime_error(context +
                                         ": economic engines build knight barracks only");
        }
    }
    require(decision.train.sites.size() <= 2U,
            context + ": at most two barracks per TRAIN request");
    std::set<int> uniqueSites;
    int cost = 0;
    for (int id : decision.train.sites) {
        const cr011::PublicSite* site = findSite(view, id);
        require(site != nullptr, context + ": train site exists");
        require(site->side == 0 && site->kind == 2 && site->sub == 0,
                context + ": train site owned knight barracks");
        require(site->value == 0, context + ": train barracks ready");
        require(uniqueSites.insert(id).second,
                context + ": train sites distinct");
        cost += 80;
    }
    require(cost <= view.gold, context + ": train request affordable");
}

class PassiveOpponent final : public cr011::IOpponent {
public:
    cr011::Decision play(const cr011::PublicView&) override {
        return cr011::Decision{};
    }
};

void require_same_view_and_decisions(EconomicOpponentId id,
                                     const cr011::PublicView& baseView,
                                     const cr011::PublicView& mutatedView,
                                     const std::string& label) {
    require(baseView == mutatedView, label + ": public views equal");
    std::unique_ptr<cr011::IOpponent> baseEngine =
        makeEconomicOpponent(id);
    std::unique_ptr<cr011::IOpponent> mutatedEngine =
        makeEconomicOpponent(id);
    const cr011::Decision baseDecision = baseEngine->play(baseView);
    const cr011::Decision mutatedDecision =
        mutatedEngine->play(mutatedView);
    require(cr011::format_decision(baseDecision) ==
                cr011::format_decision(mutatedDecision),
            label + ": decisions identical under hidden mutation");
}

void test_hidden_state_mutations() {
    const std::array<int64_t, 3> seeds = {314159265, 271828182, 161803398};
    for (int64_t seed : seeds) {
        for (int seat : {0, 1}) {
            cr011::physics::Game base(seed, cr011::physics::Profile::Gold);
            int farMine = -1;
            for (int i = 0; i < static_cast<int>(base.sites.size()); ++i) {
                const auto& site = base.sites[static_cast<std::size_t>(i)];
                const double dx = site.x - base.q[seat].x;
                const double dy = site.y - base.q[seat].y;
                if (site.side != seat && dx * dx + dy * dy >= 90000.0) {
                    farMine = i;
                    break;
                }
            }
            require(farMine >= 0, "fixture has far hidden site");
            auto& far = base.sites[static_cast<std::size_t>(farMine)];
            far.side = 1 - seat;
            far.kind = 0;
            far.a = 1;
            far.gold = 120;
            far.cap = 2;
            // Also hide a neutral empty site with a reserve beyond 300.
            int farNeutral = -1;
            for (int i = 0; i < static_cast<int>(base.sites.size()); ++i) {
                const auto& site = base.sites[static_cast<std::size_t>(i)];
                const double dx = site.x - base.q[seat].x;
                const double dy = site.y - base.q[seat].y;
                if (i != farMine && site.side == -1 && site.kind == -1 &&
                    dx * dx + dy * dy >= 90000.0) {
                    farNeutral = i;
                    break;
                }
            }
            require(farNeutral >= 0, "fixture has far neutral site");
            base.sites[static_cast<std::size_t>(farNeutral)].gold = 180;
            base.sites[static_cast<std::size_t>(farNeutral)].cap = 2;

            const cr011::PublicView baseView =
                cr011::observe_public_view(base, seat, 250);
            check(baseView.sites[static_cast<std::size_t>(farMine)].gold == -1 &&
                      baseView.sites[static_cast<std::size_t>(farMine)].cap == -1 &&
                      baseView.sites[static_cast<std::size_t>(farMine)].value == -1,
                  "far enemy mine masked");
            check(baseView.sites[static_cast<std::size_t>(farNeutral)].gold == -1 &&
                      baseView.sites[static_cast<std::size_t>(farNeutral)].cap == -1,
                  "far neutral reserve masked");

            cr011::physics::Game enemyGold = base;
            enemyGold.gold[1 - seat] += 90210;

            cr011::physics::Game hiddenReserve = base;
            hiddenReserve.sites[static_cast<std::size_t>(farMine)].gold += 5555;
            hiddenReserve.sites[static_cast<std::size_t>(farMine)].cap += 7;
            hiddenReserve.sites[static_cast<std::size_t>(farMine)].a = 3;
            hiddenReserve.sites[static_cast<std::size_t>(farNeutral)].gold += 321;
            hiddenReserve.sites[static_cast<std::size_t>(farNeutral)].cap += 4;
            for (auto& site : hiddenReserve.sites) {
                const double dx = site.x - hiddenReserve.q[seat].x;
                const double dy = site.y - hiddenReserve.q[seat].y;
                if (site.side != seat && dx * dx + dy * dy >= 90000.0) {
                    site.gold += 11;
                    site.cap += 1;
                    if (site.kind == 0) site.a += 1;
                }
            }

            const int64_t otherSeed = seed + 13579;
            cr011::physics::Game seedVariant(otherSeed,
                                             cr011::physics::Profile::Gold);
            const auto hiddenSites = seedVariant.sites;
            seedVariant.turn = base.turn;
            seedVariant.gold[seat] = base.gold[seat];
            seedVariant.gold[1 - seat] = base.gold[1 - seat] + 4321;
            seedVariant.q[0] = base.q[0];
            seedVariant.q[1] = base.q[1];
            seedVariant.creeps[0] = base.creeps[0];
            seedVariant.creeps[1] = base.creeps[1];
            seedVariant.sites = base.sites;
            for (std::size_t i = 0; i < seedVariant.sites.size(); ++i) {
                auto& site = seedVariant.sites[i];
                const double dx = site.x - seedVariant.q[seat].x;
                const double dy = site.y - seedVariant.q[seat].y;
                if (site.side != seat && dx * dx + dy * dy >= 90000.0) {
                    site.gold = hiddenSites[i].gold + 1234;
                    site.cap = hiddenSites[i].cap + 2;
                    if (site.kind == 0) site.a = hiddenSites[i].a + 1;
                }
            }

            for (EconomicOpponentId id :
                 {EconomicOpponentId::DoublePunch,
                  EconomicOpponentId::Synchronized}) {
                const std::string engineName =
                    cr011::opponents::economic::economicOpponentName(id);
                const std::string suffix =
                    " seed=" + std::to_string(seed) + " seat=" +
                    std::to_string(seat) + " engine=" + engineName;
                require_same_view_and_decisions(
                    id, baseView,
                    cr011::observe_public_view(enemyGold, seat, 250),
                    "enemy-gold mutation" + suffix);
                require_same_view_and_decisions(
                    id, baseView,
                    cr011::observe_public_view(hiddenReserve, seat, 250),
                    "hidden-reserve mutation" + suffix);
                require_same_view_and_decisions(
                    id, baseView,
                    cr011::observe_public_view(seedVariant, seat, 250),
                    "rng-seed mutation" + suffix);
            }
        }
    }
}

struct OpeningPurchase {
    int turn = -1;
    int site = -1;
    int unit = -1;
};

struct BehaviorAggregate {
    int games = 0;
    int warnings = 0;
    int faults = 0;
    int illegal = 0;
    int doublePunch = 0;
    int firstTrainObserved = 0;
    int openingValid = 0;
    int firstK1Observed = 0;
    int k1ForwardOfMines = 0;
    int simultaneousGames = 0;
    int simultaneousTurns = 0;
    int maxTrainSites = 0;
    int raidLosses = 0;
    int recoveries = 0;
    int gamesWithRecovery = 0;
    std::vector<double> firstK1Turns;
    std::vector<double> firstTrainTurns;
    std::vector<double> forwardFractions;
    std::vector<double> openingMineCounts;
    std::vector<double> openingIncomes;
};

double forwardFractionOf(const cr011::PublicSite& site, double ox, double oy,
                         double ax, double ay, double span) {
    if (span <= 1.0) return 0.5;
    return ((site.x - ox) * ax + (site.y - oy) * ay) / span;
}

// Lightweight wrapper that also records whether each game had a simultaneous
// burst so the aggregate does not conflate turn count with game rate.
struct BehaviorReport {
    BehaviorAggregate agg;
    int simultaneousGames = 0;
};

BehaviorReport evaluateBehaviorReport(EconomicOpponentId id,
                                      const std::vector<int64_t>& seeds,
                                      cr011::ControlId controlId) {
    BehaviorReport report;
    const std::string engineName =
        cr011::opponents::economic::economicOpponentName(id);
    for (int64_t seed : seeds) {
        for (int engineSeat = 0; engineSeat < 2; ++engineSeat) {
            cr011::physics::Game game(seed, cr011::physics::Profile::Gold);
            std::unique_ptr<cr011::IOpponent> engine = makeEconomicOpponent(id);
            std::unique_ptr<cr011::IOpponent> control =
                cr011::make_control(controlId);
            ++report.agg.games;
            std::map<int, int> lastMineReserve;
            std::vector<int> pendingRecoveries;
            int previousIncome = 0;
            bool firstTrainSeen = false;
            bool secondTrainSeen = false;
            bool gameHasRecovery = false;
            bool gameHasSimultaneous = false;
            bool k1Seen = false;
            bool startGeometry = false;
            double startOwnX = 0.0;
            double startOwnY = 0.0;
            double startAxisX = 0.0;
            double startAxisY = 0.0;
            double startSpan = 0.0;
            OpeningPurchase firstPurchase;
            OpeningPurchase secondPurchase;

            while (!game.done()) {
                const int turn = game.turn + 1;
                const cr011::PublicView view0 =
                    cr011::observe_public_view(game, 0, 250);
                const cr011::PublicView view1 =
                    cr011::observe_public_view(game, 1, 250);
                const cr011::PublicView& engineView =
                    engineSeat == 0 ? view0 : view1;
                if (!startGeometry) {
                    const cr011::PublicUnit* own = findQueen(engineView, 0);
                    const cr011::PublicUnit* enemy = findQueen(engineView, 1);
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
                    if (entry.second > 16) {
                        ++report.agg.raidLosses;
                        if (previousIncome > 0) {
                            pendingRecoveries.push_back(previousIncome);
                        }
                    }
                }
                lastMineReserve = currentMines;
                for (std::size_t i = 0; i < pendingRecoveries.size();) {
                    if (pendingRecoveries[i] > 0 &&
                        incomeNow >= pendingRecoveries[i]) {
                        ++report.agg.recoveries;
                        gameHasRecovery = true;
                        pendingRecoveries.erase(
                            pendingRecoveries.begin() +
                            static_cast<std::ptrdiff_t>(i));
                    } else {
                        ++i;
                    }
                }
                previousIncome = incomeNow;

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
                validateEngineDecision(
                    engineView, engineDecision,
                    engineName + " seed=" + std::to_string(seed) + " seat=" +
                        std::to_string(engineSeat) + " turn=" +
                        std::to_string(turn));
                report.agg.maxTrainSites = std::max(
                    report.agg.maxTrainSites,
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
                const int engineWarnings = static_cast<int>(
                    game.events[engineSeat].warnings.size());
                report.agg.warnings += engineWarnings;
                if (game.fault[engineSeat]) ++report.agg.faults;
                int acceptedEngine = 0;
                std::set<int> acceptedSites;
                for (const auto& purchase : telemetry.accepted_purchases) {
                    if (purchase.side != engineSeat) continue;
                    ++acceptedEngine;
                    acceptedSites.insert(purchase.site_id);
                    if (!firstTrainSeen) {
                        firstTrainSeen = true;
                        firstPurchase.turn = telemetry.turn;
                        firstPurchase.site = purchase.site_id;
                        firstPurchase.unit = purchase.unit_type;
                        ++report.agg.firstTrainObserved;
                        const int mines = countOwnMines(engineView);
                        report.agg.openingMineCounts.push_back(
                            static_cast<double>(mines));
                        report.agg.openingIncomes.push_back(
                            static_cast<double>(incomeNow));
                        if (mines >= 2 && mines <= 3 && incomeNow >= 4 &&
                            incomeNow <= 6) {
                            ++report.agg.openingValid;
                        }
                        report.agg.firstTrainTurns.push_back(
                            static_cast<double>(telemetry.turn));
                    } else if (!secondTrainSeen) {
                        secondTrainSeen = true;
                        secondPurchase.turn = telemetry.turn;
                        secondPurchase.site = purchase.site_id;
                        secondPurchase.unit = purchase.unit_type;
                    }
                }
                if (engineDecision.train.sites.size() >= 2U &&
                    engineWarnings == 0 &&
                    acceptedEngine ==
                        static_cast<int>(engineDecision.train.sites.size()) &&
                    acceptedSites.size() >= 2U) {
                    ++report.agg.simultaneousTurns;
                    gameHasSimultaneous = true;
                }
                for (const auto& build : telemetry.completed_builds) {
                    if (build.side != engineSeat) continue;
                    if (!k1Seen && build.kind == 2 && build.sub == 0) {
                        k1Seen = true;
                        ++report.agg.firstK1Observed;
                        report.agg.firstK1Turns.push_back(
                            static_cast<double>(telemetry.turn));
                        const cr011::PublicSite* ksite =
                            findSite(engineView, build.site_id);
                        if (ksite != nullptr && startGeometry) {
                            const double kf = forwardFractionOf(
                                *ksite, startOwnX, startOwnY, startAxisX,
                                startAxisY, startSpan);
                            double sum = 0.0;
                            int mineCount = 0;
                            for (const auto& site : engineView.sites) {
                                if (site.side == 0 && site.kind == 0) {
                                    sum += forwardFractionOf(
                                        site, startOwnX, startOwnY, startAxisX,
                                        startAxisY, startSpan);
                                    ++mineCount;
                                }
                            }
                            report.agg.forwardFractions.push_back(kf);
                            if (mineCount > 0 &&
                                kf > sum / static_cast<double>(mineCount) +
                                         0.04) {
                                ++report.agg.k1ForwardOfMines;
                            }
                        }
                    }
                }
            }
            if (secondPurchase.turn >= 0 && firstPurchase.turn >= 0 &&
                firstPurchase.site == secondPurchase.site &&
                firstPurchase.unit == 0 && secondPurchase.unit == 0 &&
                secondPurchase.turn - firstPurchase.turn == 5) {
                ++report.agg.doublePunch;
            }
            if (gameHasRecovery) ++report.agg.gamesWithRecovery;
            if (gameHasSimultaneous) ++report.simultaneousGames;
        }
    }
    return report;
}

std::string traceGame(EconomicOpponentId id, int64_t seed, int engineSeat,
                      cr011::ControlId controlId) {
    cr011::physics::Game game(seed, cr011::physics::Profile::Gold);
    std::unique_ptr<cr011::IOpponent> engine = makeEconomicOpponent(id);
    std::unique_ptr<cr011::IOpponent> control = cr011::make_control(controlId);
    std::string trace;
    while (!game.done()) {
        const cr011::PublicView view0 =
            cr011::observe_public_view(game, 0, 250);
        const cr011::PublicView view1 =
            cr011::observe_public_view(game, 1, 250);
        cr011::Decision decisions[2];
        if (engineSeat == 0) {
            decisions[0] = engine->play(view0);
            decisions[1] = control->play(view1);
        } else {
            decisions[1] = engine->play(view1);
            decisions[0] = control->play(view0);
        }
        trace += cr011::format_decision(decisions[engineSeat]);
        trace += "|" + std::to_string(game.q[0].hp) + ":" +
                 std::to_string(game.q[1].hp) + "\n";
        std::array<cr011::physics::Order, 2> orders;
        for (int p = 0; p < 2; ++p) {
            orders[static_cast<std::size_t>(p)].action =
                cr011::format_queen_action(decisions[p].queen);
            orders[static_cast<std::size_t>(p)].train =
                cr011::format_train_action(decisions[p].train);
        }
        game.step(orders);
    }
    trace += "END " + std::to_string(game.turn) + " " +
             std::to_string(game.q[0].hp) + " " +
             std::to_string(game.q[1].hp) + "\n";
    return trace;
}

void test_deterministic_repeat_runs(const std::vector<int64_t>& seeds) {
    for (EconomicOpponentId id :
         {EconomicOpponentId::DoublePunch,
          EconomicOpponentId::Synchronized}) {
        for (int i = 0; i < 4 && i < static_cast<int>(seeds.size()); ++i) {
            for (int seat : {0, 1}) {
                const std::string a =
                    traceGame(id, seeds[static_cast<std::size_t>(i)], seat,
                              cr011::ControlId::CR005);
                const std::string b =
                    traceGame(id, seeds[static_cast<std::size_t>(i)], seat,
                              cr011::ControlId::CR005);
                const std::string c =
                    traceGame(id, seeds[static_cast<std::size_t>(i)], seat,
                              cr011::ControlId::CR005);
                check(a == b && b == c,
                      std::string(cr011::opponents::economic::
                                      economicOpponentName(id)) +
                          " deterministic repeat trace");
            }
        }
    }
}

void test_protocol_round_trip(const std::vector<int64_t>& seeds) {
    cr011::physics::Game game(seeds[0], cr011::physics::Profile::Gold);
    for (EconomicOpponentId id :
         {EconomicOpponentId::DoublePunch,
          EconomicOpponentId::Synchronized}) {
        std::unique_ptr<cr011::IOpponent> engine = makeEconomicOpponent(id);
        for (int turn = 0; turn < 12 && !game.done(); ++turn) {
            const cr011::PublicView view =
                cr011::observe_public_view(game, 0, 250);
            const cr011::Decision decision = engine->play(view);
            validateEngineDecision(view, decision, "protocol round trip");
            const std::string text = cr011::format_decision(decision);
            const std::size_t nl = text.find('\n');
            require(nl != std::string::npos &&
                        text.find('\n', nl + 1) == text.size() - 1,
                    "two-line protocol output");
            cr011::QueenAction queen;
            cr011::TrainAction train;
            require(cr011::parse_queen_action(text.substr(0, nl), queen),
                    "queen action parses");
            require(cr011::parse_train_action(
                        text.substr(nl + 1, text.size() - nl - 2), train),
                    "train action parses");
            require(queen == decision.queen && train == decision.train,
                    "decision round-trips");
            std::array<cr011::physics::Order, 2> orders;
            orders[0].action = cr011::format_queen_action(decision.queen);
            orders[0].train = cr011::format_train_action(decision.train);
            orders[1].action = "WAIT";
            orders[1].train = "TRAIN";
            game.step(orders);
        }
    }
}

void test_mine_recovery_under_raid(EconomicOpponentId id, int64_t layout) {
    const std::array<int64_t, 4> seeds = {314159265, 271828182, 161803398,
                                          layout};
    bool anyRecovered = false;
    for (int64_t seed : seeds) {
        cr011::physics::Game game(seed, cr011::physics::Profile::Gold);
        std::unique_ptr<cr011::IOpponent> engine = makeEconomicOpponent(id);
        PassiveOpponent passive;
        bool triggered = false;
        bool recovered = false;
        int preMineCount = 0;
        int preIncome = 0;
        int triggerTurn = -1;
        for (int stepIndex = 0; stepIndex < 130 && !game.done(); ++stepIndex) {
            cr011::PublicView view =
                cr011::observe_public_view(game, 0, 250);
            if (!triggered && countOwnMines(view) >= 2) {
                int victim = -1;
                int victimRate = 100;
                for (const auto& site : view.sites) {
                    if (site.side == 0 && site.kind == 0 &&
                        site.value < victimRate) {
                        victim = site.id;
                        victimRate = site.value;
                    }
                }
                require(victim >= 0, "own mine victim exists");
                preMineCount = countOwnMines(view);
                preIncome = ownIncome(view);
                // Simulate an enemy raid demolishing the mine before the next
                // decision while preserving its public reserve/cap fields.
                game.sites[static_cast<std::size_t>(victim)].side = -1;
                game.sites[static_cast<std::size_t>(victim)].kind = -1;
                game.sites[static_cast<std::size_t>(victim)].a = -1;
                game.sites[static_cast<std::size_t>(victim)].b = -1;
                triggered = true;
                triggerTurn = game.turn + 1;
                view = cr011::observe_public_view(game, 0, 250);
            }
            const cr011::Decision engineDecision = engine->play(view);
            validateEngineDecision(
                view, engineDecision,
                std::string("mine recovery ") +
                    cr011::opponents::economic::economicOpponentName(id));
            const cr011::Decision passiveDecision = passive.play(
                cr011::observe_public_view(game, 1, 250));
            std::array<cr011::physics::Order, 2> orders;
            orders[0].action = cr011::format_queen_action(engineDecision.queen);
            orders[0].train = cr011::format_train_action(engineDecision.train);
            orders[1].action = cr011::format_queen_action(passiveDecision.queen);
            orders[1].train = cr011::format_train_action(passiveDecision.train);
            game.step(orders);
            check(game.events[0].warnings.empty(),
                  "mine recovery emits no warnings");
            check(!game.fault[0], "mine recovery emits no fault");
            if (triggered && !recovered) {
                for (const auto& build : game.telemetry.back().completed_builds) {
                    if (build.side == 0 && build.kind == 0 &&
                        game.turn >= triggerTurn) {
                        recovered = true;
                    }
                }
                if (!recovered) {
                    const int mines = countOwnMines(
                        cr011::observe_public_view(game, 0, 250));
                    const int income = ownIncome(
                        cr011::observe_public_view(game, 0, 250));
                    if (mines >= preMineCount && income >= preIncome &&
                        game.turn >= triggerTurn) {
                        recovered = true;
                    }
                }
                if (recovered) break;
            }
        }
        if (recovered) anyRecovered = true;
        check(recovered, std::string("mine recovered after simulated raid (") +
                             cr011::opponents::economic::economicOpponentName(
                                 id) +
                             " seed=" + std::to_string(seed) + ")");
    }
    check(anyRecovered, "at least one simulated raid recovery observed");
}

void test_barracks_rebuild_after_loss(EconomicOpponentId id) {
    const std::array<int64_t, 3> seeds = {314159265, 271828182, 161803398};
    bool anyRebuilt = false;
    for (int64_t seed : seeds) {
        cr011::physics::Game game(seed, cr011::physics::Profile::Gold);
        std::unique_ptr<cr011::IOpponent> engine = makeEconomicOpponent(id);
        PassiveOpponent passive;
        const int requiredBarracks =
            id == EconomicOpponentId::Synchronized ? 2 : 1;
        bool triggered = false;
        bool rebuilt = false;
        int triggerTurn = -1;
        for (int stepIndex = 0; stepIndex < 240 && !game.done(); ++stepIndex) {
            cr011::PublicView view =
                cr011::observe_public_view(game, 0, 250);
            if (!triggered) {
                std::vector<int> ownBarracks;
                for (const auto& site : view.sites) {
                    if (site.side == 0 && site.kind == 2 && site.sub == 0) {
                        ownBarracks.push_back(site.id);
                    }
                }
                if (static_cast<int>(ownBarracks.size()) >=
                    requiredBarracks) {
                    const int victim = ownBarracks.front();
                    game.sites[static_cast<std::size_t>(victim)].side = -1;
                    game.sites[static_cast<std::size_t>(victim)].kind = -1;
                    game.sites[static_cast<std::size_t>(victim)].a = -1;
                    game.sites[static_cast<std::size_t>(victim)].b = -1;
                    triggered = true;
                    triggerTurn = game.turn + 1;
                    view = cr011::observe_public_view(game, 0, 250);
                }
            }
            const cr011::Decision engineDecision = engine->play(view);
            validateEngineDecision(
                view, engineDecision,
                std::string("barracks rebuild ") +
                    cr011::opponents::economic::economicOpponentName(id));
            const cr011::Decision passiveDecision = passive.play(
                cr011::observe_public_view(game, 1, 250));
            std::array<cr011::physics::Order, 2> orders;
            orders[0].action = cr011::format_queen_action(engineDecision.queen);
            orders[0].train = cr011::format_train_action(engineDecision.train);
            orders[1].action = cr011::format_queen_action(passiveDecision.queen);
            orders[1].train = cr011::format_train_action(passiveDecision.train);
            game.step(orders);
            check(game.events[0].warnings.empty(),
                  "barracks rebuild emits no warnings");
            check(!game.fault[0], "barracks rebuild emits no fault");
            if (triggered && !rebuilt && game.turn >= triggerTurn) {
                for (const auto& build : game.telemetry.back().completed_builds) {
                    if (build.side == 0 && build.kind == 2 && build.sub == 0) {
                        rebuilt = true;
                    }
                }
            }
            if (triggered && rebuilt) break;
        }
        if (rebuilt) anyRebuilt = true;
        check(rebuilt, std::string("barracks rebuilt after loss (") +
                           cr011::opponents::economic::economicOpponentName(id) +
                           " seed=" + std::to_string(seed) + ")");
    }
    check(anyRebuilt, "at least one rebuilt barracks observed");
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const std::string seedPath =
            argc > 1
                ? argv[1]
                : "products/code_royale/experiments/cr011/w0/contracts/"
                  "calibration.seeds";
        std::ifstream seedFile(seedPath);
        require(static_cast<bool>(seedFile),
                "cannot open calibration seeds: " + seedPath);
        std::vector<int64_t> seeds;
        int64_t seedValue = 0;
        while (seedFile >> seedValue) seeds.push_back(seedValue);
        require(seeds.size() == 96U, "calibration seeds contains 96 layouts");

        test_hidden_state_mutations();
        std::cout << "hidden_state_mutations OK\n";

        test_deterministic_repeat_runs(seeds);
        std::cout << "deterministic_repeat_runs OK\n";

        test_protocol_round_trip(seeds);
        std::cout << "protocol_round_trip OK\n";

        const BehaviorReport dpReport = evaluateBehaviorReport(
            EconomicOpponentId::DoublePunch, seeds, cr011::ControlId::CR005);
        const BehaviorAggregate& dp = dpReport.agg;
        check(dp.games == 192, "DP evaluated 96x2 calibration games");
        check(dp.warnings == 0 && dp.faults == 0,
              "DP zero warnings/faults across calibration games");
        check(dp.doublePunch >= 150,
              "DP five-turn opening double-punch rate >= 150/192");
        check(dp.firstTrainObserved >= 180,
              "DP reaches first Train in >= 180/192 games");
        check(dp.openingValid >= 160,
              "DP first Train has 2-3 mines and income 4-6 in >= 160/192 games");
        check(dp.firstK1Observed >= 170, "DP builds K1 in >= 170/192 games");
        const double dpK1Median =
            percentile(dp.firstK1Turns, 0.5);
        check(dpK1Median >= 10.0 && dpK1Median <= 16.0,
              "DP median first K1 completion in [10,16]");
        check(dp.k1ForwardOfMines * 10 >= dp.firstK1Observed * 9,
              "DP K1 is forward of the opening mines in >= 90% of games");
        check(dp.raidLosses > 0 && dp.recoveries > 0 &&
                  dp.gamesWithRecovery > 0,
              "DP loses and recovers mines under control attack");
        std::cout << "double_punch_behavior OK games=" << dp.games
                  << " double_punch=" << dp.doublePunch
                  << " opening_valid=" << dp.openingValid
                  << " k1_median=" << dpK1Median
                  << " warnings=" << dp.warnings
                  << " faults=" << dp.faults
                  << " raid_losses=" << dp.raidLosses
                  << " recoveries=" << dp.recoveries << "\n";

        const BehaviorReport spReport = evaluateBehaviorReport(
            EconomicOpponentId::Synchronized, seeds,
            cr011::ControlId::CR005);
        const BehaviorAggregate& sp = spReport.agg;
        check(sp.games == 192, "SP evaluated 96x2 calibration games");
        check(sp.warnings == 0 && sp.faults == 0,
              "SP zero warnings/faults across calibration games");
        check(spReport.simultaneousGames >= 60,
              "SP legal simultaneous 2-barracks burst rate >= 60/192 games");
        check(sp.simultaneousTurns >= 100,
              "SP legal simultaneous 2-barracks bursts >= 100 turns");
        check(sp.maxTrainSites <= 2,
              "SP never requests more than two barracks in one TRAIN");
        check(sp.firstK1Observed >= 150, "SP builds K1 in >= 150/192 games");
        const double spK1Median = percentile(sp.firstK1Turns, 0.5);
        check(spK1Median >= 10.0 && spK1Median <= 20.0,
              "SP median first K1 completion in [10,20]");
        check(sp.k1ForwardOfMines * 10 >= sp.firstK1Observed * 9,
              "SP forward-leaning K1 is forward of mines in >= 90% of games");
        check(sp.raidLosses > 0 && sp.recoveries > 0 &&
                  sp.gamesWithRecovery > 0,
              "SP loses and recovers mines under control attack");
        std::cout << "synchronized_behavior OK games=" << sp.games
                  << " simultaneous_games=" << spReport.simultaneousGames
                  << " simultaneous_turns=" << sp.simultaneousTurns
                  << " k1_median=" << spK1Median
                  << " warnings=" << sp.warnings
                  << " faults=" << sp.faults
                  << " raid_losses=" << sp.raidLosses
                  << " recoveries=" << sp.recoveries << "\n";

        for (EconomicOpponentId id :
             {EconomicOpponentId::DoublePunch,
              EconomicOpponentId::Synchronized}) {
            test_mine_recovery_under_raid(id, seeds.at(0));
            test_barracks_rebuild_after_loss(id);
        }
        std::cout << "synthetic_raid_and_barracks_recovery OK\n";
        std::cout << "ALL CHECKS PASSED checks=" << passed << "\n";
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 1;
    }
}
