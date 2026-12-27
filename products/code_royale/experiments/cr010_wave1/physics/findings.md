# CR-010 Wave 1 physics audit

## Scope and verdict

Offline inspection only. No CodinGame API calls, no network requests, and no
edits to frozen controls or `cr008/sim.hpp`. `sim_candidate.hpp` is a clean
drop-in copy of the audited `cr008/sim.hpp` port (`sha256
d959c761ecb156cc395aaf834870cbb1ec3424f9b51f21e076679f50d69e19ca`, identical
to baseline). No single tested mechanic change improved parity cleanly and
consistently across screen 7, screen 8, combined 32, and `cr006_raw` without
either contradicting the pinned Kotlin referee, failing the Bronze state
traces in the same direction, or trading one split's error for another's.
Per the stop/no-overfit instruction, the candidate retains the audited port
and reports the negative result honestly.

## Parity before and after

Profile: 250 turns, Knight HP 25, one birth collision sweep. Metrics match
`cr009/evidence.py`; exact duration requires simulated and recorded final
turn to agree and the game to have actually terminated (simulated death or
the 250-turn limit), never a censored live EOF.

| Dataset | Version | Sum abs HP error | Exact HP pairs | Exact duration | Outcome sign | Median prefix | Decision mismatches | Warnings |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| screen 7 (16) | baseline | 159 | 0/16 | 10 | 14 | 25 | 1596 | 15 |
| screen 7 (16) | candidate | 159 | 0/16 | 10 | 14 | 25 | 1596 | 15 |
| screen 8 (16) | baseline | 217 | 0/16 | 8 | 11 | 25 | 1310 | 28 |
| screen 8 (16) | candidate | 217 | 0/16 | 8 | 11 | 25 | 1310 | 28 |
| combined 32 | baseline | 376 | 0/32 | 18 | 25 | 25 | 2906 | 43 |
| combined 32 | candidate | 376 | 0/32 | 18 | 25 | 25 | 2906 | 43 |
| `cr006_raw` (10) | baseline | 162 | 0/10 | 4 | 8 | 25 | 628 | 19 |
| `cr006_raw` (10) | candidate | 162 | 0/10 | 4 | 8 | 25 | 628 | 19 |
| all 42 | baseline | 538 | 0/42 | 22 | 33 | 25 | 3534 | 62 |
| all 42 | candidate | 538 | 0/42 | 22 | 33 | 25 | 3534 | 62 |

## What the pinned Kotlin referee says

The nine files under the private referee checkout match `cr008/kotlin.sha256`.
Effective live-Gold differences from the pinned source are already encoded in
the baseline: 250 turns instead of 200, 25 Knight HP instead of 30, and one
post-batch collision sweep instead of the Kotlin default of 999 (the latter is
empirical; see below). All other audited formulas agree with the pinned source
and are pinned in `mechanics_test.cpp`:

* Java 48-bit `Random`; 12 rotationally symmetric site pairs; radius 60..90,
  reserve 200..250, cap 1..3; strict `<500` / `<200` centre bonuses.
* `roundToInt` is `floor(x+0.5)` for nonnegative coordinates; initial map
  snap, end-of-turn snap, and observation rounding all use it.
* Contact is strict `distance - r1 - r2 < 5`.
* CollisionCheck is ordered over every body pair in place: weights
  Queen/Giant/Archer/Knight = 100/20/9/4, site immovable, each mobile gets
  weighted overlap plus 1, two sites get half overlap plus 20.
* Five movement fifths; Knight target offset 3, stop >50, attack <55, age 1;
  Archer stop/attack 200/205; Giant tower speed 50; Queen speed 60.
* Mine pays `min(rate, reserve)`, exhausts at zero, demolishes preserving
  reserve; Tower starts at 200 HP with range 0 on its first action, decays 4,
  range `int(sqrt((1000*hp + pi*r^2)/pi))`, Giant busts 80, growth +100 capped
  800; Barracks train 5/8/10 turns and batch 4/2/1; structure actions iterate
  sites in order; dead creeps remain targetable until the post-structure
  cleanup.
* Contested builds remove scheduled index `turn % 2`; observations use strict
  visibility distance <300.

## Hypotheses tested (and why they were not adopted)

All comparisons used the same 42 Gold command streams; baseline is 538 error,
0 exact HP, 22 exact durations, 33 signs, prefix 25, 3534 mismatches.

| Hypothesis | Result on Gold replays | Decision |
|---|---|---|
| Map radius range 60..110 from statement wording | Error 2304, prefix 2.0, sign 16, miss 7319; first turns diverge | Reject; Gold map uses 60..90 and matches RNG/symmetry |
| End snap truncation / floor / ceil vs round-half-up | Prefix 181 / 181 / 286; error 711/711/563 | Reject; round-half-up is strongly confirmed |
| No end snap | Error 479, durations 23, sign 34, but prefix 970 and miss 3595 | Reject: physics error falls but bot decisions worsen sharply |
| Snap sites+queens, not creeps | Error 508, exact duration 24, sign 36, prefix 1117, miss 3601; s8 misses +81 vs baseline | Not robust; contradicts source and no clean all-split win |
| Touch threshold 3..7 (global) | Error 516..665; prefix max 1114 at 5; delta 5 strict required | Keep 5; reject `<`/integer variants |
| Build-contact threshold 4/4.5/5.5/6 | Prefix 1075/1064/1101/1101 vs 1114; 4 gives lower error 492 but misses 3778 | Keep strict 5; trade-off not robust |
| Observation touched-only threshold 3..8 | Prefix unchanged 1114; tiny miss change only | Correct at 5 |
| Birth collision passes 0 / 2 / 3 / 5 / 999 | Error 582 / 638 / 652 / 637 / 637; miss 3391 / 3482 / 3469 / 3453 / 3474 | Keep one sweep: best error and duration |
| Spawn distance D and offset vector grid | No exact/robust winner; anti-diagonal and tangent variants often reduce error on some splits but worsen Bronze fresh-spawn distance constraints and/or other split axes | Reject as overfit/unseen; candidate keeps Kotlin formula |
| Spawn offset (1,-1) + Tower mode 2 (best exploratory combo) | All error 410, exact HP 2, duration 25, sign 39, prefix 1141, miss 3260; however screen 7 prefix 404<412, screen 8/raw misses slightly worse, and Bronze fresh-spawn nearest-distance errors grow | Reject due to non-Kotlin direction, split regressions, and Bronze contradiction |
| Collision overlap scale alpha / gap scale != 1 | Alpha 0.5..1.5: error 1399..2913, prefix <=170; gap scale 0.5..1.5: prefix <=190 | Keep alpha 1, gap 1, site gap 1; sharp optimum |
| Mobile/site gap 0..2 | Best prefix 1114 only at 1/1; other combinations fall to 285..1107 | Keep Kotlin push constants |
| Unordered / one-way collision pairs | Constructor/initial state changes immediately; first mismatch T1 | Reject; ordered both-direction Kotlin loop confirmed |
| Body-order permutations (120 grouped orders) | Prefix 1114..1125 only; no large improvement | Keep Kotlin order |
| Five movement fifths vs 1/2/3/4/6/8/10 | Error 1772/1101/776/683/538/626/668/610; 5 best | Keep five fifths |
| Move/collide ordering variants | Per-creep collide error 904/prefix 385; collide-before error 593/prefix 1126; moves-then-one-collision error 1442 | Mixed/source-rejected; keep all move then one ordered sweep |
| Knight HP 10..35 including 25 | Error min 538 at 25; 24=685, 26=575, 27=796, 30=1460, 20=1651 | Keep live-Gold 25 |
| Tower fire/decay order, instant activation, range round/ceil/pre-act | Error 512..551, no prefix gain (1113..1115) and screen 7 error worsens for decay-first/pre; instant build misses 3591 | Keep Kotlin order/formula |
| Aging before vs after structures | Physically identical under same target list/cleanup (538 exactly); type-group structure ordering 545 | No change |
| Structure action type order / reverse order | Error 541..552, duration 21..22; no improvement | Keep site order |
| Trains-before-actions / actions-before-trains | Identical except actions-before-trains worsens raw error 287 | Keep per-player TRAIN then action |
| Contested-build parity flip | No metric change on these 42 (only one late contested sequence) | Keep Kotlin `turn % 2` |
| Visibility radius 200/250/350/400/500/all/persistent | Prefix 852/983/1022/1015/1015/1015/1114; strict 300 best | Keep strict <300 |
| Hide enemy mine income | Identical metrics | No effect on these bots |
| Bronze diagnostic traces (`cr002/cr003`) | Early spawn/state mismatches persist for every tested offset/order/sweep/gap variant; emulating Bronze changes degrades Gold parity | Not used as Gold fitness; residual still unexplained |

## Root causes identified

1. **Confirmed matching mechanics.** Gold map generation and geometry, round
   snapping, strict 5-unit contact, collision weights/push gap, five movement
   fifths, 25 Knight HP, tower range/damage/decay, mine payout/exhaustion,
   structure and action ordering, and 300-unit visibility are all confirmed
   by either sharp metric optima or exact state-trace/derived parity.
2. **One-sweep birth separation is a real empirical Gold difference** from
   pinned Kotlin's default 999-pass post-batch `fixCollisions`; maintaining
   one sweep minimizes HP error and duration error across Gold splits.
3. **Residual divergence originates in tiny early positional drift around
   first spawn/collision**, not in any large rules mismatch. Concrete Gold
   examples: seed 202612264 needs the queen to remain just outside site 16's
   113-unit contact radius at T12 (simulation is at 112.0 and builds; live
   keeps travelling to T19); seed 202612263 differs on the bot's `nearest>200`
   repair branch at T22; seed 173993932 differs on `nearest<420` danger at
   T28. These are 1-few-pixel boundary flips. Small spawn/collision changes
   perturb them chaotically, which explains why many non-physical parameter
   tweaks move aggregate error but none fixes all splits or matches the
   Bronze state traces.

## What remains unexplained

The exact live-engine spawn placement/post-batch separation and/or collision
micro-order is still not identical to the pinned Kotlin source. The Bronze
state-bearing diagnostics show smallest fresh-spawn distance discrepancies of
2..18 units that no tested combination of spawn offsets, initial advancement,
batch sweep count, collision order, or push constants reproduced; those
traces also do not match the Gold profile's empirical one-sweep behavior.
This is consistent with an unseen platform engine change or a different
collision implementation whose exact arithmetic cannot be recovered from
command streams alone. No claim of exact parity or ladder transfer is made;
all conclusions are offline and command-replay based.

## Commands verified

```sh
D=products/code_royale/experiments/cr010_wave1/physics
B=build/cr010_wave1/physics
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "$D/mechanics_test.cpp" -o "$B/mechanics_test"
"$B/mechanics_test"
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer "$D/mechanics_test.cpp" -o "$B/mechanics_test_san"
"$B/mechanics_test_san"
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "$D/inspect_divergence.cpp" -o "$B/inspect_candidate"
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -DCR010_BASELINE "$D/inspect_divergence.cpp" -o "$B/inspect_baseline"
python3 "$D/benchmark_parity.py" --runs-dir /path/to/private/runs/code_royale
python3 -m factory.publish hygiene
git add "$D" && python3 -m factory.publish hygiene --staged
```
