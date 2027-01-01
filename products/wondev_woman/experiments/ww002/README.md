# WW-002 · Factory import of submission 42166538

Single-file submission: [candidate.cpp](candidate.cpp)

This is the externally edited successor of [WW-001](../ww001/candidate.cpp).
The imported bytes match SHA-256
`40d1cbd3061a3834a89cc971e1cd68d0a89cdd33a87176e59a9380bc47555f55`
(24483 bytes). WW-001 stays frozen.

## What changed from WW-001

- Legal actions are parsed as tokens, matching the official stub.
- Root search uses the referee legal list, so Wood leagues never emit `PUSH&BUILD`.
- `ALLOW_PUSH` stays off until two units or a push appears in the legal list.
- The turn clock starts when the first grid row arrives. First-turn search is
  capped at 500 ms and later turns at 32 ms. Fog pair updates have their own
  60 ms / 6 ms deadline, O(1) dedup, and a 256-pair cap.
- Move generation no longer copies the whole state, timeout checks run every
  128 nodes, iterative deepening goes to depth 12, and Voronoi ignores height 4.

## Live record

Submission `42166538` was sent directly through the CodinGame API, outside the
factory job runner and without independent review. Recorded league results are
in [history/arena-log.json](../../history/arena-log.json): Wood 3 through Silver
at rank 1, then Gold rank 23/520, score 26.02, not eligible. Silver test games
against LundenBoss finished 6W–1L–1D for this file and 8W–0L for WW-001.

## Local factory results

On Gold seeds 0–15, both seats, WW-002 beat the greedy baseline **32W–0L**,
with zero faults, first-turn max 502 ms, later max 33.5 ms and later p99 32.7 ms.
The same seeds against frozen WW-001 finished **13W–18L–1D**. WW-001 is locally
stronger on this referee; WW-002 is the imported live submission and the safer
league parser. Wood 3, Wood 2 and Wood 1 proxies each went 12–0 against greedy.

Protocol latency passed: turn-0 max 502 ms, later p99 32.4 ms, later max 32.6 ms.
ASan/UBSan games completed without faults. [WW-003](../ww003/README.md) tried to
restore fog budget and lost 13–19 to this candidate, so it was rejected.

## Factory commands

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic products/wondev_woman/experiments/ww002/candidate.cpp -o build/wondev_woman/ww002
python3 -B -m products.wondev_woman.experiments.ww002.evaluate
python3 -B -m products.wondev_woman.experiments.ww002.latency
python3 -B -m unittest discover -s products/wondev_woman/tests -v
```

`evaluate` writes the private report under `runs/wondev_woman/`. Paste
`candidate.cpp` into CodinGame only after the factory report names this file.
