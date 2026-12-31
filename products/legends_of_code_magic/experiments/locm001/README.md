# LOCM-001 · Wood 3

**Pending independent review by Kimi 3.1 Pro.** The two authorized Wood 3 diagnostics are complete. Live parity, qualification and live paired screening remain open. No sealed split, live paired game, submission or release approval has been used.

Campaign `locm-legend-01`, ticket `LOCM-001`, job `job-1798704121547176286-65cd8d79`. Implementer `astra-implementation`. The job has one attempt, 86400 seconds and a matching lease, with ceilings of 24 games and one submission. Those ceilings grant no authority.

| Frozen input | SHA-256 |
| --- | --- |
| [Candidate](candidate.cpp), 7181 bytes | `b42364357fd38933bdd1cd9fc0532a384f146df87cc9d52512e9c97e82c482a3` |
| `build/legends_of_code_magic/candidate` | `3c9d35cd768eff9fe1dca19c296f0091c163a5cc04b19afd8c5e8ca352a14d59` |
| [Baseline](../../bot.cpp) | `f1472c3f0f0651522cd91b5965fa8bcc2d7b73461eb46fdb373b161f3c42e89e` |
| Diagnostic source | `1581b5404bac85f57ad7fe15f312cac90e22bc17a82a735b3a8a7d5b9b3f6bd2` |
| Diagnostic targets | `8050382dda0f0e1eb834b046fb60952de7d8bfca46a92ccb60825696b94b1ce2` |
| Paired plan v2, unplayed | `150e47f84a36819fee114961589af2dcc4cdcb7900af0a7ac3a4b4747f814fa1` |
| Original paired plan, archived unplayed | `a886f32bce9b3b525f9ed2adb65e64441e967ee01b65d2201eaa468f787a9dc5` |

## Search and evidence

Draft scoring combines attack, survival thresholds, cost efficiency and shortages in the opening curve. Battle search takes immediate lethal, otherwise enumerates target assignments and chooses an affordable summon subset for the surviving board space. Wood 3 creatures cannot attack on arrival or trigger effects, so deferred summons preserve the legal outcomes. The turn simulator applies retaliation, deaths, face damage and rune breaks. The evaluation estimates the opponent's next attack and draw pressure. A fixed attack order, hand valuation and a 16384-node limit make the search approximate. The clock guard checks every 128 nodes at 25 ms and a legal PASS is available.

Phase 2 passed 137 factory tests and 19 product tests, with zero port differences and four mutations detected. Frozen verification passed 5000 repeatability turns and 1000 ASan/UBSan turns. The Java comparison matched 24790 lines in 36 games. Both trace seats were also exercised offline. The frozen build excludes TRACE_INPUT.

[Generated development aggregates](development.json) cover 576 paired results. The candidate won 560 versus 206 for baseline, retaining 204 baseline wins and converting 356 losses. There were no process faults or warnings on either side. The whole-layout 95% gain interval was +0.5764 to +0.6528. Candidate process timing in milliseconds was 1.7891 maximum at startup, 0.0552 later p99 and 0.0946 later maximum. High win rates against these local strategies limit what the panel can say about stronger play. The evidence supports a Wood 3 review only.

The development and Java reports record the original arena source hashes. [Development comparison pins](development-rebind.json) bind that exact development report to the revised replay checker and panel audit. The audit recomputes the original matrix and timings, checks every other input and returns the untouched historical report. This comparison applies only to development.

## Two-game Wood 3 diagnostic

Kimi authorized two separate diagnostic games. The diagnostic source adds only `#define TRACE_INPUT` to the frozen candidate. Both logs match the Wood 3 fingerprint in [gates.json](gates.json). Each score was 1–0 in seat zero.

| Opponent | Battle plies | Traced exchanges | Input lines |
| --- | ---: | ---: | ---: |
| Wood 3 boss | 11 | 36 | 284 |
| Wood 3 rank 1 | 9 | 35 | 265 |

Both replays matched every traced observation and the final outcome. Neither game had unexpected candidate stderr, warnings, frame errors, timeouts or faults. The original identity check failed only on the order of the four returned properties. The raw logs, probe manifest and target declaration remain unchanged. The two wins do not count toward the paired screen.

## Request and response order

For seed S, D, A and B are the three successive signed `java.util.Random.nextLong()` values. Both strings use decimal integers and one LF between properties, with no trailing LF. The frozen request (`options`) matches the local Java 17 serialization.

```text
draftChoicesSeed=D
shufflePlayer0Seed=A
seed=S
shufflePlayer1Seed=B
```

Both production responses returned this exact `game_options` order, now bound as `expected_options`.

```text
seed=S
shufflePlayer0Seed=A
draftChoicesSeed=D
shufflePlayer1Seed=B
```

The SDK serializes `Properties.entrySet()`. In production Java 8, `Hashtable` starts with 11 buckets. The hashes of `seed` (3526257) and `shufflePlayer0Seed` (542519239) both map to bucket 9. Insertion prepends each entry, so the two keys always come back in reverse insertion order. Iteration scans buckets 10 down to 0, visiting bucket 9 before draft (6) and player one (3). No permutation of the four request lines can preserve its own order. Keep the request fixed and compare the returned string byte for byte. Never normalize the logs.

## Unplayed v2 plan

`runs/legends_of_code_magic/LOCM-001.v2.plan.json` adds only `expected_options` to each of the original 12 seat-zero matches, two each against the boss and the five highest-ranked available players. Both programs face the same opponent and request per pair. Require all 12 pairs and a gain of at least 0.05. The dry run found 24 missing games and cohort SHA-256 `f9139f6b38504fd319334cc19cbf36ea0a7ca61ae54f94ef9aeaf281297d5cd5`.

The factory freezes source and binary with `freeze` and binds the plan digest through `freeze-gates` under `live-paired`. Only an authorized execution creates the factory pre-play record. Always use a separate work-plan copy for execution.

## Read-only checks for Kimi 3.1 Pro

Run from the root of the original checkout with private artifacts present.

```sh
python3 -B -m products.legends_of_code_magic.arena.replay_parity runs/legends_of_code_magic/diagnostic_probe/probe_boss.json runs/legends_of_code_magic/diagnostic_probe/probe_top_wood3.json
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798704121547176286-65cd8d79
python3 -B -m products.legends_of_code_magic.audit
```

Expect two clean traces, factory PASS with release readiness false and product PASS with only calibration and development registered. The product audit verifies raw file hashes, target identity, summaries, the v2 plan and dry run. The job records only strategy, sanitizer, offline Java parity and latency. Review the probe evidence and frozen matrix independently before authorizing any use of `qualification-01`.
