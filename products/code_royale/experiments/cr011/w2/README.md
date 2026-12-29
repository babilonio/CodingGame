# CR-011 Wave 2 · Unified Arena, Control Calibration & Negative Controls

Built directly on the game-agnostic [`factory/arena.py`](../../../../../factory/arena.py) qualification core. Calibrates on `w0/contracts/calibration.seeds` (96 balanced layouts, verified against `w0/contracts/spent_splits.json` using effective 48-bit Java RNG identity); `dev.seeds` and `cr010/holdout.seeds` are excluded from calibration.

## Files

| File | Purpose |
| --- | --- |
| `negative_controls.hpp` | Six header-only `cr011::PublicView` wrappers around frozen `CR005` injecting `PLAN.md` §3.4 Test B faults. |
| `arena_runner.cpp` | Single strict C++17 arena runner linking `controls.cpp` once, including all 7 Wave 1b opponents across 6 equal-weight families, 5 H2H controls, 6 negative controls, and an optional `#ifdef CR011_CANDIDATE_HEADER` hook. Tracks project start/travel/complete/abandon events from commands, declared waypoints and completed builds. |
| `cr011_arena.py` | Sharded parallel driver built on `factory.arena` (`SplitRegistry`, `MatrixSpec`, SHA-256 sidecars, `compute_cpp_manifest`, `ensure_verified_binary`, exact integer half-point `paired_comparison`, `leave_family_out`, `evaluate_gates`, `verify_negative_controls`, `sanitized_json`). |
| `test_w2_arena.py` | Split integrity, row-validator corruption rejection, negative-control verifier fail-closed check, strict + ASan+UBSan compilation and 2-seed smoke across `CR005` + all 6 faults, byte-identical determinism. |
| `control_audit.json` | Sanitized historical control audit (`CR007`, `CR008`, `CR009`, `CR010` vs `CR005`, 4 profiles, 6 equal-weight families + H2H). |
| `negative_controls_report.json` | Sanitized 6-fault negative-control verification report (`Gold`, 96×2×7 = 1,344 games/fault). |

## CR-005 Baseline (`calibration.seeds`, 0 warnings / 0 faults)

| Profile | Equal-family mean | `economic_double_punch` | `synchronized_producer` | `boss_fortress` (`compact` / `stress`) | `delayed_forward` | `aggressive_adaptive` | `heavy_defense` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gold` | **0.7426** | 0.6276 | 0.6667 | 0.8464 (0.7969 / 0.8958) | 0.7630 | 0.7344 | 0.8177 |
| `converged` | **0.7771** | 0.6667 | 0.6823 | 0.8477 | 0.8047 | 0.8021 | 0.8594 |
| `drift_a` | **0.7880** | 0.6745 | 0.7057 | 0.8789 | 0.8151 | 0.8099 | 0.8438 |
| `drift_b` | **0.7737** | 0.6146 | 0.6693 | 0.8841 | 0.8229 | 0.7682 | 0.8828 |

## How to interpret the checks

This arena is for development. The compact and stress opponents provide little headroom on Gold. The stress and heavy-defense policies also share most of their implementation. Treat their scores as related evidence. Neither model has been validated as a substitute for the live Boss. The simulator cannot qualify a release by itself.

The four historical controls fail the updated checks. In particular CR008 scores very well offline, and its late Knight production per exposed turn exceeds baseline. It still fails on repeated projects and wasted travel. The earlier conclusion that its quick wins indicated a late-production problem was incorrect. See [the full audit](control_audit.json) for each gate and its exact observed value.

All six fault injections triggered their expected diagnostics. Both forms of the siege loop fail the repeated-project and travel checks. The route and training faults are deliberately severe, so their detection alone gives limited evidence about subtle variations in strategy.

## Scoring and scope

- Each variant has weight one in the two-variant Boss family and weight two in every other family. The structural gates use Gold and the same weights. Count deltas and cohort weights are weighted totals. Raw descriptive counts from the factory are separate.
- Compare late Knight production per exposed turn on games that reached T181 for the baseline. Report both games reaching T181, and both surviving T250, separately. Count pre-T181 wins, losses and draws independently. Extra losses by T180, and additional deaths by T100 for seat 1 or low starting health, fail the check.
- Require at least 80% win retention in each family and at most one additional point of enemy health. Historical head-to-head score must improve by two percentage points against CR007, CR008 and CR009. Count incidents on both sides, across both suites and all profiles.
- Reject any repeated failed project within the 12-turn cooldown. The exploratory travel budget is 12 wasted turns per Gold match on average. A direct MOVE to a site center counts as travel even without metadata. The external adapter attaches site and role to intermediate waypoints. The runner checks progress and matches simulator build events. Indirect trips with missing metadata can still escape detection.
- The cache binds the program and its transitive dependencies, split content, candidate, profiles, suite and schema. An external build includes the current candidate source. The offline verdict excludes independent review, latency and sealed testing. The evaluation explicitly leaves release qualification false.

## Reproduction

Run from the CR-011 directory with Python 3 and a C++17 compiler.

```sh
python3 w2/test_w2_arena.py
python3 w2/cr011_arena.py calibrate
python3 w2/cr011_arena.py negative-controls
python3 w2/cr011_arena.py evaluate --candidate external --split dev
python3 w3/verify.py
```

The evaluator returns 1 for a failed performance check after printing the complete JSON report. Calibration reads only the calibration split. Development trials use the separate dev split.
