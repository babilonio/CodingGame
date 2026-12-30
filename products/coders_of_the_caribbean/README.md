# Coders of the Caribbean

The [puzzle](https://www.codingame.com/multiplayer/bot-programming/coders-of-the-caribbean) was already in Silver when onboarding began on 30 December 2026. The [previous release](history/attribution.json) is submission 17169922, settled at 100%, Silver 1111/1417, rated 12.43 against a 30.19 boss. Its 153 battles since promotion on 27 November were 80 wins, 72 losses and one draw.

## Settled Legend — GOAL_REACHED

**Submission [42155157](releases/42155157.cpp) (`COTC-002`) reached Legend at `2026-12-30T20:30:40.019Z` and settled at 100%, ranked 112/220 in Legend (112/5,137 overall), rating 25.48.** Campaign `cotc-legend-01` reached **`GOAL_REACHED`** using **2/12 attempts, 32/160 external evaluations, and 2/6 releases** with **0.0% faults** across every league.

[Attribution](history/attribution.json) tracks all three context-keyed slices separately in `runs/factory/telemetry.sqlite3`:
- **Legend** (`Legend:a6cc576f...`, 113 battles since `20:30:40.019Z`): **60 wins, 2 draws, 51 losses** (**53.1% win rate**; seat 0 `56.5%`, seat 1 `50.8%`, 0.0% faults, 7.54 mines/game, avg 105.55 turns).
- **Gold** (`Gold:a6cc576f...`, closed at `20:30:40.019Z`, 110 battles): **1/131** (`220/5,137` overall), rated **22.39** vs. **21.17** boss, **77 wins, 2 draws, 31 losses** (**70.0% win rate**; seat 0 `70.6%`, seat 1 `69.5%`, 0.0% faults, 7.77 mines/game, avg 103.68 turns).
- **Silver** (`Silver:a6cc576f...`, closed at `18:55:04.024Z`, 110 battles): **1/1,418**, rated **36.55** vs. **30.88** boss (**+3.79** score vs. `COTC-001`), **101 wins, 2 draws, 7 losses** (**91.8% win rate**, **+10.91%** vs. `COTC-001`).

Prior verified release: [42154895](releases/42154895.cpp) (`COTC-001`), Silver **1/1,417**, rated **32.76** vs. **30.66** boss, **89W–2D–19L** (`80.9%`).

## COTC-002 qualification

All six gates passed. Kimi 3.1 Pro independently approved release (`APPROVE_RELEASE`; 0 CRITICAL / 0 HIGH / 0 MEDIUM / 0 LOW findings) after verifying the corrected seat-level summary. The authorized dry run passed, followed by one ranked submission with exact byte-for-byte readback (`a17180499cad6ccc3558583d8016c7d0530ab44d8c9e153bd00d3a3ba5fa056d`).

**[Split 02 passed](experiments/COTC-002.gates.json) and is spent.** The [candidate](experiments/cotc002/candidate.cpp) and [gates](experiments/cotc002/gates.json) remain frozen; see [pre-qualification notes](experiments/cotc002/README.md).

The [Silver live screen](experiments/COTC-002.paired-summary.json) ([paired artifact](experiments/COTC-002.paired.json), [plan](experiments/COTC-002.plan.json)) passed all eight predeclared pairs (16/16 games, zero faults on either side). COTC-002 went **6–0–2** and COTC-001 went **5–0–3** in wins, draws and losses: **3 improved, 3 unchanged, 2 worsened**, mean gain **`+0.125`** (exact minimum threshold `+0.125`). By fleet size: 3-ship **4–0** vs **2–2** (`+0.50`), 2-ship **1–1** vs **2–0** (`−0.50`), 1-ship **1–1** vs **1–1** (`0.00`: flipped the prior 95-turn rotation-block duel loss `76–0`, lost a 134-turn duel `0–2`). By seat: seat 0 `+0.25`, seat 1 `0.00`.

On 96 fresh layouts, 32 per fleet size, COTC-002 went **431–10–135** and COTC-001 went **238–202–136** in wins, draws and losses. Across 576 pairs (1,152 offline games) the gain was **+0.1684 points per game** with a 95% interval of **+0.1172 to +0.2170**. All 20 predicates and 20 negative controls passed. All eight warning and fault counts were zero.

| Opponent family | Gain | Lower bound with family omitted |
| --- | ---: | ---: |
| COTC-001 | +0.2266 | +0.0755 |
| Hunter | +0.0833 | +0.1471 |
| Trapper | +0.1953 | +0.0911 |

Seats 0 and 1 gained +0.1649 and +0.1719. Fleets of two and three gained +0.2240 and +0.2031. The frozen gates require positive point gains for each seat, fleet size and family, and positive lower bounds overall and with each family omitted. Hunter's own lower bound across fleet sizes was zero. Hunter and trapper share a planner.

### Single-ship results

| Opponent | Pairs | COTC-001 W/D/L | COTC-002 W/D/L | Gain | 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 192 | 75/74/43 | 125/4/63 | +0.0781 | −0.0130 to +0.1719 |
| COTC-001 | 64 | 0/64/0 | 33/2/29 | +0.0313 | −0.1094 to +0.1641 |
| Hunter | 64 | 47/2/15 | 48/1/15 | +0.0078 | −0.1172 to +0.1328 |
| Trapper | 64 | 28/8/28 | 44/1/19 | +0.1953 | +0.0078 to +0.3828 |

The hunter duel estimate moved from −0.0469 in development to a net half point gained across 64 sealed pairs. A regression remains plausible. Trapper accounts for 12.5 of the 15 net points gained in duels. Single-ship losses rose by 20, including 29 losses where baseline self-play drew. The intervals use 2,000 whole-layout resamples with seed 43, keeping both seats together. The opponent-specific duel intervals are exploratory and unadjusted for multiple comparisons.

At 16:45 UTC on 30 December 2026, submission 42154895 still matched COTC-001 byte for byte. Silver's fingerprint matched the frozen plan. Promotion was pending. Recheck the league and active source before any authorized screen. A move to Gold invalidates the Silver plan.

### Development evidence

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

[The objective](objective.json) requires settled Legend. Campaign `cotc-legend-01` has committed two of 12 attempts, used 32 of 160 external evaluations and made two of six releases. [COTC-001 and COTC-002](tickets.json) and their jobs are complete. The [queue history](history/tickets.json) records the reviews, releases and completions. Campaign `cotc-legend-01` reached `GOAL_REACHED` in Legend (112/220, rating 25.48, 100% settled).

Keep the prior source, logs, seeds, matrix CSVs and live plan private under the ignored product run directory. The factory stores context-keyed observations in one telemetry database. On promotion, read the live rules and league history again. Bound each slice by its actual UTC entry and exit times, use the matching rules fingerprint, and verify the current submission before ingesting. Use explicit battle IDs for an older context when the live fingerprint has changed. Check for 100% settlement and completed Legend battles on the verified submission before reporting success.
