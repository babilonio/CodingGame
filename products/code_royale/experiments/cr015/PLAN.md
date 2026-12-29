# CR-015 ordered contacts

Test whether simulating the Gold order of movement, contacts and rounding in
the local raid planner reduces damage and improves outcomes. Keep the search
budget, action set, scoring, opening and recruitment unchanged. Approximate
the local engagement with the Queen, nearby hostile Knights, and static sites.
The rest of the units and the enemy Queen remain outside the collision model.

Use the 96 existing development layouts in both seats, Gold only. Compare the
full search against frozen CR-013, the full-search control for CR-014. Extend
the offline clock only in the arena driver and fail on any cutoff. Test on
the four CR-012 focus opponents, then the eight transfer opponents. Inspect
paired scores and intervals, the first 12 turns of damage after raid entry,
income, early deaths and faults. Require positive scores relative to control
in both groups, no increase in early deaths and no candidate faults or warnings
to recommend further work. Keep live timing tests separate. No new layouts,
ranked submissions or online games.

## Additional development checks

Both initial opponent groups improved, so run the existing 46 checks
against ranked CR-005 on the same development layouts in all four physics
profiles. Require all Gold rows to agree between the two runners. Keep
the original legacy opening fixtures separate from the CR-014 parity test.
A development pass alone cannot authorize a ranked release.

The first instrumented timing run showed one shortened search. Preserve
that report alongside a repeat with three traced passes. The standalone
build must stay under the existing timing thresholds and return the same
two lines as a complete search for every protocol input. Measure cutoffs
separately because the deadline depends on scheduling.

## Deadline sensitivity

The development runner always finishes the search. Check a deliberately
slow scenario on the original Gold games where every raid stops at depth
four, or its natural horizon if shorter. Use the already completed layer
without any passive tail on early exit. Compare with full CR-015 and CR-013
on the same layouts. Keep this estimate separate from the primary results.
It is a sensitivity test, with no change to the candidate or its budget.
