# Code Royale

**Current status and continuation plan:** Read [STATUS.md](STATUS.md) first for the settled **Legend #111** ranked release (`CR-015` / `42147867`), the `CR-002`→`CR-017` experiment ledger, league-split telemetry ([Gold](history/cr015-gold.json) · [Legend](history/cr015-legend.json)), and the ordered factory-aligned Legend roadmap.

The [C++17 candidate](bot.cpp) preserves the decisions of the [archived Python bot](../../legacy/code_royale.py). [adapter.py](adapter.py) connects the game to the [shared factory](../../factory/README.md).

## Local verification

Code Royale is the default product. Run from the checkout root on Linux with Python 3.10+, GNU Make and a C++17 compiler.
Only the Python standard library is needed. The Make targets work offline.
Run trusted programs only. Candidates run with your local permissions.

| Command | What it checks |
| --- | --- |
| `make verify` or `make verify-port` | Historical parity. Checks both programs on live pipes, runs the test suite, then compares a batch of 1,000 decisions against Python. |
| `make strategy` | Candidate behavior. Checks protected decisions, order preconditions and repeatability, then runs the suite. Allows a changed response to `under-attack`. |
| `make mutations` | Runs the control, compiles four temporary C++ variants and checks that each fails for the expected reason. |
| `make benchmark` | Five paired batches in alternating order. Reports median wall time including startup and I/O. |
| `make history` | Lists eight historical replay targets. No source hash is available for those games. |

Use `make build` to refresh `build/code_royale/bot` before invoking the CLI directly.
`check`, `compare`, `benchmark`, `case` and `probe` accept `--candidate PATH`
for another trusted executable or Python file.

```sh
make build
python3 -m products.code_royale check --mode strategy --seed 995 --count 10000
python3 -m products.code_royale compare --seed 995 --count 10000
python3 -m products.code_royale probe 42 --seed 995
python3 -m products.code_royale case under-attack
python3 -m products.code_royale case safe
```

`compare` records all changed decisions. Add `--strict` to fail on a difference.
`probe` feeds the entire input prefix up to the zero-based index, then prints the
selected input and decisions. `case` shows the historical expectation for inspection.

## What a pass establishes

[The interactive runner](../../factory/interactive.py) sends one request at a time
and waits for the specified number of flushed lines. It drains stderr, bounds output
and checks shutdown. The [game adapter](adapter.py) requires two lines
within 1,000 ms on the first turn and 50 ms thereafter. Local wall time includes
process startup on turn one, pipe I/O and scheduler delays. Arena timing can differ.

- Port mode requires the original 14 decisions and agreement on the synthetic stream.
- Strategy mode checks 16 fixed decisions, including three mirrored low-HP scenarios.
  It also checks the unpinned `under-attack` decision for validity and repeatability.
  A candidate must repeat its decisions on a second run.
- Both modes check a three-turn training sequence covering affordability and cooldown.
  They check site IDs, duplicate training orders, ownership, readiness and total cost.
  A distant BUILD can move the queen. Some legal-looking orders may still be ineffective.
- [Synthetic snapshots](scenarios.py) share one recorded map. They can
  be physically unreachable and do not evolve in response to actions. A deterministic
  strategy can pass while playing poorly. Use a referee for performance claims.

Private JSON evidence is written to `runs/code_royale/`. Interactive reports record program and
input hashes, timings, seed, Python version, decisions for public examples and the
verdict. Batch reports include changed commands. Preserve the tested revision and
build flags alongside the reports. Reproduce with the same Python version, program
hash, seed and count. The `check` and `paired` CLI commands return 0 for PASS, 1 for
FAIL and 2 for INCONCLUSIVE. Only PASS warrants further evaluation.

## Independent validation

Freeze the candidate before evaluation. Keep the validator and expected results under
reviewer control. See [private scenario checks](docs/holdout.md) and
[paired replay screening](docs/paired.md). Use separate credentials and execution
environments when isolation is required. A shared checkout provides no security boundary.

CR-002 shipped an isolated survival and defense improvement ([CR-002.md](experiments/CR-002.md), ranked C++ submission `42047344`, [42047344.cpp](releases/42047344.cpp)) via the Phase 3.3 bounded job runner, passing an unseen 8-pair screen at `+0.375` mean gain (5W–3L vs. 2W–6L, 0 worsened, 0 faults). CR-003 built on `42047344.cpp` and shipped [42051591.cpp](releases/42051591.cpp) ([CR-003.md](experiments/CR-003.md)), fixing the out-of-umbrella kiting spiral, zero-income Giant deadlock, home-anchor flip, tower-umbrella step cliff, and review-caught P0/P2 defects; on a fresh unseen 8-pair screen it passed at `+0.25` mean gain (4W–4L vs. 2W–6L, **2–0** unseen Princess Boss sweep, early deaths `4 → 1`, 0 faults) and was approved by independent Astra 6.3 High review. The default [bot.cpp](bot.cpp) stays frozen for port parity. Run `python3 -m products.code_royale.experiments.cr003` to reproduce `42051591.cpp`.

## Released versions (CR-004 & CR-005)

- **CR-004 v4** ([CR-004.md](experiments/CR-004.md), [42109100.cpp](releases/42109100.cpp), SHA-256 `57f0450c6c6b`) passed its fresh 8-pair screen at `+0.125` (4W–2L vs. 2W–4L ranked, 0–2 vs. Boss, 0 faults, 0 early deaths), earned Astra 6.3 High approval, and settled in Bronze as `42109113` (identical source) at **43W–17L (`71.7%` WR), 27 enemy queen kills, Bronze #70 / 2,324, rating `25.39`** ([attribution.json](history/attribution.json), [arena.json](history/arena.json)).
- **CR-005** ([CR-005.md](experiments/CR-005.md), [42109365.cpp](releases/42109365.cpp), SHA-256 `35cd81c66f0b`) replaced static coverage heuristics with a 3-step forward tactical search and economy-first opening built from a local C++17 simulator and 2,016-game holdout ([cr005/README.md](experiments/cr005/README.md)). Against `42109100.cpp` it swept **8W–0L vs. 3W–5L (`+0.625` mean gain, all 8 enemy queen kills, 2–0 Princess Boss, 0 faults)**, passed independent **Gemini Neon High** review, and promoted straight past Bronze and Silver to **Gold #10 / 362** (Global **#155 / 6,373**, rating `23.33` vs. Empress Boss `26.92`, **`59W–40L–1D`**, `2.0%` early deaths across 100 archived Gold battles in [attribution.json](history/attribution.json) and [arena.json](history/arena.json)).
- **CR-006 (offline `HOLD`)** ([cr006/README.md](experiments/cr006/README.md), [cr006/validation.md](experiments/cr006/validation.md)) tested a Kotlin-ported simulator and 2,048-game live-Gold holdout against `42109365`. It scored `66.70%` vs. `64.67%` (`+2.03 pp`, 95% CI `[−1.71, +5.86] pp` crossing zero), cut early deaths `63 → 4` but increased late deaths `113 → 242` and regressed `−18.36 pp` against Denial, with continuous combat discrepancies on diagnostic traces. No release was made; **Gold #10 `42109365` remains live unchanged**.

```sh
python3 -m products.code_royale.experiments.cr004
cmp build/code_royale/cr004.cpp products/code_royale/releases/42109100.cpp
python3 products/code_royale/experiments/cr005/build.py
cmp build/cr005/cr005.cpp products/code_royale/releases/42109365.cpp
```

## Gold candidates held after live testing

[CR-007 and CR-008](experiments/Gold-screens.md) both missed the +0.125 paired gain required to advance. CR-007 lost one previous win against Empress Boss. CR-008 traded three wins for three losses. Both jobs stopped without a submission. Use [CR-005](releases/42109365.cpp) as the next baseline.

## CR-009 held after simulation

[CR-009](experiments/cr009/README.md) changed Knight evasion and barracks priority once the queen fell five HP behind. It reduced late deaths from 238 to 190 across 1,600 paired Gold scenarios. Its gains fell short of both [preregistered thresholds](experiments/cr009/protocol.md). No live games or submissions followed.

The [replay analysis](experiments/cr009/diagnosis.md) found that none of the 32 recorded games reproduced both queens’ final HP exactly. The revised opponents also favored CR-007 and CR-008 in simulation despite their failed live tests.

## Optional CodinGame access

Only `rules` and `replay` access the network. Both require an explicit `--online`
and a token in `~/.config/codingame/token`. Never commit tokens or raw logs.

```sh
python3 -m products.code_royale rules --online
python3 -m products.code_royale replay 947218250 --version cpp --online
```

`rules` uses read access and prints the current league and a SHA-256 digest of the
authenticated statement. A change to the statement or its language changes the digest.
`replay` also requires play permission. It reads the rules, then sends one source file
for one test game. Select `--version python` for the reference. The adapter verifies the
seat, opponent, options, trace and scores. The displayed historical margin is descriptive.
Use two fresh reports for comparisons. The commands cannot submit or edit IDE code.

Run only one test game at a time. Historical opponents can become ineligible after
promotion. A timed-out request may have started a game. Check its status and the
remaining quota before starting another. There is no automatic resubmission.
