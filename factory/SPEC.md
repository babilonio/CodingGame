# Software factory specification

[Agent handoff](../HANDOFF.md) · [Factory-only architecture & campaign plan](ARCHITECTURE.md) · [Implementation plan and coverage](IMPLEMENTATION_PLAN.md) · [Adapter and CLI guide](README.md)

## Purpose

Given a measurable objective and operating limits, the factory should find a problem, produce an independently checked improvement, deliver it under the owner's authority and learn from the result. A defensible decision to stop a weak proposal is a valid outcome.

The first two products are CodinGame bots. The longer-term transfer target is a legacy C++ repository of roughly 50,000 files, proprietary scripts, business libraries, existing architecture, Jira and established development and QA teams. The transferable unit is the workflow and its evidence. Game rules, credentials and scoring belong at the integration boundary.

This document distinguishes the **current contract** from the **target workflow**. The [coverage matrix](IMPLEMENTATION_PLAN.md#coverage-matrix) tracks the gap. A diagram arrow does not imply a deployed worker.

## Target workflow

```mermaid
flowchart TD
    O[Owner objective and limits] --> P[Analyze evidence and prioritize tickets]
    P --> I[Claim ticket and investigate]
    I --> H{Reproducible problem?}
    H -->|No| N[Record finding or missing evidence]
    H -->|Yes| F[Freeze baseline, acceptance plan and evaluation sample]
    F --> C[Implement an isolated candidate]
    C --> V[Run deterministic checks and independent evaluation]
    V --> R{Verdict and review}
    R -->|Defect| C
    R -->|Insufficient evidence| N
    R -->|Accepted| A{Release authorized and within budget?}
    A -->|No| N
    A -->|Yes| D[Submit once and verify the source]
    D --> T[Observe results and regressions]
    T --> P
    N --> K[Review and retain lessons]
    T --> K
    K --> I
```

**Example objective.** Improve queen survival and reach Silver in Code Royale while preserving valid orders and turn deadlines. Specify the current league, baseline revision, acceptable regressions, cost and time limits, maximum test games and submissions, and stopping conditions. These fields describe a future objective interface. Today the coordinator records the plan and monitors limits manually.

## Current contract

### Boundaries

| Component | Responsibility and interface |
| --- | --- |
| [Legacy](../legacy/) | Preserve reference behavior and unrelated historical programs. Never edit the reference to make a candidate pass. |
| [Products](../products/) | Own standalone C++17 source, game protocol, action checks, scenario generation, mutations, replay interpretation, experiments, ticket definitions and published evidence. A product adapter supplies the [documented interface](README.md#add-a-product). |
| [Shared factory](.) | Python standard library. Execute programs, enforce budgets per turn, compare results, persist reports, manage ticket events and apply the shared two-player scoring rule. Keep game policy out of shared modules. |
| [Make](../Makefile) and [CLI](cli.py) | Discover products by `products/*/bot.cpp`. Build into `build/<product>/bot`. Use `PRODUCT=` or `python3 -m products.<product>`. Code Royale is the Make default. Make targets work offline. |
| [CodinGame integration](replay.py) | Read authenticated rules and request one explicit test game. The portal has a separate read-only arena client. Ranked submissions have been made through the official API outside the repository CLI. |
| [Portal](portal/README.md) | Serve product views, local ticket changes, fixed offline checks, stage history, paired comparisons, logs summarized for display, arena snapshots and the project story. Discover products through `portal.json`. |

The shared pipeline still assumes POSIX processes, C++ compilation for mutations, a Python reference for port parity and two-player CodinGame logs for paired evaluation. An enterprise version needs different build, validation, issue-tracker and release integrations. Keep those assumptions visible until a second use case justifies generalizing them.

### Ticket and run lifecycle

[Queue implementation](tickets.py) · [Queue tests](tests/test_tickets.py) · [Portal tests](portal/test_server.py)

- A ticket has a globally unique ID, product, priority P1–P3, title, observed evidence, acceptance criteria and optional replay IDs. Prioritize P1 first, then creation order within each priority. An explicit ticket can also be started by ID.
- The SQLite store at `runs/factory/tickets.sqlite3` holds the specification and ordered events. Each event records sequence, time, actor, action, resulting state, owner, note and optional run ID and Git SHA. The latest sequence is the version. A write transaction covers selection and claim. The portal sends the observed version to reject stale edits.
- The owner label records who started the work. Actor names are self-reported. The database cannot authenticate a reviewer or guarantee independence across machines.
- A portal run records the product, time, commit, stage results and optional ticket ID. Only a ticket-launched check attaches to that ticket. A check leaves the workflow state unchanged. A lost process leaves an inconclusive run and preserves the ticket.

| Current state | Available action → resulting state |
| --- | --- |
| Queued | start → active, block → blocked |
| Active | review → review, block → blocked, requeue → queued |
| Review | complete → done, revise → active, block → blocked |
| Blocked | requeue → queued |
| Done | reopen → queued |

Notes and linked checks keep the current state. Requeuing or reopening clears ownership. Use a reason for transitions after starting. A completed ticket can document an accepted release or a justified decision to stop. Include the disposition in the note.

### Validation and release

Evaluate the exact artifact that will run. Keep the port, experimental source, compiled binary and deployed source identities distinct. The following procedure combines executable checks and operator responsibilities.

| Step | Evidence required | Enforcement today |
| --- | --- | --- |
| Establish baseline | Product and rules, Git revision, source digest, compiler flags, program digest, seed and count. Reproduce the symptom or document why it cannot be reproduced. | [Build](../Makefile), [checks](checks.py) and [batch comparison](batch.py) record part of this information. The coordinator records the rest. |
| Verify port | Frozen Python decisions, named cases, protected sequence and equal seeded decisions. Strict batch comparison catches changed commands. | `make PRODUCT=<product> verify`. Keep exact parity for the reference port. |
| Verify strategy | Protected actions and state preconditions, allowed changes, multi-turn sequence, repeated deterministic replies and bounded communication. | `check --mode strategy --candidate PATH` runs the specified executable twice. Review intentional differences. |
| Verify release candidate | The declared submission source, not only the frozen port. Legal orders, deadlines, essential decisions, candidate mutations, and product latency or self-play hooks. | `make PRODUCT=<product> candidate` reads `products/<product>/candidate.json`, which must declare `source` and `sha256`. Port parity stays on `bot.cpp`. Candidate checks do not require the baseline's full expected action or identical repeats. |
| Challenge the validator | Passing control and four disposable defects per product. Each mutation must fail for the specified reason. Reviewer-owned private cases can be pinned to the executable. | [Mutations](mutations.py) target the adapter's default source. `make candidate` uses `CANDIDATE_MUTATIONS` when present and fails if no mutation runs, unless the product opts out. [Holdout](holdout.py) requires a separately supplied fixture. |
| Compare strength | Freeze the sample, thresholds and sources before collecting fresh reports. Match both sides of each pair. Include negative evidence and failures. | [Paired evaluator](paired.py) checks supplied reports. The operator selects targets and runs games. |
| Independent review | Check the implementation, assumptions, tests, counterexamples and evidence against the same frozen revision. Explain disagreements and retain the original failure. | Manually assigned. TF-001 was independently rebuilt and its 12 comparison logs were audited. |
| Release and observe | Confirm authority, actual quota and current arena source. Record previous submission, exact submitted source, submission ID and readback. Watch outcomes and recheck rules after promotion. | Operator through the official API. [Portal](portal/server.py) reads progress and battles. [arena_log.py](arena_log.py) stores a committed, reviewable arena log. `--online` import is read-only. No automatic release or rollback service exists. |

**Timing.** The [interactive runner](interactive.py) sends one request, waits for complete flushed lines, drains stderr and checks shutdown. Both adapters allow 1,000 ms on the first turn and 50 ms thereafter. Code Royale expects two lines, Troll Farm one. Local time includes process startup on turn one and I/O. Default limits are 4,096 stdout bytes per response, 1 MiB stderr per session and one second for shutdown. Batch throughput alone missed a real missing-flush defect.

**Evidence limits.** A synthetic stream can contain unreachable states. It cannot resolve the consequences of player actions. Game-specific checks cover selected preconditions. For example, Code Royale validates a BUILD site ID while a distant BUILD can simply move the queen. Use referee games for outcome claims.

**Paired verdict.** [Manifest and examples](../products/code_royale/docs/paired.md). Use two distinct source hashes, one authenticated rules fingerprint, matching seat, opponent and game options per pair, and distinct original and test game IDs. For each pair compute candidate points minus baseline points, with win = 1, draw = 0.5 and loss = 0.

- **PASS** requires every declared pair, at least `min_pairs` complete pairs and mean gain at least the positive `min_gain`.
- **FAIL** covers a complete comparison below threshold or a matched candidate fault such as a −1 score or agent error. Such a fault takes precedence over incomplete evidence.
- **INCONCLUSIVE** covers insufficient, missing, reused, mismatched or otherwise invalid evidence without a confirmed candidate fault. Restore the evidence or design a new comparison. Never silently omit a pair.

The paired CLI exits 0, 1 and 2 respectively. Only PASS advances the screen. A strength claim also needs an independent sample, justified sample size, uncertainty analysis and a stopping rule. Keep diagnostic maps separate and account for correlated opponents and maps. TF-001's six-pair threshold was specific to that experiment.

### Credentials and failure handling

1. Use the [official instructions](https://www.codingame.com/api/v1/docs/llms.txt) and [API reference](https://www.codingame.com/api/v1/docs/api). Confirm the intended account with `GET /me` and the puzzle with its current statement and progress. Code Royale uses `code-royale`. Troll Farm uses `spring-challenge-2026-troll-farm`.
2. Read credentials from a private environment. The CLI reads `~/.config/codingame/token` and prefers `play-token` in the same folder for test games. A submit-capable credential is separate from the checked-in tooling. Obtain only needed scopes through the official flow. Keep tokens out of code, logs, handoffs and Git.
3. Before online work inspect `GET /limits?puzzle=<id>` and the remaining windows returned by each response. Run one test game at a time. Honor retry delays. A timed-out POST may have succeeded. Check game status or submission history before any retry. Stop on quota or an unresolved outcome.
4. The owner has granted standing ranked authorization for these bots. Preserve the user's IDE. Submit the validated standalone source only. Fetch it back and compare the bytes. On mismatch, halt additional releases, keep the previous source and investigate. Reverting Git alone does not change the arena.
5. Associate battle pages with one submission, deduplicate by game ID, keep pending games separate and count draws from equal positions. Re-read requirements after league changes and invalidate comparisons across incompatible rules.
6. Treat local candidate programs and Git archives as trusted code. They run with local permissions. Keep the unauthenticated portal on loopback or behind an authenticated gateway. A shared checkout is insufficient for isolating sensitive reviewer fixtures or release credentials.

The official API base is `https://www.codingame.com/api/v1`. Replace `<id>` with the puzzle identifier above. These paths describe the external service and do not imply that the local CLI implements every operation.

| Purpose | Endpoint |
| --- | --- |
| Rules, progress and available opponents | `GET /puzzles/<id>`, `GET /puzzles/<id>/progress`, `GET /puzzles/<id>/opponents` |
| Ranked battles and game logs | `GET /puzzles/<id>/battles`, `GET /games/<game_id>?format=json` |
| Explicit test game and polling | `POST /puzzles/<id>/test-games`, `GET /test-games/<test_game_id>` |
| Prior releases, ranked submission and source readback | `GET` or `POST /puzzles/<id>/submissions`, `GET /puzzles/<id>/submissions/<submission_id>` |

### Publishing a handoff

The [portal guide](portal/README.md) describes the two local and Git-backed sources of history. Publication is manual today.

1. Save a reviewed product specification in `products/<product>/tickets.json` for each published ID. Export approved events from the same queue snapshot in ascending sequence into `history/tickets.json`, keyed by ticket ID. Preserve global sequence numbers across products. Reconcile divergent databases before publishing. The CLI's `show` output lists events newest first.
2. Keep the linked portal run IDs, stage notes and exact Git SHAs in `history/portal.json` under `runs`, and reviewed summaries under `reports`. Store a dated, anonymized arena snapshot in `history/arena.json`. Confirm that each check event resolves to its own product, ticket and revision.
3. Publish the exact ranked source or a reproducible build recipe and digest. Document the previous version, results, limitations and any follow-up. Reviewed paired summaries live at `experiments/<ID>.paired.json` beside `<ID>.md`. The portal serves the full summary.
4. Inspect the staged diff for secrets, raw logs, private cases, opponent names and local paths. Keep `runs/`, `build/`, private credentials and SQLite files out of Git. Test a clean clone because a populated database can hide restore errors.
5. Run both product pipelines and the portal tests. Push to `master` and verify the remote SHA. Refresh the trusted portal checkout, restart after server or metadata changes and verify the ticket, results and release links. Update the [plan](IMPLEMENTATION_PLAN.md) when a milestone changes status.
