# Product Implementation Contracts

Disclosed reference for product adapters, experiments, and review barriers. Consult this file when wiring `gates.json`, `plan.json`, latency checks, publication exports, or product-local SQLite databases. Authoritative validation lives in the linked factory modules.

## 1. Gate Manifest (`gates.json`)

Validated by [`factory.job._validate_gate_manifest`](job.py).

- Required top-level keys: `manifest_version` (`1`), `env_fingerprint` (`"<Tier>:<64-hex-sha256>"`), `gates` (non-empty list).
- Each gate entry requires: `gate_id` (unique non-empty string), `kind`, `required` (bool), `runner` (non-empty string), optional `config_sha256` (64-hex string).
- Supported `kind` values: `verify`, `sanitizer`, `offline_matrix`, `latency`, `live_paired`, `custom`.
- Changing `gates.json` changes `gate_manifest_sha256` and clears prior `gate_results` on re-freeze; re-record offline gates against the new digest.
- `live_paired` gates are recorded automatically by `factory.job run-plan` (never via `record-gate`).

## 2. Paired Live Plan (`plan.json`)

Validated by [`factory.paired`](paired.py) and [`factory.job`](job.py).

- Required top-level keys: `rules` (`"<Tier>:<64-hex-sha256>"`), `baseline_sha256`, `candidate_sha256` (distinct from baseline), `min_pairs` (`>= 1`), `min_gain` (`> 0`), `pairs` (non-empty list).
- Each pair requires: unique positive `game_id`, either legacy `"opponent": <int>` (`P=2`, `seat in (0, 1)`) OR `"opponents": [<int>, ...]` (`P = len(opponents) + 1 >= 2`, `seat in 0..P-1`, ordered by ascending non-own seat index), `options` (non-empty exact string sent to the API), and `scores` (`P` finite numbers).
- Optional `expected_options`: exact multiline string returned by the referee when the server deterministically reorders or expands submitted `options` (for example, Java 8 `Properties`/`Hashtable` order). `verify_identity` compares exact bytes without normalization.
- Never mutate a frozen pre-play plan: always pass `--work-plan <copy>` to `factory.job run-plan`.
- Keep zero-history optionless discovery probes outside `plan.json` (paired validation strictly requires non-empty `options`).

## 3. Publication & Hygiene Restrictions

Enforced by [`factory.publish`](publish.py) (`python3 -B -m factory.publish hygiene [--staged]`).

- Forbidden JSON keys anywhere in tracked `products/` files: `frames`, `stdout`, `stderr`, `nickname`, `log` (plus `raw` / serialized logs in published bundles).
- Never commit `runs/`, `build/`, `*.sqlite3*`, absolute user-home paths, Bearer tokens, live credentials from `~/.config/codingame/`, or opponent nicknames.
- Published `arena.json` keeps the scalar `opponent` field set to `"Opponent"` for both 2-player and multiplayer (`P >= 3`) battles.
- Always generate paired summaries programmatically with `python3 -B -m factory.publish paired-summary <job_id> [--db <path>] [--group-option <key>]` and verify with `python3 -B -m factory.audit <job_id> [--db <path>]`.

The default paired-summary export updates only the experiment README section delimited by
`<!-- factory:paired-summary:v1 BEGIN -->` and `<!-- factory:paired-summary:v1 END -->`.
Its digest table distinguishes frozen source revisions, current tracked summary bytes
and private plan/report evidence. Never substitute a later checkout for a frozen input.
Unmarked prose is outside the generated section. `--group-opponent ID` partitions pairs
by numeric membership, including multiplayer targets. Use `--strict-publication` after
exporting both the job and summary to require ticket history and all applicable artifacts.

## 4. Protocol Latency Measurement

Implemented in [`factory.arena.measure_protocol_latency`](arena.py).

- Default timeout parameter is **`turn_ms=50`**. Products with a higher turn budget (for example, `100 ms`) must explicitly pass `first_ms=FIRST_MS, turn_ms=TURN_MS`.
- For variable-arity output protocols, pass a callable `lines=(turn_index, request) -> int` and a `validate(lines, request)` checker returning `False` or raising on malformed output.
- Sanitizer builds executed by `factory.job verify --sanitize` persist compiler identity, ordered flags, output name, and relative source path in `report["candidate"]["build"]` before saving the report.

## 5. Isolated Product Databases vs. Shared Scheduler

| Store | Typical path | Scope |
| --- | --- | --- |
| Tickets & Jobs | `runs/<game>/tickets.sqlite3` | Per-product isolation (pass `--db`) |
| Campaigns | `runs/<game>/campaigns.sqlite3` | Per-product isolation (pass `--db`) |
| Telemetry | `runs/<game>/telemetry.sqlite3` | Per-product isolation (pass `--db` and `--jobs-db`) |
| Resource Scheduler | `runs/factory/scheduler.sqlite3` + `runs/factory/external.lock` | Account-wide shared lock across concurrent campaigns |

Always keep `scheduler.sqlite3` and `external.lock` shared when two campaigns run against the same CodinGame account. Isolated databases can assign the same event number to different products.
Since `70bb2ba`, fresh queue restoration deterministically remaps cross-product
collisions above the archived maximum while preserving each ticket's order.
Keep the original archives intact. Within one product, every `seq` must be a positive
integer unique across **all** tickets and increase within each ticket. Duplicates
fail before cross-product remapping.

[Ticket validation](tickets.py) compares normalized product specs against the local
database before publication and during audit. Ordinary `create` changes the queue only.
For an explicit, conflict-checked update use `create FILE --sync-catalog` with the
same product and database. Repeating an identical spec adds no event.

## 6. CLI Machine-Output Contract

- `python3 -B -m factory.job verify ...` redirects human progress lines from `factory.checks` to `stderr` so `stdout` is strictly valid JSON.
- `python3 -B -m factory.replay inspect <log.json>` is strictly offline and read-only; it prints deterministic JSON with escaped `game_options`, unique `(agent, referee)` strings, frame counts, error/timeout frame indices, and stderr byte/newline statistics without emitting raw stdout, stderr, or nicknames.

## 7. Replay adapters and offline experiment tests

Use [ReplayContract](tests/adapter_contract.py) with a product-owned `unittest.TestCase`.
Set `adapter` and yield `(name, log, target, expected)` from `cases()`. An expected
dictionary checks summary fields. `None` expects a validation error. Supply synthetic
complete games, tolerated opponent anomalies, own-seat errors, malformed scores,
identity changes and referee failures. Keep all scoring and elimination policy in the
product. See the [Kutulu](../products/code_of_kutulu/tests/test_replay_contract.py)
and [Drones](../products/game_of_drones/tests/test_replay_contract.py) fixtures.

Declare only offline-safe modules relative to the product's `experiments` package
in `products/<game>/experiment_tests.json`, for example `["cok003.test_offline"]`.
Both `make test` and `make test-product` run the [declared suite](experiment_tests.py).
An absent declaration selects zero modules. Keep live launchers and sealed qualification
out of discovery.
