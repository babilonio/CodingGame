# CR-011 Wave 1 · DS-1C — Delayed Forward-Pressure & Aggressive Adaptive Opponents

Offline-only independent opponent engines for CR-011 Wave 1. No repository
file outside `products/code_royale/experiments/cr011/w1/pressure/` is modified,
no network or CodinGame call is made, and no frozen control, candidate source
or fallback policy is imported into opponent decision logic.

**Hypothesis.** Two genuinely distinct public-observation-only opponent
families — a slow-banking tower-first forward-pressure engine and a map-aware
adaptive engine with legal rapid site repurposing and bounded Giant support —
produce distinct observable timing distributions, reliable forward production
and legal repurposing when evaluated on the frozen `calibration.seeds` split
against CR-005, CR-007, CR-008 and CR-010.

## Files

| File | Role |
| --- | --- |
| [`pressure_opponents.hpp`](pressure_opponents.hpp) | Header-only, multi-TU-safe `cr011::opponents::pressure::DelayedForwardPressure` and `AggressiveAdaptive` implementing `cr011::IOpponent::play(const PublicView&)`. |
| [`bench_pressure.cpp`](bench_pressure.cpp) | Strict C++17 benchmark runner for one engine × control × profile × seed shard. Audits legality and records requested orders separately from accepted purchases, completed builds, spawned batches, engagements and applied damage via two `TurnEventRecorder` instances (one per side). |
| [`run_bench.py`](run_bench.py) | Builds and launches benchmark jobs in parallel, aggregates sanitized behavioral distributions, structural metrics and H2H tables into `calibration_report.json`. Uses only `calibration.seeds`. |
| [`test_pressure.cpp`](test_pressure.cpp), [`test_pressure_tu.cpp`](test_pressure_tu.cpp) | Strict multi-TU test suite: hidden-state mutation, deterministic repeat runs, zero legality/warning/fault checks, Delayed timing/bank tests, Aggressive variable openings/repurposing tests, bounded Giant wall fixture and 2-TU linkage with `controls.cpp`. |
| [`calibration_report.json`](calibration_report.json) | Sanitized aggregate report (no seeds, no per-game rows, no replay data). |
| [`README.md`](README.md) | This report and configuration ledger. |

## Policy design (public observations only)

Both engines consume only `cr011::PublicView` plus per-game remembered public
observations, instantiate fresh per game, are fully deterministic, and emit
`QueenAction::wait/move/build_at` and ordered `TrainAction::sites`. They never
read simulator internals, hidden reserves, enemy gold, RNG state, future state
or any frozen/sibling decision source. Navigation uses a deterministic local
grid-BFS and local heading steering; there is no runtime file, network or
clock dependency.

* **`DelayedForwardPressure`** — tower-first anchored defense, 1–2 protected
  mines (initial mine upgraded to rate 2), opening slack used to reinforce
  towers, one initial banked first train at 150–220 gold, forward Knight
  barracks constructed in the T22–40 window, back-to-back five-turn
  double-punch bursts whenever the bank supports the exact
  `G >= 160 - 5*income` rule (clamped to 150–220), then continuous mine
  rotation, tower repair/reinforcement and a third anchored tower when
  time permits. Its observed behavior is distinct from `AggressiveAdaptive`:
  the first Knight barracks completes around T24 (median) and the first train
  waits for a 150–220 bank.
* **`AggressiveAdaptive`** — map-aware variable opening selected at turn 1
  from public site distances/radii:
  `score = quickForwardDist + 0.6*secondNearestDist - 1.2*forwardRadius -
  0.5*nearestRadius`; `FastPressure` when `score <= 190`, otherwise `TwoMine`
  (recalibrated on the public queen start geometry; observed split is
  approximately 52% / 48%). `FastPressure` builds one mine then rushes the
  forward Knight barracks; `TwoMine` places two mines first. It trains
  aggressively whenever a Knight barracks is ready and gold permits, performs
  legal rapid site repurposing (first mine→tower while `>=1` other mine
  remains, later mine→second Knight barracks while `>=1` mine and `>=1`
  Knight barracks remain), and deploys a surgical Giant only against a
  durable enemy wall (`>=3` towers and `>=600` total tower HP for `>=2`
  consecutive observations). Giant admission is bounded by:
  build deadline T140, train deadline T158, 40-turn cooldown, at most 2
  build attempts and 2 Giant trains per game, a 24-turn saving window and a
  gold forecast reserving the 140 Giant cost and a following 80-gold Knight
  (`gold >= max(140, 220 - 10*income)`). A failed/abandoned Giant project sets
  a durable cooldown and consumes an attempt; it never restarts immediately
  or loops.

## Configuration / revision ledger (hard cap 8; 8 used)

No behavior-changing edits were made after R8. Intermediate compilation and
compatibility fixes within a revision are noted; negative/regressed results
are reported honestly.

| Config | Change (both engines unless stated) | Observed result / decision |
| --- | --- | --- |
| **R1** | Initial two-engine implementation: tower-first Delayed opening/bank/burst; Aggressive map-opening feature (threshold 235), mine→Knight repurpose, early Giant rule. | Compiled and legal, but Delayed frequently stalled in navigation and never reached T22–40 K1; early deaths 8/8 on the small CR-005 sample; Aggressive early deaths 6/8. Baseline for revision ledger. |
| **R2** | Deterministic grid-BFS navigation around site bodies + lateral corridor constraint for forward-site selection. | Removed wander loops; still K1 stalled when chased because evasion could pin the Queen away from the builder site. Fixed 4→8-neighbour and 30→24 px grid inside the same navigation configuration (bug fix documented). |
| **R3** | Build-on-contact priority before evasion; under-cover danger radius; anchored tower repair/rebuild priorities; zero-income mine recovery guard. | Delayed K1 reached 22–40 in 6/8 quick-sample games; early deaths dropped from 8/8 to 3/8; Aggressive still lost towers early. |
| **R4** | Continuous mine rotation with depleted-site memory and known-gold tracking; stronger tower reinforcement/coverage; evasion site-overlap penalty. | Mine income stopped stalling at exhausted sites; Delayed early deaths 2/8 on quick sample; Aggressive tower loss still frequent. |
| **R5** | Aggressive legal mine→tower repurposing + delayed K1 timing lead (`52` px/turn conservative estimate) + K1 task non-preemption by emergency repair. | Delayed reached exact K1 window, bank window and 5-turn double-punch in 8/8 quick-sample games with 0 early deaths; Aggressive repurposing observed; early deaths 4/8. |
| **R6** | Multi-step avoidance scoring with explicit contact penalties; stateful bounded Giant saving window for Aggressive. | **Negative intermediate:** one-step contact penalty without tower-cover balance made Aggressive abandon tower cover and increase early deaths; Giant saving starved Knight production for dozens of turns before the save window existed. Both issues were corrected in later configurations. |
| **R7** | Balanced anchored cover weights (`460` Delayed / `430` Aggressive), reinforcement priority before second tower in Aggressive, target HP 300/360; evaluated on quick sample. | Covered kiting recovered; Delayed early deaths 0/8 quick sample but 61/192 vs CR-005 in the later full run; Aggressive still 4/8 quick early deaths. |
| **R8** | Final stabilization (no later behavior change): 24 px 8-neighbour BFS bug fix; 3-turn combat-simulation evasion with own tower fire/aging; forward-anchored second tower; opening-slack reinforcement; K1 task timeout and protected fallback site; zero-income preemption; Aggressive tower2/3 + repair ordering; public-start mode threshold recalibrated to 190 (52/48 split); unified Giant gold forecast/saving window; Giant early-build deadline guard; mine→tower repurpose earliest-turn fix. | Final full calibration: all legality/warning/fault/repurpose-guard/Giant-bound counters are zero; Delayed K1 completes in 81.5% of Gold games (median T24, 79.6% of completed in T22–40; 100% on passive fixture) and banks 150–220 on 100% of trained games; Aggressive completes K1 in 100% (median T7), opening split 52/48, 994 Gold repurpose events across 768 games with 0 guard violations; Giant fires in 10 Gold / 16 Converged games with all bounds satisfied. **Negative result:** both proxies are still dominated by all four frozen controls in H2H score (see table); they are valid behavioral qualification opponents, not competitive strength gates. |

## Behavioral distributions (`calibration.seeds`, 96 layouts × 2 seats)

Pooled over CR-005/007/008/010; median [min–max] unless shown as a rate.
Rates with zero denominators remain explicit in `calibration_report.json`.

| Engine | Profile | Games | K1 complete median [range] | K1 completed | K1 in T22–40 of completed | Bank 150–220 of trained | Five-turn double | Mines / income at first train | Towers T40 median [range] | Repurpose events / games | Giant build/train games | Moves through T20 median |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: |
| DelayedForwardPressure | Gold | 768 | 24 [22–81] | 0.815 | 0.796 | 1.000 | 0.940 | 1 / 2 | 2 [2–2] | 0 / 0 | 0 / 0 | 13 |
| DelayedForwardPressure | Converged | 768 | 24 [22–66] | 0.816 | 0.788 | 1.000 | 0.933 | 1 / 2 | 2 [2–2] | 0 / 0 | 0 / 0 | 13 |
| AggressiveAdaptive | Gold | 768 | 7 [3–15] | 1.000 | 0.000 (not delayed by design) | 0.000 | 0.000 | 1 [1–2] / 1 [1–2] | 1 [1–2] | 994 / 768 | 10 / 10 | 14 |
| AggressiveAdaptive | Converged | 768 | 7 [3–15] | 1.000 | 0.000 (not delayed by design) | 0.000 | 0.000 | 1 [1–2] / 1 [1–2] | 1 [1–2] | 980 / 768 | 16 / 16 | 14 |

Additional structure from `calibration_report.json` (Gold):

* DelayedForwardPressure: useful Knight batch rate 0.302, protected income share 0.840, connected defense share 0.818, median pressure gap 93 turns, 1,717 accepted Knight purchases, 2,539 Knight contact damage, 6 late unproductive purchases.
* AggressiveAdaptive: useful Knight batch rate 0.383, protected income share 0.687, connected defense share 0.586, median pressure gap 84 turns, 2,862 accepted Knight purchases, 6,235 Knight contact damage, 34 late unproductive purchases.
* Opening-mode split (Aggressive): Gold 400 fast (0.521) / 368 two-mine (0.479); Converged 400 / 368.
* The passive-fixture test verifies Delayed on 48 calibration seat-games: K1 completion T22–30 (all inside T22–40), bank 150–220 in 48/48, exact five-turn same-barracks double-punch in 48/48, two anchored towers by T40 in 48/48. Aggressive on 48 passive seat-games: 26 fast / 22 two-mine, 90 repurpose events (48 mine→tower, 42 mine→Knight), 0 guard violations, never zero mine/Knight-barracks. Giant wall fixture (6 games on high-HP calibration layouts): 5/5 games deployed a Giant within bounds, max 1 build and 1 train per game, 0 deadline/cooldown/bound violations.

## H2H table vs frozen controls (score = wins + 0.5 draws over games)

### Gold (96 layouts × 2 seats = 192 games per cell)

| Engine | Control | W–D–L | Score | Mean HP (opp / control) | Early deaths ≤T100 (opp / control) |
| --- | --- | --- | ---: | --- | --- |
| DelayedForwardPressure | CR005 | 1–0–191 | 0.005208 | 0.20 / 58.20 | 61 / 0 |
| DelayedForwardPressure | CR007 | 0–0–192 | 0.000000 | 0.00 / 60.07 | 56 / 0 |
| DelayedForwardPressure | CR008 | 0–0–192 | 0.000000 | 0.00 / 59.89 | 61 / 0 |
| DelayedForwardPressure | CR010 | 0–0–192 | 0.000000 | 0.18 / 58.50 | 53 / 0 |
| AggressiveAdaptive | CR005 | 0–0–192 | 0.000000 | 0.36 / 52.02 | 48 / 0 |
| AggressiveAdaptive | CR007 | 0–0–192 | 0.000000 | 0.82 / 56.47 | 40 / 0 |
| AggressiveAdaptive | CR008 | 0–0–192 | 0.000000 | 0.00 / 56.74 | 55 / 0 |
| AggressiveAdaptive | CR010 | 0–0–192 | 0.000000 | 0.57 / 52.09 | 48 / 0 |

### Converged (192 games per cell)

| Engine | Control | W–D–L | Score | Mean HP (opp / control) | Early deaths ≤T100 (opp / control) |
| --- | --- | --- | ---: | --- | --- |
| DelayedForwardPressure | CR005 | 3–0–189 | 0.015625 | 0.39 / 57.04 | 50 / 0 |
| DelayedForwardPressure | CR007 | 0–0–192 | 0.000000 | 0.00 / 59.94 | 57 / 0 |
| DelayedForwardPressure | CR008 | 0–0–192 | 0.000000 | 0.00 / 60.01 | 58 / 0 |
| DelayedForwardPressure | CR010 | 1–0–191 | 0.005208 | 0.09 / 58.34 | 44 / 0 |
| AggressiveAdaptive | CR005 | 0–0–192 | 0.000000 | 0.61 / 52.21 | 44 / 0 |
| AggressiveAdaptive | CR007 | 0–0–192 | 0.000000 | 0.40 / 57.49 | 51 / 0 |
| AggressiveAdaptive | CR008 | 0–0–192 | 0.000000 | 0.00 / 56.80 | 48 / 0 |
| AggressiveAdaptive | CR010 | 2–0–190 | 0.010417 | 1.07 / 51.85 | 37 / 0 |

### DriftA / DriftB sanity sample (every 12th calibration layout = 8 layouts × 2 seats = 16 games per cell)

All 32 Gold/Converged H2H cells and all 16 Drift sanity cells have zero
pressure warnings, zero faults, zero legality violations and zero repurpose
guard violations. Drift sanity H2H scores are 0.000 for every cell (only one
Aggressive drift sample has 1 early death; 0 in all other drift cells); full
per-control numbers are in `calibration_report.json`.

## Exact verification commands and observed outputs

Run from the repository root. Underlying compiled/temporary artifacts live
only under `build/cr011/w1/pressure/` (not tracked).

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  -Iproducts/code_royale/experiments/cr011/w1/pressure \
  products/code_royale/experiments/cr011/w1/pressure/test_pressure.cpp \
  products/code_royale/experiments/cr011/w1/pressure/test_pressure_tu.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/pressure/test_pressure
./build/cr011/w1/pressure/test_pressure
```

Observed:

```text
  delayed passive: games=48 k1=[22,30] bank=48/48 double_punch=48 mines=1-1 income=1-2
  aggressive passive: games=48 fast=26 two_mine=22 repurpose_events=90 mine_to_tower=48 mine_to_knight=42
  giant wall fixture: games=6 build_games=5 train_games=5 build_requests=5 train_requests=5
test_pressure OK (13256 checks)
```

ASan + UBSan (`test_pressure.cpp` + TU B + `controls.cpp`):

```sh
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror \
  -fsanitize=address,undefined -fno-sanitize-recover=all \
  -Iproducts/code_royale/experiments/cr011/w0 \
  -Iproducts/code_royale/experiments/cr011/w1/pressure \
  products/code_royale/experiments/cr011/w1/pressure/test_pressure.cpp \
  products/code_royale/experiments/cr011/w1/pressure/test_pressure_tu.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/pressure/test_pressure_asan
./build/cr011/w1/pressure/test_pressure_asan
```

Observed: sanitizer build clean; `test_pressure OK (13256 checks)` (identical
output, no ASan/UBSan diagnostic).

Strict benchmark build + ASan smoke (controls.cpp linked exactly once):

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -Iproducts/code_royale/experiments/cr011/w0 \
  -Iproducts/code_royale/experiments/cr011/w1/pressure \
  products/code_royale/experiments/cr011/w1/pressure/bench_pressure.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w1/pressure/bench_pressure

python3 products/code_royale/experiments/cr011/w1/pressure/run_bench.py \
  --smoke --output build/cr011/w1/pressure/smoke_a.json
python3 products/code_royale/experiments/cr011/w1/pressure/run_bench.py \
  --smoke --output build/cr011/w1/pressure/smoke_b.json
cmp build/cr011/w1/pressure/smoke_a.json build/cr011/w1/pressure/smoke_b.json
```

Observed: strict compile clean; each smoke run reports 4 jobs / 768 games
(`delayed,aggressive` × `CR005,CR010` × Gold, 96 layouts × 2 seats) and `cmp`
prints nothing (byte-identical repeat). ASan+UBSan `bench_pressure` run on
`--engine delayed --control CR005 --profile gold --stride 48 --limit 1`
completed 2 games with no sanitizer diagnostic (`asan bench games: 2`).

Full calibration report:

```sh
python3 products/code_royale/experiments/cr011/w1/pressure/run_bench.py \
  --output products/code_royale/experiments/cr011/w1/pressure/calibration_report.json
```

Observed: 32 jobs / 3,328 games; report SHA-256
`b4a5160f3efee19a3c73d35037f6a87d68f971e89c9d72f16a7a044891d617cc`
(unchanged on full repeat; `cmp` byte-identical). Full evaluation contains
0 legality violations, 0 pressure warnings, 0 pressure faults, 0 repurpose
guard violations and 0 Giant deadline/cooldown/bound violations across all
3,328 games.

Hygiene (after staging the seven files in this directory):

```sh
python3 -m factory.publish hygiene --staged
```

Observed:

```json
{
  "checked": 7,
  "issues": []
}
```

## Dependency and artifact hashes (SHA-256)

| File | SHA-256 |
| --- | --- |
| `w0/contracts/calibration.seeds` | `4ba23d1f49d6fdac240ce87c41652e43953e431454635fe51e432c202edd4ded` |
| `w0/contracts/public_view.hpp` | `918996dd4e385de044522df9abd303cec85ba76dec88eafcb77d573ebfee3f56` |
| `w0/contracts/controls.cpp` | `5fefe468a5232628ec72f3ba18931da768a5f09fc8f4bf62e46a140a7ed776a1` |
| `w0/physics/sim_adapter.hpp` | `89d97157d2421bbd694a49ec558ea0e66c56b95275853e17055feeff8aeee447` |
| `w1/pressure/pressure_opponents.hpp` | `83b7ec97c21173ab14bf92acf95da8c00664c89f425f700d3797972865e0b6f2` |
| `w1/pressure/bench_pressure.cpp` | `93d20ddc28bd240564b6b6c80109aa3e960c730cbd40711442fb41b97c070cba` |
| `w1/pressure/test_pressure.cpp` | `f86e1fd3330ea600f8bf88da550088702f5c05b746f78486a54c60bddd4cd8fe` |
| `w1/pressure/test_pressure_tu.cpp` | `47a8b72fb6432e46655e67c5b47d72f8304a57a1313ce14484adf2833b3a59d1` |
| `w1/pressure/run_bench.py` | `c56625f787cd622bdddd99ce5d66b62b1c1d4b8cf0cf73b02b66b1b366e7c185` |
| `w1/pressure/calibration_report.json` | `b4a5160f3efee19a3c73d35037f6a87d68f971e89c9d72f16a7a044891d617cc` |
