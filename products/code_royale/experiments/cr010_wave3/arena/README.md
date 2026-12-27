# CR-010 Wave 3 · Hardened Canonical Qualification Arena & Scorer

Offline C++17/Python harness that is the canonical CR-010 qualification arena
and scorer. It evaluates candidates on two axes under both physics profiles,
uses 11 non-compensatory ANDed gates with fail-closed missing/zero-denominator
handling, validates cached and fresh matrices identically, and hashes the full
transitive dependency manifest. No CodinGame API or network access is used.
Frozen files are not modified.

## Files

| File | Role |
| --- | --- |
| [`two_axis_arena.cpp`](two_axis_arena.cpp) | Strict C++17 runner. Reads `<axis> <seed> <seat> <opponent> <profile>` jobs on stdin and writes one CSV row per game with rich mechanism telemetry. Hard fail-fast registry validation; pluggable independent Empress macro interface. |
| [`score_candidate.py`](score_candidate.py) | Canonical scorer. Compiles/runs the arena against a candidate plus CR-005 baseline, validates exact matrices, hashes all transitive dependencies, computes the 11 gates and emits JSON + Markdown. Supports `--mode qualify` (default) and `--mode screen`. `--audit` scores CR-005..CR-009. |
| [`test_arena_integrity.py`](test_arena_integrity.py) | Mandatory P0/P1 regression suite: synthetic zero-retention/72+72-death HOLD test, zero baseline-win late-exposure closed-failure test, cached-baseline missing-`wall` `ValueError` test, arena fail-fast CLI tests, and CR-007/CR-008 control-audit assertions. |
| [`control_audit.json`](control_audit.json) | Reproducible audit of CR-005, CR-006, CR-007, CR-008, CR-009 on the 48 `cr009/dev.seeds` layouts, including full manifest, gate details and rich per-gate metrics for both profiles. |
| `README.md` | This document. |

All build outputs and caches go under the ignored `build/cr010_wave3/arena/`
directory.

## Arena job contract and fail-fast registry

Arena jobs are `<axis> <seed> <seat> <opponent> <profile>` lines on stdin.

* **Axis 1 opponents:** `empress`, `rampart`, `grow`, `wall`, `blitz`, and the
  independent Empress name (default `empress_v3`).
* **Axis 2 references:** `cr005`, `cr007`, `cr008`, `cr009`.
* **Physics profiles:** `gold` (`royale::liveGold`: 250 turns, 25 Knight HP,
  `birthPasses=1`) and `converged` (`Profile{250, 25, 999}`).
* **Seats:** `0`, `1`.

Unknown axis, opponent, reference, profile, seat, malformed line or extra
token is a hard error: the arena exits non-zero with a clear `stderr` message
before playing any game. There is no silent fallback to `rampart` or `gold`.

### Pluggable independent Empress interface

Defaults use locked `empress_v3` and compile with

```
-DIND_EMPRESS_HEADER='"../empress_v3/empress_v3.hpp"'
-DIND_EMPRESS_NS=cr010_v3
-DIND_EMPRESS_CLASS=EmpressV3
-DIND_EMPRESS_NAME='"empress_v3"'
```

(The legacy `IND_EMPREss_*` spellings are accepted as aliases.) The
adapter consumes the shared `View` (`turn`, `remaining`, `gold`, `touched`,
`seat`, `sites`, `units`) -> `Decision` (`action`, `train`) interface, so any
other independent Empress header/namespace/class/name drops in with zero edits
to `two_axis_arena.cpp`. Effective Empress macro settings are recorded in the
dependency manifest and baseline cache key.

### Integrity and exact-arithmetic hardening

* Seeds are rejected on raw integer duplicates, 48-bit effective RNG duplicates
  (`seed & ((1 << 48) - 1)`), or mismatch with `--expected-layouts`.
* CSV parser accepts only canonical `score` tokens (`0`, `0.5`, `1`).
* Both fresh and cached matrices pass identical semantic and physics
  row-invariant checks (`1 <= turns <= 250`,
  `0 <= own_hp/enemy_hp <= hp_for_seed(seed)` except `-1` on fault, `score`
  vs `own_hp`/`enemy_hp`, `early`/`late` flags, `knights+giants+archers == orders`,
  `batches <= orders`, `late_k <= knights`, `late_k <= late_requests`,
  `T<=180` late-activity bounds, `queen_actions <= turns`,
  `idle_cash_turns <= turns`, first-turn/spawn-latency bounds, gold
  conservation `spent <= 100 + gold`, mined-gold bound `<= min(8400, builds_mine*turns)`,
  Knight/Giant hit bounds, and warning-free `late_requests` consistency).
* Transitive dependency manifest (`cr010-wave3-dependency-manifest-v4`) hashes
  quoted local `#include` trees, `g++ -MM` preprocessor dependencies computed
  with the exact compilation flags (`-O2`, `-std=c++17`, and Empress macros),
  and the pinned compiler version; `compile_arena` hashes the full combined
  dependency closure plus compiler version into the binary cache key and
  supports `force_rebuild=True` (wired to `--refresh-baseline`).
* Cached baseline CSVs require a matching `.sha256` sidecar digest bound to
  both the CSV bytes and the full manifest hash (including Empress macros).
* Whole-layout bootstrap CIs operate on exact integer half-points, and
  `overall_gain`, `production`, `win_retention`, and `late_knights` thresholds
  are evaluated fail-closed with exact integer / `fractions.Fraction`
  arithmetic (no legacy float fallbacks).

### Per-game telemetry columns

`seed, seat, axis, opponent, profile, turns, own_hp, enemy_hp, score, early,
late, late_k, late_requests, knights, giants, archers, orders, batches, gold,
hits, giant_tower_hits, builds_mine, builds_tower, builds_bar_k,
builds_bar_g, repairs, travels, idle_cash_turns, cand_warnings, cand_faults,
opp_warnings, opp_faults`

* `cand_warnings`/`cand_faults` are the candidate side only;
  `opp_warnings`/`opp_faults` are the opponent/reference side only.
  `own_hp = g.score(seat)`, `enemy_hp = g.score(1-seat)`; a faulted side gets
  `-1` and loses.
* Metrics are taken only from observable `g.events[p]`, `g.sites` and
  `g.creeps` without modifying `sim.hpp`:
  * accepted builds from `Events.build` plus `Events.repair` (`builds_tower`
    excludes tower repairs; `builds_bar_k` = kind 2, `builds_bar_g` = kind 4),
  * `repairs` from `Events.repair`, `travels` from `Events.travel`,
  * `idle_cash_turns`: steps starting with at least one Knight's 80 gold and
    spending zero gold that step,
  * `giant_tower_hits`: Giant strikes on enemy Towers inferred from the
    Tower's exact step HP accounting (repair `Events`, Giant `-80` strikes,
    end-of-step `-4` decay) plus surviving Giant contacts on Towers cleared in
    the step.

## Matrix (48 dev seeds)

* Seeds: `products/code_royale/experiments/cr009/dev.seeds` — **48 unique
  layouts × 2 seats**. Duplicate seeds in any `--seeds` file are rejected.
* **Axis 1:** 6 opponents × 48 × 2 seats × 2 profiles (`gold`, `converged`) =
  **1152 games per candidate**.
* **Axis 2:** 4 references × 48 × 2 seats × 2 profiles (`gold`, `converged`) =
  **768 games per candidate**.
* Total **1920 games per candidate**, plus the cached CR-005 baseline matrix.

## Canonical 11-rule qualification gate (`GATE_SPEC`)

`GATE_SPEC` in `score_candidate.py` is the single canonical threshold source.
All thresholds are compared against raw unrounded values. All 11 gates are
always present and ANDed; missing or zero-denominator groups fail closed.

| Gate | Requirement (both `gold` and `converged` unless stated) |
| --- | --- |
| `overall_gain` | Axis 1 paired gain vs CR-005: Gold **≥ +5.0 pp**, converged **> 0.0 pp**, and 95% whole-layout bootstrap CI lower bound **> 0.0 pp** (10,000 resamples, RNG seed 900996, sorted indices 249/9749) under **both** profiles. |
| `direct_empress` | Gold direct `empress` score **≥ 55.0%**, Gold direct `empress` gain **≥ +3.0 pp**, converged direct `empress` gain **≥ 0.0 pp**. |
| `enemy_hp` | Mean enemy terminal HP delta **≤ 0.0** overall, direct `empress`, and Empress proxy group (`empress` + independent Empress) under both profiles; every marginal subgroup (each opponent, seat, HP band `25-45`/`50-70`/`75-100`, pooled non-Boss) **≤ +1.0 HP** under both profiles. |
| `late_knights` | T181+ accepted Knight purchases per exposed turn on matched pairs both reaching T181: **≥ 0.95** overall and **≥ 0.90** on direct `empress`, proxy group, baseline wins, and every marginal subgroup under both profiles. Zero matched denominator or zero baseline late-Knight rate fails closed. |
| `win_retention` | Retain **≥ 0.80** of baseline wins overall AND **≥ 0.80** separately against `empress` under both profiles. Zero baseline wins fails closed. |
| `survival` | Early zero-HP deaths **≤ baseline**, late zero-HP deaths **≤ baseline**, and mean own HP **≥ baseline** under both profiles. |
| `production` | Mined gold, completed batches, Knight purchases, and Knight contacts each **≥ 0.95** of baseline under both profiles; zero baseline fails closed. |
| `subgroups` | Every opponent, seat, HP band, and pooled non-Boss paired gain **≥ −2.0 pp** under both profiles; missing/empty groups fail closed. |
| `axis2_h2h` | Direct score **> 0.50** vs `cr005` AND mean score vs `cr007` **≥** baseline's mean score vs `cr007` (equal matrix sizes asserted) under **both** `gold` and `converged`. |
| `hygiene` | `cand_warnings == 0`, `cand_faults == 0`, `opp_warnings == 0`, `opp_faults == 0` across candidate AND baseline rows under both profiles. |
| `matrix_integrity` | Exact key equality for cached/fresh candidate and baseline matrices, unique layouts, nonempty required groups, positive reference denominators. |

### Modes

* `--mode qualify` (default): full 11-rule qualification gate for reserved
  evaluation.
* `--mode screen`: dev exploration mode. Computes the **exact same full
  metrics and 11 gates** (never weakened) and reports both the full
  qualification status and a separate `dev_screen` diagnostics object.

### Matrix validation, manifest and timeout

* Cached and fresh matrices both go through the same strict CSV schema parser
  and exact `expected_keys()` set equality check before scoring. Missing,
  duplicate, or extra rows raise `ValueError`; there is no silent key
  intersection.
* Every JSON scorecard and audit records the **actual** `--seeds` relative path
  and SHA-256, plus a full manifest hashing `two_axis_arena.cpp`, `sim.hpp`,
  `cr008/panel.hpp`, `cr009/panel.hpp`, the independent Empress header,
  `42109365.cpp`, `cr007/candidate.cpp`, `cr008/candidate.cpp`,
  `cr009/candidate.cpp`, the candidate source, `score_candidate.py`, the seeds
  file and the `CXX` flags. Cache keys derive from this manifest.
* Every arena subprocess chunk has a 120 s timeout by default (`--chunk-timeout`)
  and strict CSV header/type/flag validation.

## Usage

```sh
# Strict standalone compile
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/arena/two_axis_arena.cpp \
  -o build/cr010_wave3/arena/two_axis_arena

# Score one candidate (qualification mode)
python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
  --candidate products/code_royale/experiments/cr007/candidate.cpp --label cr007 \
  --out build/cr010_wave3/arena/score_cr007.json \
  --markdown build/cr010_wave3/arena/score_cr007.md

# Dev screen (same full 11 gates plus dev-screen diagnostics)
python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
  --mode screen --candidate products/code_royale/experiments/cr009/candidate.cpp \
  --label cr009 --out build/cr010_wave3/arena/score_cr009_screen.json

# Full control audit (regenerates control_audit.json)
python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
  --audit --out products/code_royale/experiments/cr010_wave3/arena/control_audit.json

# Mandatory regression suite
python3 -m unittest -v \
  products/code_royale/experiments/cr010_wave3/arena/test_arena_integrity.py
```

Options: `--seeds <file>`, `--workers <n>` (default `min(12, cpu)`),
`--refresh-baseline`, `--out`, `--markdown`, `--audit`, `--mode`,
`--chunk-timeout`, `--empress-header`, `--empress-ns`, `--empress-class`,
`--empress-name`.

## Control audit (48 dev layouts)

`control_audit.json` stores full per-gate metrics (win retention, deaths,
exposure counts, marginal extremes, production ratios, enemy HP, late-K and
Axis 2 both profiles) for CR-005 through CR-009.

| Control | Verdict | Failed gates | Axis 1 gold gain pp (CI lo) | Axis 1 conv gain pp (CI lo) | Axis 2 gold vs CR-005 | Axis 2 conv vs CR-005 | Axis 2 gold vs CR-007 (CR-005 base) | Axis 2 conv vs CR-007 (CR-005 base) | Enemy HP Δ gold/conv | Late-K gold/conv |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| CR-005 | HOLD | `overall_gain`, `direct_empress`, `axis2_h2h` | 0.00 (0.00) | 0.00 (0.00) | 0.500 | 0.500 | 0.354 (0.354) | 0.250 (0.250) | 0.00 / 0.00 | 1.000 / 1.000 |
| CR-006 | HOLD | `overall_gain`, `direct_empress`, `enemy_hp`, `late_knights`, `win_retention`, `survival`, `production`, `subgroups`, `axis2_h2h` | −3.39 (−10.50) | +2.60 (−3.91) | 0.547 | 0.458 | 0.370 (0.354) | 0.365 (0.250) | +5.04 / +4.91 | 0.667 / 0.615 |
| **CR-007** | **HOLD** | `enemy_hp`, `late_knights`, `win_retention`, `production` | +12.76 (+7.29) | +13.28 (+7.55) | 0.646 | 0.750 | 0.500 (0.354) | 0.500 (0.250) | **+2.28 / +2.88** | 0.967 / 0.978 |
| **CR-008** | **HOLD** | `late_knights`, `win_retention`, `production` | +16.84 (+11.72) | +18.06 (+12.50) | 0.693 | 0.729 | 0.557 (0.354) | 0.552 (0.250) | −5.39 / −3.07 | **0.847 / 0.780** |
| CR-009 | **HOLD** | `survival` | +5.90 (+3.82) | +5.38 (+2.26) | 0.552 | 0.542 | 0.370 (0.354) | 0.286 (0.250) | −2.40 / −2.53 | 1.025 / 1.045 |

Required control-audit regressions verified by `test_arena_integrity.py`:

* **CR-007 fails `enemy_hp`**: enemy terminal HP deltas are +2.28 (`gold`
  overall), +2.88 (`converged` overall), +1.98/+2.57 on Empress proxies, and
  marginal enemy-HP subgroups also violate the tightened rules.
* **CR-008 fails `late_knights`**: T181+ Knight retention is 0.847 `gold`
  overall and 0.780 `converged` overall (both < 0.95), with subgroup ratios
  also below the fail-closed thresholds.
* **CR-009 fails `survival`** on the locked `empress_v3` dev panel solely on
  converged late deaths (61 vs baseline 60; gold deaths are 2/64 vs baseline
  12/67, converged early deaths 6 vs baseline 20). This is a dev-seed audit
  only, not a reserved-seed qualification and not a live claim.

## Verification performed

```sh
# Strict C++17 build (0 warnings, -Werror)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/arena/two_axis_arena.cpp \
  -o build/cr010_wave3/arena/strict_build

# Python syntax
python3 -m py_compile \
  products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
  products/code_royale/experiments/cr010_wave3/arena/test_arena_integrity.py

# ASan/UBSan smoke: 3 seeds x 2 seats x (6 Axis 1 opponents + 4 Axis 2 refs)
# x both profiles = 120 games, 0 sanitizer stderr, 0 warnings, 0 faults.
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer \
  -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr010_wave3/arena/two_axis_arena.cpp \
  -o build/cr010_wave3/arena/asan_build

# Regression suite (25 tests)
python3 -m unittest -v \
  products/code_royale/experiments/cr010_wave3/arena/test_arena_integrity.py

# Regenerate control audit
python3 products/code_royale/experiments/cr010_wave3/arena/score_candidate.py \
  --audit --refresh-baseline \
  --out products/code_royale/experiments/cr010_wave3/arena/control_audit.json

# Repository hygiene
python3 -m factory.publish hygiene
python3 -m factory.publish hygiene --staged
```

Observed: strict C++ build clean; Python compile OK; ASan/UBSan 120/120 rows
with empty stderr, 0 warnings, 0 faults; all 25 unit tests pass; control audit
(`cr010-wave3-dependency-manifest-v4`) reproduces CR-007 `enemy_hp` failure,
CR-008 `late_knights` failure, and CR-009 `survival` failure (61 vs 60
converged late deaths); both hygiene invocations report `"issues": []`.

## Caveats

* All results are deterministic simulator outputs on `cr009/dev.seeds`; they
  are not live-ladder probability estimates. Layout bootstrap intervals omit
  simulator and opponent uncertainty.
* `giant_tower_hits` on rare Towers cleared in the same step is inferred from
  the minimum HP-accounting strikes plus surviving Giant contacts, because
  `sim.hpp` is frozen and exposes no direct Giant-strike event counter.
* Always inspect the JSON `verdict` (`PASS` vs `HOLD`) and all 11 gate booleans
  in addition to process exit code; `HOLD` exits cleanly with status 0.
