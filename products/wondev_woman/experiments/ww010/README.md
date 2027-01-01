# WW-010 · Rejected lock-avoidance candidate

[candidate.cpp](candidate.cpp) keeps WW-008 and adds always-on legal mobility,
a fog-aware root veto against self-locks, stronger push ordering, and optional
`WW_EVAL_NODES` search. SHA-256
`6d91f03765d3a93e772285d93205e6469c8a0be6f78b0ed960c532149c73cc4f`.

WW-010 fixes two extracted lock positions where WW-008 leaves zero legal
replies. It is not promoted.

## Node-budget pool, seeds 80–95

Plan SHA-256 `8bf22d22d241f34fd321a49b06ef7015a18b71436868349838ab7d8d6e4aaaf1`,
`eval_nodes=8000`:

- greedy 32–0, boss proxy 32–0
- vs WW-002: 15–16–1, mean 0.484, CI 0.313–0.656
- vs WW-008: 15–16–1, mean 0.484, CI 0.313–0.656

An earlier 20000-node plan aborted because turns exceeded 50 ms.

## Time-bounded pool, seeds 96–111

Plan SHA-256 `2902cbafca6f20239439b47abcfbfe62efd7b5ff10ae9ece3a63e5614205bfe2`:

- greedy 32–0, boss proxy 32–0
- vs WW-002: 19–12–1, mean 0.609, CI 0.438–0.781
- vs WW-008: 18–13–1, mean 0.578, CI 0.406–0.734

Both intervals include 0.50, so WW-010 is not clearly better than WW-008 or
WW-002. WW-008 remains the declared candidate.
