# Shared factory

[Agent handoff](../HANDOFF.md) · [Specification](SPEC.md) · [Implementation plan and coverage](IMPLEMENTATION_PLAN.md)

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

[paired.py](paired.py) screens fresh baseline and candidate reports against a plan frozen before running any games. Match source hashes, rules, game options, seats and opponents. Wins earn one point, draws half. Incomplete evidence is inconclusive. An attributable candidate fault fails. See the [manifest example](../products/code_royale/docs/paired.md). Use the chosen product’s CLI and history for both reports. The owner has granted standing authorization for ranked bot submissions. Evaluate each change and check the service limits before submitting.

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

## Phase 3.1 · Ticket queue

Use **Tickets** in the [portal](portal/README.md) or run the CLI from the repository root. Both use the same local database. The commands below list work, inspect one ticket, claim the highest priority queued item and add a note. The last two change local state.

```sh
python3 -m factory.tickets list
python3 -m factory.tickets show CR-002
python3 -m factory.tickets --product code_royale --actor Alex next
python3 -m factory.tickets --actor Alex update CR-002 note "Compare early losses with wins from the same seat."
```

- **Create.** The portal accepts an ID, priority, title, evidence and acceptance criteria. The CLI accepts one JSON object with `python3 -m factory.tickets --product troll_farm create /path/to/ticket.json`. Use an object from [this example](../products/troll_farm/tickets.json) and assign a unique ID. Optional replay IDs link to CodinGame.
- **Claim.** `next` chooses P1 before P2 before P3, breaking ties by creation order. Omit the product to claim across games. A SQLite write transaction prevents two callers from claiming the same ticket. Actor labels are self-reported.
- **Track.** Use `update ID ACTION "reason"` with the actions shown by `show ID`. The usual path is `start → review → complete`. Reviewers can use `revise`. Use `block` to record an obstacle, `requeue` to release ownership and `reopen` to queue a completed ticket again. A note is required for every change except starting work. Pass `--version N` after the note to reject edits against a stale snapshot. The portal sends the version automatically.
- **Verify.** Run checks from a ticket to record the local master revision. Test experimental candidates separately with the CLI. The event records a run ID and the Git SHA. Inspect the five results in the portal or read `runs/portal/<product>/<run-id>.json`. A pass leaves the ticket state unchanged. Record the review and the verified submission ID separately.
- **Resume.** State and owner come from the newest event. Restarting keeps unfinished work visible. Use the evidence and notes to continue or requeue it. No worker starts automatically. Interrupted checks appear as inconclusive and can be rerun.

The service imports new IDs from each product’s optional `tickets.json` array when it starts. An empty database also restores the reviewed events from each product’s `history/tickets.json`. Events retain their global sequence numbers so linked checks, timestamps and ownership survive a fresh clone. An existing queue keeps its own history when you pull.

Git contains a snapshot. Later local edits stay in `runs/factory/tickets.sqlite3` and local check files stay in `runs/portal/`. Back up both together while services are stopped to move unpublished work to another workspace. Review notes and report summaries for sensitive data before publishing a new snapshot.
