# CR-010 Wave 3 Integration & Removal Ablation (dev seeds only)

**Status: QUALIFIED ON DEV SEEDS ONLY (`full_a_b1_c`, config 6).** This is an
offline `cr009/dev.seeds` result. No CodinGame API or network calls were made,
no reserved/holdout seeds were read or generated, and no frozen files were
modified. It is not a live release recommendation; reserved-seed qualification
and independent review remain required.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Single C++17 implementation on top of frozen CR-009 with compile-time `CR010_W3I_CONFIG=0..7` selecting the fixed 8 integration/ablation configurations. Config 0 reproduces frozen CR-009 exactly. |
| [`run_integration.py`](run_integration.py) | Offline runner: strict compile, full-matrix control exactness, canonical scorer `--mode screen` for exactly the 8 fixed configs, per-turn latency + deny telemetry probe, ASan/UBSan smoke, and `results.json` + conditional `best_candidate.cpp` generation. |
| [`results.json`](results.json) | Full machine-readable 8-config results: every gate, both profiles, CI bounds, Direct Empress, Empress_v3, Axis 2 H2H, deaths, HP, late-K, production, win retention, worst subgroups, removal-ablation lifts, latency/deny telemetry, and verification records. |
| [`best_candidate.cpp`](best_candidate.cpp) | Standalone `#ifndef LOCAL_ARENA` compilable winner (`full_a_b1_c`, config 6), emitted because it passed all 11 gates and all retained components showed positive removal-ablation lift. |
| `README.md` | This document. |

All build artifacts, generated wrappers, scorecards, ASan binaries, latency
probe, and caches live under ignored `build/cr010_wave3/integration_dev/`.

## Fixed 8-configuration budget

Exactly **8 discrete configurations** were evaluated on `cr009/dev.seeds`
(48 layouts) only; no extra tuning loop was run.

| # | Config | Components | Definition |
| ---: | --- | --- | --- |
| 0 | `cr009_ctrl` | none | exact frozen CR-009 control |
| 1 | `tgeom_c1` | B(c1) | Component B `tower_geom` gated to `count >= 1 && !danger` |
| 2 | `tgeom_c2` | B(c2) | Component B `tower_geom` gated to `count >= 2 && !danger` |
| 3 | `h3_plus_deny` | A + C | removal of B |
| 4 | `h3_plus_tgeom_c1` | A + B(c1) | removal of C |
| 5 | `h3_plus_tgeom_c2` | A + B(c2) | removal of C |
| 6 | `full_a_b1_c` | A + B(c1) + C | full 3-way combo |
| 7 | `full_a_b2_c` | A + B(c2) + C | full 3-way combo |

Component implementations:

* **A (H3, from `track1_h3h5` `h3_3_h5_off_stop_off`):** count enemy Knight
  barracks (`side==1, kind==2, sub==0`); under pressure (`foeKnightBars > 0` or
  nearest enemy Knight `< 650`) lower the second-tower income gate from
  `max(5, c.first)` to `3` and use the track-1 `count==1` branch.
* **B (`tower_geom` from `track3_movement`):** cohesive neutral empty-site
  geometry terms (`near`, tower-count overlap, isolation, edge clearance,
  crowding) applied only to `k==1`, neutral `kind==-1 && side==-1` tower sites,
  gated by `!danger && count >= 1` (c1) or `!danger && count >= 2` (c2), so the
  first/emergency tower selection stays fast and close.
* **C (`deny` from `track4_denial` `deny_bars_priority_r5`):** safe Queen
  `MOVE` denial of exposed enemy Knight barracks/high-rate mines within 5
  turns with strict safe return, exact mode-3 target priorities and cooldowns.

## Evaluation protocol

Each of the 8 configs was scored once by the canonical hardened arena/scorer in
`--mode screen` on `products/code_royale/experiments/cr009/dev.seeds`:

```sh
python3 products/code_royale/experiments/cr010_wave3/integration_dev/run_integration.py --stage score --workers 12
```

which invokes:

```sh
python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
  --mode screen --candidate <generated wrapper> --label <config> \
  --seeds products/code_royale/experiments/cr009/dev.seeds --workers 12
```

`score_candidate.py` defaults already use locked `empress_v3` and exact
arithmetic. Every config ran the full **1,920-game matrix**: Axis 1 = 6
opponents × 48 seeds × 2 seats × 2 profiles, Axis 2 = 4 references × 48 × 2 × 2.

## Full 8-config table

All values are raw unrounded scorer outputs rounded for display only.
`CR5` = baseline CR-005; `CR9` = same-panel `cr009_ctrl`.

| Config | Gates | Gold score | Gold vs CR5 pp (CI lo) | Gold vs CR9 pp | Conv score | Conv vs CR5 pp (CI lo) | Conv vs CR9 pp | Direct Emp gold/conv (gain pp) | Empress_v3 gold/conv | Gold E/L | Conv E/L |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | 10/11 | 0.5590 | +5.90 (+3.82) | +0.00 | 0.5130 | +5.38 (+2.26) | +0.00 | 0.6615/0.5729 (+5.73/+3.12) | 0.7344/0.7604 | 2/64 | 6/61 |
| `tgeom_c1` | 10/11 | 0.5686 | +6.86 (+4.17) | +0.95 | 0.5113 | +5.21 (+1.65) | -0.17 | 0.6667/0.5729 (+6.25/+3.12) | 0.7396/0.7292 | 2/67 | 8/61 |
| `tgeom_c2` | 10/11 | 0.5660 | +6.60 (+4.17) | +0.69 | 0.5017 | +4.25 (+1.04) | -1.13 | 0.6719/0.5521 (+6.77/+1.04) | 0.7500/0.7396 | 2/68 | 8/60 |
| `h3_plus_deny` | 11/11 | 0.5764 | +7.64 (+5.21) | +1.74 | 0.5278 | +6.86 (+3.12) | +1.48 | 0.6458/0.5573 (+4.17/+1.56) | 0.7812/0.7292 | 2/57 | 6/51 |
| `h3_plus_tgeom_c1` | 11/11 | 0.5842 | +8.42 (+5.73) | +2.52 | 0.5278 | +6.86 (+2.95) | +1.48 | 0.6615/0.5781 (+5.73/+3.65) | 0.7969/0.7500 | 2/58 | 8/55 |
| `h3_plus_tgeom_c2` | 11/11 | 0.5764 | +7.64 (+5.03) | +1.74 | 0.5148 | +5.56 (+1.74) | +0.17 | 0.6667/0.5573 (+6.25/+1.56) | 0.7865/0.7396 | 2/58 | 8/54 |
| `full_a_b1_c` | 11/11 | 0.5894 | +8.94 (+6.16) | +3.04 | 0.5321 | +7.29 (+3.39) | +1.91 | 0.6615/0.5781 (+5.73/+3.65) | 0.8073/0.7344 | 2/59 | 8/56 |
| `full_a_b2_c` | 11/11 | 0.5816 | +8.16 (+5.56) | +2.26 | 0.5226 | +6.34 (+2.60) | +0.95 | 0.6667/0.5573 (+6.25/+1.56) | 0.7969/0.7240 | 2/59 | 8/54 |

| Config | Enemy HP Δ vs CR5 gold/conv | Enemy HP Δ vs CR9 gold/conv | Win ret gold/conv | Late-K vs CR5 gold/conv | Late-K vs CR9 gold/conv | Worst subgroup gain gold/conv | Worst enemy-HP subgroup gold/conv |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | -2.40/-2.53 | +0.00/+0.00 | 0.936/0.918 | 1.025/1.045 | 1.000/1.000 | +0.52/+2.08 | +0.57/-0.06 |
| `tgeom_c1` | -2.80/-2.91 | -0.39/-0.37 | 0.914/0.875 | 1.024/1.047 | 0.998/1.002 | +1.04/-1.04 | +0.31/-0.78 |
| `tgeom_c2` | -2.74/-2.81 | -0.34/-0.27 | 0.929/0.883 | 1.019/1.040 | 0.994/0.995 | +2.08/+0.00 | +0.16/-0.76 |
| `h3_plus_deny` | -2.80/-3.37 | -0.40/-0.84 | 0.932/0.879 | 1.049/1.029 | 1.023/0.985 | +4.17/-1.04 | -0.26/-0.12 |
| `h3_plus_tgeom_c1` | -3.01/-3.71 | -0.60/-1.17 | 0.918/0.856 | 1.038/1.036 | 1.012/0.991 | +4.17/+1.04 | +0.67/-0.74 |
| `h3_plus_tgeom_c2` | -2.86/-3.50 | -0.46/-0.97 | 0.925/0.860 | 1.031/1.034 | 1.006/0.989 | +4.69/+0.00 | +0.77/-0.74 |
| `full_a_b1_c` | -3.14/-3.94 | -0.73/-1.40 | 0.921/0.856 | 1.046/1.032 | 1.020/0.987 | +5.21/-0.52 | +0.55/-0.76 |
| `full_a_b2_c` | -2.86/-3.79 | -0.46/-1.25 | 0.929/0.860 | 1.039/1.029 | 1.013/0.985 | +4.69/-1.56 | +0.66/-0.78 |

### Axis 2 direct head-to-head (both profiles)

| Config | Gold vs CR-005 | Gold vs CR-007 (cand/base) | Conv vs CR-005 | Conv vs CR-007 (cand/base) |
| --- | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | 0.5521 | 0.3698 / 0.3542 | 0.5417 | 0.2865 / 0.2500 |
| `tgeom_c1` | 0.5521 | 0.3802 / 0.3542 | 0.5260 | 0.3125 / 0.2500 |
| `tgeom_c2` | 0.5729 | 0.3698 / 0.3542 | 0.5365 | 0.3229 / 0.2500 |
| `h3_plus_deny` | 0.5312 | 0.3802 / 0.3542 | 0.5156 | 0.3073 / 0.2500 |
| `h3_plus_tgeom_c1` | 0.5417 | 0.4010 / 0.3542 | 0.5208 | 0.3177 / 0.2500 |
| `h3_plus_tgeom_c2` | 0.5625 | 0.3906 / 0.3542 | 0.5312 | 0.3385 / 0.2500 |
| `full_a_b1_c` | 0.5312 | 0.3906 / 0.3542 | 0.5208 | 0.3177 / 0.2500 |
| `full_a_b2_c` | 0.5521 | 0.3802 / 0.3542 | 0.5208 | 0.3281 / 0.2500 |

### Production ratios vs CR-005

| Config | Gold mined/batches/knights/contacts | Converged mined/batches/knights/contacts |
| --- | --- | --- |
| `cr009_ctrl` | 1.040 / 1.030 / 1.026 / 1.121 | 1.038 / 1.030 / 1.026 / 1.126 |
| `tgeom_c1` | 1.049 / 1.039 / 1.030 / 1.142 | 1.041 / 1.032 / 1.027 / 1.145 |
| `tgeom_c2` | 1.043 / 1.034 / 1.026 / 1.138 | 1.036 / 1.027 / 1.021 / 1.140 |
| `h3_plus_deny` | 1.052 / 1.042 / 1.038 / 1.142 | 1.045 / 1.037 / 1.031 / 1.168 |
| `h3_plus_tgeom_c1` | 1.059 / 1.049 / 1.040 / 1.153 | 1.043 / 1.032 / 1.026 / 1.184 |
| `h3_plus_tgeom_c2` | 1.055 / 1.045 / 1.036 / 1.145 | 1.041 / 1.030 / 1.024 / 1.174 |
| `full_a_b1_c` | 1.061 / 1.052 / 1.043 / 1.160 | 1.042 / 1.033 / 1.026 / 1.196 |
| `full_a_b2_c` | 1.057 / 1.048 / 1.039 / 1.145 | 1.041 / 1.031 / 1.024 / 1.188 |

### Every canonical gate (11 non-compensatory ANDed gates)

| Config | `overall_gain` | `direct_empress` | `enemy_hp` | `late_knights` | `win_retention` | `survival` | `production` | `subgroups` | `axis2_h2h` | `hygiene` | `matrix_integrity` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `cr009_ctrl` | PASS | PASS | PASS | PASS | PASS | **FAIL** | PASS | PASS | PASS | PASS | PASS |
| `tgeom_c1` | PASS | PASS | PASS | PASS | PASS | **FAIL** | PASS | PASS | PASS | PASS | PASS |
| `tgeom_c2` | PASS | PASS | PASS | PASS | PASS | **FAIL** | PASS | PASS | PASS | PASS | PASS |
| `h3_plus_deny` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `h3_plus_tgeom_c1` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `h3_plus_tgeom_c2` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `full_a_b1_c` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `full_a_b2_c` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |

## Removal-ablation contributions

Lifts are Axis 1 overall paired score differences in pp (positive means the
added component improves the config that keeps the others). The fixed 8-config
budget contains no `(B+C)`-only config, so Component A removal in the full
3-way combo is measured from both `A+B` configs versus their solo-B
counterparts; A+B+C removal of B and C are pure.

| Label | Comparison | Gold pp | Converged pp |
| --- | --- | ---: | ---: |
| `A_with_B1` | `h3_plus_tgeom_c1 - tgeom_c1` | +1.56 | +1.65 |
| `A_with_B2` | `h3_plus_tgeom_c2 - tgeom_c2` | +1.04 | +1.30 |
| `B1_in_full` | `full_a_b1_c - h3_plus_deny` | +1.30 | +0.43 |
| `B2_in_full` | `full_a_b2_c - h3_plus_deny` | +0.52 | -0.52 |
| `C_with_A_B1` | `full_a_b1_c - h3_plus_tgeom_c1` | +0.52 | +0.43 |
| `C_with_A_B2` | `full_a_b2_c - h3_plus_tgeom_c2` | +0.52 | +0.78 |
| `solo_B1_vs_ctrl` | `tgeom_c1 - cr009_ctrl` | +0.95 | -0.17 |
| `solo_B2_vs_ctrl` | `tgeom_c2 - cr009_ctrl` | +0.69 | -1.13 |
| `B1_with_A` | `h3_plus_tgeom_c1 - h3_plus_deny` | +0.78 | +0.00 |
| `B2_with_A` | `h3_plus_tgeom_c2 - h3_plus_deny` | +0.00 | -1.30 |
| `A_C_pair_no_B` | `h3_plus_deny - cr009_ctrl` | +1.74 | +1.48 |

For the chosen `full_a_b1_c`:

* **+A** (removing A from A+B1): **+1.56 pp Gold / +1.65 pp Conv** (also
  positive in the c2 context: +1.04 / +1.30).
* **+B1** (removing B1 from the full 3-way combo): **+1.30 pp Gold / +0.43 pp
  Conv**.
* **+C** (removing C from A+B1): **+0.52 pp Gold / +0.43 pp Conv**.

All three retained components are positive in removal ablation, and
`full_a_b1_c` passes all 11 canonical gates. `full_a_b2_c` also passes all 11
gates, but B2's removal contribution is negative under converged physics
(-0.52 pp), so it is not eligible under the positive-ablation condition.
Therefore `best_candidate.cpp` emits `full_a_b1_c` (config 6).

## Latency and deny telemetry probe

Probe: generated offline gold-profile harness, 48 dev seeds × 2 seats × 2
opponents (`empress_v3` and frozen CR-009) = 192 games/config; wall-clock time
of the actual candidate `play()` call.

| Config | p50 ms | p95 ms | p99 ms | max ms | mean ms | warnings/faults |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | 0.0011 | 0.0290 | 0.0693 | 0.1931 | 0.0072 | 0/0 |
| `tgeom_c1` | 0.0014 | 0.0381 | 0.0968 | 0.6572 | 0.0097 | 0/0 |
| `tgeom_c2` | 0.0014 | 0.0358 | 0.0960 | 0.2161 | 0.0094 | 0/0 |
| `h3_plus_deny` | 0.0015 | 0.0377 | 0.0960 | 0.2181 | 0.0096 | 0/0 |
| `h3_plus_tgeom_c1` | 0.0011 | 0.0289 | 0.0691 | 0.2173 | 0.0072 | 0/0 |
| `h3_plus_tgeom_c2` | 0.0011 | 0.0280 | 0.0689 | 0.1638 | 0.0071 | 0/0 |
| `full_a_b1_c` | 0.0018 | 0.0370 | 0.0950 | 0.2086 | 0.0097 | 0/0 |
| `full_a_b2_c` | 0.0015 | 0.0371 | 0.0968 | 0.2061 | 0.0096 | 0/0 |

All max latencies are far below the 5 ms ceiling. Deny probe counters (same
192-game probe):

| Config | Excursions | Excursion turns | Mine demolitions | Barracks demolitions | Excursion HP lost | Aborts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `h3_plus_deny` | 20 | 76 | 4 | 7 | 0 | 8 |
| `full_a_b1_c` | 23 | 90 | 6 | 7 | 0 | 8 |
| `full_a_b2_c` | 21 | 82 | 5 | 7 | 0 | 8 |

## Verification performed

All commands were run offline from the repository root:

```sh
# Strict C++17 compile of all 8 configs + arena (0 warnings, -Werror)
python3 products/code_royale/experiments/cr010_wave3/integration_dev/run_integration.py --stage strict

# Standalone best_candidate.cpp strict compile
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/integration_dev/best_candidate.cpp \
  -o build/cr010_wave3/integration_dev/best_candidate_check

# Full 1,920-game exact control match vs frozen cr009/candidate.cpp
python3 products/code_royale/experiments/cr010_wave3/integration_dev/run_integration.py --stage ctrl-match

# Canonical scorer screen for exactly the 8 configs (dev.seeds only, defaults empress_v3)
python3 products/code_royale/experiments/cr010_wave3/integration_dev/run_integration.py --stage score --workers 12

# Latency + deny telemetry probe (max < 5 ms)
python3 products/code_royale/experiments/cr010_wave3/integration_dev/run_integration.py --stage latency --workers 8

# ASan/UBSan smoke: 8 configs x 80 rows, 0 sanitizer stderr, 0 warnings/faults
python3 products/code_royale/experiments/cr010_wave3/integration_dev/run_integration.py --stage asan

# Aggregate results + conditional best_candidate.cpp
python3 products/code_royale/experiments/cr010_wave3/integration_dev/run_integration.py --stage results

# Repository hygiene
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed: strict compile clean for all 8 configs, arena, and
`best_candidate.cpp`; `cr009_ctrl` matched frozen CR-009 identically across all
1,920 games; all 8 scorecards completed with 0 warnings/faults and exact
matrices; ASan/UBSan 80/80 rows per config with empty stderr and 0 warnings/0
faults; latency probe max **0.6572 ms** < 5 ms; hygiene `"issues": []` for
working tree and staged files.

## Caveats

* All results are deterministic simulator outputs on `cr009/dev.seeds` only;
  they are not reserved-seed qualification or live-ladder probability
  estimates, and the seal on reserved evaluation remains.
* On this same-panel dev matrix, `cr009_ctrl` and both solo `tgeom` configs
  fail only the `survival` gate (converged late deaths vs CR-005 baseline),
  matching the previously documented same-panel control-audit note. All five
  combined configs containing A clear all 11 gates.
* Gating `tower_geom` preserved Gold early deaths at 2 (vs `tower_geom`'s 7)
  and improved Gold score/late deaths, but converged early deaths remained 8
  (vs `cr009_ctrl` 6, target ≤6) for both c1 and c2. The gating therefore did
  not fully eliminate the converged early-death increase; it is reported
  honestly rather than tuned further under the hard 8-config budget.
* The removal-ablation matrix lacks a `(B+C)`-only configuration, so Component
  A removal is measured in A+B vs B contexts; B and C removals from the full
  combo are exact.
