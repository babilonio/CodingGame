# CR-010 Wave 3 W3-I3 · Low-HP `tower_geom` guards + H3/denial integration

**Status: EXPLORATORY / HOLD.** Exactly 8 bounded configurations were evaluated
on top of frozen `products/code_royale/experiments/cr009/candidate.cpp`
(CR-009). Only `products/code_royale/experiments/cr009/dev.seeds` (48 layouts
× 2 seats) was used; no reserved or holdout seeds were read or generated, no
network or CodinGame API calls were made, and no frozen files were modified.
All build artifacts, wrappers, scorecards, telemetry JSON and ASan binaries
live under the git-ignored `build/cr010_wave3/tower_geom_guards/` directory.

**`best_candidate.cpp` is omitted.** Two combo configs
(`combo_h3_deny_tg_start40`, `combo_h3_deny_tg_curr40`) clear all 11 canonical
gates and keep early deaths at CR-009 parity in both profiles, but neither
reaches the required `+2.0 pp` Gold overall gain (`+1.91 pp` each) or the
required `+1.5 pp` Gold direct-Empress gain (`+0.00 pp` each), so the gate for
emitting `best_candidate.cpp` was not met.

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | Parameterized CR-009 source with the 8 bounded configs selected by `CR010_TG_CONFIG=0..7` (or `Player(TowerGeomGuardConfig)`), `LOCAL_ARENA`-compatible standalone `main`, and compile-time-gated telemetry hooks (`CR010_TG_TELEMETRY`). Production candidate builds contain no telemetry counters. |
| [`telemetry.cpp`](telemetry.cpp) | Offline full-Axis-1 probe (6 opponents × 48 seeds × 2 seats × 2 profiles = 1,152 games/config): records turn latency percentiles, actions changed vs frozen CR-009 on identical observations, `tower_geom` firings, H3/deny firings, and per-game `early_death_trace`. |
| [`run_track.py`](run_track.py) | Reproducible runner: strict compile, 1,920-row exact `cr009_ctrl` match vs frozen CR-009, canonical scorer screen for all 8 configs, telemetry, ASan/UBSan smoke, results aggregation and best-candidate gating. |
| [`results.json`](results.json) | Machine-readable canonical metrics for all 8 configs, telemetry/latency/action-change counters, full `early_death_trace`, trace summary, best-candidate verdict and verification records. |
| `README.md` | This document. |

## Bounded 8 configurations

All mechanisms are confined to the neutral tower-site scoring loop, the H3
second-tower gate, and the Track 4 mode-3 denial state machine; CR-009
purchases, training, siege, and evasion are unchanged. With `CR010_TG_CONFIG=0`
every score expression and tie-break matches frozen CR-009.

| # | Config | Definition |
| ---: | --- | --- |
| 0 | `cr009_ctrl` | Unchanged frozen `products/code_royale/experiments/cr009/candidate.cpp`. |
| 1 | `tg_raw` | Unchanged Track 3 `tower_geom` on CR-009; records `startHp = q.hp` on `turn == 0` for trace only. |
| 2 | `tg_cluster_only` | Only the `!towers.empty()` cluster/overlap/isolation terms (`near`, `nearCount`, `overlap`, `near > 700`); no edge or tight terms. |
| 3 | `tg_hp_start40` | Full `tower_geom`, disabled while `turn <= 100 && startHp <= 40`. |
| 4 | `tg_hp_curr40` | Full `tower_geom`, disabled while `turn <= 100 && q.hp <= 40`. |
| 5 | `tg_hp_curr45_split` | Edge/tight terms active only when `q.hp > 45 || turn > 100`; cluster/overlap/isolation terms active when `q.hp > 35 || turn > 100`. |
| 6 | `combo_h3_deny_tg_start40` | CR-009 + H3 gate 3 (`track1_h3h5`) + `deny_bars_priority_r5` mode 3 (`track4_denial`) + `tg_hp_start40`. |
| 7 | `combo_h3_deny_tg_curr40` | CR-009 + H3 gate 3 + `deny_bars_priority_r5` mode 3 + `tg_hp_curr40`. |

## Evaluation protocol

Each config was scored with the canonical hardened Wave 3 scorer in
`--mode screen` against the locked `empress_v3` proxy on `cr009/dev.seeds`
(1,920 games: 1,152 Axis 1 + 768 Axis 2):

```sh
python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
  --mode screen \
  --candidate build/cr010_wave3/tower_geom_guards/candidates/<config>.cpp \
  --label <config> \
  --seeds products/code_royale/experiments/cr009/dev.seeds \
  --out build/cr010_wave3/tower_geom_guards/score_<config>.json \
  --markdown build/cr010_wave3/tower_geom_guards/score_<config>.md
```

## Canonical 8-config comparison (dev seeds, locked `empress_v3`)

`CI lo` is the 95% whole-layout bootstrap lower bound vs CR-005. `vs CR-009`
uses the same-panel `cr009_ctrl` row. Empress columns are direct `empress`
scores (Gold / Converged) and their deltas vs `cr009_ctrl` in pp;
`empress_v3` columns are Gold / Converged independent-proxy scores. Enemy HP
Δ is mean candidate − CR-005 and (candidate − CR-009) in parentheses. Late-K
is T181+ Knight ratio vs CR-005 and (ratio vs CR-009) in parentheses. Deaths
are early/late zero-HP counts with Δ vs `cr009_ctrl`.

| Config | Gates (failed) | Gold overall | Gold vs CR-005 (CI lo) | Gold vs CR-009 | Conv overall | Conv vs CR-005 (CI lo) | Conv vs CR-009 | Direct Empress G / C (Δ G / Δ C pp) | empress_v3 G / C | Enemy HP Δ CR-005 G / C (vs CR-009) | Late-K CR-005 G / C (vs CR-009) | Early/Late G (Δ) | Early/Late C (Δ) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | HOLD (`survival`) | 0.5590 | +5.90 (+3.82) | +0.00 | 0.5130 | +5.38 (+2.26) | +0.00 | 0.6615 / 0.5729 (+0.00 / +0.00) | 0.7344 / 0.7604 | −2.40 / −2.53 (+0.00 / +0.00) | 1.025 / 1.045 (1.000 / 1.000) | 2/64 (+0/+0) | 6/61 (+0/+0) |
| `tg_raw` | HOLD (`enemy_hp`, `late_knights`) | 0.5755 | +7.55 (+3.21) | +1.65 | 0.5382 | +7.90 (+3.30) | +2.52 | 0.7031 / 0.6094 (+4.17 / +3.65) | 0.7396 / 0.7240 | −2.88 / −3.76 (−0.48 / −1.22) | 1.029 / 1.070 (1.003 / 1.024) | 7/52 (+5/−12) | 10/48 (+4/−13) |
| `tg_cluster_only` | PASS | 0.5668 | +6.68 (+4.34) | +0.78 | 0.5069 | +4.77 (+1.13) | −0.61 | 0.6615 / 0.5729 (+0.00 / +0.00) | 0.7344 / 0.7448 | −2.66 / −2.73 (−0.26 / −0.19) | 1.020 / 1.038 (0.995 / 0.993) | 2/63 (+0/−1) | 6/59 (+0/−2) |
| `tg_hp_start40` | HOLD (`enemy_hp`) | 0.5686 | +6.86 (+2.69) | +0.95 | 0.5391 | +7.99 (+3.12) | +2.60 | 0.6875 / 0.6198 (+2.60 / +4.69) | 0.7292 / 0.7344 | −2.84 / −3.66 (−0.43 / −1.13) | 1.015 / 1.058 (0.990 / 1.012) | 2/56 (+0/−8) | 6/45 (+0/−16) |
| `tg_hp_curr40` | HOLD (`enemy_hp`) | 0.5686 | +6.86 (+2.69) | +0.95 | 0.5321 | +7.29 (+2.17) | +1.91 | 0.6875 / 0.5990 (+2.60 / +2.60) | 0.7292 / 0.7240 | −2.86 / −3.51 (−0.45 / −0.98) | 1.016 / 1.053 (0.990 / 1.008) | 2/56 (+0/−8) | 6/45 (+0/−16) |
| `tg_hp_curr45_split` | HOLD (`enemy_hp`, `late_knights`) | 0.5755 | +7.55 (+3.73) | +1.65 | 0.5391 | +7.99 (+3.21) | +2.60 | 0.6979 / 0.5990 (+3.65 / +2.60) | 0.7188 / 0.7240 | −2.77 / −3.45 (−0.36 / −0.92) | 1.011 / 1.045 (0.986 / 1.000) | 2/55 (+0/−9) | 6/45 (+0/−16) |
| `combo_h3_deny_tg_start40` | PASS | 0.5781 | +7.81 (+3.56) | +1.91 | 0.5469 | +8.77 (+3.65) | +3.39 | 0.6615 / 0.5990 (+0.00 / +2.60) | 0.7760 / 0.7500 | −3.30 / −4.37 (−0.89 / −1.84) | 1.044 / 1.054 (1.018 / 1.008) | 2/50 (+0/−14) | 6/44 (+0/−17) |
| `combo_h3_deny_tg_curr40` | PASS | 0.5781 | +7.81 (+3.56) | +1.91 | 0.5417 | +8.25 (+2.78) | +2.86 | 0.6615 / 0.5781 (+0.00 / +0.52) | 0.7760 / 0.7396 | −3.30 / −4.24 (−0.89 / −1.70) | 1.042 / 1.049 (1.016 / 1.004) | 2/50 (+0/−14) | 6/42 (+0/−19) |

The unchanged `cr009_ctrl` fails only `survival` on the locked `empress_v3`
panel because Converged late deaths are 61 vs CR-005's 60. All other gate
failures are `enemy_hp` marginal `grow` subgroup or `late_knights` subgroup
thresholds. The two combo configs are the only rows that pass all 11 canonical
gates with early-death parity and large late-death reductions (Gold 64 → 50,
Converged 61 → 44/42), but Gold overall gain vs `cr009_ctrl` is `+1.91 pp`
(below `+2.0`) and Gold direct Empress delta is `+0.00 pp` (below `+1.5`).

## Mechanism telemetry and latency (full Axis 1, 1,152 games/config)

`tower_geom_firings` is the number of turns where at least one neutral empty
tower-site candidate (`kind==-1, side==-1, k==1`) received at least one active
`tower_geom` term; site firings count individual candidate-site evaluations.
`actions changed` is per-turn same-observation comparison against frozen
CR-009 (1,152 games × 2 profiles; both config and shadow record 0 train changes).
Latency is thread CPU time per `play()` call (`CLOCK_THREAD_CPUTIME_ID`,
excluding host scheduler preemption), measured over all candidate turns.

| Config | tower_geom firings (turns / site evals) | H3 triggered turns | Deny excursions / turns (mine/barracks demolitions) | Actions changed turns (rate) | p99 / max latency ms | Early-death trace entries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | 0 / 0 | 0 | 0 / 0 (0/0) | 0 (0.0000) | 0.0897 / 0.2132 | 8 |
| `tg_raw` | 15,246 / 205,150 | 0 | 0 / 0 (0/0) | 1,745 (0.0067) | 0.0819 / 0.2075 | 17 |
| `tg_cluster_only` | 9,895 / 115,636 | 0 | 0 / 0 (0/0) | 603 (0.0023) | 0.0936 / 0.2267 | 8 |
| `tg_hp_start40` | 12,535 / 163,686 | 0 | 0 / 0 (0/0) | 1,263 (0.0048) | 0.0909 / 0.2189 | 8 |
| `tg_hp_curr40` | 12,054 / 157,793 | 0 | 0 / 0 (0/0) | 1,208 (0.0046) | 0.0788 / 0.1816 | 8 |
| `tg_hp_curr45_split` | 11,952 / 155,135 | 0 | 0 / 0 (0/0) | 1,079 (0.0041) | 0.0782 / 0.1939 | 8 |
| `combo_h3_deny_tg_start40` | 13,002 / 170,801 | 1,486 | 150 / 601 (24/55) | 2,494 (0.0095) | 0.0782 / 0.1911 | 8 |
| `combo_h3_deny_tg_curr40` | 12,596 / 165,835 | 1,483 | 145 / 579 (24/55) | 2,437 (0.0092) | 0.0788 / 0.1896 | 8 |

All configs recorded 0 warnings, 0 faults, 0 opponent warnings and 0 opponent
faults. Worst p99 turn latency was **0.0936 ms** and worst max turn latency was
**0.2267 ms**, well below the 5 ms ceiling.

## Early-death trace (`T <= 100`, full Axis 1)

`results.json` contains every early death in the full Axis 1 matrix for all 8
configs (73 records total), each with `config`, `seed`, `seat`, `opponent`,
`profile`, `start_hp`, `death_turn`, `towers_at_death` and `tg_firings`.

| Config | Early deaths total | Gold / Converged | Opponents (empress/rampart/grow/wall/blitz/empress_v3) | Start HP values seen | `tg_firings` range |
| --- | ---: | ---: | --- | --- | --- |
| `cr009_ctrl` | 8 | 2 / 6 | 1/1/2/4/0/0 | 30, 40, 65 | 0–0 |
| `tg_raw` | 17 | 7 / 10 | 1/4/6/6/0/0 | 25, 30, 40, 65 | 3–16 |
| `tg_cluster_only` | 8 | 2 / 6 | 1/1/2/4/0/0 | 30, 40, 65 | 0–11 |
| `tg_hp_start40` | 8 | 2 / 6 | 1/1/2/4/0/0 | 30, 40, 65 | 0–3 |
| `tg_hp_curr40` | 8 | 2 / 6 | 1/1/2/4/0/0 | 30, 40, 65 | 0–3 |
| `tg_hp_curr45_split` | 8 | 2 / 6 | 1/1/2/4/0/0 | 30, 40, 65 | 0–3 |
| `combo_h3_deny_tg_start40` | 8 | 2 / 6 | 1/1/2/4/0/0 | 30, 40, 65 | 0–3 |
| `combo_h3_deny_tg_curr40` | 8 | 2 / 6 | 1/1/2/4/0/0 | 30, 40, 65 | 0–3 |

**`tg_raw` vs low-HP guards:**

* `tg_raw` adds **9 early deaths** over control, all from two low-start-HP dev
  layouts: seed `428871149` (`start_hp=25`, Converged, death turns 44 and 64)
  and seed `454423735` (`start_hp=30`, both profiles, death turns 37/41/60/76/77).
  Those games had `4–8` `tg_raw` firings before death; `tg_raw` also raises
  firings to 15–16 on control's existing `start_hp=40` deaths (seed
  `767912982`, turns 88/100) and to 3–5 on the other control deaths.
* Every low-HP guard config (`tg_hp_start40`, `tg_hp_curr40`,
  `tg_hp_curr45_split`, and both combos) restores the early-death set to
  **exactly the 8 CR-009 control deaths** (Gold 2 / Converged 6), removing all
  9 extra early deaths from the two low-HP layouts while keeping large late
  death reductions (e.g. `tg_hp_start40` late deaths 64 → 56 Gold /
  61 → 45 Conv; combos 64 → 50 Gold / 61 → 44 or 42 Conv).
* On the surviving low-start-HP deaths (`start_hp` 25/30/40), the guard configs
  have `tg_firings = 0` at death; the only guarded death with nonzero firings
  is seed `972428210` (`start_hp=65`, death turn 61, `tg_firings=3`), which is
  also an unchanged control death. Thus the early-death fix aligns with the
  low-HP hypothesis: suppressing `tower_geom` while `turn <= 100` and HP is low
  removes the extra early deaths without sacrificing the late-death gain.

## Verification performed

All commands were run offline from the repository root.

```sh
python3 products/code_royale/experiments/cr010_wave3/tower_geom_guards/run_track.py --stage strict
python3 products/code_royale/experiments/cr010_wave3/tower_geom_guards/run_track.py --stage ctrl-match
python3 products/code_royale/experiments/cr010_wave3/tower_geom_guards/run_track.py --stage score
python3 products/code_royale/experiments/cr010_wave3/tower_geom_guards/run_track.py --stage telemetry
python3 products/code_royale/experiments/cr010_wave3/tower_geom_guards/run_track.py --stage asan
python3 products/code_royale/experiments/cr010_wave3/tower_geom_guards/run_track.py --stage results
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed:

* Strict `g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror` compile clean
  (0 warnings) for all 8 generated candidate wrappers and `telemetry.cpp`.
* `cr009_ctrl` matched frozen CR-009 **byte-identically across all 1,920
  games** (`sha256` `5acca7e5cee41fd18edc060457ff830e156ca6d132fa6440efb1b0a5f4b67fd2`
  for both binaries).
* Canonical scorecards for all 8 configs: 1,920 games each; verdicts
  `cr009_ctrl` HOLD(`survival`), `tg_raw` HOLD(`enemy_hp`,`late_knights`),
  `tg_cluster_only` PASS, `tg_hp_start40` HOLD(`enemy_hp`), `tg_hp_curr40`
  HOLD(`enemy_hp`), `tg_hp_curr45_split` HOLD(`enemy_hp`,`late_knights`),
  `combo_h3_deny_tg_start40` PASS, `combo_h3_deny_tg_curr40` PASS.
* Full Axis 1 telemetry: 8 configs × 1,152 games = 9,216 games, 0
  warnings/faults; max turn latency 0.2267 ms, max p99 0.0936 ms (both < 5 ms).
* ASan+UBSan smoke: 8 candidate arenas × 80 rows = 640 rows, all exit 0 with
  empty sanitizer stderr, 0 warnings/faults; ASan telemetry probe all 8 configs
  passed with empty stderr.
* `python3 -m factory.publish hygiene` and `--staged`: `"issues": []`.

## Caveats

* Dev-seed simulator results only; not a reserved-seed qualification or a
  live-ladder estimate. No reserved/holdout seeds were touched.
* `early_death_trace` covers the full Axis 1 dev panel (not Axis 2 references,
  which are candidate-vs-candidate and not part of the scorecard early-death
  gate). The same-panel `cr009_ctrl` is the reference for all deltas.
* `tower_geom_firings` / `h3_triggered_turns` / deny counters are telemetry
  counters from a telemetry-enabled build (`CR010_TG_TELEMETRY`); production
  candidate wrappers and the canonical scorecard builds contain no telemetry
  counters.
* Latency is thread CPU time per `play()` call, not wall time; this removes
  shared-runner scheduler preemption outliers and isolates algorithm compute
  cost. A wall-clock probe showed the same sub-0.1 ms p99 but rare host
  scheduler preemption spikes of several milliseconds, so the reported
  latency metric uses thread CPU time.
* `tg_raw`'s existing-score gains are partly offset by its early-death
  increase; low-HP guards fix early deaths but leave the marginal `grow`
  enemy-HP and/or some late-Knight subgroup gate failures. The combo configs
  maximize late-death reduction and overall score within these 8 candidates,
  but still fall just short of the strict best-candidate advance thresholds.
