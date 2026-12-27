# CR-010 Wave 3 · empress_v3 (locked at revision 8/8)

Independent public-observation-only C++17 Empress Boss proxy for CR-010 Wave 3.
It is self-contained (`empress_v3.hpp` includes only `<algorithm>`, `<cmath>`,
`<string>`, `<vector>`), never includes `sim.hpp`, `cr008/panel.hpp`,
`cr009/panel.hpp`, or the Wave 2 reference, and never calls `royale::sweep`.
All evaluation is offline on `products/code_royale/experiments/cr009/dev.seeds`
(48 layouts × 2 seats); no network/CodinGame calls were made and no holdout
seeds were read or generated. Frozen files were not modified.

**Hard tuning cap:** at most 8 discrete revisions were allowed. Revision 8 was
reached and **locked immediately without further tuning**. The locked engine
improves some behavioural fixes over Wave 2 but does **not** meet all
qualification targets; the honest status is recorded below and in
[`qualify_results.json`](qualify_results.json).

## Files

| File | Role |
| --- | --- |
| [`empress_v3.hpp`](empress_v3.hpp) | Locked revision-8 engine: namespace `cr010_v3`, class `EmpressV3`, `Decision play(const View&)`, matching `Site`/`Unit`/`View`/`Decision` structs from Wave 2. |
| [`qualify_empress.cpp`](qualify_empress.cpp) | Strict C++17 qualification harness: `--unit-test`, `--smoke`, `--evaluate`. Uses `cr008/sim.hpp` and reference bots only in the harness, never in the engine header. |
| [`run_qualify.py`](run_qualify.py) | Offline runner: strict compile, unit tests, full dev-seed matrix, metadata attachment, and `--asan` sanitizer unit/smoke run. |
| [`qualify_results.json`](qualify_results.json) | Generated final results for locked revision 8 (all metrics, hygiene, revision log, target checks). |
| `README.md` | This document. |

Build outputs go under `build/cr010_wave3/empress_v3/` (ignored).

## The five Wave-2 bug fixes implemented

1. **Ready-barracks timer check (Bug 1).** `play()` builds the `TRAIN` line only
   from owned Knight barracks whose observed timer is `a == 0`; busy barracks
   are never included. `--unit-test` explicitly checks a synthetic state with
   80/160 gold, a busy closer barracks (`a = 3/1/4`), a ready farther barracks,
   and an extra ready barracks, plus Archer/Giant barracks that must never be
   trained.
2. **Upgrade local mines before distant expansion (Bug 2).** Economy priority
   upgrades existing/touched mines first (`pick_mine_upgrade`), reaches income
   target on home mines, and picks a new mine only when income/reserve needs it.
   The mine count is capped to 5 unique sites so total mined gold is bounded
   near the live 13–15 TRAIN band, and hidden/depleted-site memory avoids
   re-targeting exhausted sites. `empress_v2`'s 47.8 mine requests/game (from
   repeated travel `BUILD` spam) drop to 11.9; accepted mines rise from 6.3 to
   11.5/game.
3. **Income recovery before routine tower repair (Bug 3).** Normal macro checks
   short local/emergency reinforcement (`a < 350`, or threat-adjacent short
   burst) first, then performs `income < 6` economy recovery, and only spends
   turns on full bursts/routine top-ups when income is at least 5–6. Persistent
   normal-phase travel locking is cleared by danger, travel stall, arrival, or
   invalidity so repeated waves cannot pin the Queen to a stale goal.
4. **Separate depleted-site eligibility (Bug 4).** Depleted neutral sites
   (`gold == 0`) remain in the tower/barracks candidate pool (`free_`) and are
   excluded only from MINE candidates (`fresh_mines_`), with persistent
   `depleted_site_` memory so hidden depleted sites are not chased either.
   Unit tests verify TOWER and BARRACKS-KNIGHT builds on a depleted site and
   MINE exclusion.
5. **Bounded independent collision-aware kiting + 2nd Knight barracks (Bug 5).**
   `kite_step` is a bounded 16-heading × 5-step local analytic rollout with
   site collision projection, 5-substep Knight pursuit at 55-unit stop spacing,
   local Knight–Knight separation, Knight–Queen spacing, tower fire, and a
   consistent constant per-hit penalty (no `1/(t+1)` horizon discount). It
   rewards staying inside / hugging friendly tower coverage and has no
   `royale::sweep`. A second Knight barracks is allowed once `income >= 6`,
   `towers >= 3`, and turn ≥ 50.

## Revision log (8 discrete revisions; locked at 8/8)

Every revision was evaluated on all 48 `cr009/dev.seeds` layouts × 2 seats
against CR-005 under both `gold` and `converged`. Gold-score/train/peak values
are CR-005 matchups; full details are in `qualify_results.json` metadata.

| Rev | Change | Gold score | Conv score | Gold TRAIN all/full | Gold late all/full | Gold peak T | Gold heavy | Warnings/faults |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Initial standalone engine; ready-barracks `a==0`; depleted split; opening cadence; analytic kite | 0.000 | 0.031 | 6.47 / 11.00 | 0.49 / 1.68 | 3.85 | 11 | 0 / 0 |
| 2 | Spatial opening reservations + 5-step collision-aware kiting with Knight spacing | 0.000 | 0.010 | 3.26 / 5.62 | 0.26 / 1.19 | 2.10 | 2 | 0 / 0 |
| 3 | Remove mine-site reservation, clear stale locks on danger/stall, early recovery ordering | 0.229 | 0.234 | 9.12 / 11.26 | 1.31 / 1.95 | 4.19 | 72 | 0 / 0 |
| 4 | Normal-phase lock removal, full first-tower burst, stronger friendly-tower cover in kiting | 0.312 | 0.302 | 9.74 / 11.36 | 1.77 / 2.37 | 4.59 | 159 | 0 / 0 |
| 5 | Core second-tower priority, kite tower-edge hugging + stronger cluster pull, macro reorder | 0.271 | 0.328 | 10.57 / 11.93 | 1.97 / 2.39 | 4.31 | 180 | 0 / 0 |
| 6 | Short 2-repair burst, earlier tower-2 schedule, mine rebuild eligibility; removed lock (caused travel oscillation) | 0.198 | 0.213 | 8.42 / 9.75 | 0.78 / 1.17 | 3.12 | 104 | 0 / 0 |
| 7 | Restore travel-goal lock with income-gated repair validity; remove speculative proximity penalties | 0.229 | 0.219 | 10.38 / 11.89 | 1.82 / 2.37 | 3.69 | 118 | 0 / 0 |
| **8** | **Persistent depleted-site memory, 5-unique-mine cap, earlier tower schedule, top-up threshold 540; locked** | **0.271** | **0.260** | **10.38 / 11.72** | **1.65 / 2.03** | **4.10** | **144** | **0 / 0** |

## Qualification results vs live Boss and `empress_v2` (revision 8)

Full-length means below are over games reaching T250 (`gold`: n=74, `converged`:
n=75). Exposure-normalized rates are shown separately.

| Metric | Live Boss logs (8 replays) | `empress_v2` gold | `empress_v3` gold | `empress_v2` conv | `empress_v3` conv |
| --- | ---: | ---: | ---: | ---: | ---: |
| Score vs CR-005 (`42109365`) | 2W–2L (4-game screen) | 0.2135 | **0.2708** (25W 2D 69L) | 0.2240 | **0.2604** (23W 4D 69L) |
| Mean own / enemy HP | — | 30.5 / 50.8 | 35.0 / 50.1 | 34.4 / 51.1 | 35.4 / 48.8 |
| Mean turns / Queen deaths | 250 | 208.6 / 36 | 225.9 / 22 | 212.8 / 24 | 222.9 / 20 |
| First MINE request turn (mean) | 1.0 | 1.00 | **1.00** | 1.00 | **1.00** |
| First BARRACKS-KNIGHT request (mean) | 10.5 median (10–11) | 11.94 | **10.00** | 11.94 | **10.00** |
| First TRAIN request (mean) | 11.5 median (11–12) | 12.94 | 12.47 | 12.94 | 12.47 |
| First TOWER request (mean) | 15.5 median (15–16) | 16.87 | **15.02** | 16.87 | **15.02** |
| Total TRAIN requests (all games mean) | 14.25 | 8.58 | 10.38 | 9.18 | 10.46 |
| Total TRAIN requests (full-length mean) | 14.25 | 10.70 | 11.72 | 11.20 | 11.93 |
| Total TRAIN per 100 exposed turns | — | 4.12 | 4.59 | 4.31 | 4.69 |
| T181+ TRAIN requests (all games mean) | 3.25 | 1.64 | 1.65 | 2.02 | 1.78 |
| T181+ TRAIN requests (full-length mean) | 3.25 | 2.48 | 2.03 | 2.73 | 2.21 |
| T181+ TRAIN per 100 late-exposed turns | — | 3.33 | 2.82 | 3.87 | 3.04 |
| Peak towers (mean, min–max) | 5.62 | 3.36 (0–6) | **4.10** (1–6) | 3.52 (0–6) | **4.20** (0–6) |
| Peak-tower histogram (gold) | — | — | 1:9, 2:10, 3:18, 4:18, 5:7, 6:34 | — | 0:1, 1:9, 2:11, 3:14, 4:12, 5:12, 6:37 |
| Heavy tower-turns (HP ≥ 600, mean) | 285 | 159.1 | 143.9 | 163.1 | 148.4 |
| Unique tower sites (mean) | 8.0 | 3.46 | 4.45 | 3.56 | 4.53 |
| Peak Knight barracks (mean) | 1.50 | 1.01 | 1.43 | 1.03 | 1.48 |
| Unique mine sites (mean) | ~6 | 5.06 | 4.51 | 5.33 | 4.43 |
| BARCH-ARCHER / BARCH-GIANT requests | 0 / 0 | 0 / 0 | **0 / 0** | 0 / 0 | **0 / 0** |
| WAIT commands | 0 | 0 | **0** | 0 | **0** |
| MOVE / MINE / TOWER / B-KNIGHT request means | 160.5 / 15.5 / 70.9 / 1.6 | 95.4 / 47.8 / 64.2 / 1.19 | 171.8 / 11.9 / 40.2 / 2.03 | 91.2 / 54.1 / 66.4 / 1.16 | 169.3 / 11.6 / 39.9 / 2.08 |
| Warnings / faults (empress; all dev games) | n/a | 0 / 0 | **0 / 0** | 0 / 0 | **0 / 0** |

Additional locked-revision-8 gold statistics: exposure-normalized late requests
are `0.73` per 100 total exposed turns and `2.82` per 100 late-exposed turns
(converged `0.80` / `3.04`); full-length-game score is `0.3514` gold (n=74) and
`0.3200` converged (n=75). Low-income (`<6`) turns still average 191.7/225.9
(gold) and 183.5/222.9 (converged).

## Head-to-head table vs CR-005/007/008/009 (locked revision 8)

All rows are 48 layouts × 2 seats = 96 games per profile; all rows have
0 warnings, 0 faults, 0 invalid commands, 0 WAITs, 0 Archer/Giant requests.

| Opponent | Profile | Score | W/D/L | Our HP / Opp HP | TRAIN all/full | T181+ all/full | Peak towers | Heavy tower-turns |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CR-005 (`42109365`) | gold | 0.2708 | 25/2/69 | 35.0 / 50.1 | 10.38 / 11.72 | 1.65 / 2.03 | 4.10 | 143.9 |
| CR-005 (`42109365`) | converged | 0.2604 | 23/4/69 | 35.4 / 48.8 | 10.46 / 11.93 | 1.78 / 2.21 | 4.20 | 148.4 |
| CR-007 | gold | 0.1458 | 12/4/80 | 38.1 / 55.3 | 11.06 / 11.93 | 1.91 / 2.22 | 4.44 | 163.6 |
| CR-007 | converged | 0.1771 | 16/2/78 | 37.9 / 55.2 | 10.93 / 11.70 | 1.78 / 2.04 | 4.40 | 170.8 |
| CR-008 | gold | 0.1250 | 10/4/82 | 33.1 / 55.1 | 11.17 / 12.79 | 1.90 / 2.62 | 4.42 | 159.2 |
| CR-008 | converged | 0.1406 | 12/3/81 | 29.3 / 53.8 | 11.29 / 12.43 | 1.92 / 2.40 | 4.48 | 142.0 |
| CR-009 | gold | 0.2656 | 25/1/70 | 35.5 / 50.2 | 10.34 / 11.58 | 1.65 / 2.00 | 4.14 | 150.4 |
| CR-009 | converged | 0.2396 | 22/2/72 | 34.2 / 49.1 | 10.53 / 11.87 | 1.81 / 2.24 | 4.17 | 145.2 |

## Honest status at the 8/8 cap

Met:
- All 5 concrete Wave-2 bug fixes implemented and unit-tested; busy-barracks
  filtering, depleted-site TOWER/BARRACKS eligibility + MINE exclusion, and
  deterministic kiting cases pass.
- 0 warnings, 0 faults, 0 invalid commands, 0 WAITs, 0 Archer/Giant requests
  across every dev game and reference/profile, and clean ASan/UBSan unit/smoke.
- First-request cadence matches live Boss closely (T1 MINE, T10 BARRACKS,
  T15 TOWER, T12.5 TRAIN median-ish); `empress_v3` improves score vs `empress_v2`
  (0.2135 → 0.2708 gold; 0.2240 → 0.2604 converged), raises total TRAIN and
  2nd-barracks rate, and cuts Queen deaths (36 → 22 gold).

Not met (reported honestly, no further tuning due to hard cap):
- Score vs CR-005 is **27.1% gold / 26.0% converged**, below the **≥35%** target
  (though full-length-game-only score is 35.1% / 32.0%).
- Total TRAIN requests are **10.38 / 10.46 all-games mean** and **11.72 / 11.93
  full-length mean**, below the 13–15 target; T181+ TRAIN is 1.65/1.78 all-games
  and 2.03/2.21 full-length, below ~3.
- Peak towers average **4.10 / 4.20**, below 5–6; heavy tower-turns average
  **143.9 / 148.4**, below ~285.
- Remaining cause is visible in the metrics: low-income turns dominate because
  mines are repeatedly demolished while the Queen is pulled into defense waves
  and subsequent economy trips are interrupted; these interruptions also cap
  tower maintenance/new-tower cadence and late training. Per the hard 8-revision
  cap, the file is locked as revision 8 rather than tuned further.

## Verification commands and observed results

```sh
# Strict C++17 compile (0 warnings, -Werror)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/empress_v3/qualify_empress.cpp \
  -o build/cr010_wave3/empress_v3/qualify_empress

# Unit tests (synthetic bug regressions + simulated smoke)
build/cr010_wave3/empress_v3/qualify_empress --unit-test \
  --seeds products/code_royale/experiments/cr009/dev.seeds

# Full offline dev-seed matrix + qualify_results.json
python3 products/code_royale/experiments/cr010_wave3/empress_v3/run_qualify.py \
  --seeds products/code_royale/experiments/cr009/dev.seeds

# ASan/UBSan unit tests + multi-seed smoke (2 seeds x 2 seats x 2 profiles vs CR-005/007/008/009)
python3 products/code_royale/experiments/cr010_wave3/empress_v3/run_qualify.py --asan \
  --seeds products/code_royale/experiments/cr009/dev.seeds

# Repository hygiene (both invocations)
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed: strict compile clean; unit tests `UNIT TESTS PASSED`; full matrix
completed 48 layouts × 2 seats under both profiles with 0 warnings/faults and 0
invalid commands; ASan/UBSan printed `SMOKE PASSED` with exit 0 and no sanitizer
diagnostics; both hygiene invocations reported `"issues": []`.
