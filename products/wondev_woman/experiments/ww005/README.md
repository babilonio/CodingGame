# WW-005 · Cramped mobility and skip-aware search

[candidate.cpp](candidate.cpp) keeps WW-002 timing, parsing and fog caps.
When any unit has at most two neighboring steps, the evaluation counts legal
actions, heavily penalizes a self-trap, and rewards locking the opponent.
Search no longer spends a ply when one player has no legal action.

Development seeds 0–7: 16–0 greedy, 11–5 WW-002, 11–5 WW-001.

The frozen plan [plan.json](plan.json) (SHA-256
`b94943afd742c4c6041d6536fb3b529040946a7fe737d78e06361dcb7206778e`) used Gold
seeds 16–47, both seats:

- vs WW-002: 36W–26L–2D, mean 0.578, bootstrap 95% CI 0.461–0.703, 0 faults
- vs WW-001: 32W–30L–2D, mean 0.516, CI 0.398–0.633, 0 faults
- vs greedy: 64W–0L, paired with WW-002 64W–0L, gain 0.0
- latency: first max 501.4 ms, later max 32.6 ms, later p99 32.4 ms

The head-to-head lead over WW-002 is real on this sample, but the 95% interval
still includes 0.50, so the factory gate does not treat WW-005 as clearly
better. WW-005 is not promoted.
