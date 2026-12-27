# CR-011 Wave 1b · Economic Double-Punch & Synchronized Producer Opponents

Offline implementation of two independent Wave 1b opponent engines in
`cr011::opponents::economic`. Both engines implement `cr011::IOpponent` through
`Decision play(const cr011::PublicView&)` and remember only public
observation history. No frozen control source, candidate strategy, Wave 0
panel or sibling Wave 1 opponent decision code is imported into opponent
logic. Frozen controls are constructed only with
`cr011::make_control(ControlId::...)` and `controls.cpp` is linked once per
test/bench binary.

All evaluation uses only `products/code_royale/experiments/cr011/w0/contracts/calibration.seeds`
(96 layouts × 2 seats). No `dev.seeds`, `cr010/holdout.seeds`, network or
CodinGame API calls were used.

## Deliverables

| File | Purpose |
|---|---|
| [`economic_opponents.hpp`](economic_opponents.hpp) | Header-only, multi-TU-safe `EconomicDoublePunch` and `SynchronizedProducer` engines with public-observation tactical rollouts and shared deterministic navigation. |
| [`bench_economic.cpp`](bench_economic.cpp) | Offline game harness: separate `TurnEventRecorder` per seat, `TurnTelemetry` translation, requested vs accepted/build/spawn/engagement/damage separation, per-side warnings/faults, behavioral fields, JSONL output. |
| [`run_bench.py`](run_bench.py) | Compiles the bench strictly, runs both engines against CR005/CR007/CR008/CR010 on Gold and Converged (96×2 games per cell), runs a 16-layout×2-seat sanity sample on DriftA/DriftB, and writes the sanitized aggregate report. |
| [`test_economic.cpp`](test_economic.cpp) | Hidden-state mutation, deterministic repeat-run, protocol round-trip, 192-game-per-engine legality/behavior tests, and synthetic mine-raid / barracks-loss recovery tests. |
| [`multi_tu_economic_a.cpp`](multi_tu_economic_a.cpp), [`multi_tu_economic_b.cpp`](multi_tu_economic_b.cpp) | Two-translation-unit linkage test with `controls.cpp`. |
| [`calibration_report.json`](calibration_report.json) | Sanitized aggregate H2H, behavioral distribution and stage-separated metrics on `calibration.seeds` only. |

## Wave 1b engine architecture

- **`EconomicDoublePunch`**: projects two opening mine sites, upgrades mines
  in place toward caps to reach income 8–12, builds three connected towers
  near home (DP repair floor 600 HP), and preserves an early forward
  double-punch Knight barracks. When the nearest enemy Knight is within 420
  units (or under enemy tower fire), it runs a 5-turn **orbital
  tangent-chain tactical rollout** around every own tower, the cluster
  centroid and home anchor: candidate chains orbit tangentially, flee the
  nearest Knight and its flanks, seek a tower/centroid and repair on contact,
  or continue the current build project with post-build escape. The rollout
  simulates Knight pursuit with site collisions, public enemy-barracks timer
  reinforcements, friendly tower DPS/targeting/decay and enemy tower fire,
  and chooses the highest-scoring legal chain. Queen-action legality is
  validated against `view.touched` before emission.
- **`SynchronizedProducer`**: shares the public site planner but follows a
  distinct **receding waypoint-corridor** defense: cyclic corridor routes
  through the tower cluster and pairwise midpoint cover, centroid and
  per-tower corridor rings, tangent-corridor chains through overlapping
  cover, receding safe-waypoint selection, and emergency site-defense
  (repair/tower build on touch). It trains single-barracks pressure while
  K2 is not yet standing, then reserves 160 gold for legal synchronized
  two-barracks 8-Knight bursts (`TRAIN b1 b2`, max two sites), scales income
  to 8–12, and keeps 2–3 connected towers durable (SP repair floor 550 HP).
  On a passive enemy with no military structures it prioritizes K2 so the
  synthetic barracks-rebuild contract is exercised before terminal state.

Both engines validate every `TRAIN` request against public state (owned
Knight barracks, `timer == 0`, distinct sites, cost ≤ gold), and every
`BUILD` request requires `view.touched == target` with legal
ownership/state. `test_economic.cpp` independently validates every emitted
command before stepping the simulator.

## Behavioral distribution vs PLAN targets

Full-profile behavior below aggregates each engine over all four controls on
`Gold` (768 games = 96 layouts × 2 seats × 4 controls). `Converged` is very
similar; see `calibration_report.json` for both profiles.

| Signal | PLAN / archetype expectation | `EconomicDoublePunch` | `SynchronizedProducer` |
|---|---:|---:|---:|
| Mines at first Train | 2–3 | 2: 696, 3: 40 (736 games) | 2: 664, 3: 11 (675 games) |
| Income at first Train | 4–6 | 4: 736 (736 games) | 4: 675 (675 games) |
| First mine request median | early economic setup | T2 (p10 T1, p90 T4) | T2 (p10 T1, p90 T7) |
| First K1 complete median | T10–16 / T10–20 | **T13** (n=736, p10 T11, p90 T17) | **T13** (n=681, p10 T11, p90 T17) |
| K1 forward of opening mines | forward-leaning | 736/736 = 100% | 675/681 = 99.1% |
| First Train median | early pressure | T14 (n=736, p10 T13, p90 T18) | T14 (n=675, p10 T12, p90 T16) |
| First two purchases 5 turns apart | exact opening double-punch (DP ≥80%) | **736/768 = 95.8%** of games (100% of first-train games), same barracks, interval 5 | 395/768 games also show single-opening interval 5 before sync |
| Legal simultaneous 2-barracks `TRAIN` | synchronized 8-Knight bursts | 0 | **Gold 461/768 = 60.0%**, 1,046 burst turns; **Converged 476/768 = 62.0%**, 1,158 turns; max 2 sites |
| First new tower request median | early connected defense | T16 (p10 T1, p90 T20) | T16 (p10 T1, p90 T20) |
| Distinct new tower targets median | 2–3 connected towers | 3 (mean 3.12, p90 4) | 3 (mean 2.99, p90 4) |
| Explicit MOVE fraction through T20 | active repositioning | 0.691 | 0.597 |
| Tower repair / expansion requests | repairs in place 550–700 HP | 24,249 repairs / 26,999 total tower orders | 25,126 repairs / 27,667 total tower orders |
| Raid mine losses / recoveries completed | rapid recovery after raids | 2,475 losses / 1,364 recoveries (527 games) | 2,226 losses / 1,172 recoveries (504 games) |
| Engine warnings / faults | 0 / 0 | **0 / 0** | **0 / 0** |

Observed strengths and honest shortfalls:

- `EconomicDoublePunch` preserves the opening double-punch (95.8% of games,
  exact five-turn same-barracks interval), reaches `2` mines and income `4`
  at first Train in every first-train game, completes K1 at median T13, and
  builds a connected three-tower defense with rapid in-place repairs and
  mine recovery. Its H2H is strong against CR005/CR007 and moderate against
  CR010, but CR008 (late multi-barracks pressure) remains weak at 16–17%.
- `SynchronizedProducer` reaches the synchronized 2-barracks burst target
  comfortably (60.0% Gold / 62.0% Converged of all control games; 117/192 =
  60.9% vs CR005 Gold) with a maximum of two train sites and zero illegal
  orders, preserves a forward-leaning K1 in 99.1% of games, and keeps three
  connected towers with the same raid recovery loop. Its H2H vs CR005 is
  above the 30% target on both profiles and it resists CR007, but CR008
  (13–16%) and CR010 (24%) remain clear gaps.
- All H2H numbers below are on `calibration.seeds` only; no dev or holdout
  split was opened. DriftA/DriftB are 16-layout sanity samples, not selection
  targets; they show no warnings/faults and lower synchronized scores on
  some control/drift cells.

## H2H on `calibration.seeds` (frozen controls, 96 layouts × 2 seats)

`Gold` and `Converged` cells are 192 games each (engine score %, wins-draws-losses).
`DriftA`/`DriftB` are the sanity sample of the first 16 calibration layouts × 2
seats (32 games per cell).

| Engine | Profile | vs CR005 | vs CR007 | vs CR008 | vs CR010 |
|---|---|---:|---:|---:|---:|
| double_punch | Gold | **37.2%** (70-3-119) | 34.6% (65-3-124) | 16.4% (30-3-159) | 28.4% (53-3-136) |
| double_punch | Converged | **33.3%** (62-4-126) | 30.2% (55-6-131) | 16.1% (30-2-160) | 30.2% (56-4-132) |
| synchronized | Gold | **33.3%** (63-2-127) | 30.5% (55-7-130) | 13.3% (25-1-166) | 24.7% (46-3-143) |
| synchronized | Converged | **31.8%** (61-0-131) | 35.2% (64-7-121) | 15.9% (30-1-161) | 24.2% (46-1-145) |
| double_punch | DriftA sample | 34.4% (11-0-21) | 39.1% (12-1-19) | 18.8% (6-0-26) | 20.3% (6-1-25) |
| double_punch | DriftB sample | 45.3% (14-1-17) | 37.5% (12-0-20) | 21.9% (7-0-25) | 25.0% (8-0-24) |
| synchronized | DriftA sample | 25.0% (8-0-24) | 32.8% (10-1-21) | 12.5% (4-0-28) | 15.6% (5-0-27) |
| synchronized | DriftB sample | 23.4% (7-1-24) | 40.6% (13-0-19) | 12.5% (4-0-28) | 12.5% (4-0-28) |

Stage-separated aggregate metrics (`Gold`, 768 games per engine; requested
orders are recorded separately from accepted purchases, completed builds,
spawned batches, engagements and applied damage):

| Stage | double_punch | synchronized |
|---|---:|---:|
| Requested orders total (build / train) | 171,493 (37,079 / 5,316) | 167,972 (37,754 / 5,073) |
| Accepted purchases | 5,316 | 5,073 |
| Completed builds | 37,079 | 37,749 |
| Knight batches spawned / useful | 5,310 / 1,823 (34.3%) | 5,061 / 2,095 (41.4%) |
| Engagements / actual damage | 8,358 / 8,353 | 10,251 / 10,240 |
| Late T181+ purchases / spawned / useful | 815 / 869 / 227 | 643 / 682 / 273 |

## Configuration ledger (hard cap 8; all 8 used, including negatives)

Wave 1a ledger (preserved unchanged):

| # | Behavior configuration | Evidence / outcome |
|---:|---|---|
| 1 | Initial engines: free-direction potential steering, high-cap-weighted mine choice, 60px myopic kite, EDP opening income goal 6, SP K2 after tower 2. | **Negative.** Calibration smoke failed: steering limit-cycle stalled the Queen at T4–T25; first double-punch split at 7 turns; sample games died before K1 or before 5-turn repeat. |
| 2 | First waypoint navigator (offset tangent waypoint), strong back-side mine penalty, EDP opening income goal 4, 24-direction multi-step kiting. | **Negative.** 16-game smoke: DP 14/16 double-punch but all losses around T60; SP synchronized bursts rare. |
| 3 | Sampled visible-waypoint navigation; orbital tower-cover defense (cover preference, anchor orbit), proactive tower repair ~380 HP, EDP tower 2/3 before economy expansion; SP still K2 after tower 2. | **Partial.** 16-game smoke: DP some games reach T250; SP synchronized games rose to 3/16. |
| 4 | Raise hostile-aware tower cover preference to 3500, SP forward-ranking target 0.44→0.30 and K2-before-tower2 ordering. | **Positive.** 16-game smoke: SP synchronized games 11/16, total 15 burst turns. |
| 5 | Both engines orbit at tower contact radius; repair own tower while in danger up to 760 HP; fix EDP all-cap/low-income opening deadlock (income 3 maps now build towers); SP K2 gate requires first purchase + income 4 and post-K2 economy expands before tower 2/3. | **Positive.** 16-game smoke: SP synchronized games 12/16, total 28 burst turns; DP survival improved. |
| 6 | SP delays the second single K1 purchase until K2 exists / banked (28-turn fallback) to protect the synchronized 160-gold bank. | **Positive.** 16-game smoke: SP synchronized games 13/16, total 35; full calibration SP synchronized rate 84/192 vs CR005 Gold. |
| 7 | SP banks from game start (no first single purchase) and relaxes K2 gate to income 3 / 3 mines, aiming for the earliest possible 160-gold simultaneous burst. | **Negative — reverted.** Full calibration: synchronized games dropped 84→72/192, median turns 97.5→81.5, early deaths rose to 147/192 (K1/K2 travel exposed the Queen before defenses). |
| 8 | Restore the SP single-purchase/bank policy and K2 gate of #6; move tower 2/3 construction ahead of post-K2 economy expansion. | **Retained final (Wave 1a).** Full calibration: synchronized 84/192 games (217 burst turns) vs CR005 Gold, 325/768 across all four Gold controls (Gold 325/768, Converged 320/768); zero warnings/faults. DP unchanged: 181/192 double-punches vs CR005 Gold, 724/760 = 95.3% across all Gold controls. |

## Wave 1b competitive-strength revision ledger (hard cap 8; all 8 used)

| # | Wave 1b behavior configuration | Evidence / outcome |
|---:|---|---|
| 1 | Initial Wave 1b architecture rewrite: orbital tangent-chain rollout (EDP) and receding waypoint-corridor rollout (SP), public enemy-barracks timer prediction, project-continuation chains, 5-turn horizon, early connected defense plan, in-place mine upgrades toward income 8–12, opening double-punch and synchronized bursts, explicit MOVE pathfinding. | **Partial / negative.** Early calibration samples: DP ~20–27% vs CR005 Gold, SP ~7–16%; pathing dithering and project rollouts withheld builds under threat, and several seeds missed K1/first Train or leaked illegal touch builds. |
| 2 | Navigation/project hardening: A* grid routing with deterministic string pulling and tighter Queen clearance, safe direct segment checks, legal fallback on multi-touch sites, project-continuation copy-after-build flee and project bonus tuning, and synthetic/contract legality fixes. | **Positive partial.** DP/SP samples recovered first-train/K1 coverage and removed illegal orders; DP reached ~27–30%, SP still 9–16% depending on K2 sequencing. |
| 3 | Negative exploration: build all three towers before any repair, and move all economy ahead of 550 HP repairs (SP repair 380 gating). | **Negative — rejected.** All-towers-first dropped DP from ~30% to 14.3% and SP to 3.6%; economy-before-repair left towers too weak (DP 22.9%, SP 13.5%). Kept for ledger honesty; not in final tree. |
| 4 | Negative exploration: SP K2 before tower2, banking-only SP (no pressure purchase), early single-only reset, and K2 replacing tower3. | **Negative — rejected.** SP dropped to 9.1–16.9% in these variants; banking-only also failed the passive-enemy barracks rebuild contract. |
| 5 | K1 before tower1 scheduling + compact defense-plan scoring (tighter tour/max-pair weights, lower value-cost weight) + repair floor split (DP 600, SP 550) + earlier income targets (T28/T55/T85 to 8/10/12) + nearest threat trigger 420 and multi-Knight proximity scoring. | **Positive.** DP reached ~38% Gold and SP ~30–31% Gold; both converged around 30–33%; zero warnings/faults. |
| 6 | SP-specific hardening: single-barracks pressure while K2 is absent, near-home K2 site selection, tangent-corridor chains through tower/centroid/home covers, SP-only early critical tower maintenance before mine re-growth, and a passive-enemy fast K2 rebuild path (no enemy military structures) for the synthetic contract. | **Positive.** SP Gold 33.3% / Converged 31.8% vs CR005, synchronized burst games 117/192 vs CR005 Gold (461/768 all-control Gold = 60.0%); all tests and synthetic rebuild checks pass. |
| 7 | Negative exploration: extend early critical tower repair (450/290 HP) to EDP before opening completion. | **Negative — reverted for EDP.** Raised DP CR005 Gold to 41.9% (or 40.9% with 290) but reduced `firstTrainObserved` to 166/170/184 and failed the mandatory ≥180/192 behavior gate; reverted to SP-only early maintenance (DP repairs post-first-train). |
| 8 | Final lock: legal-fallback touch handling, SP-only critical maintenance, passive-enemy K2 fast path, no behavior changes after validation. | **Retained final.** Full calibration: DP Gold 37.2% / Converged 33.3% vs CR005; SP Gold 33.3% / Converged 31.8% vs CR005; DP double-punch 736/736 observed first-train games (95.8% of all games); SP synchronized 461/768 Gold games (60.0%), max 2 train sites; 0 warnings / 0 faults; all strict, ASan+UBSan, 2-TU and recovery checks pass. |

No behavior changes were made after Wave 1b revision #8; subsequent work was
verification/report/README updates only.

## Verification (exact outputs from final tree)

Commands are run from the repository root. Temporary binaries live under
`build/cr011/w1/economic/` and are not tracked.

```sh
# Strict release test (links controls.cpp exactly once)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  products/code_royale/experiments/cr011/w1/economic/test_economic.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/economic/test_economic
build/cr011/w1/economic/test_economic
```

Observed:

```text
hidden_state_mutations OK
deterministic_repeat_runs OK
protocol_round_trip OK
double_punch_behavior OK games=192 double_punch=184 opening_valid=184 k1_median=13 warnings=0 faults=0 raid_losses=623 recoveries=359
synchronized_behavior OK games=192 simultaneous_games=117 simultaneous_turns=285 k1_median=13 warnings=0 faults=0 raid_losses=578 recoveries=318
synthetic_raid_and_barracks_recovery OK
ALL CHECKS PASSED checks=335330
```

```sh
# ASan + UBSan
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror \
  -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer \
  -Iproducts/code_royale/experiments/cr011/w0 \
  products/code_royale/experiments/cr011/w1/economic/test_economic.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/economic/test_economic_asan
build/cr011/w1/economic/test_economic_asan
```

Observed: identical 7-line output above, exit 0. Repeated release runs
produced byte-identical output (`cmp` clean; ASan output also `cmp`-identical
to release).

```sh
# 2-TU linkage: two separate .o files + controls.cpp once (strict and ASan builds)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 -c \
  products/code_royale/experiments/cr011/w1/economic/multi_tu_economic_a.cpp \
  -o build/cr011/w1/economic/multi/a.o
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 -c \
  products/code_royale/experiments/cr011/w1/economic/multi_tu_economic_b.cpp \
  -o build/cr011/w1/economic/multi/b.o
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 -c \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/economic/multi/controls.o
g++ build/cr011/w1/economic/multi/a.o \
  build/cr011/w1/economic/multi/b.o \
  build/cr011/w1/economic/multi/controls.o \
  -o build/cr011/w1/economic/multi/multi_tu
build/cr011/w1/economic/multi/multi_tu
```

Observed (strict and ASan+UBSan builds):

```text
multi_tu_economic_a_check OK
multi_tu_economic_b_check OK
```

```sh
# Bench strict smoke and ASan smoke
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  products/code_royale/experiments/cr011/w1/economic/bench_economic.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/economic/bench_economic
build/cr011/w1/economic/bench_economic \
  double_punch CR005 gold \
  products/code_royale/experiments/cr011/w0/contracts/calibration.seeds --limit 1
```

Observed: 2 JSONL rows, 17 top-level fields per row, `warnings_engine=0`,
`fault_engine=0`; ASan+UBSan smoke produced 2 rows with no sanitizer
diagnostics for each engine.

```sh
# Full calibration benchmark + sanitized aggregate report (~2m05s)
python3 products/code_royale/experiments/cr011/w1/economic/run_bench.py
```

Observed headline output:

```text
=== double_punch H2H (engine score %, wins-draws-losses) ===
gold      CR005:37.2% (70-3-119) | CR007:34.6% (65-3-124) | CR008:16.4% (30-3-159) | CR010:28.4% (53-3-136)
converged CR005:33.3% (62-4-126) | CR007:30.2% (55-6-131) | CR008:16.1% (30-2-160) | CR010:30.2% (56-4-132)
drift_a   CR005:34.4% (11-0-21) | CR007:39.1% (12-1-19) | CR008:18.8% (6-0-26) | CR010:20.3% (6-1-25)
drift_b   CR005:45.3% (14-1-17) | CR007:37.5% (12-0-20) | CR008:21.9% (7-0-25) | CR010:25.0% (8-0-24)
double_punch/gold behavior: dp=736 sync_games=0 sync_turns=0 k1_med=13.0 train_med=14.0 warnings=0 faults=0
double_punch/converged behavior: dp=736 sync_games=0 sync_turns=0 k1_med=13.0 train_med=14.0 warnings=0 faults=0
=== synchronized H2H (engine score %, wins-draws-losses) ===
gold      CR005:33.3% (63-2-127) | CR007:30.5% (55-7-130) | CR008:13.3% (25-1-166) | CR010:24.7% (46-3-143)
converged CR005:31.8% (61-0-131) | CR007:35.2% (64-7-121) | CR008:15.9% (30-1-161) | CR010:24.2% (46-1-145)
drift_a   CR005:25.0% (8-0-24) | CR007:32.8% (10-1-21) | CR008:12.5% (4-0-28) | CR010:15.6% (5-0-27)
drift_b   CR005:23.4% (7-1-24) | CR007:40.6% (13-0-19) | CR008:12.5% (4-0-28) | CR010:12.5% (4-0-28)
synchronized/gold behavior: dp=395 sync_games=461 sync_turns=1046 k1_med=13.0 train_med=14.0 warnings=0 faults=0
synchronized/converged behavior: dp=404 sync_games=476 sync_turns=1158 k1_med=13.0 train_med=14.0 warnings=0 faults=0
wrote products/code_royale/experiments/cr011/w1/economic/calibration_report.json
```

```sh
python3 -m factory.publish hygiene --staged
```

Observed after staging all files in this directory: `issues: []`.

## SHA-256 source identities (final tree)

```text
25db5dd287403d1f921c6771bb34b711542aacae01bbcfc7eb00b34933c60473  economic_opponents.hpp
08fa0e6157cad4fd02f4b4f91fb15545bdd5c5fb345b5e487fe01b8d4e1ad280  bench_economic.cpp
69e26ab1a7f077e37b0873c139825013ca1000bf0d8ee5425770fbd6201393e2  test_economic.cpp
b2ccbce78441765a1144b5f8850027ba5fc79efdd889177459229e981d093a84  run_bench.py
7032f18dac396686b3513ecf9393e0d551ac3cea3d425ee7292d146ba38c0359  multi_tu_economic_a.cpp
f70e12190fef78c629226249fa7bdc7dbdf5dca705a3cc195416ef4c678c8303  multi_tu_economic_b.cpp
ae435a9d514b9824b68ff2f8e3d6bfaa8e7c1ac15d7edf7422e87a7784941c09  calibration_report.json
4ba23d1f49d6fdac240ce87c41652e43953e431454635fe51e432c202edd4ded  w0/contracts/calibration.seeds
```
