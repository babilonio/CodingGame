# CR-011 Wave 1 DS-1D — Heavy-Defense Counterattack & Independent Stress-Boss Opponents

Offline-only implementation of two genuinely independent public-observation
Knight fortress opponents for the CR-011 arena.  No network or CodinGame API
calls are made; all edits are confined to
`products/code_royale/experiments/cr011/w1/counter/`.

## Files

| File | Role |
| --- | --- |
| `counter_opponents.hpp` | Header-only/multi-TU-safe `cr011::opponents::counter::HeavyDefenseCounter` and `IndependentStressBoss`. Both implement `cr011::IOpponent::play(const cr011::PublicView&)`, are instantiated fresh per game, and remember only public observation history. |
| `bench_counter.cpp` | Deterministic benchmark driver. Records requested orders separately from accepted purchases, completed builds, spawned batches, engagements and applied damage using `cr011::physics::TurnTelemetry` and one `cr011::metrics::TurnEventRecorder` per side. |
| `run_bench.py` | Strict build wrapper and matrix runner over `w0/contracts/calibration.seeds` (96 layouts x 2 seats), controls `CR005/CR007/CR008/CR010`, full profiles `gold`/`converged`, and a 24-layout sanity sample on `drift_a`/`drift_b`. Writes the sanitized `calibration_report.json`. |
| `test_counter.cpp`, `test_counter_tu2.cpp` | Two-translation-unit test/linkage suite with hidden-state mutation, Heavy tower reinforcement, Stress opening/movement/Knight-only invariants, determinism, legality and control linkage checks. |
| `calibration_report.json` | Sanitized aggregate behavioral distributions and H2H tables (no seeds, paths, replay frames or opponent identifiers). |

Link `w0/contracts/controls.cpp` exactly once per test or bench binary; all
control construction goes through `cr011::make_control(...)`, including
`ControlId::CR005`, `CR007`, `CR008`, `CR010` in the bench matrix.  No
CR-005..CR-010 control source, `cr008/panel.hpp`, `cr009/panel.hpp`,
`empress_v3.hpp`, or sibling Wave 1 opponent decision code is included or
called by either opponent.

## Engines

### HeavyDefenseCounter

- Opening: one nearest protected mine upgraded to rate 3, early Knight
  barracks (`median T6`), early primary tower (`median T12`).
- Heavy tower reinforcement: primary tower is repeatedly reinforced into the
  700-800 HP band (`median max HP 780`, `99.7%` of 768 Gold calibration games
  reach `>= 650 HP`), then the tower system expands with a compact second,
  third and later fourth/fifth tower around the home mine cluster.
- Movement: radial-pocket sampling around friendly towers and home plus
  line-of-sight obstacle blocking for kiting; explicit tangent steering around
  site disks; BFS grid waypoints for long travel.
- Economy: economical 2-5 mines rebuilt on non-depleted sites; opportunistic
  upgrades only after the heavy tower band and K2 are established; no
  Giants/Archers.  Greedy legal single-batch Knight training from ready
  barracks, with no knowingly meaningless purchases in the last 6 turns.

### IndependentStressBoss

- Separate implementation using potential-field/Voronoi-style safe-pocket
  scoring, obstacle line-of-sight blocking, BFS grid waypoint routing with
  tangent avoidance around inflated site obstacles, and a distinct economy
  policy: protected back-corner reserve mine, second reserve mine after the
  first tower, opportunistic upgrade-on-safe-exit while passing an owned mine,
  and protected expansion when reserves are lost.
- Opening targets the Boss-style envelope: T1 mine request in 100% of games,
  Knight barracks median T9, first TRAIN median T10, first tower median T15,
  median 13 explicit MOVEs through T20.
- Tower band is deliberately distinct from Heavy: first tower reinforced into
  the 400-500 HP band, compact overlapping triangle (median largest early edge
  326 px), later maintained near the 250-350 HP band (`median max HP 528`,
  `0%` reach 650 HP).
- Secondary forward-biased second Knight barracks for increased late pressure;
  Knight-only, zero Giants/Archers.

## Configuration revision ledger (8 discrete behavior-changing revisions)

Intermediate debugging builds are grouped into the milestone in which the
behavior change was evaluated.  Pure implementation bug fixes are listed
separately below.

| Rev | Configuration change | Observed outcome |
| --- | --- | --- |
| r1 | Initial dual-engine prototype: radial pocket Heavy + potential-field Stress, fixed step-60 movement, greedy single-batch training. | Baseline; movement oscillated around approach points and towers/K2 stalled. |
| r2 | Direct arrival snapping, pocket/cover weight tuning, and Heavy goal argument fix. | Negative: macro froze under threat and kiting abandoned tower cover. |
| r3 | Opening/economy/tower sequencing pass: forward K1 target, Heavy tower-before-mines order, Stress three-tower ordering. | Negative: maintenance chains starved income and delayed second/third towers. |
| r4 | Threat-tolerant defensive build/travel thresholds. | Negative: queen left tower support while chasing remote objectives and died faster. |
| r5 | Tower touch-ring pocket samples, lower danger radius, compact-triangle Stress ordering, moderate Stress tower reinforcement. | Mixed/negative: survival improved modestly; H2H conversion remained near zero. |
| r6 | Second Knight barracks forward placement and synchronized 160-gold double-punch banking. | Negative: median simultaneous TRAIN events stayed 0 and batch counts fell; banking reverted in r8. |
| r7 | Movement robustness pass: 30 px BFS grid waypoint routing, fixed home-side approach points, recent-position loop penalty, obstacle line-of-sight pocket scoring, potential-field cover/repulsion rebalancing. | Negative until path-index/approach bugs were fixed; openings became reliable and deterministic. |
| r8 | Final opening/economy/defense configuration: Heavy upgraded single mine -> early K1 -> primary tower 700-800 band -> second tower -> K2 -> mine expansion -> extra towers; Stress upgraded reserve mine -> K1 -> first tower 400-500 band -> second reserve mine -> compact overlapping triangle -> K2 -> protected expansion; greedy legal training restored; enemy-proximity mine avoidance; common bug fixes below. | Final configuration. Passes opening, tower-reinforcement, Knight-only, legality and determinism gates; H2H conversion remains a reported weakness (see below). |

Implementation bug fixes (documented separately, applied alongside the final
ledger entry):

1. Heavy `chooseGoal` home/queen argument ordering corrected.
2. Empty sites with `gold == 0` (depleted mines) excluded from mine-site
   selection so structures are never rebuilt on zero-reserve sites.
3. BFS waypoint index updated on lookahead so travel cannot walk backward to
   previous waypoints.
4. `BUILD` emitted only when the site is touched after the T1 mine-request
   exception.
5. Mine-site selection penalizes sites within 240 px of hostile units to avoid
   instant demolition loops.

## Behavioral distributions vs PLAN.md §3.2 targets

Aggregated over both seats, all four controls, Gold profile, 96 calibration
layouts (768 opponent games per engine) from `calibration_report.json`:

| Metric | Target / requirement | HeavyDefenseCounter | IndependentStressBoss |
| --- | --- | ---: | ---: |
| First mine request on T1 | >=90% of games | 100.0% | 100.0% |
| First Knight barracks request | median T9-13 (Stress Boss envelope) | median T6 (min 3, max 10) | **median T9** (min 8, max 22) |
| First TRAIN request | median T10-14 (Stress Boss envelope) | median T7 (min 4, max 11) | **median T10** (min 9, max 23) |
| First tower request/built | median T13-18 (Stress Boss envelope) | median T12 (min 12, max 24) | **median T15** (min 13, max 58) |
| Explicit MOVEs in first 20 turns | approx 8-14 | median 8 (6-16), 76.3% in 8-14 | **median 13** (9-18), 85.9% in 8-14 |
| First three tower-target largest edge | compact overlapping system | median 316 px, 91.1% <=450 (370 games with 3 targets) | **median 326 px**, 82.8% <=450 (344 games with 3 targets) |
| Unique tower targets | expands tower system | median 2, max 5 | median 2, max 4 |
| Max own tower HP | Heavy 700-800; Stress distinct | **median 780**, min 636, max 792, 99.74% >=650 | **median 528**, max 544, 0% >=650 |
| Knight-only violations | zero | 0 | 0 |
| Warnings / faults | zero | 0 / 0 | 0 / 0 |
| Late T181+ purchases (median) | report separately | 0 (mean 0.066) | 0 (mean 0.013) |
| Late T181+ Knight contact damage (mean) | report separately | 0.104 | 0.038 |
| Simultaneous TRAIN turns | reported separately | requested 0 / accepted 0 (banking reverted) | requested 0 / accepted 0 (banking reverted) |

Stress-Boss envelope summary: all §3.2 approximate opening medians are inside
the requested bands (T1 mine 100%, K1 T9, first TRAIN T10, first tower T15,
median 13 explicit MOVEs, compact median early edge 326 px, Knight-only).
Heavy delivers the required early heavy tower band (median 780 HP) and compact
pocket geometry while remaining deliberately distinct in opening speed and
economy.

## Head-to-head tables (score: win=1, draw=0.5, loss=0)

Full profiles: 96 layouts x 2 seats = 192 games per cell.  Drift sanity
profiles: first 24 layouts x 2 seats = 48 games per cell.

### Gold

| Engine | CR005 | CR007 | CR008 | CR010 |
| --- | ---: | ---: | ---: | ---: |
| HeavyDefenseCounter | 0.005 (1W-0D-191L) | 0.000 | 0.000 | 0.000 |
| IndependentStressBoss | 0.005 (1W-0D-191L) | 0.000 | 0.000 | 0.000 |

### Converged

| Engine | CR005 | CR007 | CR008 | CR010 |
| --- | ---: | ---: | ---: | ---: |
| HeavyDefenseCounter | 0.000 | 0.000 | 0.000 | 0.000 |
| IndependentStressBoss | 0.000 | 0.000 | 0.000 | 0.000 |

### DriftA / DriftB sanity sample (24 layouts x 2 seats)

| Engine | Profile | CR005 | CR007 | CR008 | CR010 |
| --- | --- | ---: | ---: | ---: | ---: |
| HeavyDefenseCounter | drift_a | 0.000 | 0.000 | 0.000 | 0.000 |
| HeavyDefenseCounter | drift_b | 0.000 | 0.000 | 0.000 | 0.000 |
| IndependentStressBoss | drift_a | 0.000 | 0.000 | 0.000 | 0.000 |
| IndependentStressBoss | drift_b | 0.000 | 0.000 | 0.000 | 0.000 |

**Honest negative finding:** both engines satisfy the behavioral envelope,
legality and independence requirements, and Heavy reaches its 700-800 HP
tower band, but the current configurations convert poorly against the frozen
controls (mean terminal turns 112-128, mean opposing Knight batches 3-4,
dominant H2H score ~0).  They exercise the behavioural families and event
telemetry but should not be treated as strong qualification opponents without
further strategic work.  This weakness is exposed rather than hidden by the
per-control, per-profile tables and separate request/purchase/batch/damage
counts.

## Exact verification performed

```sh
# Strict multi-TU compile/link (controls.cpp linked exactly once)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  -c products/code_royale/experiments/cr011/w1/counter/test_counter.cpp \
  -o build/cr011/w1/counter/multi_tu/test_counter.o
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  -c products/code_royale/experiments/cr011/w1/counter/test_counter_tu2.cpp \
  -o build/cr011/w1/counter/multi_tu/test_counter_tu2.o
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  -c products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/counter/multi_tu/controls.o
g++ build/cr011/w1/counter/multi_tu/test_counter.o \
  build/cr011/w1/counter/multi_tu/test_counter_tu2.o \
  build/cr011/w1/counter/multi_tu/controls.o \
  -o build/cr011/w1/counter/multi_tu/test_counter
build/cr011/w1/counter/multi_tu/test_counter
# => test_counter OK (120 checks)

# ASan + UBSan
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror \
  -fsanitize=address,undefined -fno-sanitize-recover=all \
  -Iproducts/code_royale/experiments/cr011/w0 \
  products/code_royale/experiments/cr011/w1/counter/test_counter.cpp \
  products/code_royale/experiments/cr011/w1/counter/test_counter_tu2.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/counter/test_counter_asan
build/cr011/w1/counter/test_counter_asan
# => test_counter OK (120 checks)   (0 sanitizer findings)

# Strict bench build + smoke run
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  products/code_royale/experiments/cr011/w1/counter/bench_counter.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/counter/bench_counter_strict
# Smoke (2 seeds x 2 seats = 4 rows per engine):
# heavy:  smoke rows 4 outcomes ['loss','loss','loss','loss'] faults 0 knightonly 0
# stress: smoke rows 4 outcomes ['loss','loss','loss','loss'] faults 0 knightonly 0

# Full calibration matrix + sanitized report
python3 products/code_royale/experiments/cr011/w1/counter/run_bench.py
# => wrote calibration_report.json
# => heavy gold H2H: CR005=0.005 CR007=0.000 CR008=0.000 CR010=0.000
# => stress gold H2H: CR005=0.005 CR007=0.000 CR008=0.000 CR010=0.000

# Staged repository hygiene
python3 -m factory.publish hygiene --staged
# => {"checked": 7, "issues": []}
```

Test coverage inside `test_counter.cpp` (120 checks): hidden-state mutation
for both engines (game hidden fields mutated — enemy gold, hidden site
gold/cap/rate, effective seed — public view equality and decision equality),
Heavy tower reinforcement >=650 and <=800 with zero warnings/faults and
Knight-only, Stress opening medians across 12 public calibration layouts
(>=90% T1 mines, K1 T9-13, TRAIN T10-14, tower T13-18, MOVEs 8-14, Knight-only,
zero warnings/faults, tower band <650), Stress movement invariants (MOVE target
inside board and outside all inflated site disks; contact-only BUILD after
T1), two-TU linkage with `controls.cpp`, format parse round-trip, fresh-policy
reset, and deterministic repeated runs for both engines.

## Source/report SHA-256

```text
counter_opponents.hpp   f7c444bfad63a7b1a371e1f27de02a32b36eaec8b9ff9c2fd58313a4ea45f2ab
bench_counter.cpp       aa7d4ad6ca43c3630a7e3c5e91e1e25a347e4aea056140269990d4bbe55bad43
run_bench.py            b944e3052d3dbe65c89cc20c35fe29b98212907de25cb95b17577ee9ebbabf1e
test_counter.cpp        13ced39275ec925438f8dc7a0e2ebd7efb37f8202873018590bd4d524a986625
test_counter_tu2.cpp    508f2694e2c07ead57d52cf92ba52cd5b011785234c9c04174f9259c615db457
calibration_report.json 189a694438098623cbf1a1cf838589a5be061d95786f0d0706f597586fc8f2fd
```
