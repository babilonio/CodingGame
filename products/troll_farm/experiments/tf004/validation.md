# Archive checks

Before policy development, the unmodified TF-003 replay and comparator matched
all ten old games and twelve additional games including both linked candidate
reports. The local Java checkout was clean at
`290129129db7a7539d98739ebdb0ed63ee6ceb50`. The Silver rules and archive
digests are in evidence.sha256. This checks recorded referee outcomes, without
building Java. Sorted event lists retain multiplicity and failures. Every
reported move, stationary position between frames, terminal flag, turn count
and score pair matched.

Two differences from the brief concern interpretation of the records.
In 953414364 the T88 2402 took **32** wood from our trees. **28** came from
water-adjacent cells and four from dry cells. In 953401876 the opponent
already led 254–244 after T299. We dropped one on T300 and lost 245–254.
953403370 did reverse on T300, from 168–164 to 168–180. A four-wood
deposit beats a four-point lead. In 953404095 a 312–309 lead became
312–318 on T299, ending 314–319. Late cargo matters before the last turn.

## Evidence and economics

The original suite covered 2,868 turns, 15,884 summary events and 7,740
reported moves. The extension covered 3,600 turns, 16,549 events and 7,499
moves. All 32,433 events matched, including repeated messages. The
comparator checks unchanged locations for previously seen units without
a reported move. The existing mechanics checks also passed. Replay validates
these traces, without proving equivalence on every possible map or malformed
referee command.

[Accounts](economy.json) use absolute seat and unit IDs. The last five score
pairs put the archived candidate first. Bag and stock order is plum, lemon,
apple, banana, iron, wood. Hire cost and shortage order is plum, lemon,
apple, iron. Deficit changes start at T0 or the last successful hire, measured
against the next actual purchase. These are retrospective, with no inference
of the opponent's intended build. Final stocks reconcile to opening stock
plus deposited bags less withdrawals and training on each side.

A path begins with the post-action bag on acquisition. Its age resets on
any change of contents. Repeated movement counts returns to a visited cell
with that bag, excluding stationary ticks. Effective idle categories include
a stationary MOVE, no effective order while loaded, a possible short wait on
a mature empty tree, and other inactivity. A cooldown alone cannot prove
intent. In benchmarks the stricter cycle flag requires both duration and
repeated cells, including waits. Simultaneous collection totals count all
items won by each entrant. Duplication counts only the excess over the
pre-action fruit count or felled size. Record ownership on successful
planting, clear it on destruction and count replanting by the former owner
on the same cell. The ledger reports wood by origin, fruit raids and the
wet subset of wood raids.

| Archive | Observed behavior (our score first) | TF-004 diagnostic score |
|---|---|---:|
| 953404757 | 156–338. Worker 0 acquired one wood on T9 and kept it T10–300, 144 revisits, no drops. Team idle 149, zero blocked. | 602 |
| 953414364 | 167–420. T88 2402 banked 72 wood, including raids detailed above. | 632 |
| 953410824 | 195–301. Mixed orchard reached five workers with hires T1, 56, 127 and 172. | 439 |
| 953401876 | 245–254. A T299 enemy wood deposit preceded the small T300 recovery. | 495 |
| 953403370 | 168–180. The enemy's last 16 points arrived on T300. | 420 |
| 953407547 | 188–309. Three enemy workers took 1, 2 and 48 wood from our trees. | 480 |
| 953378791 | 260–333. T84 2422 after the first generalist. | 607 |
| 953378906 | 104–146. First successful hire was 2412 on T154. | 318 |
| 953404095 | 314–319. Enemy banked two logs and one fruit on T299. | 490 |
| 953413033 | 255–260. Six mined iron left unused. TF-004 mined six and spent all six. | 536 |
| 953402625 | Positive control 418–383. | 569 |
| 953410399 | Positive control 402–162. | 513 |

[Diagnostics](diagnostics.csv) run from T1 on the recorded map. They remap
opposing commands by hire ordinal and omit orders for missing workers.
Recorded commands cannot adapt to changed game states. These scores test
regressions and have no weight in qualification or the holdout. On 953404757
the candidate made 119 team drops with 32 idle worker-turns and maximum bag
age 11. All 22 runs had zero candidate blocks, failed orders and sustained
cycles. The three older stall cases 947679002, 947679932 and 948895745 made
their first deposits on T3, T3 and T7. The candidate declined the T138 hire
on the original 947680330 state. The original comparator retained the
single-order deletion counterfactual. Orchard controls 947679308 and
947680422 scored 666 and 532, but harvested only 3 and 144 apples. The
strategy shifts production heavily toward wood.

## Local verification

44 product tests passed, including eight new checks. The C++17 optimized
and combined ASan/UBSan builds each passed the ten exact and two flexible
decisions, four-turn sequence and 11,000 interactive turns at seed 995.
An initial equal-value apple site broke the sequence. Restoring the smaller
x-coordinate tie break fixed it before the candidate freeze.

The independent stress run used malformed inputs, a 300-turn 32-worker
congestion case and 11,000 additional turns at seed 20261226. Wall times
in ms include process startup for the first turn and pipe I/O. These are
observations on the local machine. No sanitizer errors were reported.

| Build and sample | n | p50 | p95 | p99 | Maximum | Limit |
|---|---:|---:|---:|---:|---:|---:|
| O2 first | 38 | 2.3069 | 2.8145 | 2.8150 | 2.8150 | 1000 |
| O2 later | 11262 | .0701 | .1179 | .1374 | .2657 | 50 |
| Sanitized first | 38 | 9.4622 | 11.1051 | 11.6040 | 11.6040 | 1000 |
| Sanitized later | 11262 | .2197 | .4294 | .6243 | .9643 | 50 |

The clean build reproduced all archive accounts and diagnostics, and
the aggregate development results across 25,600 simulations. The sole
holdout produced 4,224 fixture rows. The offline audit recomputed the
reported means and intervals from those rows without running more games.
