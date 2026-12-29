# CR-013 mine protection

Run only on the 96 development layouts, both seats, Gold physics and the two
[CR-012 opponent groups](../cr012/PLAN.md). Keep the original aggregate score,
draw weights and paired 95% whole-layout intervals. The primary comparison is
CR-013 against CR-012 joint. Revision 11 is the independent historical control.
Replay CR-012 joint with added telemetry and require every original column to
match before interpreting the new results.

Change only the raid planner's legal conversions of an own mine to a tower.
Use revision 11's rule at every search depth. Allow the first defensive tower,
or a second or third tower if other mines still yield at least four and a
Knight is strictly within 300 of the Queen. Keep all other actions, scoring,
opening, recruitment and work limits fixed.

Measure completed mine conversions separately from enemy demolitions. Compare
income 12 turns after raid entry in common survivors, the fraction of raids
followed within 40 turns by a Knight hit from a new order, useful waves,
total Knight damage, deaths and lost wins. Count terminal games without a
follow-up hit as misses. Use the existing first raid definition. A higher
income without stronger attacks and sustained scores is insufficient.
Do not advance to new maps or live games in this experiment.

## Additional development check

Both groups gained score and Knight damage in the first comparison. Check
the frozen CR-013 candidate against CR-005 on the same development layouts
using the original 46 checks, all four physics profiles and the unmodified
arena runner. Compare all CR-013 Gold rows against the instrumented run.
This secondary check reuses the Gold games. Keep it separate from the
original comparison and do not treat it as fresh validation.

## Fresh validation after independent review

The approved follow-up uses the [frozen inputs](freeze.json). Require an
independent PASS for the exact CR-013 build and development report before
allocating any maps. The pre-validation review uses Kimi K3.1 Pro.

Use 160 new maps, ten at each possible starting health. Exclude prior
public, private, calibration, development, validation and sealed maps by
effective 48-bit identity. Register the list as spent before use. An
interruption may resume only with the same ordered list, source, runner,
review, gates and matrix definitions. Keep all raw rows and seeds private.

Score CR-005 and CR-013 in both seats against seven scripted and five
historical opponents on Gold, Converged, Drift A and Drift B. Check all
30,720 games. Use the same family weighting, 10,000 paired whole-layout
resamples and 46 exact predicates as development. A failed or incomplete
check stops advancement. A pass permits consideration for sealed
qualification. Sealed qualification and live games are outside this run.
