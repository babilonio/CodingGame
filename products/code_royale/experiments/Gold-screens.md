# Code Royale Gold tests on 26 December 2026

**Keep [CR-005](../releases/42109365.cpp) live.** Both challengers passed their offline tests and failed the subsequent CodinGame comparison. Neither reached release review or ranked submission.

Each test compared eight pairs on the same map, opponent and seat. Six pairs used ranked opponents and two used Empress Boss. Four pairs used each seat, with both Boss games in seat 0. The release threshold was a mean gain of at least +0.125. The two tests used different maps, so compare each candidate with its own baseline.

| Offline study | Frozen plan | Live results | CR-005 | Candidate | Better / same / worse | Mean gain |
| --- | --- | --- | --- | --- | --- | --- |
| [CR-007](cr007/README.md) | [Plan](CR-007.plan.json) | [Scores](CR-007.paired.json) | 3–5 | 2–6 | 0 / 7 / 1 | −0.125 |
| [CR-008](cr008/README.md) | [Plan](CR-008.plan.json) | [Scores](CR-008.paired.json) | 3–5 | 3–5 | 3 / 2 / 3 | 0.000 |

The [ticket history](../history/tickets.json) records the original pre-play hashes and decisions. Published plans replace machine-specific paths. The original replay files stay local.

## What changed in live play

CR-007 gained 15.60 percentage points in its simulator. In live games its queen finished with 365 total HP against 214 for CR-005. Enemy queens also retained more HP, 375 against 316. These totals use each pair's seat to read both scores. The earlier ticket note understated baseline enemy HP by eight. Only the first Boss result changed, from a 39–27 win to a 57–70 loss.

CR-008 gained 24.15 percentage points in its simulator. In live games it won three previous losses and lost all three previous wins. Own HP rose from 231 to 254 and enemy HP rose from 192 to 323. Across the eight games, the number of barracks requested for training fell from 101 to 79.

| CR-005 replay | CR-008 replay | Final HP, ours vs theirs | Late requests, CR-005 → CR-008 |
| --- | --- | --- | --- |
| 953650170 (Boss) | 953650492 | 55–0 → 53–73 | 6 → 3 |
| 953653157 | 953653484 | 66–33 → 53–71 | 6 → 1 |
| 953654590 | 953654897 | 38–10 → 0–46 | 5 → 0 |

For these three losses, count barracks IDs following TRAIN from the 181st own command onward. One order can request multiple barracks. This measures requests, without checking whether the referee spawned troops. The subset was selected by outcome and game lengths differ. The drop from 17 to 4 suggests checking gold income, barracks availability and training decisions before changing the endgame.

## Next experiment

Start from CR-005. Check whether the simulator reproduces these failure modes, including the Boss loss, and measure how well the opponent panel predicts the two known comparisons. Treat all 32 games as diagnostic data. Reserve new maps for evaluation and require a fresh live comparison and independent review before any release.
