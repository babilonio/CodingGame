# CR-011 Wave 1 · DS-1B — Compact Explicit-MOVE Boss-Style Fortress

`CompactFortressBoss` is an original, public-observation-only Boss-style
opponent implemented in `compact_fortress.hpp`. It imports only the Wave 0
`public_view.hpp` contract and standard-library containers; it does **not**
include or call any CR-005..CR-010 control source, `cr008/panel.hpp`,
`cr009/panel.hpp`, `empress_v3.hpp`, or another Wave 1 opponent. Each game
receives a fresh policy object and retained memory is built only from
successive `cr011::PublicView` observations.

## Hypothesis

A compact home-side fortress with explicit `MOVE` routing, a three-tower
overlapping coverage triangle, early mine build-out, pursuit-aware
repair/kiting inside overlap, and forward second-barracks pressure can
reproduce the Boss-style observable opening/geometry distributions while
maintaining protected income and late Knight pressure across all four fixed
profiles and multiple frozen controls. Wave 1b tests whether earlier
pursuit-aware defense, in-place mine upgrades toward site caps, and better
tower maintenance can close the competitive gap to the frozen controls.

## Files

| File | Purpose |
|---|---|
| [`compact_fortress.hpp`](compact_fortress.hpp) | `cr011::opponents::fortress::CompactFortressBoss` (`cr011::IOpponent`, plus `using CompactFortress = CompactFortressBoss`). Multi-TU-safe header-only implementation. |
| [`bench_fortress.cpp`](bench_fortress.cpp) | Offline calibration harness: per-side `TurnEventRecorder`s, telemetry stage separation, hidden-state-free public views, strict contract and legality checks, JSONL aggregate-ready output. |
| [`run_bench.py`](run_bench.py) | Strict compile + full 96-layout × 2-seat × 4-control × Gold/Converged matrix, plus 16-layout drift sanity sample. Writes sanitized `calibration_report.json`. |
| [`test_fortress.cpp`](test_fortress.cpp) | T1 mine/protocol, untouched-BUILD prevention, Knight-only training, threat responsiveness, hidden-state mutation, cross-control legality, deterministic repeat-run and 2-TU linkage tests. |
| [`calibration_report.json`](calibration_report.json) | Sanitized aggregate behavioral distribution and H2H matrix (no seeds, paths, nicknames, raw frames or per-game rows). |
| [`README.md`](README.md) | This report. |

## Architecture summary

* **Public observation ingestion / memory**: remembers only public site caps
  and observed reserve fields; detects own mine losses from disappearing own
  mines; distinguishes raid damage from natural depletion and marks naturally
  exhausted sites depleted so hidden-gold travel is not wasted.
* **Opening planner**: locks the touched site for the T1 mine when legal;
  otherwise selects the nearest sensible mine. Jointly selects the 3-tower
  compact triangle, K1, M2 and a forward K2 site by minimizing opening travel
  turns plus edge, home and pressure terms.
* **Explicit routing**: a cached visibility graph over 12 approach-ring nodes
  per site (radius `r + 37`) plus exact segment-circle checks; dynamic enemy
  tower danger circles carry a large routing penalty. Direct paths use MOVE
  targets; blocked paths use cached waypoints along the graph.
* **Construction contract**: `BUILD` is emitted only when `view.touched ==
  project.site` and the target is legal for the requested kind. Travel is
  always `MOVE`.
* **Persistent projects**: target/site persistence, progress distance, stalled
  counter, re-route, cooldown after abandonment, and failed-build detection
  with cooldown prevent contested/destroyed-site build loops.
* **Economy**: early 2 mines upgraded toward rate 2/3 where cap permits,
  front-loaded expansion toward 6 active mines, depletion-aware mine memory,
  safe site scoring with expected-cap/reserve terms, in-place upgrades toward
  each mine's cap when touched and safe, mine-loss recovery and future-30
  income projection. Wave 1b unlocks upgrades beyond rate 2 so high-cap
  layouts can reach midgame income above the Wave 1a rate-2 ceiling.
* **Defense**: compact triangle + guard point; explicit receding-horizon
  defense evaluator over 16 headings, exact tangents to the nearest pursuing
  Knight, orbital kiting around nearby friendly towers, guard/low-tower/project
  approaches, wait, emergency repair-on-touch and emergency tower-on-touch,
  with all 6 simulated turns continuing the selected heading/orbit/approach
  instead of freezing inside cover. Defense engages earlier (`380–430 px` once
  the opening is complete), uses 5 fifth-turn Knight chase substeps, site-disk
  collisions, friendly tower fire/decay and enemy Giant/tower strikes.
* **Towers**: first three tower targets satisfy the compact triangle objective;
  batched repair reaches 800 HP, and Giant-targeted/damaged towers get
  immediate siege repair. Wave 1b tested a lower 450–650 HP band but retained
  the 800-HP maintenance target because the lower band reduced survival and
  H2H conversion.
* **Production**: Knight-only from owned ready Knight barracks; prefers the
  closer forward ready barracks, builds a second forward Knight barracks once
  the core towers hold a solid HP band and income is running, uses an opening
  double-punch wait (`G + 5I >= 160`), and skips purchases that cannot reach
  contact before the horizon. No Archer or Giant build/train is ever issued.

## Revision ledger (hard cap 8, retained/rejected configurations)

Bring-up correctness fixes (strict compilation, exact wire format, visibility
masking, visibility graph/route cache, failed-build and cooldown bookkeeping)
were treated as implementation corrections rather than tuning configurations.
The eight discrete behavior-changing Wave 1a configurations evaluated were:

| # | Configuration | Parameters / change | Outcome |
|---:|---|---|---|
| 1 | Baseline compact explicit-MOVE fortress | T1 mine, joint home cluster, 3-tower triangle, K1, M2, explicit routing; early defense | Cadence/geometry present; survival vs CR-005 collapsed (most games ended before T120). |
| 2 | Travel-driven joint role selection + visibility-graph routing | Opening scored by ring-travel tour plus edge penalties; 12-node/site ring graph | Opening cadence settled (K median 11, first tower median 16); early deaths remained. |
| 3 | Fortress defense v2 | Overlap/guard scoring, 5-substep site-colliding Knight sim, Giant/siege repair, low-tower/guard candidates, failed-build cooldown | Removed untouched builds and build loops; HP/mine attrition still high under continuous waves. |
| 4 | Economy build-out + safe mine recovery | Early expansion toward 6 active mines, upgrade-to-rate-2 first, safe mine scoring, projected-income replacement | Protected income share rose above 0.97; full-horizon purchases/economy stabilized; survival still below 30%. |
| 5 | Forward K2 + pressure scheduling | Forward second Knight barracks, prefer forward ready barracks, horizon-feasible training gate | Useful-batch rate and late Knight contact damage improved substantially; H2H still losing. |
| 6 | Durable tower HP band 800 | Maintenance/siege repair target 800 (vs 600), overlap-aware repair continuation | **Retained.** Full-horizon games vs CR-005 rose 50/192 → 90/192; death median 188 → 206; wins 11 → 21. |
| 7 | Negative: supplementary extra tower(s) / early expansion target 8 / maintenance threshold 160 | Tested extra compact towers, 8-mine target and deferred low-threshold maintenance | **Rejected.** Extra tower and target-8 hurt economy/survival (full-horizon 20–72/192); threshold-160 tower collapse drove death median to 113. Reverted. |
| 8 | Negative: tower HP band 600 (vs 800) and mine-recovery target 4.0 | Comparative lower tower band / lower economy target | **Rejected.** Full-horizon 50/192 and lower late pressure; 800 band retained. |

No hidden adaptive sweep was run. The Wave 1a final configuration is revision
6 with rejected revisions 7–8 recorded above.

## Wave 1b competitive-strength revision ledger

The Wave 1b cap is 8 discrete behavior-changing revisions including rejected
configurations. Revisions 1–8 below were all evaluated on calibration seeds
only; the final retained configuration is revision 7 (revision 8 rejected and
reverted). Full 1,536-game Gold+Converged matrix plus drift sanity runs were
re-run on the final revision.

| # | Configuration | Parameters / change | Outcome |
|---:|---|---|---|
| 1 | Defense continuation + earlier trigger + emergency options | `simulateDefense` continues heading/orbit/approach across all 6 turns instead of freezing in cover; exact Knight tangents; orbit candidates; defense triggers at 380–430 px after opening; emergency repair/tower-on-touch | Gold CR-005 13.80%, Converged 13.54%; survival vs CR-005 94/192; full-horizon 713/1536. Small gain retained as base for revision 2. |
| 2 | Cap-aware economy + depletion memory + site scoring | In-place mine upgrades toward `cap` (not capped at rate 2); distinguishes exhausted own mines and remembers them depleted; selects higher-expected-cap sites; lowers K2 gate to income 6 | Gold CR-005 17.19%, Converged 13.54%; survival vs CR-005 142/192; full-horizon 1121/1536; purchases median 11 (full median 13); upgrades median 5. Retained as the economy base. |
| 3 | Negative: 450–650 HP tower band + immediate touched reinforcement | Maintenance target 560 at threshold 260; reinforce freshly built touched towers before other work | **Rejected.** Gold CR-005 6.77%, Converged 9.63%; survival 128/126; lower tower range reduced both durability and conversion. Reverted to 800-HP maintenance. |
| 4 | Defense project-aware approach + orbit fix | Adds active-project approach and unbuilt core-tower approach candidates; removes orbit-radius teleport; defensive repair-on-touch retained | Gold CR-005 17.19% (33 wins, survival 144/192); neutral-to-slightly-positive safety base retained. |
| 5 | Negative: future-tower projection in defense + emergency core build | Simulates next-turn tower completion while approaching and emergency build on touched core sites | **Rejected.** Gold CR-005 15.62%, 30 wins, survival 124/192, early deaths <T120 rose to 30. The optimistic future tower pulled the Queen into crowds. Reverted. |
| 6 | Negative: early K2 immediately after core towers + low-HP opening skip | Builds K2 as soon as three towers exist; skips early M1/M2 upgrades when starting HP ≤35 | **Rejected.** Gold CR-005 13.28%, 24 wins, survival 87/192, early deaths 45, purchases mean 7.7. Leaving fresh towers and traveling forward under pressure collapsed safety/economy. Reverted. |
| 7 | **Retained final:** midgame K2 + in-place upgrade finishing + emergency core tower | Builds forward K2 only once core towers are >300 HP and income ≥4 (before expansion/upgrades); finishes a touched mine cap upgrade when no Knight is inside 180 px; allows emergency build on a touched core tower site | **Retained.** Full Gold/Converged H2H vs CR-005 20.31%/20.57%; survival vs CR-005 129/128; full-horizon 1014/1536; purchases median 10 (full median 11); K2 built in 111/192 CR-005 Gold games vs 21 in revision 2. Revises opening medians slightly (K1 12, tower 17) while keeping all envelopes. |
| 8 | Negative: safer late K2 + paired double-batch wait | Gates in-place upgrade finishing to completed opening/cover; builds K2 only when all towers ≥600; restricts K2 to 480 px from guard and more forward-biased score; waits up to 5 turns with two ready barracks for a 160-gold double batch | **Rejected.** Gold CR-005 17.97%, 33 wins, survival 127/192, early deaths 22, purchases mean 10.4, K2 built 77/192. Waiting for paired batches and the longer forward K2 trip reduced throughput/safety versus revision 7. Reverted to revision 7. |

The Wave 1b cap of 8 revisions is reached. No further behavior-changing
revisions were applied; the committed policy is revision 7.

## Behavioral qualification vs `PLAN.md` §3.2

Evaluated over 1,536 full calibration games (96 layouts × 2 seats × 4 controls
CR-005/007/008/010 × Gold/Converged) in `calibration_report.json`.

| Target | Observed (Gold+Converged, all controls) | Assessment |
|---|---|---|
| First mine request on T1 in ≥90% of games | Mine project request T1 **100.0%**; actual legal `BUILD MINE` on T1 **88.54%** | Project request PASS. Legal T1 build is bounded by map geometry: only 85/96 calibration layouts touch any site at T1 (`88.54%`); the contract forbids untouched `BUILD`, so non-touch games MOVE to the chosen mine and build T2–T3. |
| 2 early mines (upgraded when safe) | Median **4** new mine builds, median **5** upgrades/game (mean 5.80); T1/T2 mines upgraded toward rate 2/3 when cap permits; Wave 1b adds cap-aware in-place upgrades | PASS structurally; purchase/economy totals remain below the ambitious Wave 1b stretch target (see limitations). |
| Median first Knight barracks T9–13 | Median **12.0** (p25 10, p75 14); **64.6%** in 9–13 | PASS on median; dispersion is wider than Wave 1a. |
| Median first TRAIN T10–14 | Median **14.0** (p25 14, p75 15); **72.9%** in 10–14 | PASS. |
| Median first tower T13–18 | Median **17.0** (p25 15, p75 18); **71.9%** in 13–18 | PASS (8/1536 deaths before first tower). |
| ~8–14 MOVEs in T1–20 | Median **13.0** (p25 13, p75 14); **78.1%** in 8–14; overall explicit MOVE share **67.9%**, mean BUILD 53.1, mean WAIT 15.8 | PASS. |
| Compact connected 3-tower triangle, edges ~230–350 px, largest typically <450 | Edge median **262.7** px (p25 249.4, p75 285.4); **86.1%** of edges 230–350; largest-edge median **306.2**; largest <450 in **100%** of completed triangles; connected-defense share median **0.889** | PASS. |
| Knight-only production (0 Archers, 0 Giants) | **15,709** accepted Knight purchases; **0** Archer or Giant purchases; 0 Knight-only violations | PASS. |
| Pursuit-aware repair & threat-safe kiting in overlapping coverage | Median **42** tower repairs/game; connected-defense median 0.889; explicit-Giant siege repair; 6-step orbital/heading kiting, emergency repair/tower candidates | PASS qualitatively; repair action volume remains a major Queen-time cost. |
| ~12–16 total valid purchases and active late T181+ pressure on full-horizon games | Full-horizon games: **1014/1536** (66.0%); median purchases **10** (mean 10.23, p25 7, p75 13); full-horizon median **11** (mean 12.22, p25 9, p75 14). Full-horizon late activity: late purchase 87.6%, late spawn 88.7%, late useful batch 45.0%, late contact damage 50.4%; median late purchases 2; 3,181 late spawns, 748 late useful batches, 4,516 late Knight contact damage. | **Partial / below target:** late pressure is active in most full-horizon games, but median purchases (10 overall / 11 full-horizon) remain below the 14–18 Wave 1b stretch goal. |
| Must not collapse economically under CR-005/controls | Protected-income share median **98.52%** (mean 97.59%); zero-protected-income turns median 2 (share 7.94% of turns); mine-loss events median 0, games with a loss 38.9%; raid recoveries completed 566 / pending 350; recovery max 138 turns; final gold median 63 | PASS on protected income and recovery; some late pending recoveries coincide with Queen death rather than income collapse. |

## Head-to-head vs frozen controls

Score = wins + 0.5 draws divided by games. Each full cell has 192 games
(96 layouts × 2 seats). Drift cells are the 16-layout sanity sample (32 games
per cell) and are labelled stress tests, not live-referee findings.

| Profile | Control | Games | Score | Survival games | Mean own/enemy HP |
|---|---|---:|---:|---:|---:|
| gold | CR005 | 192 | 20.31% | 129 | 24.9 / 49.2 |
| gold | CR007 | 192 | 12.24% | 151 | 29.2 / 53.7 |
| gold | CR008 | 192 | 11.46% | 121 | 21.9 / 51.7 |
| gold | CR010 | 192 | 16.93% | 116 | 21.9 / 50.0 |
| gold | ALL_CONTROLS | 768 | 15.23% | 517 | 24.5 / 51.2 |
| converged | CR005 | 192 | 20.57% | 128 | 25.3 / 49.8 |
| converged | CR007 | 192 | 15.88% | 144 | 28.1 / 53.4 |
| converged | CR008 | 192 | 8.33% | 113 | 20.4 / 53.8 |
| converged | CR010 | 192 | 16.41% | 112 | 20.8 / 50.3 |
| converged | ALL_CONTROLS | 768 | 15.30% | 497 | 23.7 / 51.9 |
| drift_a sample | CR005 | 32 | 12.50% | 24 | 27.8 / 50.4 |
| drift_a sample | CR007 | 32 | 1.56% | 27 | 29.8 / 54.1 |
| drift_a sample | CR008 | 32 | 12.50% | 26 | 31.3 / 53.7 |
| drift_a sample | CR010 | 32 | 15.62% | 24 | 28.6 / 53.4 |
| drift_a sample | ALL_CONTROLS | 128 | 10.55% | 101 | 29.4 / 52.9 |
| drift_b sample | CR005 | 32 | 9.38% | 23 | 26.1 / 50.3 |
| drift_b sample | CR007 | 32 | 3.12% | 27 | 32.7 / 56.0 |
| drift_b sample | CR008 | 32 | 12.50% | 21 | 20.8 / 52.6 |
| drift_b sample | CR010 | 32 | 28.12% | 25 | 31.7 / 48.8 |
| drift_b sample | ALL_CONTROLS | 128 | 13.28% | 96 | 27.8 / 51.9 |

Per-control behavior medians are in `calibration_report.json`
(`by_control_behavior`): opening K1/train/first-tower medians are stable across
controls while explicit MOVE share, mine builds, repairs and late contact vary
with opponent board state. Actions are never hardcoded to a fixed stream.

## Limitations and honest gaps

* **H2H target not reached.** Wave 1b targets ≥35% H2H vs CR-005 on Gold and
  Converged (stretch 45–60%). Final retained revision reaches **20.31% Gold /
  20.57% Converged** vs CR-005, improved from 10.42%/12.76% in Wave 1a but
  still 15 points below the target. Against CR-007/CR-008/CR-010 the final
  revision is broadly improved (8.3%–16.9%) but remains under parity.
* **Revision cap reached.** All eight Wave 1b behavior-changing revisions are
  logged above; no ninth revision was attempted. The best retained revision
  (7) beats the other Wave 1b revisions on CR-005 Gold (20.31% vs 17.19% for
  revision 2/4, 15.62% revision 5, 13.28% revision 6, 17.97% revision 8) and
  improves all four controls over Wave 1a.
* **Purchase-count shortfall.** Median purchases are 10 overall and 11 on
  full-horizon games (12.22 mean), below the 12–16 Wave 1a approximate target
  and 14–18 Wave 1b stretch target. The midgame K2 trip and heavy tower repair
  share (median 42 repair actions) compete with mine replacement, so depletion
  spikes still truncate income in some games. This is reported rather than
  hidden.
* **T1 legal-build ceiling.** Project/T1 request is 100%, but legal `BUILD
  MINE` on T1 is 88.54%, exactly the map fraction touching a site at T1; the
  remaining games issue an explicit MOVE and build T2–T3 rather than violate
  the touched-only contract.
* **Early deaths and conversion.** 522/1536 games end in Queen death (median
  T170). Surviving games often finish with own HP below enemy HP (mean
  24.9/49.2 vs CR-005 Gold); Knight batches still lose too much health to
  enemy towers before contact. Medium-term improvement needs a better
  sustained-income/replacement pipeline and stronger late-batch conversion,
  not just more opening upgrades.
* **Mid-band tower experiment rejected.** Revision 3 confirmed that lowering
  the steady maintenance target to the 450–650 HP band harmed both survival
  and H2H; the 800-HP maintenance target is retained. Emergency repair-on-touch
  and siege repair remain in the defense evaluator.
* **No Giants/Archers by design**, no hidden simulator access, no seed use in
  policy logic, and no opponent-specific hardcoding.

## SHA-256 hashes (final retained revision 7)

| File | SHA-256 |
|---|---|
| `compact_fortress.hpp` | `3f474ba536ba8250d0b81021d2272e11121a1fbf3111dfb2396beb4f2872bfa4` |
| `bench_fortress.cpp` | `7d498b4d3203da04fe830a5c559399674d641202d98a22e944af9834323f7cd3` |
| `run_bench.py` | `a8d41476c202b2f80489892fbc874994c6f1858a06a55fe79605a312d01ffddf` |
| `test_fortress.cpp` | `d64cacdec3ec4f679343225369ea123365e98dc26330eaa12f1f7a7f487a4ba0` |
| `calibration_report.json` | `6cc78e9d1782eae9c2c6c50a5121449c52ead5beb54d8a3f68d6536c3b45087e` |

## Verification outputs (from repo root)

```sh
# Strict C++17 compile (links controls.cpp exactly once)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  products/code_royale/experiments/cr011/w1/fortress/test_fortress.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/fortress/test_fortress
build/cr011/w1/fortress/test_fortress
# -> PASS 16870 checks
```

```sh
# ASan + UBSan
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror \
  -fsanitize=address,undefined -fno-sanitize-recover=all \
  -Iproducts/code_royale/experiments/cr011/w0 \
  products/code_royale/experiments/cr011/w1/fortress/test_fortress.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/fortress/test_fortress_asan
build/cr011/w1/fortress/test_fortress_asan
# -> PASS 16870 checks
# ASan+UBSan bench smoke: 24 rows, clean
```

```sh
# 2-TU linkage (test_fortress.cpp compiled as main TU and second TU,
# controls.cpp compiled/linked exactly once)
mkdir -p build/cr011/w1/fortress/2tu
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -DCR011_FORTRESS_WITH_TU2 -Iproducts/code_royale/experiments/cr011/w0 \
  -c products/code_royale/experiments/cr011/w1/fortress/test_fortress.cpp \
  -o build/cr011/w1/fortress/2tu/main.o
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -DCR011_FORTRESS_TU2 -Iproducts/code_royale/experiments/cr011/w0 \
  -c products/code_royale/experiments/cr011/w1/fortress/test_fortress.cpp \
  -o build/cr011/w1/fortress/2tu/tu2.o
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  -c products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/fortress/2tu/controls.o
g++ build/cr011/w1/fortress/2tu/main.o \
  build/cr011/w1/fortress/2tu/tu2.o \
  build/cr011/w1/fortress/2tu/controls.o \
  -o build/cr011/w1/fortress/2tu/test_fortress_2tu
build/cr011/w1/fortress/2tu/test_fortress_2tu
# -> PASS 16872 checks
```

```sh
# Deterministic repeat runs
build/cr011/w1/fortress/test_fortress > build/cr011/w1/fortress/repeat_a.txt
build/cr011/w1/fortress/test_fortress > build/cr011/w1/fortress/repeat_b.txt
cmp build/cr011/w1/fortress/repeat_a.txt build/cr011/w1/fortress/repeat_b.txt
# -> identical

# Strict bench smoke and repeat-run comparison
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  products/code_royale/experiments/cr011/w1/fortress/bench_fortress.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/fortress/bench_fortress
build/cr011/w1/fortress/bench_fortress \
  --profile gold --control all --sample 3 --stride 32 --tag smoke \
  > build/cr011/w1/fortress/smoke_a.jsonl
# 24 rows; repeated output byte-identical with cmp
```

```sh
# Full calibration report (all seeded evaluation on calibration.seeds only)
python3 products/code_royale/experiments/cr011/w1/fortress/run_bench.py
# -> 1,536 calibration games + 256 drift sanity games; wrote calibration_report.json
# -> own/control warnings and faults 0; Knight-only 0 violations; BUILD-touch 0 violations
```

```sh
# Hygiene (staged)
python3 -m factory.publish hygiene --staged
# -> issues: []
```

The test suite covers hidden-state mutation (enemy gold and far hidden site
reserve/cap mutations preserve identical public views and decisions),
untouched/enemy/depleted-site BUILD rejection, Knight-only training, threat
responsiveness, cross-control legality, deterministic digest repeatability and
2-TU linkage with `controls.cpp`.
