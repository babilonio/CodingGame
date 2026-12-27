# CR-010 Wave 1 independent opponents

Four offline C++17 Code Royale opponent engines, each using only public
observations gathered through `royale::Game::observe`, `gold[seat]` and
`touched(seat)`. `independent_opponents.hpp` includes no candidate/panel code
and contains no `royale::sweep` call or shared collision simulator. Each
engine has its own macro/training policy:

* **`empress_fortress`** – Empress Boss family: early two-mine + Knight
  barracks opening, forward overlapping tower cluster with front-loaded
  armour, nonstop Knight training, short-horizon geometric beam/vector-field
  tower-shield kiting.
* **`gold_tempo`** – economy-first Gold family: backline mines, one opening
  forward Knight barracks, four light-armour towers, second forward Knight
  barracks, relentless Knight cadence through T250 and light repair only.
* **`gold_denial_mixed`** – active Queen mine/barracks denial scheduler plus
  mixed-unit counter slots (one Archer barracks against Knight rushes, one
  Giant barracks against 4+ tower forts). Base Towers/Archer/Giant branches
  are implemented but did not fire on the dev panel (see caveats).
* **`gold_adaptive_macro`** – HP-differential mode engine (`lead` / `neutral`
  /`trail`) with turn-clock gates on mine/barracks/tower/Giant investment:
  fortified tower-grid maintenance when leading and forward Knight+Giant
  siege barracks when trailing.

## Benchmark

* Harness: `bench.cpp`, compiled into ignored
  `build/cr010_wave1/opponents/bench`.
* Runner: `run_bench.py` (8 workers, chunks of 48 jobs).
* Seeds: **only** `products/code_royale/experiments/cr009/dev.seeds`
  (48 layouts × 2 seats × 4 new opponents × 5 references = **1920 games**).
* References: `42109365` (CR-005), `cr006`, `cr007`, `cr008`, `cr009`.
* Physics: `royale::liveGold` (250 turns, 25 Knight HP, one birth sweep).
* Results: [bench_results.csv](bench_results.csv) (one row per game, complete
  telemetry for both sides).

Strict build:

```bash
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave1/opponents/bench.cpp \
  -o build/cr010_wave1/opponents/bench
```

### Correctness and speed

* Compile: clean with the strict command above.
* Full panel: **1920/1920 rows**, **0 warnings, 0 faults, 0 invalid commands**
  for all four engines and all five references.
* Wall-clock (8 workers, compiled `-O2`, includes process startup):
  `empress_fortress` 480 games / 0.553 s (868 games/s);
  `gold_tempo` 480 / 0.433 s (1109 games/s);
  `gold_denial_mixed` 480 / 0.492 s (976 games/s);
  `gold_adaptive_macro` 480 / 0.525 s (914 games/s).
* Sanitizers: compiled `-O1 -g -fsanitize=address,undefined
  -fno-omit-frame-pointer -Wall -Wextra -Wpedantic -Werror` and ran 120 games
  (3 seeds × 2 seats × 4 new opponents × 5 references). Exit 0, 0 errors,
  0 warnings, 0 faults.

## Behavioral calibration vs live Boss/Gold reference table

Means over 480 dev games per new engine (all five references pooled). Live
reference values are the table in `cr009/diagnosis.md` (8 Boss logs, 24 Gold
logs); live `orders/late` are total / T181+ TRAIN orders.

| Engine | first TRAIN | first tower | total / late TRAIN | peak Knight sites | peak towers | heavy tower-turns | Archer / Giant rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Live Boss (8 logs) | 11.50 | 15.50 | 14.25 / 3.25 | 1.50 | 5.62 | 285 | n/a |
| Live Gold (24 logs) | 17.25 | 18.96 | 13.25 / 2.50 | 1.33 | 4.42 | 149 | n/a |
| `empress_fortress` | 10.54 | 13.62 | 9.63 / 0.96 | 1.57 | 4.97 | 207 | 0.00 / 0.00 |
| `gold_tempo` | 13.58 | 14.74 | 4.82 / 0.51 | 1.19 | 1.97 | 0 | 0.00 / 0.00 |
| `gold_denial_mixed` | 9.02 | 12.56 | 4.24 / 0.28 | 1.00 | 2.36 | 0 | 0.00 / 0.00 |
| `gold_adaptive_macro` | 8.92 | 12.35 | 4.23 / 0.42 | 1.38 | 3.08 | 27 | 0.00 / 0.00 |

`empress_fortress` is the only engine near the Boss behavioural profile
(peak Knight sites 1.57 vs 1.50; peak armour ~207 vs 285; first TRAIN/tower
slightly faster; order volume below live because its gold economy collapses
under CR-005 pressure). The three Gold engines are alive and clean but
materially under-build towers/orders relative to the live Gold table.

## Head-to-head results (dev.seeds only)

Each row is 96 games (48 seeds × 2 seats). `score` is win/draw/loss as
1/.5/0 from the new engine's perspective; `HP` is our HP / reference HP;
`late TRAIN` is our / reference T181+ TRAIN orders.
All interactions have **0 warnings, 0 faults, 0 invalid commands**.

### `empress_fortress`

| vs | score | HP ours / ref | late TRAIN ours / ref | orders ours / ref |
|---|---:|---:|---:|---:|
| `42109365` (CR-005) | 0.146 | 32.2 / 49.0 | 0.96 / 4.01 | 9.5 / 13.3 |
| `cr006` | 0.141 | 36.8 / 52.8 | 1.01 / 3.39 | 10.2 / 11.1 |
| `cr007` | 0.125 | 29.7 / 50.4 | 0.95 / 3.56 | 9.5 / 13.5 |
| `cr008` | 0.089 | 24.7 / 49.9 | 0.91 / 3.38 | 9.5 / 12.6 |
| `cr009` | 0.125 | 30.6 / 48.6 | 0.99 / 3.98 | 9.5 / 13.1 |

### `gold_tempo`

| vs | score | HP ours / ref | late TRAIN ours / ref | orders ours / ref |
|---|---:|---:|---:|---:|
| `42109365` (CR-005) | 0.068 | 11.6 / 51.5 | 0.54 / 1.39 | 4.8 / 9.5 |
| `cr006` | 0.109 | 14.5 / 54.8 | 0.64 / 1.15 | 5.4 / 9.0 |
| `cr007` | 0.073 | 10.7 / 55.2 | 0.52 / 0.98 | 4.8 / 9.4 |
| `cr008` | 0.052 | 5.2 / 55.4 | 0.33 / 0.75 | 4.5 / 8.7 |
| `cr009` | 0.047 | 10.4 / 51.2 | 0.50 / 1.33 | 4.7 / 9.4 |

### `gold_denial_mixed`

| vs | score | HP ours / ref | late TRAIN ours / ref | orders ours / ref |
|---|---:|---:|---:|---:|
| `42109365` (CR-005) | 0.021 | 5.0 / 54.2 | 0.26 / 1.32 | 4.2 / 12.3 |
| `cr006` | 0.057 | 11.0 / 56.5 | 0.53 / 1.82 | 5.1 / 12.3 |
| `cr007` | 0.036 | 5.9 / 58.7 | 0.34 / 1.61 | 4.2 / 13.7 |
| `cr008` | 0.000 | 0.0 / 57.7 | 0.04 / 0.28 | 3.7 / 10.5 |
| `cr009` | 0.031 | 5.0 / 54.1 | 0.23 / 1.24 | 4.1 / 12.1 |

### `gold_adaptive_macro`

| vs | score | HP ours / ref | late TRAIN ours / ref | orders ours / ref |
|---|---:|---:|---:|---:|
| `42109365` (CR-005) | 0.172 | 14.7 / 53.7 | 0.50 / 2.21 | 4.3 / 14.5 |
| `cr006` | 0.130 | 15.6 / 57.2 | 0.69 / 2.14 | 5.2 / 13.5 |
| `cr007` | 0.052 | 9.3 / 59.0 | 0.30 / 2.30 | 3.8 / 16.2 |
| `cr008` | 0.047 | 4.9 / 58.6 | 0.16 / 0.72 | 3.7 / 12.2 |
| `cr009` | 0.141 | 12.8 / 54.0 | 0.44 / 1.78 | 4.2 / 14.0 |

## Diagnostic check: CR-007 enemy HP and CR-008 late TRAIN

Aggregating across all four new engines (384 games per reference):

| Reference | our score | our HP (= enemy HP left by ref) | ref HP | ref orders | ref late TRAIN | warn / fault |
|---|---:|---:|---:|---:|---:|---:|
| `42109365` (CR-005) | 0.102 | 15.9 | 52.1 | 12.37 | 2.23 | 0 / 0 |
| `cr006` | 0.109 | 19.5 | 55.3 | 11.46 | 2.12 | 0 / 0 |
| `cr007` | 0.072 | 13.9 | 55.8 | 13.18 | 2.11 | 0 / 0 |
| `cr008` | 0.047 | 8.7 | 55.4 | 10.99 | **1.28** | 0 / 0 |
| `cr009` | 0.086 | 14.7 | 52.0 | 12.15 | 2.08 | 0 / 0 |

* **CR-008 late-TRAIN collapse clearly exposed:** CR-008 averages 1.28
  T181+ TRAIN orders versus 2.23 for CR-005 (−43%) and 10.99 total orders
  versus 12.37, matching the live TAIL decline.
* **CR-007 enemy-HP inflation not reproduced on this panel:** CR-007 retains
  the highest own HP (55.8) and commits the most total orders (13.18), but
  the enemy (our new engine) finishes at 13.9 HP versus 15.9 HP against
  CR-005 — slightly lower, not inflated. This weak panel is dominated by
  our engines' small HP pools, so it does not confirm the live enemy-HP
  inflation signal for CR-007.
* Direct `empress_fortress` vs CR-007 also leaves our HP slightly below the
  CR-005 matchup (29.7 vs 32.2), reinforcing the point.

## Caveats

* `empress_fortress` is honest at **14.6% WDL vs CR-005** on the 48-layout
  dev split (12.5% overall), not 40–60%; an earlier 8-layout tuning subset
  reached ~28%, but that did not hold across the full dev split.
* The three Gold-family engines are distinct, warning-free, and fast but
  currently score 0–17% against the CR-005 reference; they are not yet
  competitive Gold opponents.
* Archer and Giant rates are 0.00 on the dev panel: the `cr009/dev.seeds`
  matchups did not satisfy the engine trigger thresholds (Knight-rush count
  for Archer, 4+ enemy towers for Giant), so those mixed-counter branches
  are implemented but unvalidated statistically.
* All tuning/evaluation used only `cr009/dev.seeds`; no holdout seeds or
  live API calls were made.
