# CR-010 Wave 3 W3-I5 · 2nd Knight Barracks Gating & Smart Double-Wave `sync`

Offline, dev-only evaluation of **exactly 8 discrete configurations** on top of
frozen `products/code_royale/experiments/cr009/candidate.cpp` (CR-009). Only
`products/code_royale/experiments/cr009/dev.seeds` (48 layouts × 2 seats) was
read; no reserved/holdout seeds were read or generated, no network or
CodinGame API calls were made, and no frozen file was modified. All generated
wrappers, binaries, caches, scorecards and sanitizer builds live under ignored
`build/cr010_wave3/double_wave_tempo/`.

**Verdict: EXPLORATORY / HOLD. No configuration clears all 11 canonical gates
on the dev screen, and no configuration meets the advance criterion, so
`best_candidate.cpp` is deliberately omitted.** Every configuration —
including unchanged `cr009_ctrl` — carries the same locked-panel `survival`
gate failure (Gold early/late deaths 2/64, Converged 6/61) observed on the
unchanged CR-009 control with locked `empress_v3`. Lowering the second Knight
barracks gate raises direct-Empress contacts/batch (`1.7536 → up to 1.9763`
Gold) and `empress_v3` score (`0.7344 → up to 0.7865` Gold), but those variants
regress Gold direct-Empress score (`−2.1` to `−5.2 pp`), increase Gold late
deaths (`64 → 66–67`), and fail `late_knights` (`0.924–0.966` Gold) plus
`enemy_hp`; no variant reaches the required Gold overall `+1.5 pp` or direct
Empress `+1.0 pp` over `cr009_ctrl`.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Parameterized CR-009 source with `CR010_DW_CONFIG=0..7`, `LOCAL_ARENA`-compatible `#ifndef LOCAL_ARENA` main, and compile-time-gated `CR010_DW_TELEMETRY` hooks. Config 0 reproduces frozen CR-009 exactly. |
| [`telemetry.cpp`](telemetry.cpp) | Offline per-config mechanism + latency probe: `contacts/batch = knight_hits / knight_purchases` overall and vs direct `empress` / `empress_v3`; double-wave Knight bursts (turns with `>= 2` Knight-barracks IDs in `TRAIN`); effective sync-hold turns; 2nd Knight-barracks build rate/turn; actions/trains changed vs a simultaneous CR-009 mirror; per-turn wall latency p50/p95/p99/max. Emits JSON aggregates. |
| [`run_track.py`](run_track.py) | Reproducible runner: strict compile all 8 wrappers + telemetry, exact 1,920-row control identity vs frozen CR-009, canonical scorer `--mode screen` for all 8 configs, telemetry over the full 2-opponent × 2-profile dev matrix, ASan/UBSan smoke across all 8 configs + telemetry, writes [`results.json`](results.json) and conditionally `best_candidate.cpp`. |
| [`results.json`](results.json) | Machine-readable 8-config canonical metrics (Gold/Converged overall, gain vs CR-005 and CR-009, CI lo, direct Empress, `empress_v3`, enemy HP Δ, late-K ratio, early/late deaths, failed gates), mechanism telemetry, latency, advance checks and verification records. |
| `README.md` | This report. |

`best_candidate.cpp` is absent because no configuration qualified.

## The 8 configurations

| # | Name | Change vs frozen CR-009 |
| ---: | --- | --- |
| 0 | `cr009_ctrl` | Unchanged frozen CR-009 control (verified exact 1,920-row match). |
| 1 | `sync_t180` | Unchanged `bars < 2 && income >= 9`; `sync` cutoff `turn < 220` → `turn < 180`. |
| 2 | `sync_ready2_t195` | Unchanged `bars < 2 && income >= 9`; `sync` only when `turn < 195` AND (`readyKnightBars >= 2` OR (`bars >= 2 && minBusyKnightBarCd <= 2`)). |
| 3 | `bar2_inc7` | 2nd Knight barracks gate `bars < 2 && income >= 7`; CR-009 `sync` retained. |
| 4 | `bar2_inc7_sync_t180` | `bars < 2 && income >= 7` + `sync` cutoff `turn < 180`. |
| 5 | `bar2_fortress6_sync_t180` | 2nd Knight barracks `bars < 2 && (income >= 9 \|\| (income >= 6 && count >= 2 && hostile.size() >= 2))` + `sync` cutoff `turn < 180`. |
| 6 | `bar2_fortress6_ready2_t195` | Same fortress-gated 2nd barracks + `sync_ready2_t195`. |
| 7 | `bar2_inc6_ready2_t180` | `bars < 2 && income >= 6 && count >= 2` + ready2 sync condition with cutoff `turn < 180`. |

Here `readyKnightBars` is the count of friendly Knight barracks with `value == 0`
and `minBusyKnightBarCd` is the minimum positive training countdown `s.value`
across friendly Knight barracks (`kind==2 && side==0 && sub==0 && value>0`).
Movement, training, building, evasion and CR-009 comeback/plan parameters are
copied verbatim.

## Canonical evaluation (48 dev seeds × 2 seats × both profiles)

Canonical hardened Wave 3 scorer in `--mode screen` with locked `empress_v3`,
baseline `cr005` (`products/code_royale/releases/42109365.cpp`). Each config is
scored on 1,920 games (1,152 Axis-1 + 768 Axis-2). “Gain vs CR-009” is the
score difference from `cr009_ctrl` on the same dev matrix. Enemy HP Δ is vs
CR-005 (negative is better); late-K is the T181+ matched-pair ratio (gate
`≥ 0.95` overall).

### Gold profile

| Config | Verdict (failed gates) | Overall | Gain vs CR-005 (CI lo) | Gain vs CR-009 | Direct Empress (gain vs CR-009) | `empress_v3` (gain vs CR-009) | Enemy HP Δ overall / direct | Late-K overall / direct | Early/late deaths |
| --- | --- | ---: | --- | ---: | --- | --- | --- | --- | --- |
| `cr009_ctrl` | HOLD (`survival`) | 0.5590 | +5.90 (+3.82) | +0.00 | 0.6615 (+0.00) | 0.7344 (+0.00) | −2.40 / −3.38 | 1.025 / 1.065 | 2/64 |
| `sync_t180` | HOLD (`survival`) | 0.5556 | +5.56 (+3.12) | −0.35 | 0.6510 (−1.04) | 0.7448 (+1.04) | −2.56 / −3.36 | 1.004 / 1.049 | 2/64 |
| `sync_ready2_t195` | HOLD (`survival`) | 0.5538 | +5.38 (+3.12) | −0.52 | 0.6510 (−1.04) | 0.7344 (+0.00) | −2.41 / −3.24 | 1.025 / 1.063 | 2/64 |
| `bar2_inc7` | HOLD (`enemy_hp`, `late_knights`, `survival`) | 0.5616 | +6.16 (+3.04) | +0.26 | 0.6406 (−2.08) | 0.7865 (+5.21) | −2.57 / −3.45 | 0.966 / 1.002 | 2/67 |
| `bar2_inc7_sync_t180` | HOLD (`enemy_hp`, `late_knights`, `survival`) | 0.5538 | +5.38 (+2.34) | −0.52 | 0.6354 (−2.60) | 0.7812 (+4.69) | −2.58 / −3.51 | 0.955 / 0.992 | 2/67 |
| `bar2_fortress6_sync_t180` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `late_knights`) | 0.5443 | +4.43 (+0.95) | −1.48 | 0.6094 (−5.21) | 0.7344 (+0.00) | −2.67 / −5.16 | 0.926 / 0.974 | 4/66 |
| `bar2_fortress6_ready2_t195` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `late_knights`) | 0.5460 | +4.60 (+1.04) | −1.30 | 0.6094 (−5.21) | 0.7396 (+0.52) | −2.82 / −4.96 | 0.938 / 0.994 | 4/66 |
| `bar2_inc6_ready2_t180` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `late_knights`) | 0.5469 | +4.69 (+1.30) | −1.22 | 0.6042 (−5.73) | 0.7448 (+1.04) | −2.75 / −4.49 | 0.924 / 0.987 | 4/66 |

### Converged profile

| Config | Verdict (failed gates) | Overall | Gain vs CR-005 (CI lo) | Gain vs CR-009 | Direct Empress (gain vs CR-009) | `empress_v3` (gain vs CR-009) | Enemy HP Δ overall / direct | Late-K overall / direct | Early/late deaths |
| --- | --- | ---: | --- | ---: | --- | --- | --- | --- | --- |
| `cr009_ctrl` | HOLD (`survival`) | 0.5130 | +5.38 (+2.26) | +0.00 | 0.5729 (+0.00) | 0.7604 (+0.00) | −2.53 / −0.94 | 1.045 / 1.030 | 6/61 |
| `sync_t180` | HOLD (`survival`) | 0.5095 | +5.03 (+1.74) | −0.35 | 0.5625 (−1.04) | 0.7604 (+0.00) | −2.52 / −0.70 | 1.027 / 1.021 | 6/61 |
| `sync_ready2_t195` | HOLD (`survival`) | 0.5113 | +5.21 (+2.00) | −0.17 | 0.5833 (+1.04) | 0.7500 (−1.04) | −2.76 / −1.11 | 1.047 / 1.028 | 6/61 |
| `bar2_inc7` | HOLD (`enemy_hp`, `late_knights`, `survival`) | 0.5260 | +6.68 (+3.21) | +1.30 | 0.5990 (+2.60) | 0.7448 (−1.56) | −2.49 / −2.05 | 0.960 / 0.924 | 6/61 |
| `bar2_inc7_sync_t180` | HOLD (`enemy_hp`, `late_knights`, `survival`) | 0.5200 | +6.08 (+2.69) | +0.69 | 0.5938 (+2.08) | 0.7448 (−1.56) | −2.26 / −1.78 | 0.950 / 0.931 | 6/62 |
| `bar2_fortress6_sync_t180` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `late_knights`) | 0.5312 | +7.20 (+3.56) | +1.82 | 0.5885 (+1.56) | 0.7604 (+0.00) | −2.90 / −0.54 | 0.932 / 0.947 | 6/56 |
| `bar2_fortress6_ready2_t195` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `late_knights`) | 0.5321 | +7.29 (+3.73) | +1.91 | 0.5938 (+2.08) | 0.7500 (−1.04) | −3.07 / −0.80 | 0.949 / 0.955 | 6/56 |
| `bar2_inc6_ready2_t180` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `late_knights`) | 0.5269 | +6.77 (+3.21) | +1.39 | 0.5885 (+1.56) | 0.7604 (+0.00) | −2.27 / −0.17 | 0.924 / 0.947 | 6/57 |

## Mechanism telemetry (384 games/config/profile: 48 seeds × 2 seats × `{empress, empress_v3}`)

`contacts/batch` = candidate `knight_hits / knight_purchases`. Bursts are turns
whose candidate `TRAIN` order contains `>= 2` friendly Knight barracks IDs.
“Sync holds” are exact turns where the sync condition suppressed an affordable
Knight order (`sync_trigger_turns` also recorded in `results.json`). 2nd-bar
rate/turn is the share of games with a second accepted Knight barracks
(`Events.build == 2`) and its mean build turn. Actions/trains changed are
per-turn differences vs frozen CR-009 run on the identical observation stream.

### Gold profile

| Config | Contacts/batch overall | vs `empress` | vs `empress_v3` | Bursts/game (total) | Burst games | Sync holds/game (total) | 2nd-bar rate / mean turn | Actions / trains changed per game | Latency p99 / max ms (pooled profiles) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| `cr009_ctrl` | 1.8749 | 1.7536 | 1.9757 | 0.286 (55) | 24 | 2.802 (538) | 0.266 / 176.0 | 0.00 / 0.00 | 0.0831 / 3.0858 |
| `sync_t180` | 1.9154 | 1.7621 | 2.0436 | 0.135 (26) | 16 | 1.578 (303) | 0.266 / 176.0 | 0.00 / 0.31 | 0.0624 / 0.1244 |
| `sync_ready2_t195` | 1.8890 | 1.7427 | 2.0106 | 0.188 (36) | 19 | 2.099 (403) | 0.266 / 176.0 | 0.00 / 0.22 | 0.0835 / 3.0662 |
| `bar2_inc7` | 1.9578 | 1.7950 | 2.0974 | 0.359 (69) | 27 | 3.714 (713) | 0.271 / 160.8 | 5.39 / 0.00 | 0.0619 / 0.1226 |
| `bar2_inc7_sync_t180` | 1.9845 | 1.8058 | 2.1378 | 0.214 (41) | 20 | 2.276 (437) | 0.271 / 160.8 | 5.39 / 0.32 | 0.0820 / 3.1055 |
| `bar2_fortress6_sync_t180` | 2.0123 | 1.9763 | 2.0433 | 0.214 (41) | 21 | 2.354 (452) | 0.312 / 163.6 | 8.32 / 0.36 | 0.0624 / 0.1222 |
| `bar2_fortress6_ready2_t195` | 2.0303 | 1.9566 | 2.0942 | 0.271 (52) | 24 | 3.016 (579) | 0.312 / 163.6 | 8.32 / 0.23 | 0.0708 / 3.0994 |
| `bar2_inc6_ready2_t180` | 1.9641 | 1.9067 | 2.0139 | 0.234 (45) | 22 | 2.635 (506) | 0.323 / 161.7 | 8.72 / 0.35 | 0.0760 / 3.2222 |

### Converged profile

| Config | Contacts/batch overall | vs `empress` | vs `empress_v3` | Bursts/game (total) | Burst games | Sync holds/game (total) | 2nd-bar rate / mean turn | Actions / trains changed per game |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| `cr009_ctrl` | 1.8973 | 1.6785 | 2.0856 | 0.427 (82) | 33 | 4.370 (839) | 0.260 / 170.6 | 0.00 / 0.00 |
| `sync_t180` | 1.9078 | 1.6566 | 2.1251 | 0.224 (43) | 23 | 2.307 (443) | 0.260 / 170.6 | 0.00 / 0.46 |
| `sync_ready2_t195` | 1.9063 | 1.6945 | 2.0887 | 0.307 (59) | 31 | 3.109 (597) | 0.260 / 170.6 | 0.00 / 0.31 |
| `bar2_inc7` | 1.9132 | 1.8472 | 1.9698 | 0.406 (78) | 35 | 4.708 (904) | 0.312 / 167.6 | 6.22 / 0.00 |
| `bar2_inc7_sync_t180` | 1.9045 | 1.8114 | 1.9849 | 0.240 (46) | 22 | 2.948 (566) | 0.312 / 167.6 | 6.22 / 0.44 |
| `bar2_fortress6_sync_t180` | 1.9160 | 1.6858 | 2.1236 | 0.266 (51) | 22 | 3.271 (628) | 0.380 / 159.5 | 8.23 / 0.52 |
| `bar2_fortress6_ready2_t195` | 1.9388 | 1.7170 | 2.1386 | 0.344 (66) | 28 | 3.922 (753) | 0.380 / 159.5 | 8.23 / 0.35 |
| `bar2_inc6_ready2_t180` | 1.8754 | 1.6451 | 2.0869 | 0.240 (46) | 20 | 3.010 (578) | 0.370 / 158.8 | 8.53 / 0.49 |

Pooled overall (both profiles, both opponents) contacts/batch:
`cr009_ctrl` 1.8861, `sync_t180` 1.9116, `sync_ready2_t195` 1.8977,
`bar2_inc7` 1.9354, `bar2_inc7_sync_t180` 1.9443,
`bar2_fortress6_sync_t180` 1.9638, `bar2_fortress6_ready2_t195` 1.9843,
`bar2_inc6_ready2_t180` 1.9197. Pooled latency p99 is
0.0619–0.0835 ms; exact max per config is 0.1222–3.2222 ms (all `< 5 ms`;
occasional single-turn host scheduling/cost outlier is visible in the max while
p99 remains below 0.084 ms).

Mechanism readout:

* **Smart sync (`sync_t180`, `sync_ready2_t195`)** reduces both sync holds and
  simultaneous bursts as intended (Gold holds `2.802 → 1.578 / 2.099` per game;
  bursts `0.286 → 0.135 / 0.188`), while keeping late-K at or near CR-009
  (`1.004–1.025` Gold). Contacts/batch against direct Empress changes only
  +0.0085 / −0.0109 Gold and −0.0219 / +0.0160 Converged; canonical Gold
  direct-Empress score falls `−1.04 pp` for both, so earlier sync cutoffs do not
  improve the primary Boss objective on dev.
* **2nd-barracks gating (`bar2_*`)** lowers the second-barracks build turn
  (`176.0 → 160.8–161.7` Gold, `170.6 → 158.8–167.6` Converged) and raises the
  2nd-bar rate (`0.266 → 0.271–0.323` Gold, `0.260 → 0.312–0.380` Converged).
  It materially raises contacts/batch vs direct Empress (`1.7536 → up to
  1.9763` Gold) and `empress_v3` score (`0.7344 → up to 0.7865` Gold), but also
  increases bursts/holds for `bar2_inc7`, reduces late-K retention below the
  `0.95` gate (`0.924–0.966` Gold), and regresses Gold direct-Empress score
  (`−2.08` to `−5.73 pp`) and late deaths (`64 → 66–67`).

## Advance checks

Criterion (dev screen only): all 11 canonical gates passed AND early deaths
`≤ cr009_ctrl` in both profiles AND late deaths `≤ cr009_ctrl` in both profiles
AND Gold overall gain vs `cr009_ctrl` `≥ +1.5 pp` AND Gold direct-Empress gain
`≥ +1.0 pp` AND Converged overall gain `≥ 0.0 pp`.

| Config | All 11 gates | Early deaths ≤ ctrl (G/C) | Late deaths ≤ ctrl (G/C) | Gold overall Δ pp | Gold direct Empress Δ pp | Conv overall Δ pp | Advance |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| `cr009_ctrl` | no (`survival`) | yes (2/6) | yes (64/61) | +0.00 | +0.00 | +0.00 | no (control) |
| `sync_t180` | no (`survival`) | yes (2/6) | yes (64/61) | −0.35 | −1.04 | −0.35 | no |
| `sync_ready2_t195` | no (`survival`) | yes (2/6) | yes (64/61) | −0.52 | −1.04 | −0.17 | no |
| `bar2_inc7` | no | yes (2/6) | no (67/61) | +0.26 | −2.08 | +1.30 | no |
| `bar2_inc7_sync_t180` | no | yes (2/6) | no (67/62) | −0.52 | −2.60 | +0.69 | no |
| `bar2_fortress6_sync_t180` | no | no (4/6) | no (66/56) | −1.48 | −5.21 | +1.82 | no |
| `bar2_fortress6_ready2_t195` | no | no (4/6) | no (66/56) | −1.30 | −5.21 | +1.91 | no |
| `bar2_inc6_ready2_t180` | no | no (4/6) | no (66/57) | −1.22 | −5.73 | +1.39 | no |

**`best_candidate.cpp` is omitted**: `advance_summary.any_advanced = false`.

## Verification performed

```sh
# Full reproducible stage runner (strict compile -> 1,920-row control identity
# -> ASan/UBSan smoke -> canonical screen for 8 configs -> telemetry -> results)
python3 products/code_royale/experiments/cr010_wave3/double_wave_tempo/run_track.py

# Canonical scoring command form per config (run_track.py invokes exactly this
# with --workers and explicit locked empress_v3 macros)
python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
  --mode screen \
  --candidate build/cr010_wave3/double_wave_tempo/candidates/0_cr009_ctrl.cpp \
  --label cr009_ctrl \
  --seeds products/code_royale/experiments/cr009/dev.seeds \
  --out build/cr010_wave3/double_wave_tempo/score_cr009_ctrl.json \
  --markdown build/cr010_wave3/double_wave_tempo/score_cr009_ctrl.md

# Direct strict compile example (all 8 wrappers and telemetry.cpp passed)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/double_wave_tempo/telemetry.cpp \
  -o build/cr010_wave3/double_wave_tempo/telemetry

# Repository hygiene
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed:

* Strict `g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror`: all 8 generated
  candidates + `telemetry.cpp` compile with 0 warnings (empty compiler stderr).
* Control identity: `cr009_ctrl` vs frozen
  `products/code_royale/experiments/cr009/candidate.cpp` on all **1,920**
  canonical games is byte-identical (both output SHA-256
  `64a04f850fbd42a4b49da03859f7ff1eed96ea5bc1c6139917894f523a8c5cc9`), 0
  warnings/faults.
* ASan+UBSan smoke (`-O1 -g -fsanitize=address,undefined
  -fno-sanitize-recover=all`): 80 arena games/config × 8 = 640 games plus 16
  telemetry games/config × 8 = 128 games, exit 0, empty sanitizer stderr, 0
  errors/warnings/faults.
* Latency: max turn latency across all 8 configs pooled over 710,584 candidate
  `play()` calls is **3.2222 ms** (`< 5 ms`), p99 ≤ **0.0835 ms**.
* Canonical screen scorecards: `cr009_ctrl` and all `sync_*` variants fail only
  `survival` (matching the unchanged control on locked `empress_v3`); all
  `bar2_*` variants additionally fail `enemy_hp` and `late_knights`, with
  `bar2_fortress6_*` / `bar2_inc6_*` also failing `overall_gain` and
  `direct_empress`.
* Hygiene: both `python3 -m factory.publish hygiene` and
  `--staged` report `"issues": []` (0 issues).

## Caveats

* All numbers are deterministic offline simulator outputs on the 48
  `cr009/dev.seeds` layouts; they are not live-ladder probabilities. Bootstrap
  CIs resample whole layouts and do not include simulator or opponent model
  uncertainty.
* This is a dev-screen exploration; no reserved/holdout seed evaluation was
  performed and no configuration advances.
* `variants.hpp` is a full parameterized copy of the frozen CR-009 policy so
  config 0 is byte-identical; only the second-Knight-barracks branch and the
  sync condition are parameterized.
* Telemetry latency measures wall-clock `steady_clock` time around each
  candidate `play()` call; telemetry configs are serialized to avoid
  cross-process contention. Occasional single-turn max outliers (~3.1–3.2 ms)
  are still far below the 5 ms cap while p99 stays below 0.084 ms.
* The frozen canonical scorer caches its own CR-005 baseline matrix and
  compiled arena binary under its default ignored `build/cr010_wave3/arena/`
  path; all track-specific wrappers, binaries, scorecards and sanitizer builds
  are under ignored `build/cr010_wave3/double_wave_tempo/`.
