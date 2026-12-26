# Development decision

Freeze f2b1e1w1q1c50 as the only challenger, before evaluating the 128
reserved layouts. See ablations.csv for the complete 145 policy labels
including releases and the equivalent default. Each label played 512
matched fixtures. Variant assignments are applied left to right over the
CR-005 settings with the two hygiene fixes. See variants.hpp for the key.
The default was checked against the selected label and against a separate
executable. All comparisons below are on development.

| Change to selected policy | Score | Death by T100 |
|---|---:|---:|
| Selected | .790 | 0 |
| First tower at income 4 instead of 2 | .692 | 15 |
| Revert cover weight from .50 to .23 | .769 | 0 |
| Six-ply beam | .689 | 3 |
| Two-response sampled beam | .674 | 1 |
| Disable stall retreat | .780 | 0 |
| Risk pricing with recovery | .648 | 0 |
| Collapse recovery only | .731 | 0 |
| Price risk after T35 with recovery | .739 | 0 |
| Immediate Knights | .777 | 0 |
| Bounded synchronized saving | .781 | 0 |
| Disable situational Giants | .717 | 0 |
| Threat-conditioned Archers | .790 | 0 |
| Disable forward replacement | .777 | 1 |
| Add direct-route pressure scoring | .757 | 6 |
| Disable queen raids | .785 | 0 |
| Disable terminal evaluation | .785 | 0 |

The early tower alone moved .657 to .746. The same change alongside
forward production, terminal play, stall retreat, raids and stronger
cover moved .692 to .790. More weight on predicted tower shots (S60)
scored .791 but lost .094 against denial relative to 42109365. The chosen
weight lost .016 there. Archers tied overall and traded rush performance
for fortress wins, so keep the simpler Knight/Giant mix. Small differences
are exploratory given repeated selection on the same layouts.

The base search scores 17 headings over three turns. The six-ply alternative
evaluates 14 + 5 × 3 × 7 = 119 transitions, including tangent escapes, wall
costs, building and repair. The sampled version evaluates 2 × (10 + 5 × 2 × 5)
= 120 transitions with static and aggressive opponent responses, approximating
a possible enemy tower build and the front two Knights of an incoming wave.
These inexpensive projections omit inter-unit collision sweeps and use
approximate shot timing. All had the same cap of 128 and time ceiling.

Risk pricing used visible or remembered reserve, capacity, path exposure,
cover, travel and cost of rebuilding recently lost mines. Earlier repairs
and short travel worked better here. The selected bot retains the local
capacity preference and fixed thresholds. Forward replacement means opening
a nearer Knight barracks and preferring it for purchases while leaving the
old one available. A bounded raid estimates interrupted mining or training
against tower damage and foregone production. The endgame compares remaining
turns against train time plus optimistic travel, HP lead and tower decay.
No evidence establishes an exact counterfactual for any ladder game.
