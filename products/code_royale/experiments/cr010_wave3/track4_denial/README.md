# CR-010 Wave 3 Track 4 · Queen Economic Denial & Giant Siege Resilience

**Status: EXPLORATORY (no config cleared the advance criterion; no
`best_candidate.cpp` is emitted).**

Offline C++17/Python exploration on top of frozen
`products/code_royale/experiments/cr009/candidate.cpp`. Exactly **8 discrete
configurations** (including the unchanged `cr009_ctrl` control) were evaluated
on the 48 `products/code_royale/experiments/cr009/dev.seeds` layouts with the
canonical Wave-3 scorer in `--mode screen` against the locked
`empress_v3.hpp` proxy. No CodinGame API, network access, reserved seeds or
frozen-file edits were used.

The best denial configuration, `deny_bars_priority_r5`, meets the enemy
training/income reduction, no-survival-regression and zero-direct-Empress
criteria, but its paired economy/fortress gain over CR-009 is only
**+0.69 pp gold / +1.04 pp converged**, below the **≥ +2.0 pp** advance
bar. Adding Giant resilience or the Archer probe regresses the economy/fortress
group, so all configs remain exploratory.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Parameterized CR-009 implementation with compile-time `CR010_T4_DENY` (0–3), `CR010_T4_RESILIENCE` (0/1) and `CR010_T4_ARCHER` (0/1) mechanisms plus embedded mechanism counters. `0/0/0` compiles to exact CR-009 behavior. |
| [`telemetry.cpp`](telemetry.cpp) | Compact offline probe recording denial excursions, accepted mine/barracks demolitions, excursion HP damage, enemy income/Knight-order deltas vs simultaneous CR-009 control, Archer/Giant events, and actions changed vs CR-009 (mirror CR-009 policy on the same observations). Emits JSON. |
| [`run_track.py`](run_track.py) | Strict-compiles all 8 variants, runs the canonical scorer (`--mode screen`, `--empress-header .../empress_v3.hpp --empress-ns cr010_v3 --empress-class EmpressV3 --empress-name empress_v3`), verifies exact control match with frozen CR-009, builds/runs telemetry for all 8 configs, computes paired metrics against `cr009_ctrl`, and writes [`results.json`](results.json). |
| [`results.json`](results.json) | Machine-readable 8-config scorecards, paired-vs-CR-009 metrics, telemetry and advance-criterion verdicts. |
| `README.md` | This document. |

All generated binaries, caches, per-config wrappers, scorecards, telemetry
JSON and ASan smoke artifacts go under the git-ignored
`build/cr010_wave3/track4_denial/` directory.

## Bounded 8 configurations

| Config | Deny | Resilience | Archer | Definition |
| --- | ---: | ---: | ---: | --- |
| `cr009_ctrl` | 0 | 0 | 0 | Unchanged frozen CR-009 control |
| `deny_mines_r3` | 1 | 0 | 0 | Safe exposed enemy mine denial within 3 turns |
| `deny_mines_bars_r4` | 2 | 0 | 0 | Safe exposed enemy mine + Knight barracks denial within 4 turns |
| `deny_bars_priority_r5` | 3 | 0 | 0 | Exposed Knight barracks / high-rate mine priority within 5 turns, strict safe-return |
| `giant_resilience` | 0 | 1 | 0 | Skip doomed-tower repair under active enemy Giant siege + safe fallback tower |
| `archer_vs_giant` | 0 | 0 | 1 | Defensive Archer barracks only on observed enemy Giant/Giant barracks, preserving 80g Knight cash reserve |
| `deny_plus_resilience` | 3 | 1 | 0 | Best denial config (`deny_bars_priority_r5`) + `giant_resilience` |
| `deny_resilience_archer` | 3 | 1 | 1 | `deny_plus_resilience` + `archer_vs_giant` |

### Mechanism details

* **Bounded Queen denial (configs 2–4, 7–8).** Only when `!danger`, at least
  one friendly Tower exists, and no abort cooldown is active. Scans enemy
  mines (all modes) and enemy Knight barracks (`kind==2, sub==0`, modes 2–3)
  whose contact travel is within 3/4/5 turns. Requires the target, contact point
  and Queen route to lie outside every enemy Tower radius + safety buffer
  (40/45/60), the target/route to avoid enemy Knights, and a safe return
  segment to friendly Tower cover (mode 3 is stricter: 4-turn return, 60-unit
  buffer, larger Knight margins). Issues `MOVE` to the target contact; aborts
  immediately with a 4-turn cooldown on enemy-Knight danger or an enemy Tower
  covering the target/route. Normal training and danger evasion are unchanged.
  Mode 3 prioritises Knight barracks about to finish training and high-rate
  mines.
* **Enemy-Giant siege resilience (configs 5, 7–8).** Finds enemy Giants and the
  friendly Tower each targets, forecasts 4 steps of Giant contact damage
  (80/turn) and Tower decay (4/turn); a Tower projected to fall is marked
  doomed. Doomed Towers are excluded from all repair candidates (danger repair,
  evade repair option, local repair, goal repair), the Queen retreats from them,
  and a fallback Tower is scored on safe sites away from enemy Giants and enemy
  Tower range. No effect when no enemy Giants target friendly Towers.
* **Isolated Archer-vs-Giant (configs 6, 8).** Activates only when an enemy
  Giant unit or enemy Giant barracks (`side==1, kind==2, sub==2`) is observed,
  so it has **zero footprint vs Empress/Empress_v3**. Defensive Archer barracks
  are scored near friendly Tower cover and away from enemy Giants. Archer
  training preserves an 80g Knight cash reserve (`cash >= 100 + 80`).

## Results (48 dev seeds × 2 seats × both profiles; paired vs `cr009_ctrl`)

Gate verdict is the full 11-gate Wave-3 screen verdict vs CR-005 under the
`empress_v3` panel (reported for completeness; the track advance criterion is
paired against `cr009_ctrl`). `cr009_ctrl` and `deny_mines_r3` are HOLD solely on
the `survival` gate (converged late deaths +1 vs CR-005, also present in the
unchanged control); all other configs pass all 11 screen gates.

| Config | Gate | Econ/fortress gain vs CR-009 gold / conv (pp) | Overall gold / conv | Direct Empress gold / conv | Empress_v3 gold / conv | Mine/Barracks demolitions (total; Queen in excursion) | Enemy income Δ / Knight-order Δ (both profiles) | HP lost in excursions | Deaths gold E/L, conv E/L | Late-K ratio gold / conv | Advance |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `cr009_ctrl` | HOLD | +0.00 / +0.00 | 0.5590 / 0.5130 | 0.6615 / 0.5729 | 0.7344 / 0.7604 | 2979/7 (0/0) | +0 / +0 | 0 | 2/64, 6/61 | 1.025 / 1.045 | no |
| `deny_mines_r3` | HOLD | +0.35 / +0.00 | 0.5608 / 0.5165 | 0.6615 / 0.5729 | 0.7344 / 0.7604 | 2998/8 (9/0) | -1234 / -14 | 0 | 2/64, 6/61 | 1.028 / 1.045 | no |
| `deny_mines_bars_r4` | PASS | +0.69 / +0.00 | 0.5642 / 0.5148 | 0.6615 / 0.5729 | 0.7448 / 0.7604 | 3002/57 (28/51) | -2211 / -33 | 0 | 2/64, 6/59 | 1.039 / 1.047 | no |
| `deny_bars_priority_r5` | PASS | +0.69 / +1.04 | 0.5660 / 0.5208 | 0.6615 / 0.5729 | 0.7448 / 0.7552 | 3024/65 (21/60) | -3805 / -56 | 0 | 2/64, 6/60 | 1.032 / 1.044 | no |
| `giant_resilience` | PASS | -1.22 / -1.91 | 0.5582 / 0.5026 | 0.6615 / 0.5729 | 0.7344 / 0.7604 | 2977/9 (0/0) | -890 / -13 | 0 | 2/65, 6/59 | 1.020 / 1.040 | no |
| `archer_vs_giant` | PASS | +0.00 / +0.00 | 0.5590 / 0.5122 | 0.6615 / 0.5729 | 0.7344 / 0.7604 | 3003/8 (0/0) | -26 / +2 | 0 | 2/64, 6/59 | 1.021 / 1.031 | no |
| `deny_plus_resilience` | PASS | -0.87 / -1.22 | 0.5634 / 0.5087 | 0.6615 / 0.5729 | 0.7448 / 0.7552 | 3008/62 (21/56) | -4122 / -62 | 0 | 2/66, 6/58 | 1.029 / 1.042 | no |
| `deny_resilience_archer` | PASS | -0.35 / -0.52 | 0.5660 / 0.5130 | 0.6615 / 0.5729 | 0.7448 / 0.7552 | 2996/60 (18/55) | -2042 / -30 | 0 | 2/67, 6/59 | 1.014 / 1.029 | no |

Econ/fortress group = `grow`, `rampart`, `wall`. Direct Empress = the `empress`
panel opponent; Empress_v3 = independent locked `empress_v3` proxy. Demolition
counts and deltas are telemetry totals across both profiles (1152 games/config).

## Mechanism telemetry table (both profiles, 48 seeds × 2 seats × 6 opponents)

| Config | Excursions started | Excursion turns | Accepted mine demol. | Accepted barracks demol. | Queen mine/bar demol. in excursion | Denied gold | Aborts | Enemy income Δ | Enemy Knight orders Δ | Enemy orders Δ | Archer barracks / trained | Archer ready turns / cash≥100 / cash≥180 | Own repairs | Tower builds | Actions changed vs CR-009 | Train changes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | 0 | 0 | 2979 | 7 | 0/0 | 7230 | 0 | +0 | +0 | +0 | 0 / 0 | 0 / 0 / 0 | 43764 | 5148 | 0 | 0 |
| `deny_mines_r3` | 12 | 30 | 2998 | 8 | 9/0 | 7270 | 2 | -1234 | -14 | -14 | 0 / 0 | 0 / 0 / 0 | 43771 | 5150 | 30 | 0 |
| `deny_mines_bars_r4` | 120 | 415 | 3002 | 57 | 28/51 | 7299 | 35 | -2211 | -33 | -29 | 0 / 0 | 0 / 0 / 0 | 43752 | 5157 | 418 | 0 |
| `deny_bars_priority_r5` | 140 | 609 | 3024 | 65 | 21/60 | 7309 | 52 | -3805 | -56 | -54 | 0 / 0 | 0 / 0 / 0 | 43848 | 5170 | 607 | 0 |
| `giant_resilience` | 0 | 0 | 2977 | 9 | 0/0 | 7222 | 0 | -890 | -13 | -15 | 0 / 0 | 0 / 0 / 0 | 43111 | 5211 | 1419 | 0 |
| `archer_vs_giant` | 0 | 0 | 3003 | 8 | 0/0 | 7277 | 0 | -26 | +2 | +1 | 82 / 0 | 4737 / 127 / 0 | 43748 | 5154 | 564 | 0 |
| `deny_plus_resilience` | 134 | 593 | 3008 | 62 | 21/56 | 7285 | 49 | -4122 | -62 | -61 | 0 / 0 | 0 / 0 / 0 | 43151 | 5245 | 2031 | 0 |
| `deny_resilience_archer` | 134 | 585 | 2996 | 60 | 18/55 | 7285 | 48 | -2042 | -30 | -31 | 80 / 0 | 4698 / 127 / 0 | 43079 | 5241 | 2566 | 0 |

### Findings

* **Denial works mechanically but is too small against the economy/fortress
  group.** `deny_bars_priority_r5` started 140 excursions (609 turns), executed
  21 Queen mine demolitions and 60 Queen barracks demolitions during
  excursions, reduced overall enemy income by 3805 and enemy Knight orders by
  56, took **0 HP damage during excursions**, and had zero train changes.
  Against `grow`/`rampart`/`wall` its enemy income fell by 1886 and Knight
  orders by 28, yet the paired score gain was only +0.69 pp gold / +1.04 pp
  converged. Most excursions occur against `blitz`/`empress_v3`; the safer
  economy/fortress opponents expose few reachable structures under the strict
  tower-radius/Knight/return-path checks. Accepted mine demolitions barely move
  over control (3024 vs 2979) because CR-009 Knights already auto-demolish
  exposed mines.
* **Giant resilience trades repairs for fallback towers but costs score.**
  `giant_resilience` changes actions only against Giant-building opponents
  (`grow`, `wall`, `blitz`; zero action changes vs `empress`, `rampart`,
  `empress_v3`), cuts own repairs from 43764 to 43111 and raises tower builds
  from 5148 to 5211, with 0 train changes. It regresses the paired
  economy/fortress group by -1.22 pp gold / -1.91 pp converged, so it does not
  advance alone or combined with denial.
* **Archer ablation has zero footprint vs Empress but the 80g reserve prevents
  all Archer training.** `archer_vs_giant` never builds or acts differently
  against `empress` or `empress_v3` (0 Archer barracks, 0 action changes).
  It builds 82 Archer barracks across Giant-observed matches (`grow`, `wall`,
  `blitz`), but trains **0 Archers**: across 4737 Archer-ready Giant-observed
  observations, gold reached 100 in only 127 turns and never reached the 180g
  threshold needed to spend 100g while preserving an 80g Knight reserve. The
  isolated Archer counter therefore reduces to a barracks-travel footprint and
  cannot demonstrate anti-Giant value under the reserve constraint.
* **Control exactness.** `cr009_ctrl` matched frozen
  `products/code_royale/experiments/cr009/candidate.cpp` on all 1920 arena rows
  (48 seeds × 2 seats × both profiles × (6 panel opponents + 4 Axis-2
  references)); telemetry mirror also recorded 0 actions changed and 0 trains
  changed vs CR-009.

## Verification performed

All commands run from the repository root with relative paths only.

```sh
# Full 8-config scoring + telemetry + paired metrics + exact control verification
python3 products/code_royale/experiments/cr010_wave3/track4_denial/run_track.py \
  --workers 8 --verify-control

# Strict compile (all 8 configs, -Werror; run_track also strict-compiles telemetry)
for cfg in "0 0 0" "1 0 0" "2 0 0" "3 0 0" "0 1 0" "0 0 1" "3 1 0" "3 1 1"; do
  set -- $cfg
  g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
    -DCR010_T4_DENY=$1 -DCR010_T4_RESILIENCE=$2 -DCR010_T4_ARCHER=$3 \
    -x c++ products/code_royale/experiments/cr010_wave3/track4_denial/variants.hpp \
    -o build/cr010_wave3/track4_denial/strict_check
done

# ASan/UBSan smoke across all 8 configs (2 seeds x 2 seats x (6 panel + 4 refs)
# x 2 profiles = 80 games per config): 0 errors, 0 warnings, 0 faults.
# Wrappers are generated under build/cr010_wave3/track4_denial/configs/ by
# run_track.py; compile each with -fsanitize=address,undefined and run the
# 80-job smoke matrix (see build/cr010_wave3/track4_denial/asan/).

# Repository hygiene (zero issues)
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed: strict compiles clean for all 8 configs and telemetry; all 8
scorecards produced in `--mode screen`; `cr009_ctrl` exact match with frozen
CR-009 = `true`; telemetry 8/8 clean; ASan/UBSan 8 × 80 games with empty
stderr and 0 warnings/faults; both hygiene invocations report `"issues": []`.

## Caveats

* Results are deterministic simulator outputs on the 48 `cr009_dev` seeds only;
  no reserved seeds were read or generated and no live claim is made.
* Advance criterion used: paired economy/fortress (`grow`,`rampart`,`wall`) gain
  vs `cr009_ctrl` ≥ +2.0 pp in gold (with non-negative converged), reduced enemy
  training or income, no survival regression (early/late deaths and own HP), and
  zero direct Empress degradation. No config satisfied the ≥ +2.0 pp component.
* The Wave-3 screen verdict for `cr009_ctrl` is HOLD on `survival` against the
  CR-005 baseline under the `empress_v3` panel (converged late deaths 61 vs 60);
  this is a control baseline comparison, not a regression from CR-009.
