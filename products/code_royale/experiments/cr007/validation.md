# CR-007 replay audit

**Partial improvement.** Initial geometry and both HP values agree on all eight
diagnostics (192 sites, including 48 on 101 and 202). Two T7 mismatches move
to T8. No complete trace agrees. No corrections, debt, command extensions
or resets are used. Run `python3 validate.py "$R"` after building, where R is
the local Code Royale evidence directory. This prints every T1–12 observed
field difference as recorded/model, including empty diffs, and the first
difference per field thereafter. T1 denotes the first input.

## First observable event

Seed | CR-006 | CR-007 Gold | Compared turns before/after of available | Queen HP errors before/after | Damage errors before/after
---|---|---|---|---|---
815234871 | T8 x 1532→1531 | same | 42/42 of 42 | 29/33 | 11/11
84586376 | T21 other x 1435→1433 | same | 48/48 of 48 | 31/28 | 9/12
480132855 | T7 nearest 1466→1462 | T8 x 1583→1584 | 57/57 of 57 | 69/69 | 19/19
530145547 | T10 x 434→432 | same | 51/51 of 51 | 62/62 | 15/15
844936335 | T23 nearest 935→929 | T23 nearest 935→933 | 38/38 of 41 | 13/13 | 7/7
77 | T7 x 254→255 | T8 y 296→293 | 213/212 of 215 | 343/341 | 38/32
101 | T20 other x 1282→1283 | same | 84/85 of 108 | 87/91 | 31/31
202 | T20 other x 1402→1401 | same | 155/157 of 203 | 230/234 | 51/49

On 480132855 the first two Knight batches complete on T6. Both queens
and troop counts are exact on T7. The distance error therefore precedes
the first chase. On 77 the T6 birth nudges the friendly queen during
separation. Reducing only post-batch separation to one ordered sweep
restores both T7 inputs. On 815234871 the first own wave is already moving
on T7. On 530145547 the T9 enemy birth coincides with friendly troop
movement. On 101 and 202 three friendly Knights remain at first observed
enemy displacement. The evidence lacks individual troop positions and
within-turn states. It cannot identify a unique server algorithm or
exclude earlier latent differences.

Run `python3 hypotheses.py "$R"` for diagnostic screening. Exact initial
input runs summed across eight traces are 108 before, 110 one birth sweep,
108 positive offsets, 107 coincident offsets, 108 no initial step, 59
rounding queen moves before separation, 108 interleaved team order, 107
converged movement sweeps, 108 no mobile pair slack, 99 one movement step,
108 aging newborn Knights, 108 immediate tower range. One sweep also scored
110 with interleaved order, positive offsets or pooled births. Preserve
source ordering, signed offsets and callbacks to minimize changes. Wider
exploratory combinations of offsets, spawn distances, pair traversal,
slack, radius and fan placement failed to recover continuous agreement.
The one-sweep rule is an empirical hypothesis. The pinned sensitivity
retains source convergence.

Across 688→690 compared inputs, combined queen coordinate errors fall
1333→1282, touch 44→41, enemy Knight count 118→117, and per-queen damage
181/1360→176/1364. HP mismatches rise 864→871, gold 328→351, income 72→94
and nearest distance 319→322. Missing suffixes total 77→75 inputs.

## External command-only check

Each result gives last turn and seat 0/1 HP. An asterisk means alive at
command EOF before horizon. W counts warning entries recorded/before/after.
Δ counts unmatched turn, seat and message entries in both directions.

Game | Recorded | Before | After | W | Δ before/after
---|---|---|---|---|---
952683306 | 47 21/0 | 47 18/7* | 47 18/10* | 0/0/0 | 0/0
952943949 | 88 66/0 | 88 71/18* | 88 71/18* | 0/0/0 | 0/0
952693268 | 113 0/10 | 113 32/22* | 113 36/21* | 0/1/1 | 1/1
952704649 | 125 36/0 | 125 33/12* | 125 33/12* | 9/9/9 | 0/0
952693130 | 151 42/0 | 151 16/34* | 149 35/0 | 2/3/2 | 3/0
952942106 | 250 85/20 | 250 84/49 | 250 84/45 | 0/0/0 | 0/0
953037184 | 250 26/25 | 250 18/19 | 250 19/20 | 0/1/1 | 1/1
952708213 | 250 64/67 | 250 71/70 | 250 67/71 | 0/1/1 | 1/1
952691468 | 35 25/0 | 33 28/0 | 33 28/0 | 4/4/4 | 0/0
952703558 | 250 32/90 | 232 0/90 | 250 23/90 | 0/1/1 | 1/1

Total absolute HP error at last available states 241→162 (pinned 276).
Exact terminal durations 3→4, exact warning streams 5→6, exact HP pairs
0→0. Both close results still flip. These streams are external to physics
screening but previously seen in CR-006. No inference of promotion follows.

## Source audit

Reviewed the nine files in kotlin.sha256 at
`349924a140258107a5f6f75d5d6bde717e12ae3b` against the CR-006 port and
`Gold:f6e907bb97d774da936065518b390ab12ca00d5ffd45410b4ac7ecec32f7df37`.
The [previous rule table](../cr006/validation.md) applies with the birth
exception above. This is a source comparison, without a running JVM referee.

* Constants and Referee.init match Game construction and Random. Pinned
  200/30 and Gold 250/25 denote horizon/Knight HP. MapBuilding matches
  sample order, symmetric passes, gap 90, 60–90 radii despite the
  statement's 110, bonuses and initial separation. Vector2 matches
  squared comparisons, near-zero normalization, double movement and final snap.
* MapBuilding.collisionCheck matches sweep's directed pairs, bounds before
  each outer loop, inverse mass, tolerance and +1/+20 displacement. Static
  pairs are skipped only once bounded and disjoint. Referee.allEntities
  orders creeps by seat then queens then sites. The commented alternative
  is covered in team_order. Referee.gameTurn moves in five fifths. The
  source callback advances signed diagonal spawns 30 and converges after
  each batch, unlike the selected hypothesis.
* Player and Referee state delivery agree on unique touch, relative seats,
  own or strict 300 visibility, including nearby enemy mine rates. TRAIN
  checks precede queen moves, contested builds drop turn modulo two per
  Gold's zero-based parity. Engine turn origin remains unverified. Parser
  equivalence is scoped to ordinary ASCII commands, excluding engine
  exceptions, timeout handling and malformed Unicode.
* Characters matches type-stable moves, three-unit chase offset, strict
  attack ranges, nearest Archer target, Giant tower selection and damage.
  Referee orders nearest-site demolition and aging before structure actions.
  Structures matches site order, previous tower range (zero at birth),
  radius-adjusted shot damage, decay, final mine payout and completion on
  progress equality. Dead targets persist until cleanup. Utility clamps
  health. PlayerHUD and animation callbacks are display only.

One sweep can leave a crowded newborn batch overlapping until movement.
The mechanics fixture measures squared separation 194 between two Knights
at birth, below 1600. It also checks that convergence separates that pair.
This approximation conflicts with the ideal non-overlap rule and is a
specific reason to compare both profiles.
