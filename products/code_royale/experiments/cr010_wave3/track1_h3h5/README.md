# CR-010 Wave 3 Track 1 · Controlled 2×2×2 H3/H5 Factorial on CR-009

Offline, dev-only evaluation of a clean 2×2×2 factorial combining Wave 2
mechanisms **H3** (pressure-gated second-tower income floor) and **H5**
(trailing-HP tower repair cap and 4th-tower stop) on top of frozen
`products/code_royale/experiments/cr009/candidate.cpp` (CR-009). Candidates
were evaluated against qualification baseline `products/code_royale/releases/42109365.cpp`
(CR-005) with the hardened Wave 3 arena and locked `empress_v3`.

No network or CodinGame API calls were made. Only
`products/code_royale/experiments/cr009/dev.seeds` (48 unique layouts) was
read; no reserved/holdout seeds were touched or generated. Frozen files were
not modified. **Exactly 8 discrete configurations** were evaluated; there
were no extra iterations or grid sweeps.

**Verdict: no configuration clears the advance criterion. `best_candidate.cpp`
is deliberately omitted.** Two configs (`h3_3_h5_off_stop_off` and
`h3_3_h5_off_stop_on`) clear all 11 canonical gates and improve on CR-009,
but their incremental Gold Axis 1 gains are only `+1.22 pp` and `+1.13 pp`,
below the mandatory `+1.5 pp` threshold. The largest Gold incremental gain
(`+1.39 pp`, `h3_3_h5_400_stop_on`) raises late deaths and fails
`survival`/`subgroups`.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Parameterized CR-009 source template with three independent switches (`TRACK1_H3_SECOND_GATE`, `TRACK1_H5_REPAIR_CAP`, `TRACK1_H5_STOP4`) and the 8-cell factorial registry/telemetry hooks. Defaults `5 / 0 / 0` reproduce CR-009. |
| [`telemetry.cpp`](telemetry.cpp) | Compact mechanism probe: per-turn branch opportunities, same-state decision diffs vs CR-009, accepted builds, travel, tower losses, trailing/tower recovery. |
| [`run_track.py`](run_track.py) | Generates standalone candidate files in `build/cr010_wave3/track1_h3h5/`, strict-compiles all 8 + telemetry, verifies control identity vs frozen CR-009, runs ASan/UBSan smoke across all 8, scores all 8 with the canonical scorer + `empress_v3`, runs telemetry over the dev panel, writes [`results.json`](results.json). |
| [`results.json`](results.json) | Machine-readable full factorial results, telemetry aggregates, main effects, advance checks, and verification metadata. |
| `best_candidate.cpp` | **Omitted** because no configuration cleared the advance criterion. |

Generated candidate sources, binaries, scorecards, sanitizer builds, and raw
telemetry rows live only under the ignored
`build/cr010_wave3/track1_h3h5/` directory.

## Controlled factorial and mechanisms

All three factors are gated independently on CR-009 (which retains its
persistent 5-HP comeback switch):

* **A — H3 second-tower income gate:** under enemy Knight/barracks pressure
  (an enemy Knight barracks exists, or nearest enemy Knight `< 650`), lower
  the second-tower income gate from `5` (CR-009) to `3`.
* **B — H5 trailing repair cap:** while trailing (`q.hp < enemy.hp`),
  `turn >= 150`, `!danger`, and `towers.size() >= 3`, cap standing routine
  tower repair at `400` (instead of `600`) and remote routine tower-repair
  eligibility at `400` (instead of `650`); CR-009 default is `off`.
* **C — H5 4th-tower stop:** under the same trailing guard, suppress 4th+
  tower expansion after the branch chain (so it cannot override
  danger/siege/barracks branches) and redirect the economy branch to a
  non-tower goal; CR-009 default is `off`.

Factor B and Factor C are cleanly separated as distinct columns, addressing
the Wave 2 finding that H5's repair cap changed many more decisions than the
4th-tower stop.

## Evaluation protocol

* Seeds: `products/code_royale/experiments/cr009/dev.seeds`, 48 layouts × 2
  seats.
* Canonical scorer command (per configuration, 1,920 games each: 1,152 Axis 1
  + 768 Axis 2, cached CR-005 baseline):
  `python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py --mode screen --empress-header products/code_royale/experiments/cr010_wave3/empress_v3/empress_v3.hpp --empress-ns cr010_v3 --empress-class EmpressV3 --empress-name empress_v3 --candidate build/cr010_wave3/track1_h3h5/candidate_<config>.cpp --label <config> --out build/cr010_wave3/track1_h3h5/score_<config>.json --markdown build/cr010_wave3/track1_h3h5/score_<config>.md`.
* Telemetry: full dev panel, 6 opponents (`empress`, `rampart`, `grow`,
  `wall`, `blitz`, `empress_v3`) × 2 profiles × 48 layouts × 2 seats =
  **1,152 games per configuration, 9,216 games total**.
* Incremental metrics vs CR-009 are paired differences on the same dev games:
  Gold/Converged `gain_vs_cr009_pp = gain_vs_CR005(config) − gain_vs_CR005(CR-009 control)`.
  Death deltas are config counts minus control counts.
* Recovery definitions: trailing recovery is turns from the first
  `turn >= 150 && own_hp < enemy_hp` state to the first subsequent
  `own_hp >= enemy_hp` state (or game end if never recovered); tower recovery
  is turns from the first own tower loss to restoration of the pre-loss tower
  count (or game end).

## Full 8-config factorial results

`Early/Late deaths` are zero-HP queen deaths on Axis 1 dev rows; `Δ vs CR-009`
is in parentheses. CR-005 baseline death counts are Gold `12` early / `67`
late and Converged `20` early / `60` late. CR-009 control death counts are
Gold `2 / 64` and Converged `6 / 61`. `Enemy HP Δ` is mean `candidate − CR-005`
(negative is better). `Late-K` is T181+ Knight retention rate vs CR-005
(overall / direct `empress`); canonical threshold is ≥95% overall and ≥90%
per subgroup.

| Config | A gate | B cap | C stop | Gold score | Gold gain vs CR-005 (CI lo) | Gold incr vs CR-009 | Conv score | Conv gain vs CR-005 (CI lo) | Conv incr vs CR-009 | Early deaths G/C (Δ vs CR-009 G/C) | Late deaths G/C (Δ vs CR-009 G/C) | Late-K G/C overall (empress) | Enemy HP Δ G/C (empress G/C) | Canonical gates |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- |
| `h3_5_h5_off_stop_off` | 5 | off | off | 0.5590 | +5.90 (+3.82) | +0.00 | 0.5130 | +5.38 (+2.26) | +0.00 | 2/6 (+0/+0) | 64/61 (+0/+0) | 1.025/1.045 (1.065/1.030) | -2.40/-2.53 (-3.38/-0.94) | HOLD (`survival`) |
| `h3_5_h5_off_stop_on` | 5 | off | on | 0.5616 | +6.16 (+3.73) | +0.26 | 0.5148 | +5.56 (+2.17) | +0.17 | 2/6 (+0/+0) | 66/63 (+2/+2) | 1.026/1.045 (1.069/1.027) | -2.82/-2.84 (-3.45/-1.07) | HOLD (`survival`) |
| `h3_5_h5_400_stop_off` | 5 | 400 | off | 0.5538 | +5.38 (+2.86) | -0.52 | 0.5278 | +6.86 (+3.47) | +1.48 | 2/6 (+0/+0) | 71/69 (+7/+8) | 1.034/1.036 (1.075/1.027) | -2.34/-2.90 (-3.44/-1.57) | HOLD (`survival`) |
| `h3_5_h5_400_stop_on` | 5 | 400 | on | 0.5625 | +6.25 (+3.91) | +0.35 | 0.5312 | +7.20 (+3.73) | +1.82 | 2/6 (+0/+0) | 72/72 (+8/+11) | 1.035/1.043 (1.084/1.032) | -2.95/-3.26 (-3.44/-1.60) | HOLD (`survival`) |
| `h3_3_h5_off_stop_off` | 3 | off | off | 0.5712 | +7.12 (+4.77) | +1.22 | 0.5217 | +6.25 (+2.60) | +0.87 | 2/6 (+0/+0) | 55/52 (-9/-9) | 1.045/1.034 (1.102/1.066) | -2.78/-3.05 (-2.92/-0.81) | **PASS** |
| `h3_3_h5_off_stop_on` | 3 | off | on | 0.5703 | +7.03 (+4.43) | +1.13 | 0.5200 | +6.08 (+2.26) | +0.69 | 2/6 (+0/+0) | 59/56 (-5/-5) | 1.039/1.030 (1.102/1.059) | -3.06/-3.19 (-3.00/-0.88) | **PASS** |
| `h3_3_h5_400_stop_off` | 3 | 400 | off | 0.5694 | +6.94 (+4.08) | +1.04 | 0.5356 | +7.64 (+3.82) | +2.26 | 2/6 (+0/+0) | 61/61 (-3/+0) | 1.058/1.032 (1.120/1.077) | -3.12/-3.34 (-3.70/-1.18) | HOLD (`survival`) |
| `h3_3_h5_400_stop_on` | 3 | 400 | on | 0.5729 | +7.29 (+4.51) | +1.39 | 0.5373 | +7.81 (+3.91) | +2.43 | 2/6 (+0/+0) | 64/64 (+0/+3) | 1.050/1.036 (1.104/1.089) | -3.53/-3.72 (-3.46/-1.28) | HOLD (`survival`, `subgroups`) |

Note: the CR-009 control itself fails the canonical `survival` gate on this
hardened `empress_v3` dev panel solely because Converged late deaths are `61`
vs CR-005 `60` (Gold late deaths improve `67 → 64`, own HP delta is positive
in both profiles, early deaths improve `12 → 2` and `20 → 6`). The advance
criterion therefore required candidates both to avoid increasing deaths vs
CR-009 and to stay ≤ CR-005.

## Mechanism telemetry (dev panel, 1,152 games/config)

Definitions: `h3_gate_window` = count==1 + pressure + income `3..4` (turns
where gate 5→3 newly permits a tower); `h3_triggered` = lowered-gate branch
selected a tower (includes income ≥5 where CR-009 would also select a tower;
actual same-state changed decisions are `action_diffs`). `H5 guard` is
`turn >= 150`, `own_hp < enemy_hp`, `!danger`, `towers >= 3`. `action_diffs`
is per-turn same-state clone comparison against CR-009 config; combined
configs can set multiple branch bits on one differing turn, so A/B/C counts
can sum above the total.

| Config | H3 pressure count=1 turns | H3 gate-window turns | H3 lowered-branch tower turns | H5 guard turns | B standing cand/blocked | B remote cand/blocked | C 4th-tower want/suppressed | Action diffs total (A/B/C) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `h3_5_h5_off_stop_off` | 2335 | 0 | 0 | 26748 | 4147/0 | 57580/0 | 1140/0 | 0 (0/0/0) |
| `h3_5_h5_off_stop_on` | 2347 | 0 | 0 | 26127 | 3944/0 | 57459/0 | 1235/1235 | 950 (0/0/950) |
| `h3_5_h5_400_stop_off` | 2312 | 0 | 0 | 25804 | 6517/4198 | 72938/43719 | 1354/0 | 6690 (0/6690/0) |
| `h3_5_h5_400_stop_on` | 2320 | 0 | 0 | 25081 | 5923/3859 | 70345/42120 | 1421/1421 | 6893 (0/6821/1209) |
| `h3_3_h5_off_stop_off` | 2051 | 635 | 1817 | 27000 | 4245/0 | 58399/0 | 1108/0 | 524 (524/0/0) |
| `h3_3_h5_off_stop_on` | 2059 | 641 | 1821 | 26480 | 4056/0 | 58467/0 | 1211/1211 | 1457 (529/0/928) |
| `h3_3_h5_400_stop_off` | 2038 | 631 | 1819 | 25870 | 6560/4231 | 73248/43394 | 1340/0 | 7297 (519/6778/0) |
| `h3_3_h5_400_stop_on` | 2042 | 634 | 1822 | 25218 | 6001/3904 | 70894/41772 | 1409/1409 | 7525 (522/6933/1181) |

| Config | Accepted builds/game mine/tower/barracks/repairs | Travels/game | Tower losses total | Games with tower loss | Tower recovery mean turns | Trailing games | Trailing recovery mean turns | Telemetry score mean (both profiles) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `h3_5_h5_off_stop_off` | 20.31/4.47/1.68/37.99 | 81.23 | 1363 | 591 | 44.98 | 687 | 68.35 | 0.5360 |
| `h3_5_h5_off_stop_on` | 20.20/4.46/1.76/37.78 | 80.90 | 1363 | 590 | 44.76 | 687 | 67.80 | 0.5382 |
| `h3_5_h5_400_stop_off` | 20.34/4.54/1.70/36.64 | 80.85 | 1415 | 593 | 45.12 | 687 | 68.38 | 0.5408 |
| `h3_5_h5_400_stop_on` | 20.27/4.50/1.77/36.43 | 80.55 | 1419 | 594 | 45.02 | 687 | 67.50 | 0.5469 |
| `h3_3_h5_off_stop_off` | 20.35/4.48/1.69/38.41 | 81.68 | 1326 | 587 | 45.45 | 679 | 68.95 | 0.5464 |
| `h3_3_h5_off_stop_on` | 20.23/4.48/1.77/38.18 | 81.35 | 1328 | 586 | 45.30 | 679 | 68.56 | 0.5451 |
| `h3_3_h5_400_stop_off` | 20.43/4.54/1.70/37.02 | 81.27 | 1372 | 588 | 46.07 | 679 | 68.82 | 0.5525 |
| `h3_3_h5_400_stop_on` | 20.37/4.51/1.78/36.79 | 80.93 | 1374 | 589 | 45.91 | 679 | 68.10 | 0.5551 |

## Factorial main effects (averaged over the other two factors)

| Metric | A (gate 3 − 5) | B (cap 400 − off) | C (stop4 on − off) |
| --- | ---: | ---: | ---: |
| Gold gain vs CR-009 (pp) | +1.172 | -0.087 | +0.347 |
| Converged gain vs CR-009 (pp) | +0.694 | +1.563 | +0.130 |
| Gold late deaths | -8.500 | +6.000 | +2.500 |
| Converged late deaths | -8.000 | +8.500 | +3.000 |
| Gold early deaths | +0.000 | +0.000 | +0.000 |
| Converged early deaths | +0.000 | +0.000 | +0.000 |
| Gold enemy HP Δ vs CR-005 | -0.494 | -0.219 | -0.427 |
| Converged enemy HP Δ vs CR-005 | -0.441 | -0.402 | -0.296 |
| Telemetry action diffs total | +567.500 | +6368.500 | +578.500 |

Interpretation: H3 is the only factor that both improves Gold and reduces
late deaths, but its average `+1.17 pp` Gold effect is below `+1.5 pp` in
every cell; the best H3 cell is `+1.22 pp`. The H5 repair cap (B) is much
more active (≈6.7k changed decisions/config) and helps Converged score
(`+1.56 pp`) and enemy HP, but increases late deaths (`+6.0 / +8.5` average),
so it fails the non-compensatory death requirement. The 4th-tower stop (C) is
also active (`≈950–1,235` suppressed decisions/config) with a small positive
score effect but raises late deaths (`+2.5 / +3.0` average). H3 + H5
combinations do not clear the criterion.

## Advance criterion verdict

Criterion: Gold incremental Axis 1 gain vs CR-009 `≥ +1.5 pp`; Converged
incremental gain `≥ 0`; no increase in early or late deaths vs CR-009 and
`≤ CR-005` (both profiles); full late-K retention (canonical ≥95% overall /
≥90% subgroup gate, plus reported vs CR-009 retention); enemy HP `≤ 0` vs
CR-005.

| Config | Gold incr vs CR-009 | Conv incr vs CR-009 | Death checks | Late-K gate | Enemy HP ≤0 | Advance |
| --- | ---: | ---: | --- | --- | --- | --- |
| `h3_5_h5_off_stop_off` | +0.00 | +0.00 | fails ≤ CR-005 (Conv late 61 > 60) | pass | pass | NO (control) |
| `h3_5_h5_off_stop_on` | +0.26 | +0.17 | fails vs CR-009 (+2/+2) & ≤ CR-005 | pass | pass | NO |
| `h3_5_h5_400_stop_off` | -0.52 | +1.48 | fails vs CR-009 (+7/+8) & ≤ CR-005 | pass | pass | NO |
| `h3_5_h5_400_stop_on` | +0.35 | +1.82 | fails vs CR-009 (+8/+11) & ≤ CR-005 | pass | pass | NO |
| `h3_3_h5_off_stop_off` | +1.22 | +0.87 | pass (−9/−9 late, 0/0 early; ≤ CR-005) | pass | pass | **NO — below +1.5 pp** |
| `h3_3_h5_off_stop_on` | +1.13 | +0.69 | pass (−5/−5 late, 0/0 early; ≤ CR-005) | pass | pass | **NO — below +1.5 pp** |
| `h3_3_h5_400_stop_off` | +1.04 | +2.26 | fails ≤ CR-005 (Conv late 61 > 60) | pass | pass | NO |
| `h3_3_h5_400_stop_on` | +1.39 | +2.43 | fails vs CR-009 (Conv +3) & ≤ CR-005 (64 > 60) | pass | pass | NO |

Thus **zero configurations advance**; no `best_candidate.cpp` is emitted.
The two best honest candidates are the H3-only cells (`h3_3_h5_off_stop_off`
and `h3_3_h5_off_stop_on`), which clear all 11 canonical gates on dev but
remain exploratory and below the `+1.5 pp` Gold incremental bar.

## Verification performed

All commands were run from the repository root with no network access and
only `cr009/dev.seeds`:

```sh
# Generate + strict compile all 8 candidates and telemetry, control identity,
# ASan/UBSan smoke, canonical scorer x8, dev-panel telemetry, results.json
python3 products/code_royale/experiments/cr010_wave3/track1_h3h5/run_track.py --workers 12

# Strict standalone compile (also executed by run_track.py above)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/track1_h3h5/telemetry.cpp \
  -o build/cr010_wave3/track1_h3h5/telemetry
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  build/cr010_wave3/track1_h3h5/candidate_h3_3_h5_off_stop_off.cpp \
  -o build/cr010_wave3/track1_h3h5/candidate_h3_3_h5_off_stop_off

# Repository hygiene
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed:

* Strict `-O2 -Wall -Wextra -Wpedantic -Werror` build clean for all 8
  generated candidates and `telemetry.cpp`.
* CR-009 control candidate (`h3_5_h5_off_stop_off`) vs frozen
  `products/code_royale/experiments/cr009/candidate.cpp`: full 1,920-game dev
  matrix outputs byte-identical; 0 warnings, 0 faults.
* ASan/UBSan smoke: `-O1 -g -fsanitize=address,undefined
  -fno-omit-frame-pointer -Wall -Wextra -Wpedantic -Werror`, 120 games per
  config (960 total) + 64 telemetry games across all 8 configs = 1,024 games,
  0 sanitizer errors, 0 warnings, 0 faults.
* Canonical scorer: exactly 8 configurations scored (`--mode screen`,
  `empress_v3`), all rows validated, 0 warnings, 0 faults on both sides.
* Telemetry: 9,216 dev-panel games, 0 warnings, 0 faults.
* Hygiene (`hygiene` and `hygiene --staged`): 0 issues; no hardcoded user-home
  paths.
