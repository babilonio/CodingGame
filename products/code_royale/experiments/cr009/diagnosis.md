# What the screens tell us

CR-005 passed a lower-league screen and settled 59–40–1 in Gold. CR-006
cut early deaths but increased late deaths and lost badly against denial.
CR-007 and CR-008 won their own offline comparisons (+15.60 and +24.15 pp)
but scored 2/8 and 3/8 against different, tiny screens with 3/8 controls.
These samples cannot estimate ladder lift precisely. They expose failure
modes the old average concealed.

## What is observable

[evidence.py](evidence.py) verifies the two local paired reports against
all 32 raw file hashes and scores. Read both command lines in seat order.
Orders below are **recorded**, counting each barracks ID, T181 onward.
A BUILD can be travel. The three wins lost on screen 8 were:

Pair (zero based) | HP live, control → 8 | TRAIN IDs | MINE orders | TOWER orders | enemy TRAIN IDs
---|---|---|---|---|---
0 (Boss) | 55–0 → 53–73 | 6 → 3 | 42 → 8 | 3 → 34 | 2 → 4
4 | 66–33 → 53–71 | 6 → 1 | 32 → 16 | 29 → 22 | 2 → 5
6 | 38–10 → 0–46 | 5 → 0 | 17 → 13 | 33 → 20 | 2 → 5

The Boss loss began before the finale. Both ordered a Giant (T148 vs
T140), then the release fielded paired Knight orders T164 and T180.
CR-008 trained from a single site T157/178/201/221/241. In pair 4 the
first two orders matched, the third slipped T34 → T64, and CR-008 never
used a second barracks. In pair 6 its final order was T164, 85 turns
before death. Fewer towers ordered in the latter two losses rule out a
uniform repair explanation. CR-008 pulls dodges toward damaged towers,
repairs to 700 even at zero income, prioritizes three towers before
production, can hold cash without two ready barracks, and stops training
in the last five turns. Frequent enemy waves can keep the queen in
defense and out of mines long before that cutoff. Giant spending alone
cannot explain the collapse. In the port the three late payouts sum to
1156 → 385 and zero-payout turns 0 → 68, including 23 turns without a
Knight barracks in pair 6. These are hypotheses from truncated,
divergent trajectories. Incoming pressure can cause as well as result
from loss of income. Never infer actual cash or rebuilds from stdout.

## Physics audit

Verified all nine [Kotlin hashes](../cr008/kotlin.sha256) at
349924a140258107a5f6f75d5d6bde717e12ae3b. Retain the audited
[CR-008 port](../cr008/sim.hpp) and [rule caveats](../cr006/validation.md).
Kotlin uses 30 Knight HP and converged post-batch separation, 5 movement
fifths, ordered directed collisions, site-order fire on previous radius
and end-turn snapping. Live traces reach 250, and 25 HP fits much
better. One birth sweep is empirical. Parity of contested builds,
collision order and unseen engine changes remain uncertain.

Open-loop command replay, no state correction, horizon 250 throughout.
Run the corresponding original bot on the simulated observations in
parallel. Stop at simulated death or recorded EOF. Require actual
simulated termination for duration agreement. Never count truncated
games still alive at EOF as exact durations.

Knight HP / birth sweeps | summed absolute HP error | exact duration /32 | sign at stop /32
---|---:|---:|---:
25 / 0 | 424 | 21 | 25
25 / 1 | 376 | 18 | 25
25 / 2 | 385 | 17 | 25
25 / converged | 396 | 18 | 25
30 / 1 | 1151 | 5 | 23
30 / converged | 1158 | 3 | 23

No exact HP pair in any profile. Median matching own-command prefix
25 turns throughout, an upper bound on state agreement. Primary has
2906 mismatches in 6986 simulated decisions and 43 simulated warnings.
Screen 8 pair 5 challenger stops T53 as a win vs actual T202 loss.
Matching a score sign under forced commands cannot validate reactive
opponents or a counterfactual. Keep 25 HP and vary birth convergence
alone as a sensitivity check.

## Opponents before tuning

CR-008 used seven styles on one engine and two relatives of the candidate.
The common three-tower target, routine Archer style and shared kiting
underrepresent sustained rebuilding, varied openings and independent
responses. Exclude all relatives. Two engines now consume public
observations only. New ring scripts expand around defended mines and
simulate local pursuit. Empress builds up to six towers, Rampart favors
cheaper repairs and a forward barracks, Grow adds a second producer and
Giant pressure. Existing wall and blitz stress early defense and multi-
barracks attacks. These are five scripts, **two** families. A preliminary
two-move distance heuristic left the control scoring .849 against the
Boss proxy. Replaced that weak steering with four-step collision search
before qualification. This uses port collision code and shares its bias.

Sample | first TRAIN / tower | total / late TRAIN | peak Knight sites / towers | heavy tower-turns
---|---|---|---|---
8 Boss logs | 11.50 / 15.50 | 14.25 / 3.25 | 1.50 / 5.62 | 285
Empress vs control | 11.98 / 15.32 | 14.24 / 3.72 | 1.35 / 5.54 | 411
24 Gold logs | 17.25 / 18.96 | 13.25 / 2.50 | 1.33 / 4.42 | 149
Rampart vs control | 12.73 / 15.48 | 15.11 / 3.98 | 1.48 / 4.67 | 172
Grow vs control | 12.43 / 15.86 | 12.47 / 2.65 | 1.56 / 3.76 | 185

Log timings and counts use first orders and requests (including retries).
Peak counts and tower-turns at ≥600 HP use reconstructed states.
Simulation uses accepted orders and completed builds. The Boss proxy
over-armors, Gold starts too quickly, and the two stress scripts peak
below three towers on average. No claim of opponent identity or matched
strength. [Dev qualification](qualification.csv) still predicts .4542 →
.5823 / .6271 for 7 / 8. It reproduces higher enemy HP for 7 and flags
8's late Knight decline (2.63 → 2.27), including against Empress (2.36 →
1.93). A ranking based solely on mean score would repeat both failures.
