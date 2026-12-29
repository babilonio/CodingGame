# CR-015 fresh validation protocol

[The development freeze](freeze.json) identifies the full-depth offline runner
and its candidate. The question is whether Gold gains against CR-005 and the
survival checks persist on new maps. Independent approval of these inputs by
Kimi K3.1 Pro and Neon precedes allocation. Neither this test nor an approval
for it qualifies a build for ranked play.

Use one private set of 160 layouts, ten per starting health from 25 through
100 in increments of five. Exclude all 2,917 historical effective 48-bit
identities. Save the exclusion set before adding the new seed file so the
original evidence remains verifiable when historical coverage grows. Keep
the seed order and all raw match records in ignored local storage. Record
the cohort as spent before launching the first game. No redraws or tuning.

Run CR-005 and CR-015 in both seats against seven scripted and five historical
opponents in Gold, Converged, Drift A and Drift B. The four matrices must
contain 30,720 games in total. Apply the 46 original checks and the frozen
10,000 paired whole-layout bootstrap. The two fortress opponents share one
family weight. Any failure or missing result stops advancement. The offline
runner enforces full depth, so live timing remains a separate question.

From this directory, the following commands test the safeguards and check
the frozen sources without allocating any layouts.

```sh
python3 test_fresh.py
python3 fresh.py check
```

After both reviews are recorded, `python3 fresh.py run` starts or resumes
the one validation on the same inputs. Use `python3 fresh.py verify` for
a read-only recomputation from the saved games, and `python3 breakdown.py`
for the Gold fortress and early death counts. A reproduced failure exits
with status 1. After allocation use these commands in place of recreating
the original development freeze, since the historical scanner now includes
the validation layouts.
