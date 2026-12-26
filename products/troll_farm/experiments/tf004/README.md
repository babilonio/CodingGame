# TF-004 · Silver challenger

**Advance to independent validation.** Keep submission 42115749 live. On
192 reserved maps, TF-004 gained **0.6022 match points per game** against
the qualified panel (95% interval **+0.5557 to +0.6478**) and beat TF-003
368–16 directly. No candidate action failed, no move was blocked and no
loaded cycle met the preregistered threshold. These are local results.
They establish neither a Gold promotion nor a win probability against Boss 4.

[Standalone C++17 candidate](candidate.cpp) ·
[Protocol](design.md) · [Archive and factory checks](validation.md) ·
[Development measurements](development.txt) · [Reserved results](holdout.txt)

The panel and evaluation were locked at `8911fa3`. The candidate and
[freeze manifest](freeze.sha256) were committed at `869a408` before opening
the holdout. Candidate SHA-256 is
`772e0fedae5b29e18b363651d2a76a4be57aada0e20e8feea10516071cbabd14`.
All experiments were offline, using the existing TF-003 C++ referee.
No online games, requests, submissions or release edits were made.

## Qualification

The [opponents](opponents.hpp) share a new trip and landing engine independent
of both evaluated policies. They observe terrain, public units, stock and tree
state. They cannot read commands, random draws or hidden planting provenance.
The four strategies have different workforce and orchard rules. A 48-map
pilot exposed weak mixed expansion (.365 points). Adding a dedicated larger
cutter before the final generalists raised it to .708 in the pilot.

On 128 separate maps in both seats, the frozen panel earned **.6650**
against TF-003 (95% map interval **.6084–.7197**). Each family exceeded
.5. The threshold was .65 aggregate, lower bound above .5, with at least
two competitive families. These families share implementation assumptions.
In particular, on one qualification map simultaneous incompatible planting
caused repeated failures. All 145 panel failures came from that map. All
fixtures were retained. See [qualification rows](qualification.csv).

| Family | Plan | Points versus TF-003 |
|---|---|---:|
| Estate | Wet plum and lemon, deficit mining, capacity-four raider | .5586 |
| Specialist | Save for 2402, check payback and maturity | .8945 |
| Mixed | Fruit expansion up to five workers, including a large cutter | .5859 |
| Mill | Capacity-three renewable lumber, contested cuts and removal | .6211 |

## Reserved evaluation

Each primary policy played 1,536 fixtures from identical starting states.
Each map contains both seats and all four opponents. For each fixture, score a
win as one point and a draw as half. Average the eight paired differences per
map. Resample those map means with replacement 10,000 times, preserving
within-map dependence. The percentile interval uses sorted indices 249 and
9749 with Python Random(995). It reflects map variation conditional on this
panel. The subgroup floor was −.05. The lowest observed subgroup gain was
+.4557. The seat means rose by .6061 and .5983.

| Opponent | TF-003 | TF-004 | Gain | Seat 0 gain | Seat 1 gain |
|---|---:|---:|---:|---:|---:|
| Estate | .4479 | .9089 | +.4609 | +.4661 | +.4557 |
| Specialist | .0820 | .8802 | +.7982 | +.7995 | +.7969 |
| Mixed | .3594 | .9310 | +.5716 | +.5938 | +.5495 |
| Mill | .3477 | .9258 | +.5781 | +.5651 | +.5911 |
| **Panel** | **.3092** | **.9115** | **+.6022** | **+.6061** | **+.5983** |

| Policy or separate pairing | W / D / L | Mean points | Mean own / opposing score |
|---|---:|---:|---:|
| TF-003 on panel | 472 / 6 / 1058 | .3092 | 257.55 / 318.90 |
| TF-004 on panel | 1399 / 2 / 135 | .9115 | 446.69 / 286.52 |
| TF-004 vs 42115749 | 368 / 0 / 16 | .9583 | 477.88 / 243.62 |
| TF-004 vs both older controls | 752 / 2 / 14 | .9805 | 495.89 / 137.09 |

The direct 95% map interval was .9297–.9818. Each older control gave
376 wins, one draw and seven losses for TF-004. Direct and calibration games
carry zero weight in the primary estimate. Of the 1,536 panel comparisons,
937 improved, 591 tied and eight worsened. Mean wood points rose from
168.47 to 400.65. There is a tradeoff. TF-004 harvested fewer apples
(13.47 versus 62.13) and recorded more idle worker-turns (49.12 versus
19.37), with about one more worker and some deliberate ripening waits.
The longest unchanged bag lasted 24 ticks in one candidate fixture, below
eight revisits. TF-003 had 27 sustained cycles and five failed orders.
The candidate had zero of each across all 2,688 of its games.

## Decisions on 64 development maps

Each row in [development.txt](development.txt) uses the same 512 fixtures.
The selected policy earned .9229, compared with TF-003 at .2930. Small
differences among variants are exploratory. We also screened combinations
during development, then reran the [listed ablations](variants.txt) against
the final implementation. The development split informed selection.

* **Train immediately**, buying the best affordable opening profile within
  the small generalist template. Reserve a second hire of 2 speed, 4 capacity,
  0 harvest and 2 chop. At two workers that costs 6 plums, 18 lemons, 2 apples
  and 6 iron. Track stock and incoming cargo, cultivate deficits and stop
  on depleted boards or a short horizon. Waiting for a 222x generalist scored
  .8887. Saving for only the specialist scored .6553. Expanding up to five
  scored .9092. Capacity three scored .8555 and 2422 scored .8545.
* **Measure the marginal hire.** The omit intervention follows the same
  policy through the first affordable specialist, cancels training and
  releases the reserves. Among the 479 fixtures reaching this decision,
  hiring improved final score in 476, averaging +238.58 net points including
  the training debit. Across all fixtures omit scored .2617. The bounded
  shared-tree production estimate with and without the recruit scored .9209
  versus .9229 for the simpler horizon test. It fell to .9043 with expansion.
* **Fund the cutter first.** Disabling shortage prioritization scored .4502.
  Reactive mining scored .8115 and no mining .2812. Removing the seed
  reservation tied in isolation. Without purposeful plum, lemon and apple
  cultivation the score fell to .8047. Routine wet apple investment scored
  .8838. Apple planting remains available on empty boards and for shortages.
  Starting banana production before training increased our score to 464.58
  but also lifted opponents to 345.22, cutting match points to .8252.
  The selected plan delays this investment while saving, up to T200.
  Removing banana planting scored .8623. Adding aggressive defense of
  vulnerable sites scored .8867 and combining it with early lumber .7920.
* **Assign jobs and landings separately.** Workers bid for collection
  and mining sites. Assign the largest loss of a second choice first and
  update the remaining alternatives. Capacity priority alone scored .8760,
  input order .8389. Use a Hungarian assignment over reachable landing
  cells, with short pinned detours and escalating return priority. A
  returning worker may displace a stationary teammate. Without displacement
  18 fixtures cycled. Disabling all three safeguards gave 30 cycles.
  Removing detours alone scored .9258, but raised idle time from 49.65 to
  55.53 and maximum cargo age from 17 to 21. We kept detours.
* **Intercept mature wood.** Discount likely preempted jobs by arrival and
  action timing. Account for growth during cutting and the duplicated last
  item in simultaneous collection. Removing prediction scored .9121,
  removing exact splits tied, ignoring maturity scored .9141 and removing
  the opposing-side bonus scored .8701. A larger bonus scored .8516.
  Terminal trip feasibility always applies. The final 41-turn liquidation
  window beat a variable threshold using trip lengths, stock, expected
  enemy cargo deposits and the current margin (.9004). With routine apple
  investment the variable threshold fell to .8574.

## Reproduce locally

Run from the repository root with Python 3, g++ and OpenSSL development
headers. Only the simulator requires OpenSSL. Set R to the read-only local
Troll Farm archive root containing referee, rules.txt, sharpen_raw and
tf004_raw. The factory writes local reports in this worktree only. Use a
fresh development output path. The holdout is consumed. Audit it using the
published [fixture rows](holdout.csv) and [field definitions](evaluate.py).

```sh
D=products/troll_farm/experiments/tf004
B=build/tf004
python3 -B "$D/audit.py"
bash "$D/build.sh"
"$B/mechanics"
python3 -B "$D/validate.py" "$R" "$B/replay"
python3 -B "$D/economy.py" "$R" "$B/ledger" > "$B/accounts.json"
python3 -B "$D/diagnose.py" "$R" "$B/diagnose" main > "$B/diagnostics.csv"
cmp "$B/diagnostics.csv" "$D/diagnostics.csv"
python3 -B "$D/evaluate.py" "$B/bench" dev "$B/dev.csv" $(cat "$D/variants.txt") > "$B/dev.txt"
cmp "$B/dev.txt" "$D/development.txt"
make PRODUCT=troll_farm build
python3 -m unittest discover -s products/troll_farm/tests -v
for bot in candidate sanitized; do
  python3 -m products.troll_farm check --mode strategy --candidate "$B/$bot" --count 11000 --seed 995
  python3 -B -m products.troll_farm.experiments.tf003.stress "$B/$bot"
done
python3 -m factory.publish hygiene "$D"/* products/troll_farm/tests/test_tf004.py
```
