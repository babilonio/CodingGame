# CR-010 Wave 2 endgame H5/H6 mechanism screen (Worker W2-3)

Offline, dev-only test of the forensics-backed H5 (conditional repeat TOWER
repair/growth cap) and H6 (HP-deficit / late-clock mine-growth cutoff)
hypotheses as surgical edits on top of release `42109365` (CR-005). Frozen
release, experiment, and `dev.seeds`-only constraints were respected: no
frozen files were edited, no holdout seeds were read or generated, and no
network or CodinGame API calls were made.

**Verdict: exploratory, no `best_candidate.cpp`.** Exactly 12 named variants
(baseline + 4 H5 + 4 H6 + 3 H5+H6) were compiled with strict warnings and
evaluated in one deterministic sweep. `h5_trail400stop` is the only
non-baseline variant passing all explicit MUST gates (enemy HP delta ≤ 0,
T181+ Knight retention ≥ 95% / ≥ 90% vs empress, zero warnings/faults) and it
improves panel score, but it fails the full non-compensatory survival check
because late queen deaths rise from 67 to 76. Every H6 variant and every
combined variant fails the explicit MUST retention and/or enemy-HP-delta
gates. All variants remain exploratory.

## Files

* [`variants.hpp`](variants.hpp) — release compiled into isolated namespace
  `base005`; `endgame::Player` forks only the two mechanism regions, with
  baseline flags all off.
* [`eval.cpp`](eval.cpp) — fast C++17 game runner for panel, direct
  head-to-head, and independent `empress_fortress` games.
* [`run_eval.py`](run_eval.py) — strict build, 8-worker runner, paired metric
  aggregation, non-compensatory gate evaluation, writes [`results.csv`](results.csv).
* [`results.csv`](results.csv) — one row per variant with all reported metrics.
* Full per-game raw output is written only under ignored
  `build/cr010_wave2/endgame/raw.csv`.

## Variants and mechanisms

Baseline runs the exact `42109365.cpp` logic (all mechanism flags off). H5
changes only tower repair/growth gating when `!danger && towers >= 3`:

* `h5_prod400`, `h5_prod480`: cap standing/remote tower repair at 400/480
  armor while lacking a 2nd Knight barracks or Giant siege
  (`bars < 2 || (siege && !giants)`).
* `h5_trail400stop`: trailing-in-HP gate after T150 (`own_hp < enemy_hp`);
  cap repair at 400 and stop 4th+ tower construction, redirecting `want` to a
  2nd Knight barracks / Giant barracks / forward barracks.
* `h5_cond400stop`: production-lack OR trailing-HP gate, cap 400 plus the
  same 4th+ tower stop.

H6 suppresses new mine construction and/or standing mine upgrades when
`turn >= 180` and `own_hp <= enemy_hp` (or unconditional at T205), keeping
existing mines and redirecting `want` to a 2nd Knight barracks, Giant
barracks, or forward defensive tower:

* `h6_180_newonly`: T180+ HP-deficit, new mines suppressed only.
* `h6_180_both`: T180+ HP-deficit, new mines and upgrades suppressed.
* `h6_165_both`: T165+ HP-deficit, both suppressed.
* `h6_195_clock205`: T195+ HP-deficit or unconditional T205+, both suppressed.

Combined variants pair the strongest H5 (`h5_trail400stop`) with the H6
variants that least hurt panel outcomes:
`combo_trail400_h6_195clock`, `combo_trail400_h6_180both`, and
`combo_trail400_h6_180new`.

## Evaluation protocol and metric definitions

Dev seeds only: 48 layouts from `products/code_royale/experiments/cr009/dev.seeds`
× both seats = 96 games per opponent. Per variant:

* Panel: 5 scripts (`empress`, `rampart`, `grow`, `wall`, `blitz`) × 2 physics
  (`royale::liveGold` and `royale::Profile{250,25,999}` converged) = 960 games.
* Direct head-to-head under `liveGold` vs `42109365` (CR-005), `cr007`,
  `cr008`, `cr009` = 384 games.
* Independent `cr010_wave1/opponents/independent_opponents.hpp`
  (`empress_fortress`) under `liveGold` = 96 games.
* Total: 1,440 games per variant, **17,280 games**, 0 warnings, 0 faults.

Definitions:

* **Panel score**: win/draw/loss = 1/.5/0; **gain** is the paired mean score
  difference vs baseline on the same `(profile, seed, seat, opponent)`.
  **Worst subgroup gain** is the minimum gold-profile gain over the 5
  opponents, seats, HP bands (25–45, 50–70, 75–100), non-Boss, and all games.
* **Empress score / gain**: gold-profile panel score and paired gain on
  `empress` (converged gain also shown).
* **Enemy HP delta**: paired mean `enemy_hp_variant - enemy_hp_baseline` over
  panel games; `enemy_hp` is the opponent queen's final HP, so negative is
  better. Reported gold and converged, overall and vs `empress`. **MUST ≤ 0.0.**
* **T181+ Knight retention**: exposure-weighted ratio of T181+ Knight
  purchases on paired games where both baseline and variant reach T181:
  `(lateK_var / sum(turns_var-180)) / (lateK_base / sum(turns_base-180))`.
  **MUST ≥ 95% overall and ≥ 90% vs empress.** Reported for gold and converged.
* **T250 HP-limit win rate**: mean score among gold-profile panel games that
  reach T250 with both queens alive (n shown).
* **Early / late deaths**: own queen destroyed at T ≤ 100 / T > 100 across 480
  gold-profile panel games (baseline: 12 early, 67 late).
* **Late mine/tower/barracks counts**: mean T181+ issued `BUILD MINE/TOWER/
  BARRACKS-*` action commands per gold panel game, plus mean final owned site
  counts at game end. Telemetry caution applies: these are issued commands,
  not accepted-construction inference.
* **`empress_fortress` late-TRAIN ratio**: total T181+ `TRAIN` commands
  (commands containing site IDs) of variant / baseline across the 96 games;
  exposure-adjusted ratio divides by late turns played. Late Knight retention
  is the same exposure-weighted Knight-purchase ratio against this opponent.
* **Must gates (`must_gates_pass`)**: clean (0 warnings/faults) + enemy HP
  delta ≤ 0 overall and vs empress on both gold and converged + Knight
  retention ≥ 95% overall and ≥ 90% vs empress on both gold and converged.
* **Full non-compensatory gates (`pass_all`)**: all must gates plus gold panel
  gain > 0, converged gain ≥ 0, empress score ≥ 50%, empress gold gain ≥ 0,
  worst subgroup gain ≥ −2 pp, and early/late deaths no higher than baseline.
  Baseline is the reference and is explicitly not a candidate (`pass_all=0`).

## Results

### Panel, empress, subgroup, and direct head-to-head

| variant | must gates | full gates | Gold score | Gold gain | Conv score | Conv gain | Empress score (G) | Empress gain (G) | Empress gain (C) | Worst subgroup gain | H2H CR-005 | H2H CR-007 | H2H CR-008 | H2H CR-009 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline` | 1 | 0 | 45.42% | +0.00 pp | 40.31% | +0.00 pp | 60.42% | +0.00 pp | +0.00 pp | +0.00 pp | 50.00% | 35.42% | 30.73% | 44.79% |
| `h5_prod400` | 0 | 0 | 41.77% | -3.65 pp | 41.04% | +0.73 pp | 58.85% | -1.56 pp | -3.65 pp | -7.29 pp | 44.79% | 30.21% | 20.31% | 42.71% |
| `h5_prod480` | 0 | 0 | 44.58% | -0.83 pp | 40.31% | +0.00 pp | 55.73% | -4.69 pp | -6.25 pp | -6.25 pp | 42.71% | 28.65% | 16.15% | 38.02% |
| `h5_trail400stop` | 1 | 0 | 47.60% | +2.19 pp | 44.38% | +4.06 pp | 60.42% | +0.00 pp | +3.12 pp | +0.00 pp | 51.04% | 37.50% | 29.69% | 44.79% |
| `h5_cond400stop` | 0 | 0 | 42.71% | -2.71 pp | 40.94% | +0.62 pp | 58.85% | -1.56 pp | -4.69 pp | -6.77 pp | 45.83% | 29.69% | 20.83% | 43.23% |
| `h6_180_newonly` | 0 | 0 | 45.10% | -0.31 pp | 39.48% | -0.83 pp | 61.46% | +1.04 pp | -2.60 pp | -3.12 pp | 52.60% | 36.46% | 32.29% | 48.44% |
| `h6_180_both` | 0 | 0 | 45.31% | -0.10 pp | 39.17% | -1.15 pp | 61.46% | +1.04 pp | -2.60 pp | -2.60 pp | 52.60% | 37.50% | 32.29% | 48.44% |
| `h6_165_both` | 0 | 0 | 44.38% | -1.04 pp | 39.17% | -1.15 pp | 58.33% | -2.08 pp | -4.17 pp | -5.73 pp | 53.12% | 37.50% | 31.25% | 48.96% |
| `h6_195_clock205` | 0 | 0 | 46.98% | +1.56 pp | 40.83% | +0.52 pp | 61.46% | +1.04 pp | -1.04 pp | -1.04 pp | 53.65% | 35.42% | 34.38% | 48.44% |
| `combo_trail400_h6_195clock` | 0 | 0 | 48.96% | +3.54 pp | 43.75% | +3.44 pp | 61.98% | +1.56 pp | +1.56 pp | -0.52 pp | 53.65% | 37.50% | 35.42% | 48.44% |
| `combo_trail400_h6_180both` | 0 | 0 | 46.35% | +0.94 pp | 43.02% | +2.71 pp | 61.98% | +1.56 pp | +0.52 pp | -3.65 pp | 53.12% | 39.58% | 31.77% | 47.92% |
| `combo_trail400_h6_180new` | 0 | 0 | 46.88% | +1.46 pp | 42.92% | +2.60 pp | 61.98% | +1.56 pp | +0.52 pp | -3.65 pp | 53.12% | 38.02% | 31.77% | 47.92% |

### Enemy HP delta, T181+ Knight retention, T250 HP-limit win rate, deaths

| variant | Enemy ΔHP G | Enemy ΔHP Emp G | Enemy ΔHP C | Enemy ΔHP Emp C | Ret G | Ret Emp G | Ret C | Ret Emp C | T250 HP-limit win | Early deaths | Late deaths |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline` | 0.00 | 0.00 | 0.00 | 0.00 | 100.0% | 100.0% | 100.0% | 100.0% | 44.38% (n=329) | 12 | 67 |
| `h5_prod400` | -1.99 | -3.01 | -2.44 | -0.23 | 103.3% | 112.3% | 94.6% | 86.8% | 41.86% (n=307) | 12 | 89 |
| `h5_prod480` | -1.02 | 0.01 | -0.97 | 0.92 | 99.6% | 104.7% | 91.1% | 87.8% | 43.73% (n=327) | 12 | 70 |
| `h5_trail400stop` | -1.77 | -1.22 | -1.88 | -1.04 | 99.6% | 98.8% | 99.9% | 96.5% | 48.10% (n=315) | 12 | 76 |
| `h5_cond400stop` | -2.48 | -3.01 | -2.43 | -0.10 | 101.7% | 112.1% | 94.3% | 88.1% | 42.95% (n=305) | 12 | 89 |
| `h6_180_newonly` | 0.46 | 0.00 | 0.54 | 0.72 | 80.5% | 89.6% | 77.7% | 83.9% | 44.07% (n=337) | 12 | 63 |
| `h6_180_both` | 0.45 | 0.00 | 0.57 | 0.72 | 80.2% | 89.6% | 77.4% | 83.9% | 44.36% (n=337) | 12 | 63 |
| `h6_165_both` | 0.79 | 0.85 | 0.91 | 1.06 | 70.9% | 84.4% | 70.9% | 77.7% | 43.90% (n=344) | 12 | 62 |
| `h6_195_clock205` | 0.06 | 0.23 | 0.78 | 0.06 | 78.5% | 84.8% | 80.4% | 82.1% | 47.17% (n=336) | 12 | 65 |
| `combo_trail400_h6_195clock` | -1.31 | -0.92 | -0.97 | -0.67 | 79.5% | 86.0% | 80.9% | 82.9% | 50.91% (n=328) | 12 | 72 |
| `combo_trail400_h6_180both` | -0.89 | -1.15 | -0.89 | -0.20 | 80.7% | 92.2% | 79.3% | 79.8% | 46.52% (n=330) | 12 | 69 |
| `combo_trail400_h6_180new` | -1.11 | -1.15 | -0.87 | -0.20 | 81.1% | 92.2% | 79.9% | 79.8% | 47.27% (n=330) | 12 | 69 |

### Late build counts, final sites, and `empress_fortress` late TRAIN

| variant | Late MINE builds | Late TOWER builds | Late BARRACKS builds | Late repairs | Final mines | Final towers | Final Knight barracks | Empress_fortress score | Late TRAIN ratio | Exposure-adjusted ratio | Late Knight retention |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline` | 16.74 | 15.41 | 0.96 | 8.50 | 1.84 | 3.22 | 1.18 | 85.42% | 1.000 | 1.000 | 1.000 |
| `h5_prod400` | 15.68 | 13.74 | 0.78 | 7.67 | 1.94 | 3.04 | 1.19 | 69.27% | 0.813 | 0.931 | 0.914 |
| `h5_prod480` | 16.29 | 14.68 | 0.95 | 8.05 | 1.89 | 3.22 | 1.18 | 71.88% | 0.879 | 0.946 | 0.939 |
| `h5_trail400stop` | 16.16 | 13.79 | 1.40 | 7.66 | 1.79 | 3.20 | 1.29 | 84.38% | 0.997 | 1.002 | 0.999 |
| `h5_cond400stop` | 15.43 | 13.52 | 0.95 | 7.54 | 1.93 | 3.02 | 1.25 | 69.27% | 0.813 | 0.931 | 0.914 |
| `h6_180_newonly` | 7.01 | 24.76 | 3.25 | 10.65 | 1.41 | 3.29 | 1.41 | 82.81% | 0.908 | 0.908 | 0.904 |
| `h6_180_both` | 6.99 | 24.79 | 3.28 | 10.66 | 1.42 | 3.29 | 1.41 | 82.81% | 0.908 | 0.908 | 0.904 |
| `h6_165_both` | 7.10 | 25.29 | 3.00 | 10.44 | 1.38 | 3.32 | 1.44 | 82.81% | 0.868 | 0.868 | 0.864 |
| `h6_195_clock205` | 4.49 | 26.98 | 4.02 | 11.54 | 1.27 | 3.31 | 1.48 | 85.42% | 0.797 | 0.797 | 0.794 |
| `combo_trail400_h6_195clock` | 4.52 | 25.04 | 4.51 | 10.41 | 1.30 | 3.37 | 1.59 | 84.38% | 0.803 | 0.806 | 0.805 |
| `combo_trail400_h6_180both` | 7.08 | 22.98 | 3.87 | 9.59 | 1.44 | 3.41 | 1.51 | 83.85% | 0.916 | 0.919 | 0.918 |
| `combo_trail400_h6_180new` | 7.18 | 22.90 | 3.81 | 9.56 | 1.44 | 3.41 | 1.51 | 83.85% | 0.916 | 0.919 | 0.918 |

### Gold-profile paired gains by subgroup

| variant | empress | rampart | grow | wall | blitz | non-Boss | seat 0 | seat 1 | HP 25–45 | HP 50–70 | HP 75–100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline` | +0.00 pp | +0.00 pp | +0.00 pp | +0.00 pp | +0.00 pp | +0.00 pp | +0.00 pp | +0.00 pp | +0.00 pp | +0.00 pp | +0.00 pp |
| `h5_prod400` | -1.56 pp | -2.08 pp | -5.73 pp | -1.56 pp | -7.29 pp | -4.17 pp | -2.71 pp | -4.58 pp | -5.00 pp | -4.67 pp | -1.67 pp |
| `h5_prod480` | -4.69 pp | +5.21 pp | +2.60 pp | -6.25 pp | -1.04 pp | +0.13 pp | -0.21 pp | -1.46 pp | -1.00 pp | -0.67 pp | -0.83 pp |
| `h5_trail400stop` | +0.00 pp | +4.69 pp | +0.52 pp | +1.56 pp | +4.17 pp | +2.73 pp | +0.83 pp | +3.54 pp | +0.67 pp | +2.67 pp | +3.06 pp |
| `h5_cond400stop` | -1.56 pp | -1.04 pp | -6.77 pp | +2.60 pp | -6.77 pp | -2.99 pp | -2.08 pp | -3.33 pp | -3.67 pp | -4.33 pp | -0.56 pp |
| `h6_180_newonly` | +1.04 pp | +2.60 pp | -0.52 pp | -3.12 pp | -1.56 pp | -0.65 pp | -0.42 pp | -0.21 pp | +0.33 pp | +0.00 pp | -1.11 pp |
| `h6_180_both` | +1.04 pp | +3.12 pp | -0.52 pp | -2.60 pp | -1.56 pp | -0.39 pp | -0.21 pp | +0.00 pp | +0.67 pp | +0.33 pp | -1.11 pp |
| `h6_165_both` | -2.08 pp | +3.65 pp | +1.04 pp | -5.73 pp | -2.08 pp | -0.78 pp | -1.25 pp | -0.83 pp | -1.67 pp | -0.67 pp | -0.83 pp |
| `h6_195_clock205` | +1.04 pp | +6.77 pp | -0.52 pp | -1.04 pp | +1.56 pp | +1.69 pp | +0.83 pp | +2.29 pp | +1.00 pp | +2.00 pp | +1.67 pp |
| `combo_trail400_h6_195clock` | +1.56 pp | +9.38 pp | +0.52 pp | -0.52 pp | +6.77 pp | +4.04 pp | +3.33 pp | +3.75 pp | +3.67 pp | +5.33 pp | +1.94 pp |
| `combo_trail400_h6_180both` | +1.56 pp | +3.12 pp | +0.52 pp | -3.65 pp | +3.12 pp | +0.78 pp | +1.46 pp | +0.42 pp | +1.67 pp | +1.33 pp | +0.00 pp |
| `combo_trail400_h6_180new` | +1.56 pp | +4.17 pp | +0.52 pp | -3.65 pp | +4.69 pp | +1.43 pp | +2.50 pp | +0.42 pp | +1.67 pp | +2.67 pp | +0.28 pp |

Baseline reference values: panel gold score 45.42%,
converged 40.31%, empress gold 60.42%,
T250 HP-limit win rate 44.38% (n=329),
empress_fortress score 85.42%.

## Mechanism verdicts against non-compensatory gates

* **H5 trailing-only cap/stop (`h5_trail400stop`) — passes explicit MUST gates,
  fails full gate suite on late deaths.** Enemy HP delta is negative in all
  four checks (overall −1.77 gold / −1.88 converged; empress −1.22 / −1.04),
  late Knight retention is 99.6% overall and 98.8% vs empress in gold (99.9% /
  96.5% converged), warnings/faults are zero, panel gain is +2.19 pp gold /
  +4.06 pp converged, empress score is unchanged at 60.42% (gain +0 / +3.13 pp converged),
  worst subgroup gain is 0.00 pp, T250 HP-limit win rate rises from
  44.38% to 48.10%, late TOWER builds fall 15.41 → 13.79 and late
  BARRACKS builds rise 0.96 → 1.40 while `empress_fortress` late TRAIN ratio is
  0.997. However late deaths rise 67 → 76, the only failed full-suite gate,
  so this variant stays exploratory and no `best_candidate.cpp` is emitted.
* **H5 production-gated caps (`h5_prod400`, `h5_prod480`, `h5_cond400stop`) — fail.**
  They cut enemy HP strongly and show mechanism activity, but regress gold
  panel gain (−3.65 / −0.83 / −2.71 pp), worst subgroup gain (−7.29 / −6.25 /
  −6.77 pp), empress gain (−1.56 / −4.69 / −1.56 pp), late deaths (89 / 70 /
  89), and `empress_fortress` late TRAIN (0.813 / 0.879 / 0.813). `h5_prod480`
  also fails enemy-HP-delta vs empress; `h5_prod400` and `h5_cond400stop`
  additionally fail converged retention. Gating on missing production is
  therefore harmful; conditioning on trailing HP is what works.
* **H6 all thresholds and suppression modes — fail.** All four H6 variants
  fail enemy-HP-delta overall (gold +0.06 to +0.79; converged +0.54 to +0.91)
  and T181+ Knight retention (gold 70.9–80.5% vs 95% required; empress
  84.4–89.6% vs 90% required). The mechanism fires clearly (late MINE builds
  fall 16.74 → 4.49–7.10) but late TOWER builds jump 15.41 → 24.76–26.98,
  late BARRACKS builds rise 0.96 → 3.00–4.02, and lost mine income reduces
  late Knight training, so enemy HP is not reduced. T180 cuts late deaths
  (63 vs 67) and slightly raises empress score, but panel gains are negative
  (−0.31 to −0.10 pp gold); `h6_195_clock205` has positive panel gain
  (+1.56 pp gold / +0.52 pp converged) yet still fails both explicit MUSTs
  (enemy delta positive, retention 78.5%). H6 as implemented is rejected.
* **H5+H6 combinations — fail.** All three combinations still fail the
  explicit retention MUST (gold 79.5–81.1%, empress 86.0–92.2%; converged
  empress 79.7–82.9% for the T180 combos). `combo_trail400_h6_195clock` has
  the best raw panel gain (+3.54 pp gold / +3.44 pp converged), highest
  T250 HP-limit win rate (50.9%), negative enemy HP deltas, and worst
  subgroup −0.52 pp, but H6's income cut drops late Knights to 79.5% — far
  below the 95% gate — and late tower builds remain elevated at 25.04.
  Combining H5 with H6 cannot rescue the H6 economy cutoff.

## Verification

Strict compile (0 warnings):

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave2/endgame/eval.cpp \
  -o build/cr010_wave2/endgame/eval
```

Full dev sweep (17,280 games, 48 dev seeds only, 0 warnings, 0 faults):

```sh
python3 products/code_royale/experiments/cr010_wave2/endgame/run_eval.py --workers 8
```

ASan+UBSan sanitizer build and 720-game smoke sweep across all 12 variants,
both seats, all panel scripts/profiles, 4 head-to-head refs, and
`empress_fortress` (exit 0, 0 sanitizer stderr, 0 warnings, 0 faults):

```sh
g++ -std=c++17 -O1 -g -fno-omit-frame-pointer \
  -fsanitize=address,undefined -fno-sanitize-recover=all \
  -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave2/endgame/eval.cpp \
  -o build/cr010_wave2/endgame/eval_san
```

Hygiene:

```sh
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Both hygiene checks passed with 0 issues.
