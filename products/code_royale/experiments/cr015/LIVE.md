# CR-015 bounded live diagnostic

The sealed [qualification](final_qualification.json) passed all 46 offline
checks. This is a separate, capped CodinGame test-game diagnostic. It does not
submit code, change the IDE or replace ranked CR-005 (submission 42109365).

## Frozen plan

Use exactly eight pairs and at most 16 test games, with zero submissions.
Compare the unchanged CR-015 source against the byte-verified CR-005 release on
the same replay target, opponent, seat and game options. Alternate which bot
plays first in successive pairs.

The six ranked targets are the latest eligible CR-005 battle replays at plan
creation, traversed newest first and selected only to obtain four seat-one and
two seat-zero games. Outcomes are recorded but not used for selection. Two new
Empress Boss matches use newly generated seeds in seat zero. Seats are balanced
four/four overall and interleaved in the plan. None of these targets appeared
in the CR-013 or CR-014 live jobs.

Require all eight pairs, no candidate fault, and mean paired match-point gain
of at least +0.125. Wins score one and draws half. A candidate fault is FAIL;
incomplete evidence without a candidate fault is INCONCLUSIVE. This small,
opponent-selected screen measures live completion and directional strength,
not expected arena rank.

The private plan and replay reports live under `runs/cr015/live/`. The bounded
job database enforces the game and submission budgets and preserves pre-play
cohort provenance. Any ambiguous request must be reconciled before retrying.
Stop on quota exhaustion, changed rules, changed source or unresolved outcome.

The standalone source SHA-256 is
`9a37d06fb6eb04c02dc18abdf3358df2430097747426624b8a194853dee5754b`.
The ranked baseline SHA-256 is
`35cd81c66f0b4a6b40677bb5e1cbfad6dcd46c5c443ee1442fb6bc22f820ef57`.
The rules fingerprint at planning is
`Gold:f6e907bb97d774da936065518b390ab12ca00d5ffd45410b4ac7ecec32f7df37`.

## Operational correction before candidate play

The first battle-list-derived plan used `my_position` as the replay agent seat.
That is not valid for these replays. The first baseline request completed as
game 956398231 in actual seat 0, failed identity verification against the
incorrect plan, and was excluded. The invalid job was finalized as INCONCLUSIVE
with one request spent and no candidate games.

The replacement uses `agents[index].me` from each archived replay. To remain
below the original 16-request cap including that mistake, it has seven pairs
and at most 14 new games: five ranked replays and the same two unplayed Boss
targets. Four pairs are seat 0 and three are seat 1. `min_pairs` is seven with
the same +0.125 threshold and fault rule. No outcome from the invalid request
was used to select or remove a target.
