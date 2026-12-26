# TF-003 · Silver challenger

**Advance to independent validation. Keep ranked 42045743 in place.**
On 96 reserved maps, [TF-003](candidate.cpp) gained **+0.309 match points
per game** over ranked, with a **95% interval of +0.285 to +0.332**.
The lower bound cleared zero. The worst seat × opponent change was −0.0104,
inside the preregistered −0.05 floor. This is a result against six local
policies. It does not establish a Gold rank or an arena win rate. All work
was offline. No API requests, external fetches, online games or submissions.

[Design](design.md) and [panel hashes](design.sha256) were committed at
`4880905` before tuning. [Source freeze](freeze.sha256) at `1de1ebc`
preceded the single holdout pass. The candidate SHA-256 is
`ef817df25110b5af822a290cb83295101c0af8f0ef3f5954e0e9bde81e42b703`.

## Reserved maps

Each policy played the same 1,152 fixtures, both seats on 96 maps against
six opponents. Games began from identical map and RNG state within each pair.
Each policy could change subsequent draws through its commands. We counted a
win as one point and a draw as half. For each map, average the 12 paired
differences, then resample the 96 map means with replacement 10,000 times
using Python Random(995). The sorted values at indices 249 and 9749 bound
the interval. TF-003 improved on 94 maps and tied on two. Across individual fixtures,
401 results improved, 740 tied and 11 worsened.

| Policy | W / D / L | Match points per game | Mean own / opposing score |
|---|---:|---:|---:|
| Ranked TF-001 | 730 / 73 / 349 | .6654 | 150.59 / 118.53 |
| TF-003 | 1122 / 0 / 30 | .9740 | 265.51 / 121.77 |

| Opponent | Ranked | TF-003 | Gain | Seat 0 gain | Seat 1 gain |
|---|---:|---:|---:|---:|---:|
| Frozen bot.cpp | .5625 | .9844 | +.4219 | +.3229 | +.5208 |
| Ranked 42045743 | .5000 | .9844 | +.4844 | +.3594 | +.6094 |
| Fruit orchard | .3151 | .9375 | +.6224 | +.6146 | +.6302 |
| Renewable lumber | .9688 | .9896 | +.0208 | +.0208 | +.0208 |
| Aggressive clearing | .9609 | .9635 | +.0026 | **−.0104** | +.0156 |
| Mining and delayed cuts | .6849 | .9844 | +.2995 | +.2917 | +.3073 |
| **All** | **.6654** | **.9740** | **+.3086** | **+.2665** | **+.3507** |

Seat 0 rose from .7057 to .9722 and seat 1 from .6250 to .9757. The
clearing loss in seat 0 is one match point over 96 games. These are subgroup
means, without separate significance claims. [Fixture data](holdout.csv)
uses the field order in [evaluate.py](evaluate.py). [Aggregate results](holdout.json)
include both absolute rates and the paired gain for every subgroup.

| Mean per game unless noted | Ranked | TF-003 |
|---|---:|---:|
| Final fruit points | 149.07 | 109.63 |
| Final wood points | 1.52 | 155.88 |
| First drop, turn | 15.23 | 11.42 |
| Drops | 127.91 | 143.88 |
| Pooled turns between drops | 2.229 | 2.004 |
| Blocked moves | 43.50 | 0 |
| Idle worker-turns | 24.15 | 13.59 |
| Trees planted | 2.49 | 29.60 |
| Iron mined | 0 | .30 |
| Apples harvested | 71.81 | 76.91 |
| Contested items received | .88 | .87 |
| Fruit destroyed nearer enemy shack | 0 | .42 |

Intervals divide summed first-to-last spans by summed inter-drop counts,
including zero gaps. Idle counts no effective order or a stationary MOVE,
including deliberate waits. Blocked attempts are separate. Contested items
are fruits or wood collected from a simultaneous same-action group. Destroyed
fruit on the opponent's side is a denial proxy. It cannot say who would have
collected it. The gain came primarily from banking wood. The mean opposing
score actually rose. The candidate recorded two failed orders across the
panel, both outside movement, on one map in seat 0 against lumber and mining.
Both games were wins. The stored aggregates do not identify their precise
cause. No candidate move was blocked. Some waiting remains, with up to 150
idle worker-turns across the team in one game.

## Strategy and development

The standalone program precomputes directed distances with no shack transit.
It scores harvest, cut, mine and planting jobs, protects seeds before charging
training, and cancels stale plans. Training estimates marginal production
over at most 88 turns and declines late hires when there are no more trees
than workers. Near water it favors apples, including replacing lost trees.
Bananas provide a renewable supply of low-health lumber. Harvest and chop
estimates account for concurrent rivals and odd splits. The last 41 turns
favor banking realizable wood.

For multiple workers the bot solves a minimum-cost assignment over cells
reachable **this turn**, reserving workers performing non-move actions.
This permits swaps and follow-through. A walker stalled twice can exclude
stationary teammates from its distance calculation and switch away from
an occupied resource. Orders are deterministic and work is bounded. The
fallback is WAIT on detected invalid input, missing exits, zero workers, more than
32 friendly workers or a turn beyond 300.

Development used 24 separate maps, 288 fixtures per row and the same turn
budgets. The comparison below changes one choice unless a combination is
named. [All development summaries](development.json) include combinations
and score components. The positive controls also informed selection. For example, decreasing the apple
priority scored .9792 but cut the 947679308 apple yield from 91 to 25.
The rollout tried up to ten sequential trips per proposed worker, updating
availability and removing cut trees. It tied on match points and dropped
that yield to four. We kept the marginal estimate and both orchard controls.
Differences of one or two fixtures are weak evidence.

| Development policy | Match points | Own score | Idle | Blocked |
|---|---:|---:|---:|---:|
| Ranked | 0.6667 | 162.4 | 21.6 | 41.0 |
| Selected, assignment and marginal training | 0.9722 | 267.2 | 15.7 | 0.0 |
| React after stall | 0.9028 | 248.8 | 53.3 | 17.3 |
| Prioritized landing reservations | 0.9236 | 252.0 | 62.7 | 0.0 |
| Prioritized two-turn space-time search | 0.9236 | 253.2 | 60.2 | 0.0 |
| Assignment without detours | 0.9722 | 267.4 | 20.5 | 0.0 |
| Fixed fruit-oriented training | 0.9201 | 246.3 | 41.5 | 0.0 |
| Trip rollout training | 0.9722 | 270.9 | 18.8 | 0.0 |
| Two-turn routing and rollout | 0.9167 | 251.7 | 68.3 | 0.0 |
| No future seed guard or early cancellation | 0.9722 | 267.2 | 15.7 | 0.0 |
| Reactive and unguarded | 0.9062 | 246.4 | 60.4 | 16.2 |
| No water bonus outside close apple sites | 0.9757 | 267.6 | 15.9 | 0.0 |
| No spacing penalties | 0.9722 | 272.4 | 19.2 | 0.0 |
| Neither water bonus nor spacing penalties | 0.9653 | 270.1 | 20.0 | 0.0 |
| Prefer surplus plum | 0.9757 | 275.9 | 19.3 | 0.0 |
| Prefer surplus lemon | 0.9688 | 263.9 | 20.1 | 0.0 |
| Prefer surplus apple | 0.9618 | 262.6 | 19.5 | 0.0 |
| Prefer surplus banana | 0.9722 | 267.2 | 15.7 | 0.0 |
| Preserve trees until liquidation | 0.8715 | 212.8 | 34.1 | 0.0 |
| Harvest only | 0.8681 | 212.3 | 36.3 | 0.0 |
| No orchard | 0.6996 | 154.2 | 18.2 | 0.0 |
| No close wet apple plans | 0.9722 | 275.2 | 21.0 | 0.0 |
| No late wet replant | 0.9722 | 267.5 | 15.8 | 0.0 |
| No iron acquisition | 0.9653 | 267.8 | 15.2 | 0.0 |
| Delayed mining | 0.9722 | 269.5 | 17.5 | 0.0 |
| No simultaneous-action bonus | 0.9688 | 268.4 | 16.7 | 0.0 |
| Extra opponent-side denial bonus | 0.9653 | 265.8 | 14.4 | 0.0 |
| No terminal liquidation | 0.9688 | 267.1 | 16.1 | 0.0 |
| Lower apple priority | 0.9792 | 271.7 | 15.6 | 0.0 |
| Lower apple priority and late mining | 0.9792 | 273.7 | 17.4 | 0.0 |

Seed protection tied on this panel. A targeted stock test verifies that
a promised apple survives training. Removing planting or renewable lumber
was costly. Spacing, species, mining and contest timing were less decisive.
[Validation](validation.md) covers the exact ten-game parity check, the
incoming landing, three long stalls, the T138 hire and positive controls.
The staged streams cannot adapt to a changed challenger. The four scripted
families are behavioral proxies, not reconstructions of the archived players.
The two frozen controls are related and the panel has near-ceiling results
against lumber and clearing. The interval captures map variation conditional
on this panel. The next experiment should use fresh maps and stronger adaptive
orchard opponents that raid wet sites and time cuts against returning workers.
Fruit specialists accounted for 12 of the 30 losses.

## Factory and timing checks

Both C++17 builds passed the 11,000-turn strategy check at seed 995, including
the ten exact decisions, the four-turn sequence and the two flexible examples.
All 36 product tests passed. ASan and UBSan reported no finding on the
strategy check or the additional malformed, congestion and multi-map runs.
The separate stress run measures wall time in ms from writing each frame
to receipt of a flushed order, including process startup and geometry for
first turns. It uses 37 fresh fuzz processes at seed 20261226 and a 300-turn
32-worker congestion case. Timings are local observations.

| Build and sample | n | p50 | p95 | p99 | Max |
|---|---:|---:|---:|---:|---:|
| O2 first | 38 | 2.5081 | 3.2191 | 3.4048 | 3.4048 |
| O2 later | 11262 | .0391 | .0774 | .1214 | 1.1639 |
| Sanitized first | 38 | 8.8698 | 11.2014 | 11.4463 | 11.4463 |
| Sanitized later | 11262 | .1708 | .3799 | .5819 | 1.4239 |

## Reproduce offline

Use the repository root, Python 3, g++ with C++17 and system OpenSSL
development files for the simulator. The candidate needs only the standard
library. RAW denotes the read-only staged sharpen_raw directory. No Java
build or network access is needed.

```sh
D=products/troll_farm/experiments/tf003
B=build/tf003
(cd "$D" && sha256sum -c design.sha256 && sha256sum -c freeze.sha256)
bash "$D/build.sh"
"$B/mechanics"
python3 "$D/validate.py" "$RAW" "$B/replay"
python3 "$D/diagnose.py" "$RAW" "$B/diagnose" main
make PRODUCT=troll_farm build
python3 -m unittest discover -s products/troll_farm/tests -v
for bot in candidate sanitized; do
  python3 -m products.troll_farm check --mode strategy --candidate "$B/$bot" --count 11000 --seed 995
  python3 -m products.troll_farm.experiments.tf003.stress "$B/$bot"
done
python3 "$D/evaluate.py" "$B/bench" dev "$B/reproduction.csv"
cmp "$B/reproduction.json" "$D/development.json"
python3 -m factory.publish hygiene $(git ls-files "$D" products/troll_farm/tests/test_tf003.py)
```

The one-time reserved run used
`python3 "$D/evaluate.py" "$B/bench" holdout "$B/holdout.csv"`.
The harness opens the output exclusively. The reserved maps have been
consumed. Audit the published rows without playing another fixture as follows.

```sh
(cd "$D" && python3 - <<'PY'
import json
from pathlib import Path
from evaluate import read_csv, report
seeds = list(map(int, Path("holdout.seeds").read_text().split()))
rows = read_csv(Path("holdout.csv").read_text())
result = report(rows, ["ranked", "main"], seeds)
assert result == json.loads(Path("holdout.json").read_text())
assert result["ci"][0] > 0
assert min(g[2] for g in result["groups"].values()) >= -.05
PY
)
```
