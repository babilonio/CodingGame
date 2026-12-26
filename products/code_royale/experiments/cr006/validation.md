# Referee validation

The seeded map passed. **Continuous combat diverged on every state-bearing
trace.** Treat the benchmark as a controlled comparison in this port.
The local Kotlin sources could be read but no Kotlin compiler or game
engine build was available for a direct binary comparison.

## Sources and interpretation

The read-only referee checkout was csj/team-2 at
`349924a140258107a5f6f75d5d6bde717e12ae3b`. [Source hashes](kotlin.sha256)
cover all eight game files used. The offline statement fingerprint was
`Gold:f6e907bb97d774da936065518b390ab12ca00d5ffd45410b4ac7ecec32f7df37`.
The [C++17 port](sim.hpp) models decisions and outcomes. Rendering, HUD,
animations, engine scheduling and wall-clock timeouts are outside its scope.

| Rule | Port and Gold statement check |
|---|---|
| Profiles | Pinned uses 200 turns and 30 Knight HP. Live-Gold uses the statement's 250 and 25. Four staged games reach T250. Knight birth HP is absent from the diagnostics. Both profiles use equal starting HP drawn from 25 through 100 by fives, consistent with the Gold queen rule despite the table's 200. |
| Map | Java 48-bit Random, HP first, 12 pairs with rate 1–3, reserve 200–250, radius 60–90 then x/y in 1920 × 1000. Gold lists radii through 110. The narrower source interval reproduces the observed geometry. Restore rotational symmetry per pass, stop at the first sweep with no correction or 100 passes, gap 90. Snap, then add 50 reserve and one rate at each strict 500/200 center threshold. |
| Geometry and time | Queens start at (200,200) and (1720,800), radius 30, speed 60. Resolve initial overlap in doubles before rounding output. Normalize below 1e-6 to positive x, ignore zero unit location assignments, snap at turn end. Touch is strictly below 5 edge clearance. The unique touched site is reported, independent of the nearest site used in demolition. |
| Collisions | The statement gives relative weights. Use equivalent masses 100/20/9/4 for queen/Giant/Archer/Knight. Visit both directions in seat creep order, queens, then sites, clamping each outer body before its inner loop. Correct overlap above 1e-6 by inverse mass plus 1 per mobile body, or half plus 20 each for two sites. Skip static pairs only after proving disjointness and bounds. Up to 999 passes initially and after a completed batch, one sweep per movement fifth. |
| Observation | Both players receive each seat's creeps then queen in seat order, relative ownership and rounded positions. Source visibility is own structure or center distance below 300, including visible enemy mine rate despite the statement's enemy -1 shorthand. No staged input reveals all hidden reserves. |
| Commands | Process TRAIN atomically before queen action with starting gold 100. Duplicate, unaffordable, busy, non-barracks and wrong-side requests warn without spending. Unparseable commands and unknown IDs are faults. Distant BUILD moves. In contact, enemy structures and training barracks warn. Among two eligible builders discard index turn modulo two. Use zero-based turns as the statement specifies. Actual engine parity was not independently isolated. |
| Units | Knight/Archer/Giant cost 80/100/140, batch 4/2/1, train 5/8/10, speed 100/75/50, radii 20/25/40, Archer/Giant HP 45/200. Spawn at signed diagonal offsets starting at zero, step 30 toward the enemy queen, resolve the whole batch. New units do not age on birth. |
| Combat | Stable type order for five moves then attacks. Knights chase beyond 50 toward a point 3 from the queen, hit below 55 for one. Archers seek nearest enemy creep or follow own queen, stop at radii + 200, shoot below radii + 205 for 10 vs Giant or 2 otherwise. Giants seek nearest opposing tower or stay, then hit first touching hostile tower in site order for 80. |
| Phase order | Source refines the statement's simplified sequence. After attacks, creeps tear down only the nearest obstacle if a touching enemy mine, then age by one. Queens tear down the nearest touching hostile mine or barracks. Structures act in site order, so a later tower can see a new spawn. Remove dead creeps afterward. HP clamps to zero. Adjudicate both queens together, equal scores draw, fault score -1 distinct from death. |
| Towers | Source gives a new tower 200 HP but zero firing radius on its first action, despite Gold's immediate activation wording. Grow by 100 capped at 800. Fire using previous range even after lethal Giant damage. Nearest enemy creep including zero HP takes precedence over queen, strict center range. Add floor((range − distance + site radius)/200) to 3 or 1. Subtract 4, truncate sqrt((1000 HP + site area)/π) for surviving towers, discard depleted ones. No passive regeneration. |
| Mines | Start at one, increment to site cap, collect lesser of rate and remaining gold before removing an exhausted mine. Demolition and replacement preserve the deposit. |

## Continuous checks

[validate.py](validate.py) reads all ten manifest entries and all eight
diagnostics carrying state. The original seats and simultaneous output pairs
are preserved. Only the seed initializes the game. No state resets, debt,
or replay-specific adjustments. T1 in these tables is the first decision.
For source seeds 101 and 202, **48/48 site IDs, positions and radii and both
starting HP draws (80 each) match**. The six other traces also pass geometry
and starting HP. The first discrepancies below are shared across both
profiles in turn and field. Values shown are recorded → live-Gold.

| Diagnostic seed | Compared / recorded turns | First mismatch | x,y errors observer / other | HP errors observer / other | Touch | Gold / income | Damage | Enemy Knight count / distance |
|---|---:|---|---|---|---:|---|---:|---|
| 815234871 | 42/42 | T8 x 1532→1531 | 29,26 / 14,12 | 10/19 | 8 | 0/0 | 11 | 7/19 |
| 84586376 | 48/48 | T21 other x 1435→1433 | 11,11 / 22,24 | 4/27 | 0 | 13/13 | 9 | 8/17 |
| 480132855 | 57/57 | T7 nearest 1466→1462 | 42,35 / 30,31 | 36/33 | 8 | 31/5 | 19 | 16/47 |
| 530145547 | 51/51 | T10 x 434→432 | 21,26 / 20,22 | 30/32 | 5 | 20/3 | 15 | 10/37 |
| 844936335 | 38/41 | T23 nearest 935→929 | 6,10 / 15,14 | 0/13 | 0 | 6/6 | 7 | 4/9 |
| 77 | 213/215 | T7 x 254→255 | 160,160 / 74,88 | 152/191 | 15 | 155/44 | 38 | 20/66 |
| 101 | 84/108 | T20 other x 1282→1283 | 37,38 / 38,32 | 24/63 | 2 | 0/0 | 31 | 22/32 |
| 202 | 155/203 | T20 other x 1402→1401 | 59,53 / 86,87 | 95/135 | 6 | 103/1 | 51 | 31/92 |

Entries count mismatches, including absent nearest Knight represented by
-1. Across 688 observed inputs, touch mismatched 44 times, cash 328, rate
72 and own tower count once. Enemy tower count differed 72 times. Of 239
detailed inputs, own tower minimum and maximum HP differed 2 and 47 times.
Only aggregate tower health and creep statistics were available. Damage
mismatched on 181 of 1,360 consecutive queen HP differences, including
false positive events. The last action has no next observed input.

Geometry and initial conditions are much better identified than combat.
For example, the other queen's T20 x under pinned was 1278 and 1409 on
101 and 202. Changing Knight HP alone does not remove the first errors.
Offline exploratory checks on diagnostic traces varied spawn offsets,
initial advancement, spawn collision iteration count, collision order and
movement subdivisions. None eliminated the first differences across the
panel. No such variations were carried into either profile. Hidden unit
positions, exact collision histories, target choices and individual damage
sources cannot be verified from these logs.

## Gold command streams

Cells give last simulated turn and seat 0 / seat 1 HP. An asterisk marks
a **censored** replay with both queens alive at command EOF before the model
limit. There is no basis to invent further commands or claim that duration
matched. Warnings are counts in recorded / live-Gold / pinned order. The
last column counts unmatched live-Gold (turn, seat, warning text) entries
in both directions.

| Game | Our seat | Recorded | Live-Gold | Pinned | Warnings | Different |
|---|---:|---|---|---|---|---:|
| 952683306 | 1 | 47 21/0 | 47 18/7* | 45 12/0 | 0/0/0 | 0 |
| 952943949 | 1 | 88 66/0 | 88 71/18* | 52 61/0 | 0/0/0 | 0 |
| 952693268 | 0 | 113 0/10 | 113 32/22* | 86 58/0 | 0/1/2 | 1 |
| 952704649 | 1 | 125 36/0 | 125 33/12* | 119 0/0 | 9/9/9 | 0 |
| 952693130 | 1 | 151 42/0 | 151 16/34* | 151 5/0 | 2/3/4 | 3 |
| 952942106 | 1 | 250 85/20 | 250 84/49 | 179 72/0 | 0/0/0 | 0 |
| 953037184 | 1 | 250 26/25 | 250 18/19 | 133 10/0 | 0/1/1 | 1 |
| 952708213 | 0 | 250 64/67 | 250 71/70 | 200 58/65 | 0/1/1 | 1 |
| 952691468 | 0 | 35 25/0 | 33 28/0 | 32 29/0 | 4/4/4 | 0 |
| 952703558 | 1 | 250 32/90 | 232 0/90 | 181 0/87 | 0/1/1 | 1 |

Live-Gold reproduces three terminal durations, five complete warning streams
and zero exact final HP pairs. Both narrow losses flip outcome. Pinned
reproduces one terminal duration. These counts use natural termination or
the available prefix, so a model that ends early cannot reproduce subsequent
warnings. No platform test games were run.

[Mechanics tests](mechanics.cpp) isolate parity, first-turn range, repair
cap and decay, simultaneous training and replacement, atomic rejection,
birth HP, lethal Giant hits, zero-HP targeting, final mine payout,
demolition, visibility, contact boundaries, Archer damage, invalid order
scoring and ordered clustered separation. The regression suite also pins
both geometry digests and both no-action horizons. They test the port's
interpretation, independently of end-to-end live fidelity.
