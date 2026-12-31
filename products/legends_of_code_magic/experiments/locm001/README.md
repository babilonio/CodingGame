# LOCM-001 · Wood 3

**Pending independent review by Kimi 3.1 Pro.** No sealed split, live game, submission or release approval has been used. In particular, live Wood 3 parity remains unverified.

Campaign `locm-legend-01`, ticket `LOCM-001`, job `job-1798704121547176286-65cd8d79`. Implementer `astra-implementation`. The job has one attempt, 86400 seconds and a matching lease, with ceilings of 24 games and one submission. Those ceilings grant no authority.

| Frozen input | SHA-256 |
| --- | --- |
| [Candidate](candidate.cpp), 7181 bytes | `b42364357fd38933bdd1cd9fc0532a384f146df87cc9d52512e9c97e82c482a3` |
| `build/legends_of_code_magic/candidate` | `3c9d35cd768eff9fe1dca19c296f0091c163a5cc04b19afd8c5e8ca352a14d59` |
| [Baseline](../../bot.cpp) | `f1472c3f0f0651522cd91b5965fa8bcc2d7b73461eb46fdb373b161f3c42e89e` |
| Private paired plan | `a886f32bce9b3b525f9ed2adb65e64441e967ee01b65d2201eaa468f787a9dc5` |

## Search and evidence

Draft scoring combines attack, survival thresholds, cost efficiency and shortages in the opening curve. Battle search takes immediate lethal, otherwise enumerates target assignments and chooses an affordable summon subset for the surviving board space. Wood 3 creatures cannot attack on arrival or trigger effects, so deferred summons preserve the legal outcomes. The turn simulator applies retaliation, deaths, face damage and rune breaks. The evaluation estimates the opponent's next attack and draw pressure. A fixed attack order, hand valuation and a 16384-node limit make the search approximate. The clock guard checks every 128 nodes at 25 ms and a legal PASS is available.

Phase 2 passed with 136 factory tests, 18 product tests, zero port differences and four detected mutations. Frozen verification passed 5000 repeatability turns and 1000 ASan/UBSan turns. The Java comparison matched 24790 lines in 36 games. Both trace seats were also exercised offline. The frozen build excludes TRACE_INPUT.

[Generated development aggregates](development.json) cover 576 paired results. The candidate won 560 versus 206 for baseline, retaining 204 baseline wins and converting 356 losses. There were no process faults or warnings on either side. The whole-layout 95% gain interval was +0.5764 to +0.6528. Candidate process timing in milliseconds was 1.7891 maximum at startup, 0.0552 later p99 and 0.0946 later maximum. High win rates against these local strategies limit what the panel can say about stronger play. The evidence supports a Wood 3 review only.

## Read-only handoff

Run from the root of the original checkout with private artifacts present. The audit is specific to the pre-diagnostic barrier. Expect factory PASS with release readiness false and product PASS with only calibration and development registered.

```sh
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798704121547176286-65cd8d79
python3 -B -m products.legends_of_code_magic.audit
sha256sum products/legends_of_code_magic/experiments/locm001/candidate.cpp build/legends_of_code_magic/candidate runs/legends_of_code_magic/LOCM-001.plan.json
```

[Required gates](gates.json) include strategy, sanitizer, offline Java parity and latency, already recorded. Live parity, qualification and live paired evidence remain open. No factory release review is appropriate at this stage.

## Pending two-game diagnostic

The private `diagnostic.targets.json` in the product runs directory pins two independent, non-screening targets and the SHA-256 of `build/legends_of_code_magic/diagnostic.cpp`. That file prepends only `#define TRACE_INPUT` to the candidate. The reviewer must authorize a separate bounded diagnostic before any launch. Keep logs private. Check target identity, source hash, rules, game IDs and the exact options against the diagnostic declaration. For saved JSON responses, run the following offline comparison with the two actual paths.

```sh
python3 -B -m products.legends_of_code_magic.arena.replay_parity "$first_log" "$second_log"
```

The comparator replays both players' stdout and checks every traced pre-action line, including draft, battle, history and terminal outcome. Stop on any discrepancy. Independent review of the diagnostic and frozen matrix must precede the one-use qualification split. The qualification command is intentionally omitted from the read-only checklist.

## Live plan format

`runs/legends_of_code_magic/LOCM-001.plan.json` contains 12 paired `mode: "match"` targets, two each against the Wood 3 boss and the five highest-ranked available players. Match requests place the tested program in seat zero. Both programs face the same opponent and options per pair. Require all 12 pairs and a gain of at least 0.05. The factory dry run returned 24 missing games. Synthetic local target keys are not historical game IDs. Always use a separate work-plan copy.

The plan's `options` becomes a single `game_options` string. Use signed base-10 longs, one property per LF, no spaces or trailing LF. With D, A and B the three successive Java Random nextLong outputs for seed S, the expected byte order is

```text
draftChoicesSeed=D
shufflePlayer0Seed=A
seed=S
shufflePlayer1Seed=B
```

The pinned referee sets the three stream properties. SDK 2.5 emits the Java Properties entry order, measured locally on Java 17. **Server ordering remains an assumption.** The factory compares raw strings. If the deployed order differs, stop and replace the unplayed plan and gate binding through review before proceeding. Never normalize the returned log or mutate the frozen plan.
