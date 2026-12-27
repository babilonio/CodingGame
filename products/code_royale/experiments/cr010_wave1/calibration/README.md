# CR-010 Wave 1 · Retrospective Calibration & Anti-Overfit Scorecard

This directory is the reusable gate before any Wave-2 strategy tuning or
live CodinGame screen. It answers two questions from offline evidence only:

1. Does a `(simulator, opponent_panel)` pair reproduce recorded live games
   (physics and paired deltas), or does it create offline mirages such as
   CR-007 (`+15.60 pp` offline → live `2-6`) and CR-008 (`+24.15 pp` offline
   → live `3-5`)?
2. Which non-compensatory guardrails must a Wave-2 candidate clear so a
   passive survival/own-HP strategy cannot hide enemy-HP inflation or
   late-game training collapse behind an average score gain?

All work is offline. No CodinGame API, platform game, submission, or frozen
control was modified.

## Files

| File | Role |
| --- | --- |
| [`replay_mirror.cpp`](replay_mirror.cpp) | C++17 open-loop replay evaluator for CR-005/CR-007/CR-008/CR-009 on the 32 recorded screen games. Computes physics fidelity and simulated-vs-live delta correlations/directional agreement. |
| [`ladder_bench.cpp`](ladder_bench.cpp) | C++17 modular benchmark. Compiles against any compatible `sim.hpp` and panel adapter, evaluates CR-005 through CR-009, and drives standalone historical bots through pipes (`stdio:<exe>`). |
| [`calibrate.py`](calibrate.py) | Unified CLI: extracts sanitized inputs from an optional private runs directory, compiles and runs the harnesses, evaluates explicit PASS/WARN/FAIL criteria, emits JSON + Markdown, and defines the Wave-2 gates. |
| [`baseline_scorecard.json`](baseline_scorecard.json) | Sanitized aggregate baseline for the current CR-009 stack (`cr008/sim.hpp` + `cr009/panel.hpp`) on `cr009/dev.seeds`. |
| `README.md` | This document. |

Undocumented/build output is written only to `build/cr010_wave1/calibration/`.

## Usage

```sh
# Offline-only mode (no live replay data; physics and replay mirror are
# marked unavailable and the trust verdict cannot PASS).
python3 products/code_royale/experiments/cr010_wave1/calibration/calibrate.py \
  --sim products/code_royale/experiments/cr008/sim.hpp \
  --panel products/code_royale/experiments/cr009/panel.hpp \
  --out build/cr010_wave1/calibration/offline_scorecard.json \
  --markdown build/cr010_wave1/calibration/offline_scorecard.md

# Full baseline with the private recorded Gold screens.
python3 products/code_royale/experiments/cr010_wave1/calibration/calibrate.py \
  --runs-dir "$RUNS_DIR" \
  --sim products/code_royale/experiments/cr008/sim.hpp \
  --panel products/code_royale/experiments/cr009/panel.hpp \
  --seeds products/code_royale/experiments/cr009/dev.seeds \
  --out products/code_royale/experiments/cr010_wave1/calibration/baseline_scorecard.json \
  --markdown build/cr010_wave1/calibration/baseline_scorecard.md
```

`$RUNS_DIR` is the private `runs/code_royale` directory containing
`cr007-v1.plan.json`, `cr008-v1.plan.json`, matched paired reports, and
replay files. No private path is embedded in the output.
The extractor verifies replay SHA-256 digests and scores before writing its
temporary command stream under `build/cr010_wave1/calibration/`.

Options: `--seeds <file>` (default `cr009/dev.seeds`), `--opponents`
(comma-separated, default `empress,rampart,grow,wall,blitz`), `--workers`,
`--ladder-seeds` (default 8 compact layouts), `--skip-ladder`, and
`--markdown`.

### Pluggable simulator and panel

`ladder_bench.cpp` is compiled with two compile-time header macros:
`CR010_SIM_HEADER` and `CR010_PANEL_ADAPTER`. `calibrate.py` generates a
tiny bridge and adapter in the ignored build directory from `--sim` and
`--panel`. A generic panel exposes `panel::Opponent::play(game, seat, name)`;
a CR-009-style hybrid panel that also defines `namespace ring` uses
`panel::Opponent` for `wall`/`blitz` and `ring::Opponent` otherwise.
The supplied `--panel` must be built against the supplied `--sim` (or its
sibling `sim.hpp` with identical content), matching the panel's own include.

Direct strict builds from this directory use the CR-009 defaults:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror replay_mirror.cpp -o replay_mirror
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror ladder_bench.cpp -o ladder_bench
```

## Trust criteria

The top-level verdict is `FAIL` if any section is `FAIL` (or required live
evidence is unavailable), `WARN` if no section fails but at least one warns,
and `PASS` only if all sections pass.

### Physics fidelity (recorded command replay, 32 screen games)

PASS requires all of: mean summed absolute HP error ≤ **8.0** per game,
exact HP pairs ≥ **20%**, exact duration ≥ **65%**, W/D/L agreement ≥
**85%**, median matching command prefix (`div-1`) ≥ **25** turns, command
mismatch rate ≤ **35%**, and **0** faults. WARN floor: mean HP error ≤
**16.0**, exact duration ≥ **50%**, W/D/L agreement ≥ **75%**, median
prefix ≥ **15**, mismatch rate ≤ **50%**, **0** faults. Otherwise FAIL.

### Anti-mirage panel check

Uses the public live references `CR-007.paired.json` (live mean gain
`-12.50 pp`, 2 Boss pairs `-50.00 pp`) and `CR-008.paired.json` (live mean
gain `0.00 pp`, 2 Boss pairs `-50.00 pp`). Empress proxies are the panel
opponents in `{empress, rampart, wall, fortress}` (present names only).

- **False-positive inflation** = `max(0, simulated gain pp − live gain pp)`
  for each control in `{cr007, cr008}` and scope in `{overall, empress_proxies}`.
  PASS requires maximum inflation ≤ **5.0 pp**; WARN ≤ **10.0 pp**; above
  **10.0 pp** fails.
- **Surfaced failure mode:** CR-007 must show positive simulated enemy
  terminal HP delta vs CR-005 in both scopes; CR-008 must show late-Knight
  training ratio `< 1.0` in both scopes. Otherwise FAIL.
- Both controls must pass; the section status is the worst control status.

### Historical ladder monotonicity

Runs standalone stdio executables for `42109365` (CR-005), `42109100`
(CR-004), `42047344` (CR-002), and `products/code_royale/bot.cpp` on the
same compact dev layout subset (default 8 layouts × 2 seats × panel
opponents) and requires strict **`42109365 > 42109100 > 42047344 > bot.cpp`**
with zero faults.

### Replay-mirror diagnostics (reported, not a separate scorecard gate)

`replay_mirror.cpp` reports two views:

- **Physics/maintenance replay:** both seats follow recorded commands, and
  the live policy's suggestions are compared with its own recorded commands.
- **Open-loop opponent mirror:** the enemy seat replays recorded commands
  while each of CR-005/007/008/009 chooses actions from simulated public
  observations. Pair deltas (candidate minus CR-005) are correlated against
  recorded live pair deltas for `own_hp_delta`, `enemy_hp_delta`,
  `late_train_delta`, and `win/loss flip direction`. This is a diagnostic of
  replay consistency, not proof for reactive or counterfactual opponents,
  because open-loop playback does not react to the evaluated bot's state
  deviations.

## Wave-2 candidate gates (non-compensatory)

All gates are ANDed. A candidate must first clear the calibration
precondition (`trust.verdict == PASS`), then every gate below; no average
gain, own-HP, or survival improvement can compensate for any failed gate.

| Gate | Quantified requirement |
| --- | --- |
| Calibration precondition | `trust.verdict == PASS` for the frozen simulator + panel scorecard. |
| Overall gain | Paired mean score gain vs CR-005 ≥ **+5.0 pp** with 95% whole-layout bootstrap CI lower bound **> 0**. |
| Enemy terminal HP | Mean enemy terminal HP delta vs CR-005 ≤ **0.0** overall, ≤ **0.0** on Empress proxies, and ≤ **+1.0** in every marginal subgroup. |
| Late-game Knight training | T181+ Knight purchases per exposed turn on paired games both reaching T181 ≥ **95%** overall, ≥ **90%** on Empress proxies, ≥ **90%** on baseline wins, and ≥ **90%** in every marginal subgroup. |
| Empress Boss win rate | Direct Empress-proxy score ≥ **0.55**, paired gain ≥ **+3.0 pp**, and enemy terminal HP delta ≤ **0.0**. |
| Worst-subgroup floor | Minimum paired score gain over both seats, three HP bands (25–45/50–70/75–100), every panel opponent, and Empress proxies ≥ **−2.0 pp**. |

## Baseline: current CR-009 stack

Evaluated on `products/code_royale/experiments/cr008/sim.hpp` +
`products/code_royale/experiments/cr009/panel.hpp`, 48 dev layouts × 2 seats
× 5 opponents (480 games per policy), with `--runs-dir` supplied for the 32
recorded screen games. Full exact aggregates are in
[`baseline_scorecard.json`](baseline_scorecard.json).

**Trust verdict: `FAIL`.**

| Section | Verdict | Key numbers |
| --- | --- | --- |
| Physics fidelity | **WARN** | Summed abs HP error **376** (**11.75**/game; PASS bar 8.0); exact HP pairs **0/32** (PASS bar 20%); exact duration **18/32 (56.25%)**; W/D/L agreement **25/32 (78.125%)**; median matching prefix **25** turns; mismatches **2906/6986 (41.5975%)**; warnings **43**; faults **0**. |
| Anti-mirage | **FAIL** | CR-007 overall sim **+12.8125 pp** vs live **−12.50 pp** → FP inflation **25.3125 pp**; Empress proxies sim **+10.9375 pp** vs live **−50.00 pp** → **60.9375 pp**. CR-008 overall sim **+17.291667 pp** vs live **0.00 pp** → **17.291667 pp**; proxies sim **+15.451389 pp** vs live **−50.00 pp** → **65.451389 pp**. CR-007 enemy-HP inflation surfaced: **yes** (delta **+2.104167** overall, **+0.84375** proxies). CR-008 late-TRAIN collapse surfaced: **yes** (late-K ratio **0.876307** overall, **0.844677** proxies). |
| Ladder monotonicity | **PASS** | `42109365` **0.4250** > `42109100` **0.0625** > `42047344` **0.0125** > `bot.cpp` **0.0000** (zero faults). |

Development controls on the same panel (exact from scorecard):

| Policy | Score | Gain vs CR-005 | Own HP | Enemy HP | Enemy HP delta | Late-K ratio | Worst subgroup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CR-005 (`42109365`) | 0.454167 | 0.000000 pp | 39.354167 | 44.120833 | 0.000000 | 1.000000 | 0.000000 pp |
| CR-006 (held) | 0.415625 | −3.854167 pp | 38.031250 | 48.214583 | +4.093750 | 0.684911 | −10.333333 pp |
| CR-007 (live FAIL) | 0.582292 | +12.812500 pp | 47.856250 | 46.225000 | +2.104167 | 1.002474 | +2.604167 pp |
| CR-008 (live FAIL) | 0.627083 | +17.291667 pp | 45.856250 | 38.035417 | −6.085416 | 0.876307 | +11.458333 pp |
| CR-009 (held) | 0.523958 | +6.979167 pp | 41.731250 | 41.122917 | −2.997916 | 1.025221 | +3.125000 pp |

The Wave-2 gate preview on this untrusted panel flags CR-006 (all five
gates), CR-007 (`enemy_terminal_hp`, `late_knight_training`,
`empress_boss_win_rate`), and CR-008 (`late_knight_training`). CR-009
would clear all five gates on this dev panel, which is exactly why the
calibration precondition is non-compensatory: the current pair cannot be
trusted as `PASS` yet.

### Open-loop replay mirror (compact baseline)

| Candidate | Metric | Pearson r | Direction agreement | Live mean | Sim mean |
| --- | --- | ---: | ---: | ---: | ---: |
| CR-007 (8 pairs) | own HP delta | +0.940176 | 8/8 | +18.875 | +10.875 |
| CR-007 | enemy HP delta | +0.129311 | 5/8 | +7.375 | −0.125 |
| CR-007 | late TRAIN delta | +0.558041 | 3/8 | −0.250 | +0.875 |
| CR-007 | win/loss flip | +0.142857 | 6/8 | −0.125 | +0.125 |
| CR-008 (8 pairs) | own HP delta | +0.519066 | 4/8 | +2.875 | +7.250 |
| CR-008 | enemy HP delta | +0.517848 | 3/8 | +16.375 | +8.375 |
| CR-008 | late TRAIN delta | +0.703345 | 5/8 | −1.250 | −0.750 |
| CR-008 | win/loss flip | n/a | 2/8 | 0.000 | 0.000 |

The mirror evaluates CR-009 on all 32 recorded enemy playbacks as well
(mean simulated score `0.875` across those open-loop streams; it was never
live, so it has no live-game fidelity subset). Directional agreement is
mixed, reinforcing that open-loop mirror deltas are a diagnostic, not a
reactive-opponent validation.

## Caveats

- Panel results are deterministic fixtures over dev layouts; they do not
  estimate live ladder probability, and physical/panel uncertainty is
  outside the layout intervals.
- Recorded live screens are diagnostic data, not a fresh held-out set.
  Never tune candidate constants directly to them.
- Open-loop enemy playback cannot represent reactive counterfactuals; a
  high correlation is necessary evidence, not sufficient proof.
- The CR-007/CR-008 live references are tiny (8 pairs each; only 2 Empress
  Boss pairs), so live gain values carry large sampling noise. The
  anti-mirage rule is deliberately about direction and inflation magnitude.
- The Wave-2 gate thresholds are guardrails against the observed CR-007/008
  failure modes, not a proof against novel exploits.
