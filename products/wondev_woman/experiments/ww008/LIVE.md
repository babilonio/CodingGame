# WW-008 live Gold result

Submission `42170479` was released by the factory job runner. Readback SHA-256
matched `726586f4e2aa9d53f7eb5633d6dc33b7473baa6c3bb2e658a6d1e0910763ce6f`.

Settled Gold rank 26/520, score 25.66, WonderBoss 30.74, not eligible for
Legend. WW-002 had been 23/520, 26.02.

## Boss test games

Ten identical Gold cases, eight as seat 0 and two as seat 1:

| Bot | Record | Notes |
| --- | --- | --- |
| WW-008 | 3W–7L | Two wins followed WonderBoss `ACCEPT-DEFEAT` (seed 205 turn 1, and one late concede). One clean win: seed 201, 22–17. |
| WW-002 | 3W–7L | Two wins followed WonderBoss timeouts. |

The attached ranked battle pages are submission `42166538` (WW-002), not
WW-008. Four WW-002 vs WonderBoss ranked games are in that set. WW-008 ranked
frame logs were not in the archive.

A rerun of the frozen local plan on seeds 48–79 gave 40–22–2 vs WW-002
(CI 0.531–0.758), not the original 42–20–2. Time-bounded search is not
exactly reproducible.

## Frame findings

WonderBoss wins the Gold games that we lead. Typical WW-008 losses:

| Case | Score when we stopped | Final | What happened |
| --- | --- | --- | --- |
| seed 202 | 9–0 | 9–10 | We `ACCEPT-DEFEAT` with no legal moves. Boss scored 10 unopposed. |
| seed 203 | 12–2 | 12–13 | Same lock. Boss scored 11 unopposed. |
| seed 206 | 24–15 | 24–25 | Same lock. Boss scored 10 unopposed. |
| replay 957894015 | 15–9 | 15–16 | Same lock as seat 1. |
| seed 204 | 16–? | 16–17 | One-point loss after we ran out of moves. |

WW-002 ranked game 957894015 shows the same pattern: we led 11–4, accepted
defeat, boss scored to 12–11.

WonderBoss pushes more often than we do in several losses (seed 202: 15 boss
pushes vs 1 of ours). After we lock ourselves, the boss converts every
remaining turn into a height-3 score. Local self-play against greedy and
WW-002 did not punish that conversion, so the old evaluation overstated Gold
strength.

Search/eval mistakes:

- Score weight 1200 made a one-point lead look safe even when the next lock
  would give the boss ten free scores.
- Mobility was only checked hard when a unit already had at most two steps.
- Empty legal lists print `ACCEPT-DEFEAT`. On the live referee that ends our
  participation and leaves the boss scoring.
- Time-bounded iterative deepening changes depth with machine load, so paired
  results move by a few games.

The next candidate must keep a legal reply while ahead, contest boss scoring
with pushes, and be judged on a deterministic opponent pool plus these loss
patterns.
