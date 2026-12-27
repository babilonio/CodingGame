# CR-011 Wave 2 · Unified Arena, Control Calibration & Negative Controls

Built directly on the game-agnostic [`factory/arena.py`](../../../../../factory/arena.py) qualification core. Evaluates strictly on `w0/contracts/calibration.seeds` (96 balanced layouts, verified against `w0/contracts/spent_splits.json` using effective 48-bit Java RNG identity); `dev.seeds` and `cr010/holdout.seeds` remain untouched.

## Files

| File | Purpose |
| --- | --- |
| `negative_controls.hpp` | Five header-only `cr011::PublicView` wrappers around frozen `CR005` injecting `PLAN.md` §3.4 Test B faults. |
| `arena_runner.cpp` | Single strict C++17 arena runner linking `controls.cpp` once, including all 7 Wave 1b opponents across 6 equal-weight families, 5 H2H controls, 5 negative controls, and an optional `#ifdef CR011_CANDIDATE_HEADER` hook. Tracks project start/travel/complete/abandon events purely from public commands. |
| `cr011_arena.py` | Sharded parallel driver built on `factory.arena` (`SplitRegistry`, `MatrixSpec`, SHA-256 sidecars, `compute_cpp_manifest`, `ensure_verified_binary`, exact integer half-point `paired_comparison`, `leave_family_out`, `evaluate_gates`, `verify_negative_controls`, `sanitized_json`). |
| `test_w2_arena.py` | Split integrity, row-validator corruption rejection, negative-control verifier fail-closed check, strict + ASan+UBSan compilation and 2-seed smoke across `CR005` + all 5 faults, byte-identical determinism. |
| `control_audit.json` | Sanitized historical control audit (`CR007`, `CR008`, `CR009`, `CR010` vs `CR005`, 4 profiles, 6 equal-weight families + H2H). |
| `negative_controls_report.json` | Sanitized 5-fault negative-control verification report (`Gold`, 96×2×7 = 1,344 games/fault). |

## CR-005 Baseline (`calibration.seeds`, 0 warnings / 0 faults)

| Profile | Equal-family mean | `economic_double_punch` | `synchronized_producer` | `boss_fortress` (`compact` / `stress`) | `delayed_forward` | `aggressive_adaptive` | `heavy_defense` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gold` | **0.7426** | 0.6276 | 0.6667 | 0.8464 (0.7969 / 0.8958) | 0.7630 | 0.7344 | 0.8177 |
| `converged` | **0.7771** | 0.6667 | 0.6823 | 0.8477 | 0.8047 | 0.8021 | 0.8594 |
| `drift_a` | **0.7880** | 0.6745 | 0.7057 | 0.8789 | 0.8151 | 0.8099 | 0.8438 |
| `drift_b` | **0.7737** | 0.6146 | 0.6693 | 0.8841 | 0.8229 | 0.7682 | 0.8828 |

## Historical False-Positive Audit (Test C & D, vs `CR005`)

All four historical controls receive `FAIL` under the proposed frozen `PLAN.md` §3.7 gate suite:

| Control | Label | Verdict | Gold gain (CI lo) | Conv gain (CI lo) | Boss Gold | Opp ΔHP overall / Boss | Late-K useful / dmg ratio | Rep. failed Δ / Wasted Δ | H2H vs CR005 / CR008 / CR010 | LFO min | Failed gates |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `CR007` | historical | **FAIL** | +8.75 pp (+5.71) | +4.90 pp (+2.39) | 0.9362 | **+4.94 / +1.13** | **0.948 / 0.549** | +2858 / +2.87 | 0.680 / 0.427 / 0.526 | +3.83 pp | `conv_gain`, `late_k_damage_ratio_exposed`, `late_k_useful_ratio_exposed`, `opp_hp_delta_boss`, `opp_hp_delta_overall`, `repeated_failed_projects_delta`, `wasted_travel_per_game_delta` |
| `CR008` | historical | **FAIL** | +15.36 pp (+12.28) | +12.17 pp (+9.55) | 0.9219 | −7.46 / −2.53 | **0.790 / 0.937** | +1640 / +0.83 | 0.719 / 0.500 / 0.638 | +11.20 pp | `late_k_damage_ratio_exposed`, `late_k_useful_ratio_exposed`, `repeated_failed_projects_delta`, `wasted_travel_per_game_delta` |
| `CR009` | unlabeled | **FAIL** | +3.95 pp (+2.26) | +3.23 pp (+1.50) | 0.8542 | −1.53 / −0.63 | 0.997 / 1.008 | +47 / +0.22 | 0.503 / 0.323 / 0.461 | +2.76 pp | `boss_gold_gain`, `conv_gain`, `gold_gain`, `gold_lower`, `h2h_cr005_gold_score`, `h2h_cr010_gold_score`, `repeated_failed_projects_delta`, `wasted_travel_per_game_delta` |
| `CR010` | historical | **FAIL** | +6.36 pp (+4.08) | +4.15 pp (+1.74) | 0.8763 | −2.08 / −1.67 | **0.940** / 0.975 | +401 / +0.53 | 0.552 / 0.362 / 0.500 | +4.51 pp | `boss_gold_gain`, `conv_gain`, `gold_gain`, `h2h_cr010_gold_score`, `late_k_useful_ratio_exposed`, `repeated_failed_projects_delta`, `wasted_travel_per_game_delta` |

## Negative-Control Verification (Test B, `gold`, 96×2×7 = 1,344 games/fault)

Overall `verify_negative_controls` verdict: **`PASS`** (5/5 faults tripped every expected gate):

| Fault | Status | Expected gates caught | Gold gain | Early death Δ | Late-K useful ratio | Rep. failed Δ | Wasted travel Δ | Pressure gap Δ | Unprot. retreat Δ |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `neg_no_late_train` | **PASS** | `late_k_useful_ratio_exposed`, `late_k_damage_ratio_exposed` | −5.62 pp | 0 | **0.071** | +207 | +0.878 | +6.272 | +0.009 |
| `neg_no_route_avoid` | **PASS** | `early_death_delta`, `gold_gain` | **−56.58 pp** | **+957** | 0.175 | −6072 | −16.551 | −56.519 | +7.433 |
| `neg_siege_loop` | **PASS** | `repeated_failed_projects_delta`, `wasted_travel_per_game_delta` | −64.19 pp | +159 | 0.005 | **+20653** | **+27.535** | −13.653 | +7.342 |
| `neg_no_double_punch` | **PASS** | `pressure_gap_delta`, `gold_gain` | **−0.43 pp** | −1 | 0.942 | +378 | +0.511 | **+0.868** | +0.035 |
| `neg_fixed_heading_dodge` | **PASS** | `early_death_delta`, `unprotected_retreat_delta` | −20.07 pp | **+139** | 0.758 | −1956 | −3.519 | −9.084 | **+4.237** |

## Honest Calibration Caveats (for Astra Review 2)

1. **`boss_fortress` ceiling:** `CR005` already scores `0.8464` on Gold against `boss_fortress` (`0.7969` compact, `0.8958` stress), whereas `economic_double_punch` (`0.6276`) and `synchronized_producer` (`0.6667`) provide strong resistance. Thus `boss_gold_score >= 0.55` is non-binding relative to `CR005`; `boss_gold_gain >= +0.05` and beating `CR005`/`CR008` in H2H carry the real signal.
2. **`CR008` strong offline score despite live 3–5 draw:** `CR008` shows `+15.36 pp` Gold / `+12.17 pp` Converged and `71.9%` H2H vs `CR005`, yet fails `late_k_useful_ratio_exposed` (`0.790`), `late_k_damage_ratio_exposed` (`0.937`), `repeated_failed_projects_delta` (`+1640`), and `wasted_travel_per_game_delta` (`+0.832`).
3. **Public-command project tracking:** Switching away from an uncompleted `BUILD` target after 2 consecutive non-matching turns is intentionally strict (`CR007..CR010` all exhibit higher `repeated_failed_projects` and `wasted_project_travel` than `CR005` due to uncoordinated build-travel interruptions). A clean-sheet CR-011 `BUILD`-only-on-touch + persistent `Project` manager should naturally beat `CR005` decisively on these metrics; Astra Review 2 should verify whether `<= 0` delta vs `CR005` (versus an absolute thrash budget) is the right gate definition.

## Verification

- `python3 -m unittest products/code_royale/experiments/cr011/w2/test_w2_arena.py -v`: `Ran 4 tests in 85.551s — OK`
- `python3 products/code_royale/experiments/cr011/w2/cr011_arena.py calibrate`: wrote `control_audit.json` (`CR007`/`CR008`/`CR009`/`CR010` all `FAIL`, `0` warnings/faults on `CR005`).
- `python3 products/code_royale/experiments/cr011/w2/cr011_arena.py negative-controls`: wrote `negative_controls_report.json` (`verdict=PASS`, 5/5 faults caught).
