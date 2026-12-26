# CR-006 · Code Royale Gold

**Hold. Keep 42109365.** The [standalone C++17 challenger](candidate.cpp)
gained 2.03 percentage points over the settled Gold control, but the paired
95% interval includes zero and the denial subgroup lost 18.36 points.
The gate permits at most five points of regression. Early mortality passed
against all three controls. No online requests, games, submissions or
release edits were made. This experiment cannot predict promotion from
23.33 to the 26.92 benchmark.

## Single reserved evaluation

The [design](design.md), seeds, simulator and opponent code were committed
before tuning at `1e6aab0`. After the [development ablations](selection.md),
the [freeze](freeze.sha256) at `e18a45a` preceded the only holdout run.
Each policy played 128 fresh layouts × both seats × eight opponents. Each
starting HP from 25 through 100 by fives occurs on eight layouts. Under
each profile, each policy has 2,048 fixtures. Score is one per win, half
per draw. The paired intervals use 10,000 resamples of 128 entire layouts,
preserving every opponent and seat. They measure layout uncertainty for
this panel. Seven style opponents share tactical code from 42109365, so
the results do not estimate the population of independent ladder agents.

| Live-Gold | W / D / L | Score | Challenger gain [95% CI] | Death T1–100 / later |
|---|---:|---:|---:|---:|
| CR-006 | 1335 / 62 / 651 | .6670 | — | 4 / 242 |
| 42051591 | 253 / 32 / 1763 | .1313 | +.5356 [.4924, .5771] | 140 / 686 |
| 42109100 | 255 / 15 / 1778 | .1282 | +.5388 [.4968, .5801] | 135 / 752 |
| 42109365 | 1288 / 73 / 687 | .6467 | +.0203 [−.0171, .0586] | 63 / 113 |

| Mean live-Gold score | CR-006 | 42051591 | 42109100 | 42109365 |
|---|---:|---:|---:|---:|
| Seat 0 | .680 | .128 | .123 | .677 |
| Seat 1 | .654 | .135 | .133 | .617 |
| HP 25–45 | .686 | .128 | .131 | .670 |
| HP 50–70 | .695 | .113 | .120 | .632 |
| HP 75–100 | .628 | .149 | .133 | .640 |
| Rush | .713 | .158 | .143 | .623 |
| Economy | .838 | .209 | .174 | .783 |
| Fortress | .580 | .084 | .061 | .420 |
| Synchronized Knights | .762 | .117 | .119 | .693 |
| Siege | .662 | .115 | .141 | .707 |
| Denial | .688 | .213 | .207 | .871 |
| Adaptive | .559 | .086 | .109 | .576 |
| 42109365 opponent | .535 | .068 | .072 | .500 |

The holdout loss of ground against denial was much larger than development's
1.56 points. On those 256 fixtures CR-006 experienced 111 first collapses
versus 60, 44 late deaths versus 14 and mean longest drought 43.1 versus
28.7 turns. The general pattern is earlier defense with less sustained
production. The candidate's .790 development score fell to .667 on unseen
layouts. The holdout is spent. No changes were selected from these results.

| Live-Gold measure | CR-006 | 42051591 | 42109100 | 42109365 |
|---|---:|---:|---:|---:|
| Both alive at limit / mean own HP minus enemy HP | 1429 / +8.24 | 1177 / −14.77 | 1101 / −14.90 | 1360 / +4.91 |
| Limit losses by 1–3 HP | 111 | 82 | 64 | 132 |
| Mean longest drought | 52.76 | 62.92 | 56.12 | 39.89 |
| Accepted / completed batches per game | 10.01 / 9.96 | 8.88 / 8.81 | 9.66 / 9.58 | 12.46 / 12.23 |
| Purchased Knight / Giant batches | 9.79 / .23 | 8.70 / .18 | 9.59 / .07 | 12.10 / .36 |
| Knight contacts per game | 24.86 | 10.90 | 10.71 | 29.18 |
| Mean gold mined / immediate enemy gold denied | 785.84 / 6.56 | 662.33 / 5.73 | 719.76 / 5.50 | 963.92 / 6.22 |
| First collapse / recovered / censored | 1080 / 537 / 93 | 1261 / 322 / 296 | 1181 / 362 / 238 | 735 / 429 / 81 |

None of the four measured policies bought Archers or produced invalid
orders. All their attempted batches were accepted. Some never completed.
Contacts count pre-adjudication Knight hits, including excess lethal damage.
Collapse means reaching zero after at least three income. Recovery requires
returning to three within 30 turns. Death or game end before that window
closes without recovery is censored. Denied gold counts only the immediate
payout blocked by a hostile demolition. These are descriptive measures
conditional on different game durations.

| Pinned sensitivity | W / D / L | Score | Challenger gain [95% CI] | Death T1–100 / later |
|---|---:|---:|---:|---:|
| CR-006 | 1348 / 38 / 662 | .6675 | — | 23 / 267 |
| 42051591 | 355 / 7 / 1686 | .1750 | +.4924 [.4504, .5334] | 417 / 627 |
| 42109100 | 358 / 8 / 1682 | .1768 | +.4907 [.4470, .5322] | 470 / 593 |
| 42109365 | 1252 / 69 / 727 | .6282 | +.0393 [.0000, .0798] | 188 / 112 |

Pinned reuses the layouts with 30 HP Knights and a 200-turn horizon.
The challenger still assumes 250 turns, as it would from protocol input.
The lower bound against 42109365 is exactly zero and denial regresses
18.55 points. The sensitivity run does not rescue the decision.
[Machine-readable results](holdout.json) include group W/D/L in both models.
[Layout totals](layout_points.csv) use half-point units out of 32 per
policy and layout. Divide differences by 32 before averaging. The local
16,384-row fixture file has SHA-256
`68358d15c0c9af9635155804365720535387459974302c9e9ce2b5549f462b9e`.

## Development evidence

The ten selected command streams are diagnostic examples. Their selection
does not estimate frequency. [Validation](validation.md) shows substantial
combat drift. The next table separates recorded BUILD and TRAIN usage
from inferred actions in continuous live-Gold simulations. Travel counts
distant BUILD only. Accepted and spawned counts are batches. Replacing a
mine with a tower is construction. Repairs include capped growth. Mine
losses exclude own replacements. The last two wins terminate early in
the model, so simulated columns cover shorter prefixes there.

| Game | Recorded BUILD / requested batches | Modeled travel | New towers / repairs | Accepted / spawned | Mines demolished / exhausted |
|---|---:|---:|---:|---:|---:|
| 952683306 | 20 / 3 | 14 | 1 / 0 | 3 / 2 | 1 / 0 |
| 952943949 | 35 / 2 | 17 | 2 / 6 | 2 / 2 | 3 / 0 |
| 952693268 | 49 / 5 | 23 | 3 / 13 | 5 / 5 | 1 / 0 |
| 952704649 | 61 / 6 | 25 | 4 / 20 | 6 / 6 | 1 / 1 |
| 952693130 | 97 / 8 | 53 | 3 / 31 | 8 / 8 | 1 / 2 |
| 952942106 | 123 / 7 | 67 | 4 / 41 | 7 / 7 | 0 / 1 |
| 953037184 | 188 / 18 | 111 | 4 / 37 | 17 / 17 | 5 / 5 |
| 952708213 | 191 / 19 | 122 | 4 / 40 | 18 / 18 | 3 / 3 |
| 952691468 | 24 / 3 | 10 | 2 / 5 | 3 / 2 | 0 / 0 |
| 952703558 | 204 / 22 | 118 | 3 / 40 | 20 / 20 | 2 / 5 |

* **Early deaths.** In 952683306 the first tower is modeled at T22.
  The last three commands target the same corner. In 952943949 the
  modeled mines fall on T27, T31 and T33. The last 68 turns have no
  purchase attempt. Earlier cover and an exit from stalling merit tests.
* **Later deaths.** In 952693268 only five batches were requested against
  eleven. The model puts peak income at 6 versus 18. In 952704649 seat 0
  requested 26 batches and triggered nine warnings. The model accepts
  13 batches, including a Giant on T86. CR-005 only trained Knights.
  In 952693130 the queen issued WAIT on T91–101 even while requesting
  training on T99. The model loses one mine to demolition on T100 and
  another to depletion on T101. This motivated returning to tower cover.
* **Limit losses.** In 952942106 the last three purchases were T83, T159
  and T239, intervals of 76 and 80 turns with 75 and 79 empty turns.
  The cap-2 site 13 and two cap-1 mines contrast with the other seat's
  cap-5 sites 4 and 5. The opening site 1 also has cap 3. The model
  estimates 472 versus 1,800 gold mined. In 953037184 the final four
  orders target mine 14, with three modeled travel steps before building.
  In 952708213 all three final mine 10 orders model as travel. Neither
  sequence could finance a new Knight hit by T250. The one- and three-HP
  margins make this relevant, but neither result proves a different order
  would have won.
* **Wins.** In 952691468 the model reaches six income and completes two
  waves by T33 without losing a mine to demolition or exhaustion. In
  952703558 CR-005 requested training on 20 turns versus three, with no
  gap longer than 18 empty turns. The model estimates 18 Knight and two
  Giant batches completed by T232. The contrast supports measuring
  production continuity alongside survival.

## Offline verification

Run at repository root with Python 3 and g++ (tested with 15.2). Set
`EVIDENCE` to the optional local Code Royale evidence directory containing
the two diagnostic folders, staged manifest and Gold files. No downloads
are required. The initial benchmark used `run.py --holdout` exactly once
after freezing. The following commands do not run the reserved panel.

```sh
D=products/code_royale/experiments/cr006
B=build/cr006
export PYTHONDONTWRITEBYTECODE=1
make build/code_royale/bot
python3 "$D/build.py"
python3 "$D/audit.py"
(cd "$D" && sha256sum -c freeze.sha256)
python3 "$D/validate.py" "$EVIDENCE"
python3 "$D/diagnose.py" "$EVIDENCE"
python3 "$D/run.py" --name dev $(tail -n +2 "$D/ablations.csv" | cut -d, -f1)
python3 "$D/report.py" "$B/dev.csv"
PYTHONPATH=. python3 "$D/latency.py"
python3 -m unittest discover -s products/code_royale/tests -v
python3 -m products.code_royale check --mode strategy --candidate build/cr006/candidate --count 10000 --seed 995
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer "$D/candidate.cpp" -o "$B/sanitized"
python3 -m products.code_royale check --mode strategy --candidate build/cr006/sanitized --count 10000 --seed 995
python3 -m factory.publish hygiene products/code_royale/experiments/cr006/* products/code_royale/tests/test_cr006.py
sha256sum -c "$D/controls.sha256"
```

All 80 tests passed after building the baseline executable needed by
existing tests. Both builds passed 17 strategy cases and 10,000 interactive
turns each. The sanitizer run used the same candidate path by temporarily
installing the instrumented binary. Standalone control output matched
1,583, 1,469 and 1,481 benchmark decisions respectively. Two runs of 64
development streams plus the synthetic probes gave identical challenger
decisions. Across 130 first turns the maximum was 2.38 ms. Across 47,686
later turns p99 was 0.0888 ms and maximum 2.0497 ms, including local process
I/O. These timings are machine-specific. The candidate rejects negative
site and unit counts and marks a Giant outstanding immediately on purchase.
