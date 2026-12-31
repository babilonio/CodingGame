# Agent guide · Game Bot Factory

Start with [onboarding](factory/ONBOARDING.md) for role boundaries and review barriers,
[product contracts](factory/PRODUCT_CONTRACTS.md) for adapters, gates and evidence,
and [CLI gotchas](factory/CLI_GOTCHAS.md) for commands, recovery and database selection.
Independent reviewers should use [coding standards](CODING_STANDARDS.md).

## Boundaries

- Keep `factory/` domain-agnostic. It owns protocol framing, orchestration, statistics,
  tickets, jobs, telemetry, scheduling, connectors, metering, publishing and auditing.
  Put game rules, physics, scoring, elimination, heuristics and fixtures in
  `products/<game>/` beside its adapter, reference, C++17 port, referee, panel and experiments.
- Store private reports and databases in ignored `runs/`, binaries in `build/` and
  credentials outside Git in `~/.config/codingame/`. Publish sanitized history only.
  Never commit tokens, absolute user-home paths, opponent nicknames, raw replay frames or SQLite files.
- Leave pre-existing untracked files under `products/code_royale/experiments/cr018/` untouched.
  Preserve unrelated worktrees and untracked work.
- Keep the 22 coverage rows in [the plan](factory/IMPLEMENTATION_PLAN.md) and
  [the atlas](docs/factory-atlas/data.js) identical. Run `python3 -B -m unittest -b factory.tests.test_factory_atlas` after any change to either.

## Workflow

Use engineering and forensic work for the referee bridge, engine, sparring panel,
replay analysis and adversarial review. Run approved mechanical work directly
through factory CLIs. Use `--help` for the full parser. Set `PRODUCT`, `JOB`, `OWNER`,
`PLAN`, `WORK` and `BASELINE` to the product, job, actor and exact input paths.

```sh
DB="runs/$PRODUCT/tickets.sqlite3"
python3 -B -m factory.job --db "$DB" status "$JOB" --brief
python3 -B -m factory.job --db "$DB" pending --product "$PRODUCT"
python3 -B -m factory.job --db "$DB" run-plan "$JOB" "$PLAN" --work-plan "$WORK" --baseline "$BASELINE" --dry-run
python3 -B -m factory.audit "$JOB" --db "$DB"
```

- Inspect `in_flight` for pending work. Reserved counts are cumulative. Product-filtered
  pending lists exclude stopped jobs by default. Use `live_cost_meter` for the current
  balance and `artifacts.cost_meter` for the creation snapshot.
- Never self-review. The reviewer must differ from the actor and all implementers,
  including `frozen_by`. Obtain independent approval before spending a sealed split,
  launching a live screen or submitting. Require explicit authority for each release.
- Keep the frozen plan immutable. After approval, run one launcher per account with a separate work copy.

```sh
python3 -m factory.job --db "$DB" --actor "$OWNER" run-plan "$JOB" "$PLAN" --work-plan "$WORK" --baseline "$BASELINE" --connector codingame --scheduler --delay 6.5 --auto-pace
```

- Request a pause with `block`, SIGINT or SIGTERM. Acknowledge it only after the
  current game and work plan persist and `in_flight.pending_ops == 0`. Reconcile
  ambiguous operations before retrying.
- For a user-ordered exceptional external release, record the authorization and reason,
  submission ID, source and readback SHA-256, and all missing approvals. Never infer
  or manufacture a paired verdict or independent review.
- Generate aggregate tables from verified evidence. Never hand-tally published results.
  Use the product database throughout. Keep the account scheduler shared.

```sh
python3 -m factory.publish job "$JOB" --db "$DB"
python3 -m factory.publish paired-summary "$JOB" --db "$DB"
python3 -B -m factory.audit "$JOB" --db "$DB" --strict-publication
```

## Verification

Run `make PRODUCT="$PRODUCT" test-product` during development, then
`make PRODUCT="$PRODUCT" phase2`, `make check-all` and
`python3 -B -m unittest -b factory.portal.test_server` for handoff.
Enable the hook once per clone with `git config core.hooksPath .githooks`.
Run `python3 -B -m factory.publish hygiene --staged` before every commit.
Run audits without `-O`.
