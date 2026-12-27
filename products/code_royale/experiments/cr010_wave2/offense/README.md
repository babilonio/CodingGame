# CR-010 Wave 2 offense · H1/H2 ablation on CR-005

Offline evaluation of the two forensics-ranked single-mechanism hypotheses on
top of release `42109365` (CR-005):

* **H1** — second Knight barracks floor: lower the `bars<2 && income>=9` gate,
  optionally request the second barracks before the third tower, and test the
  `c.sync` cash-hold interaction.
* **H2** — Giant siege trigger vs stacked tower walls: lower the Giant siege
  threshold (`c.giant=2`), lower its income gate (`6 -> 4`), build the Giant
  barracks before the third tower when `hostile.size()>=3`, and test
  `c.save=2`.

Only `products/code_royale/experiments/cr009/dev.seeds` (48 layouts) was used.
The sealed holdout split was never read or generated. Frozen release, control
and Wave-1 files were not modified. All work is offline; no CodinGame API or
network request was made.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Parameterized CR-005 `Player` with the H1/H2 knobs; the untouched release `Player` is used directly for `baseline`. |
| [`eval.cpp`](eval.cpp) | C++17 runner for panel, direct head-to-head, and `empress_fortress` games. |
| [`run_eval.py`](run_eval.py) | Builds the runner, evaluates all 12 named variants, and writes `results.csv` plus ignored per-game raw rows. |
| [`results.csv`](results.csv) | One summary row per named variant with all non-compensatory metrics and PASS flags. |

No `best_candidate.cpp` is emitted: no variant cleared all non-compensatory
checks on the dev panel. The closest guardrail-flag variant (`h2_g2`) is
reported below as exploratory only.

## Variant set (12 named variants, including baseline)

| # | Variant | Mechanism |
| ---: | --- | --- |
| 1 | `baseline` | Exact `42109365.cpp` (CR-005). |
| 2 | `h1_gate6` | H1: `bars<2` second-barracks income gate `9 -> 6`. |
| 3 | `h1_gate6_pre3` | H1: gate `6` and request second barracks before the third tower (`count>=2`). |
| 4 | `h1_gate6_nosync` | H1: gate `6` and disable `c.sync` cash holding. |
| 5 | `h1_gate6_sync120` | H1: gate `6` and only sync-hold when `cash>=120`. |
| 6 | `h2_g2` | H2: Giant siege threshold `c.giant 3 -> 2`. |
| 7 | `h2_g2_inc4` | H2: `c.giant=2` and Giant barracks income gate `6 -> 4`. |
| 8 | `h2_g2_pre3` | H2: `c.giant=2` and Giant barracks before third tower when `hostile>=3`. |
| 9 | `h2_g2_save2` | H2: `c.giant=2` and `c.save=2` for Giant readiness vs Knight training. |
| 10 | `combo_gate6_g2` | H1 `gate6` + H2 `c.giant=2`. |
| 11 | `combo_gate6_g2inc4` | H1 `gate6` + H2 `c.giant=2`, `giantIncome=4`. |
| 12 | `combo_nosync_g2pre3` | H1 `gate6`+`nosync` + H2 `c.giant=2`+`pre3`. |

Baseline equivalence of the parameterized player with default configuration
was checked on 480 dev-panel games (0 decision or outcome differences vs the
unchanged release `Player`).

## Evaluation protocol

Per variant: **1,440 games** = 48 dev layouts × both seats ×
- `cr009/panel.hpp` against `empress`, `rampart`, `grow`, `wall`, `blitz` under
  `royale::liveGold` (250/25/1) and `royale::Profile{250,25,999}` (converged)
  — 480 games per profile;
- direct head-to-head under `liveGold` vs CR-005 (`42109365`), CR-007, CR-008
  and CR-009 — 96 games each;
- independent `empress_fortress` under `liveGold` — 96 games.

Total: 12 variants × 1,440 = **17,280 games**, all with **0 warnings, 0
faults**. Paired gains compare the same `(seed, seat, opponent)` cell against
`baseline`. `worst_subgroup_gain_pp` is the minimum paired gain across the
five opponents, two seats, three initial-HP bands (25–45/50–70/75–100), and
the `empress`/`rampart`/`wall` Empress-proxy aggregate. Late Knight retention
is the ratio of T181+ Knight rates on paired games where both variants reach
T181 (`turns > 180`).

## Results — panel (liveGold / converged)

Panel win rate is points score (win 1, draw 0.5, loss 0) over 480 games.
Gains are percentage points vs CR-005.

| Variant | Live score | Live gain pp | Live CI low pp | Live Empress score | Live Empress gain pp | Live worst subgroup pp | Conv score | Conv gain pp | Conv Empress score | Conv Empress gain pp | Conv worst subgroup pp |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 0.454 | +0.000 | +0.000 | 0.604 | +0.000 | +0.000 | 0.403 | +0.000 | 0.542 | +0.000 | +0.000 |
| `h1_gate6` | 0.478 | +2.396 | -0.521 | 0.583 | -2.083 | -2.083 | 0.432 | +2.917 | 0.589 | +4.688 | -0.521 |
| `h1_gate6_pre3` | 0.447 | -0.729 | -3.958 | 0.552 | -5.208 | -5.208 | 0.460 | +5.729 | 0.646 | +10.417 | -2.083 |
| `h1_gate6_nosync` | 0.472 | +1.771 | -1.250 | 0.594 | -1.042 | -1.667 | 0.427 | +2.396 | 0.573 | +3.125 | -3.125 |
| `h1_gate6_sync120` | 0.472 | +1.771 | -1.250 | 0.594 | -1.042 | -1.667 | 0.425 | +2.188 | 0.573 | +3.125 | -3.125 |
| `h2_g2` | 0.461 | +0.729 | -1.771 | 0.604 | +0.000 | -2.333 | 0.448 | +4.479 | 0.568 | +2.604 | +2.083 |
| `h2_g2_inc4` | 0.468 | +1.354 | -3.021 | 0.677 | +7.292 | -5.208 | 0.457 | +5.417 | 0.615 | +7.292 | +2.083 |
| `h2_g2_pre3` | 0.457 | +0.313 | -2.500 | 0.615 | +1.042 | -4.333 | 0.455 | +5.208 | 0.578 | +3.646 | +0.521 |
| `h2_g2_save2` | 0.421 | -3.333 | -6.354 | 0.583 | -2.083 | -5.729 | 0.392 | -1.146 | 0.542 | +0.000 | -9.375 |
| `combo_gate6_g2` | 0.476 | +2.188 | -0.833 | 0.583 | -2.083 | -2.083 | 0.441 | +3.750 | 0.568 | +2.604 | +1.042 |
| `combo_gate6_g2inc4` | 0.477 | +2.292 | -2.188 | 0.651 | +4.688 | -2.604 | 0.453 | +5.000 | 0.604 | +6.250 | -0.521 |
| `combo_nosync_g2pre3` | 0.474 | +1.979 | -1.667 | 0.604 | +0.000 | -5.333 | 0.453 | +5.000 | 0.573 | +3.125 | +0.521 |

## Results — guardrails and production (panel liveGold unless noted)

`Enemy HP delta` is candidate minus CR-005 enemy terminal HP (negative is
better); PASS requires both overall and Empress ≤ 0.0. `Late-K ratio` is
candidate / CR-005 T181+ Knight rate on paired games both reaching T181;
PASS requires overall ≥ 0.95 and Empress ≥ 0.90.

| Variant | Enemy HP Δ overall | Enemy HP Δ Empress | Conv Enemy HP Δ overall / Emp | Late-K ratio overall | Late-K ratio Empress | Conv Late-K overall / Emp | Early deaths | Late deaths | Knights/game | Giants/game | Guardrail flags |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `baseline` | +0.000 | +0.000 | 0.000 / 0.000 | 1.000 | 1.000 | 1.000 / 1.000 | 12 | 67 | 11.719 | 0.250 | PASS (baseline) |
| `h1_gate6` | -1.098 | -0.156 | +0.281 / +0.698 | 0.922 | 0.947 | 0.915 / 0.908 | 12 | 69 | 11.125 | 0.248 | FAIL (late-K) |
| `h1_gate6_pre3` | -0.921 | +0.500 | -0.383 / -0.125 | 0.923 | 1.021 | 0.928 / 0.903 | 11 | 73 | 11.219 | 0.163 | FAIL (enemy HP; late-K) |
| `h1_gate6_nosync` | -0.810 | +0.021 | +0.315 / +0.677 | 0.943 | 0.975 | 0.921 / 0.931 | 12 | 69 | 11.229 | 0.258 | FAIL (enemy HP; late-K) |
| `h1_gate6_sync120` | -0.823 | +0.021 | +0.335 / +0.677 | 0.943 | 0.975 | 0.921 / 0.931 | 12 | 69 | 11.229 | 0.258 | FAIL (enemy HP; late-K) |
| `h2_g2` | -0.675 | -0.521 | -1.148 / +0.427 | 0.951 | 1.001 | 0.931 / 0.895 | 12 | 70 | 11.225 | 0.313 | **PASS** |
| `h2_g2_inc4` | -1.883 | -1.688 | +0.333 / +2.010 | 0.815 | 0.879 | 0.771 / 0.780 | 11 | 91 | 9.765 | 0.527 | FAIL (late-K) |
| `h2_g2_pre3` | -0.481 | -0.260 | -1.746 / +0.385 | 0.938 | 1.010 | 0.926 / 0.925 | 12 | 72 | 11.165 | 0.327 | FAIL (late-K) |
| `h2_g2_save2` | +1.408 | +0.823 | +1.469 / +2.542 | 1.044 | 1.105 | 0.988 / 0.933 | 12 | 68 | 11.958 | 0.117 | FAIL (enemy HP) |
| `combo_gate6_g2` | -1.650 | -0.021 | -0.492 / +1.010 | 0.900 | 0.939 | 0.871 / 0.879 | 12 | 69 | 10.950 | 0.304 | FAIL (late-K) |
| `combo_gate6_g2inc4` | -1.975 | -0.604 | +0.488 / +1.427 | 0.749 | 0.806 | 0.707 / 0.709 | 11 | 89 | 9.438 | 0.529 | FAIL (late-K) |
| `combo_nosync_g2pre3` | -1.769 | -0.781 | -1.304 / +0.615 | 0.904 | 0.964 | 0.860 / 0.897 | 12 | 70 | 10.942 | 0.308 | FAIL (late-K) |

Only the baseline (trivially) and `h2_g2` clear both reported guardrail
flags. No non-baseline variant reaches the Wave-2 panel gain/floor gates
(+5 pp overall with CI low > 0, Empress score ≥ 0.55 and gain ≥ +3 pp,
worst-subgroup floor ≥ -2 pp): `results.csv` records all five gate booleans
per variant, and none is true for any non-baseline variant.

## Results — direct head-to-head and `empress_fortress` (liveGold)

Head-to-head score is from the variant's perspective over 96 games (48
layouts × both seats). `ef late-TRAIN ratio` is variant T181+ TRAIN request
orders divided by `empress_fortress` T181+ TRAIN request orders;
`vs CR-005` is the paired ratio of variant vs CR-005 own T181+ TRAIN orders
on the same `empress_fortress` games.

| Variant | H2H CR-005 score | H2H CR-007 score | H2H CR-008 score | H2H CR-009 score | `empress_fortress` score | ef late-TRAIN ratio | ef late-TRAIN vs CR-005 | ef Giants/game | ef Knights/game |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 0.500 | 0.354 | 0.307 | 0.448 | 0.854 | 4.185 | 1.000 | 0.177 | 13.083 |
| `h1_gate6` | 0.516 | 0.417 | 0.318 | 0.474 | 0.875 | 3.729 | 0.930 | 0.167 | 12.719 |
| `h1_gate6_pre3` | 0.594 | 0.385 | 0.354 | 0.557 | 0.833 | 3.947 | 0.974 | 0.042 | 13.240 |
| `h1_gate6_nosync` | 0.547 | 0.396 | 0.313 | 0.495 | 0.875 | 3.698 | 0.922 | 0.167 | 12.688 |
| `h1_gate6_sync120` | 0.547 | 0.396 | 0.313 | 0.495 | 0.875 | 3.698 | 0.922 | 0.167 | 12.688 |
| `h2_g2` | 0.542 | 0.375 | 0.328 | 0.484 | 0.854 | 4.106 | 1.003 | 0.208 | 13.010 |
| `h2_g2_inc4` | 0.552 | 0.432 | 0.286 | 0.531 | 0.844 | 3.625 | 0.904 | 0.635 | 11.135 |
| `h2_g2_pre3` | 0.552 | 0.349 | 0.313 | 0.484 | 0.844 | 4.021 | 0.982 | 0.323 | 12.885 |
| `h2_g2_save2` | 0.490 | 0.354 | 0.281 | 0.438 | 0.844 | 4.283 | 1.023 | 0.010 | 13.385 |
| `combo_gate6_g2` | 0.526 | 0.417 | 0.328 | 0.484 | 0.875 | 3.750 | 0.935 | 0.188 | 12.750 |
| `combo_gate6_g2inc4` | 0.536 | 0.406 | 0.281 | 0.510 | 0.854 | 3.327 | 0.847 | 0.646 | 10.865 |
| `combo_nosync_g2pre3` | 0.568 | 0.380 | 0.297 | 0.516 | 0.854 | 3.859 | 0.922 | 0.313 | 12.635 |

## Mechanism verdicts

**H1 (second Knight barracks floor) — reject as standalone.**
Lowering the second-barracks income gate raises overall live panel gain by
+1.77 to +2.40 pp and lowers overall enemy HP by 0.81–1.10, with the largest
head-to-head gain against CR-007 (`+4.2` to `+6.3` pp over baseline 0.354).
However every H1 variant regresses live Empress (`-1.04` to `-5.21` pp) and
misses the late-Knight retention floor (`0.922–0.943` overall vs 0.95; only
`h1_gate6` clears the Empress retention 0.90 floor). Moving the second
barracks ahead of the third tower (`h1_gate6_pre3`) flips the result by
profile: live −0.73 pp, converged +5.73 pp, indicating sensitivity rather
than robust gain. Relaxing `c.sync` helps the worst subgroup slightly but
does not restore late-Knight volume. H1's expected mechanism — more Knight
wave throughput — appears partly at the cost of late-game Knight orders and
Empress conversion.

**H2 (Giant siege trigger vs tower walls) — only `h2_g2` clears the two
reported guardrail flags, but no H2 variant clears the gain gates.**
`h2_g2` keeps enemy HP delta at −0.675 overall / −0.521 vs Empress and
late-Knight retention at 0.951 overall / 1.001 vs Empress, while increasing
Giant orders from 0.250 to 0.313/game; still, its live gain is only +0.729 pp
(CI lower −1.77) and Empress gain is 0.000 pp. Lowering the Giant income gate
to 4 (`h2_g2_inc4`) produces the strongest Empress result (+7.29 pp, Empress
score 0.677, enemy HP −1.69 vs Empress) and largest Giant usage (0.527/game),
but collapses late-Knight retention to 0.815 overall / 0.879 vs Empress and
raises late deaths from 67 to 91. Building the Giant barracks before the
third tower gives only +0.313 pp overall / +1.042 pp Empress with late-K
0.938. `c.save=2` hurts live score and enemy HP. The H2 trade-off is real:
forcing Giant siege conversion drains cash and late Knight training, which
the non-compensatory late-K gate correctly rejects.

**H1 + H2 combinations — reject.**
`combo_gate6_g2` does not add the two mechanisms cleanly (live +2.19 pp,
Empress −2.08 pp, late-K 0.900). `combo_gate6_g2inc4` reaches the best
non-baseline Empress gain (+4.69 pp) and lowest overall enemy HP
(−1.975), but late-K collapses to 0.749 overall / 0.806 vs Empress and late
deaths rise to 89. `combo_nosync_g2pre3` gives +1.98 pp live, 0.00 pp
Empress, late-K 0.904 and worst subgroup −5.33. No combined variant rescues
the late-Knight collapse; combinations are strictly worse on late-K than
their components.

## Verification

Run from the checkout root:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave2/offense/eval.cpp \
  -o build/cr010_wave2/offense/eval
python3 products/code_royale/experiments/cr010_wave2/offense/run_eval.py --workers 8
python3 -m factory.publish hygiene
```

Sanitizer smoke test (all 12 variants, 3 dev seeds, both seats, both panel
profiles and all direct/`empress_fortress` modes; 1,080 games):

```sh
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer \
  -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave2/offense/eval.cpp \
  -o build/cr010_wave2/offense/eval_san
# feed variant/mode/seed/seat/opponent/profile jobs; exit 0, 0 errors,
# 0 warnings, 0 faults
```

All tracked work is confined to
`products/code_royale/experiments/cr010_wave2/offense/`. No frozen control,
release, experiment, or holdout file was touched.
