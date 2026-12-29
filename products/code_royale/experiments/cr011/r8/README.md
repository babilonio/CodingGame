# CR-011 revision 8

**Failed 3 of 46 fresh-validation checks.** CR-005 remains the production bot. Both validation splits are spent and excluded from further tuning. Sealed qualification and live testing did not proceed.

Revision 8 changed siege funding and late Knight synchronization, and allowed sheltered mines to be recovered from idle Giant barracks or spare towers. It passed all 46 development checks before the source, runner, tests and gates were frozen in [freeze.json](freeze.json).

## Development result

The 18,432 games on 96 development layouts produced zero warnings, faults or project-cooldown violations. The family-balanced Gold panel score was 89.08% against CR-005's 77.41%, a gain of 11.68 percentage points. Direct Gold games against CR-005 produced 126 wins, 3 draws and 63 losses.

Useful late Knight batches per exposed turn were 102.17% of baseline, and late Knight damage per exposed turn was 123.35%. The combined fortress Boss gain was 5.21 points, only narrowly above the 5-point requirement.

## Fresh validation result

The [160-layout validation split](validation_split.json) excluded 1,629 previously used effective layout identities, including revision 7's validation layouts. It contains 10 layouts for each of the 16 starting-health values. Both bots played both seats against seven panel opponents and five historical bots under four physics profiles: 30,720 games in total.

The family-balanced Gold panel score was 89.21% against CR-005's 78.48%. The gain was 10.73 points with a 95% paired layout bootstrap interval of 8.19 to 13.32 points. Direct Gold games against CR-005 produced 190 wins, 1 draw and 129 losses. Economic-double-punch win retention was 85.29%, and useful late Knight batches per exposed turn were 99.71% of baseline; both checks passed.

| Failed Gold measure | Observed | Required |
|---|---:|---:|
| Compact fortress gain | -2.97 pp | > 0 pp |
| Combined fortress Boss gain | +3.13 pp | ≥ +5 pp |
| Repeated failed projects inside the cooldown | 1 | 0 |

The compact fortress candidate scored 84.53% against CR-005's 87.50% over 320 games per bot. The independent stress Boss gained 9.22 points. The single cooldown event occurred in a direct drift-profile match against CR-008; the candidate still won that game. This event is a protocol-strategy failure even though it was not a referee warning.

## Verification

An independent reload of all four sidecar-bound raw game files reproduced complete row counts, the direct record, both Boss scores, the cooldown event, the full enriched report and all 46 exact gate fractions. Standalone strict, ASan/UBSan, adapter-equivalence and 750-turn protocol checks passed. Validation source SHA-256 is `e8f2add7059ad29742b3beb37e686262d793a44a4cb4336fa745d768729a5b9a`; the runner manifest is `bcffe9db7eafd3befc2dc37f716a25e6d709642a1e35d4c6a2a4b481fef113d5`.

From the CR-011 directory, `python3 r8/evaluate.py validation` checks the frozen inputs and returns the saved failing verdict without allocating another split. Raw layouts and game logs remain in local run storage. Any revised candidate needs a new freeze and fresh validation.
