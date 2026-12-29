# CR-015 ordered contacts

**Passed development, fresh validation, sealed qualification and the live
protocol screen.** Released as submission **42147867** with exact source
readback. Settled arena strength still requires post-release measurement;
CR-005 submission 42109365 is preserved for rollback.

This [candidate](candidate.cpp) changes how the bot predicts Knight raids.
It advances the whole pack before resolving collisions, visits units in
public order, applies the Queen's higher mass and the referee's extra pixel
of separation, and rounds positions after each turn. The search still uses
CR-014's 18 ms budget and returns the last fully compared set of actions.
The planner uses public inputs only. It models up to eight nearby Knights
plus reinforcements, and omits the enemy Queen from collision resolution.

## Development experiment

The [plan](PLAN.md) uses 96 development layouts, both seats and 12 opponents.
The [full-search comparison](pooled_gold.json) uses frozen CR-013 as the
control because it implements CR-014's search without deadline truncation.
The arena [adapter](adapter.hpp) extends the clock for reproducibility and
throws if a search ends early. Every game is offline.

| Gold opponents | Games | CR-013 | CR-015 | Gain, paired 95% interval |
|---|---:|---:|---:|---:|
| [Focus](focus_gold.json) | 768 | 70.90% | 75.72% | +4.82 pp (+1.04 to +8.59) |
| [Transfer](transfer_gold.json) | 1,536 | 81.77% | 87.17% | +5.40 pp (+3.06 to +7.85) |
| All, equal game weights | 2,304 | 78.15% | 83.36% | +5.21 pp (+2.95 to +7.47) |

Draws score half a point. Intervals use 10,000 resamples of whole layouts.
The bot improved on 58 layouts, tied on 13 and regressed on 25. Early
deaths fell from 12 to 2. First-raid damage over 12 turns fell from 6.66 to
4.71 in focus and 4.73 to 3.53 in transfer, with slightly higher surviving
income in both groups. There were no faults, warnings or repeated failed
projects. These maps were used during development, so the results may
overstate the gain on new maps.

## Mechanics and time budget

The first 3,072 local engagements without new spawns matched Queen damage
and all modeled positions. Adding 3,072 spawn cases revealed 64 missed
barracks demolitions and 89 additional position discrepancies. These are
known limitations of CR-015. [CR-016](../cr016/PLAN.md) tests corrections
against the same fixtures.

The [initial timing run](first_pass.json) saw one shortened search out of
598 in a separate trace. The [repeat](verification.json) saw zero in 1,794.
The standalone bot matched the full-search adapter on 870 turns in each run.
The repeat measured 10.55 ms at p99 and 11.60 ms maximum after turn one.
The forced one-layer build preserved the opening and training commands.
The sanitizer build used an extended clock to compare full-depth behavior.
These timings do not predict how often a live CPU will truncate searches.

## Reproduction

Run from this directory. The comparison needs the archived CR-013
development matrices in local run storage. Run timing tests on an idle
machine. The commands write local reports and use the original development
split only.

```sh
bash check.sh
python3 protocol.py
python3 evaluate.py
python3 development.py
python3 robustness.py
```

## Broader development checks

[All 46 checks passed](dev.json) against ranked CR-005 across 18,432 games
using the same 96 maps, four physics profiles, two seats and 12 opponents.
The uninstrumented Gold runner matched all 2,304 CR-015 rows from the
instrumented runner on the common columns. Loading the cached games
reproduced the exact report. No fresh validation or qualification maps
were used.

Against seven scripted opponents, with each family equally weighted,
CR-015 scored 93.51% on Gold versus 77.41% for CR-005. The paired gain
was 16.10 percentage points (95% interval +13.02 to +19.31). Combined
fortress gain was 8.59 points. CR-015 recorded 145 wins, 4 draws and 43
losses in direct Gold games against CR-005, a score of 76.56%.

The [profile comparison with CR-013](robustness.json) shows a limitation.
The nominal Gold gain against historical bots was 8.59 percentage points.
Under Drift A it was 0.31 points, with the interval spanning zero and early
deaths rising from 9 to 12 in that group. Drift A perturbs spawn locations
and changes collision resolution. This matters because the local referee
did not [reproduce the live endings](../cr014/replay_audit.json).

## Deadline sensitivity and review

Forcing a [depth-four cutoff](sensitivity.py) in a temporary build reduced
the pooled score from 83.36% to 79.19% on the 2,304 Gold development games.
The [change](sensitivity.json) was −4.17 percentage points (95% interval
−6.16 to −2.19). Early deaths rose from two to four. This scenario always
returns the last complete layer before expanding a fifth, except when the
natural horizon is shorter. It does not estimate how often the live server
would reach the deadline. The [four live completions](../cr014/live.json)
were for CR-014, which has a different movement model.

Run `python3 sensitivity.py` after the development run. Before allocating fresh
maps, use `python3 freeze.py`
to check the pinned [development evidence](freeze.json). This script has
no game or split allocation entry point. The freeze includes both timing
runs and excludes the 160 previously spent validation layouts plus the eight
live layouts. Reproduce timings in a separate copy to preserve the measured
reports. The [fresh validation protocol](VALIDATION.md) describes the two
independent reviews, input checks, allocation and result verification.

## Pre-validation review

Both [independent reviews](review.json) cleared the frozen build for
full-depth offline validation. [Kimi K3.1 Pro](review_kimi.json) reproduced
the exact report from 18,432 development games and matched all 2,304 Gold
rows. Its concern about a possible return before depth one was ruled out
by the layer guard and an expired-deadline test.

[Neon](review_neon.json) found a Knight selection error. Older Knights tied
at the eighth distance can fill the pack before a closer Knight appears in
public order. The [CR-017 experiment](../cr017/PLAN.md) isolates the fix.
It is excluded from this validation.

Neon saw zero cutoffs in 620 optimized searches. Disabling optimization
and the compiler hint caused 469 cutoffs in the same workload. The
instrumented runs use synthetic and reconstructed inputs. Live response
times and the actual server compiler flags remain unknown. Both live and
ranked play require separate assessment.

## Fresh validation: PASS

The [160-layout validation](validation.json) excluded 2,917 earlier effective
layout identities and used ten layouts for each starting-health value. An
independent reload of all four raw matrices reproduced all **30,720 games** and
all **46 passing checks**. There were zero candidate warnings, faults or
cooldown violations.

| Physics | CR-005 panel | CR-015 panel | Gain in points (95% interval) |
|---|---:|---:|---:|
| Gold | 78.02% | 93.62% | +15.60 (13.01 to 18.29) |
| Converged | 78.97% | 93.10% | +14.13 (11.74 to 16.58) |
| Drift A | 79.77% | 91.29% | +11.52 (9.39 to 13.72) |
| Drift B | 78.87% | 91.47% | +12.60 (10.18 to 15.13) |

Direct Gold games against CR-005 produced **232 wins, 8 draws and 80 losses**.
The family-balanced Gold panel retained 95.12% of baseline wins overall and
84.29% against the economic opponent. Useful late Knight production was
106.87% of baseline in the exposed cohort.

The two weaknesses that stopped CR-013 improved materially. CR-015 had **zero
early deaths**, compared with seven raw deaths for CR-005 (11 after family
weighting), including six on low-health starts (nine weighted). Against the
compact fortress, CR-015 scored 297/320 versus 274/320; against the independent
stress fortress it scored 320/320 versus 298/320. Combined fortress gain was
**+7.03 points**, above the required five.

This pass does not measure live latency or settle the known local/live physics
differences. The [sealed qualification protocol](QUALIFICATION.md) keeps those
risks separate and uses a new 480-layout cohort with no redraws or tuning.

## Sealed qualification: PASS

The [480-layout sealed split](final_qualification_split.json) excluded 3,077
previous effective layout identities and allocated 30 layouts per starting
health. An independent reload of all four matrices reproduced **92,160 games**
and all **46 passing checks**. The interrupted first process resumed the same
ordered cohort; no replacement maps were allocated.

| Physics | CR-005 panel | CR-015 panel | Gain in points (95% interval) |
|---|---:|---:|---:|
| Gold | 77.22% | 94.10% | +16.88 (15.46 to 18.32) |
| Converged | 77.67% | 93.45% | +15.78 (14.35 to 17.19) |
| Drift A | 78.98% | 91.98% | +13.00 (11.51 to 14.46) |
| Drift B | 77.76% | 91.98% | +14.22 (12.77 to 15.69) |

Direct Gold games against CR-005 produced **701 wins, 9 draws and 250 losses**
(73.59% with draws counting half). Gold win retention was 95.92% overall and
88.67% against the economic opponent. Every leave-one-family-out gain was
positive. Candidate warnings, faults and cooldown violations were all zero.

CR-015 had two early deaths versus 31 for CR-005; both occurred on low-health
starts. After family weighting, early deaths fell by 50 overall and by 37 on
low-health starts. Compact-fortress points rose from 775.0 to 874.5 out of 960,
and stress-fortress points rose from 896.5 to 958.0. The combined fortress gain
was **+8.39 points**.

Use these read-only commands to reproduce the saved verdict and breakdown:

```sh
python3 qualify.py verify
python3 qualification_breakdown.py
```

The sealed maps are spent and cannot be used for tuning. This result qualifies
the unchanged full-depth candidate for the separate live-review barrier only;
it is not a live reliability result or a ranked submission.

## Live diagnostic: PASS

The [bounded live screen](live.json) completed all seven corrected-plan pairs
against CR-005 with **zero candidate faults or response deadlines**. Mean paired
gain was **+0.142857**, above the predeclared +0.125 threshold: one pair
improved, six were unchanged and none worsened. The improvement was a 30–20
win over Empress Boss; the other Boss pair remained a loss. All five ranked
candidate replays were losses shared with CR-005, so this small screen does not
establish expected arena rank.

An earlier plan confused battle-list position with replay agent seat. Its one
baseline request failed identity verification and was excluded without any
candidate game. The corrected plan used actual replay agent indices and 14 new
games. Total server use was 15 test games including the invalid request, below
the original cap of 16. There were **zero submissions**. The
[protocol and correction record](LIVE.md) preserves both cohorts.

## Independent review and release

[Neon approved](review_release.json) one ranked submission after independently
checking the source lock, sealed matrices, live provenance and correction. It
emphasized that the seven-pair screen proves protocol reliability and meets the
directional gate, not expected arena rank.

The standard `factory.job` release path could not be used honestly: its legacy
fixed strategy fixtures intentionally disagree with the newer opening and safe
moves, and the bounded diagnostic job had already completed. Neon therefore
approved the repository's official-API alternative rather than modifying old
fixtures or replaying live games.

[Submission 42147867](release.json) was made once after live account, rules,
quota and previous-submission checks. The pending intent was saved before the
POST, and server readback matched the reviewed source exactly:
`9a37d06fb6eb04c02dc18abdf3358df2430097747426624b8a194853dee5754b`.
The source is archived at `products/code_royale/releases/42147867.cpp`; CR-005's
`42109365.cpp` is untouched for rollback. `release.py check` repeats the
read-only preflight but cannot submit again because the completed intent and
release records now block it.

Initial ingestion recorded four wins in four placement battles, but placement
was only 3% complete. This is not a settled strength result. Continue monitoring
through `factory.observe` before judging the release.

## CR-017 follow-up

The [nearest-Knight correction](../cr017/README.md) passed its targeted and
inherited regression tests. It produced identical rows in all 2,304 matched
Gold development games. It is not included in the reviewed CR-015 build or its
qualification.
