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
profiles and multiple frozen controls.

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
  mines; distinguishes raid damage from natural depletion.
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
* **Economy**: early 2 mines upgraded toward rate 2, front-loaded expansion to
  6 active mines, safe site scoring (home/guard proximity, observed/expected
  center bonus cap and reserve, enemy proximity, tower-danger avoidance),
  replacement after mine loss and future-30 income projection.
* **Defense**: compact triangle + guard point; explicit receding-horizon
  defense evaluator over 16 headings + wait + threat-safe repair + low-tower
  approach + guard approach, with 5 fifth-turn Knight chase substeps, site
  disk collisions, friendly tower fire/decay and enemy Giant tower strikes.
  Kiting/hold scoring strongly prefers overlapping friendly coverage and
  returning to the guard point.
* **Towers**: first three tower targets satisfy the compact triangle objective;
  batched repair up to 800 HP is maintenance, and Giant-targeted/damaged towers
  get immediate siege repair.
* **Production**: Knight-only from owned ready Knight barracks; prefers the
  forward K2 when both are ready; opening double-punch waits briefly for
  `G + 5I >= 160`; skips purchases that cannot reach contact before horizon.
  No Archer or Giant build/train is ever issued.

## Revision ledger (hard cap 8, retained/rejected configurations)

Bring-up correctness fixes (strict compilation, exact wire format, visibility
masking, visibility graph/route cache, failed-build and cooldown bookkeeping)
were treated as implementation corrections rather than tuning configurations.
The eight discrete behavior-changing configurations evaluated were:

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

No hidden adaptive sweep was run. The final configuration is revision 6 with
rejected revisions 7–8 recorded above.

## Behavioral qualification vs `PLAN.md` §3.2

Evaluated over 1,536 full calibration games (96 layouts × 2 seats × 4 controls
CR-005/007/008/010 × Gold/Converged) in `calibration_report.json`.

| Target | Observed (Gold+Converged, all controls) | Assessment |
|---|---|---|
| First mine request on T1 in ≥90% of games | Mine project request T1 **100.0%**; actual legal `BUILD MINE` on T1 **88.54%** | Project request PASS. Legal T1 build is bounded by map geometry: only 85/96 calibration layouts touch any site at T1 (`88.54%`), and the contract forbids untouched `BUILD`; T1 non-touch games MOVE to the chosen mine and build T2–T3. |
| 2 early mines (upgraded when safe) | Median 5 new mine builds, median 2 upgrades/game; T1/T2 mines upgraded toward rate 2 before K1 when cap allows | PASS in behavior; upgrades are cap-limited on many home-side layouts (cap 1). |
| Median first Knight barracks T9–13 | Median **11.0** (p25 10, p75 13); 75.0% in 9–13 | PASS. |
| Median first TRAIN T10–14 | Median **14.0** (p25 14, p75 14); 81.25% in 10–14 | PASS. |
| Median first tower T13–18 | Median **16.0** (p25 15, p75 18); 79.17% in 13–18 | PASS (8/768 deaths before first tower). |
| ~8–14 MOVEs in T1–20 | Median **14.0** (p25 13, p75 15); 68.75% in 8–14; overall explicit MOVE share **74.6%** (31.7% BUILD, 4.7% WAIT) | At upper edge of target; high overall MOVE share PASS. |
| Compact connected 3-tower triangle, edges ~230–350 px, largest typically <450 | Edge median **262.7** px (p25 250.1, p75 284.9); 86.85% of edges 230–350; largest-edge median **306.0**; largest <450 in **100%** of completed triangles; connected-defense share median **0.889** | PASS. |
| Knight-only production (0 Archers, 0 Giants) | **14,180** accepted Knight purchases; **0** Archer or Giant purchases; 0 Knight-only violations | PASS. |
| Pursuit-aware repair & threat-safe kiting in overlapping coverage | Median **26** tower repairs/game; connected-defense median 0.889; explicit-Giant siege repair; threat-safe repair candidates in defense evaluator | PASS qualitatively; contact attrition still causes late deaths (see limitations). |
| ~12–16 total valid purchases and active late T181+ pressure on full-horizon games | Full-horizon games: **705/1536** (45.9%); median purchases **11** (mean 11.25, p25 9, p75 13, range 5–21). Full-horizon late activity: late purchase 92.8% of games, late spawn 93.0%, late useful batch 57.2%, late contact damage 62.6%; median late purchases 3; 906 late useful batches; 5,845 late Knight contact damage. All games median purchases 9 (mean 9.23). | **Partial:** late pressure is active on most full-horizon games, but the full-horizon median purchase count is 11 vs 12–16 target and overall median is 9 because 831/1536 games die at median T203. |
| Must not collapse economically under CR-005/controls | Protected-income share median **98.37%** (mean 97.73%); zero-protected-income turns median 1 (share 4.72% of turns); mine-loss events median 1, 53.1% games with a loss; raid recoveries completed 1,046 / pending 407; recovery max 125 turns; final gold median 59 | PASS on protected income and recovery. Some late pending recoveries coincide with Queen death rather than income collapse. |

## Head-to-head vs frozen controls

Score = wins + 0.5 draws divided by games. Each full cell has 192 games
(96 layouts × 2 seats). Drift cells are the 16-layout sanity sample (32 games
per cell) and are labelled stress tests, not live-referee findings.

| Profile | Control | Games | Score | Survival games | Mean own/enemy HP |
|---|---|---:|---:|---:|---:|
| gold | CR005 | 192 | 10.42% | 90 | 15.1 / 46.4 |
| gold | CR007 | 192 | 5.21% | 105 | 14.2 / 52.9 |
| gold | CR008 | 192 | 6.25% | 67 | 11.3 / 52.4 |
| gold | CR010 | 192 | 5.73% | 80 | 11.8 / 48.9 |
| converged | CR005 | 192 | 12.76% | 101 | 15.6 / 46.7 |
| converged | CR007 | 192 | 8.59% | 91 | 12.6 / 51.4 |
| converged | CR008 | 192 | 6.77% | 80 | 14.0 / 52.2 |
| converged | CR010 | 192 | 8.33% | 91 | 13.4 / 48.4 |
| drift_a sample | CR005 | 32 | 15.62% | 24 | 19.4 / 44.8 |
| drift_a sample | CR007 | 32 | 12.50% | 16 | 11.3 / 47.2 |
| drift_a sample | CR008 | 32 | 6.25% | 12 | 8.1 / 50.9 |
| drift_a sample | CR010 | 32 | 9.38% | 19 | 15.2 / 47.3 |
| drift_b sample | CR005 | 32 | 6.25% | 21 | 16.8 / 48.4 |
| drift_b sample | CR007 | 32 | 6.25% | 16 | 11.7 / 47.8 |
| drift_b sample | CR008 | 32 | 3.12% | 17 | 12.8 / 50.3 |
| drift_b sample | CR010 | 32 | 12.50% | 20 | 20.5 / 45.5 |

Per-control behavior medians are in `calibration_report.json`
(`by_control_behavior`): opening K1/train/first-tower medians are stable across
controls while explicit MOVE share, mine build counts, repairs and late
contact vary with opponent board state (e.g. move share 71.9%–78.1%, mine
builds median 5–6, late useful batches 186–265). Actions are never hardcoded
to a fixed stream.

## Limitations and honest notes

* **Low H2H scores.** This is a qualification opponent, not a candidate: it
  loses the majority of games to CR-005/007/008/010. Survival is 35%–55%
  depending on control/profile; 831/1536 calibration games end in Queen death
  (median death T203), which truncates purchase counts.
* **Purchase-count shortfall.** Full-horizon median purchases are 11, one below
  the stated 12–16 approximate target, and overall median is 9 due to deaths.
  This is reported rather than hidden; it reflects cap-1 home layouts, repair
  time, and late Queen deaths.
* **T1 legal-build ceiling.** Project/T1 request is 100%, but legal `BUILD MINE`
  on T1 is 88.54%, exactly the map fraction touching a site at T1; the
  remaining games issue an explicit MOVE and build T2–T3 rather than violate
  the touched-only contract.
* **Moves T1–20 at upper edge.** Median 14, p75 15; the public route graph and
  combat interruptions occasionally add one to two moves over the 8–14 band.
* **Useful pressure is modest.** Useful Knight batch median rate ~27%; late
  unproductive purchases occur when a batch spawns too late to reach enemy
  towers. Forward K2 materially improved engagement (18,712 total Knight
  contact damage, 906 late useful batches) but did not convert to wins.
* **No Giants/Archers by design**, no hidden simulator access, no seed use in
  policy logic.

## Verification outputs (from repo root)

```sh
# Strict C++17 compile (links controls.cpp exactly once)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  products/code_royale/experiments/cr011/w1/fortress/test_fortress.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/fortress/test_fortress
build/cr011/w1/fortress/test_fortress
# -> PASS 16640 checks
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
# -> PASS 16640 checks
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
# -> PASS 16642 checks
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
```

```sh
# Hygiene (staged)
python3 -m factory.publish hygiene --staged
# -> 0 issues
```

The test suite covers hidden-state mutation (enemy gold and far hidden site
reserve/cap mutations preserve identical public views and decisions),
untouched/enemy/depleted-site BUILD rejection, Knight-only training, threat
responsiveness, cross-control legality, deterministic digest repeatability and
2-TU linkage with `controls.cpp`.
