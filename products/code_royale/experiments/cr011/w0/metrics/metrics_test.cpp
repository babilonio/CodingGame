#include "event_metrics.hpp"

#include <algorithm>
#include <cmath>
#include <iostream>
#include <optional>
#include <string>
#include <vector>

using namespace cr011::metrics;

namespace {

int g_checks = 0;
int g_failures = 0;

void check(bool condition, const std::string& what) {
    ++g_checks;
    if (!condition) {
        ++g_failures;
        std::cerr << "FAIL: " << what << "\n";
    }
}

void check_int(int got, int want, const std::string& what) {
    check(got == want, what + " (expected " + std::to_string(want) + ", got " +
                           std::to_string(got) + ")");
}

void check_opt_int(const std::optional<int>& got, int want, const std::string& what) {
    check(got.has_value() && *got == want,
          what + " (expected " + std::to_string(want) + ", got " +
              (got.has_value() ? std::to_string(*got) : std::string("null")) + ")");
}

void check_opt_double(const std::optional<double>& got, double want, double eps,
                      const std::string& what) {
    check(got.has_value() && std::fabs(*got - want) <= eps,
          what + " (expected " + std::to_string(want) + ", got " +
              (got.has_value() ? std::to_string(*got) : std::string("null")) + ")");
}

void check_null_double(const std::optional<double>& got, const std::string& what) {
    check(!got.has_value(), what + " (expected null)");
}

void check_null_int(const std::optional<int>& got, const std::string& what) {
    check(!got.has_value(), what + " (expected null)");
}

GameMeta make_meta(const std::string& game_id, const std::string& pair_id = "pair-1",
                   const std::string& family = "boss", Side side = Side::Candidate,
                   Outcome outcome = Outcome::Loss, int horizon = 250) {
    GameMeta meta;
    meta.game_id = game_id;
    meta.pair_id = pair_id;
    meta.family = family;
    meta.profile = "gold";
    meta.side = side;
    meta.outcome = outcome;
    meta.seat = 0;
    meta.configured_horizon = horizon;
    meta.actual_terminal_turn = 0;
    meta.queen_death_turn = 0;
    return meta;
}

template <typename Fn>
void check_throws_invalid(Fn&& fn, const std::string& what) {
    bool threw = false;
    try {
        fn();
    } catch (const std::invalid_argument&) {
        threw = true;
    } catch (...) {
        check(false, what + " (threw wrong exception type)");
        return;
    }
    check(threw, what + " (expected std::invalid_argument)");
}

void test_giant_loop_project_metrics() {
    TurnEventRecorder recorder(make_meta("giant-loop", "pair-1", "boss", Side::Candidate,
                                         Outcome::Loss, 250));
    struct Episode {
        int site;
        int start;
        int abandon;
        int travel_turns;
    };
    const std::vector<Episode> episodes = {
        {1, 106, 107, 1},
        {1, 115, 119, 5},
        {1, 127, 130, 4},
        {1, 139, 145, 7},
        {1, 162, 163, 2},
        {1, 171, 177, 7},
        {0, 178, 179, 2},
        {0, 185, 189, 5},
    };
    int project_id = 1;
    int total_orders = 0;
    for (const auto& episode : episodes) {
        recorder.record_project_start(episode.start, project_id, Role::GiantBarracks,
                                      episode.site);
        for (int i = 0; i < episode.travel_turns; ++i) {
            const int turn = episode.start + i;
            recorder.record_order_request(turn, OrderKind::Build, Role::GiantBarracks,
                                          UnitKind::Giant, episode.site);
            recorder.record_project_travel(turn, project_id);
            ++total_orders;
        }
        recorder.record_project_abandon(episode.abandon, project_id);
        ++project_id;
    }
    check_int(total_orders, 33, "giant loop has 33 requested build orders");

    const GameMetrics m = recorder.compute();
    check_int(m.order_requests_total, 33, "giant loop requested orders");
    check_int(m.build_orders_requested, 33, "giant loop build requests");
    check_int(m.giant_build_orders_requested, 33, "giant loop giant build requests");
    check_int(m.purchases_accepted_total, 0, "giant loop accepted purchases");
    check_int(m.giant_purchases_accepted, 0, "giant loop giant purchases");
    check_int(m.builds_completed_total, 0, "giant loop completed builds");
    check_int(m.giant_builds_completed, 0, "giant loop giant builds");
    check_int(m.batches_spawned_total, 0, "giant loop spawned batches");
    check_int(m.giant_batches_spawned, 0, "giant loop giant batches");

    check_int(m.projects_started, 8, "giant loop projects started");
    check_int(m.projects_completed, 0, "giant loop projects completed");
    check_int(m.projects_abandoned, 8, "giant loop projects abandoned");
    check_int(m.projects_open, 0, "giant loop projects open");
    check_opt_double(m.project_abandonment_rate, 1.0, 1e-9, "giant loop abandonment rate");
    check_int(m.project_travel_turns_total, 33, "giant loop travel turns");
    check_int(m.wasted_project_travel_turns, 33, "giant loop wasted travel turns");
    check_opt_double(m.wasted_project_travel_share, 1.0, 1e-9,
                     "giant loop wasted travel share");
    check_int(m.repeated_failed_projects, 5, "giant loop repeated failed projects");

    const std::string json = to_jsonl(m);
    check(json.find("\"project_abandonment_rate\":1.000000") != std::string::npos,
          "json serializes abandonment rate");
    check(json.find("\"giant_build_orders_requested\":33") != std::string::npos,
          "json keeps requested orders distinct");
    check(json.find("\"giant_builds_completed\":0") != std::string::npos,
          "json keeps completed builds distinct");
    check(json.find("nan") == std::string::npos && json.find("inf") == std::string::npos,
          "json contains no nan/inf");
}

void test_healthy_and_mixed_projects() {
    {
        TurnEventRecorder recorder(make_meta("healthy-projects", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 100));
        recorder.record_project_start(10, 1, Role::Mine, 1);
        recorder.record_project_travel(11, 1);
        recorder.record_project_travel(12, 1);
        recorder.record_project_complete(13, 1);
        recorder.record_project_start(20, 2, Role::Tower, 2);
        recorder.record_project_travel(21, 2);
        recorder.record_project_complete(23, 2);
        const GameMetrics m = recorder.compute();
        check_int(m.projects_started, 2, "healthy projects started");
        check_int(m.projects_completed, 2, "healthy projects completed");
        check_int(m.projects_abandoned, 0, "healthy projects abandoned");
        check_int(m.projects_open, 0, "healthy projects open");
        check_opt_double(m.project_abandonment_rate, 0.0, 1e-9,
                         "healthy abandonment rate");
        check_int(m.project_travel_turns_total, 3, "healthy travel turns");
        check_int(m.wasted_project_travel_turns, 0, "healthy wasted travel turns");
        check_opt_double(m.wasted_project_travel_share, 0.0, 1e-9,
                         "healthy wasted travel share");
        check_int(m.repeated_failed_projects, 0, "healthy repeated failed projects");
    }
    {
        TurnEventRecorder recorder(make_meta("mixed-projects", "pair-1", "boss",
                                             Side::Candidate, Outcome::Draw, 100));
        recorder.record_project_start(5, 1, Role::Mine, 1);
        recorder.record_project_travel(6, 1);
        recorder.record_project_travel(7, 1);
        recorder.record_project_complete(8, 1);
        recorder.record_project_start(10, 2, Role::Tower, 2);
        recorder.record_project_travel(11, 2);
        recorder.record_project_travel(12, 2);
        recorder.record_project_travel(13, 2);
        recorder.record_project_abandon(14, 2);
        const GameMetrics m = recorder.compute();
        check_int(m.projects_started, 2, "mixed projects started");
        check_int(m.projects_completed, 1, "mixed projects completed");
        check_int(m.projects_abandoned, 1, "mixed projects abandoned");
        check_opt_double(m.project_abandonment_rate, 0.5, 1e-9, "mixed abandonment rate");
        check_int(m.project_travel_turns_total, 5, "mixed travel total");
        check_int(m.wasted_project_travel_turns, 3, "mixed wasted travel");
        check_opt_double(m.wasted_project_travel_share, 0.6, 1e-9,
                         "mixed wasted travel share");
        check_int(m.repeated_failed_projects, 0, "mixed repeated failed projects");
    }
    {
        // Restart at exactly the cooldown boundary is still a violation.
        TurnEventRecorder recorder(make_meta("cooldown-boundary", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 200));
        recorder.record_project_start(100, 1, Role::Tower, 4);
        recorder.record_project_abandon(100, 1);
        recorder.record_project_start(112, 2, Role::Tower, 4);
        recorder.record_project_complete(112, 2);
        recorder.record_project_start(113, 3, Role::Tower, 4);
        const GameMetrics m = recorder.compute();
        check_int(m.repeated_failed_projects, 1, "cooldown boundary counts only within 12");
    }
}

void test_stage_separation() {
    TurnEventRecorder recorder(make_meta("stage-separation", "pair-1", "boss",
                                         Side::Candidate, Outcome::Win, 100));
    recorder.record_order_request(5, OrderKind::Build, Role::Mine, UnitKind::Knight, 1);
    recorder.record_order_request(6, OrderKind::Train, Role::KnightBarracks, UnitKind::Knight,
                                  2);
    recorder.record_order_request(7, OrderKind::Train, Role::KnightBarracks, UnitKind::Knight,
                                  2);
    recorder.record_order_request(20, OrderKind::Build, Role::GiantBarracks, UnitKind::Giant,
                                  3);
    recorder.record_purchase_accepted(6, 1, UnitKind::Knight, 2);
    recorder.record_build_completed(7, 1, Role::Mine);
    recorder.record_batch_spawned(10, 100, 1, UnitKind::Knight, 4);
    recorder.record_batch_engagement(15, 100, DamageTarget::Queen);
    recorder.record_damage(16, 100, UnitKind::Knight, DamageTarget::Queen, 7);
    const GameMetrics m = recorder.compute();
    check_int(m.order_requests_total, 4, "stage separation requested orders");
    check_int(m.build_orders_requested, 2, "stage separation build orders");
    check_int(m.train_orders_requested, 2, "stage separation train orders");
    check_int(m.giant_build_orders_requested, 1, "stage separation giant build requests");
    check_int(m.purchases_accepted_total, 1, "stage separation accepted purchases");
    check_int(m.builds_completed_total, 1, "stage separation completed builds");
    check_int(m.batches_spawned_total, 1, "stage separation spawns");
    check_int(m.engagements_total, 1, "stage separation engagements");
    check_int(m.actual_damage_total, 7, "stage separation damage");
    check_int(m.knight_contact_damage_total, 7, "stage separation knight damage");
}

void test_useful_knight_batch_positive_and_negative() {
    {
        TurnEventRecorder recorder(make_meta("useful-positive", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 50));
        recorder.record_order_request(5, OrderKind::Train, Role::KnightBarracks,
                                      UnitKind::Knight, 3);
        recorder.record_purchase_accepted(5, 1, UnitKind::Knight, 3);
        recorder.record_batch_spawned(9, 101, 1, UnitKind::Knight, 4);
        recorder.record_batch_engagement(12, 101, DamageTarget::Queen);
        recorder.record_damage(13, 101, UnitKind::Knight, DamageTarget::Queen, 6);
        recorder.record_damage(14, 101, UnitKind::Knight, DamageTarget::Queen, 6);
        recorder.record_batch_ended(18, 101);
        const GameMetrics m = recorder.compute();
        check_int(m.knight_purchases_accepted, 1, "useful positive knight purchases");
        check_int(m.knight_batches_spawned, 1, "useful positive knight spawns");
        check_int(m.knight_batches_useful, 1, "useful positive knight useful batches");
        check_opt_double(m.useful_knight_batch_rate, 1.0, 1e-9,
                         "useful positive batch rate");
        check_int(m.knight_contact_damage_total, 12, "useful positive contact damage");
    }
    {
        TurnEventRecorder recorder(make_meta("useful-negative", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 50));
        recorder.record_purchase_accepted(5, 1, UnitKind::Knight, 3);
        recorder.record_batch_spawned(9, 101, 1, UnitKind::Knight, 4);
        recorder.record_batch_ended(15, 101);
        recorder.record_purchase_accepted(15, 2, UnitKind::Knight, 3);
        recorder.record_batch_spawned(20, 102, 2, UnitKind::Knight, 4);
        recorder.record_batch_ended(22, 102);
        // Contact recorded after the batch ended must be rejected strictly (P1.2).
        check_throws_invalid(
            [&] { recorder.record_batch_engagement(25, 102, DamageTarget::Queen); },
            "useful negative post-end engagement rejected");
        const GameMetrics m = recorder.compute();
        check_int(m.knight_batches_spawned, 2, "useful negative knight spawns");
        check_int(m.knight_batches_useful, 0, "useful negative no useful batches");
        check_opt_double(m.useful_knight_batch_rate, 0.0, 1e-9,
                         "useful negative batch rate");
    }
}

void test_late_metrics_positive_and_t249_t250() {
    {
        TurnEventRecorder recorder(make_meta("late-healthy", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 250));
        recorder.record_purchase_accepted(100, 1, UnitKind::Knight, 3);
        recorder.record_batch_spawned(104, 100, 1, UnitKind::Knight, 4);
        recorder.record_batch_engagement(108, 100, DamageTarget::Queen);
        recorder.record_damage(109, 100, UnitKind::Knight, DamageTarget::Queen, 9);
        recorder.record_batch_ended(112, 100);

        recorder.record_purchase_accepted(181, 2, UnitKind::Knight, 3);
        recorder.record_batch_spawned(185, 101, 2, UnitKind::Knight, 4);
        recorder.record_batch_engagement(190, 101, DamageTarget::Queen);
        recorder.record_damage(191, 101, UnitKind::Knight, DamageTarget::Queen, 15);
        recorder.record_batch_ended(200, 101);

        const GameMetrics m = recorder.compute();
        check_int(m.late_exposed_turns, 70, "late healthy exposed turns");
        check_int(m.late_purchases_accepted, 1, "late healthy purchases");
        check_opt_double(m.late_purchases_per_exposed_turn, 1.0 / 70.0, 1e-9,
                         "late healthy purchases per exposed turn");
        check_int(m.late_knight_batches_spawned, 1, "late healthy batches spawned");
        check_int(m.late_knight_batches_useful, 1, "late healthy useful batches");
        check_opt_double(m.late_useful_knight_batch_rate, 1.0, 1e-9,
                         "late healthy useful batch rate");
        check_int(m.late_knight_contact_damage, 15, "late healthy contact damage");
        check_int(m.knight_contact_damage_total, 24, "late healthy total contact damage");
        check_int(m.late_unproductive_purchases, 0, "late healthy unproductive purchases");
    }
    {
        TurnEventRecorder recorder(make_meta("late-t249-t250", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 250));
        recorder.record_order_request(249, OrderKind::Train, Role::KnightBarracks,
                                      UnitKind::Knight, 3);
        recorder.record_order_request(250, OrderKind::Train, Role::KnightBarracks,
                                      UnitKind::Knight, 3);
        recorder.record_purchase_accepted(249, 1, UnitKind::Knight, 3);
        recorder.record_purchase_accepted(250, 2, UnitKind::Knight, 3);
        const GameMetrics m = recorder.compute();
        check_int(m.purchases_accepted_total, 2, "T249/T250 counted as accepted purchases");
        check_int(m.knight_purchases_accepted, 2, "T249/T250 counted as knight purchases");
        check_int(m.knight_batches_spawned, 0, "T249/T250 spawn no completed batch");
        check_int(m.knight_batches_useful, 0, "T249/T250 have no useful batch");
        check_null_double(m.useful_knight_batch_rate,
                          "T249/T250 useful rate fail-closed");
        check_int(m.late_exposed_turns, 70, "T249/T250 late exposed turns");
        check_int(m.late_purchases_accepted, 2, "T249/T250 late purchases");
        check_opt_double(m.late_purchases_per_exposed_turn, 2.0 / 70.0, 1e-9,
                         "T249/T250 late purchases per exposed turn");
        check_int(m.late_knight_batches_spawned, 0, "T249/T250 late knight spawns");
        check_int(m.late_knight_batches_useful, 0, "T249/T250 late useful batches");
        check_null_double(m.late_useful_knight_batch_rate,
                          "T249/T250 late useful rate fail-closed");
        check_int(m.late_knight_contact_damage, 0, "T249/T250 late contact damage");
        check_int(m.late_unproductive_purchases, 2, "T249/T250 flagged unproductive");
    }
}

void test_pressure_gap_positive_and_negative() {
    {
        TurnEventRecorder recorder(make_meta("pressure-healthy", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 40));
        recorder.record_purchase_accepted(1, 1, UnitKind::Knight, 3);
        recorder.record_purchase_accepted(7, 2, UnitKind::Knight, 3);
        recorder.record_purchase_accepted(17, 3, UnitKind::Knight, 3);
        recorder.record_purchase_accepted(25, 4, UnitKind::Knight, 3);
        recorder.record_batch_spawned(4, 1, 1, UnitKind::Knight, 4);
        recorder.record_batch_engagement(7, 1, DamageTarget::Queen);
        recorder.record_batch_ended(12, 1);
        recorder.record_batch_spawned(10, 2, 2, UnitKind::Knight, 4);
        recorder.record_batch_engagement(14, 2, DamageTarget::Queen);
        recorder.record_batch_ended(22, 2);
        recorder.record_batch_spawned(20, 3, 3, UnitKind::Knight, 4);
        recorder.record_batch_engagement(23, 3, DamageTarget::Queen);
        recorder.record_batch_ended(30, 3);
        recorder.record_batch_spawned(28, 4, 4, UnitKind::Knight, 4);
        recorder.record_batch_engagement(31, 4, DamageTarget::Queen);
        recorder.record_batch_ended(38, 4);
        const GameMetrics m = recorder.compute();
        check_int(m.knight_batches_useful, 4, "pressure healthy useful batches");
        check_int(m.pressure_active_turns, 35, "pressure healthy active turns");
        check_int(m.pressure_gap_turns, 3, "pressure healthy longest gap");
    }
    {
        TurnEventRecorder recorder(make_meta("pressure-faulty", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 40));
        recorder.record_purchase_accepted(1, 1, UnitKind::Knight, 3);
        recorder.record_purchase_accepted(18, 2, UnitKind::Knight, 3);
        recorder.record_batch_spawned(5, 1, 1, UnitKind::Knight, 4);
        recorder.record_batch_engagement(8, 1, DamageTarget::Queen);
        recorder.record_batch_ended(12, 1);
        // Unengaged batch must not count as pressure.
        recorder.record_batch_spawned(20, 2, 2, UnitKind::Knight, 4);
        recorder.record_batch_ended(30, 2);
        const GameMetrics m = recorder.compute();
        check_int(m.knight_batches_useful, 1, "pressure faulty useful batches");
        check_int(m.pressure_active_turns, 8, "pressure faulty active turns");
        check_int(m.pressure_gap_turns, 28, "pressure faulty longest gap");
        check(m.pressure_gap_turns > 20,
              "pressure faulty detects long unpressured interval");
    }
}

void test_raid_recovery_and_protected_income() {
    {
        TurnEventRecorder recorder(make_meta("raid-healthy", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 60));
        for (int turn = 1; turn <= 60; ++turn) {
            if (turn <= 29) {
                recorder.record_income(turn, 4, 0);
            } else if (turn <= 37) {
                recorder.record_income(turn, 2, 1);
            } else {
                recorder.record_income(turn, 4, 0);
            }
        }
        recorder.record_mine_loss(30, 5);
        const GameMetrics m = recorder.compute();
        check_int(m.mine_loss_count, 1, "raid healthy mine losses");
        check_int(m.raid_recoveries_completed, 1, "raid healthy completed recoveries");
        check_int(m.raid_recoveries_pending, 0, "raid healthy pending recoveries");
        check_int(m.raid_recovery_turns_total, 8, "raid healthy recovery turn count");
        check_opt_int(m.raid_recovery_turns_max, 8, "raid healthy max recovery turns");
        check_opt_double(m.raid_recovery_turns_mean, 8.0, 1e-9,
                         "raid healthy mean recovery turns");
        check_int(m.income_turns_observed, 60, "raid healthy observed income turns");
        check_int(m.protected_income_total, 224, "raid healthy protected income total");
        check_int(m.exposed_income_total, 8, "raid healthy exposed income total");
        check_int(m.total_income_total, 232, "raid healthy total income");
        check_opt_double(m.protected_income_share, 224.0 / 232.0, 1e-9,
                         "raid healthy protected income share");
    }
    {
        TurnEventRecorder recorder(make_meta("raid-faulty", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 60));
        for (int turn = 1; turn <= 60; ++turn) {
            if (turn <= 29) {
                recorder.record_income(turn, 4, 0);
            } else {
                recorder.record_income(turn, 2, 2);
            }
        }
        recorder.record_mine_loss(30, 5);
        const GameMetrics m = recorder.compute();
        check_int(m.mine_loss_count, 1, "raid faulty mine losses");
        check_int(m.raid_recoveries_completed, 0, "raid faulty completed recoveries");
        check_int(m.raid_recoveries_pending, 1, "raid faulty pending recoveries");
        check_int(m.raid_recovery_turns_total, 0, "raid faulty recovery turn count");
        check_null_int(m.raid_recovery_turns_max, "raid faulty max recovery fail-closed");
        check_null_double(m.raid_recovery_turns_mean,
                          "raid faulty mean recovery fail-closed");
        check_int(m.protected_income_total, 178, "raid faulty protected income total");
        check_int(m.exposed_income_total, 62, "raid faulty exposed income total");
        check_int(m.total_income_total, 240, "raid faulty total income");
        check_opt_double(m.protected_income_share, 178.0 / 240.0, 1e-9,
                         "raid faulty protected income share");
    }
    {
        TurnEventRecorder healthy(make_meta("protected-healthy", "pair-1", "boss",
                                            Side::Candidate, Outcome::Win, 10));
        TurnEventRecorder exposed(make_meta("protected-exposed", "pair-1", "boss",
                                            Side::Candidate, Outcome::Loss, 10));
        for (int turn = 1; turn <= 10; ++turn) {
            healthy.record_income(turn, 6, 0);
            exposed.record_income(turn, 1, 5);
        }
        const GameMetrics healthy_m = healthy.compute();
        const GameMetrics exposed_m = exposed.compute();
        check_opt_double(healthy_m.protected_income_share, 1.0, 1e-9,
                         "protected healthy share");
        check_opt_double(exposed_m.protected_income_share, 1.0 / 6.0, 1e-9,
                         "protected exposed share");
        check(healthy_m.protected_income_share.value() >
                  exposed_m.protected_income_share.value(),
              "protected income distinguishes threatened mines");
    }
}

void test_connected_defense() {
    {
        TurnEventRecorder recorder(make_meta("defense-healthy", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 30));
        for (int turn = 1; turn <= 20; ++turn) {
            recorder.record_defense(turn, true);
        }
        const GameMetrics m = recorder.compute();
        check_int(m.defense_turns_observed, 20, "defense healthy observed");
        check_int(m.connected_defense_turns, 20, "defense healthy connected turns");
        check_opt_double(m.connected_defense_share, 1.0, 1e-9,
                         "defense healthy connected share");
    }
    {
        TurnEventRecorder recorder(make_meta("defense-faulty", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 30));
        for (int turn = 1; turn <= 20; ++turn) {
            recorder.record_defense(turn, false);
        }
        const GameMetrics m = recorder.compute();
        check_int(m.defense_turns_observed, 20, "defense faulty observed");
        check_int(m.connected_defense_turns, 0, "defense faulty connected turns");
        check_opt_double(m.connected_defense_share, 0.0, 1e-9,
                         "defense faulty connected share");
    }
}

void test_unprotected_retreat() {
    {
        TurnEventRecorder recorder(make_meta("retreat-healthy", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 40));
        for (int turn = 10; turn <= 19; ++turn) {
            recorder.record_pursuit(turn, true, true);
        }
        recorder.record_pursuit(20, false, false);
        const GameMetrics m = recorder.compute();
        check_int(m.pursuit_turns, 10, "retreat healthy pursuit turns");
        check_int(m.unprotected_retreat_turns, 0, "retreat healthy unprotected turns");
        check_opt_double(m.unprotected_retreat_share, 0.0, 1e-9,
                         "retreat healthy unprotected share");
    }
    {
        TurnEventRecorder recorder(make_meta("retreat-faulty", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 40));
        for (int turn = 10; turn <= 19; ++turn) {
            const bool covered = turn <= 13;
            recorder.record_pursuit(turn, true, covered);
        }
        recorder.record_pursuit(20, false, false);
        const GameMetrics m = recorder.compute();
        check_int(m.pursuit_turns, 10, "retreat faulty pursuit turns");
        check_int(m.unprotected_retreat_turns, 6, "retreat faulty unprotected turns");
        check_opt_double(m.unprotected_retreat_share, 0.6, 1e-9,
                         "retreat faulty unprotected share");
    }
}

void test_fragile_decision_hook() {
    {
        TurnEventRecorder recorder(make_meta("fragile-healthy", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 50));
        for (int i = 0; i < 3; ++i) {
            recorder.record_decision_root(27, 1, 10, 10);
            recorder.record_decision_root(27, 2, 20, 20);
        }
        const GameMetrics m = recorder.compute();
        check_int(m.decision_roots_evaluated, 2, "fragile healthy roots");
        check_int(m.decision_perturbations_evaluated, 6, "fragile healthy perturbations");
        check_int(m.fragile_decision_roots, 0, "fragile healthy fragile roots");
        check_int(m.decision_flips, 0, "fragile healthy flips");
        check_opt_double(m.fragile_decision_root_rate, 0.0, 1e-9,
                         "fragile healthy root rate");
        check_opt_double(m.decision_flip_rate, 0.0, 1e-9, "fragile healthy flip rate");
    }
    {
        TurnEventRecorder recorder(make_meta("fragile-faulty", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 50));
        recorder.record_decision_root(27, 1, 10, 10);
        recorder.record_decision_root(27, 1, 10, 11);
        recorder.record_decision_root(27, 1, 10, 10);
        recorder.record_decision_root(27, 2, 20, 20);
        recorder.record_decision_root(27, 2, 20, 20);
        recorder.record_decision_root(27, 2, 20, 20);
        recorder.record_decision_root(40, 3, 30, 30);
        recorder.record_decision_root(40, 3, 30, 31);
        const GameMetrics m = recorder.compute();
        check_int(m.decision_roots_evaluated, 3, "fragile faulty roots");
        check_int(m.decision_perturbations_evaluated, 8, "fragile faulty perturbations");
        check_int(m.fragile_decision_roots, 2, "fragile faulty fragile roots");
        check_int(m.decision_flips, 2, "fragile faulty flips");
        check_opt_double(m.fragile_decision_root_rate, 2.0 / 3.0, 1e-9,
                         "fragile faulty root rate");
        check_opt_double(m.decision_flip_rate, 0.25, 1e-9, "fragile faulty flip rate");
    }
}

void test_early_catastrophe_and_paired_survival() {
    {
        TurnEventRecorder recorder(make_meta("death-T87", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 250));
        recorder.record_purchase_accepted(84, 1, UnitKind::Knight, 3);
        recorder.record_death(87);
        const GameMetrics m = recorder.compute();
        check_opt_int(m.queen_death_turn, 87, "T87 death turn recorded");
        check_int(m.early_catastrophe, 1, "T87 flagged as early catastrophe");
        check_int(m.survived_t100, 0, "T87 did not survive T100");
        check_int(m.actual_terminal_turn, 87, "T87 actual terminal turn");
        check_int(m.configured_horizon, 250, "T87 configured horizon");
        check_int(m.late_exposed_turns, 0, "T87 late exposed turns");
        check_null_double(m.late_purchases_per_exposed_turn,
                          "T87 late purchases per exposed fail-closed");
    }
    {
        TurnEventRecorder recorder(make_meta("death-T120", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 250));
        recorder.record_death(120);
        const GameMetrics m = recorder.compute();
        check_opt_int(m.queen_death_turn, 120, "T120 death turn");
        check_int(m.early_catastrophe, 0, "T120 is not an early catastrophe");
        check_int(m.survived_t100, 1, "T120 survived T100");
        check_int(m.actual_terminal_turn, 120, "T120 actual terminal turn");
    }
    {
        TurnEventRecorder recorder(make_meta("survivor", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 250));
        const GameMetrics m = recorder.compute();
        check_null_int(m.queen_death_turn, "survivor has no death turn");
        check_int(m.early_catastrophe, 0, "survivor no early catastrophe");
        check_int(m.survived_t100, 1, "survivor survived T100");
        check_int(m.actual_terminal_turn, 250, "survivor actual terminal turn");
        check_int(m.late_exposed_turns, 70, "survivor late exposed turns");
    }
    std::vector<PairOutcomeInput> pairs;
    PairOutcomeInput healthy_pair;
    healthy_pair.pair_id = "p1";
    healthy_pair.baseline_outcome = Outcome::Win;
    healthy_pair.candidate_outcome = Outcome::Win;
    pairs.push_back(healthy_pair);
    PairOutcomeMetrics healthy = compute_pair_outcomes(pairs);
    check_int(healthy.paired_survival_regressions, 0, "healthy paired survival regression");
    check_int(healthy.common_surviving_pairs, 1, "healthy common surviving pairs");
    check_int(healthy.baseline_exposed_pairs, 1, "healthy baseline exposed pairs");

    PairOutcomeInput regressed;
    regressed.pair_id = "p1";
    regressed.baseline_outcome = Outcome::Loss;
    regressed.candidate_outcome = Outcome::Loss;
    regressed.candidate_queen_death_turn = 87;
    regressed.candidate_actual_terminal_turn = 87;
    PairOutcomeInput both_survive;
    both_survive.pair_id = "p2";
    both_survive.baseline_outcome = Outcome::Win;
    both_survive.candidate_outcome = Outcome::Win;
    PairOutcomeInput both_early;
    both_early.pair_id = "p3";
    both_early.baseline_outcome = Outcome::Loss;
    both_early.candidate_outcome = Outcome::Loss;
    both_early.baseline_queen_death_turn = 90;
    both_early.candidate_queen_death_turn = 95;
    PairOutcomeInput base_t95;
    base_t95.pair_id = "p4";
    base_t95.baseline_outcome = Outcome::Loss;
    base_t95.candidate_outcome = Outcome::Win;
    base_t95.baseline_queen_death_turn = 95;
    PairOutcomeInput late_deaths;
    late_deaths.pair_id = "p5";
    late_deaths.baseline_outcome = Outcome::Loss;
    late_deaths.candidate_outcome = Outcome::Loss;
    late_deaths.baseline_queen_death_turn = 220;
    late_deaths.candidate_queen_death_turn = 235;
    std::vector<PairOutcomeInput> faulty_pairs = {
        regressed, both_survive, both_early, base_t95, late_deaths};
    PairOutcomeMetrics faulty = compute_pair_outcomes(faulty_pairs);
    check_int(faulty.baseline_early_catastrophes, 2, "faulty baseline early catastrophes");
    check_int(faulty.candidate_early_catastrophes, 2, "faulty candidate early catastrophes");
    check_int(faulty.paired_survival_regressions, 1, "faulty paired survival regressions");
    check_int(faulty.common_surviving_pairs, 2, "faulty common surviving pairs (p2 + p5)");
    check_int(faulty.baseline_exposed_pairs, 3, "faulty baseline exposed pairs (p1 + p2 + p5)");

    // Exact Astra Review 1b P0.2 reproducers.
    PairOutcomeInput t95_only;
    t95_only.pair_id = "t95";
    t95_only.baseline_outcome = Outcome::Loss;
    t95_only.candidate_outcome = Outcome::Win;
    t95_only.baseline_queen_death_turn = 95;
    check_int(compute_pair_outcomes({t95_only}).baseline_exposed_pairs, 0,
              "P0.2 T95 baseline death is not exposed");
    check_int(compute_pair_outcomes({late_deaths}).common_surviving_pairs, 1,
              "P0.2 T220/T235 deaths are common surviving past T181");
    PairOutcomeInput illegal_win;
    illegal_win.pair_id = "illegal";
    illegal_win.baseline_outcome = Outcome::Loss;
    illegal_win.candidate_outcome = Outcome::Win;
    illegal_win.candidate_queen_death_turn = 87;
    bool threw_illegal_win = false;
    try {
        (void)compute_pair_outcomes({illegal_win});
    } catch (const std::invalid_argument&) {
        threw_illegal_win = true;
    }
    check(threw_illegal_win, "P1.2 paired helper rejects death with win outcome");
}

void test_conversion_and_retention() {
    std::vector<PairOutcomeInput> positive = {
        {"p1", Outcome::Loss, Outcome::Win, std::nullopt, std::nullopt},
        {"p2", Outcome::Loss, Outcome::Draw, std::nullopt, std::nullopt},
        {"p3", Outcome::Win, Outcome::Win, std::nullopt, std::nullopt},
        {"p4", Outcome::Win, Outcome::Win, std::nullopt, std::nullopt},
        {"p5", Outcome::Draw, Outcome::Win, std::nullopt, std::nullopt},
    };
    const PairOutcomeMetrics p = compute_pair_outcomes(positive);
    check_int(p.baseline_losses, 2, "conversion positive baseline losses");
    check_int(p.converted, 2, "conversion positive converted");
    check_opt_double(p.conversion_rate, 1.0, 1e-9, "conversion positive rate");
    check_int(p.baseline_wins, 2, "retention positive baseline wins");
    check_int(p.retained_wins, 2, "retention positive retained wins");
    check_opt_double(p.retention_rate, 1.0, 1e-9, "retention positive rate");
    check_int(p.baseline_draws, 1, "conversion positive baseline draws");

    std::vector<PairOutcomeInput> negative = {
        {"p1", Outcome::Loss, Outcome::Loss, std::nullopt, std::nullopt},
        {"p2", Outcome::Loss, Outcome::Loss, std::nullopt, std::nullopt},
        {"p3", Outcome::Win, Outcome::Loss, std::nullopt, std::nullopt},
        {"p4", Outcome::Win, Outcome::Draw, std::nullopt, std::nullopt},
    };
    const PairOutcomeMetrics n = compute_pair_outcomes(negative);
    check_int(n.baseline_losses, 2, "conversion negative baseline losses");
    check_int(n.converted, 0, "conversion negative converted");
    check_opt_double(n.conversion_rate, 0.0, 1e-9, "conversion negative rate");
    check_int(n.baseline_wins, 2, "retention negative baseline wins");
    check_int(n.retained_wins, 0, "retention negative retained wins");
    check_opt_double(n.retention_rate, 0.0, 1e-9, "retention negative rate");

    std::vector<PairOutcomeInput> zero_denominator = {
        {"p1", Outcome::Draw, Outcome::Draw, std::nullopt, std::nullopt},
        {"p2", Outcome::Draw, Outcome::Win, std::nullopt, std::nullopt},
    };
    const PairOutcomeMetrics z = compute_pair_outcomes(zero_denominator);
    check_null_double(z.conversion_rate, "conversion zero denominator fail-closed");
    check_null_double(z.retention_rate, "retention zero denominator fail-closed");
}

void test_late_exposure_terminal_turns_and_pressure_filter() {
    {
        GameMeta meta = make_meta("win-T87-alive", "pair-1", "boss", Side::Candidate,
                                  Outcome::Win, 250);
        TurnEventRecorder recorder(meta);
        recorder.set_terminal_turn(87);
        const GameMetrics m = recorder.compute();
        check_int(m.configured_horizon, 250, "T87 win configured horizon");
        check_int(m.actual_terminal_turn, 87, "T87 win actual terminal turn");
        check_null_int(m.queen_death_turn, "T87 win own queen alive");
        check_int(m.late_exposed_turns, 0, "T87 win has zero late exposed turns");
        check_null_double(m.late_purchases_per_exposed_turn,
                          "T87 win late purchases per exposed fail-closed");
    }
    {
        GameMeta meta = make_meta("death-T95", "pair-1", "boss", Side::Candidate,
                                  Outcome::Loss, 250);
        TurnEventRecorder recorder(meta);
        recorder.record_death(95);
        const GameMetrics m = recorder.compute();
        check_int(m.actual_terminal_turn, 95, "T95 death actual terminal turn");
        check_opt_int(m.queen_death_turn, 95, "T95 own queen death turn");
        check_int(m.late_exposed_turns, 0, "T95 death zero late exposed turns");
    }
    {
        GameMeta meta = make_meta("death-T200-terminal-250", "pair-1", "boss",
                                  Side::Candidate, Outcome::Loss, 250);
        meta.actual_terminal_turn = 250;
        TurnEventRecorder recorder(meta);
        recorder.record_death(200);
        const GameMetrics m = recorder.compute();
        check_int(m.actual_terminal_turn, 200, "own death caps actual terminal turn");
        check_int(m.late_exposed_turns, 20, "T200 death exposes T181..T200");
    }
    {
        GameMeta meta = make_meta("giant-archer-no-knight-pressure", "pair-1", "boss",
                                  Side::Candidate, Outcome::Loss, 250);
        TurnEventRecorder recorder(meta);
        recorder.record_purchase_accepted(10, 1, UnitKind::Giant, 4);
        recorder.record_batch_spawned(19, 200, 1, UnitKind::Giant, 1);
        recorder.record_batch_engagement(25, 200, DamageTarget::Tower);
        recorder.record_batch_ended(100, 200);
        recorder.record_purchase_accepted(12, 2, UnitKind::Archer, 5);
        recorder.record_batch_spawned(20, 201, 2, UnitKind::Archer, 2);
        recorder.record_batch_engagement(30, 201, DamageTarget::Queen);
        recorder.record_batch_ended(90, 201);
        const GameMetrics m = recorder.compute();
        check_int(m.giant_purchases_accepted, 1, "Giant reproducer purchase counted");
        check_int(m.giant_batches_spawned, 1, "Giant reproducer spawn counted");
        check_int(m.knight_batches_spawned, 0, "Giant/Archer reproducer has zero Knights");
        check_int(m.pressure_active_turns, 0,
                  "Giant/Archer engagements are not Knight pressure");
        check_int(m.pressure_gap_turns, 250,
                  "Giant/Archer zero Knight pressure gap equals horizon");
    }
}

void test_strict_validation_and_alignment() {
    check(static_cast<int>(UnitKind::Knight) == 0, "UnitKind::Knight aligned to 0");
    check(static_cast<int>(UnitKind::Archer) == 1, "UnitKind::Archer aligned to 1");
    check(static_cast<int>(UnitKind::Giant) == 2, "UnitKind::Giant aligned to 2");
    check(static_cast<int>(Role::BarracksArcher) == 3,
          "Role::BarracksArcher aligned to BuildKind");
    check(std::string(role_name(Role::BarracksArcher)) == "barracks_archer",
          "Role::BarracksArcher has a distinct name");

    {
        TurnEventRecorder recorder(make_meta("orphan-spawn", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 250));
        check_throws_invalid(
            [&] {
                recorder.record_batch_spawned(20, 1, 99, UnitKind::Knight, 4);
            },
            "orphan spawn with unknown purchase_id");
    }
    {
        TurnEventRecorder recorder(make_meta("duplicate-batch", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 250));
        recorder.record_purchase_accepted(5, 1, UnitKind::Knight, 3);
        recorder.record_batch_spawned(10, 7, 1, UnitKind::Knight, 4);
        check_throws_invalid(
            [&] {
                recorder.record_batch_spawned(12, 7, 1, UnitKind::Knight, 4);
            },
            "duplicate batch_id rejected");
    }
    {
        TurnEventRecorder recorder(make_meta("unknown-batch", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 250));
        check_throws_invalid(
            [&] {
                recorder.record_batch_engagement(10, 42, DamageTarget::Queen);
            },
            "engagement with unknown batch_id rejected");
        check_throws_invalid(
            [&] {
                recorder.record_damage(10, 42, UnitKind::Knight, DamageTarget::Queen, 3);
            },
            "damage with unknown batch_id rejected");
        check_throws_invalid(
            [&] {
                recorder.record_batch_ended(10, 42);
            },
            "batch end with unknown batch_id rejected");
    }
    {
        TurnEventRecorder recorder(make_meta("range-check", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 250));
        check_throws_invalid(
            [&] { recorder.record_purchase_accepted(0, 1, UnitKind::Knight, 3); },
            "zero turn rejected");
        check_throws_invalid(
            [&] { recorder.record_purchase_accepted(-5, 2, UnitKind::Knight, 3); },
            "negative turn rejected");
        check_throws_invalid(
            [&] { recorder.record_purchase_accepted(251, 3, UnitKind::Knight, 3); },
            "turn beyond configured_horizon rejected");
        check_throws_invalid(
            [&] { recorder.set_terminal_turn(251); },
            "terminal turn beyond configured_horizon rejected");
    }
    {
        GameMeta meta = make_meta("terminal-over-horizon", "pair-1", "boss",
                                  Side::Candidate, Outcome::Loss, 250);
        meta.actual_terminal_turn = 251;
        TurnEventRecorder recorder(meta);
        check_throws_invalid([&] { recorder.compute(); },
                             "actual_terminal_turn > configured_horizon rejected");
    }
    {
        TurnEventRecorder recorder(make_meta("conflicting-nominal", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 250));
        recorder.record_decision_root(27, 1, 10, 10);
        check_throws_invalid(
            [&] { recorder.record_decision_root(27, 1, 11, 11); },
            "conflicting nominal_action for same root turn rejected");
    }
    {
        TurnEventRecorder recorder(make_meta("death-and-win", "pair-1", "boss",
                                             Side::Candidate, Outcome::Win, 250));
        recorder.record_death(87);
        check_throws_invalid([&] { recorder.compute(); },
                             "own queen death with win outcome rejected");
    }
    {
        TurnEventRecorder recorder(make_meta("spawn-before-purchase", "pair-1", "boss",
                                             Side::Candidate, Outcome::Loss, 250));
        recorder.record_purchase_accepted(20, 1, UnitKind::Knight, 3);
        check_throws_invalid(
            [&] {
                recorder.record_batch_spawned(19, 5, 1, UnitKind::Knight, 4);
            },
            "spawn before accepted purchase rejected");
    }
}

void test_serialization_and_determinism() {
    auto build = [](const std::string& id) {
        TurnEventRecorder recorder(make_meta(id, "pair-9", "fortress", Side::Candidate,
                                             Outcome::Win, 250));
        recorder.record_order_request(10, OrderKind::Build, Role::Mine, UnitKind::Knight, 1);
        recorder.record_project_start(10, 1, Role::Mine, 1);
        recorder.record_project_travel(11, 1);
        recorder.record_project_complete(12, 1);
        recorder.record_purchase_accepted(12, 1, UnitKind::Knight, 3);
        recorder.record_batch_spawned(16, 10, 1, UnitKind::Knight, 4);
        recorder.record_batch_engagement(19, 10, DamageTarget::Queen);
        recorder.record_damage(20, 10, UnitKind::Knight, DamageTarget::Queen, 5);
        recorder.record_batch_ended(23, 10);
        for (int turn = 1; turn <= 30; ++turn) {
            recorder.record_income(turn, 4, 1);
            recorder.record_defense(turn, true);
        }
        recorder.record_mine_loss(15, 1);
        recorder.record_pursuit(20, true, true);
        recorder.record_decision_root(27, 1, 10, 10);
        recorder.record_decision_root(27, 1, 10, 10);
        return recorder.compute();
    };
    const GameMetrics first = build("serialization-game");
    const GameMetrics second = build("serialization-game");
    const std::string json_a = to_jsonl(first);
    const std::string json_b = to_jsonl(second);
    check(json_a == json_b, "deterministic JSONL repeat output");
    check(to_csv_row(first) == to_csv_row(second), "deterministic CSV repeat output");
    check(first.project_abandonment_rate.has_value() &&
              first.project_abandonment_rate.value() == 0.0,
          "serialization sample has exact rate");

    check(!json_a.empty() && json_a.front() == '{' && json_a.back() == '}',
          "JSONL object is delimited");
    check(json_a.find("\"schema_version\":2") != std::string::npos,
          "JSONL emits schema_version");
    check(json_a.find("\"configured_horizon\":250") != std::string::npos,
          "JSONL emits configured_horizon");
    check(json_a.find("\"actual_terminal_turn\":250") != std::string::npos,
          "JSONL emits actual_terminal_turn");
    check(json_a.find("null") != std::string::npos,
          "JSONL uses null for absent optional values");
    check(json_a.find("nan") == std::string::npos &&
              json_a.find("NaN") == std::string::npos &&
              json_a.find("inf") == std::string::npos &&
              json_a.find("Inf") == std::string::npos,
          "JSONL contains no NaN/Inf");

    const std::string header = csv_header();
    const std::string row = to_csv_row(first);
    const auto count_char = [](const std::string& text, char ch) {
        return static_cast<int>(std::count(text.begin(), text.end(), ch));
    };
    check_int(count_char(row, ',') + 1, count_char(header, ',') + 1,
              "CSV row and header have equal columns");
    check_int(count_char(json_a, ':'), count_char(header, ',') + 1,
              "JSONL fields match CSV columns");

    // Escaping helper sanity check via a quote/comma-bearing string in metadata.
    GameMetrics escaped = first;
    escaped.game_id = "game,\"quoted\"\\path";
    const std::string escaped_json = to_jsonl(escaped);
    check(escaped_json.find("\"game_id\":\"game,\\\"quoted\\\"\\\\path\"") !=
              std::string::npos,
          "JSON escapes quotes and backslashes");
    const std::string escaped_csv = to_csv_row(escaped);
    check(escaped_csv.find("\"game,\"\"quoted\"\"\\path\"") != std::string::npos,
          "CSV quotes and doubles embedded quotes");

    const std::vector<GameMetrics> bundle = {first, second};
    check(metrics_jsonl_bundle(bundle) == json_a + "\n" + json_b + "\n",
          "JSONL bundle concatenation");
}

void test_review_1b_causal_regressions() {
    auto expect_throws = [](auto fn, const char* label) {
        bool threw = false;
        try {
            fn();
        } catch (const std::invalid_argument&) {
            threw = true;
        }
        check(threw, label);
    };

    // One purchase cannot spawn two distinct batches.
    expect_throws(
        [] {
            GameMeta meta;
            meta.game_id = "dup-spawn";
            TurnEventRecorder rec(meta);
            rec.record_purchase_accepted(10, 1, UnitKind::Knight, 0);
            rec.record_batch_spawned(14, 1, 1, UnitKind::Knight, 4);
            rec.record_batch_spawned(15, 2, 1, UnitKind::Knight, 4);
        },
        "P1.2 duplicate spawn for same purchase_id rejected");

    // Engagement/damage after batch end rejected.
    expect_throws(
        [] {
            GameMeta meta;
            meta.game_id = "post-end-engage";
            TurnEventRecorder rec(meta);
            rec.record_purchase_accepted(10, 1, UnitKind::Knight, 0);
            rec.record_batch_spawned(14, 1, 1, UnitKind::Knight, 4);
            rec.record_batch_ended(20, 1);
            rec.record_batch_engagement(190, 1, DamageTarget::Queen);
        },
        "P1.2 post-end engagement rejected");
    expect_throws(
        [] {
            GameMeta meta;
            meta.game_id = "post-end-damage";
            TurnEventRecorder rec(meta);
            rec.record_purchase_accepted(10, 1, UnitKind::Knight, 0);
            rec.record_batch_spawned(14, 1, 1, UnitKind::Knight, 4);
            rec.record_batch_ended(20, 1);
            rec.record_damage(190, 1, UnitKind::Knight, DamageTarget::Queen, 1);
        },
        "P1.2 post-end damage rejected");
    expect_throws(
        [] {
            GameMeta meta;
            meta.game_id = "late-end-after-engage";
            TurnEventRecorder rec(meta);
            rec.record_purchase_accepted(10, 1, UnitKind::Knight, 0);
            rec.record_batch_spawned(14, 1, 1, UnitKind::Knight, 4);
            rec.record_damage(190, 1, UnitKind::Knight, DamageTarget::Queen, 1);
            rec.record_batch_ended(20, 1);
            (void)rec.compute();
        },
        "P1.2 out-of-order post-end damage caught in compute");

    // Death turn after actual_terminal_turn rejected.
    expect_throws(
        [] {
            GameMeta meta;
            meta.game_id = "death-after-term";
            meta.outcome = Outcome::Loss;
            meta.configured_horizon = 250;
            TurnEventRecorder rec(meta);
            rec.record_terminal_turn(87);
            rec.record_death(195);
            (void)rec.compute();
        },
        "P1.2 death after actual_terminal_turn rejected");
}

} // namespace

int main() {
    test_giant_loop_project_metrics();
    test_healthy_and_mixed_projects();
    test_stage_separation();
    test_useful_knight_batch_positive_and_negative();
    test_late_metrics_positive_and_t249_t250();
    test_pressure_gap_positive_and_negative();
    test_raid_recovery_and_protected_income();
    test_connected_defense();
    test_unprotected_retreat();
    test_fragile_decision_hook();
    test_early_catastrophe_and_paired_survival();
    test_conversion_and_retention();
    test_late_exposure_terminal_turns_and_pressure_filter();
    test_strict_validation_and_alignment();
    test_review_1b_causal_regressions();
    test_serialization_and_determinism();

    if (g_failures != 0) {
        std::cout << "TESTS FAILED: " << g_failures << " failures, " << g_checks
                  << " checks\n";
        return 1;
    }
    std::cout << "ALL TESTS PASSED: " << g_checks << " checks\n";
    return 0;
}
