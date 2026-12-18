# CodingGame
Puzzles from www.codingame.com

The original Python solutions are in [python/legacy](python/legacy/). The original C++ solution remains in [GhostInTheCell.cpp](GhostInTheCell.cpp).

## Software factory playground · Code Royale

A local test bench for changing a bot, reproducing its decisions and comparing revisions.
The initial C++17 implementation preserves the behavior of the original Python bot.
The reference is in `python/code_royale.py` and the candidate is in `royale/bot.cpp`.
All Python code, including the test runner and game adapter, lives under `python/`.

## Start here

Use Linux with Python 3.10+, GNU Make, Git and a C++17 compiler. The Python code uses
only the standard library. Run from the repository root.

```sh
make verify
make benchmark
python3 -m python.royale case under-attack
make history
```

| Command | Evidence |
| --- | --- |
| `make build` | Compiles `royale/bot.cpp` to `build/bot` with warnings enabled. |
| `make test` | Exercises both bots against 14 named examples, plus runner and replay tests. |
| `make verify` | Runs tests and fails if any of 1,000 seeded decisions differ from Python. |
| `make benchmark` | Runs five paired batches with alternating order. Prints median wall time including startup and I/O. |
| `python3 -m python.royale compare --seed 995 --count 10000` | Records differences without rejecting intentional strategy changes. Add `--strict` to fail on differences. |
| `python3 -m python.royale probe 42 --seed 42` | Prints the synthetic state at zero-based index 42 and both decisions, replaying the input prefix. |
| `make history` | Lists the eight archived results without contacting CodinGame. |

`compare`, `benchmark`, `case` and `probe` accept `--candidate PATH` for another executable or Python file.
Use trusted code only. The runner executes locally with your permissions and a ten-second batch timeout.
Run `make build` after changing the default bot before invoking the Python CLI directly.

Comparison reports in `runs/` record the seed, input and program SHA-256 hashes, timings,
and every changed command. Reproduce a difference with the same revision, Python version,
seed and index. Input hashes should agree across equivalent full batches.
Timing is a local throughput measurement. It cannot certify CodinGame turn deadlines.

## What the evidence covers

- `python/factory/runner.py` runs programs, compares ordered outputs and saves JSON evidence independently of the game.
- `python/royale/scenarios.py` describes policy examples and synthetic snapshots. Map geometry comes from a saved seed-42 debug trace. The opening is reconstructed with unknown deposits.
- Random snapshots stress the decision code. They can contain physically unreachable combinations and do not evolve in response to actions. The protocol checks cover command shape and line counts. A referee is still needed to verify legality and game strength.
- `python/royale/history.json` contains only match IDs, options, opponent IDs, seats, scores and turn counts from five boss and three player logs. The logs do not establish an exact source hash. The archive is a set of replay targets, not a measured result for the C++ port.

## Optional online test

The only online command sends the selected source to one CodinGame test game.
It requires access to www.codingame.com and a valid token in `~/.config/codingame/token`
for the account that played the original match. Each command consumes one test-game start.
No submission, IDE edits or account changes are implemented.

```sh
python3 -m python.royale replay 947218250 --version python --online
python3 -m python.royale replay 947218250 --version cpp --online
```

Use the **two fresh results** for a paired comparison. The displayed margin change
compares each run with the historical result. The adapter checks seats, opponent and
game options and saves the response under `runs/`. Keep that directory private.
Opponents can become ineligible after promotion. On failure check the API hint and
remaining quota before starting another game. If a call times out, a test may still
be in progress. No requests are automatically resubmitted.

## First experiment · CR-001

**Hypothesis.** When no knight barracks remain and a hostile knight is nearby,
the queen may survive longer by sheltering at a friendly tower before rebuilding.

1. Run `python3 -m python.royale case under-attack` and compare with `case safe`.
   Both currently target the distant barracks site. This is a characterization of the existing policy.
2. On a branch, change the C++ decision priority. Keep the Python reference fixed.
   Add a candidate-specific expectation for the changed case, preserve the safe opening,
   and inspect the decision differences with `compare` and `probe`.
3. Compare fresh reference and candidate games on identical seats, seeds and opponents.
   Record failures, queen HP and wins separately. Reserve unseen games for validation.
   Treat a small or inconclusive sample as insufficient evidence to release.

The current strict check is a porting check. Once a strategy intentionally diverges,
replace blanket parity with agreed behavioral checks before using it as a release criterion.
Independent validation and autonomous ticket handling are future work.
