# CR-013 mine protection

**Fresh validation failed three of 46 checks, and the subsequent live
diagnostic failed on four candidate response deadlines.** Kimi K3.1 Pro passed
the build in independent review. The validation failures were combined
fortress gain, overall early deaths and early deaths at low starting health.
CR-005 remains ranked. No sealed qualification or submission took place.

The [candidate](candidate.cpp) keeps the CR-012 combat planner. The only
strategy change is when it may replace a mine with a tower. It can always
consider its first tower on an eligible mine. With one or two towers already standing,
the closest enemy Knight must be strictly within 300 units and the remaining
mines must produce at least four gold per turn. With three or more towers,
the planner keeps the mine. The same test applies to future simulated turns.
The opening, training, scoring and movement rules are unchanged.

## Independent review

Kimi K3.1 Pro [reproduced the full development report](review.json) from
18,432 existing game records, including the 46 gate decisions and their
exact values. All 2,304 Gold rows agreed across the two runners. The
reviewer checked the rule change and the public inputs, replayed nine
builds over 870 protocol turns each and found no blockers. The reviewer
measured 12.45 ms at p99 and 14.18 ms maximum after turn one.

## Live diagnostic

The predeclared plan compared frozen CR-013 with ranked CR-005 in eight pairs:
six recent Gold matchups and two Empress Boss matches. Each bot received the
same opponent, map seed and seat. The run used its entire hard cap of 16 test
games and made zero submissions. The [summary](live.json) links to the paired
report and records every replay ID.

**The diagnostic failed. CR-013 missed the two-line response deadline in four
of its eight games**, so only four pairs are complete and no aggregate paired
gain is defined.

| Pair | Opponent | CR-005 | CR-013 |
|---|---|---|---|
| 1 | Empress Boss | Lost | Response deadline, turn 26 |
| 2 | Gold 6569812 | Won | Lost |
| 3 | Gold 3075464 | Won | Won |
| 4 | Gold 1888608 | Lost | Won |
| 5 | Gold 6805116 | Won | Response deadline, turn 38 |
| 6 | Empress Boss | Lost | Won |
| 7 | Gold 5307469 | Lost | Response deadline, turn 29 |
| 8 | Gold 6292248 | Draw | Response deadline, turn 26 |

Among the four valid pairs, CR-013 improved two, matched one and worsened one.
Those results do not offset the reliability failure. A local reproduction of
pair one matched all 25 preceding decisions and took about 5.6 ms on the next
decision, so that replay alone does not explain the live timeout. The other
three deadlines show that this was not a one-off observation. Further live
tests should wait until the planner's worst-case response latency has a
reproducible fix and regression coverage.

## Fresh validation

The [freeze](freeze.json) binds the source, development report, runner,
checks and scoring rules. The [allocation](validation_split.json) excludes
2,749 historical layout identities and contains ten new maps for each of
16 starting health values. All 160 layouts were recorded as spent before
play. Keep these out of future validation and qualification samples.

The [validation report](validation.json) contains 30,720 games and all
46 exact decisions. CR-013 passed 43 checks. Against scripted opponents
the family-weighted Gold score was 89.09% versus 78.50% for CR-005, a gain
of 10.59 percentage points (paired 95% interval +8.11 to +13.09). Direct
Gold play against CR-005 produced 198 wins, 5 draws and 117 losses.
Economic win retention was 167/205 (81.46%). CR-013 scored 56.72% against
CR-010. There were no warnings, faults or cooldown violations.

The final 6,400-game batch was interrupted and restarted using the same
source, executable and map order. All 3,396 complete rows from the partial
attempt matched the rerun. Only the complete batch was counted. Reloading
all four saved matrices reproduced the full verdict. The [Gold breakdown
script](validation_breakdown.py) checks the three failed predicates against
the underlying rows.

### Fortress opponents and early survival

The combined fortress check requires a five-point gain over CR-005 across
640 Gold games. CR-013 needed 32 additional game points and gained 19.5,
leaving a shortfall of 12.5. Draws count as half a point.

| Opponent | CR-005 points | CR-013 points | Score gain |
|---|---:|---:|---:|
| Compact fortress | 263 / 320 | 267 / 320 | +1.25 pp |
| Stress fortress | 300.5 / 320 | 316 / 320 | +4.84 pp |
| Combined | 563.5 / 640 | 583 / 640 | +3.05 pp |

Only four more game points were available against the stress fortress.
The compact opponent accounts for 52 losses, of which 39 lasted the full
250 turns. A useful next experiment on development layouts would check
whether starting a siege earlier can improve the final health margin
against compact defenses.

The early death checks allow no increase in Queen deaths by turn 100.
On Gold the raw count rose from 17 to 18 across 2,240 scripted matchups.
All 18 deaths occurred on the 700 low-health starts (25–45 HP), where
CR-005 had 15. The gates give each opponent family equal weight, counting
each fortress variant once and each other opponent twice. On that scale
deaths rose from 30 to 33 overall and from 28 to 33 at low health. The
low-health subset overlaps the overall count. The economic opponent
accounted for nine early deaths, up from six.

## Gold comparison against CR-012

The [plan](PLAN.md) uses the same 96 development layouts in both seats.
Scores count draws as half a win. The intervals resample all seats and
opponents together by layout 10,000 times.

| Group | Games per bot | CR-012 | CR-013 | Gain in points (95% interval) | Losses to wins | Wins to losses |
|---|---:|---:|---:|---:|---:|---:|
| [Four primary opponents](focus_gold.json) | 768 | 68.03% | 70.90% | +2.86 (−0.13 to +5.86) | 81 | 58 |
| [Eight other opponents](transfer_gold.json) | 1,536 | 80.27% | 81.77% | +1.50 (−0.29 to +3.32) | 84 | 58 |

Both groups improved on average. Neither interval rules out a small loss.
Against revision 11, gains were 3.78 and 2.67 points respectively. The
largest primary gain over CR-012 was 5.47 points against CR-008. The CR-010
score stayed at 61.46%. The direct score against CR-005 fell 1.04 points
from 68.75% to 67.71%.

An [exploratory summary](pooled_gold.json) giving all twelve opponents
equal weight found a gain of 1.95 points (0.20 to 3.75). Scores rose on
48 layouts, fell on 35 and tied on 13. This summary was added after the
group results were known. The opponent groups include related strategies
and reuse the maps that informed the change.

## What changed during play

Each cell shows CR-012 → CR-013. The first raid is the first frame after
turn 25 with an enemy Knight within 430 units of our Queen.

| Measurement | Four primary | Eight others |
|---|---:|---:|
| Own mines converted to towers | 1,050 → 124 | 1,447 → 136 |
| Own mines demolished by enemies | 1,455 → 1,666 | 2,091 → 2,369 |
| Mean income 12 turns after raid entry, common survivors | 4.25 → 4.64 | 4.88 → 5.13 |
| Mean Queen HP lost in those 12 turns, including early exits | 6.24 → 6.66 | 4.54 → 4.73 |
| Raids with a new Knight order dealing damage within 40 turns | 297 → 303 of 766 | 599 → 609 of 1,501 |
| Knight batches engaging the enemy | 3,988 → 4,222 | 9,089 → 9,374 |
| Knight damage per 100 turns | 15.63 → 17.07 | 21.91 → 23.04 |
| Queen deaths | 54 → 57 | 67 → 64 |

The bot maintained more income and dealt more Knight damage. The chance of a new wave
landing a hit within 40 turns rose by less than one percentage point in
each group. The Queen took more damage during the opening raid and total
deaths across the two groups stayed at 121.

[Event tracking](events.hpp) counts successful conversions of existing mines
and the referee's demolition events over the whole match. The older
`raid_mine_losses` counter filters by remaining reserves, so its counts do
not equal their sum. The income comparison covers the same 763 and 1,497
surviving games respectively. Fresh attacks count only Knights purchased
at or after raid entry that damage the opposing Queen. The entry turn
counts as turn one. Games ending before a hit stay in the denominator.

## Development checks against ranked CR-005

The [development report](dev.json) covers 18,432 games against seven
scripted opponents and five historical bots across four physics settings.
Its Gold games overlap the comparison above. The scripted panel gives
each opponent family equal weight and measures the historical bots separately.

| Physics | CR-005 panel | CR-013 panel | Gain in points (95% interval) |
|---|---:|---:|---:|
| Gold | 77.41% | 90.65% | +13.24 (10.03 to 16.54) |
| Converged | 77.08% | 92.06% | +14.97 (11.91 to 18.19) |
| Drift A | 80.08% | 92.51% | +12.43 (9.16 to 15.69) |
| Drift B | 78.32% | 91.60% | +13.28 (10.53 to 16.15) |

CR-013 scored 128 wins, four draws and 60 losses against CR-005 directly
on Gold. It passed all five checks that [revision 11](../cr011/r11/README.md)
later missed on sealed layouts. The compact fortress gain was 5.47 points,
the combined fortress gain was 6.25 points, economic win retention was
105/118 (88.98%), cooldown violations were zero and the direct score against
CR-010 was 61.46%. These are development results. Revision 11 also passed
all 46 checks at this stage, so the risk of a setback on fresh maps remains.

The gate names, operators and thresholds match revision 11. Both runners
agreed on every common field of all 2,304 CR-013 Gold games. No warnings,
faults or project cooldown violations occurred for CR-013 across profiles.

## Verification and reproduction

[Verification](verification.json) passed on 870 synthetic turns. The
34,366-byte standalone build measured 12.41 ms at p99 and 13.62 ms maximum
after turn one. Timings depend on the machine. All 2,304 instrumented
CR-012 replays reproduced every original field. Both bots recorded zero
warnings, faults or repeated failed projects in the Gold comparison.

To audit this run with the original private files present, use the commands
below from this directory. The [validation driver](validation.py) checks the
source, runner, ledger and matrix digests, then recomputes the verdict.
The verify command never allocates maps or plays games. It exits with
status 1 for a reproduced failure, printing the failed checks.

```sh
python3 test_validation.py
python3 validation.py verify
python3 validation_breakdown.py
```

The following were the development commands before freezing. Use a separate
copy for a new development experiment. Rerunning the timing command here
would replace the frozen timing report and invalidate verification.

```sh
bash check.sh
python3 experiment.py verify
python3 experiment.py report
python3 development.py
```

[The experiment](experiment.py) adds observation after each referee step
in a generated copy of the runner. The bot sees only public inputs.
The report command rebuilds missing matches, verifies the controls and
uses source-bound caches. [The broader development check](development.py)
uses the original uninstrumented runner and compares its CR-013 Gold
rows with the instrumented ones. It exits with status 1 for failed checks.
Neither entry point allocates maps, qualifies a build or runs live games.
