# Coders of the Caribbean

The [puzzle](https://www.codingame.com/multiplayer/bot-programming/coders-of-the-caribbean) was already in Silver when onboarding began on 30 December 2026. The [previous release](history/attribution.json) is submission 17169922, settled at 100%, Silver 1111/1417, rated 12.43 against a 30.19 boss. Its 153 battles since promotion on 27 November were 80 wins, 72 losses and one draw.

## COTC-002 sealed qualification

Kimi 3.1 Pro approved spending **only sealed offline qualification split 02** (0 CRITICAL / 0 HIGH findings; 1v1 stratum and hunter subgroup to be inspected before authorizing any live games). The [candidate](experiments/cotc002/candidate.cpp) and [gate manifest](experiments/cotc002/gates.json) remain frozen for Silver, and all COTC-002 live games and submission remain unspent. See [COTC-002 review notes](experiments/cotc002/README.md).

The new fleet planner accounts for simultaneous collisions, evasive steering, shell threats, mine traps and usable rum. All 110 Silver games replayed with matching terminal scores and orders. All 26,463 motion stages agreed with the pinned Java referee. On 288 development pairs, the gain over COTC-001 was +0.2240 points per game with a 95% interval of +0.1493 to +0.2986. Single-ship improvement remains uncertain. Strategy passed 5,000 turns and ASan/UBSan passed 1,000. Across 2,187 timing requests, maximum latency was 7.11 ms on turn zero and 2.74 ms later. The source is 24,336 bytes.

## COTC-001 qualification

**Submission 42154895 settled first in Silver at 100% on 30 December 2026.** At 16:25 UTC it ranked 1/1,417 in Silver and 349/5,137 overall, rated 32.76 against the 30.66 boss. CodinGame confirmed eligibility for the next promotion run, expected around 18:55 UTC. Gold and Legend remain unverified.

[Attribution](history/attribution.json) covers all 110 completed Silver games from the release at 16:21:48.605 UTC to this snapshot. The bot won 89, drew two and lost 19, with no attributed faults. The Silver interval remains open until the league history records an exit.

All six gates passed. Kimi 3.1 Pro independently approved release with no critical, high or medium findings. The authorized dry run passed, followed by one ranked submission. The returned source matched all 10,032 bytes of the reviewed candidate with SHA-256 `62f6740f31d3a50336b87249414111b4369fed9db11c0c51f712621f898cbea4`.

Kimi 3.1 Pro approved the sealed split with no critical or high findings. The [candidate](experiments/cotc001/candidate.cpp), [development evidence](experiments/cotc001/evidence.json) and [gate configuration](experiments/cotc001/gates.json) stayed frozen throughout qualification. The [review instructions](arena/README.md) describe the protocol. **Split 01 is spent.** Recompute the statistics from the saved matrices without rerunning qualification.

The [sealed matrix](experiments/COTC-001.gates.json) passed all 20 predicates on 96 fresh layouts, 32 per fleet size. Across 576 pairs (1,152 offline games), the candidate went 574–2–0 and the incumbent went 179–6–391 in wins, draws and losses. Mean gain was **+0.6823 points per game** with a 95% interval of **+0.6372 to +0.7240** from 2,000 whole-layout bootstrap samples using seed 43.

| Opponent family | Gain | Lower bound with family omitted |
| --- | ---: | ---: |
| Battery | +0.8411 | +0.5521 |
| Convoy | +0.8984 | +0.5182 |
| Pursuit | +0.3073 | +0.8203 |

Gains were +0.6840 and +0.6806 in seats 0 and 1, and +0.6068, +0.7240 and +0.7161 for fleets of one, two and three ships. All eight fault and warning counters were zero. The bridge aborts on invalid orders or process failures and has no separate warning channel. The near-perfect candidate score limits how well this panel can distinguish stronger bots.

The [Silver screen](experiments/COTC-001.paired-summary.json) passed on all eight predeclared pairs. The candidate won seven and lost one. The incumbent won four and lost four. Three outcomes improved, five stayed the same and none worsened. Mean gain was **+0.375** against a minimum of +0.125. Neither side recorded a fault. These 16 test games covered both seats and all three fleet sizes. This small screen cannot establish promotion or settled league strength.

The job ran a byte-identical working copy of the predeclared plan so the original remains available for the development audit. The completed copy and all replay reports remain private. The paired summary contains only aggregates and digests.

## Run locally

From the repository root, use the standard Phase 2 checks. These need Python and a C++17 compiler. The [online judge's referee](https://github.com/CodinGame/coders-of-the-caribbean) and Java 17 are needed only for the local match and replay tools.

```sh
make PRODUCT=coders_of_the_caribbean phase2
python3 -m products.coders_of_the_caribbean case fleet
python3 -m products.coders_of_the_caribbean probe 5
python3 -m products.coders_of_the_caribbean.arena.latency
```

[bot.cpp](bot.cpp) and [reference.py](reference.py) are the nearest-barrel port pair. Each reads a complete turn and emits one order per surviving friendly ship in input order. The protected sequence exercises three, two and one ship. [contracts.py](contracts.py) checks count, geometry, syntax, speed and cannon range. Historical logs allow ignored out-of-bounds shots from the old submission. The current offline checks reject those shots.

COTC-001 searches six turns ahead with a beam of 40 distinct poses per ship. It reserves friendly hulls and nearby rum, remembers mines beyond visibility, projects enemy motion and cannon impacts, and considers firing when coasting. It approximates collisions using occupancy penalties. It does not model every simultaneous movement or enemy decision and does not lay mines. The independent Java referee determines match outcomes.

## Campaign

[The objective](objective.json) requires settled Legend. Campaign `cotc-legend-01` has committed two of 12 attempts, used 16 of 160 external evaluations and made one of six releases. [COTC-001](tickets.json) and its job are complete. The [queue history](history/tickets.json) records the reviews, release and COTC-002 review request.

Keep the prior source, logs, seeds, matrix CSVs and live plan private under the ignored product run directory. The factory stores context-keyed observations in one telemetry database. On promotion, read the live rules and league history again. Bound each slice by its actual UTC entry and exit times, use the matching rules fingerprint, and verify the current submission before ingesting. Use explicit battle IDs for an older context when the live fingerprint has changed. Check for 100% settlement and completed Legend battles on the verified submission before reporting success.
