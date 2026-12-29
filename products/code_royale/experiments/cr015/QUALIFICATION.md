# CR-015 sealed qualification protocol

The [fresh validation](validation.json) passed all 46 checks. This final
offline barrier uses the same reviewed candidate, runner, opponents, physics
profiles, gates and 10,000-resample whole-layout bootstrap. It does not use
CR-017 or any later change. It does not authorize a live test or submission.

Allocate one private set of 480 layouts, 30 per starting health from 25 through
100 in increments of five. Exclude all 3,077 historical effective 48-bit layout
identities, including the 160 spent fresh-validation layouts. Snapshot the
exclusions before adding the new seed file. Record the cohort as spent before
the first game. An interrupted run resumes the identical ordered cohort; it
cannot redraw maps, even after a failure.

Run CR-005 and CR-015 in both seats against seven scripted and five historical
opponents in Gold, Converged, Drift A and Drift B. The four matrices contain
92,160 games. Apply all 46 original checks without modification. Only PASS
advances to the separate live-review barrier. Any FAIL or missing evidence
stops advancement and retires the split.

The arena adapter enforces complete searches, so qualification measures
full-depth strategy and local physics, not live response reliability. The
standalone latency results and live referee discrepancies remain separate
risks.

From this directory, the following commands test the safeguards and verify the
frozen inputs without allocating layouts:

```sh
python3 test_qualify.py
python3 qualify.py check
```

After validation has passed, `python3 qualify.py run` starts or resumes the one
qualification. Use `python3 qualify.py verify` for read-only recomputation and
`python3 qualification_breakdown.py` for the Gold fortress and early-death
counts. A reproduced failure exits with status 1. No command submits code or
launches an online game.
