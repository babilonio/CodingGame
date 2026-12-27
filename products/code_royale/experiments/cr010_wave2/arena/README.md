# CR-010 Wave 2 · Two-Axis Evaluation Arena

Offline C++17/Python harness that judges Wave-2 candidates on two axes with
non-compensatory ANDed gates, and verifies the gates against known live-screen
controls. No CodinGame API or network access is used. Frozen files are not
modified.

## Files

| File | Role |
| --- | --- |
| [`empress_v2.hpp`](empress_v2.hpp) | Self-contained public-observation-only upgraded independent Empress opponent engine. Zero includes of `cr008/panel.hpp`, `cr009/panel.hpp`, `sim.hpp`; no `royale::sweep` or shared collision simulator. Locked at revision 8. |
| [`two_axis_arena.cpp`](two_axis_arena.cpp) | Modular arena compiled with `-DCANDIDATE_HEADER=\"path/to/candidate.cpp\"` (any `#define LOCAL_ARENA` bot with `namespace strategy::Player`). Reads `<axis> <seed> <seat> <opponent> <profile>` jobs on stdin and writes one CSV row per game. |
| [`score_candidate.py`](score_candidate.py) | CLI that compiles/runs the arena for a candidate plus CR-005 baseline, computes the full Two-Axis non-compensatory scorecard (JSON + Markdown), and emits `PASS` / `HOLD`. `--audit` scores CR-005..CR-009. |
| [`control_audit.json`](control_audit.json) | Reproducible audit of CR-005, CR-006, CR-007, CR-008, CR-009 on the 48 `cr009/dev.seeds` layouts (JSON). |
| `README.md` | This document. |

All build outputs go under the ignored `build/cr010_wave2/arena/` directory.

## Matrix

* Seeds: `products/code_royale/experiments/cr009/dev.seeds` — **48 layouts × 2 seats = 96 games/opponent**.
* **Axis 1 (opponent panel):** `cr009/panel.hpp` opponents
  `empress`, `rampart`, `grow`, `wall`, `blitz` plus `empress_v2` (6 opponents
  × 48 × 2 = **576 games per profile**), evaluated under two physics profiles:
  * `gold` = `royale::liveGold` (250 turns, 25 Knight HP, `birthPasses=1`)
  * `converged` = `Profile{250, 25, 999}` (`birthPasses=999`)
  * Total Axis 1 = **1152 games** per candidate.
* **Axis 2 (direct head-to-head ladder control):** paired matches against
  `cr005` (`42109365`), `cr007`, `cr008`, `cr009`, candidate occupies the
  job's seat and the reference occupies the other seat
  (4 references × 48 × 2 = **384 games**, `gold` profile).
* Total **1536 games per candidate**, plus the cached CR-005 baseline matrix.

## Non-compensatory gates (all ANDed)

`score_candidate.py` emits `PASS` only if every gate below passes; otherwise
`HOLD` and the failed gate names.

| Gate | Explicit requirement |
| --- | --- |
| `axis1_overall_gain` | Axis 1 paired mean score gain vs CR-005 **> 0** and 95% whole-layout bootstrap CI lower bound **> 0** under **both** `gold` and `converged`. Bootstrap resamples 48 layouts 10,000 times (seed 900996). |
| `axis2_head_to_head` | Direct Axis 2 score vs CR-005 **> 50%** (strict: `2W + D > N`) **and** score vs CR-007 **≥ CR-005's score vs CR-007** (exact doubled-point comparison). |
| `anti_cr007_enemy_hp` | Mean paired `enemy_hp_delta` vs CR-005 **≤ 0.0** in all of: Axis 1 `gold` overall, Axis 1 `converged` overall, Axis 1 `gold` Empress proxies (`empress` + `empress_v2`), Axis 1 `converged` Empress proxies, and Axis 2 overall. |
| `anti_cr008_late_training` | T181+ Knight purchases per exposed turn on paired games both reaching T181: retention ratio **≥ 0.95** overall, **≥ 0.90** on Empress proxies (`empress` + `empress_v2`), and **≥ 0.90** on `empress_v2`, under both profiles. |
| `worst_subgroup_floor` | Minimum Axis 1 paired gain across both seats, three starting-HP bands (`25–45`, `50–70`, `75–100` via the seed-derived starting HP), all six panel opponents, and Empress proxies **≥ −2.0 pp**, under both profiles. |
| `runtime_hygiene` | Zero faults and zero warnings across all candidate and baseline rows. |

## Usage

```sh
# Strict standalone compile
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave2/arena/two_axis_arena.cpp \
  -o build/cr010_wave2/arena/two_axis_arena

# Score one candidate (JSON + Markdown + PASS/HOLD line)
python3 products/code_royale/experiments/cr010_wave2/arena/score_candidate.py \
  --candidate products/code_royale/experiments/cr007/candidate.cpp --label cr007 \
  --out build/cr010_wave2/arena/score_cr007.json \
  --markdown build/cr010_wave2/arena/score_cr007.md

# Full control audit (reproduces control_audit.json)
python3 products/code_royale/experiments/cr010_wave2/arena/score_candidate.py \
  --audit --out products/code_royale/experiments/cr010_wave2/arena/control_audit.json
```

Options: `--seeds <file>`, `--workers <n>` (default `min(12, cpu)`),
`--refresh-baseline`, `--out`, `--markdown`, `--audit`.
The baseline (CR-005) matrix and compiled arena binaries are cached under
`build/cr010_wave2/arena/` keyed by source digests.

## `empress_v2` calibration and 8-revision lock

`empress_v2.hpp` is an independent public-observation-only engine matching the
observed Boss family (T1 MINE → T10 BARRACKS-KNIGHT → T11 TRAIN → T15 TOWER,
Knight-only production, overlapping reinforced tower fortress, sustained
training). It consumes only a `View` built from `Game::observe` plus public
gold/touched and rolls out its own analytic Knight motion/tower-fire model.

**Hard tuning cap honoured: 8 discrete revisions were tried, then the engine
was frozen at revision 8 immediately without further tuning.**

| Rev | Change | Score vs CR-005 (96 dev games, gold) | Total / late T181+ TRAIN | Warnings / early deaths |
| ---: | --- | ---: | ---: | ---: |
| 1 | Initial analytic build + tower fortress + rollout kiting | 6.2% | 6.52 / 0.70 | 34 / 43 |
| 2 | Fix hidden neutral-site gold filter (`-1`), opening timing, economy priority | 12.5% | 8.08 / 1.40 | 0 / 20 |
| 3 | Backline mine scoring, fortress-anchored kiting, tower priority | 13.5% | 8.34 / 2.02 | 0 / 7 |
| 4 | Burst-tower state, T1 BUILD MINE request, travel-weighted site scoring | 12.5% | 8.22 / 1.79 | 0 / 6 |
| 5 | Economy-first high-cap mine upgrades and expansion | 16.7% | 9.95 / 1.25 | 0 / 7 |
| 6 | Reduced kiting radius, 4-tower hard floor, mine expansion first | 8.3% | 10.69 / 2.65 | 0 / 5 |
| 7 | Forward clustered towers, backline mines, reweighted kiting | 7.8% | 9.90 / 2.71 | 0 / 4 |
| **8** | **Locked targets, CR-005-style hit-first kiting without horizon discount, BUILD-request travel, nearest-neighbour site locking** | **21.4%** | **8.58 / 1.64** | **0 / 14** |

### Revision 8 calibration vs live Boss and W1 independent engine

| Metric | Live Boss logs (8 replays) | W1 `empress_fortress` | `empress_v2` rev 8 |
| --- | ---: | ---: | ---: |
| First MINE request | 1.0 | — | 1.00 |
| First BARRACKS-KNIGHT | 10.5 | — | 11.94 |
| First TRAIN | 11.5 | 10.54 | 12.94 |
| First TOWER | 15.5 | 13.62 | 15.99 |
| Total TRAIN commands | 14.25 | 9.46 | 8.58 |
| T181+ TRAIN commands | 3.25 | 0.96 | 1.64 |
| Archer / Giant requests | 0 / 0 | 0 / 0 | 0 / 0 |
| Unique tower sites | 8.0 | ~5.2 | 4.03 |
| Peak towers | 5.62 | 4.97 | 3.37 |
| Heavy tower-turns (HP ≥ 600) | 285 | 207 | 159 |
| MOVE commands / WAIT commands | 160.5 / 0 | 175.4 / 0.09 | 95.4 / 0 |
| Mean target distance from center | 664.5 | — | 534.5 |
| Accepted builds M / T / BK | — | — | 6.26 / 36.37 / 1.01 |
| Requested builds M / T / BK | 15.5 / 70.9 / 1.6 | — | 47.8 / 64.2 / 1.19 |
| Score vs CR-005 | 2W–2L (4-game screen) | 14.6% | **21.4%** |
| Warnings / faults | n/a | 0 / 0 | 0 / 0 |
| Mean game length | 250 | — | 208.6 |

**Honest status at the cap:** revision 8 improved the engine over W1
`empress_fortress` (score vs CR-005 14.6% → 21.4%, late TRAIN 0.96 → 1.64,
first TOWER 13.62 → 15.99) and keeps the Boss Knight-only and no-WAIT profile,
but it did **not** reach the ≥35% vs CR-005 target or the live 13–15 total /
~3 late TRAIN calibration. It also under-builds/maintains towers relative to
live Boss (unique tower sites 4.0 vs 8.0, peak 3.4 vs 5.6) and over-reports mine
requests because BUILD is reused while travelling. Per the hard 8-revision
cap, tuning stopped here and this revision is locked; any future
`empress_v2` work is a new Wave/ticket, not further tuning in this file.

## Control audit: known live-screen failures rejected

`control_audit.json` records `score_candidate.py --audit` over the five known
controls on the 48 dev layouts. Results:

| Control | Verdict | Failed gates | Axis 1 gold gain pp (CI lo) | Axis 1 conv gain pp (CI lo) | Axis 2 vs CR-005 | Axis 2 vs CR-007 (CR-005 base) | Enemy HP Δ gold/conv/proxy-gold/proxy-conv/Axis2 | Late-K gold (overall/proxy/v2) | Late-K conv (overall/proxy/v2) |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| CR-005 | HOLD | `axis1_overall_gain`, `axis2_head_to_head` | 0.00 (0.00) | 0.00 (0.00) | 0.500 | 0.354 (0.354) | 0 / 0 / 0 / 0 / 0 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| CR-006 | HOLD | `axis1_overall_gain`, `anti_cr007_enemy_hp`, `anti_cr008_late_training`, `worst_subgroup_floor` | −2.95 (−9.38) | +3.99 (−2.00) | 0.547 | 0.370 (0.354) | +5.02 / +4.65 / +6.99 / +5.88 / +5.46 | 0.682 / 0.662 / 0.667 | 0.624 / 0.648 / 0.716 |
| **CR-007** | **HOLD** | `anti_cr007_enemy_hp`, `anti_cr008_late_training` | +12.76 (+7.90) | +13.89 (+7.81) | 0.646 | 0.500 (0.354) | **+1.85 / +2.35 / +0.71 / +0.98 / +2.06** | 0.983 / 0.922 / **0.894** | 0.978 / 0.930 / 0.939 |
| **CR-008** | **HOLD** | `anti_cr008_late_training` | +16.49 (+11.46) | +18.40 (+12.85) | 0.693 | 0.557 (0.354) | −5.17 / −3.36 / −0.88 / −4.27 / −4.08 | **0.862 / 0.825 / 0.796** | **0.805 / 0.877** / 0.979 |
| CR-009 | PASS | — | +6.16 (+3.99) | +5.56 (+2.43) | 0.552 | 0.370 (0.354) | −2.80 / −2.52 / −2.59 / −1.03 / −1.19 | 1.013 / 1.004 / 0.963 | 1.040 / 1.033 / 1.035 |

Explicit rejection verification:

* **CR-007 rejected** — passes overall gain, head-to-head, and subgroup floor,
  but fails `anti_cr007_enemy_hp`: enemy terminal HP delta vs CR-005 is
  **+1.85** (`gold` overall), **+2.35** (`converged` overall), **+0.71/+0.98**
  on Empress proxies, and **+2.06** on Axis 2, all > 0. It also fails
  `anti_cr008_late_training` through the gold `empress_v2` late-Knight ratio
  **0.894 < 0.90** (gold proxies 0.922, overall 0.983).
* **CR-008 rejected** — passes overall gain (+16.49/+18.40), Axis 2
  head-to-head, enemy HP and subgroup floor, but fails
  `anti_cr008_late_training`: T181+ Knight retention is **0.862** gold overall
  (< 0.95), **0.825** gold proxies (< 0.90), **0.805** converged overall
  (< 0.95), **0.877** converged proxies (< 0.90), with `empress_v2` gold
  0.796. This is the intended anti-CR-008 guardrail.
* **CR-006** is rejected by four gates (negative gold gain / CI, +enemy HP
  inflation, late-Knight collapse, and worst subgroup floor −9.17 pp).
* **CR-009** clears every gate on this dev-seed arena (as anticipated by the
  Wave 1 calibration preview); it remains held from its own sealed 160-layout
  evaluation and is not a release candidate. No live claim is made.
* **CR-005** is the baseline and fails the strictly positive gain and > 50%
  head-to-head requirements by construction.

## Verification performed

```sh
# Strict C++17 build (0 warnings, -Werror)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave2/arena/two_axis_arena.cpp \
  -o build/cr010_wave2/arena/strict_build

# Python syntax check
python3 -m py_compile products/code_royale/experiments/cr010_wave2/arena/score_candidate.py

# ASan/UBSan smoke across Axis 1 (both profiles) + Axis 2, 3 seeds x 2 seats:
# 96 games, 0 sanitizer diagnostics/stderr bytes, 0 warnings, 0 faults.
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer \
  -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave2/arena/two_axis_arena.cpp \
  -o build/cr010_wave2/arena/asan_build

# Full audit and repository hygiene
python3 products/code_royale/experiments/cr010_wave2/arena/score_candidate.py \
  --audit --out products/code_royale/experiments/cr010_wave2/arena/control_audit.json
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed: strict C++ build clean; Python compile OK; ASan/UBSan smoke 96/96
rows with 0 warnings, 0 faults, empty stderr; control audit confirms CR-007 and
CR-008 rejected; both hygiene invocations report `"issues": []`.

## Caveats

* All results are deterministic simulator outputs on `cr009/dev.seeds`; they
  are not live-ladder probability estimates. Layout bootstrap intervals omit
  simulator and opponent uncertainty.
* `empress_v2` is intentionally public-observation-only and contains no shared
  simulator sweep; its rollout is an approximation and remains below the live
  Boss profile and the 35% dev-strength target, as documented above.
* The Arena's `empress_v2` uses requested BUILD orders while travelling, so its
  command-level build counts overstate accepted builds; accepted builds are
  also reported in the calibration table.
* CR-009 passing this dev-seed arena does not override its sealed evaluation
  hold; the gate suite is a guardrail against the observed CR-007/CR-008
  failure modes, not proof against novel exploits.
