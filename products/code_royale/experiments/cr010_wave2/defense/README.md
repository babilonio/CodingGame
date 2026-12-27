# CR-010 Wave 2 · Defense H3/H4 sweep

Offline-only test of the forensics-backed **H3** (conditional defensive tower
floor under enemy Knight/barracks pressure) and **H4** (dodge `MOVE`/`WAIT`
streak budget / threat-exit) mechanisms on top of CR-005 release `42109365`.
No network or CodinGame API calls were made. All tuning, selection and
reporting used only `cr009/dev.seeds` (48 layouts); no holdout seed was
generated, read or spent. Frozen controls and earlier experiments were not
modified.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Source-level CR-005 copy with bounded gated H3/H4 switches and the 12-variant registry. Empty switches reproduce `42109365.cpp` exactly. |
| [`eval.cpp`](eval.cpp) | C++17 evaluation harness for panel scripts (two profiles), direct references and `empress_fortress`. |
| [`run_eval.py`](run_eval.py) | Strict build, parallel dev-only runner and non-compensatory summary generator. |
| [`results.csv`](results.csv) | One row per variant with every required aggregate metric. |
| [`best_candidate.cpp`](best_candidate.cpp) | Standalone `h3_floor2_inc3` implementation, included only because it cleared the non-compensatory checks below; still exploratory, not a release recommendation. |

Transient raw rows, binaries and sanitizer output stay under ignored
`build/cr010_wave2/defense/`.

## Bounded 12-variant set

All 12 unique named variants (including `baseline`) were evaluated through the
same runner; the three combined rows pair the strongest H3 mechanism from the
H3/H4 screen with the three least-regressing H4 mechanisms.

| Variant | Mechanism |
| --- | --- |
| `baseline` | Exact `42109365.cpp` (CR-005), driven directly from the frozen release. |
| `h3_floor2_inc2` | Under enemy Knight pressure (enemy Knight barracks exists, or nearest Knight < 650), lower the 2nd-tower income gate from `5` to `2`. |
| `h3_floor2_inc3` | Same conditional 2nd-tower floor, income gate `5 → 3`. |
| `h3_floor3_inc3` | Under pressure, lower both 2nd- and 3rd-tower income gates from `5` to `3` (tower floor 3). |
| `h3_danger2_220` | Under pressure, `towers < 2` and `danger` with `nearest > 220`, skip passive `evade()` and pursue the tower build/repair step. |
| `h4_ignore_weak2` | With `>= 2` own towers, ignore weak Knights (`hp <= 4`) when computing danger / threat distance. |
| `h4_compact350` | With `>= 2` own towers, shrink the danger radius `420 → 350`. |
| `h4_cap4_180` | Track consecutive evade `MOVE`/`WAIT` turns; after `4` consecutive turns with `nearest > 180`, break the streak with a productive goal build/repair step. |
| `h4_cap6_180` | Same dodge streak cap at `6` consecutive evade turns. |
| `h3h4_floor2_cap6` | Combine `h3_floor2_inc3` + `h4_cap6_180`. |
| `h3h4_floor2_cap4` | Combine `h3_floor2_inc3` + `h4_cap4_180`. |
| `h3h4_floor2_ignoreweak2` | Combine `h3_floor2_inc3` + `h4_ignore_weak2`. |

## Evaluation protocol

Per variant: **1,440 games = 17,280 total**.

* **Panel liveGold (`royale::liveGold`, 250 turns, Knight HP 25, birthPasses 1):**
  48 dev layouts × 2 seats × 5 scripts (`empress`, `rampart`, `grow`, `wall`,
  `blitz`) = 480 games. `wall`/`blitz` use `panel::Opponent`; the other three
  use `ring::Opponent`, matching `cr009/arena.cpp`.
* **Panel converged (`royale::Profile{250,25,999}`):** same 480 games.
* **Direct head-to-head liveGold:** 48 × 2 × 4 references = 384 games (96 each
  vs `42109365`/CR-005, `cr007`, `cr008`, `cr009`).
* **Independent liveGold:** 48 × 2 = 96 games vs `empress_fortress` from
  `cr010_wave1/opponents/independent_opponents.hpp`.

Metric definitions:

* `panel_gain_pp_*` = paired mean `score(candidate) - score(CR-005)` on the
  same `(seed, seat, opponent)` game × 100. Score is 1/0.5/0 for W/D/L.
* `worst_subgroup_gain_pp_*` = minimum paired gain over the 5 panel opponents,
  both seats and the three initial-HP bands (25–45, 50–70, 75–100).
* `enemy_hp_delta_*` = paired mean terminal **enemy** queen HP of the variant
  minus CR-005 on matched games. Positive means the opponent survives with more
  HP, i.e. offensive pressure was traded away. Lower is better.
* `late_k_ratio_*` = paired T181+ Knight purchases per exposed turn
  (`turns > 180` on both games), candidate rate / CR-005 rate.
* `empress_fortress_late_*_ratio` = same ratio in the `empress_fortress`
  matchup, for Knight purchases and for T181+ TRAIN site-ID requests.
* Early/late deaths, MOVE streak and `empress_fortress` columns are over the
  480 liveGold panel games for that variant; MOVE streak is the mean/max over
  games of each game's longest consecutive `MOVE` action run. Baseline values:
  early 12, late 67, MOVE streak 12.96 / 56.

### Non-compensatory checks

The two MUST checks from the brief are applied to **both** profiles:
enemy terminal HP delta `<= 0.0` overall and vs `empress`, and T181+ Knight
retention `>= 0.95` overall and `>= 0.90` vs `empress`. `MUST gates` in the
table is PASS only when all of those hold (`enemy_hp_ok` and `late_k_ok` in
`results.csv`). `baseline` is the reference and trivially passes.

### Panel results and MUST gates

| variant | gold gain pp | conv gain pp | gold emp gain pp | conv emp gain pp | worst gold sub pp | worst conv sub pp | eHP gold | eHP emp gold | eHP conv | eHP emp conv | lateK gold | lateK emp gold | lateK conv | lateK emp conv | MUST gates |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `baseline` | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | PASS |
| `h3_floor2_inc2` | 0.625000 | 1.562500 | 0.000000 | 0.000000 | -1.041667 | -1.111111 | -0.472917 | -0.583333 | -0.462500 | 0.083333 | 1.030319 | 1.059691 | 0.995206 | 1.026981 | FAIL |
| `h3_floor2_inc3` | 0.208333 | 1.875000 | -1.041667 | 0.520833 | -1.041667 | 0.277778 | -0.493750 | -0.145833 | -0.491667 | -0.468750 | 1.033099 | 1.065547 | 1.010824 | 1.051145 | PASS |
| `h3_floor3_inc3` | 0.520833 | 1.354167 | -2.604167 | 0.520833 | -4.666667 | -1.333333 | -0.008333 | 0.572917 | 1.379167 | 1.416667 | 0.997191 | 1.112436 | 0.917403 | 0.820303 | FAIL |
| `h3_danger2_220` | -9.375000 | -5.625000 | -8.333333 | -5.208333 | -15.333333 | -10.416667 | 0.383333 | -1.812500 | 0.312500 | 1.322917 | 0.975418 | 0.950507 | 0.959420 | 0.931299 | FAIL |
| `h4_ignore_weak2` | -4.687500 | 0.520833 | -6.770833 | -8.333333 | -9.375000 | -8.333333 | -1.354167 | -2.833333 | -0.727083 | 1.302083 | 1.063683 | 1.112240 | 1.005414 | 0.978395 | FAIL |
| `h4_compact350` | -4.479167 | -2.395833 | -11.979167 | -3.645833 | -11.979167 | -7.812500 | -1.250000 | -0.770833 | 0.150000 | 1.437500 | 1.064024 | 1.003975 | 0.956737 | 0.978522 | FAIL |
| `h4_cap4_180` | -6.145833 | -2.291667 | -10.937500 | -1.562500 | -11.666667 | -10.937500 | -0.072917 | -0.239583 | -0.277083 | -0.135417 | 1.068515 | 1.102406 | 0.983295 | 0.982106 | PASS |
| `h4_cap6_180` | -2.083333 | 2.291667 | -0.520833 | 0.520833 | -4.687500 | -0.666667 | 0.204167 | -1.083333 | -1.245833 | -1.104167 | 1.035928 | 1.018134 | 0.986112 | 0.992064 | FAIL |
| `h3h4_floor2_cap6` | -0.625000 | 4.895833 | -0.520833 | 3.125000 | -3.125000 | -0.833333 | -0.150000 | -1.187500 | -1.970833 | -2.135417 | 1.047875 | 1.094233 | 0.984033 | 0.998286 | PASS |
| `h3h4_floor2_cap4` | -6.354167 | 0.937500 | -8.854167 | -2.604167 | -13.333333 | -3.125000 | -0.493750 | -1.250000 | -0.964583 | -1.083333 | 1.078403 | 1.187475 | 1.006019 | 0.985074 | PASS |
| `h3h4_floor2_ignoreweak2` | -4.375000 | 1.875000 | -4.687500 | -6.770833 | -9.375000 | -6.770833 | -1.593750 | -3.218750 | -1.087500 | 1.541667 | 1.054795 | 1.130668 | 1.037156 | 1.025675 | FAIL |

### Direct head-to-head, death, MOVE-streak and `empress_fortress` results

| variant | panel score gold | panel score conv | empress score gold | empress score conv | h2h CR-005 | h2h CR-007 | h2h CR-008 | h2h CR-009 | EF score | EF gain pp | EF late-K ratio | EF late-req ratio | early deaths | late deaths | MOVE streak mean/max | warnings/faults |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline` | 0.454167 | 0.403125 | 0.604167 | 0.541667 | 0.500000 | 0.354167 | 0.307292 | 0.447917 | 0.854167 | 0.000000 | 1.000000 | 1.000000 | 12 | 67 | 12.96/56 | 0/0 |
| `h3_floor2_inc2` | 0.460417 | 0.418750 | 0.604167 | 0.541667 | 0.489583 | 0.390625 | 0.307292 | 0.427083 | 0.817708 | -3.645833 | 0.986460 | 0.989119 | 13 | 61 | 12.79/56 | 0/0 |
| `h3_floor2_inc3` | 0.456250 | 0.421875 | 0.593750 | 0.546875 | 0.489583 | 0.385417 | 0.307292 | 0.427083 | 0.817708 | -3.645833 | 0.994437 | 0.999449 | 12 | 60 | 12.80/56 | 0/0 |
| `h3_floor3_inc3` | 0.459375 | 0.416667 | 0.578125 | 0.546875 | 0.453125 | 0.380208 | 0.328125 | 0.416667 | 0.838542 | -1.562500 | 0.981043 | 0.980651 | 10 | 67 | 12.97/58 | 0/0 |
| `h3_danger2_220` | 0.360417 | 0.346875 | 0.520833 | 0.489583 | 0.437500 | 0.307292 | 0.229167 | 0.406250 | 0.817708 | -3.645833 | 1.002263 | 0.999056 | 17 | 71 | 13.24/63 | 0/0 |
| `h4_ignore_weak2` | 0.407292 | 0.408333 | 0.536458 | 0.458333 | 0.375000 | 0.312500 | 0.239583 | 0.369792 | 0.807292 | -4.687500 | 0.996324 | 0.996399 | 6 | 65 | 11.87/64 | 0/0 |
| `h4_compact350` | 0.409375 | 0.379167 | 0.484375 | 0.505208 | 0.375000 | 0.276042 | 0.255208 | 0.328125 | 0.760417 | -9.375000 | 0.953612 | 0.954616 | 11 | 78 | 12.34/49 | 0/0 |
| `h4_cap4_180` | 0.392708 | 0.380208 | 0.494792 | 0.526042 | 0.406250 | 0.307292 | 0.270833 | 0.416667 | 0.791667 | -6.250000 | 0.987601 | 0.996359 | 10 | 81 | 10.49/52 | 0/0 |
| `h4_cap6_180` | 0.433333 | 0.426042 | 0.598958 | 0.546875 | 0.552083 | 0.338542 | 0.317708 | 0.520833 | 0.781250 | -7.291667 | 0.978871 | 0.982588 | 6 | 76 | 11.11/43 | 0/0 |
| `h3h4_floor2_cap6` | 0.447917 | 0.452083 | 0.598958 | 0.572917 | 0.552083 | 0.343750 | 0.338542 | 0.510417 | 0.765625 | -8.854167 | 0.985047 | 0.990996 | 6 | 71 | 11.09/43 | 0/0 |
| `h3h4_floor2_cap4` | 0.390625 | 0.412500 | 0.515625 | 0.515625 | 0.437500 | 0.307292 | 0.270833 | 0.437500 | 0.807292 | -4.687500 | 0.991903 | 0.999876 | 10 | 79 | 10.49/52 | 0/0 |
| `h3h4_floor2_ignoreweak2` | 0.410417 | 0.421875 | 0.557292 | 0.473958 | 0.380208 | 0.333333 | 0.234375 | 0.369792 | 0.812500 | -4.166667 | 0.995983 | 1.001338 | 6 | 63 | 11.73/64 | 0/0 |

## Verdicts

* **H3 conditional tower floor:** only the mild 2nd-tower income gate
  (`h3_floor2_inc3`) is directionally positive on panel score in both profiles
  (+0.21 pp liveGold, +1.88 pp converged), keeps enemy HP lower in every scope,
  keeps T181+ Knight retention above 1.0, and reduces late deaths 67 → 60 with
  early deaths unchanged (12). But the live gain is tiny, live Empress gain is
  −1.04 pp, direct CR-005 head-to-head is 0.490 (below 0.500), and
  `empress_fortress` is −3.65 pp. `h3_floor2_inc2` is similar but fails the
  strict converged-Empress enemy-HP gate (+0.083) and raises early deaths
  12 → 13. The 3rd-tower floor (`h3_floor3_inc3`) inflates enemy HP and cuts
  converged late-K retention below 0.90. Skipping evade under danger
  (`h3_danger2_220`) is strongly harmful (−9.38 pp live, early deaths 12 → 17).
* **H4 dodge budget / threat exit:** no H4 variant improved panel score in
  both profiles. `h4_ignore_weak2` and `h4_compact350` reduce enemy HP but lose
  far more own HP/score (−4.69 / −4.48 pp live; worst subgroups −9.38 / −11.98),
  and `compact350` raises late deaths 67 → 78. `h4_cap4_180` passes the two
  MUST gates but regresses live score by −6.15 pp and raises late deaths to 81.
  `h4_cap6_180` helps converged gain (+2.29 pp), halves early deaths (12 → 6)
  and raises direct CR-005 score to 0.552, but fails the live enemy-HP gate
  (+0.204) and still loses live score (−2.08 pp).
* **H3+H4 combined:** `h3h4_floor2_cap6` is the most interesting sensitivity
  result: +4.90 pp converged, +3.13 pp converged Empress, negative enemy HP in
  all four scopes, T181+ Knight retention ≥ 0.984, early deaths 12 → 6 and
  direct CR-005 0.552. It fails the primary live panel (score −0.625 pp,
  worst-subgroup −3.125 pp, late deaths 67 → 71), so it is not a safe
  candidate. The cap-4 and ignore-weak combinations are clearly worse.
* **Selection:** `h3_floor2_inc3` is the only non-baseline variant that clears
  both MUST gates **and** has non-negative panel gain in both profiles,
  worst-subgroup ≥ −2 pp in both, and no increase in early or late deaths. It
  is therefore emitted as [`best_candidate.cpp`](best_candidate.cpp), but
  **exploratory only**: +0.21 pp live gain is far below the Wave-2 +5 pp target
  and no confidence interval or live screen is claimed. Neither H3 nor H4
  produced a convincing release challenger on this dev panel; keep
  `42109365` as the release.

## Verification

Run from the repository root:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave2/defense/eval.cpp \
  -o build/cr010_wave2/defense/eval
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave2/defense/best_candidate.cpp \
  -o build/cr010_wave2/defense/best_candidate
python3 products/code_royale/experiments/cr010_wave2/defense/run_eval.py
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed in this worktree:

* Strict `-O2 -Wall -Wextra -Wpedantic -Werror` builds clean for `eval.cpp`
  and standalone `best_candidate.cpp`.
* Full sweep: 17,280 games, 0 warnings, 0 faults.
* Source identity checked: `variants.hpp` with empty switches and
  `best_candidate.cpp` vs the `h3_floor2_inc3` switch both matched reference
  commands and final results exactly across the smoke games.
* Address/undefined sanitizer build (`-O1 -g -fsanitize=address,undefined
  -fno-sanitize-recover=all -Wall -Wextra -Wpedantic -Werror`) smoke: 720
  games covering all 12 variants across both profiles, all panel scripts, all
  four H2H references and `empress_fortress`; exit 0, 0 sanitizer stderr,
  0 warnings, 0 faults.
* Hygiene passed with 0 issues before and after staging.
