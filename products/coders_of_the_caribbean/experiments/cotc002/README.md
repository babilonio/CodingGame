# COTC-002 independent review

**Stop before qualification.** The [source](candidate.cpp), [gates](gates.json), [evidence](evidence.json) and private eight-pair screen are frozen for Silver. Job `job-1798647991524075194-947c0cd5` expires on 31 December 2026 at 16:26:31 UTC. Only local development and calibration splits have been used. Qualification split 02, all 16 live games and the submission remain unspent.

## Reproduce the evidence

Use this checkout with its private artifacts, compiler and Java 17. These commands do not run qualification or contact CodinGame. Keep the job status private.

```sh
p=coders_of_the_caribbean
m=products.$p.experiments.cotc002
r=$(python3 -c 'from products.coders_of_the_caribbean.adapter import RUNS; print(RUNS)')
j=job-1798647991524075194-947c0cd5
python3 -m factory.job status "$j"
python3 -m "$m.test_protocol"
python3 -m "$m.audit"
python3 -m "$m.latency"
python3 -m factory.job --actor astra-implementation run-plan "$j" "$r/COTC-002.plan.json" --baseline "products/$p/experiments/cotc001/candidate.cpp" --dry-run
make PRODUCT=coders_of_the_caribbean phase2
python3 -m factory.publish hygiene
```

[Audit](audit.py) rebuilds the binary bindings, screen and gate hashes, checks seed membership and matrix integrity, then recomputes statistics and negative controls. Check the original verification reports for strategy and sanitizer under the private job. Inspect the movement trace, timeout handling, monitor failures, panel independence, small-fleet results and live cohort before recording an independent qualification recommendation on the ticket. Reserve the final job review for evidence after all required gates.

## What failed in Silver

[Replay analysis](parity.py) reproduced all 110 outcomes, 8,821 turns and 15,467 orders from submission 42154895. The pinned Java file and Silver fingerprint are unchanged. Five opponents timed out. The host ends after the final update even when the timed-out ship recovers rum during that update. Two such games still had positive scores on both sides. The audit models that host behavior in the temporary bridge and compares scores, frame counts and all of our orders. No Java game rule was replaced.

In 19 losses, COTC-001 collected 166 barrels against 149 but gained only 622 usable rum against 805. It took seven direct mine hits and four splash hits against two and one. Cannon center hits were close at 11 taken and 12 dealt. The losses included 46 movement stops and 69 canceled rotations. A 95-turn duel accounted for 57 of those canceled rotations. That ship collected ten barrels for 20 rum, hit a mine and lost by 15. In the two draws, our 22 barrels added 63 rum while 19 enemy barrels added 113. These are replay observations. Several effects can contribute to one defeat.

## Changes and limits

Each ship keeps alternatives by first order over six turns. The fleet jointly scores combinations over three turns against coasting, steering toward rum and evasive movement. [Motion checks](physics.cpp) compared the two movement stages and rotation against Java for every replay turn, including simultaneous cancellation and repeated collision checks. All 26,463 stages matched using post-command speeds and intended turns.

The bot predicts shell threats, considers focus fire and mine drops, and scores mine contact and cannon-triggered splash. The referee does not propagate an explosion to neighboring mines. Rum scoring accounts for wasted healing, contested pickups, low health and the remaining game length. Enemy behavior, future health, sinking and barrel drops are approximations. The motion check covers geometry and speed, not the entire damage model.

## Evaluation

The [runner](matches.py) checks action count and legality, bounds output and time, drains stdout through EOF, verifies exit status and counts stderr lines as warnings. Any protocol error aborts the split. [Injected controls](test_protocol.py) cover extra complete and partial lines, delayed and post-EOF output, invalid actions, early exit, nonzero exit and warnings. Java has no separate warning channel.

Calibration 02 retired a weak hunter that won only one game out of 36 against COTC-001. Calibration 03 used 18 new layouts and both seats. The revised hunter won 15/36 against COTC-001 and the trapper won 20/36. The hunter went 15–1–20 against the trapper. These two policies share a path planner. They differ in engagement distance, fire, mining and rum priorities. The third opponent is the verified COTC-001 binary. Baseline self-play naturally contributes many draws.

Development 04 failed the overall lower bound, single-ship gain and two family omissions. Development 05 failed the lower bound with the trapper omitted. Both runs used 18 layouts each and remain excluded. After revising threat and endgame scoring, development 06 used 48 fresh layouts, 16 per fleet size. The candidate went **229–1–58** and the incumbent **116–98–74** in wins, draws and losses. The mean paired gain was **+0.2240** with a 95% layout bootstrap interval of **+0.1493 to +0.2986**. All eight warning and fault counts were zero. Single-ship gain was +0.1094 with a lower bound of −0.0156, so duel improvement remains uncertain.

| Opponent | Paired gain | Lower bound with opponent omitted |
| --- | ---: | ---: |
| COTC-001 | +0.2917 | +0.0990 |
| Hunter | +0.1250 | +0.1901 |
| Trapper | +0.2552 | +0.1276 |

The [qualification design](qualify.py) reserves 96 fresh layouts, both seats and all three opponents for 576 pairs after approval. Require positive gain overall at the lower bound, positive lower bounds with each family omitted, positive point gains per family, seat and fleet size, and zero faults and warnings. Resample whole layouts 2,000 times with seed 43. The 48-bit seed ledger excludes all past runs and all 110 archived ranked layouts. Never substitute development results for the sealed matrix.

The [screen](config.py) deliberately balances four previous losses and four wins with eight distinct opponents, four games per seat and both seats for each fleet size. It tests recovery and retention. Its outcome selection precludes estimating unbiased arena strength. Require all eight pairs, gain of at least +0.125 and no attributable fault. The job dry run verifies both source hashes and the cohort. The paired gate configuration also binds the canonical plan hash. The factory records the pre-play cohort in the job only when the real screen starts.

Before any spending, check the review, live fingerprint, latest submission and byte readback, both meters and pending operations. A promotion changes the context even if statement bytes are identical. In that case stop, recheck parity and league history, then rebind the gates and screen for independent review. The Silver plan cannot authorize Gold play.
