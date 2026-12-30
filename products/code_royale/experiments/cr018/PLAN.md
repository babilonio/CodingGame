# CR-018 | Test early defense and coordinated siege against Legend pressure

**Proposed offline experiment.** Phase 1 ends with this plan. No candidate, allocated split, test game or submission. Before Phase 2, freeze the ticket, cost cap, manifests and predicates under [factory SPEC](../../../../factory/SPEC.md) and [ONBOARDING](../../../../factory/ONBOARDING.md). Numbers below are proposed decision thresholds, not estimated gains.

## Decisions from [forensics](forensics.md)

1. **B first, with D as an audit.** CR-015 already scores 93.62% against the seven scripts. Across 54 losses, enemies bought Knights by T8 in 20 games, used ≥3 Giants in six and bought simultaneous Knight batches by T40 in zero. Create harder families around those behaviors. Nominal physics reproduced zero exact endings in 70 logs. Preserve all four profiles and gate claims about timing on their agreement.
2. **C next.** Test an opening portfolio against the first two waves, then a separate siege scheduler. Opponents trained first in 15/16 close losses. Across profiles the five close games with later Knight openers showed the larger T40 deficits. Matching 51 late buys and ordering 29 Giants still left ten enemy Queens within five HP of starting health. In deaths the 83/271 post-T40 Knight deficit suggests a separate need to recover protected production.
3. **Isolate directional effects.** T1–15 choices mirrored correctly. The directionless heading set at release line 596 did not. The 17 shared opponents give inconclusive seat tests. No Seat 1 bonus, blanket earlier rush, universal mine lock or global Giant increase.
4. **Defer A.** A leaf fitted to late reconstructed HP would be unreliable given 17.69–19.94 combined HP error in four-point median defeats. Reconsider learning only on fresh offline continuations if the panel reproduces the failure and C stalls.

## Source locks and experiment ownership

Base revision `974e9edd2324b7faad10a954785ab9b8ae65aecd`. C++17, two flushed lines, rules `Legend:f6e907bb97d774da936065518b390ab12ca00d5ffd45410b4ac7ecec32f7df37`. Preserve the reference bot and all archives. Record the new implementation revision, dependency hashes, compiler and flags, binaries, protocol, deterministic RNG versions and report digests before each comparison.

| Arm | Exact change | Purpose |
|---|---|---|
| R | [Released CR-015](../../releases/42147867.cpp), SHA-256 `9a37d06fb6eb04c02dc18abdf3358df2430097747426624b8a194853dee5754b` | Live comparator |
| B0 | [Verified CR-017](../cr017/candidate.cpp), SHA-256 `6a2f5fcf0f39f474e840116ff31921e81607b9b3bdce02ff542e2ee5e8eec5ce` | Mandatory development baseline and parent of every new arm |
| M | B0 + rotate only the directionless five-heading set by home side | Isolate line 596, preserve spawn sign, public order and root count |
| O | B0 + opening portfolio only | First-wave protection and mine recovery |
| S | B0 + attack scheduler only | Giant value vs a banked Knight wave |
| OS | Both C changes on B0 | Interaction and leave-one-change-out comparisons |
| F | Strongest eligible O, S or OS, optionally plus M | Freeze exactly one finalist |

B0 preserves the 690 px radius, eight slots and contact order. Strictly closer Knights precede distance ties, which use public order. Reproduce the targeted fixture, 10,000 random cases and strict/sanitized mechanics. Historical zero differences in 2,304 rows confer no new qualification. Never replay that spent development split.

## Build the measurement system

**D diagnostic.** Reproduce the 70-log audit as a fixed diagnostic corpus only. Compare full-depth command prefix, warning mismatch, actual duration, HP pair error and score sign separately by ending and seat. Inspect first mismatches near T20–40, ordered collisions, birth displacement and TRAIN rejection. Add independent synthetic one-step fixtures for observed discrepancies. No model selection or labels from replay layouts. A replacement physics variant requires a separate proposal, a disjoint archived check set, ≥20% lower mean paired HP error and ≥3 turns longer median policy prefix without worse warning agreement. Keep gold, converged, drift_a and drift_b frozen throughout CR-018. If a target effect reverses across profiles, hold it for calibration.

**B families.** Build three public-observation challengers. Keep the existing seven scripts and five historical opponents as regression controls. Group variants and shared decision engines under a single family before scoring.

| Development family | Behavior to reproduce on calibration layouts |
|---|---|
| Fast fortress | First Knight by T8 in ≥50% of games. In ≥40% of T150 survivors hold ≥4 towers at T150. Favor one production site and frequent repairs. |
| Staggered economy | Invest in replacement mines, time the second single wave around T25 and attack continuously. In ≥40% of T100 survivors buy ≥5 Knight batches by T100 without simultaneous orders. |
| Repeated siege | Rebuild and reattack walls. Against a scripted durable wall, ≥25% of T200 survivors buy a third Giant or a Giant after T180. Exercise Archer response separately as a diagnostic fixture. |

Require ≥32 distinct layouts for each behavioral denominator. On 96 fresh calibration layouts, both seats and all profiles, run each script against B0, R, the other challengers and a wall control. Require zero faults/warnings, ≥20% raw wins vs B0 pooled and ≥10% per profile, plus the stated signature. If weak, allow one bounded CMA-ES search on calibration only (seed 18018, population 8 × 6 generations per family, 16 fixed calibration layouts, both seats and all profiles). Vary opening delay, repair level, mine target and wave spacing. Optimize worst-profile points subject to signature and legality. Freeze winners and all negative results. No repeated search after the cap. A weak or duplicate family stays diagnostic and blocks the planned matrix.

Tier 3 separately calibrates two independently written, unseen families under the same strength and legality bars. Reserve a mobile mine-denial policy for validation and a reactive wall/pressure switcher for sealed qualification. Withhold whole implementations, variants, metrics and rows from developers. Audit independence by decision logic and action traces. Merely changing constants cannot create a holdout.

## Hypotheses and development stop

Use public information only. For each comparison lock both seats, same layout and opponent, all four profiles and deterministic full-depth adapter. No tuning on validation or sealed results.

- **M** must reduce rotation mismatches ≥10% relative on fresh paired public states, preserve all protected openings and TRAIN, and improve Seat 1 points without reducing Seat 0. Check paired ID swaps, equal-site costs, order ties, spawn offsets and collision pushes separately. Include M only if it also passes these tests on the chosen C arm. Otherwise retain B0 behavior.
- **O** compares the current opening, earlier second cover and protected mine recovery via bounded portfolio search. Replan on visible barracks, cooldown changes or mine loss. Score the next two wave arrivals, damage, cover and surviving income. Require ≥2 HP improvement in mean T40 own-minus-enemy margin on baseline-exposed first waves, no lower T80 mine rate and no increase in deaths through T100.
- **S** compares immediate Giant, delaying for a timed follow-up, and synchronized Knights against visible walls. Estimate contact time including training, travel and remaining horizon. In baseline games facing ≥3 towers by T150 and finishing at T250 within 15 HP, require ≥2 extra enemy HP removed on average and ≥25% fewer Giant purchases without a Knight within 0–15 turns. Require nondecreasing T181+ Knight purchases per baseline T181 exposure. Zero production after death counts as zero.
- **OS** must pass both mechanism gates and beat the better single arm by ≥0.5 pp to justify combining. Run at most one configuration per named arm plus one M combination. Choose by highest minimum profile gain vs B0, then pooled gain, then smaller source. No eligible arm means HOLD.

Define exposure from the comparator alone. First wave means a hostile Knight within 430 px by T40. T40 lead and deficit strata use the sign of comparator HP margin, with ties reported separately. Use terminal HP carried forward and zero future production for early endings. Include candidate deaths in every baseline-exposed pair, report common and full-horizon survivors separately, and require ≥32 distinct layouts per targeted stratum. A missing denominator is inconclusive.

## Split discipline and decision gates

Tier 3 reconstructs the [spent registry](../cr015/final_qualification_split.json) before allocation. Verify all **3,557 historical effective 48-bit identities** (3,077 + 480), then union every later inspection, private fixture, calibration, training and replay layout including these 70. Compare `seed & ((1ULL << 48) - 1)` across every source. Reject aliases, unknown provenance, duplicates and stratum drift. Never reuse any spent identity. Generate private ordered cohorts with the factory registry and fresh private entropy. Pin exclusion, raw, ordered and effective hashes plus counts. Mark each cohort spent before its first game. Resume only identical missing keys after interruption. Never redraw or edit old ledgers.

| Stage | Fresh layouts | Opponents | Required result |
|---|---:|---|---|
| Calibration | 96 (6 per HP) | B panel and reviewer controls | Strength, behavior and independence above |
| Dev | 160 (10 per HP) | 3 challengers + 12 regression controls | F ≥+2 pp vs B0 on challengers, positive each profile, pass selected mechanisms and safety |
| Validation | 320 (20 per HP) | 3 challengers + unseen validation family + 12 controls | Frozen R, B0, F. All confirmation gates below |
| Sealed | 480 (30 per HP) | 3 challengers + unseen sealed family + 12 controls | Same hashes and gates, single independent readout |

Sixteen starting HP values from 25 through 100. At 16 opponents × two seats × four profiles × three sources, validation costs 122,880 games and sealed costs 184,320. The larger sealed stage follows CR-015's layout count. It provides 480 independent layout clusters, not 184,320 independent samples. Before spending validation, estimate precision from dev layout variance. If projected 95% half-width exceeds 2 pp at 480, stop and redesign prospectively.

**Confirmation gates** apply separately vs R and B0 on both fresh stages. Use win/draw/loss points 1/0.5/0. Weight challenger families equally, then profiles and seats equally. Bootstrap whole paired layouts within starting HP, 10,000 resamples with seed 18019. Report paired 95% percentile intervals. Never pool stages to rescue a miss.

- Challenger gain ≥2 pp and lower endpoint strictly above zero. Require positive gain for each physics profile, each seat, the withheld family, each leave-one-family-out aggregate and both T40 lead and deficit groups. Report every family × profile × seat and HP stratum, including negatives.
- Preserve arm-specific gates. Regression panel gain ≥−1 pp pooled and ≥−2 pp per profile and fortress group. No more T100 deaths overall or per seat. Retain ≥95% of baseline challenger wins and convert ≥5% of baseline losses to wins. Require nondecreasing late Knight purchases per exposed game. Apply safety and mechanism thresholds on dev vs B0 as well.
- Verify every planned key exactly once, immutable transitive sources, executable and row hashes, score invariants and zero warnings/faults for both sides. Inject wrong seat, missing row, duplicate alias, hidden-state use, stale binary, zero lower bound and dropped early death. Require the intended rejection for each. Any defect or missed gate stops advancement. Missing evidence is HOLD. Retire inspected cohorts even on failure. A new candidate needs fresh validation and qualification.

## Runtime, review and release boundary

**Tier 1** owns offline fixtures, telemetry, challengers, strict builds and latency harnesses. **Tier 2** implements isolated strategy arms and development ablations. Neither receives credentials or holdouts. **Tier 3** separates implementer and independent reviewer, audits exclusions, freezes the matrix and reproduces all gates on the exact revision. Preserve failures and review notes.

Require `make PRODUCT=code_royale phase2`, candidate-specific strategy, protected sequences, mutations, private fixtures, strict C++17 warnings as errors, ASan/UBSan and one standalone source **<100,000 bytes**. CPU only. Reserve a legal two-line fallback and share the 18 ms cooperative deadline across macro and raid planning. Cap the portfolio at three plans, two wave events each, with ≤2 ms for macro work. Publish only complete layers.

Run three protocol passes over inherited economy/raid/late/crowd streams plus 24-site maximum branching, simultaneous births and siege switches. Test optimized, judge-default and true unoptimized builds with the optimization hint disabled. Include launch, input and flush. Require first turn <1,000 ms, later p99 ≤25 ms and maximum <50 ms in every pass. Optimized output must match full-depth with zero cutoffs. Log fallback and depth distributions in all builds. Force depth 1 for legality and deterministic fallback, depth 4 for paired strength on the same keys against equally capped R/B0. Require positive challenger gain in each profile at depth 4 and ≤4.17 pp loss vs F full depth. Fail on any unsupported command, missed deadline or incomplete full-depth adapter search.

**Deferred A** needs a new plan and fresh exclusions. Train a compact residual leaf on development-only continuations balanced over all four profiles with whole families withheld. Seed 18020, freeze feature order, normalization, optimizer and sample hashes. Compare hand leaf, float and int8 export. Round scaled weights to nearest, clamp to ±127, generate a deterministic C++ array and scales, and verify feature-vector parity and byte hash on clean rebuild. Limit encoded table to 8,000 bytes within the same source and latency gates. Use at most the available RTX 3060 (12 GB VRAM) and 32 GB RAM offline. Require configured external model storage outside the checkout for large data, buffers, checkpoints and weights. Fail closed if unavailable. No GPU inference or end-to-end policy.

**Zero live games and submissions in this plan.** Only independent PASS can support a separate authorized Tier 3 proposal. Recheck account, rules, authority, current source and quota. Use one bounded `factory.job`, freeze paired keys and positive threshold, sanitize and dry-run, then serialize any authorized screen. Stop on faults, missing pairs, ambiguous requests or non-PASS. Require separate release review, one authorized submission, byte-identical readback and league-separated monitoring.
