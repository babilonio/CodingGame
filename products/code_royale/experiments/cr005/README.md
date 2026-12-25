# CR-005 · Local challenger

**Advance to independent validation. Keep ranked 42051591 in place.** The
[standalone C++17 candidate](candidate.cpp) cleared every [predeclared local
gate](design.md). Its gain was positive in both physics models and in every
opponent, seat and starting-HP group. Damage estimates and the synthetic
opponent pool limit transfer to Silver or Gold. No API calls, remote games,
submissions or changes to existing releases were made.

## Reserved maps

Each policy played 2,016 games on 56 new layouts × 3 HP levels × 2 seats ×
6 fixed opponents. Paired score uses 1 for a win and 0.5 for a draw, including
simultaneous deaths and equal HP at 250 turns. Keep both seats and all HP and
opponent variants together when bootstrapping each layout 10,000 times.
The intervals measure map sampling uncertainty for this panel. They exclude
engine mismatch, opponent selection and tuning uncertainty.

| Primary | W / D / L | Score | Candidate gain [95%] | Death by T100 | End HP own / enemy |
|---|---:|---:|---:|---:|---:|
| CR-005 | 1680 / 8 / 328 | .835 | — | 2.93% | 37.32 / 9.21 |
| Ranked | 971 / 52 / 993 | .495 | +.341 [.299, .380] | 10.32% | 22.37 / 24.84 |
| CR-004 v4 | 866 / 52 / 1098 | .442 | +.393 [.342, .442] | 9.38% | 21.75 / 25.32 |

Against ranked, 808 fixtures improved, 1,112 tied and 96 worsened. Against
v4 the counts were 905, 1,022 and 89. Repeating the same fixtures under
the stress model gave .856 for CR-005, with gains +.385 [.332, .433] and
+.392 [.339, .443]. This sensitivity check adds no independent layouts.
See [primary](primary.json), [stress](stress.json) and [mechanics validation](validation.md).

| Score by group | Ranked | v4 | CR-005 |
|---|---:|---:|---:|
| 30 / 55 / 90 HP | .661 / .459 / .363 | .595 / .425 / .307 | .900 / .855 / .751 |
| First / second seat | .482 / .507 | .444 / .440 | .829 / .842 |
| Ranked opponent | .500 | .335 | .917 |
| v4 opponent | .665 | .500 | .938 |
| CR-002 opponent | .650 | .635 | .936 |
| Early Knights | .326 | .335 | .649 |
| Fortification | .417 | .455 | .879 |
| Siege | .409 | .394 | .693 |

The smallest primary gain across all 36 seat × HP × opponent cells was
+.071 against ranked and +.152 against v4, both against siege at 30 HP.
Two of 56 maps regressed against each comparator. On layout 61611110,
CR-005 scored .333 against ranked's .500 and averaged 31.9 Knight hits
against 38.6. On 90266949 it scored .361 against v4's .514, spending
479 versus 595 gold. These are development evidence for a successor.

| Economic and attack measures | Ranked | v4 | CR-005 |
|---|---:|---:|---:|
| First income collapse | 1027 | 1036 | 584 |
| Recovery within 30 / censored | 337 / 268 | 335 / 284 | 229 / 106 |
| Recovery among resolved cases | 44.4% | 44.5% | 47.9% |
| Mean accumulated income rate / gold spent | 587 / 647 | 613 / 674 | 671 / 723 |
| Knight / Giant batches purchased | 7.67 / .24 | 8.19 / .13 | 8.60 / .25 |
| Knight damage events / game | 31.44 | 30.85 | 44.72 |
| Contacts per purchased Knight batch | 4.10 | 3.77 | 5.20 |

Collapse means first zero income after reaching at least three. Recovery requires
three again. Cases ending before 30 turns without recovery are censored,
including deaths. Recovery percentages are descriptive because the risk sets
differ. The larger effect is avoiding collapse. Accumulated income sums end-of-turn
mine rates, which can differ from realized gold on the last tick of a deposit.
Contacts include every Knight hit before adjudicating simultaneous death.
Mean game lengths were 167.4, 167.1 and 152.5 respectively.

## Development evidence

The immutable read-only telemetry snapshot for 42051591 had 41 wins, 18 losses,
one draw and three early deaths. Wins averaged 9.61 nonempty training orders
and a longest movement streak of 8.93. Losses averaged 6.44 and 22.28.
These are associations affected by match duration. [evidence.py](evidence.py)
reads the private cache and prints command summaries. The table gives first
divergent decisions on zero-based turns and terminal HP from our seat.
The older challengers have digests beginning 2826ca7 and bcfc275. Only the
last two pairs used the exact v4 binary source.

| Seed | Challenger | Ranked → challenger | Decision and consequence to investigate |
|---|---|---|---|
| 1212 | bcfc275 | 0–39 T150 → 0–41 T96 | T33 mine instead of tower at 18. Ended with 41 consecutive moves. Defense displaced during pressure. |
| 1010 | 2826ca7 | 0–56 T170 → 0–57 T95 | T28 mine instead of tower at 3. Only 21 tower orders versus 57. Seven trains did not prevent early death. |
| 909 | 2826ca7 | 0–21 T235 → 72–0 T205 | T27 mine at 8 instead of tower at 0. Fourteen trains versus nine, longest move run seven versus 40. |
| 307325112 | 2826ca7 | 0–7 T125 → 26–5 T250 | T59 temporary mine before a tower at 2. Training continued through T237 versus T97. |
| 30599140 | bcfc275 | 12–11 → 39–12 | T26 temporary mine at 13. Identical training schedule through T170, 18 fewer moves, 16 more tower orders. Survival decided margin. |
| 1313 | v4 | 49–62 T250 → 0–48 T163 | T23 second tower retargeted from 2 to 20. Fourth train at T45 versus T53, but v4 lost 87 turns of survival. |
| 1414 | v4 | 32–23 → 24–32 | T39 tower instead of Giant barracks at 19. Twenty nonempty trains versus ten still lost the HP race. |

A distant BUILD is movement. Repeated TRAIN attempts by an opponent may
target busy sites. These streams cannot establish successful placements,
mine depletion, or the causal effect of a single order. Two detailed earlier
traces expose actual failure modes. On 101, three overlapping towers did not
prevent HP dropping 69 to 21 between T60 and T80 as the queen stayed near
contact. On 202 a distant mine expansion took the queen 342 units outside
cover. Income fell from five at T160 to zero at T165. Barracks attempts at
T175–180 could never fund the 80-gold wave with 75 cash and no income.

## Choosing the policy

The bot prioritizes upgrading available mines before a forward Knight barracks,
with an opening income target of two if a deposit is visible. It builds the
first planned tower at four income and adds coverage at five. Close Knights
can force a touched mine into a tower while there are fewer than three towers.
A missing barracks requires income or at least 80 cash. Against three towers
the bot can save for one Giant with six income before turn 214. Against two or
more towers it can save for a double Knight purchase with two barracks.
There is no opponent identity, seed lookup, randomness or timer dependence.

[Final development sweep](ablations.csv) covers 48 policies × 576 fixtures,
including both comparators. These were reused for exploration. Intervals in
the CSV are exploratory and unadjusted for selection. Each override below
changes only the specified component of the final policy.

| Change | Score | Early deaths |
|---|---:|---:|
| Selected | .893 | 1.04% |
| Static threat heuristic, no forward search | .725 | 5.73% |
| Always head to nearest tower under threat | .803 | 11.28% |
| One / five turns of search | .888 / .840 | 2.60% / 1.74% |
| Barracks first / wait for four income | .807 / .793 | 2.26% / 2.95% |
| Weaken forward barracks preference | .852 | 2.08% |
| No emergency mine conversion | .787 | 8.16% |
| First tower at three / six income | .807 / .845 | .87% / 1.91% |
| Repair to 300 instead of 600 | .797 | 2.08% |
| Income goal six / prioritize mine preservation | .875 / .842 | .87% / 1.74% |
| Knights only / enable Archers | .885 / .873 | .87% / 1.74% |
| Disable synchronized purchases | .891 | 1.04% |

Search tests 16 headings and staying in place over three steps, with site
projection, Knight pursuit, aging, tower fire and proximity penalties. Losing
search increased income collapses from 130 to 244. The one-step policy did
better against raids (.865 versus .760) but worse against siege (.625 versus
.760). An earlier retreat trigger at 600 scored .899, with a paired difference
consistent with no change and 154 collapses instead of 130. Retain 420.
The data do not settle Giant timing or synchronization. Keep those provisional.
A forced fallback walks to or repairs the nearest friendly tower under threat
when the board exceeds 48 sites or 32 hostile Knights. Normal search considers
at most eight Knights. An empty construction pool emits WAIT.

**Next experiment.** Obtain a separately authorized local referee snapshot and
run differential tests on clustered Knight contacts, spawn offsets, mine removal
and tower target order. Once the damage mismatch is understood, retest the
frozen binary on new maps against independent rush and siege policies with
varied starting geometry. Prioritize low-HP siege, where the gain was smallest.
Reserve any online stage and release decision for separate authorization.

## Reproduction

Run offline at checkout root with Python 3, Git and GNU C++17. The measured
run used Python 3.14.4 and g++ 15.2.0 with -O2. Set V4 to the read-only
CR-004 v4 file and CACHE to the private code_royale run directory. The tracked
CR-004 builder produces a different revision. The CR-005 builder verifies
the source digests in [build.py](build.py), emits CR-005.patch against
42051591 in the ignored build directory and checks its byte-for-byte
round trip. Without --v4 it builds only the standalone entry.

```sh
D=products/code_royale/experiments/cr005
B=build/cr005
mkdir -p "$B"
export TMPDIR="$PWD/build" GIT_CEILING_DIRECTORIES="$PWD/build"
(cd "$D" && sha256sum -c freeze.sha256)
python3 "$D/build.py" --v4 "$V4"
python3 "$D/evidence.py" "$CACHE"
python3 "$D/validate.py" "$CACHE" "$B/check"
make build
python3 -m unittest discover -s products/code_royale/tests -t .
python3 -m products.code_royale check --mode strategy --candidate "$B/candidate" --seed 995 --count 10000
PYTHONPATH=. python3 "$D/latency.py" "$V4"
variants=$(python3 -c "import json; print(*json.load(open('$D/variants.json')))")
python3 "$D/run.py" development "$B/final-dev.csv" $variants
python3 "$D/report.py" development "$B/final-dev.csv" > "$B/development-report.json"
python3 "$D/run.py" holdout "$B/primary.csv" ranked v4 candidate
python3 "$D/run.py" holdout "$B/stress.csv" ranked v4 candidate --stress
for model in primary stress; do
    python3 "$D/report.py" holdout "$B/$model.csv" > "$B/$model.json"
    cmp "$D/$model.json" "$B/$model.json"
    python3 "$D/subgroups.py" "$B/$model.csv"
done
(cd "$B" && sha256sum -c "../../$D/results.sha256")
python3 -m factory.publish hygiene
```

The Git discovery ceiling keeps the older patch builders in temporary folders
from discovering the enclosing repository. Source digests and the ordered
map lists are pinned in [freeze.sha256](freeze.sha256). The scenario grid is
the full product in each manifest. Variant letters map to plan overrides in
[variants.hpp](variants.hpp). The three scripted policies and layout generator
were frozen together before playing development games in [fixtures.hpp](fixtures.hpp).
One primary matrix and one sensitivity matrix were run after source freeze.
The source checksums are local records, without a third-party timestamp.

The control adapters matched 1,848 ranked, 1,968 v4 and 1,919 CR-002 pipe
responses. Candidate decisions were checked twice against 96 synthetic game
streams and repeated on 10,000 independent probes. The interactive checker
also passed 17 protected cases. All 72 Code Royale tests passed, including
five new tests. The standalone entry completed 12,500 synthetic turns under
AddressSanitizer and UndefinedBehaviorSanitizer.

| Wall time including pipes, ms | Count | Median | p95 | p99 | Maximum |
|---|---:|---:|---:|---:|---:|
| First, including launch | 194 | 1.5685 | 2.0164 | 2.3561 | 2.3583 |
| Later | 58,332 | .0387 | .0723 | .0968 | 1.8239 |

No observed limit violations or mismatched orders. The timing sample does
not guarantee scheduling on another machine.
