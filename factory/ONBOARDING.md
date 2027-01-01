# Bringing a game into the factory

Keep one product per puzzle. Record the league, rules fingerprint, protocol version,
budgets, baseline digest and objective on the ticket. Hand off at each review with
a reproducible command, revision, result and unresolved risks.

Use [CLI gotchas](CLI_GOTCHAS.md) for database paths and interruption recovery.
The [independent review checklist](../CODING_STANDARDS.md) covers verification and handoff.

## Tier 1 · Offline implementation and testing

Work entirely offline from approved rules and sanitized fixtures. Give workers no
credentials, online launchers or access to the qualification holdout.

1. **Start the product.** From the repository root, preview the file list and then
   repeat without `--dry-run`. Set the output line count and turn budgets from the
   supplied protocol.

   ```sh
   python3 -m factory.scaffold new demo --puzzle-id demo --lines 2 --dry-run
   python3 -m factory.scaffold new demo --puzzle-id demo --lines 2
   python3 -m factory.scaffold experiment demo DEMO-001 --env-fingerprint "$FINGERPRINT" --target-tier Gold --dry-run
   make PRODUCT=demo test-product
   make PRODUCT=demo phase2
   make PRODUCT=demo candidate
   ```

   `phase2` checks the frozen `bot.cpp` port. When the submitted bot differs from
   that baseline, declare it in `products/<name>/candidate.json` with `source` and
   `sha256`, then run `make PRODUCT=<name> candidate`. That target checks legal
   orders, deadlines, candidate mutations and any product latency or self-play hook
   against the declared file.

   `scaffold experiment` creates objective, ticket and gate templates, a marked README and an unimplemented `audit.py`. Enroll tickets, build the paired plan and run approved qualification separately. See [Product implementation contracts](PRODUCT_CONTRACTS.md) when wiring `gates.json`, `plan.json`, latency budgets, publication hygiene, or product-local `--db` paths.

2. **Replace the example.** Implement parsing, legal actions, a deterministic Python
   baseline and its standalone C++17 port. Freeze the reference after checking it.
   Write boundary cases, protected sequences, seeded sessions, private fixture
   parsing and compact replay metrics. Replace all four mutation anchors. Require
   a passing control and a specific reason for each failure. Run `phase2` again.
3. **Build the local referee.** Keep it under the product. Match arithmetic, random
   state, order of resolution, terminal scoring and fault behavior. Test transitions
   and complete games across seats against independent examples. Resolve parity
   discrepancies before using outcomes for selection.
4. **Calibrate sparring partners.** Build independent policy families with different
   failure modes. Play both seats against the baseline and each other on calibration
   layouts. Freeze a competitive strength bar before selection. For example, require
   each core family to win at least 20% against the baseline across both seats.
   Keep 0–5% punching bags for debugging only. Label related variants as one family.
5. **Climb in stages.** Target Wood, then Bronze, then Silver/Gold where available.
   Use development layouts to improve fundamentals and beat local league proxies.
   Hand each promotion candidate to Tier 3. After promotion, refresh the rules,
   fixtures, referee parity and panel before resuming.

## Tier 2 · Offline strategy and integration

Compare competing strategies and integrate the engine, referee and panel.
Keep the same offline access limits as Tier 1.

1. Turn the lead's design into a playable prototype. Keep a working baseline
   and isolate the decision under test.
2. Compare alternatives on matched development games. Inspect lost wins,
   latency and failure cases. Turn repeatable failures into regression cases.
3. Send the prototype, reproducible comparison and unresolved trade-offs to
   Tier 3. Leave changes to the evaluation criteria and release decisions
   with the independent review process.

### Engineering checkpoints

Checkpoint after a reproducible build, parity milestone, development comparison or
gate result. Save private reports immediately and commit coherent, tested changes
after staged hygiene. On a long run, leave a short ticket note before switching tasks
or handing off. Include the revision, owner, job, lease, database, frozen digests,
commands run, results, unresolved risks and next safe command. Record any pending
operation and whether the launcher has acknowledged a drained pause.

The next engineer should inspect status, pending work and the current diff before
resuming. Reuse verified artifacts. Preserve spent splits and existing reservations.
Keep unfinished work separate from an approved checkpoint.

## Tier 3 · Independent evidence review and authorized operations

Assign one implementer and a separate reviewer. Stop at each barrier until the
reviewer can reproduce the evidence on the frozen revision. Keep reviewer access
read-only and give credentials only to the authorized operator.

1. **Qualification barrier.** Audit referee parity and the exclusion ledger. Freeze
   the matrix, family labels, required groups, exposure definitions, resampling plan,
   gate predicates, independent controls and stopping rule. Inject known faults
   and verify each expected rejection with [the arena](README.md#offline-arena).

   **Zero-history live parity.** When starting in a league with no valid
   multi-turn history (for example, a brand-new puzzle or a stale lower-league
   submission crashing on turn 0):
   1. Capture the authoritative current-league statement, stub, and fingerprint,
      then build a valid current-league baseline (`bot.cpp` + `reference.py`) and
      a compile-time-gated trace hook (compiled out of the frozen build).
   2. Confirm whether any usable current-league replay exists. If none exists,
      request independent approval for **one bounded optionless discovery game**
      (omitting `game_options` completely, outside `plan.json` since paired plans
      strictly require non-empty options).
   3. Inspect the returned log read-only with `python3 -B -m factory.replay inspect <log.json>`
      to capture exact `game_options`, benign `frame["referee"]` strings, agent
      frame counts, and stderr newline/truncation behavior before writing
      `adapter.summarize`, `replay_parity.py`, or the 12-pair plan.
   4. Run separately reviewed identity/parity diagnostics on excluded layouts
      and hold on missing observations or divergence. Record local parity and
      live parity separately so a local `PASS` never hides unresolved live parity.
2. **Engine barrier.** Design the Legend search or planner around measured costs.
   Bound expansions, reserve a legal fallback and test worst-case branching under
   the actual line protocol. Iterate on development splits only. Require strict
   builds, ASan+UBSan runs, standalone size below 100,000 bytes, and turn-zero,
   later p99 and maximum latency inside the frozen budgets.
3. **Evidence barrier.** Obtain independent approval before spending the untouched qualification split.
   Run the frozen baseline and candidate over identical keys. Inspect the checklist
   below. Only PASS advances. Record HOLD or FAIL and retire the split even if
   the experiment stops early. A revised candidate needs fresh qualification.
4. **Live barrier.** Confirm authority, account, rules, quota and prior submission.
   Use [factory.job](README.md#phase-33--bounded-single-ticket-job-runner) to start
   a bounded job, freeze the exact source and binary, and verify with `--sanitize`.
   Dry-run the paired plan, obtain independent approval and run it serially with a separate `--work-plan`. For `mode: "match"` plans,
   inspect a live current-league battle's exact multiline `game_options` string
   first, preserve exact whitespace, newlines, key order, and formatting without
   factory normalization, and verify `verify_identity` (options, seat, opponent)
   on a disjoint diagnostic map before full screening. When a server referee
   deterministically reorders or expands `mode: "match"` options (for example,
   Java 8 `Properties`/`Hashtable` bucket collisions with no fixed-point order),
   declare the exact submitted `options` alongside the exact returned
   `expected_options` on each pair so `verify_identity` stays strict
   byte-for-byte without normalizing logs. Use one live launcher
   across all games. Reconcile ambiguous requests before retrying. Require
   independent review and explicit release authority. Dry-run the release,
   submit once with the shared scheduler and verify byte-for-byte readback. Halt on mismatch. Monitor
   outcomes by submission ID. See [Product implementation contracts](PRODUCT_CONTRACTS.md)
   for exact `gates.json`, `plan.json`, and `--db` rules.

   **Zero-incumbent ceiling saturation.** For an independently confirmed
   zero-incumbent bootstrap, predeclare a separate acceptance criterion when the
   synthetic baseline may saturate the available league. Require complete live
   evidence, boss coverage, no candidate faults or regressions, independently
   approved sealed qualification, and explicit release authority. Preserve the
   original paired verdict. If saturation is discovered after play, stop for
   independent reassessment and record the alternative decision in a separately
   frozen job with explicit authorization.

## Anti-mirage checklist

- [ ] Exclude calibration, development, historical, private and previously inspected
  layouts by effective RNG identity. Check stratum counts and pin the seed file hash.
- [ ] Recompute transitive build inputs. Verify executable bytes, CSV digests,
  manifests and product row invariants. Require every planned key exactly once.
- [ ] Inspect faults and warnings on both sides. Check each seat, profile, family
  and stratum, then omit each family in turn. No empty required groups.
- [ ] Inspect per-stratum x family subgroups before authorizing live play so
  aggregate passes do not hide targeted regressions (such as 1v1 duels vs. an aggressive family).
- [ ] Generate all published aggregate summaries programmatically from verified
  reports (for example `python3 -m factory.publish paired-summary <job_id>`) and
  confirm the complete publication with `python3 -B -m factory.audit <job_id> --strict-publication`. Never hand-tally tables.
- [ ] Resample whole layouts with equal family weight. A zero lower bound cannot
  satisfy a strict positive gate. Inspect paired win retention and loss conversion.
- [ ] Include early candidate deaths in all baseline-exposed pairs. Show common
  and full-horizon survivors separately. Treat missing denominators as missing evidence.
- [ ] Preserve negative evidence. Require targeted negative controls and independent
  review before using a live game or submission.

Keep private artifacts under ignored `runs/` and binaries under `build/`. Never
commit credentials, absolute home paths, opponent nicknames, private seeds, raw
frames or replay streams. Review aggregate exports, run `make check-all` and
the portal tests, then run `python3 -m factory.publish hygiene --staged` and
`python3 -m factory.publish hygiene` before committing.
