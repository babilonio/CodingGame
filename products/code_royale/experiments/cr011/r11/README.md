# CR-011 revision 11

**Passed development and fresh validation; failed 5 of 46 sealed-qualification checks.** No live games or ranked submissions were made. CR-005 remains the production bot.

Revision 11 extends the evasion search from four to eight turns, retains revision 9's tower-coverage penalty of 5.0, and uses the 18-turn ordinary failed-project cooldown. The opening, economy, siege and Knight-purchase rules are unchanged from revision 9.

## Development: PASS

The 18,432 development games passed all 46 checks. The family-balanced Gold panel score was 88.89% against CR-005's 77.41%, a gain of 11.48 points. Direct Gold games against CR-005 produced 126 wins, 5 draws and 61 losses.

Economic retention was 83.05%, compact fortress gain was 4.95 points, combined Boss gain was 5.08 points, and useful late Knight production was 101.35% of baseline. There were zero warnings, faults or cooldown violations. Strict, ASan/UBSan, adapter-equivalence, latency and 750-turn protocol checks passed.

## Fresh validation: PASS

The [160-layout validation split](validation_split.json) excluded 2,109 earlier effective layout identities. All 46 checks passed across 30,720 games.

The family-balanced Gold panel score was 90.10% against CR-005's 78.68%, a gain of 11.42 points with a 95% paired layout bootstrap interval of 9.05 to 13.79 points. Direct Gold games against CR-005 produced 185 wins, 5 draws and 130 losses.

- Economic retention: **184/217 weighted wins (84.79%)**.
- Compact fortress gain: **+2.50 points**.
- Combined fortress Boss gain: **+5.55 points**.
- Useful late Knight production: **102.26% of baseline**.
- Warnings, faults and cooldown violations: **zero**.

An independent reload of all four sidecar-bound raw files reproduced every exact gate fraction and the direct record before sealed qualification was opened.

## Sealed qualification: FAIL

The [480-layout sealed split](final_qualification_split.json) excluded 2,269 earlier effective layout identities and allocated 30 layouts for each starting-health value. Both bots played both seats against seven panel opponents and five historical bots under four physics profiles: **92,160 games**.

The family-balanced Gold panel score was 88.69% against CR-005's 79.28%, a gain of 9.42 points with a 95% paired layout bootstrap interval of 7.99 to 10.87 points. Direct Gold games against CR-005 produced 564 wins, 15 draws and 381 losses. Overall Gold gain, late-Knight production, early survival and travel checks passed.

| Failed Gold measure | Observed | Required |
|---|---:|---:|
| Compact fortress gain | -0.10 pp | > 0 pp |
| Combined fortress Boss gain | +2.14 pp | ≥ +5 pp |
| Economic-double-punch retention | 512/655 (78.17%) | ≥ 80% |
| Repeated failed projects inside cooldown | 5 | 0 |
| Direct CR-010 score | 51.67% | ≥ 52% |

The five cooldown events occurred in one converged-profile game against the independent stress Boss. Direct CR-010 games produced 491 wins, 10 draws and 459 losses. Useful late Knight production passed at 96.75% of baseline.

## Verification and status

An independent reload of all four sidecar-bound sealed raw files reproduced complete row counts, direct records, incident counts, the enriched report and all 46 exact gate fractions. The sealed layouts are spent and must not be used for tuning. The [frozen inputs](freeze.json), [validation report](validation.json) and [qualification report](final_qualification.json) are immutable.

From the CR-011 directory, these commands return the saved verdicts without allocating new splits:

```sh
python3 r11/evaluate.py validation
python3 r11/evaluate.py final_qualification
```

The validation command exits 0; sealed qualification exits 1. Candidate SHA-256 is `5054a3ae62224a23f34961c2a50e51b6e0129d314453f2f2b6ab38e18334e0b4`. All source and report changes remain local and uncommitted.
