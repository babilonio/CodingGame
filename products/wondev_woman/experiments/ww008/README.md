# WW-008 · Transposition table and move ordering

[candidate.cpp](candidate.cpp) keeps WW-005 and adds a Zobrist transposition
table plus killer/history move ordering so iterative deepening can reuse work
inside the 32 ms later-turn budget. SHA-256
`726586f4e2aa9d53f7eb5633d6dc33b7473baa6c3bb2e658a6d1e0910763ce6f`.

Development seeds 0–7: 16–0 greedy, 13–3 WW-002, 11–5 WW-001, 7–8–1 WW-005.

The frozen plan [plan.json](plan.json) (SHA-256
`fed0405c2b284c22157c6e5fbcdd9957b112349a5389e0f9f51899dd5c10a73e`) used Gold
seeds 48–79, both seats:

- vs WW-002: **42W–20L–2D**, mean 0.672, bootstrap 95% CI **0.563–0.781**, 0 faults
- vs WW-001: 37W–27L–0D, mean 0.578, CI 0.453–0.703, 0 faults
- vs greedy: 64W–0L, paired with WW-002 64W–0L, gain 0.0
- latency: first max 501.4 ms, later max 32.9 ms, later p99 32.6 ms

The factory gate requires a head-to-head win total above WW-002 and a 95%
interval whose lower bound is above 0.50. WW-008 meets that gate and is the
release candidate. Live CodinGame games were not run from this environment.
