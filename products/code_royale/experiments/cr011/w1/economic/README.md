# CR-011 Wave 1 · DS-1A — Economic Double-Punch & Synchronized Producer Opponents

Offline-only implementation of two independent Wave 1 opponent engines in
`cr011::opponents::economic`. Both engines implement `cr011::IOpponent` through
`Decision play(const cr011::PublicView&)` and remember only public
observation history. No frozen control source, candidate strategy, Wave 0
panel or sibling Wave 1 decision code is imported into opponent logic. Frozen
controls are constructed only with `cr011::make_control(ControlId::...)` and
`controls.cpp` is linked once per test/bench binary.

**Hypothesis.** Two distinct public-observation-only policies can reproduce
the economic double-punch and synchronized-producer behavioral signatures
without illegal commands: (1) mine-first banking that projects a five-turn
second Knight purchase, and (2) a forward-leaning Knight barracks that expands
to a second barracks and emits legal simultaneous two-barracks `TRAIN` orders
(eight-Knight bursts), with mine/barracks recovery after raids.

All evaluation uses only `products/code_royale/experiments/cr011/w0/contracts/calibration.seeds`
(96 layouts × 2 seats). No other split file was opened. No network or
CodinGame API calls were made.

## Deliverables

| File | Purpose |
|---|---|
| [`economic_opponents.hpp`](economic_opponents.hpp) | Header-only, multi-TU-safe `EconomicDoublePunch` and `SynchronizedProducer` engines plus `EconomicOpponentId` factory. |
| [`bench_economic.cpp`](bench_economic.cpp) | Offline game harness: separate `TurnEventRecorder` per seat, `TurnTelemetry` translation, requested vs accepted/build/spawn/engagement/damage separation, per-side warnings/faults, behavioral fields, JSONL output. |
| [`run_bench.py`](run_bench.py) | Compiles the bench strictly, runs both engines against CR005/CR007/CR008/CR010 on Gold and Converged (96×2 games per cell), runs a 16-layout×2-seat sanity sample on DriftA/DriftB, and writes the sanitized aggregate report. |
| [`test_economic.cpp`](test_economic.cpp) | Hidden-state mutation, deterministic repeat-run, protocol round-trip, 192-game-per-engine legality/behavior tests, and synthetic mine-raid / barracks-loss recovery tests. |
| [`multi_tu_economic_a.cpp`](multi_tu_economic_a.cpp), [`multi_tu_economic_b.cpp`](multi_tu_economic_b.cpp) | Two-translation-unit linkage test with `controls.cpp`. |
| [`calibration_report.json`](calibration_report.json) | Sanitized aggregate H2H, behavioral distribution and stage-separated metrics on `calibration.seeds` only. |

## Engine summaries

- **`EconomicDoublePunch`**: selects safe back-side mine sites using only
  public coordinates/visibility; builds/upgrades 2–3 mines to income 4–6;
  completes K1 around T10–14; gates the first Knight purchase on
  `turn >= 10`, `gold >= 80` and `gold + 5*income >= 160`; emits a single
  sustained Knight barracks; builds and repairs connected towers; rebuilds or
  upgrades mines after raids; kites around friendly tower cover when enemy
  Knights or towers threaten the Queen.
- **`SynchronizedProducer`**: two protected opening mines with an early
  home-side tower, forward-leaning K1, an income-gated K2, synchronized legal
  two-barracks `TRAIN b1 b2` orders (eight-Knight bursts) once both barracks
  are ready and `gold >= 160`, single-barracks fallback while rebuilding a
  lost barracks, connected tower repair/expansion and mine recovery.

Both engines validate TRAIN requests against public state before emitting
them (owned Knight barracks, `timer == 0`, distinct sites, sum cost ≤ gold),
and BUILD requests require `view.touched == target` with legal ownership/state.
`test_economic.cpp` additionally validates every emitted command independently
before stepping the simulator.

## Behavioral distribution vs PLAN targets

Full-profile behavior below aggregates each engine over all four controls on
`Gold` (768 games = 96 layouts × 2 seats × 4 controls). `Converged` is nearly
identical; see `calibration_report.json` for both profiles.

| Signal | PLAN / archetype expectation | `EconomicDoublePunch` | `SynchronizedProducer` |
|---|---:|---:|---:|
| Mines at first Train | 2–3 | 2: 656, 3: 104 (760 games) | 2: 682 (682 games) |
| Income at first Train | 4–6 | 4: 752, 3: 8 (760 games) | 3: 627, 2: 55 (682 games) |
| First mine request median | early economic setup | T2 (p10 T1, p90 T4) | T1 (p10 T1, p90 T3) |
| First K1 complete median | T10–14 (double-punch archetype) | **T14** (p10 T12, p90 T17.1) | T16 (p10 T13, p90 T19) |
| K1 forward of opening mines | forward-leaning (synchronized archetype) | 760/760 = 100% | 682/682 = 100% |
| First Train median | delayed economic opening | T17 (p10 T15, p90 T19) | T17 (p10 T14, p90 T20) |
| First two purchases 5 turns apart | reliable opening double-punch | **724 / 760 = 95.3%** same barracks | 0 / 681 (single then synchronized mode) |
| First two purchase interval median | 5 for double-punch | **T5** | T28 (bank after first single) |
| Legal simultaneous 2-barracks `TRAIN` | synchronized 8-Knight burst | 0 | **325 / 768 games (42.3%)**, 821 burst turns, max 2 barracks |
| First new tower request median | early connected defense | T18 (p10 T16, p90 T23) | T10 (p10 T8, p90 T13) |
| Distinct new tower targets median | expanding connected towers | 3 (mean 2.18) | 1 (mean 1.31; p90 3) |
| Explicit MOVE fraction through T20 | approximate Boss-style 8–14 moves | 0.649 (~13.0 moves/game) | 0.688 (~13.2 moves/game) |
| Tower repair / expansion requests | repairs connected towers | 15,440 repairs / 17,129 total tower orders | 8,705 repairs / 9,713 total tower orders |
| Raid mine losses / recoveries completed | recovery after raids | 775 losses / 439 recoveries (213 games) | 942 losses / 424 recoveries (264 games) |
| Engine warnings / faults | 0 / 0 | **0 / 0** | **0 / 0** |

Observed strengths and honest shortfalls against the historical target
ranges:

- `EconomicDoublePunch` reproduces the double-punch signature very strongly
  (95.3% of opening sequences, same barracks, exactly five turns apart) with
  2–3 mines and income 4 at first Train, and K1 median T14. Its first Train is
  later than the historical median around T12–13 (median T17) because it
  waits for the projected second purchase; mining is often requested on T2
  rather than T1 when the initial Queen position is not touching a site.
- `SynchronizedProducer` has 100% forward-leaning K1 placement relative to
  its mines and emits only legal synchronized two-barracks bursts (max two
  barracks requested, zero warnings), but only 42–43% of games reach a burst
  before dying, mostly because low-HP layouts end early and the single-then-
  bank cycle delays the first 160-gold burst. Its median distinct tower target
  count (1) is below the double-punch/connected-fortress target.
- Both engines are **calibration behavior proxies, not strength gates**: H2H
  scores against frozen controls are low in this run, and many low-HP games
  end by T100. The H2H table below is reported in full rather than hidden.

## H2H on `calibration.seeds` (frozen controls, 96 layouts × 2 seats)

`Gold` and `Converged` cells are 192 games each (engine score %, wins-draws-losses).
`DriftA`/`DriftB` are the sanity sample of the first 16 calibration layouts × 2
seats (32 games per cell).

| Engine | Profile | vs CR005 | vs CR007 | vs CR008 | vs CR010 |
|---|---|---:|---:|---:|---:|
| double_punch | Gold | 2.1% (4-0-188) | 1.0% (2-0-190) | 4.2% (8-0-184) | 2.1% (4-0-188) |
| double_punch | Converged | 2.6% (5-0-187) | 2.6% (5-0-187) | 1.3% (2-1-189) | 2.6% (5-0-187) |
| synchronized | Gold | 4.2% (8-0-184) | 1.0% (2-0-190) | 1.0% (2-0-190) | 2.6% (5-0-187) |
| synchronized | Converged | 2.6% (5-0-187) | 2.1% (4-0-188) | 0.5% (1-0-191) | 1.6% (3-0-189) |
| double_punch | DriftA sample | 3.1% (1-0-31) | 1.6% (0-1-31) | 3.1% (1-0-31) | 6.2% (2-0-30) |
| double_punch | DriftB sample | 3.1% (1-0-31) | 0.0% (0-0-32) | 0.0% (0-0-32) | 6.2% (2-0-30) |
| synchronized | DriftA sample | 3.1% (1-0-31) | 1.6% (0-1-31) | 3.1% (1-0-31) | 3.1% (1-0-31) |
| synchronized | DriftB sample | 3.1% (1-0-31) | 0.0% (0-0-32) | 0.0% (0-0-32) | 6.2% (2-0-30) |

Stage-separated aggregate metrics (`Gold`, 768 games per engine; requested
orders are recorded separately from accepted purchases, completed builds,
spawned batches, engagements and applied damage):

| Stage | double_punch | synchronized |
|---|---:|---:|
| Requested orders total (build / train) | 117,227 (24,561 / 5,383) | 84,543 (16,420 / 3,477) |
| Accepted purchases | 5,383 | 3,477 |
| Completed builds | 24,560 | 16,420 |
| Knight batches spawned / useful | 5,291 / 1,664 (31.4%) | 3,368 / 1,450 (43.1%) |
| Engagements / actual damage | 8,885 / 8,879 | 6,598 / 6,594 |
| Late T181+ purchases / spawned / useful | 655 / 680 / 114 | 150 / 156 / 67 |

## Configuration ledger (hard cap 8; all 8 used, including negatives)

| # | Behavior configuration | Evidence / outcome |
|---:|---|---|
| 1 | Initial engines: free-direction potential steering, high-cap-weighted mine choice, 60px myopic kite, EDP opening income goal 6, SP K2 after tower 2. | **Negative.** Calibration smoke failed: steering limit-cycle stalled the Queen at T4–T25; first double-punch split at 7 turns; sample games died before K1 or before 5-turn repeat. |
| 2 | First waypoint navigator (offset tangent waypoint), strong back-side mine penalty, EDP opening income goal 4, 24-direction multi-step kiting. | **Negative.** 16-game smoke: DP 14/16 double-punch but all losses around T60; SP synchronized bursts rare. |
| 3 | Sampled visible-waypoint navigation; orbital tower-cover defense (cover preference, anchor orbit), proactive tower repair ~380 HP, EDP tower 2/3 before economy expansion; SP still K2 after tower 2. | **Partial.** 16-game smoke: DP some games reach T250; SP synchronized games rose to 3/16. |
| 4 | Raise hostile-aware tower cover preference to 3500, SP forward-ranking target 0.44→0.30 and K2-before-tower2 ordering. | **Positive.** 16-game smoke: SP synchronized games 11/16, total 15 burst turns. |
| 5 | Both engines orbit at tower contact radius; repair own tower while in danger up to 760 HP; fix EDP all-cap/low-income opening deadlock (income 3 maps now build towers); SP K2 gate requires first purchase + income 4 and post-K2 economy expands before tower 2/3. | **Positive.** 16-game smoke: SP synchronized games 12/16, total 28 burst turns; DP survival improved. |
| 6 | SP delays the second single K1 purchase until K2 exists / banked (28-turn fallback) to protect the synchronized 160-gold bank. | **Positive.** 16-game smoke: SP synchronized games 13/16, total 35; full calibration SP synchronized rate 84/192 vs CR005 Gold. |
| 7 | SP banks from game start (no first single purchase) and relaxes K2 gate to income 3 / 3 mines, aiming for the earliest possible 160-gold simultaneous burst. | **Negative — reverted.** Full calibration: synchronized games dropped 84→72/192, median turns 97.5→81.5, early deaths rose to 147/192 (K1/K2 travel exposed the Queen before defenses). |
| 8 | Restore the SP single-purchase/bank policy and K2 gate of #6; move tower 2/3 construction ahead of post-K2 economy expansion. | **Retained final.** Full calibration: synchronized 84/192 games (217 burst turns) vs CR005 Gold, 325/768 across all four Gold controls (Gold 325/768, Converged 320/768); zero warnings/faults. DP unchanged: 181/192 double-punches vs CR005 Gold, 724/760 = 95.3% across all Gold controls. |

No behavior changes were made during test/harness/report construction after
revision #8; later changes were test-only or documentation/harness fixes.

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
double_punch_behavior OK games=192 double_punch=181 opening_valid=188 k1_median=14 warnings=0 faults=0 raid_losses=200 recoveries=111
synchronized_behavior OK games=192 simultaneous_games=84 simultaneous_turns=217 k1_median=16 warnings=0 faults=0 raid_losses=226 recoveries=107
synthetic_raid_and_barracks_recovery OK
ALL CHECKS PASSED checks=194697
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
produced byte-identical output (`cmp` clean).

```sh
# 2-TU linkage: two separate .o files + controls.cpp once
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
`fault_engine=0` (both engines smoked). ASan+UBSan smoke produced 2 rows and
no sanitizer diagnostics.

```sh
# Full calibration benchmark + sanitized aggregate report (~23 s)
python3 products/code_royale/experiments/cr011/w1/economic/run_bench.py
```

Observed headline output:

```text
=== double_punch H2H (engine score %, wins-draws-losses) ===
gold      CR005:2.1% (4-0-188) | CR007:1.0% (2-0-190) | CR008:4.2% (8-0-184) | CR010:2.1% (4-0-188)
converged CR005:2.6% (5-0-187) | CR007:2.6% (5-0-187) | CR008:1.3% (2-1-189) | CR010:2.6% (5-0-187)
drift_a   CR005:3.1% (1-0-31) | CR007:1.6% (0-1-31) | CR008:3.1% (1-0-31) | CR010:6.2% (2-0-30)
drift_b   CR005:3.1% (1-0-31) | CR007:0.0% (0-0-32) | CR008:0.0% (0-0-32) | CR010:6.2% (2-0-30)
double_punch/gold behavior: dp=724 sync_games=0 sync_turns=0 k1_med=14.0 train_med=17.0 warnings=0 faults=0
double_punch/converged behavior: dp=724 sync_games=0 sync_turns=0 k1_med=14.0 train_med=17.0 warnings=0 faults=0
=== synchronized H2H (engine score %, wins-draws-losses) ===
gold      CR005:4.2% (8-0-184) | CR007:1.0% (2-0-190) | CR008:1.0% (2-0-190) | CR010:2.6% (5-0-187)
converged CR005:2.6% (5-0-187) | CR007:2.1% (4-0-188) | CR008:0.5% (1-0-191) | CR010:1.6% (3-0-189)
drift_a   CR005:3.1% (1-0-31) | CR007:1.6% (0-1-31) | CR008:3.1% (1-0-31) | CR010:3.1% (1-0-31)
drift_b   CR005:3.1% (1-0-31) | CR007:0.0% (0-0-32) | CR008:0.0% (0-0-32) | CR010:6.2% (2-0-30)
synchronized/gold behavior: dp=0 sync_games=325 sync_turns=821 k1_med=16.0 train_med=17.0 warnings=0 faults=0
synchronized/converged behavior: dp=0 sync_games=320 sync_turns=819 k1_med=16.0 train_med=17.0 warnings=0 faults=0
wrote products/code_royale/experiments/cr011/w1/economic/calibration_report.json
```

```sh
python3 -m factory.publish hygiene --staged
```

Observed after staging all files in this directory: `0 issues`.
