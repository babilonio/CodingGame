# CR-010 Wave 3 · Siege Follow-Up (`siege_v2`, exploratory)

Offline evaluation of **exactly 8 discrete configurations** (including the
unchanged frozen `CR-009` control) testing active-Giant Knight arrival
coordination and bounded-save Giant funding on top of
`products/code_royale/experiments/cr009/candidate.cpp`. Only
`products/code_royale/experiments/cr009/dev.seeds` (48 layouts × 2 seats) was
used; no reserved/holdout seeds were read or generated and no network or
CodinGame API calls were made. Frozen paths outside this directory were not
modified.

**Status: EXPLORATORY — no configuration clears all 11 canonical gates and
beats CR-009 on Empress score + contacts/batch in both profiles, so no
`best_candidate.cpp` is emitted.** All configs return canonical `HOLD`; every
config includes the locked-panel `survival` failure already present in the
unchanged `cr009_ctrl` control, and the three bounded-save `fortress*`
configs additionally fail score/enemy-HP/subgroup/axis-2 gates.

## Why Track 2's coordination never fired

Reading `products/code_royale/experiments/cr010_wave3/track2_siege/variants.hpp`
showed why `orig_trigger_coord3`, `orig_trigger_coord5` and
`fortress_sync_giant` matched `cr009_ctrl` exactly:

1. **Hard-coded Giant training time.** Track 2 used
   `giantTrainRem = hasGiant ? 0.0 : 10.0` instead of the actual remaining
   training countdown stored in the Giant barracks `s.value`. Early in the
   10-turn Giant training window this overstated `giant_eta` by up to 9 turns,
   pushing `giant_eta - knight_eta` far above the 3/5-turn hold cap.
2. **Center-to-center ETA mismatch.** Track 2 measured both Giant and Knight
   arrivals to the Tower center, without subtracting the different contact
   radii (`Giant r=40` vs `Knight r=20` plus the `+5` touch margin). That
   inflated the gap by roughly 1–2 turns for typical Tower radii, further
   hiding the small hold window.
3. **Sticky cancel state.** Track 2's `holdBlocked` flipped permanently on the
   first window passage or cap hit, so a later valid alignment against the
   same Tower could never hold. Combined with the two effects above, the hold
   path almost never suppressed a Knight order (telemetry showed zero
   effective change vs control).

## Implemented mechanism

The new `siege_v2::Player` keeps CR-009's movement, building, evasion and
training logic verbatim except for the scheduler changes below:

* **Exact Giant/Knight ETA.** A Giant is active when a friendly Giant barracks
  is training (`s.kind==2 && s.side==0 && s.sub==2 && s.value>0`) or a
  friendly Giant unit is alive (`u.side==0 && u.type==2`), with
  `hostile.size() >= 2`. For the chosen active Giant, the target is its
  nearest enemy Tower and
  `giant_eta = remaining_training_turns + max(0, dist(giant, tower) - (tower.r + 40 + 5)) / 50`.
  `knight_eta` is the minimum over ready Knight barracks of
  `5 + max(0, dist(barracks, tower) - (tower.r + 20 + 5)) / 100`.
* **Bounded arrival hold.** If `gap = giant_eta - knight_eta` is in
  `(0.5, holdMax]`, a ready Knight order is held for at most `holdMax` turns
  per Giant-target episode, and only when `gold >= 80` and the hold actually
  suppresses an otherwise-legal Knight order (exact `holds_triggered`
  counter). Strict cancellations/releases: `gap <= 0.5` or `gap > holdMax`,
  `turn >= 225`, alive Giant HP `< 40`, no enemy Tower / `hostile.size() < 2`,
  or `gold >= 160` with two ready Knight barracks able to double-wave.
* **Bounded double-barracks burst (`hold_k4_burst`).** In the alignment window
  `gap in [-4.0, 0.5]`, if two Knight barracks are ready and `80 <= gold < 160`,
  save for a simultaneous two-batch (160g) burst for at most 4 turns. The
  exact number of turns this suppresses an otherwise-legal Knight order is
  reported as `burst_saves`.
* **Fortress4 Giant trigger and bounded save.** `fortress4_g` /
  `fortress4_g_hold4` keep CR-009's `hostile>=3, income>=6` trigger and add
  `hostile>=4, income>=5` (`turn < 214`), and build/fund the Giant barracks
  ahead of third-Tower expansion once `count >= 2` friendly Towers exist.
  Instead of CR-009's unconditional `c.save=0` break (which freezes Knights
  while saving 140g), the Giant-ready/underfunded branch breaks only when
  `140 - cash <= saveBound * income` (`saveBound = 4` for `fortress4_*`,
  `saveBound = 5` for `fortress3_bounded_save`) and otherwise skips the Giant
  so Knights can train.
* **Control.** `cr009_ctrl` delegates directly to the frozen CR-009 `Player`
  and is scored directly from the frozen CR-009 source.

## The 8 configurations

| # | Name | Policy |
| ---: | --- | --- |
| 0 | `cr009_ctrl` | Unchanged frozen `products/code_royale/experiments/cr009/candidate.cpp`. |
| 1 | `hold_k2` | CR-009 trigger/funding + active-Giant ETA hold up to 2 turns. |
| 2 | `hold_k4` | CR-009 trigger/funding + active-Giant ETA hold up to 4 turns. |
| 3 | `hold_k6` | CR-009 trigger/funding + active-Giant ETA hold up to 6 turns. |
| 4 | `hold_k4_burst` | `hold_k4` + bounded double-barracks burst near `giant_eta ≈ knight_eta`. |
| 5 | `fortress4_g` | `hostile>=4 && income>=5` Giant trigger/priority + bounded save `140-cash <= 4*income`, no hold. |
| 6 | `fortress4_g_hold4` | `fortress4_g` + `hold_k4`. |
| 7 | `fortress3_bounded_save` | Original `hostile>=3 && income>=6` trigger + bounded save `140-cash <= 5*income` + `hold_k4`. |

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | `siege_v2::Config` / `siege_v2::Player` with the 8 configurations and exact hold/burst counters. |
| [`telemetry.cpp`](telemetry.cpp) | Offline probe reporting `holds_triggered`, `burst_saves`, `giant_purchases`, exact `giant_tower_hits`, `overlap_turns`, `soak_turns`, `contacts_per_batch`, and `actions_changed_vs_cr009` (per-turn comparison against frozen CR-009 on identical observations). |
| [`run_track.py`](run_track.py) | Generates wrappers under `build/`, scores all 8 configs with the canonical scorer (`--mode screen`), runs telemetry, verifies the frozen control SHA-256, and writes `results.json`. |
| [`results.json`](results.json) | Machine-readable scorecards, telemetry aggregates and advance checks for all 8 configurations. |
| `README.md` | This document. |

Build outputs live under ignored `build/cr010_wave3/siege_v2/`.

## Results (48 dev seeds × 2 seats × both profiles)

Canonical scorecard uses the locked independent `empress_v3` panel opponent.
"Emp score" is direct-Empress axis-1 score; "Gain vs ctrl" is direct-Empress
score difference versus `cr009_ctrl`; "Contacts/batch" is Empress telemetry
`hits / knights` (purchased batches); `Holds` are exact effective hold
suppression turns; `Actions Δ` is per-turn policy differences vs frozen
CR-009 on identical observations. All values are means per game except the
total hold/action counts shown in parentheses.

### Gold profile

| Config | 11-gate verdict (failed gates) | Emp score | Gain vs ctrl pp | Contacts/batch (Δ vs ctrl) | Holds (total) | Burst saves (total) | Giant purch/game | Giant tower hits/game | Overlap/game | Actions Δ (total) | Deaths early/late | Late-K ratio overall / directEmp |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | HOLD (`survival`) | 0.6615 | +0.00 | 1.7536 (+0.00%) | 0.000 (0) | 0 (0) | 0.281 | 5.34 | 2.43 | 0.00 (0) | 2/64 | 1.0255 / 1.0648 |
| `hold_k2` | HOLD (`survival`) | 0.6615 | +0.00 | 1.7527 (−0.05%) | 0.010 (1) | 0 (0) | 0.281 | 5.32 | 2.39 | 0.01 (1) | 2/64 | 1.0262 / 1.0642 |
| `hold_k4` | HOLD (`survival`) | 0.6615 | +0.00 | 1.7527 (−0.05%) | 0.010 (1) | 0 (0) | 0.281 | 5.32 | 2.39 | 0.01 (1) | 2/64 | 1.0280 / 1.0642 |
| `hold_k6` | HOLD (`survival`) | 0.6510 | −1.04 | 1.7493 (−0.25%) | 0.073 (7) | 0 (0) | 0.281 | 5.15 | 2.25 | 0.07 (7) | 2/64 | 1.0274 / 1.0642 |
| `hold_k4_burst` | HOLD (`survival`) | 0.6615 | +0.00 | 1.7553 (+0.09%) | 0.010 (1) | 0.010 (1) | 0.281 | 5.24 | 2.32 | 0.02 (2) | 2/64 | 1.0278 / 1.0619 |
| `fortress4_g` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `survival`, `subgroups`, `axis2_h2h`) | 0.6562 | −0.52 | 1.6617 (−5.24%) | 0.000 (0) | 0 (0) | 0.104 | 2.24 | 0.98 | 5.02 (482) | 2/59 | 1.0873 / 1.2087 |
| `fortress4_g_hold4` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `survival`, `subgroups`, `axis2_h2h`) | 0.6562 | −0.52 | 1.6880 (−3.74%) | 0.021 (2) | 0 (0) | 0.104 | 2.25 | 1.04 | 5.04 (484) | 2/59 | 1.0871 / 1.2087 |
| `fortress3_bounded_save` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `subgroups`, `axis2_h2h`) | 0.6146 | −4.69 | 1.6391 (−6.53%) | 0.000 (0) | 0 (0) | 0.125 | 2.97 | 1.34 | 0.60 (58) | 2/60 | 1.0872 / 1.1875 |

### Converged profile

| Config | 11-gate verdict (failed gates) | Emp score | Gain vs ctrl pp | Contacts/batch (Δ vs ctrl) | Holds (total) | Burst saves (total) | Giant purch/game | Giant tower hits/game | Overlap/game | Actions Δ (total) | Deaths early/late | Late-K ratio overall / directEmp |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr009_ctrl` | HOLD (`survival`) | 0.5729 | +0.00 | 1.6785 (+0.00%) | 0.000 (0) | 0 (0) | 0.333 | 7.45 | 3.34 | 0.00 (0) | 6/61 | 1.0450 / 1.0303 |
| `hold_k2` | HOLD (`survival`) | 0.5729 | +0.00 | 1.6785 (+0.00%) | 0.000 (0) | 0 (0) | 0.333 | 7.45 | 3.34 | 0.00 (0) | 6/61 | 1.0409 / 1.0303 |
| `hold_k4` | HOLD (`survival`) | 0.5729 | +0.00 | 1.6785 (+0.00%) | 0.000 (0) | 0 (0) | 0.333 | 7.45 | 3.34 | 0.00 (0) | 6/61 | 1.0417 / 1.0303 |
| `hold_k6` | HOLD (`survival`) | 0.5729 | +0.00 | 1.6785 (+0.00%) | 0.042 (4) | 0 (0) | 0.333 | 7.47 | 3.32 | 0.04 (4) | 6/61 | 1.0417 / 1.0303 |
| `hold_k4_burst` | HOLD (`survival`) | 0.5729 | +0.00 | 1.6744 (−0.25%) | 0.000 (0) | 0.052 (5) | 0.333 | 7.47 | 3.44 | 0.05 (5) | 6/61 | 1.0422 / 1.0335 |
| `fortress4_g` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `survival`, `subgroups`, `axis2_h2h`) | 0.4792 | −9.37 | 1.4070 (−16.18%) | 0.000 (0) | 0 (0) | 0.156 | 2.72 | 0.86 | 5.28 (507) | 6/63 | 1.0933 / 0.9773 |
| `fortress4_g_hold4` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `survival`, `subgroups`, `axis2_h2h`) | 0.4792 | −9.37 | 1.4070 (−16.18%) | 0.010 (1) | 0 (0) | 0.156 | 2.70 | 0.88 | 5.29 (508) | 6/63 | 1.0939 / 0.9773 |
| `fortress3_bounded_save` | HOLD (`overall_gain`, `direct_empress`, `enemy_hp`, `subgroups`, `axis2_h2h`) | 0.5469 | −2.60 | 1.5030 (−10.46%) | 0.031 (3) | 0 (0) | 0.167 | 3.64 | 1.48 | 0.99 (95) | 6/59 | 1.1078 / 1.0064 |

## Findings

* **The fixed coordination holds really fire.** `holds_triggered` is
  non-zero for every `hold_*` configuration and matches
  `actions_changed_vs_cr009` on the hold-only variants (`hold_k2` 1/1 gold,
  `hold_k4` 1/1 gold, `hold_k6` 7/7 gold and 4/4 converged), proving the holds
  suppress actual Knight orders rather than only being condition candidates.
  `hold_k4_burst` adds 1 gold / 5 converged burst saves on top of its holds.
* **The hold footprint is still too small for a measurable Empress lift.**
  Only about 27 Giant purchases per 96 direct-Empress gold games occur, and
  during most Giant-active turns either no Knight is ready, gold is below 80,
  the gap is outside the bounded window, or CR-009's own double-barracks sync
  break already suppresses Knight orders. `hold_k4` and `hold_k4_burst` are
  score-neutral vs control in both profiles; `hold_k6` sits inside the same
  window long enough to slightly hurt gold score (`−1.04 pp`) and reduce
  contacts/batch (`−0.25%`), with converged unchanged.
* **Giant purchases stayed alive in the hold variants** (`0.281` gold /
  `0.333` converged per game, identical to control), unlike Track 2's
  `reserve_only` ablation (`0.00`). Giant tower hits and overlap are
  essentially preserved for `hold_k2/k4/k6` (`5.15–5.32` gold hits vs `5.34`;
  overlap `2.25–2.39` vs `2.43`).
* **Bounded-save fortress variants starve Giant funding.** Replacing the
  unconditional `c.save=0` break with `140-cash <= saveBound*income` avoids
  freezing Knights on low income, but whenever the bound fails the ready
  Knights immediately spend the cash, so the Giant is rarely funded:
  Giant purchases fall to `0.104–0.167` per game, Giant tower hits collapse to
  `2.24–3.64`, and contacts/batch drops `−3.7%` to `−16.2%`. Converged
  direct-Empress score falls as much as `−9.37 pp` (`fortress4_g`). The
  earlier Giant-barracks priority adds substantial policy change (`~500`
  actions changed per 96 games) but no positive Empress lift.
* **No advance.** None of the 8 configs meets the advance criterion (all 11
  canonical gates passed AND strict Empress score + contacts/batch gain over
  CR-009 in both profiles). Status is therefore exploratory and no
  `best_candidate.cpp` is produced.

## Verification performed

All commands run from the repository root with relative paths only.

```sh
# Strict C++17 compile of all 8 generated candidate wrappers + telemetry
# (0 warnings, -Werror; the canonical scorer compiles the arena with the same
# flags for every configuration).
for f in build/cr010_wave3/siege_v2/candidates/*.cpp; do
  g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -c "$f" \
    -o build/cr010_wave3/siege_v2/strict.o
done
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/siege_v2/telemetry.cpp \
  -o build/cr010_wave3/siege_v2/telemetry_strict

# Full bounded 8-config canonical screen (dev.seeds only) + telemetry
SIEGE_V2_WORKERS=12 python3 \
  products/code_royale/experiments/cr010_wave3/siege_v2/run_track.py

# ASan/UBSan smoke across all 8 configs:
# 8 variants × 3 dev seeds × 2 seats × 2 empress opponents × 2 profiles
# = 192 games, exit 0, 0 warnings, 0 faults, empty sanitizer stderr.
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer \
  -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/siege_v2/telemetry.cpp \
  -o build/cr010_wave3/siege_v2/telemetry_asan
# (fed the 192-job dev-seed matrix on stdin)

# Repository hygiene (both invocations must report zero issues)
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed: strict compiles clean; `run_track.py` completed all 8 canonical
scorecards + 3072 telemetry games; `cr009_ctrl` matched frozen
`products/code_royale/experiments/cr009/candidate.cpp` with SHA-256
`e55f40c4e542e3bf6aa42348a980e88358b808921b68b3cb939adc5fcad684c0`;
ASan/UBSan smoke exited 0 with 192 rows, 0 warnings/faults and empty stderr;
both hygiene invocations returned `"issues": []`.

## Caveats

* Dev-seed simulator results only; not a reserved-seed qualification and not a
  live-ladder estimate. No reserved/holdout seeds were touched.
* The hold window is deliberately bounded and conservative: it only triggers
  while a Giant is training/alive, a Knight barracks is genuinely idle, at
  least 80g is available, and the ETA gap is within `(0.5, K]`. CR-009's own
  `bars > 1 && cash < 160` two-batch sync break already suppresses many Knight
  orders during Giant windows, which limits how often an additional hold can
  change the order stream.
* `giant_tower_hits` and overlap/soak accounting use the same exact Tower
  HP-accounting and nearest-in-range soak definitions as the canonical Wave 3
  arena/telemetry; `sim.hpp` is frozen and exposes no direct strike event.
