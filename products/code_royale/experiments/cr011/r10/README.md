# CR-011 revision 10

**Failed 3 of 46 fresh-validation checks.** CR-005 remains the production bot. All four validation splits are spent and excluded from further tuning. Sealed qualification and live testing did not proceed.

Revision 10 changed only the opening reservation: at income five or more, the first Knight purchase no longer waits for a five-turn follow-up to be affordable. Revision 9's tower-coverage penalty and 18-turn failed-project cooldown were retained. The focused opening test was updated to assert immediate purchases at income six once 80 gold is available.

## Development result

The 18,432 development games passed all 46 checks. The family-balanced Gold panel score was 89.97% against CR-005's 77.41%, a gain of 12.57 points. Direct Gold games against CR-005 produced 133 wins, 1 draw and 58 losses. Economic retention was 83.90%, compact fortress gain was 3.91 points, combined Boss gain was 5.34 points, and useful late Knight production was 99.86% of baseline.

## Fresh validation result

The 160 fresh layouts produced 30,720 games. The family-balanced Gold panel score was 89.47% against CR-005's 79.96%, a gain of 9.51 points. Direct Gold games against CR-005 produced 211 wins, 6 draws and 103 losses.

Economic retention improved to **177/215 weighted wins (82.33%)**, passing the 80% gate. However, the broader opening change regressed three other checks:

| Failed Gold measure | Observed | Required |
|---|---:|---:|
| Compact fortress gain | -2.34 pp | > 0 pp |
| Combined fortress Boss gain | +2.50 pp | ≥ +5 pp |
| Useful late Knight batches per exposed turn | 93.28% | ≥ 95% |

There were zero cooldown violations. Late Knight damage per exposed turn remained 120.46% of baseline. Revision 9 is therefore the stronger base: its only failure was economic retention, whereas revision 10 trades that failure for three others.

The saved [validation report](validation.json), [split receipt](validation_split.json) and [freeze](freeze.json) are immutable. From the CR-011 directory, `python3 r10/evaluate.py validation` returns the saved failing verdict without allocating another split. Raw layouts and logs stay in local run storage. No live games or ranked submissions were made.
