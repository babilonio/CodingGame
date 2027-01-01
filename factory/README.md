# Shared factory

[Onboarding](ONBOARDING.md) · [Product contracts](PRODUCT_CONTRACTS.md) · [CLI gotchas](CLI_GOTCHAS.md) · [Reviewer checklist](../CODING_STANDARDS.md)

[Agent handoff](../HANDOFF.md) · [Specification](SPEC.md) · [Factory-only architecture & campaign plan](ARCHITECTURE.md) · [Implementation plan and coverage](IMPLEMENTATION_PLAN.md)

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

[arena_log.py](arena_log.py) appends reviewable live evidence to `products/<product>/history/arena-log.json`: submissions, league progression and boss test games. Manual CLI updates stay offline. `--online` reads progress or completed test-game results and never submits ranked code.

```sh
python3 -B -m factory.arena_log show wondev_woman
python3 -B -m factory.arena_log append-league wondev_woman --league Gold --rank 23 --league-size 520 --score 26.02
python3 -B -m factory.arena_log import wondev_woman --online --source products/wondev_woman/experiments/ww002/candidate.cpp
python3 -B -m factory.arena_log import wondev_woman --online --source products/wondev_woman/experiments/ww002/candidate.cpp --test-game 99 --league Silver
```

`--league` labels imported test games when the game log does not include a league. Without it, those games are recorded as `unknown`.

[paired.py](paired.py) screens fresh baseline and candidate reports against a plan frozen before running any games. Match source hashes, rules, game options, seats and opponents. Wins earn one point, draws half. Incomplete evidence is inconclusive. An attributable candidate fault fails. See the [manifest example](../products/code_royale/docs/paired.md). Use the chosen product’s CLI and history for both reports. Ranked bot submissions require independent review and explicit per-release authorization (`--authorized`). Evaluate each change and check the service limits before submitting.

## Add a product

[scaffold.py](scaffold.py) creates a runnable example. See the [three-tier playbook](ONBOARDING.md) for referee parity, strategy development, qualification and live review.

```sh
python3 -m factory.scaffold new demo --puzzle-id demo --lines 2 --first-ms 1000 --turn-ms 50 --dry-run
```

Remove `--dry-run` to create the product. Pass `--lines variable` to scaffold a variable-arity example (`expected_lines(turn_index, turn, geometry)` instead of fixed `LINES`). Use `--root DIR` for another checkout. The default reference is local to the product. Add `--with-reference` to create `legacy/<name>.py`. Existing products and references are protected.

Create `products/<name>/` with a self-contained `bot.cpp`, an adapter, an entry point and tests. The Makefile discovers products by their `bot.cpp`. Follow either existing adapter.

| Adapter member | Responsibility |
| --- | --- |
| `ID`, `SOURCE`, `REFERENCE`, `CANDIDATE`, `RUNS`, `HISTORY` | Puzzle ID, paths and eligible historical replay targets |
| `LINES`, `FIRST_MS`, `TURN_MS` | Per-turn response budgets and fixed line count (`expected_lines(turn_index, turn, geometry)` replaces `LINES` for variable-arity protocols) |
| `examples()`, `strategy_cases()` | Yield a name, complete single-turn input and expected action. A flexible strategy case uses `None` |
| `sequence()`, `batches(count, seed)` | Supply a protected multi-turn example and reproducible sessions, with a separate map per session |
| `split_input`, `responses`, `check_action`, `parse_case` | Parse input, validate syntax and state, and check private fixtures (optional `parse_batch(output, turns, geometry)` overrides batch grouping) |
| `MUTATIONS`, `summarize`, `analyze_battle` | Define deliberate defects, validate replay results and extract compact per-battle telemetry metrics |
| `candidate.json` (optional) | Declares the current release candidate source and SHA-256. Port checks stay on `bot.cpp`. |
| `check_release_candidate(source, binary)` (optional) | Product legality, latency and self-play checks for the declared candidate. |

Run `make PRODUCT=<name> phase2` and then `make check-all`. If a product declares
`candidate.json`, also run `make PRODUCT=<name> candidate`. Candidate strategy
checks still require legal orders, turn deadlines and any product essential
decision, such as taking an immediate score. They do not require the frozen
baseline's full expected action or bit-identical repeats. Candidate mutations
must run and be detected; a zero-mutation candidate check fails unless the
product opts out. `check-all` reports every product, prints a closing summary
and exits non-zero if any product failed. The paired evaluator accepts two-player and ordered multiplayer targets.
The `test` and `test-product` targets also run explicitly declared offline experiment
modules through [experiment_tests.py](experiment_tests.py).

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

The service imports new IDs from each product’s optional `tickets.json` array when it starts. An empty database also restores the reviewed events from each product’s `history/tickets.json`. Fresh restores remap cross-product event number collisions deterministically and reject
duplicates within a product. Use `create FILE --sync-catalog` for an explicit, idempotent
catalog update. Publication and audit check that all product specs agree with the database. An existing queue keeps its own history when you pull.

Git contains a snapshot. Later local edits stay in `runs/factory/tickets.sqlite3` and local check files stay in `runs/portal/`. Back up both together while services are stopped to move unpublished work to another workspace. Review notes and report summaries for sensitive data before publishing a new snapshot.

## Phase 3.3 · Bounded single-ticket job runner

[job.py](job.py) keeps bounded execution state (`jobs`, `job_events`, `external_ops`) separate from ticket workflow state inside `runs/factory/tickets.sqlite3`. It enforces exclusive per-ticket claims (blocking new jobs while an earlier job is live or blocked awaiting reconciliation), actor/lease fencing, explicit budgets (`max_attempts`, `max_seconds`, `max_games`, `max_submits`), frozen artifact digest binding, independent reviewer separation (`reviewer != actor` and `reviewer != frozen_by`), and crash-safe release reconciliation with byte-for-byte SHA-256 readback.

Set `JOB` to the ID returned by `start`. The commands illustrate separate steps.
Obtain independent approval before qualification and live screening. Only the
independent reviewer records the review. Run the release commands only with explicit
per-release authority. For a product-specific database, insert `--db "$DB"` before
each job subcommand.

```sh
python3 -m factory.job --actor coordinator start CR-003 --max-games 16 --max-submits 1
python3 -m factory.job --actor coordinator freeze "$JOB" build/code_royale/cr003.cpp build/code_royale/cr003
python3 -m factory.job --actor coordinator freeze-gates "$JOB" runs/code_royale/cr003/gates.json
python3 -m factory.job --actor coordinator record-gate "$JOB" matrix --verdict PASS --report runs/code_royale/cr003/matrix.json
python3 -m factory.job --actor coordinator verify "$JOB" --count 5000 --seed 995 --sanitize
python3 -m factory.job --actor coordinator run-plan "$JOB" runs/code_royale/cr003/CR-003.plan.json --baseline products/code_royale/releases/42047344.cpp --dry-run
python3 -m factory.job --actor coordinator run-plan "$JOB" runs/code_royale/cr003/CR-003.plan.json --work-plan runs/code_royale/cr003/CR-003.work.plan.json --baseline products/code_royale/releases/42047344.cpp --connector codingame --scheduler --delay 6.5 --auto-pace
python3 -m factory.job --actor Reviewer review "$JOB" --verdict approved --note "Verified diff and paired reports."
python3 -m factory.job --actor coordinator release "$JOB" --connector codingame --scheduler --authorized --dry-run
python3 -m factory.job --actor coordinator release "$JOB" --connector codingame --scheduler --authorized
```

`verify --sanitize` builds the frozen source with ASan+UBSan (`-fsanitize=address,undefined -fno-sanitize-recover=all`), runs strategy checks (default `min(count, 1000)` or `--sanitize-count N`), and blocks review approval or release on any compile or runtime failure. Optional `freeze-gates` and `record-gate` bind a versioned `GateManifest` (`verify`, `sanitizer`, `offline_matrix`, `latency`, `live_paired`, `custom`) so `review` and `release` verify every required gate digest generically (falling back to the legacy strategy + paired path when no manifest is frozen). `run-plan` freezes an immutable pre-play cohort digest before the first game reservation, enforces it on resume/evaluate/review/release, and checks `/limits` before starting (opt out with `--skip-limits-check`).

Unattended execution (`--unattended`) is rejected while `cost_meter` is `"unknown"`. For releases, `job.py` prefers `~/.config/codingame/submit-token` over `~/.config/codingame/token`, confirms `GET /me`, verifies the live rules fingerprint and `/limits`, persists pending submit intent before `POST /submissions`, reconciles timeouts via `GET /submissions` before retrying, and verifies exact source readback before completing.

## Phase 3.3e · Automated publishing and hygiene

[publish.py](publish.py) automates handoff snapshot publication and fails closed on privacy leaks before anything is staged:

```sh
python3 -m factory.publish tickets code_royale
python3 -m factory.publish arena code_royale
python3 -m factory.publish paired code_royale CR-004 "$PLAN" "$REPORT"
python3 -m factory.publish job "$JOB"
python3 -m factory.publish paired-summary "$JOB"
python3 -B -m factory.audit "$JOB" --strict-publication
python3 -m factory.publish hygiene --staged
```

`tickets` exports ascending global `seq` history and verifies a clean restore in a temporary SQLite database. `job` exports sanitized paired artifacts and, when a `GateManifest` is frozen, a redacted `{ticket_id}.gates.json` (stripping local report paths while retaining SHA-256 digests). `arena` anonymizes opponent nicknames to `"Opponent"` and refuses to overwrite a newer `submission_id` or a settled snapshot with an in-progress one (unless `--allow-in-progress`). `hygiene` blocks `runs/`, `build/`, `*.sqlite3*`, user-home absolute paths, Bearer tokens, live credentials from `~/.config/codingame/`, and raw replay keys (`frames`/`stdout`/`stderr`) in published JSONs.

## Phase 4.1 · Post-release ingestion and attribution

[observe.py](observe.py) stores compact per-battle metrics keyed by `(product, submission_id, rules)` inside one `runs/factory/telemetry.sqlite3` (never raw frames or nicknames) via each product's `analyze_battle(log, seat)` hook and exports rules-matched cross-release attribution to `products/<product>/history/attribution.json`.

```sh
python3 -m factory.observe status code_royale --save-rules runs/code_royale/rules
python3 -m factory.observe report code_royale --brief --submission-id 42047344
python3 -m factory.observe ingest code_royale
python3 -m factory.observe ingest code_royale --csv products/code_royale/history/42038298.csv --rules "$RULES" --league Bronze
python3 -m factory.observe ingest code_royale --submission-id 42047344 --env-fingerprint "$RULES" --since 2026-12-29T22:01:46.220Z --game-ids-from /path/to/gids.json
python3 -m factory.observe report code_royale --rules "$RULES" --league Gold --write
```

Live ingestion skips already-stored `game_id`s across contexts before requesting `/games/<gid>?format=json`, filters optional `--since`/`--until` UTC half-open intervals `[start, end)`, stops cleanly on low request quota or HTTP 429, migrates legacy single-context databases automatically, and computes `delta_vs_previous` strictly within matching rules fingerprints. The portal renders the published summary in the Arena view.

## Environment connector and global resource scheduler (M4)

[connector.py](connector.py) defines the domain-agnostic `EnvironmentConnector` protocol and the `CodinGameConnector` adapter behind `make_connector("codingame")`. `factory.replay.rules`, `factory.job` (`run_test_game`, `run_paired_plan`, `release`, `reconcile_job` / `reconcile`), and `factory.observe.ingest_live` accept optional `connector=` (and `scheduler=` where external operations are serialized).

[scheduler.py](scheduler.py) coordinates concurrent campaigns sharing an account with a global file lock (`runs/factory/external.lock`) and SQLite ledger (`runs/factory/scheduler.sqlite3`):

```sh
python3 -m factory.scheduler list
python3 -m factory.scheduler reconcile --max-attempts 3
python3 -m factory.scheduler rollback "$PRODUCT_ID" "$ARCHIVE" --sha256 "$SHA" --env-fingerprint "$FINGERPRINT" --authorized
```

Shortages or HTTP 429 raise `QuotaWait` with a retry delay; unresolved mutations block subsequent external calls with `ReconciliationRequired` until `reconcile_pending()` resolves them (or marks them `blocked_manual` after `max_attempts`).

## Cost metering, role isolation, planner and campaign controller (M5–M6)

- **[meter.py](meter.py)**: defines `CostMeter`, the fail-closed `UnknownMeter`, and the SQLite-backed `LedgerCostMeter` (`reserve`, `commit`, `release`). Passing an enforceable meter to `factory.job start --unattended` (`--cost-meter-db`, `--cost-meter-id`, `--cost-unit`, `--cost-cap`) enables bounded unattended jobs while keeping `"unknown"` meters rejected.
- **[dispatch.py](dispatch.py)**: `WorkerDispatcher` enforces role boundaries (`investigator`, `implementer`, `reviewer`, `release_operator`) over workspaces, credentials, sensitive env vars and holdouts, records metered cost, and stamps dispatcher-verified reviewer identity into `JobStore.record_review`. That transaction rejects drift from the initial candidate, gate and paired evidence snapshot.
- **[planner.py](planner.py)**: `TicketPlanner` and `LessonStore` convert structured domain findings (from optional product `diagnose(telemetry_slice, recent_tickets)`) into deduplicated, ranked, lesson-annotated tickets (Phases 4.2 & 5.1).
- **[campaign.py](campaign.py)**: `CampaignStore` and `CampaignController` run the domain-agnostic outer objective state machine (`INIT → DISCOVER_ENV → BOOTSTRAP / OBSERVE / DIAGNOSE → PLAN_TICKET → EXECUTE_JOB → RELEASE`, plus `WAIT_SETTLEMENT`, `WAIT_QUOTA`, `ENV_CHANGED`/`MIGRATION`, `ROLLBACK`, `RECONCILE`) guaranteed to terminate in `{GOAL_REACHED, STOPPED_BUDGET, STOPPED_STAGNATION, BLOCKED_MANUAL}`.

## Inspection, recovery and publication

- [Job status](job.py) and `run-plan --dry-run` use read-only SQLite access. Preview
  validates the plan without creating a work copy or acquiring a lease. Execution checks
  ownership. Use `status "$JOB" --brief` for current in-flight counts and live cost balance.
- For an ambiguous game, inspect pending work. The blocked owner can use offline
  `reconcile-replay JOB_ID OP_ID` on a completed response with a reservation-bound
  digest. Recovery preserves the failed report, reruns identity and adapter checks,
  and records a canonical result. See [pause and recovery](CLI_GOTCHAS.md#pausing-and-recovery).
- [Observation](observe.py) provides live status, settlement polling, per-league
  synchronization and local attribution. Use [campaign checkpoints](campaign.py)
  with an explicit snapshot.
- [Publication](publish.py) generates paired tables by seat, option or opponent membership
  and updates marked README sections. The [auditor](audit.py) regenerates the evidence
  from private artifacts. Add `--strict-publication` to require all applicable exports.
  A consistent job can pass audit before it is ready for release. Check `release_ready`
  and obtain independent authorization. Run without `-O`.

## Offline arena

[arena.py](arena.py) validates local referee results. Its `strict_bot_session` and
`ProcessMonitor` enforce per-turn framing, drain EOF, check exit status and count stderr warnings. Products supply the referee, layouts, opponent implementations, causal checks and qualification policy. The scaffold includes an example `arena/arena_spec.json`.

```sh
python3 -m factory.arena verify-splits proposal.json --ledger spent_splits.json
python3 -m factory.arena check-manifest bot.cpp --seed-file layouts.txt
python3 -m factory.arena score arena_spec.json base.csv candidate.csv --gates gates.json
python3 -m factory.arena leave-family-out arena_spec.json base.csv candidate.csv
python3 -m factory.arena verify-negatives controls.json
```

- **Splits.** A private proposal contains `splits` mapping names to integer lists, optional `excluded`, and optional `bits` (48 for Java-style masks, identity by default). For balance add `counts` by stratum and `strata` mapping decimal seed strings to labels. Verification is read-only. In Python, use `registry = SplitRegistry(path, bits=48)`, `generate_split(size, rng_seed, registry=registry)` and `registry.register(name, seeds)` before use. Supply the same `counts` and `stratum(seed)` classifier to generation and registration. Keep the hashed membership ledger private.
- **Matrix.** `MatrixSpec.load(path, row_validator=...)` expands layout-to-stratum and opponent-to-family maps across all profiles and seats. Freeze `required_families` and `required_strata` to guard group coverage. CSV and dict rows use `spec.columns`, string aliases, integer seats, canonical `score` strings (`0`, `0.5`, `1`), integer scores, positive turns, warning counts and binary faults. Higher score wins by default. Set `score_order` to `lower` or use `custom` with a Python validator. Validators raise or return False on invalid rows. Declare additional `metrics` as `int`, `count` or `flag`. Include both `exposed_turns` (count) and `survived_horizon` (flag) for cohort reports.
- **Artifacts.** Use `compute_cpp_manifest(source, seed_file)` with the actual flags, or check a pinned digest with `check-manifest --expect SHA`. Bind all relevant binaries, referee, spec and split in the run manifest. Pass its digest to `save_matrix_with_sidecar(path, rows, spec, sha)` and `load_verified_matrix(path, spec, sha)`. For cached CSVs supply `--manifests BASE_SHA CAND_SHA` to either comparison command. Use `build_strict`, `build_sanitized`, `check_source_size` and `measure_protocol_latency(binary, sessions, lines=N_or_callable, validate=callback)` on adversarial requests. Each session includes setup in its first request and at least one later turn.
- **Decisions.** `paired_comparison(base, candidate, spec)` reports equal-family scores and 95% paired layout intervals in points per game. Outcome counts and conditional rates describe raw pairs. Freeze `--resamples` and `--rng-seed`. A gates file is a list such as `[{"name":"gain","metric":"overall.lower","op":">","threshold":0,"on_miss":"HOLD"}]`. Use dotted paths such as `family.A.gain` or `leave_family_out.A.lower`. Missing observations fail. Without gates, scoring only reports statistics. Exit codes are 0 for success, 1 for FAIL and 2 for HOLD or invalid input.
- **Controls and privacy.** Save private triples `[fault_name, expected_failed_gates, evaluate_gates(report, gates)]` in a JSON list with `json.dumps(..., default=str)`. Only actual FAIL predicates count. CLI output and `sanitized_json(report)` omit free-form identifiers, list groups and gates in report order and encode exact fractions as strings. Keep the named report private for review.
