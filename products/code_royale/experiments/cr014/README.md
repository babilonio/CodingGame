# CR-014 raid search timing

CR-014 is an offline experiment based on frozen [CR-013](../cr013/README.md).
The [live diagnostic](../cr013/live.json) recorded four missed deadlines.
CR-005 remains ranked. This work used no new test games, qualification
layouts or submissions. The strategy failures from CR-013 still apply.

## How the planner handles a slow turn

The [candidate](candidate.cpp) starts a steady clock after reading gold and
the touched site. The raid planner examines all first moves, then advances
every first move one depth at a time. It keeps two continuations per move.
If 18 ms elapse, it returns the best action from the last fully scored depth.
This keeps a partial search from favoring directions visited first. At full
depth it uses the original scoring, tie order and passive tail.

The budget is cooperative. The first layer always finishes, and the clock is
checked between roots after that. Reading the turn header, scheduling delays,
finishing a root and flushing output can add time. The 50 ms server limit
leaves room for that overhead. Non-raid decisions use the old policy.

An index of 64-pixel bins filters out distant sites before collision checks.
A push refreshes the candidate set and resumes at the next site in the
original order. A GCC optimization hint is active on unoptimized GCC builds.
The deadline also works without the hint.

## Reproduction

Run these commands from this directory on an idle host.

```sh
bash check.sh
python3 bench.py
```

[The tests](test.cpp) compare 64,000 positions with the original collision
loop and check a push into site 31. They also compare a forced deadline
against the natural one-turn horizon from 16 directions. [The test script](check.sh)
runs these, the mine rules, mechanics fixtures and three policy modes with
strict warnings and with AddressSanitizer and UndefinedBehaviorSanitizer.

[The benchmark](bench.py) requires the local CR-013 live plan and archived
reports under the repository's runs directory. [The helper](reconstruct.cpp)
replays both sides' recorded actions through the local Gold simulator. Only
public observations go to the bot. Commands before the fault are compared
against the archived replies. Server input frames and elapsed times are
unavailable. The local measurements cannot establish why the server timed out.

[The report](timings.json) records interactive wall time from writing input
through receiving both lines. The first turn of each stream is measured
separately. The timing checks require first turns below 500 ms, later p99
below 25 ms and later maximum below 35 ms. The reconstructed fault turns
are also measured nine times per build. Depth counts come from a separate
instrumented pass. Times and cutoff decisions can vary with CPU load.

## Local results

**Offline timing passed.** The 989 turns cover 870 synthetic inputs and
119 reconstructed turns. Opening and training commands matched in every
build. The separate optimized trace finished all 605 raid searches.

| Build | Later p99 (ms) | Later max (ms) | Different actions vs CR-013 |
|---|---:|---:|---:|
| CR-013, GCC -O2 | 12.19 | 14.84 | 0 |
| CR-014, GCC -O2 | 9.32 | 11.47 | 0 |
| CR-014, GCC -O0 with hint | 18.24 | 18.29 | 63 |
| CR-014, GCC -O0 without hint | 18.40 | 18.42 | 205 |
| CR-014, forced one layer | 0.46 | 0.51 | 495 |

| Pair | Fault turn | Prior replies matched | CR-013 -O2 median (ms) | CR-014 -O2 median (ms) |
|---|---:|---:|---:|---:|
| 1 | 26 | 25/25 | 5.71 | 4.28 |
| 5 | 38 | 37/37 | 5.95 | 4.08 |
| 7 | 29 | 26/28 | 6.41 | 4.73 |
| 8 | 26 | 25/25 | 6.04 | 3.98 |

Pair 7 diverged on turns 27 and 28, making that reconstruction especially
uncertain. Optimized command parity compares the two binaries on identical
local observations. It does not imply perfect agreement with archived play.

## Live deadline regression

**All four games completed without a missed response.** The [live report](live.json)
covers a separate four-game cap, with zero submissions. The test replayed
the four previously failed games using the same opponents, map options and
seats. Both bots repeated all 115 prior turns of commands across the four
games. The server returned no per-turn timings. This checks completion on
these cases only. The strategy remains unqualified and CR-005 remains ranked.

| Previous pair | Previous timeout | Replay | Turns | Final HP, ours vs theirs |
|---|---:|---:|---:|---:|
| 1, Empress | 26 | 956358387 | 54 | 0 vs 9 |
| 5 | 38 | 956358633 | 56 | 38 vs 0 |
| 7 | 29 | 956358880 | 250 | 53 vs 16 |
| 8 | 26 | 956359081 | 154 | 0 vs 45 |

The factory's legacy strategy check failed on the opening fixture. The
new and previous bots agreed on all opening fixtures and the training
sequence, including the ten legacy differences already recorded for CR-013.
The frozen binary passed 1,000 additional protocol probes and the sanitized
build passed 250. No legacy expectation or ranked release gate was changed.

The frozen source still contains an outdated comment above RaidChoice about
fixed work. The actual planner checks the clock as described above.

## Local referee audit

[The audit](replay_audit.py) feeds the four sets of recorded commands to
each of the four CR-011 physics profiles. It runs the full CR-014 policy on
local public inputs to check command agreement, then advances the referee
with both **recorded** commands regardless of any differences. Reproduce
from this directory with `python3 replay_audit.py` and the local reports.

[No profile](replay_audit.json) reproduced both final HP values and the
terminal turn for any of the four games. Gold first disagreed with the
recorded CR-014 decision on turns 27, 38, 27 and 26 respectively. The
online prefixes did match between CR-013 and CR-014, including pair 7.
Timing and physics can both affect decisions. This audit cannot isolate
them because the logs contain neither the live observation nor the time
taken. Warnings after divergence are local replay artifacts. The earlier
[50-game study](../cr011/w0/physics/README.md) also found that exact
terminal agreement is rare.
