# CR-010 Wave 3 W3-I7 · Fast D-Free Final Dev Ablation

**Status: OFFLINE DEV-SEED EVALUATION ONLY (`cr009/dev.seeds`, 48 layouts ×
2 seats × 2 profiles × 10 matchups = 1,920 games/config).** No CodinGame API
or network calls were made, no reserved/holdout seeds were read or generated,
and no frozen file was modified. All build artifacts, caches, scorecards and
ASan builds live under the git-ignored `build/cr010_wave3/clean_ablation/`.

**Outcome:** exact seven-config budget with **D (`giant_site_tower`) excluded
from every config**. Four configs pass all 11/11 canonical gates:
`ab50`, `ab50_e`, `ab40_c`, `ab40_ce`. `ab50_e` (`A + B50 + E`, zero denial)
is selected as the standalone `best_candidate.cpp`: it passes 11/11, keeps
early deaths at 2 Gold / 6 Converged, and its only optional component `E`
has positive 1-factor lift in both profiles. `C_fixed` has negative lift in
both available isolated comparisons, so the `C`-containing passing configs
(`ab40_c`, `ab40_ce`) fail the component-justification rule.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Parameterized CR-009 source with exactly seven D-free configurations (`CR010_W3I7_CONFIG=0..6`), `#ifndef LOCAL_ARENA` main, and exact W3-I6 mechanisms A/B50/B40/C_fixed/E. Config 0 reproduces frozen CR-009 exactly. |
| [`run_track.py`](run_track.py) | Reproducible offline runner: strict compile, exact 1,920-row `cr009_ctrl` match vs frozen CR-009, canonical `manifest-v3` `--mode screen` scoring of all 7 configs, thread-CPU turn-latency probe, ASan/UBSan smoke, standalone `best_candidate.cpp` selection/emission, re-score and byte-identical row verification, and compact `results.json` writing. |
| [`results.json`](results.json) | Compact (86 KB, no embedded raw scorecards) JSON: all 7 summary metric blocks, all 11 gate booleans and failed-gate details, exact D-free 1-factor ablation tables, per-config manifest schema/SHA-256, latency, standalone verification, and verification outputs. |
| [`best_candidate.cpp`](best_candidate.cpp) | Standalone self-contained C++17 source (`#ifndef LOCAL_ARENA`, zero local quoted `#include`s) for selected config `ab50_e`. |
| `README.md` | This report. |

## Fixed 7-configuration budget (all D-free)

| # | Config | Components | Definition |
| ---: | --- | --- | --- |
| 0 | `cr009_ctrl` | none | unchanged frozen CR-009 control |
| 1 | `ab50` | A + B50 | minimal 2-mechanism candidate, zero denial |
| 2 | `ab50_e` | A + B50 + E | 3-mechanism candidate, zero denial |
| 3 | `ab50_c` | A + B50 + C_fixed | reproduces W3-I6 `minus_D` |
| 4 | `ab50_ce` | A + B50 + C_fixed + E | E added to `ab50_c` |
| 5 | `ab40_c` | A + B40 + C_fixed | B40 boundary variant with C |
| 6 | `ab40_ce` | A + B40 + C_fixed + E | B40 + C + E |

Components implemented verbatim from W3-I6:
* **A (`H3=3`)**: pressure (`foeKnightBars > 0` or nearest enemy Knight
  `< 650`) lowers the second-tower income floor `5 -> 3`.
* **B50 / B40 (`tower_geom`)**: exact Track 3 neutral-tower scoring block
  with `startHp = q.hp` on `turn == 0`, enabled by
  `startHp >= 50 || turn > 100` (B50) or `startHp > 40 || turn > 100` (B40).
* **C (`deny_fixed`)**: Track 4 `deny_bars_priority_r5` mode 3 with
  `f = cover / fd` return boundary, return segments checked from both
  `touchPoint` and centre to the cover point, and the hard cap
  `denyTurns < 5`.
* **E (`mine_revisit_gap2`)**: friendly partial mines with `cap - value >= 2`
  and `gold >= 40` compete when `want == 0 && !danger` with
  `score -= 40 * (cap - value)`.

## Full 7-config canonical table

Scorer: `products/code_royale/experiments/cr010_wave3/arena/score_candidate.py
--mode screen --seeds products/code_royale/experiments/cr009/dev.seeds`
against CR-005 with locked `empress_v3`; every manifest is
`cr010-wave3-dependency-manifest-v3`. Values are raw scorer outputs rounded
for display. `vs CR9` is the paired delta vs same-panel `cr009_ctrl`;
`Late-K` is T181+ Knight ratio vs CR-009; `Enemy HP Δ` is vs CR-005.

| Config | Verdict (failed gates) | Gold | Gold vs CR5 pp (CI lo) | Gold vs CR9 pp | Conv | Conv vs CR5 pp (CI lo) | Conv vs CR9 pp | Direct Emp G / C | Emp_v3 G / C | Enemy HP Δ G / C | Late-K vs CR9 G / C | Early/Late deaths G ; C |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | HOLD (`survival`) | 0.5590 | +5.90 (+3.82) | +0.00 | 0.5130 | +5.38 (+2.26) | +0.00 | 0.6615 / 0.5729 | 0.7344 / 0.7604 | −2.40 / −2.53 | 1.000 / 1.000 | 2/64 ; 6/61 |
| `ab50` | **PASS** | 0.5825 | +8.25 (+4.34) | +2.34 | 0.5616 | +10.24 (+5.47) | +4.86 | 0.6823 / 0.5990 | 0.7656 / 0.7865 | −3.08 / −4.45 | 1.002 / 1.004 | 2/48 ; 6/43 |
| `ab50_e` | **PASS** | **0.5920** | **+9.20 (+4.95)** | **+3.30** | **0.5642** | **+10.50 (+5.82)** | **+5.12** | **0.6875** / 0.5885 | 0.7708 / **0.7917** | −3.07 / −4.40 | 1.004 / 1.007 | **2/46 ; 6/40** |
| `ab50_c` | HOLD (`axis2_h2h`) | 0.5799 | +7.99 (+3.99) | +2.08 | 0.5521 | +9.29 (+4.43) | +3.91 | 0.6719 / 0.5990 | 0.7760 / 0.7604 | −3.10 / −4.30 | 1.010 / 1.000 | 2/52 ; 6/44 |
| `ab50_ce` | HOLD (`axis2_h2h`) | 0.5911 | +9.11 (+4.69) | +3.21 | 0.5590 | +9.98 (+5.12) | +4.60 | 0.6771 / 0.5885 | 0.7812 / 0.7812 | −3.18 / −4.32 | 1.011 / 1.006 | 2/48 ; 6/41 |
| `ab40_c` | **PASS** | 0.5747 | +7.47 (+3.30) | +1.56 | 0.5451 | +8.59 (+3.39) | +3.21 | 0.6615 / 0.5990 | 0.7760 / 0.7500 | −3.18 / −4.38 | 1.016 / 1.007 | 2/53 ; 6/44 |
| `ab40_ce` | **PASS** | 0.5851 | +8.51 (+3.91) | +2.60 | 0.5521 | +9.29 (+4.08) | +3.91 | 0.6615 / 0.5885 | 0.7812 / 0.7708 | −3.23 / −4.44 | 1.019 / 1.010 | 2/49 ; 6/41 |

All 7 configs recorded 0 candidate warnings/faults and 0 opponent
warnings/faults. Every config keeps early deaths within the caps
(≤ 2 Gold, ≤ 6 Converged). `ab50_c` (config 3) reproduces W3-I6 `minus_D`
metrics exactly and still misses only `axis2_h2h` (Gold vs CR-007 by one
draw). `ab50_ce` also fails only `axis2_h2h`.

## Exact D-free 1-factor ablation table

All entries are `first − second`; positive = first (added factor or B50)
helps. `late Δ` is late deaths; `enemy HP Δ` is candidate difference
(first minus second). `early` deaths are 2/2 Gold and 6/6 Converged in every
comparison.

| Factor (comparison) | Gold pp | Conv pp | Gold late Δ (first/second) | Conv late Δ (first/second) | Gold enemy HP Δ | Conv enemy HP Δ | Gold Direct Emp Δ pp | Conv Direct Emp Δ pp | Positive both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| **C_fixed** `ab50_c − ab50` | −0.26 | −0.95 | +4 (52/48) | +1 (44/43) | −0.02 | +0.15 | −1.04 | +0.00 | No |
| **C_fixed** `ab50_ce − ab50_e` | −0.09 | −0.52 | +2 (48/46) | +1 (41/40) | −0.10 | +0.08 | −1.04 | +0.00 | No |
| **E** `ab50_e − ab50` | **+0.95** | **+0.26** | −2 (46/48) | −3 (40/43) | +0.01 | +0.04 | +0.52 | −1.04 | **Yes** |
| **E** `ab50_ce − ab50_c` | **+1.13** | **+0.69** | −4 (48/52) | −3 (41/44) | −0.07 | −0.02 | +0.52 | −1.04 | **Yes** |
| **E** `ab40_ce − ab40_c` | **+1.04** | **+0.69** | −4 (49/53) | −3 (41/44) | −0.05 | −0.06 | +0.00 | −1.04 | **Yes** |
| **B50 vs B40** `ab50_c − ab40_c` | **+0.52** | **+0.69** | −1 (52/53) | 0 (44/44) | +0.08 | +0.07 | +1.04 | +0.00 | **Yes** |
| **B50 vs B40** `ab50_ce − ab40_ce` | **+0.61** | **+0.69** | −1 (48/49) | 0 (41/41) | +0.06 | +0.11 | +1.56 | +0.00 | **Yes** |

**Interpretation:** `E` is consistently positive in both profiles in all
three D-free contexts (+0.95 to +1.13 pp Gold, +0.26 to +0.69 pp Converged,
reducing late deaths by 2–4 Gold and 3 Converged). `B50` consistently
outperforms `B40` in both profiles in both available contexts. `C_fixed` is
negative in Gold and Converged in both isolated comparisons and increases
late deaths; it also breaks `axis2_h2h` in both C-containing B50 configs.
`C` cannot be isolated on the `B40` base within the exact 7-config budget;
`ab40_c`/`ab40_ce` therefore use the available C evidence from the `B50`
contexts.

## Standalone `best_candidate.cpp`

* **Selection:** four configs pass all 11/11 canonical gates with early
  deaths within the caps: `ab50`, `ab50_e`, `ab40_c`, `ab40_ce`. Optional
  components (C/E) must be justified by positive 1-factor lift in both
  profiles. `ab50` has no optional component; `ab50_e` adds `E`, which is
  positive in both profiles. `ab40_c` and `ab40_ce` include `C_fixed`, which
  has negative lift in both available isolated comparisons, so they fail
  justification. Among eligible configs (`ab50`, `ab50_e`), the selection
  composite (Gold overall + Converged overall + Direct Empress Gold) is
  `1.84375` for `ab50_e` vs `1.82639` for `ab50`. Selected: **`ab50_e`
  (config 2: `A + B50 + E`, zero denial, D-free)**.
* **SHA-256:** `dcce89330d843d9342eb4630f5ba16668434cda0f80d26cb6898b6db80fd4c15`
* **Self-contained:** single C++17 translation unit, `#ifndef LOCAL_ARENA`
  main, **0 local quoted includes**. Strict-compiles cleanly both with and
  without `-DLOCAL_ARENA`.
* **Standalone re-score:** direct canonical `score_candidate.py --mode
  screen` run reproduces identical metrics and verdict (normalized payload
  excluding `candidate`/`manifest` hashes both
  `0f8a93f1094d61523689829934a50d6c518b32ce650d28a682b56e28154f1e77`,
  verdict `PASS`, 11/11 gates). Full 1,920-row arena output is byte-identical
  between the selected wrapper and standalone source (SHA-256
  `54754a18748503538b8f1743e985251160af628de65a07117f1b70de54742d00` for
  both). Standalone manifest SHA-256:
  `e2f3de550551d557ac4cce0f39a515a7f1f5fb9275223b5e7e1f63b8c4f63bcf`.

## Latency

Thread CPU time per actual candidate `play()` call (`CLOCK_THREAD_CPUTIME_ID`)
over the full Axis 1 panel, both profiles, 1,152 games/config:

| Config | p99 ms | Max ms |
| --- | ---: | ---: |
| `cr009_ctrl` | 0.1098 | 0.2888 |
| `ab50` | 0.0801 | 0.1969 |
| `ab50_e` | 0.0795 | 0.1950 |
| `ab50_c` | 0.0809 | 0.1926 |
| `ab50_ce` | 0.0818 | 0.2114 |
| `ab40_c` | 0.0990 | 0.2179 |
| `ab40_ce` | 0.0885 | 0.2313 |

Worst observed turn latency is **0.2888 ms** (max p99 0.1098 ms), well below
the 5 ms ceiling.

## Verification performed

All commands run offline from the repository root, using only
`products/code_royale/experiments/cr009/dev.seeds`:

```sh
python3 products/code_royale/experiments/cr010_wave3/clean_ablation/run_track.py --stage strict
python3 products/code_royale/experiments/cr010_wave3/clean_ablation/run_track.py --stage ctrl-match
python3 products/code_royale/experiments/cr010_wave3/clean_ablation/run_track.py --stage score --workers 12
python3 products/code_royale/experiments/cr010_wave3/clean_ablation/run_track.py --stage latency
python3 products/code_royale/experiments/cr010_wave3/clean_ablation/run_track.py --stage asan
python3 products/code_royale/experiments/cr010_wave3/clean_ablation/run_track.py --stage results --workers 12
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed:
* Strict `g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror` compile clean
  for all 7 config wrappers and standalone `best_candidate.cpp` with and
  without `-DLOCAL_ARENA` (0 warnings, 0 local includes).
* `cr009_ctrl` matched frozen CR-009 byte-identically across **1,920 rows**
  (SHA-256 `5acca7e5cee41fd18edc060457ff830e156ca6d132fa6440efb1b0a5f4b67fd2`
  for both binaries).
* All 7 scorecards have `manifest.schema ==
  "cr010-wave3-dependency-manifest-v3"` and 1,920 rows; per-config manifest
  SHA-256 values are recorded in `results.json`.
* ASan+UBSan smoke: 7 config arenas × 80 rows = 560 rows plus standalone
  `best_candidate.cpp` × 80 rows = 640 rows total, all exit 0 with empty
  sanitizer stderr, 0 warnings, 0 faults.
* Maximum turn latency **0.2888 ms** (`< 5 ms`).
* `python3 -m factory.publish hygiene` and `hygiene --staged`: `"issues": []`.

## Caveats

* Offline dev-seed simulator results only; deterministic simulator outputs
  are not live-ladder probability estimates, and reserved-seed qualification
  + independent review remain required.
* The sealed 320-layout reserved qualification was not read or evaluated.
* Selection is tied to the locked `empress_v3` dev panel and the exact
  mandated mechanisms; no new parameters, no tuning and no D mechanism were
  added. `B50` vs `B40` and `E` findings are dev-panel evidence.
* `C_fixed` is negative on the D-free dev panel; `ab50_c` still reproduces
  W3-I6 `minus_D` and fails only `axis2_h2h` (one-draw Gold margin vs CR-007).
