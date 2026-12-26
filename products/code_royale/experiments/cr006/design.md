# CR-006 preregistration

Use the first 32 development and separate 128 sealed seeds in the manifest.
Each block of 16 seeds has one Java first draw per starting health from
25 through 100 by fives. Generate the board from the same RNG stream.
Neither split includes the archived game seeds. Diagnostics and the ten
selected games are development evidence only.

Compare one challenger and three hash-checked releases on identical layouts,
both seats and every policy in panel.hpp. Seven opponents use the Gold
release's tactics with their own strategic and purchase rules. The eighth
is the Gold release itself. These deterministic policies share code and
are proxies for styles, without independent ladder ratings. No observation
of hidden resources, future orders or map seeds. Use one process-local
player per game, C++17 -O2, no ponder or random retries. All alternatives
get the same 1000/50 ms limits and later p99 target below 35 ms. Cap tactical
search at 128 simulated transitions per decision, including opponent samples.
Use fixed work limits, no clock cutoffs. Comparisons use equal fixtures and
budget ceilings. Algorithms may finish early.

Select on live-Gold development score with early mortality and subgroup
checks. Freeze the single source and runner before opening the reserved
layouts. Evaluate the complete panel once under live-Gold and once as
a paired sensitivity analysis under pinned, with unchanged policy clocks.
Score 1/0.5/0 by higher/equal/lower final score. Fault score is -1.
Group by seed, averaging both seats and all opponents. Bootstrap 10,000
whole seeds with replacement using Python Random(600995), common indices
across policies. Use sorted paired difference indices 249 and 9749.

Advance for independent validation only if every live-Gold lower bound
exceeds zero, death through T100 inclusive increases by at most 0.02 and
no single opponent or health band loses more than 0.05 mean points versus
any control. Health bands are 25–45, 50–70 and 75–100. Also require no
challenger faults or purchase/build warnings, deterministic protocol output
and latency gates. Pinned is sensitivity only. No holdout-driven changes.

Measure longest run without an accepted purchase including start and end,
completed batches and Knight contacts. Count first income collapse from
a previous rate of at least three to zero, recovery to three within 30
turns, and right censoring before 30 turns. Denial counts actual immediate
payout blocked by demolition, never the entire remaining reserve.
