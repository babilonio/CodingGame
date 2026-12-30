# Factory-only architecture and campaign plan

[Agent handoff](../HANDOFF.md) · [Specification](SPEC.md) · [Implementation plan and coverage](IMPLEMENTATION_PLAN.md) · [Adapter and CLI guide](README.md)

This document formalizes the strict boundary between the **factory** (`factory/`) and **products** (`products/<slug>/`), defines the domain-agnostic outer **campaign state machine**, specifies the **six contract seams** required to eliminate domain leaks from shared modules, and sets the **M1–M6** implementation sequence.

Everything in this document is intentionally domain-agnostic. Domain rules, physics, simulators, opponent suites, baselines, and candidate algorithms belong exclusively inside product directories produced by workers dispatched through this workflow.

---

## 1. Separation principle: Factory vs. Product

- **Factory (`factory/`)** is the transferable workflow, verification, governance, resource-scheduling, telemetry, and campaign-control engine ([SPEC.md](SPEC.md)). It contains zero domain rules, zero simulation logic, zero opponent logic, and zero strategy heuristics.
- **Product (`products/<slug>/`)** is a disposable domain plugin. Protocol framing, parsers, baselines, candidate sources, local simulators/referees, opponent suites, domain metrics, and improvement hypotheses are **product artifacts created by workers dispatched by the factory**, not factory code.

### Transferability litmus test

> If this code were pointed at a 50,000-file legacy C++ codebase with Jira instead of CodinGame, would the module remain valid unchanged?

If the answer is **no**, the behavior belongs behind a **product adapter** or an **external environment connector** seam rather than inside core factory logic.

### Boundary table

| Concern | Factory owns | Product owns | Current leak to remove |
| --- | --- | --- | --- |
| Turn protocol & I/O framing | Deadline-bound process execution, pipe pumping, flushing, output/stderr caps, shutdown enforcement, latency measurement orchestration | Wire schema, per-turn expected response count, batch parsing, syntax and semantic action validators | Static integer `product.LINES` leaked in [interactive.py](interactive.py), [checks.py](checks.py), [batch.py](batch.py), [arena.py](arena.py), and [cli.py](cli.py) |
| Build, verify & qualification gates | Digest locking, manifest schema, generic gate verdict aggregation, reviewer-signature enforcement, immutable artifact binding | Build recipe specifics, domain checks, local evaluator/referee, opponent families, qualification matrices, gate selection | Hardcoded strategy + paired gate in [job.py](job.py) (`_assert_release_ready`) with no first-class pluggable gate manifest, which forced a product-specific release script for Code Royale CR-015 ([review_release.json](../products/code_royale/experiments/cr015/review_release.json)) |
| Observation & attribution | Idempotent outcome ingestion, quota-safe polling, context-keyed storage, rules-matched deltas, privacy-safe export | Compact outcome metric extraction (`analyze_battle`), optional failure-mode diagnosis (`diagnose`) | `releases` uses `PRIMARY KEY(product, submission_id)` and `_check_rules_consistent_tx()` in [observe.py](observe.py) binds one release to one rules/environment version, forcing manual per-context SQLite DBs ([HANDOFF.md](../HANDOFF.md)) |
| Worker execution & governance | Enforceable cost metering, role/filesystem/credential/holdout isolation, dispatcher-stamped actor identity, unattended admission checks | Candidate diffs, tests, domain review analysis | `DEFAULT_BUDGET` defaults to `cost_meter: "unknown"` and `unattended_allowed: False` in [job.py](job.py); [tickets.py](tickets.py) starts no worker; reviewer independence relies on self-reported `--actor` strings ([SPEC.md](SPEC.md)) |
| Planning & next-step synthesis | Objective tracking, ticket prioritization, deduplication, lesson retrieval, stagnation detection, retry routing | Domain failure clustering, concrete hypotheses, acceptance criteria content | Ticket creation is manual; Phase 4.2 (`Generate and prioritize tickets from evidence`) is unimplemented ([IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)) |
| External platform & account resources | Generic connector protocol, global cross-campaign lock, quota-window backoff, durable intent/reconciliation, policy-gated rollback | Product identifier mapping, environment-specific option formatting | Platform REST endpoints are embedded across [replay.py](replay.py), [job.py](job.py), and [observe.py](observe.py); locking is per-ticket only; reconciliation and rollback are manual |

---

## 2. Three-layer durable execution hierarchy

All persistent factory state under `runs/factory/` separates into three durable SQLite-backed layers:

| Layer | Module | Responsibility | Primary state owned |
| --- | --- | --- | --- |
| **1 · Campaign** | `factory/campaign.py` (new) | Long-lived objective loop driving one product toward a machine-readable `goal_predicate` across environment changes until success or a bounded terminal stop | `campaign_id`, `product`, `objective_spec`, `env_fingerprint`, `active_artifact`, `cumulative_budget`, `state`, `stop_policy`, `stop_reason` |
| **2 · Ticket** | [tickets.py](tickets.py) (existing, extended) | Unit of planned product work with typed `kind` (`bootstrap` \| `improvement` \| `migration` \| `remediation`), priority `P1–P3`, structured evidence, and machine-readable acceptance criteria | `tickets`, append-only `events` timeline, queue ownership |
| **3 · Job** | [job.py](job.py) (existing, extended) | Single bounded, crash-safe execution attempt for one ticket: candidate freeze, pluggable gate verification, independent review, idempotent release, and exact readback | `jobs`, `job_events`, `external_ops` |

Every piece of domain engineering — initial product onboarding, protocol parser, baseline implementation, local evaluator/simulator, migration after an environment change, and iterative quality improvements — enters the system as a typed **Ticket** (Layer 2) executed through a bounded **Job** (Layer 3) under a **Campaign** (Layer 1).

---

## 3. Domain-agnostic campaign state machine

```mermaid
flowchart TD
    INIT["INIT"] --> DISCOVER["DISCOVER_ENV"]
    DISCOVER -->|"missing adapter, baseline or evaluator"| BOOTSTRAP["BOOTSTRAP (bootstrap tickets)"]
    DISCOVER -->|"active release exists"| OBSERVE["OBSERVE"]
    DISCOVER -->|"ready for first candidate"| DIAGNOSE["DIAGNOSE"]

    BOOTSTRAP -->|"readiness gates pass"| DIAGNOSE
    BOOTSTRAP -->|"budget exhausted"| STOP_BUDGET["STOPPED_BUDGET"]
    BOOTSTRAP -->|"unrecoverable ambiguity"| BLOCKED["BLOCKED_MANUAL"]

    OBSERVE -->|"goal_predicate SATISFIED and settled"| GOAL["GOAL_REACHED"]
    OBSERVE -->|"env_fingerprint changed"| ENV_CHANGED["ENV_CHANGED"]
    OBSERVE -->|"settlement incomplete"| WAIT_SETTLE["WAIT_SETTLEMENT"]
    OBSERVE -->|"regression breaches rollback_policy"| ROLLBACK["ROLLBACK"]
    OBSERVE -->|"needs improvement"| DIAGNOSE

    WAIT_SETTLE -->|"backoff elapsed"| OBSERVE
    WAIT_SETTLE -->|"wait timeout or budget exhausted"| STOP_BUDGET

    ENV_CHANGED -->|"contracts/evaluator invalidated"| MIGRATE["MIGRATION (migration tickets)"]
    ENV_CHANGED -->|"contracts still compatible"| OBSERVE
    MIGRATE -->|"refresh gates pass"| OBSERVE
    MIGRATE -->|"budget exhausted"| STOP_BUDGET

    ROLLBACK -->|"prior artifact restored and verified"| DIAGNOSE
    ROLLBACK -->|"ambiguous external op"| RECONCILE["RECONCILE"]

    DIAGNOSE -->|"stagnation limit exceeded"| STOP_STAG["STOPPED_STAGNATION"]
    DIAGNOSE -->|"prioritized finding"| PLAN["PLAN_TICKET"]

    PLAN --> EXECUTE["EXECUTE_JOB (Layers 2 and 3)"]
    EXECUTE -->|"approved and release_authorized"| RELEASE["RELEASE (serialized)"]
    EXECUTE -->|"FAIL / HOLD / INCONCLUSIVE / changes_requested"| DIAGNOSE
    EXECUTE -->|"quota exhausted"| WAIT_QUOTA["WAIT_QUOTA"]
    EXECUTE -->|"reconcile_required"| RECONCILE
    EXECUTE -->|"cumulative budget exhausted"| STOP_BUDGET

    WAIT_QUOTA -->|"reset window elapsed"| EXECUTE
    WAIT_QUOTA -->|"budget exhausted"| STOP_BUDGET

    RECONCILE -->|"outcome resolved"| OBSERVE
    RECONCILE -->|"still ambiguous after bound"| BLOCKED

    RELEASE -->|"intent, submit, readback, publish"| OBSERVE
    RELEASE -->|"ambiguous submit"| RECONCILE
    RELEASE -->|"quota exhausted"| WAIT_QUOTA
```

### State transition summary

| State | Trigger / Action | Outgoing transitions |
| --- | --- | --- |
| `INIT` | Persist validated `CampaignObjective` and initial cumulative budget ledger | `DISCOVER_ENV` |
| `DISCOVER_ENV` | Connector probes external environment; records `env_fingerprint`, active artifact, and quotas | `BOOTSTRAP`, `OBSERVE`, or `DIAGNOSE` |
| `BOOTSTRAP` | Dispatch `bootstrap` tickets through Layers 2 & 3 until product-readiness gates pass | `DIAGNOSE`, `STOPPED_BUDGET`, or `BLOCKED_MANUAL` |
| `OBSERVE` | Ingest context-keyed outcomes and evaluate `goal_predicate`, settlement status, `env_fingerprint`, and `rollback_policy` | `GOAL_REACHED`, `ENV_CHANGED`, `WAIT_SETTLEMENT`, `ROLLBACK`, or `DIAGNOSE` |
| `WAIT_SETTLEMENT` | Sleep/yield under bounded backoff until external evaluation settles | `OBSERVE` or `STOPPED_BUDGET` |
| `ENV_CHANGED` | Freeze prior telemetry slice, re-probe compatibility, and decide whether contracts/evaluators require refresh | `OBSERVE` (compatible) or `MIGRATION` via `migration` ticket |
| `ROLLBACK` | Re-release archived prior verified artifact through the idempotent release path with readback check | `DIAGNOSE` or `RECONCILE` |
| `DIAGNOSE` | Run optional product `diagnose()` hook, retrieve relevant lessons (Phase 5.1), and check consecutive non-improving cycles | `PLAN_TICKET` or `STOPPED_STAGNATION` |
| `PLAN_TICKET` | Deduplicate, rank, validate, and enqueue a typed ticket in [tickets.py](tickets.py) | `EXECUTE_JOB` |
| `EXECUTE_JOB` | Claim ticket, dispatch isolated implementer, evaluate frozen `GateManifest`, dispatch independent reviewer | `RELEASE`, `DIAGNOSE` (preserving negative evidence and retiring spent splits), `WAIT_QUOTA`, `RECONCILE`, or `STOPPED_BUDGET` |
| `WAIT_QUOTA` | Yield across all competing work until the blocking quota window resets | `EXECUTE_JOB` or `STOPPED_BUDGET` |
| `RECONCILE` | Bounded idempotent reconciliation of pending external operations before any retry | `OBSERVE` or `BLOCKED_MANUAL` |
| `RELEASE` | Acquire global external lock, verify quota/rules/gates, persist intent, submit once, reconcile, verify exact readback, publish snapshot | `OBSERVE`, `RECONCILE`, or `WAIT_QUOTA` |
| Terminal states | Immutable final status with recorded `stop_reason` and artifact index | `{GOAL_REACHED, STOPPED_BUDGET, STOPPED_STAGNATION, BLOCKED_MANUAL}` |

### Machine-readable `CampaignObjective` contract

A single goal prompt compiles into a bounded objective record — never an open-ended promise. Every campaign is guaranteed to terminate in `{GOAL_REACHED, STOPPED_BUDGET, STOPPED_STAGNATION, BLOCKED_MANUAL}`.

```json
{
  "campaign_id": "camp-example-001",
  "product": "<product_slug>",
  "connector": "codingame",
  "goal_predicate": {
    "target_metric": "tier",
    "operator": ">=",
    "target_value": "<target_tier>",
    "require_settled": true,
    "min_settled_samples": 0
  },
  "budgets": {
    "cost_meter": "<enforceable_meter_id>",
    "max_cost_units": 0,
    "max_wall_seconds": 0,
    "max_tickets": 0,
    "max_external_evals": 0,
    "max_releases": 0,
    "max_stagnant_cycles": 0
  },
  "authority": {
    "release_authorized": false,
    "rollback_authorized": false
  },
  "stop_policy": {
    "on_budget": "STOPPED_BUDGET",
    "on_stagnation": "STOPPED_STAGNATION",
    "on_ambiguity": "BLOCKED_MANUAL"
  }
}
```

`require_settled` explicitly separates a transient threshold crossing from a confirmed, settled terminal result.

---

## 4. The six factory-only contract seams

### Seam 1 · Protocol framing adapter (`ProtocolAdapter`)

- **Current leak**: Shared harness modules assume a fixed integer `product.LINES` per turn:
  - [interactive.py](interactive.py) (`interact(..., lines=...)`)
  - [checks.py](checks.py) (`_session` passing `lines=product.LINES`)
  - [arena.py](arena.py) (`measure_protocol_latency(..., lines=...)`)
  - [batch.py](batch.py) (`_measure` calling `product.responses(output, length)` with turn count only)
  - [cli.py](cli.py) (`probe` and `case` calling `product.responses(...)`)
- **Target interface**:
  - `interact()` and `measure_protocol_latency()` accept `lines: int | Callable[[int, str], int]`, resolved per turn from the turn index and request payload (or an adapter helper `expected_lines(turn_index, turn, geometry) -> int`).
  - `batch.py` and `cli.py` accept an optional adapter method `parse_batch(output, turns, geometry)` for variable-arity transcripts, falling back to legacy `responses(output, len(turns))` when `LINES` is a constant `int`.
- **Invariants**:
  - Expected line count must resolve to a positive integer on every turn before pipe reading completes.
  - Per-turn timeouts, output byte caps, stderr caps, and shutdown checks remain factory-owned.
- **Backward compatibility**: Existing products defining `LINES: int` and `responses(output, count)` require zero changes.

### Seam 2 · Pluggable versioned gate bundles (`GateManifest` & `EvidenceRecord`)

- **Current leak**: `JobStore._assert_release_ready()` in [job.py](job.py) hardcodes legacy `strategy_check` plus a single paired screen, only validates `sanitizer_check` when present, and cannot enforce product-declared offline qualification, latency, or parity gates. When intentional product behavior diverged from legacy fixtures, Code Royale CR-015 had to bypass `factory.job` with a custom release script ([review_release.json](../products/code_royale/experiments/cr015/review_release.json)).
- **Target interface**:
  - Each job freezes a versioned `GateManifest`:
    ```json
    {
      "manifest_version": 1,
      "env_fingerprint": "<env_fingerprint>",
      "gates": [
        {
          "gate_id": "<id>",
          "kind": "verify|sanitizer|offline_matrix|latency|live_paired|custom",
          "required": true,
          "runner": "<module_or_entrypoint>",
          "config_sha256": "<sha256>"
        }
      ]
    }
    ```
  - Every gate emits a digest-bound `GateResult`:
    `{gate_id, verdict: "PASS"|"FAIL"|"HOLD"|"INCONCLUSIVE", candidate_source_sha256, candidate_binary_sha256, env_fingerprint, report_sha256}`.
  - `_assert_release_ready()` checks generically:
    1. Every `required: true` gate in the frozen manifest has a `PASS` result matching the exact frozen `candidate_source_sha256`, `candidate_binary_sha256`, and `env_fingerprint`.
    2. Independent reviewer approval binds `(candidate_source_sha256, candidate_binary_sha256, gate_manifest_sha256, gate_result_digests)` with `reviewer not in implementers`.
- **Invariants**:
  - Changing the manifest, source, binary, or `env_fingerprint` invalidates prior gate results and prior reviewer approvals.
  - A missing required gate result fails closed; non-`PASS` verdicts never advance release.
- **Backward compatibility**: Jobs started without an explicit `GateManifest` synthesize the default built-in bundle (`strategy`, optional `sanitizer`, `preplay_paired`).

### Seam 3 · Context-keyed telemetry store ([observe.py](observe.py))

- **Current leak**: The `releases` table uses `PRIMARY KEY(product, submission_id)` and `_check_rules_consistent_tx()` in [observe.py](observe.py) rejects observations from a second rules/environment version for the same release. Crossing environments therefore required manually splitting separate SQLite databases by transition timestamp ([HANDOFF.md](../HANDOFF.md)).
- **Target interface**:
  - Key release slices by `(product, submission_id, env_fingerprint)` with optional `interval_start_utc` and `interval_end_utc` boundaries.
  - Store `env_fingerprint` on every ingested outcome row (`battles`).
  - Compute cross-release deltas (`delta_vs_previous`) strictly within matching `env_fingerprint` slices inside a single `runs/factory/telemetry.sqlite3`.
  - Apply an idempotent schema migration when opening legacy single-key databases.
- **Invariants**:
  - Re-ingesting identical outcome IDs remains a no-op.
  - Metrics from incompatible `env_fingerprint` values are never pooled into one summary or delta.
- **Backward compatibility**: Legacy CLI invocations and exported snapshot schemas remain supported via explicit `env_fingerprint` defaulting and backward-compatible views.

### Seam 4 · Enforceable cost meter & role-isolated worker dispatcher (`factory/meter.py`, `factory/dispatch.py`)

- **Current leak**: `DEFAULT_BUDGET` hardcodes `"cost_meter": "unknown"` and `"unattended_allowed": False` in [job.py](job.py); [tickets.py](tickets.py) updates queue state without launching workers; actor independence relies on self-reported `--actor` strings ([SPEC.md](SPEC.md)).
- **Target interface**:
  - `CostMeter` protocol:
    - `meter_id: str`
    - `unit: str` (e.g., `usd_cents`, `tokens`, `worker_turns`)
    - `cap: int`
    - `remaining() -> int`
    - `reserve(estimate: int) -> str`
    - `commit(reservation_id: str, actual: int) -> None`
    - `is_enforceable() -> bool`
  - `JobStore.start(..., unattended=True)` succeeds **if and only if** an enforceable `CostMeter` is attached and has positive remaining budget.
  - `WorkerDispatcher` defines four isolated role profiles:
    - `investigator`: read-only telemetry and public fixtures; no credentials, no release privileges.
    - `implementer`: isolated worktree/checkout; zero external credentials, zero private holdout paths, zero release privileges.
    - `reviewer`: read-only view of frozen diff and gate evidence; dispatcher stamps verified actor/provider identity into `job_events` (ignoring worker-supplied actor strings).
    - `release_operator`: deterministic non-LLM step granted release credentials solely after `_assert_release_ready()` passes.
- **Invariants**:
  - Fail closed whenever `is_enforceable()` is `False` or `remaining() <= 0`.
  - Implementer and reviewer identities cannot overlap under dispatcher attestation.
- **Backward compatibility**: Manual interactive job runs remain usable when `unattended=False`, preserving existing CLI behavior.

### Seam 5 · Domain-agnostic evidence-to-ticket synthesizer (`factory/planner.py`)

- **Current leak**: Observation stops at aggregate summaries; Phase 4.2 (`Generate and prioritize tickets from evidence`) is planned ([IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)).
- **Target interface**:
  - Products optionally expose a read-only `diagnose(telemetry_slice, recent_tickets) -> list[Finding]`, returning structured records:
    `{finding_id, category, severity, frequency, sample_ids, summary, suggested_acceptance}`.
  - `factory/planner.py` ranks findings using domain-agnostic scoring, deduplicates against open and recent tickets, attaches matching reviewed lessons (Phase 5.1), increments/resets stagnation counters, and emits validated entries through `tickets.validate()` into `runs/factory/tickets.sqlite3`.
- **Invariants**:
  - Planner code never branches on product names or domain-specific metric keys.
  - Negative findings and exhausted approaches persist so the planner does not loop indefinitely on the same dead-end hypothesis.
- **Backward compatibility**: Products without a `diagnose()` hook continue using manual ticket creation and queue management unchanged.

### Seam 6 · External environment connector & account-wide resource scheduler (`factory/connector.py`, `factory/scheduler.py`)

- **Current leak**: Platform REST paths are embedded directly across [replay.py](replay.py), [job.py](job.py), and [observe.py](observe.py); exclusive locking is per-ticket only (no global serialization across concurrent campaigns sharing one account quota); pending-op reconciliation and rollback require manual steps.
- **Target interface**:
  - `EnvironmentConnector` protocol:
    - `whoami()`
    - `get_env(product_id)`
    - `get_limits(product_id)`
    - `list_targets(product_id)`
    - `run_eval(product_id, payload)`
    - `submit_artifact(product_id, artifact)`
    - `readback_artifact(product_id, release_id)`
    - `list_outcomes(product_id, cursor)`
    - `fetch_outcome(outcome_id)`
  - Ship `CodinGameConnector` as the first concrete implementation; future enterprise environments (e.g., Git/CI/Jira) implement the same protocol.
  - `ResourceScheduler` owns a global account lock (`runs/factory/external.lock`) plus an SQLite `account_ops` ledger enforcing:
    - single-in-flight external evaluation across all active campaigns sharing an account;
    - quota-window inspection and `WAIT_QUOTA` backoff;
    - bounded idempotent reconciliation of `reconcile_required` operations before any retry;
    - policy-gated `rollback()` restoring an archived prior verified artifact with exact readback verification.
- **Invariants**:
  - No external mutating request executes without a pre-persisted intent record under the global lock.
  - Ambiguous outcomes never trigger blind resubmission; exceeding the reconciliation bound transitions to `BLOCKED_MANUAL`.
- **Backward compatibility**: Existing `factory.replay`, `factory.job`, and `factory.observe` CLIs delegate through `CodinGameConnector` without changing offline behavior.

---

## 5. Staged implementation roadmap (M1–M6)

Each milestone is strictly domain-agnostic, independently testable offline with zero real network calls, and leaves existing products green.

| Milestone | Scope / Files | Exit check (offline) |
| --- | --- | --- |
| **M1 · Protocol framing seam** | [interactive.py](interactive.py), [checks.py](checks.py), [batch.py](batch.py), [arena.py](arena.py), [cli.py](cli.py), [scaffold.py](scaffold.py) | Synthetic variable-arity mock product passes interactive, batch, latency, and strategy tests; `make check-all` remains green on all existing products. |
| **M2 · Context-keyed telemetry** | [observe.py](observe.py), [publish.py](publish.py) | Single release ingesting outcomes across two distinct `env_fingerprint`s in one SQLite store yields isolated per-context attributions; migration test and existing `test_observe.py` pass. |
| **M3 · Pluggable gate bundles** | [job.py](job.py), [publish.py](publish.py) | Mock product declaring a custom multi-gate bundle (offline matrix + sanitizer + latency + live paired) passes when all required digests match and fails closed on any missing/mismatched gate through `JobStore.release()` with no custom release script; legacy jobs and `test_job.py` stay green. |
| **M4 · Connector & global scheduler** | `factory/connector.py`, `factory/scheduler.py`, refactoring [replay.py](replay.py), [job.py](job.py), [observe.py](observe.py) | Two simulated campaigns contending on a mocked shared quota serialize cleanly; simulated timeout-after-submit reconciles automatically; policy-triggered rollback verifies byte-for-byte readback. |
| **M5 · Cost meter & role-isolated dispatcher** | `factory/meter.py`, `factory/dispatch.py`, [job.py](job.py) | `start --unattended` still fails closed without an enforceable meter, succeeds with a bounded meter, blocks implementer access to credentials and holdouts, and records dispatcher-verified reviewer identity. |
| **M6 · Campaign controller & ticket synthesizer** | `factory/campaign.py`, `factory/planner.py` | Deterministic offline simulation drives a mock product end-to-end through `DISCOVER_ENV → BOOTSTRAP → DIAGNOSE → PLAN_TICKET → EXECUTE_JOB → RELEASE → OBSERVE → ENV_CHANGED → ... → GOAL_REACHED`, plus verified `STOPPED_BUDGET`, `STOPPED_STAGNATION`, and `BLOCKED_MANUAL` terminations. |

Dependency order: **M1**, **M2**, and **M3** are independent and can land in parallel or sequentially; **M4** builds cleanly alongside M2/M3; **M5** builds on M3/M4; **M6** integrates M1–M5 into the outer loop.

---

## 6. Guardrails and non-goals

- **No domain logic in `factory/`**: Never add game rules, physics, simulators, opponent heuristics, or product-specific branching inside shared factory modules.
- **Preserve offline reproducibility**: Keep `make check-all`, unit tests, and archived releases reproducible without network access or credentials.
- **Keep coverage tracking synchronized**: Leave [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)'s 22-row coverage table aligned with `docs/factory-atlas/data.js` whenever milestone statuses change (enforced by [test_factory_atlas.py](tests/test_factory_atlas.py)).
- **Fail closed by default**: Keep unattended runs disabled without an enforceable cost meter, keep release authorization explicit, preserve negative evidence, and never auto-retry ambiguous external mutations.
- **Privacy & hygiene**: Keep `runs/`, `build/`, tokens, private fixtures, raw logs, and absolute home paths out of tracked files (`python3 -m factory.publish hygiene --staged`).
