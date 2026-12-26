# Development freeze

Protocol 84a78d8, compile-only global name fix 0bf77e7 before the first
candidate fixtures. All development runs used 48 layouts and 480 games
per policy. [Ablations](ablations.csv) include every preliminary variant
and the final factorial. The last three columns compare late Knight
purchase rates overall, against Empress and on baseline wins.

* Directly protecting low-income mines and increasing tower preference
  improved output but together cost 6.35 pp. Reject both. Unconditional
  five-substep pursuit gained 9.06 pp but retained just 68.7% of wins.
  Even switching whenever behind retained only 78.2%.
* At the first deficit of five HP, switch permanently to five movement
  fifths with crowd separation and turn snapping in the existing three-
  turn evasion search. Also stop scoring towers with ≥300 HP as repair
  targets while seeking a barracks. This corrects the unequal travel
  scoring of towers and production sites only during a comeback.
  Emergency actions, opening rules, training, Giant trigger and late
  play otherwise stay as in the release. The two switches alone score
  .4896 and .4927, together .5240 vs .4542 (+6.98 pp). Temporary
  activation .5010. Five-turn search .5083.
* Triggering at three HP scores .5271 and reduces late deaths more, but
  sacrifices more baseline wins (90.0% retained vs 92.4%), early survival
  (6 vs 2 deaths) and late pressure in baseline wins (95.1 vs 99.2%).
  Choose five HP. Boss score .6042 → .6615, 55/56 wins retained. Worst
  marginal gain +3.13 pp. This is selection evidence only.

The local pursuit forecast omits other units, limits Knights to eight,
uses sorted proximity order and nearby static sites, holds tower ranges
fixed, and inherits the release's approximate shot damage. It cannot
predict a full game. Five lost HP may already be decisive. The permanent
switch can still change a recovered winning position.

Strict build, mechanics, release parity on all 480 disabled-feature
endpoints, 1227 pre-trigger orders, trigger persistence, repair threshold
and coincident-unit fixtures passed. All preliminary probes reproduced
after cleanup. Both strategy builds passed 17 cases, the training
sequence and 10000 probes at seed 995 with 19 matching hashes, probe
`e09378bc22b7bc5ef9975eea30ef68dceef97a83b348863b4587002e245510df`.
Latency over 65412 later replies including pipes had p99 0.1351 ms and
max 2.9812 ms. First max 2.6012 ms in 194 starts. Development games and
synthetic probes ran twice, and 2000 release decisions matched the
standalone executable. Factory 69 and product 104 tests passed in an
ignored scratch export after building the port and isolating temporary
patch application from the enclosing checkout.
