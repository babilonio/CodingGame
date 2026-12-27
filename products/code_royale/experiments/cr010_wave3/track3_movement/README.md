# CR-010 Wave 3 Track 3 · Movement destination quality & tower-site geometry

**Status: EXPLORATORY / HOLD.** None of the bounded configurations cleared the
preregistered advance criterion, so no `best_candidate.cpp` was emitted. This
is an offline dev-seed result only: no CodinGame API/network calls were made,
no reserved or holdout seeds were read or generated, and no frozen files were
modified. All evaluation used `products/code_royale/experiments/cr009/dev.seeds`
(48 layouts × 2 seats).

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Source-level extension of frozen `cr009/candidate.cpp` with the 8 bounded configurations selected by `CR010_T3_CONFIG=0..7` (or `Player(Track3Config)`). With config 0 every score expression and tie-break reproduces frozen CR-009 exactly. Also exposes compile-time-gated telemetry counters (`CR010_T3_TELEMETRY`). |
| [`telemetry.cpp`](telemetry.cpp) | Compact offline telemetry + latency probe. Runs all 8 configs on 48 dev layouts × 2 seats × `{empress_v3, cr009 reference}` × gold profile (192 games/config), including a shadow config-0 decision comparison for actions changed vs CR-009. |
| [`run_track.py`](run_track.py) | Reproducible runner: strict compile, full-matrix exact `cr009_ctrl` match, canonical scorer screen for all 8 configs, telemetry, ASan/UBSan smoke, and `results.json` aggregation. |
| [`results.json`](results.json) | Full machine-readable results: all 8 configs, Gold/Converged scores and gains vs CR-005 and CR-009, deaths, Empress, enemy HP, late-K/production, telemetry, latency, advance checks, and verification records. |
| `README.md` | This document. |

`best_candidate.cpp` is absent because no config cleared the advance criterion.
All build artifacts, scorecards, ASan binaries and temporary verification data
live under ignored `build/cr010_wave3/track3_movement/`.

## Bounded 8 configurations

All mechanisms sit strictly on the evasion / tower-site-selection surface;
opening schedule, purchases/training, siege logic, and CR-009 H3/H5 thresholds
are unchanged.

* **Safety-first evade ordering** (`safety_first`): every heading records a
  predicted incoming HP-loss score over the 3-step horizon: `1.0` per predicted
  Knight contact (`dist < 55`) plus approximate enemy-tower shot damage
  (`1 + (sub - dist)/200` inside `sub + 35`). Headings predicted to kill the
  Queen are rejected when any alive heading exists; among alive headings only
  those within the damage tie-band of the minimum predicted loss compete, and
  positioning score breaks ties. Non-tight tie-band is `0.5` HP-loss units
  (does not permit an extra full contact/shot); `full_combo_tight` uses `0.0`.
* **`prod_headings`** (`prod_headings=true`): adds up to 6 targeted headings
  after the 16 rays + stay, aimed at reachable friendly repairable towers
  (`value < 700`, `<= 520`), safe upgradable own mines (`value < cap`, `gold > 0`,
  not in enemy tower range, no threat within 110), and safe neutral build sites
  (active macro target first, then nearest, `<= 560`). Duplicate directions are
  skipped; targeting gets a small progress bonus (`0.4 * progress`, `+8` when
  progress > 1) only inside the safety tie-band.
* **`cover_corner`** (`cover_corner=true`): keeps the CR-009 cover term and adds
  per-step 3-position tower coverage reward (`+12` per covering tower up to 3,
  `+10` extra per overlapping tower up to 2), `-90` per step with zero tower
  coverage, overlapping corridor fire reward/penalty along predicted Knight
  approach positions (`+5` per covering tower, `-12` if a close Knight approach
  has no tower cover), and corner/dead-end penalties (edge < 220 penalized at
  `1.5/unit`, both horizontal and vertical margins < 260 penalized `-110`).
* **`safe_repair`** (`safe_repair=true`): routes the danger-repair decision
  through `evade()` so stationary repair is only selected when its predicted
  HP loss is no greater than the best moving heading (`<= best_moving_loss +
  1e-9`, and not predicted dead while a moving heading is alive). The CR-009
  immediate pre-evade repair shortcut is skipped only for this config so the
  stationary repair option is survival-verified inside `evade()`.
* **`tower_geom`** (`tower_geom=true`): adds neutral empty-site (`kind=-1,
  side=-1`, `k==1`) geometry terms to macro tower-site ranking: nearest
  friendly-tower distance `+0.22 * near` (shorter reinforcement travel),
  `-55` per friendly tower within 650 (up to 3), `-45` per overlapping tower
  within `sub + 260` (up to 2), `+180` if isolated (`near > 700`), edge
  clearance `+1.2 * max(0, 220 - edge)` and crowding penalty `+80 * (tight-1)`
  when two or more sites are within 160.
* **Combinations:** `evade_combo = prod_headings + cover_corner + safe_repair`;
  `full_combo = evade_combo + tower_geom`; `full_combo_tight = full_combo` with
  damage tie-band `0.0`; `cr009_ctrl` has every switch off.

## Evaluation protocol

Every config was scored once with the canonical Wave 3 hardened arena/scorer
using the mandated `empress_v3` independent proxy:

```sh
python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
  --mode screen \
  --candidate build/cr010_wave3/track3_movement/candidates/<config>.cpp \
  --label <config> \
  --seeds products/code_royale/experiments/cr009/dev.seeds \
  --empress-header products/code_royale/experiments/cr010_wave3/empress_v3/empress_v3.hpp \
  --empress-ns cr010_v3 --empress-class EmpressV3 --empress-name empress_v3 \
  --out build/cr010_wave3/track3_movement/scorecards/score_<config>.json \
  --markdown build/cr010_wave3/track3_movement/scorecards/score_<config>.md
```

Each config ran **1,920 games**: axis-1 6 opponents (`empress`, `rampart`,
`grow`, `wall`, `blitz`, `empress_v3`) × 48 seeds × 2 seats × 2 profiles, plus
axis-2 4 references (`cr005`, `cr007`, `cr008`, `cr009`) × 48 × 2 × 2. All
comparisons below use the same-panel `cr009_ctrl` row as the CR-009 reference.

### Main table (canonical full matrix)

| Config | Gold score | Gold vs CR-005 pp | Gold vs CR-009 pp | Gold early/late deaths | Conv score | Conv vs CR-005 pp | Conv vs CR-009 pp | Conv early/late deaths | Empress gold/conv score | Enemy HP Δ vs CR-005 gold/conv | Enemy HP Δ vs CR-009 gold/conv | Late-K vs CR-009 gold/conv | Advance |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `cr009_ctrl` | 0.5590 | +5.90 | +0.00 | 2 / 64 | 0.5130 | +5.38 | +0.00 | 6 / 61 | 0.6615 / 0.5729 | −2.40 / −2.53 | +0.00 / +0.00 | 1.000 / 1.000 | control |
| `prod_headings` | 0.5373 | +3.73 | −2.17 | 6 / 52 | 0.5373 | +7.81 | +2.43 | 4 / 53 | 0.5677 / 0.5208 | −1.43 / −1.94 | +0.97 / +0.60 | 0.979 / 0.938 | HOLD |
| `cover_corner` | 0.5165 | +1.65 | −4.25 | 16 / 60 | 0.4852 | +2.60 | −2.78 | 16 / 67 | 0.5469 / 0.4375 | −3.46 / −1.86 | −1.06 / +0.68 | 1.031 / 0.961 | HOLD |
| `safe_repair` | 0.5729 | +7.29 | +1.39 | 7 / 85 | 0.5469 | +8.77 | +3.39 | 10 / 79 | 0.6667 / 0.6562 | −1.66 / −0.26 | +0.74 / +2.28 | 0.935 / 0.883 | HOLD |
| `tower_geom` | 0.5755 | +7.55 | +1.65 | 7 / 52 | 0.5382 | +7.90 | +2.52 | 10 / 48 | 0.7031 / 0.6094 | −2.88 / −3.76 | −0.48 / −1.22 | 1.003 / 1.016 | HOLD |
| `evade_combo` | 0.5026 | +0.26 | −5.64 | 18 / 78 | 0.5009 | +4.17 | −1.22 | 22 / 80 | 0.5573 / 0.5625 | −0.52 / +0.78 | +1.89 / +3.31 | 0.970 / 0.924 | HOLD |
| `full_combo` | 0.5530 | +5.30 | −0.61 | 23 / 63 | 0.5043 | +4.51 | −0.87 | 31 / 64 | 0.5625 / 0.4844 | −1.61 / +0.11 | +0.80 / +2.64 | 1.033 / 0.966 | HOLD |
| `full_combo_tight` | 0.5547 | +5.47 | −0.43 | 23 / 64 | 0.5035 | +4.43 | −0.95 | 31 / 64 | 0.5625 / 0.4896 | −1.66 / +0.14 | +0.74 / +2.68 | 1.038 / 0.967 | HOLD |

Note: the canonical `cr009_ctrl` row under the mandated `empress_v3` panel
fails the scorer's `survival` gate only by converged late deaths 61 vs CR-005
60 (gold early/late 2/64 is better than CR-005 12/67); all advance comparisons
are against this same-panel `cr009_ctrl`, not the older `empress_v2` control
audit.

### Telemetry & latency (compact probe: 192 games/config, gold)

Telemetry was recorded on 48 dev layouts × 2 seats × `{empress_v3, frozen
cr009}` × gold profile (192 games per config). `avg_tower_cover` is the mean
number of friendly towers covering the selected path's next 3 positions;
zero/overlap rates are over those 3-position samples. Actions changed compares
the enhanced config's action string against a state-aligned shadow CR-009
(config 0) player on the same trajectory; latency is wall-clock `play()` time.

| Config | Evades | Productive picks | Stationary/safe repairs | Avg tower cover | Zero/overlap cover | Corner entries | Probe early/late deaths | Actions changed turns (rate) | p99 ms | max ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | 13,660 | 0 | 958 / 957 | 2.30 | 0.056 / 0.781 | 491 | 2 / 10 | 0 (0.000) | 0.0670 | 0.1621 |
| `prod_headings` | 13,587 | 2,165 | 906 / 904 | 2.27 | 0.062 / 0.766 | 466 | 3 / 14 | 2,182 (0.050) | 0.0785 | 0.1879 |
| `cover_corner` | 14,237 | 0 | 803 / 802 | 2.33 | 0.047 / 0.782 | 236 | 6 / 15 | 5,346 (0.124) | 0.0790 | 0.2114 |
| `safe_repair` | 16,382 | 0 | 2,151 / 2,151 | 2.18 | 0.063 / 0.754 | 631 | 2 / 18 | 1,213 (0.028) | 0.0788 | 0.1925 |
| `tower_geom` | 13,486 | 0 | 1,042 / 1,041 | 2.31 | 0.056 / 0.772 | 405 | 4 / 9 | 336 (0.008) | 0.0691 | 0.1684 |
| `evade_combo` | 16,515 | 2,241 | 1,726 / 1,726 | 2.22 | 0.047 / 0.770 | 284 | 2 / 18 | 8,698 (0.199) | 0.0896 | 0.2328 |
| `full_combo` | 15,811 | 2,246 | 1,759 / 1,758 | 2.25 | 0.051 / 0.765 | 250 | 3 / 17 | 8,464 (0.197) | 0.0888 | 0.2396 |
| `full_combo_tight` | 15,812 | 2,246 | 1,759 / 1,758 | 2.25 | 0.051 / 0.765 | 250 | 3 / 17 | 8,468 (0.197) | 0.0883 | 0.2485 |

All configs kept warnings/faults at 0/0; worst turn latency over the probe was
**0.2485 ms** (`full_combo_tight`) and p99 latency was ≤ **0.0896 ms**, well
below the 5 ms ceiling. The telemetry build includes lightweight counters; the
production candidate build has no telemetry counters.

## Advance criterion verdict

Required all five checks: Gold late deaths ≥ 15% fewer than `cr009_ctrl`, no
early-death increase (gold and converged), Gold overall gain ≥ +2.0 pp vs
`cr009_ctrl`, no reduction in late production (T181+ Knight rate and T181+
TRAIN request rate vs `cr009_ctrl`, both profiles), and no reduction in direct
Empress pressure (Empress score non-negative and enemy HP non-positive vs
`cr009_ctrl`, both profiles).

**Verdict: EXPLORATORY_HOLD — 0/7 non-control configs cleared.** Closest rows:

* `tower_geom` cleared late deaths (Gold 64 → 52, −18.8%), late production
  (Gold 1.003× / Converged 1.016×), and direct Empress pressure (Gold +4.17 pp,
  enemy HP −0.48; Converged +3.65 pp, enemy HP −1.22), but missed Gold gain
  (+1.65 pp < +2.0 pp) and raised early deaths (Gold 2 → 7, Converged 6 → 10).
* `prod_headings` also cut Gold late deaths 64 → 52 (−18.8%) and raised
  Converged score (+2.43 pp), but lost Gold score (−2.17 pp), increased Gold
  early deaths (2 → 6), and reduced late-K/Empress pressure.
* `safe_repair` raised Gold score (+1.39 pp vs CR-009) and converged score
  (+3.39 pp), but Gold late deaths rose 64 → 85, early deaths 2 → 7, and late
  production fell below 1.0×.
* `cover_corner`, `evade_combo`, `full_combo`, and `full_combo_tight` all had
  early-death increases and/or Gold score loss vs `cr009_ctrl`; `full_combo` and
  `full_combo_tight` were nearly identical because the strict zero tie-band
  rarely changed a selection.

Mechanistic reading: productive headings and tower geometry showed directional
late-death reductions, but the corner penalty also penalized the home corner
region and coverage rewards encouraged stationary/hugging choices, producing
early-death increases; routing immediate repairs through `evade()` increased
evade calls and late deaths. These are honest negative dev-seed results, not a
release recommendation.

## Verification performed

All commands were run offline from the repository root:

```sh
# Strict C++17 compile of all 8 config wrappers + telemetry.cpp
python3 products/code_royale/experiments/cr010_wave3/track3_movement/run_track.py --stage strict

# Exact cr009_ctrl match vs frozen cr009/candidate.cpp: full canonical matrix
# (1,920 games each, identical CSV stdout rows)
python3 products/code_royale/experiments/cr010_wave3/track3_movement/run_track.py --stage ctrl-match

# Canonical scorer screen for all 8 configs (empress_v3, dev.seeds only)
python3 products/code_royale/experiments/cr010_wave3/track3_movement/run_track.py --stage score

# Telemetry + latency probe
python3 products/code_royale/experiments/cr010_wave3/track3_movement/run_track.py --stage telemetry

# ASan/UBSan smoke: 8 config arenas x 80 games = 640 games + telemetry probe
python3 products/code_royale/experiments/cr010_wave3/track3_movement/run_track.py --stage asan

# Results aggregation
python3 products/code_royale/experiments/cr010_wave3/track3_movement/run_track.py --stage results

# Repository hygiene
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed: strict compile clean for all 8 configs and telemetry (0 warnings);
`cr009_ctrl` matched frozen CR-009 identically across all 1,920 full-matrix
games; all 8 canonical scorecards completed with 0 warnings/faults and exact
matrices; ASan/UBSan smoke passed 80/80 rows for every config with empty
sanitizer stderr and 0 warnings/faults plus 8 telemetry configs; hygiene
reported 0 issues.
