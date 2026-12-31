# Independent review checklist

Review the frozen revision and record the actor, job, evidence and any unresolved risk.
Use [product contracts](factory/PRODUCT_CONTRACTS.md) and the [review barriers](factory/ONBOARDING.md)
to choose checks that apply to the change.

- **Ownership** — Keep game decisions in the product. Confirm the reviewer differs from
  every implementer and has no release credentials.
- **Correctness** — Reproduce the reported defect or claim. Check a passing control,
  a targeted rejection and the boundary that distinguishes them. For replay adapters,
  check own-seat faults, opponent anomalies, identity and referee failures separately.
- **Evidence** — Recompute source, binary, configuration and report digests. Verify the
  cohort, rules, exclusion ledger and complete comparison keys. Distinguish files
  at a recorded revision from current tracked bytes and private run artifacts.
- **Recovery** — Check competing owners, lease expiry, interruption and duplicate calls.
  Confirm reservations precede external work, usage counts once and ambiguity blocks retries.
- **Release** — Require independent approval for each applicable barrier and explicit release
  authority. Preserve negative results and unspent holdouts. Audit integrity and release
  readiness separately. Verify submission identity and exact source readback.
- **Handoff** — Confirm tests run offline with temporary stores, public evidence regenerates,
  and staged hygiene passes. Report blockers with reproducible commands and file locations.
