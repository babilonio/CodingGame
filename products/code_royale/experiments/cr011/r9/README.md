# CR-011 revision 9

**Failed 1 of 46 fresh-validation checks.** CR-005 remains the production bot. All three validation splits are spent and excluded from further tuning. Sealed qualification and live testing did not proceed.

Revision 9 increased the evasion search's penalty for leaving friendly tower coverage from 2.5 to 5.0 and widened the ordinary failed-project cooldown from 14 to 18 turns. Revision 8's economy, siege and late-Knight mechanisms were otherwise retained. Focused trials rejected stricter or more permissive siege funding, earlier or additional Giants, longer evasion lookahead and stronger corner penalties.

## Development result

The 18,432 games on 96 development layouts passed all 46 checks with zero warnings, faults or cooldown violations. The family-balanced Gold panel score was 89.71% against CR-005's 77.41%, a gain of 12.30 percentage points. Direct Gold games against CR-005 produced 134 wins, 1 draw and 57 losses.

Compact fortress gain was 4.95 points, combined fortress Boss gain was 5.86 points, economic-double-punch retention was 81.36%, and useful late Knight batches per exposed turn were 100.21% of baseline.

## Fresh validation result

The [160-layout validation split](validation_split.json) excluded 1,789 previously used effective layout identities, including both earlier validation sets. It contains 10 layouts for each starting-health value. Both bots played both seats against seven panel opponents and five historical bots under four physics profiles: 30,720 games in total.

The family-balanced Gold panel score was 88.42% against CR-005's 78.32%. The gain was 10.10 points with a 95% paired layout bootstrap interval of 7.51 to 12.77 points. Direct Gold games against CR-005 produced 209 wins, 11 draws and 100 losses.

Revision 8's failed checks now pass:

- Compact fortress gain: **+6.25 points**, required above zero.
- Combined fortress Boss gain: **+5.94 points**, required at least five.
- Repeated failed projects inside the cooldown: **zero**.
- Useful late Knight batches per exposed turn: **99.14% of baseline**, required at least 95%.

The sole failure was economic-double-punch retention: **81/104 weighted baseline wins (77.88%)**, versus the required 80%. Three additional retained weighted wins would have passed. The candidate's economic score still improved from 64.69% to 74.22%, and enemy Queen HP inflation improved by 6.13 HP.

## Verification

An independent reload of all four sidecar-bound raw game files reproduced complete row counts, the direct record, economic retention, zero cooldown events, the full enriched report and all 46 exact gate fractions. Standalone strict, ASan/UBSan, adapter-equivalence and 750-turn protocol checks passed. Validation source SHA-256 is `fe20bde09d60ca015a049e62d7e59e87f7a90ad7bf55c4800ec9d75cfd414dc6`; the frozen inputs are in [freeze.json](freeze.json).

From the CR-011 directory, `python3 r9/evaluate.py validation` checks the frozen inputs and returns the saved failing verdict without allocating another split. Raw layouts and game logs remain in local run storage. Any revised candidate needs a new freeze and fresh validation.
