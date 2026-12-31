# Agent Guide · Game Bot Factory

## Architecture & Boundaries

- **Factory (`factory/`)**: strictly domain-agnostic orchestration, protocol framing, arena statistics, job/ticket state machines, telemetry, scheduler, connector, metering, publishing, and read-only auditing. Zero game rules, physics, or heuristics in `factory/`.
- **Products (`products/<game>/`)**: each puzzle owns its adapter, contracts, scenarios, baseline + C++17 port, local referee, sparring panel, experiments, and sanitized history.
- **Private state (`runs/`, `build/`, `~/.config/codingame/`)**: gitignored / outside Git. Never commit absolute user-home paths, tokens, opponent nicknames, raw replay frames, or SQLite files.
- Leave pre-existing untracked files under `products/code_royale/experiments/cr018/` untouched.
- Never edit `factory/IMPLEMENTATION_PLAN.md`'s 22-row coverage table without syncing `docs/factory-atlas/data.js` (`test_factory_atlas.py` enforces exact equality).

## Standard Factory CLIs (Prefer These Over Throwaway Glue Scripts)

| Task | Command |
|---|---|
| Ticket queue & notes | `python3 -m factory.tickets [--db <path>] [--product <p>] [--actor <a>] {list,next,show,create,update}` (`--db`/`--product`/`--actor` accepted before or after subcommand) |
| Job lifecycle & live run | `python3 -m factory.job [--db <path>] [--actor <a>] {list,pending,start,heartbeat,status,freeze,freeze-gates,record-gate,verify,run-plan,review,block,stop,resume,reconcile,release,complete}` |
| Safe paired run (keeps frozen plan intact) | `python3 -m factory.job [--db <path>] --actor <a> run-plan <job_id> <frozen_plan> --work-plan <copy> --baseline <src> --connector codingame --scheduler --delay 6.5 [--auto-pace] [--baseline-language <lang>]` |
| Read-only job & publication audit | `python3 -B -m factory.audit <job_id> [--db <path>] [--scheduler-db <path>]` |
| Read-only replay log inspection | `python3 -B -m factory.replay inspect <log.json>` |
| Campaign state | `python3 -m factory.campaign [--db <path>] {create,list,status,events,set-active,record-release,checkpoint}` |
| Settlement polling, multi-league sync & repair | `python3 -m factory.observe {poll,sync-submission,repair-rules,ingest,report} [--db <path>] [--jobs-db <path>]` (`--league-rules <League:sha256>`) |
| Product & experiment scaffolding | `python3 -m factory.scaffold {new,experiment}` |
| Sanitized exports & hygiene | `python3 -m factory.publish {tickets,paired-summary,job} ... [--db <path>]` · `python3 -m factory.publish {arena,paired,hygiene}` |
| Global external ops & reconciliation | `python3 -m factory.scheduler {list,reconcile,rollback}` |
| Verification | `make PRODUCT=<p> test-product` · `make PRODUCT=<p> phase2` · `make check-all` · `python3 -m unittest -b factory.portal.test_server` |

## Key Invariants

- **`games_reserved` / `submits_reserved` are cumulative.** To check active in-flight work, inspect `job["in_flight"]` or `python3 -m factory.job pending --product <p>`. Global `external_ops` may contain stopped historical jobs from other products; use `--product <p>` (which excludes stopped jobs by default).
- **`job["live_cost_meter"]`** reflects the live meter snapshot; `job["artifacts"]["cost_meter"]` is the creation-time snapshot.
- **Never mutate a frozen pre-play plan.** Always pass `--work-plan <copy>` when executing `run-plan`.
- **Never self-review.** Implementer and independent reviewer actors must remain distinct (`reviewer != actor`, `reviewer != frozen_by`). Never spend a sealed split or live submission without the required independent review barrier.
- **Graceful pause & truthful exception recording.** Distinguish (1) requesting a pause (`block` / `SIGINT`/`SIGTERM`), (2) acknowledging a drained pause only after the current game finishes and persists with `in_flight.pending_ops == 0`, and (3) truthfully recording any user-ordered exceptional external release with authorization explanation, submission ID, source/readback SHA-256, and explicitly missing approvals — never synthesize a missing paired verdict or independent review.
- **Never hand-tally published aggregate tables.** Generate paired summaries programmatically with `python3 -m factory.publish paired-summary <job_id> [--group-option <key>]` and verify with `python3 -B -m factory.audit <job_id>`.
- **Hygiene gate before every commit:** `python3 -B -m factory.publish hygiene --staged` (and never pass `-O` when running audit checks). Enable the checked-in hook once per clone with `git config core.hooksPath .githooks`.

## Orchestration Role Split

- Reserve frontier coding/reasoning agents for **engineering and forensics** (referee bridge, C++ engine, sparring panel design, replay loss analysis, adversarial review).
- Run purely mechanical steps (**sealed qualification, live paired screening, authorized release, settlement polling, telemetry sync, publication**) directly through the deterministic factory CLIs above once independent review approves.
