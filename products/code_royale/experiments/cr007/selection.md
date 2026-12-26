# Development selection

Locked panel and splits at ba1df83. The first challenger compilation
exposed an ambiguous std::variant name. Commit 804367a qualified the
arena call before any candidate fixtures. No protocol, seeds, policy or
opponent changes were needed for that fix.

Exploratory sweeps varied opening income, tower investment, cover,
forward placement, replacement, recovery, purchasing, siege timing,
routing and evasive movement on the same 48 layouts. Development numbers
are selected and optimistic. [Final ablations](ablations.csv) rerun the
chosen policy and nine single-feature or feature-group changes across
both seats and every opponent. Development does not estimate promotion.

* Keep the ranked mine opening and forward barracks. Bring first cover
  forward from four to three income on HP at most 50 or enemy Knight
  barracks seen by input six. Delaying on every map increases early
  deaths from one to ten. Always building early increases collapses from
  301 to 334 and reduces income.
* Evaluate 16 directions plus holding or repairing over five turns.
  Recompute weighted local contacts five times per turn for up to eight
  nearby Knights in observation order. Include towers, health, aging,
  and rounded positions. Replan on every real observation. The search
  omits friendly units, non-Knights, future spawns, changing tower ranges
  and reverse static-site visits. Two turns scored .721 versus .798.
* Prefer protected mines. Preserve two income when replacing one if
  cover already exists, except at immediate risk. Under two towers take
  a safe mining action during an approaching wave or convert weak or
  redundant structures after loss of income. Removing these rules
  increased late deaths from 17 to 29.
* Reserve Giants for four hostile towers, with at least six income and
  time to reach them. The three-tower alternative scored .807 but bought
  13.56 batches versus 14.44 and suffered 20 late deaths. No Giants scored
  .779. Keep the four-tower policy for throughput and survival.
* In the last 16 turns skip purchases unlikely to arrive, favor overlapping
  cover and stop opening mines in the final five turns. This reduced
  purchases by 0.60 and improved score by 0.46 percentage points. The
  estimated arrival time ignores obstacles and future queen movement.

Overall the chosen policy scored .797526 against .559896 with 1/17 versus
14/70 early/late deaths. Mean gold was 1152 versus 1060. It still had six
more first collapses, but recovered within 30 turns 200 versus 164 times.
