# Coders of the Caribbean

The [puzzle](https://www.codingame.com/multiplayer/bot-programming/coders-of-the-caribbean) was already in Silver when onboarding began on 30 December 2026. The [existing release](history/attribution.json) is submission 17169922, settled at 100%, Silver 1111/1417, rated 12.43 against a 30.19 boss. Its 153 battles since promotion on 27 November were 80 wins, 72 losses and one draw.

## COTC-001 qualification

**All six gates passed and Kimi 3.1 Pro recorded independent final release approval (`APPROVE_RELEASE`; 0 CRITICAL / 0 HIGH / 0 MEDIUM findings).** Executing authorized live release for COTC-001.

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

The experimental bot searches six turns ahead with a beam of 40 distinct poses per ship. It reserves friendly hulls and nearby rum, remembers mines beyond visibility, projects enemy motion and cannon impacts, and considers firing when coasting. It approximates collisions using occupancy penalties. It does not model every simultaneous movement or enemy decision and does not lay mines. The independent Java referee determines match outcomes.

## Campaign

[The objective](objective.json) requires settled Legend. Campaign `cotc-legend-01` has reserved one of 12 metered attempts (0 committed), used 16 of 160 external evaluations and made zero releases. The ticket planner created [COTC-001](tickets.json) and the queue records the [final review request](history/tickets.json). Job `job-1798644440114246215-b269a167`, owned by `astra-implementation`, has used all 16 test games and still has one submission available. Its single 24-hour attempt ends on 31 December 2026 at 15:27:20 UTC. If the job expires, start a new bounded attempt through the factory and rebind evidence before spending anything.

Keep the prior source, logs, seeds, matrix CSVs and live plan private under the ignored product run directory. The factory stores context-keyed observations in one telemetry database. On promotion, read the live rules and league history again. Bound each slice by its actual UTC entry and exit times, use the matching rules fingerprint, and verify the current submission before ingesting. Use explicit battle IDs for an older context when the live fingerprint has changed. Check for 100% settlement and completed Legend battles on the verified submission before reporting success.
