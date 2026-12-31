# LOCM-002 · Independent review handoff

The Wood 2 candidate is frozen on job `job-1798707250331648870-788a1ff9` in campaign `locm-legend-01`. The implementer is `astra-implementation`. Five offline gates passed. **Qualification and live paired play are open.** No approval, external operation, submission or release has been recorded for this job.

## Read-only checks for Kimi 3.1 Pro

Run from the repository root with the private checkout and evidence present.

```sh
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798707250331648870-788a1ff9
python3 -B -m products.legends_of_code_magic.experiments.locm002.audit
```

Expect PASS, `release_ready: false`, an unspent `qualification-02` and no live usage. The second check reconstructs the archived matches, checks the recorded Java evidence and verification inputs, recomputes both paired development reports, checks historical panels and verifies the private plan against the archive. It runs the compiler dependency scanner but launches no bot, Java match or connector. This audit describes the pre-qualification checkpoint only.

- Active rules are `Wood 2:486c66af697f86825baef8ccedcf52c496373a9df39820af3fbee0e7648d600b`.
- [Candidate](candidate.cpp) is 13,622 bytes with SHA-256 `ef153ea0e57174b621f4975f3cb9bb76a8521397d15f8924592905120092512b`.
- The strict C++17 binary at `build/legends_of_code_magic/locm002/candidate` has SHA-256 `c59355c9dd6568d94e7d196ea3b4d20fbc7e6b927b2ef2298aa0a12d0caaba0a`.
- [Gates](gates.json) bind the private splits and plan. [Evidence pins](pins.json) bind the offline reports. The job allows two attempts, 24 test games and one submission. Those limits grant no permission to spend them.

## What failed in Wood 2

All 40 ranked battles of `42161193` matched the telemetry seats, scores, frame counts and output metrics. Seed reconstruction matched 2,351 draft choices, 1,308 completed battle requests, 1,017 performed commands and the referee's warning counts. Rerunning the archived incumbent reproduced every one of its lines. In two opponent timeouts, the comparison stops at the last completed request. The controller summary and scores establish the disqualification. Truncated timeout output is never executed. Ranked logs omit stdin, so reconstructed observations were independently compared with Java.

The incumbent issued 2,495 attacks and landed 374. Guard blocked the other 2,121. The nine losses had 515 blocked attacks out of 565 attempts and 148 rejected summons. The old search assumed trades had freed board slots and kept trying to summon. In game `957325057` no attack landed in 286 attempts, 135 summons failed and the game reached fatigue. The other eight losses ended in 18–28 battle requests. See the [loss IDs](ticket.json) and private per-game counts in `runs/legends_of_code_magic/locm002/wood2-parity.json`.

## Rules and oracle

The [one-lane referee](../../arena_v2/referee.py) uses the numeric [catalog](../../arena_v2/cards.tsv) from upstream revision `1aacfeafcf183b9e3bd79b037391e990b9a49749`. Wood 2 allows exactly 86 creatures, IDs 1–6, 8–9, 11–37, 55–62, 69–75, 77–81, 83 and 85–114. Wood 1 allows 121 cards after adding eligible items. Bronze and higher use all 160. Each game samples at most 60 distinct eligible cards before selecting offers.

Both health changes apply on play, even in Wood 2. Healing can exceed 30. Card draw adds to the next turn. Despite the tutorial advice, crossing each remaining threshold from 25 down to 5 queues a draw. Healing never restores runes. The active draw field reports the request just taken, the opponent's shows the next draw from their last turn. Reconstructed Wood 2 observations reached 34 HP and draw 4. At hand cap cards stay in deck. Empty draws or player turn 50 onward consume the next rune, then kill on the next missing draw. The Java creature copy constructor drops on-play fields after combat or modification.

[Oracle.java](Oracle.java) uses the original Java draft, legal action enumeration, state transitions and inputs. [The differential](evidence.py) matched 43,954 lines for the archived games and 224,732 for 220 NORMAL and 32 LESS_EASY games with zero differences. All 160 cards were played in NORMAL, including all six abilities, all item colors, Blue face use and empty-deck positions. These are local results. Refresh the deployed statement on promotion.

## Search and evaluation

The draft values efficiency, curve deficits, Guard density, draw, keyword combinations and the ratio of buffs to carriers. The battle beam retains 46 material lines and up to 12 damage lines, merges equivalent boards, checks lethal during expansion and scores finalists against two board-only replies. Unknown enemy hand plays are a limitation. Each turn has a 12,500-node cap, a 32 ms search deadline and a legal prefix or PASS fallback. The verification batches rotate through all three post-tutorial pools. The factory strategy and sanitizer checks passed 5,000 and 1,000 turns respectively.

[Development results](development.json) are generated from complete paired matrices. The archived release is the comparator. Three sparring policies share the move simulator and use separate rush, greedy control and two-action lookahead policies. Calibration played 480 games. Development used 96 fresh layouts per mode with both seats, balanced by Guard frequency. Each bootstrap resamples whole layouts 2,000 times.

- Wood 2 won 454/576 versus 189/576 for the incumbent. Gain was 46.0 percentage points with a 95% interval of 41.5–50.5. Later-turn p99 was 0.53 ms and maximum was 1.70 ms.
- Full rules won 478/576 versus 82/576. Gain was 68.8 points with a 95% interval of 64.4–73.1. Later-turn p99 was 0.62 ms and maximum was 2.37 ms rounded up.

Candidate and sparring agents had zero warnings and faults. The unchanged incumbent produced 8,699 and 5,952 soft skips respectively. These remain in the reports. The factory sends both roles through the same adapter. A soft skip is permitted only for an unambiguous product-local baseline reservation or matching completed operation with the exact incumbent source digest. Syntax errors, timeouts, negative candidate scores and illegal candidate actions fail closed. Opponent DQ requires a matching failure and scores of 0 versus −1.

## Independent barriers and live design

The reserved 192-layout split is disjoint by Java RNG identity from past splits, the development cohorts and archived seeds. The runner requires an independently authored approval file before registration. Its fields are `reviewer` (`kimi-3.1-pro-review`), `verdict` (`approved`), `split` (`qualification-02`), `gates_sha256`, `candidate_sha256`, `development_sha256` and `full_sha256`. The latter two refer to the private development-02 and full-02 reports. Authenticate the review independently. The runner registers the split once before playing. Require a positive paired lower bound, a majority candidate score and no mean regression by family, seat, stratum or omitted family. A failed or interrupted sealed run retires the split.

The dry run of `runs/legends_of_code_magic/LOCM-002.plan.json` found 24 missing games. Cohort SHA-256 is `2ce8d75b73ecb4790894eb3b1ea23a2e1e02a8abbc194e13c68289324e6f42d3`. The plan uses replay IDs, exact archived options and `runs/legends_of_code_magic/releases/42161193.cpp` (`b42364357fd38933bdd1cd9fc0532a384f146df87cc9d52512e9c97e82c482a3`). It requires 12 pairs and gain of at least 0.125. Each seat contributes three wins and three losses in game-ID order. All nine historical losses came from three opponents. The plan includes all three plus six different win opponents, the maximum diversity compatible with this balance. The screen oversamples losses and is unsuitable for estimating ladder win rate.

The separate expected response string predicts the Java 8 Properties key order from the previous test-game diagnostics. Ranked replay serialization is unconfirmed offline. Identity checks must stop on any mismatch. After separate authorization, use a fresh work copy with the factory runner. Preserve the frozen plan. Release requires independent review.

## Historical evidence

Both historical panel audits resolve migrated files from the exact release tree `1a79d935172d7f63817b72dbc116d68317ed3a9a`. The original adapter SHA-256 is `fd63ff8b83827d3d9aa599358a33c91d42628660cf2705ebc33cf419087f504d` and contracts SHA-256 is `cfa0661ed7bf8cf4e20125da0dcf653945f7c280ee235c3c8a289c2911514cce`. The original port, Python reference and panel are pinned from the same tree. The original matrix, binary, sidecar and development rebind checks remain in force. Rebuild historical runs only at that revision.
