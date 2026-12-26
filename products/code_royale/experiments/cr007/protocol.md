# CR-007 preregistration

Offline only. The decision target is improvement over Gold control 42109365
on this fixed panel. Evaluate 42051591 and 42109100 in the same fixtures
for context. No claim about ladder Elo or the actual boss.

## Sampling and decision

* Use splits.py seed 700995, rejecting all earlier CR-005 development and
  holdout maps and CR-006 dev and holdout seeds. Accept the first three
  layouts at each starting HP for development and next eight for holdout.
  Equal weight per layout, both seats, each of eight opponents. Development
  has 768 games per policy, reserved has 2,048 per policy per profile.
* Only dev.seeds may guide selection. Commit candidate.cpp with freeze.sha256
  before the first and only reserved evaluation. Run both Gold (250 turns,
  Knight HP 25, one birth sweep) and pinned (200/30, converged birth) in
  that invocation. Pinned is sensitivity only. No replacement layouts,
  post-hoc subgroup exclusions, candidate edits or reruns after inspection.
* Score 1/0.5/0 for win/draw/loss. Within each layout average the 16
  candidate minus control scores. Resample whole layout means with
  replacement 10,000 times using Python Random(700996). Use sorted
  zero-based indices 249 and 9749. Advance requires the Gold lower bound
  at least +0.030 and every marginal difference at least −0.020 for
  both seats, HP 25–45, 50–70, 75–100 and every opponent including direct
  control. Both own zero-HP counts (T1–100 and T101–250) must individually
  be no higher than control. Count simultaneous deaths.
* Require deterministic standalone C++17, zero warnings and faults, later
  p99 below 10 ms and maximum below 20 ms via latency.py (includes I/O,
  repeated dev Siege sessions and probes). Require matching output hashes
  for O2 and ASan+UBSan strategy checks at count 10000 seed 995, passing
  test_cr007 and publish hygiene zero. HOLD on any failure.
* Report production, mined gold, drought and recovery separately. Collapse
  means first income zero after reaching three. Recovery means regaining
  three within 30 turns. Censor a shorter unfinished window. These
  measurements depend on survival time. Report endpoint HP margins among
  surviving pairs. Intervals describe layout variation only.

## Panel qualification before challenger work

Read-only telemetry on 42109365 has 59 wins, 40 losses and a draw. Two
losses ended by T100, 18 later by death and 20 at the limit. Seat 1 took
11 of the 20 deaths. Recorded boss traces 77, 101 and 202 show 92, 47
and 111 tower orders and first training requests on T45, T43 and T41.
Orders include travel and unsuccessful requests. The prior Gold command
audit shows production drought, hostile mining pressure, Giant purchases
and narrow HP losses. Include delayed investment and counterplay alongside
fast harassment. No access to opponent code or hidden state.

The seven new opponents share an independently written steering engine.
It evaluates projected endpoints, future tower coverage and reachable
pursuer distances from current sightings. It never calls a ranked policy.
Opening, economy, replacement, wave and counter-unit rules differ by
style. The eighth opponent directly includes the ranked release.
These are related scripts, not independent samples of ladder strength.

[Qualification](qualification.csv) uses the 48 development layouts in
both seats. Initial weak scripts were revised before locking. Final control
scores range from .4896 to .6927, aggregate .5599, no faults or warnings.
Denial and Tempo buy around T4.2, with Denial pursuing enemy mines and
Tempo reaching 1.73 peak Knight barracks on average. Siege buys .78
Giants, Fortress 1.48 Archer batches, Waves 1.73 multi-Knight orders,
Economy mines 1137 gold and Adaptive switches on observed towers,
barracks and HP (.42 Archers, .38 Giants). Columns measure opponent first
purchase (zero if absent), peak Knight barracks, purchases by type,
multi-Knight orders, blocked immediate mine payout and total income.
