# Protocol before development

The four families have equal weight, both seats equally weighted, 1/.5/0
points. All matches start with a copy of the same freshly generated Game.
48 sequential pilot seeds 4400401 through 4400448 informed opponent design.
Python Random(44004995).sample(range(1000000000,2000000000),384)
supplies 128 qualification, 64 development and 192 final maps in order.
Qualification requires at least .65 points against Silver, a map-bootstrap
lower bound above .5, and at least two family means above .5.

Lock one candidate before the sole holdout. Require a positive lower bound
for its paired gain over 42115749 on the four families, direct mean above
.5 against 42115749, and no seat, family or intersection mean delta below
−.05. Bootstrap whole maps, 10000 resamples using Random(995), sorted
indices 249 and 9749. Historical matches against bot.cpp and 42045743 are
diagnostics excluded from the primary endpoint. Require exact replay parity,
zero candidate failed orders, eliminations, blocked moves or loaded cycles
(unchanged nonempty bag for ≥24 ticks with ≥8 revisits including waits)
across final fixtures. Require strategy contracts, fuzz and stress checks
on both builds. A gate failure rejects this freeze. Never tune on holdout.
