// Reviewed, offline extracts. References are relative to the repository root.
const planes = [
  ["Product adapter", "Product rules", [
    ["Game adapter", "cube", "Give every game the same interface. Code Royale returns two lines per turn and Troll Farm returns one. The adapter tells the shared runner what to expect.",
      "A runner hard-coded for two lines waits for a reply that Troll Farm will never send.",
      "products/code_royale/adapter.py · LINES, check_action\nproducts/troll_farm/adapter.py · LINES, check_action",
      "Start with a small interface for inputs, expected output and time limits. Keep domain rules in each implementation."],
    ["Contracts", "file", "Check that an action makes sense in the current state. Code Royale parses the order, then checks the sites and available gold.",
      "A well-formed training order can still spend more gold than the player has.",
      "products/code_royale/adapter.py · check_action\nproducts/code_royale/contracts.py · validate_turn",
      "Check business invariants after parsing. For a transfer, validate both the amount format and available balance."],
    ["Seeded probes", "dice", "Generate repeatable sessions from a seed. Keep a protected sequence too, so state across turns gets exercised.",
      "A bot that makes the correct opening move and repeats a stale response thereafter can pass single-turn examples.",
      "factory/checks.py · _check_program\nproducts/code_royale/adapter.py · batches, sequence",
      "Save the seed alongside the generator version. Add a multi-request scenario that requires state to change."]
  ]],
  ["Execution & deterministic gates", "Validation", [
    ["Turn runner", "terminal", "Send one turn through open pipes and wait for complete lines. Both games allow 1,000 ms on turn one, then 50 ms per turn.",
      "Closing input in a batch can flush buffered output. The bot can miss the first deadline in live play.",
      "factory/interactive.py · interact, _exchange",
      "Drive the real protocol one request at a time. Bound time, output volume and shutdown separately."],
    ["Verification", "shield", "Port mode compares with Python. Strategy mode repeats the candidate and protects required behavior while allowing specified decisions to change. Private cases can be pinned to the executable.",
      "Exact parity alone rejects a valid strategy improvement. A permissive check alone can miss an illegal move.",
      "factory/checks.py · check\nfactory/holdout.py · load_cases\nfactory/mutations.py · run",
      "Separate compatibility tests from behavior tests. Seed deliberate defects and require each to trip its intended check."],
    ["Paired evaluation", "pair", "Score fresh reports for two sources on the same seat, opponent and options. A win earns 1, a draw ½ and a loss 0. Average the candidate’s gain over baseline.",
      "An easier set of opponents can look like a stronger bot. Missing or reused evidence is inconclusive. A confirmed candidate fault takes precedence and fails.",
      "factory/paired.py · evaluate\nfactory/replay.py · verify_identity, is_candidate_fault",
      "Compare both builds on identical inputs. Declare the minimum sample and gain before seeing any results."]
  ]],
  ["Governance, durability & publishing", "Release controls", [
    ["Ticket & job", "stack", "Keep the work request and its events separate from execution attempts. One checkout uses SQLite transactions to claim work and reserve budgets.",
      "Two workers can both claim a ticket or spend the last available submission. A restart can lose a pending operation.",
      "factory/tickets.py · Queue.start_next\nfactory/job.py · JobStore.start, JobStore.reserve_external",
      "Use an issue ID plus a distinct run ID. Claim atomically, set an expiry and record intent before external work."],
    ["Review & release", "package", "Bind an independent decision to the exact source, binary and paired evidence. Require authorization, check live rules and quota, then verify submitted source by readback.",
      "An author could sign off on their own work, or an approval for one build could be used to ship another.",
      "factory/job.py · JobStore.record_review, JobStore._assert_release_ready, JobStore.release",
      "Require a separate reviewer identity and pin approval to an artifact digest. Query the deployment target after rollout."],
    ["Publication", "upload", "Export reviewed summaries, verify that ticket history restores cleanly and check what will enter Git. The portal can display the resulting archive in a fresh checkout.",
      "A local database can hide a broken handoff. Raw reports can expose private inputs or machine-specific paths.",
      "factory/publish.py · publish_job, export_tickets, check_hygiene\nfactory/portal/README.md",
      "Publish an allowlisted summary. Test a clean restore and scan staged bytes before sharing."]
  ]],
  ["Post-release telemetry & attribution", "Feedback", [
    ["Ingestion", "database", "Record compact results keyed by product, submission and game. Skip stored games before fetching details. Pause live collection when request quota runs low.",
      "Polling overlapping pages counts old battles twice and distorts the observed win rate.",
      "factory/observe.py · TelemetryStore.ingest_live, TelemetryStore.existing_game_ids",
      "Give each event a stable key. Process the same batch twice and verify totals stay fixed."],
    ["Battle metrics", "pulse", "The product turns battle evidence into measurements. Code Royale tracks early queen deaths. Troll Farm counts blocked moves and delivered items.",
      "Two losses look identical in a win-rate chart even when one is an early death and the other reaches the turn limit.",
      "products/code_royale/adapter.py · analyze_battle\nproducts/troll_farm/adapter.py · analyze_battle",
      "Track one symptom your change should improve and one regression it might cause. Store counts and denominators."],
    ["Attribution", "bars", "Compare with the most recent prior release under the same rules fingerprint. Report changes by version and keep sample sizes visible.",
      "Comparing different league rules can make a change in the environment look like a code regression.",
      "factory/observe.py · TelemetryStore.attribution_report\nproducts/code_royale/history/attribution.json",
      "Group by release and contract version. Use deltas to guide investigation. Different traffic mixes can still explain them."]
  ]]
];

const stages = [
  ["Queued", "Record the problem, evidence, priority and acceptance criteria. The queue prefers P1, then creation order within a priority. A specific ticket can also be chosen.", "factory/tickets.py · Queue.start_next"],
  ["Start & claim", "Claim one ticket in a transaction. Record the base commit, actor and lease. Default limits are 3 attempts, 3,600 seconds, 16 games and 1 submission. A blocked job also prevents a second start.", "factory/job.py · JobStore.start"],
  ["Freeze", "Hash the isolated source and executable separately. Changing either discards stale strategy, paired, review and release records. Source history survives a switch.", "factory/job.py · JobStore.freeze_candidate"],
  ["Verify", "Run protected cases, a multi-turn sequence and seeded probes twice. This walkthrough enables the optional ASan/UBSan build. Once recorded, a sanitizer check must pass for approval.", "factory/job.py · JobStore.verify_candidate\nfactory/checks.py · check"],
  ["Pre-play freeze", "Check quota and live rules. Save the original plan digest and a cohort digest covering sources, rules, thresholds and ordered targets before reserving a game. Report paths can be filled later.", "factory/job.py · JobStore.run_paired_plan, _cohort_digest"],
  ["Paired evaluation", "Alternate which version plays first. Match reports to completed operations in this job. Every pair must be present, enough pairs must finish and mean gain must reach the positive threshold. Here the screen passes.", "factory/job.py · JobStore._verify_paired_provenance\nfactory/paired.py · evaluate"],
  ["Independent review", "A different reviewer checks the diff and counterexamples. Approval requires matching passes and binds the source, binary, rules, cohort and final manifest. A reviewer can still request changes.", "factory/job.py · JobStore.record_review"],
  ["Release", "Require authorization. Check the account response, rules, quota and prior submission. Reserve the operation, submit once, persist the new ID and compare the fetched source digest with the reviewed bytes.", "factory/job.py · JobStore.release"],
  ["Publish", "Verify manifest and report digests. Export redacted summaries and ticket history, test restoration and check staged files for leaks. Publication is a separate operator step.", "factory/publish.py · publish_job, check_hygiene"],
  ["Observe", "Collect completed battles once per release and game. Compare compact metrics under matching rules. Use regressions to decide what to investigate next. Ticket creation is still manual.", "factory/observe.py · TelemetryStore.attribution_report"]
];

// Each injection has a stage, a guard, its consequence and a recovery lesson.
const failures = [
  [1, "Unknown cost meter", "Unattended start refused", "With cost_meter unknown, --unattended raises BudgetExceeded before a claim. A time limit cannot measure inference spend.", "Run supervised within explicit limits. Unattended work needs an enforceable meter and policy.", "factory/job.py · JobStore.start"],
  [3, "Binary edited mid-verify", "Artifact changed", "The executable digest changed during validation. The checker re-reads the file and the job compares both artifacts again before saving a pass.", "Freeze the intended bytes and verify again. A superseded verification ID cannot write a newer run’s result.", "factory/checks.py · check\nfactory/job.py · JobStore.verify_candidate, JobStore._assert_verify_current"],
  [3, "A → B → A sanitizer bypass", "Sanitizer failure retained", "A fails its sanitizer build. Freezing B and switching back restores A’s failed check from candidate_history by source digest. A plain strategy pass cannot clear it.", "Fix the cause and run the sanitizer again. A failed or pending result prevents approval and release.", "factory/job.py · JobStore.freeze_candidate, JobStore.record_review"],
  [5, "Lease expiry after crash", "Reconciliation required", "The worker crashes after reserving a test game. Its expired lease fences off further work. Resume finds a pending operation, blocks the job and returns reconcile_required.", "Check remote status before retrying. With no pending operation, resume can renew the lease within time and attempt limits.", "factory/job.py · JobStore._check_admissible, JobStore.resume"],
  [5, "Cherry-pick the cohort", "Cohort mismatch", "After play, a losing target is dropped. Recomputing the cohort digest exposes the edit before scoring. Substituting a report also breaks provenance checks.", "Restore every declared pair and its original report. Plan any new comparison separately.", "factory/job.py · JobStore.evaluate_paired, JobStore._verify_paired_provenance"],
  [6, "Self-approval", "Reviewer conflict", "The reviewer matches the job actor or a recorded implementer. Earlier implementers of this source remain in the set even after a lease transfer.", "Assign an independent reviewer to the frozen evidence. Self-reported names alone cannot prove identity.", "factory/job.py · JobStore._implementers, JobStore.record_review"],
  [7, "Submit POST timeout", "Submission reconciled", "The server accepted the request but its response was lost. The runner reads submission history, finds a new ID, saves it and verifies a matching source digest. Only one POST was sent.", "Continue after verified readback. If history cannot confirm a new ID or bytes differ, the job blocks for investigation.", "factory/job.py · JobStore.release, JobStore._update_external_payload", true],
  [8, "Secret or path leak", "Publication stopped", "A staged file contains a private credential or absolute home path. The hygiene check raises HygieneError. This stops the handoff after the ranked release.", "Remove the sensitive content, regenerate a minimal summary and recheck the staged files. A hygiene failure does not roll back a release.", "factory/publish.py · check_hygiene, _check_text_hygiene"]
];

const studies = [
  ["CR-003", "A winning screen hid a crash", "products/code_royale/experiments/CR-002.md\nproducts/code_royale/experiments/CR-003.md\nproducts/code_royale/history/tickets.json\nproducts/code_royale/history/attribution.json", [
    ["Baseline", "Survival had a cost", "CR-002 reached Bronze #237. Yet on Boss seed 101 the queen died on turn 89 instead of 218. Review traced a retreat spiral outside protective tower range.", "42047344", "CR-002 submission"],
    ["v1", "Trace the decisions", "A fixed home anchor and forced retreat ended wall-fleeing. Instrumented runs exposed five remaining problems, including pressure scoring that pinned the queen to the center for 36 turns.", "36 turns", "Pinned under pressure"],
    ["v2", "The screen passes", "After fixes, the candidate won five of eight games on a fresh sample. The baseline won two. It cleared the strength threshold. The rare crash still had no coverage in those games.", "+0.375", "Mean match-point gain"],
    ["Review", "P0 · Release stopped", "An independent cross-provider reviewer reproduced SIGSEGV with a UBSan null dereference. At stall == 6 the only critical tower was blacklisted. The second planning pass used a stale flag and dereferenced the end of an empty vector.", "P0", "Changes requested"],
    ["v3", "Repair and recheck", "Recompute critical towers on each pass and handle empty choices. Revalidate stale Giant commitments too. All three reproducers and 12,500 synthetic turns passed ASan/UBSan. Record the plan digest before play.", "12,500", "Sanitized synthetic turns"],
    ["Retest", "Earn a new verdict", "The v2 result belonged to v2 alone. A fresh eight-pair cohort gave v3 four wins against two. Ladder pairs stayed 2–4 for both. Boss pairs flipped from 0–2 to 2–0. Early deaths fell from four to one.", "+0.250", "Mean gain · 0 faults"],
    ["Release", "Read back the approved bytes", "The independent reviewer approved v3. Submission 42051591 returned the reviewed source, digest prefix f922371b. Review left further offensive and funding questions for CR-004.", "42051591", "Bronze submission"],
    ["Observe", "Better survival, fewer kills", "Across 60 Bronze battles per release, rank moved from #237 to #65 of 2,327. Early deaths through turn 100 fell from 15% to 5%. Enemy queen kills also fell from 31 to 20. Different opponents limit causal claims.", "15% → 5%", "Early queen deaths"]
  ]],
  ["CR-004", "A tie, a retry and a trade-off", "products/code_royale/experiments/CR-004.md\nproducts/code_royale/history/tickets.json", [
    ["v1", "Fix the funding check", "The ticket targeted stale Knight barracks commitments and lost offensive pressure. The first candidate cleared a new eight-pair screen, four wins against two. It stayed unreleased.", "+0.250", "v1 mean gain"],
    ["v2", "Review takes longer than the lease", "Another eight-pair pass. The lease expired while waiting for review quota. Review surfaced three fixes involving fallback stalls, critical tower priority and second-tower preservation.", "+0.250", "v2 mean gain"],
    ["v3", "FAIL · A tie stops release", "All 11 unit tests and ASan/UBSan passed. Both builds went 4–4. A mean gain of zero missed the required +0.125. The paired gate blocked approval despite clean local checks.", "0.000", "Required gain ≥ +0.125"],
    ["v4", "Change the third tower timing", "Build the third defensive tower at income 6 before expanding further or building Giant barracks. Freeze a new plan before play. The 16 games yielded two improvements, five ties in outcome and one regression.", "+0.125", "PASS · 1 net win / 8 pairs"],
    ["Decision", "Escalate the Boss regression", "Ranked replay pairs improved from 2–4 to 4–2. Boss pairs slipped from 1–1 to 0–2. The human owner explicitly accepted the trade-off. Eight pairs alone cannot establish general superiority.", "4–2 / 0–2", "Ranked pairs / Boss pairs"],
    ["Release", "Verify the reviewed source", "Independent cross-provider review approved v4 with zero P0, P1 or P2 defects. Submission 42109100 replaced 42051591. Readback matched digest prefix 57f0450c. These paired results precede ranking.", "42109100", "Bronze submission"]
  ]],
  ["TF-001", "A second way home", "products/troll_farm/experiments/TF-001.md\nproducts/troll_farm/adapter.py\nfactory/IMPLEMENTATION_PLAN.md", [
    ["Diagnose", "A worker gets stuck", "A fixed tie-breaker sent a loaded worker to an occupied drop-off while an equally close cell was free. Two instrumented replays reproduced the decisions and scores.", "287 turns", "Longest block in the target loss"],
    ["Adapt", "Keep game policy local", "After two stalled returns to a contested adjacent exit, try another nearby drop-off. Troll Farm supplies one response line, its own action checks and scenarios to the same interactive runner.", "11,000", "Strategy turns passed"],
    ["Compare", "Run six Silver pairs", "Match seats, opponents and options and alternate play order. The target loss became a 207–161 win. The longest block fell from 287 to two turns. Four candidate wins versus three cleared the +0.10 threshold.", "+0.167", "Mean match-point gain"],
    ["Review", "Keep the contrary evidence", "An independent reviewer rebuilt both versions. One loss grew worse and the only flipped outcome was a design target. TF-002 tracks a possible collision with an incoming worker.", "1 of 6", "Changed outcomes"],
    ["Release", "Reuse the checks across products", "Coordination and submission were manual at this phase. The Silver release replaced 42044367. Source readback matched the tested bytes. The bounded job runner came later.", "42045743", "Silver submission"]
  ]],
  ["Mutations", "Can the verifier catch a known bug?", "factory/portal/public/story.md\nfactory/mutations.py · run\nproducts/code_royale/adapter.py · MUTATIONS\nproducts/troll_farm/adapter.py · MUTATIONS\nfactory/paired.py · evaluate", [
    ["FACT-001", "Leave input open", "Replacing endl with a newline survived batch comparison. The running process returned no bytes for 1.5 seconds. The interactive runner waits for a complete reply before sending another turn.", "Turn 0", "Response deadline exceeded"],
    ["FACT-002", "Separate parity from strategy", "A different defensive choice may be valid. Protect critical cases, repeat the candidate, and add a multi-turn sequence. A reviewer can supply a private suite pinned to the executable.", "2 modes", "Port and strategy"],
    ["Control", "Prove the healthy build passes", "Run strategy checks on the default candidate. For each mutation, require one unique source anchor and compile a disposable copy. The harness tests the default product source independently of a job.", "Seed 42", "100 synthetic turns per check"],
    ["Code Royale", "Break the exact boundaries", "Knight cost 80 → 81 breaks danger-419. Changing < 420 to ≤ 420 breaks danger-420. Stale WAIT and TRAIN replies after the opening break the sequence. Missing flush trips the first deadline.", "4 defects", "Code Royale"],
    ["Troll Farm", "Same harness, different mistakes", "Ignore capacity to violate the harvest precondition. Remove the worker cost to exceed training stock. Clear seed plans each turn to break the sequence. Missing flush again trips the deadline.", "4 defects", "Troll Farm"],
    ["Verdict", "Demand the intended failure", "A surviving mutation fails the harness. An unrelated error also fails it. Each rejected build must contain the expected reason. The real source stays untouched.", "4 + 4", "Defects detected across both products"],
    ["FACT-003", "Check strength separately", "The next milestone added offline scoring of predeclared replay pairs. A mutation proves a particular check can catch a defect. It cannot say which bot wins more games.", "½ point", "Credit for a draw"]
  ]]
];

const roles = [
  ["Coordinator", "Objective, ticket, policy, budget and base revision", "Claim work, record decisions and stop reasons.", "Keep release credentials in the release environment."],
  ["Investigator", "Rules, examples and diagnostic evidence", "Reproduce a symptom and find counterexamples.", "Keep evaluation cases separate from diagnostics."],
  ["Implementer", "Approved scope, public tests and isolated source", "Produce a diff, build recipe and artifact digests.", "No private fixtures, release credentials or self-approval."],
  ["Independent reviewer", "Read-only diff, frozen evidence, limitations and reviewer-owned cases", "Challenge assumptions and record a verdict with reasons.", "No candidate edits or submission authority. The job actor and implementers cannot review."],
  ["Deterministic gatekeeper", "Frozen build, contracts, pinned fixtures and paired reports", "Run checks and report reproducible results.", "No discretion to waive a failed threshold. Keep private inputs out of reports."],
  ["Release operator", "Owner authority, reviewed identity, prior release, limits and scoped credential", "Submit once, verify readback and keep a receipt.", "No unreviewed changes. Stop on unresolved status or mismatched bytes."]
];

// Exact outcome IDs, titles and status from the plan. The test checks for drift.
const outcomes = [
  ["0.1", "Reproducible checkout and build", "Complete"],
  ["0.2", "Separate legacy, factory and products", "Complete"],
  ["1.1", "Execute and compare programs", "Complete"],
  ["1.2", "Reproduce and inspect decisions", "Complete"],
  ["1.3", "Request and validate individual test replays", "Complete"],
  ["2.1", "Enforce per-turn communication", "Complete"],
  ["2.2", "Separate port parity and strategy checks", "Complete"],
  ["2.3", "Challenge checks with mutations and private cases", "Complete"],
  ["2.4", "Screen paired evidence offline", "Complete"],
  ["3.1", "Durable work queue, portal and restart history", "Complete"],
  ["3.2", "Demonstrate one end-to-end reviewed release", "Complete"],
  ["3.3a", "Automatically claim, execute and resume a job", "Complete"],
  ["3.3b", "Dispatch independent implementation and review agents", "Partial"],
  ["3.3c", "Evaluate the frozen candidate throughout the pipeline", "Complete"],
  ["3.3d", "Enforce objective budgets and stop limits", "Complete"],
  ["3.3e", "Release, reconcile and publish automatically", "Complete"],
  ["4.1", "Collect and attribute post-release evidence", "Complete"],
  ["4.2", "Generate and prioritize tickets from evidence", "Planned"],
  ["5.1", "Retrieve reviewed lessons for new work", "Partial"],
  ["5.2", "Generate, test and retire reusable skills", "Planned"],
  ["6.1", "Measure factory effectiveness per ticket", "Partial"],
  ["6.2", "Compare and improve factory configurations", "Planned"]
];

const domains = ["Game bot · this repo", "Web API / SaaS", "Data / ML pipeline", "CLI / systems tool"];
const translations = [
  ["Adapter", "Turn parser, line count and timing limits", "HTTP client with tenant fixtures and deadlines", "Dataset reader and feature transformer", "Process wrapper for arguments, streams and exit codes"],
  ["Contracts", "Validate orders against sites and gold", "Validate response schema and tenant ownership", "Require column types, unique keys and a valid time split", "Protect exit codes, output format and untouched inputs"],
  ["Probes", "Seeded sessions and protected turn sequences", "Replay create, retry and cancel with the same request ID", "Generate missing values, rare labels and late events", "Generate empty files, long lines and broken pipes"],
  ["Sanitizer / static gate", "Optional ASan/UBSan run on frozen C++", "Run type checks and static analysis on the service build", "Check for label leakage and invalid numeric values", "Run an instrumented build on a malformed-input corpus"],
  ["Paired evaluation", "Freeze targets and gain, then alternate play order", "Freeze a traffic slice. Shadow requests with writes disabled and compare errors and latency", "Freeze unseen dates and segments. Score both models on every row", "Pin a file corpus. Compare exact output and median runtime on the same host"],
  ["Mutation testing", "Remove flush or change Knight cost", "Remove a tenant filter and require the isolation test to fail", "Shift a feature window into the future and require a leakage failure", "Drop the last output line and require a golden-file mismatch"],
  ["Independent review", "Separate reviewer checks digests and evidence", "Service owner reviews the image digest and shadow differences", "Independent analyst audits the split, artifacts and subgroup errors", "Maintainer rebuilds the binary and checks compatibility fixtures"],
  ["Release & readback", "Persist submit intent and fetch submitted source", "Record deployment ID and verify serving replicas report the intended image digest", "Version the model, update the serving alias once and read back its resolved digest", "Publish a version once, download the package and verify its checksum"],
  ["Hygiene", "Publish redacted summaries and scan staged files", "Strip request bodies, identifiers and credentials from traces", "Export aggregate metrics with small groups suppressed", "Remove local paths and private fixture contents from reports"],
  ["Attribution", "Compare battle metrics under matching rules", "Compare error rate by build, route and API version", "Compare drift and delayed accuracy by model and schema", "Group crashes and duration by version, platform and input size"]
];
const ladder = [
  ["Day 1", "Make one failure repeatable", "Wrap the product, freeze a baseline and turn one incident into a contract. Prove a known bad change fails for the expected reason."],
  ["Week 1", "Protect the decision", "Add seeded inputs, a static or runtime gate and a predeclared comparison. Ask a separate reviewer to reject a seeded defect on the frozen build."],
  ["Month 1", "Rehearse release and recovery", "Add durable claims and budgets. Simulate a lost response, verify one deployment by readback and publish a sanitized report. Replay telemetry twice and check totals."]
];
const terms = [
  ["Fail-closed", "When essential evidence is missing, stop. The runner refuses unattended work when it cannot measure cost.", "factory/job.py · JobStore.start"],
  ["Pre-play cohort freeze", "Write down which matches count and what gain is enough before starting. Dropping a loss changes the cohort digest.", "factory/job.py · _cohort_digest"],
  ["Concurrency fence", "Reject stale work. A worker whose lease has expired cannot reserve another game. A superseded verification cannot overwrite the active one.", "factory/job.py · JobStore._check_admissible, JobStore._assert_verify_current"],
  ["External-op idempotency", "Record a unique operation key before an external call. If the reply is lost, resolve what happened before trying again.", "factory/job.py · JobStore.reserve_external"],
  ["Readback verification", "Fetch the source the service actually stored. Compare its digest to the reviewed source before declaring success.", "factory/job.py · JobStore.release"],
  ["Mutation testing", "Plant a known bug in a temporary copy. A useful test catches that specific defect for the expected reason.", "factory/mutations.py · run"],
  ["ASan / UBSan", "AddressSanitizer and UndefinedBehaviorSanitizer add runtime checks for memory errors and undefined behavior. They only see paths exercised by the tests.", "factory/job.py · JobStore.verify_candidate"],
  ["Actor separation", "The people producing and approving a change must differ. Job history retains implementer labels across candidate switches.", "factory/job.py · JobStore._implementers"],
  ["Rules fingerprinting", "Combine league with a digest of the statement. A new league or changed statement invalidates the old comparison.", "factory/replay.py · rules"],
  ["Attribution", "Link outcomes to a release and compare with an earlier one under matching rules. This association alone cannot prove cause.", "factory/observe.py · TelemetryStore.attribution_report"],
  ["Paired gain", "Subtract baseline match points from candidate points on each matched target, then average. One net win over eight pairs gives +0.125.", "factory/paired.py · evaluate"],
  ["Holdout", "A reviewer keeps examples private and pins them to one executable. A mismatched candidate digest stops the check.", "factory/holdout.py · load_cases"]
];
