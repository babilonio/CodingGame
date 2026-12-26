# TF-003 preregistration

Use the Silver simulator only after exact replay parity and mechanics checks.
Development uses 24 maps, with the ten archived cases reserved for diagnosis.
Holdout uses 96 different maps once after freezing source. Signed decimal seeds
are the first 8 bytes of SHA-256 of ASCII tf003/dev/i or tf003/holdout/i,
big endian, i from zero. Never select maps by layout or result.

Every policy gets the same 300-turn cap, 1,000/50 ms limits, both seats and
six equally weighted opponents per map. Frozen opponents are bot.cpp, ranked
42045743.cpp and four fixed scripts in opponents.hpp covering fruit orchard,
renewable banana lumber, early clearing and mining with delayed wood. Use
identical initial RNG per fixture, then let commands consume draws naturally.
Development selects by match points, score margin and congestion. No holdout
ablations or retries. Report development choices even when they lose.

Primary endpoint is the mean within-fixture difference in win + half-draw
points versus ranked. Resample whole maps with replacement 10,000 times
(Python Random 995, sorted values at 249 and 9749). Require lower bound > 0
and no seat, opponent or seat by opponent mean loss greater than 0.05 points.
Require passing factory, replay, sanitizer, latency and incoming-landing checks.
No online inference. Advance means eligible for separate validation only.
