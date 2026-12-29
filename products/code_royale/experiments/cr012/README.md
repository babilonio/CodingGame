# CR-012 development experiment

The [work plan](PLAN.md) fixes the control, action comparison and evaluation groups.
This is a local development experiment. It does not allocate new maps, change
the release checks, run live games or modify the ranked submission.

## First Gold result

**Keep CR-005 ranked and revision 11 as the development control.** The
[joint planner](candidate.cpp) clearly improved on the movement-only planner.
Its small gains over revision 11 remain uncertain in both groups. Stop before
fresh validation or a live test.

| Opponents | Games per policy | Revision 11 | Movement | Movement + builds | Gain vs revision 11 (paired 95% interval, points) |
|---|---:|---:|---:|---:|---:|
| [Four primary](focus_gold.json) | 768 | 67.12% | 57.94% | 68.03% | +0.91 (−2.67 to +4.56) |
| [Eight others](transfer_gold.json) | 1,536 | 79.10% | 75.42% | 80.27% | +1.17 (−1.60 to +3.84) |

The two search variants use the same eight-turn forecast plus two passive
turns, shortened near the end. Both keep up to two continuations per first
action. The joint version can also build or upgrade a mine, convert a mine
to a tower, build a new tower or repair one. Movement alone bypasses
revision 11's emergency construction rules when the planner takes control.
Restoring construction inside the search gained 10.09 points (6.51 to 13.74)
and 4.85 points (2.21 to 7.58) against that weaker variant. This comparison
does not isolate better pathfinding.

### Where results changed

- **Primary group.** The joint planner gained 4.43 points against CR-008 and
  2.08 against CR-010. It lost 1.04 against the compact fortress and 1.82
  against the economic opponent. Late deaths fell from 76 to 51, but useful
  Knight batches fell from 4,115 to 3,988. In the other group late deaths
  rose from 58 to 59 and useful batches fell from 9,184 to 9,089.
- **Starting behind.** In 169 primary games with a health deficit at first
  raid entry, the gain was 5.92 points (−1.95 to +13.58). All 169 came from
  just CR-008 and CR-010. In 426 such games in the other group the gain was
  3.05 points (−2.49 to +8.28). The intervals resample all 96 layouts and
  recompute the subgroup size each time. Opponent mix and health are related.
  Using health alone to decide when to switch remains an untested idea.
- **Reversals.** The joint planner turned 104 outright losses into wins and
  98 wins into losses in the primary group, with 139 and 122 respectively
  against the other opponents. In those lost wins it averaged 1.69 and 1.79
  more mine losses, 38 and 26 extra turns without pressure, and 21.82 and
  19.88 less Knight damage. These are associations in games selected by
  outcome. Mine losses include voluntary conversions and game lengths differ.

**Next development test.** Keep movement, timing and training fixed. Compare
the joint planner against a version that retains revision 11's restrictions
on replacing productive mines with towers. Count voluntary conversions and
enemy demolitions separately. Check income at 12 turns, the next effective
Knight wave, Queen deaths and final scores. A gain in survival alone would
leave the main tradeoff unresolved.

### Checks

All 2,304 compatibility games reproduced revision 11 exactly. Across the
6,912 policy games there were zero warnings, faults or repeated failed
projects. [Verification](verification.json) passed on 870 synthetic turns.
The recorded default build measured 12.55 ms at p99 and 14.79 ms maximum
after the first turn. These are local timings. The two opponent groups
reuse the same development layouts and provide no fresh-map evidence.

## Reproduce

From this directory, using Python 3 and g++ with C++17 support, run

```sh
bash tests/run_all_tests.sh
python3 test_compare.py
python3 verify.py
python3 compare.py
python3 compare.py --group transfer
```

The [independent fixtures](tests/README.md) check the reference mechanics,
command legality, project cooldown and training in strict and sanitized builds.

[Verification](verify.py) compares the standalone default, explicit search
modes, offline adapters, frozen reference and sanitized default on identical
public inputs. Three 250-turn sessions exercise economy, raids and late play.
A further 120 synthetic frames stress the branch and entity limits with 32
enemy Knights, a buildable site and upcoming spawns. These are protocol and
latency tests. The synthetic frames do not simulate the effects of earlier
decisions. Opening actions through turn 25 and all training lines must match
the reference for identical input streams. Training can legitimately differ
during games as movement changes the observed state.

[Comparison](compare.py) compiles [the development runner](bench.cpp) with
the frozen CR-011 game loop and [a public-view adapter](adapter.hpp).
It reads only the original development layout file. Binary and match caches
under ignored build and run directories are bound to source dependencies,
compiler flags, seed digest, group and physics profiles. On a clean checkout
the control is rebuilt directly from revision 11.

Each opponent receives the same 96 maps in both seats. The focus group has
768 games per policy and the transfer group 1,536. Mode 0 must reproduce the
original rows exactly and does not count as additional evidence. The two
fortress policies are in different groups. Report groups separately because
the eight transfer opponents include policies related to the focus group.
Use `--profiles stress` for the other three physics profiles only, and
`--workers N` to change concurrency. Reports are development estimates.
They do not determine qualification.

## Interpret the measurements

- Score is wins plus half of draws divided by matches. Gains and interval
  endpoints in JSON are fractions. Multiply by 100 for percentage points.
  Both seats and all opponents stay together in each bootstrap draw.
- A lost win includes wins turning into draws. A converted loss includes a
  draw or win. The direct win-to-loss and loss-to-win counts exclude draws.
- Raid entry is the first public frame after turn 25 with an enemy Knight
  within 430 units. The entry HP difference is recorded before acting.
  Both variants must have the same entry turn and HP difference as the
  control. No-raid games form a separate group.
- `loss12` includes terminal damage if a game ends within 12 turns.
  `income12` sums mine rates on the frame 12 turns after entry, only in
  games still running. `common_12` restricts the paired income comparison
  to games still running under both policies. Check early losses separately.
- `enemy_damaged_in_25` counts games in which the opposing Queen loses HP
  in the first 25 turns from raid entry or before the game ends, whichever
  comes first. This includes tower hits. Use `k_useful` and `k_damage` for
  the referee's Knight-specific engagement and damage counts over the game.
- `raid_mine_losses` counts mines that disappear with reserves above one
  turn of income, including our own conversions to other structures. `protected_income_turns`
  counts turns with protected income and no exposed income. Duration affects
  both, so interpret them alongside terminal results, travel and casualties.

## Planner regressions

Run from the CR-012 directory to exercise both tactical modes directly.

```sh
for mode in 1 2; do
    g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -DCR012_MODE=$mode test_planner.cpp -o /tmp/cr012_planner_test
    /tmp/cr012_planner_test
done
```

[The planner tests](test_planner.cpp) check strict contact tolerance, ambiguous
touches, construction after an approach, cooldowns, Knight attack reach,
tower damage against a Queen and target eligibility until unit cleanup.
The local search is an approximation. It considers at most eight nearby
enemy Knights initially, up to 12 with spawns, and assumes a stationary
opposing Queen. It omits allied units, Archers, Giants, future purchases
and exact Gold collision sweeps. The match evaluator uses the full offline
referee for both sides.
