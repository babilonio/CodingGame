# CR-010 Wave 3 · Track 2 Siege Scheduler (exploratory)

Offline evaluation of **exactly 8 discrete configurations** (including the
frozen `CR-009` control) testing a funded, arrival-coordinated Giant + Knight
siege scheduler built on top of `products/code_royale/experiments/cr009/candidate.cpp`.
Only `products/code_royale/experiments/cr009/dev.seeds` (48 layouts × 2 seats)
was used; no reserved/holdout seeds were read or generated and no network or
CodinGame API calls were made. Frozen paths outside this directory were not
modified.

**Status: exploratory — no configuration clears the advance criterion, so no
`best_candidate.cpp` is shipped.** The canonical scorer's own 11 gates also
return `HOLD` for every configuration under `--empress-header .../empress_v3/empress_v3.hpp`
(including the frozen `CR-009` control, which records a `survival` violation
under the locked `empress_v3` panel).

## Files

| File | Role |
| --- | --- |
| [`variants.hpp`](variants.hpp) | `track2::Config` / `track2::Player` implementing the 8 discrete scheduler configurations on the frozen CR-009 `Player` (`t2base`). Candidate wrappers are generated into ignored `build/`. |
| [`telemetry.cpp`](telemetry.cpp) | Compact offline mechanism probe: Giant purchases, exact Giant tower strikes, Giant soak turns, Giant–Knight overlap turns (a friendly Knight inside an enemy Tower's firing range while a friendly Giant is that Tower's nearest in-range creep and therefore soaking its fire), Knight hits per purchased batch, enemy Queen damage, idle-with-cash turns and hygiene flags. |
| [`run_track.py`](run_track.py) | Offline runner: generates the 7 variant wrappers, scores all 8 configurations through the canonical Wave 3 scorer in `--mode screen` with locked `empress_v3`, runs `telemetry.cpp`, verifies the control source/SHA-256, and writes `results.json`. |
| [`results.json`](results.json) | Full machine-readable verdicts, scorecard summaries, telemetry aggregates and advance checks for all 8 configurations. |
| `README.md` | This document. |

Build outputs and caches live under ignored `build/cr010_wave3/track2_siege/`.

## Mechanisms implemented

All non-control variants copy CR-009's movement, building and evasion branches
verbatim and change only the funded siege/training scheduler:

1. **Explicit idle/cooldown accounting.** Knight/Giant/Archer barracks with
   `value == 0` are counted as genuinely ready (`readyKnights`, `readyGiants`,
   `readyArchers`); busy Knight barracks are never counted in synchronization.
   The two-batch sync guard now requires **two genuinely idle Knight barracks**
   (`readyKnights >= 2`) instead of merely two existing Knight barracks.
2. **Knight reserve rule.** Reserve `80` gold for the next Knight wave, or
   `160` when two genuinely ready Knight barracks can sync. Non-coordinated
   funded variants only buy a Giant when `cash >= 140 + reserve` and never
   break out of the training loop on `cash < 140`, so Knights are not frozen
   while saving. At most one Giant is active/training at a time (`giantOut`).
3. **Arrival-time coordination.** Giant arrival is estimated as
   `10` training turns when not yet spawned + `dist(giantPos, targetTower)/50`,
   and Knight arrival as `5 + dist(knightBar, targetTower)/100`, where
   `targetTower` is the nearest relevant enemy Tower (the Giant's target and
   Knight corridor). When a Giant is already training/marching, ready Knight
   training can be held for at most the configured bound (3 or 5 turns) to
   align arrival with the Giant's tower soak. Holds cancel immediately on an
   income drop, target-tower disappearance/change, Giant loss, turn cutoff, or
   arrival-window passage. `fortress_sync_giant` additionally releases its
   follow-up burst only at actual Giant tower contact (`tower.r + 40 + 5 + 10`
   units) or once the arrival window passes.
4. **Funded reserve exception.** In coordinated variants, the "Giant arrival
   directly boosts a follow-up Knight wave" clause allows coordinated Giant
   funding (and bounded saving) only while a Knight barracks, hostile Tower,
   sufficient income and trigger condition exist; non-coordinated variants
   (`reserve_only`, `two_tower_funded`) keep the strict reserve and therefore
   build no Giants on dev (a deliberate ablation).

## The 8 configurations

| # | Name | Trigger / policy |
| ---: | --- | --- |
| 0 | `cr009_ctrl` | Frozen `products/code_royale/experiments/cr009/candidate.cpp`, scored directly from that file. |
| 1 | `reserve_only` | Ablation: `hostile >= 3`, `income >= 6`, funded Knight reserve (80/160), no hold, no coordinated saving; never breaks Knights while `cash < 140`. |
| 2 | `orig_trigger_coord3` | `hostile >= 3`, `income >= 6`, funded reserve + arrival coordination with max 3-turn hold. |
| 3 | `orig_trigger_coord5` | Same as #2 with max 5-turn hold. |
| 4 | `two_tower_funded` | `hostile >= 2`, `income >= 6`, funded reserve, no hold. |
| 5 | `two_tower_coord3` | `hostile >= 2`, `income >= 6`, funded reserve + arrival coordination max 3-turn hold. |
| 6 | `fortress_inc5_coord3` | `hostile >= 3`, `income >= 5` allowed when funded/coordinated, arrival coordination max 3-turn hold (targets 5–6 Tower fortresses). |
| 7 | `fortress_sync_giant` | `hostile >= 3`, `income >= 6`, funded Giant + deliberate follow-up Knight burst timed to actual Giant tower contact, cancel-safe, max 5-turn hold. |

## Canonical results (`--mode screen`, direct Empress, dev seeds only)

All values are means over 48 layouts × 2 seats × 2 profiles per configuration
(1920 canonical games per configuration), with `empress_v3` as the locked
independent panel opponent. "Gain vs CR-005" is the canonical direct-Empress
`gain_pp` against release `42109365`; "Gain vs ctrl" is direct-Empress score
difference versus `cr009_ctrl`.

### Gold profile

| Config | Canonical verdict (failed gates) | Direct Empress score | Gain vs CR-005 pp | Gain vs ctrl pp | Contacts/purchased batch (Δ vs ctrl) | K/game | Hits/game | Giants/game | Giant tower hits/game | Overlap turns/game (soak) | Idle-cash turns/game | Direct Emp enemy HP (Δ vs base) | Overall enemy HP Δ | Late-K ratio overall / directEmp | Deaths overall early/late |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cr009_ctrl | HOLD (survival) | 0.6615 | +5.73 | +0.00 | 1.7536 (+0.00%) | 11.42 | 20.02 | 0.28 | 5.34 | 2.43 (6.94) | 12.69 | 42.53 (-3.38) | -2.40 | 1.0255 / 1.0648 | 2/64 |
| reserve_only | HOLD (overall_gain, direct_empress, enemy_hp, production, subgroups, axis2_h2h) | 0.5781 | -2.60 | -8.33 | 1.2862 (-26.66%) | 12.52 | 16.10 | 0.00 | 0.00 | 0.00 (0.00) | 12.69 | 46.41 (+0.50) | +3.33 | 1.1544 / 1.2457 | 2/60 |
| orig_trigger_coord3 | HOLD (survival) | 0.6615 | +5.73 | +0.00 | 1.7536 (+0.00%) | 11.42 | 20.02 | 0.28 | 5.40 | 2.47 (7.04) | 12.75 | 42.53 (-3.38) | -2.39 | 1.0239 / 1.0635 | 2/64 |
| orig_trigger_coord5 | HOLD (survival) | 0.6615 | +5.73 | +0.00 | 1.7536 (+0.00%) | 11.42 | 20.02 | 0.28 | 5.34 | 2.43 (6.94) | 12.69 | 42.53 (-3.38) | -2.41 | 1.0249 / 1.0648 | 2/64 |
| two_tower_funded | HOLD (overall_gain, direct_empress, enemy_hp, win_retention, production, subgroups, axis2_h2h) | 0.5729 | -3.12 | -8.85 | 1.2583 (-28.24%) | 12.50 | 15.73 | 0.00 | 0.00 | 0.00 (0.00) | 12.05 | 46.77 (+0.86) | +3.64 | 1.1007 / 1.2893 | 4/59 |
| two_tower_coord3 | HOLD (overall_gain, late_knights) | 0.6354 | +3.12 | -2.60 | 1.7978 (+2.52%) | 11.18 | 20.09 | 0.31 | 6.14 | 2.82 (7.96) | 13.10 | 42.46 (-3.45) | -3.32 | 0.9728 / 1.0865 | 4/64 |
| fortress_inc5_coord3 | HOLD (enemy_hp, late_knights, survival) | 0.6719 | +6.77 | +1.04 | 1.7377 (-0.91%) | 11.24 | 19.53 | 0.26 | 5.54 | 2.60 (6.50) | 13.49 | 43.01 (-2.90) | -2.45 | 0.9517 / 1.0884 | 2/69 |
| fortress_sync_giant | HOLD (survival) | 0.6615 | +5.73 | +0.00 | 1.7536 (+0.00%) | 11.42 | 20.02 | 0.28 | 5.34 | 2.43 (6.94) | 12.69 | 42.53 (-3.38) | -2.41 | 1.0249 / 1.0648 | 2/64 |

### Converged profile

| Config | Canonical verdict (failed gates) | Direct Empress score | Gain vs CR-005 pp | Gain vs ctrl pp | Contacts/purchased batch (Δ vs ctrl) | K/game | Hits/game | Giants/game | Giant tower hits/game | Overlap turns/game (soak) | Idle-cash turns/game | Direct Emp enemy HP (Δ vs base) | Overall enemy HP Δ | Late-K ratio overall / directEmp | Deaths overall early/late |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cr009_ctrl | HOLD (survival) | 0.5729 | +3.12 | +0.00 | 1.6785 (+0.00%) | 11.73 | 19.69 | 0.33 | 7.45 | 3.34 (8.72) | 15.43 | 42.93 (-0.94) | -2.53 | 1.0450 / 1.0303 | 6/61 |
| reserve_only | HOLD (overall_gain, direct_empress, enemy_hp, production, subgroups, axis2_h2h) | 0.5104 | -3.12 | -6.25 | 1.1382 (-32.19%) | 12.58 | 14.32 | 0.00 | 0.00 | 0.00 (0.00) | 13.94 | 48.20 (+4.33) | +3.56 | 1.1509 / 1.0413 | 6/58 |
| orig_trigger_coord3 | HOLD (survival) | 0.5729 | +3.12 | +0.00 | 1.6785 (+0.00%) | 11.73 | 19.69 | 0.33 | 7.45 | 3.34 (8.72) | 15.43 | 42.93 (-0.94) | -2.57 | 1.0489 / 1.0303 | 6/62 |
| orig_trigger_coord5 | HOLD (survival) | 0.5729 | +3.12 | +0.00 | 1.6785 (+0.00%) | 11.73 | 19.69 | 0.33 | 7.45 | 3.34 (8.72) | 15.43 | 42.93 (-0.94) | -2.51 | 1.0468 / 1.0303 | 6/61 |
| two_tower_funded | HOLD (overall_gain, direct_empress, enemy_hp, win_retention, production, subgroups, axis2_h2h) | 0.5521 | +1.04 | -2.08 | 1.1278 (-32.81%) | 12.55 | 14.16 | 0.00 | 0.00 | 0.00 (0.00) | 12.23 | 48.34 (+4.48) | +4.37 | 1.1302 / 1.0683 | 6/53 |
| two_tower_coord3 | HOLD (overall_gain, late_knights) | 0.6094 | +6.77 | +3.65 | 1.7895 (+6.61%) | 11.28 | 20.19 | 0.48 | 9.73 | 4.83 (11.86) | 14.48 | 42.39 (-1.48) | -4.05 | 0.9914 / 0.9352 | 6/59 |
| fortress_inc5_coord3 | HOLD (enemy_hp, late_knights, survival) | 0.5625 | +2.08 | -1.04 | 1.8239 (+8.66%) | 11.24 | 20.50 | 0.49 | 10.14 | 4.47 (12.56) | 16.89 | 42.14 (-1.73) | -3.06 | 0.9604 / 0.9784 | 6/69 |
| fortress_sync_giant | HOLD (survival) | 0.5729 | +3.12 | +0.00 | 1.6785 (+0.00%) | 11.73 | 19.69 | 0.33 | 7.45 | 3.34 (8.72) | 15.43 | 42.93 (-0.94) | -2.51 | 1.0468 / 1.0303 | 6/61 |

## Advance verdict

Advance required **all** of: direct-Empress Gold score **≥ +4.0 pp** over
`cr009_ctrl`; **≥ +5%** Empress Knight contacts per purchased batch
(`hits / Knights`) vs `cr009_ctrl`; enemy HP improvement in both `gold` and
`converged`; and zero late-K or death regression. None clears:

* `reserve_only` and `two_tower_funded` show the direct cost of removing the
  Giant freeze without a working coordination/funding path: Giants fall to
  `0.00/game`, Giant tower hits and overlap vanish, and contacts/purchased
  batch drops `−26.7% / −32.2%` (gold) and `−32.2% / −32.8%` (converged).
  Extra Knights without Giant tower demolition do not convert to hits.
* `orig_trigger_coord3/5` and `fortress_sync_giant` preserve the frozen
  control's purchases/hits and raise overlap slightly in gold, but under this
  bounded hold window they do not exceed `+5%` contacts/purchase or `+4 pp`
  direct-Empress gold.
* `two_tower_coord3` reaches `+2.52%` gold / `+6.61%` converged
  contacts/purchase, more Giant tower hits (`6.14` / `9.73`/game) and better
  enemy HP in both profiles, but direct-Empress gold score falls `−2.60 pp`
  vs control and late-K/deaths regress (canonical `overall_gain`,
  `late_knights` fail).
* `fortress_inc5_coord3` gives the best gold score (`0.6719`, `+1.04 pp` over
  control) and `+8.66%` converged contacts/purchase, but gold
  contacts/purchase is `−0.91%`, gold direct-Empress enemy HP worsens
  (`+0.48 HP`), and late-K/survival gates regress.

No `best_candidate.cpp` was created; results are marked exploratory.

## Verification performed

```sh
# Strict C++17 compile (0 warnings, -Werror); canonical scorer also compiles
# every candidate wrapper with the same flags.
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/track2_siege/telemetry.cpp \
  -o build/cr010_wave3/track2_siege/telemetry

# Full bounded 8-config canonical screen + telemetry (dev.seeds only)
python3 products/code_royale/experiments/cr010_wave3/track2_siege/run_track.py

# ASan/UBSan smoke across all 8 configs: 3 seeds × 2 seats × 2 profiles ×
# 2 empress opponents × 8 configs = 192 games, 0 sanitizer stderr/warnings/faults.
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer \
  -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/track2_siege/telemetry.cpp \
  -o build/cr010_wave3/track2_siege/telemetry_asan
# (run with the 3-seed job matrix; observed exit 0, 192 rows, stderr empty, 0 bad rows)

# Repository hygiene (both invocations must report zero issues)
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed: strict build clean; `run_track.py` completed 8 canonical scorecards +
3072 telemetry games; `cr009_ctrl` was scored directly from frozen
`products/code_royale/experiments/cr009/candidate.cpp` with matching SHA-256
`e55f40c4e542e3bf6aa42348a980e88358b808921b68b3cb939adc5fcad684c0`
and telemetry variant 0 delegates directly to the frozen CR-009 `Player`;
ASan/UBSan smoke passed with zero errors/warnings/faults; both hygiene
invocations returned `"issues": []`.

## Caveats

* Dev-seed simulator results only; not a reserved-seed qualification and not a
  live-ladder estimate. No reserved/holdout seeds were touched.
* Holds and the coordinated funding exception change the Giant/Knight timing
  distribution but rarely flip individual dev games; the dev sample is small
  (96 direct-Empress games per profile) and the bounded hold cap prevents
  aligning large arrival gaps.
* `giant_tower_hits` uses the same exact Tower HP-accounting inference as the
  canonical Wave 3 arena because `sim.hpp` is frozen and exposes no direct
  Giant-strike event.
