# Silver simulator validation

The read-only official checkout of eulerscheZahl/Troll-Farm was clean at
`290129129db7a7539d98739ebdb0ed63ee6ceb50`. Level 3 explicitly welcomes
the player to Bronze and adds the last rules. Level 4 removes that banner
and is the Silver statement. The same full mechanics run at levels 3 and
above. The staged rules and 80 settled battles match
`Silver:599223d4f3ed4a946e6e105b7a04414469265864bf367e3521e94848e667c576`.
Read-only telemetry for 42045743 had 41 wins and 39 losses (15/28 wins
first seat and 26/52 second). The selected archives are diagnostic cases.

## Replay protocol

[Evidence hashes](evidence.sha256) pin the external manifest and all ten files.
[validate.py](validate.py) feeds the exact signed seed and both stdout lines
per turn to [replay.cpp](replay.cpp). There is no map input, state correction,
log-driven movement or score injection. Compare sorted multisets of complete
summary lines per turn, retaining seat, actor, coordinates, type, quantity,
pluralization, multiplicity and failures. Verify reported moves against the
resulting positions, stationary workers against their preceding positions,
and both scores and terminal turn against the archive. The archive exposes
events, not full position and inventory snapshots. Unreported state is inferred
by simulation. Transfers count harvest, plant, pick, drop and collection lines,
including iron and wood. Failure counts include blocked landings and the
referee's grouped error messages.

| Game | Turns | Events | Moves | Blocks | Failures | Transfers | Seat 0 / 1 |
|---|---:|---:|---:|---:|---:|---:|---:|
|947679002|300|1479|474|403|403|588|172 / 164|
|947679308|300|2042|1190|35|35|801|288 / 190|
|947679845|300|2023|1221|108|114|406|171 / 166|
|947679932|300|1866|730|436|436|665|174 / 157|
|947680132|300|1437|828|68|68|538|182 / 79|
|947680227|300|1499|779|76|76|631|200 / 180|
|947680330|168|1163|579|172|175|179|82 / 70|
|947680422|300|1288|419|37|125|662|183 / 266|
|948895745|300|1669|796|111|119|750|280 / 105|
|949903471|300|1418|724|116|116|449|283 / 76|
|**Matched**|**2868**|**15884**|**7740**|**1562**|**1667**|**5669**|**10 / 10 pairs**|

All 5,736 player turns matched. The remaining successful lines are 768 tree
damage reports and 40 hires. No unresolved consequential discrepancy occurred.

## Engine findings

* Board.createMap receives a Random interface from the game manager. Using
  plain java.util.Random's 48-bit LCG failed **all ten** on turn one, including
  shack (5,6) instead of (7,2) on 947680330. The Java SHA1PRNG provider stream
  seeded with little-endian long bytes reproduced all ten. The provider is
  inferred from parity since the dependency source is outside the checkout.
  [board.hpp](board.hpp) includes both implementations. Passing an extra
  argument to the replay executable runs the negative control. BoardView
  decoration and BirdView draws share the movement stream.
* Generate symmetric terrain and tree ages, reject invalid layouts and continue
  consuming the stream. Flood from a shack but never through it. Unreachable
  goals first reduce to Manhattan-nearest reachable cells. For distant orders,
  select uniformly among closest legal landings in x-major order, even consuming
  a draw on a singleton. Parse-time draws include later discarded duplicates.
* Within each team, release unique destinations in descending worker ID, resolve
  cycles, then break outstanding ties in favor of the highest ID. Opponents
  may overlap. [game.hpp](game.hpp) validates against pre-turn state and applies
  move, harvest, plant, chop, pick, train, drop, mine, then growth. A last item
  available at the **start** of a distribution round goes to each eligible
  worker, for fruit and wood alike. Identical seeds are both spent on one
  tree. Contradictory seeds stay in both bags and the first PlantTask reports
  the conflict. Damage persists across growth, which only adds the size delta.
* While any trees remain, reset the grace counter to zero and maximize it over
  workers standing on trees using floor(shack distance / speed) + 6. With
  no trees, pre-decrement and end at zero or below. Also end if both are
  stuck, or a stuck player trails. Stuck means no fruit in stock and no
  non-iron cargo. Replanting before expiry restores the tree rule.
* On 947680330 the seat-1 lead was 85–78 after T137. With three workers,
  the T138 hire cost 4 plums, 7 lemons and 12 apples plus 3 iron. The 23-point debit made it 62–78. T151 left grace 17. T152 removed
  the last tree and left 16. T168 expired at 70–82. Deleting only that TRAIN
  and replaying the remaining orders gives 91–82, including failed orders for
  the absent recruit. The challenger also declines training on the original
  T138 state. This intervention does not model an opponent adapting.

## Regression coverage

[mechanics.cpp](mechanics.cpp) checks the two RNG starts, seeded movement
ties, non-transit and blocked targets, chains, swaps, ID priority, overlap,
both duplication rules, both seed conflicts, wet and dry cooldowns, damaged
growth, capacity, iron, wood scoring, spawn blocking, pick before training and
early termination. [The Python tests](../../tests/test_tf003.py) compile it
and independently check the candidate and the frozen strategy fixtures.
The incoming-landing regression first verifies the ranked redirect to (7,0)
alongside an order from (6,0) toward (8,0), then requires unique attainable
landings and continued harvesting.

The simulator models Silver command transitions and scoring. It does not
emulate platform time strikes, graphics or player disconnection. Tests and
benchmarks use complete action lines. Parity is evidence for these streams,
not a proof for arbitrary malformed referee input or every seed.

## Diagnostic interventions

[diagnose.cpp](diagnose.cpp) runs the candidate from T1 on the archived
seed and seat, keeping the other side's recorded commands in order. Opposing
worker IDs are mapped by hire ordinal, missing workers are omitted and
commands beyond the recording become WAIT. The opponent cannot observe
changed positions or adapt. These comparisons test specific failure modes.
Only the full, unedited replay above tests parity. The holdout uses
responsive policies in both seats.

| Game | Recorded problem or control | Intervention |
|---|---|---|
|947679002|Empty 4 blocked T24–227, loaded 3 blocked T26–217 behind 1|No blocked orders, 2 idle worker-turns, score 164 → 262|
|947679932|Empty 5 at (9,2) blocked T37–134, 55 attempts at (10,2) and 43 at (9,3)|No blocked orders, 92 idle worker-turns including ripening waits, score 157 → 261|
|948895745|Troll 2 blocked T2–88 at (11,4), first drop T93|First drop T11, zero blocks or idle worker-turns, score 105 → 268|
|947679308|Orchard, 91 apples, score 288|95 apples and score 295|
|947680422|262 apples, score 266|278 apples and score 289|

The blocked streaks are referee failures. Waiting voluntarily is counted
separately. The interventions do not guarantee the same hires or worker IDs.
