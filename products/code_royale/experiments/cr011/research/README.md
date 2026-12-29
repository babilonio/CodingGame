# Code Royale strategy research after revision 11

**Build a Queen planner that can finish useful work during a raid.** Keep revision 11 as the control. Give the planner authority to move, build, repair, change a site's use or wait, and score what the position will let us do after the attack. Keep recruitment fixed during the first comparison so we can attribute any gain.

## Why this could change the result

In [revision 11](../r11/candidate.cpp), the bot chooses a purchase and usually a building type by rules. At close range it can repair or fortify immediately. If those rules do not fire, it can abandon its project and use an eight-turn beam to choose an escape heading. The beam retains four paths and models at most eight pursuing Knights. It can favor staying still for a repair on the first step, but cannot simulate the repaired tower, a new building, the next spawn or a mine being destroyed. In particular, two escape paths can look equally safe even when one pulls the Knights directly across our income. The strategic blind spot is **which actions are available inside the search**.

The [original design](../PLAN.md#L727) anticipated joint search. The [live evidence](../PLAN.md#L48) also explains why it matters. In one reconstructed match, CR-005 and its opponent had each purchased three batches by turn 40. By turn 150 the count was five against thirteen. The [previous live comparisons](../../Gold-screens.md) show how improving our own survival can leave the enemy healthier, too. The [current arena](../w2/README.md) acknowledges that its two fortress bots are imperfect substitutes for the live Boss. These are reasons to measure both sides' economics and damage.

## Lessons from published strategies

The [2018 contest standings](https://www.codingame.com/contests/code-royale/leaderboard) establish the placements below. These are historical accounts. The [public referee](https://github.com/csj/code-royale) is useful for understanding mechanics. Use our project's audited Gold rules and 250-turn horizon for experiments. Historical turn thresholds are hypotheses.

- **RoboStac, first.** [The winner's postmortem](https://github.com/robostac/cg-code-royale-postmortem/blob/master/README.md) describes a Queen beam up to 15 turns deep, retaining 25 or 50 states. Construction competed with movement at each step. A separate purchase policy kept the branching factor manageable. Two additional passive turns exposed paths that merely postponed damage. The scoring also penalized replacing buildings and rewarded forward production. A useful lesson for us is to evaluate future consequences of a build even when the Queen is in danger.
- **IloIlo, fourth.** [Forum post 16](https://forum.codingame.com/t/code-royale-cc03-feedback-strategies/30903) describes a ten-turn genetic search including production. A shifted plan from the preceding turn worked well as a starting point. The author valued the first increments of tower health more than later repairs. Reusing the previous plan and comparing repairs with a new income source are both cheap ideas to test.
- **Azkellas, sixth.** [Forum post 31](https://forum.codingame.com/t/code-royale-cc03-feedback-strategies/30903?page=2) separated mines from the Queen's retreat path, favored clear exits for Knights and built the outer tower before falling back to the inner one. Long saving periods cost territory in the author's tests. A mine beyond the defensive loop may be safer than one inside it if the Queen never leads enemy Knights across it.
- **Valdemar, Spring Challenge 2022.** [Forum post 50](https://forum.codingame.com/t/spring-challenge-2022-feedbacks-strategies/195736?page=3) searched detours that collected mana while retaining the ability to meet a defensive deadline. Transfer that idea by searching for one productive action with enough time left to retreat under overlapping fire.
- **Churchill and Buro, StarCraft.** [Portfolio Greedy Search](https://ieeexplore.ieee.org/abstract/document/6633643) compares scripted behavior through simulation. Our adaptation would use a handful of plans to propose actions, then evaluate them from the same observed position. The original paper concerns unit control, so it provides a search method and no estimate of the gain for Code Royale.
- **AlphaStar.** [DeepMind's league](https://deepmind.google/blog/alphastar-grandmaster-level-in-starcraft-ii-using-multi-agent-reinforcement-learning/) included opponents specifically trained to uncover weaknesses. We can borrow that principle cheaply by evolving scripted counterstrategies against frozen bots, including a fast attacker that punishes slow openings and a defensive economy that punishes missed attacks. Keep their descendants together when holding out opponent families.

## Opening experiment

All games below used the same 96 development layouts, both seats, Gold physics and six equally weighted opponents. Each policy played 1,152 games. Draws count half. This mix includes historical controls and differs from the release panel. There were no live games, validation allocations, changes to the frozen candidates or changes to release checks.

The original strategy is revision 11. The rush builds the first Knight barracks after one income or by turn six when free to choose a project and skips the starting reserve. The economy strategy aims for six income or turn 14 before committing to that barracks. The forward strategy prefers a barracks closer to the enemy within a travel limit. Later decisions use revision 11 with the resulting game state and project memory.

The two adaptive policies keep the original and economic strategies in parallel while they agree. At the first disagreement, they choose economy if at least two enemy mines and no enemy barracks are visible. Otherwise they stay with the original. One compares commands only. The other also compares the intended site and building type. This is feasible from public observations and the bot's own plan. Neither policy receives an opponent identifier or the layout seed.

| Opening | All six | Economic | Compact | Synchronized | CR-005 | CR-008 | CR-010 | Mean HP lead at T40 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Revision 11 | 69.88% | 76.56% | 90.36% | 83.85% | 66.93% | 42.19% | 59.38% | +0.01 |
| Rush | 59.03% | 68.23% | 76.82% | 78.39% | 55.73% | 29.95% | 45.05% | +2.82 |
| Economy | 57.86% | 80.21% | 93.23% | 84.90% | 35.68% | 24.22% | 28.91% | −7.13 |
| Forward | 54.12% | 76.04% | 86.98% | 86.46% | 30.21% | 17.45% | 27.60% | −16.04 |
| Adaptive, commands | 70.01% | 79.69% | 92.19% | 84.38% | 64.84% | 41.15% | 57.81% | −2.76 |
| Adaptive, projects | 68.88% | 79.17% | 92.45% | 84.90% | 62.76% | 38.80% | 55.21% | −3.20 |

**A better opening exists in many lost games. Detecting it is the hard part.** On 17 of the 20 compact-fortress games and 38 of the 46 economic games that revision 11 failed to win, at least one of the three alternate fixed openings won. This counts the best choice after seeing each result. The economy opening alone turned 11 compact losses into wins, but it turned 69 wins against CR-010 into losses.

**The visible cue was insufficient.** The command-based selector turned 38 losses into wins while reversing 37 wins into losses. Including draws, the change was +0.13 percentage points with a paired 95% layout bootstrap interval of −1.39 to +1.65. It also produced eight repeated-project flags, all on two layouts. Committing when internal intentions diverged removed the flags in this sample but scored −1.00 points relative to revision 11 (interval −2.82 to +0.78). Switching commands can splice different project histories even when the previous moves looked identical. This experiment does not establish the cause of the five flags in revision 11's separate sealed run.

**Map-only selection failed to transfer.** For each map and seat, choosing one of the four fixed policies after observing all six outcomes scored 81.21%. This is a hindsight ceiling for that restricted choice. Choosing against the three scripted opponents and scoring on the three historical bots, then reversing the groups, achieved just 66.71%. Choosing by turn-40 HP margin in the opposite group scored 65.76%. Both beatable opponents and early damage can be misleading teachers.

The final run contains **6,912 games**. All 1,152 original rows matched the saved development results field for field. No bot generated a warning or fault. Intervals use 10,000 resamples of entire layouts. The alternatives were explored sequentially on reused maps. The intervals do not account for that selection, changing opponents or live physics. No variant qualifies as a demonstrated improvement.

### Reproduce

From the CR-011 directory run `python3 research/openings.py`. The [experiment](openings.py) needs the original revision 11 development CSVs in local run storage to verify the control. It builds temporary copies of the candidate and runner, executes Gold matches only and stores research rows outside the source tree. No commands in the script submit a bot or spend a new split.

## Next experiment, in priority order

1. **Verify the simulator at the points where a plan changes.** Compare short sequences against the audited offline referee for a new tower's first shot, multiple Knights tied for nearest target, mine demolition, spawn collisions, a contested build and an interrupted project. Use public inputs in the bot. Keep the full state confined to the test harness.
2. **Compare plans during a raid.** Start just before a wave reaches us. Offer the current escape route, a path around the far side of the nearest tower that draws Knights away from the mine, a repair, a mine upgrade followed by a retreat, and a new tower when legal. Simulate movement, buildings, mine losses, targeting and scheduled spawns. Keep at least one continuation per distinct first action before pruning. Start with a depth of 8–12 and a two-turn continuation to expose delayed hits. Reuse the best surviving sequence on the next turn. Fall back to revision 11 within the timing budget.
3. **Measure whether combat forecasting changes actual outcomes.** Compare revision 11, movement-only planning with the updated simulator, and movement plus construction in that same simulator. Keep the opening and training rules fixed. Evaluate matched final scores, repeated projects, incoming damage, surviving income, time to the next effective Knight wave and enemy damage. Separate leads from deficits. A safer Queen whose opponent recovers even faster is a failed trade.
4. **Escalate only if the result transfers.** Test on the compact defense, economic opponent, CR-008 and CR-010, then check other opponents and physics profiles. Require improvement across groups, clean protocol and project handling, and measured latency within the existing budget before spending fresh maps. Preserve the existing release gates. If movement plus construction helps, add a second comparison of continued pressure versus a funded siege when behind. If the short search consistently picks moves that lose later, use offline paired continuations to train a small position evaluator and test it on withheld opponent families.

No changes to the ranked bot are proposed in this research step.
