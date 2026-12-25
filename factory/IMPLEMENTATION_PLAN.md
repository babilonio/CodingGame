# Implementation plan and coverage

[Agent handoff](../HANDOFF.md) · [Factory specification](SPEC.md) · [Project history](portal/public/story.md)

**Current position after CR-004, CR-005, Factory Atlas, Phase 3.3e and Phase 4.1** — Phases 0–2 are operational for two products. Phase 3 now includes a durable ticket queue, five end-to-end reviewed releases (`TF-001` in Troll Farm; `CR-002`, `CR-003`, `CR-004` and `CR-005` in Code Royale), a hardened bounded single-ticket job runner ([job.py](job.py)) with pre-play cohort freeze, quota pre-check and optional ASan/UBSan verification, automated publication/hygiene tooling ([publish.py](publish.py)), and the offline interactive [Factory Atlas](../docs/factory-atlas/index.html). Phase 4.1 provides idempotent post-release battle ingestion and rules-matched cross-release attribution ([observe.py](observe.py)), archived across four settled Code Royale Bronze releases (`42038298`, `42047344`, `42051591`, `42109113`).

## Coverage matrix

This assessment splits the original seven phases into **22 verifiable outcomes**. **16 are complete, 3 partial and 3 planned.** Complete means demonstrated for the stated scope. Partial means an executable component or recorded manual process exists but the stated outcome has missing pieces. Planned means the capability has no working implementation. Each row counts once. These counts measure capability coverage, with no weighting for engineering effort. They do not measure test line coverage or predict remaining time.

| ID | Outcome | Status | Evidence or missing work |
| --- | --- | --- | --- |
| 0.1 | Reproducible checkout and build | Complete | [Makefile](../Makefile), C++17 and Python standard library. Both products build from a clean clone. |
| 0.2 | Separate legacy, factory and products | Complete | [Folder map](../README.md) and [adapter interface](README.md#add-a-product). Two products share the tools. |
| 1.1 | Execute and compare programs | Complete | [Runner](runner.py) and [batch benchmark](batch.py) preserve decisions and timings. |
| 1.2 | Reproduce and inspect decisions | Complete | [CLI](cli.py) supports cases, seeded batches, probes and historical targets. |
| 1.3 | Request and validate individual test replays | Complete | [Replay client](replay.py), [Silver referee evidence](../products/troll_farm/referee.md). Targets must be eligible. |
| 2.1 | Enforce per-turn communication | Complete | [FACT-001](https://github.com/babilonio/CodingGame/commit/91edfcd), [interactive tests](tests/test_interactive.py). |
| 2.2 | Separate port parity and strategy checks | Complete | [FACT-002](https://github.com/babilonio/CodingGame/commit/60164f7), [checks](checks.py), independent product contracts and multi-turn scenarios. |
| 2.3 | Challenge checks with mutations and private cases | Complete | [Mutations](mutations.py), [private fixtures](holdout.py) and [review history](portal/public/story.md). Private cases are supplied separately. |
| 2.4 | Screen paired evidence offline | Complete | [FACT-003](https://github.com/babilonio/CodingGame/commit/5d20977), [paired tests](../products/code_royale/tests/test_paired.py) and [real results](../products/troll_farm/experiments/TF-001.paired.json). |
| 3.1 | Durable work queue, portal and restart history | Complete | [Tickets](tickets.py), [portal](portal/README.md), [restore tests](tests/test_tickets.py). One local queue per checkout. |
| 3.2 | Demonstrate one end-to-end reviewed release | Complete | [TF-001](../products/troll_farm/experiments/TF-001.md) reached ranked submission 42045743. Coordination and submission were manual. |
| 3.3a | Automatically claim, execute and resume a job | Complete | [job.py](job.py) and [test_job.py](tests/test_job.py) add separate SQLite job state, exclusive claims (including blocked-job guards), leases, heartbeats, pending-op reconciliation and resume; exercised live on CR-002 (`job-1797717708272357709`). |
| 3.3b | Dispatch independent implementation and review agents | Partial | [job.py](job.py) enforces `reviewer != actor` and `reviewer != frozen_by` and binds review to frozen candidate/manifest digests; independent read-only reviewers audited CR-002 and `job.py`. No unattended dispatcher yet. |
| 3.3c | Evaluate the frozen candidate throughout the pipeline | Complete | [job.py](job.py) freezes source and binary SHA-256 digests, logs an immutable pre-play paired cohort digest, runs strategy verification with optional ASan/UBSan gating (`--sanitize`), executes quota-checked alternating paired plans, and enforces matching digests before review and release; tested in [test_job.py](tests/test_job.py). |
| 3.3d | Enforce objective budgets and stop limits | Complete | [job.py](job.py) enforces atomic attempt, elapsed-time, game and submit reservations in SQLite, pre-play `/limits` quota checks, explicit stop requests, and fail-closed refusal of unattended runs when `cost_meter` is `"unknown"`. Verified concurrently in [test_job.py](tests/test_job.py) and live on CR-002/CR-003. |
| 3.3e | Release, reconcile and publish automatically | Complete | [job.py](job.py) automates `GET /me`, rules/quota checks, pre-submit intent, timeout reconciliation and byte-for-byte readback (proven on `42047344` and `42051591`). [publish.py](publish.py) automates ticket history export with clean-SQLite restore verification, redacted paired/plan publication, anonymized arena snapshots with overwrite guards, and staged hygiene checks ([test_publish.py](tests/test_publish.py)). |
| 4.1 | Collect and attribute post-release evidence | Complete | [observe.py](observe.py) idempotently ingests live battles, archived game IDs and historical CSVs into `runs/factory/telemetry.sqlite3` via product `analyze_battle` hooks ([Code Royale](../products/code_royale/adapter.py), [Troll Farm](../products/troll_farm/adapter.py)) with rate-limit stops, rules-matched cross-release deltas and anonymized JSON export ([test_observe.py](tests/test_observe.py), [attribution.json](../products/code_royale/history/attribution.json)). |
| 4.2 | Generate and prioritize tickets from evidence | Planned | Current [Code Royale](../products/code_royale/tickets.json) and [Troll Farm](../products/troll_farm/tickets.json) tickets were written manually. |
| 5.1 | Retrieve reviewed lessons for new work | Partial | Notes, tests and reports preserve decisions. No retrieval by context, provenance or rules version. |
| 5.2 | Generate, test and retire reusable skills | Planned | Requires a review process and independent examples. |
| 6.1 | Measure factory effectiveness per ticket | Partial | Run durations, results and ticket timestamps exist. Agent spend, interventions and review effectiveness are missing. |
| 6.2 | Compare and improve factory configurations | Planned | No controlled comparisons of agent roles, models, context strategies or workflows. |

## Next delivery sequence

These are proposed work packages. [CR-004](../products/code_royale/experiments/CR-004.md) (`42109100`/`42109113`) and [CR-005](../products/code_royale/experiments/CR-005.md) (`42109365`) are complete; [TF-002](../products/troll_farm/tickets.json) is queued. The matrix IDs do not create new queue entries. Keep the next iteration small enough to validate on one product before expanding.

### 1. Establish the Code Royale case

**First deliverable** — A CR-002 investigation report and a reproducing test, or a documented reason to stop. Completed in the [CR-002 report](../products/code_royale/experiments/CR-002.md). Record both early losses and comparable wins, initial HP, first contact, orders and threat distances. Include what would disprove the proposed cause. Preserve a separate evaluation sample.

**Exit check** — Another engineer can reproduce a bad decision from the recorded inputs or identify the exact missing evidence. A negative result is acceptable. A league promotion remains a product objective, independent of this investigation.

### 2. Implement one bounded job before a scheduler — 3.3a and 3.3d

- Extend [tickets.py](tickets.py) with a run identity distinct from the ticket ID, immutable base SHA, claimed actor, stage, attempt, timestamps and artifact references. Keep ticket state and execution state separate. Reuse SQLite transactions.
- Add a one-job entry point under `factory/` with an offline dry run. Admit work only within the configured maximum attempts, elapsed time, games, submissions and any measurable inference ceiling. Reserve capacity before external calls. Record actual use and remaining limits afterward.
- Persist an interruption and resolve it explicitly. An expired claim must not cause a second external action. A stop request prevents new work while preserving evidence. Decide whether to retry a local stage, wait for an outstanding game or block for missing information.

**Exit check** — Two workers racing for one ticket yield one owner. Kill and restart after every stage. Assert no duplicate game or release, no budget overrun in simulated concurrent calls and a visible reason for every stop. Verify an exhausted budget, missing cost meter and unavailable credential independently.

The previously discussed 20% of a five-hour Codex allowance is a preference. There is no verified percentage meter here. Never convert that percentage into an invented dollar amount. If a hard limit cannot be measured, report that constraint and keep unattended execution disabled until an enforceable alternative is agreed.

### 3. Assign roles and bind evidence to artifacts — 3.3b and 3.3c

| Role | Receives | Produces |
| --- | --- | --- |
| Coordinator | Objective, ticket, policy, budget and base revision | Claim, stage decisions, evidence index, stop reason and cost record |
| Investigator | Rules, examples and diagnostic logs | Reproduction, alternatives, counterexamples and proposed acceptance plan |
| Implementer | Approved scope, public tests and isolated source copy | Candidate diff, source and executable digests, build recipe and change rationale |
| Independent validator | Frozen artifact, reviewer-owned cases, protocol and comparison plan | Check reports, fresh pairs, adverse cases and reproducible verdict |
| Reviewer | Diff, ticket, evidence and known limitations | Findings by severity, test of alternative explanations and recommendation |
| Release operator | Reviewed source identity, target account, prior release and limits | Submission receipt, source readback, observed results and follow-up |

Start with a coordinator and separate implementer and reviewer assignments. Deterministic tooling can perform validation and release checks. Add more roles only if they improve a measured outcome. Give agents relevant code and specifications progressively. Keep private cases and release credentials outside the implementer's environment.

**Exit check** — A different executable, edited expected answer, reused replay ID, mismatched rule fingerprint or missing reviewer result cannot become a pass. Independently catch a seeded defect. Demonstrate a valid intentional departure from Python that passes strategy checks. Show the exact candidate revision and every stage in the portal.

### 4. Reconcile a ranked release and Git publication — 3.3e

Build an operator around the [release procedure](SPEC.md#validation-and-release). Separate permission, quality and service quota. Persist intent before submitting. Read the current submission and verify its source digest before retrying uncertain requests. Preserve the previous source for recovery. Record the ticket decision, reviewed verdict, source, service receipt, confirmed revision and links to outcomes.

**Exit check** — Simulate a timeout after the service accepts a release, a quota rejection, a source mismatch and a league change. None should result in blind resubmission. Verify that a fresh clone displays the new ticket status and linked runs without private files. Prove the workflow first with CR-002 if it merits release, then exercise the same interfaces on TF-002. Never manufacture a release to satisfy a factory test.

### 5. Close the feedback loop — Phases 4 to 6

| Phase | Deliverable | Acceptance experiment |
| --- | --- | --- |
| 4 · Planning | Ingest completed battles by product, release, rule version and game ID. Classify faults, group recurring failure modes and propose tickets with supporting and contrary examples. Prioritize impact, confidence, regression risk and cost. | Reprocess the same data twice without duplicates. Revisit CR-001 and explain why the rare synthetic symptom did not justify the original proposal. Distinguish a hypothesis from a causal finding. |
| 5 · Learning | Store reviewed findings with scope, source, date, conditions, counterexamples, expiry and superseding evidence. Retrieve relevant lessons at investigation time. Trial generated guidance against unseen cases. | Retrieve the missing-flush lesson for a new adapter. Invalidate outdated league advice after promotion. Reject a plausible but false reviewer expectation with independent evidence. |
| 6 · Optimization | Compare solo and multi-agent workflows, specialization, context isolation, model choice, reasoning effort and parallel work under equivalent budgets. Keep a reproducible baseline configuration and a way to revert. | Predeclare tasks and pass criteria, compare cost and quality on held-out work, and reject cheaper configurations that miss critical defects. Test proposed changes to the factory using a separate fixed evaluator. |

Discuss a large orchestration framework before adopting one. The eventual enterprise pilot should use a bounded legacy C++ change, an issue-tracker adapter, the existing build and QA gates, and explicit deployment authority for that environment. CodinGame authorization does not transfer.

## Metrics to report separately

| Dimension | Metrics | Availability today |
| --- | --- | --- |
| Product performance | Win/draw/loss counts, rating, league and promotion, boss gap, paired gain by opponent and seat | Arena and paired reports. Rank is time-dependent and opponent mixes vary. |
| Product safety and behavior | Faults, invalid actions, turn latency, early queen deaths, HP, blocked streaks, delivered items and regressions | Selected contract, timing and game-specific reports. Full state may require diagnostic replays. |
| Factory throughput and cost | Time from claim to decision, completion rate, human interventions, tokens and cost per ticket, cost per accepted improvement | Events and checks give some timings. Model and intervention accounting must be added. |
| Factory quality and learning | Seeded defects caught, review false alarms, escaped regressions, disproved hypotheses, repeated errors, lesson reuse and model results by task | Mutation trials and individual examples only. Define denominators and collect comparable runs before drawing trends. |

## Keeping the assessment current

After each milestone, update the row, link the test or report proving the exit check and recalculate the counts. Move a partial row to complete only once its missing behavior has run successfully. If a requirement changes, retain the previous decision and explain which new evidence invalidated it. Update [HANDOFF.md](../HANDOFF.md) when the active ticket, release, command or operational constraint changes.
