# Factory CLI gotchas

Run from the repository root. In these examples `DB` is the product's tickets and jobs
database, `TELEMETRY` its separate telemetry database, and uppercase shell variables
stand for recorded IDs, actors and paths. Keep the default scheduler shared across products.

## Tickets and jobs

- Put `--db` and `--actor` **before** the job subcommand. Tickets also accept them
  after the subcommand. Publish, observe and audit take `--db` after the command or job ID.
- For read-only inspection use `job status`, `run-plan --dry-run` or `factory.audit`.
  Even listing tickets or pending jobs can seed a database. Point tests at temporary stores.
- Ordinary creation stays local. Use `--sync-catalog` to append a reviewed spec or
  sync an identical local ticket. Conflicting specs fail. Resolve catalog drift before publishing.
- Ticket state goes from active through review to done. Use the actions `review` then
  `complete`. A job review requires a separate actor, a verdict and exactly one note.

```sh
python3 -m factory.tickets --db "$DB" --product "$PRODUCT" create "$SPEC" --sync-catalog
python3 -m factory.job --db "$DB" --actor "$REVIEWER" review "$JOB" --verdict approved --note "$NOTE"
```

## Pausing and recovery

`run-plan --dry-run` reads local evidence without a lease, connector, scheduler or work-copy write.
Execution requires ownership. Always supply `--work-plan` with a distinct path. Set
`--baseline-language Python3` for a Python baseline against a C++ candidate.

`block` requests a pause. Wait for the launcher to drain and verify zero pending operations.
`stop` is terminal. Inspect the specific reservation before acting.

```sh
python3 -B -m factory.job --db "$DB" status "$JOB" --brief
python3 -B -m factory.job --db "$DB" pending --product "$PRODUCT"
python3 -B -m factory.replay inspect "$LOG"
python3 -B -m factory.job --db "$DB" --actor "$OWNER" reconcile-replay "$JOB" "$OP"
python3 -m factory.job --db "$DB" --actor "$OWNER" resume "$JOB"
```

`reconcile-replay` is offline. It accepts only a pending test game with a digest-bound
failed report and a completed, verifiable response. Unbound historical reports and
timeouts without a response stay unresolved. The separate `reconcile` command checks
a pending **submission** remotely. A verified replay or a drained pause gives the
same owner one continuation on the unchanged cohort. Ordinary retries and takeovers
consume an attempt. The default limit is three and elapsed time still counts.

## Observation and publication

`observe status` makes live read requests. Only `--save-rules DIR` writes the rules
snapshot. For settlement use `poll` with the submission ID. During multi-league sync,
pass `--jobs-db "$DB"` and repeat `--league-rules` for each verified fingerprint.
Use `report` for local telemetry. Brief output is for stdout only. Campaign
checkpoints take an explicit snapshot file and the matching environment fingerprint.

```sh
python3 -m factory.observe status "$PRODUCT" --save-rules "runs/$PRODUCT/rules"
python3 -m factory.observe report "$PRODUCT" --db "$TELEMETRY" --brief --submission-id "$SID"
python3 -m factory.campaign --db "$CAMPAIGNS" checkpoint "$CAMPAIGN" --tier "$TIER" --env-fingerprint "$FINGERPRINT" --snapshot-json "$SNAPSHOT"
python3 -m factory.publish job "$JOB" --db "$DB"
python3 -m factory.publish paired-summary "$JOB" --db "$DB" --group-opponent "$OPPONENT_ID"
python3 -B -m factory.audit "$JOB" --db "$DB" --strict-publication
```

The opponent grouping uses membership in each pair's opponent list. Use `--group-option KEY`
for a declared option. The default summary destination also refreshes marked experiment
READMEs. `--out` writes a standalone JSON export. Audit `PASS` means the checked evidence
is consistent. Inspect `release_ready` separately and confirm release authority.
