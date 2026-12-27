# CR-010 Wave 3 W3-I4 · Macro Navigation, Partial-Mine Revisit & Giant Site Targeting

Offline, dev-only evaluation of three independent policy mechanisms on top of
frozen `products/code_royale/experiments/cr009/candidate.cpp` (CR-009):

1. **`safe_transit`** — outside danger evasion, steer with 16 headings whenever
   the projected next step enters hostile tower fire (`dist(next,h) < sub+35`),
   the queen is stalled (`stalled >= 1`), or direct progress is `< 25`; prefer
   headings outside all hostile `sub+35` rings, otherwise minimize maximum
   hostile penetration, then minimize distance to the goal. Preserve the
   `stalled >= 4` target-avoid backoff.
2. **`mine_revisit`** — when `want == 0` and `!danger`, allow friendly
   interrupted mines (`side == 0, kind == 0, value < cap, gold > 0`) to compete
   in the macro loop with `k = 0` and
   `score = travel + 0.14*dist(s,home) - 40*(cap - value)`.
   `mine_revisit_all` uses `value < cap && gold > 0`; `mine_revisit_gap2` adds
   `cap - value >= 2 && gold >= 40`.
3. **`giant_site_tower`** — for `k == 4` (`BARRACKS-GIANT`) with at least one
   hostile tower, replace `dist(s, enemyQueen)` with
   `min_h dist(s, hostileTower_h)` under the unchanged
   `(forward && scouted ? 0.01*push : 0.22)` weight and hostile-tower `+2000`
   safety filter.

Exactly **8 discrete configurations** were evaluated, including the unchanged
`cr009_ctrl` control. No reserved/holdout seeds were read or generated, no
network or CodinGame API calls were made, and no frozen files were modified.

**Verdict: no configuration clears the advance criterion.
`best_candidate.cpp` is deliberately omitted.** `mine_revisit_gap2` passes all
11 canonical gates on dev and reduces late deaths in both profiles, but its
paired increment over `cr009_ctrl` is only **+0.78 pp Gold / −0.17 pp
Converged**, below the mandatory **≥ +1.5 pp Gold with non-negative Converged**
bar. `safe_transit` severely regresses Gold overall; `giant_site_tower` is
Gold-neutral while improving Converged and Giant tower hits/game.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Clean parameterized CR-009 source with compile-time `CR010_MN_CONFIG` (0–7), `#ifndef LOCAL_ARENA` main, and `CR010_MN_TELEMETRY`-gated mechanism counters. Config 0 is byte-identical to frozen CR-009. |
| [`telemetry.cpp`](telemetry.cpp) | Offline probe (gold profile, 48 dev layouts × 2 seats × 6 panel opponents = 576 candidate games/config, plus paired frozen-CR-009 control games for mined-gold deltas) recording safe-transit overrides, friendly mine revisits completed, Giant barracks tower distance, Giant tower hits/game, contacts/batch, actions changed vs CR-009, and p99/max turn latency. |
| [`run_track.py`](run_track.py) | Strict-compiles all 8 candidates + telemetry, verifies the exact 1,920-row `cr009_ctrl` match vs frozen CR-009, runs the canonical Wave 3 scorer in `--mode screen` on `cr009/dev.seeds` with default locked `empress_v3`, runs telemetry + ASan/UBSan smoke across all 8 configs, writes `results.json`, and emits `best_candidate.cpp` only when the full advance criterion is met. |
| [`results.json`](results.json) | Machine-readable 8-config canonical scorecard metrics, incremental-vs-CR-009 deltas, telemetry, latency, verification outputs, and advance checks. |
| `best_candidate.cpp` | **Omitted** — no configuration met the advance criterion. |

Generated wrappers (`candidate_<config>.cpp`), binaries, scorecards
(`score_<config>.json/.md`), telemetry JSON and ASan builds live only under
the git-ignored `build/cr010_wave3/macro_nav/`.

## Configurations

| Config | safe_transit | mine_revisit | giant_site_tower |
| --- | ---: | ---: | ---: |
| `cr009_ctrl` | off | off | off |
| `safe_transit` | on | off | off |
| `mine_revisit_all` | off | all | off |
| `mine_revisit_gap2` | off | gap2 | off |
| `giant_site_tower` | off | off | on |
| `nav_plus_mine` | on | all | off |
| `nav_plus_giant` | on | off | on |
| `all_three` | on | all | on |

## Canonical 8-config results (48 dev seeds × 2 seats × both profiles)

Scorer: `score_candidate.py --mode screen` against CR-005 baseline and locked
`empress_v3` on `cr009/dev.seeds` (1,920 games per config). `Gain vs CR-005` is
paired Axis-1 overall score gain in pp with the 95% CI lower bound in
parentheses; `Incr. vs CR-009` is `gain_vs_CR005(config) −
gain_vs_CR005(cr009_ctrl)`. `Direct Emp` and `Empress_v3` are Axis-1 scores
Gold/Converged. `Enemy HP Δ` is mean terminal enemy HP minus CR-005
(negative is better). `Late-K` is the T181+ Knight retention rate vs CR-005.
Deaths are early/late counts Gold; Converged, with Δ vs CR-009 in parentheses.

| Config | Verdict | Failed gates | Gold score | Gold gain vs CR-005 (CI lo) | Gold incr. vs CR-009 | Conv score | Conv gain vs CR-005 (CI lo) | Conv incr. vs CR-009 | Direct Emp G/C | Empress_v3 G/C | Enemy HP Δ G/C | Late-K G/C | Deaths G (Δ) ; C (Δ) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- |
| `cr009_ctrl` | HOLD | survival | 0.5590 | +5.90 (+3.82) | +0.00 | 0.5130 | +5.38 (+2.26) | +0.00 | 0.6615/0.5729 | 0.7344/0.7604 | −2.40/−2.53 | 1.025/1.045 | 2/64 (+0/+0) ; 6/61 (+0/+0) |
| `safe_transit` | HOLD | overall_gain, enemy_hp, late_knights, win_retention, survival, subgroups | 0.4939 | −0.61 (−6.94) | −6.51 | 0.5295 | +7.03 (+0.69) | +1.65 | 0.6406/0.5885 | 0.7031/0.7969 | −1.08/−2.12 | 0.986/0.964 | 11/68 (+9/+4) ; 15/62 (+9/+1) |
| `mine_revisit_all` | HOLD | survival, axis2_h2h | 0.5616 | +6.16 (+3.47) | +0.26 | 0.5104 | +5.12 (+2.00) | −0.26 | 0.6667/0.5573 | 0.7552/0.7552 | −2.38/−2.12 | 1.014/1.030 | 2/61 (+0/−3) ; 6/61 (+0/+0) |
| `mine_revisit_gap2` | **PASS** | — | 0.5668 | +6.68 (+4.34) | +0.78 | 0.5113 | +5.21 (+2.08) | −0.17 | 0.6615/0.5781 | 0.7292/0.7552 | −2.29/−2.25 | 1.021/1.044 | 2/60 (+0/−4) ; 6/58 (+0/−3) |
| `giant_site_tower` | HOLD | survival | 0.5590 | +5.90 (+2.34) | +0.00 | 0.5217 | +6.25 (+2.78) | +0.87 | 0.6615/0.6250 | 0.7292/0.7448 | −3.23/−3.57 | 1.011/1.023 | 2/66 (+0/+2) ; 6/61 (+0/+0) |
| `nav_plus_mine` | HOLD | overall_gain, direct_empress, enemy_hp, late_knights, win_retention, survival, subgroups | 0.4983 | −0.17 (−7.03) | −6.08 | 0.5321 | +7.29 (+0.87) | +1.91 | 0.6198/0.6042 | 0.6875/0.7917 | −1.05/−2.09 | 0.967/0.968 | 11/64 (+9/+0) ; 15/65 (+9/+4) |
| `nav_plus_giant` | HOLD | overall_gain, direct_empress, enemy_hp, late_knights, win_retention, survival, subgroups | 0.4826 | −1.74 (−8.07) | −7.64 | 0.5391 | +7.99 (+2.17) | +2.60 | 0.6198/0.6094 | 0.7292/0.7760 | −1.51/−2.38 | 0.985/0.958 | 11/66 (+9/+2) ; 15/66 (+9/+5) |
| `all_three` | HOLD | overall_gain, enemy_hp, late_knights, win_retention, survival, subgroups | 0.4878 | −1.22 (−7.99) | −7.12 | 0.5399 | +8.07 (+2.08) | +2.69 | 0.6354/0.6146 | 0.7083/0.7812 | −1.91/−2.68 | 0.976/0.958 | 11/64 (+9/+0) ; 15/70 (+9/+9) |

Note: as in prior Wave 3 tracks, unchanged `cr009_ctrl` itself fails the
canonical `survival` gate on the hardened `empress_v3` dev panel (Converged
late deaths 61 vs CR-005 60).

## Mechanism telemetry summary

Gold profile, 48 dev layouts × 2 seats × 6 panel opponents = **576 candidate
games per config**. `Mined gold Δ` is paired against a frozen-CR-009 control
game on the same seed/seat/opponent. `Safe-transit` columns are total steering
overrides and reason counts (hostile entry / stall≥1 / progress<25).
`Giant site` and `Giant barracks` show samples / mean distance to nearest
hostile tower. `Actions changed` compares the candidate with a CR-009 mirror
fed identical observations. Latency is wall-clock per candidate `play()` turn.

| Config | Mined gold mean | Mined gold Δ vs CR-009 | Friendly mine revisits completed | Mine revisit build orders | Safe-transit steers (hostile/stall/low-prog) | Giant site picks / mean tower dist | Giant barracks builds w/ towers / mean tower dist | Giant tower hits/game | Contacts/batch | Actions changed vs CR-009 | Latency p99/max ms |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | ---: | ---: | --- | --- |
| `cr009_ctrl` | 978.3 | +0.00 | 6790 | 0 | 0 (0/0/0) | 0 / 0.0 | 221 / 613.3 | 7.97 | 1.801 | 0 (0.00/g) | 0.089/1.739 |
| `safe_transit` | 963.0 | −15.27 | 6703 | 0 | 15349 (178/10638/5454) | 0 / 0.0 | 213 / 647.4 | 7.43 | 1.717 | 8963 (15.56/g) | 0.097/3.470 |
| `mine_revisit_all` | 980.1 | +1.80 | 6892 | 1201 | 0 (0/0/0) | 0 / 0.0 | 227 / 623.5 | 8.41 | 1.798 | 1290 (2.24/g) | 0.099/3.114 |
| `mine_revisit_gap2` | 982.7 | +4.44 | 6848 | 619 | 0 (0/0/0) | 0 / 0.0 | 224 / 619.5 | 8.39 | 1.786 | 658 (1.14/g) | 0.085/3.080 |
| `giant_site_tower` | 974.5 | −3.75 | 6843 | 0 | 0 (0/0/0) | 2168 / 583.5 | 249 / 611.1 | 9.32 | 1.876 | 939 (1.63/g) | 0.086/3.089 |
| `nav_plus_mine` | 965.9 | −12.38 | 6891 | 791 | 15370 (155/10660/5478) | 0 / 0.0 | 227 / 636.5 | 8.00 | 1.711 | 9833 (17.07/g) | 0.103/3.216 |
| `nav_plus_giant` | 958.5 | −19.79 | 6596 | 0 | 15089 (186/10430/5383) | 1870 / 606.6 | 248 / 643.6 | 8.14 | 1.764 | 9533 (16.55/g) | 0.086/0.189 |
| `all_three` | 962.5 | −15.76 | 6787 | 788 | 15113 (143/10469/5433) | 1912 / 600.1 | 256 / 640.0 | 8.74 | 1.793 | 10477 (18.19/g) | 0.084/0.355 |

Mechanism observations:

* `safe_transit` fires often (15.3k steers, dominated by stall and low-progress
  triggers) and changes ~15.6 actions/game. It raises Converged score
  (`+1.65 pp` vs CR-009) but collapses Gold (`−6.51 pp`), adds Gold early/late
  deaths, and lowers contacts/batch. Combined navigation configs inherit the
  same Gold regression.
* `mine_revisit_gap2` doubles measured mined-gold gain efficiency per build
  order (`+4.44` gold/game from 619 build orders vs `+1.80` from 1201 for
  `mine_revisit_all`) and is the only config passing all 11 canonical gates.
  Its gain is still below the `+1.5 pp` Gold advance bar and Converged is
  slightly negative.
* `giant_site_tower` shifts Giant barracks builds slightly closer to hostile
  towers (611.1 vs 613.3) and raises Giant tower hits/game from 7.97 to 9.32
  (+17%) and contacts/batch from 1.801 to 1.876, improving Converged score by
  `+0.87 pp` over CR-009 with Gold neutral.
* All configs besides `safe_transit`/`mine_revisit_gap2` retain CR-009's
  surviving-control `survival` failure. No config met every advance criterion,
  so `best_candidate.cpp` was not emitted.

## Verification commands and observed outputs

All commands run from the repository root, offline, using only
`products/code_royale/experiments/cr009/dev.seeds`.

1. Strict C++17 compile (`-O2 -Wall -Wextra -Wpedantic -Werror`) of all 8
   generated candidates and `telemetry.cpp`:

   ```bash
   python3 products/code_royale/experiments/cr010_wave3/macro_nav/run_track.py --stage strict
   ```

   Observed: `[strict] cr009_ctrl ... clean` through `all_three`, plus
   `[strict] telemetry.cpp clean` (0 warnings, 0 errors).

2. Exact control identity vs frozen CR-009 over the full 1,920-row dev matrix:

   ```bash
   python3 products/code_royale/experiments/cr010_wave3/macro_nav/run_track.py --stage ctrl-match
   ```

   Observed: `[ctrl-match] byte-identical across 1920 rows in 35.5s`;
   candidate and frozen CR-009 output SHA-256 both
   `5acca7e5cee41fd18edc060457ff830e156ca6d132fa6440efb1b0a5f4b67fd2`;
   0 candidate/opponent warnings or faults.

3. Canonical 8-config scoring:

   ```bash
   python3 products/code_royale/experiments/cr010_wave3/macro_nav/run_track.py --stage score
   ```

   Per-config command (as run by the stage):

   ```bash
   python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
     --mode screen --candidate build/cr010_wave3/macro_nav/candidate_<cfg>.cpp \
     --label <cfg> --seeds products/code_royale/experiments/cr009/dev.seeds \
     --out build/cr010_wave3/macro_nav/score_<cfg>.json \
     --markdown build/cr010_wave3/macro_nav/score_<cfg>.md
   ```

   Observed: `cr009_ctrl`, `safe_transit`, `mine_revisit_all`,
   `giant_site_tower`, `nav_plus_mine`, `nav_plus_giant`, `all_three` HOLD;
   `mine_revisit_gap2` PASS all 11 gates.

4. Mechanism telemetry + latency:

   ```bash
   python3 products/code_royale/experiments/cr010_wave3/macro_nav/run_track.py --stage telemetry
   ```

   Observed: `[telemetry] 8 configs x 576 games in 71.8s; max latency 3.4699 ms`
   (max turn latency `< 5 ms`; per-config p99 `≤ 0.103 ms`).

5. ASan + UBSan smoke (`-fsanitize=address,undefined
   -fno-sanitize-recover=all`) across all 8 configs plus telemetry:

   ```bash
   python3 products/code_royale/experiments/cr010_wave3/macro_nav/run_track.py --stage asan
   ```

   Observed: all 8 arena binaries passed with 80/80 rows each, return code 0,
   empty sanitizer stderr, 0 warnings/faults; telemetry ASan probe passed all
   8 configs with empty sanitizer stderr and 0 warnings/faults.

6. Results aggregation and advance check:

   ```bash
   python3 products/code_royale/experiments/cr010_wave3/macro_nav/run_track.py --stage results
   ```

   Observed: `advance_summary.eligible_configs = []`,
   `best_candidate_written = false`.

7. Repository hygiene (plain and staged):

   ```bash
   python3 -m factory.publish hygiene
   python3 -m factory.publish hygiene --staged
   ```

   Observed: both report `"issues": []`.

## Caveats

* All evaluation uses the 48 dev layouts in `cr009/dev.seeds` × 2 seats only;
  no holdout/reserved seeds were read or generated. Results are exploratory
  dev-screen diagnostics, not a release recommendation.
* Mechanism telemetry uses the gold profile and the 6-opponent canonical panel
  (576 games/config) to keep the offline probe bounded; canonical scoring uses
  both profiles (1,920 games/config).
* Latency is measured as per-turn wall-clock time with `steady_clock` in the
  single-process telemetry probe; max values include occasional OS scheduling
  noise and must stay `< 5 ms` (observed max `3.470 ms`).
* `cr009_ctrl` itself fails the canonical `survival` gate on this dev panel
  because Converged late deaths are 61 vs CR-005's 60; the control exact-match
  requirement is against frozen CR-009 behavior, which is verified
  byte-identically.
