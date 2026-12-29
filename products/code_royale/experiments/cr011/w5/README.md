# CR-011 revision 7 validation

**Failed 3 of 46 checks.** The 160 validation layouts are spent. The 480-layout sealed qualification remains unopened. No live games or ranked submissions were made.

The [frozen inputs and thresholds](freeze.json) match the [development build](../w3/dev_report.json). The [split receipt](validation_split.json) records 10 new layouts for each of 16 starting health values after excluding 1,469 effective Java seed identities. Keep these layouts out of future tuning and validation.

Both bots played both seats against seven panel opponents and five historical bots under four physics profiles. The 30,720 games produced zero warnings or faults. On the family-balanced Gold panel, CR-011 scored 88.39% against CR-005's 77.80%. The gain was 10.59 percentage points with a 95% paired layout bootstrap interval of 8.03 to 13.16 points. Direct Gold games against CR-005 yielded 185 wins, 2 draws and 133 losses.

## Failed checks

| Gold measure | Observed | Required |
|---|---:|---:|
| Gain against the two simulated fortress bosses | +2.27 pp | ≥ +5 pp |
| CR-005 wins retained against economic double punch | 158/200 (79%) | ≥ 160/200 (80%) |
| Useful late Knight batches per exposed turn relative to CR-005 | 87.32% | ≥ 95% |

The fortress score rose from 89.61% to 91.88% across 640 games per bot. The economic score rose from 63.13% to 71.56% despite losing 42 previous wins. Neither score predicts performance against the live Boss.

The late Knight check includes every Gold pairing where CR-005 played beyond turn 180. After weighting opponents equally by family, CR-011 had 2,242 useful batches in 78,735 exposed turns and CR-005 had 4,792 in 146,951. Damage per exposed turn rose 12.42%. Restricting the comparison to pairs where both reached late play gives 98.72% of baseline useful batches per turn. That narrower comparison is diagnostic only. Investigate this difference on development layouts before changing Knight purchases.

## Verification

An independent count from the four raw game files confirmed complete, unique match keys, all four profile scores, the direct record, incident counts and the three failed values. Rechecking the exact fractions against all 46 frozen thresholds confirmed the [saved verdict](validation.json). Standalone sanitizer and protocol checks passed for 750 turns. All seven arena tests passed.

From the CR-011 directory, `python3 w5/validate.py validation` checks the frozen inputs and returns the saved verdict with exit code 1. It does not allocate another split. Raw layouts and game logs stay in local run storage. Any revised candidate needs a new freeze and fresh validation.
