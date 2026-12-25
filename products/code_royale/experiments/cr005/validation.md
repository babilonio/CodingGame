# How far to trust the local games

The offline cache contains the final-rule statement and independent observations
of the game engine. Its [referee link](https://github.com/csj/team-2/blob/master/src/main/kotlin/com/codingame/game/Referee.kt)
points outside the cache. No local Kotlin source or runnable referee was available.
No fetch or engine execution took place. The tests below measure agreement with
the recorded engine. They cannot establish exact referee parity.

## What was measured

[check.cpp](check.cpp) replays both command streams on the recorded geometry.
For each step it restores both queens' positions and HP and own cash from the
trace. It advances the reconstructed structures and units continuously. It does
not supply next-turn values, observed income or observed touch to the transition.
Trace inputs lack site capacities, reserves, individual creep states and enemy
cash. The reconstruction initializes all sites at rate cap 3 with 225 gold.
Historical training ignores repeated attempts on busy or missing barracks and
allows debt because funding is unobservable. Generated matches enforce ownership,
readiness and affordability and abort on invalid purchases.

[validate.py](validate.py) compares the next recorded state, omitting the final
step without a next observation. Placement and HP are per queen, other metrics
per turn. Nearest distance is conditional on both streams having Knights.
The older traces only record tower count. Seat 1 traces are reordered to put
the observer first, which can alter simultaneous build priority. The two
detailed traces informed the physics choice. The six older diagnostics were
scored separately after policy freeze.

| Primary model | 101 | 202 | Six older diagnostics |
|---|---:|---:|---:|
| Steps | 107 | 202 | 448 |
| Exact touched site | 98.1% | 96.0% | 95.5% |
| Exact tower count and, where available, min/max HP | 100% | 100% | 100% |
| Exact income | 91.6% | 97.0% | 68.8% |
| Exact gold | 91.6% | 96.5% | 68.3% |
| Exact enemy Knight count | 85.0% | 83.2% | 88.2% |
| Nearest Knight distance MAE | 9.1 | 59.6 | 39.0 |
| Queen position MAE | 2.78 | 1.61 | 2.07 |
| Position within 2 units | 69.2% | 77.7% | 74.6% |
| Exact queen HP | 75.7% | 79.0% | 81.3% |
| Observed damage events | 57 | 81 | 194 |
| Exact HP on damage | 36.8% | 45.7% | 36.1% |
| Damage MAE on those events | 0.77 | 0.72 | 0.81 |

The primary model uses diagonal initial spawn offsets and 0.01 separation
slack. Axis-aligned spawns and 1 unit slack are the stress model. In that
model exact gold agreement on 101 and 202 fell to 72.0% and 72.3%.
Accuracy on damage was 40.4% and 40.7%. Neither model resolves close trades
well. One-step resets suppress long-run drift. Aggregate tower agreement
cannot identify individual sites or verify targeting.

## Mechanics and limits

[sim.hpp](sim.hpp) implements purchase before construction, distant BUILD
as movement, contact below 5 clearance, concurrent priority, weighted circle
separation, creep attacks, demolition, tower targeting and decay, training
countdown, mining, aging and health adjudication. [tests.cpp](tests.cpp)
checks rule-derived examples including busy barracks, Knight age on spawn,
contact thresholds, mine exhaustion, tower priority, archer damage against
Giants and weighted displacement. [protocol.cpp](protocol.cpp) and
[latency.py](latency.py) verify that the adapters make exactly the decisions
of standalone processes on the same observations.

The eight collision passes can leave overlaps in crowded positions. Rounding,
spawn phase, unit order, Archer and Giant fallback targets, range boundaries,
what a destroyed tower can fire at, and relative ordering of simultaneous hits
are approximations. The synthetic maps use rotational packing with 24 sites
and radii 60–90 as seen in the traces. They start queens near (200, 200) and
its opposite, projected off sites. They do not reproduce the platform generator
or cover the full stated radius range through 110. Cash flow and long-run
damage remain model dependent. The search has its own cheaper physics, with
no unit-to-unit collision resolution or opponent replanning over its horizon.

Use the experiment to choose a challenger for independent verification.
Do not infer actual rankings, guaranteed promotion, exact counterfactual
damage or wins on the historical seeds.
