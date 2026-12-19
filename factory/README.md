# Shared factory

This directory contains no game rules. Each product passes its own adapter to [the command line](cli.py). The factory calls that adapter to generate inputs and interpret decisions. A game can change its rules without changing the runner.

## Follow one check

1. The root [Makefile](../Makefile) compiles the chosen product into its own build directory. The product entry point starts the shared CLI.
2. [checks.py](checks.py) fingerprints the programs and requests public cases, a multi-turn sequence and seeded batches from the adapter. Port mode compares against the archived reference. Strategy mode repeats the candidate and allows designated decisions to change.
3. [interactive.py](interactive.py) sends one request at a time through open pipes. It bounds response time, output size and shutdown. The adapter checks orders against the state before each turn.
4. [runner.py](runner.py) saves a new JSON report on each run. [batch.py](batch.py) compares complete transcripts and times alternating executions. Batch timing includes process startup and I/O.
5. [mutations.py](mutations.py) compiles temporary changes provided by the product. A crash or unrelated failure cannot satisfy a mutation check. The original source stays untouched.

## Optional evidence

[holdout.py](holdout.py) loads private single-turn examples tied to an executable digest. The adapter validates the example and expected response. Reports record the suite hash and counts. Keep fixtures outside the checkout. See the [Code Royale example](../products/code_royale/docs/holdout.md) and [Troll Farm guide](../products/troll_farm/README.md).

[replay.py](replay.py) supports reading a rules fingerprint and explicitly requesting one test replay. It reads a private token from `~/.config/codingame/token`. For test-game calls it prefers a separate `~/.config/codingame/play-token` if present. Keep both outside Git. Only start one test game at a time. Check the reported quota before another request.

[paired.py](paired.py) screens fresh baseline and candidate reports against a plan frozen before running any games. Match source hashes, rules, game options, seats and opponents. Wins earn one point, draws half. Incomplete evidence is inconclusive. An attributable candidate fault fails. See the [manifest example](../products/code_royale/docs/paired.md). Use the chosen product’s CLI and history for both reports. A passing screen still requires a human release decision.

## Add a product

Create `products/<name>/` with a self-contained `bot.cpp`, an adapter, an entry point and tests. The Makefile discovers products by their `bot.cpp`. Follow either existing adapter.

| Adapter member | Responsibility |
| --- | --- |
| `ID`, `SOURCE`, `REFERENCE`, `CANDIDATE`, `RUNS`, `HISTORY` | Puzzle ID, paths and eligible historical replay targets |
| `LINES`, `FIRST_MS`, `TURN_MS` | Per-turn protocol and response budgets |
| `examples()`, `strategy_cases()` | Yield a name, complete single-turn input and expected action. A flexible strategy case uses `None` |
| `sequence()`, `batches(count, seed)` | Supply a protected multi-turn example and reproducible sessions, with a separate map per session |
| `split_input`, `responses`, `check_action`, `parse_case` | Parse input, validate syntax and state, and check private fixtures |
| `MUTATIONS`, `summarize` | Define deliberate defects and validate game-specific replay results |

Run `make PRODUCT=<name> phase2` and then `make check-all`. The current paired evaluator handles two-player games. Extend only the parts that a new protocol actually needs.
