# CodingGame

Code Royale is the first product for a small software validation project.
The C++17 candidate lives in [royale/bot.cpp](royale/bot.cpp). The original
[Python reference](python/code_royale.py) preserves historical behavior.
The [older Python solutions](python/legacy/) and [Ghost in the Cell](GhostInTheCell.cpp)
are independent of these checks.

## Local verification

Run from the checkout root on Linux with Python 3.10+, GNU Make and a C++17 compiler.
Only the Python standard library is needed. The Make targets work offline.
Run trusted programs only. Candidates run with your local permissions.

| Command | What it checks |
| --- | --- |
| `make verify` or `make verify-port` | Historical parity. Checks both programs on live pipes, runs the test suite, then compares a batch of 1,000 decisions against Python. |
| `make strategy` | Candidate behavior. Checks protected decisions, order preconditions and repeatability, then runs the suite. Allows a changed response to `under-attack`. |
| `make mutations` | Runs the control, compiles four temporary C++ variants and checks that each fails for the expected reason. |
| `make benchmark` | Five paired batches in alternating order. Reports median wall time including startup and I/O. |
| `make history` | Lists eight historical replay targets. No source hash is available for those games. |

Use `make build` to refresh `build/bot` before invoking the CLI directly.
`check`, `compare`, `benchmark`, `case` and `probe` accept `--candidate PATH`
for another trusted executable or Python file.

```sh
make build
python3 -m python.royale check --mode strategy --seed 995 --count 10000
python3 -m python.royale compare --seed 995 --count 10000
python3 -m python.royale probe 42 --seed 995
python3 -m python.royale case under-attack
python3 -m python.royale case safe
```

`compare` records all changed decisions. Add `--strict` to fail on a difference.
`probe` feeds the entire input prefix up to the zero-based index, then prints the
selected input and decisions. `case` shows the historical expectation for inspection.

## What a pass establishes

[The interactive runner](python/factory/interactive.py) sends one request at a time
and waits for the specified number of flushed lines. It drains stderr, bounds output
and checks shutdown. The [game adapter](python/royale/checks.py) requires two lines
within 1,000 ms on the first turn and 50 ms thereafter. Local wall time includes
process startup on turn one, pipe I/O and scheduler delays. Arena timing can differ.

- Port mode requires the original 14 decisions and agreement on the synthetic stream.
- Strategy mode checks 16 fixed decisions, including three mirrored low-HP scenarios.
  It also checks the unpinned `under-attack` decision for validity and repeatability.
  A candidate must repeat its decisions on a second run.
- Both modes check a three-turn training sequence covering affordability and cooldown.
  They check site IDs, duplicate training orders, ownership, readiness and total cost.
  A distant BUILD can move the queen. Some legal-looking orders may still be ineffective.
- [Synthetic snapshots](python/royale/scenarios.py) share one recorded map. They can
  be physically unreachable and do not evolve in response to actions. A deterministic
  strategy can pass while playing poorly. Use a referee for performance claims.

Private JSON evidence is written to `runs/`. Interactive reports record program and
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

CR-001 remains a useful example. Both current programs choose the same barracks order
in `safe` and `under-attack`. The latter can change in strategy mode. Before changing
the policy, verify that the suspected behavior occurs in actual matches. Reserve fresh
games for assessment and require human approval before an arena release.

## Optional CodinGame access

Only `rules` and `replay` access the network. Both require an explicit `--online`
and a token in `~/.config/codingame/token`. Never commit tokens or raw logs.

```sh
python3 -m python.royale rules --online
python3 -m python.royale replay 947218250 --version cpp --online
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
