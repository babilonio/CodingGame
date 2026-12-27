# CR-011 Wave 0 · DS-0C Structural Turn-Event Metrics

Header-only C++17 turn-event recorder (`event_metrics.hpp`) and strict Python
aggregator (`aggregate_metrics.py`) for the 13 structural metrics in
`products/code_royale/experiments/cr011/PLAN.md` §3.5. The implementation is
100% offline and standard-library only.

**Hypothesis:** separating requested orders, legal accepted purchases, completed
builds, spawned batches, arrivals/engagements and actual damage lets synthetic
and arena traces expose project thrashing, late unproductive production,
economic exposure, disconnected defense, fragile decisions and early
catastrophes without conflating issued commands with completed actions.

**Configuration ledger (cap 2, used 1):** C1 = schema version 1 with
`kLateStartTurn = 181`, `kEarlyCatastropheTurn = 100`,
`kProjectCooldownTurns = 12`. No behavior-changing alternatives were tuned.

## Files

| File | Purpose |
|---|---|
| `event_metrics.hpp` | `namespace cr011::metrics`: event structs, `TurnEventRecorder`, `GameMetrics`, paired conversion/retention, exact JSONL/CSV serialization |
| `aggregate_metrics.py` | Strict JSONL validator, fail-closed pooled/paired/family/cohort aggregator |
| `metrics_test.cpp` | 186-check C++ unit test suite with synthetic positive/negative traces |
| `test_metrics.py` | Python unit tests for validation, rejection, zero denominators, cohort separation and determinism |
| `README.md` | This schema and metric reference |

## Event stages and recorder API

`TurnEventRecorder` stores stages in separate vectors; `compute()` derives
metrics only from the appropriate stage. A requested order never becomes a
purchase, build, spawn, engagement or damage event by itself.

| Stage | Recorder method | What it means |
|---|---|---|
| Requested order | `record_order_request(turn, kind, role, unit, site)` | Any issued `Build`/`Train`/`Move`/`Wait` command |
| Legal accepted purchase | `record_purchase_accepted(turn, purchase_id, unit, barracks_site)` | Referee-accepted `TRAIN` purchase (80/140 gold) |
| Completed build | `record_build_completed(turn, site, role)` | Successful structure construction/upgrade |
| Spawned batch | `record_batch_spawned(turn, batch_id, purchase_id, unit, count)` | Completed training batch |
| Arrival / engagement | `record_batch_engagement(turn, batch_id, target)` | First/any batch contact with an enemy target |
| Batch end | `record_batch_ended(turn, batch_id)` | Batch death/removal; required to bound usefulness and pressure |
| Actual damage | `record_damage(turn, batch_id, unit, target, amount)` | Damage actually applied (non-negative) |
| Project lifecycle | `record_project_start/travel/complete/abandon(...)` | Travel turns attach to a `project_id`; only abandoned projects make their travel wasted |
| Income / mine loss | `record_income(turn, protected, exposed)`, `record_mine_loss(turn, site)` | Per-turn protected vs threatened-exposed income |
| Defense / retreat | `record_defense(turn, connected_overlap)`, `record_pursuit(turn, retreating, useful_tower_cover)` | Connected reachable tower overlap and pursuit cover |
| Decision hook | `record_decision_root(turn, root_id, nominal_action, perturbed_action)` | One perturbation evaluation for a tactical root |
| Queen death | `record_death(turn)` (or `GameMeta::queen_death_turn`) | Earliest recorded death wins |

`GameMeta` carries `game_id`, `pair_id`, `family`, `profile`, `side`
(`baseline`/`candidate`), `outcome` (`win`/`loss`/`draw`), `seat`, `horizon`
(default 250) and optional `queen_death_turn`.

## Structural metric definitions

| # | Metric | Primary fields | Rule / fault signal |
|---:|---|---|---|
| 1 | Project abandonment | `projects_started`, `projects_completed`, `projects_abandoned`, `projects_open`, `project_abandonment_rate` | Abandoned = started project closed by `Abandon` before `Complete`; rate = abandoned/started (`null` if none started) |
| 2 | Wasted project travel | `project_travel_turns_total`, `wasted_project_travel_turns`, `wasted_project_travel_share` | Travel turns attached to projects that end abandoned; share = wasted/total travel (`null` if no travel) |
| 3 | Repeated failed project | `repeated_failed_projects` | A project start on the same `(role, site)` at `start - previous_abandon <= 12` turns after a previous abandoned project |
| 4 | Useful Knight batch | `knight_batches_spawned`, `knight_batches_useful`, `useful_knight_batch_rate` | Spawned Knight batch that engages at/after spawn and no later than its batch end, death or horizon; rate = useful/spawned |
| 5 | Pressure gap | `pressure_gap_turns`, `pressure_active_turns` | Longest consecutive run in turns `1..end_turn` with no approaching (spawned) or engaged useful Knight batch |
| 6 | Raid recovery | `mine_loss_count`, `raid_recoveries_completed`, `raid_recoveries_pending`, `raid_recovery_turns_total`, `raid_recovery_turns_max`, `raid_recovery_turns_mean` | Turns from a mine loss until protected income first returns to its pre-loss value; unresolved loss stays pending and max/mean stay `null` |
| 7 | Protected income | `income_turns_observed`, `protected_income_total`, `exposed_income_total`, `total_income_total`, `protected_income_share` | Sum of income from mines not forecast/threatened to be demolished shortly vs threatened; share = protected/(protected+exposed) |
| 8 | Connected defense | `defense_turns_observed`, `connected_defense_turns`, `connected_defense_share` | Observed turns with a reachable overlapping tower region; share = connected/observed |
| 9 | Unprotected retreat | `pursuit_turns`, `unprotected_retreat_turns`, `unprotected_retreat_share` | Retreating pursuit turns outside useful friendly tower cover; share = unprotected/pursuit |
| 10 | Fragile decision hook | `decision_roots_evaluated`, `decision_perturbations_evaluated`, `fragile_decision_roots`, `decision_flips`, `fragile_decision_root_rate`, `decision_flip_rate` | Root `(turn, root_id)` is fragile if any perturbation changes its preferred action; flips = perturbed != nominal evaluations |
| 11 | Early catastrophe | `queen_death_turn`, `early_catastrophe`, `survived_t100`; paired `paired_survival_regressions` | Death at T<=100 flagged; paired regression = baseline survived T100 while candidate died by T100 |
| 12 | Late T181+ production & engagement | `late_exposed_turns`, `late_purchases_accepted`, `late_purchases_per_exposed_turn`, `late_knight_batches_spawned`, `late_knight_batches_useful`, `late_useful_knight_batch_rate`, `late_knight_contact_damage`, `late_unproductive_purchases` | Window T181..`end_turn` inclusive; unproductive = accepted late purchase with no linked useful batch (e.g. T249/T250). Aggregated separately for `all_baseline_exposed` and `common_surviving` cohorts |
| 13 | Conversion & retention | `PairOutcomeMetrics::conversion_rate`, `retention_rate` (`aggregate_metrics.py` outcomes) | Conversion = baseline loss becoming draw or win; retention = baseline win remaining win; `null` when the baseline loss/win denominator is zero |

## Serialized schema (version 1)

One JSON object per game (JSONL) or one CSV row; field order is identical in
`to_jsonl()`, `csv_header()` and `to_csv_row()`. Rates are serialized as fixed
6-decimal finite numbers, optional absent values as JSON `null` (empty CSV
cell), counts as integers. Serialization throws rather than emitting NaN/Inf.

Field groups (73 total, exact names):

- **Metadata (13):** `schema_version`, `game_id`, `pair_id`, `family`, `profile`,
  `side`, `seat`, `outcome`, `horizon`, `queen_death_turn`, `end_turn`,
  `early_catastrophe`, `survived_t100`.
- **Stage separation (15):** `order_requests_total`, `build_orders_requested`,
  `train_orders_requested`, `giant_build_orders_requested`,
  `purchases_accepted_total`, `knight_purchases_accepted`,
  `giant_purchases_accepted`, `builds_completed_total`, `giant_builds_completed`,
  `batches_spawned_total`, `knight_batches_spawned`, `giant_batches_spawned`,
  `engagements_total`, `actual_damage_total`, `knight_contact_damage_total`.
- **Metrics 1-10 (36):** `projects_started`, `projects_completed`,
  `projects_abandoned`, `projects_open`, `project_abandonment_rate`,
  `project_travel_turns_total`, `wasted_project_travel_turns`,
  `wasted_project_travel_share`, `repeated_failed_projects`,
  `knight_batches_useful`, `useful_knight_batch_rate`, `pressure_gap_turns`,
  `pressure_active_turns`, `mine_loss_count`, `raid_recoveries_completed`,
  `raid_recoveries_pending`, `raid_recovery_turns_total`,
  `raid_recovery_turns_max`, `raid_recovery_turns_mean`,
  `income_turns_observed`, `protected_income_total`, `exposed_income_total`,
  `total_income_total`, `protected_income_share`, `defense_turns_observed`,
  `connected_defense_turns`, `connected_defense_share`, `pursuit_turns`,
  `unprotected_retreat_turns`, `unprotected_retreat_share`,
  `decision_roots_evaluated`, `decision_perturbations_evaluated`,
  `fragile_decision_roots`, `decision_flips`, `fragile_decision_root_rate`,
  `decision_flip_rate`.
- **Metric 12 (9):** `late_start_turn`, `late_exposed_turns`,
  `late_purchases_accepted`, `late_purchases_per_exposed_turn`,
  `late_knight_batches_spawned`, `late_knight_batches_useful`,
  `late_useful_knight_batch_rate`, `late_knight_contact_damage`,
  `late_unproductive_purchases`.

## Python aggregator contract

`aggregate_metrics.py` accepts JSONL (or `-` for stdin), outputs deterministic
JSON (`sort_keys=True`, `allow_nan=False`, 2-space indent). It is fail-closed:

- Rejects missing/unknown fields, wrong types (including bool as int),
  non-finite numbers, duplicate JSON keys, NaN/Infinity tokens, blank/invalid
  lines, wrong `schema_version`, inconsistent derived fields/rates,
  incomplete pairs (missing baseline/candidate), duplicate pair sides and
  baseline/candidate family/profile/horizon mismatches.
- Recomputes every pooled/cohort ratio from summed integer numerators and
  denominators. If a denominator is zero, the ratio is `null` and its name is
  listed in `undefined_rates`; no `0` is fabricated and no division occurs.
- Requires complete pairs; groups results by `family` and overall.
- Reports paired deltas: `counts_total` (sum of candidate-baseline),
  `counts_mean_per_pair`, `rates` (candidate rate - baseline rate, `null` if
  either side undefined) and `undefined_rates`.
- Computes paired `outcomes`: conversion, retention, baseline/candidate
  outcomes, early-catastrophe counts and `paired_survival_regressions`
  (baseline survived T100 and candidate died by T100).
- Reports late metrics under `late.all_baseline_exposed` (all complete pairs)
  and `late.common_surviving` (both games have `queen_death_turn = null`, i.e.
  both survived the full horizon), each with baseline/candidate aggregates and
  paired deltas. `late_unproductive_purchase_rate` is aggregate-only.

## Verification commands (from repository root)

```sh
mkdir -p build/cr011/w0/metrics
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr011/w0/metrics/metrics_test.cpp \
  -o build/cr011/w0/metrics/metrics_test
build/cr011/w0/metrics/metrics_test

g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror \
  -fsanitize=address,undefined -fno-sanitize-recover=all \
  products/code_royale/experiments/cr011/w0/metrics/metrics_test.cpp \
  -o build/cr011/w0/metrics/metrics_test_asan
build/cr011/w0/metrics/metrics_test_asan

(cd products/code_royale/experiments/cr011/w0/metrics && \
  python3 -m unittest -v test_metrics.py)

# Deterministic repeat run
build/cr011/w0/metrics/metrics_test > build/cr011/w0/metrics/repeat_a.txt
build/cr011/w0/metrics/metrics_test > build/cr011/w0/metrics/repeat_b.txt
cmp build/cr011/w0/metrics/repeat_a.txt build/cr011/w0/metrics/repeat_b.txt
```

Synthetic C++ coverage includes the 33-turn aborted Giant loop (8 episodes,
zero Giant purchases/builds), T249/T250 unproductive purchases, mine-loss
recovery (8 turns) vs pending/exposed income, T87 early catastrophe and paired
survival regression, connected vs disconnected defense, unprotected retreat,
fragile decision flips, pressure gaps, conversion/retention and zero
denominator fail-closed cases, with positive and negative tests for all 13
structural metrics.
