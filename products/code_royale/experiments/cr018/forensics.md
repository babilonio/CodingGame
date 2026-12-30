# CR-018 | Where CR-015 lost in Legend

**Prioritize early raid defense and converting production into damage against deep tower lines.** Use a stronger panel before changing the policy. Queen deaths show a separate economic collapse after the opening. The code has a directional search asymmetry, but these games cannot establish a Seat 1 penalty.

## Evidence and limits

[CR-015](../../releases/42147867.cpp), submission 42147867, settled [Legend](../../history/cr015-legend.json) #111/154, global #111/6,381. The read-only SQLite query used the release and exact Legend rules fingerprint because the battle league column is null. The 90 [Gold](../../history/cr015-gold.json) games are separate.

| Seat | W–L–D | Win rate | T250 losses | Gap ≤10 | Deaths | By T100 |
|---|---|---:|---:|---:|---:|---:|
| 0 | 31–25–0 | 55.4% | 17 | 9 | 8 | 2 |
| 1 | 23–29–2 | 42.6% | 16 | 7 | 13 | 3 |
| Both | 54–54–2 | 49.1% | 33 | 16 | 21 | 5 |

Of 61 HP finishes, 26 were wins and two draws. Other wins were 27 kills and one fault. All 54 losses and 16 T250 wins (eight per seat by deterministic hash) yielded 70 verified logs, 70 distinct effective layouts and 15,664 turns. The contrast is outcome-selected. Close losses involve seven opponents, one accounting for seven games. Wins involve 14 opponents and higher reconstructed starting HP (76.56 vs 61.25).

The read-only fetch stayed at or above 86 remaining requests per minute. The API records commands, warnings and scores. We infer purchases in batches by discarding whole TRAIN lines rejected by the referee and using the last earlier barracks request at each site. In losses, 56 enemy and zero own requested IDs were rejected. Ten enemy Giant and one Archer labels have mixed site histories. BUILD includes travel. MOVE streaks count explicit orders only.

**State is estimated.** Both recorded command streams drive each frozen [physics profile](../cr011/w0/physics/sim_adapter.hpp) until local termination or log end. Across 70 logs, gold/converged/drift_a/drift_b matched final HP and duration in 0/1/0/0 games and the score sign in 57/59/58/60. Nominal full-depth CR-015 matched a median 21.5 consecutive turns from the start. Close-loss sign agreement was only 7/8/10/11 of 16, with mean summed absolute HP errors of 17.69–19.94. These estimates support mechanism tests, not individual counterfactual wins.

## Small margins

Of 33 T250 losses, 23 were within 15 HP. The closest 16 lost by 1–8 HP, median 4, with mean final HP 49.38 vs 53.38. The table gives nominal post-turn means for those 16, own / enemy. Each checkpoint includes only games reaching that step, so HP means can rise as games drop out.

| Turn | n | Mine rate | Mines | Towers | Tower HP | Barracks | Queen HP |
|---|---:|---|---|---|---|---|---|
| 20 | 16 | 3.75 / 4.06 | 1.88 / 2.00 | 1.00 / 1.44 | 581 / 590 | 1.00 / 0.94 | 61.25 / 61.25 |
| 40 | 16 | 3.88 / 3.13 | 2.06 / 1.63 | 1.75 / 2.50 | 986 / 1,309 | 1.00 / 1.06 | 54.06 / 58.38 |
| 80 | 15 | 4.93 / 4.93 | 2.53 / 2.53 | 2.53 / 4.20 | 1,548 / 2,232 | 1.60 / 1.20 | 56.13 / 58.80 |
| 150 | 15 | 5.07 / 4.00 | 2.67 / 2.00 | 2.40 / 4.67 | 1,460 / 2,241 | 2.20 / 1.20 | 53.40 / 50.93 |
| 220 | 14 | 3.86 / 3.86 | 2.14 / 1.71 | 2.86 / 5.79 | 1,633 / 2,752 | 2.36 / 1.43 | 50.50 / 50.43 |

1. **First-raid damage.** Opponents trained first in 26/33 HP losses, 15/16 close losses (8/9 after excluding the most frequent rival) and 11/16 wins. Close first barracks medians were T11.5/T4.5 in the model and first purchases T15/T5.5 in the logs. All profiles put CR-015 behind in 11–12 close games at T40, averaging 4.31–6.19 more Knight hits received than dealt. In wins the balance favored us by 0.25–0.88 hits. Timing alone is insufficient. Against T8-or-earlier Knight buyers the modeled close T40 deficit was 1.64–3.09 HP, versus 10–13 against the five later buyers. Test handling of successive waves around the T25 planner switch (lines 743–751, 785–814).
2. **Low damage against maintained walls.** Close purchases totaled 183/181 Knight, 0/3 Archer and 29/12 Giant batches. T181+ totals were 51/51, including 44/46 Knights. We matched or exceeded estimated spending in 11/16. Yet ten enemies lost at most five HP from the seed-derived start, including eight games with our Giants, versus two of 16 wins. Enemy tower requests averaged 116 vs our 72.94. Nominal repairs were 74 vs 61.25 and the T220 tower gap persisted across profiles. Ten of our 29 Giants lacked a Knight order in the same or following 15 turns (six games, vs 7/24 Giants in four wins). The funding rule on lines 732–745 forecasts affordability without scheduling arrival. Test coordinated attacks and skipping isolated siege.
3. **Mine exposure, with weak evidence for excessive conversion.** Nominal demolitions averaged 2.25/1.06 per close game, exhaustion 3.125/2.50 and voluntary replacement 0.25/1.06. Wins had similar own demolitions (2.31) but more enemy losses (2.75). Longest MOVE runs averaged 13.13/8.69 in close losses vs 14.19/14.75 in wins. Test denial and protected production. A blanket cap on movement or conversions has little support.

## Queen deaths and seat attribution

In 21 deaths the Knight count was 59/60 through T40, then **83/271**. We used one Knight site in every death. Eleven enemies used multiple sites, nine of them against Seat 1. In 19 deaths we spent ≥60% of turns moving. Nominal T80 income was 3.35/6.47 (17 games). Causality can run both ways as raids interrupt rebuilding. The five early deaths started at mean 34 HP. All had our five-turn same-site opening repeat, zero enemy Giants, and four modeled T40 deficits across every profile.

Among deaths, Seat 1 had a nominal T40 HP lead of 3.92 but income of 3.92/5.92. Seat 0 trailed by 5.50 HP with income 4.38/4.50. Both seats first trained at median T14. Of 41 opponents, 17 appeared in both seats (42/39 games). Equal-opponent win rates were 63.9%/39.6% and death rates 10.8%/23.0%. Conditioning on each rival's seat counts and success total, the two-sided exact test of summed Seat 1 successes gives p=0.161 for wins and p=0.490 for deaths. This assumes exchangeable maps within opponent. There are no paired live rotations. Neither rival mix alone nor a causal seat effect is established.

**Code audit.** Home follows the initial Queen (687), travel uses distances (845–846), and enemy spawn offset flips correctly (349–354, 788–789). Site IDs determine equal-cost picks (842, 904, 933–946), contact order is fixed (255–265, 332–346) and strict ties favor earlier headings (548–550, 579, 652–668). At line 596 a directionless continuation samples indices 0, 3, 6, 10, 13 in absolute coordinates. That set changes under rotation.

On each nominal public state we rotated positions and memory 180°, swapped paired IDs and preserved unit order. Across 14,594 decisions, no T1–15 action or movement goal changed and no TRAIN changed. Queen orders differed 1,804 times, only 16 within 1,535 matching-prefix turns. Shifting only the line-596 headings by eight on the rotated view reduced differences to 1,562. Reversing all sampled directions instead left 1,546. Other effects remain unresolved. No eight-slot omission of a strictly nearer Knight surfaced (537–543). Keep [CR-017](../cr017/README.md) for correctness.

## Opponent coverage

Overlapping signatures across the 54 losses (25 opponents) guide panel design. Frequencies are conditional on beating CR-015.

| Replay signature | Games | Gap in the seven scripts |
|---|---:|---|
| Knight by T8, then sustained construction | 20 fast, 10 with ≥80 total tower requests | [Economic](../cr011/w1/economic/README.md) median first train T14. Add early single-site pressure into deep repair. |
| Three mine targets by T20 / simultaneous Knight sites by T40 | 18 / 0 | Economic double-punch and synchronized bursts already exist. Test staggered reinvestment and continuous pressure. |
| First three tower targets within 400 px pairwise / ≥60% MOVE | 23 / 13 | [Compact](../cr011/w1/fortress/README.md) and [counter](../cr011/w1/counter/README.md) already kite. Vary wall depth and rebuild timing. MOVE share alone cannot identify micro skill. |
| Giant / ≥3 Giants / T181+ Giant / Archer | 16 / 6 / 6 / 3 | [Adaptive](../cr011/w1/pressure/pressure_opponents.hpp#L2197) caps Giants at two by T158. Add repeated late siege. Use Archer defense as a stress case given sparse evidence. |

## Reproduce

From repository root, with the private database and cache present, run the following. Only the optional cache fill uses authenticated GETs. It checks quota after each call, reserves 20 requests and stops on HTTP errors. No test games or submissions.

```sh
d=products/code_royale/experiments/cr018
# python3 "$d/cohort.py" --fetch
python3 "$d/cohort.py"
python3 "$d/analyze.py"
python3 -m factory.publish hygiene "$d"/*.py "$d"/*.cpp "$d"/*.json "$d"/*.md
```

[Aggregate data](forensics.json) includes all 33 HP trajectories and seat-specific death strata. Snapshot arrays and event means are own/enemy, timing arrays median/count. Rate is standing mine production, paid is cumulative extraction, and paid_proxy is inferred training spend. Sign compares scores at the last available step. The diagnostic compiler instruments an in-memory copy only. All raw logs remain in ignored `runs/cr018/replays/`.
