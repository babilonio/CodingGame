# CR-010 Wave 3 W3-I6 · Final Unified Dev Integration & 1-Factor Removal Ablation

**Status: OFFLINE DEV-SEED EVALUATION ONLY (`cr009/dev.seeds`, 48 layouts ×
2 seats × 2 profiles × 10 matchups = 1,920 games/config).** No CodinGame API
or network calls were made, no reserved/holdout seeds were read or generated,
and no frozen file was modified. All build artifacts live under the
git-ignored `build/cr010_wave3/final_dev_ablation/`.

**Outcome caveat:** under the exact mandated mechanisms (including the two
`deny_fixed` safety fixes) and the hardened `manifest-v3` canonical arena,
**no non-control configuration cleared all 11 canonical gates** on the locked
`empress_v3` dev panel. `minus_D` is the strongest early-death-parity
configuration (10/11 gates, only `axis2_h2h` fails in Gold by one draw against
CR-007) and is emitted as the standalone `best_candidate.cpp`. The full
limitation is detailed below.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Parameterized CR-009 source with the fixed `CR010_W3F_CONFIG=0..7` selectors, `#ifndef LOCAL_ARENA` main, and compile-time-gated `CR010_W3F_TELEMETRY` counters. Config 0 reproduces frozen CR-009 exactly. |
| [`telemetry.cpp`](telemetry.cpp) | Full Axis 1 telemetry probe (8 configs × 1,152 games) plus unit checks (`dist(ft, coverPoint) == cover` within `1e-6`, excursion deadline `denyTurns < 5`), contacts/batch, Giant tower hits, denial demolitions, post-excursion HP loss in the 4 turns after excursion end, early/late deaths, action/train changes vs CR-009, and p99/max turn latency. |
| [`run_track.py`](run_track.py) | Reproducible offline runner: strict compile, exact 1,920-row `cr009_ctrl` match vs frozen CR-009, canonical `manifest-v3` scorer `--mode screen` for exactly the 8 configs, telemetry, ASan/UBSan smoke, standalone `best_candidate.cpp` emission + strict compile (with and without `-DLOCAL_ARENA`) + re-score + byte-identical 1,920-row match, and `results.json` aggregation. |
| [`results.json`](results.json) | Full canonical scorecards for all 8 configs (including embedded scorer cards with `manifest.schema == "cr010-wave3-dependency-manifest-v3"`), 1-factor removal ablation, denial safety telemetry, latency, selection checks, standalone SHA-256 + re-score confirmation, and verification records. |
| [`best_candidate.cpp`](best_candidate.cpp) | Standalone self-contained C++17 source (`#ifndef LOCAL_ARENA`, zero local quoted `#include`s) for the fallback-selected `minus_D` config. |
| `README.md` | This report. |

## Fixed 8-configuration budget

| # | Config | Components | Definition |
| ---: | --- | --- | --- |
| 0 | `cr009_ctrl` | none | unchanged frozen CR-009 control |
| 1 | `full_abcd_b50` | A + B50 + C + D | H3 gate 3 + `tower_geom` guard `startHp >= 50 \|\| turn > 100` + `deny_fixed` + `giant_site_tower` |
| 2 | `full_abcd_b40` | A + B40 + C + D | same with `startHp > 40 \|\| turn > 100` boundary variant |
| 3 | `minus_A` | B50 + C + D | removal ablation for A |
| 4 | `minus_B` | A + C + D | removal ablation for B |
| 5 | `minus_C` | A + B50 + D | removal ablation for C |
| 6 | `minus_D` | A + B50 + C | removal ablation for D |
| 7 | `full_abcde_b50` | A + B50 + C + D + E | addition ablation for E (`mine_revisit_gap2`) |

Component definitions implemented exactly:
* **A (`H3=3`)**: pressure (`foeKnightBars > 0` or nearest enemy Knight
  `< 650`) lowers the second-tower income floor `5 -> 3`.
* **B50 / B40 (`tower_geom`)**: exact Track 3 neutral-tower scoring block with
  `startHp = q.hp` stored on `turn == 0`, enabled by
  `startHp >= 50 || turn > 100` (B50) or `startHp > 40 || turn > 100` (B40).
* **C (`deny_fixed`)**: Track 4 `deny_bars_priority_r5` mode 3 with
  `coverPoint = ft + (s - ft) * (cover / fd)` (exact distance `cover` from the
  friendly tower toward the target, fixing the reversed `(fd-cover)/fd` point),
  return-segment safety checked from both target centre and `touchPoint` to
  `coverPoint` (towers and Knights), and the cumulative deadline
  `denyTurns < denyMaxTurns() == 5` before continuing any active excursion
  (abort with `denyCooldown = 4; denyTarget = -1; denyTurns = 0`).
* **D (`giant_site_tower`)**: for `k == 4` on neutral sites with at least one
  hostile tower, replace `dist(s, enemy)` by nearest hostile-tower distance
  under the unchanged weight and `+2000` hostile-tower filter.
* **E (`mine_revisit_gap2`)**: friendly partial mines with `cap - value >= 2`
  and `gold >= 40` compete when `want == 0 && !danger` with
  `score = travel + 0.14*dist(s,home) - 40*(cap - value)`.

## Full 8-config canonical table

Scorer: `products/code_royale/experiments/cr010_wave3/arena/score_candidate.py
--mode screen --seeds products/code_royale/experiments/cr009/dev.seeds`
against CR-005 baseline with locked `empress_v3`; every config manifest is
`cr010-wave3-dependency-manifest-v3`. Values are raw scorer outputs rounded
for display. `vs CR9` is the paired delta vs the same-panel `cr009_ctrl`.
`Late-K` is the T181+ Knight ratio vs CR-009; `Enemy HP Δ` is against CR-005.

| Config | Gate verdict (failed) | Gold overall | Gold vs CR5 pp (CI lo) | Gold vs CR9 pp | Conv overall | Conv vs CR5 pp (CI lo) | Conv vs CR9 pp | Direct Emp G/C | Emp_v3 G/C | Enemy HP Δ G/C | Late-K vs CR9 G/C | Early/Late deaths G ; C |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | HOLD (`survival`) | 0.5590 | +5.90 (+3.82) | +0.00 | 0.5130 | +5.38 (+2.26) | +0.00 | 0.6615 / 0.5729 | 0.7344 / 0.7604 | −2.40 / −2.53 | 1.000 / 1.000 | 2/64 ; 6/61 |
| `full_abcd_b50` | HOLD (`win_retention`) | 0.5634 | +6.34 (+1.56) | +0.43 | 0.5582 | +9.90 (+4.17) | +4.51 | 0.6615 / 0.6615 | 0.7500 / 0.7708 | −3.68 / −4.82 | 1.001 / 0.991 | 2/52 ; 6/42 |
| `full_abcd_b40` | HOLD (`win_retention`) | 0.5634 | +6.34 (+1.56) | +0.43 | 0.5512 | +9.20 (+3.21) | +3.82 | 0.6510 / 0.6615 | 0.7604 / 0.7604 | −3.81 / −4.91 | 1.013 / 1.000 | 2/54 ; 6/42 |
| `minus_A` | HOLD (`late_knights`) | 0.5677 | +6.77 (+1.91) | +0.87 | 0.5443 | +8.51 (+3.39) | +3.12 | 0.7083 / 0.6562 | 0.7240 / 0.7292 | −3.53 / −4.31 | 0.973 / 1.004 | 2/55 ; 6/46 |
| `minus_B` | HOLD (`late_knights`) | 0.5686 | +6.86 (+3.30) | +0.95 | 0.5312 | +7.20 (+2.69) | +1.82 | 0.6510 / 0.6146 | 0.7656 / 0.7292 | −3.43 / −4.13 | 1.013 / 0.960 | 2/62 ; 6/52 |
| `minus_C` | HOLD (`late_knights`, `win_retention`) | 0.5616 | +6.16 (+1.39) | +0.26 | 0.5616 | +10.24 (+5.03) | +4.86 | 0.6615 / 0.6615 | 0.7396 / 0.7917 | −3.63 / −4.76 | 0.996 / 0.996 | 2/48 ; 6/42 |
| `minus_D` | HOLD (`axis2_h2h`) | **0.5799** | **+7.99 (+3.99)** | **+2.08** | 0.5521 | +9.29 (+4.43) | +3.91 | 0.6719 / 0.5990 | 0.7760 / 0.7604 | −3.10 / −4.30 | 1.010 / 1.000 | **2/52 ; 6/44** |
| `full_abcde_b50` | HOLD (`win_retention`, `axis2_h2h`) | 0.5738 | +7.38 (+2.34) | +1.48 | **0.5651** | **+10.59 (+5.03)** | **+5.21** | 0.6615 / 0.6458 | 0.7760 / 0.7812 | −3.80 / −4.64 | 1.006 / 0.998 | 2/49 ; 6/40 |

All configs recorded 0 candidate warnings/faults and 0 opponent
warnings/faults. Every non-control config keeps early deaths at control parity
(Gold 2, Converged 6) and reduces late deaths. The single-gate misses are tiny:
`full_abcd_b50` Gold `win_retention` = 223/280 = 0.7964 (needs 224/280);
`minus_D` Gold `axis2_h2h` vs CR-007 = 0.34375 vs CR-005 baseline 0.35417
(one draw), while its Converged `axis2_h2h` passes.

## Exact 1-factor removal ablation

Deltas are `full − ablated` (positive = component helps). `full` is
`full_abcd_b50` for A/B/C/D and `full_abcde_b50` for E. `early/late Δ` and
`enemy HP Δ` are candidate differences in the component-added direction;
`late-K Δ` is the change in T181+ Knight ratio vs CR-009.

| Factor (comparison) | Gold pp | Conv pp | Gold early/late Δ (full/ablated) | Conv early/late Δ (full/ablated) | Gold enemy HP Δ | Conv enemy HP Δ | Gold late-K Δ (full/ablated) | Conv late-K Δ (full/ablated) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A** `full_abcd_b50 − minus_A` | −0.43 | +1.39 | 0 / −3 (2/2, 52/55) | 0 / −4 (6/6, 42/46) | −0.14 | −0.51 | +0.028 (1.001/0.973) | −0.013 (0.991/1.004) |
| **B50** `full_abcd_b50 − minus_B` | −0.52 | +2.69 | 0 / −10 (2/2, 52/62) | 0 / −10 (6/6, 42/52) | −0.24 | −0.68 | −0.012 (1.001/1.013) | +0.031 (0.991/0.960) |
| **B40 sensitivity** `full_abcd_b40 − minus_B` | −0.52 | +2.00 | 0 / −8 (2/2, 54/62) | 0 / −10 (6/6, 42/52) | −0.37 | −0.78 | 0.000 (1.013/1.013) | +0.040 (1.000/0.960) |
| **C** `full_abcd_b50 − minus_C` | +0.17 | −0.35 | 0 / +4 (2/2, 52/48) | 0 / 0 (6/6, 42/42) | −0.04 | −0.06 | +0.005 (1.001/0.996) | −0.005 (0.991/0.996) |
| **D** `full_abcd_b50 − minus_D` | −1.65 | +0.61 | 0 / 0 (2/2, 52/52) | 0 / −2 (6/6, 42/44) | −0.57 | −0.52 | −0.009 (1.001/1.010) | −0.010 (0.991/1.000) |
| **E** `full_abcde_b50 − full_abcd_b50` | **+1.04** | **+0.69** | 0 / −3 (2/2, 49/52) | 0 / −2 (6/6, 40/42) | −0.13 | +0.18 | +0.006 (1.006/1.001) | +0.007 (0.998/0.991) |

**Interpretation:** E is the only factor with positive removal lift in both
profiles. D has a strongly negative Gold lift (−1.65 pp) despite a positive
Converged lift (+0.61 pp), and removing D yields the stronger Gold candidate
`minus_D`. B50 and A trade Gold for Converged; C is Gold-slightly-positive
but Converged-negative. Because no single-factor lift is strictly positive
in both profiles (except E, which is only present in a 2-failure config), no
configuration satisfies the strict "every included component justified"
condition.

## Denial safety proof (`deny_fixed`)

* **Correct return-boundary point:** `denyCoverPoint` uses
  `f = cover / fd` and the telemetry unit test checks 4 geometries for
  `|dist(ft, coverPoint) − cover| <= 1e-6`; result: **4/4 passed, max abs
  error 0.0** (the old `(fd−cover)/fd` formula fails these cases). Return
  segments are checked from `touchPoint` to `coverPoint` for both hostile
  towers (`segmentSafe`) and hostile Knights (`segmentKnightSafe`), alongside
  centre-point checks.
* **Cumulative excursion deadline:** `denyMaxTurns() == 5`,
  `denyCanContinue(t)` is true for `t = 0..4` and false for `t >= 5`; observed
  maximum consecutive denial moves is **5** across all configurations, never
  exceeding the cap. Per-config `max_excursion_turns`: `cr009_ctrl` 0,
  `full_abcd_b50` 5, `full_abcd_b40` 5, `minus_A` 5, `minus_B` 5, `minus_C` 0,
  `minus_D` 5, `full_abcde_b50` 5.
* **Denial activity and post-excursion HP check** (both profiles, 1,152 games
  per config):

| Config | Excursions / turns | Max excursion turns | Mine / barracks demolitions | HP lost in excursions | Post-excursion HP lost (4-turn window, windows with loss) | Actions changed vs CR-009 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | 0 / 0 | 0 | 0 / 0 | 0 | 0 (0) | 0 |
| `full_abcd_b50` | 180 / 654 | 5 | 20 / 46 | 0 | 93 (30) | 4,511 |
| `full_abcd_b40` | 183 / 665 | 5 | 20 / 47 | 0 | 84 (29) | 4,734 |
| `minus_A` | 165 / 581 | 5 | 15 / 43 | 0 | 97 (27) | 3,690 |
| `minus_B` | 175 / 636 | 5 | 19 / 49 | 0 | 89 (28) | 3,147 |
| `minus_C` | 0 / 0 | 0 | 0 / 0 | 0 | 0 (0) | 3,863 |
| `minus_D` | 158 / 559 | 5 | 20 / 39 | 0 | 102 (30) | 2,253 |
| `full_abcde_b50` | 182 / 647 | 5 | 20 / 45 | 0 | 99 (33) | 6,088 |

Zero Queen HP was lost during denial excursions in every config. The
post-excursion check counts HP loss observed in the 4 turns after an excursion
ends; this captures later combat damage after returning near the Queen and is
reported per config in `results.json`.

## Additional mechanism telemetry and latency

Both profiles, 48 dev layouts × 2 seats × 6 opponents = 1,152 games/config.
`contacts/batch = knight contacts / completed batches`. Latency is thread CPU
time per candidate `play()` call (`CLOCK_THREAD_CPUTIME_ID`).

| Config | Contacts / batch | Giant tower hits | Latency p99 ms | Latency max ms |
| --- | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | 1.802 | 9,429 | 0.0820 | 0.2136 |
| `full_abcd_b50` | 1.886 | 11,836 | 0.0773 | 0.3421 |
| `full_abcd_b40` | 1.889 | 12,022 | 0.0772 | 0.1906 |
| `minus_A` | 1.874 | 11,475 | 0.0779 | 0.1880 |
| `minus_B` | 1.910 | 10,757 | 0.0816 | 0.2238 |
| `minus_C` | 1.881 | 11,952 | 0.0765 | 0.2889 |
| `minus_D` | 1.830 | 10,958 | 0.0767 | 0.3394 |
| `full_abcde_b50` | 1.874 | 12,002 | 0.0776 | 0.3254 |

Worst observed turn latency is **0.3421 ms** (p99 0.0820 ms), well below the
5 ms ceiling. All 8 configs recorded 0 warnings/faults and 0 opponent
warnings/faults.

## Standalone `best_candidate.cpp`

* **Selection:** no config cleared all 11 canonical gates; `minus_D`
  (config 6: A + B50 + C) is selected by the documented fallback: highest
  Axis-1 Gold overall score among early-death-parity configs (0.5799, +7.99
  pp vs CR-005 / +2.08 pp vs CR-009; Converged 0.5521, +9.29 pp), 10/11 gates
  passed, with only `axis2_h2h` failing in Gold by one draw. It is also the
  cleaner ablated subset after removing D, whose 1-factor Gold lift is
  −1.65 pp. `full_abcde_b50` has the highest Converged score (0.5651) and
  positive E lift but fails two gates (`win_retention`, `axis2_h2h`).
* **SHA-256:** `62d377ea489bf2b3422eb4450038a3b0b6fdfe77b832e25f364bc05418305650`
* **Self-contained:** single C++17 translation unit, `#ifndef LOCAL_ARENA`
  main, **0 local quoted includes**. Strict-compiles cleanly both with and
  without `-DLOCAL_ARENA`.
* **Standalone re-score:** direct canonical `score_candidate.py --mode screen`
  run reproduces identical metrics and verdict (normalized payload excluding
  `candidate`/`manifest` hashes both
  `6f387786d3e1869326c0931226744ea3836b841dc3749412f24f1bac94e8554f`,
  verdict `HOLD`, failed `axis2_h2h`). Full 1,920-row arena output is
  byte-identical between the selected wrapper and standalone source
  (`sha256` `79958dff01f7e02d92dc2a6ecf1782263cd61053070858ab7fd4560eff51443d`
  for both).

## Verification performed

All commands were run offline from the repository root, using only
`products/code_royale/experiments/cr009/dev.seeds`:

```sh
python3 products/code_royale/experiments/cr010_wave3/final_dev_ablation/run_track.py --stage strict
python3 products/code_royale/experiments/cr010_wave3/final_dev_ablation/run_track.py --stage ctrl-match
python3 products/code_royale/experiments/cr010_wave3/final_dev_ablation/run_track.py --stage score --workers 12
python3 products/code_royale/experiments/cr010_wave3/final_dev_ablation/run_track.py --stage telemetry
python3 products/code_royale/experiments/cr010_wave3/final_dev_ablation/run_track.py --stage asan
python3 products/code_royale/experiments/cr010_wave3/final_dev_ablation/run_track.py --stage results --workers 12
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed:
* Strict `g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror` compile clean
  for all 8 config wrappers, `telemetry.cpp`, and standalone
  `best_candidate.cpp` with and without `-DLOCAL_ARENA` (0 warnings).
* `cr009_ctrl` matched frozen CR-009 byte-identically across **1,920 rows**
  (`sha256` `5acca7e5cee41fd18edc060457ff830e156ca6d132fa6440efb1b0a5f4b67fd2`
  for both binaries).
* Canonical scorecards for all 8 configs have
  `manifest.schema == "cr010-wave3-dependency-manifest-v3"` and 1,920 rows;
  telemetry unit checks pass (`cover_point` 4/4, max error 0.0;
  excursion deadline `denyMaxTurns=5`, `max_excursion_turns=5 <= 5`).
* ASan+UBSan smoke: 8 config arenas × 80 rows = 640 rows plus standalone
  `best_candidate.cpp` × 80 rows plus ASan telemetry probe (8 configs), all
  exit 0 with empty sanitizer stderr, 0 warnings, 0 faults.
* Maximum turn latency **0.3421 ms** (`< 5 ms`).
* `python3 -m factory.publish hygiene` and `hygiene --staged`: `"issues": []`.

## Caveats

* Offline dev-seed simulator results only; deterministic simulator outputs
  are not live-ladder probability estimates, and reserved-seed qualification
  + independent review remain required.
* The sealed 320-layout reserved qualification was not read or evaluated.
* No configuration passed all 11 canonical gates on `cr009/dev.seeds` with
  the locked `empress_v3` panel under the exact mandated mechanisms; several
  misses are single-game margins. The emitted `minus_D` standalone is
  therefore an explicit fallback selection (`all_11_gates_passed: false`,
  failed `axis2_h2h` Gold by one draw), not a PASS recommendation.
* `post_excursion_hp_lost` is observed Queen HP loss during the 4 turns after
  an excursion ends and includes subsequent combat damage; it is not solely
  return-path damage. In-excursion HP loss was 0 for every config.
* Telemetry counters are compiled only under `CR010_W3F_TELEMETRY`; production
  candidates contain no telemetry counters or side effects.
